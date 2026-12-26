"""Legenddary SparkPrep Author Studio: members-only gate, book folders, version history, goals, checklist,
readiness, launch planner, ledger, the members-only Library, and the cancelled-membership re-check."""
import asyncio
import io
import json
import os
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="sp_studio_"), USE_MEMORY_DB="1", JWT_SECRET="st-test-" + "x" * 32,
                  ADMIN_EMAIL="root-admin@example.com")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
from author_studio import library as L  # noqa: E402
from author_studio import routes as R  # noqa: E402
from book_pass import entitlements as ent  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

EMAIL = "studio-author@example.com"


class Obj(dict):
    __getattr__ = dict.get


@pytest.fixture(scope="module")
def client():
    asyncio.run(server.db.users.insert_one({
        "email": EMAIL, "password_hash": server.hash_password("TestPass123!"), "name": "A", "tier": "free",
        "created_at": datetime.now(timezone.utc).isoformat(), "exports_this_month": 0, "books_this_month": 0}))
    with TestClient(server.app) as c:
        r = c.post("/api/auth/login", json={"email": EMAIL, "password": "TestPass123!"})
        c.headers["Authorization"] = "Bearer " + r.json()["token"]
        yield c


def uid():
    return str(asyncio.run(server.db.users.find_one({"email": EMAIL}))["_id"])


@pytest.fixture
def member(monkeypatch):
    server.db.book_subscriptions._docs.clear()
    asyncio.run(ent.register_subscription(server.db, user_id=uid(), subscription_id="sub_member1", plan="member"))
    monkeypatch.setattr(server.stripe, "api_key", "sk_test_not_configured")   # no Stripe calls
    yield
    server.db.book_subscriptions._docs.clear()


def test_non_members_are_kept_out_but_see_their_status(client):
    server.db.book_subscriptions._docs.clear()
    s = client.get("/api/studio/status").json()
    assert s["member"] is False
    r = client.post("/api/studio/books", json={"title": "Nope"})
    assert r.status_code == 403 and r.json()["detail"]["code"] == "members_only"
    assert client.get("/api/studio/library").status_code == 403


def test_book_folder_goals_checklist_and_readiness(client, member):
    b = client.post("/api/studio/books", json={"title": "The Road to Success", "target_words": 1000}).json()
    assert b["writing_progress"] == 0 and b["publishing_progress"] == 0
    b = client.post(f"/api/studio/books/{b['id']}/words", json={"total": 700}).json()
    assert b["writing_progress"] == 70 and b["words"]["today"] == 700
    b = client.post(f"/api/studio/books/{b['id']}/words", json={"added": 300}).json()
    assert b["writing_progress"] == 100 and b["words"]["today"] == 1000 and b["words"]["streak_days"] == 1
    steps = {s["key"]: s["state"] for s in b["readiness"]}
    assert steps["manuscript"] == "done" and steps["editing"] == "not_started"
    b = client.put(f"/api/studio/books/{b['id']}/checklist", json={"key": "self_edit", "done": True}).json()
    assert {s["key"]: s["state"] for s in b["readiness"]}["editing"] == "in_progress"
    assert b["next_step"]["key"] == "editing"
    assert 0 < b["publishing_progress"] < 100
    assert client.put(f"/api/studio/books/{b['id']}/checklist", json={"key": "nope", "done": True}).status_code == 400


def test_linked_sparkprep_book_fills_in_the_final_check(client, member):
    pid = asyncio.run(server.db.projects.insert_one({"user_id": uid(), "name": "Linked", "slots": {"interior": {"x": 1}},
                                                     "last_final_review": {"status": "green"}})).inserted_id
    b = client.post("/api/studio/books", json={"title": "Linked book", "project_id": str(pid)}).json()
    steps = {s["key"]: s for s in b["readiness"]}
    assert steps["inspection"]["state"] == "done" and steps["interior"]["state"] == "in_progress"
    assert client.post("/api/studio/books", json={"title": "x", "project_id": "0" * 24}).status_code == 404


def test_files_keep_every_version_and_restore_never_deletes(client, member):
    b = client.post("/api/studio/books", json={"title": "Versions"}).json()
    up = lambda data, **form: client.post(f"/api/studio/books/{b['id']}/files", data={"folder": "manuscript", **form},
                                          files={"file": ("draft.docx", io.BytesIO(data))})
    v1 = up(b"draft one").json()
    v2 = up(b"draft two!").json()
    assert v1["version"] == 1 and v2["version"] == 2 and v1["group_id"] == v2["group_id"]
    assert client.get(f"/api/studio/files/{v1['id']}/download").content == b"draft one"
    v3 = client.post(f"/api/studio/files/{v1['id']}/restore").json()
    assert v3["version"] == 3 and v3["restored_from"] == 1
    assert client.get(f"/api/studio/files/{v3['id']}/download").content == b"draft one"
    # deleting the original version keeps the restored copy readable
    client.delete(f"/api/studio/files/{v1['id']}")
    assert client.get(f"/api/studio/files/{v3['id']}/download").content == b"draft one"
    files = client.get(f"/api/studio/books/{b['id']}").json()["files"]
    assert len(files) == 1 and [v["version"] for v in files[0]["versions"]] == [3, 2]
    assert up(b"x", folder="nope").status_code == 400
    bad = client.post(f"/api/studio/books/{b['id']}/files", data={"folder": "research"},
                      files={"file": ("run.exe", io.BytesIO(b"x"))})
    assert bad.status_code == 400
    used = client.get("/api/studio/status").json()["storage"]["used_bytes"]
    assert used >= len(b"draft one") + len(b"draft two!")


def test_former_members_can_still_download_but_not_change(client, member):
    b = client.post("/api/studio/books", json={"title": "Kept"}).json()
    f = client.post(f"/api/studio/books/{b['id']}/files", data={"folder": "final"},
                    files={"file": ("final.pdf", io.BytesIO(b"%PDF final"))}).json()
    client.post(f"/api/studio/books/{b['id']}/notes", json={"title": "Idea", "body": "A twist"})
    server.db.book_subscriptions._docs.clear()
    assert client.get(f"/api/studio/files/{f['id']}/download").content == b"%PDF final"
    # their folders and nothing else: no goals, checklist, launch plan or money pages
    only = client.get(f"/api/studio/books/{b['id']}").json()
    assert only["files_only"] is True and only["member"] is False and only["files"][0]["name"] == "final.pdf"
    for perk in ("checklist", "readiness", "launch_tasks", "ledger", "totals", "word_goal", "words_total", "notes"):
        assert perk not in only, perk
    listed = client.get("/api/studio/books").json()
    assert listed["member"] is False and listed["books"][0]["files_only"] is True and "readiness" not in listed["books"][0]
    # their own notes come along as one text file
    notes = client.get(f"/api/studio/books/{b['id']}/notes.txt")
    assert notes.status_code == 200 and "Idea" in notes.text and "A twist" in notes.text
    assert client.patch(f"/api/studio/books/{b['id']}", json={"title": "Changed"}).status_code == 403


def test_launch_plan_notes_and_ledger(client, member):
    b = client.post("/api/studio/books", json={"title": "Launch"}).json()
    b = client.post(f"/api/studio/books/{b['id']}/launch/plan", json={"launch_date": "2027-03-01"}).json()
    assert b["launch_date"] == "2027-03-01" and len(b["launch_tasks"]) > 10
    assert any(t["due"] == "2027-03-01" for t in b["launch_tasks"])
    again = client.post(f"/api/studio/books/{b['id']}/launch/plan", json={"launch_date": "2027-03-01"}).json()
    assert len(again["launch_tasks"]) == len(b["launch_tasks"])          # no duplicates
    t = b["launch_tasks"][0]
    b = client.patch(f"/api/studio/books/{b['id']}/launch/tasks/{t['id']}", json={"done": True}).json()
    assert next(x for x in b["launch_tasks"] if x["id"] == t["id"])["done"] is True
    n = client.post(f"/api/studio/books/{b['id']}/notes", json={"title": "Idea", "body": "A twist"}).json()
    client.patch(f"/api/studio/books/{b['id']}/notes/{n['id']}", json={"body": "A bigger twist"})
    assert client.get(f"/api/studio/books/{b['id']}").json()["notes"][0]["body"] == "A bigger twist"
    client.post(f"/api/studio/books/{b['id']}/ledger", json={"kind": "expense", "label": "Editor", "amount_cents": 30000})
    b = client.post(f"/api/studio/books/{b['id']}/ledger", json={"kind": "sale", "label": "Nov", "amount_cents": 4500, "copies": 9}).json()
    assert b["totals"] == {"expense": 30000, "marketing": 0, "sale": 4500} and b["copies_sold"] == 9


def test_other_peoples_books_are_off_limits(client, member):
    other = asyncio.run(server.db.studio_books.insert_one({"user_id": "someone-else", "title": "Theirs"})).inserted_id
    assert client.get(f"/api/studio/books/{other}").status_code == 404
    assert client.delete(f"/api/studio/books/{other}").status_code == 404


def test_library_hides_future_articles_and_is_members_only(client, member, tmp_path):
    for slug, day in (("old", "2026-01-01"), ("future", "2099-01-01")):
        (tmp_path / f"{slug}.json").write_text(json.dumps({"slug": slug, "title": slug, "publish_on": day,
                                                           "category": "marketing", "body": [{"p": "x"}]}))
    (tmp_path / "broken.json").write_text("{not json")
    slugs = [a["slug"] for a in L.published(date(2026, 11, 25), tmp_path)]
    assert slugs == ["old"]
    lib = client.get("/api/studio/library").json()
    assert lib["articles"], "the seeded library has published articles"
    first = lib["articles"][0]["slug"]
    art = client.get(f"/api/studio/library/{first}").json()
    assert art["body"]
    assert client.get("/api/studio/library/does-not-exist").status_code == 404


def test_every_seeded_article_is_well_formed():
    arts = L.load_all()
    files = list(L.LIBRARY_DIR.glob("*.json"))
    assert len(arts) == len(files) >= 6
    assert len({a["slug"] for a in arts}) == len(arts)
    for a in arts:
        assert a["category"] in L.CATEGORIES and a.get("summary") and len(a["body"]) >= 4
        text = json.dumps(a)
        assert "Spark Prep" not in text


def test_cancelled_membership_is_noticed_without_a_webhook(client, monkeypatch):
    server.db.book_subscriptions._docs.clear()
    asyncio.run(ent.register_subscription(server.db, user_id=uid(), subscription_id="sub_gone", plan="member"))
    monkeypatch.setattr(server.stripe, "api_key", "sk_test_dummy")
    monkeypatch.setattr(server.stripe.Subscription, "retrieve", lambda sid: Obj(id=sid, status="canceled"))
    assert client.get("/api/studio/status").json()["member"] is False
    assert asyncio.run(server.db.book_subscriptions.find_one({"subscription_id": "sub_gone"}))["status"] == "canceled"


def test_stripe_outage_never_locks_out_a_paying_member(client, monkeypatch):
    server.db.book_subscriptions._docs.clear()
    asyncio.run(ent.register_subscription(server.db, user_id=uid(), subscription_id="sub_ok", plan="member"))
    monkeypatch.setattr(server.stripe, "api_key", "sk_test_dummy")

    def boom(sid):
        raise RuntimeError("stripe down")
    monkeypatch.setattr(server.stripe.Subscription, "retrieve", boom)
    assert client.get("/api/studio/status").json()["member"] is True


def test_progress_maths():
    assert R.writing_progress({"chapters_total": 10, "chapters_done": 3}) == 30
    assert R.writing_progress({"manuscript_done": True}) == 0 + 100
    today = date(2026, 11, 25)
    stats = R.word_stats({"word_log": [{"day": "2026-11-24", "words": 500}, {"day": "2026-11-23", "words": 200}]}, today)
    assert stats["streak_days"] == 2 and stats["today"] == 0 and stats["this_week"] == 700


# ---------------------------------------------------------------- cancelling and the 30 library days after it
@pytest.fixture
def ending(client, monkeypatch):
    """A member with one book, one file and Stripe answering `state`."""
    server.db.book_subscriptions._docs.clear()
    server.db.studio_books._docs.clear()
    server.db.studio_files._docs.clear()
    asyncio.run(ent.register_subscription(server.db, user_id=uid(), subscription_id="sub_e", plan="member"))
    state = {"status": "active", "cancel_at": None, "down": False}

    def retrieve(sid):
        if state["down"]:
            raise RuntimeError("stripe down")
        return Obj(id=sid, status=state["status"] if sid == "sub_e" else "active", cancel_at=state["cancel_at"])

    def modify(sid, cancel_at_period_end):
        if state["down"]:
            raise RuntimeError("stripe down")
        state["cancel_at"] = 1800000000 if cancel_at_period_end else None
        return retrieve(sid)
    monkeypatch.setenv("SPARKPREP_PRICING_MODEL", "book_pass")
    monkeypatch.setattr(server.stripe, "api_key", "sk_test_dummy")
    monkeypatch.setattr(server.stripe.Subscription, "retrieve", retrieve)
    monkeypatch.setattr(server.stripe.Subscription, "modify", modify)
    b = client.post("/api/studio/books", json={"title": "Keep me"}).json()
    f = client.post(f"/api/studio/books/{b['id']}/files", data={"folder": "research"},
                    files={"file": ("idea.png", io.BytesIO(b"picture"), "image/png")}).json()
    yield state, b["id"], f["id"]
    server.db.book_subscriptions._docs.clear()


def erase(days):
    return asyncio.run(server.author_studio.erase_ended_libraries(
        db=server.db, stripe=server.stripe, data_dir=server.DATA_DIR, is_admin=server.is_admin_user,
        now=datetime.now(timezone.utc) + timedelta(days=days)))


def end_it(state):
    state["status"] = "canceled"
    asyncio.run(server.book_pass.purchases.on_subscription_deleted(server.db, "sub_e"))


def test_member_can_cancel_and_change_their_mind(client, ending):
    r = client.post("/api/membership/cancel")
    assert r.status_code == 200 and r.json()["cancel_at"].startswith("2027-01-15")
    s = client.get("/api/me/books").json()
    assert s["is_member"] is True and s["subscription"]["cancel_at"]        # the paid month is still theirs
    assert client.post("/api/membership/keep").json()["cancel_at"] is None
    assert client.get("/api/me/books").json()["subscription"]["cancel_at"] is None


def test_cancel_never_pretends_when_stripe_is_down(client, ending):
    ending[0]["down"] = True
    assert client.post("/api/membership/cancel").status_code == 502
    assert not client.get("/api/me/books").json()["subscription"]["cancel_at"]


def test_cancel_without_a_membership(client):
    server.db.book_subscriptions._docs.clear()
    assert client.post("/api/membership/cancel").status_code == 404


def test_after_the_membership_ends_only_the_library_stays_open(client, ending):
    state, book, file = ending
    end_it(state)
    s = client.get("/api/studio/status").json()
    left = ent.parse(s["erase_at"]) - datetime.now(timezone.utc)
    assert s["member"] is False and s["grace_days"] == 30 and timedelta(days=29, hours=23) < left <= timedelta(days=30)
    assert client.get(f"/api/studio/files/{file}/download").content == b"picture"
    assert client.get(f"/api/studio/books/{book}").status_code == 200
    assert client.get("/api/studio/library").status_code == 403
    assert client.post("/api/studio/books", json={"title": "x"}).status_code == 403
    assert client.post(f"/api/studio/books/{book}/notes", json={"title": "x", "body": "y"}).status_code == 403


def test_library_is_erased_at_30_days_and_not_before(client, ending):
    state, book, file = ending
    key = asyncio.run(server.db.studio_files.find_one({"book_id": book}))["storage_key"]
    path = Path(server.DATA_DIR) / "studio" / key
    end_it(state)
    assert erase(29.9) == [] and path.exists()
    assert erase(30.1) == [uid()]
    assert not path.exists() and client.get("/api/studio/books").json()["books"] == []


def test_members_are_never_erased(client, ending):
    assert erase(5000) == []
    ending[0]["status"] = "past_due"                      # a failed card is not a cancellation
    asyncio.run(server.book_pass.purchases.on_subscription_updated(server.db, "sub_e", "past_due"))
    assert erase(5000) == []
    assert len(client.get("/api/studio/books").json()["books"]) == 1


def test_any_doubt_keeps_the_files(client, ending):
    state, book, file = ending
    end_it(state)
    state["down"] = True
    assert erase(100) == []                               # Stripe can't be asked: nothing is erased
    state["down"], state["status"] = False, "active"      # our record was wrong: they are still paying
    assert erase(100) == []
    assert client.get("/api/studio/status").json()["member"] is True


def test_rejoining_within_30_days_keeps_everything(client, ending):
    end_it(ending[0])
    asyncio.run(ent.register_subscription(server.db, user_id=uid(), subscription_id="sub_new", plan="member"))
    assert erase(100) == []
    assert client.get("/api/studio/status").json()["erase_at"] is None
    assert client.get("/api/me/books").json()["subscription"]["status"] == "active"


def test_library_articles_are_members_only_and_match_the_step(client, ending):
    assert client.get("/api/library").status_code == 404
    slugs = {a["slug"] for a in L.load_all()}
    assert all(s in slugs for v in server.author_studio.config.STEP_HELP.values() for s in v)
    helps = client.get(f"/api/studio/books/{ending[1]}").json()["step_help"]
    assert [h["slug"] for h in helps] == ["finish-your-first-draft"]


# ---------------------------------------------------------------- member badges
@pytest.fixture
def no_members():
    server.db.book_subscriptions._docs.clear()
    server.db.member_badges._docs.clear()
    yield server.db
    server.db.book_subscriptions._docs.clear()
    server.db.member_badges._docs.clear()


def test_badges_are_numbered_in_order_and_the_first_100_are_founding(client, no_members):
    from book_pass import badges
    db = no_members

    async def go():
        for i in range(1, 103):
            await db.book_subscriptions.insert_one({
                "subscription_id": f"sub_{i}", "user_id": f"u{i}", "plan": "member", "status": "active",
                "created_at": f"2026-12-24T00:{i // 60:02}:{i % 60:02}+00:00"})
        await asyncio.gather(*(badges.badge_for(db, f"u{i}") for i in range(102, 0, -1)))     # all at the same moment
        got = [await badges.badge_for(db, f"u{i}") for i in range(1, 103)]
        assert [b["number"] for b in got] == list(range(1, 103))
        assert [b["founding"] for b in got] == [True] * 100 + [False] * 2
        assert await badges.founding_left(db) == 0
        # leaving doesn't free a number, and coming back keeps the same one
        await db.book_subscriptions.update_one({"user_id": "u5"}, {"$set": {"status": "canceled"}})
        await db.book_subscriptions.insert_one({"subscription_id": "sub_again", "user_id": "u5", "plan": "member",
                                                "status": "active", "created_at": "2027-05-01T00:00:00+00:00"})
        await badges.ensure_badges(db)
        assert (await badges.badge_for(db, "u5"))["number"] == 5
        assert await db.member_badges.count_documents({}) == 102
    asyncio.run(go())


def test_new_member_sees_the_entrance_once(client, no_members):
    assert client.get("/api/studio/founding").json() == {"total": 100, "left": 100}
    asyncio.run(ent.register_subscription(server.db, user_id=uid(), subscription_id="sub_b", plan="member"))
    assert client.get("/api/studio/status").json()["badge"] == {"number": 1, "founding": True, "seen": False, "wall_name": None}
    assert client.get("/api/studio/founding").json()["left"] == 99
    client.post("/api/studio/welcome-seen")
    assert client.get("/api/studio/status").json()["badge"]["seen"] is True
    server.db.book_subscriptions._docs.clear()
    server.db.member_badges._docs.clear()
    assert client.get("/api/studio/status").json()["badge"] is None
