"""Archive legacy LSF social drafts without deleting them.

The 4 real published Facebook posts stay unchanged and active. Every other legacy
Promotions draft gets a clear not-published label, moves out of active counts, and
cannot be published. Auto-post is paused while Promotions is empty.
"""
from __future__ import annotations

from . import store

META_ID = "social_legacy_archive_v1"
ARCHIVE_LABEL = "ARCHIVED: legacy draft - not published"
ARCHIVE_REASON = (
    "Legacy Promotions draft from the removed rule-based system. It never published. "
    "Kept for reference only. It cannot be published."
)
_original_overview = None


def _is_archived(post: dict) -> bool:
    return bool(post.get("archived")) or str(post.get("status") or "") == "archived"


async def archive_once(db) -> int:
    """Archive non-published legacy drafts once and pause social auto-post."""
    marker = await store.get_doc(db, "sb_meta", META_ID)
    if marker:
        return 0
    archived = 0
    now = store.now_iso()
    for post in await store.all_docs(db, "sb_social_posts"):
        if _is_archived(post):
            continue
        status = str(post.get("status") or "")
        real_published = (
            status == "published"
            or bool(str(post.get("permalink") or "").strip())
            or bool(str(post.get("external_id") or "").strip())
        )
        if real_published:
            continue
        await db.sb_social_posts.update_one({"id": post.get("id")}, {"$set": {
            "archived": True,
            "archived_at": now,
            "archive_label": ARCHIVE_LABEL,
            "archive_reason": ARCHIVE_REASON,
            "original_status": status or "unknown",
            "status": "archived",
            "archived_by": "lsf_cleanup",
            "updated_at": now,
        }})
        archived += 1
    settings = await db.settings.find_one({"_id": "lsf_social"})
    if settings:
        await db.settings.update_one({"_id": "lsf_social"}, {"$set": {
            "enabled": False, "auto_post": False, "updated_at": now,
        }})
    else:
        await db.settings.insert_one({
            "_id": "lsf_social", "enabled": False, "auto_post": False, "updated_at": now,
        })
    await store.insert(db, "sb_meta", {
        "id": META_ID,
        "archived_count": archived,
        "note": "Legacy non-published social drafts archived with clear labels; real published posts kept; auto-post paused.",
    })
    if archived:
        await store.audit(db, {"id": "system", "team": "second_brain"},
                          "archive_legacy_social_posts", "sb_social_posts", True,
                          f"Archived {archived} legacy non-published social drafts; kept published posts; paused auto-post.")
    return archived


async def archived_overview(db, limit: int = 80) -> dict:
    """Return active posts and archived legacy drafts as separate clearly labeled lists."""
    if _original_overview is None:
        from . import social
        data = await social.overview(db, limit=max(80, limit))
    else:
        data = await _original_overview(db, limit=max(80, limit))
    all_posts = data.get("posts") or []
    archived = [p for p in all_posts if _is_archived(p)]
    active = [p for p in all_posts if not _is_archived(p)]
    safe_archived = []
    for p in archived:
        item = dict(p)
        item["archived"] = True
        item["archive_label"] = str(item.get("archive_label") or ARCHIVE_LABEL)
        item["archive_reason"] = str(item.get("archive_reason") or ARCHIVE_REASON)
        safe_archived.append(item)
    counts = dict(data.get("counts") or {})
    counts["active"] = len(active)
    counts["archived"] = len(archived)
    counts["total"] = len(active) + len(archived)
    data["posts"] = active
    data["archived_posts"] = safe_archived
    data["archived_total"] = len(archived)
    data["counts"] = counts
    return data


def install() -> None:
    """Patch the existing social module at runtime without rewriting it."""
    global _original_overview
    from . import social

    if getattr(social, "_legacy_social_archive_installed", False):
        return
    _original_overview = social.overview
    social.overview = archived_overview

    orig_approve = social.approve_post

    async def approve_post(db, post_id: str, actor: dict | None = None) -> dict:
        post = await store.get_doc(db, "sb_social_posts", post_id)
        if post and _is_archived(post):
            raise ValueError("This post is an archived legacy draft. It was never published and cannot be published.")
        return await orig_approve(db, post_id, actor=actor)

    social.approve_post = approve_post

    orig_publish_item = social.publish_content_item

    async def publish_content_item(db, content_id: str, channel: str | None = None,
                                   media_url: str = "", actor: dict | None = None) -> dict:
        rows = [p for p in await store.all_docs(db, "sb_social_posts")
                if p.get("content_id") == content_id and _is_archived(p)]
        if rows:
            raise ValueError("This content matches an archived legacy draft. It cannot be published.")
        return await orig_publish_item(db, content_id, channel=channel, media_url=media_url, actor=actor)

    social.publish_content_item = publish_content_item

    orig_deliver = social._deliver_post

    async def deliver_post(db, post: dict, settings: dict, actor_label: str = "auto") -> dict:
        if _is_archived(post):
            return {**post, "status": "archived",
                    "detail": "This is an archived legacy draft. It was never published and cannot be published.",
                    "error": ""}
        return await orig_deliver(db, post, settings, actor_label=actor_label)

    social._deliver_post = deliver_post
    social._legacy_social_archive_installed = True


def _replace_once(html: str, old: str, new: str) -> str:
    if html.count(old) != 1:
        raise RuntimeError("social archive dashboard patch anchor missing or not unique")
    return html.replace(old, new, 1)


def apply_dashboard() -> None:
    """Add the clearly labeled archive panel and counts to the dashboard HTML."""
    from . import dashboard

    if getattr(dashboard, "_social_archive_ui_patched", False):
        return
    html = dashboard.DASHBOARD_HTML
    html = _replace_once(
        html,
        r'''    <h2>LSF Social <span class="tag">Legenddary Spark Force has its own social media presence. Brand-safe or meeting-approved posts publish without per-post sign-off.</span></h2>''',
        r'''    <h2>LSF Social <span class="tag">Promotions is empty. Auto-post is paused. Legacy drafts are archived for reference.</span></h2>''',
    )
    html = _replace_once(
        html,
        r'''    <h3 style="font-size:14px;margin:14px 0 6px">Social post log</h3>
    <div id="socialPosts"></div>''',
        r'''    <h3 style="font-size:14px;margin:14px 0 6px">Social post log <span class="tag">Active records only</span></h3>
    <div id="socialPosts"></div>
    <h3 style="font-size:14px;margin:14px 0 6px">Archived legacy drafts <span class="tag">Clearly labeled: not published, kept for reference only, cannot be published</span></h3>
    <div id="socialArchived"></div>''',
    )
    html = _replace_once(
        html,
        r'''    esc(c.ready || 0) + ' ready, ' + esc(c.not_connected || 0) + ' not connected, ' + esc(c.failed || 0) + ' failed</span>' +''',
        r'''    esc(c.ready || 0) + ' ready, ' + esc(c.not_connected || 0) + ' not connected, ' + esc(c.failed || 0) + ' failed &middot; ' +
    esc(c.archived || 0) + ' archived legacy drafts (not published)</span>' +''',
    )
    html = _replace_once(
        html,
        r'''    '<div class="muted small">' + esc(p.approved_by || 'not approved') + (p.published_at ? ' &middot; published ' + esc(p.published_at) : '') + '</div>' +
    '</details>').join('') : '<div class="muted small">No LSF social posts yet. Promotions writes posts each cycle; ready posts appear here.</div>';
}''',
        r'''    '<div class="muted small">' + esc(p.approved_by || 'not approved') + (p.published_at ? ' &middot; published ' + esc(p.published_at) : '') + '</div>' +
    '</details>').join('') : '<div class="muted small">No active LSF social posts. Promotions is empty; no agent writes posts.</div>';
  const archived = d.archived_posts || [];
  const archEl = document.getElementById('socialArchived');
  if (archEl) {
    archEl.innerHTML = archived.length ? archived.map(p =>
      '<details class="socialbox"><summary>' +
      pill('ARCHIVED - NOT PUBLISHED', 'pending') + ' ' + pill(p.channel || '') + ' <b>' + esc(p.archive_label || 'ARCHIVED: legacy draft - not published') + '</b> ' +
      '<span class="muted small">' + esc(p.title || '') + ' &middot; ' + esc((p.created_at || '').replace('T', ' ').slice(0, 16)) + '</span></summary>' +
      '<div class="small"><b>' + esc(p.archive_label || 'ARCHIVED: legacy draft - not published') + '</b></div>' +
      '<div class="small muted">' + esc(p.archive_reason || 'Legacy draft from the removed rule-based system. Never published. Kept for reference only. It cannot be published.') + '</div>' +
      '<div class="small muted">Original status: ' + esc(p.original_status || p.status || '') + ' &middot; Archived: ' + esc((p.archived_at || '').replace('T', ' ').slice(0, 16)) + '</div>' +
      '<div style="white-space:pre-wrap;margin:8px 0">' + esc((p.body || '').slice(0, 1200)) + '</div>' +
      '</details>').join('') : '<div class="muted small">No archived legacy drafts.</div>';
  }
}''',
    )
    dashboard.DASHBOARD_HTML = html
    dashboard._social_archive_ui_patched = True
