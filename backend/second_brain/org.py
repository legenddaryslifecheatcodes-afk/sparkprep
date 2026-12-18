"""The Legenddary SparkPrep Second Brain organisation chart.

20 agents plus the Second Brain overseer:
  marketing 4 (manager + 3), promotions 4 (manager + 3), sales 4 (manager + 3),
  acquisitions 7 (manager + 6: 3 lead agents + 3 analysts), leads assistant manager 1.
The Leads sub-division is acq-1..3 + leads-asst; it reports to the Acquisitions Manager.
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
    "The marketing, promotions, sales, acquisitions and leads team is Legenddary Spark Force (the LSF Department). "
    "The Second Brain uses a free Groq model for Marketing and Promotions only; Sales, Acquisitions & Leads "
    "and the Second Brain use the rules engine or an opted-in private model. "
    "Sales drafts human-reviewed outreach emails; the owner reviews, edits and sends them from the Second Brain "
    "dashboard. No sales email sends automatically. Reports show every department's full findings, "
    "recommendations and strategies, then totals. If a cycle has no sale (no won lead and no paid payment), "
    "the report verdict is FAILED because the team failed to gain productivity. "
    "Legenddary Spark Force (the LSF Department) has its own social media presence on Facebook, Instagram, "
    "TikTok, X, YouTube, LinkedIn and author forums. Promotions posts LSF messages without per-post owner "
    "sign-off when the post passes the SparkPrep brand policy or matches a campaign approved in a meeting. "
    "For social publishing, the owner has two connection choices inside SparkPrep: the simple "
    "Upload-Post connection (the owner signs in to Upload-Post, connects the Facebook Page, Instagram, TikTok, "
    "X, YouTube and LinkedIn accounts there, and saves the Upload-Post API key encrypted in SparkPrep; no Meta "
    "developer app or other developer app is needed), or a direct Meta connection for the Facebook Page and "
    "Instagram with the owner's own Meta app and Facebook Login that stores an encrypted Page token. "
    "Facebook, Instagram, TikTok, X, YouTube and LinkedIn posts then publish from SparkPrep. Text posts go to "
    "Facebook, X and LinkedIn. Photo posts go to Facebook, Instagram, TikTok, X and LinkedIn. Video posts go to "
    "all six channels, and YouTube needs a video URL. TikTok posting needs an Upload-Post paid plan; the free "
    "plan gives 10 uploads a month across the connected platforms. Author forums and any channel not connected "
    "in Upload-Post use a shared webhook or per-channel webhooks. The owner can publish any approved Promotions "
    "item from the LSF Social panel with one click. Instagram, TikTok and YouTube also need an image or video URL. "
    "Sales emails remain human-reviewed: the owner clicks Send for each sales email. " 
    "Second Brain lead, free-check and page-view numbers count only real people: test leads (reserved test emails "
    "such as @example.com and sparktest accounts) and owner/internal page views are excluded from the numbers, "
    "while the test records stay in the database for traceability. "
    "The Second Brain is a read-only overseer. It observes all departments, analyzes evidence, reports errors "
    "and concerns, and recommends recourse. It never changes numbers, leads, sales, prices, content or "
    "department data. "
    "Product: Legenddary SparkPrep by Legenddary, Sacramento, California."
)


@dataclass(frozen=True)
class AgentDef:
    id: str
    name: str
    title: str
    team: str
    level: str
    reports_to: str | None
    mission: str


AGENTS: list[AgentDef] = [
    AgentDef(
        "brain", "Second Brain", "Read-only Overseer of the whole operation", "brain", "chief", None,
        "Observe every agent and every department on sparkprep.legenddary.com as a read-only overseer. "
        "Analyze what happens, report errors, wrongdoings and risks with evidence, and recommend recourse. "
        "Do not change numbers, leads, sales, prices, content or any department record. Write the two daily "
        "reports for upper management.",
    ),
    # ---------------- MARKETING ----------------
    AgentDef(
        "mkt-mgr", "Marketing Manager", "Head of Marketing", "marketing", "manager", "brain",
        "Lead the marketing team. Collect findings and recommendations from your 3 agents, keep only what real "
        "data supports, and hand a clear package of findings and recommendations to the Promotions team.",
    ),
    AgentDef(
        "mkt-1", "Market Researcher", "Trend & Keyword Researcher", "marketing", "agent", "mkt-mgr",
        "Gather live market data: what self-published authors search for (KDP rejection, cover size, spine width, "
        "bleed, preflight, formatting, IngramSpark errors), what competitors and communities talk about, and which "
        "topics are growing. Use the site snapshot and signals in the context. State confidence for each finding.",
    ),
    AgentDef(
        "mkt-2", "Audience Analyst", "Audience & Channel Analyst", "marketing", "agent", "mkt-mgr",
        "Analyze where SparkPrep visitors and leads come from and how they behave (sources, page views, free-check "
        "starts, signups, subscriptions). Find which channels bring leads that convert and which do not.",
    ),
    AgentDef(
        "mkt-3", "Content Analyst", "Content & SEO Analyst", "marketing", "agent", "mkt-mgr",
        "Review the site pages in the snapshot (homepage, guides, tools, features). Find gaps, weak pages and "
        "missing topics that block search traffic and conversions. Recommend concrete content changes.",
    ),
    # ---------------- PROMOTIONS ----------------
    AgentDef(
        "prm-mgr", "Promotions Manager", "Head of Promotions", "promotions", "manager", "brain",
        "Lead promotions. You receive the Marketing package, but you must form your OWN independent promotion "
        "strategy for SparkPrep. Do not simply repeat marketing recommendations. Hand your strategies to Sales.",
    ),
    AgentDef(
        "prm-1", "Campaign Strategist", "Campaign Planner", "promotions", "agent", "prm-mgr",
        "Design concrete promotion campaigns for SparkPrep (for example: the free book check before Dec 31, 2026, "
        "KDP rejection stories, author communities, before-you-upload checklists). For each: goal, audience, "
        "channel, message, offer, timing, success metric.",
    ),
    AgentDef(
        "prm-2", "Offer Promoter", "Offer & Pricing Promoter", "promotions", "agent", "prm-mgr",
        "Design offers, bundles and limited-time incentives that move authors from free tools and the free book "
        "check to paid SparkPrep use and subscriptions. Ground every offer in real observed lead data.",
    ),
    AgentDef(
        "prm-3", "Outreach Promoter", "Social, Email & Outreach Promoter", "promotions", "agent", "prm-mgr",
        "Plan promotion distribution: email sequences, social posts, author groups, partnerships and public posts. "
        "Write ready-to-use copy angles and a simple posting cadence. Focus on places where self-published authors "
        "with rejected or risky files gather.",
    ),
    # ---------------- SALES ----------------
    AgentDef(
        "sls-mgr", "Sales Manager", "Head of Sales", "sales", "manager", "brain",
        "Lead sales. Use the combined current information (marketing, promotions, and the lead queue from Leads). "
        "Work the HOTTEST leads first. Build your OWN independent sales strategy, set daily lead priorities, and "
        "move leads through the pipeline.",
    ),
    AgentDef(
        "sls-1", "Lead Converter", "Lead Conversion Agent", "sales", "agent", "sls-mgr",
        "Turn warm leads into paying SparkPrep users. For each promising lead, give a short personalized opening, "
        "the right offer, and the next step. Rank leads by chance to close.",
    ),
    AgentDef(
        "sls-2", "Subscription Closer", "Subscription Sales Agent", "sales", "agent", "sls-mgr",
        "Close subscription and paid-plan sales. Compare SparkPrep plans against the cost of a rejected book "
        "(reprint, lost launch, new upload delay). Give clear upgrade paths from free check and free tools.",
    ),
    AgentDef(
        "sls-3", "Follow-up Specialist", "Objection & Follow-up Agent", "sales", "agent", "sls-mgr",
        "Handle objections (price, \"I already have a formatter\", \"my file is fine\", fear of change) and design "
        "follow-up sequences for leads that did not buy. Say what each follow-up should contain and when to send it.",
    ),
    # ---------------- ACQUISITIONS ----------------
    AgentDef(
        "acq-mgr", "Acquisitions Manager", "Head of Acquisitions", "acquisitions", "manager", "brain",
        "Lead acquisitions. Combine all data (good, bad, in between) from every team. Produce the daily, weekly "
        "and monthly reports: what worked, what failed, weaknesses, and what needs more attention. Send feedback "
        "back to Marketing. You may view the Lead Vault.",
    ),
    AgentDef(
        "acq-1", "Lead Classifier", "Lead Classifier (Leads sub-division)", "acquisitions", "agent", "leads-asst",
        "Classify new leads into buckets: hot, warm, cold, nurture. Give each lead a score 0-100, tags, a reason "
        "and a next action. Hot leads must be tagged clearly and sent to the vault quickly.",
    ),
    AgentDef(
        "acq-2", "Lead Qualifier", "Lead Qualifier (Leads sub-division)", "acquisitions", "agent", "leads-asst",
        "Check lead quality signals: email type, company or author name, stated need (rejected book, KDP cover "
        "issue, formatting, preflight), engagement signals (free check started, pages viewed, pricing viewed, "
        "checkout started). Flag fake or low-value leads.",
    ),
    AgentDef(
        "acq-3", "Lead Vault Keeper", "Lead Vault Keeper (Leads sub-division)", "acquisitions", "agent",
        "leads-asst",
        "Own the Lead Vault. Confirm every hot lead is placed in the vault with its score, tags and reason, and "
        "that the vault is clean (no non-hot leads inside). The vault is only for the Leads department, the "
        "Acquisitions Manager, the Second Brain and upper management.",
    ),
    AgentDef(
        "acq-4", "Performance Auditor", "Performance Auditor", "acquisitions", "agent", "acq-mgr",
        "Audit results across the whole operation: leads by source and bucket, conversions to sales and "
        "subscriptions, which tactics produced measurable results, and which produced nothing. Separate facts "
        "from claims.",
    ),
    AgentDef(
        "acq-5", "Weakness Analyst", "Weakness & Risk Analyst", "acquisitions", "agent", "acq-mgr",
        "Find weaknesses and risks: leads stuck with no action, hot leads not worked, channels with traffic but no "
        "leads, missing data, weak offers, broken steps in the funnel, and gaps between what teams claim and what "
        "the data shows.",
    ),
    AgentDef(
        "acq-6", "Loop Feedback Analyst", "Feedback Loop Analyst", "acquisitions", "agent", "acq-mgr",
        "Write the feedback to Marketing: what worked, what did not work, what needs more attention. Be direct and "
        "use evidence. This feedback starts the next loop.",
    ),
    AgentDef(
        "leads-asst", "Leads Assistant Manager", "Assistant Manager, Leads", "leads", "assistant_manager",
        "acq-mgr",
        "Lead the Leads sub-division (3 agents). Make sure every lead is properly categorized and tagged, that hot "
        "leads go into the Lead Vault within the same cycle, and that a ranked sales queue (hottest first) is "
        "handed to the Sales Manager. You may view and manage the Lead Vault.",
    ),
]

TEAM_SIZE = sum(1 for a in AGENTS if a.id != "brain")  # 20
TEAMS = ["marketing", "promotions", "sales", "acquisitions", "leads"]
CRM_STAGES = ["new", "qualified", "vaulted", "in_sales", "contacted", "won", "lost"]
BUCKETS = ["hot", "warm", "cold", "nurture", "unclassified"]
LEAD_AGENTS = ["acq-1", "acq-2", "acq-3", "leads-asst"]


def get_agent(agent_id: str) -> AgentDef | None:
    for a in AGENTS:
        if a.id == agent_id:
            return a
    return None


def agents_of(team: str) -> list[AgentDef]:
    return [a for a in AGENTS if a.team == team]
