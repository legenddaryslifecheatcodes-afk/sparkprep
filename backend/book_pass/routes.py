"""HTTP endpoints for the book-pass model. Built with injected dependencies (no import of server.py)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from . import badges, entitlements as ent
from .config import (FOUNDING_MEMBERS, FOUNDING_PERCENT_OFF, FOUNDING_STONE_MONTHS, MEMBER_LIBRARY_GRACE_DAYS, PASS_WINDOW_DAYS, PLANS, BOOK_PASS_PRICE_CENTS, book_pass_on, public_pricing)
from .purchases import start_checkout


class PassIn(BaseModel):
    origin_url: str
    audit_id: Optional[str] = None


class SubscribeIn(BaseModel):
    plan: str
    origin_url: str
    audit_id: Optional[str] = None


def build_router(*, db, get_current_user, stripe, find_project) -> APIRouter:
    """find_project(project_id, user) -> project dict or None (ownership check lives in server.py)."""
    router = APIRouter()

    def _require_model():
        if not book_pass_on():
            raise HTTPException(404, "Not available")

    @router.get("/pricing")
    async def pricing(request: Request):
        """The prices, as THIS visitor would pay them: a signed-in founding member sees their 20% off."""
        out = public_pricing()
        if not book_pass_on():
            return out
        m = out["membership"]
        off = badges.founding_price
        try:
            user = await get_current_user(request)
            open_to_me = not await badges.badge_for(db, user["id"])
            if not open_to_me:
                await ent.refresh_member_status(db, stripe, user["id"])
            mine = await badges.has_discount(db, user["id"])        # someone who left can't join as founding again
        except HTTPException:
            mine, open_to_me = False, True
        out["founding"] = {"percent": FOUNDING_PERCENT_OFF, "total": FOUNDING_MEMBERS, "mine": mine, "stone_months": FOUNDING_STONE_MONTHS,
                           "left": await badges.founding_left(db) if open_to_me else 0,
                           "price_cents": off(m["price_cents"]), "book_price_cents": off(m["book_price_cents"])}
        if mine:
            if not await ent.is_member(db, user["id"]):         # theirs for life: books bought without a membership too
                out["book"]["price_cents"] = off(out["book"]["price_cents"])
            m.update(price_cents=off(m["price_cents"]), book_price_cents=off(m["book_price_cents"]),
                     saves_per_book_cents=out["book"]["price_cents"] - off(m["book_price_cents"]))
            out["book"]["member_price_cents"] = m["book_price_cents"]
            for k in ("audit", "advanced_audit"):
                out[k]["price_cents"] = out[k]["credit_cents"] = off(out[k]["price_cents"])
        return out

    @router.post("/payments/book-pass")
    async def buy_book(payload: PassIn, user: dict = Depends(get_current_user)):
        _require_model()
        return await start_checkout(db=db, stripe=stripe, user=user, product="book_pass",
                                    origin_url=payload.origin_url, audit_id=payload.audit_id)

    @router.post("/payments/subscribe")
    async def subscribe(payload: SubscribeIn, user: dict = Depends(get_current_user)):
        _require_model()
        plan = PLANS.get(payload.plan)
        if not plan:
            raise HTTPException(400, "Unknown plan")
        if not plan["available"]:
            raise HTTPException(400, f"The {plan['name']} plan is coming soon.")
        return await start_checkout(db=db, stripe=stripe, user=user, product="subscription", plan=payload.plan,
                                    origin_url=payload.origin_url, audit_id=payload.audit_id)

    async def _set_cancel(user: dict, cancel: bool) -> dict:
        try:
            ends = await ent.set_membership_cancel(db, stripe, user["id"], cancel)
        except ent.NoMembership:
            raise HTTPException(404, "You don't have a membership to change.")
        except Exception:  # noqa: BLE001 - Stripe down: say so, never pretend it worked
            raise HTTPException(502, "We couldn't reach the payment company, so nothing changed. Please try again.")
        return {"cancel_at": ends, "library_grace_days": MEMBER_LIBRARY_GRACE_DAYS}

    @router.post("/membership/cancel")
    async def cancel_membership(user: dict = Depends(get_current_user)):
        """No more charges. Everything stays on until the end of the month already paid for."""
        return await _set_cancel(user, True)

    @router.post("/membership/keep")
    async def keep_membership(user: dict = Depends(get_current_user)):
        return await _set_cancel(user, False)

    @router.get("/me/books")
    async def my_books(user: dict = Depends(get_current_user)):
        _require_model()
        await ent.refresh_member_status(db, stripe, user["id"])   # catches cancellations Stripe never told us about
        return await ent.summary(db, user["id"])

    @router.get("/projects/{project_id}/book")
    async def book_status(project_id: str, user: dict = Depends(get_current_user)):
        _require_model()
        if not await find_project(project_id, user):
            raise HTTPException(404, "Project not found")
        w = await ent.project_window(db, user["id"], project_id)
        s = await ent.summary(db, user["id"])
        out = {"active": bool(w), "window_days": PASS_WINDOW_DAYS, "available_books": s["available_books"],
               "book_price_cents": s["book_price_cents"], "is_member": s["is_member"]}
        if w:
            ends = ent.parse(w["window_ends_at"])
            out.update(ends_at=w["window_ends_at"], seconds_left=int((ends - ent.now_utc()).total_seconds()))
        return out

    @router.post("/projects/{project_id}/activate-book")
    async def activate(project_id: str, user: dict = Depends(get_current_user)):
        _require_model()
        p = await find_project(project_id, user)
        if not p:
            raise HTTPException(404, "Project not found")
        try:
            credit, started = await ent.activate_book(db, user["id"], project_id)
        except ent.NoCredit:
            raise HTTPException(402, {"code": "no_book_credit", "msg": "You don't have a book to start yet. Buy one, or subscribe."})
        ends = ent.parse(credit["window_ends_at"])
        return {"started": started, "ends_at": credit["window_ends_at"],
                "seconds_left": int((ends - ent.now_utc()).total_seconds()), "window_days": PASS_WINDOW_DAYS}

    return router
