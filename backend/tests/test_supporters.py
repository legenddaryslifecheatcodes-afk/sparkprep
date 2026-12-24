"""Founding Supporters: 30 places, $500 or more, a nameplate only after the money arrives. Stripe is simulated."""
import asyncio
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="sp_sup_"), USE_MEMORY_DB="1", JWT_SECRET="sup-test-" + "x" * 32,
                  ADMIN_EMAIL="root-admin@example.com")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402
import supporters  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


class Obj(dict):
    __getattr__ = dict.get


@pytest.fixture
def made(monkeypatch):
    monkeypatch.setenv("SPARKPREP_PRICING_MODEL", "book_pass")
    monkeypatch.delenv("STRIPE_WEBHOOK_SECRET", raising=False)
    for coll in ("supporters", "payment_transactions"):
        getattr(server.db, coll)._docs.clear()
    st = {}

    def create(**kw):
        sid = f"cs_{len(st) + 1}"
        st[sid] = Obj(id=sid, url="https://pay.test/" + sid, payment_status="unpaid", status="open", kw=kw)
        return st[sid]
    monkeypatch.setattr(server.stripe, "api_key", "sk_test_dummy")
    monkeypatch.setattr(server.stripe.checkout.Session, "create", create)
    monkeypatch.setattr(server.stripe.checkout.Session, "retrieve", lambda sid: st[sid])
    return st


@pytest.fixture(scope="module")
def client():
    with TestClient(server.app) as c:
        yield c


def give(client, dollars=500, name="Ruth Calloway"):
    return client.post("/api/supporters/contribute", json={"amount_cents": dollars * 100, "name": name, "origin_url": "https://sparkprep.legenddary.com"})


def pay(client, st, sid):
    st[sid].update(payment_status="paid", status="complete")
    ev = {"type": "checkout.session.completed", "data": {"object": {"id": sid, "payment_status": "paid"}}}
    return client.post("/api/stripe/webhook", content=json.dumps(ev))


def test_a_nameplate_only_appears_after_the_money_and_only_once(client, made):
    assert give(client, 750).status_code == 200
    kw = made["cs_1"]["kw"]
    assert kw["line_items"][0]["price_data"]["unit_amount"] == 75000 and kw["mode"] == "payment" and kw["expires_at"] > time.time() + 1800
    assert client.get("/api/supporters").json()["supporters"] == []           # not paid: not on the wall
    assert client.get("/api/payments/status/cs_1").json()["payment_status"] == "pending"
    pay(client, made, "cs_1"); pay(client, made, "cs_1")                       # Stripe repeats itself
    assert client.get("/api/payments/status/cs_1").json()["payment_status"] == "paid"
    w = client.get("/api/supporters").json()
    assert [(s["number"], s["name"]) for s in w["supporters"]] == [(1, "Ruth Calloway")] and w["left"] == 29
    assert w["supporters"][0]["joined"] and "750" not in json.dumps(w) and "cs_1" not in json.dumps(w)     # amount stays private
    assert client.get("/api/supporters/paid/cs_1").json() == {"number": 1, "name": "Ruth Calloway"}


def test_coming_back_to_the_site_works_without_the_webhook(client, made):
    give(client)
    made["cs_1"].update(payment_status="paid", status="complete")
    client.get("/api/payments/status/cs_1"); client.get("/api/payments/status/cs_1")
    assert client.get("/api/supporters").json()["left"] == 29


def test_amount_and_name_rules(client, made):
    assert give(client, 0).status_code == 400 and give(client, 25001).status_code == 400
    assert give(client, 500, "www.spam.com").status_code == 400 and not made
    assert give(client, 500, "").status_code == 200
    pay(client, made, "cs_1")
    assert client.get("/api/supporters").json()["supporters"] == [{"number": 1, "name": None, "joined": None}]


def test_a_smaller_gift_is_accepted_but_gets_no_nameplate(client, made):
    assert give(client, 499).status_code == 200
    assert "Does not include" in made["cs_1"]["kw"]["line_items"][0]["price_data"]["product_data"]["description"]
    assert client.get("/api/supporters/paid/cs_1").status_code == 404           # not paid yet
    pay(client, made, "cs_1"); client.get("/api/payments/status/cs_1")
    w = client.get("/api/supporters").json()
    assert w["supporters"] == [] and w["left"] == 30
    assert client.get("/api/supporters/paid/cs_1").json() == {"number": None, "name": None}


def test_there_are_only_ever_30(client, made):
    for i in range(29):
        asyncio.run(supporters.add(server.db, name=f"Person {i}x"))
    assert give(client).status_code == 200                                     # paying for the last place
    assert give(client).status_code == 409                                     # so nobody else can be charged for it
    assert give(client, 25).status_code == 200                                 # a small gift needs no place
    old = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    asyncio.run(server.db.payment_transactions.update_one({"session_id": "cs_1"}, {"$set": {"created_at": old}}))
    assert give(client).status_code == 200                                     # they never paid: it opened up again
    pay(client, made, "cs_3")
    assert give(client).status_code == 409 and client.get("/api/supporters").json()["left"] == 0


def test_only_the_owner_can_add_or_change_a_name(client, made):
    ids = {}
    for email in ("someone@example.com", "root-admin@example.com"):
        if not asyncio.run(server.db.users.find_one({"email": email})):
            asyncio.run(server.db.users.insert_one({"email": email, "password_hash": server.hash_password("TestPass123!"), "name": "R",
                                                    "tier": "free", "created_at": datetime.now(timezone.utc).isoformat()}))
        else:
            asyncio.run(server.db.users.update_one({"email": email}, {"$set": {"password_hash": server.hash_password("TestPass123!")}}))
        ids[email] = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"email": email, "password": "TestPass123!"}).json()["token"]}
        client.cookies.clear()
    them, owner = ids.values()
    assert client.post("/api/supporters/by-hand", json={"name": "Fake Name"}).status_code == 401
    assert client.post("/api/supporters/by-hand", json={"name": "Fake Name"}, headers=them).status_code == 403
    assert client.post("/api/supporters/by-hand", json={"name": "Paid By Check"}, headers=owner).json() == {"number": 1}
    assert client.post("/api/supporters/1/name", json={"name": "x y"}, headers=them).status_code == 403
    assert client.post("/api/supporters/1/name", json={"name": ""}, headers=owner).status_code == 200
    assert client.get("/api/supporters").json()["supporters"][0]["name"] is None
