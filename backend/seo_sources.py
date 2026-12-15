"""Read-only Search Console and Bing Webmaster data.

No paid tools. Provider functions return a plain dict and never raise for missing
configuration or a provider error. The owner page can save settings to
DATA_DIR/seo_credentials.json; saved values override server env values, and
removing them falls back to the server env defaults.

Google Search Console (read-only scope):
  - GSC_SITE_URL: the exact property, for example
      sc-domain:sparkprep.legenddary.com
      https://sparkprep.legenddary.com/
  - One of:
      GSC_ACCESS_TOKEN (short-lived, for a manual test)
      GSC_SERVICE_ACCOUNT_FILE (path to the service-account JSON)
      GSC_SERVICE_ACCOUNT_JSON (the JSON itself)
      GSC_CLIENT_ID + GSC_CLIENT_SECRET + GSC_REFRESH_TOKEN

Bing Webmaster:
  - BING_WEBMASTER_API_KEY
  - BING_SITE_URL (default https://sparkprep.legenddary.com/)
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import httpx

GSC_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
GSC_API = "https://searchconsole.googleapis.com/webmasters/v3/sites"
BING_API = "https://ssl.bing.com/webmaster/api.svc/json/GetQueryStats"
DEFAULT_SITE = "https://sparkprep.legenddary.com/"
CACHE_SECONDS = 900
SETTINGS_FILENAME = "seo_credentials.json"
SETTINGS_KEYS = ("GSC_SITE_URL", "GSC_SERVICE_ACCOUNT_JSON", "BING_WEBMASTER_API_KEY", "BING_SITE_URL")

_CACHE: dict[str, tuple[float, dict]] = {}


def _settings_path() -> Path:
    base = Path(os.environ.get("DATA_DIR") or Path(__file__).resolve().parent)
    return base / SETTINGS_FILENAME


def _saved_settings() -> dict:
    try:
        path = _settings_path()
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _env(name: str, default: str = "", overrides: dict | None = None) -> str:
    """Read a setting: request override first, then the owner page file, then the server env."""
    if overrides and overrides.get(name) not in (None, ""):
        return str(overrides[name]).strip()
    saved = _saved_settings().get(name)
    if saved not in (None, ""):
        return str(saved).strip()
    return (os.environ.get(name) or default).strip()


def _cache_get(key: str) -> dict | None:
    hit = _CACHE.get(key)
    if not hit:
        return None
    at, value = hit
    if time.time() - at > CACHE_SECONDS:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: dict) -> dict:
    _CACHE[key] = (time.time(), value)
    return value


def clear_cache() -> None:
    _CACHE.clear()


def gsc_configured(overrides: dict | None = None) -> bool:
    if _env("GSC_ACCESS_TOKEN", "", overrides):
        return True
    if _env("GSC_SERVICE_ACCOUNT_FILE", "", overrides) or _env("GSC_SERVICE_ACCOUNT_JSON", "", overrides):
        return True
    return bool(_env("GSC_CLIENT_ID", "", overrides) and _env("GSC_CLIENT_SECRET", "", overrides)
                and _env("GSC_REFRESH_TOKEN", "", overrides))


def bing_configured(overrides: dict | None = None) -> bool:
    return bool(_env("BING_WEBMASTER_API_KEY", "", overrides))


def _source(configured: bool, saved: bool) -> str:
    if saved:
        return "owner_page"
    return "server" if configured else "none"


def _saved_flags(saved: dict) -> tuple[bool, bool]:
    gsc = bool(str(saved.get("GSC_SERVICE_ACCOUNT_JSON") or "").strip())
    bing = bool(str(saved.get("BING_WEBMASTER_API_KEY") or "").strip())
    return gsc, bing


def status() -> dict:
    gsc_saved, bing_saved = _saved_flags(_saved_settings())
    return {
        "gsc": {
            "configured": gsc_configured(),
            "source": _source(gsc_configured(), gsc_saved),
            "site_url": _env("GSC_SITE_URL") or "(auto: domain property, then URL prefix)",
            "env": ["GSC_SITE_URL", "GSC_SERVICE_ACCOUNT_FILE or GSC_SERVICE_ACCOUNT_JSON"],
        },
        "bing": {
            "configured": bing_configured(),
            "source": _source(bing_configured(), bing_saved),
            "site_url": _env("BING_SITE_URL", DEFAULT_SITE),
            "env": ["BING_WEBMASTER_API_KEY", "BING_SITE_URL"],
        },
    }


def public_settings() -> dict:
    """Safe owner-page status. Never returns a key or the service-account JSON."""
    gsc_saved, bing_saved = _saved_flags(_saved_settings())
    account = _service_account()
    gsc_ok = gsc_configured()
    bing_ok = bing_configured()
    return {
        "gsc": {
            "configured": gsc_ok,
            "saved": gsc_saved,
            "source": _source(gsc_ok, gsc_saved),
            "site_url": _env("GSC_SITE_URL"),
            "client_email": str((account or {}).get("client_email") or ""),
        },
        "bing": {
            "configured": bing_ok,
            "saved": bing_saved,
            "source": _source(bing_ok, bing_saved),
            "site_url": _env("BING_SITE_URL", DEFAULT_SITE),
        },
    }


def parse_service_account(raw) -> tuple[dict | None, str]:
    """Validate the uploaded Google service-account JSON before it is tested or saved."""
    if isinstance(raw, dict):
        data = raw
    else:
        text = str(raw or "").strip()
        if not text:
            return None, "Upload the Google service-account JSON file."
        try:
            data = json.loads(text)
        except Exception:
            return None, "The Google file is not valid JSON."
    if not isinstance(data, dict):
        return None, "The Google JSON must be an object."
    if data.get("type") and data.get("type") != "service_account":
        return None, "The Google JSON is not a service-account key."
    email = str(data.get("client_email") or "").strip()
    key = str(data.get("private_key") or "").strip()
    if not email or "@" not in email:
        return None, "The Google JSON has no client_email."
    if "BEGIN PRIVATE KEY" not in key:
        return None, "The Google JSON has no private_key."
    return data, ""


def save_settings(updates: dict) -> dict:
    """Save owner-page values to a private file in DATA_DIR. Raise ValueError on a bad value."""
    updates = updates or {}
    data = {k: v for k, v in _saved_settings().items() if k in SETTINGS_KEYS}
    raw_gsc = updates.get("GSC_SERVICE_ACCOUNT_JSON")
    if raw_gsc not in (None, ""):
        account, error = parse_service_account(raw_gsc)
        if error:
            raise ValueError(error)
        data["GSC_SERVICE_ACCOUNT_JSON"] = json.dumps(account, separators=(",", ":"))
    for key in ("GSC_SITE_URL", "BING_SITE_URL"):
        value = updates.get(key)
        if value not in (None, ""):
            data[key] = str(value).strip()
    bing_key = str(updates.get("BING_WEBMASTER_API_KEY") or "").strip()
    if bing_key:
        data["BING_WEBMASTER_API_KEY"] = bing_key
    path = _settings_path()
    tmp = path.with_name(path.name + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, path)
        os.chmod(path, 0o600)
    except Exception as exc:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        raise ValueError(f"Could not save SEO settings: {str(exc)[:200]}") from exc
    clear_cache()
    return data


def clear_settings() -> dict:
    """Remove the owner-page values so server env defaults apply again."""
    gsc_saved, bing_saved = _saved_flags(_saved_settings())
    path = _settings_path()
    existed = path.is_file()
    try:
        path.unlink(missing_ok=True)
        path.with_name(path.name + ".tmp").unlink(missing_ok=True)
    except Exception as exc:
        raise ValueError(f"Could not remove saved SEO settings: {str(exc)[:200]}") from exc
    clear_cache()
    return {"file_removed": existed, "gsc": gsc_saved, "bing": bing_saved}


def _service_account(overrides: dict | None = None) -> dict | None:
    raw = _env("GSC_SERVICE_ACCOUNT_JSON", "", overrides)
    if raw:
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else None
        except Exception:
            return None
    path = _env("GSC_SERVICE_ACCOUNT_FILE", "", overrides)
    if path:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else None
        except Exception:
            return None
    return None


async def _gsc_token(client: httpx.AsyncClient, overrides: dict | None = None) -> tuple[str | None, str | None]:
    account = _service_account(overrides)
    if account:
        try:
            import jwt  # PyJWT is already in requirements.txt
            now = int(time.time())
            token_uri = account.get("token_uri") or "https://oauth2.googleapis.com/token"
            assertion = jwt.encode({
                "iss": account.get("client_email"),
                "scope": GSC_SCOPE,
                "aud": token_uri,
                "iat": now,
                "exp": now + 3600,
            }, account.get("private_key"), algorithm="RS256")
            r = await client.post(token_uri, data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            })
            if r.status_code == 200:
                return (r.json() or {}).get("access_token"), None
            return None, f"Google token HTTP {r.status_code}: {(r.text or '')[:200]}"
        except Exception as exc:
            return None, f"Google service-account error: {str(exc)[:200]}"

    if _env("GSC_SERVICE_ACCOUNT_JSON", "", overrides) or _env("GSC_SERVICE_ACCOUNT_FILE", "", overrides):
        return None, "GSC service-account JSON is missing or invalid."

    token = _env("GSC_ACCESS_TOKEN", "", overrides)
    if token:
        return token, None

    if (_env("GSC_CLIENT_ID", "", overrides) and _env("GSC_CLIENT_SECRET", "", overrides)
            and _env("GSC_REFRESH_TOKEN", "", overrides)):
        try:
            r = await client.post("https://oauth2.googleapis.com/token", data={
                "client_id": _env("GSC_CLIENT_ID", "", overrides),
                "client_secret": _env("GSC_CLIENT_SECRET", "", overrides),
                "refresh_token": _env("GSC_REFRESH_TOKEN", "", overrides),
                "grant_type": "refresh_token",
            })
            if r.status_code == 200:
                return (r.json() or {}).get("access_token"), None
            return None, f"Google token HTTP {r.status_code}: {(r.text or '')[:200]}"
        except Exception as exc:
            return None, f"Google token error: {str(exc)[:200]}"

    return None, "GSC is not configured. Add a service account JSON or an access token."


def _gsc_sites(overrides: dict | None = None) -> list[str]:
    configured = _env("GSC_SITE_URL", "", overrides)
    if configured:
        return [configured]
    # Try the two common property forms. The API returns 403/404 for the wrong one.
    return ["sc-domain:sparkprep.legenddary.com", DEFAULT_SITE]


def _date_range(days: int) -> tuple[str, str]:
    days = max(1, min(int(days), 90))
    end = date.today() - timedelta(days=3)  # Search Console data lags about 2-3 days.
    start = end - timedelta(days=days - 1)
    return start.isoformat(), end.isoformat()


def _gsc_summary(rows: list[dict], limit: int) -> dict:
    queries: dict[str, dict] = {}
    pages: dict[str, dict] = {}
    clicks = impressions = 0.0
    weighted_position = 0.0
    for row in rows:
        keys = row.get("keys") or []
        if len(keys) < 2:
            continue
        q, p = str(keys[0]), str(keys[1])
        c = float(row.get("clicks") or 0)
        i = float(row.get("impressions") or 0)
        pos = float(row.get("position") or 0)
        clicks += c
        impressions += i
        weighted_position += pos * i
        for bucket, key in ((queries, q), (pages, p)):
            item = bucket.setdefault(key, {"key": key, "clicks": 0.0, "impressions": 0.0, "position": 0.0})
            item["clicks"] += c
            item["impressions"] += i
            item["position"] += pos * i
    for bucket in (queries, pages):
        for item in bucket.values():
            item["position"] = round(item["position"] / item["impressions"], 1) if item["impressions"] else 0.0
            item["clicks"] = int(item["clicks"])
            item["impressions"] = int(item["impressions"])
    top_queries = sorted(queries.values(), key=lambda x: (-x["clicks"], -x["impressions"]))[:limit]
    top_pages = sorted(pages.values(), key=lambda x: (-x["clicks"], -x["impressions"]))[:limit]
    return {
        "clicks": int(clicks),
        "impressions": int(impressions),
        "ctr": round(clicks / impressions, 4) if impressions else 0.0,
        "average_position": round(weighted_position / impressions, 1) if impressions else 0.0,
        "top_queries": top_queries,
        "top_pages": top_pages,
    }


async def fetch_gsc(days: int = 28, limit: int = 20, use_cache: bool = True, overrides: dict | None = None) -> dict:
    """Read-only Search Console query and page data. Returns ok=False when not configured."""
    if not gsc_configured(overrides):
        return {"ok": False, "provider": "google_search_console", "configured": False,
                "error": "Search Console is not configured. Add GSC_SITE_URL and a service account or access token."}
    start, end = _date_range(days)
    key = f"gsc:{start}:{end}:{limit}"
    if use_cache:
        hit = _cache_get(key)
        if hit:
            return hit
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            token, error = await _gsc_token(client, overrides)
            if not token:
                return {"ok": False, "provider": "google_search_console", "configured": True,
                        "error": error or "No Google access token."}
            last_error = ""
            for site in _gsc_sites(overrides):
                url = f"{GSC_API}/{quote(site, safe='')}/searchAnalytics/query"
                try:
                    r = await client.post(url, headers={"Authorization": f"Bearer {token}"}, json={
                        "startDate": start,
                        "endDate": end,
                        "dimensions": ["query", "page"],
                        "rowLimit": 100,
                        "dataState": "final",
                    })
                except Exception as exc:
                    last_error = f"Search Console request error: {str(exc)[:200]}"
                    continue
                if r.status_code == 200:
                    rows = (r.json() or {}).get("rows") or []
                    out = {"ok": True, "provider": "google_search_console", "configured": True,
                           "site_url": site, "start_date": start, "end_date": end,
                           "row_count": len(rows), **_gsc_summary(rows, limit)}
                    return _cache_set(key, out)
                last_error = f"Search Console HTTP {r.status_code}: {(r.text or '')[:200]}"
            return {"ok": False, "provider": "google_search_console", "configured": True,
                    "error": last_error or "Search Console returned no data."}
    except Exception as exc:
        return {"ok": False, "provider": "google_search_console", "configured": True,
                "error": f"Search Console error: {str(exc)[:200]}"}


def _bing_summary(rows: list[dict], limit: int) -> dict:
    out = []
    clicks = impressions = 0.0
    for row in rows:
        q = str(row.get("Query") or row.get("query") or row.get("QueryText") or "")
        if not q:
            continue
        c = float(row.get("Clicks") or row.get("clicks") or 0)
        i = float(row.get("Impressions") or row.get("impressions") or 0)
        pos = float(row.get("AverageClickPosition") or row.get("AverageImpressionPosition")
                    or row.get("averageClickPosition") or 0)
        clicks += c
        impressions += i
        out.append({"key": q, "clicks": int(c), "impressions": int(i), "position": round(pos, 1)})
    out.sort(key=lambda x: (-x["clicks"], -x["impressions"]))
    return {"clicks": int(clicks), "impressions": int(impressions),
            "ctr": round(clicks / impressions, 4) if impressions else 0.0,
            "top_queries": out[:limit]}


async def fetch_bing(days: int = 28, limit: int = 20, use_cache: bool = True, overrides: dict | None = None) -> dict:
    """Read-only Bing Webmaster query data. Returns ok=False when not configured."""
    if not bing_configured(overrides):
        return {"ok": False, "provider": "bing_webmaster", "configured": False,
                "error": "Bing Webmaster is not configured. Add BING_WEBMASTER_API_KEY."}
    site = _env("BING_SITE_URL", DEFAULT_SITE, overrides)
    key = f"bing:{site}:{limit}"
    if use_cache:
        hit = _cache_get(key)
        if hit:
            return hit
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            r = await client.get(BING_API, params={"siteUrl": site, "apikey": _env("BING_WEBMASTER_API_KEY", "", overrides)})
        if r.status_code != 200:
            return {"ok": False, "provider": "bing_webmaster", "configured": True,
                    "error": f"Bing Webmaster HTTP {r.status_code}: {(r.text or '')[:200]}"}
        rows = (r.json() or {}).get("d") or []
        out = {"ok": True, "provider": "bing_webmaster", "configured": True, "site_url": site,
               "row_count": len(rows), **_bing_summary(rows, limit)}
        return _cache_set(key, out)
    except Exception as exc:
        return {"ok": False, "provider": "bing_webmaster", "configured": True,
                "error": f"Bing Webmaster error: {str(exc)[:200]}"}


async def test_connections(gsc_json: str = "", gsc_site_url: str = "", bing_api_key: str = "",
                           bing_site_url: str = "") -> dict:
    """Test the values in the owner form. Nothing is saved."""
    gsc_overrides: dict = {}
    gsc_error = ""
    raw = str(gsc_json or "").strip()
    if raw:
        account, error = parse_service_account(raw)
        if error:
            gsc_error = error
        else:
            gsc_overrides["GSC_SERVICE_ACCOUNT_JSON"] = json.dumps(account)
    site = str(gsc_site_url or "").strip()
    if site:
        gsc_overrides["GSC_SITE_URL"] = site
    bing_overrides: dict = {}
    key = str(bing_api_key or "").strip()
    if key:
        bing_overrides["BING_WEBMASTER_API_KEY"] = key
    bsite = str(bing_site_url or "").strip()
    if bsite:
        bing_overrides["BING_SITE_URL"] = bsite

    if gsc_error:
        gsc = {"ok": False, "provider": "google_search_console", "configured": True, "error": gsc_error}
        bing = await fetch_bing(days=7, limit=1, use_cache=False, overrides=bing_overrides)
    else:
        gsc, bing = await asyncio.gather(
            fetch_gsc(days=7, limit=1, use_cache=False, overrides=gsc_overrides),
            fetch_bing(days=7, limit=1, use_cache=False, overrides=bing_overrides),
        )
    return {"ok": bool(gsc.get("ok") or bing.get("ok")), "gsc": gsc, "bing": bing}
