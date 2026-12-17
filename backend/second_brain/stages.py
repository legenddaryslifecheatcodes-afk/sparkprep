"""The loop stages: Marketing, Promotions, Leads (with the Lead Vault), Sales, Acquisitions, Second Brain.

Split out of orchestrator.py so no single file is too large.
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import store
from .core import (
    ANALYSIS_SCHEMA, BRAIN_SCHEMA, LEAD_SCHEMA, MANAGER_SCHEMA, PROMO_MANAGER_SCHEMA, PROMO_SCHEMA, REPORT_SCHEMA,
    _finalize, _inbound, _mask, _simple_task, _team_digest, _team_outputs, _think,
)
from .promo_content import PROMO_CHECK_LINK
from .outreach import ensure_outreach_drafts
from .reporting import attach_report_data, build_report_data
from .rules import _rule_output, _rule_report
from .leads import COLD, HOT, NURTURE, UNCLASSIFIED, WARM, rule_score, vault_threshold
from .org import BUCKETS, CRM_STAGES, TEAMS, get_agent
from .store import new_id, now_iso, today_str

logger = logging.getLogger("sparkprep.second_brain")


# ----------------------------------------------------------------------------- stages

async def _stage_marketing(db, cycle: dict, ctx: dict) -> dict:
    cid = cycle["id"]
    base = {**ctx, "inbound": await _inbound(db, "marketing", cid, previous=True)}
    results = []
    for aid in ("mkt-1", "mkt-2", "mkt-3"):
        agent = get_agent(aid)
        res = await _think(db, cid, "marketing", agent, base,
                           "Gather real market data for Legenddary SparkPrep and write findings and recommendations. Include confidence for each finding.",
                           ANALYSIS_SCHEMA, lambda a=agent: _rule_output(a, base))
        results.append(await _finalize(db, res))
    mgr = get_agent("mkt-mgr")
    mctx = {**base, "teammate_outputs": _team_digest(results)}
    res = await _think(db, cid, "marketing", mgr, mctx,
                       "Review your team's findings. Keep only what the data supports. Hand a clear package of findings and recommendations to the Promotions team.",
                       MANAGER_SCHEMA, lambda: _rule_output(mgr, mctx))
    results.append(await _finalize(db, res, handoff_to="promotions"))
    return {"results": results}


async def _stage_promotions(db, cycle: dict, ctx: dict) -> dict:
    cid = cycle["id"]
    inbound = await _inbound(db, "promotions", cid)
    base = {**ctx, "inbound": inbound}
    results = []
    tasks = {
        "prm-1": (
            "Review the Marketing package, then create your OWN promotion plan for SparkPrep. Do not simply repeat "
            "marketing recommendations. Produce READY-TO-PUBLISH public work in public_content: a 7-day promotion "
            "calendar plus a TikTok video script with shot list, a YouTube Shorts script with shot list, and a poster "
            "with full copy and a layout brief. Use the free KDP & IngramSpark book check before Dec 31, 2026 and "
            f"the link {PROMO_CHECK_LINK}."
        ),
        "prm-2": (
            "Review the Marketing package, then create your OWN offer campaign for SparkPrep. Write READY-TO-PUBLISH "
            "public posts in public_content for Facebook, Instagram, X and LinkedIn. Each item needs full post text, a "
            "hook, hashtags, a CTA and a short engagement instruction. Promote the free KDP & IngramSpark book check "
            f"before Dec 31, 2026 with the link {PROMO_CHECK_LINK}."
        ),
        "prm-3": (
            "Review the Marketing package, then create your OWN community and outreach plan for SparkPrep. Write "
            "READY-TO-PUBLISH public work in public_content: helpful author/publisher forum posts (no spam, follow "
            "community rules) and engagement reply scripts for Facebook, Instagram, TikTok, X, YouTube and LinkedIn. "
            "Expand SparkPrep reach and visibility where self-published authors gather. Never include private lead data. "
            f"Use the link {PROMO_CHECK_LINK} only where it fits."
        ),
    }
    for aid in ("prm-1", "prm-2", "prm-3"):
        agent = get_agent(aid)
        res = await _think(db, cid, "promotions", agent, base, tasks[aid], PROMO_SCHEMA,
                           lambda a=agent: _rule_output(a, base))
        results.append(await _finalize(db, res))
    mgr = get_agent("prm-mgr")
    mctx = {**base, "teammate_outputs": _team_digest(results)}
    res = await _think(db, cid, "promotions", mgr, mctx,
                       "Review your team's public_content. Fill every missing channel so Facebook, Instagram, TikTok, X, "
                       "YouTube, LinkedIn and author/publisher forums each have at least one ready-to-publish item "
                       "(post, video script, poster, forum post or engagement reply). Form your OWN independent promotion "
                       "strategy in 'strategy'. Internal plans alone are not enough. Hand the complete public content "
                       "package to Sales.",
                       PROMO_MANAGER_SCHEMA, lambda: _rule_output(mgr, mctx))
    results.append(await _finalize(db, res, allow_strategy=True, handoff_to="sales"))
    return {"results": results}


async def _stage_leads(db, cycle: dict, ctx: dict) -> dict:
    cid = cycle["id"]
    threshold = vault_threshold()
    pending = [l for l in await store.all_docs(db, "sb_leads") if l.get("status") == "new"]

    # Deterministic pass first (the rule score always counts).
    results: dict[str, dict] = {}
    for lead in pending:
        r = rule_score(lead)
        results[lead["id"]] = {"id": lead["id"], "score": r["score"], "bucket": r["bucket"], "tags": r["tags"],
                               "reason": r["reason"], "next_action": r["next_action"], "by": "rules"}

    # acq-1 Lead Classifier: Claude refines the batch when configured.
    classifier = get_agent("acq-1")
    batch = pending[:40]
    batch_ctx = {"metrics": ctx["metrics"], "threshold": threshold,
                 "leads": [_lead_for_model(l, results[l["id"]]) for l in batch]}
    res = await _think(db, cid, "leads", classifier, batch_ctx,
                       f"Classify each lead in the batch. Buckets: hot, warm, cold, nurture. Score 0-100. A score of {threshold} or more is hot. "
                       "Tags must come from the lead's real words and signals. Use only the given data.",
                       LEAD_SCHEMA,
                       lambda: {"leads": [results[l["id"]] for l in batch], "notes": f"Rules engine classified {len(batch)} lead(s)."})
    out = res["out"]
    ai_list = out.get("leads") if isinstance(out.get("leads"), list) else []
    for item in ai_list:
        if not isinstance(item, dict):
            continue
        lid = str(item.get("id") or "")
        if lid not in results:
            continue
        base_res = dict(results[lid])
        try:
            score = int(item.get("score", base_res["score"]))
        except (TypeError, ValueError):
            score = base_res["score"]
        score = max(0, min(100, score))
        # The rule score is a floor for a hot lead: real signals must never be downgraded away.
        if base_res["score"] >= threshold:
            score = max(score, base_res["score"])
        bucket = str(item.get("bucket") or "").lower()
        if bucket not in (HOT, WARM, COLD, NURTURE):
            bucket = base_res["bucket"]
        if score >= threshold:
            bucket = HOT
        elif bucket == HOT:
            bucket = WARM
        tags = item.get("tags") if isinstance(item.get("tags"), list) else base_res["tags"]
        tags = [str(t)[:40] for t in tags][:12] or base_res["tags"]
        results[lid] = {"id": lid, "score": score, "bucket": bucket, "tags": tags,
                        "reason": str(item.get("reason") or base_res["reason"])[:500],
                        "next_action": str(item.get("next_action") or base_res["next_action"])[:500],
                        "by": res["engine"]}

    # Persist classifications.
    counts = Counter()
    for lead in pending:
        r = results[lead["id"]]
        status = "vaulted" if r["bucket"] == HOT else "qualified"
        await db.sb_leads.update_one({"id": lead["id"]}, {"$set": {
            "score": r["score"], "bucket": r["bucket"], "tags": r["tags"], "reason": r["reason"],
            "next_action": r["next_action"], "status": status, "classified_cycle": cid,
            "classified_by": r["by"], "updated_at": now_iso(),
        }})
        await db.sb_lead_events.insert_one({
            "id": new_id(), "cycle_id": cid, "lead_id": lead["id"], "agent_id": "acq-1", "type": "classified",
            "detail": f"{r['bucket']} ({r['score']}) - {r['reason']}"[:300], "created_at": now_iso(),
        })
        counts[r["bucket"]] += 1
    summary_text = ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "no new leads"
    out["findings"] = [{
        "title": f"Classified {len(pending)} new lead(s)" if pending else "No new leads this cycle",
        "detail": (f"Buckets: {summary_text}. Hot threshold: {threshold}." if pending
                   else "No lead is waiting for classification. New emails from the site will appear here."),
        "confidence": 0.95,
    }]
    out["recommendations"] = ([{"title": "Put hot leads in the vault now", "detail": f"{counts[HOT]} hot lead(s) must enter the Lead Vault in this cycle.", "priority": 5}] if counts[HOT] else [])
    res["out"] = out
    res = await _finalize(db, res)
    team_results = [res]

    # acq-2 Lead Qualifier: flags fake / low-value leads.
    qualifier = get_agent("acq-2")
    q_ctx = {"metrics": ctx["metrics"], "leads": [_lead_for_model(l, results[l["id"]]) for l in batch]}
    fake = [lid for lid in results if results[lid].get("reason", "").find("disposable") >= 0 or results[lid]["score"] < 10]
    q_fallback = lambda: {
        "findings": [{"title": "Lead quality check", "detail": f"{len(fake)} lead(s) look like fake or low-value contacts." if fake else "All new leads look like real contacts.", "confidence": 0.85}],
        "recommendations": [{"title": "Ignore fake leads", "detail": "Do not let fake emails into the vault or the sales queue.", "priority": 3}] if fake else [],
        "notes": "Rules engine quality check.",
    }
    q_res = await _finalize(db, await _think(db, cid, "leads", qualifier, q_ctx,
                                              "Check lead quality: real person or fake/low-value. Flag disposable emails and empty contacts.",
                                              ANALYSIS_SCHEMA, q_fallback))
    team_results.append(q_res)

    # acq-3 Lead Vault Keeper: hot leads go into the vault here, inside the same cycle.
    keeper = get_agent("acq-3")
    vault_existing = {v.get("lead_id") for v in await store.all_docs(db, "sb_vault")}
    hot_ids = [l["id"] for l in pending if results[l["id"]]["bucket"] == HOT]
    added = []
    for lead in pending:
        lid = lead["id"]
        if lid in hot_ids and lid not in vault_existing:
            r = results[lid]
            await db.sb_vault.insert_one({
                "id": new_id(), "lead_id": lid, "email": lead.get("email"), "name": lead.get("name") or "",
                "score": r["score"], "bucket": HOT, "tags": r["tags"], "reason": r["reason"],
                "next_action": r["next_action"], "agent_id": "acq-3", "cycle_id": cid, "created_at": now_iso(),
            })
            await db.sb_lead_events.insert_one({
                "id": new_id(), "cycle_id": cid, "lead_id": lid, "agent_id": "acq-3", "type": "vaulted",
                "detail": f"Hot lead ({r['score']}) placed in the Lead Vault.", "created_at": now_iso(),
            })
            added.append(lid)
    # Vault cleanup: a lead that is no longer hot (new negative signals, lower score, deleted) must leave the vault.
    removed = []
    leads_now = {l["id"]: l for l in await store.all_docs(db, "sb_leads")}
    for v in await store.all_docs(db, "sb_vault"):
        lid = v.get("lead_id")
        lead = leads_now.get(lid)
        score_now = int((lead or {}).get("score") or 0)
        still_hot = bool(lead) and lead.get("bucket") == HOT and score_now >= threshold
        if still_hot:
            continue
        await db.sb_vault.delete_one({"id": v["id"]})
        why = "lead no longer exists" if not lead else f"lead is now {lead.get('bucket')} ({score_now})"
        if lead and lead.get("status") == "vaulted":
            await db.sb_leads.update_one({"id": lid}, {"$set": {"status": "qualified", "updated_at": now_iso()}})
        await db.sb_lead_events.insert_one({
            "id": new_id(), "cycle_id": cid, "lead_id": lid, "agent_id": "acq-3", "type": "removed_from_vault",
            "detail": f"Removed from the Lead Vault: {why}."[:300], "created_at": now_iso(),
        })
        await store.audit(db, {"id": "acq-3", "team": "acquisitions"}, "vault_cleanup", lid or "", True, why)
        removed.append(lid)
    vault_total = len(await store.all_docs(db, "sb_vault"))
    team_results.append(await _simple_task(
        db, cid, "leads", keeper,
        f"{len(added)} hot lead(s) added to the Lead Vault, {len(removed)} removed; vault holds {vault_total}.",
        findings=[{"title": "Lead Vault update", "detail": f"Added {len(added)} lead(s), removed {len(removed)} lead(s) that are no longer hot. Vault now holds {vault_total} hot lead(s). Hot threshold: {threshold}.", "confidence": 1.0}],
        recs=[],
    ))

    # leads-asst: verify everything, rank the queue, hand off to Sales (hottest first).
    asst = get_agent("leads-asst")
    all_leads = await store.all_docs(db, "sb_leads")
    vault_ids = {v.get("lead_id") for v in await store.all_docs(db, "sb_vault")}
    missing_vault = [l["id"] for l in all_leads if l.get("bucket") == HOT and l["id"] not in vault_ids]
    unclassified = [l["id"] for l in all_leads if l.get("bucket") == UNCLASSIFIED]
    queue_src = [l for l in all_leads if l.get("status") in ("qualified", "vaulted") or l.get("bucket") == HOT]
    queue_src.sort(key=lambda l: (-int(l.get("score") or 0), l.get("created_at") or ""))
    queue = [{
        "lead_id": l["id"], "email": l.get("email"), "name": l.get("name") or "", "score": int(l.get("score") or 0),
        "bucket": l.get("bucket"), "status": l.get("status"), "tags": l.get("tags") or [],
        "next_action": l.get("next_action") or "", "reason": l.get("reason") or "",
    } for l in queue_src[:40]]
    a_ctx = {**ctx, "queue_count": len(queue), "queue_top": queue[:15], "missing_from_vault": len(missing_vault), "unclassified": len(unclassified)}
    a_fallback = lambda: {
        "findings": [{"title": "Leads check complete", "detail": f"All leads categorized: {len(unclassified)} unclassified, {len(missing_vault)} hot lead(s) missing from the vault. Sales queue: {len(queue)} lead(s), hottest first.", "confidence": 0.95}],
        "recommendations": [{"title": "Hand the hottest leads to Sales", "detail": f"Send the ranked queue ({len(queue)} lead(s)) to the Sales Manager. Hot leads are at the top.", "priority": 5}] if queue else [],
        "notes": "Rules engine verification.",
    }
    a_res = await _think(db, cid, "leads", asst, a_ctx,
                         "Verify every lead is categorized and tagged, that hot leads are in the Lead Vault, and hand a ranked sales queue (hottest first) to Sales.",
                         MANAGER_SCHEMA, a_fallback)
    out_a = a_res["out"]
    h = out_a.get("handoff") if isinstance(out_a.get("handoff"), dict) else {}
    if not isinstance(h.get("items"), list) or not h.get("items"):
        out_a["handoff"] = {"summary": h.get("summary") or f"{len(queue)} qualified lead(s) handed to Sales, hottest first. Vault holds {vault_total} hot lead(s).", "items": queue}
    else:
        out_a["handoff"] = {"summary": h.get("summary") or f"{len(queue)} qualified lead(s) handed to Sales, hottest first.", "items": queue}
    a_res["out"] = out_a
    # _finalize builds handoff payload without the queue, so add it right after.
    a_res = await _finalize(db, a_res, handoff_to="sales")
    if a_res.get("handoff"):
        payload = a_res["handoff"].get("payload") or {}
        payload["queue"] = queue
        await db.sb_handoffs.update_one({"id": a_res["handoff"]["id"]}, {"$set": {"payload": payload}})
        a_res["handoff"]["payload"] = payload
    team_results.append(a_res)

    return {"results": team_results, "queue": queue, "classified": len(pending)}


def _lead_for_model(lead: dict, rule: dict) -> dict:
    return {
        "id": lead["id"], "email": _mask(lead.get("email")), "name": lead.get("name") or "",
        "company": lead.get("company") or "", "interest": lead.get("interest") or "", "source": lead.get("source") or "",
        "times_used": lead.get("times_used") or 1, "signals": lead.get("signals") or {}, "rule_score": rule["score"],
        "rule_reason": rule["reason"],
    }


async def _stage_sales(db, cycle: dict, ctx: dict) -> dict:
    cid = cycle["id"]
    inbound = await _inbound(db, "sales", cid)
    queue: list[dict] = []
    for h in inbound:
        payload = h.get("payload") or {}
        if isinstance(payload.get("queue"), list) and payload["queue"]:
            queue = payload["queue"]
    base = {**ctx, "inbound": inbound, "sales_queue": queue}
    results = []
    for aid in ("sls-1", "sls-2", "sls-3"):
        agent = get_agent(aid)
        res = await _think(db, cid, "sales", agent, base,
                           "Use marketing, promotions and the lead queue. Work the hottest leads first. Give concrete actions and priorities. The next step for each active lead is a human-reviewed email that the owner sends from the dashboard.",
                           ANALYSIS_SCHEMA, lambda a=agent: _rule_output(a, base))
        results.append(await _finalize(db, res))
    mgr = get_agent("sls-mgr")
    mctx = {**base, "teammate_outputs": _team_digest(results)}
    res = await _think(db, cid, "sales", mgr, mctx,
                       "Form your OWN independent sales strategy (in 'strategy'). Set today's lead priorities, hottest leads first. Sales drafts a human-reviewed outreach email for each lead moved to sales; the owner sends it from the dashboard. Then hand priorities back.",
                       MANAGER_SCHEMA, lambda: _rule_output(mgr, mctx))
    results.append(await _finalize(db, res, allow_strategy=True, handoff_to="acquisitions"))

    # Sales Manager takes the hottest leads into the sales pipeline. Cold and nurture leads stay in the queue.
    moved = []
    # Draft one human-reviewed outreach email for each lead in active sales. Nothing sends automatically.
    hot_or_warm = [q for q in queue if q.get("bucket") in (HOT, WARM) or int(q.get("score") or 0) >= 50]
    for item in hot_or_warm[:5]:
        lid = item.get("lead_id")
        lead = await store.get_doc(db, "sb_leads", lid) if lid else None
        if lead and lead.get("status") in ("qualified", "vaulted"):
            await db.sb_leads.update_one({"id": lid}, {"$set": {"status": "in_sales", "assigned_to": "sls-mgr", "updated_at": now_iso()}})
            await db.sb_lead_events.insert_one({
                "id": new_id(), "cycle_id": cid, "lead_id": lid, "agent_id": "sls-mgr", "type": "assigned_to_sales",
                "detail": f"Taken into sales (score {item.get('score')}, {item.get('bucket')}).", "created_at": now_iso(),
            })
            moved.append(lid)
    drafted = await ensure_outreach_drafts(db, cid)
    return {"results": results, "moved_to_sales": moved, "outreach_drafted": len(drafted)}


async def _stage_acquisitions(db, cycle: dict, ctx: dict) -> dict:
    cid = cycle["id"]
    outputs = await _team_outputs(db, cid)
    base = {**ctx, "inbound": [], "teams": outputs}
    results = []
    for aid, task in (
        ("acq-4", "Audit results across the whole operation. Separate facts from claims. Say which tactics produced measurable results and which produced nothing."),
        ("acq-5", "Find weaknesses and risks in the data and in the teams' outputs. Be blunt and use evidence."),
        ("acq-6", "Write direct feedback to Marketing: what worked, what did not work, what needs more attention. This starts the next loop."),
    ):
        agent = get_agent(aid)
        res = await _think(db, cid, "acquisitions", agent, base, task, ANALYSIS_SCHEMA, lambda a=agent: _rule_output(a, base))
        results.append(await _finalize(db, res))

    mgr = get_agent("acq-mgr")
    mctx = {**base, "teammate_outputs": _team_digest(results)}
    fallback_report = _rule_report(ctx, outputs)
    m_fallback = lambda: {
        "findings": [{"title": "Combined review", "detail": fallback_report["summary"], "confidence": 0.9}],
        "recommendations": [{"title": "Send feedback to Marketing", "detail": fallback_report["feedback_to_marketing"][:400], "priority": 4}],
        "report": fallback_report,
        "handoff": {"summary": fallback_report["feedback_to_marketing"], "items": []},
        "notes": "Rules engine report.",
    }
    res = await _think(db, cid, "acquisitions", mgr, mctx,
                       "Combine all team data (good, bad, in between). Write the daily operations report: what worked, what failed, weaknesses, what needs attention. If there is no sale (no won lead and no paid payment), say plainly that the team FAILED productivity. Then send feedback to Marketing.",
                       REPORT_SCHEMA, m_fallback)
    report = res["out"].get("report") if isinstance(res["out"].get("report"), dict) else fallback_report
    report = _normalize_report(report, fallback_report)
    if not res["out"].get("handoff"):
        res["out"]["handoff"] = {"summary": report.get("feedback_to_marketing") or fallback_report["feedback_to_marketing"], "items": []}
    res = await _finalize(db, res, handoff_to="marketing")
    report = attach_report_data(report, await build_report_data(db, cid))
    results.append(res)

    now = datetime.now(timezone.utc)
    kind_title = "Daily Operations Report"
    cycle_label = f"Cycle {cycle.get('number')} - " if cycle.get("number") else ""
    report_doc = await store.insert(db, "sb_reports", {
        "cycle_id": cid, "kind": "daily", "team": "acquisitions", "agent_id": "acq-mgr",
        "title": f"{kind_title} - {cycle_label}{today_str()}", "body": report, "feedback_to_marketing": report.get("feedback_to_marketing", ""),
        "period_start": today_str(), "period_end": today_str(), "engine": res["engine"],
    })
    extra = []
    if now.weekday() == 0:
        start = (now - timedelta(days=7)).date().isoformat()
        extra.append(await store.insert(db, "sb_reports", {
            "cycle_id": cid, "kind": "weekly", "team": "acquisitions", "agent_id": "acq-mgr",
            "title": f"Weekly Operations Report - {cycle_label}week of {start}", "body": {**report, "title": "Weekly Operations Report"},
            "period_start": start, "period_end": today_str(), "engine": res["engine"],
        }))
    if now.day == 1:
        start = now.date().replace(day=1).isoformat()
        extra.append(await store.insert(db, "sb_reports", {
            "cycle_id": cid, "kind": "monthly", "team": "acquisitions", "agent_id": "acq-mgr",
            "title": f"Monthly Operations Report - {cycle_label}{now.strftime('%Y-%m')}", "body": {**report, "title": "Monthly Operations Report"},
            "period_start": start, "period_end": today_str(), "engine": res["engine"],
        }))
    return {"results": results, "report": report_doc, "extra_reports": extra}


def _normalize_report(report: dict, fallback: dict) -> dict:
    def _list(key):
        v = report.get(key)
        return [str(x)[:400] for x in v][:10] if isinstance(v, list) and v else list(fallback.get(key) or [])
    return {
        "title": str(report.get("title") or fallback.get("title") or "Daily Operations Report")[:200],
        "summary": str(report.get("summary") or fallback.get("summary") or "")[:1200],
        "what_worked": _list("what_worked"),
        "what_failed": _list("what_failed"),
        "weaknesses": _list("weaknesses"),
        "needs_attention": _list("needs_attention"),
        "feedback_to_marketing": str(report.get("feedback_to_marketing") or fallback.get("feedback_to_marketing") or "")[:2000],
    }


async def _stage_brain(db, cycle: dict, ctx: dict) -> dict:
    cid = cycle["id"]
    outputs = await _team_outputs(db, cid)
    agent = get_agent("brain")
    b_ctx = {**ctx, "teams": outputs, "inbound": []}

    def fallback():
        m = ctx["metrics"]
        branch = (f"Marketing {len(outputs['marketing']['findings'])} finding(s); "
                  f"Promotions {len(outputs['promotions']['strategies'])} strategy(ies); "
                  f"Leads {m['leads']['by_bucket'].get('hot', 0)} hot, vault {m['leads']['vault']}; "
                  f"Sales {len(outputs['sales']['strategies'])} strategy(ies), {m['leads']['by_status'].get('in_sales', 0)} lead(s) in sales; "
                  f"Acquisitions {len(outputs['acquisitions']['findings'])} finding(s).")
        return {
            "findings": [{"title": "Department status", "detail": branch, "confidence": 0.95}],
            "recommendations": [{"title": "Keep the loop running", "detail": "The loop ran end to end. Review the acquisitions daily report and the Lead Vault.", "priority": 3}],
            "report": {
                "title": f"Second Brain Oversight - {today_str()}",
                "summary": branch,
                "department_status": {t: f"{len(outputs[t]['findings'])} finding(s), {len(outputs[t]['recommendations'])} recommendation(s)" for t in TEAMS},
                "risks": ([f"{m['leads']['vault']} hot lead(s) in the vault need fast action."] if m["leads"]["vault"] else ["No hot lead in the vault yet."]),
                "actions": ["Review the daily acquisitions report.", "Check agent tasks for failed calls."],
            },
            "notes": "Rules engine oversight report.",
        }

    res = await _think(db, cid, "brain", agent, b_ctx,
                       "Oversee all departments. Was the loop healthy (every department produced output, hot leads handled, feedback sent back)? Write the oversight report. If there is no sale, say plainly that the team FAILED productivity. List what each department did before the totals.",
                       BRAIN_SCHEMA, fallback)
    res = await _finalize(db, res)
    rep = res["out"].get("report") if isinstance(res["out"].get("report"), dict) else (fallback()["report"])
    rep = attach_report_data(rep, await build_report_data(db, cid))
    cycle_label = f"Cycle {cycle.get('number')} - " if cycle.get("number") else ""
    report_doc = await store.insert(db, "sb_reports", {
        "cycle_id": cid, "kind": "oversight", "team": "brain", "agent_id": "brain",
        "title": f"Second Brain Oversight - {cycle_label}{today_str()}"[:200], "body": rep,
        "period_start": today_str(), "period_end": today_str(), "engine": res["engine"],
    })
    return {"results": [res], "report": report_doc}

