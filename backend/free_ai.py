"""Free AI for the site's AI tools (owner, 2026-12-26: the AI cover designer must work).

The AI cover designer used to need two paid keys. This uses the free daily amount of AI that comes with the owner's
own Cloudflare account instead, through a small helper there (website repo: cloudflare/ai-helper/worker.js).

How it stays safe without a password: this server writes down the job, gives the helper a one-time ticket, and the
helper comes back here once to collect the job. A ticket works one time and only for a minute, so nobody else can use
the helper. (The server runs as one process, so tickets can live in memory.)

How it stays free: Cloudflare gives 10,000 "neurons" a day. We count what we use and stop before that.
"""
import base64
import logging
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, HTTPException

log = logging.getLogger(__name__)

HELPER_URL = os.environ.get("FREE_AI_URL", "https://sparkprep-ai.legenddaryslifecheatcodes-77e.workers.dev/")
DAILY_NEURONS = 9500                    # Cloudflare's free amount is 10,000 a day, reset at midnight UTC
NEURONS_PER_MEGAPIXEL = 104.2           # the painter's price
TICKET_SECONDS = 60
IMAGE_MAX_SIDE = 2048
_jobs: dict = {}


class FreeAIError(Exception):
    """used_up: today's free amount is gone. refused: it won't paint that description. Otherwise busy or unreachable."""
    def __init__(self, msg: str, used_up: bool = False, refused: bool = False):
        super().__init__(msg)
        self.used_up = used_up
        self.refused = refused


def on() -> bool:
    return bool(HELPER_URL)


def starts_again() -> str:
    """When the free amount resets, in the owner's time zone: '4 PM Pacific'."""
    midnight = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    t = midnight.astimezone(ZoneInfo("America/Los_Angeles"))
    return f"{t.hour % 12 or 12} {'PM' if t.hour >= 12 else 'AM'} Pacific"


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


async def used_today(db) -> float:
    doc = await db.free_ai_days.find_one({"day": _today()})
    return float((doc or {}).get("neurons", 0))


async def _count(db, neurons: float) -> None:
    try:
        day = _today()
        if await db.free_ai_days.find_one({"day": day}):
            await db.free_ai_days.update_one({"day": day}, {"$inc": {"neurons": neurons, "uses": 1}})
        else:
            await db.free_ai_days.insert_one({"day": day, "neurons": neurons, "uses": 1})
    except Exception as e:  # noqa: BLE001  counting must never lose a finished result
        log.warning("free AI count failed: %r", e)


async def _run(db, job: dict, *, limit: float, timeout: float) -> dict:
    if not on():
        raise FreeAIError("The free AI is switched off.")
    if await used_today(db) >= limit:
        raise FreeAIError("Today's free AI is used up.", used_up=True)
    now = time.time()
    for t in [t for t, (_, ends) in _jobs.items() if ends < now]:
        _jobs.pop(t, None)
    ticket = secrets.token_urlsafe(32)
    _jobs[ticket] = (job, now + TICKET_SECONDS)
    try:
        async with httpx.AsyncClient(timeout=timeout) as http:
            r = await http.post(HELPER_URL, json={"ticket": ticket})
    except httpx.HTTPError as e:
        raise FreeAIError(f"Couldn't reach the free AI ({type(e).__name__}).")
    finally:
        _jobs.pop(ticket, None)
    if r.status_code != 200:
        log.warning("free AI answered %s %s", r.status_code, r.text[:300])
        gone, refused = "daily_limit" in r.text, "refused" in r.text
        raise FreeAIError("Today's free AI is used up." if gone else "The free AI said no." if refused else "The free AI is busy.",
                          used_up=gone, refused=refused)
    try:
        data = r.json()
    except ValueError:
        raise FreeAIError("The free AI gave an answer we couldn't read.")
    return data.get("result") or data


async def reply(db, messages: list, *, tools: list = None, max_tokens: int = 1500, temperature: float = 0.7,
                limit: float = DAILY_NEURONS, timeout: float = 90.0) -> dict:
    """The AI's next message: {"content": text, "tool_calls": [...]}. If it comes back empty (it can spend its whole
    length thinking) it is asked once more with more room."""
    for go in (1, 2):
        data = await _run(db, {"kind": "text", "messages": messages, "max_tokens": max_tokens * go,
                               "temperature": temperature, **({"tools": tools} if tools else {})},
                          limit=limit, timeout=timeout)
        await _count(db, float((data.get("usage") or {}).get("neurons") or 150))
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        text = str(msg.get("content") or data.get("response") or "").strip()
        if text or msg.get("tool_calls"):
            return {"content": text, "tool_calls": msg.get("tool_calls") or []}
    raise FreeAIError("The free AI gave an empty answer.")


async def chat(db, messages: list, **kw) -> str:
    """Just the AI's written answer."""
    return (await reply(db, messages, **kw))["content"]


def picture_size(width_in: float, height_in: float) -> tuple:
    """The biggest picture the painter makes in the cover's own shape. Sides must be multiples of 16."""
    ratio = max(0.4, min(2.5, (width_in or 1) / (height_in or 1)))
    w, h = (IMAGE_MAX_SIDE, IMAGE_MAX_SIDE / ratio) if ratio >= 1 else (IMAGE_MAX_SIDE * ratio, IMAGE_MAX_SIDE)
    return int(w // 16 * 16), int(h // 16 * 16)


async def paint(db, prompt: str, width_in: float, height_in: float) -> bytes:
    """A picture (JPEG bytes) in the cover's own shape."""
    w, h = picture_size(width_in, height_in)
    cost = NEURONS_PER_MEGAPIXEL * max(1, -(-(w * h) // (1024 * 1024)))
    data = await _run(db, {"kind": "image", "prompt": prompt, "width": w, "height": h},
                      limit=DAILY_NEURONS - cost, timeout=120.0)
    await _count(db, cost)
    try:
        return base64.b64decode(data["image"])
    except (KeyError, TypeError, ValueError):
        raise FreeAIError("The free AI didn't send a picture back.")


def build_router() -> APIRouter:
    router = APIRouter()

    @router.post("/ai/job/{ticket}")
    async def collect(ticket: str):
        """The helper collects a job here with its one-time ticket."""
        job, ends = _jobs.pop(ticket, (None, 0))
        if job is None or ends < time.time():
            raise HTTPException(404, "No such job.")
        return job

    return router
