"""Forgot-password links by email and the owner's email settings (owner's ask, 2026-12-17).

A user types their email on /login ("Forgot password?"), gets a one-time link by email (works 1 hour, once),
and sets a new password. Mail goes through Resend's free plan. The key comes from the server setting
RESEND_API_KEY, or from the owner's "Password reset emails" box on /admin/email (saved in db.settings).

Mounted into api_router by traffic.build_router(...) so server.py stays untouched. It also hooks the Site
Insights watcher so every real 5xx answer lands in failure_log with the same request ID as the trouble row.
"""
import asyncio
import hashlib
import hmac
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field

from failure_log import log_failure

RESET_LINK_MINUTES = 60
EMAIL_SETTINGS_ID = "email_service"
MODEL_KEY_FILE = "groq_api_key.txt"
DEFAULT_EMAIL_FROM = "SparkPrep <support@legenddary.com>"
_RESET_ASKS: dict = {}          # email -> last time a link was sent (memory only; stops double clicks)
GUEST_EMAIL_DOMAIN = "guest.sparkprep.invalid"


def _site_domain() -> str:
    return (os.environ.get("SITE_DOMAIN") or "https://sparkprep.legenddary.com").rstrip("/")


def _request_id(request) -> str:
    return str(getattr(request.state, "sp_request_id", "") or "")


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=200)


class EmailSettingsIn(BaseModel):
    resend_api_key: Optional[str] = None
    from_email: Optional[str] = None


def _model_key_path() -> Path:
    return Path(os.environ.get("DATA_DIR") or "/var/data") / MODEL_KEY_FILE


def _saved_model_key() -> str:
    try:
        p = _model_key_path()
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""
    except Exception:
        return ""


async def _email_config(db) -> tuple:
    doc = await db.settings.find_one({"_id": EMAIL_SETTINGS_ID}) or {}
    key = str(doc.get("resend_api_key") or os.environ.get("RESEND_API_KEY") or "").strip()
    sender = str(doc.get("from_email") or os.environ.get("EMAIL_FROM") or DEFAULT_EMAIL_FROM).strip()
    return key, sender


async def send_email(db, to_email: str, subject: str, text: str, html: str = "") -> tuple:
    """-> (sent ok, error text). Uses Resend's free plan; never raises."""
    key, sender = await _email_config(db)
    if not key:
        return False, "Email is not set up yet."
    if not re.match(r"^[^@\s<]+@[^@\s<]+\.[^@\s<]+$", str(to_email or "")):
        return False, "Bad recipient address."
    payload = {"from": sender, "to": [to_email], "subject": subject, "text": text}
    if html:
        payload["html"] = html
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post("https://api.resend.com/emails",
                                  headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                                  json=payload)
        if r.status_code >= 400:
            return False, f"Email send failed ({r.status_code}): {r.text[:200]}"
        return True, ""
    except Exception as e:  # noqa: BLE001
        return False, f"Email send failed: {e}"


_TASKS = set()


def _spawn(coro):
    try:
        task = asyncio.get_running_loop().create_task(coro)
        _TASKS.add(task)
        task.add_done_callback(_TASKS.discard)
    except RuntimeError:
        pass


def _headers(scope) -> dict:
    out = {}
    for k, v in scope.get("headers") or []:
        try:
            out[k.decode("latin-1").lower()] = v.decode("latin-1")
        except Exception:  # noqa: BLE001
            pass
    return out


async def _record_server_error(db, scope, status, body):
    """Every real 5xx answer gets a failure_log row with the same request ID as the trouble row, so Site
    Insights can show what broke. A route that already logged its own failure for this request is left alone."""
    try:
        rid = str((scope.get("state") or {}).get("sp_request_id") or "")
        if not rid or status < 500:
            return
        import site_insights
        import traffic
        h = _headers(scope)
        if traffic.visitor_kind(h.get("user-agent", "")[:300], False) in ("bot", "crawler"):
            return
        if await db.failure_log.find_one({"request_id": rid}):
            return
        detail = site_insights._detail_from_body(body) or "Server error"
        await db.failure_log.insert_one({
            "timestamp": datetime.now(timezone.utc).isoformat(), "stage": "server_error",
            "error_type": f"HTTP{status}", "message": site_insights.scrub(detail, 500),
            "traceback": "", "project_id": None, "user_id": None, "request_id": rid,
            "context": {"method": scope.get("method", ""), "path": traffic._clean_path(scope.get("path", ""))},
        })
    except Exception:  # noqa: BLE001 - logging must never break the answer
        pass


def hook_server_errors(db):
    """Wraps the Site Insights recorder so every real 5xx also lands in failure_log with its request ID."""
    import site_insights
    cls = site_insights.InsightsMiddleware
    if getattr(cls, "_sp_error_hook", False):
        return
    orig_init = cls.__init__

    def patched_init(self, app, recorder):
        def wrapped(scope, status, body):
            try:
                recorder(scope, status, body)
            finally:
                if status >= 500:
                    _spawn(_record_server_error(db, scope, status, body))
        orig_init(self, app, wrapped)

    cls.__init__ = patched_init
    cls._sp_error_hook = True


def build_router(*, db, require_admin) -> APIRouter:
    router = APIRouter()

    @router.post("/auth/forgot-password")
    async def forgot_password(payload: ForgotPasswordIn, request: Request):
        generic = {"ok": True, "message": "If that email has an account, a reset link is on its way. Check your inbox and spam folder."}
        email = str(payload.email).strip().lower()
        user = await db.users.find_one({"email": email})
        if not user or user.get("is_guest") or email.endswith("@" + GUEST_EMAIL_DOMAIN):
            return generic
        now_s = time.time()
        if now_s - (_RESET_ASKS.get(email) or 0) < 60:
            return generic
        _RESET_ASKS[email] = now_s
        if len(_RESET_ASKS) > 5000:
            for k in list(_RESET_ASKS)[:2500]:
                _RESET_ASKS.pop(k, None)
        now = datetime.now(timezone.utc)
        raw = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        await db.password_resets.insert_one({
            "token_hash": token_hash, "user_id": str(user["_id"]), "email": email,
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(minutes=RESET_LINK_MINUTES)).isoformat(),
            "used_at": None,
        })
        link = f"{_site_domain()}/reset-password?t={raw}"
        text = (
            "Hello,\n\n"
            "Someone asked to set a new password for your SparkPrep account.\n\n"
            f"Open this link to choose a new password:\n{link}\n\n"
            f"The link works once and stops working after {RESET_LINK_MINUTES} minutes.\n"
            "If you did not ask for this, ignore this email. Your password did not change.\n\n"
            "— Legenddary SparkPrep"
        )
        html = (
            "<p>Hello,</p>"
            "<p>Someone asked to set a new password for your SparkPrep account.</p>"
            f'<p><a href="{link}">Choose a new password</a></p>'
            f"<p>The link works once and stops working after {RESET_LINK_MINUTES} minutes.<br>"
            "If you did not ask for this, ignore this email. Your password did not change.</p>"
            "<p>— Legenddary SparkPrep</p>"
        )
        ok, err = await send_email(db, email, "Set a new SparkPrep password", text, html)
        if not ok:
            await log_failure(db, "password_reset_email", RuntimeError(err), user_id=str(user["_id"]),
                              request_id=_request_id(request))
        return generic

    @router.post("/auth/reset-password")
    async def reset_password(payload: ResetPasswordIn, response: Response):
        import server as srv
        from bson import ObjectId

        got = hashlib.sha256(payload.token.strip().encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc)
        dead = "This reset link isn't working. Ask for a fresh one."
        rec = await db.password_resets.find_one({"token_hash": got})
        user = None
        if rec:
            if rec.get("used_at"):
                raise HTTPException(400, "This reset link was already used. Ask for a fresh one.")
            try:
                exp = datetime.fromisoformat(str(rec.get("expires_at") or "").replace("Z", "+00:00"))
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
            except ValueError:
                raise HTTPException(400, dead)
            if now > exp:
                raise HTTPException(400, "This reset link has expired. Ask for a new one.")
            try:
                user = await db.users.find_one({"_id": ObjectId(rec.get("user_id"))})
            except Exception:  # noqa: BLE001
                user = None
            if not user:
                raise HTTPException(400, dead)
            await db.password_resets.update_one({"token_hash": got}, {"$set": {"used_at": now.isoformat()}})
        else:
            # The owner's one-time link armed on the server (same rules as /auth/owner-reset).
            want, exp = srv._owner_reset_armed()
            if not srv.ADMIN_EMAIL or len(want) != 64 or exp is None or not hmac.compare_digest(got, want):
                raise HTTPException(400, dead)
            if now > exp:
                raise HTTPException(400, "This reset link has expired. Ask for a new one.")
            if await db.owner_resets.find_one({"hash": want}):
                raise HTTPException(400, "This reset link was already used. Ask for a fresh one.")
            user = await db.users.find_one({"email": srv.ADMIN_EMAIL})
            if not user:
                raise HTTPException(400, dead)
            await db.owner_resets.insert_one({"hash": want, "used_at": now.isoformat()})
        email = str(user.get("email") or "").lower()
        uid = str(user["_id"])
        await db.users.update_one({"_id": user["_id"]}, {"$set": {
            "password_hash": srv.hash_password(payload.password), "password_reset_at": now.isoformat()}})
        if await db.login_guard.find_one({"email": email}):
            await db.login_guard.update_one({"email": email}, {"$set": {"fails": []}})
        token = srv.create_access_token(uid, email)
        srv.set_auth_cookie(response, token)
        doc = dict(user)
        doc.pop("password_hash", None)
        doc.pop("_id", None)
        doc["id"] = uid
        return {"user": srv.enrich_user(doc), "token": token}

    @router.get("/admin/email-settings")
    async def get_email_settings(_: dict = Depends(require_admin)):
        doc = await db.settings.find_one({"_id": EMAIL_SETTINGS_ID}) or {}
        env_key = bool((os.environ.get("RESEND_API_KEY") or "").strip())
        saved_key = bool((doc.get("resend_api_key") or "").strip())
        sender = str(doc.get("from_email") or os.environ.get("EMAIL_FROM") or DEFAULT_EMAIL_FROM).strip()
        return {"configured": bool(saved_key or env_key),
                "source": "saved" if saved_key else ("environment" if env_key else "none"),
                "from_email": sender}

    @router.post("/admin/email-settings")
    async def save_email_settings(payload: EmailSettingsIn, admin: dict = Depends(require_admin)):
        doc = await db.settings.find_one({"_id": EMAIL_SETTINGS_ID}) or {}
        updates = {}
        if payload.resend_api_key is not None:
            key = payload.resend_api_key.strip()
            if key and not key.startswith("re_"):
                raise HTTPException(400, "That does not look like a Resend key. It starts with re_.")
            updates["resend_api_key"] = key
        if payload.from_email is not None:
            sender = payload.from_email.strip()[:200]
            if sender and "@" not in sender:
                raise HTTPException(400, "Type the sender like SparkPrep <support@legenddary.com>.")
            updates["from_email"] = sender or DEFAULT_EMAIL_FROM
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        if doc:
            await db.settings.update_one({"_id": EMAIL_SETTINGS_ID}, {"$set": updates})
        else:
            await db.settings.insert_one({"_id": EMAIL_SETTINGS_ID, **updates})
        return await get_email_settings(admin)

    @router.get("/admin/model-settings")
    async def get_model_settings(_: dict = Depends(require_admin)):
        saved = bool(_saved_model_key())
        env_key = bool((os.environ.get("GROQ_API_KEY") or "").strip())
        return {"configured": bool(saved or env_key),
                "source": "saved" if saved else ("environment" if env_key else "none"),
                "provider": "groq" if (saved or env_key) else "none",
                "free_positions": "Marketing and Promotions only"}

    @router.post("/admin/model-settings")
    async def save_model_settings(payload: dict, admin: dict = Depends(require_admin)):
        payload = payload or {}
        key = str(payload.get("groq_api_key") or "").strip()
        if key and not key.startswith("gsk_"):
            raise HTTPException(400, "That does not look like a Groq key. It starts with gsk_.")
        p = _model_key_path()
        old_saved = _saved_model_key()
        if key:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(key + "\n", encoding="utf-8")
            try:
                os.chmod(p, 0o600)
            except Exception:
                pass
            os.environ["GROQ_API_KEY"] = key
        else:
            try:
                p.unlink()
            except FileNotFoundError:
                pass
            if old_saved and os.environ.get("GROQ_API_KEY") == old_saved:
                os.environ.pop("GROQ_API_KEY", None)
        return await get_model_settings(admin)

    return router
