"""Book credits and 14-day windows.

A *credit* is the right to start ONE book. It comes from a one-time book pass, or from a subscription (N per
billing period; unused ones expire at the period end). Starting a book on a project consumes a credit and opens a
window (PASS_WINDOW_DAYS) of unlimited exports for that project. Everything is stored in `book_credits`.

Only plain equality filters are used so this runs identically on MongoDB and on the in-memory dev database.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from .config import (BOOK_PASS_PRICE_CENTS, MEMBER_BOOK_PRICE_CENTS, MEMBER_LIBRARY_GRACE_DAYS, MEMBERSHIP_PLAN,
                     PASS_WINDOW_DAYS, PAID_EFFECTIVE_TIER, PLANS)


class NoCredit(Exception):
    """The customer has no unused book to start."""


class BookRequired(Exception):
    """A project needs an active book window for what it is trying to do."""

    def __init__(self, has_credit: bool):
        self.has_credit = has_credit
        super().__init__("book_required")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def parse(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    dt = datetime.fromisoformat(s)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def credit_state(c: dict, now: datetime) -> str:
    """available | active | finished | expired"""
    if c.get("project_id"):
        ends = parse(c.get("window_ends_at"))
        return "active" if ends and ends > now else "finished"
    exp = parse(c.get("expires_at"))
    return "expired" if exp and exp <= now else "available"


async def _credits(db, user_id: str) -> list[dict]:
    out = []
    async for c in db.book_credits.find({"user_id": user_id}):
        out.append(c)
    return out


async def grant_credit(db, user_id: str, source: str, *, dedupe_key: str, session_id: Optional[str] = None,
                       invoice_id: Optional[str] = None, subscription_id: Optional[str] = None,
                       plan: Optional[str] = None, expires_at: Optional[datetime] = None) -> tuple[dict, bool]:
    """Idempotent: the same Stripe session/invoice never grants twice (webhooks retry; the customer's browser
    may also trigger the same grant). Returns (credit, created)."""
    existing = await db.book_credits.find_one({"dedupe_key": dedupe_key})
    if existing:
        return existing, False
    doc = {
        "credit_id": uuid.uuid4().hex, "user_id": user_id, "source": source, "dedupe_key": dedupe_key,
        "session_id": session_id, "invoice_id": invoice_id, "subscription_id": subscription_id, "plan": plan,
        "created_at": iso(now_utc()), "expires_at": iso(expires_at) if expires_at else None,
        "project_id": None, "activated_at": None, "window_ends_at": None, "fingerprint": None,
    }
    await db.book_credits.insert_one(doc)
    return doc, True


async def has_paid_access(db, user_id: str, now: Optional[datetime] = None) -> bool:
    now = now or now_utc()
    return any(credit_state(c, now) in ("available", "active") for c in await _credits(db, user_id))


async def effective_tier(db, user: dict, *, exempt: bool) -> str:
    """The plan tier the existing plan-locked features should see under the book model. Admins/beta testers keep
    whatever they have; everyone else is 'free' until they hold a book, then unlocked."""
    if exempt:
        return user.get("tier", "free")
    return PAID_EFFECTIVE_TIER if await has_paid_access(db, user["id"]) else "free"


async def project_window(db, user_id: str, project_id: str, now: Optional[datetime] = None) -> Optional[dict]:
    now = now or now_utc()
    async for c in db.book_credits.find({"user_id": user_id, "project_id": project_id}):
        if credit_state(c, now) == "active":
            return c
    return None


async def activate_book(db, user_id: str, project_id: str, *, now: Optional[datetime] = None,
                        fingerprint: Optional[dict] = None) -> tuple[dict, bool]:
    """Start a book: consume one unused credit and open the window. Already-active projects are left alone."""
    now = now or now_utc()
    existing = await project_window(db, user_id, project_id, now)
    if existing:
        return existing, False
    usable = [c for c in await _credits(db, user_id) if credit_state(c, now) == "available"]
    # spend the credit that will vanish soonest first (subscription months), then never-expiring passes
    usable.sort(key=lambda c: (c.get("expires_at") is None, c.get("expires_at") or ""))
    for c in usable:
        ends = now + timedelta(days=PASS_WINDOW_DAYS)
        res = await db.book_credits.update_one(
            {"credit_id": c["credit_id"], "project_id": None},          # atomic claim: only if still unused
            {"$set": {"project_id": project_id, "activated_at": iso(now), "window_ends_at": iso(ends),
                      "fingerprint": fingerprint}},
        )
        if getattr(res, "matched_count", 1):
            c.update(project_id=project_id, activated_at=iso(now), window_ends_at=iso(ends), fingerprint=fingerprint)
            return c, True
    raise NoCredit()


class NoStartedBook(Exception):
    """That project has no started (paid) book to reset."""


async def latest_started_credit(db, project_id: str) -> Optional[dict]:
    """The book most recently started on a project, whether its days are still running or already over."""
    found = [c async for c in db.book_credits.find({"project_id": project_id}) if c.get("activated_at")]
    return max(found, key=lambda c: parse(c["activated_at"])) if found else None


async def reset_window(db, project_id: str, *, by: str = "", now: Optional[datetime] = None) -> tuple[dict, bool]:
    """Owner's reset (2026-12-24): the book's days start over from now, at no charge, even if they already ran out.
    It is the same credit, so no extra book is given away and the same-book check stays as it was. A second press
    within a minute changes nothing. Returns (credit, changed)."""
    now = now or now_utc()
    c = await latest_started_credit(db, project_id)
    if not c:
        raise NoStartedBook()
    ends, old = now + timedelta(days=PASS_WINDOW_DAYS), parse(c.get("window_ends_at"))
    if old and old > ends - timedelta(minutes=1):
        return c, False
    changes = {"window_ends_at": iso(ends),
               "resets": [*(c.get("resets") or []), {"at": iso(now), "by": by, "previous_end": c.get("window_ends_at")}]}
    await db.book_credits.update_one({"credit_id": c["credit_id"]}, {"$set": changes})
    c.update(changes)
    return c, True


async def require_active_book(db, user_id: str, project_id: str, now: Optional[datetime] = None) -> dict:
    now = now or now_utc()
    w = await project_window(db, user_id, project_id, now)
    if not w:
        raise BookRequired(has_credit=any(credit_state(c, now) == "available" for c in await _credits(db, user_id)))
    return w


async def is_member(db, user_id: str) -> bool:
    """True while the customer's $9.99/month membership is active (a cancelled one stops the member price)."""
    async for s in db.book_subscriptions.find({"user_id": user_id, "plan": MEMBERSHIP_PLAN}):
        if s.get("status", "active") == "active":
            return True
    return False


MEMBER_RECHECK_HOURS = 6


async def refresh_member_status(db, stripe, user_id: str, *, max_age_hours: float = MEMBER_RECHECK_HOURS,
                                timeout_s: float = 6.0) -> None:
    """Ask Stripe whether each 'active' membership is really still active.

    Without a Stripe webhook the server never hears about a cancellation, so a cancelled member would stay
    'active' forever. This re-checks each active membership at most every `max_age_hours`. If Stripe can't be
    reached, nothing changes (a network hiccup must never lock a paying member out)."""
    import asyncio
    if stripe is None or not str(getattr(stripe, "api_key", "") or "").startswith(("sk_live_", "rk_live_", "sk_test_", "rk_test_")) \
            or str(stripe.api_key).startswith("sk_test_not_configured"):
        return
    now = now_utc()
    async for s in db.book_subscriptions.find({"user_id": user_id, "plan": MEMBERSHIP_PLAN}):
        sub_id = s.get("subscription_id") or ""
        if s.get("status", "active") != "active" or not sub_id.startswith("sub_"):
            continue
        checked = s.get("verified_at")
        if checked and now - parse(checked) < timedelta(hours=max_age_hours):
            continue
        try:
            live = await asyncio.wait_for(asyncio.to_thread(stripe.Subscription.retrieve, sub_id), timeout_s)
            status = (live.get("status") if hasattr(live, "get") else getattr(live, "status", None)) or ""
        except Exception:  # noqa: BLE001 - Stripe down / slow / unknown id: keep what we have
            continue
        new_status = "active" if status in ("active", "trialing") else (status or "canceled")
        upd = {"status": new_status, "verified_at": iso(now), "cancel_at": _cancel_at(live)}
        if new_status in ENDED_STATUSES:
            upd["ended_at"] = iso(now)            # the 30 library days count from when we could first tell them
        await db.book_subscriptions.update_one({"subscription_id": sub_id}, {"$set": upd})
    from . import badges
    await badges.count_paid_months(db, stripe, user_id)     # founding members: how close to "for life"


# ------------------------------------------------------------------ cancelling, and the 30 library days after it
ENDED_STATUSES = ("canceled", "incomplete_expired")


def _cancel_at(live) -> Optional[str]:
    """When a membership set to cancel really ends (the end of the month already paid for), or None."""
    ts = _get(live, "cancel_at")
    return iso(datetime.fromtimestamp(int(ts), tz=timezone.utc)) if ts else None


class NoMembership(Exception):
    pass


async def set_membership_cancel(db, stripe, user_id: str, cancel: bool) -> Optional[str]:
    """The member's own Cancel button (cancel=True) or "Keep my membership" (False). The membership runs to the
    end of the month they already paid for. Returns that end date, or None when it keeps renewing."""
    import asyncio
    live = None
    async for s in db.book_subscriptions.find({"user_id": user_id, "plan": MEMBERSHIP_PLAN}):
        if s.get("status") in ENDED_STATUSES:
            continue
        live = await asyncio.to_thread(stripe.Subscription.modify, s["subscription_id"], cancel_at_period_end=cancel)
        await db.book_subscriptions.update_one({"subscription_id": s["subscription_id"]},
                                               {"$set": {"cancel_at": _cancel_at(live)}})
    if live is None:
        raise NoMembership()
    return _cancel_at(live)


async def library_erase_at(db, user_id: str) -> Optional[datetime]:
    """When a former member's Author Studio books and files are erased: 30 days after the membership ended.
    None while any membership is active or only has a failed payment, or when there never was one."""
    ended = []
    async for s in db.book_subscriptions.find({"user_id": user_id, "plan": MEMBERSHIP_PLAN}):
        if s.get("status", "active") not in ENDED_STATUSES:
            return None
        if not s.get("ended_at"):                 # ended before this rule existed: they get their full 30 days
            s["ended_at"] = iso(now_utc())
            await db.book_subscriptions.update_one({"subscription_id": s["subscription_id"]},
                                                   {"$set": {"ended_at": s["ended_at"]}})
        ended.append(parse(s["ended_at"]))
    return max(ended) + timedelta(days=MEMBER_LIBRARY_GRACE_DAYS) if ended else None


async def membership_surely_over(db, stripe, user_id: str) -> bool:
    """Asked right before anything is erased: does Stripe itself say every membership of theirs is over?
    Any doubt (Stripe can't be reached, an id we don't know) means no, so nothing is erased."""
    import asyncio
    seen = 0
    async for s in db.book_subscriptions.find({"user_id": user_id, "plan": MEMBERSHIP_PLAN}):
        try:
            live = await asyncio.wait_for(asyncio.to_thread(stripe.Subscription.retrieve, s["subscription_id"]), 10)
        except Exception:  # noqa: BLE001
            return False
        status = _get(live, "status")
        if status not in ENDED_STATUSES:
            if status in ("active", "trialing"):
                await db.book_subscriptions.update_one({"subscription_id": s["subscription_id"]},
                                                       {"$set": {"status": "active", "ended_at": None}})
            return False
        seen += 1
    return seen > 0


async def book_price_cents(db, user_id: str) -> int:
    """What ONE book costs this customer right now: the member price while a membership is active."""
    from . import badges
    price = MEMBER_BOOK_PRICE_CENTS if await is_member(db, user_id) else BOOK_PASS_PRICE_CENTS
    return badges.founding_price(price) if await badges.has_discount(db, user_id) else price


async def summary(db, user_id: str, now: Optional[datetime] = None) -> dict:
    now = now or now_utc()
    credits = await _credits(db, user_id)
    windows, available = [], 0
    for c in credits:
        st = credit_state(c, now)
        if st == "available":
            available += 1
        elif st == "active":
            ends = parse(c["window_ends_at"])
            windows.append({"project_id": c["project_id"], "ends_at": c["window_ends_at"],
                            "seconds_left": int((ends - now).total_seconds())})
    sub = None
    async for s in db.book_subscriptions.find({"user_id": user_id}):
        if sub and sub["status"] == "active" and s.get("status") != "active":
            continue                              # an old ended membership never hides the active one
        sub = {"plan": s.get("plan"), "status": s.get("status"), "plan_name": PLANS.get(s.get("plan"), {}).get("name"),
               "cancel_at": s.get("cancel_at")}
    from . import badges
    member = await is_member(db, user_id)
    f = await badges.founder_status(db, user_id)
    return {"founding_discount": bool(f and f["discount"]), "founder": f, "available_books": available, "active_windows": windows, "subscription": sub, "is_member": member,
            "book_price_cents": await book_price_cents(db, user_id),
            "library_grace_days": MEMBER_LIBRARY_GRACE_DAYS}


# ------------------------------------------------------------------ Stripe -> credits
def _get(obj, key, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def invoice_period_end(invoice) -> Optional[datetime]:
    """End of the billing period an invoice pays for (when that month's unused books expire)."""
    lines = _get(_get(invoice, "lines"), "data") or []
    ts = _get(_get(lines[0], "period"), "end") if lines else None
    ts = ts or _get(invoice, "period_end")
    return datetime.fromtimestamp(int(ts), tz=timezone.utc) if ts else None


async def register_subscription(db, *, user_id: str, subscription_id: str, plan: str, status: str = "active"):
    existing = await db.book_subscriptions.find_one({"subscription_id": subscription_id})
    if existing:
        await db.book_subscriptions.update_one({"subscription_id": subscription_id}, {"$set": {"status": status}})
        return
    await db.book_subscriptions.insert_one({"subscription_id": subscription_id, "user_id": user_id, "plan": plan,
                                            "status": status, "created_at": iso(now_utc())})


async def grant_for_invoice(db, invoice, *, user_id: str, subscription_id: str, plan: str) -> int:
    """One paid subscription invoice = books_per_period credits, expiring when that period ends."""
    inv_id = _get(invoice, "id")
    n = PLANS.get(plan, {}).get("books_per_period", 1)
    expires = invoice_period_end(invoice)
    made = 0
    for i in range(n):
        _, created = await grant_credit(db, user_id, "subscription", dedupe_key=f"invoice:{inv_id}:{i}", invoice_id=inv_id,
                                        subscription_id=subscription_id, plan=plan, expires_at=expires)
        made += int(created)
    return made
