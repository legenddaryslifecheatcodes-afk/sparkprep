"""Book-pass pricing model: pass, subscription, audit credit, 7-day windows, export gating, safety switch.
Stripe is SIMULATED (no keys/network); the app runs in-process against the in-memory database."""
import asyncio
import hashlib
import hmac
import io
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="sp_bp_"), USE_MEMORY_DB="1", JWT_SECRET="bp-test-" + "x" * 32,
                  ADMIN_EMAIL="root-admin@example.com")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
import book_pass  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

SECRET = "whsec_bp_test"
EMAIL = "reader@example.com"


class Obj(dict):
    __getattr__ = dict.get


@pytest.fixture(autouse=True)
def book_mode(monkeypatch):
    monkeypatch.setenv("SPARKPREP_PRICING_MODEL", "book_pass")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)
    monkeypatch.setattr(book_pass.badges, "FOUNDING_MEMBERS", 0)      # regular prices; the founding tests turn it on
    for coll in ("member_badges", "book_credits", "book_subscriptions", "audits", "payment_transactions", "interior_checks"):
        getattr(server.db, coll)._docs.clear()
    asyncio.run(server.db.users.update_one({"email": EMAIL}, {"$set": {"tier": "free", "beta_active": False}}))


@pytest.fixture
def stripe_fake(monkeypatch):
    st = {"sessions": [], "coupons": [], "expired": [], "objects": {}, "invoices": {}, "subs": {}}

    def create(**kw):
        sid = f"cs_bp_{len(st['sessions']) + 1}_{int(time.time() * 1000) % 100000}"
        s = Obj(id=sid, url=f"https://checkout.stripe.test/{sid}", payment_status="unpaid", status="open", subscription=None,
                invoice=None, metadata=kw.get("metadata", {}))
        st["sessions"].append({"id": sid, **kw}); st["objects"][sid] = s
        return s

    def coupon(**kw):
        st["coupons"].append(kw); return Obj(id=f"coup_{len(st['coupons'])}")

    monkeypatch.setattr(server.stripe, "api_key", "sk_test_dummy")
    monkeypatch.setattr(server.stripe.checkout.Session, "create", create)
    monkeypatch.setattr(server.stripe.checkout.Session, "retrieve", lambda sid: st["objects"][sid])
    monkeypatch.setattr(server.stripe.checkout.Session, "expire", lambda sid: (st["expired"].append(sid), st["objects"][sid].update(status="expired")))
    monkeypatch.setattr(server.stripe.Coupon, "create", coupon)
    monkeypatch.setattr(server.stripe.Invoice, "retrieve", lambda iid: st["invoices"][iid])
    monkeypatch.setattr(server.stripe.Invoice, "list", lambda **kw: Obj(data=st.get("paid_months", {}).get(kw["subscription"], [])))
    monkeypatch.setattr(server.stripe.Subscription, "retrieve", lambda sid: st["subs"][sid])
    return st


@pytest.fixture(scope="module")
def client():
    for email, tier in ((EMAIL, "free"), ("root-admin@example.com", "studio")):
        asyncio.run(server.db.users.insert_one({
            "email": email, "password_hash": server.hash_password("TestPass123!"), "name": "R", "tier": tier,
            "created_at": datetime.now(timezone.utc).isoformat(), "exports_this_month": 0, "books_this_month": 0}))
    with TestClient(server.app) as c:
        r = c.post("/api/auth/login", json={"email": EMAIL, "password": "TestPass123!"})
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        yield c


def uid():
    return str(asyncio.run(server.db.users.find_one({"email": EMAIL}))["_id"])


def signed(event, secret=SECRET):
    body, ts = json.dumps(event).encode(), int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"stripe-signature": f"t={ts},v1={sig}", "content-type": "application/json"}


def hook(client, event):
    body, h = signed(event)
    r = client.post("/api/stripe/webhook", content=body, headers=h)
    assert r.status_code == 200, r.text
    return r


def paid_session_event(sid, **extra):
    return {"id": "evt", "type": "checkout.session.completed",
            "data": {"object": {"id": sid, "payment_status": "paid", "status": "complete", **extra}}}


def invoice(iid, sub="sub_1", period_end=None, paid=True):
    end = int((period_end or datetime.now(timezone.utc) + timedelta(days=30)).timestamp())
    return {"id": iid, "status": "paid" if paid else "open", "paid": paid, "subscription": sub,
            "lines": {"data": [{"period": {"end": end}}]}}


def me(client):
    return client.get("/api/auth/me").json()["user"]


def buy_pass(client, **kw):
    r = client.post("/api/payments/book-pass", json={"origin_url": "https://sparkprep.legenddary.com", **kw})
    assert r.status_code == 200, r.text
    return r.json()


def give_credit(n=1, expires=None):
    for i in range(n):
        asyncio.run(book_pass.entitlements.grant_credit(server.db, uid(), "pass", dedupe_key=f"test:{time.time_ns()}:{i}",
                                                        expires_at=expires))


def make_project(client, ptype="interior"):
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import inch
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(6 * inch, 9 * inch))
    for _ in range(2):
        c.setFont("Times-Roman", 11)
        for i in range(20):
            c.drawString(1.1 * inch, (8.0 - i * 0.3) * inch, "Centered body text well inside the safe margins of the page.")
        c.showPage()
    c.save()
    pid = client.post("/api/projects", json={"name": "My Book", "platform": "kdp", "trim_size": "6x9", "paper_type": "white_50lb",
                                              "binding": "paperback", "page_count": 100, "project_type": ptype}).json()["id"]
    assert client.post(f"/api/projects/{pid}/slot-upload/interior", files={"file": ("b.pdf", buf.getvalue(), "application/pdf")}).status_code == 200
    return pid


# ---------------------------------------------------------------- pricing
def test_pricing_is_served_from_one_place_and_bigger_plans_are_coming_soon(client):
    p = client.get("/api/pricing").json()
    assert p["model"] == "book_pass"
    assert p["audit"]["price_cents"] == 199 and p["book"]["price_cents"] == 7499 and p["book"]["window_days"] == 14
    plans = {x["id"]: x for x in p["plans"]}
    assert plans["member"]["price_cents"] == 999 and plans["member"]["available"] is True
    assert plans["member"]["books_per_period"] == 0 and "book_1" not in plans           # retired: hidden
    assert p["book"]["member_price_cents"] == 4999
    assert p["membership"] == {"plan": "member", "price_cents": 999, "book_price_cents": 4999, "saves_per_book_cents": 2500}
    # bigger plans are "coming soon" and show NO price (their pricing isn't decided)
    for pid in ("book_3", "book_10"):
        assert plans[pid]["available"] is False and plans[pid]["price_cents"] is None and plans[pid]["note"] == "Coming soon"
    assert [p["id"] for p in p["plans"] if p["price_cents"] is not None] == ["member"]


def test_legacy_mode_is_untouched_by_default(client, monkeypatch):
    monkeypatch.delenv("SPARKPREP_PRICING_MODEL", raising=False)
    assert client.get("/api/pricing").json()["model"] == "legacy"
    assert client.post("/api/payments/book-pass", json={"origin_url": "https://x"}).status_code == 404
    assert client.get("/api/me/books").status_code == 404
    assert server.book_pass.audit_price_cents(server.AUDIT_PRICE_CENTS) == 199


def test_old_plans_and_separate_interior_purchase_are_closed_in_book_mode(client, stripe_fake):
    assert client.post("/api/payments/checkout", json={"tier": "author", "origin_url": "https://x"}).status_code == 410
    pid = make_project(client)
    assert client.post(f"/api/projects/{pid}/interior-check/checkout", json={"origin_url": "https://x"}).status_code == 410


def test_audit_costs_1_99_in_book_mode(client, stripe_fake):
    asyncio.run(server.db.audits.insert_one({"audit_id": "aud_price", "paid": False}))
    assert client.post("/api/audit/aud_price/checkout", json={"origin_url": "https://sparkprep.legenddary.com"}).status_code == 200
    assert stripe_fake["sessions"][-1]["line_items"][0]["price_data"]["unit_amount"] == 199


# ---------------------------------------------------------------- one-time book pass
def test_book_pass_purchase_grants_one_book_once(client, stripe_fake):
    assert me(client)["tier"] == "free"
    out = buy_pass(client)
    call = stripe_fake["sessions"][-1]
    assert call["mode"] == "payment" and call["line_items"][0]["price_data"]["unit_amount"] == 7499 and "discounts" not in call
    assert out["you_pay_cents"] == 7499
    assert client.get("/api/me/books").json()["available_books"] == 0            # not paid yet
    sid = call["id"]
    hook(client, paid_session_event(sid)); hook(client, paid_session_event(sid))    # Stripe retries
    assert client.get("/api/me/books").json()["available_books"] == 1
    assert me(client)["tier"] == "author"                                          # plan-locked features unlock while holding a book


def test_success_page_return_grants_the_book_even_if_the_webhook_is_late(client, stripe_fake):
    sid = buy_pass(client)["session_id"]
    stripe_fake["objects"][sid].update(payment_status="paid", status="complete")
    assert client.get(f"/api/payments/status/{sid}").json()["payment_status"] == "paid"
    assert client.get("/api/me/books").json()["available_books"] == 1
    hook(client, paid_session_event(sid))                                          # the late webhook must not double-grant
    assert client.get("/api/me/books").json()["available_books"] == 1


# ---------------------------------------------------------------- 14-day window and export gating
def test_export_needs_a_started_book_then_is_unlimited_for_fourteen_days_then_stops(client):
    pid = make_project(client)
    r = client.post(f"/api/projects/{pid}/export")
    assert r.status_code == 402 and r.json()["detail"]["code"] == "book_required" and r.json()["detail"]["has_credit"] is False

    give_credit(1)
    r = client.post(f"/api/projects/{pid}/export")
    assert r.status_code == 402 and r.json()["detail"]["has_credit"] is True      # has a book but hasn't started this one

    a = client.post(f"/api/projects/{pid}/activate-book")
    assert a.status_code == 200 and a.json()["started"] is True and a.json()["window_days"] == 14
    assert 13 * 86400 < a.json()["seconds_left"] <= 14 * 86400
    assert client.post(f"/api/projects/{pid}/activate-book").json()["started"] is False        # idempotent, no second book used
    assert client.get("/api/me/books").json()["available_books"] == 0

    for i in range(7):                                                             # legacy cap was 5 per book; here it's unlimited
        r = client.post(f"/api/projects/{pid}/export")
        assert r.status_code == 200, (i, r.text)

    asyncio.run(server.db.book_credits.update_one({"project_id": pid}, {"$set": {
        "window_ends_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}}))
    r = client.post(f"/api/projects/{pid}/export")
    assert r.status_code == 402 and r.json()["detail"]["code"] == "book_required"


def test_starting_a_book_without_owning_one_is_refused_and_other_peoples_projects_are_off_limits(client):
    pid = make_project(client)
    r = client.post(f"/api/projects/{pid}/activate-book")
    assert r.status_code == 402 and r.json()["detail"]["code"] == "no_book_credit"
    assert client.post("/api/projects/000000000000000000000000/activate-book").status_code == 404


def test_cover_only_interior_only_and_combined_all_use_exactly_one_book(client):
    give_credit(3)
    used = []
    for ptype in ("interior", "cover", "combined"):
        pid = client.post("/api/projects", json={"name": ptype, "platform": "kdp", "trim_size": "6x9", "paper_type": "white_50lb",
                                                  "binding": "paperback", "page_count": 100, "project_type": ptype}).json()["id"]
        assert client.post(f"/api/projects/{pid}/activate-book").status_code == 200
        used.append(client.get("/api/me/books").json()["available_books"])
    assert used == [2, 1, 0]


def test_beta_testers_and_admins_are_not_gated(client):
    pid = make_project(client)
    asyncio.run(server.db.users.update_one({"email": EMAIL}, {"$set": {"beta_active": True}}))
    assert client.post(f"/api/projects/{pid}/export").status_code == 200


def test_interior_deep_check_is_included_with_the_book_not_sold_separately(client):
    pid = make_project(client)
    assert client.get(f"/api/projects/{pid}/interior-check/status").json() == {"paid": False}
    assert client.post(f"/api/projects/{pid}/interior-check/run").status_code == 402
    give_credit(1); client.post(f"/api/projects/{pid}/activate-book")
    s = client.get(f"/api/projects/{pid}/interior-check/status").json()
    assert s["paid"] is True and s["included_with_book"] is True
    r = client.post(f"/api/projects/{pid}/interior-check/run")
    assert r.status_code == 200 and r.json()["runs_used"] == 1


# ---------------------------------------------------------------- subscriptions
def test_only_the_membership_can_be_bought_for_now(client, stripe_fake):
    for plan in ("book_1", "book_3", "book_10"):
        r = client.post("/api/payments/subscribe", json={"plan": plan, "origin_url": "https://sparkprep.legenddary.com"})
        assert r.status_code == 400 and "coming soon" in r.json()["detail"]
    assert client.post("/api/payments/subscribe", json={"plan": "nope", "origin_url": "https://x"}).status_code == 400
    assert not stripe_fake["sessions"]


def test_a_retired_one_book_plan_still_gets_its_book_each_paid_month_once_per_invoice(client, stripe_fake):
    stripe_fake["subs"]["sub_1"] = Obj(metadata={"user_id": uid(), "plan": "book_1"})
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": invoice("in_1")}})
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": invoice("in_1")}})     # arrives twice
    assert client.get("/api/me/books").json()["available_books"] == 1
    assert client.get("/api/me/books").json()["subscription"]["plan"] == "book_1"
    assert client.get("/api/me/books").json()["is_member"] is False
    hook(client, {"id": "e2", "type": "invoice.paid", "data": {"object": invoice("in_2")}})    # next month's renewal
    assert client.get("/api/me/books").json()["available_books"] == 2


def become_member(client, stripe_fake, sub="sub_m"):
    client.post("/api/payments/subscribe", json={"plan": "member", "origin_url": "https://sparkprep.legenddary.com"})
    sid = stripe_fake["sessions"][-1]["id"]
    stripe_fake["invoices"]["in_m"] = invoice("in_m", sub=sub)
    hook(client, paid_session_event(sid, subscription=sub, invoice="in_m"))


def test_membership_is_9_99_a_month_includes_no_books_and_makes_every_book_49_99(client, stripe_fake):
    assert buy_pass(client)["you_pay_cents"] == 7499                                       # not a member yet
    out = client.post("/api/payments/subscribe", json={"plan": "member", "origin_url": "https://sparkprep.legenddary.com"}).json()
    call = stripe_fake["sessions"][-1]
    pd = call["line_items"][0]["price_data"]
    assert out["you_pay_cents"] == 999
    assert call["mode"] == "subscription" and pd["unit_amount"] == 999 and pd["recurring"] == {"interval": "month"}
    assert call["subscription_data"]["metadata"] == {"user_id": uid(), "product": "subscription", "plan": "member"}
    stripe_fake["invoices"]["in_m"] = invoice("in_m", sub="sub_m")
    hook(client, paid_session_event(call["id"], subscription="sub_m", invoice="in_m"))
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": invoice("in_m", sub="sub_m")}})
    books = client.get("/api/me/books").json()
    assert books["available_books"] == 0 and books["is_member"] is True and books["book_price_cents"] == 4999
    out = buy_pass(client)
    assert out["you_pay_cents"] == 4999 and stripe_fake["sessions"][-1]["line_items"][0]["price_data"]["unit_amount"] == 4999
    pid = make_project(client)
    assert client.get(f"/api/projects/{pid}/book").json()["book_price_cents"] == 4999
    r = client.post("/api/payments/subscribe", json={"plan": "member", "origin_url": "https://sparkprep.legenddary.com"})
    assert r.status_code == 409                                                            # can't join twice


def test_member_price_stops_when_the_membership_lapses_or_is_cancelled(client, stripe_fake):
    become_member(client, stripe_fake)
    assert buy_pass(client)["you_pay_cents"] == 4999
    hook(client, {"id": "e", "type": "customer.subscription.updated", "data": {"object": {"id": "sub_m", "status": "past_due"}}})
    assert buy_pass(client)["you_pay_cents"] == 7499
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": invoice("in_m2", sub="sub_m")}})   # paid again
    assert buy_pass(client)["you_pay_cents"] == 4999
    hook(client, {"id": "e", "type": "customer.subscription.deleted", "data": {"object": {"id": "sub_m"}}})
    assert buy_pass(client)["you_pay_cents"] == 7499 and client.get("/api/me/books").json()["is_member"] is False


def test_audit_credit_comes_off_the_member_book_price(client, stripe_fake):
    become_member(client, stripe_fake)
    paid_audit()
    out = buy_pass(client, audit_id="aud_1")
    assert out["you_pay_cents"] == 4999 - 199 and out["audit_credit_cents"] == 199


def test_invoice_paid_arriving_before_checkout_completed_still_works(client, stripe_fake):
    stripe_fake["subs"]["sub_9"] = Obj(metadata={"user_id": uid(), "plan": "book_1"})
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": invoice("in_9", sub="sub_9")}})
    assert client.get("/api/me/books").json()["available_books"] == 1


def test_newer_stripe_invoice_shape_is_understood(client, stripe_fake):
    inv = invoice("in_new", sub=None); inv.pop("subscription")
    inv["parent"] = {"subscription_details": {"subscription": "sub_new"}}
    stripe_fake["subs"]["sub_new"] = Obj(metadata={"user_id": uid(), "plan": "book_1"})
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": inv}})
    assert client.get("/api/me/books").json()["available_books"] == 1


def test_unused_subscription_books_expire_with_the_month_and_cancellation_stops_new_ones(client, stripe_fake):
    stripe_fake["subs"]["sub_1"] = Obj(metadata={"user_id": uid(), "plan": "book_1"})
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": invoice("in_a", period_end=datetime.now(timezone.utc) - timedelta(days=1))}})
    assert client.get("/api/me/books").json()["available_books"] == 0                          # last month's unused book is gone
    hook(client, {"id": "e", "type": "invoice.paid", "data": {"object": invoice("in_b")}})
    hook(client, {"id": "e", "type": "customer.subscription.deleted", "data": {"object": {"id": "sub_1"}}})
    assert client.get("/api/me/books").json()["available_books"] == 1                          # paid-for book stays usable
    assert client.get("/api/me/books").json()["subscription"]["status"] == "canceled"
    pid = make_project(client)
    assert client.post(f"/api/projects/{pid}/activate-book").status_code == 200                # a started book keeps its 7 days


def test_failed_renewal_grants_nothing(client, stripe_fake):
    stripe_fake["subs"]["sub_1"] = Obj(metadata={"user_id": uid(), "plan": "book_1"})
    hook(client, {"id": "e", "type": "invoice.payment_failed", "data": {"object": {"subscription": "sub_1"}}})
    assert client.get("/api/me/books").json()["available_books"] == 0


# ---------------------------------------------------------------- audit credit
def paid_audit(aid="aud_1", amount=199):
    asyncio.run(server.db.audits.insert_one({"audit_id": aid, "paid": True}))
    asyncio.run(server.db.payment_transactions.insert_one({"session_id": f"cs_{aid}", "audit_id": aid, "product": "audit_099",
                                                           "amount": amount, "payment_status": "paid"}))


def test_audit_credit_reduces_a_book_pass_by_what_the_audit_cost(client, stripe_fake):
    paid_audit()
    out = buy_pass(client, audit_id="aud_1")
    assert out["you_pay_cents"] == 7499 - 199 == 7300 and out["audit_credit_cents"] == 199
    assert stripe_fake["coupons"][-1]["amount_off"] == 199 and stripe_fake["coupons"][-1]["duration"] == "once"
    assert stripe_fake["sessions"][-1]["discounts"] == [{"coupon": "coup_1"}]
    assert stripe_fake["sessions"][-1]["metadata"]["audit_id"] == "aud_1"


def test_audit_credit_is_kept_for_the_book_not_spent_on_the_membership(client, stripe_fake):
    paid_audit()
    out = client.post("/api/payments/subscribe", json={"plan": "member", "origin_url": "https://sparkprep.legenddary.com", "audit_id": "aud_1"}).json()
    assert out["you_pay_cents"] == 999 and out["audit_credit_cents"] == 0 and "discounts" not in stripe_fake["sessions"][-1]
    assert buy_pass(client, audit_id="aud_1")["audit_credit_cents"] == 199                  # still there for the book


def test_an_audit_credit_can_only_be_used_once(client, stripe_fake):
    paid_audit()
    first = buy_pass(client, audit_id="aud_1")["session_id"]
    again = buy_pass(client, audit_id="aud_1")                                 # retry before paying: old checkout is retired, credit reissued
    assert first in stripe_fake["expired"] and again["audit_credit_cents"] == 199
    hook(client, paid_session_event(again["session_id"]))                      # the second one is paid
    r = client.post("/api/payments/book-pass", json={"origin_url": "https://sparkprep.legenddary.com", "audit_id": "aud_1"})
    assert r.status_code == 409 and "already been used" in r.json()["detail"]


def test_a_purchase_already_in_progress_cannot_double_spend_the_credit(client, stripe_fake):
    paid_audit()
    sid = buy_pass(client, audit_id="aud_1")["session_id"]
    stripe_fake["objects"][sid].update(payment_status="paid", status="complete")     # paid, webhook not processed yet
    r = client.post("/api/payments/book-pass", json={"origin_url": "https://sparkprep.legenddary.com", "audit_id": "aud_1"})
    assert r.status_code == 409


def test_credit_is_returned_if_the_checkout_expires_unpaid(client, stripe_fake):
    paid_audit()
    sid = buy_pass(client, audit_id="aud_1")["session_id"]
    hook(client, {"id": "e", "type": "checkout.session.expired", "data": {"object": {"id": sid, "metadata": {"audit_id": "aud_1"}}}})
    assert asyncio.run(server.db.audits.find_one({"audit_id": "aud_1"}))["credit_reserved_session"] is None
    assert buy_pass(client, audit_id="aud_1")["audit_credit_cents"] == 199


def test_unpaid_or_unknown_audits_give_no_credit_and_credit_never_exceeds_what_was_paid(client, stripe_fake):
    asyncio.run(server.db.audits.insert_one({"audit_id": "aud_unpaid", "paid": False}))
    assert client.post("/api/payments/book-pass", json={"origin_url": "https://x", "audit_id": "aud_unpaid"}).status_code == 400
    assert client.post("/api/payments/book-pass", json={"origin_url": "https://x", "audit_id": "nope"}).status_code == 404
    paid_audit("aud_old", amount=99)                                           # an early $0.99 audit is credited $0.99, not $1.99
    assert buy_pass(client, audit_id="aud_old")["audit_credit_cents"] == 99


def test_checkout_only_ever_returns_to_our_own_sites(client, stripe_fake):
    buy_pass(client, origin_url="https://evil.example/phish") if False else None
    r = client.post("/api/payments/book-pass", json={"origin_url": "https://evil.example/phish"})
    assert r.status_code == 200
    assert stripe_fake["sessions"][-1]["success_url"].startswith("https://sparkprep.legenddary.com/payment/success")


def test_displayed_audit_price_matches_the_charged_price_in_legacy_mode(client, monkeypatch):
    # /api/pricing is what every page displays; it must equal what the audit checkout actually charges.
    monkeypatch.delenv("SPARKPREP_PRICING_MODEL", raising=False)
    assert client.get("/api/pricing").json()["model"] == "legacy"
    assert client.get("/api/pricing").json()["audit"]["price_cents"] == server.AUDIT_PRICE_CENTS


# ---------------------------------------------------------------- same-book protection (one pass = one book)
import random  # noqa: E402

_VOCAB = ("river lantern quiet harbor sister winter letter garden stone mother silver morning thunder orchard "
          "promise shadow ribbon captain village window whisper meadow engine candle forest daughter bridge "
          "copper feather island kettle ladder marble needle pocket saddle timber violet wagon anchor basket "
          "cellar dragon ember falcon glacier hollow ivory jasper kitten lemon mirror nectar oyster parlor "
          "quarry raven spindle tulip umber velvet willow yarrow zephyr walked found carried remembered "
          "opened waited laughed answered followed turned the a of and to in her his their under over across").split()


def _manuscript(seed, sentences=260):
    rnd = random.Random(seed)
    return [" ".join(rnd.choice(_VOCAB) for _ in range(rnd.randint(8, 14))).capitalize() + "." for _ in range(sentences)]


def _revise(sents, seed=7):
    """What an author does between exports: fix some sentences, cut one, add a short new scene."""
    rnd = random.Random(seed)
    out = list(sents)
    for i in rnd.sample(range(len(out)), len(out) // 8):
        w = out[i].rstrip(".").split()
        w[rnd.randrange(len(w))] = rnd.choice(_VOCAB)
        out[i] = " ".join(w) + "."
    del out[40]
    return out + _manuscript(seed + 1000, 15)


def _pdf(sentences):
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import inch
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(6 * inch, 9 * inch))
    lines, cur = [], ""
    for word in " ".join(sentences).split():
        if len(cur) + len(word) + 1 > 55:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    lines.append(cur)
    for start in range(0, len(lines), 22):
        c.setFont("Times-Roman", 11)
        for i, line in enumerate(lines[start:start + 22]):
            c.drawString(1.1 * inch, (8.0 - i * 0.3) * inch, line)
        c.showPage()
    c.save()
    return buf.getvalue()


def _upload_interior(client, pid, sentences):
    r = client.post(f"/api/projects/{pid}/slot-upload/interior", files={"file": ("b.pdf", _pdf(sentences), "application/pdf")})
    assert r.status_code == 200, r.text


def _started_interior_book(client, sentences):
    pid = make_project(client)
    _upload_interior(client, pid, sentences)
    give_credit(1)
    assert client.post(f"/api/projects/{pid}/activate-book").status_code == 200
    return pid


def _admin_client():
    c = TestClient(server.app)
    r = c.post("/api/auth/login", json={"email": "root-admin@example.com", "password": "TestPass123!"})
    c.headers["Authorization"] = "Bearer " + r.json()["token"]
    return c


def test_revisions_of_the_same_book_export_freely_but_a_different_book_is_blocked(client):
    book_a = _manuscript(1)
    pid = _started_interior_book(client, book_a)
    assert client.post(f"/api/projects/{pid}/export").status_code == 200                 # first export = baseline

    _upload_interior(client, pid, _revise(book_a))                                      # typo fixes, a cut, a new scene
    assert client.post(f"/api/projects/{pid}/export").status_code == 200

    _upload_interior(client, pid, _manuscript(2))                                       # a whole different book
    r = client.post(f"/api/projects/{pid}/export")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "different_book", r.text
    assert "start a new book" in r.json()["detail"]["msg"]
    flags = [f for f in server.db.book_flags._docs if f["project_id"] == pid]
    assert flags and flags[-1]["verdict"] == "different" and flags[-1]["blocked"] is True

    _upload_interior(client, pid, book_a)                                               # putting the real book back works
    assert client.post(f"/api/projects/{pid}/export").status_code == 200


def test_support_can_confirm_it_really_is_the_same_book(client, monkeypatch):
    monkeypatch.setattr(server, "ADMIN_EMAIL", "root-admin@example.com")   # independent of which test file imported server first
    pid = _started_interior_book(client, _manuscript(11))
    assert client.post(f"/api/projects/{pid}/export").status_code == 200
    _upload_interior(client, pid, _manuscript(12))
    assert client.post(f"/api/projects/{pid}/export").status_code == 409

    assert client.post("/api/admin/book-flags/rebaseline", json={"project_id": pid}).status_code == 403   # customers can't
    admin = _admin_client()
    listed = admin.get("/api/admin/book-flags").json()["flags"]
    assert any(f["project_id"] == pid and f["user_email"] == EMAIL for f in listed)
    assert admin.post("/api/admin/book-flags/rebaseline", json={"project_id": pid}).status_code == 200
    assert client.post(f"/api/projects/{pid}/export").status_code == 200                 # new baseline
    assert all(f["reviewed"] for f in server.db.book_flags._docs if f["project_id"] == pid)


# ---------------------------------------------------------------- the owner's reset
def _set_end(pid, delta):
    asyncio.run(server.db.book_credits.update_one({"project_id": pid}, {"$set": {
        "window_ends_at": (datetime.now(timezone.utc) + delta).isoformat()}}))


def test_only_the_owner_can_see_or_reset_paid_books(client, monkeypatch):
    monkeypatch.setattr(server, "ADMIN_EMAIL", "root-admin@example.com")
    pid = _started_interior_book(client, _manuscript(81))
    _set_end(pid, timedelta(days=2))
    before = client.get(f"/api/projects/{pid}/book").json()["ends_at"]
    assert client.get("/api/admin/books").status_code == 403
    assert client.post("/api/admin/books/reset", json={"project_id": pid}).status_code == 403
    nobody = TestClient(server.app)
    assert nobody.get("/api/admin/books").status_code == 401
    assert nobody.post("/api/admin/books/reset", json={"project_id": pid}).status_code == 401
    assert client.get(f"/api/projects/{pid}/book").json()["ends_at"] == before


def test_owner_reset_gives_a_fresh_14_days_before_or_after_the_time_ran_out(client, monkeypatch):
    monkeypatch.setattr(server, "ADMIN_EMAIL", "root-admin@example.com")
    book = _manuscript(82)
    pid = _started_interior_book(client, book)
    assert client.post(f"/api/projects/{pid}/export").status_code == 200
    admin = _admin_client()

    _set_end(pid, timedelta(days=4))                                       # back after 10 days, 4 left
    r = admin.post("/api/admin/books/reset", json={"project_id": pid})
    assert r.status_code == 200 and r.json()["changed"] is True and r.json()["resets"] == 1
    assert 13.9 * 86400 < client.get(f"/api/projects/{pid}/book").json()["seconds_left"] <= 14 * 86400
    again = admin.post("/api/admin/books/reset", json={"project_id": pid}).json()       # a double click
    assert again["changed"] is False and again["resets"] == 1

    _set_end(pid, timedelta(days=-6))                                      # back after the time ran out
    assert client.post(f"/api/projects/{pid}/export").status_code == 402
    listed = next(b for b in admin.get("/api/admin/books").json()["books"] if b["project_id"] == pid)
    assert listed["active"] is False and listed["email"] == EMAIL and listed["title"] == "My Book"
    assert admin.post("/api/admin/books/reset", json={"project_id": pid}).json()["resets"] == 2
    assert client.post(f"/api/projects/{pid}/export").status_code == 200   # working again, nothing to pay
    assert client.get("/api/me/books").json()["available_books"] == 0       # and no extra book was given away

    _upload_interior(client, pid, _manuscript(83))                         # still locked to the same book
    assert client.post(f"/api/projects/{pid}/export").json()["detail"]["code"] == "different_book"


def test_reset_leaves_other_books_alone_and_refuses_unpaid_or_unknown_ones(client, monkeypatch):
    monkeypatch.setattr(server, "ADMIN_EMAIL", "root-admin@example.com")
    one, two = _started_interior_book(client, _manuscript(84)), _started_interior_book(client, _manuscript(85))
    _set_end(one, timedelta(days=1)); _set_end(two, timedelta(days=1))
    admin = _admin_client()
    assert admin.post("/api/admin/books/reset", json={"project_id": one}).status_code == 200
    assert client.get(f"/api/projects/{two}/book").json()["seconds_left"] <= 86400
    unpaid = make_project(client)
    for bad in (unpaid, "0" * 24, "not-a-book"):
        assert admin.post("/api/admin/books/reset", json={"project_id": bad}).status_code == 404
    assert unpaid not in [b["project_id"] for b in admin.get("/api/admin/books").json()["books"]]


def test_a_reset_book_whose_files_were_erased_works_again_after_a_new_upload(client, monkeypatch):
    monkeypatch.setattr(server, "ADMIN_EMAIL", "root-admin@example.com")
    book = _manuscript(86)
    pid = _started_interior_book(client, book)
    _set_end(pid, timedelta(days=-1))
    asyncio.run(server.run_file_retention(datetime.now(timezone.utc) + timedelta(days=8)))
    assert client.get(f"/api/projects/{pid}").json()["files_erased_at"]
    admin = _admin_client()
    assert next(b for b in admin.get("/api/admin/books").json()["books"] if b["project_id"] == pid)["files_erased"] is True
    assert admin.post("/api/admin/books/reset", json={"project_id": pid}).status_code == 200
    _upload_interior(client, pid, book)
    assert client.get(f"/api/projects/{pid}").json()["files_erased_at"] is None
    assert client.post(f"/api/projects/{pid}/export").status_code == 200
    asyncio.run(server.run_file_retention(datetime.now(timezone.utc) + timedelta(days=13)))   # kept the full 14 days
    assert not client.get(f"/api/projects/{pid}").json()["files_erased_at"]


def test_unclear_cases_are_let_through_and_flagged_never_blocked(client):
    pid = _started_interior_book(client, _manuscript(21))
    assert client.post(f"/api/projects/{pid}/export").status_code == 200
    _upload_interior(client, pid, _manuscript(21, sentences=4))                         # too little text to judge
    assert client.post(f"/api/projects/{pid}/export").status_code == 200
    assert any(f["project_id"] == pid and f["verdict"] == "unclear" and not f["blocked"] for f in server.db.book_flags._docs)


def test_a_fingerprinting_failure_never_blocks_an_export(client, monkeypatch):
    pid = _started_interior_book(client, _manuscript(31))

    def boom(*a, **k):
        raise RuntimeError("OCR fell over")
    monkeypatch.setattr(book_pass.fingerprint, "project_fingerprint", boom)
    assert client.post(f"/api/projects/{pid}/export").status_code == 200
    assert client.post(f"/api/projects/{pid}/export").status_code == 200


def test_decision_rules():
    fpm = book_pass.fingerprint
    a, b = _manuscript(41), _manuscript(42)

    def sk(s):
        return {"sketch": fpm.text_sketch(fpm.words_of(" ".join(s))), "words": 1}

    def cover(words):
        return {"words": sorted(set(words.split()))}

    same_cover = cover("the lantern keeper maria cole a novel she carried the light across the winter harbor")
    new_art = cover("the lantern keeper maria cole a novel she carried light across winter harbor bestselling")
    other = cover("iron orchard james reed thriller nobody leaves the valley alive until the last engine stops")

    assert fpm.compare({"interior": sk(a)}, {"interior": sk(_revise(a))})[0] == "same"
    assert fpm.compare({"interior": sk(a)}, {"interior": sk(b)})[0] == "different"
    # same interior, redesigned cover -> fine; same cover wording, swapped-in different interior -> blocked
    assert fpm.compare({"interior": sk(a), "cover": same_cover}, {"interior": sk(a), "cover": other})[0] == "same"
    assert fpm.compare({"interior": sk(a), "cover": same_cover}, {"interior": sk(b), "cover": same_cover})[0] == "different"
    # cover-only books: new art on the same cover is fine, a different book's cover is not
    assert fpm.compare({"cover": same_cover}, {"cover": new_art})[0] == "same"
    assert fpm.compare({"cover": same_cover}, {"cover": other})[0] == "different"
    # adding the other half of the book later is not a different book, and becomes part of the baseline
    assert fpm.compare({"cover": same_cover}, {"cover": same_cover, "interior": sk(a)})[0] == "same"
    assert fpm.merge({"cover": same_cover, "interior": None}, {"cover": other, "interior": sk(a)}) == {"cover": same_cover, "interior": sk(a)}
    # every stored number fits MongoDB's signed 64-bit integers
    assert max(sk(a)["sketch"]) < 2 ** 63


def test_cover_words_are_read_from_a_real_cover_image(tmp_path):
    pytest.importorskip("pytesseract")
    from PIL import Image, ImageDraw, ImageFont
    fpm = book_pass.fingerprint

    def draw(bg, lines, name):
        img = Image.new("RGB", (1500, 2250), bg)
        d = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("arial.ttf", 90)
        except OSError:
            font = ImageFont.load_default()
        ink = (0, 0, 0) if sum(bg) > 380 else (255, 255, 255)
        for i, line in enumerate(lines):
            d.text((120, 200 + i * 170), line, fill=ink, font=font)
        p = tmp_path / name
        img.save(p)
        return str(p)

    text = ["THE LANTERN KEEPER", "Maria Cole", "She carried the light", "across the winter harbor"]
    first = fpm.cover_signature(draw((240, 230, 200), text, "a.png"), False)
    redesign = fpm.cover_signature(draw((30, 40, 90), text, "b.png"), False)
    other = fpm.cover_signature(draw((240, 230, 200), ["IRON ORCHARD", "James Reed", "Nobody leaves the valley", "until the engine stops"], "c.png"), False)
    assert first and redesign and other
    assert fpm.compare({"cover": first}, {"cover": redesign})[0] == "same"
    assert fpm.compare({"cover": first}, {"cover": other})[0] == "different"


def test_a_book_can_gain_its_other_half_but_not_trade_it_for_another_books():
    fpm = book_pass.fingerprint
    a, b = _manuscript(51), _manuscript(52)
    cover_a = {"words": sorted(set("the lantern keeper maria cole she carried the light across the winter harbor".split()))}
    sk = lambda s: {"sketch": fpm.text_sketch(fpm.words_of(" ".join(s))), "words": 1}  # noqa: E731
    started_as_cover = {"parts": ["cover"], "cover": cover_a, "interior": None}
    # cover-only book -> add its interior (the "Add the interior" button): same book
    assert fpm.compare(started_as_cover, {"parts": ["cover", "interior"], "cover": cover_a, "interior": sk(a)})[0] == "same"
    # cover-only book switched to interior-only with some other book's pages: blocked
    assert fpm.compare(started_as_cover, {"parts": ["interior"], "cover": None, "interior": sk(b)})[0] == "different"
    merged = fpm.merge(started_as_cover, {"parts": ["cover", "interior"], "cover": cover_a, "interior": sk(a)})
    assert merged["parts"] == ["cover", "interior"] and merged["interior"] == sk(a)


def test_adding_the_other_half_keeps_it_one_book_at_one_price(client):
    pid = _started_interior_book(client, _manuscript(61))
    before = client.get("/api/me/books").json()
    assert client.patch(f"/api/projects/{pid}", json={"project_type": "combined"}).status_code == 200
    after = client.get("/api/me/books").json()
    assert client.get(f"/api/projects/{pid}/book").json()["active"] is True        # same window, same book
    assert after["available_books"] == before["available_books"]                    # nothing extra spent
    assert len(after["active_windows"]) == len(before["active_windows"])



def test_the_assistants_price_source_shows_the_book_prices_not_the_retired_plans(client):
    specs = client.get("/api/specs").json()
    assert "tiers" not in specs                                    # no Author/Creator Pro/Publisher/Studio prices
    pr = specs["pricing"]
    assert pr["audit"]["price_cents"] == 199 and pr["book"]["price_cents"] == 7499
    assert [p["price_cents"] for p in pr["plans"]] == [999, None, None]


def test_upgrade_messages_quote_the_book_prices_not_old_plan_names(client):
    r = client.post("/api/ai/blurb", json={"title": "x", "genre": "x", "synopsis": "x"})
    assert r.status_code in (402, 503), r.text
    if r.status_code == 402:
        msg = r.json()["detail"]
        assert "$74.99" in msg and "$49.99 per book with a $9.99/month membership" in msg and "Author" not in msg
    r = client.patch("/api/team/branding", json={"brand_name": "x"})
    assert r.status_code == 402 and "coming soon" in r.json()["detail"] and "Studio" not in r.json()["detail"]


def test_paid_feature_message_wording():
    msg = server._paid_msg("AI Cover Generation requires the Author plan or higher.", "AI Cover Generation")
    assert msg == ("AI Cover Generation is included with a book — $74.99 for one book (cover, interior, or both), "
                   "or $49.99 per book with a $9.99/month membership.")


# ---------------------------------------------------------------- disk housekeeping (the server disk is 1 GB)
def _project_files(pid):
    return sorted(p.name for folder in (server.UPLOAD_DIR, server.EXPORT_DIR) for p in folder.glob(f"{pid}_*"))


def test_deleting_a_project_removes_its_files_and_only_its_files(client):
    keep_pid = _started_interior_book(client, _manuscript(71))
    assert client.post(f"/api/projects/{keep_pid}/export").status_code == 200
    gone_pid = _started_interior_book(client, _manuscript(72))
    assert client.post(f"/api/projects/{gone_pid}/export").status_code == 200
    keep_before = _project_files(keep_pid)
    assert _project_files(gone_pid) and keep_before                               # uploads + exports exist on disk

    assert client.delete(f"/api/projects/{gone_pid}").status_code == 200
    assert _project_files(gone_pid) == []                                         # nothing left behind
    assert _project_files(keep_pid) == keep_before                                # the other book is untouched


def test_only_the_three_newest_exports_are_kept_and_the_newest_still_downloads(client):
    pid = _started_interior_book(client, _manuscript(81))
    names = []
    for _ in range(5):
        r = client.post(f"/api/projects/{pid}/export")
        assert r.status_code == 200
        names.append(r.json()["download_url"].rsplit("/", 1)[-1])
        time.sleep(0.02)                                                          # distinct modification times
    on_disk = {p.name for p in server.EXPORT_DIR.glob(f"{pid}_*")}
    assert on_disk == set(names[-3:])
    token = client.headers["Authorization"].split(" ", 1)[1]                      # download links carry the token, as the app sends them
    assert client.get(f"/api/projects/{pid}/download/{names[-1]}", params={"token": token}).status_code == 200


def test_audit_files_are_deleted_as_soon_as_the_customer_downloads_the_report(client):
    aid = client.post("/api/audit/start", json={"platform": "kdp", "trim_size": "6x9", "file_type": "interior"}).json()["audit_id"]
    r = client.post(f"/api/audit/{aid}/upload", files={"file": ("book.pdf", _pdf(_manuscript(91)), "application/pdf")})
    assert r.status_code == 200, r.text
    assert list(server.UPLOAD_DIR.glob(f"audit_{aid}_*"))                         # the upload is on disk after scanning
    asyncio.run(server.db.audits.update_one({"audit_id": aid}, {"$set": {"paid": True}}))

    r = client.get(f"/api/audit/{aid}/report")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    assert list(server.UPLOAD_DIR.glob(f"audit_{aid}_*")) == []                   # gone right after the download
    assert not (server.EXPORT_DIR / f"{aid}_report.pdf").exists()

    again = client.get(f"/api/audit/{aid}/report")                                 # re-download still works (built from findings)
    assert again.status_code == 200 and again.content[:5] == b"%PDF-"
    page = client.get(f"/api/audit/{aid}").json()                                  # and the on-screen report is intact
    assert page["paid"] is True and page["full_report"]


# ---------------------------------------------------------------- locked title and author name (2026-10-28)
def _cover_words(text):
    return {"words": sorted(set(book_pass.fingerprint.words_of(text)))}


def test_title_and_author_lock_once_the_book_is_started(client, monkeypatch):
    monkeypatch.setattr(server, "ADMIN_EMAIL", "root-admin@example.com")
    pid = make_project(client)
    assert client.patch(f"/api/projects/{pid}", json={"name": "The Long Road", "author_name": "Jo Davis"}).status_code == 200
    assert client.patch(f"/api/projects/{pid}", json={"name": "The Longer Road"}).status_code == 200   # free to change before
    assert client.get(f"/api/projects/{pid}").json().get("title_lock") is None

    give_credit(1)
    assert client.post(f"/api/projects/{pid}/activate-book").status_code == 200
    p = client.get(f"/api/projects/{pid}").json()
    assert p["title_lock"]["title"] == "The Longer Road" and p["title_lock"]["author"] == "Jo Davis"

    for change in ({"name": "A Different Book"}, {"author_name": "Someone Else"}):
        r = client.patch(f"/api/projects/{pid}", json=change)
        assert r.status_code == 409 and r.json()["detail"]["code"] == "title_locked", r.text
    assert client.patch(f"/api/projects/{pid}", json={"name": "the  longer road", "page_count": 120}).status_code == 200  # same name

    # the owner can correct a real typo from Admin; customers can't
    fix = {"project_id": f"https://sparkprep.legenddary.com/editor/{pid}", "name": "The Longest Road", "author_name": "Jo Davies"}
    assert client.post("/api/admin/projects/title", json=fix).status_code == 403
    assert _admin_client().post("/api/admin/projects/title", json=fix).status_code == 200
    p = client.get(f"/api/projects/{pid}").json()
    assert p["name"] == "The Longest Road" and p["title_lock"]["author"] == "Jo Davies"


def test_export_is_blocked_when_the_cover_shows_a_different_title(client, monkeypatch):
    pid = make_project(client)
    client.patch(f"/api/projects/{pid}", json={"name": "Legenddary Mindset", "author_name": "Joshua Davis"})
    give_credit(1)
    assert client.post(f"/api/projects/{pid}/activate-book").status_code == 200

    interior = {"sketch": list(range(256))}
    cover = {"now": _cover_words("Legenddary Mindset The Awakening Joshua Davis a story of grit and second chances")}
    monkeypatch.setattr(book_pass.fingerprint, "project_fingerprint",
                        lambda p, d: {"title": "", "parts": ["cover", "interior"], "interior": interior, "cover": cover["now"]})
    assert client.post(f"/api/projects/{pid}/export").status_code == 200                       # baseline

    cover["now"] = _cover_words("Legenddary Mindset The Awakening Joshua Davis new art new colors and a fresh back cover")
    assert client.post(f"/api/projects/{pid}/export").status_code == 200                       # a redesigned cover is fine

    cover["now"] = _cover_words("Sunset Recipes for Busy Families by Maria Lopez a cookbook full of quick dinners")
    r = client.post(f"/api/projects/{pid}/export")                                             # same manuscript, new name
    assert r.status_code == 409 and r.json()["detail"]["code"] == "title_changed", r.text
    assert "Legenddary Mindset" in r.json()["detail"]["msg"]
    assert any(f["project_id"] == pid and f["verdict"] == "title_changed" and f["blocked"] for f in server.db.book_flags._docs)


def test_a_title_ocr_never_read_is_only_flagged_never_blocked():
    fpm = book_pass.fingerprint
    lock = {"title": "Legenddary Mindset", "author": "Joshua Davis"}
    unreadable_at_start = _cover_words("swirly art only some words here and there nothing else to read")
    other = _cover_words("Sunset Recipes for Busy Families by Maria Lopez quick dinners for every night")
    assert fpm.locked_name_verdict(lock, unreadable_at_start, other)[0] == "unclear"
    assert fpm.locked_name_verdict(lock, None, None)[0] == "ok"                                 # no cover text at all
    assert fpm.locked_name_verdict(lock, other, _cover_words("tiny"))[0] == "ok"              # too little read to judge


# ---------------------------------------------------------------- founding members: 20% off while they stay
@pytest.fixture
def founding(monkeypatch):
    monkeypatch.setattr(book_pass.badges, "FOUNDING_MEMBERS", 100)


def charged(stripe_fake):
    return stripe_fake["sessions"][-1]["line_items"][0]["price_data"]["unit_amount"]


def join(client):
    r = client.post("/api/payments/subscribe", json={"plan": "member", "origin_url": "https://sparkprep.legenddary.com"})
    assert r.status_code == 200, r.text
    return r.json()


def test_founding_member_pays_20_percent_less_everywhere(client, stripe_fake, founding):
    p = client.get("/api/pricing").json()
    assert p["founding"] == {"percent": 20, "total": 100, "mine": False, "stone_months": 3, "left": 100, "price_cents": 799, "book_price_cents": 3999}
    assert p["membership"]["price_cents"] == 999                              # the regular price is still shown as regular
    become_member(client, stripe_fake)
    assert charged(stripe_fake) == 799 and stripe_fake["sessions"][-1]["expires_at"] - time.time() > 30 * 60
    assert buy_pass(client)["you_pay_cents"] == 3999 and charged(stripe_fake) == 3999
    asyncio.run(server.db.audits.insert_one({"audit_id": "aud_f", "paid": False, "file_type": "interior"}))
    for level, cents in (("standard", 159), ("advanced", 799)):
        assert client.post("/api/audit/aud_f/checkout", json={"origin_url": "https://x", "level": level}).status_code == 200
        assert charged(stripe_fake) == cents
    p = client.get("/api/pricing").json()                                     # and what they see is what they are charged
    assert (p["audit"]["price_cents"], p["advanced_audit"]["price_cents"], p["membership"]["book_price_cents"]) == (159, 799, 3999)
    assert p["founding"]["mine"] is True and client.get("/api/me/books").json()["founding_discount"] is True


def test_founding_discount_is_gone_for_good_after_leaving_early(client, stripe_fake, founding):
    become_member(client, stripe_fake)
    asyncio.run(book_pass.purchases.on_subscription_updated(server.db, "sub_m", "past_due"))    # card failed: paused
    assert buy_pass(client)["you_pay_cents"] == 7499
    asyncio.run(book_pass.purchases.on_subscription_updated(server.db, "sub_m", "active"))      # fixed: back
    assert buy_pass(client)["you_pay_cents"] == 3999
    asyncio.run(book_pass.purchases.on_subscription_deleted(server.db, "sub_m"))                # left
    assert buy_pass(client)["you_pay_cents"] == 7499
    assert client.get("/api/pricing").json()["founding"]["left"] == 0
    become_member(client, stripe_fake, sub="sub_back")                                          # came back
    assert charged(stripe_fake) == 999 and buy_pass(client)["you_pay_cents"] == 4999


def test_the_101st_member_pays_the_regular_price(client, stripe_fake, founding):
    for i in range(99):
        asyncio.run(book_pass.entitlements.register_subscription(server.db, user_id=f"m{i}", subscription_id=f"s{i}", plan="member"))
    now = datetime.now(timezone.utc)
    held = {"session_id": "held", "user_id": "someone", "product": "subscription", "founding": True, "payment_status": "pending"}
    asyncio.run(server.db.payment_transactions.insert_one({**held, "created_at": now.isoformat()}))
    join(client)
    assert charged(stripe_fake) == 999                                        # the last spot is being paid for by someone else
    asyncio.run(server.db.payment_transactions.update_one({"session_id": "held"}, {"$set": {"created_at": (now - timedelta(hours=1)).isoformat()}}))
    join(client)
    assert charged(stripe_fake) == 799                                        # they never paid, so the spot opened up again
    asyncio.run(book_pass.entitlements.register_subscription(server.db, user_id="m99", subscription_id="s99", plan="member"))
    join(client)
    assert charged(stripe_fake) == 999


def test_whoever_paid_the_founding_price_keeps_it_even_if_numbered_101(client, stripe_fake, founding):
    join(client)
    sid = stripe_fake["sessions"][-1]["id"]
    for i in range(100):
        asyncio.run(book_pass.entitlements.register_subscription(server.db, user_id=f"m{i}", subscription_id=f"s{i}", plan="member"))
    stripe_fake["invoices"]["in_m"] = invoice("in_m", sub="sub_m")
    hook(client, paid_session_event(sid, subscription="sub_m", invoice="in_m"))
    assert buy_pass(client)["you_pay_cents"] == 3999


def paid_months(stripe_fake, n, last_end, sub="sub_m"):
    """n paid monthly invoices, the last one's month ending at last_end."""
    stripe_fake["paid_months"] = {sub: [Obj(invoice(f"in_{i}", sub=sub, period_end=last_end - timedelta(days=30 * i)), amount_paid=799) for i in range(n)]}
    asyncio.run(book_pass.badges.ensure_badges(server.db))
    asyncio.run(server.db.member_badges.update_one({"subscription_id": sub}, {"$set": {"counted_at": None}}))


def test_after_three_paid_months_the_discount_is_for_life_even_if_they_cancel(client, stripe_fake, founding):
    become_member(client, stripe_fake)
    now = datetime.now(timezone.utc)
    paid_months(stripe_fake, 3, now + timedelta(days=10))                     # third month paid but not finished yet
    f = client.get("/api/me/books").json()["founder"]
    assert (f["months_paid"], f["months_needed"], f["stone"]) == (3, 3, False) and f["stone_at"]
    asyncio.run(server.db.member_badges.update_one({"subscription_id": "sub_m"}, {"$set": {"stone_at": (now - timedelta(minutes=1)).isoformat()}}))
    asyncio.run(book_pass.purchases.on_subscription_deleted(server.db, "sub_m"))                # third month over, they left
    assert client.get("/api/me/books").json()["founder"]["stone"] is True
    assert buy_pass(client)["you_pay_cents"] == 5999                          # 20% off the regular book price
    p = client.get("/api/pricing").json()
    assert (p["book"]["price_cents"], p["membership"]["price_cents"], p["audit"]["price_cents"], p["founding"]["left"]) == (5999, 799, 159, 0)
    asyncio.run(server.db.audits.insert_one({"audit_id": "aud_life", "paid": False, "file_type": "interior"}))
    assert client.post("/api/audit/aud_life/checkout", json={"origin_url": "https://x"}).status_code == 200 and charged(stripe_fake) == 159
    become_member(client, stripe_fake, sub="sub_back")                        # and joining again costs the founding price
    assert charged(stripe_fake) == 799 and "expires_at" not in stripe_fake["sessions"][-1]
    assert buy_pass(client)["you_pay_cents"] == 3999


def test_the_third_month_is_still_counted_when_we_only_find_out_after_they_left(client, stripe_fake, founding):
    become_member(client, stripe_fake)
    paid_months(stripe_fake, 3, datetime.now(timezone.utc) - timedelta(hours=1))
    asyncio.run(book_pass.purchases.on_subscription_deleted(server.db, "sub_m"))
    assert buy_pass(client)["you_pay_cents"] == 5999


def test_two_paid_months_or_free_months_are_not_enough(client, stripe_fake, founding):
    become_member(client, stripe_fake)
    paid_months(stripe_fake, 3, datetime.now(timezone.utc) - timedelta(hours=1))
    stripe_fake["paid_months"]["sub_m"][0]["amount_paid"] = 0
    asyncio.run(book_pass.purchases.on_subscription_deleted(server.db, "sub_m"))
    assert client.get("/api/me/books").json()["founder"]["months_paid"] == 2
    assert buy_pass(client)["you_pay_cents"] == 7499


def test_founders_wall(client, stripe_fake, founding):
    assert client.post("/api/studio/wall/name", json={"name": "Not A Member"}).status_code == 403
    become_member(client, stripe_fake)
    assert client.get("/api/studio/wall/me").json() == {"number": 1, "name": None, "is_owner": False}
    bare = TestClient(server.app)                                             # no account: the wall is public
    w = bare.get("/api/studio/wall").json()
    assert w["founders"] == [{"number": 1, "name": None, "joined": None}] and w["left"] == 99      # never shows a name nobody chose to put there
    for bad in ("www.buy-now.com", "a@b.com", "<b>x</b>", "x" * 33, "!!"):
        assert client.post("/api/studio/wall/name", json={"name": bad}).status_code == 400, bad
    assert client.post("/api/studio/wall/name", json={"name": "  Zo\u00eb   O'Neil-Smith Jr. "}).json()["name"] == "Zo\u00eb O'Neil-Smith Jr."
    w = bare.get("/api/studio/wall").json()
    assert w["founders"][0]["name"] == "Zo\u00eb O'Neil-Smith Jr." and w["founders"][0]["joined"] and w["newest"] == 1 and EMAIL not in json.dumps(w)
    assert client.post("/api/studio/wall/1/clear").status_code == 403         # only the owner can clear a stone
    assert bare.post("/api/studio/wall/name", json={"name": "Hacker"}).status_code == 401
    asyncio.run(book_pass.purchases.on_subscription_deleted(server.db, "sub_m"))
    assert bare.get("/api/studio/wall").json()["founders"][0]["name"]         # leaving doesn't erase their place
    client.post("/api/studio/wall/name", json={"name": ""})
    assert bare.get("/api/studio/wall").json()["founders"][0]["name"] is None


def test_the_date_in_the_stone_is_the_day_they_first_joined():
    assert book_pass.badges.joined_day("2027-01-01T03:30:00+00:00") == "2026-12-31"     # still New Year's Eve in the US
    assert book_pass.badges.joined_day("2027-01-01T15:00:00+00:00") == "2027-01-01"
    assert book_pass.badges.joined_day(None) is None
