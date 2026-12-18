"""Data helpers for the Second Brain.

Uses plain exact-match queries so the same code runs on MongoDB (Motor) and on the
server's in-memory fallback database (MemoryCollection).
All Second Brain collections start with "sb_".
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .org import ALL_POSITIONS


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


async def _purge_rule_agents_once(db) -> bool:
    """Remove all records created by the removed rule-based agents, once.

    Real site data (sb_leads contacts/signals, pageviews, users, payments,
    free-check claims, social settings) is kept. Fake agent output and fake
    lead classifications are removed.
    """
    marker = await get_doc(db, "sb_meta", "lsf_rule_agents_removed_v1")
    if marker:
        return False
    # Remove all work and history created by rule-based agents.
    for coll in (
        "sb_findings", "sb_recommendations", "sb_strategies", "sb_handoffs",
        "sb_public_content", "sb_reports", "sb_tasks", "sb_cycles", "sb_vault",
        "sb_lead_events",
    ):
        try:
            await getattr(db, coll).delete_many({})
        except Exception:
            pass
    # Remove unsent rule-drafted outreach. Keep any real sent email record.
    for row in await all_docs(db, "sb_outreach"):
        if row.get("status") != "sent":
            try:
                await db.sb_outreach.delete_many({"id": row.get("id")})
            except Exception:
                pass
        else:
            await db.sb_outreach.update_one({"id": row.get("id")}, {"$set": {"agent_id": "legacy_rule_agent"}})
    # Reset fake rule classifications; keep the real contact data and signals.
    for lead in await all_docs(db, "sb_leads"):
        await db.sb_leads.update_one({"id": lead.get("id")}, {"$set": {
            "status": "new", "bucket": "unclassified", "score": 0, "tags": [], "reason": "",
            "next_action": "", "assigned_to": None, "classified_cycle": "", "classified_by": "",
            "updated_at": now_iso(),
        }})
    await insert(db, "sb_meta", {
        "id": "lsf_rule_agents_removed_v1", "note": "Rule-based LSF agents removed; all positions are empty.",
    })
    return True


async def ensure_agents(db) -> int:
    """Replace any legacy agent rows with 20 empty position rows plus empty overseer.

    Every row has status "empty", no API key and no agent identity.
    """
    await _purge_rule_agents_once(db)
    existing = await all_docs(db, "sb_agents")
    wanted = {p.id: p for p in ALL_POSITIONS}
    clean = (
        len(existing) == len(wanted)
        and all(
            a.get("id") in wanted
            and a.get("status") == "empty"
            and not a.get("api_key")
            and a.get("name") == "Open position"
            for a in existing
        )
    )
    if clean:
        return 0
    try:
        await db.sb_agents.delete_many({})
    except Exception:
        pass
    for p in ALL_POSITIONS:
        await db.sb_agents.insert_one({
            "id": p.id,
            "name": "Open position",
            "title": p.title,
            "team": p.team,
            "level": p.level,
            "reports_to": p.reports_to,
            "mission": "",
            "api_key": "",
            "status": "empty",
            "created_at": now_iso(),
        })
    return len(ALL_POSITIONS)
