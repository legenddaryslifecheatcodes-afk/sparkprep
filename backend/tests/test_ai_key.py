"""The owner's AI key box: only the owner, only a working key, never shown again. The AI is a stand-in (free)."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ai_key  # noqa: E402
import server  # noqa: E402

KEY = "sk-ant-" + "x" * 90
Real = ai_key.httpx.AsyncClient


@pytest.fixture
def box(monkeypatch, tmp_path):
    from fastapi import FastAPI
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    state = {"answer": (200, "{}"), "used": [], "sent": []}

    def reply(req):
        state["sent"].append(req.headers["x-api-key"])
        return ai_key.httpx.Response(state["answer"][0], text=state["answer"][1])

    monkeypatch.setattr(ai_key.httpx, "AsyncClient",
                        lambda **k: Real(transport=ai_key.httpx.MockTransport(reply)))
    app = FastAPI()
    app.include_router(ai_key.build_router(require_admin=lambda: {}, data_dir=tmp_path, on_change=state["used"].append))
    return TestClient(app), state, tmp_path / ai_key.FILE


def test_a_working_key_is_saved_and_used_at_once(box, monkeypatch):
    c, state, path = box
    assert c.get("/admin/ai-key").json() == {"configured": False}
    r = c.post("/admin/ai-key", json={"key": f"  {KEY[:40]}\n{KEY[40:]} "})
    assert r.json() == {"configured": True, "needs_money": False} and KEY not in r.text
    assert state["sent"] == [KEY] and state["used"] == [KEY]
    assert path.read_text() == KEY and path.stat().st_mode & 0o777 == 0o600
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert ai_key.load(path.parent) == KEY       # still there after a restart
    assert c.post("/admin/ai-key", json={"key": KEY + "2"}).status_code == 200 and path.read_text() == KEY + "2"


def test_a_bad_key_changes_nothing(box):
    c, state, path = box
    assert c.post("/admin/ai-key", json={"key": "sk-ant-...AbCd"}).status_code == 400 and not state["sent"]
    for answer, code in (((401, "invalid x-api-key"), 400), ((500, "oops"), 502)):
        state["answer"] = answer
        assert c.post("/admin/ai-key", json={"key": KEY}).status_code == code
    assert not path.exists() and not state["used"]


def test_out_of_money_is_saved_but_said(box):
    c, state, path = box
    state["answer"] = (400, '{"error":{"message":"Your credit balance is too low"}}')
    assert c.post("/admin/ai-key", json={"key": KEY}).json()["needs_money"] is True and path.exists()


def test_strangers_cannot_touch_it():
    c = TestClient(server.app)
    assert c.get("/api/admin/ai-key").status_code in (401, 403)
    assert c.post("/api/admin/ai-key", json={"key": KEY}).status_code in (401, 403)
    email = "ai-key-stranger@example.com"
    c.post("/api/auth/register", json={"email": email, "password": "RightPass123!"})
    tok = c.post("/api/auth/login", json={"email": email, "password": "RightPass123!"}).json()["token"]
    c.cookies.clear()
    assert c.post("/api/admin/ai-key", json={"key": KEY}, headers={"Authorization": f"Bearer {tok}"}).status_code == 403


def test_the_other_ai_tools_get_the_new_key(monkeypatch):
    monkeypatch.setattr(server, "ANTHROPIC_API_KEY", "")
    server._use_ai_key(KEY)
    assert server.ANTHROPIC_API_KEY == KEY
