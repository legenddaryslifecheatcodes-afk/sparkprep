"""Live numbers for the owner's progress board (owner's ask, 2026-11-29: "it should be live").

The board is a private claude.ai page. Pages there can't call other websites, but they can read the owner's own
Render logs through his Render connector. So every couple of minutes the server writes ONE log line:

    SPSTATS {"at": ..., "today": ..., "by_day": [[day, visitors], ...], ...}

Counts only, the same ones /admin/traffic shows (real people per day, bots left out). No IPs, no emails, no
pages, no visitor ids: nothing in the line points to a person. The board reads the newest line.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from traffic import is_real_pageview, is_test_email

logger = logging.getLogger("sparkprep")

PREFIX = "SPSTATS "
EVERY_SECONDS = 120
DAYS = 35


def _day(dt) -> str:
    return dt.strftime("%Y-%m-%d")


async def build_stats(db, *, admin_email: str = "", now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    day_list = [_day(now - timedelta(days=i)) for i in range(DAYS - 1, -1, -1)]
    per_day = {d: set() for d in day_list}
    five_min_ago = (now - timedelta(minutes=5)).isoformat()
    live = set()
    async for pv in db.pageviews.find({"day": {"$in": day_list}}):
        if not is_real_pageview(pv):
            continue
        d, v = pv.get("day"), pv.get("visitor")
        if d in per_day and v:
            per_day[d].add(v)
            if d == day_list[-1] and str(pv.get("at", "")) >= five_min_ago:
                live.add(v)
    by_day = [[d, len(per_day[d])] for d in day_list]
    last7 = by_day[-7:]
    month = _day(now)[:7]

    week_start = day_list[-7]
    month_start = month + "-01"
    signups_7d = signups_month = 0
    async for u in db.users.find({}):
        if u.get("is_guest") or (admin_email and u.get("email") == admin_email) or is_test_email(u.get("email") or ""):
            continue
        made = str(u.get("created_at", ""))[:10]
        signups_7d += made >= week_start
        signups_month += made >= month_start
    checks_7d = checks_month = 0
    async for c in db.free_audit_claims.find({}):
        if is_test_email(c.get("email") or c.get("claimed_email") or ""):
            continue
        claimed = str(c.get("claimed_at", ""))[:10]
        checks_7d += claimed >= week_start
        checks_month += claimed >= month_start

    admin_ids = set()
    if admin_email:
        async for u in db.users.find({"email": admin_email}):
            admin_ids.add(u.get("id"))
    buyers = set()
    paid_month = 0
    async for t in db.payment_transactions.find({"payment_status": "paid"}):
        if t.get("user_id") and t.get("user_id") in admin_ids:
            continue
        buyers.add(t.get("user_id") or t.get("audit_id") or t.get("session_id"))
        paid_day = str(t.get("paid_at") or t.get("updated_at") or t.get("created_at") or "")[:10]
        paid_month += paid_day >= month_start

    return {
        "at": now.isoformat(timespec="seconds"),
        "day_basis": "UTC",
        "today": by_day[-1][1],
        "live_now": len(live),
        "last_7_days": sum(n for _, n in last7),
        "avg_per_day_7": round(sum(n for _, n in last7) / 7, 1),
        "month_to_date": sum(n for d, n in by_day if d.startswith(month)),
        "free_checks_7d": checks_7d, "free_checks_month": checks_month,
        "signups_7d": signups_7d, "signups_month": signups_month,
        "customers": len(buyers), "paid_this_month": paid_month,
        "by_day": by_day,
    }


def stats_line(stats: dict) -> str:
    return PREFIX + json.dumps(stats, separators=(",", ":"))


async def run_forever(db, *, admin_email: str = ""):
    await asyncio.sleep(15)   # let startup finish first
    while True:
        try:
            logger.info(stats_line(await build_stats(db, admin_email=admin_email)))
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - the board missing one update must never hurt the site
            logger.warning("SPSTATS skipped: %s", e)
        await asyncio.sleep(EVERY_SECONDS)
