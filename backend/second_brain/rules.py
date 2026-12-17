"""Rules-engine fallback output for when the AI model is not available (split from orchestrator.py)."""
from __future__ import annotations

from .core import _strategy_from
from .promo_content import promo_calendar, promo_public_content


def _rule_output(agent, ctx: dict) -> dict:
    m = ctx.get("metrics") or {}
    leads = m.get("leads") or {}
    buckets = leads.get("by_bucket") or {}
    rev = m.get("revenue") or {}
    by_status = leads.get("by_status") or {}
    inbound = ctx.get("inbound") or []
    findings: list[dict] = [
        {
            "title": "Live operations snapshot (from database)",
            "detail": (
                f"Leads: {leads.get('total', 0)} total ({leads.get('unclassified', 0)} unclassified, "
                f"hot {buckets.get('hot', 0)}, warm {buckets.get('warm', 0)}, cold {buckets.get('cold', 0)}, nurture {buckets.get('nurture', 0)}). "
                f"Lead Vault: {leads.get('vault', 0)}. Paid revenue: ${rev.get('total_dollars', 0)} from {rev.get('paid_count', 0)} payment(s). "
                f"Free checks claimed: {(m.get('free_checks') or {}).get('total', 0)}. "
                f"Real page views today: {(m.get('traffic') or {}).get('todays_pageviews', 0)}. "
                f"Site leads stored: {(m.get('site_leads') or {}).get('total', 0)}."
            ),
            "confidence": 1.0,
        }
    ]
    for h in inbound[:3]:
        if h.get("summary"):
            findings.append({"title": f"Inbound from {h.get('from_team')}", "detail": str(h.get("summary"))[:800], "confidence": 0.8})

    if agent.id in ("mkt-1", "mkt-2", "mkt-3"):
        pages = (ctx.get("site_snapshot") or {}).get("pages") or []
        if pages:
            brief = "; ".join(f"{p.get('path')}: '{p.get('title', '')[:60]}' ({p.get('h1', 0)} H1, {p.get('words', 0)} words, {p.get('links', 0)} links)" for p in pages[:4])
            findings.append({"title": "Live site pages", "detail": brief, "confidence": 0.9})
        else:
            findings.append({"title": "Site snapshot", "detail": "No live page snapshot is stored yet. Enable SB_FETCH_SITE=1 and check the site URL.", "confidence": 0.7})
        sources = (m.get("site_leads") or {}).get("sources") or {}
        if sources:
            findings.append({"title": "Lead sources on the site", "detail": ", ".join(f"{k}: {v}" for k, v in list(sources.items())[:8]), "confidence": 0.9})
    if agent.team == "promotions":
        findings.append({"title": "Promotion window", "detail": "The free KDP & IngramSpark book check is free before December 31, 2026. Promotions should use this window.", "confidence": 0.9})
    if agent.team == "sales":
        queue = ctx.get("sales_queue") or []
        if queue:
            top = "; ".join(f"{q.get('email', '?')} (score {q.get('score')}, {q.get('bucket')})" for q in queue[:5])
            findings.append({"title": "Lead queue, hottest first", "detail": top, "confidence": 0.9})
        else:
            findings.append({"title": "Lead queue", "detail": "No classified leads are waiting for sales yet.", "confidence": 1.0})
    if agent.team == "acquisitions" and agent.level == "agent":
        findings.append({"title": "Data quality", "detail": f"{leads.get('unclassified', 0)} lead(s) unclassified; {buckets.get('nurture', 0)} nurture-level lead(s).", "confidence": 0.9})

    recs: list[dict] = []
    if buckets.get("hot", 0) > 0:
        recs.append({"title": "Work the hot leads first", "detail": f"{buckets['hot']} hot lead(s) are in the vault. Sales Manager reviews the drafted email and the owner sends it today.", "priority": 5})
    if leads.get("unclassified", 0) > 0:
        recs.append({"title": "Classify every new lead", "detail": f"{leads['unclassified']} lead(s) are unclassified. The Leads sub-division must score and tag them in the same cycle.", "priority": 4})
    if rev.get("paid_count", 0) == 0:
        recs.append({"title": "Turn free-check users into paid users", "detail": "No paid payment is recorded yet. Push the upgrade path from the free check and free tools to the paid SparkPrep plan.", "priority": 4})
    if (m.get("free_checks") or {}).get("total", 0) == 0:
        recs.append({"title": "Drive free book check signups", "detail": "No free check is claimed yet. Put the free check link where traffic already lands (homepage hero, guides, tools).", "priority": 4})
    if not recs:
        recs.append({"title": "Keep the loop running", "detail": "Data is stable this cycle. Repeat what worked and watch for changes.", "priority": 2})

    out = {"findings": findings[:6], "recommendations": recs[:6], "notes": "Rules engine output (no AI model was used)."}
    if agent.id in ("prm-1", "prm-2", "prm-3"):
        out["public_content"] = promo_public_content(agent.id)
        out["notes"] = f"Ready-to-publish public content: {len(out['public_content'])} item(s)."
    if agent.id == "prm-1":
        out["calendar"] = promo_calendar()
    if agent.id == "prm-mgr":
        teammates = ctx.get("teammate_outputs") or []
        channels = sorted({str(c.get("channel") or "") for t in teammates if isinstance(t, dict)
                           for c in (t.get("public_content") or []) if isinstance(c, dict) and c.get("channel")})
        total = sum(len(t.get("public_content") or []) for t in teammates if isinstance(t, dict))
        body = _strategy_from(agent, recs)
        if channels:
            body += (f"\n\nPublic content package ready for Sales: {total} item(s) across {', '.join(channels)}. "
                     "Publish the posts, video scripts, poster briefs, forum posts and engagement replies to grow reach and give Sales warm attention to work.")
        out["strategy"] = {"title": "Public-facing promotion strategy", "body": body}
        out["handoff"] = {"summary": (f"Promotions handed {total} ready-to-publish public item(s) across {', '.join(channels) or 'the main channels'} to Sales, plus the promotion strategy." if total else "Promotions handed the promotion strategy to Sales."), "items": []}
        out["calendar"] = promo_calendar()
    if agent.id == "sls-mgr":
        out["strategy"] = {"title": f"{agent.team.title()} strategy", "body": _strategy_from(agent, recs)}
    return out


def _rule_report(ctx: dict, outputs: dict) -> dict:
    m = ctx.get("metrics") or {}
    leads = m.get("leads") or {}
    buckets = leads.get("by_bucket") or {}
    rev = m.get("revenue") or {}
    worked, failed, weak, attn = [], [], [], []
    won = int((leads.get("by_status") or {}).get("won") or 0)
    paid = int(rev.get("paid_count") or 0)
    if rev.get("total_dollars", 0) > 0:
        worked.append(f"Paid revenue recorded: ${rev['total_dollars']} from {paid} payment(s).")
    if won:
        worked.append(f"{won} lead(s) marked won.")
    if paid == 0 and won == 0:
        worked.append("No sales win yet. The team produced internal work, but no sale is recorded.")
    if buckets.get("hot", 0):
        worked.append(f"Lead activity only: {buckets['hot']} hot lead(s) classified and placed in the Lead Vault.")
    if (m.get("free_checks") or {}).get("total", 0) > 0:
        worked.append(f"Lead activity only: {m['free_checks']['total']} free book check(s) claimed (not a sale).")
    if paid == 0 and won == 0:
        failed.append("NO SALES: 0 won leads and 0 paid payments. The team failed to gain productivity.")
    elif paid == 0:
        failed.append("No paid payment is recorded, only a won lead marker.")
    if (m.get("traffic") or {}).get("todays_pageviews", 0) == 0:
        failed.append("No real page views recorded today.")
    if (leads.get("by_status") or {}).get("in_sales", 0) and not (m.get("outreach") or {}).get("sent", 0):
        failed.append(f"NO HUMAN CONTACT: {leads['by_status']['in_sales']} lead(s) are waiting in sales and 0 sales emails were sent.")
    if leads.get("unclassified", 0):
        weak.append(f"{leads['unclassified']} lead(s) are still unclassified.")
    if buckets.get("nurture", 0):
        weak.append(f"{buckets['nurture']} lead(s) are only nurture level.")
    if leads.get("vault", 0) == 0:
        weak.append("Lead Vault is empty: no hot lead found yet.")
    if not weak:
        weak.append("No structural weakness found in this cycle's data.")
    for f in (outputs.get("acquisitions") or {}).get("findings", [])[:4]:
        if f.get("title") and f.get("title") not in weak:
            attn.append(f"{f['title']}: {f.get('detail', '')[:160]}")
    for team in ("marketing", "promotions", "sales"):
        for r in (outputs.get(team) or {}).get("recommendations", [])[:2]:
            if r.get("priority", 3) >= 4:
                attn.append(f"[{team}] {r.get('title')}: {r.get('detail', '')[:160]}")
    if not attn:
        attn.append("No urgent item flagged.")

    feedback = (
        "Feedback to Marketing: "
        + ("Worked: " + " ".join(worked) + " ")
        + ("Did not work: " + " ".join(failed) + " ")
        + ("Needs more attention: " + " ".join(weak))
    )
    return {
        "title": "Daily Operations Report",
        "summary": f"Cycle {ctx.get('cycle', {}).get('number')} for {ctx.get('company', {}).get('name')}. "
                   f"{leads.get('total', 0)} lead(s), {buckets.get('hot', 0)} hot, vault {leads.get('vault', 0)}, revenue ${rev.get('total_dollars', 0)}.",
        "what_worked": worked, "what_failed": failed, "weaknesses": weak, "needs_attention": attn[:8],
        "feedback_to_marketing": feedback,
    }

