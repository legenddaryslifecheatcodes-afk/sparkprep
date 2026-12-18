"""SparkPrep Second Brain: 20 live AI agents + the Second Brain overseer.

Wired through brain_api.py (which server.py imports):
  - build_router(db, get_current_user, is_admin_user) -> mounted under /api/second-brain
  - ensure_ready(db) / start_scheduler(db) on startup, stop_scheduler() on shutdown
"""
from . import dashboard_ui as _dashboard_ui
_dashboard_ui.apply()
from .api import build_router as _build_router
from .seo_api import build_seo_router
from .social_api import build_social_router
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


def build_router(db, get_current_user, is_admin_user):
    """Base Second Brain routes plus owner-only SEO connection routes."""
    router = _build_router(db, get_current_user, is_admin_user)
    router.include_router(build_seo_router(db, get_current_user, is_admin_user))
    router.include_router(build_social_router(db, get_current_user, is_admin_user))
    return router

__all__ = [
    "AGENTS", "TEAM_SIZE", "TEAMS",
    "build_router", "collect_metrics", "ensure_ready", "is_running", "run_brain_report", "run_cycle",
    "scheduler_running", "start_scheduler", "stop_scheduler",
]
