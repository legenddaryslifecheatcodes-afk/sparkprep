"""SparkPrep Second Brain — pure JSON API backend.

Endpoints (all mounted under the existing api_router at /api):
    POST /brain/ingest     — authenticated ingest of real SEO/agent data
    GET  /brain/report     — latest snapshot + keyword rankings + live business metrics
    GET  /brain/status     — agent log entries + collection counts + revenue breakdown

APScheduler job:
    Runs every hour, reads MongoDB aggregates, writes a heartbeat entry to
    agent_log. No external HTTP calls, no fake data — only real DB reads/writes.

Authentication:
    POST /brain/ingest requires the header  X-Brain-Key: <value>
    where <value> must match the env var BRAIN_API_KEY.
    Uses hmac.compare_digest to prevent timing attacks.
    Fails closed: 503 if BRAIN_API_KEY is not set, 401 if key is wrong or missing.
"""

import hmac
import logging
import os
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("sparkprep.brain")

brain_router = APIRouter(prefix="/brain", tags=["brain"])

_scheduler: AsyncIOScheduler | None = None

# Products that represent subscription payments (all tiers).
_SUBSCRIPTION_TIERS = {"author", "creator_pro", "publisher", "studio", "member"}


# ---------------------------------------------------------------------------
# Auth helper
# ---------------------------------------------------------------------------

def _require_brain_key(x_brain_key: str | None) -> None:
    """Validate X-Brain-Key header. Raises HTTPException on failure."""
    configured = os.environ.get("BRAIN_API_KEY", "")
    if not configured:
        raise HTTPException(status_code=503, detail="BRAIN_API_KEY not configured on this server")
    if not x_brain_key:
        raise HTTPException(status_code=401, detail="X-Brain-Key header required")
    if not hmac.compare_digest(configured.encode(), x_brain_key.encode()):
        raise HTTPException(status_code=401, detail="Invalid X-Brain-Key")


# ---------------------------------------------------------------------------
# DB helper — lazy import avoids circular import at module load
# ---------------------------------------------------------------------------

def _db():
    try:
        from server import db as _server_db  # noqa: PLC0415
        return _server_db
    except Exception:
        return None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_str() -> str:
    return datetime.now(timezone.utc).date().isoformat()


# ---------------------------------------------------------------------------
# Revenue helper — works against both Motor and MemoryCollection.
# MemoryCollection.find() only supports exact equality matching, so we filter
# by payment_status="paid" (exact match) then bucket by product in Python.
# ---------------------------------------------------------------------------

async def _revenue_breakdown(db) -> dict:
    """Return revenue split by product type, amounts in dollars."""
    cents = {
        "audit_standard": 0,
        "audit_advanced": 0,
        "book_pass": 0,
        "subscription": 0,
        "other": 0,
    }
    counts = {k: 0 for k in cents}

    async for tx in getattr(db, "payment_transactions").find({"payment_status": "paid"}):
        amount = tx.get("amount") or 0
        product = tx.get("product") or ""
        if product == "audit_099":
            key = "audit_standard"
        elif product == "advanced_interior_check":
            key = "audit_advanced"
        elif product == "book_pass":
            key = "book_pass"
        elif product in _SUBSCRIPTION_TIERS:
            key = "subscription"
        else:
            key = "other"
        cents[key] += amount
        counts[key] += 1

    total_cents = sum(cents.values())
    return {
        "total_dollars": round(total_cents / 100, 2),
        "by_product": {k: round(v / 100, 2) for k, v in cents.items()},
        "transaction_counts": counts,
    }


# ---------------------------------------------------------------------------
# Ingest endpoint
# ---------------------------------------------------------------------------

@brain_router.post("/ingest")
async def brain_ingest(
    request: Request,
    x_brain_key: str | None = Header(default=None, alias="X-Brain-Key"),
):
    """Receive real SEO/agent data pushed by Claude scheduled tasks.

    Expected JSON body:
    {
        "type": "seo_snapshot" | "keyword_rankings" | "agent_log",
        "data": { ... }  or  [ ... ]
    }
    Writes to MongoDB collection matching `type`.
    """
    _require_brain_key(x_brain_key)

    db = _db()
    if db is None:
        raise HTTPException(status_code=503, detail="Database unavailable")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON body")

    record_type = body.get("type")
    if record_type not in ("seo_snapshot", "keyword_rankings", "agent_log"):
        raise HTTPException(
            status_code=400,
            detail="type must be one of: seo_snapshot, keyword_rankings, agent_log",
        )

    payload = body.get("data")
    if not isinstance(payload, (dict, list)):
        raise HTTPException(status_code=400, detail="data must be a JSON object or array")

    captured_at = _now_iso()

    if isinstance(payload, list):
        docs = [{**item, "captured_at": captured_at} for item in payload]
        result = await getattr(db, record_type).insert_many(docs)
        inserted = len(result.inserted_ids)
    else:
        doc = {**payload, "captured_at": captured_at}
        await getattr(db, record_type).insert_one(doc)
        doc.pop("_id", None)
        inserted = 1

    logger.info("brain_ingest: wrote %d record(s) to %s", inserted, record_type)
    return JSONResponse({"ok": True, "inserted": inserted, "collection": record_type})


# ---------------------------------------------------------------------------
# Report endpoint
# ---------------------------------------------------------------------------

@brain_router.get("/report")
async def brain_report():
    """Return latest SEO snapshot, top keywords, and live business metrics.

    Business metrics pulled from real production collections:
      - users:               registered (non-guest) count, guest count, member count
      - pageviews:           today's non-bot page views
      - leads:               total lead count
      - seo_snapshot:        most recent snapshot
      - keyword_rankings:    top 50 by search_volume

    Returns zeroed structure if collections are empty — never crashes.
    """
    db = _db()
    if db is None:
        return JSONResponse({"ok": False, "error": "Database unavailable"}, status_code=503)

    try:
        # --- SEO data ---
        snapshot = await getattr(db, "seo_snapshot").find_one({}, sort=[("captured_at", -1)])
        if snapshot:
            snapshot.pop("_id", None)

        kw_cursor = getattr(db, "keyword_rankings").find({}).sort("search_volume", -1).limit(50)
        keywords = []
        async for kw in kw_cursor:
            kw.pop("_id", None)
            keywords.append(kw)

        # --- User counts ---
        # MemoryCollection.find() only supports exact equality, so we iterate
        # all users and bucket by is_guest in Python. Works identically for Motor.
        registered_users = 0
        guest_users = 0
        async for u in getattr(db, "users").find({}):
            if u.get("is_guest") is True:
                guest_users += 1
            else:
                registered_users += 1
        member_users = await getattr(db, "users").count_documents({"tier": "member"})

        # --- Today's pageviews (real visitors only) ---
        today = _today_str()
        todays_pageviews = await getattr(db, "pageviews").count_documents(
            {"day": today, "bot": False}
        )

        # --- Lead count ---
        lead_count = await getattr(db, "leads").count_documents({})

        return JSONResponse({
            "ok": True,
            "snapshot": snapshot or {},
            "keyword_count": len(keywords),
            "keywords": keywords,
            "business_metrics": {
                "registered_users": registered_users,
                "guest_users": guest_users,
                "member_users": member_users,
                "todays_pageviews": todays_pageviews,
                "lead_count": lead_count,
                "as_of_date": today,
            },
        })
    except Exception as exc:
        logger.error("brain_report error: %s", exc)
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


# ---------------------------------------------------------------------------
# Status endpoint
# ---------------------------------------------------------------------------

@brain_router.get("/status")
async def brain_status():
    """Return agent log entries, collection counts, and revenue breakdown.

    Revenue is read from payment_transactions where payment_status="paid",
    split cleanly by product type to avoid double-counting:
      audit_standard   — product="audit_099"
      audit_advanced   — product="advanced_interior_check"
      book_pass        — product="book_pass"
      subscription     — product in {author, creator_pro, publisher, studio, member}
      other            — anything else paid

    All amounts are in dollars (cents / 100, rounded to 2 decimal places).
    Returns zeroed structure if collections are empty — never crashes.
    """
    db = _db()
    if db is None:
        return JSONResponse({"ok": False, "error": "Database unavailable"}, status_code=503)

    try:
        log_cursor = getattr(db, "agent_log").find({}).sort("captured_at", -1).limit(20)
        logs = []
        async for entry in log_cursor:
            entry.pop("_id", None)
            logs.append(entry)

        snapshot_count = await getattr(db, "seo_snapshot").count_documents({})
        kw_count = await getattr(db, "keyword_rankings").count_documents({})
        log_count = await getattr(db, "agent_log").count_documents({})

        revenue = await _revenue_breakdown(db)

        return JSONResponse({
            "ok": True,
            "collection_counts": {
                "seo_snapshot": snapshot_count,
                "keyword_rankings": kw_count,
                "agent_log": log_count,
            },
            "revenue": revenue,
            "recent_log_entries": logs,
        })
    except Exception as exc:
        logger.error("brain_status error: %s", exc)
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


# ---------------------------------------------------------------------------
# APScheduler hourly heartbeat
# ---------------------------------------------------------------------------

async def _hourly_heartbeat():
    """Reads MongoDB collection counts, writes a real heartbeat log entry."""
    db = _db()
    if db is None:
        logger.warning("brain heartbeat: DB unavailable, skipping")
        return
    try:
        snapshot_count = await getattr(db, "seo_snapshot").count_documents({})
        kw_count = await getattr(db, "keyword_rankings").count_documents({})
        log_count = await getattr(db, "agent_log").count_documents({})

        entry = {
            "captured_at": _now_iso(),
            "event": "heartbeat",
            "message": (
                f"Hourly check — snapshots: {snapshot_count}, "
                f"keywords: {kw_count}, log_entries: {log_count}"
            ),
            "counts": {
                "seo_snapshot": snapshot_count,
                "keyword_rankings": kw_count,
                "agent_log": log_count,
            },
        }
        await getattr(db, "agent_log").insert_one(entry)
        logger.info("brain heartbeat written: %s", entry["message"])
    except Exception as exc:
        logger.error("brain heartbeat failed: %s", exc)


def start_brain_scheduler():
    """Start the APScheduler. Called once at app startup."""
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(_hourly_heartbeat, "interval", hours=1, id="brain_heartbeat")
    _scheduler.start()
    logger.info("brain scheduler started (hourly heartbeat)")


def stop_brain_scheduler():
    """Gracefully stop the scheduler. Called at app shutdown."""
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("brain scheduler stopped")
