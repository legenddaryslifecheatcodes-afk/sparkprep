"""Referral credits (owner, 2026-12-31): reward only after the new author's first AI use that worked, once,
within a monthly cap; referral credits are spent last and never expire; existing credit rules unchanged."""
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ai_credits  # noqa: E402
import referrals  # noqa: E402


def _match(d, f):
    return all(d.get(k) == v for k, v in f.items())


class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    def __aiter__(self):
        self.i = iter(self.docs)
        return self

    async def __anext__(self):
        try:
            return dict(next(self.i))
        except StopIteration:
            raise StopAsyncIteration


class _Coll:
    def __init__(self):
        self.docs = []

    async def find_one(self, f):
        return next((dict(d) for d in self.docs if _match(d, f)), None)

    def find(self, f):
        return _Cursor([d for d in self.docs if _match(d, f)])

    async def insert_one(self, d):
        self.docs.append(dict(d))

    async def update_one(self, f, u):
        for d in self.docs:
            if _match(d, f):
                d.update(u["$set"])
                return


class _DB:
    def __init__(self):
        self.ai_credits = _Coll()
        self.referral_codes = _Coll()
        self.referrals = _Coll()


JAN = datetime(2027, 1, 5, tzinfo=timezone.utc)
FEB = datetime(2027, 2, 3, tzinfo=timezone.utc)
run = asyncio.run


def test_no_bonus_changes_nothing():
    db = _DB()
    b = run(ai_credits.balance(db, "u", "cover", member=False, now=JAN))
    assert b["left"] == 60 and b["bonus_left"] == 0
    left = run(ai_credits.spend(db, "u", "cover", 25, member=False, now=JAN))["left"]
    assert left == 35


def test_reward_only_after_first_ai_use_and_once():
    db = _DB()
    code = run(referrals.code_for(db, "inviter"))
    assert run(referrals.code_for(db, "inviter")) == code          # same code every time
    assert run(referrals.attach(db, "newbie", code.upper()))
    assert not run(referrals.attach(db, "newbie", code))            # only one inviter
    before = run(ai_credits.balance(db, "inviter", "cover", member=False, now=JAN))["left"]
    assert run(referrals.reward_if_due(db, "newbie", now=JAN))
    assert not run(referrals.reward_if_due(db, "newbie", now=JAN))  # paid once
    for pool in ai_credits.POOLS:
        b = run(ai_credits.balance(db, "inviter", pool, member=False, now=JAN))
        assert b["left"] == before + referrals.REFERRAL_CREDITS
        assert b["bonus_left"] == referrals.REFERRAL_CREDITS


def test_self_invite_and_bad_code_ignored():
    db = _DB()
    code = run(referrals.code_for(db, "me"))
    assert not run(referrals.attach(db, "me", code))
    assert not run(referrals.attach(db, "x", "nosuchcode"))
    assert not run(referrals.attach(db, "x", ""))
    assert not run(referrals.reward_if_due(db, "x", now=JAN))


def test_monthly_cap():
    db = _DB()
    code = run(referrals.code_for(db, "inv"))
    for i in range(referrals.REFERRAL_MAX_PER_MONTH + 2):
        run(referrals.attach(db, f"n{i}", code))
    paid = sum(run(referrals.reward_if_due(db, f"n{i}", now=JAN)) for i in range(referrals.REFERRAL_MAX_PER_MONTH + 2))
    assert paid == referrals.REFERRAL_MAX_PER_MONTH
    assert run(referrals.reward_if_due(db, f"n{referrals.REFERRAL_MAX_PER_MONTH}", now=FEB))  # next month it pays


def test_bonus_spent_last_and_kept_next_month():
    db = _DB()
    run(ai_credits.grant_bonus(db, "u", "cover", 25, now=JAN))
    s = run(ai_credits.spend(db, "u", "cover", 55, member=False, now=JAN))  # 50 welcome + 5 of the 10 monthly
    assert s["bonus_left"] == 25 and s["month_left"] == 5
    s = run(ai_credits.spend(db, "u", "cover", 10, member=False, now=JAN))  # 5 monthly + 5 referral
    assert s["month_left"] == 0 and s["bonus_left"] == 20
    b = run(ai_credits.balance(db, "u", "cover", member=False, now=FEB))
    assert b["bonus_left"] == 20 and b["left"] == 30                         # new 10 + 20 kept


def test_member_keeps_referral_credits():
    db = _DB()
    run(ai_credits.grant_bonus(db, "m", "writing", 25, now=JAN))
    b = run(ai_credits.balance(db, "m", "writing", member=True, now=JAN))
    assert b["left"] == 525
