"""A small, limited way in for the helper that fixes SparkPrep (owner, 2026-12-26: "you have to be able to get over
there and work on these things").

The owner presses one button on /admin/insights and gets a helper key. With that key a helper can read the list of
problems and the unsolved cases, and mark a case solved with a note saying what fixed it. That is all it can do: no
customer names or emails, no files, no books, no payments, no settings. The key is shown once, only its fingerprint is
kept, a new key replaces the old one, and one press turns it off. Today the helper is Claude Code; the support agents
planned for the command center can use the same door.
"""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

SETTING = "helper_key"
HEADER = "x-helper-key"
PREFIX = "sphelp_"
MAX_TRIES_PER_MINUTE = 40

_tries: dict = {}


def _print(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SolvedIn(BaseModel):
    note: str = Field(min_length=10, max_length=1000)


def build_router(*, db, require_admin, client_ip, read_insights, read_cases, solve_case) -> APIRouter:
    router = APIRouter()

    async def helper(request: Request) -> dict:
        ip, minute = client_ip(request), int(time.time() // 60)
        if len(_tries) > 2000:
            _tries.clear()
        n = _tries.get((ip, minute), 0) + 1
        _tries[(ip, minute)] = n
        if n > MAX_TRIES_PER_MINUTE:
            raise HTTPException(429, "Slow down.")
        doc = await db.settings.find_one({"key": SETTING}) or {}
        given = request.headers.get(HEADER) or ""
        if not doc.get("print") or not hmac.compare_digest(_print(given), doc["print"]):
            raise HTTPException(401, "That helper key doesn't work.")
        await db.settings.update_one({"key": SETTING}, {"$set": {"last_used": _now()}})
        return doc

    async def save(fields: dict):
        if await db.settings.find_one({"key": SETTING}):
            await db.settings.update_one({"key": SETTING}, {"$set": fields})
        else:
            await db.settings.insert_one({"key": SETTING, **fields})

    # ---- the owner's switch ----
    @router.get("/admin/helper-key")
    async def status(_: dict = Depends(require_admin)):
        doc = await db.settings.find_one({"key": SETTING}) or {}
        return {"on": bool(doc.get("print")), "made_at": doc.get("made_at"), "last_used": doc.get("last_used")}

    @router.post("/admin/helper-key")
    async def make(_: dict = Depends(require_admin)):
        key = PREFIX + secrets.token_urlsafe(32)
        await save({"print": _print(key), "made_at": _now(), "last_used": None})
        return {"key": key}

    @router.delete("/admin/helper-key")
    async def turn_off(_: dict = Depends(require_admin)):
        await save({"print": None})
        return {"on": False}

    # ---- what the helper can see and do ----
    @router.get("/helper/problems")
    async def problems(days: int = 7, _: dict = Depends(helper)):
        seen = await read_insights(days)
        cases = await read_cases()
        return {
            "from": seen["from"], "to": seen["to"],
            "totals": {k: seen["totals"][k] for k in ("visitors", "hit_trouble", "trouble_events", "needs_fixing",
                                                      "worth_a_look", "nothing_broken", "trouble_by_owner")},
            # A file's name can carry the author's name or the book's title, so only its kind and size go through.
            "trouble": [{**g, "uploads": [{k: v for k, v in u.items() if k != "filename"} for u in g["uploads"]]}
                        for g in seen["trouble"]],
            "background_failures": seen["background_failures"],
            "cases": [{k: v for k, v in c.items() if k not in ("user_id", "key")} for c in cases],
        }

    @router.post("/helper/cases/{case_id}/solved")
    async def solved(case_id: str, payload: SolvedIn, _: dict = Depends(helper)):
        if not await solve_case(case_id, payload.note.strip()):
            raise HTTPException(404, "Case not found")
        return {"ok": True}

    return router
