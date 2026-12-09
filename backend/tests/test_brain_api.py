"""Tests for SparkPrep Second Brain JSON API endpoints.

Uses USE_MEMORY_DB=1 (the in-memory fallback already in server.py) so no
real MongoDB connection is needed. All test records are cleaned up after each
test so no fake data persists.
"""

import os
import sys
from pathlib import Path

os.environ.update(
    USE_MEMORY_DB="1",
    BRAIN_API_KEY="test-brain-key-abc123",
    OPEN_HOUSE="off",
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402  — must import after env vars set
from fastapi.testclient import TestClient  # noqa: E402

VALID_KEY = "test-brain-key-abc123"
WRONG_KEY = "wrong-key"
HEADERS_VALID = {"X-Brain-Key": VALID_KEY}
HEADERS_WRONG = {"X-Brain-Key": WRONG_KEY}


# ---------------------------------------------------------------------------
# Auth tests
# ---------------------------------------------------------------------------

def test_ingest_rejects_missing_key():
    with TestClient(server.app) as c:
        r = c.post("/api/brain/ingest", json={"type": "agent_log", "data": {"event": "test"}})
    assert r.status_code == 401


def test_ingest_rejects_wrong_key():
    with TestClient(server.app) as c:
        r = c.post(
            "/api/brain/ingest",
            json={"type": "agent_log", "data": {"event": "test"}},
            headers=HEADERS_WRONG,
        )
    assert r.status_code == 401


def test_ingest_rejects_invalid_type():
    with TestClient(server.app) as c:
        r = c.post(
            "/api/brain/ingest",
            json={"type": "not_a_real_type", "data": {"event": "test"}},
            headers=HEADERS_VALID,
        )
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Empty-collection safety tests
# ---------------------------------------------------------------------------

def test_report_returns_safe_empty_structure():
    with TestClient(server.app) as c:
        r = c.get("/api/brain/report")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["snapshot"] == {}
    assert body["keywords"] == []
    assert body["keyword_count"] == 0
    # business_metrics must always be present even with empty collections
    bm = body["business_metrics"]
    assert bm["registered_users"] == 0
    assert bm["guest_users"] == 0
    assert bm["member_users"] == 0
    assert bm["todays_pageviews"] == 0
    assert bm["lead_count"] == 0
    assert "as_of_date" in bm


def test_status_returns_safe_empty_structure():
    with TestClient(server.app) as c:
        r = c.get("/api/brain/status")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    counts = body["collection_counts"]
    assert counts["seo_snapshot"] == 0
    assert counts["keyword_rankings"] == 0
    assert counts["agent_log"] == 0
    assert body["recent_log_entries"] == []
    # revenue must always be present even with no transactions
    rev = body["revenue"]
    assert rev["total_dollars"] == 0.0
    assert rev["by_product"]["audit_standard"] == 0.0
    assert rev["by_product"]["audit_advanced"] == 0.0
    assert rev["by_product"]["book_pass"] == 0.0
    assert rev["by_product"]["subscription"] == 0.0


# ---------------------------------------------------------------------------
# Write-then-read round-trip tests
# ---------------------------------------------------------------------------

def test_ingest_snapshot_roundtrip():
    snapshot_payload = {
        "type": "seo_snapshot",
        "data": {
            "domain": "sparkprep.legenddary.com",
            "organic_traffic": 13,
            "organic_keywords": 21,
            "domain_rating": 4,
            "backlinks": 7,
            "source": "semrush",
            "_test_marker": "brain_api_test_delete_me",
        },
    }
    with TestClient(server.app) as c:
        # Write
        post_r = c.post("/api/brain/ingest", json=snapshot_payload, headers=HEADERS_VALID)
        assert post_r.status_code == 200
        post_body = post_r.json()
        assert post_body["ok"] is True
        assert post_body["inserted"] == 1
        assert post_body["collection"] == "seo_snapshot"

        # Read back via report
        get_r = c.get("/api/brain/report")
        assert get_r.status_code == 200
        report = get_r.json()
        assert report["ok"] is True
        snap = report["snapshot"]
        assert snap.get("organic_traffic") == 13
        assert snap.get("domain") == "sparkprep.legenddary.com"
        assert snap.get("source") == "semrush"

        _cleanup_test_records(server.db)


def test_ingest_keyword_rankings_batch_roundtrip():
    keywords = [
        {"keyword": "barnesandnoblepress", "position": 34, "search_volume": 49500, "_test_marker": "brain_api_test_delete_me"},
        {"keyword": "book preflight check", "position": 12, "search_volume": 480, "_test_marker": "brain_api_test_delete_me"},
    ]
    with TestClient(server.app) as c:
        post_r = c.post(
            "/api/brain/ingest",
            json={"type": "keyword_rankings", "data": keywords},
            headers=HEADERS_VALID,
        )
        assert post_r.status_code == 200
        post_body = post_r.json()
        assert post_body["ok"] is True
        assert post_body["inserted"] == 2

        get_r = c.get("/api/brain/report")
        assert get_r.status_code == 200
        report = get_r.json()
        assert report["keyword_count"] == 2
        kws = {k["keyword"] for k in report["keywords"]}
        assert "barnesandnoblepress" in kws
        assert "book preflight check" in kws

        _cleanup_test_records(server.db)


def test_ingest_agent_log_roundtrip():
    log_payload = {
        "type": "agent_log",
        "data": {
            "event": "semrush_pull",
            "message": "Pulled 21 keywords for sparkprep.legenddary.com",
            "agent": "seo_data_agent",
            "_test_marker": "brain_api_test_delete_me",
        },
    }
    with TestClient(server.app) as c:
        post_r = c.post("/api/brain/ingest", json=log_payload, headers=HEADERS_VALID)
        assert post_r.status_code == 200
        assert post_r.json()["ok"] is True

        status_r = c.get("/api/brain/status")
        assert status_r.status_code == 200
        status = status_r.json()
        assert status["collection_counts"]["agent_log"] == 1
        entry = status["recent_log_entries"][0]
        assert entry["event"] == "semrush_pull"
        assert entry["agent"] == "seo_data_agent"

        _cleanup_test_records(server.db)


# ---------------------------------------------------------------------------
# Business metrics tests
# ---------------------------------------------------------------------------

def test_report_user_counts_exclude_guests():
    """Registered users must not include guest sessions; members counted separately."""
    db = server.db
    # Seed: 2 real users (one member, one free), 1 guest
    _seed_users(db, [
        {"email": "alice@test.com", "tier": "member", "is_guest": False},
        {"email": "bob@test.com", "tier": "free"},          # no is_guest key → not a guest
        {"email": "guest_xyz@test.com", "tier": "free", "is_guest": True},
    ])
    with TestClient(server.app) as c:
        r = c.get("/api/brain/report")
    assert r.status_code == 200
    bm = r.json()["business_metrics"]
    assert bm["registered_users"] == 2   # alice + bob; guest excluded
    assert bm["guest_users"] == 1        # only the explicit is_guest=True entry
    assert bm["member_users"] == 1       # only alice has tier="member"
    _cleanup_users(db)


def test_report_lead_count():
    """lead_count reflects the number of documents in the leads collection."""
    db = server.db
    import asyncio
    asyncio.new_event_loop().run_until_complete(
        getattr(db, "leads").insert_many([
            {"email": "lead1@test.com", "first_seen": "2026-12-01", "_test_marker": "brain_api_test_delete_me"},
            {"email": "lead2@test.com", "first_seen": "2026-12-02", "_test_marker": "brain_api_test_delete_me"},
            {"email": "lead3@test.com", "first_seen": "2026-12-03", "_test_marker": "brain_api_test_delete_me"},
        ])
    )
    with TestClient(server.app) as c:
        r = c.get("/api/brain/report")
    assert r.status_code == 200
    assert r.json()["business_metrics"]["lead_count"] == 3
    _cleanup_leads(db)


def test_status_revenue_breakdown_cents_to_dollars():
    """Revenue must be bucketed by product and converted from cents to dollars."""
    db = server.db
    import asyncio
    # Seed paid transactions: 1 standard audit ($1.99), 1 advanced audit ($9.99),
    # 1 book_pass ($74.99), 1 subscription (member tier, $9.99/mo), 1 pending (must be excluded)
    asyncio.new_event_loop().run_until_complete(
        getattr(db, "payment_transactions").insert_many([
            {"payment_status": "paid", "product": "audit_099", "amount": 199, "_test_marker": "brain_api_test_delete_me"},
            {"payment_status": "paid", "product": "advanced_interior_check", "amount": 999, "_test_marker": "brain_api_test_delete_me"},
            {"payment_status": "paid", "product": "book_pass", "amount": 7499, "_test_marker": "brain_api_test_delete_me"},
            {"payment_status": "paid", "product": "member", "amount": 999, "_test_marker": "brain_api_test_delete_me"},
            {"payment_status": "pending", "product": "audit_099", "amount": 199, "_test_marker": "brain_api_test_delete_me"},
        ])
    )
    with TestClient(server.app) as c:
        r = c.get("/api/brain/status")
    assert r.status_code == 200
    rev = r.json()["revenue"]

    # Buckets
    assert rev["by_product"]["audit_standard"] == 1.99
    assert rev["by_product"]["audit_advanced"] == 9.99
    assert rev["by_product"]["book_pass"] == 74.99
    assert rev["by_product"]["subscription"] == 9.99
    assert rev["by_product"]["other"] == 0.0

    # Total: 1.99 + 9.99 + 74.99 + 9.99 = 96.96
    assert rev["total_dollars"] == 96.96

    # Transaction counts — only paid ones
    assert rev["transaction_counts"]["audit_standard"] == 1
    assert rev["transaction_counts"]["audit_advanced"] == 1
    assert rev["transaction_counts"]["book_pass"] == 1
    assert rev["transaction_counts"]["subscription"] == 1

    _cleanup_transactions(db)


def test_status_revenue_excludes_pending():
    """Pending/initiated transactions must never appear in revenue totals."""
    db = server.db
    import asyncio
    asyncio.new_event_loop().run_until_complete(
        getattr(db, "payment_transactions").insert_many([
            {"payment_status": "initiated", "product": "audit_099", "amount": 199, "_test_marker": "brain_api_test_delete_me"},
            {"payment_status": "pending", "product": "book_pass", "amount": 7499, "_test_marker": "brain_api_test_delete_me"},
        ])
    )
    with TestClient(server.app) as c:
        r = c.get("/api/brain/status")
    assert r.status_code == 200
    rev = r.json()["revenue"]
    assert rev["total_dollars"] == 0.0
    _cleanup_transactions(db)


# ---------------------------------------------------------------------------
# Cleanup helpers
# ---------------------------------------------------------------------------

def _cleanup_test_records(db):
    """Delete any document with _test_marker from the brain API collections."""
    for coll_name in ("seo_snapshot", "keyword_rankings", "agent_log"):
        coll = getattr(db, coll_name)
        if hasattr(coll, "_docs"):
            coll._docs = [d for d in coll._docs if "_test_marker" not in d]


def _seed_users(db, users):
    """Directly write test user docs into the in-memory users collection."""
    for u in users:
        u.setdefault("_test_marker", "brain_api_test_delete_me")
        if hasattr(db.users, "_docs"):
            db.users._docs.append(dict(u))


def _cleanup_users(db):
    if hasattr(db.users, "_docs"):
        db.users._docs = [d for d in db.users._docs if "_test_marker" not in d]


def _cleanup_leads(db):
    coll = getattr(db, "leads")
    if hasattr(coll, "_docs"):
        coll._docs = [d for d in coll._docs if "_test_marker" not in d]


def _cleanup_transactions(db):
    coll = getattr(db, "payment_transactions")
    if hasattr(coll, "_docs"):
        coll._docs = [d for d in coll._docs if "_test_marker" not in d]
