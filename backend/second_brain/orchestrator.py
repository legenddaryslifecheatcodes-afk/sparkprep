"""Second Brain runner for Legenddary SparkPrep.

All 20 LSF positions and the Second Brain overseer are EMPTY. No agent runs.
No rule engine writes findings, recommendations, strategies, reports, outreach,
public content or social posts. The scheduler is disabled until real positions
are built and approved.

What still works:
  - collect_metrics(): real, traceable site numbers from the database.
  - ensure_ready(): removes legacy rule-agent output and seeds empty positions.
"""
from __future__ import annotations

import logging
import os

from . import store
from .core import collect_metrics
from .org import EMPTY_POSITION_COUNT, FILLED_POSITION_COUNT, TEAM_SIZE

logger = logging.getLogger("sparkprep.second_brain")

_running = False
_scheduler = None
EMPTY_REASON = (
    f"All {EMPTY_POSITION_COUNT} LSF positions are empty. No agent ran and no report was written. "
    "LSF is paused until real agents are built and approved."
)


def is_running() -> bool:
    return _running


async def run_cycle(db, trigger: str = "manual") -> dict:
    """Do not run a fake cycle. Empty positions produce no work."""
    await store.ensure_agents(db)
    return {"ok": False, "reason": EMPTY_REASON, "positions_filled": FILLED_POSITION_COUNT}


async def run_brain_report(db, label: str = "daily") -> dict:
    """The Second Brain is not built. Do not write a fake report."""
    await store.ensure_agents(db)
    return {"ok": False, "reason": "The Second Brain overseer is empty and not built. No report was written."}


def start_scheduler(db) -> None:
    """No scheduler while every LSF position is empty."""
    if os.environ.get("SB_ENABLED", "1") == "0":
        return
    logger.info("Second Brain scheduler disabled: all %s LSF positions are empty", EMPTY_POSITION_COUNT)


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
    """Remove legacy rule-agent output and seed empty position rows."""
    return await store.ensure_agents(db)


__all__ = [
    "EMPTY_REASON", "TEAM_SIZE", "ensure_ready", "is_running", "run_brain_report",
    "run_cycle", "scheduler_running", "start_scheduler", "stop_scheduler", "collect_metrics",
]
