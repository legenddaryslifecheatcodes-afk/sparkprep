"""Direct Facebook Page and Instagram Business posting for the LSF Department.

The owner saves a Meta app ID and app secret once, then clicks Connect once.
SparkPrep sends the owner through Facebook Login, receives a long-lived Page
access token, encrypts it, and posts to the Page and its linked Instagram
Business account without an outside posting service.

No token or app secret is ever returned by the API, logged, or stored in plain
text. Tokens are encrypted with Fernet (AES-128-CBC + HMAC) using a key derived
from LSF_TOKEN_KEY, or JWT_SECRET when LSF_TOKEN_KEY is not set.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import html
import json
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse

from . import store

logger = logging.getLogger("sparkprep.second_brain")

META_CONFIG_ID = "lsf_social_meta"
META_CONNECTION_ID = "lsf_meta"
CONNECTIONS = "sb_social_connections"
OAUTH_STATES = "sb_social_oauth_states"
PENDING_CHOICES = "sb_social_pending"
DEFAULT_GRAPH_VERSION = "v27.0"

# Least permissions needed to read the owner's Pages and publish posts and
# Instagram media. No ads, messages or comment permissions are requested.
META_SCOPES = (
    "business_management",
    "instagram_basic",
    "instagram_content_publish",
    "pages_read_engagement",
    "pages_manage_posts",
    "pages_show_list",
)
VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".webm")
_STATE_MINUTES = 15
_PENDING_MINUTES = 10


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None = None) -> str:
    return (value or _now()).isoformat()


def _parse_iso(value) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(value or ""))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (TypeError, ValueError):
        return None


def _graph_version() -> str:
    raw = str(os.environ.get("LSF_META_GRAPH_VERSION") or DEFAULT_GRAPH_VERSION).strip()
    return raw if re.fullmatch(r"v\d+\.\d+", raw) else DEFAULT_GRAPH_VERSION


def _graph_base() -> str:
    return f"https://graph.facebook.com/{_graph_version()}"


def _hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _scrub(text: str) -> str:
    return re.sub(r"(access_token=)[^&\s]+", r"\1[hidden]", str(text or ""))


# ----------------------------------------------------------------------------- safe token storage

def _fernet():
    from cryptography.fernet import Fernet

    secret = str(os.environ.get("LSF_TOKEN_KEY") or os.environ.get("JWT_SECRET") or "").strip()
    if len(secret) < 16:
        raise ValueError("Token encryption is not set. Set LSF_TOKEN_KEY or JWT_SECRET on the server.")
    key = base64.urlsafe_b64encode(hashlib.sha256(("sparkprep-lsf-token-v1:" + secret).encode("utf-8")).digest())
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    return "enc:v1:" + _fernet().encrypt(raw.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if not raw.startswith("enc:v1:"):
        raise ValueError("Stored secret has an unknown format.")
    return _fernet().decrypt(raw[7:].encode("ascii")).decode("utf-8")


def _encrypt_json(obj) -> str:
    return encrypt_secret(json.dumps(obj, separators=(",", ":")))


def _decrypt_json(value: str):
    raw = decrypt_secret(value)
    return json.loads(raw) if raw else {}


# ----------------------------------------------------------------------------- Meta app config + status

async def get_config(db) -> dict:
    doc = await db.settings.find_one({"_id": META_CONFIG_ID}) or {}
    app_id = str(doc.get("app_id") or os.environ.get("LSF_META_APP_ID") or "").strip()
    app_secret = ""
    enc = str(doc.get("app_secret_enc") or "").strip()
    if enc:
        try:
            app_secret = decrypt_secret(enc)
        except Exception:
            app_secret = ""
    if not app_secret:
        app_secret = str(os.environ.get("LSF_META_APP_SECRET") or "").strip()
    return {
        "app_id": app_id,
        "app_secret": app_secret,
        "has_saved_secret": bool(enc),
        "updated_at": doc.get("updated_at") or "",
    }


async def save_config(db, payload: dict, actor: dict | None = None) -> dict:
    payload = payload or {}
    doc = await db.settings.find_one({"_id": META_CONFIG_ID}) or {}
    updates: dict = {}
    if "app_id" in payload:
        app_id = str(payload.get("app_id") or "").strip()
        if app_id and not re.fullmatch(r"\d{5,32}", app_id):
            raise ValueError("Meta App ID must be numbers only. Copy it from Meta App Settings > Basic.")
        if app_id:
            updates["app_id"] = app_id
        elif payload.get("clear_app_id"):
            updates["app_id"] = ""
    if "app_secret" in payload:
        secret = str(payload.get("app_secret") or "").strip()
        if secret:
            try:
                updates["app_secret_enc"] = encrypt_secret(secret)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
        elif payload.get("clear_app_secret"):
            updates["app_secret_enc"] = ""
    updates["updated_at"] = store.now_iso()
    if doc:
        await db.settings.update_one({"_id": META_CONFIG_ID}, {"$set": updates})
    else:
        await db.settings.insert_one({"_id": META_CONFIG_ID, **updates})
    if actor:
        await store.audit(db, actor, "save_meta_config", META_CONFIG_ID, True,
                          "Meta app settings saved; secrets not logged")
    return await get_config(db)


def redirect_uri_for_request(request=None) -> str:
    override = str(os.environ.get("LSF_META_REDIRECT_URI") or "").strip()
    if override:
        return override
    if request is not None:
        try:
            host = (request.headers.get("x-forwarded-host") or request.headers.get("host")
                    or request.url.netloc or "").split(",")[0].strip()
            scheme = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip().lower()
        except Exception:
            host, scheme = "", "https"
        if host:
            local = host == "localhost" or host.startswith("localhost:") or host.startswith("127.0.0.1") or host.startswith("[::1]")
            if not local:
                scheme = "https"
            return f"{scheme}://{host}/api/second-brain/social/meta/callback"
    return "https://sparkprep.legenddary.com/api/second-brain/social/meta/callback"


async def _load_connection(db) -> tuple[str, dict, str]:
    doc = await db.sb_social_connections.find_one({"id": META_CONNECTION_ID}) or {}
    if doc.get("status") != "connected":
        return "", doc, ""
    enc = str(doc.get("page_token_enc") or "").strip()
    if not enc:
        return "", doc, "Meta is not connected. Connect the Facebook Page again."
    try:
        token = decrypt_secret(enc)
    except Exception:
        return "", doc, "The stored Meta token cannot be read. Connect the Facebook Page again."
    if not token:
        return "", doc, "The stored Meta token is empty. Connect the Facebook Page again."
    return token, doc, ""


async def channel_connected(db, channel: str) -> bool:
    channel = str(channel or "").strip().lower()
    token, doc, _ = await _load_connection(db)
    if not token:
        return False
    if channel == "facebook":
        return bool(doc.get("page_id"))
    if channel == "instagram":
        return bool(doc.get("page_id") and doc.get("ig_user_id"))
    return False


async def public_status(db, request=None) -> dict:
    cfg = await get_config(db)
    token, doc, token_error = await _load_connection(db)
    page_ok = bool(token and doc.get("page_id"))
    ig_ok = bool(page_ok and doc.get("ig_user_id"))
    configured = bool(cfg.get("app_id") and cfg.get("app_secret"))
    return {
        "provider": "meta",
        "label": "Facebook Page and Instagram Business (direct)",
        "configured": configured,
        "app_id": cfg.get("app_id") or "",
        "app_secret_set": bool(cfg.get("app_secret")),
        "redirect_uri": redirect_uri_for_request(request),
        "required_scopes": list(META_SCOPES),
        "graph_version": _graph_version(),
        "page_connected": page_ok,
        "instagram_connected": ig_ok,
        "page_id": str(doc.get("page_id") or "") if page_ok else "",
        "page_name": str(doc.get("page_name") or "") if page_ok else "",
        "ig_user_id": str(doc.get("ig_user_id") or "") if page_ok else "",
        "ig_username": str(doc.get("ig_username") or "") if page_ok else "",
        "connected_at": str(doc.get("connected_at") or "") if page_ok else "",
        "connected_by": str(doc.get("connected_by") or "") if page_ok else "",
        "token_error": token_error,
        "connected_channels": ([*(["facebook"] if page_ok else []), *(["instagram"] if ig_ok else [])]),
    }


# ----------------------------------------------------------------------------- HTTP + OAuth

async def _http_request(method: str, url: str, *, headers=None, data=None, params=None) -> tuple[bool, dict, str]:
    """Call Meta. Never logs or returns a token. Tests replace this function."""
    import httpx

    timeout = 20.0
    try:
        timeout = max(5.0, min(60.0, float(os.environ.get("LSF_SOCIAL_TIMEOUT", "20"))))
    except (TypeError, ValueError):
        pass
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.request(method, url, headers=headers or {}, data=data, params=params)
    except Exception as exc:
        return False, {}, _scrub(f"Could not reach Meta: {str(exc)[:200]}")
    try:
        body = r.json()
    except Exception:
        body = {"raw": (r.text or "")[:300]}
    if not isinstance(body, dict):
        body = {"data": body}
    if r.status_code >= 400 or body.get("error"):
        err = body.get("error")
        if isinstance(err, dict):
            msg = str(err.get("message") or "Meta returned an error.")
        else:
            msg = str(err or body.get("error_description") or body.get("raw") or f"Meta returned HTTP {r.status_code}")
        return False, body, _scrub(msg)[:300]
    return True, body, ""


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def start_oauth(db, actor: dict, request) -> str:
    cfg = await get_config(db)
    if not cfg.get("app_id") or not cfg.get("app_secret"):
        raise ValueError("Add the Meta App ID and App Secret first, then click Save Meta app.")
    redirect_uri = redirect_uri_for_request(request)
    state = secrets.token_urlsafe(32)
    now = _now()
    await store.insert(db, OAUTH_STATES, {
        "id": _hash_token(state),
        "provider": "meta",
        "purpose": "oauth",
        "actor_id": (actor or {}).get("id") or "admin",
        "actor_email": (actor or {}).get("email") or "",
        "redirect_uri": redirect_uri,
        "created_at": _iso(now),
        "expires_at": _iso(now + timedelta(minutes=_STATE_MINUTES)),
        "used_at": "",
    })
    params = {
        "client_id": cfg["app_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": ",".join(META_SCOPES),
        "state": state,
    }
    return f"https://www.facebook.com/{_graph_version()}/dialog/oauth?{urlencode(params)}"


async def _exchange_code(cfg: dict, code: str, redirect_uri: str) -> tuple[str, str]:
    base = _graph_base()
    ok, data, err = await _http_request("POST", f"{base}/oauth/access_token", data={
        "client_id": cfg["app_id"],
        "client_secret": cfg["app_secret"],
        "redirect_uri": redirect_uri,
        "code": code,
    })
    if not ok:
        return "", "Meta did not accept the login. " + (err or "Try Connect again.")
    short_token = str(data.get("access_token") or "").strip()
    if not short_token:
        return "", "Meta did not return an access token. Try Connect again."
    ok, data, err = await _http_request("POST", f"{base}/oauth/access_token", data={
        "grant_type": "fb_exchange_token",
        "client_id": cfg["app_id"],
        "client_secret": cfg["app_secret"],
        "fb_exchange_token": short_token,
    })
    if not ok:
        return "", "Meta did not give a long-lived token. " + (err or "Try Connect again.")
    long_token = str(data.get("access_token") or "").strip()
    if not long_token:
        return "", "Meta did not give a long-lived token. Try Connect again."
    return long_token, ""


async def _fetch_pages(user_token: str) -> tuple[list[dict], str]:
    base = _graph_base()
    ok, data, err = await _http_request(
        "GET", f"{base}/me/accounts", headers=_auth(user_token),
        params={"fields": "id,name,access_token,instagram_business_account{id,username,name}", "limit": "100"},
    )
    if not ok:
        return [], "Meta did not return your Facebook Pages. " + (err or "Try Connect again.")
    pages: list[dict] = []
    for raw in data.get("data") or []:
        if not isinstance(raw, dict):
            continue
        page_id = str(raw.get("id") or "").strip()
        page_name = str(raw.get("name") or "").strip()
        page_token = str(raw.get("access_token") or "").strip()
        if not page_id or not page_token:
            continue
        ig = raw.get("instagram_business_account")
        if "instagram_business_account" not in raw:
            ok_ig, ig_data, _ = await _http_request(
                "GET", f"{base}/{page_id}", headers=_auth(page_token),
                params={"fields": "instagram_business_account{id,username,name}"},
            )
            if ok_ig:
                ig = ig_data.get("instagram_business_account")
        ig = ig if isinstance(ig, dict) else {}
        pages.append({
            "id": page_id,
            "name": page_name or page_id,
            "access_token": page_token,
            "instagram": {
                "id": str(ig.get("id") or "").strip(),
                "username": str(ig.get("username") or "").strip(),
                "name": str(ig.get("name") or "").strip(),
            },
        })
    return pages, ""


async def _save_connection(db, page: dict, actor: dict | None = None) -> dict:
    now = store.now_iso()
    ig = page.get("instagram") if isinstance(page.get("instagram"), dict) else {}
    fields = {
        "id": META_CONNECTION_ID,
        "provider": "meta",
        "status": "connected",
        "page_id": str(page.get("id") or ""),
        "page_name": str(page.get("name") or ""),
        "page_token_enc": encrypt_secret(str(page.get("access_token") or "")),
        "ig_user_id": str(ig.get("id") or ""),
        "ig_username": str(ig.get("username") or ""),
        "ig_name": str(ig.get("name") or ""),
        "connected_by": (actor or {}).get("email") or (actor or {}).get("id") or "owner",
        "connected_at": now,
        "updated_at": now,
    }
    existing = await db.sb_social_connections.find_one({"id": META_CONNECTION_ID})
    if existing:
        await db.sb_social_connections.update_one({"id": META_CONNECTION_ID}, {"$set": fields})
    else:
        await db.sb_social_connections.insert_one(fields)
    if actor:
        await store.audit(db, actor, "connect_meta", fields["page_id"], True,
                          f"Connected Facebook Page {fields['page_name']} ({'with' if fields['ig_user_id'] else 'no'} Instagram)")
    return fields


async def disconnect(db, actor: dict | None = None) -> bool:
    existing = await db.sb_social_connections.find_one({"id": META_CONNECTION_ID})
    if not existing:
        return False
    now = store.now_iso()
    await db.sb_social_connections.update_one({"id": META_CONNECTION_ID}, {"$set": {
        "status": "disconnected",
        "page_id": "", "page_name": "", "page_token_enc": "",
        "ig_user_id": "", "ig_username": "", "ig_name": "",
        "disconnected_at": now, "updated_at": now,
    }})
    if actor:
        await store.audit(db, actor, "disconnect_meta", META_CONNECTION_ID, True,
                          "Meta connection removed and stored token cleared")
    return True


# ----------------------------------------------------------------------------- callback pages

_BASE_STYLE = (
    "<meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
    "<style>body{margin:0;background:#0b1020;color:#e8ecf6;font:16px/1.5 system-ui,sans-serif;padding:32px}"
    "main{max-width:620px;margin:0 auto;background:#131a2e;border:1px solid #243050;border-radius:12px;padding:22px}"
    "h1{font-size:20px;margin:0 0 10px}button{background:#f2c14e;color:#1a1300;border:0;border-radius:8px;"
    "padding:9px 14px;font-weight:700;cursor:pointer;margin:6px 8px 6px 0}.page{border:1px solid #243050;"
    "border-radius:8px;padding:10px 12px;margin:10px 0;background:#0f1629}.muted{color:#8e9bb8;font-size:13px}"
    "code{color:#bfdbfe;word-break:break-all}</style>"
)


def _html_page(title: str, body_html: str) -> str:
    return ("<!doctype html><html lang='en'><head>" + _BASE_STYLE + "<title>" + html.escape(title)
            + "</title></head><body><main><h1>" + html.escape(title) + "</h1>" + body_html
            + "</main></body></html>")


def _error_page(title: str, message: str) -> str:
    return _html_page(title, "<p>" + html.escape(message) + "</p><p class='muted'>Go back to the Second Brain "
                      "dashboard, open LSF Social, and click Connect Facebook &amp; Instagram again.</p>")


async def handle_callback(db, *, code: str = "", state: str = "", error: str = "",
                          error_description: str = "", request=None) -> str:
    if error:
        return _error_page("Meta connection cancelled",
                           str(error_description or error or "Meta did not finish the login."))
    if not code or not state:
        return _error_page("Connection link is incomplete",
                           "Meta did not send a login code. Go back to the dashboard and click Connect again.")
    state_id = _hash_token(state)
    state_doc = await db.sb_social_oauth_states.find_one({"id": state_id}) or {}
    expires = _parse_iso(state_doc.get("expires_at"))
    now = _now()
    if (not state_doc or state_doc.get("provider") != "meta" or state_doc.get("used_at")
            or not expires or expires < now):
        return _error_page("Connection link expired",
                           "This connect link is old or was already used. Go back to the dashboard and click Connect again.")
    await db.sb_social_oauth_states.update_one({"id": state_id}, {"$set": {"used_at": _iso(now)}})
    cfg = await get_config(db)
    if not cfg.get("app_id") or not cfg.get("app_secret"):
        return _error_page("Meta app settings are missing",
                           "Add the Meta App ID and App Secret in LSF Social settings first.")
    redirect_uri = str(state_doc.get("redirect_uri") or redirect_uri_for_request(request))
    user_token, err = await _exchange_code(cfg, code, redirect_uri)
    if not user_token:
        return _error_page("Meta login failed", err)
    pages, err = await _fetch_pages(user_token)
    if not pages:
        return _error_page(
            "No Facebook Page found",
            err or "Meta returned no Page for your Facebook account. Use a Facebook account that is admin of the "
                   "LSF Page, select that Page on the Meta permission screen, then try Connect again.",
        )
    actor = {
        "kind": "admin", "id": str(state_doc.get("actor_id") or "admin"), "team": None,
        "level": "owner", "name": "Upper management", "email": str(state_doc.get("actor_email") or ""),
    }
    if len(pages) == 1:
        return await _finish_connection(db, pages[0], actor)
    pick = secrets.token_urlsafe(32)
    pending = {
        "id": _hash_token(pick),
        "provider": "meta",
        "pages_enc": _encrypt_json({"pages": pages}),
        "actor": actor,
        "created_at": _iso(now),
        "expires_at": _iso(now + timedelta(minutes=_PENDING_MINUTES)),
        "used_at": "",
    }
    await store.insert(db, PENDING_CHOICES, pending)
    return _choose_page_html(pick, pages)


def _choose_page_html(pick: str, pages: list[dict]) -> str:
    blocks = []
    for p in pages:
        ig = p.get("instagram") if isinstance(p.get("instagram"), dict) else {}
        ig_text = ("Instagram: @" + ig["username"]) if ig.get("username") else (
            "Instagram: linked account " + ig["id"] if ig.get("id") else "No Instagram Business account linked")
        blocks.append(
            "<div class='page'><b>" + html.escape(str(p.get("name") or p.get("id") or "Page"))
            + "</b><div class='muted'>Page ID " + html.escape(str(p.get("id") or "")) + " &middot; "
            + html.escape(ig_text) + "</div>"
            + "<form method='post' action='/api/second-brain/social/meta/choose'>"
            + "<input type='hidden' name='pick_id' value='" + html.escape(pick) + "'>"
            + "<input type='hidden' name='page_id' value='" + html.escape(str(p.get("id") or "")) + "'>"
            + "<button type='submit'>Connect this Page</button></form></div>"
        )
    body = ("<p>Your Facebook account manages more than one Page. Choose the LSF Page to connect.</p>"
            + "".join(blocks)
            + "<p class='muted'>This choice link expires in 10 minutes. If the LSF Page is not listed, use a "
              "Facebook account that is admin of the Page, then click Connect again.</p>")
    return _html_page("Choose the LSF Facebook Page", body)


async def _finish_connection(db, page: dict, actor: dict | None) -> str:
    await _save_connection(db, page, actor)
    ig = page.get("instagram") if isinstance(page.get("instagram"), dict) else {}
    ig_line = ("Instagram Business <b>@" + html.escape(str(ig.get("username") or ig.get("id") or "")) + "</b> is connected."
               if ig.get("id") else "No Instagram Business account is linked to this Page. Link one in Meta Business Suite, then connect again.")
    body = ("<p>Facebook Page <b>" + html.escape(str(page.get("name") or page.get("id") or ""))
            + "</b> is connected to SparkPrep.</p><p>" + ig_line + "</p>"
            + "<p class='muted'>You can close this tab and return to the Second Brain dashboard. Click Refresh to see the connection. "
              "LSF posts now publish directly from SparkPrep.</p>")
    return _html_page("Meta connected", body)


async def choose_page(db, pick_id: str, page_id: str) -> str:
    pick_id = str(pick_id or "").strip()
    page_id = str(page_id or "").strip()
    if not pick_id or not page_id:
        return _error_page("Choose a Page", "The Page choice is missing. Go back to the dashboard and click Connect again.")
    pending = await db.sb_social_pending.find_one({"id": _hash_token(pick_id)}) or {}
    expires = _parse_iso(pending.get("expires_at"))
    now = _now()
    if (not pending or pending.get("provider") != "meta" or pending.get("used_at")
            or not expires or expires < now):
        return _error_page("Page choice expired",
                           "This Page choice is old or was already used. Go back to the dashboard and click Connect again.")
    await db.sb_social_pending.update_one({"id": pending["id"]}, {"$set": {"used_at": _iso(now)}})
    try:
        payload = _decrypt_json(str(pending.get("pages_enc") or ""))
    except Exception:
        payload = {}
    pages = payload.get("pages") if isinstance(payload, dict) else []
    page = next((p for p in (pages or []) if isinstance(p, dict) and str(p.get("id")) == page_id), None)
    await db.sb_social_pending.update_one({"id": pending["id"]}, {"$set": {"pages_enc": ""}})
    if not page:
        return _error_page("Page not found", "That Page is not in this connect session. Go back to the dashboard and click Connect again.")
    return await _finish_connection(db, page, pending.get("actor"))


# ----------------------------------------------------------------------------- direct posting

def _compose_message(post: dict, limit: int) -> str:
    body = str(post.get("body") or "").strip()
    cta = str(post.get("cta") or "").strip()
    if cta and cta not in body:
        body = (body + "\n\n" + cta).strip()
    raw_tags = post.get("hashtags") if isinstance(post.get("hashtags"), list) else []
    tags = []
    for t in raw_tags:
        tag = str(t or "").strip()
        if tag:
            tag = "#" + tag.lstrip("#")
            if tag not in body and tag not in tags:
                tags.append(tag)
    if tags:
        body = (body + "\n\n" + " ".join(tags)).strip()
    if len(body) > limit:
        body = body[:max(1, limit - 1)].rstrip() + "…"
    return body


def _is_video_url(url: str) -> bool:
    try:
        return urlparse(url).path.lower().endswith(VIDEO_EXTENSIONS)
    except Exception:
        return False


async def _publish_facebook(token: str, conn: dict, post: dict) -> tuple[bool, dict | str]:
    base = _graph_base()
    page_id = str(conn.get("page_id") or "")
    if not page_id:
        return False, "The connected Meta Page ID is missing. Connect Facebook again."
    message = _compose_message(post, 60000)
    media = str(post.get("media_url") or "").strip()
    if media:
        ok, data, err = await _http_request(
            "POST", f"{base}/{page_id}/photos", headers=_auth(token),
            data={"url": media, "caption": message},
        )
        if not ok:
            return False, "Facebook did not accept the photo: " + (err or "Check the media URL.")
        external_id = str(data.get("post_id") or data.get("id") or "").strip()
    else:
        fields = {"message": message}
        link = str(post.get("link") or "").strip()
        if link:
            fields["link"] = link
        ok, data, err = await _http_request(
            "POST", f"{base}/{page_id}/feed", headers=_auth(token), data=fields,
        )
        if not ok:
            return False, "Facebook did not accept the post: " + (err or "Check the post content.")
        external_id = str(data.get("id") or data.get("post_id") or "").strip()
    if not external_id:
        return False, "Facebook did not return a post ID. Check the Page and try again."
    permalink = ""
    ok_p, pdata, _ = await _http_request(
        "GET", f"{base}/{external_id}", headers=_auth(token), params={"fields": "permalink_url"},
    )
    if ok_p:
        permalink = str(pdata.get("permalink_url") or "").strip()
    if not permalink:
        permalink = "https://www.facebook.com/" + external_id
    return True, {"external_id": external_id[:200], "permalink": permalink[:500]}


async def _publish_instagram(token: str, conn: dict, post: dict) -> tuple[bool, dict | str]:
    base = _graph_base()
    ig_id = str(conn.get("ig_user_id") or "")
    if not ig_id:
        return False, ("No Instagram Business account is linked to the connected Facebook Page. "
                       "Link it in Meta Business Suite, then click Connect again.")
    media = str(post.get("media_url") or "").strip()
    if not media:
        return False, "Instagram needs a public image or video URL."
    caption = _compose_message(post, 2200)
    video = _is_video_url(media)
    container = {"caption": caption}
    if video:
        container.update({"media_type": "REELS", "video_url": media})
    else:
        container["image_url"] = media
    ok, data, err = await _http_request(
        "POST", f"{base}/{ig_id}/media", headers=_auth(token), data=container,
    )
    if not ok:
        return False, "Instagram did not accept the media: " + (err or "Check the image or video URL.")
    creation_id = str(data.get("id") or "").strip()
    if not creation_id:
        return False, "Instagram did not return a media container. Try again."
    if video:
        status_code = ""
        try:
            pause = max(0.0, min(10.0, float(os.environ.get("LSF_META_VIDEO_POLL", "2"))))
        except (TypeError, ValueError):
            pause = 2.0
        for attempt in range(5):
            ok_s, sdata, _ = await _http_request(
                "GET", f"{base}/{creation_id}", headers=_auth(token), params={"fields": "status_code"},
            )
            status_code = str(sdata.get("status_code") or "") if ok_s else ""
            if status_code == "FINISHED":
                break
            if status_code in ("ERROR", "EXPIRED"):
                return False, "Instagram could not process the video. Check the video file and try again."
            if attempt < 4:
                await asyncio.sleep(pause)
        if status_code != "FINISHED":
            return False, "Instagram is still processing the video. Wait a minute and publish again."
    ok, data, err = await _http_request(
        "POST", f"{base}/{ig_id}/media_publish", headers=_auth(token), data={"creation_id": creation_id},
    )
    if not ok:
        return False, "Instagram did not publish the post: " + (err or "Try again.")
    media_id = str(data.get("id") or "").strip()
    if not media_id:
        return False, "Instagram did not return a media ID. Check the account and try again."
    permalink = ""
    ok_p, pdata, _ = await _http_request(
        "GET", f"{base}/{media_id}", headers=_auth(token), params={"fields": "permalink"},
    )
    if ok_p:
        permalink = str(pdata.get("permalink") or "").strip()
    return True, {"external_id": media_id[:200], "permalink": permalink[:500]}


async def publish_post(db, channel: str, post: dict) -> tuple[bool, dict | str]:
    """Publish one LSF post directly to Facebook or Instagram. Never fakes success."""
    channel = str(channel or "").strip().lower()
    token, conn, err = await _load_connection(db)
    if not token:
        return False, err or "Meta is not connected. Connect the Facebook Page in LSF Social settings."
    if channel == "facebook":
        return await _publish_facebook(token, conn, post)
    if channel == "instagram":
        return await _publish_instagram(token, conn, post)
    return False, "Direct Meta posting supports Facebook and Instagram only."
