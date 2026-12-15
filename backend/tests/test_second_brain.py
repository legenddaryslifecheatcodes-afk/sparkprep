"""Tests for the SparkPrep Second Brain: 20-agent org, the perpetual loop, lead classification,
the Lead Vault (including cleanup), department isolation, the Claude path and the scheduler.

Uses the in-memory database and the rules engine by default (SB_DISABLE_LLM=1), so no key or network is needed.
Loop tests use their own fresh database so they never change the data other test files rely on.
"""
import asyncio
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

os.environ.update(
    DATA_DIR=tempfile.mkdtemp(prefix="sp_brain_"),
    USE_MEMORY_DB="1",
    OPEN_HOUSE="off",
    SB_FETCH_SITE="0",
    SB_DISABLE_LLM="1",
    SB_ENABLED="0",
    SB_VAULT_THRESHOLD="80",
    ADMIN_EMAIL="brain-owner@example.com",
    JWT_SECRET="second-brain-test-" + "x" * 32,
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

import server  # noqa: E402
from second_brain import llm as sb_llm  # noqa: E402
from second_brain import leads as sb_leads  # noqa: E402
from second_brain import orchestrator as orch, org, store  # noqa: E402
from second_brain.orchestrator import run_brain_report, run_cycle  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

ADMIN = "brain-owner@example.com"
_state = {"cycle": None, "db": None, "api_cycle": None}


def _db_docs(db, name, **eq):
    return asyncio.run(store.all_docs(db, name, **eq))


def _docs(name, **eq):
    return _db_docs(_state["db"], name, **eq)


@pytest.fixture(autouse=True)
def _cleanup_admin_user():
    """Keep the shared test database as it was, so other test files still see their own numbers."""
    yield

    async def clean():
        await server.db.users.delete_one({"email": ADMIN})

    asyncio.run(clean())


# ---------------- organisation chart ----------------

def test_org_has_20_agents_and_the_overseer():
    assert sum(1 for a in org.AGENTS if a.id != "brain") == 20
    assert len([a for a in org.AGENTS if a.team == "marketing" and a.id != "brain"]) == 4
    assert len([a for a in org.AGENTS if a.team == "promotions"]) == 4
    assert len([a for a in org.AGENTS if a.team == "sales"]) == 4
    acq_team = [a for a in org.AGENTS if a.team == "acquisitions"]
    assert len(acq_team) == 7                      # manager + 6
    lead_agents = [a for a in acq_team if a.reports_to == "leads-asst"]
    assert sorted(a.id for a in lead_agents) == ["acq-1", "acq-2", "acq-3"]   # leads sub-division
    assert len([a for a in acq_team if a.reports_to == "acq-mgr"]) == 3        # 3 analysts
    assert len([a for a in acq_team if a.id != "acq-mgr"]) == 6
    assert [a.id for a in org.AGENTS if a.team == "leads"] == ["leads-asst"]
    assert org.get_agent("brain").level == "chief"


# ---------------- scoring ----------------

def test_rule_score_marks_hot_and_tags_from_real_signals():
    r = sb_leads.rule_score({"email": "a@smallpressbooks.com", "interest": "KDP cover rejected",
                             "signals": {"free_check_started": True, "preflight_failed": True, "book_uploaded": True}})
    assert r["bucket"] == "hot" and r["score"] >= 80
    assert "kdp" in r["tags"] and "cover" in r["tags"] and "free_check" in r["tags"]
    cold = sb_leads.rule_score({"email": "x@example.com", "signals": {}})
    assert cold["bucket"] in ("nurture", "cold")
    fake = sb_leads.rule_score({"email": "bot@mailinator.com", "signals": {"checkout_started": True}})
    assert "disposable" in fake["reason"]


def test_revenue_uses_the_current_product_names():
    """Current SparkPrep products: audit_099, book_pass, subscription (membership). Old tier names still count."""
    db = server.MemoryDatabase()
    for doc in (
        {"payment_status": "paid", "product": "book_pass", "amount": 7499},
        {"payment_status": "paid", "product": "subscription", "amount": 999, "plan": "member"},
        {"payment_status": "paid", "product": "audit_099", "amount": 199},
        {"payment_status": "paid", "product": "author", "amount": 1999},          # an old sale, still honoured
        {"payment_status": "pending", "product": "book_pass", "amount": 7499},   # not counted
    ):
        asyncio.run(db.payment_transactions.insert_one(dict(doc)))
    rev = asyncio.run(orch.collect_metrics(db))["revenue"]
    assert rev["total_dollars"] == 106.96
    assert rev["by_product"]["book_pass"] == 74.99
    assert rev["by_product"]["subscription"] == 29.98     # $9.99 membership + $19.99 old author sale
    assert rev["by_product"]["audit_standard"] == 1.99
    assert rev["by_product"]["other"] == 0.0
    assert rev["paid_count"] == 4


# ---------------- the loop ----------------

def _seed_and_run():
    """Put real-shaped site data in a fresh database, then run one full loop. Cached for the other tests."""
    if _state["cycle"] is not None:
        return _state["cycle"]
    db = server.MemoryDatabase()
    _state["db"] = db
    now = datetime.now(timezone.utc).isoformat()
    # 1) plain free-tool email (the existing db.leads collection)
    asyncio.run(db.leads.insert_one({"email": "warm.author@example.com", "sources": ["kdp-cover-calculator"],
                                     "first_seen": now, "last_seen": now, "times_used": 3}))
    # 2) free book check claim on a business email
    asyncio.run(db.free_audit_claims.insert_one({"email": "owner@smallpressbooks.com", "claimed_at": now}))
    # 3) a very hot lead already in the lead store (real signals: free check, failed preflight, upload, pricing)
    asyncio.run(db.sb_leads.insert_one({
        "id": "hot-lead-1", "email": "rejected.author@smallpressbooks.com", "name": "Ava Reed", "phone": "",
        "company": "Small Press Books", "interest": "KDP cover rejected for bleed and spine width",
        "source": "free_book_check", "times_used": 3,
        "signals": {"free_check_started": True, "book_uploaded": True, "preflight_failed": True, "pricing_viewed": True, "page_views": 5},
        "score": 0, "bucket": "unclassified", "status": "new", "tags": [], "reason": "", "next_action": "",
        "assigned_to": None, "created_at": now, "updated_at": now,
    }))
    result = asyncio.run(run_cycle(db, trigger="test"))
    _state["cycle"] = result
    return result


def test_full_loop_runs_all_agents_and_hands_off_in_order():
    result = _seed_and_run()
    assert result["ok"] is True, result
    stats = result["stats"]
    assert stats["tasks"] == 21                  # 20 agents + the Second Brain overseer
    assert stats["tasks_done"] == 21
    assert stats["findings"] > 0 and stats["recommendations"] > 0
    assert stats["leads_classified"] >= 3
    cid = result["cycle_id"]

    strategies = [s for s in _docs("sb_strategies") if s["cycle_id"] == cid]
    assert {s["team"] for s in strategies} >= {"promotions", "sales"}
    for s in strategies:
        assert len(s["body"]) > 20

    handoffs = [h for h in _docs("sb_handoffs") if h["cycle_id"] == cid]
    pairs = {(h["from_team"], h["to_team"]) for h in handoffs}
    assert ("marketing", "promotions") in pairs
    assert ("promotions", "sales") in pairs
    assert ("leads", "sales") in pairs
    assert ("sales", "acquisitions") in pairs
    assert ("acquisitions", "marketing") in pairs

    reports = [r for r in _docs("sb_reports") if r["cycle_id"] == cid]
    kinds = {r["kind"] for r in reports}
    assert {"daily", "oversight"} <= kinds
    daily = next(r for r in reports if r["kind"] == "daily")
    assert daily["body"]["feedback_to_marketing"].startswith("Feedback to Marketing")
    assert daily["body"]["what_worked"] and daily["body"]["weaknesses"]


def test_leads_are_classified_and_hot_lead_goes_into_vault_then_sales_queue():
    result = _seed_and_run()
    cid = result["cycle_id"]
    leads = {l["id"]: l for l in _docs("sb_leads")}
    hot = leads["hot-lead-1"]
    assert hot["bucket"] == "hot" and hot["score"] >= 80 and hot["status"] in ("vaulted", "in_sales")
    assert "free_check" in hot["tags"] or "preflight" in hot["tags"]

    emails = {l["email"]: l for l in leads.values()}
    assert emails["warm.author@example.com"]["bucket"] != "unclassified"
    assert emails["owner@smallpressbooks.com"]["signals"].get("free_check_started") is True

    vault = [v for v in _docs("sb_vault") if v["lead_id"] == "hot-lead-1"]
    assert len(vault) == 1 and vault[0]["agent_id"] == "acq-3" and vault[0]["score"] >= 80

    q_handoff = next(h for h in _docs("sb_handoffs") if h["cycle_id"] == cid and h["from_team"] == "leads")
    queue = q_handoff["payload"]["queue"]
    scores = [q["score"] for q in queue]
    assert scores == sorted(scores, reverse=True)
    assert queue[0]["lead_id"] == "hot-lead-1"
    assert hot["status"] == "in_sales" and hot["assigned_to"] == "sls-mgr"
    events = [e["type"] for e in _docs("sb_lead_events")]
    assert "vaulted" in events and "assigned_to_sales" in events
    # Cold and nurture leads stay in the queue; they are not moved into active sales.
    for low in leads.values():
        if low["bucket"] in ("cold", "nurture"):
            assert low["status"] == "qualified", low


def test_feedback_from_acquisitions_starts_the_next_loop():
    first = _seed_and_run()
    second = asyncio.run(run_cycle(_state["db"], trigger="test-2"))
    assert second["ok"] is True, second
    mkt_findings = [f for f in _docs("sb_findings") if f["cycle_id"] == second["cycle_id"] and f["team"] == "marketing"]
    assert any("Inbound from acquisitions" in f["title"] for f in mkt_findings)
    feedback = [h for h in _docs("sb_handoffs") if h["cycle_id"] == first["cycle_id"] and h["from_team"] == "acquisitions"]
    assert feedback and "Feedback to Marketing" in feedback[0]["summary"]


def test_brain_daily_report_can_be_written():
    _seed_and_run()
    r = asyncio.run(run_brain_report(_state["db"], label="08:00 daily"))
    assert r["ok"] is True
    rep = next(x for x in _docs("sb_reports") if x["id"] == r["report_id"])
    assert rep["kind"] == "brain_daily" and rep["team"] == "brain"
    assert "department_status" in rep["body"]


# ---------------- vault cleanup ----------------

def test_vault_entry_is_removed_when_a_lead_is_no_longer_hot():
    db = server.MemoryDatabase()
    now = datetime.now(timezone.utc).isoformat()
    asyncio.run(db.sb_leads.insert_one({
        "id": "cooled-1", "email": "cooled.author@smallpressbooks.com", "name": "Cooled", "phone": "", "company": "",
        "interest": "KDP cover rejected", "source": "free_book_check", "times_used": 3,
        "signals": {"free_check_started": True, "book_uploaded": True, "preflight_failed": True, "pricing_viewed": True, "page_views": 5},
        "score": 0, "bucket": "unclassified", "status": "new", "tags": [], "reason": "", "next_action": "",
        "assigned_to": None, "created_at": now, "updated_at": now,
    }))
    r1 = asyncio.run(run_cycle(db, trigger="t1"))
    assert r1["ok"], r1
    assert any(v["lead_id"] == "cooled-1" for v in _db_docs(db, "sb_vault"))

    # Real negative signals arrive later (unsubscribe + refund). The lead is graded again.
    lead = asyncio.run(store.get_doc(db, "sb_leads", "cooled-1"))
    signals = dict(lead.get("signals") or {})
    signals.update({"unsubscribed": True, "refunded": True})
    asyncio.run(db.sb_leads.update_one({"id": "cooled-1"}, {"$set": {"signals": signals, "status": "new", "updated_at": now}}))
    r2 = asyncio.run(run_cycle(db, trigger="t2"))
    assert r2["ok"], r2

    lead2 = asyncio.run(store.get_doc(db, "sb_leads", "cooled-1"))
    assert lead2["bucket"] != "hot" and lead2["score"] < 80
    assert not any(v["lead_id"] == "cooled-1" for v in _db_docs(db, "sb_vault"))   # gone from the vault
    events = [e for e in _db_docs(db, "sb_lead_events") if e["lead_id"] == "cooled-1" and e["type"] == "removed_from_vault"]
    assert len(events) == 1 and "lead is now" in events[0]["detail"] and events[0]["agent_id"] == "acq-3"
    cleanup = [a for a in _db_docs(db, "sb_audit") if a["action"] == "vault_cleanup"]
    assert len(cleanup) == 1 and cleanup[0]["allowed"] is True and cleanup[0]["target"] == "cooled-1"
    assert any("1 removed" in t["summary"] for t in _db_docs(db, "sb_tasks") if t["agent_id"] == "acq-3")


# ---------------- access rules through the API ----------------

def _ensure_api_cycle():
    """A real loop cycle on the shared test database, so API reads have data. Cached."""
    if _state["api_cycle"] is None:
        now = datetime.now(timezone.utc).isoformat()
        asyncio.run(server.db.sb_leads.insert_one({
            "id": "hot-lead-1", "email": "rejected.author@smallpressbooks.com", "name": "Ava Reed", "phone": "",
            "company": "Small Press Books", "interest": "KDP cover rejected", "source": "free_book_check",
            "times_used": 2,
            "signals": {"free_check_started": True, "book_uploaded": True, "preflight_failed": True, "pricing_viewed": True},
            "score": 0, "bucket": "unclassified", "status": "new", "tags": [], "reason": "", "next_action": "",
            "assigned_to": None, "created_at": now, "updated_at": now,
        }))
        result = asyncio.run(run_cycle(server.db, trigger="api-test"))
        assert result["ok"], result
        _state["api_cycle"] = result
    return _state["api_cycle"]


def _setup_api():
    asyncio.run(store.ensure_agents(server.db))
    server.ADMIN_EMAIL = ADMIN.lower()
    existing = asyncio.run(server.db.users.find_one({"email": ADMIN}))
    if existing:
        uid = existing["_id"]
    else:
        res = asyncio.run(server.db.users.insert_one({
            "email": ADMIN, "password_hash": server.hash_password("RightPass123!"), "name": "Owner",
            "tier": "studio", "created_at": datetime.now(timezone.utc).isoformat(),
        }))
        uid = res.inserted_id
    token = server.create_access_token(str(uid), ADMIN)
    agents = {a["id"]: a for a in _db_docs(server.db, "sb_agents")}
    return agents, {"Authorization": f"Bearer {token}"}


def test_vault_is_blocked_for_every_agent_outside_leads_acq_manager_brain_and_owner():
    _ensure_api_cycle()
    agents, admin_h = _setup_api()
    with TestClient(server.app) as c:
        assert c.get("/api/second-brain/vault", headers=admin_h).status_code == 200
        for aid in ("leads-asst", "acq-mgr", "brain", "acq-1", "acq-2", "acq-3"):
            assert c.get("/api/second-brain/vault", headers={"X-Agent-Key": agents[aid]["api_key"]}).status_code == 200, aid
        for aid in ("mkt-1", "mkt-mgr", "prm-1", "prm-mgr", "sls-1", "sls-mgr", "acq-4"):
            r = c.get("/api/second-brain/vault", headers={"X-Agent-Key": agents[aid]["api_key"]})
            assert r.status_code == 403, (aid, r.status_code)
        assert c.get("/api/second-brain/vault").status_code == 401
        audit = c.get("/api/second-brain/audit?denied_only=true", headers=admin_h).json()["audit"]
        denied = {a["actor"] for a in audit if a["action"] == "read_vault"}
        assert {"mkt-1", "prm-1", "sls-mgr", "acq-4"} <= denied


def test_agents_cannot_read_other_departments():
    _ensure_api_cycle()
    agents, admin_h = _setup_api()
    with TestClient(server.app) as c:
        mkt1 = {"X-Agent-Key": agents["mkt-1"]["api_key"]}
        assert c.get("/api/second-brain/findings?team=sales", headers=mkt1).status_code == 403
        rows = c.get("/api/second-brain/findings", headers=mkt1).json()["findings"]
        assert rows and all(r["team"] == "marketing" for r in rows)
        acq4 = {"X-Agent-Key": agents["acq-4"]["api_key"]}
        assert c.get("/api/second-brain/findings?team=sales", headers=acq4).status_code == 200
        assert c.get("/api/second-brain/leads", headers=mkt1).status_code == 403
        assert c.get("/api/second-brain/leads", headers={"X-Agent-Key": agents["prm-1"]["api_key"]}).status_code == 403
        assert c.get("/api/second-brain/leads", headers={"X-Agent-Key": agents["sls-mgr"]["api_key"]}).status_code == 200
        assert c.get("/api/second-brain/leads", headers={"X-Agent-Key": agents["leads-asst"]["api_key"]}).status_code == 200
        assert c.post("/api/second-brain/leads/hot-lead-1/status", json={"status": "contacted"},
                      headers={"X-Agent-Key": agents["sls-mgr"]["api_key"]}).status_code == 200
        assert c.post("/api/second-brain/leads/hot-lead-1/status", json={"status": "contacted"},
                      headers={"X-Agent-Key": agents["prm-2"]["api_key"]}).status_code == 403
        assert c.post("/api/second-brain/cycle/run", headers=mkt1).status_code == 403
        assert c.get("/api/second-brain/dashboard", headers=mkt1).status_code == 403
        assert c.get("/api/second-brain/dashboard", headers=admin_h).status_code == 200
        ov = c.get("/api/second-brain/overview", headers=mkt1).json()
        assert ov["vault_access"] is False and ov["vault_count"] is None
        ov_owner = c.get("/api/second-brain/overview", headers=admin_h).json()
        assert ov_owner["vault_access"] is True and ov_owner["team_size"] == 20
        rot = c.post("/api/second-brain/agents/mkt-1/rotate-key", headers=admin_h).json()
        assert rot["ok"] and rot["api_key"] != agents["mkt-1"]["api_key"]
        assert c.get("/api/second-brain/overview", headers=mkt1).status_code == 401


def test_sales_agents_can_read_their_qualified_queue():
    _ensure_api_cycle()
    agents, _ = _setup_api()
    now = datetime.now(timezone.utc).isoformat()
    fresh = {"score": 0, "bucket": "warm", "tags": ["kdp"], "reason": "r", "next_action": "n", "signals": {},
             "created_at": now, "updated_at": now, "source": "free_book_check"}
    asyncio.run(server.db.sb_leads.insert_one({**fresh, "id": "q-lead-1", "email": "queue.author@smallpressbooks.com",
                                               "status": "qualified", "score": 55, "assigned_to": None, "name": ""}))
    asyncio.run(server.db.sb_leads.insert_one({**fresh, "id": "q-unhanded-1", "email": "notyet@example.com",
                                               "status": "new", "bucket": "unclassified", "assigned_to": None, "name": ""}))
    # The queue handed to Sales by the Leads Assistant Manager (newest handoff).
    asyncio.run(server.db.sb_handoffs.insert_one({
        "id": "h-queue-latest", "cycle_id": "api-test-cycle", "from_team": "leads", "to_team": "sales",
        "agent_id": "leads-asst", "summary": "Queue handed to Sales, hottest first.",
        "payload": {"queue": [{"lead_id": "q-lead-1", "score": 55, "bucket": "warm"}], "items": []},
        "created_at": "2099-01-01T00:00:00+00:00",
    }))
    with TestClient(server.app) as c:
        for aid in ("sls-1", "sls-2", "sls-3", "sls-mgr"):
            r = c.get("/api/second-brain/leads", headers={"X-Agent-Key": agents[aid]["api_key"]})
            assert r.status_code == 200, aid
            ids = {l["id"] for l in r.json()["leads"]}
            assert "q-lead-1" in ids, aid          # qualified lead from the queue is readable
            assert "q-unhanded-1" not in ids, aid   # a brand-new lead is not handed to sales yet
        assert c.get("/api/second-brain/leads", headers={"X-Agent-Key": agents["mkt-2"]["api_key"]}).status_code == 403


# ---------------- Claude path ----------------

def test_parse_json_accepts_fenced_and_wrapped_objects():
    assert sb_llm.parse_json('{"a": 1}') == {"a": 1}
    assert sb_llm.parse_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert sb_llm.parse_json('Here is the result: {"a": 3} thanks') == {"a": 3}
    with pytest.raises(Exception):
        sb_llm.parse_json("not json at all")


def _fake_claude(system, user, max_tokens=1800):
    if "You are Lead Classifier" in system:
        return {"leads": [{"id": "claude-hot", "bucket": "warm", "score": 30, "tags": ["kdp", "ai_tag"],
                          "reason": "AI reason", "next_action": "AI next step"}], "notes": "classified by test model"}
    if "You are Promotions Manager" in system:
        return {"findings": [{"title": "AI promo finding", "detail": "from model", "confidence": 0.9}],
                "recommendations": [{"title": "AI promo rec", "detail": "run campaign", "priority": 5}],
                "strategy": {"title": "AI Promo Strategy", "body": "Independent promotion strategy from the model."},
                "handoff": {"summary": "Promo handoff from model", "items": ["campaign A"]}, "notes": "promo done"}
    if "You are Sales Manager" in system:
        return {"findings": [{"title": "AI sales finding", "detail": "from model"}], "recommendations": [],
                "strategy": {"title": "AI Sales Strategy", "body": "Sales strategy from the model."},
                "handoff": {"summary": "Sales priorities from model", "items": []}, "notes": "sales done"}
    if "You are Acquisitions Manager" in system:
        return {"findings": [{"title": "AI audit", "detail": "all teams reviewed"}], "recommendations": [],
                "report": {"title": "AI Daily Report", "summary": "Everything looks healthy.", "what_worked": ["AI worked"],
                           "what_failed": ["AI failed"], "weaknesses": ["AI weakness"], "needs_attention": ["AI attention"],
                           "feedback_to_marketing": "Feedback to Marketing: AI feedback"},
                "handoff": {"summary": "Feedback to Marketing: AI feedback", "items": []}, "notes": "acq done"}
    if "You are Second Brain" in system:
        return {"findings": [{"title": "AI oversight finding", "detail": "loop healthy"}], "recommendations": [],
                "report": {"title": "AI Oversight", "summary": "Healthy loop.", "department_status": {"marketing": "ok"},
                           "risks": ["none"], "actions": ["keep going"]}, "notes": "brain done"}
    who = system.split(",")[0].replace("You are ", "")
    return {"findings": [{"title": f"AI finding from {who}", "detail": "model detail", "confidence": 0.8}],
            "recommendations": [{"title": f"AI rec from {who}", "detail": "model action", "priority": 4}], "notes": "agent done"}


def test_claude_path_uses_model_output_and_keeps_the_hot_floor(monkeypatch):
    db = server.MemoryDatabase()
    now = datetime.now(timezone.utc).isoformat()
    asyncio.run(db.sb_leads.insert_one({
        "id": "claude-hot", "email": "author@smallpressbooks.com", "name": "Ava", "phone": "", "company": "",
        "interest": "KDP cover rejected", "source": "free_book_check", "times_used": 1,
        "signals": {"free_check_started": True, "book_uploaded": True, "preflight_failed": True, "pricing_viewed": True},
        "score": 0, "bucket": "unclassified", "status": "new", "tags": [], "reason": "", "next_action": "",
        "assigned_to": None, "created_at": now, "updated_at": now,
    }))
    calls = []

    async def counting_fake(system, user, max_tokens=1800):
        calls.append(system.split(",")[0].replace("You are ", ""))
        return _fake_claude(system, user, max_tokens)

    monkeypatch.setattr(sb_llm, "llm_configured", lambda: True)
    monkeypatch.setattr(sb_llm, "complete_json", counting_fake)
    r = asyncio.run(run_cycle(db, trigger="test-claude"))
    assert r["ok"], r
    stats = r["stats"]
    assert stats["tasks"] == 21 and stats["tasks_done"] == 21
    assert stats["llm_calls"] == 20          # every agent except the vault keeper (plain database work)
    assert len(calls) == 20

    tasks = _db_docs(db, "sb_tasks")
    assert all(t["engine"] == "claude" for t in tasks if t["agent_id"] != "acq-3")
    assert any(f["title"] == "AI finding from Market Researcher" for f in _db_docs(db, "sb_findings"))
    assert any(rec["title"] == "AI promo rec" for rec in _db_docs(db, "sb_recommendations"))
    titles = {s["title"] for s in _db_docs(db, "sb_strategies")}
    assert {"AI Promo Strategy", "AI Sales Strategy"} <= titles
    daily = next(x for x in _db_docs(db, "sb_reports") if x["kind"] == "daily")
    assert daily["engine"] == "claude" and daily["body"]["what_worked"] == ["AI worked"]
    assert daily["body"]["feedback_to_marketing"] == "Feedback to Marketing: AI feedback"
    fb = next(h for h in _db_docs(db, "sb_handoffs") if h["from_team"] == "acquisitions")
    assert fb["summary"] == "Feedback to Marketing: AI feedback"

    # The model tried to downgrade a lead that real signals prove hot: the rule floor wins.
    lead = asyncio.run(store.get_doc(db, "sb_leads", "claude-hot"))
    assert lead["bucket"] == "hot" and lead["score"] >= 80 and lead["classified_by"] == "claude"
    assert lead["reason"] == "AI reason" and "ai_tag" in lead["tags"]
    assert any(v["lead_id"] == "claude-hot" for v in _db_docs(db, "sb_vault"))


def test_claude_failure_falls_back_to_rules_and_records_the_error(monkeypatch):
    db = server.MemoryDatabase()

    async def boom(system, user, max_tokens=1800):
        raise RuntimeError("Claude HTTP 500: boom")

    monkeypatch.setattr(sb_llm, "llm_configured", lambda: True)
    monkeypatch.setattr(sb_llm, "complete_json", boom)
    r = asyncio.run(run_cycle(db, trigger="test-llm-down"))
    assert r["ok"], r
    assert r["stats"]["tasks"] == 21 and r["stats"]["tasks_done"] == 21 and r["stats"]["llm_calls"] == 0
    tasks = _db_docs(db, "sb_tasks")
    assert all(t["engine"] == "rules" for t in tasks)
    assert any("Claude HTTP 500" in (t.get("error") or "") for t in tasks if t["agent_id"] != "acq-3")
    assert _db_docs(db, "sb_findings") and _db_docs(db, "sb_reports")


# ---------------- scheduler ----------------

def test_scheduler_registers_the_loop_and_two_daily_brain_reports(monkeypatch):
    monkeypatch.delenv("SB_ENABLED", raising=False)
    monkeypatch.setenv("SB_CYCLE_MINUTES", "30")
    monkeypatch.setenv("SB_BRAIN_REPORT_TIMES", "08:00,20:00")
    monkeypatch.setenv("SB_TIMEZONE", "America/Los_Angeles")
    db = server.MemoryDatabase()

    async def run():
        orch.start_scheduler(db)
        try:
            assert orch.scheduler_running()
            return {j.id: (str(j.trigger), str(getattr(j.trigger, "timezone", ""))) for j in orch._scheduler.get_jobs()}
        finally:
            orch.stop_scheduler()

    jobs = asyncio.run(run())
    assert not orch.scheduler_running()
    assert set(jobs) == {"sb_cycle", "sb_brain_report_0", "sb_brain_report_1"}
    assert "0:30:00" in jobs["sb_cycle"][0] or "minutes=30" in jobs["sb_cycle"][0]
    assert "hour='8'" in jobs["sb_brain_report_0"][0] and "minute='0'" in jobs["sb_brain_report_0"][0]
    assert "hour='20'" in jobs["sb_brain_report_1"][0]
    assert "America/Los_Angeles" in jobs["sb_brain_report_0"][1]


def test_scheduler_disabled_and_double_start(monkeypatch):
    db = server.MemoryDatabase()
    monkeypatch.setenv("SB_ENABLED", "0")
    orch.start_scheduler(db)
    assert orch._scheduler is None

    monkeypatch.delenv("SB_ENABLED", raising=False)

    async def start_twice():
        orch.start_scheduler(db)
        first = orch._scheduler
        orch.start_scheduler(db)
        same = orch._scheduler is first
        n = len(orch._scheduler.get_jobs())
        orch.stop_scheduler()
        return same, n

    same, n = asyncio.run(start_twice())
    assert same and n == 3                     # one scheduler, no duplicate jobs


def test_scheduled_jobs_run_a_loop_cycle_and_a_brain_report(monkeypatch):
    monkeypatch.setenv("SB_FETCH_SITE", "0")
    db = server.MemoryDatabase()
    asyncio.run(orch._scheduled_cycle(db))
    cycles = _db_docs(db, "sb_cycles")
    assert len(cycles) == 1 and cycles[0]["status"] == "done" and cycles[0]["trigger"] == "schedule"
    assert len(_db_docs(db, "sb_tasks")) == 21
    asyncio.run(orch._scheduled_brain_report(db, "08:00"))
    brain = [r for r in _db_docs(db, "sb_reports") if r["kind"] == "brain_daily"]
    assert len(brain) == 1 and brain[0]["team"] == "brain" and "08:00" in brain[0]["title"]
