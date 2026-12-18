"""Upload-Post posting for the LSF Department: Facebook Page and Instagram without a Meta app.

Upload-Post runs its own approved Meta app. The owner signs in at upload-post.com,
connects the Facebook Page and Instagram account in the Upload-Post dashboard, and
saves the Upload-Post API key once in SparkPrep. SparkPrep encrypts the key, finds
the Legenddary SparkPrep Page automatically, and posts text and photo items to the
Page and Instagram. No API key, app secret or token is returned by the API, logged,
or stored in plain text.
"""
from __future__ import annotations

import asyncio
import os
import re
from urllib.parse import urlparse

from . import meta, store

UP_CONNECTION_ID = "lsf_uploadpost"
DEFAULT_API_BASE = "https://api.upload-post.com/api"
TARGET_PAGE_ID = "61597659213820"
TARGET_PAGE_NAME = "legenddary sparkprep"
VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".webm")


def _api_base() -> str:
    raw = str(os.environ.get("LSF_UPLOADPOST_API_BASE") or DEFAULT_API_BASE).strip().rstrip("/")
    return raw or DEFAULT_API_BASE


def _scrub(text: str, secret: str = "") -> str:
    out = str(text or "")
    if secret:
        out = out.replace(secret, "[hidden]")
    return out[:400]


def _clean_key(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if len(raw) > 500 or any(c.isspace() for c in raw) or any(ord(c) < 33 or ord(c) > 126 for c in raw):
        raise ValueError("The Upload-Post API key must be one line with no spaces. Copy it again from app.upload-post.com/api-keys.")
    if len(raw) < 8:
        raise ValueError("That Upload-Post API key is too short. Copy the whole key from app.upload-post.com/api-keys.")
    return raw


def _auth(api_key: str) -> dict:
    return {
        "Authorization": f"Apikey {api_key}",
        "Accept": "application/json",
        "User-Agent": "SparkPrep-LSF-Social/1.0",
    }


async def _http_request(method: str, url: str, *, headers=None, params=None, json_body=None, data=None) -> tuple[bool, dict, str]:
    """Call Upload-Post. Never logs or returns the API key. Tests replace this function."""
    import httpx

    timeout = 20.0
    try:
        timeout = max(5.0, min(60.0, float(os.environ.get("LSF_SOCIAL_TIMEOUT", "20"))))
    except (TypeError, ValueError):
        pass
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.request(method, url, headers=headers or {}, params=params or None, json=json_body, data=data)
    except Exception as exc:
        return False, {}, f"Could not reach Upload-Post: {str(exc)[:200]}"
    try:
        body = r.json()
    except Exception:
        body = {"raw": (r.text or "")[:300]}
    if not isinstance(body, dict):
        body = {"data": body}
    if r.status_code >= 400:
        msg = (body.get("message") or body.get("error") or body.get("error_code")
               or body.get("detail") or body.get("raw") or f"Upload-Post returned HTTP {r.status_code}")
        return False, body, str(msg)[:300]
    return True, body, ""


# ----------------------------------------------------------------------------- saved connection

async def _load_connection(db) -> tuple[str, dict, str]:
    doc = await db.sb_social_connections.find_one({"id": UP_CONNECTION_ID}) or {}
    if doc.get("status") != "connected":
        return "", doc, ""
    enc = str(doc.get("api_key_enc") or "").strip()
    if not enc:
        return "", doc, "Upload-Post is not connected. Save the Upload-Post API key in LSF Social settings."
    try:
        key = meta.decrypt_secret(enc)
    except Exception:
        return "", doc, "The stored Upload-Post key cannot be read. Save the API key again."
    if not key:
        return "", doc, "The stored Upload-Post key is empty. Save the API key again."
    return key, doc, ""


async def channel_connected(db, channel: str) -> bool:
    key, doc, _ = await _load_connection(db)
    if not key:
        return False
    channel = str(channel or "").strip().lower()
    if channel == "facebook":
        return bool(doc.get("page_id"))
    if channel == "instagram":
        return bool(doc.get("ig_connected"))
    return False


async def public_status(db) -> dict:
    key, doc, token_error = await _load_connection(db)
    configured = bool(key)
    page_ok = bool(configured and doc.get("page_id"))
    ig_ok = bool(configured and doc.get("ig_connected"))
    usage = doc.get("usage") if isinstance(doc.get("usage"), dict) else {}
    pages = doc.get("pages") if isinstance(doc.get("pages"), list) else []
    return {
        "provider": "uploadpost",
        "label": "Upload-Post (Facebook Page and Instagram without a Meta developer app)",
        "configured": configured,
        "api_key_set": bool(str(doc.get("api_key_enc") or "")),
        "profile": str(doc.get("profile") or ""),
        "profile_display": str(doc.get("profile_display") or ""),
        "email": str(doc.get("email") or "") if configured else "",
        "plan": str(doc.get("plan") or "") if configured else "",
        "usage": usage,
        "facebook_connected": page_ok,
        "page_id": str(doc.get("page_id") or "") if page_ok else "",
        "page_name": str(doc.get("page_name") or "") if page_ok else "",
        "pages": pages,
        "instagram_connected": ig_ok,
        "ig_username": str(doc.get("ig_username") or "") if ig_ok else "",
        "connected_at": str(doc.get("connected_at") or "") if configured else "",
        "connected_by": str(doc.get("connected_by") or "") if configured else "",
        "last_checked_at": str(doc.get("last_checked_at") or ""),
        "last_error": str(doc.get("last_error") or ""),
        "token_error": token_error,
        "connected_channels": ([*(["facebook"] if page_ok else []), *(["instagram"] if ig_ok else [])]),
        "signup_url": "https://app.upload-post.com/login",
        "keys_url": "https://app.upload-post.com/api-keys",
        "manage_url": "https://app.upload-post.com/manage-users",
    }


def _account_connected(value) -> bool:
    if isinstance(value, dict):
        if value.get("reauth_required"):
            return False
        return bool(value)
    return bool(str(value or "").strip())


def _account_username(value) -> str:
    if isinstance(value, dict):
        for key in ("handle", "username", "display_name"):
            text = str(value.get(key) or "").strip()
            if text:
                return text.lstrip("@")
        return ""
    text = str(value or "").strip()
    if not text:
        return ""
    return text if len(text) <= 60 else ""


def _profile_has_socials(profile: dict) -> bool:
    sa = profile.get("social_accounts") if isinstance(profile.get("social_accounts"), dict) else {}
    return _account_connected(sa.get("facebook")) or _account_connected(sa.get("instagram"))


def _pick_page(pages: list[dict], wanted_ids: list[str]) -> dict | None:
    for pid in wanted_ids:
        for page in pages:
            if page.get("id") == pid:
                return page
    for page in pages:
        name = str(page.get("name") or "").lower()
        if TARGET_PAGE_NAME in name or "sparkprep" in name:
            return page
    if len(pages) == 1:
        return pages[0]
    return None


async def verify_and_save(db, payload: dict, actor: dict | None = None) -> dict:
    """Check the Upload-Post API key, find the LSF Page and Instagram, and save the key encrypted."""
    payload = payload or {}
    existing = await db.sb_social_connections.find_one({"id": UP_CONNECTION_ID}) or {}
    if payload.get("api_key"):
        api_key = _clean_key(payload.get("api_key"))
    else:
        enc = str(existing.get("api_key_enc") or "").strip()
        if not enc:
            raise ValueError("Paste your Upload-Post API key first.")
        try:
            api_key = meta.decrypt_secret(enc)
        except Exception as exc:
            raise ValueError("The saved Upload-Post key cannot be read. Paste the key again.") from exc
    if not api_key:
        raise ValueError("Paste your Upload-Post API key first.")
    base = _api_base()
    headers = _auth(api_key)

    ok, me_data, err = await _http_request("GET", f"{base}/uploadposts/me", headers=headers)
    if not ok or me_data.get("success") is False:
        raise ValueError("Upload-Post did not accept this API key. Copy the key again from app.upload-post.com/api-keys."
                         + (" " + _scrub(err, api_key) if err else ""))
    email = str(me_data.get("email") or "").strip()[:200]
    plan = str(me_data.get("plan") or "").strip()[:60]
    usage_raw = me_data.get("api_usage") if isinstance(me_data.get("api_usage"), dict) else {}
    usage = {k: usage_raw.get(k) for k in ("used", "limit", "remaining", "unlimited", "resets_at") if k in usage_raw}

    ok, users_data, err = await _http_request("GET", f"{base}/uploadposts/users", headers=headers)
    if not ok or users_data.get("success") is False:
        raise ValueError("Upload-Post did not return the account profiles for this key. Try again."
                         + (" " + _scrub(err, api_key) if err else ""))
    profiles = [p for p in (users_data.get("profiles") or []) if isinstance(p, dict) and str(p.get("username") or "").strip()]
    if not profiles:
        raise ValueError("Upload-Post has no profile for this key. Open app.upload-post.com/manage-users and connect the Facebook Page first.")

    want_profile = str(payload.get("profile") or existing.get("profile") or "").strip()
    profile = next((p for p in profiles if str(p.get("username")) == want_profile), None) if want_profile else None
    if not profile:
        profile = next((p for p in profiles if _profile_has_socials(p)), None) or profiles[0]
    profile_username = str(profile.get("username") or "").strip()[:120]
    sa = profile.get("social_accounts") if isinstance(profile.get("social_accounts"), dict) else {}
    fb_acct = sa.get("facebook")
    ig_acct = sa.get("instagram")
    fb_linked = _account_connected(fb_acct)
    ig_connected = _account_connected(ig_acct)
    ig_username = _account_username(ig_acct) if ig_connected else ""

    ok_p, pages_data, err_p = await _http_request(
        "GET", f"{base}/uploadposts/facebook/pages", headers=headers, params={"profile": profile_username},
    )
    pages: list[dict] = []
    last_error = ""
    if ok_p and isinstance(pages_data.get("pages"), list):
        for raw in pages_data.get("pages") or []:
            if not isinstance(raw, dict):
                continue
            pid = str(raw.get("page_id") or raw.get("id") or "").strip()
            pname = str(raw.get("page_name") or raw.get("name") or "").strip()
            if pid:
                pages.append({"id": pid[:80], "name": pname[:120] or pid[:80]})
    elif not ok_p:
        low = f"{err_p} {pages_data.get('code') or ''} {pages_data.get('error_code') or ''}".lower()
        if "facebook_reconnect_required" in low:
            last_error = "Facebook needs to be reconnected in Upload-Post (Manage Users)."
        elif "404" not in low and "not found" not in low:
            last_error = "Could not list Facebook Pages: " + _scrub(err_p, api_key)

    wanted_ids = [x for x in (
        str(payload.get("page_id") or "").strip(),
        TARGET_PAGE_ID,
        str(existing.get("page_id") or "").strip(),
    ) if x]
    page = _pick_page(pages, wanted_ids)
    page_id = str(page.get("id") or "") if page else ""
    page_name = str(page.get("name") or "") if page else ""
    if pages and not page_id and not last_error:
        last_error = "Upload-Post has several Facebook Pages and none matched Legenddary SparkPrep. Disconnect the other Pages in Upload-Post, then click Refresh connection."
    if fb_linked and not pages and not page_id and not last_error:
        last_error = "Facebook is linked in Upload-Post, but no Page was found. Connect the Legenddary SparkPrep Page in Upload-Post, then click Refresh connection."

    now = store.now_iso()
    actor_label = (actor or {}).get("email") or (actor or {}).get("id") or "owner"
    fields = {
        "id": UP_CONNECTION_ID,
        "provider": "uploadpost",
        "status": "connected",
        "api_key_enc": meta.encrypt_secret(api_key),
        "profile": profile_username,
        "profile_display": str(profile.get("display_name") or "")[:120],
        "email": email,
        "plan": plan,
        "usage": usage,
        "page_id": page_id,
        "page_name": page_name,
        "pages": pages[:20],
        "fb_linked": fb_linked,
        "ig_connected": ig_connected,
        "ig_username": ig_username,
        "connected_by": str(existing.get("connected_by") or actor_label)[:200],
        "connected_at": str(existing.get("connected_at") or now),
        "last_checked_at": now,
        "last_error": last_error[:300],
        "updated_at": now,
    }
    if existing:
        await db.sb_social_connections.update_one({"id": UP_CONNECTION_ID}, {"$set": fields})
    else:
        await db.sb_social_connections.insert_one(fields)
    if actor:
        await store.audit(
            db, actor, "save_uploadpost_config", UP_CONNECTION_ID, True,
            f"Upload-Post key saved; profile {profile_username}; Page {page_name or 'not linked'}; "
            f"Instagram {'linked' if ig_connected else 'not linked'}; key not logged",
        )
    return await public_status(db)


async def disconnect(db, actor: dict | None = None) -> bool:
    existing = await db.sb_social_connections.find_one({"id": UP_CONNECTION_ID})
    if not existing:
        return False
    now = store.now_iso()
    await db.sb_social_connections.update_one({"id": UP_CONNECTION_ID}, {"$set": {
        "status": "disconnected",
        "api_key_enc": "", "profile": "", "profile_display": "", "email": "", "plan": "",
        "usage": {}, "page_id": "", "page_name": "", "pages": [], "fb_linked": False,
        "ig_connected": False, "ig_username": "", "last_error": "",
        "disconnected_at": now, "updated_at": now,
    }})
    if actor:
        await store.audit(db, actor, "disconnect_uploadpost", UP_CONNECTION_ID, True,
                          "Upload-Post connection removed and stored API key cleared")
    return True


# ----------------------------------------------------------------------------- posting

def _is_video_url(url: str) -> bool:
    try:
        return urlparse(url).path.lower().endswith(VIDEO_EXTENSIONS)
    except Exception:
        return False


def _platform_result(data: dict, channel: str) -> dict | None:
    results = data.get("results")
    entry = None
    if isinstance(results, dict):
        entry = results.get(channel)
    elif isinstance(results, list):
        entry = next((x for x in results if isinstance(x, dict) and str(x.get("platform") or "").lower() == channel), None)
    return entry if isinstance(entry, dict) else None


def _result_info(entry: dict) -> tuple[str, str]:
    url = str(entry.get("url") or entry.get("post_url") or entry.get("permalink") or "").strip()
    ext = str(entry.get("post_id") or entry.get("platform_post_id") or entry.get("id") or "").strip()
    if not ext and entry.get("platform_post_id") is not None:
        ext = str(entry.get("platform_post_id"))
    return ext[:200], url[:500]


async def _poll_status(api_key: str, request_id: str, channel: str) -> tuple[bool, dict | str]:
    base = _api_base()
    headers = _auth(api_key)
    try:
        attempts = max(1, min(15, int(os.environ.get("LSF_UPLOADPOST_POLL_ATTEMPTS", "6"))))
    except (TypeError, ValueError):
        attempts = 6
    try:
        pause = max(0.0, min(10.0, float(os.environ.get("LSF_UPLOADPOST_POLL_PAUSE", "2"))))
    except (TypeError, ValueError):
        pause = 2.0
    for attempt in range(attempts):
        ok, data, err = await _http_request(
            "GET", f"{base}/uploadposts/status", headers=headers, params={"request_id": request_id},
        )
        if not ok:
            return False, "Upload-Post could not report the post status: " + _scrub(err, api_key)
        entry = _platform_result(data, channel)
        if entry is not None:
            if entry.get("success") is True:
                ext, url = _result_info(entry)
                return True, {"external_id": ext or request_id[:200], "permalink": url}
            if entry.get("success") is False or str(entry.get("status") or "").lower() in ("failed", "skipped"):
                msg = entry.get("error") or entry.get("message") or "Upload-Post did not publish this post."
                return False, _scrub(str(msg), api_key)[:300]
        status = str(data.get("status") or "").lower()
        if status == "failed":
            return False, "Upload-Post could not publish this post. Check the Page connection and content, then retry."
        if status == "completed":
            return False, "Upload-Post finished without a post result. Check the Page before you try again."
        if attempt < attempts - 1 and pause:
            await asyncio.sleep(pause)
    return False, f"Upload-Post is still processing this post ({request_id[:60]}). Check the Page in a minute before you try again."


async def publish_post(db, channel: str, post: dict) -> tuple[bool, dict | str]:
    """Publish one LSF post through Upload-Post. Never fakes success."""
    channel = str(channel or "").strip().lower()
    api_key, conn, err = await _load_connection(db)
    if not api_key:
        return False, err or "Upload-Post is not connected. Save the Upload-Post API key in LSF Social settings."
    if channel not in ("facebook", "instagram"):
        return False, "Upload-Post posting supports Facebook and Instagram only."
    profile = str(conn.get("profile") or "").strip()
    if not profile:
        return False, "The Upload-Post profile is missing. Click Refresh connection in LSF Social settings."
    if channel == "facebook" and not conn.get("page_id"):
        return False, "No Facebook Page is linked in Upload-Post. Connect the Legenddary SparkPrep Page in Upload-Post, then click Refresh connection."
    if channel == "instagram" and not conn.get("ig_connected"):
        return False, "No Instagram account is connected in Upload-Post. Connect a Business or Creator Instagram account in Upload-Post, then click Refresh connection."
    media = str(post.get("media_url") or "").strip()
    if media and _is_video_url(media):
        return False, "Upload-Post posting here supports text and photo posts. Use the direct Meta connection for video posts."
    if channel == "instagram" and not media:
        return False, "Instagram needs a public image URL. Add a media URL before publishing."
    message = meta._compose_message(post, 2200 if channel == "instagram" else 60000)
    body: dict = {"user": profile, "platform": [channel], "title": message}
    if channel == "facebook":
        body["facebook_page_id"] = str(conn.get("page_id") or "")
        link = str(post.get("link") or "").strip()
        if link:
            body["facebook_link_url"] = link
    if media:
        body["photos"] = [media]
        if channel == "instagram":
            body["instagram_description"] = message
        elif channel == "facebook":
            body["facebook_no_story"] = True
        endpoint = f"{_api_base()}/upload_photos"
    else:
        endpoint = f"{_api_base()}/upload_text"

    ok, data, err = await _http_request("POST", endpoint, headers=_auth(api_key), json_body=body)
    if not ok or data.get("success") is False:
        msg = err or data.get("message") or data.get("error") or "Upload-Post did not accept the post."
        return False, ("Upload-Post did not accept the post: " + _scrub(str(msg), api_key))[:300]
    entry = _platform_result(data, channel)
    if entry is not None:
        if entry.get("success") is True:
            ext, url = _result_info(entry)
            return True, {"external_id": ext, "permalink": url}
        msg = entry.get("error") or entry.get("message") or "Upload-Post did not publish this post."
        return False, _scrub(str(msg), api_key)[:300]
    request_id = str(data.get("request_id") or "").strip()
    if request_id:
        return await _poll_status(api_key, request_id, channel)
    url = str(data.get("url") or data.get("post_url") or "").strip()
    if data.get("success") and url:
        return True, {"external_id": str(data.get("post_id") or data.get("platform_post_id") or "")[:200], "permalink": url[:500]}
    return False, "Upload-Post did not return a post result. Check the Page before you try again."
