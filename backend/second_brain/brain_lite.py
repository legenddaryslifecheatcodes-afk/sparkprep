"""Brain-lite: real model checks, a read-only report, and owner email delivery.

Brain-lite has no rules fallback and no canned output. If the model call fails,
no report is saved. It sends aggregate site numbers only: no lead names, emails,
phone numbers or customer text ever leave for the model.

Owner delivery uses the mail sender already configured in SparkPrep (Resend).
"""
from __future__ import annotations

import html
import json
import logging
import os
import time

from . import llm, store
from .core import collect_metrics

logger = logging.getLogger("sparkprep.second_brain")

TEST_SYSTEM = "You are a connection test for SparkPrep. Reply with one JSON object only."
TEST_USER = 'Reply with exactly {"ok": true, "message": "groq connection works"} and nothing else.'

REPORT_SYSTEM = (
    "You are Brain-lite, the read-only Second Brain overseer for SparkPrep and Legenddary Spark Force "
    "(the LSF Department). You get one snapshot of real site numbers. All 20 LSF positions are empty "
    "and no agent runs. Use only the numbers in the snapshot. Never invent a number, fact, price or "
    "customer count. Keep the text short and clear. Use simple English, short sentences, active voice. "
    "Do not mention Claude or Anthropic. Reply with one JSON object only, with these exact keys: "
    '{"title":"short report title","summary":"2 to 4 short sentences",'
    '"good":["2 to 4 short points"],"bad":["2 to 4 short points"],'
    '"ugly":["1 to 3 short points"],"owner_actions":["2 to 4 short actions"]}'
)
_LIST_KEYS = ("good", "bad", "ugly", "owner_actions")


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
        "max_tokens": 512,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post(llm.GROQ_URL, headers=headers, json=payload)
            low = (r.text or "").lower()
            if r.status_code == 400 and ("json_validate_failed" in low or "response_format" in low):
                payload.pop("response_format", None)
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


# ----------------------------------------------------------------------------- Brain-lite report


def _report_snapshot(metrics: dict) -> dict:
    """Aggregate, traceable numbers only. No lead names, emails, phones or text."""
    leads = metrics.get("leads") or {}
    traffic = metrics.get("traffic") or {}
    rev = metrics.get("revenue") or {}
    fc = metrics.get("free_checks") or {}
    product = metrics.get("product") or {}
    site_leads = metrics.get("site_leads") or {}
    outreach = metrics.get("outreach") or {}
    return {
        "date_utc": metrics.get("today"),
        "leads": {k: leads.get(k) for k in ("total", "unclassified", "vault", "new_last_24h", "excluded_test")},
        "lead_status_counts": leads.get("by_status") or {},
        "free_checks": {"total": fc.get("total"), "excluded_test": fc.get("excluded_test")},
        "pageviews_today": traffic.get("todays_pageviews"),
        "revenue": {"total_dollars": rev.get("total_dollars"), "paid_count": rev.get("paid_count")},
        "product": {"registered_users": product.get("registered_users"), "member_users": product.get("member_users")},
        "site_leads": {"total": site_leads.get("total"), "excluded_test": site_leads.get("excluded_test")},
        "outreach": {k: outreach.get(k) for k in ("drafted", "sent", "failed")},
        "positions": {"total": 20, "filled": 0, "empty": 20,
                      "note": "All 20 LSF positions are empty. No agent runs."},
    }


def _clean_text(value, key: str, max_len: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a non-empty string")
    return value.strip()[:max_len]


def _validate_report(data) -> dict:
    if not isinstance(data, dict):
        raise ValueError("model output must be a JSON object")
    out = {
        "title": _clean_text(data.get("title"), "title", 200),
        "summary": _clean_text(data.get("summary"), "summary", 2000),
    }
    for key in _LIST_KEYS:
        items = data.get(key)
        if not isinstance(items, list) or not items:
            raise ValueError(f"{key} must be a non-empty list")
        clean = []
        for item in items[:6]:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"each {key} item must be a non-empty string")
            clean.append(item.strip()[:500])
        if not clean:
            raise ValueError(f"{key} must be a non-empty list")
        out[key] = clean
    blob = json.dumps(out).lower()
    if "claude" in blob or "anthropic" in blob:
        raise ValueError("report mentions a banned provider")
    return out


async def _call_report_model(snapshot: dict) -> dict:
    """Make one real Groq call for the report. No rules fallback."""
    key = llm.groq_api_key()
    model = _first_groq_model()
    result = {"ok": False, "text": "", "model": model, "http_status": None,
              "prompt_tokens": 0, "completion_tokens": 0, "duration_ms": 0, "error": ""}
    if not key:
        result["error"] = "No saved Groq key."
        return result

    import httpx

    user_text = llm.scrub_free_text(json.dumps(snapshot, sort_keys=True, indent=2))
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": REPORT_SYSTEM},
            {"role": "user", "content": "Real site snapshot:\n" + user_text},
        ],
        "max_tokens": 1600,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(llm.GROQ_URL, headers=headers, json=payload)
            low = (r.text or "").lower()
            if r.status_code == 400 and ("json_validate_failed" in low or "response_format" in low):
                payload.pop("response_format", None)
                r = await client.post(llm.GROQ_URL, headers=headers, json=payload)
        result["duration_ms"] = int((time.monotonic() - started) * 1000)
        result["http_status"] = r.status_code
        if r.status_code >= 400:
            result["error"] = f"Groq HTTP {r.status_code}: {(r.text or '')[:200]}"
            return result
        data = r.json()
        choices = data.get("choices") or []
        if not choices:
            result["error"] = "Groq returned no choices."
            return result
        content = (choices[0].get("message") or {}).get("content") or ""
        if isinstance(content, list):
            content = "".join(str(p.get("text") or "") for p in content if isinstance(p, dict))
        usage = data.get("usage") or {}
        result["model"] = str(data.get("model") or model)
        result["prompt_tokens"] = int(usage.get("prompt_tokens") or 0)
        result["completion_tokens"] = int(usage.get("completion_tokens") or 0)
        result["text"] = str(content)
        result["ok"] = True
    except Exception as exc:  # noqa: BLE001 - keep the short reason, never the key
        result["duration_ms"] = int((time.monotonic() - started) * 1000)
        result["error"] = f"Groq call failed: {str(exc)[:200]}"
    return result


async def run_brain_lite(db, actor: dict | None = None) -> dict:
    """Run Brain-lite once: real model call, strict check, report, owner email.

    Nothing is changed except new sb_reports, sb_deliveries and sb_audit rows.
    """
    snapshot = _report_snapshot(await collect_metrics(db))
    call = await _call_report_model(snapshot)
    if not call.get("ok"):
        return {"ok": False, "error": call.get("error") or "Model call failed.",
                "report": None, "delivery": None, "model": call.get("model")}
    try:
        report = _validate_report(llm.parse_json(call.get("text") or ""))
    except Exception as exc:
        return {"ok": False, "error": f"Invalid model output: {str(exc)[:200]}",
                "report": None, "delivery": None, "model": call.get("model")}

    rid = store.new_id()
    created_at = store.now_iso()
    body = {
        **report,
        "snapshot": snapshot,
        "read_only": True,
        "model": call.get("model"),
        "trace": {
            "provider": "groq", "model": call.get("model"),
            "http_status": call.get("http_status"),
            "prompt_tokens": call.get("prompt_tokens"),
            "completion_tokens": call.get("completion_tokens"),
            "duration_ms": call.get("duration_ms"),
        },
    }
    await store.insert(db, "sb_reports", {
        "id": rid, "kind": "brain_lite", "team": "brain", "title": report["title"],
        "cycle_id": "", "engine": "groq", "model": call.get("model"),
        "created_at": created_at, "body": body,
    })

    owner_email = str((actor or {}).get("email") or os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    delivery = await _deliver_report(db, rid, report, snapshot, owner_email)
    body["delivery"] = delivery
    await store.update(db, "sb_reports", rid, {"body": body, "delivery": delivery})
    return {
        "ok": True,
        "report": {"id": rid, "kind": "brain_lite", "title": report["title"], "engine": "groq",
                   "model": call.get("model"), "created_at": created_at, "body": body},
        "delivery": delivery,
    }


def _message_lines(report: dict, snapshot: dict) -> list[str]:
    leads = snapshot.get("leads") or {}
    fc = snapshot.get("free_checks") or {}
    rev = snapshot.get("revenue") or {}
    product = snapshot.get("product") or {}
    return [
        report["title"],
        "",
        report["summary"],
        "",
        "Good:",
        *[f"- {x}" for x in report["good"]],
        "",
        "Bad:",
        *[f"- {x}" for x in report["bad"]],
        "",
        "Ugly:",
        *[f"- {x}" for x in report["ugly"]],
        "",
        "Owner actions:",
        *[f"- {x}" for x in report["owner_actions"]],
        "",
        f"Real site numbers used (UTC date {snapshot.get('date_utc')}):",
        f"- Leads: {leads.get('total')} total, {leads.get('new_last_24h')} new in 24h, {leads.get('vault')} in the Lead Vault",
        f"- Lead status counts: {json.dumps(snapshot.get('lead_status_counts') or {}, sort_keys=True)}",
        f"- Free checks: {fc.get('total')} total",
        f"- Page views today: {snapshot.get('pageviews_today')}",
        f"- Paid revenue: ${float(rev.get('total_dollars') or 0):.2f} from {rev.get('paid_count')} payment(s)",
        f"- Registered accounts: {product.get('registered_users')}, members: {product.get('member_users')}",
        "",
        "All 20 LSF positions are empty. No manager runs. Brain-lite is read-only and changed no record.",
    ]


async def _deliver_report(db, report_id: str, report: dict, snapshot: dict, to_email: str) -> dict:
    delivery = {"channel": "email", "to": to_email, "status": "not_sent", "error": "",
                "sent_at": "", "report_id": report_id}
    if not to_email or "@" not in to_email:
        delivery["status"] = "failed"
        delivery["error"] = "No owner email was found."
        await _save_delivery(db, delivery)
        return delivery
    try:
        from password_reset import send_email
    except Exception as exc:  # noqa: BLE001
        delivery["status"] = "failed"
        delivery["error"] = f"Email sender is not available: {str(exc)[:200]}"
        await _save_delivery(db, delivery)
        return delivery

    lines = _message_lines(report, snapshot)
    text = "\n".join(lines) + f"\n\nReport ID: {report_id}\n"
    html_text = "<br>".join(html.escape(line) for line in lines)
    html_text += f'<br><br><span style="color:#666">Report ID: {html.escape(report_id)}</span>'
    subject = f"SparkPrep Brain-lite report: {report['title']}"[:200]
    ok, err = await send_email(db, to_email, subject, text, html_text)
    now = store.now_iso()
    if ok:
        delivery["status"] = "sent"
        delivery["sent_at"] = now
    else:
        delivery["status"] = "failed"
        delivery["error"] = str(err or "Email send failed.")[:300]
    await _save_delivery(db, delivery)
    return delivery


async def _save_delivery(db, delivery: dict) -> None:
    try:
        await store.insert(db, "sb_deliveries", dict(delivery))
    except Exception as exc:
        logger.warning("second_brain delivery log failed: %s", exc)


# ----------------------------------------------------------------------------- context and dashboard text


CORE_MODEL_CONTEXT = (
    "All 20 LSF positions are empty; no manager or staff agent runs. Brain-lite is a read-only helper: "
    "it can make one real model call with the saved Groq key, write a read-only Good, Bad and Ugly report "
    "from real aggregate site numbers, and email it to the owner with the saved mail sender. Brain-lite "
    "changes no site record and writes no outreach, public content or social posts."
)


def apply_core_context() -> None:
    """Keep the company model context in core._build_context in line with Brain-lite."""
    from . import core as _core

    if getattr(_core, "_brain_lite_context_patched", False):
        return
    original = _core._build_context

    async def build_context(db, cycle):
        ctx = await original(db, cycle)
        company = dict(ctx.get("company") or {})
        company["model"] = CORE_MODEL_CONTEXT
        ctx["company"] = company
        return ctx

    _core._build_context = build_context
    _core._brain_lite_context_patched = True


def apply_dashboard() -> None:
    """Show Brain-lite reports (good, bad, ugly, owner actions) in the dashboard."""
    from . import dashboard as _dashboard

    if getattr(_dashboard, "_brain_lite_patched", False):
        return
    html_doc = _dashboard.DASHBOARD_HTML

    old_kind = "  const kind = r.kind === 'oversight' ? 'Second Brain' : r.kind === 'brain_daily' ? 'Second Brain daily' : r.kind;"
    new_kind = ("  const kind = r.kind === 'oversight' ? 'Second Brain' : r.kind === 'brain_daily' ? "
                "'Second Brain daily' : r.kind === 'brain_lite' ? 'Brain-lite' : r.kind;")
    if html_doc.count(old_kind) != 1:
        raise RuntimeError("Brain-lite dashboard patch: report kind anchor missing")
    html_doc = html_doc.replace(old_kind, new_kind, 1)

    old_summary = "  bodyHtml += '<div>' + esc(b.summary || '') + '</div>';"
    new_summary = (
        "  bodyHtml += '<div>' + esc(b.summary || '') + '</div>';\n"
        "  if (b.good) bodyHtml += '<b>Good</b>' + list(b.good);\n"
        "  if (b.bad) bodyHtml += '<b>Bad</b>' + list(b.bad);\n"
        "  if (b.ugly) bodyHtml += '<b>Ugly</b>' + list(b.ugly);\n"
        "  if (b.owner_actions) bodyHtml += '<b>Owner actions</b>' + list(b.owner_actions);\n"
        "  if (b.delivery) bodyHtml += '<div class=\"muted small\">Owner email: ' + esc(b.delivery.status || '') + "
        "(b.delivery.to ? ' to ' + esc(b.delivery.to) : '') + '</div>';"
    )
    if html_doc.count(old_summary) != 1:
        raise RuntimeError("Brain-lite dashboard patch: report summary anchor missing")
    html_doc = html_doc.replace(old_summary, new_summary, 1)

    old_reports_tag = ('<h2>Reports <span class="tag">No reports: all 20 LSF positions are empty and '
                       'the overseer is not built.</span></h2>')
    new_reports_tag = ('<h2>Reports <span class="tag">Brain-lite writes read-only reports from real site '
                       'numbers. No manager runs.</span></h2>')
    if html_doc.count(old_reports_tag) == 1:
        html_doc = html_doc.replace(old_reports_tag, new_reports_tag, 1)

    _dashboard.DASHBOARD_HTML = html_doc
    _dashboard._brain_lite_patched = True
