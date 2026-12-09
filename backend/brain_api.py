"""SparkPrep Second Brain — pure JSON API backend.

Endpoints (all mounted under the existing api_router at /api):
    POST /brain/ingest     — authenticated ingest of real SEO/agent data
    GET  /brain/report     — latest snapshot + keyword rankings from MongoDB
    GET  /brain/status     — agent log entries + collection health counts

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


# ---------------------------------------------------------------------------
# Ingest endpoint
# ---------------------------------------------------------------------------

@brain_router.post("/ingest")
async def brain_ingest(
    request: Request,
    x_brain_key: str | None = Header(default=None, alias="X-Brain-Key"),
):
    """Receive real SEO/agent data pushed by Claude scheduled tasks.

    Expected JSON body (all fields optional — only present keys are stored):
    {
        "type": "seo_snapshot" | "keyword_rankings" | "agent_log",
        "data": { ... }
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
    """Return latest SEO snapshot and top keyword rankings from MongoDB.

    Returns zeroed structure if collections are empty — never crashes.
    """
    db = _db()
    if db is None:
        return JSONResponse({"ok": False, "error": "Database unavailable"}, status_code=503)

    try:
        snapshot = await getattr(db, "seo_snapshot").find_one({}, sort=[("captured_at", -1)])
        if snapshot:
            snapshot.pop("_id", None)

        kw_cursor = getattr(db, "keyword_rankings").find({}).sort("search_volume", -1).limit(50)
        keywords = []
        async for kw in kw_cursor:
            kw.pop("_id", None)
            keywords.append(kw)

        return JSONResponse({
            "ok": True,
            "snapshot": snapshot or {},
            "keyword_count": len(keywords),
            "keywords": keywords,
        })
    except Exception as exc:
        logger.error("brain_report error: %s", exc)
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


# ---------------------------------------------------------------------------
# Status endpoint
# ---------------------------------------------------------------------------

@brain_router.get("/status")
async def brain_status():
    """Return agent log entries and collection health counts.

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

        return JSONResponse({
            "ok": True,
            "collection_counts": {
                "seo_snapshot": snapshot_count,
                "keyword_rankings": kw_count,
                "agent_log": log_count,
            },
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
