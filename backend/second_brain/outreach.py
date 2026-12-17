"""Human-in-the-loop sales outreach.

Sales drafts one short email for each active sales lead. The owner reviews and edits it in
the Second Brain dashboard and clicks Send. No email leaves the server automatically.
"""
from __future__ import annotations

from . import store
from .promo_content import PROMO_CHECK_LINK


def draft_outreach(lead: dict) -> dict:
    """Build a factual outreach email from the lead's own data. Never invent prices or results."""
    name = str(lead.get("name") or "").strip()
    first = name.split()[0] if name else "there"
    interest = str(lead.get("interest") or "").strip()
    company = str(lead.get("company") or "").strip()
    signals = lead.get("signals") or {}
    source = str(lead.get("source") or "")
    if signals.get("free_check_started") or "free" in source.lower():
        opener = "Thank you for using SparkPrep's free KDP & IngramSpark book check."
    else:
        opener = "Thank you for using SparkPrep's free publishing tools."
    if interest:
        opener += f" I saw your note about {interest[:160]}."
    elif company:
        opener += f" I saw your work with {company[:120]}."
    bucket = str(lead.get("bucket") or "").lower()
    subject = f"{first}, can we help fix your book file?"
    if bucket == "hot":
        subject = f"{first}, let's fix your rejected book file"
    body = (
        f"Hi {first},\n\n"
        f"{opener}\n\n"
        "If your book file has a KDP or IngramSpark error, or if you want a second look before upload, "
        "reply to this email with the exact error message or the page that failed. A human on our team "
        "will tell you what to check first and which SparkPrep plan fits your book.\n\n"
        f"You can also start the free KDP & IngramSpark book check here: {PROMO_CHECK_LINK}\n\n"
        "Best,\n"
        "Legenddary SparkPrep Sales Team\n"
        "https://sparkprep.legenddary.com\n"
    )
    return {"subject": subject[:200], "body": body[:4000]}


async def ensure_outreach_drafts(db, cycle_id: str) -> list[dict]:
    """Create one draft for every lead that is in active sales and has no outreach row yet."""
    existing = await store.all_docs(db, "sb_outreach")
    have = {o.get("lead_id") for o in existing if o.get("lead_id")}
    leads = [l for l in await store.all_docs(db, "sb_leads") if l.get("status") == "in_sales"]
    leads.sort(key=lambda l: (-int(l.get("score") or 0), l.get("created_at") or ""))
    created = []
    for lead in leads:
        lid = lead.get("id")
        if not lid or lid in have or not str(lead.get("email") or "").strip():
            continue
        draft = draft_outreach(lead)
        doc = await store.insert(db, "sb_outreach", {
            "cycle_id": cycle_id,
            "lead_id": lid,
            "email": lead.get("email") or "",
            "name": lead.get("name") or "",
            "subject": draft["subject"],
            "body": draft["body"],
            "status": "draft",
            "agent_id": "sls-mgr",
            "sent_at": None,
            "sent_by": None,
            "error": "",
        })
        created.append(doc)
        have.add(lid)
        await db.sb_lead_events.insert_one({
            "id": store.new_id(), "cycle_id": cycle_id, "lead_id": lid, "agent_id": "sls-mgr",
            "type": "outreach_drafted",
            "detail": "Sales drafted a human-reviewed outreach email. The owner must click Send in the dashboard.",
            "created_at": store.now_iso(),
        })
    return created
