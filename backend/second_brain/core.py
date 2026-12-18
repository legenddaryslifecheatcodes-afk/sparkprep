"""Context, prompts, rules fallback and persistence helpers for the Second Brain loop.

Split out of orchestrator.py so no single file is too large.
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

import traffic as _traffic

from . import llm, store
from .leads import HOT, WARM, COLD, NURTURE, UNCLASSIFIED, rule_score, vault_threshold
from .org import AGENTS, BUCKETS, COMPANY_BRIEF, CRM_STAGES, TEAMS, get_agent
from .store import new_id, now_iso, today_str

logger = logging.getLogger("sparkprep.second_brain")

ANALYSIS_SCHEMA = (
    '{"findings":[{"title":"short title","detail":"what the data shows","metrics":{},"confidence":0.0}],'
    '"recommendations":[{"title":"short title","detail":"concrete action","priority":3}],'
    '"notes":"one short sentence"}'
)
MANAGER_SCHEMA = (
    '{"findings":[...],"recommendations":[...],'
    '"strategy":{"title":"short title","body":"the full strategy, short clear lines"},'
    '"handoff":{"summary":"one short paragraph for the next team","items":[]},'
    '"notes":"one short sentence"}'
)
PROMO_SCHEMA = (
    '{"findings":[{"title":"short title","detail":"what the data shows","metrics":{},"confidence":0.0}],'
    '"recommendations":[{"title":"short title","detail":"concrete action","priority":3}],'
    '"public_content":[{"channel":"facebook|instagram|tiktok|x|youtube|linkedin|forum|multi-channel",'
    '"format":"post|video_script|poster|forum_post|engagement_reply","title":"short title",'
    '"when":"day or time to publish","hook":"first line or headline","body":"full ready-to-publish text or script",'
    '"cta":"call to action with the link","hashtags":["tag"],'
    '"asset":"poster layout or video shot list","engagement":"how to reply and engage","status":"draft_ready"}],'
    '"calendar":[{"day":"Day 1","channel":"...","deliverable":"...","goal":"..."}],'
    '"notes":"one short sentence"}'
)
PROMO_MANAGER_SCHEMA = (
    '{"findings":[...],"recommendations":[...],'
    '"public_content":[{"channel":"facebook|instagram|tiktok|x|youtube|linkedin|forum|multi-channel",'
    '"format":"post|video_script|poster|forum_post|engagement_reply","title":"short title",'
    '"when":"day or time to publish","hook":"first line or headline","body":"full ready-to-publish text or script",'
    '"cta":"call to action with the link","hashtags":["tag"],'
    '"asset":"poster layout or video shot list","engagement":"how to reply and engage","status":"draft_ready"}],'
    '"calendar":[{"day":"Day 1","channel":"...","deliverable":"...","goal":"..."}],'
    '"strategy":{"title":"short title","body":"the full strategy, short clear lines"},'
    '"handoff":{"summary":"one short paragraph for Sales with the public content package","items":[]},'
    '"notes":"one short sentence"}'
)
LEAD_SCHEMA = (
    '{"leads":[{"id":"lead id from the batch","bucket":"hot|warm|cold|nurture",'
    '"score":0,"tags":["tag"],"reason":"why","next_action":"what to do next"}],"notes":"one short sentence"}'
)
REPORT_SCHEMA = (
    '{"findings":[...],"recommendations":[...],'
    '"report":{"title":"report title","summary":"short summary","what_worked":["..."],"what_failed":["..."],'
    '"weaknesses":["..."],"needs_attention":["..."],"feedback_to_marketing":"direct feedback for the next loop"},'
    '"handoff":{"summary":"direct feedback for Marketing","items":[]},"notes":"one short sentence"}'
)
BRAIN_SCHEMA = (
    '{"findings":[...],"recommendations":[...],'
    '"report":{"title":"report title","summary":"short summary","department_status":{"marketing":"...","promotions":"...",'
    '"sales":"...","acquisitions":"...","leads":"..."},"risks":["..."],"actions":["..."]},"notes":"one short sentence"}'
)

# ----------------------------------------------------------------------------- context

def _mask(email: str | None) -> str:
    e = (email or "").strip()
    if "@" not in e:
        return e[:3] + "***" if e else ""
    user, dom = e.split("@", 1)
    return f"{user[:2]}***@{dom}"


async def _revenue(db) -> dict:
    cents = {"audit_standard": 0, "audit_advanced": 0, "book_pass": 0, "subscription": 0, "other": 0}
    counts = {k: 0 for k in cents}
    # Current pricing writes product="subscription" (plan "member"). The older tier names are kept for old sales.
    subs = {"author", "creator_pro", "publisher", "studio", "member", "subscription"}
    paid_count = 0
    for tx in await store.all_docs(db, "payment_transactions"):
        if tx.get("payment_status") != "paid":
            continue
        paid_count += 1
        amount = int(tx.get("amount") or 0)
        product = tx.get("product") or ""
        if product == "audit_099":
            key = "audit_standard"
        elif product == "advanced_interior_check":
            key = "audit_advanced"
        elif product == "book_pass":
            key = "book_pass"
        elif product in subs:
            key = "subscription"
        else:
            key = "other"
        cents[key] += amount
        counts[key] += 1
    total = sum(cents.values())
    return {"total_dollars": round(total / 100, 2), "paid_count": paid_count, "by_product": {k: round(v / 100, 2) for k, v in cents.items()}, "transaction_counts": counts}


async def collect_metrics(db) -> dict:
    all_leads = await store.all_docs(db, "sb_leads")
    leads = [l for l in all_leads if not _traffic.is_test_lead(l)]
    test_lead_ids = {l.get("id") for l in all_leads if _traffic.is_test_lead(l)}
    by_bucket = Counter((l.get("bucket") or UNCLASSIFIED) for l in leads)
    by_status = Counter((l.get("status") or "new") for l in leads)
    vault_all = await store.all_docs(db, "sb_vault")
    vault = [v for v in vault_all if v.get("lead_id") not in test_lead_ids and not _traffic.is_test_lead(v)]
    users = await store.all_docs(db, "users")
    registered = sum(1 for u in users if not u.get("is_guest") and not _traffic.is_test_email(u.get("email") or ""))
    guests = sum(1 for u in users if u.get("is_guest"))
    members = sum(1 for u in users if u.get("tier") == "member" and not _traffic.is_test_email(u.get("email") or ""))
    today = today_str()
    pv_today_docs = [p for p in await store.all_docs(db, "pageviews", day=today) if p.get("event", "pageview") == "pageview"]
    pv_today = [p for p in pv_today_docs if _traffic.is_real_pageview(p)]
    pv_excluded = {
        "owner": sum(1 for p in pv_today_docs if (p.get("visitor_kind") == "owner" or p.get("exclude_reason") == "owner") and not p.get("bot")),
        "second_brain": sum(1 for p in pv_today_docs if p.get("visitor_kind") == "second_brain"),
        "bot": sum(1 for p in pv_today_docs if p.get("bot") or p.get("visitor_kind") in ("bot", "crawler")),
    }
    claims_all = await store.all_docs(db, "free_audit_claims")
    claims = [c for c in claims_all if not _traffic.is_test_email(c.get("email") or c.get("claimed_email") or "")]
    site_leads_all = await store.all_docs(db, "leads")
    site_leads = [sl for sl in site_leads_all if not _traffic.is_test_email(sl.get("email") or "")]
    source_counter: Counter = Counter()
    for sl in site_leads:
        for s in (sl.get("sources") or ["unknown"]):
            source_counter[s or "unknown"] += 1
    outreach = await store.all_docs(db, "sb_outreach")
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    sig_counter: Counter = Counter()
    snapshot = None
    for sig in await store.all_docs(db, "sb_signals"):
        if (sig.get("created_at") or "") >= cutoff:
            sig_counter[sig.get("kind") or "unknown"] += 1
        if sig.get("kind") == "site_snapshot" and (snapshot is None or (sig.get("created_at") or "") > (snapshot.get("created_at") or "")):
            snapshot = sig

    return {
        "generated_at": now_iso(),
        "today": today,
        "leads": {
            "total": len(leads),
            "unclassified": by_bucket.get(UNCLASSIFIED, 0),
            "by_bucket": {b: by_bucket.get(b, 0) for b in BUCKETS},
            "by_status": {s: by_status.get(s, 0) for s in CRM_STAGES},
            "vault": len(vault),
            "new_last_24h": sum(1 for l in leads if (l.get("created_at") or "") >= cutoff),
            "excluded_test": len(all_leads) - len(leads),
        },
        "product": {"registered_users": registered, "guest_users": guests, "member_users": members},
        "traffic": {"todays_pageviews": len(pv_today), "excluded_today": pv_excluded},
        "free_checks": {"total": len(claims), "excluded_test": len(claims_all) - len(claims)},
        "revenue": await _revenue(db),
        "outreach": {
            "drafted": sum(1 for o in outreach if o.get("status") == "draft"),
            "sent": sum(1 for o in outreach if o.get("status") == "sent"),
            "failed": sum(1 for o in outreach if o.get("status") == "failed"),
            "total": len(outreach),
        },
        "site_leads": {"total": len(site_leads), "excluded_test": len(site_leads_all) - len(site_leads), "sources": dict(source_counter.most_common(12))},
        "signals_24h": dict(sig_counter.most_common(20)),
        "site_snapshot": {"ok": (snapshot or {}).get("payload", {}).get("ok", False), "pages": [(snapshot or {}).get("payload", {}).get("pages", [])]},
    }


async def _ingest_site_snapshot(db, cycle_id: str) -> None:
    """Fetch the live SparkPrep pages (public HTML) so Marketing works on real page data."""
    if os.environ.get("SB_FETCH_SITE", "1") == "0":
        return
    base = (os.environ.get("FRONTEND_URL") or "https://sparkprep.legenddary.com").rstrip("/")
    pages: list[dict] = []
    try:
        import httpx
        async with httpx.AsyncClient(timeout=float(os.environ.get("SB_SITE_TIMEOUT", "8")), follow_redirects=True) as client:
            for path in ("/", "/guides/", "/tools/"):
                try:
                    r = await client.get(base + path, headers={"user-agent": "SparkPrepSecondBrain/1.0"})
                    ctype = r.headers.get("content-type", "")
                    if r.status_code == 200 and "html" in ctype:
                        pages.append(_parse_page(path, r.text))
                except Exception as exc:
                    logger.info("second_brain site fetch %s failed: %s", path, exc)
    except Exception as exc:
        logger.info("second_brain site fetch skipped: %s", exc)
    await db.sb_signals.insert_one({
        "id": new_id(), "cycle_id": cycle_id, "source": "site", "kind": "site_snapshot",
        "payload": {"base": base, "ok": bool(pages), "pages": pages}, "created_at": now_iso(),
    })


def _parse_page(path: str, html: str) -> dict:
    title_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)', html, re.I)
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    h1 = len(re.findall(r"<h1[\s>]", body, re.I))
    h2 = len(re.findall(r"<h2[\s>]", body, re.I))
    text = re.sub(r"<[^>]+>", " ", body)
    text = re.sub(r"\s+", " ", text).strip()
    links = re.findall(r'href=["\']([^"\'#]+)', body, re.I)
    internal_guides = {l for l in links if "/guides/" in l}
    return {
        "path": path,
        "title": (title_m.group(1).strip()[:160] if title_m else ""),
        "description": (desc_m.group(1).strip()[:300] if desc_m else ""),
        "h1": h1, "h2": h2, "words": len(text.split()),
        "links": len(links), "guide_links": len(internal_guides),
    }


async def _latest_snapshot(db) -> dict:
    best = None
    for sig in await store.all_docs(db, "sb_signals", kind="site_snapshot"):
        if best is None or (sig.get("created_at") or "") > (best.get("created_at") or ""):
            best = sig
    payload = (best or {}).get("payload") or {}
    return {"base": payload.get("base", ""), "ok": payload.get("ok", False), "pages": payload.get("pages", [])}


async def _sync_site_leads(db) -> int:
    """Bring real SparkPrep leads/claims into the Second Brain lead store. Never duplicates an email."""
    existing = {l.get("email") for l in await store.all_docs(db, "sb_leads")}
    now = now_iso()
    added = 0

    for lead in await store.all_docs(db, "leads"):
        email = (lead.get("email") or "").strip().lower()
        if not email or _traffic.is_test_email(email) or email in existing:
            continue
        sources = " ".join(lead.get("sources") or []) or "free_tool"
        times = int(lead.get("times_used") or 1)
        await db.sb_leads.insert_one({
            "id": new_id(), "email": email, "name": "", "phone": "", "company": "", "interest": "",
            "source": sources[:200], "times_used": times,
            "signals": {"free_tool_email": True, "times_used": times},
            "score": 0, "bucket": UNCLASSIFIED, "status": "new", "tags": [], "reason": "", "next_action": "",
            "assigned_to": None, "created_at": lead.get("first_seen") or now, "updated_at": now,
        })
        existing.add(email)
        added += 1

    for claim in await store.all_docs(db, "free_audit_claims"):
        email = (claim.get("email") or claim.get("claimed_email") or "").strip().lower()
        if not email or _traffic.is_test_email(email):
            continue
        found = await store.all_docs(db, "sb_leads", email=email)
        if not found:
            await db.sb_leads.insert_one({
                "id": new_id(), "email": email, "name": "", "phone": "", "company": "", "interest": "free book check",
                "source": "free_book_check", "times_used": 1,
                "signals": {"free_check_started": True},
                "score": 0, "bucket": UNCLASSIFIED, "status": "new", "tags": [], "reason": "", "next_action": "",
                "assigned_to": None, "created_at": claim.get("claimed_at") or now, "updated_at": now,
            })
            existing.add(email)
            added += 1
        else:
            doc = found[0]
            signals = dict(doc.get("signals") or {})
            if not signals.get("free_check_started"):
                signals["free_check_started"] = True
                fields = {"signals": signals, "updated_at": now}
                if doc.get("status") == "qualified":
                    fields["status"] = "new"   # re-grade with the new signal
                await db.sb_leads.update_one({"id": doc["id"]}, {"$set": fields})
    return added


async def _build_context(db, cycle: dict) -> dict:
    return {
        "generated_at": now_iso(),
        "cycle": {"id": cycle["id"], "number": cycle.get("number")},
        "company": {"name": "Legenddary SparkPrep", "site": "https://sparkprep.legenddary.com",
                    "promo": "Free KDP & IngramSpark book check is free before December 31, 2026.",
                    "counted_data": "Lead, free-check and page-view metrics count only real people. Test leads (reserved test emails such as @example.com and sparktest accounts) and owner/internal page views are excluded from the numbers, while their records stay in the database. Every counted lead and page view is real and traceable.",
                    "insights": "Owner Site Insights links visitor trouble to server failure logs with internal server-generated request IDs and shows background job failures such as exports. Every real 5xx server error is saved to failure_log with its request ID. Users can reset a forgotten password by email (one-time 1-hour link via Resend); owner email settings are at /admin/email.",
                    "model": "Free Groq model for Marketing and Promotions only; Sales, Acquisitions & Leads and the Second Brain use the rules engine or an opted-in private model.",
                    "promotion_channels": "Facebook, Instagram, TikTok, X, YouTube, LinkedIn, and author/publisher forums. Promotions must output ready-to-publish posts, video scripts with shot lists, poster copy and layout briefs, forum posts and engagement replies.",
                    "sales_outreach": "Sales drafts one human-reviewed email for each active sales lead. The owner reviews, edits and clicks Send in the Second Brain dashboard. No email is sent automatically. Reports list every department's full work, then totals. If a cycle has no sale (no won lead and no paid payment), the report verdict is FAILED: the team failed to gain productivity.",
                    "lsf_social": "Legenddary Spark Force (the LSF Department) has its own social media presence on Facebook, Instagram, TikTok, X, YouTube, LinkedIn and author forums. Promotions posts LSF content there without per-post owner sign-off when it passes the SparkPrep brand policy or matches a campaign approved in a meeting. For social publishing, the owner has two connection choices inside SparkPrep: the simple Upload-Post connection (the owner signs in to Upload-Post, connects the Facebook Page, Instagram, TikTok, X, YouTube and LinkedIn accounts there, and saves the Upload-Post API key encrypted in SparkPrep; no Meta developer app or other developer app is needed), or a direct Meta connection for the Facebook Page and Instagram with the owner's own Meta app and Facebook Login that stores an encrypted Page token. Facebook, Instagram, TikTok, X, YouTube and LinkedIn posts then publish from SparkPrep. Upload-Post sends text posts to Facebook, X and LinkedIn, photo posts to Facebook, Instagram, TikTok, X and LinkedIn, and video posts to all six channels. YouTube needs a video URL. TikTok posting needs an Upload-Post paid plan; the free plan gives 10 uploads a month across the connected platforms. Author forums and any channel not connected in Upload-Post use a shared webhook or a per-channel webhook. The owner can publish any approved Promotions item from the LSF Social panel with one click. Instagram, TikTok and YouTube also need an image or video URL. Sales emails remain human-reviewed: the owner clicks Send for each sales email."},
        "metrics": await collect_metrics(db),
        "site_snapshot": await _latest_snapshot(db),
    }


# ----------------------------------------------------------------------------- prompts

def _system_prompt(agent) -> str:
    extra = ""
    if agent.team == "promotions":
        extra = (
            "- Put ready-to-publish public work in the public_content field when the task asks for it.\n"
            "- Never include private lead names, emails or phone numbers in public content.\n"
            "- LSF owns its social channels on Facebook, Instagram, TikTok, X, YouTube, LinkedIn and author forums. Brand-safe items publish without per-post sign-off. Use only approved SparkPrep/Legenddary links, claims and prices.\n"
            "- Items that match an active meeting approval can publish too. Never invent facts, prices, links or statistics.\n"
            "- Instagram, TikTok and YouTube items need image or video media. Do not mark a video script or poster brief as a finished media file.\n"
        )
    return (
        f"You are {agent.name}, the {agent.title} on the {agent.team.upper()} team of the Legenddary SparkPrep AI Second Brain.\n\n"
        f"Company: {COMPANY_BRIEF}\n\nYour mission: {agent.mission}\n\n"
        "Rules:\n"
        "- Work ONLY inside your department. Do not claim work that belongs to another department.\n"
        "- Use ONLY the data in the CONTEXT. Never invent numbers, customers or results. If data is missing, say so plainly.\n"
        "- Write short, clear English. Be specific and practical. No hype.\n"
        "- Hot leads are always worked first. The Lead Vault is private: never expose vault data outside the Leads department.\n"
        + extra +
        "- Return ONLY one valid JSON object. No markdown, no text outside the JSON."
    )


def _compact(obj, limit: int = 14000) -> str:
    try:
        text = json.dumps(obj, default=str, separators=(",", ":"))
    except Exception:
        text = str(obj)
    return text[:limit]


async def _think(db, cycle_id: str, stage: str, agent, ctx: dict, task_text: str, schema_hint: str, fallback) -> dict:
    """Run one agent: free Groq for Marketing/Promotions, opt-in Claude for other positions, else rules. Task row is recorded either way."""
    task_id = new_id()
    await db.sb_tasks.insert_one({
        "id": task_id, "cycle_id": cycle_id, "agent_id": agent.id, "agent_name": agent.name, "team": agent.team,
        "stage": stage, "status": "running", "engine": None, "summary": "", "error": None,
        "started_at": now_iso(), "finished_at": None,
    })
    engine, out, err, model = "rules", None, None, None
    is_public_content = '"public_content"' in schema_hint
    max_tokens = 1800 if is_public_content else 900
    if llm.free_model_for(agent):
        try:
            limit = 6500 if agent.team == "promotions" else 4500
            user = f"TASK: {task_text}\n\nCONTEXT (JSON):\n{_compact(ctx, limit)}\n\nReturn ONLY one JSON object with this shape:\n{schema_hint}"
            route = await llm.complete_groq(agent_id=getattr(agent, "id", "agent"), system=_system_prompt(agent),
                                            user=user, schema_hint=schema_hint, max_tokens=max_tokens)
            if route.get("ok") and isinstance(route.get("out"), dict):
                out = route["out"]
                engine = route.get("engine") or "groq"
                model = route.get("model")
            else:
                err = str(route.get("error") or "Groq call failed")[:300]
                logger.warning("second_brain agent %s Groq call failed: %s", agent.id, err)
        except Exception as exc:
            err = str(exc)[:300]
            logger.warning("second_brain agent %s model call failed: %s", agent.id, err)
    elif llm.llm_configured() and not (llm.groq_configured() and not llm.claude_configured()):
        try:
            user = f"TASK: {task_text}\n\nCONTEXT (JSON):\n{_compact(ctx)}\n\nReturn ONLY one JSON object with this shape:\n{schema_hint}"
            out = await llm.complete_json(_system_prompt(agent), user, max_tokens=max_tokens)
            if isinstance(out, dict):
                engine = "claude"
                model = llm.model_name()
        except Exception as exc:
            err = str(exc)[:300]
            logger.warning("second_brain agent %s model call failed: %s", agent.id, err)
    if not isinstance(out, dict):
        try:
            out = fallback()
            if not isinstance(out, dict):
                out = {}
        except Exception as exc:
            out = {"findings": [{"title": "Agent fallback error", "detail": str(exc)[:300]}], "recommendations": [], "notes": ""}
            err = err or str(exc)[:300]
    return {"task_id": task_id, "cycle_id": cycle_id, "agent": agent, "engine": engine, "out": out, "error": err, "model": model}


def _strategy_from(agent, recs: list[dict]) -> str:
    lines = [f"{agent.team.title()} plan by {agent.name}, built from real SparkPrep data."]
    for i, r in enumerate(recs[:6], 1):
        lines.append(f"{i}. {r.get('title', '')}: {r.get('detail', '')}")
    return "\n".join(lines)[:6000]


# ----------------------------------------------------------------------------- persistence helpers

def _clamp01(v) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.5


async def _save_findings(db, cycle_id: str, agent, items) -> list[dict]:
    saved = []
    if not isinstance(items, list):
        return saved
    for it in items[:12]:
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "").strip()[:200]
        detail = str(it.get("detail") or "").strip()[:4000]
        if not title:
            continue
        doc = await store.insert(db, "sb_findings", {
            "cycle_id": cycle_id, "agent_id": agent.id, "team": agent.team, "title": title, "detail": detail,
            "metrics": it.get("metrics") if isinstance(it.get("metrics"), dict) else {}, "confidence": _clamp01(it.get("confidence", 0.6)),
        })
        saved.append(doc)
    return saved


async def _save_recs(db, cycle_id: str, agent, items) -> list[dict]:
    saved = []
    if not isinstance(items, list):
        return saved
    for it in items[:12]:
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "").strip()[:200]
        detail = str(it.get("detail") or "").strip()[:4000]
        if not title:
            continue
        try:
            priority = max(1, min(5, int(it.get("priority", 3))))
        except (TypeError, ValueError):
            priority = 3
        doc = await store.insert(db, "sb_recommendations", {
            "cycle_id": cycle_id, "agent_id": agent.id, "team": agent.team, "title": title, "detail": detail, "priority": priority,
        })
        saved.append(doc)
    return saved


async def _save_public_content(db, cycle_id: str, agent, items) -> list[dict]:
    """Save ready-to-publish public content written by Promotions."""
    saved = []
    if not isinstance(items, list):
        return saved
    for it in items[:24]:
        if not isinstance(it, dict):
            continue
        channel = str(it.get("channel") or "").strip().lower()[:40]
        fmt = str(it.get("format") or "post").strip().lower()[:40]
        body = str(it.get("body") or "").strip()[:6000]
        title = str(it.get("title") or "").strip()[:200]
        if not channel or not body:
            continue
        if not title:
            title = f"{channel} {fmt}".strip()[:200]
        raw_tags = it.get("hashtags") if isinstance(it.get("hashtags"), list) else []
        hashtags = [str(t).strip()[:60] for t in raw_tags if str(t).strip()][:12]
        doc = await store.insert(db, "sb_public_content", {
            "cycle_id": cycle_id, "agent_id": agent.id, "team": agent.team,
            "channel": channel, "format": fmt, "title": title,
            "when": str(it.get("when") or "").strip()[:100],
            "hook": str(it.get("hook") or "").strip()[:500],
            "body": body,
            "cta": str(it.get("cta") or "").strip()[:500],
            "hashtags": hashtags,
            "asset": str(it.get("asset") or "").strip()[:1000],
            "engagement": str(it.get("engagement") or "").strip()[:1000],
            "status": str(it.get("status") or "draft_ready").strip()[:40],
        })
        saved.append(doc)
    return saved


async def _finalize(db, res: dict, allow_strategy: bool = False, handoff_to: str | None = None) -> dict:
    agent, out = res["agent"], res["out"]
    cycle_id = res["cycle_id"]
    findings = await _save_findings(db, cycle_id, agent, out.get("findings"))
    recs = await _save_recs(db, cycle_id, agent, out.get("recommendations"))
    content = await _save_public_content(db, cycle_id, agent, out.get("public_content"))
    strategy = None
    if allow_strategy:
        s = out.get("strategy") if isinstance(out.get("strategy"), dict) else {}
        title = str(s.get("title") or f"{agent.team.title()} strategy").strip()[:200]
        body = str(s.get("body") or "").strip() or _strategy_from(agent, recs)
        strategy = await store.insert(db, "sb_strategies", {
            "cycle_id": cycle_id, "team": agent.team, "agent_id": agent.id, "title": title, "body": body[:6000],
            "calendar": out.get("calendar") if isinstance(out.get("calendar"), list) else [],
        })
    handoff = None
    if handoff_to:
        h = out.get("handoff") if isinstance(out.get("handoff"), dict) else {}
        # Sales gets the complete public-facing content package, not just internal notes.
        cycle_content = sorted(
            [c for c in await store.all_docs(db, "sb_public_content") if c.get("cycle_id") == cycle_id],
            key=lambda c: c.get("created_at") or "",
        )
        content_payload = [
            {"id": c.get("id"), "agent_id": c.get("agent_id"), "channel": c.get("channel"), "format": c.get("format"),
             "title": c.get("title"), "when": c.get("when"), "hook": c.get("hook"), "body": c.get("body"),
             "cta": c.get("cta"), "hashtags": c.get("hashtags") or [], "asset": c.get("asset"),
             "engagement": c.get("engagement"), "status": c.get("status") or "draft_ready"}
            for c in cycle_content[:40]
        ]
        summary = str(h.get("summary") or "").strip() or (
            f"{agent.name} handed {len(findings)} finding(s), {len(recs)} recommendation(s)"
            + (f" and {len(content_payload)} ready-to-publish public item(s)" if content_payload else "")
            + f" to {handoff_to}."
        )
        payload = {
            "findings": [{"title": f["title"], "detail": f["detail"]} for f in findings[:8]],
            "recommendations": [{"title": r["title"], "detail": r["detail"], "priority": r["priority"]} for r in recs[:8]],
            "items": h.get("items") if isinstance(h.get("items"), list) else [],
            "strategy": strategy["body"] if strategy else "",
            "calendar": out.get("calendar") if isinstance(out.get("calendar"), list) else [],
            "public_content": content_payload,
        }
        handoff = await store.insert(db, "sb_handoffs", {
            "cycle_id": cycle_id, "from_team": agent.team, "to_team": handoff_to, "agent_id": agent.id,
            "summary": summary[:1500], "payload": payload,
        })
    bits = [f"{len(findings)} finding(s)", f"{len(recs)} recommendation(s)"]
    if content:
        bits.append(f"{len(content)} public content item(s)")
    if strategy:
        bits.append("strategy set")
    if handoff:
        bits.append(f"handoff to {handoff_to}")
    summary = str(out.get("notes") or ", ".join(bits))[:200]
    fields = {"status": "done", "engine": res["engine"], "summary": summary, "error": res["error"], "finished_at": now_iso()}
    if res.get("model"):
        fields["model"] = res["model"]
    await db.sb_tasks.update_one({"id": res["task_id"]}, {"$set": fields})
    res.update({"findings": findings, "recs": recs, "public_content": content, "strategy": strategy, "handoff": handoff})
    return res


async def _simple_task(db, cycle_id: str, stage: str, agent, summary: str, findings: list[dict] | None = None, recs: list[dict] | None = None, error: str | None = None) -> dict:
    task_id = new_id()
    await db.sb_tasks.insert_one({
        "id": task_id, "cycle_id": cycle_id, "agent_id": agent.id, "agent_name": agent.name, "team": agent.team,
        "stage": stage, "status": "done" if not error else "failed", "engine": "rules", "summary": summary[:200],
        "error": error, "started_at": now_iso(), "finished_at": now_iso(),
    })
    saved_f = await _save_findings(db, cycle_id, agent, findings or [])
    saved_r = await _save_recs(db, cycle_id, agent, recs or [])
    return {"task_id": task_id, "cycle_id": cycle_id, "agent": agent, "engine": "rules", "out": {}, "error": error, "findings": saved_f, "recs": saved_r, "strategy": None, "handoff": None}


async def _inbound(db, to_team: str, cycle_id: str, previous: bool = False) -> list[dict]:
    """Handoffs sent to this team. previous=True = from earlier cycles only (the feedback loop)."""
    rows = [h for h in await store.all_docs(db, "sb_handoffs") if h.get("to_team") == to_team]
    if previous:
        rows = [h for h in rows if h.get("cycle_id") != cycle_id]
    else:
        current = [h for h in rows if h.get("cycle_id") == cycle_id]
        rows = current if current else rows
    rows.sort(key=lambda h: (h.get("created_at") or "", h.get("id") or ""))
    latest: dict[str, dict] = {}
    for h in rows:
        latest[h.get("from_team") or "?"] = h
    return [
        {"from_team": h.get("from_team"), "to_team": h.get("to_team"), "summary": h.get("summary"),
         "payload": h.get("payload") or {}, "cycle_id": h.get("cycle_id")}
        for h in sorted(latest.values(), key=lambda h: h.get("created_at") or "")
    ]


async def _team_outputs(db, cycle_id: str) -> dict:
    out: dict = {}
    findings = [f for f in await store.all_docs(db, "sb_findings") if f.get("cycle_id") == cycle_id]
    recs = [r for r in await store.all_docs(db, "sb_recommendations") if r.get("cycle_id") == cycle_id]
    strategies = [s for s in await store.all_docs(db, "sb_strategies") if s.get("cycle_id") == cycle_id]
    handoffs = [h for h in await store.all_docs(db, "sb_handoffs") if h.get("cycle_id") == cycle_id]
    for team in TEAMS:
        out[team] = {
            "findings": [{"agent_id": f.get("agent_id"), "title": f.get("title"), "detail": f.get("detail")} for f in findings if f.get("team") == team],
            "recommendations": [{"agent_id": r.get("agent_id"), "title": r.get("title"), "detail": r.get("detail"), "priority": r.get("priority")} for r in recs if r.get("team") == team],
            "strategies": [{"title": s.get("title"), "body": s.get("body")} for s in strategies if s.get("team") == team],
            "handoffs": [{"to_team": h.get("to_team"), "summary": h.get("summary")} for h in handoffs if h.get("from_team") == team],
        }
    return out


def _team_digest(results: list[dict]) -> list[dict]:
    digest = []
    for r in results:
        agent = r["agent"]
        digest.append({
            "agent": agent.name,
            "findings": [{"title": f.get("title"), "detail": f.get("detail", "")[:350]} for f in r.get("findings", [])[:4]],
            "recommendations": [{"title": x.get("title"), "detail": x.get("detail", "")[:300], "priority": x.get("priority")} for x in r.get("recs", [])[:4]],
            "public_content": [{"channel": c.get("channel"), "format": c.get("format"), "title": c.get("title"),
                                "body": (c.get("body") or "")[:400], "when": c.get("when"), "cta": c.get("cta")}
                               for c in r.get("public_content", [])[:8]],
        })
    return digest


