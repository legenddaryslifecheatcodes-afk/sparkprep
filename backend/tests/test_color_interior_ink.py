"""Color books come out inside the printer's ink limit, without turning anything into pixels.

The owner's unsolved case of 2026-10-05: IngramSpark, 6x9 hardcover with a dust jacket, 77 pages, "Ink coverage over
240% on pages 1, 3, 4, 5, 6, 8, 10, 12, 13, 14" (up to 295%). Replayed 2026-12-26: solved for black & white paper,
still failing on color paper. ink_limit.py is the fix; these tests keep it fixed."""
import io
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pikepdf
import pytest

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="sp_ink_"))
os.environ.setdefault("USE_MEMORY_DB", "1")
os.environ.setdefault("JWT_SECRET", "ink-test-" + "x" * 32)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import file_processor as fp  # noqa: E402
from ink_limit import limit_pdf_ink  # noqa: E402
from PIL import Image  # noqa: E402

W, H = 432, 648
RICH = "0.75 0.68 0.67 0.9"                 # 300%: what screen black turns into
INSIDE = "0.2 0.1 0.6 0.3"                  # 120%: must not change


def ink(path, page=0, box=None):
    """Every dot of a page (or a box on it, in points from the top left) as real CMYK ink, 0-255."""
    import fitz
    with fitz.open(str(path)) as doc:
        pix = doc[page].get_pixmap(dpi=100, colorspace=fitz.csCMYK, alpha=False)
        a = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 4).astype(int)
    if box:
        x0, y0, x1, y1 = (round(v * 100 / 72) for v in box)
        a = a[y0:y1, x0:x1]
    return a


def peak(path, page=0, box=None):
    return ink(path, page, box).sum(-1).max() / 2.55


def photo(size=(300, 200)):
    """A dark CMYK picture with real detail: half of it far over the limit."""
    x = np.linspace(0, 1, size[0])[None, :, None]
    y = np.linspace(0, 1, size[1])[:, None, None]
    a = np.concatenate([0.4 + 0.6 * x + 0 * y, 0.35 + 0.6 * y + 0 * x, 0.3 + 0.6 * x * y, 0.2 + 0.75 * y + 0 * x], axis=2)
    return (a * 255).astype(np.uint8)


def one_page(path, content: str, resources=None, build=None):
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(W, H))
    page = pdf.pages[0].obj
    page.Resources = build(pdf) if build else pikepdf.Dictionary(resources or {})
    page.Contents = pdf.make_stream(content.encode())
    pdf.save(str(path))
    return str(path)


def lowered(tmp_path, src, limit=240):
    out = str(tmp_path / "out.pdf")
    n = limit_pdf_ink(src, out, limit)
    return (out if n else None), n


def test_boxes_and_lines_over_the_limit_come_down_and_the_rest_keeps_its_numbers(tmp_path):
    src = one_page(tmp_path / "a.pdf",
                   f"{RICH} k 50 400 300 200 re f {INSIDE} k 50 100 300 200 re f q 10 w {RICH} K 20 350 m 400 350 l S Q")
    out, n = lowered(tmp_path, src)
    assert n == 1 and peak(src) > 290
    assert peak(out) <= 240
    dark = ink(out, box=(60, 60, 300, 200)).reshape(-1, 4)[0]
    assert dark[3] >= 245 and dark[:3].min() > 90                           # a full, rich black (the gray became black ink)
    assert (ink(out, box=(60, 360, 300, 500)) == ink(src, box=(60, 360, 300, 500))).all()
    with pikepdf.open(out) as pdf:
        assert "/XObject" not in pdf.pages[0].obj.Resources                 # still drawn as shapes, not a picture


def test_text_stays_text(tmp_path):
    from reportlab.pdfgen import canvas
    src = str(tmp_path / "t.pdf")
    c = canvas.Canvas(src, pagesize=(W, H))
    c.setFillColorCMYK(0.75, 0.68, 0.67, 0.9)
    c.rect(0, 0, W, 300, fill=1, stroke=0)
    c.setFont("Helvetica", 14)
    c.drawString(72, 500, "The morning after the storm")
    c.save()
    out, n = lowered(tmp_path, src)
    import fitz
    with fitz.open(out) as doc:
        assert "The morning after the storm" in doc[0].get_text()
        assert not doc[0].get_images()
    assert peak(out) <= 240


@pytest.mark.parametrize("kind", ["jpeg_inverted", "jpeg_plain", "flate", "indexed", "icc"])
def test_every_kind_of_picture_comes_down_and_still_looks_the_same(tmp_path, kind):
    a = photo()
    h, w = a.shape[:2]

    def build(pdf):
        base = dict(Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image, Width=w, Height=h, BitsPerComponent=8,
                    ColorSpace=pikepdf.Name.DeviceCMYK)
        if kind.startswith("jpeg"):
            buf = io.BytesIO()
            Image.fromarray(a if kind == "jpeg_inverted" else 255 - a, mode="CMYK").save(buf, "JPEG", quality=95, subsampling=0)
            extra = {"Decode": pikepdf.Array([1, 0] * 4)} if kind == "jpeg_inverted" else {}
            img = pikepdf.Stream(pdf, buf.getvalue(), pikepdf.Dictionary(**base, **extra, Filter=pikepdf.Name.DCTDecode))
        elif kind == "indexed":
            table = photo((16, 16)).reshape(-1, 4)
            cs = pikepdf.Array([pikepdf.Name.Indexed, pikepdf.Name.DeviceCMYK, 255, pikepdf.String(table.tobytes())])
            idx = np.repeat(np.repeat(np.arange(256, dtype=np.uint8).reshape(16, 16), 10, 0), 10, 1)
            img = pikepdf.Stream(pdf, idx.tobytes(), pikepdf.Dictionary(**{**base, "Width": 160, "Height": 160, "ColorSpace": cs}))
        else:
            cs = pikepdf.Name.DeviceCMYK
            if kind == "icc":
                from PIL import ImageCms  # noqa: F401
                import ghostscript_engine
                icc = next(iter(Path(ghostscript_engine.__file__).parent.rglob("*cmyk*.icc")), None) or next(
                    (p for p in Path("/usr/share").rglob("default_cmyk.icc")), None)
                if icc is None:
                    pytest.skip("no CMYK profile on this machine")
                prof = pdf.make_stream(Path(icc).read_bytes())
                prof.N = 4
                cs = pikepdf.Array([pikepdf.Name.ICCBased, prof])
            img = pikepdf.Stream(pdf, a.tobytes(), pikepdf.Dictionary(**{**base, "ColorSpace": cs}))
        return pikepdf.Dictionary(XObject=pikepdf.Dictionary(P=img))

    src = one_page(tmp_path / f"{kind}.pdf", "q 360 0 0 240 36 200 cm /P Do Q", build=build)
    assert peak(src) > 260
    out, n = lowered(tmp_path, src)
    assert n == 1
    assert (ink(out).sum(-1) > 612).mean() < 0.0005                         # no real share of dots over 240%
    before, after = ink(src).astype(float), ink(out).astype(float)
    kept = before.sum(-1) < 580
    assert np.abs(before - after)[kept].mean() < 2.5                        # colors inside the limit look the same
    assert (after[..., 3] >= before[..., 3] - 6).all() or (after[..., 3] - before[..., 3]).mean() > -1     # never less black


def test_blends_patterns_and_grouped_art_come_down_too(tmp_path):
    def build(pdf):
        rich = pikepdf.Array([0.75, 0.68, 0.67, 0.9])
        blend = pikepdf.Dictionary(FunctionType=2, Domain=pikepdf.Array([0, 1]), N=1, C0=rich, C1=pikepdf.Array([0, 0, 0, 0]))
        shading = pikepdf.Dictionary(ShadingType=2, ColorSpace=pikepdf.Name.DeviceCMYK, Function=blend,
                                     Coords=pikepdf.Array([0, 0, 200, 0]), Extend=pikepdf.Array([True, True]))
        group = pdf.make_stream(f"{RICH} k 0 0 150 100 re f".encode())
        group.stream_dict = pikepdf.Dictionary(Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Form,
                                               BBox=pikepdf.Array([0, 0, 150, 100]))
        tile = pdf.make_stream(f"/DeviceCMYK cs {RICH} sc 0 0 20 20 re f".encode())
        tile.stream_dict = pikepdf.Dictionary(Type=pikepdf.Name.Pattern, PatternType=1, PaintType=1, TilingType=1,
                                              BBox=pikepdf.Array([0, 0, 20, 20]), XStep=20, YStep=20,
                                              Resources=pikepdf.Dictionary())
        return pikepdf.Dictionary(Shading=pikepdf.Dictionary(S=pdf.make_indirect(shading)), XObject=pikepdf.Dictionary(G=group),
                                  Pattern=pikepdf.Dictionary(T=tile))
    src = one_page(tmp_path / "s.pdf",
                   "q 0 400 300 200 re W n /S sh Q q 1 0 0 1 50 250 cm /G Do Q /Pattern cs /T scn 50 50 200 100 re f", build=build)
    assert peak(src) > 290
    out, n = lowered(tmp_path, src)
    assert n == 3 and peak(out) <= 240.5


def test_a_deep_blue_stays_blue(tmp_path):
    from ink_limit import lower_ink
    navy = np.array([[1.0, 0.97, 0.38, 0.45]], dtype=np.float32)            # 280%
    c, m, y, k = lower_ink(navy, 239)[0]
    assert c + m + y + k <= 2.3901
    assert c - y > 0.55 and m - y > 0.5                                     # the blue part is still there
    assert k > 0.6                                                          # ...and it's as dark as it was
    # random colors: never over the target, never less black, colors inside the limit untouched
    a = np.random.default_rng(1).random((400_000, 4), dtype=np.float32)
    b = lower_ink(a, 239)
    inside = a.sum(-1) <= 2.39
    assert b.sum(-1).max() <= 2.3901 and b.min() >= 0 and b.max() <= 1
    assert (b[inside] == a[inside]).all() and (b[:, 3] >= a[:, 3] - 1e-6).all()


def test_a_book_inside_the_limit_is_left_alone(tmp_path):
    src = one_page(tmp_path / "ok.pdf", f"{INSIDE} k 50 100 300 200 re f")
    assert lowered(tmp_path, src) == (None, 0)
    assert fp._within_ink_limit(src, 240) == (src, [])


def test_a_color_book_exports_inside_the_limit(tmp_path):
    from reportlab.pdfgen import canvas
    src = str(tmp_path / "book.pdf")
    c = canvas.Canvas(src, pagesize=(W, H))
    for i in range(6):
        c.setFillColorCMYK(0.75, 0.68, 0.67, 0.9)
        if i % 2 == 0:
            c.rect(60, 200, 300, 300, fill=1, stroke=0)
        c.setFillColorRGB(0.8, 0.1, 0.1)                                    # a screen color, so the real converter runs
        c.rect(60, 60, 100, 60, fill=1, stroke=0)
        c.showPage()
    c.save()
    out = str(tmp_path / "out.pdf")
    result = fp.build_interior_pdf_x1a(src, out, 6, 9, 0.125, title="T")
    assert fp.check_final_pdf_ink_coverage(out, "ingramspark", "IngramSpark") is None
    assert result["print_conversion"]["ink_lowered_on_pages"] == [1, 3, 5]
    lulu = str(tmp_path / "lulu.pdf")
    fp.build_interior_pdf_x1a(src, lulu, 6, 9, 0.125, title="T", ink_limit=270)
    assert 240 < peak(lulu) <= 270.5                                        # each printer gets its own limit


def test_trouble_lowering_the_ink_never_stops_an_export(tmp_path, monkeypatch):
    import ink_limit
    src = one_page(tmp_path / "x.pdf", f"{RICH} k 50 100 300 200 re f")

    def broken(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(ink_limit, "limit_pdf_ink", broken)
    assert fp._within_ink_limit(src, 240) == (src, [])
