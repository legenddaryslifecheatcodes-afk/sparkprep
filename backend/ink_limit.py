"""Brings the ink of a finished (CMYK) print PDF down to the printer's limit, without turning anything into pixels.

Why this exists: a color book's dark art and "rich black" boxes come out of the CMYK conversion at up to ~300% ink.
IngramSpark allows 240%. Black & white books were solved by printing in black ink only; color books weren't, and kept
landing on the unsolved list as "Ink coverage over 240% on pages ..." (first seen 2026-10-05, solved 2026-12-26).

Only colors that are over the limit change; everything already inside it keeps its exact numbers. Text stays text,
lines stay lines. The ink comes out the way a print shop does it: equal parts of cyan, magenta and yellow only make
gray, so most of that gray is swapped for black ink (three inks out, one in), and the rest comes off all three evenly.
How much to swap was measured on a real press profile, on 170,000 dark colors (2026-12-26): swapping none washes the
darks out and turns navy grayish; swapping all of it loses the detail in the shadows; three quarters stays closest to the
original (average change 2.4 on the scale where 2 is barely visible, same brightness)."""
import io

import numpy as np
import pikepdf
from PIL import Image

_JPEG_MARGIN = 8.0      # saving a picture as JPEG nudges its ink a little, so aim this far under the limit
_VECTOR_MARGIN = 1.0
_GRAY_SWAP = 0.75


def lower_ink(cmyk: np.ndarray, target: float, full: float = 1.0) -> np.ndarray:
    """(..., 4) ink values (0 to `full`) -> the same colors with no more than `target` percent ink, as float32.
    Colors already inside it come back exactly as they were."""
    ink = cmyk.astype(np.float32)
    c, m, y, k = ink[..., 0], ink[..., 1], ink[..., 2], ink[..., 3]
    limit = np.float32(target / 100 * full)
    excess = c + m + y + k - limit
    if excess.max(initial=0) <= 0:
        return ink
    gray = np.minimum(np.minimum(np.minimum(c, m), y), np.minimum(full - k, excess / 2))      # swap this much for black
    gray = np.maximum(gray, 0) * np.float32(_GRAY_SWAP)
    c, m, y, k = c - gray, m - gray, y - gray, k + gray
    scale = np.clip((limit - k) / np.maximum(c + m + y, 1e-6), 0, 1)       # what's still over comes off all three evenly
    scale = np.where(excess > 0, scale, np.float32(1))
    return np.stack([c * scale, m * scale, y * scale, k], axis=-1)


def _clamped(cmyk, limit: float):
    """One color (four 0-1 numbers) brought under the limit, or None when it already is."""
    color = np.clip(np.array([[float(v) for v in cmyk]], dtype=np.float32), 0, 1)
    if float(color.sum()) * 100 <= limit + 1e-3:
        return None
    return [round(float(v), 4) for v in lower_ink(color, limit - _VECTOR_MARGIN)[0]]


def _lower_dots(dots: np.ndarray, target: float) -> np.ndarray:
    """The same for a picture's dots (0-255), a band at a time so a big picture doesn't fill the memory. Rounds down."""
    out = np.empty(dots.shape, dtype=np.uint8)
    for top in range(0, dots.shape[0], 128):
        out[top:top + 128] = (lower_ink(dots[top:top + 128], target, 255.0) + np.float32(1e-3)).astype(np.uint8)
    return out


def _is_cmyk_space(cs, resources) -> bool:
    for _ in range(4):
        if isinstance(cs, pikepdf.Name):
            if cs == pikepdf.Name.DeviceCMYK:
                return True
            named = (resources.get("/ColorSpace") or {}).get(str(cs)) if resources is not None else None
            if named is None:
                return False
            cs = named
            continue
        if isinstance(cs, pikepdf.Array) and len(cs) > 1 and str(cs[0]) == "/ICCBased":
            return int(cs[1].get("/N", 0)) == 4
        return False
    return False


class _Limiter:
    def __init__(self, pdf, mupdf_doc, limit: float):
        self.pdf, self.doc, self.limit = pdf, mupdf_doc, float(limit)
        self.seen: set = set()
        self.changed = 0

    def _first_time(self, obj) -> bool:
        key = obj.objgen
        if key == (0, 0):
            return True
        if key in self.seen:
            return False
        self.seen.add(key)
        return True

    # ---- colors written in the page itself (text, lines, boxes)
    def content(self, container, resources):
        """The rewritten content stream, or None when nothing in it was over the limit."""
        out, changed = [], False
        fill = stroke = False                      # is the current fill / stroke color space CMYK?
        stack = []
        for ins in pikepdf.parse_content_stream(container):
            if isinstance(ins, pikepdf.ContentStreamInlineImage):
                out.append(ins)
                continue
            op, operands = str(ins.operator), ins.operands
            if op == "q":
                stack.append((fill, stroke))
            elif op == "Q" and stack:
                fill, stroke = stack.pop()
            elif op == "cs":
                fill = _is_cmyk_space(operands[0], resources)
            elif op == "CS":
                stroke = _is_cmyk_space(operands[0], resources)
            elif op in ("g", "rg"):
                fill = False
            elif op in ("G", "RG"):
                stroke = False
            elif op in ("k", "K") or (op in ("sc", "scn") and fill) or (op in ("SC", "SCN") and stroke):
                if op == "k":
                    fill = True
                elif op == "K":
                    stroke = True
                if len(operands) == 4:
                    lower = _clamped(operands, self.limit)
                    if lower:
                        changed = True
                        out.append(pikepdf.ContentStreamInstruction(lower, ins.operator))
                        continue
            out.append(ins)
        if not changed:
            return None
        self.changed += 1
        return pikepdf.unparse_content_stream(out)

    # ---- everything a page (or a form / pattern on it) draws with
    def resources(self, resources, depth: int = 0):
        if resources is None or depth > 6:
            return
        for xobj in (resources.get("/XObject") or {}).values():
            if not self._first_time(xobj):
                continue
            if xobj.get("/Subtype") == pikepdf.Name.Image:
                self.image(xobj, resources)
            elif xobj.get("/Subtype") == pikepdf.Name.Form:
                self.drawing(xobj, resources, depth)
        for pattern in (resources.get("/Pattern") or {}).values():
            if not self._first_time(pattern):
                continue
            if int(pattern.get("/PatternType", 0)) == 1:
                self.drawing(pattern, resources, depth)
            elif pattern.get("/Shading") is not None:
                self.shading(pattern.Shading, resources)
        for shading in (resources.get("/Shading") or {}).values():
            self.shading(shading, resources)

    def drawing(self, stream, parent_resources, depth: int):
        own = stream.get("/Resources") or parent_resources
        new = self.content(stream, own)
        if new is not None:
            stream.write(new)
        if stream.get("/Resources") is not None:
            self.resources(own, depth + 1)

    # ---- color blends
    def shading(self, shading, resources):
        if self._first_time(shading) and _is_cmyk_space(shading.get("/ColorSpace"), resources):
            fn = shading.get("/Function")
            if fn is not None and not isinstance(fn, pikepdf.Array):
                self.blend(fn)

    def blend(self, fn, depth: int = 0):
        kind = int(fn.get("/FunctionType", -1))
        if kind == 3 and depth < 6:
            for part in fn.Functions:
                self.blend(part, depth + 1)
        elif kind == 2:                            # a straight blend: both ends inside the limit = all of it is
            for end in ("/C0", "/C1"):
                color = fn.get(end)
                lower = _clamped(color, self.limit) if color is not None and len(color) == 4 else None
                if lower:
                    fn[end] = pikepdf.Array(lower)
                    self.changed += 1
        elif kind == 0 and int(fn.get("/BitsPerSample", 0)) == 8 and len(fn.get("/Range") or []) == 8 and "/Decode" not in fn:
            new = self._clamp_bytes(fn.read_bytes())
            if new is not None:
                fn.write(new)
                self.changed += 1

    def _clamp_bytes(self, raw: bytes):
        usable = len(raw) - len(raw) % 4
        dots = np.frombuffer(raw[:usable], dtype=np.uint8).reshape(1, -1, 4)
        if not usable or int(dots.astype(np.int32).sum(-1).max()) * 100 <= self.limit * 255:
            return None
        return _lower_dots(dots, self.limit - _VECTOR_MARGIN).tobytes() + raw[usable:]

    # ---- pictures
    def image(self, img, resources):
        if img.get("/ImageMask", False) or isinstance(img.get("/Mask"), pikepdf.Array):
            return
        cs = img.get("/ColorSpace")
        if isinstance(cs, pikepdf.Array) and len(cs) == 4 and str(cs[0]) == "/Indexed" and _is_cmyk_space(cs[1], resources):
            table = cs[3]
            new = self._clamp_bytes(table.read_bytes() if isinstance(table, pikepdf.Stream) else bytes(table))
            if new is not None:
                img.ColorSpace = pikepdf.Array([cs[0], cs[1], cs[2], pikepdf.String(new)])
                self.changed += 1
            return
        if not _is_cmyk_space(cs, resources):
            return
        import fitz
        pix = fitz.Pixmap(self.doc, img.objgen[0])          # decodes any kind of picture, inverted JPEGs included
        if pix.n - pix.alpha != 4:
            return
        dots = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride // pix.n, pix.n)[:, :pix.width, :4]
        over = False
        for top in range(0, pix.height, 512):
            if int(dots[top:top + 512].astype(np.int32).sum(-1).max()) * 100 > self.limit * 255:
                over = True
                break
        if not over:
            return
        filters = img.get("/Filter")
        names = {str(f) for f in filters} if isinstance(filters, pikepdf.Array) else {str(filters)}
        lossy = bool(names & {"/DCTDecode", "/JPXDecode"})
        lower = _lower_dots(np.array(dots), self.limit - (_JPEG_MARGIN if lossy else _VECTOR_MARGIN))
        if lossy:
            buf = io.BytesIO()
            Image.fromarray(lower, mode="CMYK").save(buf, "JPEG", quality=95, subsampling=0)
            img.write(buf.getvalue(), filter=pikepdf.Name.DCTDecode)
            img.Decode = pikepdf.Array([1, 0] * 4)           # Pillow writes CMYK JPEGs the Photoshop way: inverted
        else:
            img.write(lower.tobytes())
            if "/Decode" in img:
                del img["/Decode"]
        img.BitsPerComponent = 8
        self.changed += 1


def limit_pdf_ink(input_path: str, output_path: str, limit: float) -> int:
    """Writes output_path with every color at or under `limit` percent ink. Returns how many things were changed
    (0 = nothing was over the limit, and nothing was written)."""
    import fitz
    doc = fitz.open(input_path)
    try:
        with pikepdf.open(input_path) as pdf:
            job = _Limiter(pdf, doc, limit)
            for page in pdf.pages:
                resources = page.obj.get("/Resources") or page.resources
                new = job.content(page, resources)
                if new is not None:
                    page.obj.Contents = pdf.make_stream(new)
                job.resources(resources)
            if job.changed:
                pdf.save(output_path)
            return job.changed
    finally:
        doc.close()
