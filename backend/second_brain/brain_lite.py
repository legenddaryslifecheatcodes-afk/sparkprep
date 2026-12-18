"""Brain-lite: one real model check, then a read-only report with owner delivery.

Brain-lite has no rules fallback and no canned output. If the model call fails,
no report is saved. It sends aggregate site numbers only: no lead names, emails,
phone numbers or customer text ever leave for the model.

Owner delivery uses the mail sender already configured in SparkPrep (Resend).
"""
from __future__ import annotations

import logging
import os
import time

from . import llm, store

logger = logging.getLogger("sparkprep.second_brain")

TEST_SYSTEM = "You are a connection test for SparkPrep. Reply with one JSON object only."
TEST_USER = 'Reply with exactly {"ok": true, "message": "groq connection works"} and nothing else.'


def _first_groq_model() -> str:
    models = llm._groq_models()
    return models[0] if models else llm.DEFAULT_GROQ_MODELS[0]


async def test_saved_groq(db, actor: dict | None = None) -> dict:
    """Make one real Groq call with the saved key. No retry and no fallback."""
    tested_at = store.now_iso()
    key = llm.groq_api_key()
    model = _first_groq_model()
    result = {
        "ok": False, "provider": "groq", "model": model, "http_status": None,
        "duration_ms": 0, "prompt_tokens": 0, "completion_tokens": 0,
        "error": "", "tested_at": tested_at,
    }
    if not key:
        result["error"] = "No saved Groq key."
        await _save_test(db, result, actor)
        return result

    import httpx

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": TEST_SYSTEM},
            {"role": "user", "content": TEST_USER},
        ],
        "max_tokens": 48,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(llm.GROQ_URL, headers=headers, json=payload)
        result["duration_ms"] = int((time.monotonic() - started) * 1000)
        result["http_status"] = r.status_code
        if r.status_code >= 400:
            result["error"] = f"Groq HTTP {r.status_code}: {(r.text or '')[:200]}"
            await _save_test(db, result, actor)
            return result
        data = r.json()
        choices = data.get("choices") or []
        if not choices:
            result["error"] = "Groq returned no choices."
            await _save_test(db, result, actor)
            return result
        content = (choices[0].get("message") or {}).get("content") or ""
        if isinstance(content, list):
            content = "".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
        parsed = llm.parse_json(str(content))
        usage = data.get("usage") or {}
        result["model"] = str(data.get("model") or model)
        result["prompt_tokens"] = int(usage.get("prompt_tokens") or 0)
        result["completion_tokens"] = int(usage.get("completion_tokens") or 0)
        if parsed.get("ok") is not True:
            result["error"] = "Groq replied, but not with the expected JSON."
        else:
            result["ok"] = True
    except Exception as exc:  # noqa: BLE001 - keep the short reason, never the key
        result["duration_ms"] = int((time.monotonic() - started) * 1000)
        result["error"] = f"Groq call failed: {str(exc)[:200]}"
    await _save_test(db, result, actor)
    return result


async def _save_test(db, result: dict, actor: dict | None) -> None:
    try:
        await store.insert(db, "sb_model_tests", {
            "provider": result.get("provider"),
            "model": result.get("model"),
            "ok": bool(result.get("ok")),
            "http_status": result.get("http_status"),
            "duration_ms": int(result.get("duration_ms") or 0),
            "prompt_tokens": int(result.get("prompt_tokens") or 0),
            "completion_tokens": int(result.get("completion_tokens") or 0),
            "error": str(result.get("error") or "")[:300],
            "tested_by": (actor or {}).get("id") or "admin",
        })
    except Exception as exc:
        logger.warning("second_brain model test log failed: %s", exc)
