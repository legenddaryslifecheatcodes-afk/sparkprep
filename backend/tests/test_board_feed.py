"""Progress-board feed (owner's ask, 2026-11-29): counts only, real people only, the owner's own sign-up and test
payments left out, and the log line parses back to the same numbers."""
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import board_feed  # noqa: E402


class Col:
    def __init__(self, docs):
        self.docs = docs

    def find(self, q):
        docs = self.docs
        if "day" in q:
            docs = [d for d in docs if d["day"] in q["day"]["$in"]]
        for k, v in q.items():
            if k != "day":
                docs = [d for d in docs if d.get(k) == v]

        async def gen():
            for d in docs:
                yield d
        return gen()


class FakeDB:
    pass


def _db():
    db = FakeDB()
    db.pageviews = Col([
        {"day": "2026-11-29", "visitor": "a", "event": "pageview", "bot": False, "at": "2026-11-29T11:58:00+00:00"},
        {"day": "2026-11-29", "visitor": "a", "event": "pageview", "bot": False, "at": "2026-11-29T11:00:00+00:00"},
        {"day": "2026-11-29", "visitor": "b", "event": "pageview", "bot": True, "at": "2026-11-29T11:59:00+00:00"},
        {"day": "2026-11-29", "visitor": "c", "event": "click", "bot": False, "at": "2026-11-29T11:59:00+00:00"},
        {"day": "2026-11-28", "visitor": "d", "event": "pageview", "bot": False, "at": "2026-11-28T11:00:00+00:00"},
        {"day": "2026-11-01", "visitor": "e", "event": "pageview", "bot": False, "at": "2026-11-01T11:00:00+00:00"},
        {"day": "2026-10-20", "visitor": "f", "event": "pageview", "bot": False, "at": "2026-10-20T11:00:00+00:00"},
    ])
    db.users = Col([{"id": "u1", "email": "owner@x.com", "created_at": "2026-11-28"},
                    {"id": "u2", "email": "p@x.com", "created_at": "2026-11-27"},
                    {"id": "g", "is_guest": True, "created_at": "2026-11-28"}])
    db.free_audit_claims = Col([{"claimed_at": "2026-11-25T10:00"}, {"claimed_at": "2026-11-02T10:00"}])
    db.payment_transactions = Col([{"payment_status": "paid", "user_id": "u1", "paid_at": "2026-11-28"},
                                   {"payment_status": "paid", "user_id": "u2", "paid_at": "2026-11-28"},
                                   {"payment_status": "paid", "user_id": "u2", "paid_at": "2026-11-29"}])
    return db


NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def test_board_stats_counts_people_only():
    s = asyncio.run(board_feed.build_stats(_db(), admin_email="owner@x.com", now=NOW))
    assert s["today"] == 1 and s["live_now"] == 1            # bot and non-page events left out
    assert s["last_7_days"] == 2 and s["month_to_date"] == 3   # Oct 20 is outside the month
    assert s["signups_7d"] == 1                                # owner and guests left out
    assert s["free_checks_7d"] == 1 and s["free_checks_month"] == 2
    assert s["customers"] == 1 and s["paid_this_month"] == 2   # owner's own test payment left out
    assert len(s["by_day"]) == board_feed.DAYS


def test_log_line_round_trips_and_names_nobody():
    s = asyncio.run(board_feed.build_stats(_db(), admin_email="owner@x.com", now=NOW))
    line = board_feed.stats_line(s)
    assert line.startswith("SPSTATS ") and json.loads(line[len("SPSTATS "):]) == s
    assert "@" not in line and '"a"' not in line
