"""AI model client for the Second Brain agents.

Free Groq models are used for Marketing and Promotions only. Sales, Acquisitions &
Leads and the Second Brain keep private data off free providers. Claude stays
opt-in: SB_USE_CLAUDE=1 AND ANTHROPIC_API_KEY are both required.

If no model works, callers fall back to the built-in rules engine, so the loop
never stops and never invents numbers.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path

logger = logging.getLogger("sparkprep.second_brain")

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"
DEFAULT_GROQ_MODELS = ("openai/gpt-oss-20b", "qwen/qwen3.8-27b")
GROQ_KEY_FILE = "groq_api_key.txt"
FREE_TEAMS = {"marketing", "promotions"}

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")


class LLMUnavailable(Exception):
    pass


def _off() -> bool:
    return os.environ.get("SB_DISABLE_LLM", "0") == "1"


def _saved_groq_key() -> str:
    try:
        p = Path(os.environ.get("DATA_DIR") or "/var/data") / GROQ_KEY_FILE
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""
    except Exception:
        return ""


def groq_api_key() -> str:
    if _off():
        return ""
    return (os.environ.get("GROQ_API_KEY") or "").strip() or _saved_groq_key()


def groq_configured() -> bool:
    return bool(groq_api_key())


def claude_configured() -> bool:
    if _off():
        return False
    if os.environ.get("SB_USE_CLAUDE", "0") != "1":
        return False
    return bool((os.environ.get("ANTHROPIC_API_KEY") or "").strip())


def llm_configured() -> bool:
    """True when Groq or an opted-in Claude model is available."""
    return groq_configured() or claude_configured()


def active_provider() -> str:
    if groq_configured():
        return "groq"
    if claude_configured():
        return "claude"
    return ""


def free_model_for(agent) -> bool:
    """Only Marketing and Promotions positions may use the free Groq model."""
    if _off() or not groq_configured():
        return False
    return str(getattr(agent, "team", "") or "").lower() in FREE_TEAMS


def model_name() -> str:
    return (os.environ.get("SB_MODEL") or os.environ.get("ANTHROPIC_SUPERVISOR_MODEL")
            or DEFAULT_ANTHROPIC_MODEL)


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


def scrub_free_text(text: str) -> str:
    """Never send an email address or phone number to a free provider."""
    t = _EMAIL_RE.sub("[email]", text or "")
    return _PHONE_RE.sub("[phone]", t)


def _validate_output(data: dict, schema_hint: str) -> dict:
    if not isinstance(data, dict):
        raise ValueError("output must be a JSON object")
    hint = schema_hint or ""
    if hint.lstrip().startswith('{"leads"'):
        leads = data.get("leads")
        if not isinstance(leads, list):
            raise ValueError("leads must be a list")
        for item in leads:
            if not isinstance(item, dict):
                raise ValueError("each lead must be an object")
        return data
    if '"findings"' in hint:
        findings = data.get("findings")
        if not isinstance(findings, list):
            raise ValueError("findings must be a list")
        for item in findings:
            if not isinstance(item, dict) or not str(item.get("title") or "").strip() \
                    or not str(item.get("detail") or "").strip():
                raise ValueError("each finding needs a title and detail")
    if '"recommendations"' in hint:
        recs = data.get("recommendations")
        if not isinstance(recs, list):
            raise ValueError("recommendations must be a list")
        for item in recs:
            if not isinstance(item, dict) or not str(item.get("title") or "").strip() \
                    or not str(item.get("detail") or "").strip():
                raise ValueError("each recommendation needs a title and detail")
    if '"report"' in hint:
        report = data.get("report")
        if not isinstance(report, dict) or not str(report.get("title") or "").strip() \
                or not str(report.get("summary") or "").strip():
            raise ValueError("report needs a title and summary")
    content = data.get("public_content")
    if content is not None:
        if not isinstance(content, list):
            raise ValueError("public_content must be a list")
        fabrications = re.compile(
            r"\b\d+(?:\.\d+)?\s*%|\b(?:thousands|millions)\s+of\b"
            r"|\bhelped\s+(?:over\s+)?[\d,]+\b"
            r"|\b[\d,]+\+?\s+(?:authors|writers|books|readers|customers|users)\b",
            re.I,
        )
        for item in content:
            if not isinstance(item, dict) or not str(item.get("channel") or "").strip() \
                    or not str(item.get("body") or "").strip():
                raise ValueError("each public_content item needs a channel and body")
            public_text = " ".join(str(item.get(k) or "") for k in ("title", "hook", "body", "cta"))
            if fabrications.search(public_text):
                raise ValueError("public_content must not invent statistics or customer counts")
    if '"public_content"' in hint and '"strategy"' not in hint and not content:
        raise ValueError("public_content must include at least one ready-to-publish item")
    return data


_SECOND_MODEL_AGENTS = {"mkt-2", "mkt-mgr", "prm-1", "prm-3"}


def _groq_models_for(agent_id: str) -> list[str]:
    """Spread free calls across the two free models to use both rate limits."""
    models = _groq_models()
    if len(models) < 2:
        return models
    shift = 1 if str(agent_id or "") in _SECOND_MODEL_AGENTS else 0
    return models[shift:] + models[:shift]


def _groq_models() -> list[str]:
    raw = (os.environ.get("SB_GROQ_MODELS") or "").strip()
    if raw:
        models = [m.strip() for m in raw.split(",") if m.strip()]
        if models:
            return models
    single = (os.environ.get("SB_GROQ_MODEL") or "").strip()
    if single:
        return [single]
    return list(DEFAULT_GROQ_MODELS)


def _int_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, "") or default)
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _float_env(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, "") or default)
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


async def complete_json(system: str, user: str, max_tokens: int = 1800) -> dict:
    """Claude (opt-in private provider) for positions that need it."""
    if not claude_configured():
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


async def complete_groq(*, agent_id: str, system: str, user: str, schema_hint: str,
                       max_tokens: int = 1800) -> dict:
    """Call a free Groq model and return validated JSON. No private fields leave."""
    key = groq_api_key()
    if not key:
        return {"ok": False, "engine": "rules", "error": "Groq is not configured"}
    import httpx

    text_limit = _int_env("SB_FREE_MAX_INPUT_CHARS", 8000)
    out_limit = min(max_tokens, _int_env("SB_FREE_MAX_OUTPUT_TOKENS", 1800))
    timeout = _float_env("SB_LLM_TIMEOUT", 60.0)
    retry_wait = _float_env("SB_RETRY_WAIT_SECONDS", 2.0)
    system_text = scrub_free_text(system)
    user_text = scrub_free_text(user)[:text_limit]
    errors: list[str] = []
    headers = {"content-type": "application/json", "authorization": f"Bearer {key}"}

    async with httpx.AsyncClient(timeout=timeout) as client:
        for model in _groq_models_for(agent_id):
            payload = {
                "model": model,
                "max_tokens": out_limit,
                "temperature": 0.2,
                "messages": [{"role": "system", "content": system_text},
                             {"role": "user", "content": user_text}],
                "response_format": {"type": "json_object"},
            }
            reply = None
            err = ""
            for attempt in (1, 2):
                started = time.monotonic()
                try:
                    r = await client.post(GROQ_URL, headers=headers, json=payload)
                    if r.status_code == 400 and "response_format" in (r.text or "").lower():
                        payload.pop("response_format", None)
                        r = await client.post(GROQ_URL, headers=headers, json=payload)
                except httpx.TimeoutException:
                    err = f"Groq {model} timed out after {timeout:g}s"
                    if attempt == 1:
                        await asyncio.sleep(min(retry_wait, 6.0))
                        continue
                    break
                except httpx.HTTPError as exc:
                    err = f"Groq connection error: {str(exc)[:160]}"
                    if attempt == 1:
                        await asyncio.sleep(min(retry_wait, 6.0))
                        continue
                    break
                if r.status_code >= 400:
                    err = f"Groq {model} HTTP {r.status_code}: {(r.text or '')[:200]}"
                    retryable = r.status_code in (408, 409, 425, 429) or r.status_code >= 500
                    if retryable and attempt == 1:
                        wait = 15.0 if r.status_code == 429 else min(retry_wait, 6.0)
                        try:
                            header = float(r.headers.get("retry-after") or 0)
                            if header > 0:
                                wait = max(header, retry_wait)
                        except (TypeError, ValueError):
                            pass
                        await asyncio.sleep(min(wait, 35.0))
                        continue
                    break
                try:
                    data = r.json()
                    choices = data.get("choices") or []
                    if not choices:
                        raise ValueError("returned no choices")
                    content = (choices[0].get("message") or {}).get("content") or ""
                    if isinstance(content, list):
                        content = "".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
                    out = _validate_output(parse_json(str(content)), schema_hint)
                    logger.info("second_brain Groq call ok (%s, %s, %d ms)",
                                agent_id, data.get("model") or model, int((time.monotonic() - started) * 1000))
                    return {"ok": True, "out": out, "engine": "groq",
                            "provider": "groq", "model": str(data.get("model") or model)}
                except Exception as exc:
                    err = f"Groq {model} invalid output: {str(exc)[:160]}"
                    break
            if err:
                errors.append(err)
                logger.warning("second_brain Groq failed (%s, %s): %s", agent_id, model, err[:200])
    return {"ok": False, "engine": "rules", "error": "; ".join(errors) or "No Groq model worked"}
