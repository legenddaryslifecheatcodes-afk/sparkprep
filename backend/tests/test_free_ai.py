"""The free AI behind the cover designer, the writing help and the chat. The helper is a stand-in that behaves like the
real one: it trades the ticket for the job and answers. Nothing leaves the machine."""
import asyncio
import base64
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

os.environ.update(DATA_DIR=os.environ.get("DATA_DIR") or tempfile.mkdtemp(prefix="sp_fa_"), USE_MEMORY_DB="1",
                  JWT_SECRET=os.environ.get("JWT_SECRET") or "fa-test-" + "x" * 32)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ai_credits  # noqa: E402
import free_ai  # noqa: E402
import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

WHO = "freeai@example.com"
PLAN = {"layout": "classic", "style": "noir", "subtitle": "", "tagline": "Trust no page.", "blurb": "A blurb.",
        "art_prompt": "A rainy street"}
BODY = {"title": "The Long Print", "layouts": ["classic", "glow"], "styles": ["noir", "gold"]}
RealClient = free_ai.httpx.AsyncClient


def jpeg(w, h):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (20, 40, 60)).save(buf, "JPEG")
    return base64.b64encode(buf.getvalue()).decode()


def said(text, neurons=90, calls=None):
    return {"choices": [{"message": {"content": text, "tool_calls": calls or []}}], "usage": {"neurons": neurons}}


@pytest.fixture
def client(monkeypatch):
    if not asyncio.run(server.db.users.find_one({"email": WHO})):
        asyncio.run(server.db.users.insert_one({
            "email": WHO, "password_hash": server.hash_password("TestPass123!"), "name": "F", "tier": "free",
            "created_at": datetime.now(timezone.utc).isoformat(), "exports_this_month": 0, "books_this_month": 0}))
    server.db.free_ai_days._docs[:] = []
    server.db.ai_credits._docs[:] = []
    monkeypatch.setenv("SPARKPREP_PRICING_MODEL", "tiers")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(server, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(server, "OPENAI_API_KEY", "")
    monkeypatch.setattr(free_ai, "HELPER_URL", "https://helper.example/")
    with TestClient(server.app) as c:
        yield c


@pytest.fixture
def helper(client, monkeypatch):
    """answers: what the AI gives back, in order (a dict, or (status, dict) for a failure)."""
    jobs, answers = [], []

    def act(req):
        jobs.append(free_ai._jobs.pop(json.loads(req.content)["ticket"])[0])
        a = answers.pop(0) if len(answers) > 1 else answers[0]
        status, body = a if isinstance(a, tuple) else (200, a)
        return free_ai.httpx.Response(status, json=body)

    monkeypatch.setattr(free_ai.httpx, "AsyncClient",
                        lambda **k: RealClient(transport=free_ai.httpx.MockTransport(act)))
    return jobs, answers


def login(client):
    r = client.post("/api/auth/login", json={"email": WHO, "password": "TestPass123!"})
    return {"Authorization": "Bearer " + r.json()["token"]}


def left(client, h):
    return client.get("/api/ai/credits", headers=h).json()["pools"]["cover"]["left"]


def test_designs_and_paints_a_whole_cover_without_any_key(client, helper):
    jobs, answers = helper
    h = login(client)
    answers[:] = [said("```json\n" + json.dumps(PLAN) + "\n```"), {"image": jpeg(2048, 1488)}]
    r = client.post("/api/ai/cover-plan", json=BODY, headers=h)
    assert r.status_code == 200, r.text
    assert (r.json()["style"], r.json()["credits_left"]) == ("noir", 55)
    r = client.post("/api/ai/cover-art", json={"prompt": "A rainy street", "width_in": 12.7, "height_in": 9.25}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["mime"], d["width_px"], d["height_px"], d["credits_left"]) == ("image/jpeg", 2048, 1488, 30)
    assert jobs[1]["kind"] == "image" and jobs[1]["width"] == 2048 and jobs[1]["width"] % 16 == jobs[1]["height"] % 16 == 0
    assert "A rainy street." in jobs[1]["prompt"] and "cover" not in jobs[1]["prompt"]
    assert 380 < asyncio.run(free_ai.used_today(server.db)) < 420


def test_a_messy_answer_is_asked_for_once_more(client, helper):
    jobs, answers = helper
    answers[:] = [said("Sure! Here is a cover idea."), said("Here you go: " + json.dumps(PLAN) + " Enjoy!")]
    r = client.post("/api/ai/cover-plan", json=BODY, headers=login(client))
    assert r.status_code == 200 and r.json()["tagline"] == "Trust no page." and len(jobs) == 2


@pytest.mark.parametrize("answer,status,words", [
    ((429, {"error": "daily_limit"}), 503, "within a day"),
    ((503, {"error": "busy"}), 503, "try again"),
    ((422, {"error": "refused"}), 422, "different words"),
    ({"image": "bm90IGEgcGljdHVyZQ=="}, 503, "try again"),
])
def test_a_failed_painting_is_free_and_explained_in_plain_words(client, helper, answer, status, words):
    helper[1][:] = [answer]
    h = login(client)
    r = client.post("/api/ai/cover-art", json={"prompt": "x"}, headers=h)
    assert r.status_code == status and words in r.json()["detail"] and "No credits were used" in r.json()["detail"]
    assert not any(w in r.text.lower() for w in ("api", ".env", "key", "backend", "openai", "anthropic", "cloudflare"))
    assert left(client, h) == 60


def test_stops_before_the_free_amount_runs_out(client, helper):
    jobs, answers = helper
    answers[:] = [{"image": jpeg(64, 64)}]
    asyncio.run(server.db.free_ai_days.insert_one({"day": free_ai._today(), "neurons": free_ai.DAILY_NEURONS - 100}))
    r = client.post("/api/ai/cover-art", json={"prompt": "x"}, headers=login(client))
    assert r.status_code == 503 and "within a day" in r.json()["detail"] and not jobs


def test_a_ticket_works_once_and_only_a_real_one_works(client, helper):
    assert client.post("/api/ai/job/" + "a" * 43).status_code == 404
    free_ai._jobs["t" * 43] = ({"kind": "text"}, 0)                       # too old
    assert client.post("/api/ai/job/" + "t" * 43).status_code == 404
    free_ai._jobs["u" * 43] = ({"kind": "text"}, free_ai.time.time() + 9)
    assert [client.post("/api/ai/job/" + "u" * 43).status_code for _ in range(2)] == [200, 404]


def test_chat_uses_the_free_ai_and_the_real_spine_calculator(client, helper):
    jobs, answers = helper
    call = {"id": "c1", "type": "function", "function": {"name": "calculateSpine", "arguments": json.dumps(
        {"page_count": 200, "paper_type": "white_50lb", "trim_size": "6x9", "binding": "paperback", "platform": "kdp"})}}
    answers[:] = [said("", calls=[call]), said("About 0.45 inches.")]
    r = client.post("/api/assistant", json={"messages": [{"role": "user", "text": "spine for 200 pages?"}]})
    assert r.json() == {"reply": "About 0.45 inches."}
    told = jobs[0]["messages"][0]["content"]
    for want in ("LIVE PRICES", "Interior Studio (/interior-studio) is the INTERIOR editor", "don't explain or repeat any of it",
                 "support@legenddary.com"):
        assert want in told
    assert "0.45" in jobs[1]["messages"][-1]["content"]


def test_chat_leaves_room_for_the_cover_designer(client, helper):
    import assistant
    asyncio.run(server.db.free_ai_days.insert_one({"day": free_ai._today(), "neurons": assistant.FREE_SHARE}))
    r = client.post("/api/assistant", json={"messages": [{"role": "user", "text": "hi"}]})
    assert r.status_code == 503 and "within a day" in r.json()["detail"] and not helper[0]


def test_the_picture_matches_the_cover_shape():
    for w, h in ((12.7, 9.25), (6.25, 9.25), (20, 5), (0, 0)):
        pw, ph = free_ai.picture_size(w, h)
        assert max(pw, ph) <= 2048 and pw % 16 == ph % 16 == 0 and min(pw, ph) >= 256


def test_the_chat_never_gives_out_the_private_email():
    import assistant
    everything = assistant.FACTS + assistant.RULES + assistant.SORRY
    assert "gmail" not in everything.lower() and "support@legenddary.com" in everything
