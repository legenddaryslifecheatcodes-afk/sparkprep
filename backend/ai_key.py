"""Owner-only: save the AI key from the site itself (/admin/ai-key), so nobody ever has to open the server.

The key is tried once with the AI before it is saved, lives in a private file in the data folder (not in the
database, so it is never inside a backup download), and is never sent back to the browser.
"""
import os
import re
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

FILE = "ai_key"
TEST_MODEL = "claude-haiku-4-5-20251001"


class KeyIn(BaseModel):
    key: str = Field(min_length=1, max_length=400)


def load(data_dir) -> str:
    """The saved key if there is one, else the one in the server settings. Also puts it where the AI tools look."""
    try:
        saved = (Path(data_dir) / FILE).read_text(encoding="utf-8").strip()
    except OSError:
        saved = ""
    if saved:
        os.environ["ANTHROPIC_API_KEY"] = saved
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def _store(data_dir, key: str):
    path = Path(data_dir) / FILE
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(key)
    tmp.replace(path)


async def _try(key: str) -> str:
    """'' when the key works, 'money' when the account is out of credit. Raises with plain words otherwise."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as http:
            r = await http.post("https://api.anthropic.com/v1/messages",
                                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                                json={"model": TEST_MODEL, "max_tokens": 1,
                                      "messages": [{"role": "user", "content": "Hi"}]})
    except httpx.HTTPError:
        raise HTTPException(502, "I couldn't reach the AI to test the key. Nothing was changed. Try again in a minute.")
    if r.status_code in (200, 429, 529):    # busy still means the key itself was accepted
        return ""
    if r.status_code in (400, 402, 403) and re.search("credit|billing", r.text, re.I):
        return "money"
    if r.status_code in (401, 403):
        raise HTTPException(400, "The AI says this key doesn't work. It may be turned off. Nothing was changed.")
    raise HTTPException(502, "The AI had a problem testing the key. Nothing was changed. Try again in a minute.")


def build_router(*, require_admin, data_dir, on_change) -> APIRouter:
    router = APIRouter()

    @router.get("/admin/ai-key")
    async def status(_: dict = Depends(require_admin)):
        return {"configured": bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())}

    @router.post("/admin/ai-key")
    async def save(payload: KeyIn, _: dict = Depends(require_admin)):
        key = re.sub(r"\s", "", payload.key)
        if not re.fullmatch(r"sk-ant-[A-Za-z0-9_-]{20,}", key):
            raise HTTPException(400, "That isn't the whole key. It starts with sk-ant- and is very long. Nothing was changed.")
        problem = await _try(key)
        _store(data_dir, key)
        os.environ["ANTHROPIC_API_KEY"] = key
        on_change(key)
        return {"configured": True, "needs_money": problem == "money"}

    return router
