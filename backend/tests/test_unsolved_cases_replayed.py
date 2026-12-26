"""The owner's unsolved cases, rebuilt and run through the real repair (2026-12-26).

10 of the 11 were one thing: a 1024 x 751 picture used as a full cover ("Resolution (71.5 DPI)" / "(81.2 DPI)").
The enlarging was fixed on 2026-11-23, but a dark picture could still have its good repair thrown away, because the
second checker read more ink than the file had -- and a thrown-away repair never reached the owner's list at all."""
import asyncio
import io
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

os.environ.update(DATA_DIR=tempfile.mkdtemp(prefix="sp_replay_"), USE_MEMORY_DB="1", JWT_SECRET="replay-test-" + "x" * 32)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402
import book_pass  # noqa: E402
import plain_words  # noqa: E402
import file_processor as fp  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from independent_checker.checker import check_image  # noqa: E402
from PIL import Image  # noqa: E402

EMAIL = "replay-author@example.com"


@pytest.fixture(autouse=True)
def book_mode(monkeypatch):
    monkeypatch.setenv("SPARKPREP_PRICING_MODEL", "book_pass")


@pytest.fixture(scope="module")
def client():
    asyncio.run(server.db.users.insert_one({
        "email": EMAIL, "password_hash": server.hash_password("TestPass123!"), "name": "K", "tier": "free",
        "created_at": datetime.now(timezone.utc).isoformat(), "exports_this_month": 0, "books_this_month": 0}))
    with TestClient(server.app) as c:
        c.headers["Authorization"] = "Bearer " + c.post("/api/auth/login", json={"email": EMAIL, "password": "TestPass123!"}).json()["token"]
        yield c


def dark_picture(size=(1024, 751)):
    """Dark art with sharp bright edges, stored the way the case files were: CMYK TIFF, labeled 300 dpi."""
    w, h = size
    rng = np.random.default_rng(7)
    small = rng.integers(0, 70, (h // 16 + 1, w // 16 + 1, 3), dtype=np.uint8)
    im = Image.fromarray(small).resize((w, h), Image.BICUBIC)
    a = np.array(im)
    a[h // 3:h // 3 + 60:12, w // 3:2 * w // 3] = 245
    buf = io.BytesIO()
    Image.fromarray(a).convert("CMYK").save(buf, "TIFF", dpi=(300, 300))
    return buf.getvalue()


def paid_book(client, **details):
    pid = client.post("/api/projects", json={"name": "Case", "trim_size": "6x9", "paper_type": "cream_50lb", "project_type": "cover",
                                             **details}).json()["id"]
    uid = str(asyncio.run(server.db.users.find_one({"email": EMAIL}))["_id"])
    asyncio.run(book_pass.entitlements.grant_credit(server.db, uid, "pass", dedupe_key=f"replay:{time.time_ns()}"))
    assert client.post(f"/api/projects/{pid}/activate-book").status_code == 200
    return pid


def upload(client, pid, slot):
    r = client.post(f"/api/projects/{pid}/slot-upload/{slot}", files={"file": ("cover.tif", dark_picture(), "image/tiff")})
    assert r.status_code == 200, r.text
    return {c["id"]: c for c in r.json()["compliance"]}


def cases(pid):
    async def read():
        return [c async for c in server.db.unsolved_cases.find({"project_id": pid})]
    return asyncio.run(read())


@pytest.mark.parametrize("slot,label,details", [
    ("case_wrap", "Resolution (71.5 DPI)", {"platform": "ingramspark", "binding": "hardcover_jacket", "page_count": 77}),
    ("full_wrap", "Resolution (81.2 DPI)", {"platform": "kdp", "binding": "paperback", "page_count": 72}),
])
def test_the_small_dark_cover_is_repaired_and_the_repair_is_kept(client, slot, label, details):
    pid = paid_book(client, **details)
    before = upload(client, pid, slot)
    assert before["dpi"]["label"] == label and before["dpi"]["status"] == "fail"

    done = client.post(f"/api/projects/{pid}/autofix/verified?stream=false&slot={slot}").json()
    assert done["pipeline"]["status"] in ("confirmed", "partial"), done["pipeline"]
    after = {c["id"]: c for c in asyncio.run(server.db.projects.find_one({"_id": server.ObjectId(pid)}))["slots"][slot]["compliance"]}
    assert after["dpi"]["status"] == "pass"
    assert "total_ink_coverage" not in after
    # honest about what enlarging can do: never "perfect for print" for a picture that started this small
    assert after["dpi"]["message"] == fp.ENLARGED_NOTE
    # nothing about resolution lands on the unsolved list any more; only the picture's wrong shape may (KDP one)
    assert not any("Resolution" in o["title"] for c in cases(pid) for o in c["open"])


def test_the_second_checker_never_reads_more_ink_than_the_file_has(tmp_path):
    a = np.zeros((2400, 3600, 4), dtype=np.uint8)
    a[:, ::14] = a[:, 1::14] = a[:, 2::14] = a[:, 3::14] = (127, 127, 127, 230)       # fine stripes at 239.6%, white between
    path = tmp_path / "stripes.tif"
    Image.fromarray(a, mode="CMYK").save(path, dpi=(300, 300))
    result = {c["id"]: c for c in check_image(str(path), {"w_in": 12, "h_in": 8, "ink_limit_pct": 240})}["ink_limit"]
    assert result["passed"], result


def test_a_repair_that_gets_undone_is_on_the_owners_list_with_the_reason(client, monkeypatch):
    import autofix_agents.pipeline as pipeline
    pid = paid_book(client, platform="ingramspark", binding="hardcover_jacket", page_count=77)
    upload(client, pid, "case_wrap")

    async def not_happy(*, trail, **k):
        return {"verdict": "rejected", "reason": None, "criteria": [{"label": "Total ink", "passed": False, "evidence": "peak 243%"}],
                "resolved": [], "remaining": []}
    monkeypatch.setattr(pipeline, "verify", not_happy)
    done = client.post(f"/api/projects/{pid}/autofix/verified?stream=false&slot=case_wrap").json()
    assert done["pipeline"]["status"] == "rolled_back"
    assert "undone_because" not in done["pipeline"]                    # that reason is for us, not the customer
    case, = cases(pid)
    assert any(o["id"] == "dpi" for o in case["open"])
    assert case["undone_because"] == "Total ink: peak 243%"
    said = plain_words.explain_case(case)
    assert said["whose"] == "sparkprep" and "put back the way it was" in said["when"]


def test_a_picture_that_was_big_enough_is_not_called_small():
    big = {"is_pdf": False, "width_px": 3000, "height_px": 3000, "color_mode": "CMYK", "upscale": {"from_px": [2500, 2500]}}
    dpi = fp.run_compliance_checks(big, 9.75, 9.75, 0.125, "kdp")[0]
    assert dpi["id"] == "dpi" and "perfect for print" in dpi["message"]
