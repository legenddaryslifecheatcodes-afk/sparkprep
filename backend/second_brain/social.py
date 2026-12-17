"""LSF social media presence for Legenddary Spark Force (the LSF Department).

LSF has its own social channels. Promotions writes ready-to-publish posts. A post
publishes without per-post owner sign-off when it:
  1. passes the SparkPrep brand policy, or
  2. matches an active approval recorded from an owner meeting.

Everything else waits in the dashboard as "needs approval". Private contact data is
never posted, even with a meeting approval.

Publishing uses one owner-connected webhook (LSF_SOCIAL_WEBHOOK_URL or the saved
settings in the dashboard). The webhook forwards each post to the owner's social
publishing tool, which posts to the LSF accounts on Facebook, X and LinkedIn.
If no webhook is connected, the post is marked "not connected". We never fake a post.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from . import store

logger = logging.getLogger("sparkprep.second_brain")

SOCIAL_SETTINGS_ID = "lsf_social"
PRESENCE_NAME = "Legenddary Spark Force (the LSF Department)"
PRESENCE_SHORT = "LSF"
SOCIAL_CHANNELS = ("facebook", "instagram", "tiktok", "x", "youtube", "linkedin", "forum")
# Text posts that can be sent directly to a social publishing tool without extra media production.
AUTO_POST_CHANNELS = ("facebook", "x", "linkedin")
AUTO_POST_FORMATS = ("post",)
BRAND_DOMAINS = ("sparkprep.legenddary.com", "legenddary.com")
BRAND_MARKERS = ("sparkprep", "legenddary spark force", "lsf")

DEFAULT_MAX_PER_CYCLE = 3
DEFAULT_MAX_PER_DAY = 6

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
_URL_RE = re.compile(r"https?://[^\s<>()\"']+", re.I)
_FABRICATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*%|\b(?:thousands|millions)\s+of\b"
    r"|\bhelped\s+(?:over\s+)?[\d,]+\b"
    r"|\b[\d,]+\+?\s+(?:authors|writers|books|readers|customers|users)\b",
    re.I,
)
_PRICE_RE = re.compile(r"(?:\$|USD\s*)\s*\d", re.I)
_HYPE_RE = re.compile(r"\bguaranteed?\b|\b100\s*%\b|\bbest in the world\b|\bno\.?\s*1\b", re.I)



def _int_setting(value, default: int, low: int, high: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, n))


def _norm_text(value) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _content_text(content: dict) -> str:
    tags = content.get("hashtags") if isinstance(content.get("hashtags"), list) else []
    return " ".join(str(content.get(k) or "") for k in ("title", "hook", "body", "cta")) + " " + " ".join(str(t) for t in tags)


def content_fingerprint(content: dict) -> str:
    raw = "|".join(_norm_text(content.get(k)) for k in ("channel", "format", "title", "body", "cta"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_auto_eligible(content: dict) -> bool:
    channel = str(content.get("channel") or "").strip().lower()
    fmt = str(content.get("format") or "").strip().lower()
    body = str(content.get("body") or "").strip()
    return channel in AUTO_POST_CHANNELS and fmt in AUTO_POST_FORMATS and bool(body)


def _first_link(text: str) -> str:
    m = _URL_RE.search(text or "")
    return m.group(0).rstrip(".,);") if m else ""


def private_data_issues(content: dict) -> list[str]:
    text = _content_text(content)
    issues: list[str] = []
    if _EMAIL_RE.search(text):
        issues.append("contains a private email address")
    if _PHONE_RE.search(text):
        issues.append("contains a phone number")
    return issues


def brand_policy_issues(content: dict) -> list[str]:
    """Return reasons this post is not brand-approved. Empty list = brand-approved."""
    text = _content_text(content)
    low = text.lower()
    issues = private_data_issues(content)
    if len(str(content.get("body") or "").strip()) < 20:
        issues.append("post copy is too short")
    if not any(marker in low for marker in BRAND_MARKERS):
        issues.append("no Legenddary SparkPrep or LSF brand mention")
    for url in _URL_RE.findall(text):
        host = (urlparse(url).hostname or "").lower()
        if not any(host == d or host.endswith("." + d) for d in BRAND_DOMAINS):
            issues.append(f"link is not an approved SparkPrep/Legenddary link ({host or url[:60]})")
    if _FABRICATION_RE.search(text):
        issues.append("invented statistic or customer count")
    if _PRICE_RE.search(text):
        issues.append("price claim is not in the approved brand facts")
    if _HYPE_RE.search(text):
        issues.append("unverifiable hype claim")
    return issues


def find_meeting_approval(content: dict, approvals: list[dict]) -> dict | None:
    channel = str(content.get("channel") or "").strip().lower()
    text = _norm_text(_content_text(content))
    for ap in approvals:
        if not ap.get("active", True):
            continue
        channels = [str(c).strip().lower() for c in (ap.get("channels") or []) if str(c).strip()]
        if channels and "all" not in channels and channel not in channels:
            continue
        exact = _norm_text(ap.get("approved_text"))
        if exact and exact in text:
            return ap
        topics = [_norm_text(t) for t in (ap.get("topics") or []) if _norm_text(t)]
        if topics and any(topic in text for topic in topics):
            return ap
        title = _norm_text(ap.get("title"))
        if len(title) >= 8 and title in text:
            return ap
    return None


def evaluate_content(content: dict, approvals: list[dict]) -> dict:
    """Decide if a post can go out without per-post owner sign-off."""
    hard = private_data_issues(content)
    if hard:
        return {
            "approved": False, "approved_by": "", "approval_status": "needs_approval",
            "approval_reason": "; ".join(hard) + " Private contact data is never posted.",
        }
    issues = brand_policy_issues(content)
    if not issues:
        return {
            "approved": True, "approved_by": "brand_policy", "approval_status": "approved",
            "approval_reason": "Approved by SparkPrep brand policy: branded, safe link, no invented claims or private data.",
        }
    meeting = find_meeting_approval(content, approvals)
    if meeting:
        return {
            "approved": True, "approved_by": "meeting_approval", "approval_status": "approved",
            "approval_reason": f"Approved in meeting: {meeting.get('title') or 'meeting approval'} ({meeting.get('meeting_date') or 'date not set'}).",
            "meeting_approval_id": meeting.get("id") or "",
        }
    return {
        "approved": False, "approved_by": "", "approval_status": "needs_approval",
        "approval_reason": "; ".join(issues) + ". No meeting approval matches this post.",
    }


# ----------------------------------------------------------------------------- settings

async def get_settings(db) -> dict:
    doc = await db.settings.find_one({"_id": SOCIAL_SETTINGS_ID}) or {}
    env_url = str(os.environ.get("LSF_SOCIAL_WEBHOOK_URL") or "").strip()
    env_token = str(os.environ.get("LSF_SOCIAL_WEBHOOK_TOKEN") or "").strip()
    return {
        "enabled": bool(doc.get("enabled", True)),
        "auto_post": bool(doc.get("auto_post", True)),
        "webhook_url": str(doc.get("webhook_url") or env_url or "").strip(),
        "webhook_token": str(doc.get("webhook_token") or env_token or "").strip(),
        "max_per_cycle": _int_setting(
            doc.get("max_per_cycle", os.environ.get("LSF_SOCIAL_MAX_PER_CYCLE")),
            DEFAULT_MAX_PER_CYCLE, 1, 10,
        ),
        "max_per_day": _int_setting(
            doc.get("max_per_day", os.environ.get("LSF_SOCIAL_MAX_PER_DAY")),
            DEFAULT_MAX_PER_DAY, 1, 50,
        ),
    }


def public_settings(settings: dict) -> dict:
    url = settings.get("webhook_url") or ""
    host = (urlparse(url).hostname or "") if url else ""
    return {
        "presence": PRESENCE_NAME,
        "enabled": bool(settings.get("enabled")),
        "auto_post": bool(settings.get("auto_post")),
        "configured": bool(url),
        "webhook_url": url,
        "webhook_host": host,
        "token_set": bool(settings.get("webhook_token")),
        "max_per_cycle": settings.get("max_per_cycle"),
        "max_per_day": settings.get("max_per_day"),
        "auto_post_channels": list(AUTO_POST_CHANNELS),
        "auto_post_formats": list(AUTO_POST_FORMATS),
    }


def _validate_webhook_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Webhook URL must start with http:// or https://")
    return url[:500]


async def save_settings(db, payload: dict, actor: dict | None = None) -> dict:
    payload = payload or {}
    doc = await db.settings.find_one({"_id": SOCIAL_SETTINGS_ID}) or {}
    updates: dict = {}
    if "enabled" in payload:
        updates["enabled"] = bool(payload.get("enabled"))
    if "auto_post" in payload:
        updates["auto_post"] = bool(payload.get("auto_post"))
    if "webhook_url" in payload:
        updates["webhook_url"] = _validate_webhook_url(str(payload.get("webhook_url") or ""))
    if "webhook_token" in payload:
        token = str(payload.get("webhook_token") or "").strip()
        if token:
            updates["webhook_token"] = token[:500]
        elif payload.get("clear_token"):
            updates["webhook_token"] = ""
    if payload.get("clear_token"):
        updates["webhook_token"] = ""
    if "max_per_cycle" in payload and payload.get("max_per_cycle") not in (None, ""):
        updates["max_per_cycle"] = _int_setting(payload.get("max_per_cycle"), DEFAULT_MAX_PER_CYCLE, 1, 10)
    if "max_per_day" in payload and payload.get("max_per_day") not in (None, ""):
        updates["max_per_day"] = _int_setting(payload.get("max_per_day"), DEFAULT_MAX_PER_DAY, 1, 50)
    updates["updated_at"] = store.now_iso()
    if doc:
        await db.settings.update_one({"_id": SOCIAL_SETTINGS_ID}, {"$set": updates})
    else:
        await db.settings.insert_one({"_id": SOCIAL_SETTINGS_ID, **updates})
    if actor:
        await store.audit(db, actor, "save_social_settings", SOCIAL_SETTINGS_ID, True,
                          "LSF social settings saved; secrets not logged")
    return await get_settings(db)


# ----------------------------------------------------------------------------- meeting approvals

def _str_list(value) -> list[str]:
    if isinstance(value, str):
        raw = re.split(r"[,\n;]+", value)
    elif isinstance(value, list):
        raw = value
    else:
        raw = []
    out: list[str] = []
    for item in raw:
        text = str(item or "").strip()[:160]
        if text and text.lower() not in [x.lower() for x in out]:
            out.append(text)
    return out


async def create_approval(db, payload: dict, actor: dict | None = None) -> dict:
    payload = payload or {}
    title = str(payload.get("title") or "").strip()[:200]
    if not title:
        raise ValueError("Meeting or campaign name is required.")
    channels = [c.lower() for c in _str_list(payload.get("channels"))]
    valid_channels = set(SOCIAL_CHANNELS) | {"all"}
    for ch in channels:
        if ch not in valid_channels:
            raise ValueError(f"Unknown channel '{ch}'. Use facebook, x, linkedin, instagram, tiktok, youtube, forum or all.")
    if not channels:
        channels = list(AUTO_POST_CHANNELS)
    topics = [t[:120] for t in _str_list(payload.get("topics"))][:30]
    approved_text = str(payload.get("approved_text") or "").strip()[:6000]
    if not topics and not approved_text:
        raise ValueError("Add at least one approved topic or the exact post text approved in the meeting.")
    meeting_date = str(payload.get("meeting_date") or "").strip()[:40]
    doc = await store.insert(db, "sb_social_approvals", {
        "title": title,
        "meeting_date": meeting_date,
        "channels": channels,
        "topics": topics,
        "approved_text": approved_text,
        "active": True,
        "created_by": (actor or {}).get("id") or "owner",
    })
    if actor:
        await store.audit(db, actor, "create_social_approval", doc["id"], True, title)
    return doc


def _clean(doc: dict | None) -> dict | None:
    if not isinstance(doc, dict):
        return doc
    out = dict(doc)
    out.pop("_id", None)
    return out


async def revoke_approval(db, approval_id: str, actor: dict | None = None) -> dict | None:
    doc = _clean(await store.get_doc(db, "sb_social_approvals", approval_id))
    if not doc:
        return None
    await store.update(db, "sb_social_approvals", approval_id, {"active": False})
    if actor:
        await store.audit(db, actor, "revoke_social_approval", approval_id, True, str(doc.get("title") or "")[:200])
    return {**doc, "active": False}


async def active_approvals(db) -> list[dict]:
    rows = await store.all_docs(db, "sb_social_approvals")
    rows = [r for r in rows if r.get("active", True)]
    rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    return rows


# ----------------------------------------------------------------------------- publishing

async def _post_webhook(settings: dict, post: dict) -> tuple[bool, dict | str]:
    """Send one post to the owner's social publishing webhook. No secrets are logged."""
    import httpx

    url = settings.get("webhook_url") or ""
    if not url:
        return False, "No social publishing webhook is connected."
    headers = {"content-type": "application/json", "user-agent": "SparkPrep-LSF-Social/1.0"}
    token = settings.get("webhook_token") or ""
    if token:
        headers["authorization"] = f"Bearer {token}"
    payload = {
        "source": "lsf_second_brain",
        "presence": PRESENCE_NAME,
        "post_id": post.get("id"),
        "content_id": post.get("content_id"),
        "cycle_id": post.get("cycle_id"),
        "channel": post.get("channel"),
        "format": post.get("format"),
        "title": post.get("title"),
        "hook": post.get("hook"),
        "message": post.get("body"),
        "cta": post.get("cta"),
        "hashtags": post.get("hashtags") or [],
        "asset": post.get("asset") or "",
        "engagement": post.get("engagement") or "",
        "link": post.get("link") or "",
        "approved_by": post.get("approved_by") or "",
        "approval_reason": post.get("approval_reason") or "",
    }
    timeout = 20.0
    try:
        timeout = max(5.0, min(60.0, float(os.environ.get("LSF_SOCIAL_TIMEOUT", "20"))))
    except (TypeError, ValueError):
        pass
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(url, headers=headers, json=payload)
    except Exception as exc:
        return False, f"Social publisher connection failed: {str(exc)[:240]}"
    if r.status_code >= 400:
        return False, f"Social publisher returned HTTP {r.status_code}: {(r.text or '')[:200]}"
    data: dict = {}
    try:
        got = r.json()
        if isinstance(got, dict):
            data = got
    except Exception:
        data = {}
    external_id = str(data.get("id") or data.get("external_id") or data.get("post_id") or "")[:200]
    permalink = str(data.get("url") or data.get("permalink") or data.get("link") or "")[:500]
    return True, {"external_id": external_id, "permalink": permalink}


async def _deliver_post(db, post: dict, settings: dict, actor_label: str = "auto") -> dict:
    """Try to publish one approved post and record the real result."""
    if not settings.get("webhook_url"):
        fields = {
            "status": "not_connected",
            "detail": "LSF social publisher is not connected. The owner must add the webhook once in LSF Social settings.",
            "error": "",
        }
    else:
        ok, result = await _post_webhook(settings, post)
        if ok:
            info = result if isinstance(result, dict) else {}
            fields = {
                "status": "published", "published_at": store.now_iso(), "error": "",
                "external_id": info.get("external_id") or "",
                "permalink": info.get("permalink") or "",
                "detail": f"Published to LSF {post.get('channel')} channel through the connected publisher.",
            }
        else:
            fields = {"status": "failed", "error": str(result)[:300],
                      "detail": "The social publisher did not accept this post. Check the connection and retry."}
    await store.update(db, "sb_social_posts", post["id"], fields)
    post = {**post, **fields}
    await store.audit(db, {"id": actor_label, "team": "promotions"}, "social_post", post["id"],
                      post.get("status") == "published", f"{post.get('channel')}: {post.get('status')}"[:200])
    return post


async def _create_post(db, content: dict, settings: dict, approvals: list[dict], auto: bool) -> dict | None:
    if not is_auto_eligible(content):
        return None
    decision = evaluate_content(content, approvals)
    status = "needs_approval" if not decision["approved"] else "queued"
    detail = ""
    if decision["approved"] and auto:
        if not settings.get("enabled") or not settings.get("auto_post"):
            status = "ready"
            detail = "Auto-post is off. Click Publish ready posts now to send this approved post."
        elif not settings.get("webhook_url"):
            status = "not_connected"
            detail = "The post is approved, but LSF social publisher is not connected yet."
    if decision["approved"] and not auto and not settings.get("webhook_url"):
        status = "not_connected"
        detail = "The post is approved, but LSF social publisher is not connected yet."
    link = _first_link(_content_text(content))
    doc = await store.insert(db, "sb_social_posts", {
        "cycle_id": content.get("cycle_id") or "",
        "content_id": content.get("id") or "",
        "agent_id": content.get("agent_id") or "",
        "fingerprint": content_fingerprint(content),
        "channel": str(content.get("channel") or "").strip().lower(),
        "format": str(content.get("format") or "").strip().lower(),
        "title": content.get("title") or "",
        "hook": content.get("hook") or "",
        "body": content.get("body") or "",
        "cta": content.get("cta") or "",
        "hashtags": content.get("hashtags") or [],
        "asset": content.get("asset") or "",
        "engagement": content.get("engagement") or "",
        "link": link,
        "status": status,
        "detail": detail,
        "error": "",
        "approved": bool(decision["approved"]),
        "approved_by": decision.get("approved_by") or "",
        "approval_reason": decision.get("approval_reason") or "",
        "meeting_approval_id": decision.get("meeting_approval_id") or "",
        "published_at": "",
        "external_id": "",
        "permalink": "",
        "auto": bool(auto),
    })
    return doc


def _today_utc() -> str:
    return datetime.now(timezone.utc).date().isoformat()


async def auto_publish_cycle(db, cycle_id: str) -> dict:
    """Promotions calls this after it writes public content. Never raises."""
    try:
        settings = await get_settings(db)
        approvals = await active_approvals(db)
        content = [c for c in await store.all_docs(db, "sb_public_content") if c.get("cycle_id") == cycle_id]
        content.sort(key=lambda c: (c.get("created_at") or "", c.get("id") or ""))
        existing = await store.all_docs(db, "sb_social_posts")
        seen_ids = {p.get("content_id") for p in existing if p.get("content_id")}
        seen_fp = {p.get("fingerprint") for p in existing if p.get("fingerprint")}
        today = _today_utc()
        published_today = sum(1 for p in existing if p.get("status") == "published"
                              and str(p.get("published_at") or p.get("created_at") or "")[:10] == today)
        created: list[dict] = []
        skipped_duplicate = 0
        for content_doc in content:
            if not is_auto_eligible(content_doc):
                continue
            if len(created) >= settings.get("max_per_cycle", DEFAULT_MAX_PER_CYCLE):
                break
            cid = content_doc.get("id") or ""
            fp = content_fingerprint(content_doc)
            if (cid and cid in seen_ids) or (fp and fp in seen_fp):
                skipped_duplicate += 1
                continue
            if published_today + len([p for p in created if p.get("status") != "needs_approval"]) >= settings.get("max_per_day", DEFAULT_MAX_PER_DAY):
                # Keep a record so the owner can see the daily cap; do not publish.
                decision = evaluate_content(content_doc, approvals)
                post = await _create_post(db, content_doc, {**settings, "enabled": False, "auto_post": False}, approvals, auto=True)
                if post:
                    fields = {"status": "held" if decision["approved"] else post["status"],
                              "detail": ("Daily auto-post limit reached. Click Publish ready posts now or wait for the next day."
                                         if decision["approved"] else post.get("detail") or "")}
                    await store.update(db, "sb_social_posts", post["id"], fields)
                    post = {**post, **fields}
                    created.append(post)
                    seen_ids.add(cid)
                    seen_fp.add(fp)
                continue
            post = await _create_post(db, content_doc, settings, approvals, auto=True)
            if not post:
                continue
            if post.get("status") == "queued":
                post = await _deliver_post(db, post, settings, actor_label="promotions")
                if post.get("status") == "published":
                    published_today += 1
            created.append(post)
            seen_ids.add(cid)
            seen_fp.add(fp)
        return {
            "ok": True,
            "created": len(created),
            "published": sum(1 for p in created if p.get("status") == "published"),
            "failed": sum(1 for p in created if p.get("status") == "failed"),
            "needs_approval": sum(1 for p in created if p.get("status") == "needs_approval"),
            "not_connected": sum(1 for p in created if p.get("status") == "not_connected"),
            "ready": sum(1 for p in created if p.get("status") == "ready"),
            "skipped_duplicate": skipped_duplicate,
            "posts": created,
        }
    except Exception as exc:
        logger.warning("second_brain social auto publish failed: %s", str(exc)[:300])
        return {"ok": False, "error": str(exc)[:300], "created": 0, "published": 0, "failed": 0, "posts": []}


async def publish_ready(db, cycle_id: str | None = None, actor: dict | None = None) -> dict:
    """Owner action: publish all approved pending/failed posts and ingest the latest cycle."""
    settings = await get_settings(db)
    approvals = await active_approvals(db)
    if not cycle_id:
        cycles = await store.all_docs(db, "sb_cycles")
        cycles.sort(key=lambda c: c.get("started_at") or "", reverse=True)
        cycle_id = cycles[0].get("id") if cycles else ""
    existing = await store.all_docs(db, "sb_social_posts")
    seen_ids = {p.get("content_id") for p in existing if p.get("content_id")}
    seen_fp = {p.get("fingerprint") for p in existing if p.get("fingerprint")}
    all_posts = list(existing)
    if cycle_id:
        content = [c for c in await store.all_docs(db, "sb_public_content") if c.get("cycle_id") == cycle_id]
        content.sort(key=lambda c: (c.get("created_at") or "", c.get("id") or ""))
        added_this_call = 0
        for content_doc in content:
            if not is_auto_eligible(content_doc):
                continue
            if added_this_call >= settings.get("max_per_cycle", DEFAULT_MAX_PER_CYCLE):
                break
            cid = content_doc.get("id") or ""
            fp = content_fingerprint(content_doc)
            if (cid and cid in seen_ids) or (fp and fp in seen_fp):
                continue
            post = await _create_post(db, content_doc, settings, approvals, auto=False)
            if post:
                all_posts.append(post)
                seen_ids.add(cid)
                seen_fp.add(fp)
                added_this_call += 1
    delivered = 0
    failed = 0
    for post in all_posts:
        if not post.get("approved"):
            continue
        if post.get("status") not in ("queued", "ready", "not_connected", "failed", "held"):
            continue
        result = await _deliver_post(db, post, settings, actor_label=(actor or {}).get("id") or "owner")
        if result.get("status") == "published":
            delivered += 1
        elif result.get("status") == "failed":
            failed += 1
    if actor:
        await store.audit(db, actor, "publish_lsf_social", cycle_id or "all", True,
                          f"delivered {delivered}, failed {failed}")
    return {"cycle_id": cycle_id, "delivered": delivered, "failed": failed, "configured": bool(settings.get("webhook_url"))}


async def approve_post(db, post_id: str, actor: dict | None = None) -> dict:
    post = _clean(await store.get_doc(db, "sb_social_posts", post_id))
    if not post:
        raise ValueError("Social post not found.")
    hard = private_data_issues(post)
    if hard:
        raise ValueError("Cannot post: " + "; ".join(hard) + ". Private contact data is never posted.")
    settings = await get_settings(db)
    fields = {
        "approved": True,
        "approved_by": "owner_manual",
        "approval_reason": f"Manually approved by {(actor or {}).get('name') or 'owner'}.",
        "status": "queued",
        "detail": "",
        "error": "",
    }
    await store.update(db, "sb_social_posts", post_id, fields)
    post = {**post, **fields}
    post = await _deliver_post(db, post, settings, actor_label=(actor or {}).get("id") or "owner")
    if actor:
        await store.audit(db, actor, "approve_social_post", post_id, post.get("status") == "published",
                          str(post.get("title") or "")[:160])
    return post


# ----------------------------------------------------------------------------- read views

async def overview(db, limit: int = 80) -> dict:
    settings = await get_settings(db)
    posts = sorted(await store.all_docs(db, "sb_social_posts"),
                   key=lambda p: p.get("created_at") or "", reverse=True)
    approvals = sorted(await store.all_docs(db, "sb_social_approvals"),
                       key=lambda a: a.get("created_at") or "", reverse=True)
    counts = {k: 0 for k in ("published", "failed", "needs_approval", "ready", "not_connected", "held", "queued")}
    for p in posts:
        status = p.get("status") or "unknown"
        counts[status] = counts.get(status, 0) + 1
    counts["total"] = len(posts)
    safe_posts = []
    for p in posts[:max(1, min(200, limit))]:
        item = dict(p)
        item["body"] = str(item.get("body") or "")[:1500]
        safe_posts.append(safe_post if False else item)
    return {
        "settings": public_settings(settings),
        "counts": counts,
        "posts": safe_posts,
        "approvals": approvals[:60],
        "active_approvals": len([a for a in approvals if a.get("active", True)]),
    }


async def summary(db) -> dict:
    data = await overview(db, limit=5)
    return {
        "presence": PRESENCE_NAME,
        "configured": data["settings"]["configured"],
        "enabled": data["settings"]["enabled"],
        "auto_post": data["settings"]["auto_post"],
        "counts": data["counts"],
        "active_approvals": data["active_approvals"],
    }
