"""Owner-only SEO connection routes for the Second Brain.

Mounted under /api/second-brain/seo by the Second Brain router.
Tests Google Search Console and Bing Webmaster values without saving them,
saves them in DATA_DIR/seo_credentials.json, and can remove the saved values
so server environment defaults apply again.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

import seo
import seo_sources
from . import store


def build_seo_router(db, get_current_user, is_admin_user) -> APIRouter:
    router = APIRouter(prefix="/seo", tags=["second-brain-seo"])

    async def owner(request: Request) -> dict:
        try:
            user = await get_current_user(request)
        except HTTPException:
            raise HTTPException(401, "Admin login required")
        if not is_admin_user(user):
            raise HTTPException(403, "Admin only")
        return {"kind": "admin", "id": "admin", "team": None, "level": "owner",
                "name": "Upper management", "email": user.get("email")}

    @router.get("")
    async def seo_snapshot(c: dict = Depends(owner)):
        return await seo.snapshot(limit=20)

    @router.get("/settings")
    async def seo_settings(c: dict = Depends(owner)):
        return {"ok": True, **seo_sources.public_settings()}

    @router.post("/test")
    async def seo_test(payload: dict, c: dict = Depends(owner)):
        payload = payload or {}
        return await seo_sources.test_connections(
            gsc_json=str(payload.get("gsc_json") or ""),
            gsc_site_url=str(payload.get("gsc_site_url") or ""),
            bing_api_key=str(payload.get("bing_api_key") or ""),
            bing_site_url=str(payload.get("bing_site_url") or ""),
        )

    @router.post("/settings")
    async def save_seo_settings(payload: dict, c: dict = Depends(owner)):
        payload = payload or {}
        updates = {
            "GSC_SERVICE_ACCOUNT_JSON": str(payload.get("gsc_json") or "").strip(),
            "GSC_SITE_URL": str(payload.get("gsc_site_url") or "").strip(),
            "BING_WEBMASTER_API_KEY": str(payload.get("bing_api_key") or "").strip(),
            "BING_SITE_URL": str(payload.get("bing_site_url") or "").strip(),
        }
        if not updates["GSC_SERVICE_ACCOUNT_JSON"] and not updates["BING_WEBMASTER_API_KEY"]:
            current = seo_sources.public_settings()
            if not current["gsc"]["configured"] and not current["bing"]["configured"]:
                raise HTTPException(400, "Upload a Google JSON file or paste a Bing key first.")
        if not any(updates.values()):
            raise HTTPException(400, "Nothing to save. Add a Google JSON file, a Bing key, or a site URL.")
        try:
            saved = seo_sources.save_settings(updates)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        seo.clear_cache()
        await store.audit(db, c, "save_seo_settings", "owner", True,
                          "SEO settings saved from the owner page (no secret values stored in the audit log).")
        return {"ok": True, "settings": seo_sources.public_settings(),
                "saved": {"gsc": bool(saved.get("GSC_SERVICE_ACCOUNT_JSON")),
                          "bing": bool(saved.get("BING_WEBMASTER_API_KEY"))}}

    @router.delete("/settings")
    async def clear_seo_settings(c: dict = Depends(owner)):
        try:
            removed = seo_sources.clear_settings()
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        seo.clear_cache()
        await store.audit(db, c, "clear_seo_settings", "owner", True,
                          "Saved SEO settings removed from the owner page. Server defaults apply.")
        return {"ok": True, "removed": removed, "settings": seo_sources.public_settings()}

    return router
