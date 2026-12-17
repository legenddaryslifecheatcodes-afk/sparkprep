"""Lead scoring, buckets, and the department access rules (including the Lead Vault)."""
from __future__ import annotations

import os

from .org import LEAD_AGENTS

# The Leads sub-division = leads-asst + acq-1, acq-2, acq-3.
LEADS_DEPARTMENT_IDS = set(LEAD_AGENTS)

HOT, WARM, COLD, NURTURE, UNCLASSIFIED = "hot", "warm", "cold", "nurture", "unclassified"

# Score (0-100) at which a lead is hot and goes into the Lead Vault.
VAULT_THRESHOLD = int(os.environ.get("SB_VAULT_THRESHOLD", "80"))

SIGNAL_POINTS = {
    "free_check_started": 15,
    "book_uploaded": 20,
    "preflight_failed": 25,
    "rejected": 20,
    "pricing_viewed": 15,
    "checkout_started": 35,
    "subscription_started": 45,
    "demo_requested": 25,
    "email_clicked": 10,
    "registered": 20,
}

NEGATIVE_SIGNALS = {
    "unsubscribed": 30,
    "refunded": 40,
    "fake_email": 40,
}

FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com", "aol.com",
    "proton.me", "protonmail.com", "live.com", "msn.com", "me.com", "mail.com", "ymail.com",
}
DISPOSABLE_HINTS = ("mailinator", "tempmail", "guerrillamail", "10minutemail", "throwaway", "yopmail")

KEYWORD_TAGS = [
    ("kdp", ("kdp", "amazon", "kindle")),
    ("ingramspark", ("ingram", "ingramspark")),
    ("barnes_noble", ("barnes", "nook", "bn press")),
    ("lulu", ("lulu",)),
    ("cover", ("cover", "spine", "bleed", "dpi", "barcode", "isbn")),
    ("formatting", ("format", "typeset", "interior", "margin", "page count", "manuscript")),
    ("preflight", ("preflight", "prepress", "reject", "rejected", "pdf/x")),
    ("free_check", ("free check", "free audit", "free book check")),
]


def vault_threshold() -> int:
    try:
        return max(1, min(100, int(os.environ.get("SB_VAULT_THRESHOLD", str(VAULT_THRESHOLD)))))
    except ValueError:
        return VAULT_THRESHOLD


def _bucket_for(score: int, threshold: int) -> str:
    if score >= threshold:
        return HOT
    if score >= 50:
        return WARM
    if score >= 25:
        return COLD
    return NURTURE


def _next_action(bucket: str) -> str:
    return {
        HOT: "Sales Manager: review the drafted email and send it today. Then offer the paid SparkPrep plan.",
        WARM: "Sales: review the drafted email, send it, and follow up in 2 days.",
        COLD: "Send the SparkPrep guide email and invite to the free KDP & IngramSpark book check.",
        NURTURE: "Keep on the low-touch email list. Recheck in 14 days.",
    }.get(bucket, "Classify this lead first.")


def rule_score(lead: dict) -> dict:
    """Deterministic score 0-100 from real lead fields and signals. Used with or without the AI model."""
    signals = lead.get("signals") or {}
    score = 20
    reasons: list[str] = []

    for key, pts in SIGNAL_POINTS.items():
        if signals.get(key):
            score += pts
            reasons.append(f"{key} (+{pts})")

    page_views = int(signals.get("page_views") or 0 or 0)
    if page_views >= 3:
        score += 10
        reasons.append("3+ page views (+10)")
    times_used = int(lead.get("times_used") or 1)
    if times_used >= 2:
        score += 5
        reasons.append("returned to the tools (+5)")

    email = (lead.get("email") or "").lower()
    domain = email.split("@")[-1] if "@" in email else ""
    if domain and domain not in FREE_EMAIL_DOMAINS and not any(d in domain for d in DISPOSABLE_HINTS):
        score += 10
        reasons.append("business email (+10)")

    name = (lead.get("name") or "").strip()
    company = (lead.get("company") or "").strip()
    if name or company:
        score += 5
        reasons.append("name or company given (+5)")

    for key, pts in NEGATIVE_SIGNALS.items():
        if signals.get(key):
            score -= pts
            reasons.append(f"{key} (-{pts})")

    if domain and any(d in domain for d in DISPOSABLE_HINTS):
        score -= 30
        reasons.append("disposable email (-30)")

    score = max(0, min(100, score))
    threshold = vault_threshold()
    bucket = _bucket_for(score, threshold)

    text = " ".join(str(lead.get(k) or "") for k in ("interest", "source", "note")).lower()
    tags: list[str] = []
    for tag, words in KEYWORD_TAGS:
        if any(w in text for w in words):
            tags.append(tag)
    for key in SIGNAL_POINTS:
        if signals.get(key) and key.replace("_", " ") not in tags:
            pass
    if signals.get("free_check_started") and "free_check" not in tags:
        tags.append("free_check")
    if signals.get("preflight_failed") or signals.get("rejected"):
        if "preflight" not in tags:
            tags.append("preflight")
    if bucket in (HOT, WARM) and "high_intent" not in tags:
        tags.append("high_intent")

    reason = ", ".join(reasons) if reasons else "Only basic contact data so far"
    return {
        "score": score,
        "bucket": bucket,
        "tags": tags,
        "reason": reason,
        "next_action": _next_action(bucket),
    }


# ---------------- Access rules (server-side, not just the screen) ----------------

def can_view_vault(actor: dict) -> bool:
    """Vault: Leads department, Acquisitions Manager, Second Brain, upper management only."""
    if actor.get("kind") == "admin":
        return True
    if actor.get("kind") != "agent":
        return False
    return actor.get("id") in ({"brain", "acq-mgr"} | LEADS_DEPARTMENT_IDS) or actor.get("team") == "leads"


def can_view_team(actor: dict, team: str | None) -> bool:
    """Each agent works only in its own department. Acquisitions and the Second Brain see all."""
    if actor.get("kind") == "admin":
        return True
    if actor.get("kind") != "agent":
        return False
    if actor.get("id") == "brain" or actor.get("team") == "acquisitions":
        return True
    own = actor.get("team")
    if own == "leads":
        return team in (None, "leads", "acquisitions")
    if team is None:
        return True
    return own == team


def can_view_leads(actor: dict) -> bool:
    if actor.get("kind") == "admin":
        return True
    if actor.get("kind") != "agent":
        return False
    return actor.get("id") == "brain" or actor.get("team") in ("acquisitions", "leads", "sales")


def can_update_lead_status(actor: dict) -> bool:
    if actor.get("kind") == "admin":
        return True
    if actor.get("kind") != "agent":
        return False
    return actor.get("id") in ({"brain", "sls-mgr"} | LEADS_DEPARTMENT_IDS) or actor.get("team") == "leads"
