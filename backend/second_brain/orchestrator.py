"""The Second Brain loop for Legenddary SparkPrep.

One cycle:
  1. Sync real site leads (free-tool emails, free book check claims) into the lead store.
  2. Marketing gathers and hands findings + recommendations to Promotions.
  3. Promotions forms its OWN promotion strategy and hands it to Sales.
  4. Leads sub-division classifies and tags new leads; hot leads go into the Lead Vault;
     the Leads Assistant Manager hands a ranked queue (hottest first) to Sales.
  5. Sales uses everything, works the hottest leads first, and forms its OWN sales strategy.
  6. Acquisitions audits all teams (good, bad, in between), writes the daily / weekly / monthly
     report, and sends feedback back to Marketing. The next cycle starts from that feedback.
  7. The Second Brain writes an oversight report. A scheduled job also writes 2 daily reports.

Every agent call uses the built-in rules engine by default. Claude is optional and only
used when SB_USE_CLAUDE=1 and ANTHROPIC_API_KEY are set; otherwise the rules engine
produces data-derived output, so the loop never fakes numbers.

The rest of the old single file now lives in core.py (context, rules, persistence),
rules.py (rules-engine fallback) and stages.py (the loop stages). This file keeps the public
entry points: run_cycle, run_brain_report, the scheduler and collect_metrics.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

from . import social, store
from .core import (
    BRAIN_SCHEMA, _build_context, _ingest_site_snapshot, _sync_site_leads, _team_outputs, _think,
    collect_metrics,
)
from .org import TEAMS, get_agent
from .reporting import attach_report_data, build_report_data
from .stages import (
    _stage_acquisitions, _stage_brain, _stage_leads, _stage_marketing, _stage_promotions, _stage_sales,
)
from .store import new_id, now_iso, today_str

logger = logging.getLogger("sparkprep.second_brain")

_running = False
_scheduler = None


def is_running() -> bool:
    return _running


async def _cycle_stats(db, cycle_id: str) -> dict:
    tasks = [t for t in await store.all_docs(db, "sb_tasks") if t.get("cycle_id") == cycle_id]
    reports = [r for r in await store.all_docs(db, "sb_reports") if r.get("cycle_id") == cycle_id]
    outreach = await store.all_docs(db, "sb_outreach")
    metrics = await collect_metrics(db)
    return {
        "tasks": len(tasks),
        "tasks_done": sum(1 for t in tasks if t.get("status") == "done"),
        "tasks_failed": sum(1 for t in tasks if t.get("status") != "done"),
        "llm_calls": sum(1 for t in tasks if t.get("engine") not in (None, "", "rules")),
        "findings": len([f for f in await store.all_docs(db, "sb_findings") if f.get("cycle_id") == cycle_id]),
        "recommendations": len([r for r in await store.all_docs(db, "sb_recommendations") if r.get("cycle_id") == cycle_id]),
        "strategies": len([s for s in await store.all_docs(db, "sb_strategies") if s.get("cycle_id") == cycle_id]),
        "public_content": len([c for c in await store.all_docs(db, "sb_public_content") if c.get("cycle_id") == cycle_id]),
        "handoffs": len([h for h in await store.all_docs(db, "sb_handoffs") if h.get("cycle_id") == cycle_id]),
        "outreach_drafted": len([o for o in outreach if o.get("cycle_id") == cycle_id]),
        "outreach_sent": metrics["outreach"]["sent"],
        "sales_won": metrics["leads"]["by_status"].get("won", 0),
        "sales_revenue": metrics["revenue"]["total_dollars"],
        "reports": [r.get("kind") for r in reports],
    }


def _next_cycle_number(db_cycles: list[dict]) -> int:
    return max((int(c.get("number") or 0) for c in db_cycles), default=0) + 1


# ----------------------------------------------------------------------------- public entry points

async def run_cycle(db, trigger: str = "manual") -> dict:
    """Run one full loop. Never raises; returns a result dict."""
    global _running
    if _running:
        return {"ok": False, "reason": "A loop cycle is already running."}
    _running = True
    cycle = None
    try:
        await store.ensure_agents(db)
        cycle = await store.insert(db, "sb_cycles", {
            "number": _next_cycle_number(await store.all_docs(db, "sb_cycles")),
            "trigger": trigger, "status": "running", "started_at": now_iso(), "finished_at": None, "stats": {},
        })
        cid = cycle["id"]
        synced = await _sync_site_leads(db)
        await _ingest_site_snapshot(db, cid)
        ctx = await _build_context(db, cycle)
        await _stage_marketing(db, cycle, ctx)
        await _stage_promotions(db, cycle, ctx)
        social_info = await social.auto_publish_cycle(db, cid)
        leads_info = await _stage_leads(db, cycle, ctx)
        sales_info = await _stage_sales(db, cycle, ctx)
        acq_info = await _stage_acquisitions(db, cycle, ctx)
        await _stage_brain(db, cycle, ctx)
        stats = await _cycle_stats(db, cid)
        stats.update({"leads_synced": synced, "leads_classified": leads_info.get("classified", 0),
                      "moved_to_sales": len(sales_info.get("moved_to_sales", [])), "report_id": acq_info.get("report", {}).get("id"),
                      "social_created": social_info.get("created", 0),
                      "social_published": social_info.get("published", 0),
                      "social_failed": social_info.get("failed", 0),
                      "social_needs_approval": social_info.get("needs_approval", 0)})
        await db.sb_cycles.update_one({"id": cid}, {"$set": {"status": "done", "finished_at": now_iso(), "stats": stats}})
        return {"ok": True, "cycle_id": cid, "number": cycle["number"], "stats": stats}
    except Exception as exc:
        logger.exception("second_brain cycle failed")
        if cycle is not None:
            try:
                await db.sb_cycles.update_one({"id": cycle["id"]}, {"$set": {"status": "failed", "finished_at": now_iso(), "stats": {"error": str(exc)[:300]}}})
            except Exception:
                pass
        return {"ok": False, "error": str(exc)[:300]}
    finally:
        _running = False


async def run_brain_report(db, label: str = "daily") -> dict:
    """One of the 2 daily Second Brain reports for upper management."""
    try:
        await store.ensure_agents(db)
        ctx = await _build_context(db, {"id": "", "number": 0})
        cycles = await store.all_docs(db, "sb_cycles")
        last_cycle = max(cycles, key=lambda c: c.get("started_at") or "", default=None)
        last_id = (last_cycle or {}).get("id")
        outputs = await _team_outputs(db, last_id) if last_id else {t: {"findings": [], "recommendations": [], "strategies": [], "handoffs": []} for t in TEAMS}
        recent_reports = [r for r in await store.all_docs(db, "sb_reports") if r.get("team") == "acquisitions"][-3:]
        agent = get_agent("brain")
        b_ctx = {**ctx, "teams": outputs, "recent_acquisitions_reports": [{"title": r.get("title"), "summary": (r.get("body") or {}).get("summary")} for r in recent_reports]}
        report_data = await build_report_data(db, last_id or "")
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        def fallback():
            m = ctx["metrics"]
            return {
                "findings": [{"title": "Operations update", "detail": f"{m['leads']['total']} lead(s), vault {m['leads']['vault']}, revenue ${m['revenue']['total_dollars']}, real page views today {m['traffic']['todays_pageviews']}.", "confidence": 0.95}],
                "recommendations": [],
                "report": {
                    "title": f"Second Brain {label.title()} Report - {stamp}",
                    "summary": "2x daily report for upper management. Numbers come straight from the database.",
                    "department_status": {t: (f"last cycle: {len(outputs[t]['findings'])} finding(s)" if last_id else "no cycle yet") for t in TEAMS},
                    "risks": ([f"{m['leads']['vault']} hot lead(s) waiting in the vault."] if m["leads"]["vault"] else ["No hot lead yet."]),
                    "actions": ["Open the latest acquisitions report.", "Check the Lead Vault."],
                },
                "notes": "Rules engine report.",
            }

        res = await _think(db, "", "brain_report", agent, b_ctx,
                           f"Write the {label} Second Brain report for upper management: what the 20-agent team and the rest of the site system did, key numbers, risks and actions.",
                           BRAIN_SCHEMA, fallback)
        rep = res["out"].get("report") if isinstance(res["out"].get("report"), dict) else fallback()["report"]
        rep = attach_report_data(rep, report_data)
        doc = await store.insert(db, "sb_reports", {
            "cycle_id": last_id or "", "kind": "brain_daily", "team": "brain", "agent_id": "brain",
            "title": str(rep.get("title") or f"Second Brain {label.title()} Report - {stamp}")[:200], "body": rep,
            "period_start": today_str(), "period_end": today_str(), "engine": res["engine"], "label": label,
        })
        await db.sb_tasks.update_one({"id": res["task_id"]}, {"$set": {"status": "done", "engine": res["engine"], "summary": "Brain report written", "error": res["error"], "finished_at": now_iso()}})
        return {"ok": True, "report_id": doc["id"]}
    except Exception as exc:
        logger.exception("second_brain brain report failed")
        return {"ok": False, "error": str(exc)[:300]}


# ----------------------------------------------------------------------------- scheduler

async def _scheduled_cycle(db):
    try:
        result = await run_cycle(db, trigger="schedule")
        if not result.get("ok"):
            logger.warning("second_brain scheduled cycle skipped: %s", result)
    except Exception:
        logger.exception("second_brain scheduled cycle crashed")


async def _scheduled_brain_report(db, label: str):
    try:
        result = await run_brain_report(db, label=f"{label} daily")
        if not result.get("ok"):
            logger.warning("second_brain scheduled brain report failed: %s", result)
    except Exception:
        logger.exception("second_brain scheduled brain report crashed")


def start_scheduler(db) -> None:
    global _scheduler
    if _scheduler is not None or os.environ.get("SB_ENABLED", "1") == "0":
        return
    try:
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.cron import CronTrigger
    except Exception as exc:
        logger.warning("second_brain scheduler: apscheduler missing: %s", exc)
        return
    tz = os.environ.get("SB_TIMEZONE", "America/Los_Angeles")
    minutes = max(5, int(os.environ.get("SB_CYCLE_MINUTES", "60") or 60))
    sched = AsyncIOScheduler(timezone="UTC")
    sched.add_job(_scheduled_cycle, "interval", minutes=minutes, args=[db], id="sb_cycle", max_instances=1, coalesce=True)
    times = (os.environ.get("SB_BRAIN_REPORT_TIMES") or "08:00,20:00").split(",")
    for i, raw in enumerate(times):
        t = raw.strip()
        if ":" not in t:
            continue
        try:
            hh, mm = [int(x) for x in t.split(":")[:2]]
        except ValueError:
            continue
        sched.add_job(_scheduled_brain_report, CronTrigger(hour=hh, minute=mm, timezone=tz), args=[db, t],
                      id=f"sb_brain_report_{i}", max_instances=1, coalesce=True)
    sched.start()
    _scheduler = sched
    logger.info("Second Brain scheduler started: loop every %s min, brain reports at %s (%s)", minutes, ",".join(times), tz)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        try:
            _scheduler.shutdown(wait=False)
        except Exception:
            pass
        _scheduler = None


def scheduler_running() -> bool:
    return _scheduler is not None


async def ensure_ready(db) -> int:
    """Seed the 20 agents + overseer. Safe to call on every start."""
    return await store.ensure_agents(db)
