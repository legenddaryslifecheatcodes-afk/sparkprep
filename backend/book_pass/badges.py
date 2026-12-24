"""Member badges (owner, 2026-12-24): every member gets a numbered badge in the order they joined, and the first
100 are platinum Founding Members. A number is given once, never reused, and kept even if they leave and come back.

The number is the record's own _id, so the database itself refuses to hand the same one out twice."""
from __future__ import annotations

import asyncio
from typing import Optional

from .config import FOUNDING_MEMBERS, MEMBERSHIP_PLAN

_lock = asyncio.Lock()


def _public(b: dict) -> dict:
    return {"number": b["_id"], "founding": b["_id"] <= FOUNDING_MEMBERS, "seen": bool(b.get("seen_at"))}


async def ensure_badges(db) -> None:
    """Give a number to every member who doesn't have one yet, earliest member first. Safe to run any time."""
    async with _lock:
        subs = [s async for s in db.book_subscriptions.find({"plan": MEMBERSHIP_PLAN})]
        have, top = set(), 0
        async for b in db.member_badges.find({}):
            have.add(b["user_id"])
            top = max(top, b["_id"])
        for s in sorted(subs, key=lambda s: s.get("created_at") or ""):
            if s["user_id"] in have:
                continue
            have.add(s["user_id"])
            while not await db.member_badges.find_one({"user_id": s["user_id"]}):
                top += 1
                try:
                    await db.member_badges.insert_one({"_id": top, "user_id": s["user_id"],
                                                       "joined_at": s.get("created_at"), "seen_at": None})
                    break
                except Exception as e:  # noqa: BLE001 - number just taken by another process: try the next one
                    if type(e).__name__ != "DuplicateKeyError":
                        raise


async def badge_for(db, user_id: str) -> Optional[dict]:
    b = await db.member_badges.find_one({"user_id": user_id})
    if not b:
        await ensure_badges(db)
        b = await db.member_badges.find_one({"user_id": user_id})
    return _public(b) if b else None


async def mark_seen(db, user_id: str, when: str) -> None:
    await db.member_badges.update_one({"user_id": user_id}, {"$set": {"seen_at": when}})


async def founding_left(db) -> int:
    await ensure_badges(db)
    return max(0, FOUNDING_MEMBERS - await db.member_badges.count_documents({}))
