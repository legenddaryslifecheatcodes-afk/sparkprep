"""Member badges (owner, 2026-12-24): every member gets a numbered badge in the order they joined, and the first
100 are platinum Founding Members. A number is given once, never reused, and kept even if they leave and come back.

The number is the record's own _id, so the database itself refuses to hand the same one out twice."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional

from .config import FOUNDING_MEMBERS, FOUNDING_PERCENT_OFF, MEMBERSHIP_PLAN

CHECKOUT_MINUTES = 31                   # a founding-price checkout must be paid within this (Stripe's shortest is 30)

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
                                                       "subscription_id": s.get("subscription_id"),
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


# ------------------------------------------------------------------ the founding members' 20% off
def founding_price(cents: int) -> int:
    return cents * (100 - FOUNDING_PERCENT_OFF) // 100


async def has_discount(db, user_id: str) -> bool:
    """20% off everything on SparkPrep while the membership that made them a founding member is still going.
    Cancelling ends it for good, even if they join again later (owner, 2026-12-24). A failed card only pauses it."""
    b = await badge_for(db, user_id)
    if not b:
        return False
    rec = await db.member_badges.find_one({"user_id": user_id})
    sub = await db.book_subscriptions.find_one({"subscription_id": rec.get("subscription_id")})
    return bool(sub and sub.get("status", "active") == "active" and (b["founding"] or sub.get("founding")))


async def can_join_as_founding(db, user_id: str) -> bool:
    """Is there a founding spot for this person right now? Spots someone else is in the middle of paying for count
    as taken, so nobody is promised a price that is gone when they finish. A returning member already used theirs."""
    if await badge_for(db, user_id):
        return False
    since = (datetime.now(timezone.utc) - timedelta(minutes=CHECKOUT_MINUTES + 4)).isoformat()
    paying = set()
    async for t in db.payment_transactions.find({"product": "subscription", "founding": True, "payment_status": "pending"}):
        if t.get("user_id") != user_id and (t.get("created_at") or "") > since:
            paying.add(t.get("user_id"))
    return await founding_left(db) - len(paying) > 0
