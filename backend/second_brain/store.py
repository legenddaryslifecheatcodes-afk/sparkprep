"""Data helpers for the Second Brain.

Uses plain exact-match queries so the same code runs on MongoDB (Motor) and on the
server's in-memory fallback database (MemoryCollection).
All Second Brain collections start with "sb_".
"""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from .org import AGENTS


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def today_str() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:16]


async def all_docs(db, collection: str, **eq) -> list[dict]:
    """Return every document that matches the exact key/value pairs."""
    out: list[dict] = []
    try:
        cursor = getattr(db, collection).find(eq or None)
    except Exception:
        return out
    async for doc in cursor:
        doc = dict(doc)
        doc.pop("_id", None)
        out.append(doc)
    return out


async def get_doc(db, collection: str, doc_id: str) -> dict | None:
    return await getattr(db, collection).find_one({"id": doc_id})


async def insert(db, collection: str, doc: dict) -> dict:
    doc = dict(doc)
    doc.setdefault("id", new_id())
    doc.setdefault("created_at", now_iso())
    await getattr(db, collection).insert_one(doc)
    return doc


async def update(db, collection: str, doc_id: str, fields: dict) -> None:
    fields = dict(fields)
    fields["updated_at"] = now_iso()
    await getattr(db, collection).update_one({"id": doc_id}, {"$set": fields})


async def audit(db, actor: dict, action: str, target: str = "", allowed: bool = True, detail: str = "") -> None:
    await insert(db, "sb_audit", {
        "actor": actor.get("id", "?"),
        "actor_team": actor.get("team"),
        "action": action,
        "target": target,
        "allowed": bool(allowed),
        "detail": detail[:500],
    })


async def ensure_agents(db) -> int:
    """Create any missing agent rows (with a fresh key). Existing rows and keys are kept."""
    existing = {a.get("id") for a in await all_docs(db, "sb_agents")}
    added = 0
    for a in AGENTS:
        if a.id in existing:
            continue
        await db.sb_agents.insert_one({
            "id": a.id,
            "name": a.name,
            "title": a.title,
            "team": a.team,
            "level": a.level,
            "reports_to": a.reports_to,
            "mission": a.mission,
            "api_key": "sba_" + secrets.token_hex(24),
            "status": "active",
            "created_at": now_iso(),
        })
        added += 1
    return added
