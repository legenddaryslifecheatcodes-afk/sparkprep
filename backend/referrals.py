"""Referral credits (owner, 2026-12-31): an author who brings in a new author earns extra AI credits.

How it works:
  - Every account has its own invite link: /register?invite=<code>. The code is made the first time it is asked for.
  - A new account made from that link remembers who invited it (never the inviter itself, never a second inviter).
  - The inviter is rewarded only once the new author really uses Legenddary SparkPrep: their first AI helper use
    that worked. A sign-up alone earns nothing, so fake accounts can't farm credits.
  - Reward: REFERRAL_CREDITS in each editor (cover and book), spent after the free and monthly credits, never expire.
  - At most REFERRAL_MAX_PER_MONTH rewards per inviter per calendar month (UTC), so it can't be abused.
"""
import secrets
from datetime import datetime, timezone

import ai_credits

REFERRAL_CREDITS = 25          # per editor, per new author (owner picks the final number)
REFERRAL_MAX_PER_MONTH = 10
CODE_CHARS = "abcdefghjkmnpqrstuvwxyz23456789"


def _new_code() -> str:
    return "".join(secrets.choice(CODE_CHARS) for _ in range(8))


async def code_for(db, user_id: str) -> str:
    doc = await db.referral_codes.find_one({"user_id": user_id})
    if doc:
        return doc["code"]
    for _ in range(5):
        code = _new_code()
        if not await db.referral_codes.find_one({"code": code}):
            await db.referral_codes.insert_one({"user_id": user_id, "code": code,
                                                "created_at": datetime.now(timezone.utc).isoformat()})
            return code
    raise RuntimeError("could not make a unique invite code")


async def attach(db, new_user_id: str, code: str) -> bool:
    """Called right after sign-up. Remembers who invited this account. Never raises on a bad code."""
    code = (code or "").strip().lower()[:16]
    if not code:
        return False
    owner = await db.referral_codes.find_one({"code": code})
    if not owner or owner["user_id"] == new_user_id:
        return False
    if await db.referrals.find_one({"new_user_id": new_user_id}):
        return False
    await db.referrals.insert_one({"new_user_id": new_user_id, "inviter_id": owner["user_id"], "rewarded": False,
                                   "created_at": datetime.now(timezone.utc).isoformat()})
    return True


async def reward_if_due(db, user_id: str, now=None) -> bool:
    """Called after one of this account's AI uses worked. Pays its inviter once, within the monthly cap."""
    ref = await db.referrals.find_one({"new_user_id": user_id})
    if not ref or ref.get("rewarded"):
        return False
    now = now or datetime.now(timezone.utc)
    month = ai_credits.period(now)
    paid = [r async for r in db.referrals.find({"inviter_id": ref["inviter_id"], "rewarded_month": month})]
    if len(paid) >= REFERRAL_MAX_PER_MONTH:
        return False
    await db.referrals.update_one({"new_user_id": user_id}, {"$set": {
        "rewarded": True, "rewarded_month": month, "rewarded_at": now.isoformat(), "credits": REFERRAL_CREDITS}})
    for pool in ai_credits.POOLS:
        await ai_credits.grant_bonus(db, ref["inviter_id"], pool, REFERRAL_CREDITS, now)
    return True


def build_router(*, db, get_current_user):
    from fastapi import APIRouter, Depends  # imported here so the reward rules can be tested on their own

    router = APIRouter()

    @router.get("/referral")
    async def my_referral(user: dict = Depends(get_current_user)):
        """The signed-in author's invite code and how many authors it has brought in."""
        code = await code_for(db, user["id"])
        joined = rewarded = 0
        async for r in db.referrals.find({"inviter_id": user["id"]}):
            joined += 1
            rewarded += 1 if r.get("rewarded") else 0
        return {"code": code, "path": f"/register?invite={code}", "joined": joined, "rewarded": rewarded,
                "credits_each": REFERRAL_CREDITS, "credits_earned": rewarded * REFERRAL_CREDITS,
                "max_per_month": REFERRAL_MAX_PER_MONTH}

    return router
