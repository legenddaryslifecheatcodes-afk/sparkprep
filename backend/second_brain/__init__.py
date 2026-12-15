"""SparkPrep Second Brain: 20 live AI agents + the Second Brain overseer.

Wired through brain_api.py (which server.py imports):
  - build_router(db, get_current_user, is_admin_user) -> mounted under /api/second-brain
  - ensure_ready(db) / start_scheduler(db) on startup, stop_scheduler() on shutdown
"""
from .api import build_router
from .orchestrator import (
    collect_metrics,
    ensure_ready,
    is_running,
    run_brain_report,
    run_cycle,
    scheduler_running,
    start_scheduler,
    stop_scheduler,
)
from .org import AGENTS, TEAM_SIZE, TEAMS

__all__ = [
    "AGENTS", "TEAM_SIZE", "TEAMS",
    "build_router", "collect_metrics", "ensure_ready", "is_running", "run_brain_report", "run_cycle",
    "scheduler_running", "start_scheduler", "stop_scheduler",
]
