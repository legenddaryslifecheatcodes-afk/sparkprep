"""SparkPrep Second Brain: live site data with 20 EMPTY LSF positions.

No rule-based agents exist and no agent runs. All LSF positions are empty until
a real, tested agent system is built.

Wired through brain_api.py (which server.py imports):
  - build_router(db, get_current_user, is_admin_user) -> mounted under /api/second-brain
  - ensure_ready(db) / start_scheduler(db) on startup, stop_scheduler() on shutdown
"""
from . import dashboard_ui as _dashboard_ui
_dashboard_ui.apply()
from . import social_archive as _social_archive
_social_archive.apply_dashboard()
from . import brain_lite as _brain_lite
_brain_lite.apply_dashboard()
_brain_lite.apply_core_context()
from .api import build_router as _build_router
from .brain_lite_api import build_brain_lite_router
from .seo_api import build_seo_router
from .social_api import build_social_router
from .orchestrator import (
    collect_metrics,
    ensure_ready as _ensure_ready,
    is_running,
    run_brain_report,
    run_cycle,
    scheduler_running,
    start_scheduler,
    stop_scheduler,
)
from .org import EMPTY_POSITION_COUNT, FILLED_POSITION_COUNT, POSITIONS, TEAM_SIZE, TEAMS

_social_archive.install()


async def ensure_ready(db) -> int:
    """Run the base Second Brain startup work, then archive legacy social drafts once."""
    result = await _ensure_ready(db)
    await _social_archive.archive_once(db)
    return result


def build_router(db, get_current_user, is_admin_user):
    """Base Second Brain routes plus owner-only SEO and social routes."""
    router = _build_router(db, get_current_user, is_admin_user)
    router.include_router(build_brain_lite_router(db, get_current_user, is_admin_user))
    router.include_router(build_seo_router(db, get_current_user, is_admin_user))
    router.include_router(build_social_router(db, get_current_user, is_admin_user))
    return router

__all__ = [
    "EMPTY_POSITION_COUNT", "FILLED_POSITION_COUNT", "POSITIONS", "TEAM_SIZE", "TEAMS",
    "build_router", "collect_metrics", "ensure_ready", "is_running", "run_brain_report", "run_cycle",
    "scheduler_running", "start_scheduler", "stop_scheduler",
]
