"""The Legenddary SparkForce (LSF Department) organisation chart.

All 20 LSF positions are EMPTY. No rule-based agent runs. No LSF agent writes
findings, recommendations, strategies, reports, outreach or public content.
Positions stay empty until a real, tested agent system is built and approved.
"""
from __future__ import annotations

from dataclasses import dataclass

COMPANY_BRIEF = (
    "Legenddary SparkPrep (https://sparkprep.legenddary.com) is an Automated Publishing Production System "
    "(A.P.P.S.) for self-published authors. It writes and formats book pages, designs covers (224 templates + AI), "
    "runs book preflight checks against Amazon KDP, IngramSpark, Barnes & Noble Press and Lulu rules, fixes "
    "problems and exports print-ready files. It offers a free KDP & IngramSpark book check (email only, no account; "
    "free before December 31, 2026), free tools (spine width calculator, cover dimensions, trim sizes, DPI checker), "
    "guides and feature pages. Owner Site Insights links visitor trouble to server failure logs with internal "
    "server-generated request IDs and shows background job failures such as exports. Every real 5xx server "
    "error is saved to the failure log with its request ID. Users can reset a forgotten password by email "
    "(one-time link, 1 hour, Resend free plan); the owner saves the mail key and sender at /admin/email. "
    "The marketing, promotions, sales, acquisitions and leads teams are Legenddary Spark Force (the LSF Department). "
    "LSF has 20 positions across those 5 teams. ALL 20 POSITIONS ARE EMPTY. No LSF agent runs. The system does not "
    "run a loop and does not write findings, recommendations, strategies, reports, sales outreach, public content "
    "or social posts until a real agent system is built and approved by the owner. The Second Brain overseer is not "
    "built as a manager. Brain-lite is a read-only helper: it can make one real model call with the saved Groq key, "
    "write a read-only Good, Bad and Ugly report from real aggregate site numbers, and email it to the owner with "
    "the saved mail sender. Brain-lite never writes findings, outreach, public content or social posts and changes "
    "no site record. The dashboard shows live site data and Brain-lite reports. "
    "Second Brain lead, free-check and page-view numbers count only real people: test leads (reserved test emails "
    "such as @example.com and sparktest accounts) and owner/internal page views are excluded from the numbers, "
    "while the test records stay in the database for traceability. The registered-users count shows only outside "
    "accounts: test accounts and the owner's own accounts (the admin account and the three Legenddary Outlook "
    "accounts) are left out, while the accounts stay in the database. "
    "LSF Social keeps 4 real legacy Facebook posts that were published by the removed Promotions agent. "
    "60 legacy Promotions drafts that never published are archived with a clear label and kept for reference only; "
    "they cannot be published. LSF social posting and auto-post are paused while Promotions is empty. "
    "Social publishing connections (Upload-Post, direct Meta, or webhooks) may be configured by the owner, but no "
    "agent creates or auto-posts content while all positions are empty. Sales emails never send automatically. "
    "Product: Legenddary SparkPrep by Legenddary, Sacramento, California."
)


@dataclass(frozen=True)
class PositionDef:
    id: str
    title: str
    team: str
    level: str
    reports_to: str | None


# 20 positions. Each position is empty and has no agent, no key and no output.
POSITIONS: list[PositionDef] = [
    PositionDef("mkt-mgr", "Head of Marketing", "marketing", "manager", None),
    PositionDef("mkt-1", "Market Researcher", "marketing", "agent", "mkt-mgr"),
    PositionDef("mkt-2", "Audience & Channel Analyst", "marketing", "agent", "mkt-mgr"),
    PositionDef("mkt-3", "Content & SEO Analyst", "marketing", "agent", "mkt-mgr"),
    PositionDef("prm-mgr", "Head of Promotions", "promotions", "manager", None),
    PositionDef("prm-1", "Campaign Planner", "promotions", "agent", "prm-mgr"),
    PositionDef("prm-2", "Offer & Pricing Promoter", "promotions", "agent", "prm-mgr"),
    PositionDef("prm-3", "Social, Email & Outreach Promoter", "promotions", "agent", "prm-mgr"),
    PositionDef("sls-mgr", "Head of Sales", "sales", "manager", None),
    PositionDef("sls-1", "Lead Conversion Agent", "sales", "agent", "sls-mgr"),
    PositionDef("sls-2", "Subscription Sales Agent", "sales", "agent", "sls-mgr"),
    PositionDef("sls-3", "Objection & Follow-up Agent", "sales", "agent", "sls-mgr"),
    PositionDef("acq-mgr", "Head of Acquisitions", "acquisitions", "manager", None),
    PositionDef("acq-1", "Lead Classifier", "acquisitions", "agent", "leads-asst"),
    PositionDef("acq-2", "Lead Qualifier", "acquisitions", "agent", "leads-asst"),
    PositionDef("acq-3", "Lead Vault Keeper", "acquisitions", "agent", "leads-asst"),
    PositionDef("acq-4", "Performance Auditor", "acquisitions", "agent", "acq-mgr"),
    PositionDef("acq-5", "Weakness & Risk Analyst", "acquisitions", "agent", "acq-mgr"),
    PositionDef("acq-6", "Feedback Loop Analyst", "acquisitions", "agent", "acq-mgr"),
    PositionDef("leads-asst", "Assistant Manager, Leads", "leads", "assistant_manager", "acq-mgr"),
]

# The Second Brain overseer is also an empty position: it does not report yet.
OVERSEER_POSITION = PositionDef("brain", "Second Brain overseer", "brain", "chief", None)
ALL_POSITIONS: list[PositionDef] = [OVERSEER_POSITION] + POSITIONS

TEAM_SIZE = len(POSITIONS)  # 20 empty positions
EMPTY_POSITION_COUNT = len(POSITIONS)
FILLED_POSITION_COUNT = 0
TEAMS = ["marketing", "promotions", "sales", "acquisitions", "leads"]
CRM_STAGES = ["new", "qualified", "vaulted", "in_sales", "contacted", "won", "lost"]
BUCKETS = ["hot", "warm", "cold", "nurture", "unclassified"]
LEAD_AGENTS = ["acq-1", "acq-2", "acq-3", "leads-asst"]
# Compatibility: there are no agent characters. The list is empty.
AGENTS: list[PositionDef] = []


def get_agent(position_id: str):
    """Compatibility shim: no agent exists."""
    return None


def get_position(position_id: str) -> PositionDef | None:
    for p in ALL_POSITIONS:
        if p.id == position_id:
            return p
    return None


def positions_of(team: str) -> list[PositionDef]:
    return [p for p in ALL_POSITIONS if p.team == team]
