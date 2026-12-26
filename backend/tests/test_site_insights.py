"""Site Insights (owner's ask, 2026-11-27): the server notes the steps a visitor reaches and the trouble they hit,
without changing any answer, and only the owner can read the dashboard numbers."""
import asyncio
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="sp_insights_"), USE_MEMORY_DB="1", JWT_SECRET="insights-test-" + "x" * 32)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
import site_insights  # noqa: E402
from bson import ObjectId  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

ADMIN = "insights-owner@example.com"
CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0 Safari/537.36"


def _settle():
    time.sleep(0.2)   # recording happens in a background task after the answer is sent


def test_rules():
    assert site_insights.step_for("POST", "/api/audit/abc123/upload", 200) == "uploaded"
    assert site_insights.step_for("POST", "/api/audit/abc123/upload", 500) is None
    assert site_insights.step_for("POST", "/api/audit/abc123/template-upload", 200) == "uploaded_file"
    assert site_insights.step_for("POST", "/api/projects/p1/slot-upload/front_cover", 200) == "uploaded_file"
    assert site_insights.step_for("POST", "/api/projects/p1/upload", 200) == "uploaded_file"
    assert site_insights.step_for("POST", "/api/audit/abc/claim-free-email", 200) == "saw_results"
    assert site_insights.step_for("POST", "/api/auth/register", 200) == "signed_up"
    assert site_insights.step_for("POST", "/api/payments/book-pass", 200) == "opened_checkout"
    assert site_insights.step_for("POST", "/api/projects/p1/results-unlock/checkout", 200) == "opened_checkout"
    assert site_insights.step_for("GET", "/api/projects", 200) is None
    assert site_insights.is_trouble("POST", "/api/ai/cover-plan", 402)
    assert not site_insights.is_trouble("GET", "/api/auth/me", 401)        # just "not logged in", normal
    assert site_insights.friendly_api("/api/ai/cover-plan") == "AI cover designer"
    assert "[email]" in site_insights.scrub("failed for jo@example.com")
    assert site_insights._detail_from_body(b'{"detail": "Needs the Author plan."}') == "Needs the Author plan."


def test_summary_funnel_and_drop():
    day = "2026-11-27"
    views = [
        {"day": day, "at": f"{day}T10:00:0{i}+00:00", "visitor": f"v{i}", "event": "pageview", "path": "/",
         "source": "Google", "source_kind": "Search", "device": "Phone"} for i in range(4)
    ] + [{"day": day, "at": f"{day}T10:01:00+00:00", "visitor": "v0", "event": "pageview", "path": "/audit",
          "source": "", "source_kind": "Internal", "device": "Phone"}]
    steps = [{"day": day, "at": f"{day}T10:02:00+00:00", "visitor": "v0", "step": "uploaded", "path": "/api/audit/:id/upload"}]
    trouble = [{"day": day, "at": f"{day}T10:03:00+00:00", "visitor": "v1", "kind": "api", "status": 402,
                "where": "AI cover designer", "message": "Needs a plan.", "path": "/api/ai/cover-plan", "page": ""}]
    out = site_insights.summarize(views, steps, trouble, paid=0, day_list=[day],
                                  now=datetime(2026, 11, 27, 10, 5, tzinfo=timezone.utc))
    f = {r["key"]: r["count"] for r in out["funnel"]}
    assert f["visited"] == 4 and f["opened_check"] == 1 and f["uploaded"] == 1 and f["paid"] == 0
    assert out["biggest_drop"] == "opened_check"            # 4 visited, only 1 opened the free check
    assert out["totals"]["hit_trouble"] == 1 and out["totals"]["took_a_step"] == 1
    assert out["trouble"][0]["where"] == "AI cover designer" and out["trouble"][0]["visitors"] == 1
    assert out["by_source"][0]["name"] == "Google" and out["by_source"][0]["took_step"] == 1
    assert ("Home page", 3) in out["exit_pages"]
    assert any(e["type"] == "trouble" for jr in out["journeys"] for e in jr["events"])
    assert out["headlines"]


def test_summary_keeps_owner_and_second_brain_out_of_real_funnel():
    day = "2026-11-27"
    views = [
        {"day": day, "at": f"{day}T10:00:00+00:00", "visitor": "real", "event": "pageview", "path": "/",
         "source": "Google", "source_kind": "Search", "device": "Phone", "visitor_kind": "real_user"},
        {"day": day, "at": f"{day}T10:00:01+00:00", "visitor": "owner", "event": "pageview", "path": "/audit",
         "source": "", "source_kind": "Internal", "device": "Computer", "visitor_kind": "owner"},
        {"day": day, "at": f"{day}T10:00:02+00:00", "visitor": "sb", "event": "pageview", "path": "/",
         "source": "Direct / typed in", "source_kind": "Direct", "device": "Computer", "visitor_kind": "second_brain"},
    ]
    steps = [
        {"day": day, "at": f"{day}T10:01:00+00:00", "visitor": "real", "step": "uploaded", "path": "/api/audit/:id/upload", "visitor_kind": "real_user"},
        {"day": day, "at": f"{day}T10:01:01+00:00", "visitor": "owner", "step": "uploaded", "path": "/api/audit/:id/upload", "visitor_kind": "owner"},
    ]
    trouble = [
        {"day": day, "at": f"{day}T10:02:00+00:00", "visitor": "owner", "kind": "api", "status": 400,
         "where": "Free check: upload", "message": "Bad file", "path": "/api/audit/:id/upload", "page": "",
         "visitor_kind": "owner", "request_id": "req-owner12345",
         "upload": {"filename": "owner.pdf", "content_type": "application/pdf", "size_bytes": 123}},
        {"day": day, "at": f"{day}T10:02:01+00:00", "visitor": "real", "kind": "api", "status": 400,
         "where": "Free check: upload", "message": "Bad file", "path": "/api/audit/:id/upload", "page": "",
         "visitor_kind": "real_user", "request_id": "req-real123456",
         "upload": {"filename": "bad.txt", "content_type": "text/plain", "size_bytes": 5}},
    ]
    out = site_insights.summarize(views, steps, trouble, day_list=[day],
                                  now=datetime(2026, 11, 27, 10, 5, tzinfo=timezone.utc))
    f = {r["key"]: r["count"] for r in out["funnel"]}
    assert out["totals"]["visitors"] == 1 and f["visited"] == 1 and f["uploaded"] == 1
    assert out["totals"]["hit_trouble"] == 1 and out["totals"]["trouble_events"] == 2
    assert out["by_kind"]["owner"]["visitors"] == 1 and out["by_kind"]["owner"]["trouble_events"] == 1
    assert out["by_kind"]["second_brain"]["visitors"] == 1
    g = out["trouble"][0]
    assert g["kinds"] == ["owner", "real_user"]
    assert "req-owner12345" in g["request_ids"] and "req-real123456" in g["request_ids"]
    assert {u["filename"] for u in g["uploads"]} == {"owner.pdf", "bad.txt"}
    assert {jr["visitor_kind"] for jr in out["journeys"]} == {"real_user", "owner", "second_brain"}


def test_summary_attaches_matching_failure_entries():
    day = "2026-11-27"
    trouble = [{"day": day, "at": f"{day}T10:02:00+00:00", "visitor": "real", "kind": "api", "status": 500,
                "where": "Free check: upload", "message": "Could not analyze", "path": "/api/audit/:id/upload",
                "page": "", "visitor_kind": "real_user", "request_id": "req-failure12345"}]
    failures = [
        {"timestamp": f"{day}T10:02:01+00:00", "stage": "audit_upload", "error_type": "RuntimeError",
         "message": "failed for jo@example.com", "request_id": "req-failure12345",
         "traceback": "secret traceback", "context": {"filename": "private.pdf"}},
        {"timestamp": f"{day}T10:02:02+00:00", "stage": "other_stage", "error_type": "ValueError",
         "message": "different request", "request_id": "req-unrelated1234"},
    ]
    out = site_insights.summarize([], [], trouble, day_list=[day], failures=failures,
                                  now=datetime(2026, 11, 27, 10, 5, tzinfo=timezone.utc))
    group = out["trouble"][0]
    assert group["failure_count"] == 1
    assert group["failures"] == [{"timestamp": f"{day}T10:02:01+00:00", "stage": "audit_upload",
                                  "error_type": "RuntimeError", "message": "failed for [email]",
                                  "request_id": "req-failure12345"}]
    assert "secret traceback" not in str(out) and "private.pdf" not in str(out)
    assert out["background_failure_count"] == 1
    assert out["background_failures"][0]["request_id"] == "req-unrelated1234"


def test_summary_lists_background_failures_without_trouble():
    day = "2026-11-27"
    failures = [{"timestamp": f"{day}T10:04:00+00:00", "stage": "export_job", "error_type": "RuntimeError",
                 "message": "export failed for jo@example.com", "request_id": "req-export123456",
                 "traceback": "secret traceback", "context": {"project": "private"}}]
    out = site_insights.summarize([], [], [], day_list=[day], failures=failures,
                                  now=datetime(2026, 11, 27, 10, 5, tzinfo=timezone.utc))
    assert out["background_failure_count"] == 1
    assert out["background_failures"] == [{
        "timestamp": f"{day}T10:04:00+00:00", "stage": "export_job", "error_type": "RuntimeError",
        "message": "export failed for [email]", "request_id": "req-export123456",
        "plain": {"title": "Making a finished book file failed",
                  "what": "It stopped with an error. The exact words are in the details."}}]
    assert "secret traceback" not in str(out) and "private" not in str(out)


def test_client_request_ids_are_ignored():
    forged = "client-made-request-id"
    with TestClient(server.app) as c:
        crash = c.post("/api/trouble", json={"k": "crash", "m": "x", "p": "/x", "rid": forged},
                       headers={"x-forwarded-for": "10.9.9.4", "user-agent": CHROME, "x-request-id": forged})
        assert crash.status_code == 200
        rid = crash.headers.get("x-request-id")
        assert rid and rid != forged and len(rid) == 32
        assert crash.json()["request_id"] == rid
        _settle()
        assert not any(t.get("request_id") == forged for t in server.db.site_trouble._docs)
        assert any(t.get("kind") == "crash" and t.get("request_id") == rid
                   for t in server.db.site_trouble._docs)
        audit = c.post("/api/audit/start", json={}, headers={"x-request-id": forged})
        assert audit.status_code == 200
        assert audit.headers.get("x-request-id") not in (None, forged)


def test_upload_context_is_safe():
    class Req:
        scope = {"state": {}}

    ctx = site_insights.set_upload_context(Req(), filename="C:\\Users\\me\\my book.pdf",
                                           content_type="application/pdf", size=123, project_id="p1")
    assert ctx == {"filename": "my book.pdf", "content_type": "application/pdf", "size_bytes": 123,
                   "project_id": "p1"}
    assert "Users" not in str(ctx)
    long_name = site_insights.set_upload_context(Req(), filename="my_very_long_manuscript_filename_final.pdf")
    assert long_name["filename"] == "my_very_long_manuscript_filename_final.pdf"
    private_name = site_insights.set_upload_context(Req(), filename="jo@example.com-book.pdf")
    assert "@" not in private_name["filename"] and "example" not in private_name["filename"]


def test_upload_details_and_request_ids():
    with TestClient(server.app) as c:
        audit_id = c.post("/api/audit/start", json={}).json()["audit_id"]
        r = c.post(f"/api/audit/{audit_id}/upload", files={"file": ("bad_upload.txt", b"hello", "text/plain")},
                   headers={"x-forwarded-for": "10.9.9.7", "user-agent": CHROME})
        assert r.status_code == 400
        rid = r.headers.get("x-request-id")
        assert rid
        _settle()
        docs = [d for d in server.db.site_trouble._docs if (d.get("upload") or {}).get("filename") == "bad_upload.txt"]
        assert docs
        d = docs[-1]
        assert d["request_id"] == rid
        assert d["visitor_kind"] == "real_user" and d["where"] == "Free check: upload"
        assert d["upload"]["content_type"] == "text/plain" and d["upload"]["size_bytes"] == 5
        assert d["upload"]["ext"] == ".txt" and d["upload"]["audit_id"] == audit_id
        assert "10.9.9" not in str(d) and "hello" not in str(d)
        crash = c.post("/api/trouble", json={"k": "crash", "m": "x", "p": "/x"},
                       headers={"x-forwarded-for": "10.9.9.6", "user-agent": CHROME})
        assert crash.headers.get("x-request-id")
        assert crash.json()["request_id"] == crash.headers["x-request-id"]
        _settle()
        assert any(t.get("kind") == "crash" and t.get("request_id") == crash.json()["request_id"]
                   and t.get("visitor_kind") == "real_user" for t in server.db.site_trouble._docs)


def test_failure_log_matches_request_id(monkeypatch):
    admin = "failure-owner@example.com"
    asyncio.run(server.db.users.insert_one({"email": admin, "password_hash": server.hash_password("RightPass123!"),
                                            "name": "T", "tier": "free", "created_at": datetime.now(timezone.utc).isoformat(),
                                            "exports_this_month": 0, "books_this_month": 0}))
    monkeypatch.setattr(server, "ADMIN_EMAIL", admin)

    def broken_analyze(*args, **kwargs):
        raise RuntimeError("broken analyzer")

    monkeypatch.setattr(server, "analyze_file", broken_analyze)
    with TestClient(server.app) as c:
        audit_id = c.post("/api/audit/start", json={}).json()["audit_id"]
        before = len(server.db.failure_log._docs)
        r = c.post(f"/api/audit/{audit_id}/upload", files={"file": ("book.pdf", b"%PDF-1.4", "application/pdf")},
                   headers={"x-forwarded-for": "10.9.9.5", "user-agent": CHROME})
        assert r.status_code == 500
        rid = r.headers.get("x-request-id")
        assert rid
        entry = next(d for d in server.db.failure_log._docs[before:] if d.get("stage") == "audit_upload")
        assert entry["request_id"] == rid and entry["error_type"] == "RuntimeError"
        _settle()
        tok = c.post("/api/auth/login", json={"email": admin, "password": "RightPass123!"}).json()["token"]
        data = c.get("/api/admin/insights?days=1", headers={"Authorization": f"Bearer {tok}"}).json()
        group = next(g for g in data["trouble"] if rid in g["request_ids"])
        assert group["failure_count"] >= 1
        assert group["failures"][0]["stage"] == "audit_upload"
        assert group["failures"][0]["request_id"] == rid


def test_background_export_failure_shows_after_successful_start(monkeypatch):
    owner = "job-owner@example.com"
    author = "job-author@example.com"
    for email in (owner, author):
        asyncio.run(server.db.users.insert_one({
            "email": email, "password_hash": server.hash_password("RightPass123!"),
            "name": "T", "tier": "free", "created_at": datetime.now(timezone.utc).isoformat(),
            "exports_this_month": 0, "books_this_month": 0}))
    monkeypatch.setattr(server, "ADMIN_EMAIL", owner)
    author_id = str(asyncio.run(server.db.users.find_one({"email": author}))["_id"])
    project_id = ObjectId()
    asyncio.run(server.db.projects.insert_one({"_id": project_id, "user_id": author_id, "name": "Job Book"}))

    async def broken_export(*args, **kwargs):
        raise RuntimeError("export failed for jo@example.com")

    monkeypatch.setattr(server, "_export_project_core", broken_export)
    with TestClient(server.app) as c:
        tok = c.post("/api/auth/login", json={"email": author, "password": "RightPass123!"}).json()["token"]
        before = len(server.db.failure_log._docs)
        r = c.post(f"/api/projects/{project_id}/export-jobs",
                   headers={"Authorization": f"Bearer {tok}", "x-request-id": "client-export-id"})
        assert r.status_code == 200
        rid = r.headers.get("x-request-id")
        assert rid and rid != "client-export-id" and len(rid) == 32
        entry = None
        for _ in range(100):
            found = [d for d in server.db.failure_log._docs[before:]
                     if d.get("stage") == "export_job" and d.get("request_id") == rid]
            if found:
                entry = found[-1]
                break
            time.sleep(0.05)
        assert entry and entry["error_type"] == "RuntimeError"

        owner_tok = c.post("/api/auth/login", json={"email": owner, "password": "RightPass123!"}).json()["token"]
        data = c.get("/api/admin/insights?days=1", headers={"Authorization": f"Bearer {owner_tok}"}).json()
        assert data["background_failure_count"] >= 1
        item = next(f for f in data["background_failures"] if f["request_id"] == rid)
        assert item["stage"] == "export_job" and item["error_type"] == "RuntimeError"
        assert "jo@example.com" not in item["message"] and "[email]" in item["message"]
        assert "traceback" not in item and "context" not in item
        assert not any(rid in g["request_ids"] for g in data["trouble"])


def test_insights_failure_query_is_date_bounded(monkeypatch):
    admin = "date-owner@example.com"
    asyncio.run(server.db.users.insert_one({"email": admin, "password_hash": server.hash_password("RightPass123!"),
                                            "name": "T", "tier": "free", "created_at": datetime.now(timezone.utc).isoformat(),
                                            "exports_this_month": 0, "books_this_month": 0}))
    monkeypatch.setattr(server, "ADMIN_EMAIL", admin)
    now = datetime.now(timezone.utc)
    old_at = (now - timedelta(days=10)).isoformat()
    new_at = now.isoformat()
    old_rid, new_rid = "req-oldfailure123", "req-newfailure123"
    asyncio.run(server.db.failure_log.insert_many([
        {"timestamp": old_at, "stage": "export_job", "error_type": "RuntimeError", "message": "old",
         "request_id": old_rid, "traceback": "", "context": {}},
        {"timestamp": new_at, "stage": "export_job", "error_type": "RuntimeError", "message": "new",
         "request_id": new_rid, "traceback": "", "context": {}},
    ]))
    try:
        with TestClient(server.app) as c:
            tok = c.post("/api/auth/login", json={"email": admin, "password": "RightPass123!"}).json()["token"]
            data = c.get("/api/admin/insights?days=1", headers={"Authorization": f"Bearer {tok}"}).json()
        rids = {f["request_id"] for f in data["background_failures"]}
        assert new_rid in rids and old_rid not in rids
    finally:
        server.db.failure_log._docs[:] = [d for d in server.db.failure_log._docs
                                          if d.get("request_id") not in (old_rid, new_rid)]


def test_watcher_records_and_owner_only(monkeypatch):
    asyncio.run(server.db.users.insert_one({"email": ADMIN, "password_hash": server.hash_password("RightPass123!"),
                                            "name": "T", "tier": "free", "created_at": datetime.now(timezone.utc).isoformat(),
                                            "exports_this_month": 0, "books_this_month": 0}))
    monkeypatch.setattr(server, "ADMIN_EMAIL", ADMIN)
    person = {"x-forwarded-for": "10.9.9.9", "user-agent": CHROME}
    before_views = list(server.db.pageviews._docs)
    server.db.site_steps._docs[:] = []      # earlier tests in the same run also make requests
    server.db.site_trouble._docs[:] = []
    try:
        _watcher_flow(person)
    finally:   # leave the shared in-memory database as we found it, so other tests' counts aren't changed
        server.db.pageviews._docs[:] = before_views
        server.db.site_steps._docs[:] = []
        server.db.site_trouble._docs[:] = []


def _watcher_flow(person):
    with TestClient(server.app) as c:
        c.post("/api/pv", content=json.dumps({"p": "/register", "r": "https://www.tiktok.com/"}),
               headers={**person, "content-type": "text/plain"})
        r = c.post("/api/auth/register", json={"email": "new-author@example.com", "password": "GoodPass123!"}, headers=person)
        assert r.status_code == 200                          # the watcher never changes an answer
        tok = r.json()["token"]
        r2 = c.post("/api/ai/cover-plan", json={"title": "My Book", "layouts": ["classic"], "styles": ["noir"]},
                    headers={**person, "Authorization": f"Bearer {tok}"})
        assert r2.status_code >= 400       # no AI key in tests (503), or out of credits (402): trouble either way
        c.post("/api/trouble", content=json.dumps({"k": "crash", "m": "TypeError: x is undefined", "p": "/cover-studio"}),
               headers={**person, "content-type": "text/plain"})
        c.post("/api/auth/register", json={"email": "bot@example.com", "password": "GoodPass123!"},
               headers={"x-forwarded-for": "10.9.9.8", "user-agent": "python-requests/2.31"})
        _settle()

        steps = server.db.site_steps._docs
        troubles = server.db.site_trouble._docs
        assert [s["step"] for s in steps] == ["signed_up"]   # the bot's sign-up isn't counted
        assert any(t["status"] == r2.status_code and t["where"] == "AI cover designer" and t["message"] for t in troubles)
        assert any(t["kind"] == "crash" for t in troubles)
        assert all("10.9.9" not in str(d) for d in steps + troubles)   # raw IP never saved
        assert all("new-author@example.com" not in str(d) for d in troubles)

        assert c.get("/api/admin/insights").status_code in (401, 403)
        assert c.get("/api/admin/insights", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        atok = c.post("/api/auth/login", json={"email": ADMIN, "password": "RightPass123!"}).json()["token"]
        data = c.get("/api/admin/insights?days=1", headers={"Authorization": f"Bearer {atok}"}).json()
        f = {row["key"]: row["count"] for row in data["funnel"]}
        assert f["visited"] >= 1 and f["signed_up"] == 1
        assert data["totals"]["hit_trouble"] >= 1
        assert data["trouble"] and data["journeys"]
