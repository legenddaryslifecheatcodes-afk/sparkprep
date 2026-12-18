"""Owner routes for the LSF social media presence, mounted under /api/second-brain/social.

The Second Brain overseer is read-only here too: it may GET the social status, but any
non-GET request with the brain agent key is refused and logged in the audit trail.
The owner can connect Facebook and Instagram directly inside SparkPrep, save the Meta
app settings, connect/disconnect the Meta account, and publish Promotions items with
one click. The owner can also save an Upload-Post API key (no Meta developer app
needed) and disconnect it. OAuth callback routes use one-time state values instead
of an admin token.
"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from . import meta, social, store, uploadpost


def build_social_router(db, get_current_user, is_admin_user) -> APIRouter:
    router = APIRouter(tags=["lsf-social"])

    async def actor(request: Request) -> dict:
        key = request.headers.get("x-agent-key") or ""
        if key:
            for a in await store.all_docs(db, "sb_agents"):
                if secrets.compare_digest(str(a.get("api_key") or ""), key):
                    c = {"kind": "agent", "id": a["id"], "team": a["team"], "level": a["level"], "name": a.get("name")}
                    if a.get("id") == "brain" and request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
                        await store.audit(db, c, "brain_write_blocked", request.url.path, False,
                                          "Second Brain is a read-only observer")
                        raise HTTPException(403, "Second Brain is a read-only observer. It cannot change numbers or records.")
                    return c
            raise HTTPException(401, "Invalid agent key")
        try:
            user = await get_current_user(request)
        except HTTPException:
            raise HTTPException(401, "Admin login or X-Agent-Key header required")
        if not is_admin_user(user):
            raise HTTPException(403, "Admin only")
        return {"kind": "admin", "id": "admin", "team": None, "level": "owner",
                "name": "Upper management", "email": user.get("email")}

    def _require_admin(c: dict) -> None:
        if c.get("kind") != "admin":
            raise HTTPException(403, "Upper management only")

    def _can_read(c: dict) -> bool:
        return c.get("kind") == "admin" or c.get("id") == "brain" or c.get("team") in ("acquisitions", "promotions", "sales")

    async def _overview(request: Request) -> dict:
        data = await social.overview(db)
        data["meta"] = await meta.public_status(db, request)
        data["upload_post"] = await uploadpost.public_status(db)
        return data

    @router.get("/social")
    async def social_overview(request: Request, c: dict = Depends(actor)):
        if not _can_read(c):
            await store.audit(db, c, "read_social", "social", False, "department isolation")
            raise HTTPException(403, "LSF Social is for Promotions, Acquisitions, the Second Brain and upper management.")
        return {"ok": True, **(await _overview(request))}

    @router.post("/social/settings")
    async def social_settings(request: Request, payload: dict = Body(default={}), c: dict = Depends(actor)):
        _require_admin(c)
        try:
            await social.save_settings(db, payload or {}, actor=c)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"ok": True, **(await _overview(request))}

    @router.post("/social/meta/config")
    async def save_meta_config(request: Request, payload: dict = Body(default={}), c: dict = Depends(actor)):
        _require_admin(c)
        try:
            await meta.save_config(db, payload or {}, actor=c)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"ok": True, **(await _overview(request))}

    @router.post("/social/meta/connect")
    async def connect_meta(request: Request, c: dict = Depends(actor)):
        _require_admin(c)
        try:
            url = await meta.start_oauth(db, c, request)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        await store.audit(db, c, "start_meta_connect", "meta", True, "Meta OAuth start")
        return {"ok": True, "authorize_url": url, "redirect_uri": meta.redirect_uri_for_request(request)}

    @router.post("/social/meta/disconnect")
    async def disconnect_meta(request: Request, c: dict = Depends(actor)):
        _require_admin(c)
        removed = await meta.disconnect(db, c)
        return {"ok": True, "disconnected": removed, **(await _overview(request))}

    @router.get("/social/meta/callback", response_class=HTMLResponse)
    async def meta_callback(request: Request, code: str = "", state: str = "", error: str = "",
                            error_description: str = ""):
        page = await meta.handle_callback(
            db, code=code, state=state, error=error, error_description=error_description, request=request,
        )
        return HTMLResponse(page)

    @router.post("/social/meta/choose", response_class=HTMLResponse)
    async def choose_meta_page(request: Request):
        form = await request.form()
        page = await meta.choose_page(db, str(form.get("pick_id") or ""), str(form.get("page_id") or ""))
        return HTMLResponse(page)

    @router.post("/social/uploadpost/config")
    async def save_uploadpost_config(request: Request, payload: dict = Body(default={}), c: dict = Depends(actor)):
        _require_admin(c)
        try:
            await uploadpost.verify_and_save(db, payload or {}, actor=c)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"ok": True, **(await _overview(request))}

    @router.post("/social/uploadpost/disconnect")
    async def disconnect_uploadpost(request: Request, c: dict = Depends(actor)):
        _require_admin(c)
        removed = await uploadpost.disconnect(db, c)
        return {"ok": True, "disconnected": removed, **(await _overview(request))}

    @router.post("/social/approvals")
    async def add_social_approval(request: Request, payload: dict = Body(default={}), c: dict = Depends(actor)):
        _require_admin(c)
        try:
            doc = await social.create_approval(db, payload or {}, actor=c)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"ok": True, "approval": doc, **(await _overview(request))}

    @router.post("/social/approvals/{approval_id}/revoke")
    async def revoke_social_approval(approval_id: str, request: Request, c: dict = Depends(actor)):
        _require_admin(c)
        doc = await social.revoke_approval(db, approval_id, actor=c)
        if not doc:
            raise HTTPException(404, "Meeting approval not found.")
        return {"ok": True, "approval": doc, **(await _overview(request))}

    @router.post("/social/publish")
    async def publish_lsf_social(request: Request, payload: dict = Body(default={}), c: dict = Depends(actor)):
        _require_admin(c)
        payload = payload or {}
        res = await social.publish_ready(db, cycle_id=payload.get("cycle_id") or None, actor=c)
        return {"ok": True, **res, **(await _overview(request))}

    @router.post("/social/promotions/{content_id}/publish")
    async def publish_lsf_promotions_item(content_id: str, request: Request, payload: dict = Body(default={}),
                                          c: dict = Depends(actor)):
        _require_admin(c)
        payload = payload or {}
        try:
            post = await social.publish_content_item(
                db, content_id, channel=payload.get("channel"),
                media_url=str(payload.get("media_url") or ""), actor=c,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"ok": True, "post": post, **(await _overview(request))}

    @router.post("/social/posts/{post_id}/approve")
    async def approve_lsf_social(post_id: str, request: Request, c: dict = Depends(actor)):
        _require_admin(c)
        try:
            post = await social.approve_post(db, post_id, actor=c)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"ok": True, "post": post, **(await _overview(request))}

    return router
