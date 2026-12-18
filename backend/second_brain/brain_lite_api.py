"""Admin routes for Brain-lite, mounted under /api/second-brain.

Only the owner (normal admin login) can run the model check or write a report.
Brain-lite is read-only: it does not change leads, statuses, sales, payments or
positions.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from . import store
from .brain_lite import run_brain_lite, test_saved_groq


def build_brain_lite_router(db, get_current_user, is_admin_user) -> APIRouter:
    router = APIRouter(tags=["brain-lite"])

    async def owner(request: Request) -> dict:
        if request.headers.get("x-agent-key"):
            raise HTTPException(403, "Only the owner can run Brain-lite tools.")
        try:
            user = await get_current_user(request)
        except HTTPException:
            raise HTTPException(401, "Admin login required")
        if not is_admin_user(user):
            raise HTTPException(403, "Admin only")
        return {"kind": "admin", "id": "admin", "team": None, "level": "owner",
                "name": "Upper management", "email": user.get("email")}

    @router.post("/model/test")
    async def model_test(c: dict = Depends(owner)):
        result = await test_saved_groq(db, c)
        await store.audit(db, c, "test_model", result.get("model") or "groq", bool(result.get("ok")),
                          (result.get("error") or "model call ok")[:200])
        return result

    @router.post("/brain-lite/run")
    async def brain_lite_run(c: dict = Depends(owner)):
        result = await run_brain_lite(db, c)
        delivery = result.get("delivery") or {}
        await store.audit(db, c, "run_brain_lite", (result.get("report") or {}).get("id") or "brain_lite",
                          bool(result.get("ok")),
                          (result.get("error") or delivery.get("status") or "ok")[:200])
        return result

    @router.get("/brain-lite/deliveries")
    async def brain_lite_deliveries(c: dict = Depends(owner)):
        rows = sorted(await store.all_docs(db, "sb_deliveries"),
                      key=lambda r: r.get("created_at") or "", reverse=True)
        return {"ok": True, "deliveries": rows[:20]}

    return router
