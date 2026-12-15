"""Optional Claude client for the Second Brain agents.

Claude is OFF by default: the loop uses the built-in rules engine and makes no
Claude calls. To turn Claude on, set SB_USE_CLAUDE=1 and ANTHROPIC_API_KEY.
If a call fails, callers fall back to the rules engine, so the loop still runs.
"""
from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger("sparkprep.second_brain")

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"


class LLMUnavailable(Exception):
    pass


def llm_configured() -> bool:
    if os.environ.get("SB_DISABLE_LLM", "0") == "1":
        return False
    if os.environ.get("SB_USE_CLAUDE", "0") != "1":
        return False
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def model_name() -> str:
    return (os.environ.get("SB_MODEL") or os.environ.get("ANTHROPIC_SUPERVISOR_MODEL")
            or "claude-haiku-4-5-20251001")


def parse_json(text: str) -> dict:
    t = (text or "").strip()
    if t.startswith("```"):
        first = t.find("{")
        last = t.rfind("}")
        if first >= 0 and last > first:
            t = t[first:last + 1]
    try:
        data = json.loads(t)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    first, last = t.find("{"), t.rfind("}")
    if first >= 0 and last > first:
        data = json.loads(t[first:last + 1])
        if isinstance(data, dict):
            return data
    raise ValueError("model did not return a JSON object")


async def complete_json(system: str, user: str, max_tokens: int = 1800) -> dict:
    if not llm_configured():
        raise LLMUnavailable("Claude is turned off (set SB_USE_CLAUDE=1 and ANTHROPIC_API_KEY to turn it on)")
    import httpx

    payload = {
        "model": model_name(),
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    headers = {
        "x-api-key": os.environ["ANTHROPIC_API_KEY"],
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    async with httpx.AsyncClient(timeout=float(os.environ.get("SB_LLM_TIMEOUT", "60"))) as client:
        r = await client.post(ANTHROPIC_URL, headers=headers, json=payload)
    if r.status_code >= 400:
        raise RuntimeError(f"Claude HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    return parse_json(text)
