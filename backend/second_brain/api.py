"""HTTP routes for the Second Brain, mounted under /api/second-brain.

Auth:
  - Upper management: normal admin login (JWT cookie or Bearer token, same as the site).
  - An agent: header X-Agent-Key: <agent api key>.
Rules are enforced here on the server: each agent reads only its department, and the Lead Vault
is refused (and written to the audit log) for every agent outside Leads / Acquisitions Manager / Second Brain.
"""
from __future__ import annotations

import asyncio
import secrets

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

import traffic as _traffic

from . import llm, orchestrator, store
from .dashboard import DASHBOARD_HTML
from .leads import can_update_lead_status, can_view_leads, can_view_vault
from .org import CRM_STAGES, TEAMS, TEAM_SIZE, EMPTY_POSITION_COUNT, FILLED_POSITION_COUNT
from .reporting import attach_overseer_view

_BG_TASKS: set = set()


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _BG_TASKS.add(task)
    task.add_done_callback(_BG_TASKS.discard)


def build_router(db, get_current_user, is_admin_user) -> APIRouter:
    router = APIRouter(prefix="/second-brain", tags=["second-brain"])

    async def actor(request: Request) -> dict:
        key = request.headers.get("x-agent-key") or ""
        if key:
            for a in await store.all_docs(db, "sb_agents"):
                if a.get("status") != "active" or not str(a.get("api_key") or ""):
                    continue
                if secrets.compare_digest(str(a.get("api_key") or ""), key):
                    c = {"kind": "agent", "id": a["id"], "team": a["team"], "level": a["level"], "name": a.get("name")}
                    # The Second Brain overseer is read-only: it observes and reports, never changes data.
                    if a.get("id") == "brain" and request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
                        await store.audit(db, c, "brain_write_blocked", request.url.path, False, "Second Brain is a read-only observer")
                        raise HTTPException(403, "Second Brain is a read-only observer. It cannot change numbers or records.")
                    return c
            raise HTTPException(401, "Invalid agent key")
        try:
            user = await get_current_user(request)
        except HTTPException:
            raise HTTPException(401, "Admin login or X-Agent-Key header required")
        if not is_admin_user(user):
            raise HTTPException(403, "Admin only")
        return {"kind": "admin", "id": "admin", "team": None, "level": "owner", "name": "Upper management", "email": user.get("email")}

    def _privileged(c: dict) -> bool:
        return c.get("kind") == "admin" or c.get("id") == "brain" or c.get("team") == "acquisitions"

    def _sees_team(c: dict, team: str | None) -> bool:
        if _privileged(c):
            return True
        if c.get("team") == "leads":
            return team in ("leads", "acquisitions")
        return team == c.get("team")

    async def _team_scope(c: dict, team: str | None) -> str | None:
        if team is not None and team not in TEAMS:
            raise HTTPException(400, f"team must be one of {TEAMS}")
        if _privileged(c):
            return team
        allowed = ("leads", "acquisitions") if c.get("team") == "leads" else (c.get("team"),)
        if team is None:
            return None if c.get("team") == "leads" else c.get("team")
        if team not in allowed:
            await store.audit(db, c, "read_other_department", f"team={team}", False, "department isolation")
            raise HTTPException(403, "Your department cannot read another department's data.")
        return team

    def _require_admin(c: dict) -> None:
        if c.get("kind") != "admin":
            raise HTTPException(403, "Upper management only")

    # ---------------- overview ----------------

    @router.get("/overview")
    async def overview(c: dict = Depends(actor)):
        metrics = await orchestrator.collect_metrics(db)
        agents = await store.all_docs(db, "sb_agents")
        cycles = sorted(await store.all_docs(db, "sb_cycles"), key=lambda x: x.get("started_at") or "", reverse=True)
        tasks = sorted(await store.all_docs(db, "sb_tasks"), key=lambda x: x.get("started_at") or "", reverse=True)
        reports = sorted(await store.all_docs(db, "sb_reports"), key=lambda x: x.get("created_at") or "", reverse=True)
        visible_agents = [a for a in agents if _sees_team(c, a.get("team")) or a.get("id") == "brain"]
        visible_tasks = [t for t in tasks if _sees_team(c, t.get("team")) or t.get("agent_id") == "brain" or c.get("kind") == "admin"]
        public_content = sorted(await store.all_docs(db, "sb_public_content"), key=lambda x: x.get("created_at") or "", reverse=True)
        latest_cycle_id = cycles[0].get("id") if cycles else None
        latest_content = [x for x in public_content if x.get("cycle_id") == latest_cycle_id] if latest_cycle_id else public_content
        can_see_content = _privileged(c) or c.get("team") in ("promotions", "sales")
        vault_ok = can_view_vault(c)
        return {
            "ok": True,
            "team_size": sum(1 for a in agents if a.get("id") != "brain"),
            "positions": {"total": TEAM_SIZE, "filled": FILLED_POSITION_COUNT, "empty": EMPTY_POSITION_COUNT},
            "viewer": {"kind": c.get("kind"), "id": c.get("id"), "team": c.get("team"), "name": c.get("name")},
            "running": orchestrator.is_running(),
            "scheduler_running": orchestrator.scheduler_running(),
            "loop_status": "disabled_empty_positions",
            "model_in_use": False,
            "llm_configured": llm.llm_configured(),
            "llm_provider": llm.active_provider(),
            "latest_public_content": latest_content[:40] if can_see_content else [],
            "metrics": metrics,
            "agents": [{"id": a.get("id"), "name": a.get("name"), "title": a.get("title"), "team": a.get("team"),
                        "level": a.get("level"), "reports_to": a.get("reports_to"), "status": a.get("status")}
                       for a in visible_agents],
            "latest_cycles": cycles[:5],
            "recent_tasks": visible_tasks[:30],
            "latest_reports": [_report_card(r) for r in reports[:6]],
            "vault_access": vault_ok,
            "vault_count": metrics["leads"]["vault"] if vault_ok else None,
        }

    # ---------------- agents (upper management) ----------------

    @router.get("/agents")
    async def list_agents(c: dict = Depends(actor)):
        _require_admin(c)
        agents = await store.all_docs(db, "sb_agents")
        return {"ok": True, "team_size": TEAM_SIZE, "agents": agents}

    @router.post("/agents/{agent_id}/rotate-key")
    async def rotate_key(agent_id: str, c: dict = Depends(actor)):
        _require_admin(c)
        doc = await store.get_doc(db, "sb_agents", agent_id)
        if not doc:
            raise HTTPException(404, "Position not found")
        if doc.get("status") != "active":
            raise HTTPException(403, "This LSF position is empty. It has no agent and no key.")
        new_key = "sba_" + secrets.token_hex(24)
        await db.sb_agents.update_one({"id": agent_id}, {"$set": {"api_key": new_key, "updated_at": store.now_iso()}})
        await store.audit(db, c, "rotate_agent_key", agent_id, True)
        return {"ok": True, "id": agent_id, "api_key": new_key}

    # ---------------- cycles ----------------

    @router.get("/cycles")
    async def list_cycles(limit: int = 20, c: dict = Depends(actor)):
        cycles = sorted(await store.all_docs(db, "sb_cycles"), key=lambda x: x.get("started_at") or "", reverse=True)
        return {"ok": True, "running": orchestrator.is_running(), "cycles": cycles[:max(1, min(100, limit))]}

    @router.post("/cycle/run")
    async def run_cycle_now(c: dict = Depends(actor)):
        _require_admin(c)
        await store.audit(db, c, "run_cycle_blocked", "manual", False, "All LSF positions are empty")
        return {"ok": False, "started": False, "reason": orchestrator.EMPTY_REASON}

    @router.post("/brain-report")
    async def brain_report_now(label: str = "manual", c: dict = Depends(actor)):
        _require_admin(c)
        await store.audit(db, c, "brain_report_blocked", label, False, "Second Brain overseer is empty and not built")
        return {"ok": False, "started": False, "reason": "The Second Brain overseer is empty and not built. No report was written."}

    # ---------------- department data ----------------

    @router.get("/findings")
    async def list_findings(team: str | None = None, cycle_id: str | None = None, limit: int = 100, c: dict = Depends(actor)):
        scope = await _team_scope(c, team)
        rows = await store.all_docs(db, "sb_findings")
        rows = [r for r in rows if (scope is None or r.get("team") == scope) and (cycle_id is None or r.get("cycle_id") == cycle_id)]
        rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return {"ok": True, "findings": rows[:max(1, min(500, limit))]}

    @router.get("/recommendations")
    async def list_recommendations(team: str | None = None, cycle_id: str | None = None, limit: int = 100, c: dict = Depends(actor)):
        scope = await _team_scope(c, team)
        rows = await store.all_docs(db, "sb_recommendations")
        rows = [r for r in rows if (scope is None or r.get("team") == scope) and (cycle_id is None or r.get("cycle_id") == cycle_id)]
        rows.sort(key=lambda r: (-int(r.get("priority") or 3), r.get("created_at") or ""))
        return {"ok": True, "recommendations": rows[:max(1, min(500, limit))]}

    @router.get("/strategies")
    async def list_strategies(team: str | None = None, cycle_id: str | None = None, limit: int = 50, c: dict = Depends(actor)):
        scope = await _team_scope(c, team)
        rows = await store.all_docs(db, "sb_strategies")
        rows = [r for r in rows if (scope is None or r.get("team") == scope) and (cycle_id is None or r.get("cycle_id") == cycle_id)]
        rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return {"ok": True, "strategies": rows[:max(1, min(200, limit))]}

    @router.get("/public-content")
    async def list_public_content(cycle_id: str | None = None, channel: str | None = None, limit: int = 100, c: dict = Depends(actor)):
        if not (_privileged(c) or c.get("team") in ("promotions", "sales")):
            await store.audit(db, c, "read_public_content", "public_content", False, "department isolation")
            raise HTTPException(403, "Public content is for Promotions, Sales, Acquisitions and upper management.")
        rows = await store.all_docs(db, "sb_public_content")
        if cycle_id:
            rows = [r for r in rows if r.get("cycle_id") == cycle_id]
        if channel:
            rows = [r for r in rows if r.get("channel") == channel.strip().lower()]
        rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return {"ok": True, "public_content": rows[:max(1, min(500, limit))]}

    @router.get("/reports")
    async def list_reports(kind: str | None = None, limit: int = 20, c: dict = Depends(actor)):
        if not _privileged(c):
            await store.audit(db, c, "read_all_reports", "reports", False, "department isolation")
            raise HTTPException(403, "Reports are for Acquisitions and upper management.")
        rows = await store.all_docs(db, "sb_reports")
        if kind:
            rows = [r for r in rows if r.get("kind") == kind]
        rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return {"ok": True, "reports": [_report_card(r) for r in rows[:max(1, min(100, limit))]]}

    @router.get("/handoffs")
    async def list_handoffs(cycle_id: str | None = None, limit: int = 50, c: dict = Depends(actor)):
        if not _privileged(c):
            await store.audit(db, c, "read_handoffs", "handoffs", False, "department isolation")
            raise HTTPException(403, "Handoffs are for Acquisitions and upper management.")
        rows = await store.all_docs(db, "sb_handoffs")
        if cycle_id:
            rows = [r for r in rows if r.get("cycle_id") == cycle_id]
        rows.sort(key=lambda r: r.get("created_at") or "", reverse=True)
        return {"ok": True, "handoffs": rows[:max(1, min(200, limit))]}

    # ---------------- leads and the Lead Vault ----------------

    @router.get("/leads")
    async def list_leads(bucket: str | None = None, status: str | None = None, limit: int = 200, c: dict = Depends(actor)):
        if not can_view_leads(c):
            await store.audit(db, c, "read_leads", "leads", False, "department isolation")
            raise HTTPException(403, "Leads are for Sales, Acquisitions, Leads and upper management.")
        rows = [r for r in await store.all_docs(db, "sb_leads") if not _traffic.is_test_lead(r)]
        if c.get("kind") == "agent" and c.get("team") == "sales" and c.get("id") != "brain":
            # Sales works the queue handed over by Leads: qualified + vaulted (hottest first) and everything after.
            queue_ids: set = set()
            handoffs = await store.all_docs(db, "sb_handoffs", from_team="leads", to_team="sales")
            handoffs.sort(key=lambda h: h.get("created_at") or "", reverse=True)
            for h in handoffs:
                for q in ((h.get("payload") or {}).get("queue") or []):
                    if isinstance(q, dict) and q.get("lead_id"):
                        queue_ids.add(q["lead_id"])
                if queue_ids:
                    break
            rows = [r for r in rows if r.get("id") in queue_ids
                    or r.get("status") in ("in_sales", "contacted", "won", "lost")
                    or r.get("assigned_to") in ("sls-mgr", "sls-1", "sls-2", "sls-3")]
        if bucket:
            rows = [r for r in rows if r.get("bucket") == bucket]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        rows.sort(key=lambda r: (-int(r.get("score") or 0), r.get("created_at") or ""))
        return {"ok": True, "leads": rows[:max(1, min(500, limit))]}

    @router.post("/leads/{lead_id}/status")
    async def update_lead_status(lead_id: str, payload: dict, c: dict = Depends(actor)):
        if not can_update_lead_status(c):
            await store.audit(db, c, "update_lead_status", lead_id, False, "not allowed to move leads")
            raise HTTPException(403, "Only the Sales Manager, the Leads sub-division and upper management can move a lead.")
        new_status = str((payload or {}).get("status") or "")
        if new_status not in CRM_STAGES:
            raise HTTPException(400, f"status must be one of {CRM_STAGES}")
        lead = await store.get_doc(db, "sb_leads", lead_id)
        if not lead:
            raise HTTPException(404, "Lead not found")
        await db.sb_leads.update_one({"id": lead_id}, {"$set": {"status": new_status, "updated_at": store.now_iso()}})
        if c.get("id") == "sls-mgr":
            await db.sb_leads.update_one({"id": lead_id}, {"$set": {"assigned_to": "sls-mgr"}})
        await db.sb_lead_events.insert_one({
            "id": store.new_id(), "cycle_id": lead.get("classified_cycle") or "", "lead_id": lead_id, "agent_id": c.get("id"),
            "type": f"status:{new_status}", "detail": f"{lead.get('status')} -> {new_status}", "created_at": store.now_iso(),
        })
        return {"ok": True, "id": lead_id, "status": new_status}

    # ---------------- human-reviewed sales outreach ----------------

    @router.get("/outreach")
    async def list_outreach(limit: int = 100, c: dict = Depends(actor)):
        if not (_privileged(c) or c.get("team") == "sales"):
            await store.audit(db, c, "read_outreach", "outreach", False, "department isolation")
            raise HTTPException(403, "Sales outreach is for Sales, Acquisitions and upper management.")
        rows = sorted(await store.all_docs(db, "sb_outreach"), key=lambda x: x.get("created_at") or "", reverse=True)
        leads = {l.get("id"): l for l in await store.all_docs(db, "sb_leads")}
        out = []
        for o in rows[:max(1, min(300, limit))]:
            lead = leads.get(o.get("lead_id")) or {}
            out.append({
                **o,
                "lead_status": lead.get("status") or "",
                "score": lead.get("score"),
                "bucket": lead.get("bucket") or "",
                "interest": lead.get("interest") or "",
                "company": lead.get("company") or "",
                "lead_name": lead.get("name") or o.get("name") or "",
            })
        return {"ok": True, "outreach": out}

    @router.post("/outreach/{outreach_id}/send")
    async def send_outreach(outreach_id: str, payload: dict = Body(default={}), c: dict = Depends(actor)):
        _require_admin(c)
        doc = await store.get_doc(db, "sb_outreach", outreach_id)
        if not doc:
            raise HTTPException(404, "Outreach draft not found.")
        if doc.get("status") == "sent":
            return {"ok": True, "id": outreach_id, "status": "sent", "already_sent": True}
        subject = str((payload or {}).get("subject") or doc.get("subject") or "").strip()[:200]
        body = str((payload or {}).get("body") or doc.get("body") or "").strip()[:6000]
        if not subject or not body:
            raise HTTPException(400, "Subject and email body are required.")
        to_email = str(doc.get("email") or "").strip()
        try:
            from password_reset import send_email
        except Exception as exc:
            raise HTTPException(503, f"Email sender is not available: {str(exc)[:120]}")
        ok, err = await send_email(db, to_email, subject, body)
        now = store.now_iso()
        if not ok:
            await db.sb_outreach.update_one({"id": outreach_id}, {"$set": {
                "status": "failed", "error": str(err or "Email send failed.")[:300], "updated_at": now}})
            await store.audit(db, c, "send_outreach", outreach_id, False, str(err or "send failed")[:200])
            raise HTTPException(502, str(err or "Email send failed."))
        await db.sb_outreach.update_one({"id": outreach_id}, {"$set": {
            "status": "sent", "subject": subject, "body": body, "sent_at": now,
            "sent_by": c.get("id") or "admin", "error": "", "updated_at": now}})
        lead_id = doc.get("lead_id")
        if lead_id:
            lead = await store.get_doc(db, "sb_leads", lead_id)
            if lead and lead.get("status") not in ("won", "lost"):
                await db.sb_leads.update_one({"id": lead_id}, {"$set": {
                    "status": "contacted", "assigned_to": "sls-mgr", "updated_at": now}})
            await db.sb_lead_events.insert_one({
                "id": store.new_id(), "cycle_id": doc.get("cycle_id") or "", "lead_id": lead_id,
                "agent_id": c.get("id") or "admin", "type": "outreach_sent",
                "detail": "Owner-approved sales email sent from the Second Brain dashboard.",
                "created_at": now,
            })
        await store.audit(db, c, "send_outreach", outreach_id, True, f"to {to_email}"[:200])
        return {"ok": True, "id": outreach_id, "status": "sent"}

    @router.get("/vault")
    async def vault(c: dict = Depends(actor)):
        if not can_view_vault(c):
            await store.audit(db, c, "read_vault", "lead_vault", False, "restricted area")
            raise HTTPException(403, "The Lead Vault is restricted to the Leads department, the Acquisitions Manager, the Second Brain and upper management.")
        all_leads = await store.all_docs(db, "sb_leads")
        test_lead_ids = {l.get("id") for l in all_leads if _traffic.is_test_lead(l)}
        entries = sorted([v for v in await store.all_docs(db, "sb_vault")
                          if v.get("lead_id") not in test_lead_ids and not _traffic.is_test_lead(v)],
                         key=lambda v: (-int(v.get("score") or 0), v.get("created_at") or ""))
        leads = {l.get("id"): l for l in all_leads if not _traffic.is_test_lead(l)}
        out = []
        for v in entries:
            lead = leads.get(v.get("lead_id")) or {}
            out.append({
                "vault_id": v.get("id"), "lead_id": v.get("lead_id"), "email": lead.get("email") or v.get("email"),
                "name": lead.get("name") or v.get("name") or "", "company": lead.get("company") or "",
                "score": v.get("score"), "bucket": v.get("bucket") or lead.get("bucket"),
                "tags": v.get("tags") or [], "reason": v.get("reason"),
                "next_action": v.get("next_action"), "status": lead.get("status"), "status_lead": lead.get("status"),
                "source": lead.get("source"), "signals": lead.get("signals") or {},
                "created_at": v.get("created_at"),
            })
        await store.audit(db, c, "read_vault", "lead_vault", True)
        return {"ok": True, "count": len(out), "vault": out}

    # ---------------- audit log (upper management) ----------------

    @router.get("/audit")
    async def audit_log(limit: int = 200, denied_only: bool = False, c: dict = Depends(actor)):
        _require_admin(c)
        rows = sorted(await store.all_docs(db, "sb_audit"), key=lambda r: r.get("created_at") or "", reverse=True)
        if denied_only:
            rows = [r for r in rows if not r.get("allowed")]
        return {"ok": True, "audit": rows[:max(1, min(1000, limit))]}

    # ---------------- admin dashboard page ----------------

    @router.get("/dashboard", response_class=HTMLResponse)
    async def dashboard(request: Request):
        c = await actor(request)
        _require_admin(c)      # upper management only (admin login cookie or Bearer token)
        return HTMLResponse(DASHBOARD_HTML)

    return router


def _report_card(r: dict) -> dict:
    body = r.get("body") if isinstance(r.get("body"), dict) else {"summary": str(r.get("body") or "")}
    if isinstance(body, dict) and all(k in body for k in ("departments", "totals", "sales_outcome")):
        try:
            body = attach_overseer_view(body, body)
        except Exception:
            pass
    return {"id": r.get("id"), "kind": r.get("kind"), "team": r.get("team"), "title": r.get("title"),
            "cycle_id": r.get("cycle_id"), "engine": r.get("engine"), "created_at": r.get("created_at"),
            "body": body}
