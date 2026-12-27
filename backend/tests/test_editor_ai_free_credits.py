"""Owner, 2026-12-27: the book editor's AI Blurb and AI Cover buttons are open to free accounts. They run on the
same "cover" AI credits as the Cover Studio (free: 50 to start + 10 a month; members 500 a month): a blurb costs 5,
a cover picture 25. Credits come off only when it worked, and running out asks the author to join.
Runs in-process against the in-memory database; the AI is faked, nothing leaves the machine."""
import asyncio
import io
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

os.environ.update(DATA_DIR=os.environ.get("DATA_DIR") or tempfile.mkdtemp(prefix="sp_ed_"), USE_MEMORY_DB="1",
                  JWT_SECRET=os.environ.get("JWT_SECRET") or "ed-test-" + "x" * 32)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ai_credits  # noqa: E402
import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

FREE = "editor-ai-free@example.com"


@pytest.fixture(scope="module")
def client():
    if not asyncio.run(server.db.users.find_one({"email": FREE})):
        asyncio.run(server.db.users.insert_one({
            "email": FREE, "password_hash": server.hash_password("TestPass123!"), "name": "E", "tier": "free",
            "created_at": datetime.now(timezone.utc).isoformat(), "exports_this_month": 0, "books_this_month": 0}))
    with TestClient(server.app) as c:
        yield c


@pytest.fixture(autouse=True)
def fake_ai(monkeypatch):
    async def fake_json(prompt, max_tokens=1200, who="the AI designer"):
        return {"tagline": "Every page hides a lie.", "variations": [{"tone": "hooky", "copy": "A printer. A secret."}]}

    async def fake_paint(prompt, width_in, height_in, aspect):
        buf = io.BytesIO()
        Image.new("RGB", (1536, 1024), (20, 40, 60)).save(buf, "PNG")
        return buf.getvalue()
    monkeypatch.setattr(server, "_ai_json", fake_json)
    monkeypatch.setattr(server, "_paint_cover", fake_paint)


def login(client):
    r = client.post("/api/auth/login", json={"email": FREE, "password": "TestPass123!"})
    return {"Authorization": "Bearer " + r.json()["token"]}


def _uid():
    return str(asyncio.run(server.db.users.find_one({"email": FREE}))["_id"])


def _set_cover_used(welcome_used, month_used):
    uid = _uid()
    server.db.ai_credits._docs[:] = [d for d in server.db.ai_credits._docs if d.get("user_id") != uid]
    asyncio.run(server.db.ai_credits.insert_one({"user_id": uid, "pool": "cover", "period": ai_credits.period(),
                                                 "welcome_used": welcome_used, "month_used": month_used}))


def _left(client, hdr):
    return client.get("/api/ai/credits", headers=hdr).json()["pools"]["cover"]["left"]


def _cover_book(client, hdr):
    r = client.post("/api/projects", headers=hdr, json={
        "name": "The Long Print", "platform": "kdp", "trim_size": "6x9", "paper_type": "white_50lb",
        "binding": "paperback", "page_count": 150, "project_type": "cover"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_free_account_writes_a_blurb_on_credits(client):
    _set_cover_used(0, 0)
    hdr = login(client)
    assert _left(client, hdr) == 60
    r = client.post("/api/ai/blurb", json={"title": "The Long Print"}, headers=hdr)
    assert r.status_code == 200, r.text
    assert r.json()["credits_left"] == 55 and r.json()["tagline"]
    assert _left(client, hdr) == 55


def test_free_account_makes_an_ai_cover_on_credits(client):
    _set_cover_used(0, 0)
    hdr = login(client)
    pid = _cover_book(client, hdr)
    r = client.post(f"/api/projects/{pid}/ai-cover", json={"prompt": "a lighthouse in a storm"}, headers=hdr)
    assert r.status_code == 200, r.text
    assert r.json()["credits_left"] == 35
    assert _left(client, hdr) == 35


def test_running_out_asks_to_join_and_takes_nothing(client):
    hdr = login(client)
    _set_cover_used(50, 7)                               # 3 left: a blurb needs 5, a cover 25
    r = client.post("/api/ai/blurb", json={"title": "The Long Print"}, headers=hdr)
    assert r.status_code == 402
    d = r.json()["detail"]
    assert d["code"] == "out_of_credits" and "$9.99/month membership" in d["msg"]
    pid = _cover_book(client, hdr)
    r = client.post(f"/api/projects/{pid}/ai-cover", json={"prompt": "a lighthouse"}, headers=hdr)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "out_of_credits"
    assert _left(client, hdr) == 3


def test_a_failed_ai_call_costs_nothing(client, monkeypatch):
    async def busy(*a, **k):
        raise server._ai_unavailable()
    monkeypatch.setattr(server, "_ai_json", busy)
    _set_cover_used(0, 0)
    hdr = login(client)
    r = client.post("/api/ai/blurb", json={"title": "The Long Print"}, headers=hdr)
    assert r.status_code == 503 and "No credits were used" in r.json()["detail"]
    assert _left(client, hdr) == 60


def test_credit_costs_list_the_blurb(client):
    assert client.get("/api/ai/credits").json()["costs"]["blurb"] == 5
