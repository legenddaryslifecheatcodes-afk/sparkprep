"""AI cover art generation and image enhancement via OpenAI's Image API.

Requires OPENAI_API_KEY in backend/.env. Uses OpenAI's REST endpoints
directly (no SDK dependency, same pattern as the direct-HTTP Anthropic
call in server.py's /ai/blurb) so there's one fewer pinned SDK version to
track.

Switched from Google's Gemini/Imagen API on 2026-08-26 -- that path hit
two separate blockers in production: the Imagen model had been deprecated
and shut down by Google, and even after fixing the model name, image
generation requires a Google Cloud project with billing enabled (the free
tier's quota is 0 requests, not a small allowance), which ran into a
card-decline issue at signup. OpenAI's billing is a plain card checkout
with no cloud-project setup step.

One thing to verify once a real key is in hand: OpenAI's docs mention GPT
Image models may require "API Organization Verification" (an identity
check) in the developer dashboard before they'll actually respond, on top
of billing being enabled -- if generation calls fail with an
organization/verification-related error, that's what's being asked for.
"""
import base64
import os
import re
from typing import Optional

OPENAI_IMAGE_MODEL = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1")
OPENAI_API_BASE = "https://api.openai.com/v1"

# OpenAI's images endpoints take a fixed set of sizes, not an arbitrary
# aspect ratio string -- map SparkPrep's cover aspect ratios to the closest
# supported size (all covers here are portrait, so this only needs to
# distinguish "roughly square" from "clearly portrait").
_SIZE_BY_ASPECT = {
    "1:1": "1024x1024",
    "3:4": "1024x1536",
    "2:3": "1024x1536",
    # A full wrap (back + spine + front) is landscape -- the Cover Studio's art spans all three panels.
    "3:2": "1536x1024",
}
DEFAULT_SIZE = "1024x1536"


class AICoverError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def build_cover_prompt(user_prompt: str, title: Optional[str], genre: Optional[str], is_full_wrap: bool) -> str:
    """Wraps the author's freeform description with print-cover-specific
    guidance. AI image models render embedded text unreliably (misspelled/
    garbled titles are common), so we explicitly tell it to leave the
    canvas clear of text -- the title/author/spine text still gets added
    by SparkPrep's own compositor (front_cover slot + existing text
    overlay tooling), not baked into the AI image itself."""
    parts = [
        f"A professional, print-ready book cover illustration. {user_prompt.strip()}",
    ]
    if genre:
        parts.append(f"Genre: {genre}.")
    parts.append(
        "Full-bleed artwork filling the entire frame, no borders or margins. "
        "Do not render any words, letters, titles, or typography anywhere in the image -- "
        "leave the composition clear for text to be added separately. "
        "High resolution, sharp focus, commercial book-cover quality lighting and composition."
    )
    return " ".join(parts)


# The painter draws what it reads: "front cover", "spine" or "barcode" in the description gives a picture OF a book,
# with black or white edges around it. So it only ever hears about one scene.
_BOOK_WORDS = re.compile(r"\b(book[ -]?cover|front[ -]cover|back[ -]cover|(?:entire |whole |full )?cover|spine|barcode|typography|"
                         r"lettering|title|blurb|panels?|full[ -]wrap)\b", re.I)
_BRACKETS = re.compile(r"\s*\([^()]*\b(?:cover|spine)\b[^()]*\)", re.I)


def build_scene_prompt(user_prompt: str, genre: Optional[str], wide: bool, calm: str = "") -> str:
    """The free painter's instructions: one scene, edge to edge, with room for the words SparkPrep sets on top.
    `calm` = "top" or "bottom": the part of the picture kept quiet for the title."""
    text = _BRACKETS.sub("", (user_prompt or "").strip())
    keep = []
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        if re.search(r"\bno (words|text|letters|lettering|title)", sentence, re.I):
            continue
        keep.append(re.sub(r"\s{2,}", " ", _BOOK_WORDS.sub("scene", sentence)))
    scene = " ".join(keep).strip() or "A striking, atmospheric scene"
    scene = scene[0].upper() + scene[1:] + ("" if scene[-1] in ".!?" else ".")
    parts = [f"{'One continuous wide panorama' if wide else 'One tall picture'}, a single scene filling the whole frame from edge to edge. {scene}"]
    if genre:
        parts.append(f"The mood of a {genre} story.")
    if wide:
        parts.append("The main subject stands three quarters of the way across, on the right side. The left side is quiet scenery that "
                     "carries on without a break.")
    if calm == "top":
        parts.append("The upper third is open, calm space such as sky, mist or shadow; the subject sits below it.")
    elif calm == "bottom":
        parts.append("The subject sits in the upper two thirds; the lower third is simple and calm, such as ground, water, mist or shadow.")
    parts.append("Shop signs, windows and papers are blank. Rich detail, dramatic lighting, sharp focus, award-winning illustration.")
    return " ".join(parts)


def trim_edges(image_bytes: bytes) -> bytes:
    """Cuts off a plain black or white border if the painter added one. Leaves every other picture alone."""
    import io
    import numpy as np
    from PIL import Image
    with Image.open(io.BytesIO(image_bytes)) as im:
        im = im.convert("RGB")
        a = np.asarray(im, dtype=np.float32)
    h, w = a.shape[:2]

    def depth(lines, limit):
        n = 0
        for line in lines:
            if n >= limit or line.std(axis=0).max() > 7 or not (line.mean() < 14 or line.mean() > 241):
                break
            n += 1
        return n
    top = depth((a[i] for i in range(h)), h // 6)
    bottom = depth((a[h - 1 - i] for i in range(h)), h // 6)
    left = depth((a[:, i] for i in range(w)), w // 6)
    right = depth((a[:, w - 1 - i] for i in range(w)), w // 6)
    if max(top, bottom, left, right) < 6:
        return image_bytes
    pad = 3
    box = (left + pad if left else 0, top + pad if top else 0, w - (right + pad if right else 0), h - (bottom + pad if bottom else 0))
    out = io.BytesIO()
    im.crop(box).save(out, "JPEG", quality=95, subsampling=0)
    return out.getvalue()


def _handle_error_response(resp) -> None:
    if resp.status_code == 401:
        raise AICoverError("OpenAI rejected this API key. Double-check OPENAI_API_KEY is set correctly.", 503)
    if resp.status_code == 429:
        raise AICoverError(
            "OpenAI rate-limited or quota-exhausted this request. If this is a fresh account, make sure "
            "billing/credit is actually added, not just an API key created.", 503,
        )
    if resp.status_code == 403:
        raise AICoverError(
            "OpenAI blocked this request (403) -- GPT Image models can require completing 'API Organization "
            "Verification' in the OpenAI developer dashboard before they'll respond, separate from billing.", 503,
        )
    if resp.status_code != 200:
        raise AICoverError(f"OpenAI image request failed ({resp.status_code}): {resp.text[:300]}")


async def generate_cover_image(prompt: str, api_key: str, aspect_ratio: str = "3:4") -> bytes:
    """Calls OpenAI's image generation endpoint and returns raw PNG bytes.
    Raises AICoverError with a user-facing message on any failure (missing
    key handled by the caller before this is ever invoked)."""
    if not api_key:
        raise AICoverError("AI Cover Generation isn't configured yet — add OPENAI_API_KEY to backend/.env", 503)

    import httpx
    url = f"{OPENAI_API_BASE}/images/generations"
    payload = {
        "model": OPENAI_IMAGE_MODEL,
        "prompt": prompt,
        "size": _SIZE_BY_ASPECT.get(aspect_ratio, DEFAULT_SIZE),
        "n": 1,
    }
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
    except Exception as e:
        raise AICoverError(f"Couldn't reach OpenAI's image generation API: {e}")

    _handle_error_response(resp)

    data = resp.json()
    items = data.get("data") or []
    if not items or not items[0].get("b64_json"):
        raise AICoverError("Image generation returned no results. Try a different description.")
    try:
        return base64.b64decode(items[0]["b64_json"])
    except Exception as e:
        raise AICoverError(f"Couldn't decode the generated image: {e}")


async def enhance_image(image_bytes: bytes, mime_type: str, api_key: str, instruction: str) -> bytes:
    """Feeds an existing image into OpenAI's image *edits* endpoint along
    with an editing instruction and returns the resulting image bytes --
    used for the "AI Upscale" fix option (SparkPrep's approach: rather than
    a naive pixel-stretch, ask the model to enhance detail/resolution while
    preserving the original composition exactly). Unlike generations, edits
    is multipart/form-data since it takes a real file upload, not JSON."""
    if not api_key:
        raise AICoverError("AI enhancement isn't configured yet — add OPENAI_API_KEY to backend/.env", 503)

    import httpx
    url = f"{OPENAI_API_BASE}/images/edits"
    headers = {"Authorization": f"Bearer {api_key}"}
    ext = "png" if "png" in mime_type else "jpg"
    files = {"image": (f"source.{ext}", image_bytes, mime_type)}
    data = {"model": OPENAI_IMAGE_MODEL, "prompt": instruction, "n": "1"}
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, headers=headers, data=data, files=files)
    except Exception as e:
        raise AICoverError(f"Couldn't reach OpenAI's image API: {e}")

    _handle_error_response(resp)

    result = resp.json()
    items = result.get("data") or []
    if not items or not items[0].get("b64_json"):
        raise AICoverError("Image enhancement returned no results.")
    try:
        return base64.b64decode(items[0]["b64_json"])
    except Exception as e:
        raise AICoverError(f"Couldn't decode the enhanced image: {e}")
