"""SparkPrep's own traffic tracker (owner's ask, 2026-11-08): who comes through the site, real people vs bots,
where they came from, which pages they read, and how many signed up or claimed the free audit.

Privacy-friendly on purpose, so the site needs no cookie banner:
- no cookies and nothing stored in the visitor's browser;
- the raw IP address is never saved. A visitor is a one-way hash of (secret salt + day + IP + browser), so the
  same person counts once per day and can't be followed from one day to the next.

Every page on the site (the React app and the static guide/calculator pages) loads /track.js, which sends one
small beacon per page view to POST /api/pv. The owner reads the numbers at /admin/traffic (admin only).
"""
import hashlib
import os
import re
import time

import jwt
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Body, Depends, HTTPException, Request

SITE_HOSTS = ("sparkprep.legenddary.com", "sparkprep-live.pages.dev", "sparkprepfinal.pages.dev", "localhost")
MAX_HITS_PER_IP_PER_HOUR = 300   # a real reader never gets close; stops one script filling the database
MAX_DAYS = 90

BOT_RE = re.compile(
    r"bot\b|bot/|spider|crawl|slurp|bingpreview|mediapartners|headless|phantom|puppeteer|playwright|selenium|"
    r"lighthouse|pagespeed|gtmetrix|pingdom|uptime|monitor|python-|curl/|wget/|httpx|axios/|go-http|java/|okhttp|"
    r"scrapy|facebookexternalhit|embedly|preview|validator|checker|feedfetcher|google-inspectiontool|googleother|"
    r"chatgpt|gptbot|claude|anthropic|perplexity|bytespider|petalbot|yandex|baidu|semrush|ahrefs|mj12|dotbot",
    re.I)
BOT_NAMES = [("Googlebot", r"googlebot|google-inspectiontool|googleother|adsbot-google"), ("Bing", r"bingbot|bingpreview"),
             ("OpenAI / ChatGPT", r"gptbot|chatgpt|oai-searchbot"), ("Perplexity", r"perplexity"),
             ("Claude", r"claude|anthropic"), ("Meta / Facebook", r"facebookexternalhit|meta-externalagent"),
             ("Ahrefs / Semrush", r"ahrefs|semrush"), ("Headless browser / script", r"headless|puppeteer|playwright|selenium|python-|curl/|wget/")]
CRAWLER_NAMES = {"Googlebot", "Bing", "OpenAI / ChatGPT", "Perplexity", "Claude", "Meta / Facebook", "Ahrefs / Semrush"}
SECOND_BRAIN_RE = re.compile(r"sparkprepsecondbrain|second[\s_-]?brain", re.I)

SOURCE_RULES = [  # (label, kind, host pattern)
    ("Google", "Search", r"(^|\.)google\."), ("Bing", "Search", r"(^|\.)bing\.com"), ("DuckDuckGo", "Search", r"duckduckgo"),
    ("Yahoo", "Search", r"yahoo\."), ("Brave Search", "Search", r"search\.brave"), ("Ecosia", "Search", r"ecosia"),
    ("ChatGPT", "AI", r"chatgpt\.com|openai\.com"), ("Perplexity", "AI", r"perplexity"), ("Claude", "AI", r"claude\.ai"),
    ("Gemini", "AI", r"gemini\.google"), ("Copilot", "AI", r"copilot\.microsoft"),
    ("TikTok", "Social", r"tiktok"), ("YouTube", "Social", r"youtube|youtu\.be"), ("Instagram", "Social", r"instagram"),
    ("X / Twitter", "Social", r"(^|\.)t\.co$|twitter|(^|\.)x\.com"), ("LinkedIn", "Social", r"linkedin|lnkd\.in"),
    ("Facebook", "Social", r"facebook|fb\.com|(^|\.)fb\.me"), ("Pinterest", "Social", r"pinterest|pin\.it"),
    ("Gmail / email", "Email", r"mail\.google|outlook|mail\.yahoo|mailmeteor"),
    ("Legenddary.com", "Own sites", r"legenddary\.com$"),
]

_hits = defaultdict(list)   # ip -> recent timestamps (in memory only; never saved)


def _salt() -> str:
    return os.environ.get("TRAFFIC_SALT") or os.environ.get("JWT_SECRET") or "sparkprep-traffic"


def _today(now=None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d")


def visitor_id(ip: str, ua: str, day: str) -> str:
    return hashlib.sha256(f"{_salt()}|{day}|{ip}|{ua}".encode()).hexdigest()[:16]


def is_bot(ua: str, webdriver: bool = False) -> bool:
    return bool(webdriver) or not ua or bool(BOT_RE.search(ua)) or bool(SECOND_BRAIN_RE.search(ua))


def bot_name(ua: str) -> str:
    for name, pat in BOT_NAMES:
        if re.search(pat, ua or "", re.I):
            return name
    return "Other bot"


def is_second_brain(ua: str, headers=None) -> bool:
    if SECOND_BRAIN_RE.search(ua or ""):
        return True
    h = {str(k).lower(): v for k, v in (headers or {}).items()}
    return bool(h.get("x-agent-key"))


def owner_from_headers(headers, admin_email=None) -> bool:
    """True only when a valid admin access token is present. Never stores the token."""
    raw_admin = admin_email if admin_email is not None else os.environ.get("ADMIN_EMAIL")
    admin = (raw_admin or "").strip().lower()
    secret = os.environ.get("JWT_SECRET") or ""
    if not admin or not secret:
        return False
    h = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    token = ""
    auth = h.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    if not token:
        for part in h.get("cookie", "").split(";"):
            key, _, value = part.strip().partition("=")
            if key == "access_token":
                token = value
                break
    if not token:
        return False
    try:
        payload = jwt.decode(token, secret, algorithms=["HS256"])
        return str(payload.get("email") or "").lower() == admin and payload.get("type") == "access"
    except Exception:  # noqa: BLE001 - bad or expired token is simply not the owner
        return False


def visitor_kind(ua: str, webdriver: bool = False, *, owner: bool = False, second_brain: bool = False) -> str:
    if owner:
        return "owner"
    if second_brain or is_second_brain(ua):
        return "second_brain"
    if is_bot(ua, webdriver):
        return "crawler" if bot_name(ua) in CRAWLER_NAMES else "bot"
    return "real_user"


# Test emails never count as real leads or real free checks. Reserved domains and common test names are enough;
# real owners can still test the forms and see their rows in the raw database.
TEST_EMAIL_DOMAINS = ("example.com", "example.org", "example.net", "test.com", "test.org", "localhost")
TEST_LOCAL_HINTS = ("sparktest", "diag-test", "claude-test", "ux-review", "qa.", "qa_", "qa-")


def is_test_email(email: str) -> bool:
    value = (email or "").strip().lower()
    if "@" not in value:
        return False
    local, _, domain = value.partition("@")
    if domain in TEST_EMAIL_DOMAINS or domain.endswith((".test", ".invalid", ".example")):
        return True
    return any(local.startswith(hint) or hint in local for hint in TEST_LOCAL_HINTS)


# The owner's own accounts never count as outside users. The admin account comes from ADMIN_EMAIL; these three
# Legenddary Outlook accounts are the owner's accounts too.
OWNER_EMAILS = (
    "legenddarybusiness@outlook.coom",
    "legenddaryuniverse@outlook.coom",
    "legenddarytools@outlook.com",
)


def is_owner_email(email: str, admin_email: str | None = None) -> bool:
    """True for the owner's own accounts: the admin account and the Legenddary Outlook accounts."""
    value = (email or "").strip().lower()
    if not value:
        return False
    admin = (admin_email if admin_email is not None else os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    return value in OWNER_EMAILS or (bool(admin) and value == admin)


def is_test_lead(lead: dict) -> bool:
    if not isinstance(lead, dict):
        return False
    if lead.get("is_test") or lead.get("excluded") or lead.get("test"):
        return True
    return is_test_email(lead.get("email") or lead.get("claimed_email") or "")


def is_real_pageview(doc: dict) -> bool:
    """True only for a page view from a real outside visitor (never owner, Second Brain or a bot)."""
    if not isinstance(doc, dict):
        return False
    if doc.get("event", "pageview") != "pageview" or doc.get("bot") or doc.get("excluded"):
        return False
    kind = doc.get("visitor_kind") or "real_user"
    return kind == "real_user"


def device(ua: str) -> str:
    ua = (ua or "").lower()
    if "ipad" in ua or "tablet" in ua:
        return "Tablet"
    if "mobi" in ua or "iphone" in ua or "android" in ua:
        return "Phone"
    return "Computer"


def classify_source(referrer: str, utm_source: str = "") -> tuple:
    """-> (label, kind). utm_source wins (e.g. ?utm_source=tiktok on a bio link)."""
    if utm_source:
        u = utm_source.strip().lower()[:40]
        for label, kind, pat in SOURCE_RULES:
            if re.search(pat, u + ".com") or u == label.lower():
                return label, kind
        return u, "Campaign"
    host = (urlparse(referrer or "").hostname or "").lower()
    if not host:
        return "Direct / typed in", "Direct"
    if host in SITE_HOSTS or host.endswith(".sparkprep-live.pages.dev"):
        return "", "Internal"
    for label, kind, pat in SOURCE_RULES:
        if re.search(pat, host):
            return label, kind
    return host[4:] if host.startswith("www.") else host, "Other websites"


def _clean_path(p: str) -> str:
    p = (p or "/").split("#")[0].split("?")[0][:200] or "/"
    p = re.sub(r"/[0-9a-f]{8,}[0-9a-f-]*", "/:id", p)   # /audit/<uuid>/report -> /audit/:id/report
    return p if p.startswith("/") else "/" + p


def build_router(*, db, require_admin, client_ip, admin_email=None) -> APIRouter:
    router = APIRouter()

    def current_admin() -> str:
        value = admin_email() if callable(admin_email) else admin_email
        return value if value is not None else (os.environ.get("ADMIN_EMAIL") or "")

    @router.post("/pv")
    async def page_view(request: Request):
        """Public beacon from /track.js. Always answers 204-style {"ok": true} so the page never notices."""
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 - sendBeacon text/plain or junk
            return {"ok": False}
        if not isinstance(body, dict):
            return {"ok": False}
        ip = client_ip(request)
        now_s = time.time()
        recent = [t for t in _hits[ip] if t > now_s - 3600]
        if len(recent) >= MAX_HITS_PER_IP_PER_HOUR:
            _hits[ip] = recent
            return {"ok": False}
        recent.append(now_s)
        _hits[ip] = recent
        if len(_hits) > 5000:   # keep the in-memory limiter small
            for k in list(_hits)[:2500]:
                _hits.pop(k, None)

        h = {str(k).lower(): v for k, v in request.headers.items()}
        ua = h.get("user-agent", "")[:300]
        wd = bool(body.get("wd"))
        owner = owner_from_headers(h, current_admin())
        second_brain = is_second_brain(ua, h)
        ¥¹€ôÙ¥Í¥Ñ½É}­¥¹¡Õ„°Ý°½Ý¹•Èõ½Ý¹•È°Í•½¹‘}‰É…¥¸õÍ•½¹‘}‰É…¥¸¤(€€€€€€€¹½Ü€ô‘…Ñ•Ñ¥µ”¹¹½Ü¡Ñ¥µ•é½¹”¹ÕÑŒ¤(€€€€€€€‘…ä€ô}Ñ½‘…ä¡¹½Ü¤(€€€€€€€•Ù•¹Ð€ôÉ”¹ÍÕˆ¡È‰my„µèÀ´å|µtˆ°€ˆˆ°ÍÑÈ¡‰½‘ä¹•Ð ‰”ˆ¤½È€‰Á…•Ù¥•Üˆ¤¹±½Ý•È ¤¥lèÐÁt½È€‰Á…•Ù¥•Üˆ(€€€€€€€É•˜€ôÍÑÈ¡‰½‘ä¹•Ð ‰Èˆ¤½È€ˆˆ¥lèÌÀÁt(€€€€€€€Í½ÕÉ”°Í½ÕÉ•}­¥¹€ô±…ÍÍ¥™å}Í½ÕÉ”¡É•˜°ÍÑÈ¡‰½‘ä¹•Ð ‰ÕÌˆ¤½È€ˆˆ¤¤(€€€€€€€‰½Ð€ô¥Í}‰½Ð¡Õ„°Ý¤(€€€€€€€¡½ÍÐ€ô€¡ÍÑÈ¡‰½‘ä¹•Ð ‰ ˆ¤½È€ˆˆ¥lèàÁt¤¹±½Ý•È ¤(€€€€€€€Á…Ñ €ô}±•…¹}Á…Ñ ¡ÍÑÈ¡‰½‘ä¹•Ð ‰Àˆ¤½È€ˆ¼ˆ¤¤(€€€€€€€¥˜¡½ÍÐ…¹¡½ÍÐ¹½Ð¥¸M%Q}!=MQL…¹¹½Ð¡½ÍÐ¹•¹‘ÍÝ¥Ñ  ˆ¹Á…•Ì¹‘•Øˆ¤è(€€€€€€€€€€€Á…Ñ €ô¡½ÍÐ¹ÍÁ±¥Ð ˆ¸ˆ¥lÁt€¬€ˆèˆ€¬Á…Ñ €€€ŒÑ½Á¥ŒÍÕ‰‘½µ…¥¸Í¥Ñ•Ì°”¹œ¸ÍÁ…É­ÁÉ•Á±…¹‘¥¹™¥àè¼(€€€€€€€‘½Œ€ôì(€€€€€€€€€€€€‰‘…äˆè‘…ä°€‰…Ðˆè¹½Ü¹¥Í½™½Éµ…Ð ¤°€‰•Ù•¹Ðˆè•Ù•¹Ð°€‰Á…Ñ ˆèÁ…Ñ °(€€€€€€€€€€€€‰¡½ÍÐˆè¡½ÍÐ°€‰Í½ÕÉ”ˆèÍ½ÕÉ”°€‰Í½ÕÉ•}­¥¹ˆèÍ½ÕÉ•}­¥¹°(€€€€€€€€€€€€‰É•™}¡½ÍÐˆè€¡ÕÉ±Á…ÉÍ”¡É•˜¤¹¡½ÍÑ¹…µ”½È€ˆˆ¥lèàÁt°€‰…µÁ…¥¸ˆèÍÑÈ¡‰½‘ä¹•Ð ‰ÕŒˆ¤½È€ˆˆ¥lèØÁt°(€€€€€€€€€€€€‰Ù¥Í¥Ñ½ÈˆèÙ¥Í¥Ñ½É}¥¡¥À°Õ„°‘…ä¤°€‰‰½Ðˆè‰½Ð°€‰‰½Ñ}¹…µ”ˆè‰½Ñ}¹…µ”¡Õ„¤¥˜‰½Ð•±Í”€ˆˆ°(€€€€€€€€€€€€‰Ù¥Í¥Ñ½É}­¥¹ˆè­¥¹°€‰É•ÅÕ•ÍÑ}¥ˆèÍÑÈ¡•Ñ…ÑÑÈ¡É•ÅÕ•ÍÐ¹ÍÑ…Ñ”°€‰ÍÁ}É•ÅÕ•ÍÑ}¥ˆ°€ˆˆ¤½È€ˆˆ¤°(€€€€€€€€€€€€‰‘•Ù¥”ˆè‘•Ù¥”¡Õ„¤°€‰½Õ¹ÑÉäˆè€¡É•ÅÕ•ÍÐ¹¡•…‘•ÉÌ¹•Ð ‰˜µ¥Á½Õ¹ÑÉäˆ¤½È€ˆˆ¥lèÉt¹ÕÁÁ•È ¤°(€€€€€€€€€€€€‰±…‰•°ˆèÍÑÈ¡‰½‘ä¹•Ð ‰°ˆ¤½È€ˆˆ¥lèàÁt°(€€€€€€€ô(€€€€€€€…Ý…¥Ð‘ˆ¹Á…•Ù¥•ÝÌ¹¥¹Í•ÉÑ}½¹”¡‘½Œ¤(€€€€€€€É•ÑÕÉ¸ì‰½¬ˆèQÉÕ•ô((€€€É½ÕÑ•È¹•Ð ˆ½…‘µ¥¸½ÑÉ…™™¥Œˆ¤(€€€…Íå¹Œ‘•˜ÑÉ…™™¥}ÍÑ…ÑÌ¡‘…åÌè¥¹Ð€ô€Ü°|è‘¥Ð€ô•Á•¹‘Ì¡É•ÅÕ¥É•}…‘µ¥¸¤¤è(€€€€€€€‘…åÌ€ôµ…à Ä°µ¥¸¡¥¹Ð¡‘…åÌ¤°5a}eL¤¤(€€€€€€€¹½Ü€ô‘…Ñ•Ñ¥µ”¹¹½Ü¡Ñ¥µ•é½¹”¹ÕÑŒ¤(€€€€€€€‘…å}±¥ÍÐ€ôm}Ñ½‘…ä¡¹½Ü€´Ñ¥µ•‘•±Ñ„¡‘…åÌõ¤¤¤™½È¤¥¸É…¹”¡‘…åÌ€´€Ä°€´Ä°€´Ä¥t(€€€€€€€‘½Ì€ômt(€€€€€€€™½È¥¸‘…å}±¥ÍÐè(€€€€€€€€€€€…Íå¹Œ™½È‘½Œ¥¸‘ˆ¹Á…•Ù¥•ÝÌ¹™¥¹¡ì‰‘…äˆè‘ô¤è(€€€€€€€€€€€€€€€‘½Œ¹Á½À ‰}¥ˆ°9½¹”¤(€€€€€€€€€€€€€€€‘½Ì¹…ÁÁ•¹¡‘½Œ¤(€€€€€€€É•ÑÕÉ¸…Ý…¥ÐÍÕµµ…É¥é”¡‘ˆ°‘½Ì°‘…å}±¥ÍÐ°¹½Ü°…‘µ¥¹}•µ…¥°õÕÉÉ•¹Ñ}…‘µ¥¸ ¤¤((€€€É½ÕÑ•È¹Á½ÍÐ ˆ½…‘µ¥¸½ÑÉ…™™¥Œ½µ…É¬µ½Ý¹•Èˆ¤(€€€…Íå¹Œ‘•˜µ…É­}½Ý¹•É}Ù¥Í¥ÑÌ¡Á…å±½…è‘¥Ð€ô	½‘ä¡‘•™…Õ±Ðõíô¤°|è‘¥Ð€ô•Á•¹‘Ì¡É•ÅÕ¥É•}…‘µ¥¸¤¤è(€€€€€€€€ˆˆ‰=Ý¹•Èµ½¹±ä±•…¹ÕÀèµ…É¬­¹½Ý¸½Ý¹•È½¥¹Ñ•É¹…°Ù¥Í¥Ñ½È¡…Í¡•ÌÍ¼Ñ¡•ä¹•Ù•È½Õ¹Ð…ÌÉ•…°ÑÉ…™™¥Œ¸ˆˆˆ(€€€€€€€É…Ü€ôÁ…å±½…¹•Ð ‰Ù¥Í¥Ñ½É}¥‘Ìˆ¤¥˜¥Í¥¹ÍÑ…¹”¡Á…å±½…°‘¥Ð¤•±Í”mt(€€€€€€€¥‘Ì€ôÍ½ÉÑ•¡íÍÑÈ¡Ø¤¹ÍÑÉ¥À ¥lèØÑt™½ÈØ¥¸€¡É…Ü½Èmt¤¥˜ÍÑÈ¡Ø¤¹ÍÑÉ¥À ¥ô¥lèÈÀÁt(€€€€€€€¥˜¹½Ð¥‘Ìè(€€€€€€€€€€€É…¥Í”!QQAá•ÁÑ¥½¸ ÐÀÀ°€‰Ù¥Í¥Ñ½É}¥‘Ì¥ÌÉ•ÅÕ¥É•ˆ¤(€€€€€€€É•…Í½¸€ôÍÑÈ ¡Á…å±½…½Èíô¤¹•Ð ‰É•…Í½¸ˆ¤½È€‰½Ý¹•ÈÙ¥Í¥Ðˆ¥lèÄØÁt(€€€€€€€ÕÁ‘…Ñ”€ôìˆ‘Í•Ðˆèì‰Ù¥Í¥Ñ½É}­¥¹ˆè€‰½Ý¹•Èˆ°€‰•á±Õ‘•ˆèQÉÕ”°€‰•á±Õ‘•}É•…Í½¸ˆè€‰½Ý¹•Èˆ°(€€€€€€€€€€€€€€€€€€€€€€€€€€€‰½Ý¹•É}µ…É­•‘}…Ðˆè‘…Ñ•Ñ¥µ”¹¹½Ü¡Ñ¥µ•é½¹”¹ÕÑŒ¤¹¥Í½™½Éµ…Ð ¤°€‰½Ý¹•É}µ…É­•‘}É•…Í½¸ˆèÉ•…Í½¹õô(€€€€€€€ÁØ€ô…Ý…¥Ð‘ˆ¹Á…•Ù¥•ÝÌ¹ÕÁ‘…Ñ•}µ…¹ä¡ì‰Ù¥Í¥Ñ½Èˆèìˆ‘¥¸ˆè¥‘Íõô°ÕÁ‘…Ñ”¤(€€€€€€€ÑÉ½Õ‰±”€ô…Ý…¥Ð‘ˆ¹Í¥Ñ•}ÑÉ½Õ‰±”¹ÕÁ‘…Ñ•}µ…¹ä¡ì‰Ù¥Í¥Ñ½Èˆèìˆ‘¥¸ˆè¥‘Íõô°ÕÁ‘…Ñ”¤(€€€€€€€É•ÑÕÉ¸ì‰½¬ˆèQÉÕ”°€‰Ù¥Í¥Ñ½É}¥‘Ìˆè¥‘Ì°€‰Á…•Ù¥•ÝÍ}µ…É­•ˆè¥¹Ð¡•Ñ…ÑÑÈ¡ÁØ°€‰µ½‘¥™¥•‘}½Õ¹Ðˆ°€À¤¤°(€€€€€€€€€€€€€€€€‰ÑÉ½Õ‰±•}µ…É­•ˆè¥¹Ð¡•Ñ…ÑÑÈ¡ÑÉ½Õ‰±”°€‰µ½‘¥™¥•‘}½Õ¹Ðˆ°€À¤¥ô((€€€¥µÁ½ÉÐÁ…ÍÍÝ½É‘}É•Í•Ð(€€€É½ÕÑ•È¹¥¹±Õ‘•}É½ÕÑ•È¡Á…ÍÍÝ½É‘}É•Í•Ð¹‰Õ¥±‘}É½ÕÑ•È¡‘ˆõ‘ˆ°É•ÅÕ¥É•}…‘µ¥¸õÉ•ÅÕ¥É•}…‘µ¥¸¤¤(€€€Á…ÍÍÝ½É‘}É•Í•Ð¹¡½½­}Í•ÉÙ•É}•ÉÉ½ÉÌ¡‘ˆ¤((€€€É•ÑÕÉ¸É½ÕÑ•È(()…Íå¹Œ‘•˜ÍÕµµ…É¥é”¡‘ˆ°‘½Ì°‘…å}±¥ÍÐ°¹½Ü°…‘µ¥¹}•µ…¥°ôˆˆ¤è(€€€…‘µ¥¸€ô€¡…‘µ¥¹}•µ…¥°½È€ˆˆ¤¹ÍÑÉ¥À ¤¹±½Ý•È ¤((€€€‘•˜­¥¹¡¤è(€€€€€€€É•ÑÕÉ¸¹•Ð ‰Ù¥Í¥Ñ½É}­¥¹ˆ¤½È€ ‰‰½Ðˆ¥˜¹•Ð ‰‰½Ðˆ¤•±Í”€‰É•…±}ÕÍ•Èˆ¤((€€€‘•˜É•…°¡¤è(€€€€€€€É•ÑÕÉ¸­¥¹¡¤€ôô€‰É•…±}ÕÍ•Èˆ…¹¹½Ð¹•Ð ‰•á±Õ‘•ˆ¤((€€€¡Õµ…¹Ì€ôm™½È¥¸‘½Ì¥˜É•…°¡¥t(€€€‰½ÑÌ€ôm™½È¥¸‘½Ì¥˜­¥¹¡¤¥¸€ ‰‰½Ðˆ°€‰É…Ý±•Èˆ¥t(€€€Ù¥•ÝÌ€ôm™½È¥¸¡Õµ…¹Ì¥˜¹•Ð ‰•Ù•¹Ðˆ¤€ôô€‰Á…•Ù¥•Ü‰t(€€€‰å}­¥¹€ôíô(€€€™½È¹…µ”¥¸€‰É•…±}ÕÍ•Èˆ°€‰½Ý¹•Èˆ°€‰Í•½¹‘}‰É…¥¸ˆ°€‰É…Ý±•Èˆ°€‰‰½Ðˆè(€€€€€€€¥˜¹…µ”€ôô€‰É•…±}ÕÍ•Èˆè(€€€€€€€€€€€É½ÝÌ€ôm™½È¥¸‘½Ì¥˜É•…°¡¤…¹¹•Ð ‰•Ù•¹Ðˆ¤€ôô€‰Á…•Ù¥•Ü‰t(€€€€€€€•±Í”è(€€€€€€€€€€€É½ÝÌ€ôm™½È¥¸‘½Ì¥˜­¥¹¡¤€ôô¹…µ”…¹¹•Ð ‰•Ù•¹Ðˆ¤€ôô€‰Á…•Ù¥•Ü‰t(€€€€€€€‰å}­¥¹‘m¹…µ•t€ôì‰Ù¥Í¥Ñ½ÉÌˆè±•¸¡ì¡‘l‰‘…ä‰t°‘l‰Ù¥Í¥Ñ½È‰t¤™½È¥¸É½ÝÍô¤°€‰Á…•}Ù¥•ÝÌˆè±•¸¡É½ÝÌ¥ô(€€€Á•É}‘…ä€ôíèì‰‘…äˆè°€‰Ù¥Í¥Ñ½ÉÌˆèÍ•Ð ¤°€‰Ù¥•ÝÌˆè€À°€‰‰½ÑÌˆè€Áô™½È¥¸‘…å}±¥ÍÑô(€€€™½È¥¸Ù¥•ÝÌè(€€€€€€€É½Ü€ôÁ•É}‘…ä¹•Ð¡‘l‰‘…ä‰t¤(€€€€€€€¥˜É½Üè(€€€€€€€€€€€É½Ýl‰Ù¥•ÝÌ‰t€¬ô€Ä(€€€€€€€€€€€É½Ýl‰Ù¥Í¥Ñ½ÉÌ‰t¹…‘¡‘l‰Ù¥Í¥Ñ½È‰t¤(€€€™½È¥¸‰½ÑÌè(€€€€€€€¥˜‘l‰‘…ä‰t¥¸Á•É}‘…ä…¹¹•Ð ‰•Ù•¹Ðˆ¤€ôô€‰Á…•Ù¥•Üˆè(€€€€€€€€€€€Á•É}‘…åm‘l‰‘…ä‰ul‰‰½ÑÌ‰t€¬ô€Ä(€€€Í•É¥•Ì€ômì‰‘…äˆèÉl‰‘…ä‰t°€‰Ù¥Í¥Ñ½ÉÌˆè±•¸¡Él‰Ù¥Í¥Ñ½ÉÌ‰t¤°€‰Ù¥•ÝÌˆèÉl‰Ù¥•ÝÌ‰t°€‰‰½ÑÌˆèÉl‰‰½ÑÌ‰uô™½ÈÈ¥¸Á•É}‘…ä¹Ù…±Õ•Ì ¥t((€€€€Œ€‰Ù¥Í¥Ðˆ€ô½¹”Ù¥Í¥Ñ½ÈÌ™¥ÉÍÐÁ…”Ñ¡…Ð‘…äìÑ¡…ÐÌÝ¡•É”Ñ¡•¥ÈÍ½ÕÉ”¥Ì­¹½Ý¸¸(€€€™¥ÉÍÐ€ôíô(€€€™½È¥¸Í½ÉÑ•¡Ù¥•ÝÌ°­•äõ±…µ‰‘„àèál‰…Ð‰t¤è(€€€€€€€­•ä€ô€¡‘l‰‘…ä‰t°‘l‰Ù¥Í¥Ñ½È‰t¤(€€€€€€€¥˜­•ä¹½Ð¥¸™¥ÉÍÐ…¹¹•Ð ‰Í½ÕÉ•}­¥¹ˆ¤€„ô€‰%¹Ñ•É¹…°ˆè(€€€€€€€€€€€™¥ÉÍÑm­•åt€ô(€€€±…¹‘¥¹œ€ô½Õ¹Ñ•È¡‘l‰Á…Ñ ‰t™½È¥¸™¥ÉÍÐ¹Ù…±Õ•Ì ¤¤(€€€Í½ÕÉ•Ì€ô½Õ¹Ñ•È¡‘l‰Í½ÕÉ”‰t™½È¥¸™¥ÉÍÐ¹Ù…±Õ•Ì ¤¤(€€€­¥¹‘Ì€ô½Õ¹Ñ•È¡‘l‰Í½ÕÉ•}­¥¹‰t™½È¥¸™¥ÉÍÐ¹Ù…±Õ•Ì ¤¤(€€€™¥Ù•}µ¥¹}…¼€ô€¡¹½Ü€´Ñ¥µ•‘•±Ñ„¡µ¥¹ÕÑ•ÌôÔ¤¤¹¥Í½™½Éµ…Ð ¤((€€€•Ù•¹ÑÌ€ô½Õ¹Ñ•È ¡‘l‰•Ù•¹Ð‰t°¹•Ð ‰±…‰•°ˆ¤½È€ˆˆ¤™½È¥¸¡Õµ…¹Ì¥˜¹•Ð ‰•Ù•¹Ðˆ¤€„ô€‰Á…•Ù¥•Üˆ¤(€€€ÍÑ…ÉÐ€ô‘…å}±¥ÍÑlÁt(€€€Í¥¹ÕÁÌ°™É••}…Õ‘¥ÑÌ°•µ…¥±Ì€ô€À°€À°½Õ¹Ñ•È ¤(€€€…Íå¹Œ™½ÈÔ¥¸‘ˆ¹ÕÍ•ÉÌ¹™¥¹¡íô¤è(€€€€€€€•µ…¥°€ô€¡Ô¹•Ð ‰•µ…¥°ˆ¤½È€ˆˆ¤¹ÍÑÉ¥À ¤¹±½Ý•È ¤(€€€€€€€¥˜Ô¹•Ð ‰¥Í}Õ•ÍÐˆ¤½È¥Í}Ñ•ÍÑ}•µ…¥°¡•µ…¥°¤½È€¡…‘µ¥¸…¹•µ…¥°€ôô…‘µ¥¸¤è(€€€€€€€€€€€½¹Ñ¥¹Õ”(€€€€€€€¥˜ÍÑÈ¡Ô¹•Ð ‰É•…Ñ•‘}…Ðˆ°€ˆˆ¤¥lèÄÁt€øôÍÑ…ÉÐè(€€€€€€€€€€€Í¥¹ÕÁÌ€¬ô€Ä(€€€…Íå¹Œ™½ÈŒ¥¸‘ˆ¹™É••}…Õ‘¥Ñ}±…¥µÌ¹™¥¹¡íô¤è(€€€€€€€¥˜¥Í}Ñ•ÍÑ}•µ…¥°¡Œ¹•Ð ‰•µ…¥°ˆ¤½ÈŒ¹•Ð ‰±…¥µ•‘}•µ…¥°ˆ¤½È€ˆˆ¤è(€€€€€€€€€€€½¹Ñ¥¹Õ”(€€€€€€€¥˜ÍÑÈ¡Œ¹•Ð ‰±…¥µ•‘}…Ðˆ°€ˆˆ¤¥lèÄÁt€øôÍÑ…ÉÐè(€€€€€€€€€€€™É••}…Õ‘¥ÑÌ€¬ô€Ä(€€€…Íå¹Œ™½È±•…¥¸‘ˆ¹±•…‘Ì¹™¥¹¡íô¤è(€€€€€€€¥˜¥Í}Ñ•ÍÑ}•µ…¥°¡±•…¹•Ð ‰•µ…¥°ˆ¤½È€ˆˆ¤è(€€€€€€€€€€€½¹Ñ¥¹Õ”(€€€€€€€¥˜ÍÑÈ¡±•…¹•Ð ‰™¥ÉÍÑ}Í••¸ˆ°€ˆˆ¤¥lèÄÁt€øôÍÑ…ÉÐè(€€€€€€€€€€€•µ…¥±Íl¡±•…¹•Ð ‰Í½ÕÉ•Ìˆ¤½Èl‰Õ¹­¹½Ý¸‰t¥lÁut€¬ô€Ä((€€€É••¹Ð€ôÍ½ÉÑ•¡Ù¥•ÝÌ°­•äõ±…µ‰‘„àèál‰…Ð‰t°É•Ù•ÉÍ”õQÉÕ”¥lèÐÁt(€€€É•ÑÕÉ¸ì(€€€€€€€€‰‘…åÌˆè±•¸¡‘…å}±¥ÍÐ¤°€‰™É½´ˆè‘…å}±¥ÍÑlÁt°€‰Ñ¼ˆè‘…å}±¥ÍÑl´Åt°(€€€€€€€€‰Ñ½Ñ…±Ìˆèì(€€€€€€€€€€€€‰Ù¥Í¥Ñ½ÉÌˆèÍÕ´¡Íl‰Ù¥Í¥Ñ½ÉÌ‰t™½ÈÌ¥¸Í•É¥•Ì¤°€‰Á…•}Ù¥•ÝÌˆè±•¸¡Ù¥•ÝÌ¤°€‰‰½Ñ}Ù¥•ÝÌˆèÍÕ´¡Íl‰‰½ÑÌ‰t™½ÈÌ¥¸Í•É¥•Ì¤°(€€€€€€€€€€€€‰±¥Ù•}¹½Üˆè±•¸¡í‘l‰Ù¥Í¥Ñ½È‰t™½È¥¸Ù¥•ÝÌ¥˜‘l‰…Ð‰t€øô™¥Ù•}µ¥¹}…½ô¤°(€€€€€€€€€€€€‰Í¥¹ÕÁÌˆèÍ¥¹ÕÁÌ°€‰™É••}…Õ‘¥ÑÍ}±…¥µ•ˆè™É••}…Õ‘¥ÑÌ°€‰•µ…¥±Í}½±±•Ñ•ˆèÍÕ´¡•µ…¥±Ì¹Ù…±Õ•Ì ¤¤°(€€€€€€€ô°(€€€€€€€€‰‰å}­¥¹ˆè‰å}­¥¹°(€€€€€€€€‰‰å}‘…äˆèÍ•É¥•Ì°(€€€€€€€€‰Ñ½Á}Á…•Ìˆè½Õ¹Ñ•È¡‘l‰Á…Ñ ‰t™½È¥¸Ù¥•ÝÌ¤¹µ½ÍÑ}½µµ½¸ ÈÔ¤°(€€€€€€€€‰±…¹‘¥¹}Á…•Ìˆè±…¹‘¥¹œ¹µ½ÍÑ}½µµ½¸ ÄÔ¤°(€€€€€€€€‰Í½ÕÉ•ÌˆèÍ½ÕÉ•Ì¹µ½ÍÑ}½µµ½¸ ÈÀ¤°(€€€€€€€€‰Í½ÕÉ•}­¥¹‘Ìˆè­¥¹‘Ì¹µ½ÍÑ}½µµ½¸ ¤°(€€€€€€€€‰‘•Ù¥•Ìˆè½Õ¹Ñ•È¡‘l‰‘•Ù¥”‰t™½È¥¸™¥ÉÍÐ¹Ù…±Õ•Ì ¤¤¹µ½ÍÑ}½µµ½¸ ¤°(€€€€€€€€‰½Õ¹ÑÉ¥•Ìˆè½Õ¹Ñ•È¡¹•Ð ‰½Õ¹ÑÉäˆ¤½È€ˆüˆ™½È¥¸™¥ÉÍÐ¹Ù…±Õ•Ì ¤¤¹µ½ÍÑ}½µµ½¸ ÄÀ¤°(€€€€€€€€‰‰½ÑÌˆè½Õ¹Ñ•È¡¹•Ð ‰‰½Ñ}¹…µ”ˆ¤½È€‰=Ñ¡•È‰½Ðˆ™½È¥¸‰½ÑÌ¤¹µ½ÍÑ}½µµ½¸ ÄÀ¤°(€€€€€€€€‰•Ù•¹ÑÌˆèmì‰•Ù•¹Ðˆè”°€‰±…‰•°ˆè°°€‰½Õ¹Ðˆè¹ô™½È€¡”°°¤°¸¥¸•Ù•¹ÑÌ¹µ½ÍÑ}½µµ½¸ ÈÀ¥t°(€€€€€€€€‰•µ…¥±Í}‰å}Í½ÕÉ”ˆè•µ…¥±Ì¹µ½ÍÑ}½µµ½¸ ¤°(€€€€€€€€‰É••¹Ðˆèmì‰…Ðˆè‘l‰…Ð‰t°€‰Á…Ñ ˆè‘l‰Á…Ñ ‰t°€‰Í½ÕÉ”ˆè‘l‰Í½ÕÉ”‰t½È€ˆ¡±¥­•Ý¥Ñ¡¥¸Í¥Ñ”¤ˆ°(€€€€€€€€€€€€€€€€€€€€‰‘•Ù¥”ˆè‘l‰‘•Ù¥”‰t°€‰½Õ¹ÑÉäˆè¹•Ð ‰½Õ¹ÑÉäˆ°€ˆˆ¥ô™½È¥¸É••¹Ñt°(€€€ô(