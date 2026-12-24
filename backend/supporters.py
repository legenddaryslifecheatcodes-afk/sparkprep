"""Founding Supporters (owner, 2026-12-24): the 30 people who put $500 or more toward SparkPrep. Each one gets a
numbered platinum nameplate on the public Supporters' wall for life. Separate from the 100 Founding Members.

A place is only given once Stripe says the money arrived (or the owner adds someone who paid another way). The
number is the record's own _id, so the same one can never be given twice. Amounts are never shown publicly."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from book_pass.badges import BadName, clean_wall_name, joined_day

TOTAL = 30
MIN_CENTS = 50_000                      # what a place on the wall takes
GIFT_MIN_CENTS = 100                    # any smaller amount is welcome too, without a place on the wall
MAX_CENTS = 2_500_000                   # a typing slip (an extra zero or two) should not reach the card
CHECKOUT_MINUTES = 31                   # a place is held this long while someone pays (Stripe's shortest is 30)

_lock = asyncio.Lock()


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def add(db, *, name: Optional[str], session_id: Optional[str] = None, by_hand: bool = False) -> Optional[dict]:
    """Give out the next number. The same payment never gets two. None = all 30 are taken (only by hand)."""
    async with _lock:
        if session_id:
            had = await db.supporters.find_one({"session_id": session_id})
            if had:
                return had
        while True:
            top = max([s["_id"] async for s in db.supporters.find({})], default=0)
            if by_hand and top >= TOTAL:
                return None
            doc = {"_id": top + 1, "name": name, "session_id": session_id, "by_hand": by_hand, "joined_at": _now().isoformat()}
            try:
                await db.supporters.insert_one(doc)
                return doc
            except Exception as e:  # noqa: BLE001 - number just taken by another process: try the next one
                if type(e).__name__ != "DuplicateKeyError":
                    raise


async def on_paid(db, record: dict) -> None:
    """Stripe confirmed the money (webhook or their return to the site; safe to repeat)."""
    if record["amount"] < MIN_CENTS:
        return                          # a smaller gift: thank you, but no nameplate
    await add(db, name=record.get("wall_name"), session_id=record["session_id"])


async def places_left(db) -> int:
    return max(0, TOTAL - await db.supporters.count_documents({}))


async def _being_paid(db) -> int:
    since = (_now() - timedelta(minutes=CHECKOUT_MINUTES + 4)).isoformat()
    return len([1 async for t in db.payment_transactions.find({"product": "supporter", "payment_status": "pending"})
                if t["amount"] >= MIN_CENTS and (t.get("created_at") or "") > since])


class ContributeIn(BaseModel):
    amount_cents: int
    name: str = Field("", max_length=200)
    origin_url: str = ""


class NameIn(BaseModel):
    name: str = Field("", max_length=200)


def _name(raw: str) -> Optional[str]:
    if not raw.strip():
        return None
    try:
        return clean_wall_name(raw)
    except BadName as e:
        raise HTTPException(400, str(e))


def build_router(*, db, stripe, get_current_user, is_admin) -> APIRouter:
    router = APIRouter(prefix="/supporters")

    def _owner_only(user: dict):
        if not is_admin(user):
            raise HTTPException(403, "Only the site owner can do this.")

    @router.get("")
    async def wall():
        """Public. Names their owners chose to show and the day they gave. Never an amount."""
        rows = sorted([s async for s in db.supporters.find({})], key=lambda s: s["_id"])
        named = [s["_id"] for s in rows if s.get("name")]
        return {"total": TOTAL, "left": await places_left(db), "min_cents": MIN_CENTS, "gift_min_cents": GIFT_MIN_CENTS, "max_cents": MAX_CENTS,
                "newest": max(named) if named else None,
                "supporters": [{"number": s["_id"], "name": s.get("name"),
                                "joined": joined_day(s["joined_at"]) if s.get("name") else None} for s in rows]}

    @router.post("/contribute")
    async def contribute(payload: ContributeIn):
        from book_pass.purchases import _stripe_ready, safe_origin
        _stripe_ready(stripe)
        if not GIFT_MIN_CENTS <= payload.amount_cents <= MAX_CENTS:
            raise HTTPException(400, f"Please choose an amount from ${GIFT_MIN_CENTS // 100:,} to ${MAX_CENTS // 100:,}.")
        place = payload.amount_cents >= MIN_CENTS
        name = _name(payload.name) if place else None
        left = await places_left(db)
        if place and left <= 0:
            raise HTTPException(409, f"All {TOTAL} Founding Supporter places are taken. Thank you.")
        if place and left <= await _being_paid(db):
            raise HTTPException(409, "Someone is paying for the last place right now. Please try again in half an hour.")
        site = safe_origin(payload.origin_url)
        try:
            session = await asyncio.to_thread(
                stripe.checkout.Session.create, mode="payment", payment_method_types=["card"], submit_type="pay",
                line_items=[{"quantity": 1, "price_data": {"currency": "usd", "unit_amount": payload.amount_cents, "product_data": {
                    "name": "SparkPrep Founding Supporter contribution" if place else "SparkPrep supporter contribution",
                    "description": "Helps build and run Legenddary SparkPrep. " + ("Includes your numbered nameplate on the Founding Supporters wall."
                                                                                if place else "Does not include a place on the Founding Supporters wall.")}}}],
                success_url=f"{site}/supporters?session_id={{CHECKOUT_SESSION_ID}}", cancel_url=f"{site}/supporters",
                metadata={"product": "supporter"}, expires_at=int(_now().timestamp()) + CHECKOUT_MINUTES * 60)
        except stripe.error.StripeError as e:
            raise HTTPException(500, f"Stripe error: {e}")
        await db.payment_transactions.insert_one({
            "session_id": session.id, "product": "supporter", "amount": payload.amount_cents, "currency": "usd", "wall_name": name,
            "status": "initiated", "payment_status": "pending", "created_at": _now().isoformat()})
        return {"checkout_url": session.url}

    @router.get("/paid/{session_id}")
    async def paid(session_id: str):
        """For the supporter coming back from paying: which nameplate is theirs."""
        s = await db.supporters.find_one({"session_id": session_id})
        if not s:
            t = await db.payment_transactions.find_one({"session_id": session_id, "product": "supporter", "payment_status": "paid"})
            if t and t["amount"] < MIN_CENTS:
                return {"number": None, "name": None}
            raise HTTPException(404, "Not found")
        return {"number": s["_id"], "name": s.get("name")}

    @router.post("/by-hand")
    async def by_hand(payload: NameIn, user: dict = Depends(get_current_user)):
        """Owner only: someone who really gave $500 or more another way (check, cash, transfer)."""
        _owner_only(user)
        s = await add(db, name=_name(payload.name), by_hand=True)
        if not s:
            raise HTTPException(409, f"All {TOTAL} places are taken.")
        return {"number": s["_id"]}

    @router.post("/{number}/name")
    async def rename(number: int, payload: NameIn, user: dict = Depends(get_current_user)):
        """Owner only: fix a name, or take it off with an empty one. The number stays that person's."""
        _owner_only(user)
        await db.supporters.update_one({"_id": number}, {"$set": {"name": _name(payload.name)}})
        return {"ok": True}

    return router
