"""Owner's one-time "set your password" link (2026-11-30): only the ADMIN_EMAIL account, only with the armed
token, only before it expires, only once. With nothing armed the route does nothing."""
import asyncio
import hashlib
import os
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="sp_owner_reset_"), USE_MEMORY_DB="1",
                  JWT_SECRET="owner-reset-test-" + "x" * 32, ADMIN_EMAIL="owner@example.com")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

TOKEN = "t" * 43
OTHER = "someone@example.com"


def arm(monkeypatch, token=TOKEN, minutes=60):
    monkeypatch.setattr(server, "ADMIN_EMAIL", "owner@example.com")
    monkeypatch.setenv("OWNER_RESET_TOKEN_SHA256", hashlib.sha256(token.encode()).hexdigest())
    monkeypatch.setenv("OWNER_RESET_EXPIRES", (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat())


def ensure_users():
    async def go():
        for email in ("owner@example.com", OTHER):
            if not await server.db.users.find_one({"email": email}):
                await server.db.users.insert_one({
                    "email": email, "password_hash": server.hash_password("OldPassword1"), "name": "x",
                    "tier": "free", "created_at": datetime.now(timezone.utc).isoformat(),
                    "exports_this_month": 0, "books_this_month": 0})
    asyncio.run(go())


def reset(c, token, pw="BrandNewPw99"):
    return c.post("/api/auth/owner-reset", json={"token": token, "password": pw})


def login(c, email, pw):
    return c.post("/api/auth/login", json={"email": email, "password": pw})


def test_does_nothing_when_not_armed(monkeypatch):
    monkeypatch.delenv("OWNER_RESET_TOKEN_SHA256", raising=False)
    monkeypatch.delenv("OWNER_RESET_EXPIRES", raising=False)
    with TestClient(server.app) as c:
        ensure_users()
        assert reset(c, TOKEN).status_code == 400


def test_wrong_token_and_expired_token_are_refused(monkeypatch):
    with TestClient(server.app) as c:
        ensure_users()
        arm(monkeypatch)
        assert reset(c, "w" * 43).status_code == 400
        arm(monkeypatch, minutes=-1)
        r = reset(c, TOKEN)
        assert r.status_code == 400 and "expired" in r.json()["detail"]
        assert login(c, "owner@example.com", "BrandNewPw99").status_code == 401


def test_sets_owner_password_once_and_signs_in(monkeypatch):
    with TestClient(server.app) as c:
        ensure_users()
        arm(monkeypatch, token="u" * 43)
        r = reset(c, "u" * 43, "BrandNewPw99")
        assert r.status_code == 200
        assert r.json()["user"]["email"] == "owner@example.com" and r.json()["user"]["is_admin"]
        assert "access_token" in r.cookies or r.json()["token"]
        assert login(c, "owner@example.com", "BrandNewPw99").status_code == 200
        assert login(c, "owner@example.com", "OldPassword1").status_code == 401
        again = reset(c, "u" * 43, "AnotherPw123")                      # one use only
        assert again.status_code == 400 and "already used" in again.json()["detail"]
        assert login(c, "owner@example.com", "BrandNewPw99").status_code == 200
        assert login(c, OTHER, "OldPassword1").status_code == 200        # nobody else touched


def test_short_password_refused(monkeypatch):
    with TestClient(server.app) as c:
        ensure_users()
        arm(monkeypatch, token="v" * 43)
        assert reset(c, "v" * 43, "short").status_code == 422


def test_signups_list_is_owner_only_and_skips_guests_and_owner(monkeypatch):
    async def add():
        now = datetime.now(timezone.utc).isoformat()
        await server.db.users.insert_one({"email": "newauthor@example.com", "password_hash": "x", "name": "Nia",
                                          "created_at": now, "tier": "free"})
        await server.db.users.insert_one({"email": "guest-1@guest.sparkprep.invalid", "password_hash": "x",
                                          "is_guest": True, "created_at": now})
    with TestClient(server.app) as c:
        ensure_users()
        asyncio.run(add())
        monkeypatch.setattr(server, "ADMIN_EMAIL", "owner@example.com")
        assert c.get("/api/admin/signups").status_code == 401
        tok = login(c, OTHER, "OldPassword1").json()["token"]
        assert c.get("/api/admin/signups", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        arm(monkeypatch, token="z" * 43)
        otok = reset(c, "z" * 43, "OwnerPw12345").json()["token"]
        r = c.get("/api/admin/signups?days=7", headers={"Authorization": f"Bearer {otok}"})
        assert r.status_code == 200
        emails = [x["email"] for x in r.json()["signups"]]
        assert "newauthor@example.com" in emails
        assert "owner@example.com" not in emails and not any("guest" in e for e in emails)
        row = next(x for x in r.json()["signups"] if x["email"] == "newauthor@example.com")
        assert row["name"] == "Nia" and row["free_check"] is False and row["books"] == 0 and row["paid"] is False
