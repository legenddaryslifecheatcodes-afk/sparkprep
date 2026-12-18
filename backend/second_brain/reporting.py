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

    social_posts = await store.all_docs(db, "sb_social_posts")
    social_counts = {k: sum(1 for p in social_posts if p.get("status") == k)
                     for k in ("published", "failed", "needs_approval", "ready", "not_connected", "held", "queued")}
    social_configured = False
    try:
        from . import meta as _meta, uploadpost as _uploadpost
        from .social import get_settings as _social_settings, public_settings as _social_public
        _ss = await _social_settings(db)
        _ms = await _meta.public_status(db)
        _up = await _uploadpost.public_status(db)
        social_configured = bool(_social_public(_ss, _ms, _up).get("configured"))
    except Exception:
        social_configured = False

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
        "social": {
            **social_counts,
            "total": len(social_posts),
            "configured": social_configured,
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


def build_overseer_view(data: dict) -> dict:
    """Read-only observer view: evidence, errors/concerns and recommended recourse."""
    so = data["sales_outcome"]
    totals = data["totals"]
    departments = data["departments"]
    lead_totals = totals.get("leads") or {}
    outreach = totals.get("outreach") or {}
    agent_errors: list[str] = []
    for team in TEAM_ORDER:
        for a in departments[team]["agents"]:
            if a.get("error"):
                agent_errors.append(f"{team}/{a.get('agent_id') or '?'}: {str(a.get('error'))[:180]}")
    errors: list[dict] = []
    if agent_errors:
        errors.append({
            "kind": "error",
            "title": f"{len(agent_errors)} agent task error(s)",
            "detail": "; ".join(agent_errors[:6]) + (" ..." if len(agent_errors) > 6 else ""),
        })
    if so.get("outreach_failed"):
        errors.append({
            "kind": "error",
            "title": f"{so['outreach_failed']} sales email send failure(s)",
            "detail": "Open Sales outreach to see the send error and retry.",
        })
    social = totals.get("social") or {}
    social_published = int(social.get("published") or 0)
    social_failed = int(social.get("failed") or 0)
    social_needs = int(social.get("needs_approval") or 0)
    social_not_connected = int(social.get("not_connected") or 0)
    social_ready = int(social.get("ready") or 0)
    if social_failed:
        errors.append({
            "kind": "error",
            "title": f"{social_failed} LSF social post(s) failed",
            "detail": "Open LSF Social to see the publisher error and retry after the connection is fixed.",
        })

    concerns: list[dict] = []
    if not so.get("sale_made"):
        concerns.append({"kind": "failure", "title": "Sales goal failed", "detail": so.get("summary") or "No sale recorded."})
    if so.get("in_sales_leads") and not so.get("outreach_sent"):
        concerns.append({
            "kind": "concern",
            "title": "Leads wait with no human contact",
            "detail": f"{so['in_sales_leads']} lead(s) are in sales, but 0 sales emails are recorded as sent.",
        })
    marks = int(so.get("contacted_leads") or 0) + int(so.get("won_leads") or 0)
    sent = int(so.get("outreach_sent") or 0)
    if marks > sent:
        concerns.append({
            "kind": "concern",
            "title": "Contact or won marks exceed sent emails",
            "detail": f"{marks} lead(s) are marked contacted or won, but only {sent} sales email(s) are recorded as sent. Confirm how each lead was contacted.",
        })
    if int(so.get("won_leads") or 0) and not int(so.get("paid_payments") or 0):
        concerns.append({
            "kind": "concern",
            "title": "Won lead has no paid payment record",
            "detail": f"{so['won_leads']} lead(s) are marked won, but the database has 0 paid payments. Reconcile the outcome before counting revenue.",
        })
    if int(lead_totals.get("unclassified") or 0):
        concerns.append({
            "kind": "concern",
            "title": "Unclassified leads",
            "detail": f"{lead_totals['unclassified']} lead(s) are still unclassified.",
        })
    for team in TEAM_ORDER:
        d = departments[team]
        if not d["agents"]:
            concerns.append({"kind": "concern", "title": f"{d['label']} produced no agent task", "detail": "No agent task was recorded for this department."})
        if not d["findings"] and not d["strategies"]:
            concerns.append({"kind": "concern", "title": f"{d['label']} produced no findings or strategy", "detail": "The department gave no evidence-based output in this cycle."})
    if not departments["sales"]["strategies"]:
        concerns.append({"kind": "concern", "title": "Sales has no strategy", "detail": "Sales must record a strategy before it can work the queue."})
    if social_needs:
        concerns.append({
            "kind": "concern",
            "title": f"{social_needs} LSF social post(s) need approval",
            "detail": "These posts do not pass the SparkPrep brand policy and do not match an active meeting approval.",
        })
    if int(totals.get("public_content") or 0) and not social_published:
        if not social.get("configured"):
            concerns.append({
                "kind": "concern",
                "title": "LSF social publisher not connected",
                "detail": f"{totals['public_content']} public item(s) are ready, but no social publisher is connected and 0 LSF social posts were sent.",
            })
        else:
            concerns.append({
                "kind": "concern",
                "title": "Content is ready but not published",
                "detail": f"{totals['public_content']} public item(s) are ready. LSF has 0 published social posts; {social_ready} approved post(s) wait, {social_not_connected} are not connected and {social_needs} need approval.",
            })

    recourse: list[str] = []
    if so.get("in_sales_leads") and not sent:
        recourse.append(f"Owner: open Sales outreach, review the {outreach.get('drafted', 0)} drafted email(s), edit if needed, and click Send. Then record contacted, won or lost.")
    elif so.get("in_sales_leads") and not so.get("sale_made"):
        recourse.append("Sales: follow up with contacted leads and ask for the sale. Owner: record the real outcome and payment.")
    if marks > sent:
        recourse.append("Owner/Sales: confirm every contacted or won lead and record the email or contact method. Correct any status that has no evidence.")
    if int(so.get("won_leads") or 0) and not int(so.get("paid_payments") or 0):
        recourse.append("Acquisitions: reconcile won leads with payment records before reporting revenue.")
    if int(lead_totals.get("unclassified") or 0):
        recourse.append(f"Leads: classify the {lead_totals['unclassified']} unclassified lead(s) and place hot leads in the Lead Vault.")
    if int(totals.get("public_content") or 0) and not social_published:
        if not social.get("configured"):
            recourse.append("Owner: connect the LSF social channels once in LSF Social settings. Connect the Facebook Page, Instagram, TikTok, X, YouTube and LinkedIn accounts with Upload-Post (no developer apps for Facebook and Instagram), or connect the Facebook Page and Instagram directly with your own Meta app, or use a publishing webhook for other channels. After that, brand-safe and meeting-approved posts publish without per-post sign-off.")
        elif social_needs:
            recourse.append(f"Owner/Promotions: add a meeting approval for the {social_needs} post(s) that need approval, or approve them in LSF Social.")
        elif social_ready:
            recourse.append(f"Owner/Promotions: click Publish ready posts now for the {social_ready} approved post(s), or turn on auto-post.")
        elif social_not_connected:
            recourse.append("Owner: connect the LSF social publisher, then click Publish ready posts now.")
        elif social_failed:
            recourse.append("Owner: check the Upload-Post or Meta connection or the LSF social webhook, then retry the failed posts in LSF Social.")
    elif social_published:
        recourse.append(f"LSF social: {social_published} post(s) are published on the LSF channels. Keep the brand and meeting approvals current.")
    if agent_errors:
        recourse.append("Operations: review the agent task errors listed above and fix the root cause. Do not hide fallback errors.")
    if so.get("outreach_failed"):
        recourse.append("Owner/Sales: retry failed sales emails from Sales outreach and check the mail sender settings.")
    if not so.get("sale_made"):
        recourse.append("Owner and Sales: the team failed productivity until a sale is recorded. Focus on the hottest leads and one clear offer.")
    if not recourse:
        recourse.append("No recourse needed right now. Keep watching sales and agent errors.")

    return {
        "role": "Second Brain is a read-only overseer. It observes all departments, analyzes evidence, reports errors and concerns, and recommends recourse.",
        "can_change_data": False,
        "changed_anything": False,
        "observer_note": "No numbers, leads, statuses, sales, payments, prices, content or department records were changed by the overseer.",
        "observed_at": store.now_iso(),
        "observed_cycle": so.get("verdict"),
        "errors_and_concerns": errors + concerns,
        "recommended_recourse": recourse,
        "viewpoint": so.get("summary") or "",
    }


def attach_overseer_view(report: dict, data: dict) -> dict:
    out = dict(report or {})
    out["overseer"] = build_overseer_view(data)
    return out
