"""Claude is opt-in: the Second Brain must not call Claude unless SB_USE_CLAUDE=1.

These tests run with an old ANTHROPIC_API_KEY in the environment (as on the
production server) and prove the loop uses the built-in rules engine only.
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ.update(
    DATA_DIR=tempfile.mkdtemp(prefix="sp_brain_"),
    USE_MEMORY_DB="1",
    OPEN_HOUSE="off",
    SB_FETCH_SITE="0",
    SB_DISABLE_LLM="1",
    SB_ENABLED="0",
    ADMIN_EMAIL="brain-noclaude@example.com",
    JWT_SECRET="second-brain-test-" + "x" * 32,
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
from second_brain import llm as sb_llm  # noqa: E402
from second_brain import store  # noqa: E402
from second_brain.orchestrator import run_cycle  # noqa: E402


def _db_docs(db, name, **eq):
    return asyncio.run(store.all_docs(db, name, **eq))


def test_claude_is_off_by_default_even_when_an_old_key_exists(monkeypatch):
    monkeypatch.delenv("SB_DISABLE_LLM", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-old-unused-key")
    monkeypatch.delenv("SB_USE_CLAUDE", raising=False)
    assert sb_llm.llm_configured() is False
    monkeypatch.setenv("SB_USE_CLAUDE", "1")
    assert sb_llm.llm_configured() is True
    monkeypatch.setenv("SB_DISABLE_LLM", "1")
    assert sb_llm.llm_configured() is False
    monkeypatch.delenv("SB_DISABLE_LLM", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert sb_llm.llm_configured() is False


def test_loop_makes_no_claude_calls_when_an_old_key_exists(monkeypatch):
    monkeypatch.delenv("SB_DISABLE_LLM", raising=False)
    monkeypatch.delenv("SB_USE_CLAUDE", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-old-unused-key")
    db = server.MemoryDatabase()

    async def must_not_be_called(system, user, max_tokens=1800):
        raise AssertionError("Claude must not be called when SB_USE_CLAUDE is not 1")

    monkeypatch.setattr(sb_llm, "complete_json", must_not_be_called)
    r = asyncio.run(run_cycle(db, trigger="test-no-claude"))
    assert r["ok"], r
    assert r["stats"]["tasks"] == 21 and r["stats"]["tasks_done"] == 21 and r["stats"]["llm_calls"] == 0
    tasks = _db_docs(db, "sb_tasks")
    assert all(t["engine"] == "rules" for t in tasks)
