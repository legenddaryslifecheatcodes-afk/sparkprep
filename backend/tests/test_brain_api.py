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


# ---------------------------------------------------------------------------
# Write-then-read round-trip test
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

        # Cleanup — remove the test record from in-memory store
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
# Cleanup helper — removes test records from in-memory collections
# ---------------------------------------------------------------------------

def _cleanup_test_records(db):
    """Delete any document with _test_marker from the in-memory DB collections."""
    for coll_name in ("seo_snapshot", "keyword_rankings", "agent_log"):
        coll = getattr(db, coll_name)
        if hasattr(coll, "_docs"):
            # MemoryDatabase stores docs in a list at ._docs
            coll._docs = [d for d in coll._docs if "_test_marker" not in d]
