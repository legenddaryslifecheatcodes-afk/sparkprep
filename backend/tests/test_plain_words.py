"""The owner's pages in plain English, and the helper's limited door (owner, 2026-12-26)."""
import asyncio
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

os.environ.update(DATA_DIR=os.environ.get("DATA_DIR") or tempfile.mkdtemp(prefix="sp_pw_"), USE_MEMORY_DB="1",
                  JWT_SECRET=os.environ.get("JWT_SECRET") or "pw-test-" + "x" * 32)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import helper_access  # noqa: E402
import plain_words as pw  # noqa: E402
import server  # noqa: E402
import traffic  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

BOSS, OTHER = "boss-pw@example.com", "author-pw@example.com"
SHOP_TALK = re.compile(r"\b(DPI|CMYK|RGB|PDF/X|API|HTTP|TAC|ICC|JSON|gutter|bleed|mediabox|slot|status code|backend|server error)\b", re.I)


def words(said):
    return " ".join(v for v in said.values() if isinstance(v, str))


def test_every_kind_of_trouble_has_plain_words():
    for where in [*pw.DOING, "/api/something/new"]:
        for status in (400, 401, 402, 403, 404, 409, 410, 413, 422, 429, 500, 502, 503, 504, 507, 418):
            said = pw.explain_trouble(where, status, "Something", {"api"})
            assert said["title"] and said["what"].endswith(".") and said["todo"]
            assert said["badge"] in pw.BADGE.values() and said["whose"] in pw.BADGE
            assert not SHOP_TALK.search(words(said)), words(said)


def test_trouble_is_sorted_by_whose_problem_it_is():
    say = pw.explain_trouble
    assert say("AI cover designer", 503, "The AI isn't on")["whose"] == pw.SITE
    assert say("AI cover art", 503, "The AI has done all it can for today. It starts again at 4 PM")["whose"] == pw.LOOK
    assert say("AI cover art", 503, "The AI has done all it can for now. It will be back within a day")["whose"] == pw.LOOK
    assert say("Payment", 500, "Stripe error")["whose"] == pw.SITE and "sale" in say("Payment", 500)["what"]
    assert say("Log in", 401, "Invalid email or password")["title"] == "Wrong email or password"
    assert say("AI cover designer", 402, "Out of credits")["whose"] == pw.NORMAL
    assert say("Page crashed", 0, "TypeError: x is undefined", {"crash"})["whose"] == pw.SITE
    assert say("Page error", 0, "ResizeObserver loop limit exceeded", {"page_error"})["whose"] == pw.NORMAL
    assert say("Page crashed", 0, "Loading chunk 12 failed", {"crash"})["whose"] == pw.NORMAL
    assert say("Couldn't reach the server", 0, "", {"offline"})["whose"] == pw.LOOK


def test_background_failures_have_plain_words():
    said = pw.explain_failure("export_job", "TimeoutError", "timed out after 600 s")
    assert said["title"] == "Making a finished book file failed" and "too long" in said["what"]
    assert pw.explain_failure("something_new", "ValueError", "x")["title"] == "A job behind the scenes failed"


def test_every_print_issue_has_plain_words():
    for fid in [*pw._ISSUES, *pw._ALIASES]:
        said = pw.explain_issue({"id": fid, "title": "x"})
        assert all(said[k] for k in ("what", "matters", "stuck", "todo")) and said["who"] in (pw.YOU, pw.US)
        assert not SHOP_TALK.search(words(said)), words(said)
    # the checks a finished book goes through all have plain words
    for _label, ids in server._CERT_CHECKS:
        assert all(i in pw._ISSUES or i in pw._ALIASES for i in ids), ids
    assert all(i in pw._ISSUES for i in server._COVER_TEXT_CHECKS)


def test_a_case_reads_like_a_sentence():
    case = {"source": "export", "platform": "ingramspark", "trim_size": "5.5x8.5", "binding": "hardcover_case", "page_count": 220,
            "slots": ["case_wrap"], "open": [{"title": "Cover: Resolution (210 DPI)", "id": "dpi", "why": "DPI between 200-299"},
                                             {"title": "Interior: pages 1201-1300 weren't checked"}]}
    said = pw.explain_case(case)
    assert said["headline"] == "SparkPrep got stuck on 2 things in a 5.5 by 8.5 hardcover with 220 pages for IngramSpark."
    assert "download the finished book" in said["when"]
    assert said["problems"][0]["what"].startswith("The picture is too small") and said["problems"][0]["who"] == pw.YOU
    assert said["whose"] == "sparkprep"                       # the page limit is ours to fix
    old = pw.explain_case({"open": [{"title": "All files: Total ink too high"}]})      # an old case without an id
    assert "more ink than the printer allows" in old["problems"][0]["what"]
    strange = pw.explain_case({"open": [{"title": "Brand new thing"}]})
    assert strange["problems"][0]["what"] == "Brand new thing" and "Tell Claude" in strange["problems"][0]["todo"]


@pytest.fixture
def site(monkeypatch):
    for who in (BOSS, OTHER):
        if not asyncio.run(server.db.users.find_one({"email": who})):
            asyncio.run(server.db.users.insert_one({
                "email": who, "password_hash": server.hash_password("TestPass123!"), "name": "B", "tier": "free",
                "created_at": datetime.now(timezone.utc).isoformat(), "exports_this_month": 0, "books_this_month": 0}))
    monkeypatch.setattr(server, "ADMIN_EMAIL", BOSS)
    helper_access._tries.clear()
    keep = list(server.db.unsolved_cases._docs)
    trouble = list(server.db.site_trouble._docs)
    server.db.unsolved_cases._docs[:] = []
    asyncio.run(server.db.unsolved_cases.insert_one({
        "case_id": "case1", "key": "p|x", "project_id": "p", "user_id": "secret-user", "source": "export", "platform": "kdp",
        "trim_size": "6x9", "binding": "paperback", "page_count": 200, "slots": ["full_wrap"], "file_facts": {},
        "open": [{"title": "Cover: Total ink", "id": "total_ink_coverage", "why": "310%"}],
        "created_at": "2026-10-05T10:00:00+00:00", "last_seen": "2026-10-05T10:00:00+00:00", "times_seen": 2, "solved": False}))
    with TestClient(server.app) as c:
        yield c
    server.db.unsolved_cases._docs[:] = keep
    server.db.site_trouble._docs[:] = trouble


def login(c, who):
    r = c.post("/api/auth/login", json={"email": who, "password": "TestPass123!"})
    c.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_the_owner_reads_cases_in_plain_english(site):
    case = site.get("/api/admin/unsolved-cases", headers=login(site, BOSS)).json()["cases"][0]
    assert case["plain"]["headline"] == "SparkPrep got stuck on 1 thing in a 6 by 9 paperback with 200 pages for Amazon KDP."
    assert case["open"][0]["why"] == "310%"                                       # the technical record is still there


def test_the_helper_key_opens_only_the_problem_list(site):
    boss, other = login(site, BOSS), login(site, OTHER)
    assert site.post("/api/admin/helper-key", headers=other).status_code == 403
    assert site.get("/api/helper/problems").status_code == 401
    key = site.post("/api/admin/helper-key", headers=boss).json()["key"]
    now = datetime.now(timezone.utc)
    asyncio.run(server.db.site_trouble.insert_one({
        "day": traffic._today(now), "at": now.isoformat(), "visitor": "v", "kind": "api", "status": 400, "page": "",
        "where": "Free check: upload", "message": "Bad file", "path": "/api/audit/:id/upload", "visitor_kind": "real_user",
        "upload": {"filename": "Jo Smith - My Life.docx", "ext": ".docx", "content_type": "x", "size_bytes": 9}}))
    assert key not in str(server.db.settings._docs)                                # only its fingerprint is kept
    h = {"X-Helper-Key": key}
    seen = site.get("/api/helper/problems?days=30", headers=h)
    assert seen.status_code == 200 and seen.json()["cases"][0]["case_id"] == "case1"
    assert "secret-user" not in seen.text and "Jo Smith" not in seen.text          # nobody's name or account...
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", seen.text)                       # ...or email
    assert any(u["ext"] == ".docx" for g in seen.json()["trouble"] for u in g["uploads"])
    assert site.get("/api/admin/helper-key", headers=boss).json()["last_used"]
    for path in ("/api/admin/signups", "/api/admin/books", "/api/admin/insights", "/api/projects"):
        assert site.get(path, headers=h).status_code in (401, 403), path           # nothing else opens with it
    assert site.post("/api/helper/cases/case1/solved", json={"note": "short"}, headers=h).status_code == 422
    assert site.post("/api/helper/cases/case1/solved", json={"note": "Ink is now lowered twice."}, headers=h).json()["ok"]
    assert site.get("/api/helper/problems", headers=h).json()["cases"] == []
    assert site.post("/api/helper/cases/nope/solved", json={"note": "Ink is now lowered twice."}, headers=h).status_code == 404


def test_a_new_key_replaces_the_old_one_and_the_owner_can_turn_it_off(site):
    boss = login(site, BOSS)
    first = site.post("/api/admin/helper-key", headers=boss).json()["key"]
    second = site.post("/api/admin/helper-key", headers=boss).json()["key"]
    assert site.get("/api/helper/problems", headers={"X-Helper-Key": first}).status_code == 401
    assert site.get("/api/helper/problems", headers={"X-Helper-Key": second}).status_code == 200
    assert site.delete("/api/admin/helper-key", headers=boss).json() == {"on": False}
    assert site.get("/api/helper/problems", headers={"X-Helper-Key": second}).status_code == 401
    assert site.get("/api/helper/problems", headers={"X-Helper-Key": ""}).status_code == 401


def test_guessing_the_key_is_slowed_down(site):
    codes = [site.get("/api/helper/problems", headers={"X-Helper-Key": f"guess{i}"}).status_code
             for i in range(helper_access.MAX_TRIES_PER_MINUTE * 2 + 5)]
    assert 429 in codes
