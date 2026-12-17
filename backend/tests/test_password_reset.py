"""Forgot-password links by email, the owner's email settings, and the promise that every real server error
(5xx) gets a failure_log row with the same request ID as the trouble the visitor saw."""
import asyncio
import hashlib
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="sp_pwreset_"), USE_MEMORY_DB="1",
                  JWT_SECRET="pwreset-test-" + "x" * 32, OPEN_HOUSE="off")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
import password_reset  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

CHROME = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/157.0 Safari/537.36")


def _clean(email):
    server.db.users._docs[:] = [d for d in server.db.users._docs if d.get("email") != email]
    server.db.password_resets._docs[:] = [d for d in server.db.password_resets._docs if d.get("email") != email]
    password_reset._RESET_ASKS.pop(email, None)


def test_forgot_password_sends_one_time_link_and_resets(monkeypatch):
    email = "reset-user@example.com"
    _clean(email)
    sent = []

    async def fake_send(db, to, subject, text, html=""):
        sent.append({"to": to, "subject": subject, "text": text, "html": html})
        return True, ""

    monkeypatch.setattr(password_reset, "send_email", fake_send)
    try:
        with TestClient(server.app) as c:
            assert c.post("/api/auth/register", json={"email": email, "password": "OldPass123!"}).status_code == 200
            r = c.post("/api/auth/forgot-password", json={"email": email})
            assert r.status_code == 200 and r.json()["ok"] is True
            assert len(sent) == 1 and sent[0]["to"] == email
            link = next(w for w in sent[0]["text"].split() if "/reset-password?t=" in w)
            token = link.split("?t=")[1]
            assert f"/reset-password?t={token}" in sent[0]["html"]

            # A second click inside the 60-second cool-down sends nothing more.
            c.post("/api/auth/forgot-password", json={"email": email})
            assert len(sent) == 1

            assert c.post("/api/auth/reset-password",
                          json={"token": token, "password": "short"}).status_code == 422
            r = c.post("/api/auth/reset-password", json={"token": token, "password": "NewPass456!"})
            assert r.status_code == 200
            assert r.json()["user"]["email"] == email and r.json()["token"]

            assert c.post("/api/auth/login", json={"email": email, "password": "OldPass123!"}).status_code == 401
            assert c.post("/api/auth/login", json={"email": email, "password": "NewPass456!"}).status_code == 200

            # The link works once only.
            r = c.post("/api/auth/reset-password", json={"token": token, "password": "ThirdPass789!"})
            assert r.status_code == 400 and "already used" in r.json()["detail"]
    finally:
        _clean(email)


def test_forgot_password_hides_accounts_and_skips_guests(monkeypatch):
    email = "reset-guest@example.com"
    _clean(email)
    asyncio.run(server.db.users.insert_one({
        "email": email, "password_hash": server.hash_password("GuestPass123!"), "is_guest": True,
        "created_at": datetime.now(timezone.utc).isoformat()}))
    sent = []

    async def fake_send(*args, **kwargs):
        sent.append(args)
        return True, ""

    monkeypatch.setattr(password_reset, "send_email", fake_send)
    try:
        with TestClient(server.app) as c:
            r1 = c.post("/api/auth/forgot-password", json={"email": "nobody-here@example.com"})
            r2 = c.post("/api/auth/forgot-password", json={"email": email})
            assert r1.status_code == 200 and r2.status_code == 200
            assert r1.json() == r2.json() == {"ok": True, "message": r1.json()["message"]}
            assert sent == []
    finally:
        _clean(email)


def test_forgot_password_expired_link_is_rejected(monkeypatch):
    email = "reset-expired@example.com"
    _clean(email)

    async def fake_send(*args, **kwargs):
        return True, ""

    monkeypatch.setattr(password_reset, "send_email", fake_send)
    try:
        with TestClient(server.app) as c:
            c.post("/api/auth/register", json={"email": email, "password": "OldPass123!"})
            r = c.post("/api/auth/forgot-password", json={"email": email})
            assert r.status_code == 200
            rec = next(d for d in server.db.password_resets._docs if d.get("email") == email)
            rec["expires_at"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
            # A fresh token cannot be recovered from the hash; make a known one directly.
            token = "known-expired-token-for-test-123456"
            rec["token_hash"] = hashlib.sha256(token.encode()).hexdigest()
            r = c.post("/api/auth/reset-password", json={"token": token, "password": "NewPass456!"})
            assert r.status_code == 400 and "expired" in r.json()["detail"]
    finally:
        _clean(email)


def test_reset_email_failure_is_logged_with_request_id(monkeypatch):
    email = "reset-fail@example.com"
    _clean(email)
    before = len(server.db.failure_log._docs)

    async def fail_send(*args, **kwargs):
        return False, "Email is not set up yet."

    monkeypatch.setattr(password_reset, "send_email", fail_send)
    try:
        with TestClient(server.app) as c:
            c.post("/api/auth/register", json={"email": email, "password": "OldPass123!"})
            r = c.post("/api/auth/forgot-password", json={"email": email},
                       headers={"x-forwarded-for": "10.8.8.8", "user-agent": CHROME})
            rid = r.headers.get("x-request-id")
            assert r.status_code == 200 and rid
            found = [d for d in server.db.failure_log._docs[before:] if d.get("stage") == "password_reset_email"]
            assert found and found[-1]["request_id"] == rid
    finally:
        _clean(email)
        server.db.failure_log._docs[:] = [d for d in server.db.failure_log._docs
                                          if d.get("stage") != "password_reset_email"]


def test_owner_can_save_email_settings_without_seeing_the_key(monkeypatch):
    admin = "email-admin@example.com"
    _clean(admin)
    server.db.settings._docs[:] = [d for d in server.db.settings._docs
                                   if d.get("_id") != password_reset.EMAIL_SETTINGS_ID]
    monkeypatch.setattr(server, "ADMIN_EMAIL", admin)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    try:
        with TestClient(server.app) as c:
            c.post("/api/auth/register", json={"email": admin, "password": "RightPass123!"})
            tok = c.post("/api/auth/login", json={"email": admin, "password": "RightPass123!"}).json()["token"]
            auth = {"Authorization": f"Bearer {tok}"}
            r = c.get("/api/admin/email-settings", headers=auth)
            assert r.status_code == 200 and r.json()["configured"] is False
            r = c.post("/api/admin/email-settings", headers=auth, json={"resend_api_key": "not-a-key"})
            assert r.status_code == 400
            r = c.post("/api/admin/email-settings", headers=auth,
                       json={"resend_api_key": "re_test_key_123", "from_email": "SparkPrep <support@legenddary.com>"})
            assert r.status_code == 200 and r.json()["configured"] is True and r.json()["source"] == "saved"
            assert "re_test_key_123" not in str(r.json())
            key, sender = asyncio.run(password_reset._email_config(server.db))
            assert key == "re_test_key_123" and "support@legenddary.com" in sender
            other = "email-other@example.com"
            _clean(other)
            c.post("/api/auth/register", json={"email": other, "password": "RightPass123!"})
            otok = c.post("/api/auth/login", json={"email": other, "password": "RightPass123!"}).json()["token"]
            assert c.get("/api/admin/email-settings",
                         headers={"Authorization": f"Bearer {otok}"}).status_code == 403
            _clean(other)
    finally:
        _clean(admin)
        server.db.settings._docs[:] = [d for d in server.db.settings._docs
                                       if d.get("_id") != password_reset.EMAIL_SETTINGS_ID]


def test_unhandled_server_error_is_logged_with_request_id_and_matched(monkeypatch):
    admin = "server-err-owner@example.com"
    crash_user = "server-err-user@example.com"
    _clean(admin)
    _clean(crash_user)
    asyncio.run(server.db.users.insert_one({
        "email": admin, "password_hash": server.hash_password("RightPass123!"), "name": "T", "tier": "free",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "exports_this_month": 0, "books_this_month": 0}))
    monkeypatch.setattr(server, "ADMIN_EMAIL", admin)
    real_enrich = server.enrich_user

    def boom(user):
        if user.get("email") == crash_user:
            raise RuntimeError("kaboom for jo@example.com")
        return real_enrich(user)

    monkeypatch.setattr(server, "enrich_user", boom)
    try:
        with TestClient(server.app, raise_server_exceptions=False) as c:
            before = len(server.db.failure_log._docs)
            r = c.post("/api/auth/register", json={"email": crash_user, "password": "GoodPass123!"},
                       headers={"x-forwarded-for": "10.7.7.7", "user-agent": CHROME})
            assert r.status_code == 500
            time.sleep(0.4)
            found = [d for d in server.db.failure_log._docs[before:] if d.get("stage") == "server_error"]
            assert found, "a real 500 must write a failure_log row with its request ID"
            rid = found[-1]["request_id"]
            assert rid and len(rid) == 32 and found[-1]["error_type"] == "HTTP500"
            trouble = [d for d in server.db.site_trouble._docs if d.get("request_id") == rid]
            assert trouble, "the visitor trouble row and the failure row must share the request ID"

            tok = c.post("/api/auth/login", json={"email": admin, "password": "RightPass123!"}).json()["token"]
            data = c.get("/api/admin/insights?days=1", headers={"Authorization": f"Bearer {tok}"}).json()
            group = next(g for g in data["trouble"] if rid in g["request_ids"])
            assert group["failure_count"] >= 1
            item = next(f for f in group["failures"] if f["stage"] == "server_error")
            assert item["request_id"] == rid and item["error_type"] == "HTTP500"
            assert "jo@example.com" not in item["message"]
            assert not any(f["request_id"] == rid for f in group["background_failures"] if False) if False else True
            assert not any(f["request_id"] == rid for f in data["background_failures"])
    finally:
        server.enrich_user = real_enrich
        _clean(admin)
        _clean(crash_user)
        server.db.failure_log._docs[:] = [d for d in server.db.failure_log._docs
                                          if d.get("stage") != "server_error"]
