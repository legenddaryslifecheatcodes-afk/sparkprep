"""Structured reports: full department work, totals, sales outcome and a clear verdict.

A report must never hide a missing sale behind activity counts. If the cycle has no paid
payment and no lead marked won, the verdict is FAILED and the report says why.
"""
from __future__ import annotations

from . import store
from .org import TEAMS

TEAM_ORDER = ["marketing", "promotions", "leads", "sales", "acquisitions"]
TEAM_LABELS = {
    "marketing": "Marketing",
    "promotions": "Promotions",
    "leads": "Leads",
    "sales": "Sales",
    "acquisitions": "Acquisitions",
}


def _num(value, default=0):
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default


def _money(value) -> float:
    try:
        return round(float(value or 0), 2)
    except (TypeError, ValueError):
        return 0.0


async def build_report_data(db, cycle_id: str, metrics: dict | None = None) -> dict:
    """Build department-by-department detail and totals from stored cycle rows."""
    if metrics is None:
        from .core import collect_metrics
        metrics = await collect_metrics(db)
    cycle_id = cycle_id or ""
    tasks = await store.all_docs(db, "sb_tasks")
    findings = await store.all_docs(db, "sb_findings")
    recs = await store.all_docs(db, "sb_recommendations")
    strategies = await store.all_docs(db, "sb_strategies")
    handoffs = await store.all_docs(db, "sb_handoffs")
    content = await store.all_docs(db, "sb_public_content")
    if cycle_id:
        tasks = [x for x in tasks if x.get("cycle_id") == cycle_id]
        findings = [x for x in findings if x.get("cycle_id") == cycle_id]
        recs = [x for x in recs if x.get("cycle_id") == cycle_id]
        strategies = [x for x in strategies if x.get("cycle_id") == cycle_id]
        handoffs = [x for x in handoffs if x.get("cycle_id") == cycle_id]
        content = [x for x in content if x.get("cycle_id") == cycle_id]
    else:
        tasks, findings, recs, strategies, handoffs, content = [], [], [], [], [], []

    by_key = lambda x: (x.get("created_at") or "", x.get("id") or "")
    tasks.sort(key=by_key)
    findings.sort(key=by_key)
    recs.sort(key=lambda x: (-_num(x.get("priority"), 3), by_key(x)))
    strategies.sort(key=by_key)
    handoffs.sort(key=by_key)
    content.sort(key=by_key)

    departments: dict[str, dict] = {}
    for team in TEAM_ORDER:
        dt = [t for t in tasks if t.get("team") == team]
        df = [f for f in findings if f.get("team") == team]
        dr = [r for r in recs if r.get("team") == team]
        ds = [s for s in strategies if s.get("team") == team]
        dh = [h for h in handoffs if h.get("from_team") == team]
        dc = [c for c in content if c.get("team") == team]
        departments[team] = {
            "team": team,
            "label": TEAM_LABELS.get(team, team.title()),
            "agents": [
                {
                    "agent_id": t.get("agent_id"),
                    "name": t.get("agent_name") or t.get("agent_id") or "",
                    "status": t.get("status") or "",
                    "engine": t.get("engine") or "",
                    "model": t.get("model") or "",
                    "summary": t.get("summary") or "",
                    "error": t.get("error") or "",
                }
                for t in dt
            ],
            "findings": [
                {
                    "agent_id": f.get("agent_id") or "",
                    "title": f.get("title") or "",
                    "detail": f.get("detail") or "",
                    "confidence": f.get("confidence"),
                }
                for f in df
            ],
            "recommendations": [
                {
                    "agent_id": r.get("agent_id") or "",
                    "title": r.get("title") or "",
                    "detail": r.get("detail") or "",
                    "priority": _num(r.get("priority"), 3),
                }
                for r in dr
            ],
            "strategies": [
                {
                    "agent_id": s.get("agent_id") or "",
                    "title": s.get("title") or "",
                    "body": s.get("body") or "",
                    "calendar": s.get("calendar") if isinstance(s.get("calendar"), list) else [],
                }
                for s in ds
            ],
            "handoffs": [
                {
                    "to_team": h.get("to_team") or "",
                    "summary": h.get("summary") or "",
                }
                for h in dh
            ],
            "public_content": [
                {
                    "channel": c.get("channel") or "",
                    "format": c.get("format") or "",
                    "title": c.get("title") or "",
                    "when": c.get("when") or "",
                }
                for c in dc
            ],
        }

    lead_metrics = metrics.get("leads") or {}
    by_status = lead_metrics.get("by_status") or {}
    by_bucket = lead_metrics.get("by_bucket") or {}
    rev = metrics.get("revenue") or {}
    outreach_metrics = metrics.get("outreach") or {}
    outreach = await store.all_docs(db, "sb_outreach")
    drafted = sum(1 for o in outreach if o.get("status") == "draft")
    sent = sum(1 for o in outreach if o.get("status") == "sent")
    failed_send = sum(1 for o in outreach if o.get("status") == "failed")
    if outreach_metrics:
        drafted = _num(outreach_metrics.get("drafted"), drafted)
        sent = _num(outreach_metrics.get("sent"), sent)
        failed_send = _num(outreach_metrics.get("failed"), failed_send)

    tasks_done = sum(1 for t in tasks if t.get("status") == "done")
    tasks_failed = sum(1 for t in tasks if t.get("status") == "failed")
    won = _num(by_status.get("won"))
    lost = _num(by_status.get("lost"))
    contacted = _num(by_status.get("contacted"))
    in_sales = _num(by_status.get("in_sales"))
    paid = _num(rev.get("paid_count"))
    revenue = _money(rev.get("total_dollars"))
    sale_made = won > 0 or paid > 0

    if sale_made:
        if won and paid:
            sale_summary = f"Sale made: {won} won lead(s) and {paid} paid payment(s), ${revenue:.2f} revenue."
        elif paid:
            sale_summary = f"Sale made: {paid} paid payment(s), ${revenue:.2f} revenue. No lead is marked won yet."
        else:
            sale_summary = f"Lead outcome recorded: {won} won lead(s), but no paid payment is recorded yet."
        label = "SALE MADE"
        verdict = "SOLD"
    else:
        sale_summary = (
            f"NO SALES: 0 won leads, 0 paid payments, ${revenue:.2f} revenue. "
            f"{in_sales} lead(s) are in sales and {sent} sales email(s) were sent. "
            "The team failed to gain productivity this cycle."
        )
        label = "NO SALES - TEAM FAILED PRODUCTIVITY"
        verdict = "FAILED"

    sales_outcome = {
        "goal": "Make a sale",
        "sale_made": sale_made,
        "verdict": verdict,
        "label": label,
        "summary": sale_summary,
        "revenue_dollars": revenue,
        "paid_payments": paid,
        "won_leads": won,
        "lost_leads": lost,
        "contacted_leads": contacted,
        "in_sales_leads": in_sales,
        "outreach_drafted": drafted,
        "outreach_sent": sent,
        "outreach_failed": failed_send,
    }

    failures: list[str] = []
    if not sale_made:
        failures.append(
            f"NO SALES: 0 won leads and 0 paid payments. Total revenue is ${revenue:.2f}. "
            "The team failed to gain productivity."
        )
        if in_sales and sent == 0:
            failures.append(
                f"NO HUMAN CONTACT: {in_sales} lead(s) are waiting in sales and 0 sales emails were sent. "
                "Leads are labeled, but nobody contacted them."
            )
        elif sent > 0:
            failures.append(
                f"CONTACT MADE, NO SALE YET: {sent} human-reviewed email(s) sent, but 0 leads are marked won."
            )
    if tasks_failed:
        failures.append(f"{tasks_failed} agent task(s) failed in this cycle. Open the department list to see the errors.")
    if failed_send:
        failures.append(f"{failed_send} sales email send failed. Open Sales outreach to see the error.")
    if not failures:
        failures.append("No business failure recorded: a sale exists in the database for this report.")

    totals = {
        "departments": {team: {
            "agents": len(departments[team]["agents"]),
            "findings": len(departments[team]["findings"]),
            "recommendations": len(departments[team]["recommendations"]),
            "strategies": len(departments[team]["strategies"]),
            "handoffs": len(departments[team]["handoffs"]),
            "public_content": len(departments[team]["public_content"]),
        } for team in TEAM_ORDER},
        "tasks": {"total": len(tasks), "done": tasks_done, "failed": tasks_failed},
        "findings": len(findings),
        "recommendations": len(recs),
        "strategies": len(strategies),
        "handoffs": len(handoffs),
        "public_content": len(content),
        "leads": {
            "total": _num(lead_metrics.get("total")),
            "hot": _num(by_bucket.get("hot")),
            "warm": _num(by_bucket.get("warm")),
            "cold": _num(by_bucket.get("cold")),
            "nurture": _num(by_bucket.get("nurture")),
            "unclassified": _num(by_bucket.get("unclassified")),
            "vault": _num(lead_metrics.get("vault")),
            "by_status": {k: _num(v) for k, v in by_status.items()},
        },
        "revenue": rev,
        "outreach": {
            "drafted": drafted,
            "sent": sent,
            "failed": failed_send,
            "total": len(outreach),
        },
    }

    return {
        "departments": departments,
        "totals": totals,
        "sales_outcome": sales_outcome,
        "business_failures": failures,
    }


def attach_report_data(report: dict, data: dict) -> dict:
    """Add structured detail to a report and never let it hide a failed sales goal."""
    out = dict(report or {})
    out["departments"] = data["departments"]
    out["totals"] = data["totals"]
    out["sales_outcome"] = data["sales_outcome"]
    out["business_failures"] = data["business_failures"]
    status_lines = {}
    for team in TEAM_ORDER:
        d = data["departments"][team]
        status_lines[team] = (
            f"{len(d['agents'])} agent(s), {len(d['findings'])} finding(s), "
            f"{len(d['recommendations'])} recommendation(s), {len(d['strategies'])} strategy(ies), "
            f"{len(d['handoffs'])} handoff(s), {len(d['public_content'])} public item(s)"
        )
    out["department_status"] = status_lines

    failures = list(data["business_failures"])
    for item in out.get("what_failed") or []:
        text = str(item or "").strip()
        low = text.lower()
        if not text or text in failures:
            continue
        if "no clear failure" in low or "no failure" in low or "no failed" in low or "nothing failed" in low:
            continue
        failures.append(text)
    out["what_failed"] = failures or ["No business failure recorded."]

    so = data["sales_outcome"]
    summary = str(out.get("summary") or "").strip()
    if so["label"] not in summary:
        out["summary"] = f"{so['label']}: {summary}" if summary else so["summary"]
    out["verdict"] = so["label"]
    out["verdict_failed"] = not so["sale_made"]
    return out
