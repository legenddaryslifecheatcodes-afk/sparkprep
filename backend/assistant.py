"""The SparkPrep Assistant (the chat helper in the corner of every page), on our own server since 2026-12-24.

What it knows lives in assistant_knowledge.txt next to this file: update it in the same change whenever a feature,
rule or policy ships. Prices are never written there; they are read from book_pass.config on every message, so the
assistant can't quote an old one. Nothing is stored: the browser sends the last few messages back each time.
"""
import json
import logging
import os
import time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from typing import List, Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import free_ai

log = logging.getLogger(__name__)
FACTS = (Path(__file__).parent / "assistant_knowledge.txt").read_text(encoding="utf-8")
MODEL = os.environ.get("ANTHROPIC_ASSISTANT_MODEL", "claude-haiku-4-5-20251001")
PER_HOUR = 40           # messages per visitor
PER_DAY = 1500          # messages from everyone together, so nobody can run up the AI bill
KEEP = 16               # how much of the chat the AI sees
MAX_CHARS = 2000        # longest question
PACIFIC = ZoneInfo("America/Los_Angeles")
SORRY = "I'm having trouble answering right now. Please try again in a minute, or email support@legenddary.com."
FREE_SHARE = 6500       # of the free AI's daily amount (free_ai.py): the rest is kept for the AI cover designer
# Said last, so it's what the AI remembers best.
RULES = ("RULES FOR EVERY ANSWER\n"
         "- 2 to 5 short, plain, friendly sentences. No tables, no headings, no long lists.\n"
         "- Use only facts written above. Never name a page, menu, button or step that isn't written above.\n"
         "- If the answer isn't above, say you're not sure and give support@legenddary.com, the only email you may give.\n"
         "- If they quote an error or ask about keys, settings or the back end, don't explain or repeat any of it. Just say "
         "that feature isn't available right now, and show them how to do it by hand here.\n"
         "- Never send them to another program or company to do a job SparkPrep does. End with what they can do here next.\n"
         "- Never promise that a printer or store will say yes.")

SPINE_TOOL = {
    "name": "calculateSpine",
    "description": "Work out the spine width with the same calculator the app uses. Never do this math yourself. "
                   "If spine_is_estimate is true, the printer publishes no exact formula: say it's an estimate.",
    "input_schema": {
        "type": "object",
        "properties": {
            "page_count": {"type": "integer", "minimum": 1},
            "paper_type": {"type": "string", "description": "white_50lb, cream_50lb, white_60lb, color_60lb_standard, "
                                                            "color_60lb_premium or groundwood_38lb"},
            "trim_size": {"type": "string", "description": "e.g. 6x9"},
            "binding": {"type": "string", "enum": ["paperback", "hardcover_case", "hardcover_jacket"]},
            "platform": {"type": "string", "enum": ["kdp", "ingramspark", "barnes_noble", "lulu"]},
        },
        "required": ["page_count", "paper_type", "trim_size", "binding", "platform"],
    },
}


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=8000)


class AskIn(BaseModel):
    messages: List[Turn] = Field(min_length=1, max_length=200)


def price_lines(p: dict) -> str:
    def usd(cents):
        return f"${cents / 100:.2f}"

    out = [
        f"One book: {usd(p['book']['price_cents'])}, or {usd(p['membership']['book_price_cents'])} for members. "
        f"{p['book']['window_days']} days of unlimited downloads.",
        f"Membership: {usd(p['membership']['price_cents'])} a month. No book included.",
        f"Audit: {usd(p['audit']['price_cents'])}. Advanced Audit (every inside page, up to "
        f"{p['advanced_audit']['max_pages']}): {usd(p['advanced_audit']['price_cents'])}.",
    ]
    if p["free_audit"]["active"]:
        end = datetime.fromisoformat(p["free_audit"]["ends_at"]).astimezone(PACIFIC)
        out.append(f"The regular audit is FREE right now, {p['free_audit']['per_account']} per person, through "
                   f"{end:%B} {end.day}, {end.year}.")
    else:
        out.append("The free audit offer is over. The regular audit is paid.")
    out.append("The ebook check and fix is always free.")
    if (p.get("special") or {}).get("active"):
        out.append(f"After the 99-Day Special ends on December 31, 2026, the audit is {usd(p['audit']['regular_cents'])} "
                   f"and the Advanced Audit is {usd(p['advanced_audit']['regular_cents'])}.")
    f = p.get("founding")
    if f and f.get("left"):
        out.append(f"Founding Member price: {usd(f['price_cents'])} a month and {usd(f['book_price_cents'])} a book. "
                   f"{f['left']} of {f['total']} places are open.")
    elif f:
        out.append("All Founding Member places are taken.")
    return "\n".join(out)


def build_router(*, client_ip, get_prices, spine, db=None) -> APIRouter:
    """get_prices() -> the /api/pricing answer. spine(dict) -> the /api/specs/spine answer. Both async.
    With a database, the free AI answers first (free_ai.py); a saved AI key is only the backup."""
    router = APIRouter()
    recent, everyone = defaultdict(deque), deque()

    def _allow(ip: str):
        now, q = time.time(), recent[ip]
        while q and q[0] < now - 3600:
            q.popleft()
        while everyone and everyone[0] < now - 86400:
            everyone.popleft()
        if len(q) >= PER_HOUR or len(everyone) >= PER_DAY:
            raise HTTPException(429, "That's a lot of questions! Please try again later, or use the Help page.")
        q.append(now)
        everyone.append(now)
        if len(recent) > 5000:
            for k in [k for k, v in recent.items() if not v or v[-1] < now - 3600]:
                recent.pop(k, None)

    async def _live() -> str:
        today = f"Today is {datetime.now(PACIFIC):%A, %B %d, %Y}."
        try:
            prices = price_lines(await get_prices())
        except Exception:  # noqa: BLE001
            log.exception("assistant could not read prices")
            prices = "Prices can't be read right now. Don't quote any price. Send people to /pricing."
        return ("LIVE PRICES (read just now; these beat any other price, including earlier in this chat)\n"
                f"{today}\n{prices}")

    async def _spine_answer(args) -> tuple:
        try:
            return str(await spine(args)), False
        except Exception as e:  # noqa: BLE001  the AI gets told and asks for what's missing
            return f"Could not work that out: {getattr(e, 'detail', '') or 'check the values'}", True

    async def _free_answer(turns, live) -> str:
        messages = [{"role": "system", "content": f"{FACTS}\n\n{live}\n\n{RULES}"}]
        messages += [{"role": t.role, "content": t.text} for t in turns]
        tools = [{"type": "function", "function": {"name": SPINE_TOOL["name"], "description": SPINE_TOOL["description"],
                                                   "parameters": SPINE_TOOL["input_schema"]}}]
        for _ in range(3):
            msg = await free_ai.reply(db, messages, tools=tools, max_tokens=1500, temperature=0.2, limit=FREE_SHARE,
                                      timeout=45.0)
            if not msg["tool_calls"]:
                return msg["content"]
            messages.append({"role": "assistant", "content": msg["content"], "tool_calls": msg["tool_calls"]})
            for c in msg["tool_calls"]:
                try:
                    args = json.loads(c["function"]["arguments"])
                except (KeyError, TypeError, ValueError):
                    args = {}
                messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": (await _spine_answer(args))[0]})
        raise free_ai.FreeAIError("The chat kept asking for the spine calculator.")

    @router.post("/assistant")
    async def ask(payload: AskIn, request: Request):
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        free = db is not None and free_ai.on()
        if not key and not free:
            raise HTTPException(503, SORRY)
        turns = payload.messages[-KEEP:]
        while turns and turns[0].role != "user":
            turns = turns[1:]
        if not turns or turns[-1].role != "user":
            raise HTTPException(400, "Type a question first.")
        if len(turns[-1].text) > MAX_CHARS:
            raise HTTPException(400, "That's a long one. Please shorten your question a little.")
        _allow(client_ip(request))
        live = await _live()
        if free:
            try:
                return {"reply": await _free_answer(turns, live)}
            except free_ai.FreeAIError as e:
                log.warning("assistant: free AI: %s", e)
                if not key and e.used_up:
                    raise HTTPException(503, f"I've answered all I can for today. I'm back at {free_ai.starts_again()}. "
                                             "Until then, the Help page has the common answers, or email "
                                             "support@legenddary.com.")
                if not key:
                    raise HTTPException(502, SORRY)
        messages = [{"role": t.role, "content": t.text} for t in turns]
        system = [{"type": "text", "text": FACTS, "cache_control": {"type": "ephemeral"}},
                  {"type": "text", "text": f"{live}\n\n{RULES}"}]
        try:
            async with httpx.AsyncClient(timeout=40.0) as http:
                for _ in range(4):
                    r = await http.post("https://api.anthropic.com/v1/messages",
                                        headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                                        json={"model": MODEL, "max_tokens": 700, "system": system,
                                              "tools": [SPINE_TOOL], "messages": messages})
                    if r.status_code != 200:
                        log.warning("assistant: AI answered %s %s", r.status_code, r.text[:300])
                        raise HTTPException(502, SORRY)
                    data = r.json()
                    calls = [b for b in data["content"] if b.get("type") == "tool_use"]
                    if data.get("stop_reason") != "tool_use" or not calls:
                        text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text").strip()
                        if text:
                            return {"reply": text}
                        break
                    messages.append({"role": "assistant", "content": data["content"]})
                    results = []
                    for c in calls:
                        found, bad = await _spine_answer(c["input"])
                        results.append({"type": "tool_result", "tool_use_id": c["id"], "content": found, "is_error": bad})
                    messages.append({"role": "user", "content": results})
        except httpx.HTTPError as e:
            log.warning("assistant: could not reach the AI: %s", type(e).__name__)
        raise HTTPException(502, SORRY)

    return router
