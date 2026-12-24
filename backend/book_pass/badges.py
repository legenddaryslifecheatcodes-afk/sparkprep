"""Member badges (owner, 2026-12-24): every member gets a numbered badge in the order they joined, and the first
100 are platinum Founding Members. A number is given once, never reused, and kept even if they leave and come back.

The number is the record's own _id, so the database itself refuses to hand the same one out twice."""
from __future__ import annotations

import asyncio
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import FOUNDING_MEMBERS, FOUNDING_PERCENT_OFF, FOUNDING_STONE_MONTHS, MEMBERSHIP_PLAN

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


async def founder_status(db, user_id: str) -> Optional[dict]:
    """Where a founding member stands (owner, 2026-12-24). 20% off everything on SparkPrep:
      - while the membership that made them a founding member is still going (a failed card only pauses it), and
      - for life, even after cancelling, once they have been through FOUNDING_STONE_MONTHS paid months.
    Leaving before that ends it for good, even if they join again later. None = not a founding member."""
    b = await badge_for(db, user_id)
    if not b:
        return None
    rec = await db.member_badges.find_one({"user_id": user_id})
    sub = await db.book_subscriptions.find_one({"subscription_id": rec.get("subscription_id")}) or {}
    if not (b["founding"] or sub.get("founding")):
        return None
    stone_at = rec.get("stone_at")
    stone = bool(stone_at) and datetime.fromisoformat(stone_at) <= datetime.now(timezone.utc)
    return {"number": b["number"], "stone": stone, "stone_at": stone_at,
            "months_paid": min(rec.get("months_paid") or 0, FOUNDING_STONE_MONTHS), "months_needed": FOUNDING_STONE_MONTHS,
            "discount": stone or bool(sub and sub.get("status", "active") == "active")}


async def has_discount(db, user_id: str) -> bool:
    s = await founder_status(db, user_id)
    return bool(s and s["discount"])


async def count_paid_months(db, stripe, user_id: str, *, max_age_hours: float = 12, timeout_s: float = 5) -> None:
    """Ask Stripe how many months a founding member has really paid for. The third one's end date is when their
    discount is set in stone. Asked now and then while they are a member and once more after they leave, so it does
    not depend on any single message from Stripe arriving. If Stripe can't be reached, nothing changes."""
    if not await badge_for(db, user_id):
        return
    rec = await db.member_badges.find_one({"user_id": user_id})
    sub_id = (rec or {}).get("subscription_id") or ""
    if not rec or rec.get("stone_at") or rec.get("count_final") or not sub_id.startswith("sub_"):
        return
    sub = await db.book_subscriptions.find_one({"subscription_id": sub_id}) or {}
    over = sub.get("status") in ("canceled", "incomplete_expired")
    now, checked = datetime.now(timezone.utc), rec.get("counted_at")
    if checked and not over and now - datetime.fromisoformat(checked) < timedelta(hours=max_age_hours):
        return
    try:
        res = await asyncio.wait_for(asyncio.to_thread(stripe.Invoice.list, subscription=sub_id, status="paid", limit=24), timeout_s)
        rows = (res.get("data") if hasattr(res, "get") else getattr(res, "data", None)) or []
    except Exception:  # noqa: BLE001 - try again next time
        return
    from .entitlements import _get, invoice_period_end
    # a month only counts when money was really paid for it (not a $0 invoice)
    ends = sorted(e for e in (invoice_period_end(r) for r in rows if _get(r, "amount_paid", 0)) if e)
    upd = {"months_paid": len(ends), "counted_at": now.isoformat(), "count_final": over}
    if len(ends) >= FOUNDING_STONE_MONTHS:
        upd["stone_at"] = ends[FOUNDING_STONE_MONTHS - 1].isoformat()
    await db.member_badges.update_one({"user_id": user_id}, {"$set": upd})


# ------------------------------------------------------------------ the Founders' Wall
class BadName(Exception):
    pass


def clean_wall_name(raw: str) -> str:
    """The name a founding member wants on the public wall. Plain names only: no links, emails or odd characters."""
    name = " ".join((raw or "").split())
    if len(name) > 32:
        raise BadName("Please keep it to 32 letters or fewer, so it fits the stone.")
    if sum(c.isalpha() for c in name) < 2 or not all(c.isalnum() or c in " .,'\u2019-&" or unicodedata.category(c) in ("Mn", "Mc") for c in name):
        raise BadName("Please use a name with letters, numbers and simple marks like . ' - &")
    if re.search(r"https?|www\.|\w\.(com|net|org|co|io|info|shop|me|ly)\b", name, re.I):
        raise BadName("Please use a name, not a web address.")
    return name


async def carve_name(db, user_id: str, raw: str) -> Optional[dict]:
    """Put (or, with an empty name, take off) a founding member's name. None = they have no place on the wall."""
    b = await badge_for(db, user_id)
    if not b or not b["founding"]:
        return None
    name = clean_wall_name(raw) if (raw or "").strip() else None
    await db.member_badges.update_one({"user_id": user_id}, {"$set": {
        "wall_name": name, "carved_at": datetime.now(timezone.utc).isoformat() if name else None}})
    return {"number": b["number"], "name": name}


def joined_day(iso_time: Optional[str]) -> Optional[str]:
    """The day they joined, as YYYY-MM-DD in US Eastern time, so the date in the stone is the same for everyone."""
    if not iso_time:
        return None
    t = datetime.fromisoformat(iso_time)
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    try:
        return t.astimezone(ZoneInfo("America/New_York")).date().isoformat()
    except ZoneInfoNotFoundError:
        return t.astimezone(timezone(timedelta(hours=-5))).date().isoformat()


async def wall(db) -> dict:
    """What everybody sees. Only names their owners chose to put there, with the day they joined; nothing else about anyone."""
    left = await founding_left(db)
    rows = [b async for b in db.member_badges.find({}) if b["_id"] <= FOUNDING_MEMBERS]
    named = [b for b in rows if b.get("wall_name")]
    newest = max(named, key=lambda b: b.get("carved_at") or "")["_id"] if named else None
    return {"total": FOUNDING_MEMBERS, "left": left, "newest": newest,
            "founders": [{"number": b["_id"], "name": b.get("wall_name"),
                          "joined": joined_day(b.get("joined_at")) if b.get("wall_name") else None} for b in sorted(rows, key=lambda b: b["_id"])]}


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
