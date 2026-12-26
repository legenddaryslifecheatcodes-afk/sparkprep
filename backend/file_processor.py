"""File processing engine: DPI detection, CMYK conversion, PDF/X-1a export."""
import io
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import numpy as np
from PIL import Image, ImageCms
from reportlab import rl_config
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch
from pypdf import PdfReader, PdfWriter, Transformation

# Embed images as raw binary streams, not ASCII85 text. ReportLab's ASCII85 encoder runs in pure Python when its
# optional C accelerator isn't installed (it isn't, locally or on Render): measured 115 of 123 seconds to export a
# 21 MP cover. Binary streams are standard PDF (PDF/X-1a included), 25% smaller, and the image data is identical.
rl_config.useA85 = 0
import pikepdf

from print_specs import COLOR_PROFILES, DEFAULT_COLOR_PROFILE, calculate_full_cover_dimensions
from pdfx_validator import MIN_BODY_BLOCK_CHARS

# Enable large images
Image.MAX_IMAGE_PIXELS = None


def analyze_file(file_path: str) -> dict:
    """Analyze a file and return metadata: format, dimensions, DPI, color mode."""
    result = {
        "file_size_bytes": os.path.getsize(file_path),
        "format": None,
        "width_px": None,
        "height_px": None,
        "dpi_x": None,
        "dpi_y": None,
        "color_mode": None,
        "has_transparency": False,
        "is_pdf": False,
        "pdf_pages": None,
    }
    ext = Path(file_path).suffix.lower()

    if ext == ".pdf":
        result["is_pdf"] = True
        result["format"] = "PDF"
        try:
            reader = PdfReader(file_path)
            result["pdf_pages"] = len(reader.pages)
            page = reader.pages[0]
            box = page.mediabox
            # PDF units are points (72 pt = 1 inch)
            result["width_px"] = float(box.width)
            result["height_px"] = float(box.height)
            result["dpi_x"] = 72
            result["dpi_y"] = 72
            result["color_mode"] = "PDF"
        except Exception as e:
            result["error"] = str(e)
        return result

    try:
        with Image.open(file_path) as img:
            result["format"] = img.format
            result["width_px"] = img.width
            result["height_px"] = img.height
            dpi = img.info.get("dpi", (72, 72))
            result["dpi_x"] = int(dpi[0]) if dpi else 72
            result["dpi_y"] = int(dpi[1]) if dpi else 72
            result["color_mode"] = img.mode
            result["has_transparency"] = img.mode in ("RGBA", "LA") or (
                img.mode == "P" and "transparency" in img.info
            )
    except Exception as e:
        result["error"] = str(e)
    return result


def compute_effective_dpi(width_px: int, height_px: int, target_w_inches: float, target_h_inches: float) -> dict:
    """Compute effective DPI when image is scaled to target dimensions."""
    if target_w_inches <= 0 or target_h_inches <= 0:
        return {"dpi_x": 0, "dpi_y": 0, "status": "error"}
    dpi_x = width_px / target_w_inches
    dpi_y = height_px / target_h_inches
    # Judged on the same 1-decimal value the customer is shown: a file built at
    # exactly 300 DPI can land a hair under (20.4375" x 300 = 6131.25 -> 6131px
    # = 299.99 DPI) and must not read "300.0 DPI" next to a "too soft" warning.
    effective = round(min(dpi_x, dpi_y), 1)
    if effective >= 300:
        status = "pass"
    elif effective >= 200:
        status = "warning"
    else:
        status = "fail"
    return {
        "dpi_x": round(dpi_x, 1),
        "dpi_y": round(dpi_y, 1),
        "effective_dpi": round(effective, 1),
        "status": status,
    }


def rgb_array_to_cmyk_array(rgb: np.ndarray) -> np.ndarray:
    """Correct RGB -> CMYK conversion with real K-channel (black ink)
    extraction, vectorized over a full image array (H, W, 3) uint8 -> (H, W, 4) uint8.

    PIL's own `Image.convert("CMYK")` does NOT do this -- it hard-codes K=0
    for every pixel and encodes black as C=255,M=255,Y=255 instead (verified
    directly: RGB (0,0,0) -> CMYK (255,255,255,0)). That's not a cosmetic
    difference -- it means every dark/black pixel in every file this app
    auto-converts comes out at ~300% total ink coverage (three full-strength
    inks stacked) instead of ~100% (single K channel), which is both a real
    print defect (oversaturation: slow drying, dot gain, show-through, ink
    that never fully dries on some stocks) and exactly what IngramSpark's
    and Lulu's own rich-black/TAC rules exist to prevent -- their "recommended
    rich black" (60/40/40/100) is nowhere near this. Using standard K
    extraction (K = 1 - max(R,G,B), then removing that much from each of
    C/M/Y) fixes both: black actually prints as black ink, and a normal
    image no longer sits at 2-3x the ink density it should.

    Not a full ICC-managed transform (this app deliberately doesn't bundle
    licensed CMYK ICC profiles -- see print_specs.COLOR_PROFILES) -- this is
    the standard naive-but-correct formula every simple CMYK converter uses
    absent a real profile, and it's what actually matches "black prints as
    100% K" instead of a stacked-ink fake.
    """
    # With M = max(R, G, B): K = 255 - M, and C = (M - R) / M * 255 (likewise M', Y) -- the same formula as
    # K = 1 - max(r,g,b), C = (1 - r - K) / (1 - K), restated. Computed in exact integers with round-half-up:
    # floor(((M - R) * 510 + M) / (2M)). Exhaustively checked over all 16.7M RGB colours: identical to the old
    # float64 version except 0.84% of colours that sit exactly on a .5 rounding tie, where float64 error
    # sometimes rounded down -- those now round correctly, 1/255 apart. 2-3x faster, no float temporaries.
    rgb32 = rgb.astype(np.int32)
    mx = rgb32.max(axis=-1, keepdims=True)
    safe = np.maximum(mx, 1)  # pure black (M = 0) -> C = M' = Y = 0, K = 255
    cmy = np.where(mx > 0, ((mx - rgb32) * 510 + safe) // (2 * safe), 0)
    out = np.empty(rgb.shape[:-1] + (4,), dtype=np.uint8)
    out[..., :3] = cmy
    out[..., 3] = 255 - mx[..., 0]
    return out


# Total (ink) Area Coverage -- the sum of all four CMYK channel percentages
# at a given point. Printed too high, ink oversaturates: slow drying, dot
# gain, show-through, and visible loss of detail in dark areas. Confirmed
# from the real guides: IngramSpark ("CMYK total value should not exceed
# 240%... Files sent with densities higher than 240% may be rejected for
# correction") and Lulu ("TAC should never exceed 270%"). No confirmed
# number exists yet for KDP/B&N specifically, so they fall back to
# IngramSpark's (the more conservative of the two confirmed numbers) rather
# than guessing something looser.
TAC_THRESHOLD_DEFAULT = 240
TAC_THRESHOLD_BY_PLATFORM = {"lulu": 270}
# A handful of stray pixels over the line (JPEG ringing, anti-aliased edge
# pixels) isn't a real print problem -- only flag when a meaningful share of
# the actual image is affected.
_TAC_MIN_AFFECTED_FRACTION = 0.005
_TAC_SAMPLE_MAX_DIM = 1200  # downsample before the ink-coverage scan; doesn't need full resolution


def clamp_total_ink_coverage(cmyk: np.ndarray, limit_percent: float = TAC_THRESHOLD_DEFAULT) -> np.ndarray:
    """Scales down C/M/Y (never K) wherever a pixel's total ink coverage
    exceeds limit_percent, so files coming out of convert_to_cmyk() satisfy
    the distributor's TAC ceiling by construction instead of merely being
    flagged for it afterward by check_total_ink_coverage().

    K is left untouched even when it alone pushes a pixel over the limit --
    a single solid ink channel doesn't compound the wet-ink/dot-gain problem
    the TAC limit exists to prevent the way multiple stacked full-strength
    inks do, and reducing K would visibly wash out real blacks. Operates on
    a uint8 (H, W, 4) array (255 = 100% ink), matching
    rgb_array_to_cmyk_array's output.
    """
    # float32 is plenty for 8-bit ink values and ~3-10x faster than float64 here. Checked against the float64
    # version on all 16.7M RGB-derived colours (0 differences at 240% and 270%) and 16.7M random CMYK values
    # (<=0.001% differ, by 1/255); in every case no pixel is left over the limit with C/M/Y still present.
    cmyk_f = cmyk.astype(np.float32)
    c, m, y, k = cmyk_f[..., 0], cmyk_f[..., 1], cmyk_f[..., 2], cmyk_f[..., 3]
    limit_255 = np.float32(limit_percent / 100.0 * 255.0)
    cmy_sum = c + m + y
    total = cmy_sum + k
    over = total > limit_255
    if not np.any(over):
        return cmyk

    # Target a hair under the limit (not exactly at it) and floor rather
    # than round when converting back to uint8 -- rounding to nearest was
    # landing most clamped pixels a fraction of a percent OVER the limit
    # (e.g. 240.4% for a 240% target), which check_total_ink_coverage's own
    # strict `> threshold` comparison then flagged right back -- so Auto-Fix
    # looked like it hadn't done anything even though it had visibly reduced
    # ink from ~264% down to ~240%.
    safety_margin_255 = 0.5  # ~0.2%, absorbs float rounding, invisible in print
    target_255 = limit_255 - safety_margin_255
    excess = total - target_255
    # scale = (target - k) / cmy_sum, algebraically simplified to avoid a
    # separate target-k term; clipped to [0, 1] so a pixel whose K channel
    # alone already exceeds the target just zeroes out C/M/Y rather than
    # going negative.
    scale = np.clip((cmy_sum - excess) / np.maximum(cmy_sum, 1e-6), 0.0, 1.0)
    c = np.where(over, c * scale, c)
    m = np.where(over, m * scale, m)
    y = np.where(over, y * scale, y)
    out = np.stack([c, m, y, k], axis=-1)
    return np.clip(out, 0, 255).astype(np.uint8)  # floor, never round up past the target


def autofix_cover_safe_margin(input_path: str, output_path: str, worst_margin_in: float,
                               img_w_in: float, img_h_in: float,
                               target_margin_in: float = 0.27) -> dict:
    """Pulls near-edge cover content inward so text that OCR flagged as too
    close to the trim edge (check_cover_safety_margins' cover_safety_margin
    finding) lands back inside the recommended safe margin, without
    cropping anything or changing the cover's overall dimensions.

    Approach: uniformly scale the whole flat cover inward about its center
    by just enough to move the worst-case violation out to target_margin_in,
    then edge-extend (replicate the outermost pixels) back out to the
    original canvas size. This is the standard prepress trick for this
    exact problem -- imperceptible on photographic/background art at the
    small scale factors involved, and it moves every element (not just the
    flagged word) inward together, so nothing gets re-cropped or distorted.
    Only handles flat raster cover images; PDF covers use the Ghostscript
    PDF/X-1a path instead, since rescaling arbitrary flattened PDF content
    would mean rasterizing away vector text and embedded fonts -- a much
    bigger tradeoff than an image resample, and not attempted here.
    """
    half_short_axis_in = min(img_w_in, img_h_in) / 2.0
    # Solve s such that a point currently at distance (D - m) from center
    # lands at distance (D - target) after scaling: s = (D - target) / (D - m).
    denom = half_short_axis_in - worst_margin_in
    scale = (half_short_axis_in - target_margin_in) / denom if denom > 1e-6 else 1.0
    scale = float(np.clip(scale, 0.90, 1.0))

    with Image.open(input_path) as img:
        mode = img.mode
        w, h = img.size
        new_w = max(1, round(w * scale))
        new_h = max(1, round(h * scale))
        scaled = img.resize((new_w, new_h), Image.LANCZOS)
        arr = np.array(scaled)
        pad_left = (w - new_w) // 2
        pad_right = w - new_w - pad_left
        pad_top = (h - new_h) // 2
        pad_bottom = h - new_h - pad_top
        pad_width = ((pad_top, pad_bottom), (pad_left, pad_right)) + (((0, 0),) if arr.ndim == 3 else ())
        padded = np.pad(arr, pad_width, mode="edge")
        Image.fromarray(padded, mode=mode).save(output_path)

    return {
        "output_path": output_path,
        "scale_factor": round(scale, 4),
        "worst_margin_before_in": round(worst_margin_in, 3),
        "target_margin_in": target_margin_in,
    }


def autofix_pdf_cover_safe_margin(input_path: str, output_path: str, worst_margin_in: float,
                                   target_margin_in: float = 0.27, background_dpi: int = 300) -> dict:
    """The PDF-cover version of autofix_cover_safe_margin (2026-11-24).

    Same idea -- shrink the whole cover a little about its centre so text near
    the trim moves inside the safe margin, then fill the thin strip left at the
    outer edge -- but without turning the cover's text into pixels:
      * underneath: a 300 DPI picture of the SHRUNK page, its edge pixels
        extended out to the full page (fills only the thin outer strip),
      * on top: the original page itself, shrunk and centred, still vector --
        every font and line stays sharp and embedded.
    The page size never changes.
    """
    import fitz
    src = fitz.open(input_path)
    try:
        page = src[0]
        w_pt, h_pt = page.rect.width, page.rect.height
        half_short_in = min(w_pt, h_pt) / 72.0 / 2.0
        denom = half_short_in - worst_margin_in
        scale = (half_short_in - target_margin_in) / denom if denom > 1e-6 else 1.0
        scale = float(np.clip(scale, 0.90, 1.0))

        pix = page.get_pixmap(dpi=background_dpi, colorspace=fitz.csRGB, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        w, h = img.size
        new_w, new_h = max(1, round(w * scale)), max(1, round(h * scale))
        arr = np.array(img.resize((new_w, new_h), Image.LANCZOS))
        pl, pt_ = (w - new_w) // 2, (h - new_h) // 2
        arr = np.pad(arr, ((pt_, h - new_h - pt_), (pl, w - new_w - pl), (0, 0)), mode="edge")
        buf = io.BytesIO()
        Image.fromarray(arr).save(buf, format="PNG")

        out = fitz.open()
        new_page = out.new_page(width=w_pt, height=h_pt)
        new_page.insert_image(new_page.rect, stream=buf.getvalue())
        sw, sh = w_pt * scale, h_pt * scale
        target = fitz.Rect((w_pt - sw) / 2, (h_pt - sh) / 2, (w_pt + sw) / 2, (h_pt + sh) / 2)
        new_page.show_pdf_page(target, src, 0)
        out.save(output_path, deflate=True, garbage=3)
        out.close()
    finally:
        src.close()
    return {"output_path": output_path, "scale_factor": round(scale, 4),
            "worst_margin_before_in": round(worst_margin_in, 3), "target_margin_in": target_margin_in,
            "vector_kept": True}


def autofix_spine_text_margin(input_path: str, output_path: str, worst_margin_in: float,
                              img_w_in: float, img_h_in: float,
                              spine_x_in: float, spine_w_in: float,
                              target_margin_in: float) -> dict:
    """Pulls spine text that OCR flagged as too close to (or across) the spine's own fold
    lines (check_cover_safety_margins' cover_spine_text_margin finding) back inside the
    required clearance, without touching the front or back panels.

    Same prepress trick as autofix_cover_safe_margin -- scale inward about a center point,
    then edge-extend back to the original size -- but confined to just the spine's own
    horizontal band instead of the whole cover: this problem is spine-local (a page-count/
    spine-width sizing issue), so shrinking the whole cover around it would needlessly
    re-shrink the front/back panels and could re-open an outer-margin fix already applied
    to them earlier in the same Auto-Fix pass.
    """
    half_band_in = spine_w_in / 2.0
    # Same derivation as autofix_cover_safe_margin, one-dimensional and about the spine
    # band's own center rather than the whole canvas's.
    denom = half_band_in - worst_margin_in
    scale = (half_band_in - target_margin_in) / denom if denom > 1e-6 else 1.0
    scale = float(np.clip(scale, 0.5, 1.0))

    with Image.open(input_path) as img:
        mode = img.mode
        w, h = img.size
        px_per_in = w / img_w_in
        band_x0 = max(0, round(spine_x_in * px_per_in))
        band_x1 = min(w, band_x0 + max(2, round(spine_w_in * px_per_in)))
        band_w = max(2, band_x1 - band_x0)
        band_x0 = band_x1 - band_w

        arr = np.array(img)
        band = np.ascontiguousarray(arr[:, band_x0:band_x1])
        new_band_w = max(1, round(band_w * scale))
        scaled_band = np.array(Image.fromarray(band, mode=mode).resize((new_band_w, h), Image.LANCZOS))

        pad_left = (band_w - new_band_w) // 2
        pad_right = band_w - new_band_w - pad_left
        pad_width = ((0, 0), (pad_left, pad_right)) + (((0, 0),) if scaled_band.ndim == 3 else ())
        arr[:, band_x0:band_x1] = np.pad(scaled_band, pad_width, mode="edge")
        Image.fromarray(arr, mode=mode).save(output_path)

    return {
        "output_path": output_path,
        "scale_factor": round(scale, 4),
        "worst_margin_before_in": round(worst_margin_in, 3),
        "target_margin_in": target_margin_in,
        "band_px": [band_x0, band_x1],
    }


def autofix_interior_safety_margins(input_path: str, output_path: str,
                                     trim_w_in: float, trim_h_in: float,
                                     target_margin_in: float = 0.6) -> dict:
    """Fits and recenters an interior PDF's real content into the ordered trim
    size, resolving both pdfx_validator's interior_page_size_mismatch and
    interior_safety_margin findings in one pass.

    Unlike a flattened cover (no text layer, so the only way to move content
    is to resample pixels), an interior PDF is a real vector/text document --
    moving it is a graphics-state transform on the existing content stream
    (`cm` scale+translate), which pypdf's Transformation applies losslessly.
    No rasterizing, no re-flowing text, no font loss: every glyph and line
    stays exactly as authored, just uniformly scaled and shifted.

    Approach: read each page's real body-text bounding box (PyMuPDF, same
    MIN_BODY_BLOCK_CHARS filter pdfx_validator's check uses, so furniture
    like page numbers/running heads is ignored the same way), then find the
    single largest scale factor that still keeps every page's content within
    target_margin_in of the new trim-size page once centered. That one scale
    is applied uniformly to every page -- not a per-page scale -- so body
    text stays a consistent size throughout the book the way a real print
    layout should. Pages with no detectable body text (title page, etc.)
    are still recentered onto the correct trim size, just not a factor in
    the scale calculation.
    """
    import fitz  # PyMuPDF -- see check_interior_safety_margins for why this import is local

    new_w_pt = trim_w_in * 72.0
    new_h_pt = trim_h_in * 72.0
    avail_w = new_w_pt - 2 * target_margin_in * 72.0
    avail_h = new_h_pt - 2 * target_margin_in * 72.0

    doc = fitz.open(input_path)
    try:
        per_page_geom = []
        worst_scale = None
        for page in doc:
            w0, h0 = page.rect.width, page.rect.height
            blocks = [b for b in page.get_text("blocks") if str(b[4]).strip()]
            body_blocks = [b for b in blocks if len(str(b[4]).strip()) >= MIN_BODY_BLOCK_CHARS]
            if not body_blocks:
                per_page_geom.append((w0, h0, None))
                continue
            x0 = min(b[0] for b in body_blocks)
            y0 = min(b[1] for b in body_blocks)
            x1 = max(b[2] for b in body_blocks)
            y1 = max(b[3] for b in body_blocks)
            per_page_geom.append((w0, h0, (x0, y0, x1, y1)))

            old_cx, old_cy = w0 / 2.0, h0 / 2.0
            half_w_needed = max(x1 - old_cx, old_cx - x0)
            half_h_needed = max(y1 - old_cy, old_cy - y0)
            s_w = (avail_w / 2.0) / half_w_needed if half_w_needed > 1e-6 else float("inf")
            s_h = (avail_h / 2.0) / half_h_needed if half_h_needed > 1e-6 else float("inf")
            page_scale = min(s_w, s_h)
            if worst_scale is None or page_scale < worst_scale:
                worst_scale = page_scale
    finally:
        doc.close()

    # Never enlarge by more than 15% (a page with almost no content shouldn't
    # balloon its text size) and never shrink past legibility as a sanity floor.
    scale = 1.0 if worst_scale is None else worst_scale
    scale = float(np.clip(scale, 0.4, 1.15))

    reader = PdfReader(input_path)
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        w0, h0, _ = per_page_geom[i]
        old_cx, old_cy = float(w0) / 2.0, float(h0) / 2.0
        new_cx, new_cy = new_w_pt / 2.0, new_h_pt / 2.0
        tx = new_cx - scale * old_cx
        ty = new_cy - scale * old_cy
        page.add_transformation(Transformation().scale(scale, scale).translate(tx, ty))
        page.mediabox.lower_left = (0, 0)
        page.mediabox.upper_right = (new_w_pt, new_h_pt)
        if page.cropbox:
            page.cropbox.lower_left = (0, 0)
            page.cropbox.upper_right = (new_w_pt, new_h_pt)
        writer.add_page(page)
    with open(output_path, "wb") as f:
        writer.write(f)

    return {
        "output_path": output_path,
        "scale_factor": round(scale, 4),
        "trim_in": [trim_w_in, trim_h_in],
        "target_margin_in": target_margin_in,
    }


def _pages_over_ink_limit(file_path: str, threshold: float, max_pages: Optional[int] = None) -> tuple:
    """([page numbers with a real share of their dots over the limit], the most ink seen on them, in percent)."""
    import fitz
    over_pages, worst = [], 0.0
    doc = fitz.open(file_path)
    try:
        for i, page in enumerate(doc):
            if max_pages is not None and i >= max_pages:
                break
            zoom = min(1.0, _TAC_SAMPLE_MAX_DIM / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csCMYK, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 4)
            totals = arr.astype(np.int32).sum(axis=-1)
            if (totals * 100 > threshold * 255).sum() / max(totals.size, 1) >= _TAC_MIN_AFFECTED_FRACTION:
                over_pages.append(i + 1)
                worst = max(worst, int(totals.max()) / 255.0 * 100.0)
    finally:
        doc.close()
    return over_pages, worst


def check_final_pdf_ink_coverage(file_path: str, platform: str, platform_name: str,
                                 max_pages: Optional[int] = None) -> Optional[dict]:
    """Ink coverage of a FINAL (already CMYK) print PDF, measured on every page (up to max_pages) from its
    real CMYK ink -- used by the SparkPrep Certified check. (check_total_ink_coverage looks at page 1 of a
    PDF through an RGB preview, which is right for a source file but not for certifying a final one.)"""
    threshold = TAC_THRESHOLD_BY_PLATFORM.get(platform, TAC_THRESHOLD_DEFAULT)
    try:
        over_pages, worst = _pages_over_ink_limit(file_path, threshold, max_pages)
    except Exception:
        return None
    if not over_pages:
        return None
    from pdfx_validator import _finding
    return _finding(
        id="total_ink_coverage", severity="warning",
        title=f"Ink coverage over {threshold}% on page{'s' if len(over_pages) > 1 else ''} {', '.join(map(str, over_pages[:10]))}",
        why_it_fails=(f"{platform_name}'s limit is {threshold}% total ink; these pages reach about {round(worst)}%. "
                      "Heavy ink can dry slowly, show through the page, or lose detail in dark areas."),
        publisher_rule=f"{platform_name} — total ink coverage at or under {threshold}%",
        pinpoint={"pages_affected": over_pages[:50]},
    )


def check_total_ink_coverage(file_path: str, is_pdf: bool, platform: str, platform_name: str) -> Optional[dict]:
    """Checks whether a meaningful share of a cover or interior page's real
    CMYK ink coverage exceeds the distributor's rich-black/TAC ceiling.

    For an already-CMYK file, actual channel values are read directly. For
    RGB/other modes, this simulates the SAME conversion SparkPrep's own
    Auto-Fix uses (rgb_array_to_cmyk_array, with real K-channel extraction)
    so the check reflects what will actually happen to this file's ink
    coverage, not PIL's naive convert("CMYK") (which would report every
    dark pixel as ~300% and make this check fire constantly and
    meaninglessly -- exactly the bug that convert_to_cmyk itself used to
    have, fixed alongside this check rather than measured against).
    """
    try:
        import numpy as np
        from PIL import Image

        if is_pdf:
            import fitz
            doc = fitz.open(file_path)
            try:
                page = doc[0]
                zoom = min(1.0, _TAC_SAMPLE_MAX_DIM / max(page.rect.width, page.rect.height))
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csRGB, alpha=False)
                rgb_arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
                cmyk_arr = rgb_array_to_cmyk_array(rgb_arr)
            finally:
                doc.close()
        else:
            img = Image.open(file_path)
            if img.mode == "CMYK":
                # A file that is ALREADY CMYK (an Auto-Fix output being verified) is measured
                # EXACTLY: every real pixel, in row bands, no shrinking. Shrinking rounds each
                # ink channel to a whole number, and on a file whose pixels sit right at the
                # limit that rounding noise (up to ~+1.6%) made a correctly clamped file look
                # "still over 240%" -- so Auto-Fix could never verify its own fix.
                full = np.asarray(img)
                rows = max(1, _CMYK_BAND_PIXELS // max(full.shape[1], 1))
                exact_totals = [full[y0:y0 + rows].sum(axis=-1, dtype=np.int32) for y0 in range(0, full.shape[0], rows)]
                cmyk_arr = None
            else:
                if img.mode in ("RGBA", "LA"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    bg.paste(img, mask=img.split()[-1])
                    img = bg
                elif img.mode != "RGB":
                    img = img.convert("RGB")
                # BOX (plain averaging), not PIL's default bicubic: bicubic overshoots at
                # hard edges (white text on a dark bar), inventing pixels over the limit
                # that don't exist in the real file -- which made a correctly clamped
                # file look "still over 240%" and stopped Auto-Fix from ever verifying.
                img.thumbnail((_TAC_SAMPLE_MAX_DIM, _TAC_SAMPLE_MAX_DIM), resample=Image.Resampling.BOX)
                cmyk_arr = rgb_array_to_cmyk_array(np.array(img))
    except Exception:
        return None  # unreadable/unsupported file -- other checks already cover that

    threshold = TAC_THRESHOLD_BY_PLATFORM.get(platform, TAC_THRESHOLD_DEFAULT)
    if cmyk_arr is None:      # exact full-resolution path (already-CMYK file)
        totals = exact_totals
    else:                     # sampled path (RGB sources / PDFs): one small array
        totals = [cmyk_arr.astype(np.int32).sum(axis=-1)]
    # Integer comparison (total_units/255*100 > threshold  <=>  total_units*100 > threshold*255): no
    # float noise, so a pixel at exactly the limit is never reported as over it.
    n_pixels = sum(t.size for t in totals)
    n_over = sum(int((t * 100 > threshold * 255).sum()) for t in totals)
    affected_fraction = n_over / max(n_pixels, 1)
    if affected_fraction < _TAC_MIN_AFFECTED_FRACTION:
        return None

    worst_tac = max(int(t.max()) for t in totals) / 255.0 * 100.0
    from pdfx_validator import _finding
    return _finding(
        id="total_ink_coverage",
        severity="warning",
        title=f"Ink coverage runs up to {round(worst_tac)}% in places (limit {threshold}%)",
        why_it_fails=(
            f"About {round(affected_fraction * 100, 1)}% of this file's area exceeds {threshold}% total ink "
            f"coverage (peaking around {round(worst_tac)}%). {platform_name} recommends a rich black of "
            "60% Cyan / 40% Magenta / 40% Yellow / 100% Black rather than stacking full-strength inks -- "
            "oversaturated ink can print slow-drying, show through the page, or lose fine detail in dark areas. "
            "This may still print without being rejected, but is worth checking against a real proof."
        ),
        publisher_rule=f"{platform_name} — total CMYK ink coverage should not exceed {threshold}%",
        pinpoint={"affected_fraction": round(affected_fraction, 4), "worst_tac_percent": round(worst_tac), "threshold_percent": threshold},
        fix_steps=[
            "SparkPrep's Auto-Fix now clamps ink coverage to this limit automatically during CMYK conversion -- just run Auto-Fix again.",
            "If you're fixing this in your own design tool instead: avoid building black from 100% C+M+Y+K stacked together -- use a single rich-black formula instead (e.g. 60/40/40/100).",
        ],
        fix_tools=["SparkPrep Auto-Fix", "Adobe Photoshop", "Adobe Illustrator"],
        one_click_fix=True,
    )


_CMYK_BAND_PIXELS = int(os.environ.get("SPARKPREP_CMYK_BAND_PIXELS", 1_000_000))  # pixels per band: working set stays ~100 MB whatever the image size (env override only for testing)


def _cmyk_in_bands(arr: np.ndarray, tac_limit: float, from_rgb: bool) -> np.ndarray:
    """RGB (or already-CMYK) uint8 array -> ink-clamped CMYK uint8 array, one horizontal band
    at a time. rgb_array_to_cmyk_array and clamp_total_ink_coverage are per-pixel, so this is
    bit-for-bit identical to running them on the whole image at once (tests prove it)."""
    h, w = arr.shape[:2]
    out = np.empty((h, w, 4), dtype=np.uint8)
    rows = max(1, _CMYK_BAND_PIXELS // max(w, 1))
    if from_rgb:
        def convert(a):
            return clamp_total_ink_coverage(rgb_array_to_cmyk_array(a), tac_limit)
    else:
        def convert(a):
            return clamp_total_ink_coverage(a, tac_limit)
    for y0 in range(0, h, rows):
        out[y0:y0 + rows] = _convert_distinct_colours(arr[y0:y0 + rows], convert)
    return out


def _convert_distinct_colours(band: np.ndarray, convert) -> np.ndarray:
    """Run a per-pixel conversion once per DISTINCT colour instead of once per pixel, then scatter the results
    back. Because `convert` is strictly per-pixel, the output is bit-for-bit what convert(band) gives -- a cover
    has millions of pixels but far fewer distinct colours, so this skips most of the float work. Falls back to
    the direct path when colours barely repeat (the sort would cost more than it saves)."""
    bh, bw, ch = band.shape
    flat = band.reshape(-1, ch).astype(np.uint32)
    packed = flat[:, 0] << 16 | flat[:, 1] << 8 | flat[:, 2]
    if ch == 4:
        packed = packed << 8 | flat[:, 3]
    # Cheap early exit for photographic art (measured ~94% distinct colours per band): a small sample already
    # shows colours barely repeat, so skip the full sort rather than pay for it and fall back anyway.
    sample = packed[:: max(1, packed.size // 20000)]
    if np.unique(sample).size > 0.6 * sample.size:
        return convert(band)
    uniq, inverse = np.unique(packed, return_inverse=True)
    if uniq.size > 0.6 * packed.size:
        return convert(band)
    if ch == 4:
        colours = np.stack([uniq >> 24, (uniq >> 16) & 255, (uniq >> 8) & 255, uniq & 255], axis=-1)
    else:
        colours = np.stack([uniq >> 16, (uniq >> 8) & 255, uniq & 255], axis=-1)
    converted = convert(colours.astype(np.uint8)[:, None, :])[:, 0, :]
    return converted[inverse.reshape(-1)].reshape(bh, bw, 4)


def convert_to_cmyk(input_path: str, output_path: str, target_dpi: int = 300,
                     tac_limit: float = TAC_THRESHOLD_DEFAULT) -> dict:
    """Convert image to CMYK color space at target DPI, flatten transparency,
    and clamp total ink coverage to tac_limit (see clamp_total_ink_coverage)
    so the output satisfies the distributor's TAC ceiling by construction."""
    with Image.open(input_path) as img:
        original_mode = img.mode
        # Flatten transparency onto white
        if img.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        elif img.mode == "P":
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
        # Convert RGB to CMYK with real K-channel extraction -- see
        # rgb_array_to_cmyk_array's docstring for why PIL's own .convert("CMYK")
        # is unsafe to use here (it fakes black with 300% stacked ink).
        # Both steps below are strictly per-pixel, so they run in horizontal bands
        # (see _cmyk_in_bands) -- identical output, but peak memory stays small instead
        # of needing several full-image float64 copies (~1.5 GB for a 10.6 MP cover,
        # which is most of a 2 GB server).
        if img.mode == "RGB":
            cmyk_arr = _cmyk_in_bands(np.array(img), tac_limit, from_rgb=True)
        elif img.mode != "CMYK":
            img = img.convert("CMYK")
            cmyk_arr = _cmyk_in_bands(np.array(img), tac_limit, from_rgb=False)
        else:
            cmyk_arr = _cmyk_in_bands(np.array(img), tac_limit, from_rgb=False)
        img = Image.fromarray(cmyk_arr, mode="CMYK")
        # Save as TIFF with 300 DPI (CMYK support)
        img.save(output_path, format="TIFF", dpi=(target_dpi, target_dpi), compression="tiff_lzw")
        return {
            "original_mode": original_mode,
            "final_mode": "CMYK",
            "dpi": target_dpi,
            "output_path": output_path,
            "flattened": True,
            "tac_limit_applied": tac_limit,
        }


def _shift_interior_pages_for_asymmetric_bleed(source_pdf_path: str, intermediate_path: str,
                                                trim_w: float, trim_h: float, bleed: float) -> None:
    """Real interior print bleed is NOT symmetric: per IngramSpark's own File Creation Guide,
    "Bleed should be added...on the top, bottom and outside edges of the interior pages only.
    Bleed should not be added to the bind/gutter side." (KDP's guide states the same rule.)

    Before this existed, build_interior_pdf_x1a only re-declared each page's MediaBox/TrimBox to
    be (trim + bleed*2) on every side WITHOUT moving the page's actual content -- so the real
    content stayed flush against the page's own original (0,0) corner while the declared TrimBox
    was centered `bleed` inches inward on every side. Proven empirically (render the exported
    file and locate a known marker): the declared TrimBox did not correspond to where the content
    actually was, off by exactly `bleed` in both axes. A distributor trimming to that TrimBox
    would cut into real content on the bottom/left of every page and leave a spurious blank strip
    on the top/right -- exactly the "extends outside the safety area" / "not centered" rejection
    pattern this app exists to prevent, and it affected every interior export.

    Fix: each page keeps its EXISTING trim-sized content untouched (autofix_interior_safety_margins
    already fit and centered it onto exactly trim_w x trim_h) and is shifted, via a lossless
    content-stream translation (same technique as autofix_interior_safety_margins -- no
    rasterizing, no re-flowed text), to sit flush against its own gutter edge, with bleed-width
    blank margin added on the outer edge and both the top and bottom. Page 1 is the right-hand
    (recto) page in standard book convention, so odd page numbers have their gutter on the LEFT
    and even page numbers have their gutter on the RIGHT -- alternating every page, same as a
    real printed book. The new bleed margin is intentionally left blank (matches the page's own
    background, plain white for the vast majority of real interiors) rather than attempting to
    synthesize extended background art, which would require rasterizing -- a genuinely different,
    harder problem this vector-preserving pipeline doesn't attempt; a page with real full-bleed
    background art needs that art authored into the file already (see the docstring below).
    """
    new_w_pt = (trim_w + bleed) * 72.0
    new_h_pt = (trim_h + bleed * 2) * 72.0
    bleed_pt = bleed * 72.0

    reader = PdfReader(source_pdf_path)
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        odd_page = (i % 2 == 0)  # page index 0 = page number 1 = recto/right-hand = gutter on the LEFT
        tx = 0.0 if odd_page else bleed_pt
        page.add_transformation(Transformation().translate(tx, bleed_pt))
        page.mediabox.lower_left = (0, 0)
        page.mediabox.upper_right = (new_w_pt, new_h_pt)
        if page.cropbox:
            page.cropbox.lower_left = (0, 0)
            page.cropbox.upper_right = (new_w_pt, new_h_pt)
        writer.add_page(page)
    with open(intermediate_path, "wb") as f:
        writer.write(f)


# PDF/X-1a allows only these colour spaces (plus Indexed/Pattern built on them). Anything else -- DeviceRGB,
# ICC-based, CalRGB/CalGray, Lab -- is a "colour must be CMYK" rejection at the distributor.
_X1A_COLOUR_SPACES = {"/DeviceCMYK", "/DeviceGray", "/Separation", "/DeviceN", "/Indexed", "/Pattern"}
_RGB_OPERATORS = {pikepdf.Operator("rg"), pikepdf.Operator("RG")}
_COLOUR_SPACE_OPERATORS = {pikepdf.Operator("cs"), pikepdf.Operator("CS")}


def _colour_space_ok(cs, resources) -> bool:
    if isinstance(cs, pikepdf.Name):
        name = str(cs)
        if name in _X1A_COLOUR_SPACES:
            return True
        named = (resources.get("/ColorSpace") or {}).get(name) if resources is not None else None
        return named is not None and _colour_space_ok(named, None)
    if isinstance(cs, pikepdf.Array) and len(cs) > 0:
        family = str(cs[0])
        if family == "/Indexed" and len(cs) > 1:
            return _colour_space_ok(cs[1], resources)
        if family == "/Pattern":
            return len(cs) < 2 or _colour_space_ok(cs[1], resources)
        return family in _X1A_COLOUR_SPACES
    return False


def _has_non_cmyk_colour(container, seen: set, depth: int = 0) -> bool:
    """True the moment anything on this page (or a Form XObject it draws) paints in a colour space PDF/X-1a
    forbids: an RGB/ICC image, an `rg`/`RG` fill or stroke, or a `cs`/`CS` selecting a non-CMYK space."""
    resources = container.get("/Resources") or pikepdf.Dictionary()
    for xobj in (resources.get("/XObject") or {}).values():
        try:
            key = xobj.objgen
            if key != (0, 0) and key in seen:
                continue
            seen.add(key)
            subtype = xobj.get("/Subtype")
            if subtype == pikepdf.Name.Image:
                if xobj.get("/ImageMask", False):
                    continue
                cs = xobj.get("/ColorSpace")
                if cs is not None and not _colour_space_ok(cs, resources):
                    return True
            elif subtype == pikepdf.Name.Form and depth < 6:
                if _has_non_cmyk_colour(xobj, seen, depth + 1):
                    return True
        except Exception:
            return True                                      # unreadable object: let Ghostscript normalise it
    try:
        for op in pikepdf.parse_content_stream(container):
            if op.operator in _RGB_OPERATORS:
                return True
            if op.operator in _COLOUR_SPACE_OPERATORS and op.operands and not _colour_space_ok(op.operands[0], resources):
                return True
    except Exception:
        return True
    return False


def _gray_space_ok(cs, resources) -> bool:
    if isinstance(cs, pikepdf.Name):
        if str(cs) == "/DeviceGray":
            return True
        named = (resources.get("/ColorSpace") or {}).get(str(cs)) if resources is not None else None
        return named is not None and _gray_space_ok(named, None)
    if isinstance(cs, pikepdf.Array) and len(cs) > 1 and str(cs[0]) == "/Indexed":
        return _gray_space_ok(cs[1], resources)
    return False


def _has_non_gray_colour(container, seen: set, depth: int = 0) -> bool:
    """True the moment anything on this page (or a Form XObject it draws) uses more than black ink: RGB, a CMYK
    colour with any cyan/magenta/yellow (incl. 4-colour "rich black" text), a colour image, a shading, or an
    inline image. Used for black & white books, which are exported as true grayscale."""
    resources = container.get("/Resources") or pikepdf.Dictionary()
    for xobj in (resources.get("/XObject") or {}).values():
        try:
            key = xobj.objgen
            if key != (0, 0) and key in seen:
                continue
            seen.add(key)
            subtype = xobj.get("/Subtype")
            if subtype == pikepdf.Name.Image:
                if xobj.get("/ImageMask", False):
                    continue
                cs = xobj.get("/ColorSpace")
                if cs is None or not _gray_space_ok(cs, resources):
                    return True
            elif subtype == pikepdf.Name.Form and depth < 6:
                if _has_non_gray_colour(xobj, seen, depth + 1):
                    return True
        except Exception:
            return True
    try:
        for op in pikepdf.parse_content_stream(container):
            name = str(op.operator)
            if name in ("rg", "RG", "sh", "INLINE IMAGE"):
                return True
            if name in ("k", "K") and any(float(v) > 0 for v in op.operands[:3]):
                return True
            if name in ("cs", "CS") and op.operands and not _gray_space_ok(op.operands[0], resources):
                return True
    except Exception:
        return True
    return False


def _font_is_embedded(font) -> bool:
    if font.get("/Subtype") == pikepdf.Name("/Type3"):
        return True                                          # Type3 glyphs are drawn by the PDF itself
    descriptor = font.get("/FontDescriptor")
    if descriptor is None and font.get("/DescendantFonts"):
        descriptor = font.DescendantFonts[0].get("/FontDescriptor")
    return descriptor is not None and any(k in descriptor for k in ("/FontFile", "/FontFile2", "/FontFile3"))


def _declares_unembedded_font(pdf) -> bool:
    """A font listed in a page's resources but never embedded -- even if no text is drawn with it (PDF
    libraries such as ReportLab list a default Helvetica on every page). PDF/X-1a strictly requires only USED
    fonts be embedded, but some distributor preflights flag any listed one, so it's normalised away too."""
    def listed(container, depth=0):
        resources = container.get("/Resources") or {}
        yield from ((resources.get("/Font") or {}).values())
        for xobj in (resources.get("/XObject") or {}).values():
            if xobj.get("/Subtype") == pikepdf.Name.Form and depth < 6:
                yield from listed(xobj, depth + 1)
    for page in pdf.pages:
        for font in listed(page.obj):
            try:
                if not _font_is_embedded(font):
                    return True
            except Exception:
                return True
    return False


def print_conversion_reasons(pdf_path: str, grayscale: bool = False) -> list:
    """Why this interior can't honestly be called PDF/X-1a as-is. Empty list = already print-clean (fonts
    embedded, no live transparency, CMYK/gray colour only -- black ink only for a black & white book), so it's
    passed through untouched."""
    from pdfx_validator import check_fonts_embedded, check_transparency
    reasons = []
    with pikepdf.open(pdf_path) as pdf:
        if check_fonts_embedded(pdf, max_pages=None):
            reasons.append("fonts_not_embedded")
        elif _declares_unembedded_font(pdf):
            reasons.append("unembedded_font_listed")
        if check_transparency(pdf, max_pages=None):
            reasons.append("live_transparency")
        seen: set = set()
        if any(_has_non_cmyk_colour(page.obj, seen) for page in pdf.pages):
            reasons.append("non_cmyk_colour")
        non_gray = False
        if grayscale:
            seen = set()
            non_gray = any(_has_non_gray_colour(page.obj, seen) for page in pdf.pages)
    # Black & white book with colour in it: when Ghostscript runs anyway, that same pass makes it grayscale (no
    # extra cost). Otherwise it's already a clean CMYK file -- converting a big image-heavy one took ~9 minutes
    # -- so it's only converted when its ink really is over the limit (240%, the strictest distributor's).
    if non_gray:
        if reasons:
            reasons.append("not_grayscale")
        elif check_final_pdf_ink_coverage(pdf_path, "", "", max_pages=None):
            reasons.append("ink_over_limit")
    return reasons


GS_INTERIOR_TIMEOUT_S = 1500    # measured ~103 s locally for a 300-page, image-heavy 24.7 MB interior


def _print_ready_interior_source(source_pdf_path: str, grayscale: bool = False) -> tuple:
    """Returns (path_to_build_from, conversion_info). When the interior has unembedded fonts, live
    transparency or non-CMYK colour, Ghostscript's PDF/X pipeline embeds every font, flattens transparency and
    converts every colour to CMYK -- the parts pikepdf can't do. The result is cached beside the source
    (same project-id prefix, so deleting the project deletes it) and reused while it's newer than the source,
    so re-exports of an unchanged manuscript don't pay the conversion twice.

    Never makes an export fail that would have worked before: if Ghostscript is missing or errors, the
    original file is used exactly as it was, and the reason is reported in conversion_info.

    grayscale=True (black & white paper): anything that isn't black ink only is converted to true grayscale."""
    try:
        reasons = print_conversion_reasons(source_pdf_path, grayscale=grayscale)
    except Exception as e:
        reasons = [f"unreadable_for_check: {e.__class__.__name__}"]
    if not reasons:
        return source_pdf_path, {"converted": False, "reasons": []}

    src = Path(source_pdf_path)
    cached = src.with_name(f"{src.stem}_printready{'_gray' if grayscale else ''}.pdf")
    if cached.exists() and cached.stat().st_size > 0 and cached.stat().st_mtime >= src.stat().st_mtime:
        return str(cached), {"converted": True, "reasons": reasons, "cached": True}

    from ghostscript_engine import convert_to_pdfx1a, find_ghostscript
    if not find_ghostscript():
        return source_pdf_path, {"converted": False, "reasons": reasons, "error": "ghostscript_not_installed"}
    tmp = cached.with_name(cached.name + ".part")
    try:
        convert_to_pdfx1a(str(src), str(tmp), title=src.stem, timeout_s=GS_INTERIOR_TIMEOUT_S, grayscale=grayscale)
        os.replace(tmp, cached)
    except Exception as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        print(f"interior print conversion failed, exporting unconverted: {e}")
        return source_pdf_path, {"converted": False, "reasons": reasons, "error": str(e)[:300]}
    # One converted copy per project: a re-uploaded/re-fixed manuscript gets a new stored name, so the previous
    # version's copy (often 2-3x the source size) would otherwise sit on the 1 GB disk until the project is deleted.
    prefix = src.name[:25]
    if len(prefix) == 25 and prefix[24] == "_" and all(ch in "0123456789abcdef" for ch in prefix[:24]):
        for old in src.parent.glob(f"{prefix}*_printready*.pdf"):
            if old != cached:
                try:
                    old.unlink()
                except OSError:
                    pass
    return str(cached), {"converted": True, "reasons": reasons, "cached": False, "grayscale": grayscale}


def _within_ink_limit(pdf_path: str, limit: float) -> tuple:
    """(path_to_build_from, pages_that_were_over). A book that's already inside the limit is passed through untouched.
    Never makes an export fail: on any trouble the file is used as it was, and the final check still reports the ink."""
    try:
        over = _pages_over_ink_limit(pdf_path, limit)[0]
        if not over:
            return pdf_path, []
        src = Path(pdf_path)
        stem = src.stem if "_printready" in src.stem else f"{src.stem}_printready"      # same clean-up as that copy
        lowered = src.with_name(f"{stem}_ink{round(limit)}.pdf")
        if not (lowered.exists() and lowered.stat().st_size > 0 and lowered.stat().st_mtime >= src.stat().st_mtime):
            from ink_limit import limit_pdf_ink
            tmp = lowered.with_name(lowered.name + ".part")
            if not limit_pdf_ink(str(src), str(tmp), limit):
                return pdf_path, []
            os.replace(tmp, lowered)
        return str(lowered), over
    except Exception as e:
        print(f"lowering the ink failed, exporting as it was: {e}")
        return pdf_path, []


def build_interior_pdf_x1a(
    source_pdf_path: str,
    output_pdf_path: str,
    trim_w: float,
    trim_h: float,
    bleed: float,
    title: str = "SparkPrep Interior",
    author: str = "",
    color_profile: str = DEFAULT_COLOR_PROFILE,
    producer_name: str = "SparkPrep",
    grayscale: bool = False,
    ink_limit: Optional[float] = TAC_THRESHOLD_DEFAULT,
) -> dict:
    """Stream a multi-page manuscript PDF into a real PDF/X-1a:2001 output.

    ink_limit: the printer's total-ink limit. A color book with pages over it has just those colors brought down
    (see ink_limit.py). None leaves the ink alone.

    grayscale=True for black & white paper: the interior comes out as black ink only (see BLACK_AND_WHITE_PAPERS).

    - Preserves vector text and embedded fonts (no rasterization)
    - Sets MediaBox / TrimBox / BleedBox on every page to the correct ASYMMETRIC interior bleed
      (bleed on top/bottom/outer edge, none on the gutter edge -- see
      _shift_interior_pages_for_asymmetric_bleed's docstring for why, and for the page-parity rule)
    - Writes required PDF/X-1a document metadata:
        · /Root/GTS_PDFXVersion = 'PDF/X-1a:2001'
        · /Root/Trapped = /False
        · /Root/OutputIntents (GTS_PDFX, U.S. Web Coated SWOP v2, CGATS TR 001)
        · XMP metadata with pdfx:GTS_PDFXVersion
    """
    new_w_pt = (trim_w + bleed) * 72
    new_h_pt = (trim_h + bleed * 2) * 72
    bleed_pt = bleed * 72
    trim_w_pt = trim_w * 72
    trim_h_pt = trim_h * 72
    profile = COLOR_PROFILES.get(color_profile, COLOR_PROFILES[DEFAULT_COLOR_PROFILE])

    # Fonts / transparency / colour first (Ghostscript, only when needed), THEN the lossless bleed shift + boxes.
    build_source, print_conversion = _print_ready_interior_source(source_pdf_path, grayscale=grayscale)
    if ink_limit:
        build_source, ink_lowered = _within_ink_limit(build_source, ink_limit)
        if ink_lowered:
            print_conversion = {**print_conversion, "ink_lowered_on_pages": ink_lowered}
    shifted_path = source_pdf_path + ".bleedshift.pdf"
    _shift_interior_pages_for_asymmetric_bleed(build_source, shifted_path, trim_w, trim_h, bleed)
    try:
        with pikepdf.open(shifted_path, allow_overwriting_input=False) as src:
            page_count = len(src.pages)

            # Resize every page and set proper boxes -- TrimBox tracks the SAME per-page gutter
            # side _shift_interior_pages_for_asymmetric_bleed just shifted that page's content to.
            for i, page in enumerate(src.pages):
                odd_page = (i % 2 == 0)
                trim_left_pts = 0.0 if odd_page else bleed_pt
                trim_right_pts = trim_w_pt if odd_page else trim_w_pt + bleed_pt
                page.mediabox = [0, 0, new_w_pt, new_h_pt]
                page.trimbox = [trim_left_pts, bleed_pt, trim_right_pts, bleed_pt + trim_h_pt]
                page.bleedbox = [0, 0, new_w_pt, new_h_pt]
                page.cropbox = [0, 0, new_w_pt, new_h_pt]

            # XMP metadata block
            try:
                with src.open_metadata(set_pikepdf_as_editor=False) as meta:
                    meta["dc:title"] = title
                    if author:
                        meta["dc:creator"] = [author]
                    meta["xmp:CreatorTool"] = f"{producer_name} Book Production Engine"
                    meta["pdfx:GTS_PDFXVersion"] = "PDF/X-1a:2001"
                    meta["pdfx:GTS_PDFXConformance"] = "PDF/X-1a:2001"
                    meta["pdf:Producer"] = f"{producer_name} (pikepdf)"
                    meta["pdf:Trapped"] = "False"
            except Exception:
                pass

            # PDF/X-1a required dictionary entries
            src.Root.GTS_PDFXVersion = pikepdf.String("PDF/X-1a:2001")
            src.Root.Trapped = pikepdf.Name("/False")

            # Output intent — required by PDF/X-1a
            output_intent = pikepdf.Dictionary(
                Type=pikepdf.Name.OutputIntent,
                S=pikepdf.Name("/GTS_PDFX"),
                OutputCondition=pikepdf.String("CMYK"),
                OutputConditionIdentifier=pikepdf.String(profile["condition_identifier"]),
                RegistryName=pikepdf.String(profile["registry"]),
                Info=pikepdf.String(profile["info"]),
            )
            src.Root.OutputIntents = pikepdf.Array([output_intent])

            # Remove entries forbidden by PDF/X-1a (currently only /AA — /OpenAction is allowed if benign, /Metadata is REQUIRED by PDF/X-1a for XMP)
            if "/AA" in src.Root:
                del src.Root["/AA"]

            # Force PDF version to 1.4 (PDF/X-1a:2001 baseline)
            try:
                src.pdf_version = "1.4"
            except Exception:
                pass

            src.save(output_pdf_path, linearize=False, min_version="1.4")
    finally:
        try:
            os.remove(shifted_path)
        except OSError:
            pass

    return {
        "output_path": output_pdf_path,
        "page_count": page_count,
        # Every page is the SAME overall size -- only which side (left/right) carries the outer
        # bleed differs by page parity; see _shift_interior_pages_for_asymmetric_bleed.
        "page_size_inches": [round(trim_w + bleed, 4), round(trim_h + bleed * 2, 4)],
        "trim_box_inches": [round(trim_w, 4), round(trim_h, 4)],
        "bleed_inches": round(bleed, 4),
        "bleed_convention": "top/bottom/outer edge only, none on the gutter (page 1 = right-hand/recto)",
        "pdf_standard": "PDF/X-1a:2001",
        "vector_preserved": True,
        "fonts_preserved": True,
        # converted=True: fonts embedded, transparency flattened, colour converted to CMYK by Ghostscript.
        # converted=False with reasons: the file needed it but conversion wasn't possible (see "error").
        "print_conversion": print_conversion,
        "output_intent": f"{profile['condition_identifier']} — {profile['info']}",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


_SHOW_TEXT_OPS = {pikepdf.Operator("Tj"), pikepdf.Operator("TJ"), pikepdf.Operator("'"), pikepdf.Operator('"')}


def _drop_unused_fonts(pdf, container, depth: int = 0) -> None:
    """ReportLab lists (and selects, with no text after it) a default Helvetica on every page it writes. It's
    never embedded, and some distributor preflights flag any listed unembedded font -- so for OUR OWN generated
    covers, remove font selections that never draw a glyph and the resources they point at. Form XObjects
    (the barcode overlay) are cleaned the same way. Pages whose forms borrow the page's fonts are left alone."""
    resources = container.get("/Resources")
    if resources is None:
        return
    for xobj in (resources.get("/XObject") or {}).values():
        if xobj.get("/Subtype") == pikepdf.Name.Form and depth < 6:
            if "/Resources" not in xobj:
                return
            _drop_unused_fonts(pdf, xobj, depth + 1)
    fonts = resources.get("/Font")
    if not fonts:
        return
    try:
        ops = list(pikepdf.parse_content_stream(container))
    except Exception:
        return
    used, current = set(), None
    for op in ops:
        if op.operator == pikepdf.Operator("Tf") and op.operands:
            current = str(op.operands[0])
        elif op.operator in _SHOW_TEXT_OPS and current is not None:
            used.add(current)
    unused = {str(k) for k in fonts.keys()} - used
    if not unused:
        return
    kept_ops = [op for op in ops if not (op.operator == pikepdf.Operator("Tf") and op.operands
                                          and str(op.operands[0]) in unused)]
    data = pikepdf.unparse_content_stream(kept_ops)
    if isinstance(container, pikepdf.Stream):
        container.write(data)
    else:
        container.Contents = pdf.make_stream(data)
    new_resources = pikepdf.Dictionary({k: v for k, v in resources.items() if k != "/Font"})
    kept_fonts = {k: v for k, v in fonts.items() if str(k) not in unused}
    if kept_fonts:
        new_resources.Font = pikepdf.Dictionary(kept_fonts)
    container.Resources = new_resources                       # a fresh dict: never edit one shared with other pages


def _declare_pdfx1a(pdf_path: str, title: str, author: str, bleed_pts: float, total_w_pts: float, total_h_pts: float,
                     color_profile: str = DEFAULT_COLOR_PROFILE, producer_name: str = "SparkPrep") -> None:
    """Stamps real PDF/X-1a:2001 compliance (GTS_PDFXVersion, TrimBox,
    OutputIntents, XMP) onto an already-rendered single-page PDF in place.

    Before this existed, build_print_ready_pdf() below returned a PDF whose
    metadata *claimed* pdf_standard: "PDF/X-1a:2001" but never actually set
    /GTS_PDFXVersion, an /OutputIntents entry, or a correct /TrimBox
    (reportlab leaves TrimBox defaulting to the full MediaBox, i.e. the
    bleed area, not the actual trim line) -- so a cover exported through
    the "Generate PDF/X-1a" button would fail pdfx_validator's own
    check_pdfx1a_declared() if run against itself. This closes that gap
    the same way build_interior_pdf_x1a() already does it for interiors.
    """
    profile = COLOR_PROFILES.get(color_profile, COLOR_PROFILES[DEFAULT_COLOR_PROFILE])
    with pikepdf.open(pdf_path, allow_overwriting_input=True) as pdf:
        for page in pdf.pages:
            _drop_unused_fonts(pdf, page.obj)
            page.mediabox = [0, 0, total_w_pts, total_h_pts]
            page.trimbox = [bleed_pts, bleed_pts, total_w_pts - bleed_pts, total_h_pts - bleed_pts]
            page.bleedbox = [0, 0, total_w_pts, total_h_pts]
            page.cropbox = [0, 0, total_w_pts, total_h_pts]

        try:
            with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
                meta["dc:title"] = title
                if author:
                    meta["dc:creator"] = [author]
                meta["xmp:CreatorTool"] = f"{producer_name} Book Production Engine"
                meta["pdfx:GTS_PDFXVersion"] = "PDF/X-1a:2001"
                meta["pdfx:GTS_PDFXConformance"] = "PDF/X-1a:2001"
                meta["pdf:Producer"] = f"{producer_name} (pikepdf)"
                meta["pdf:Trapped"] = "False"
        except Exception:
            pass

        pdf.Root.GTS_PDFXVersion = pikepdf.String("PDF/X-1a:2001")
        pdf.Root.Trapped = pikepdf.Name("/False")
        pdf.Root.OutputIntents = pikepdf.Array([pikepdf.Dictionary(
            Type=pikepdf.Name.OutputIntent,
            S=pikepdf.Name("/GTS_PDFX"),
            OutputCondition=pikepdf.String("CMYK"),
            OutputConditionIdentifier=pikepdf.String(profile["condition_identifier"]),
            RegistryName=pikepdf.String(profile["registry"]),
            Info=pikepdf.String(profile["info"]),
        )])
        if "/AA" in pdf.Root:
            del pdf.Root["/AA"]
        try:
            pdf.pdf_version = "1.4"
        except Exception:
            pass
        pdf.save(pdf_path, linearize=False, min_version="1.4")


def stamp_pdfx_output_intent(pdf_path: str, color_profile: str = DEFAULT_COLOR_PROFILE) -> dict:
    """Auto-Fix's colour-profile fix: marks an existing PDF as PDF/X-1a:2001
    and gives it the registered print colour condition the printer expects
    (SWOP / GRACoL / FOGRA39 -- the project's own choice), in place.

    Unlike _declare_pdfx1a() (export), this never touches the page geometry:
    the customer's MediaBox/BleedBox stay exactly as uploaded. A page with no
    TrimBox gets one equal to its MediaBox (PDF/X requires one per page).
    The output intent uses the condition's ICC registry entry
    (www.color.org), which PDF/X-1a accepts in place of an embedded profile
    and which pdfx_validator's own check treats as complete."""
    profile = COLOR_PROFILES.get(color_profile, COLOR_PROFILES[DEFAULT_COLOR_PROFILE])
    trim_boxes_added = 0
    with pikepdf.open(pdf_path, allow_overwriting_input=True) as pdf:
        for page in pdf.pages:
            if "/TrimBox" not in page.obj and "/ArtBox" not in page.obj:
                page.trimbox = page.mediabox
                trim_boxes_added += 1
        try:
            with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
                meta["pdfx:GTS_PDFXVersion"] = "PDF/X-1a:2001"
                meta["pdfx:GTS_PDFXConformance"] = "PDF/X-1a:2001"
                meta["pdf:Trapped"] = "False"
        except Exception:
            pass
        pdf.Root.GTS_PDFXVersion = pikepdf.String("PDF/X-1a:2001")
        pdf.Root.Trapped = pikepdf.Name("/False")
        pdf.Root.OutputIntents = pikepdf.Array([pikepdf.Dictionary(
            Type=pikepdf.Name.OutputIntent,
            S=pikepdf.Name("/GTS_PDFX"),
            OutputCondition=pikepdf.String("CMYK"),
            OutputConditionIdentifier=pikepdf.String(profile["condition_identifier"]),
            RegistryName=pikepdf.String(profile["registry"]),
            Info=pikepdf.String(profile["info"]),
        )])
        pdf.save(pdf_path, linearize=False, min_version="1.4")
    return {"color_profile": profile["info"], "condition": profile["condition_identifier"],
            "trim_boxes_added": trim_boxes_added}


def _open_piece(path: str, dpi: int = 300) -> Image.Image:
    """A cover piece as a PIL image; a PDF piece is rendered at print resolution first."""
    if Path(path).suffix.lower() == ".pdf":
        import fitz
        with fitz.open(path) as doc:
            pix = doc[0].get_pixmap(dpi=dpi, alpha=False, colorspace=fitz.csRGB)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    with Image.open(path) as img:
        img.load()
        return img.copy()


def assemble_cover_pieces(back_path: str, spine_path: str, front_path: str, output_path: str,
                          trim_w: float, trim_h: float, bleed: float, spine_w: float, dpi: int = 300) -> tuple:
    """Builds one full-wrap image from a paperback's three separately uploaded pieces.

    Each panel is expected at trim + bleed on every side and the spine at spine width x (trim height + bleed),
    which is how designers deliver separate pieces. Each panel's inner (spine-side) bleed is trimmed off and the
    spine goes exactly between them -- never overlapped, since a thin spine (under 0.125") is narrower than
    that bleed and an overlap would cover real art on the other panel.
    Paperback only: a hardcover wrap also needs hinge/wrap (and flap) areas that separate panels don't carry."""
    W, H = round((trim_w * 2 + spine_w + bleed * 2) * dpi), round((trim_h + bleed * 2) * dpi)
    panel = (round((trim_w + bleed * 2) * dpi), H)
    keep = round((trim_w + bleed) * dpi)                      # a panel minus its spine-side bleed
    spine_px = max(1, W - 2 * keep)
    pieces = [_open_piece(p) for p in (back_path, spine_path, front_path)]
    mode = "CMYK" if all(p.mode == "CMYK" for p in pieces) else "RGB"
    back, spine, front = [p.convert(mode) for p in pieces]
    wrap = Image.new(mode, (W, H), (0, 0, 0, 0) if mode == "CMYK" else (255, 255, 255))
    wrap.paste(back.resize(panel, Image.LANCZOS).crop((0, 0, keep, H)), (0, 0))
    wrap.paste(spine.resize((spine_px, H), Image.LANCZOS), (keep, 0))
    wrap.paste(front.resize(panel, Image.LANCZOS).crop((panel[0] - keep, 0, panel[0], H)), (keep + spine_px, 0))
    wrap.save(output_path, "TIFF" if mode == "CMYK" else "PNG", dpi=(dpi, dpi))
    return W, H


def build_print_ready_pdf(
    image_path: str,
    output_pdf_path: str,
    trim_w: float,
    trim_h: float,
    bleed: float,
    spine_w: float = 0.0,
    is_cover: bool = True,
    title: str = "SparkPrep Export",
    author: str = "",
    barcode_png_bytes: bytes = None,
    color_profile: str = DEFAULT_COLOR_PROFILE,
    producer_name: str = "SparkPrep",
    binding: str = "paperback",
    platform: str = "ingramspark",
) -> dict:
    """Build a real PDF/X-1a:2001 print-ready PDF from a source image.
    If is_cover and barcode_png_bytes provided, composite the barcode into the
    reserved back-cover barcode zone (bottom-left area, 2" x 1.2").

    Cover canvas size is binding-aware (see calculate_full_cover_dimensions):
    a hardcover_case or hardcover_jacket cover is NOT shaped like a plain
    paperback wrap -- it used to always use the plain-wrap formula here
    regardless of binding, which for a jacket silently stretched a real
    5-panel designer file (back flap / back / spine / front / front flap)
    into a canvas ~7" too narrow, squeezing the whole image horizontally.
    The uploaded image is expected to already be laid out for the real
    binding shape (this function sizes the PDF page to match and places it,
    it does not generate flap artwork)."""
    cover_dims = None
    if is_cover and spine_w > 0:
        cover_dims = calculate_full_cover_dimensions(trim_w, trim_h, spine_w, bleed, binding, platform)
        total_w = cover_dims["total_width"]
        total_h = cover_dims["total_height"]
    else:
        total_w = trim_w + (bleed * 2)
        total_h = trim_h + (bleed * 2)

    page_w = total_w * inch
    page_h = total_h * inch

    c = canvas.Canvas(output_pdf_path, pagesize=(page_w, page_h))
    # PDF/X-1a metadata
    c.setTitle(title)
    c.setAuthor(author or producer_name)
    c.setSubject("Print-Ready PDF/X-1a")
    c.setCreator(f"{producer_name} Book Production Engine")

    # Draw image scaled to full canvas. A cover that can't be read fails the export (the server reports it)
    # rather than shipping a blank page with an error string printed on it.
    # A PDF cover (the most common way authors deliver one) isn't an image PIL can open, so render its
    # first page at print resolution first and carry on through the same path as an uploaded image.
    if Path(image_path).suffix.lower() == ".pdf":
        import fitz
        with fitz.open(image_path) as doc:
            pix = doc[0].get_pixmap(dpi=300, alpha=False, colorspace=fitz.csRGB)
            rendered = image_path + ".render.png"
            pix.save(rendered)
        try:
            return build_print_ready_pdf(
                rendered, output_pdf_path, trim_w, trim_h, bleed, spine_w=spine_w, is_cover=is_cover,
                title=title, author=author, barcode_png_bytes=barcode_png_bytes, color_profile=color_profile,
                producer_name=producer_name, binding=binding, platform=platform,
            )
        finally:
            try:
                os.remove(rendered)
            except OSError:
                pass

    with Image.open(image_path) as img:
        if img.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            if img.mode == "P":
                img = img.convert("RGBA")
            bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
            img = bg
        # Always embed CMYK: the file declares a CMYK OutputIntent and PDF/X-1a allows no RGB. A still-RGB
        # cover (customer skipped Repair Bay -- RGB is only a warning, so it doesn't block export) is converted
        # here with the same exact conversion + platform ink limit Repair Bay uses. An already-CMYK file keeps
        # its exact channel values (reportlab embeds a CMYK JPEG as DeviceCMYK, no Adobe-marker inversion).
        if img.mode != "CMYK":
            tac = TAC_THRESHOLD_BY_PLATFORM.get(platform, TAC_THRESHOLD_DEFAULT)
            img = Image.fromarray(_cmyk_in_bands(np.array(img.convert("RGB")), tac, from_rgb=True), mode="CMYK")
        tmp_path = image_path + ".cmyk.jpg"
        img.save(tmp_path, "JPEG", quality=95, dpi=(300, 300))
    try:
        c.drawImage(tmp_path, 0, 0, width=page_w, height=page_h)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass

    c.showPage()
    c.save()

    # Overlay barcode block for covers with ISBN
    if is_cover and barcode_png_bytes and spine_w > 0:
        try:
            import pikepdf, io
            # Barcode zone on back cover — 0.5" from spine, 0.5" from bottom, 2" x 1.2"
            # back_x is where the back cover panel actually starts, which for
            # a jacket is past the bleed, wrap-fold AND back flap -- not just
            # past the bleed like a plain wrap.
            back_x = cover_dims["back_x"] if cover_dims else bleed
            zone_x_in = back_x + 0.5
            zone_y_in = bleed + 0.5
            zone_w_in = 2.0
            zone_h_in = 1.2
            # Build an overlay PDF at same size as the main
            overlay_path = output_pdf_path + ".barcode.pdf"
            oc = canvas.Canvas(overlay_path, pagesize=(page_w, page_h))
            # ReportLab drawImage needs an ImageReader for in-memory bytes
            from reportlab.lib.utils import ImageReader
            # Barcodes print in black ink only (K) -- rich black or RGB black smears the bars on press.
            with Image.open(io.BytesIO(barcode_png_bytes)) as bc:
                bc_gray = bc.convert("L")
            k = 255 - np.array(bc_gray)
            bc_cmyk = np.zeros(k.shape + (4,), dtype=np.uint8)
            bc_cmyk[..., 3] = k
            img_reader = ImageReader(Image.fromarray(bc_cmyk, mode="CMYK"))
            oc.setFillColorCMYK(0, 0, 0, 0)
            oc.rect(zone_x_in * inch, zone_y_in * inch, zone_w_in * inch, zone_h_in * inch, fill=1, stroke=0)
            oc.drawImage(img_reader, zone_x_in * inch, zone_y_in * inch, width=zone_w_in * inch, height=zone_h_in * inch)
            oc.showPage()
            oc.save()
            # Merge overlay onto main PDF
            with pikepdf.open(output_pdf_path, allow_overwriting_input=True) as main, pikepdf.open(overlay_path) as ov:
                main.pages[0].add_overlay(ov.pages[0])
                main.save(output_pdf_path)
            try: os.remove(overlay_path)
            except OSError: pass
        except Exception as e:
            print(f"barcode overlay failed: {e}")

    profile = COLOR_PROFILES.get(color_profile, COLOR_PROFILES[DEFAULT_COLOR_PROFILE])
    _declare_pdfx1a(
        output_pdf_path, title=title, author=author,
        bleed_pts=bleed * inch, total_w_pts=page_w, total_h_pts=page_h,
        color_profile=color_profile, producer_name=producer_name,
    )

    return {
        "output_path": output_pdf_path,
        "page_size_inches": [round(total_w, 4), round(total_h, 4)],
        "page_size_points": [round(page_w, 2), round(page_h, 2)],
        "pdf_standard": "PDF/X-1a:2001",
        "output_intent": f"{profile['condition_identifier']} — {profile['info']}",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


_SIZE_SUBJECT = {
    "full_wrap": "this book's full cover (back, spine and front, with bleed)",
    "case_wrap": "this book's case cover (with its wrap and hinges)",
    "front_cover": "the front cover piece (with bleed on every side)",
    "back_cover": "the back cover piece (with bleed on every side)",
    "spine": "the spine piece (spine width by full height with bleed)",
}


from print_specs import fmt_in  # inches the way distributors print them (half-up, 3 decimals)


# Making a small picture bigger gets it past the printer, but it can't put back detail that was never there. Say so.
ENLARGED_NOTE = ("SparkPrep made this picture bigger, so it now meets the 300 DPI rule. It started out small, so look at it up "
                 "close before you print. If you have a bigger copy of the picture, use that one. It will look sharper.")


def _was_small(file_metadata: dict, w_in: float, h_in: float) -> bool:
    """True when SparkPrep enlarged this picture from under 200 DPI (the "will look pixelated" grade)."""
    was = (file_metadata.get("upscale") or {}).get("from_px")
    return bool(was) and compute_effective_dpi(was[0], was[1], w_in, h_in)["status"] == "fail"


def run_compliance_checks(
    file_metadata: dict, target_w: float, target_h: float, bleed: float, platform: str = "kdp",
    file_path: str = None, slot: str = None, platform_name: str = None, max_pages: int = None,
    final_w: float = None, final_h: float = None,
    spine_x_in: float = None, spine_w_in: float = None, page_count: int = None, binding: str = None,
    cover_bleed_in: float = None, expected_isbn: str = None,
) -> list:
    """Return a list of compliance issues with severity and auto-fix availability.

    file_path/slot/platform_name/max_pages are optional and only used for the
    interior safety-margin/centering check below -- every existing caller that
    doesn't pass them (cover slots, legacy uploads) behaves exactly as before.

    final_w/final_h are optional pre-computed, already bleed-inclusive
    expected canvas dimensions for the DPI check. Every caller used to leave
    the DPI check to compute `target_w + bleed*2` itself, which is only
    correct for a plain trim-sized panel (interior page, front/back cover
    panel) -- for a full_wrap or spine slot that's wrong (missing spine width
    or, for a jacket/case binding, missing flaps/board-size adjustments
    entirely), so those callers now pass the real computed size directly
    (see server.py's _target_inches_for_slot) instead of leaving this
    function to guess it from trim size alone.
    """
    checks = []

    # DPI check
    if file_metadata.get("is_pdf"):
        checks.append({
            "id": "pdf_dpi",
            "label": "PDF Source",
            "status": "pass",
            "message": "Vector PDF — DPI scales cleanly",
            "auto_fix": False,
        })
    else:
        w_px = file_metadata.get("width_px") or 0
        h_px = file_metadata.get("height_px") or 0
        expected_w = final_w if final_w is not None else target_w + (bleed * 2)
        expected_h = final_h if final_h is not None else target_h + (bleed * 2)
        dpi_info = compute_effective_dpi(w_px, h_px, expected_w, expected_h)
        checks.append({
            "id": "dpi",
            "label": f"Resolution ({dpi_info['effective_dpi']} DPI)",
            "status": dpi_info["status"],
            "message": {
                "pass": "Effective DPI is 300+ — perfect for print",
                "warning": "DPI between 200-299 — may look soft when printed",
                "fail": "DPI below 200 — will appear pixelated in print",
            }[dpi_info["status"]] if not (dpi_info["status"] == "pass" and _was_small(file_metadata, expected_w, expected_h))
            else ENLARGED_NOTE,
            "auto_fix": dpi_info["status"] != "pass",
            "fix_action": "upscale_300dpi",
        })

    # Color mode check
    color_mode = (file_metadata.get("color_mode") or "").upper()
    if color_mode == "CMYK" or color_mode == "PDF":
        checks.append({
            "id": "colorspace",
            "label": "Color Space (CMYK)",
            "status": "pass",
            "message": "Already in CMYK color space",
            "auto_fix": False,
        })
    elif color_mode in ("RGB", "RGBA", "P", "L", "LA"):
        checks.append({
            "id": "colorspace",
            "label": f"Color Space ({color_mode})",
            "status": "warning",
            "message": "File is in RGB — colors may shift when printed. One-click fix will convert to CMYK.",
            "auto_fix": True,
            "fix_action": "convert_cmyk",
        })
    else:
        checks.append({
            "id": "colorspace",
            "label": f"Color Space ({color_mode or 'unknown'})",
            "status": "warning",
            "message": "Unknown color space — recommend converting to CMYK",
            "auto_fix": True,
            "fix_action": "convert_cmyk",
        })

    # Transparency check
    if file_metadata.get("has_transparency"):
        checks.append({
            "id": "transparency",
            "label": "Transparency",
            "status": "warning",
            "message": "File contains transparency — must be flattened for print",
            "auto_fix": True,
            "fix_action": "flatten",
        })
    else:
        checks.append({
            "id": "transparency",
            "label": "Transparency",
            "status": "pass",
            "message": "No transparency detected — safe for print",
            "auto_fix": False,
        })

    # Bleed check (we always add bleed on export)
    checks.append({
        "id": "bleed",
        "label": f"Bleed ({bleed}\" required)",
        # Always added automatically at export, unconditionally, regardless of what happens here (same
        # guarantee as pdfx1a below) -- there is no real scenario where this stays unresolved, so it must
        # never show as a yellow "needs attention" warning; that scared customers into thinking their file
        # was still broken right next to "you're ready to export".
        "status": "pass",
        "message": f"Bleed of {bleed}\" is added automatically on export",
        "auto_fix": True,
        "fix_action": "add_bleed",
    })

    # PDF/X-1a
    checks.append({
        "id": "pdfx1a",
        "label": "PDF/X-1a:2001",
        # Same guarantee: build_print_ready_pdf/build_interior_pdf_x1a unconditionally (re)stamp PDF/X-1a
        # metadata at export regardless of anything upstream -- see server.py's ALWAYS_FIXED_AT_EXPORT.
        "status": "pass",
        "message": "Generated automatically on export — print-ready flattened output",
        "auto_fix": True,
        "fix_action": "export_pdfx1a",
    })

    # Total ink coverage / rich black -- applies to both cover and interior
    # content per the real distributor guides (IngramSpark and Lulu both
    # cap this, at 240% and 270% respectively). Needs the actual file on
    # disk (reads real pixel values), so only runs when file_path is given.
    if file_path:
        tac_finding = check_total_ink_coverage(file_path, file_metadata.get("is_pdf", False), platform, platform_name or platform)
        if tac_finding:
            checks.append({
                "id": tac_finding["id"],
                "label": tac_finding["title"],
                "status": tac_finding["severity"],
                "message": tac_finding["why_it_fails"],
                "auto_fix": tac_finding.get("one_click_fix", False),
                "fix_action": "convert_cmyk",
            })

    # Interior text safety margin + page-size check -- nothing above (DPI,
    # color space, transparency, bleed, PDF/X-1a) ever looks at where the
    # actual text sits on the page, which is exactly what a distributor's
    # "content extends outside the safety area" / "not centered" rejection
    # is about. Only runs for the interior slot of a real PDF, since it's
    # meaningless for a raster cover image.
    if slot == "interior" and file_metadata.get("is_pdf") and file_path:
        from pdfx_validator import check_interior_safety_margins
        margin_findings = check_interior_safety_margins(
            file_path, platform_name or platform, target_w, target_h, max_pages=max_pages,
        )
        for f in margin_findings:
            checks.append({
                "id": f["id"],
                "label": f["title"],
                "status": f["severity"],
                "message": f["why_it_fails"],
                "auto_fix": f.get("one_click_fix", False),
                "fix_action": "fit_recenter_interior" if f["id"] in ("interior_page_size_mismatch", "interior_safety_margin") else None,
            })

    # Full-wrap cover size/shape. Export draws the image stretched to exactly
    # fill the required canvas, so a file built to the wrong size would come
    # out distorted with nothing warning about it. A PDF's page size is real
    # inches; a raster image only reliably gives its shape.
    if slot in ("full_wrap", "case_wrap", "front_cover", "back_cover", "spine") and final_w and final_h:
        w, h = file_metadata.get("width_px") or 0, file_metadata.get("height_px") or 0
        if w and h:
            need = f'{fmt_in(final_w)}" x {fmt_in(final_h)}"'
            if file_metadata.get("is_pdf"):
                got_w, got_h = w / 72.0, h / 72.0
                ok = abs(got_w - final_w) <= 0.02 and abs(got_h - final_h) <= 0.02
                got = f'{fmt_in(got_w)}" x {fmt_in(got_h)}"'
            else:
                # Shape check in pixels, allowing 1% or 2px of rounding -- a thin spine can be only ~16px wide,
                # where a single pixel of rounding is already several percent.
                expected_w = h * final_w / final_h
                ok = abs(w - expected_w) <= max(2, 0.01 * expected_w)
                got = f"{w} x {h} px (shape {w / h:.3f}, needs {final_w / final_h:.3f})"
            checks.append({
                "id": "cover_size",
                "label": "Cover size",
                "status": "pass" if ok else "fail",
                "message": (f"Matches the required {need}" if ok else
                            f"Your file is {got}, but {_SIZE_SUBJECT.get(slot, 'this cover')} must be exactly {need}. "
                            f"Stretching it to fit would distort the art, so rebuild it at that size — your distributor's cover template shows the layout."),
                "auto_fix": False,
            })

    # Cover text/art safety margin -- the cover-file counterpart to the
    # interior check above. Runs OCR (see pdfx_validator.check_cover_safety_margins
    # for why a cover needs OCR rather than reading text-block positions
    # directly) against the outer trim edge. Needs final_w/final_h (the real
    # bleed-inclusive canvas size for this slot) to convert pixel positions
    # to inches correctly -- without it, this can't reliably tell where the
    # trim edge even is, so it's skipped rather than guessing.
    if slot in ("full_wrap", "case_wrap", "front_cover", "back_cover") and file_path and final_w and final_h:
        from pdfx_validator import check_cover_safety_margins
        cover_margin_findings = check_cover_safety_margins(
            file_path, file_metadata.get("is_pdf", False), final_w, final_h, platform_name or platform,
            spine_x_in=spine_x_in, spine_w_in=spine_w_in, page_count=page_count, binding=binding,
            bleed_in=cover_bleed_in if cover_bleed_in is not None else bleed,
        )
        for f in cover_margin_findings:
            checks.append({
                "id": f["id"],
                "label": f["title"],
                "status": f["severity"],
                "message": f["why_it_fails"],
                "auto_fix": f.get("one_click_fix", False),
                "fix_action": "scale_safe_margin" if f["id"] == "cover_safety_margin" else None,
            })

    # Two lessons from the owner's real IngramSpark rejections: template parts left in the cover (6/29/2026) and an
    # ISBN on the cover that isn't the book's (6/24/2026). Both reuse the cover's cached OCR -- no extra read.
    if slot in ("full_wrap", "case_wrap", "front_cover", "back_cover") and file_path:
        from pdfx_validator import check_cover_template_leftovers, check_cover_isbn
        is_pdf = file_metadata.get("is_pdf", False)
        extra = check_cover_template_leftovers(file_path, is_pdf, final_w, platform_name or platform)
        if slot != "front_cover":                    # the ISBN/barcode lives on the back
            extra += check_cover_isbn(file_path, is_pdf, final_w, expected_isbn, platform_name or platform)
        # A dust jacket's flaps fold around the boards: text on or next to a fold line wraps around it. IngramSpark
        # rejected the owner's jacket (10/7/2026, "JACKET LAYOUT SUBMITTED IS NOT BUILT TO THE CORRECT SPECIFICATIONS")
        # whose flap text ran ~0.8" past the fold -- the overall size was right, so nothing caught it.
        if slot == "full_wrap" and binding == "hardcover_jacket" and spine_w_in and final_w and final_h:
            from pdfx_validator import check_jacket_folds
            geo = calculate_full_cover_dimensions(target_w, target_h, spine_w_in,
                                                  cover_bleed_in if cover_bleed_in is not None else bleed,
                                                  "hardcover_jacket", platform)
            if abs(geo["total_width"] - final_w) < 0.05:
                folds = [(geo["back_x"] - geo["wrap_fold"], geo["back_x"]),
                         (geo["front_x"] + geo["panel_width"], geo["front_flap_x"])]
                extra += check_jacket_folds(file_path, is_pdf, final_w, final_h, folds, platform_name or platform)
        for f in extra:
            checks.append({"id": f["id"], "label": f["title"], "status": f["severity"], "message": f["why_it_fails"],
                           "auto_fix": False, "fix_action": None})

    return checks
