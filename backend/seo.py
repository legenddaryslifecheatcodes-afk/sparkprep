"""Read-only SEO snapshot for the Second Brain.

It reads the public site and the two free search data sources. It never writes
to the site, never changes a page, and never spends money.

What it checks on each sampled page:
  - HTTP status
  - title and meta description length
  - canonical URL
  - one H1
  - valid JSON-LD and its types
  - Open Graph and Twitter card tags
  - noindex

It also reads:
  - sitemap.xml (URL count)
  - robots.txt (sitemap line)
  - llms.txt (size)
  - Google Search Console (read-only)
  - Bing Webmaster (read-only)
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import httpx
from lxml import html as lxml_html

import seo_sources

DEFAULT_SITE = "https://sparkprep.legenddary.com"
CACHE_SECONDS = 600
MAX_PAGES = 50

_CACHE: dict[str, tuple[float, dict]] = {}


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _site() -> str:
    return (_env("SEO_SITE_URL") or _env("SITE_DOMAIN") or DEFAULT_SITE).rstrip("/")


def clear_cache() -> None:
    _CACHE.clear()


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


def _issue(code: str, severity: str, detail: str, url: str = "") -> dict:
    return {"code": code, "severity": severity, "detail": detail, "url": url}


def _jsonld_types(value) -> list[str]:
    out: list[str] = []
    if isinstance(value, dict):
        t = value.get("@type")
        if isinstance(t, str):
            out.append(t)
        elif isinstance(t, list):
            out.extend(str(x) for x in t if x)
        for key in ("@graph", "mainEntity", "itemListElement", "hasPart"):
            if key in value:
                out.extend(_jsonld_types(value[key]))
    elif isinstance(value, list):
        for item in value:
            out.extend(_jsonld_types(item))
    return out


def _parse_page(url: str, status: int, text: str) -> dict:
    """Parse one page and return facts plus a list of issues. Pure function, easy to test."""
    issues: list[dict] = []
    if status != 200:
        issues.append(_issue("http_status", "error", f"Page returned HTTP {status}.", url))
        return {"url": url, "status": status, "title": "", "title_len": 0, "description": "",
                "description_len": 0, "canonical": "", "canonical_ok": False, "h1_count": 0,
                "jsonld_types": [], "invalid_jsonld": 0, "og": {}, "twitter": {},
                "noindex": False, "issues": issues}
    try:
        doc = lxml_html.fromstring(text)
    except Exception as exc:
        issues.append(_issue("html_parse", "error", f"Could not parse HTML: {str(exc)[:120]}", url))
        return {"url": url, "status": status, "title": "", "title_len": 0, "description": "",
                "description_len": 0, "canonical": "", "canonical_ok": False, "h1_count": 0,
                "jsonld_types": [], "invalid_jsonld": 0, "og": {}, "twitter": {},
                "noindex": False, "issues": issues}

    def first(xpath: str) -> str:
        values = doc.xpath(xpath)
        return str(values[0]).strip() if values else ""

    title = first("//title/text()")
    description = first('//meta[@name="description"]/@content')
    canonical = first('//link[@rel="canonical"]/@href')
    robots = first('//meta[@name="robots"]/@content').lower()
    h1_count = len(doc.xpath("//h1"))
    noindex = "noindex" in robots

    if canonical:
        canonical = urljoin(url, canonical)

    jsonld_types: list[str] = []
    invalid_jsonld = 0
    for raw in doc.xpath('//script[@type="application/ld+json"]/text()'):
        raw = (raw or "").strip()
        if not raw:
            continue
        try:
            jsonld_types.extend(_jsonld_types(json.loads(raw)))
        except Exception:
            invalid_jsonld += 1

    og = {
        "title": first('//meta[@property="og:title"]/@content'),
        "description": first('//meta[@property="og:description"]/@content'),
        "image": first('//meta[@property="og:image"]/@content'),
        "site_name": first('//meta[@property="og:site_name"]/@content'),
    }
    twitter = {
        "card": first('//meta[@name="twitter:card"]/@content'),
        "title": first('//meta[@name="twitter:title"]/@content'),
        "description": first('//meta[@name="twitter:description"]/@content'),
        "image": first('//meta[@name="twitter:image"]/@content'),
    }

    if not title:
        issues.append(_issue("title_missing", "error", "No title tag.", url))
    elif len(title) > 65:
        issues.append(_issue("title_long", "warning", f"Title is {len(title)} characters; aim for 65 or less.", url))
    elif len(title) < 15:
        issues.append(_issue("title_short", "warning", f"Title is only {len(title)} characters.", url))

    if not description:
        issues.append(_issue("description_missing", "error", "No meta description.", url))
    elif len(description) > 165:
        issues.append(_issue("description_long", "warning",
                             f"Meta description is {len(description)} characters; aim for 165 or less.", url))
    elif len(description) < 50:
        issues.append(_issue("description_short", "warning",
                             f"Meta description is only {len(description)} characters.", url))

    if not canonical:
        issues.append(_issue("canonical_missing", "error", "No canonical URL.", url))
    elif canonical.rstrip("/") != url.rstrip("/"):
        issues.append(_issue("canonical_mismatch", "error",
                             f"Canonical points to {canonical}, not this URL.", url))

    if h1_count != 1:
        issues.append(_issue("h1_count", "error", f"Page has {h1_count} H1 tags; use exactly one.", url))

    if invalid_jsonld:
        issues.append(_issue("jsonld_invalid", "error",
                             f"{invalid_jsonld} JSON-LD block(s) are not valid JSON.", url))
    if not jsonld_types:
        issues.append(_issue("jsonld_missing", "warning", "No JSON-LD structured data found.", url))

    if not og["title"] or not og["description"] or not og["image"]:
        issues.append(_issue("og_incomplete", "warning", "Open Graph title, description or image is missing.", url))
    if not twitter["card"] or not twitter["title"] or not twitter["description"]:
        issues.append(_issue("twitter_incomplete", "warning",
                             "Twitter card, title or description is missing.", url))
    if noindex:
        issues.append(_issue("noindex", "error", "Page is marked noindex.", url))

    return {
        "url": url,
        "status": status,
        "title": title,
        "title_len": len(title),
        "description": description,
        "description_len": len(description),
        "canonical": canonical,
        "canonical_ok": bool(canonical) and canonical.rstrip("/") == url.rstrip("/"),
        "h1_count": h1_count,
        "jsonld_types": sorted(set(jsonld_types)),
        "invalid_jsonld": invalid_jsonld,
        "og": og,
        "twitter": twitter,
        "noindex": noindex,
        "issues": issues,
    }


async def _fetch(client: httpx.AsyncClient, url: str) -> tuple[int, str, dict]:
    try:
        r = await client.get(url)
        return r.status_code, r.text, dict(r.headers)
    except Exception as exc:
        return 0, "", {"error": str(exc)[:200]}


async def _sitemap_urls(client: httpx.AsyncClient, base: str, depth: int = 0) -> tuple[list[str], str]:
    target = base if depth > 0 else base + "/sitemap.xml"
    status, text, _ = await _fetch(client, target)
    if status != 200:
        return [base], f"sitemap HTTP {status}"
    try:
        root = ET.fromstring(text)
    except Exception as exc:
        return [base], f"sitemap parse error: {str(exc)[:120]}"
    tag = root.tag.rsplit("}", 1)[-1].lower()
    locs = [str(e.text).strip() for e in root.iter() if str(e.tag).rsplit("}", 1)[-1].lower() == "loc" and e.text]
    if tag == "sitemapindex" and depth < 1:
        urls: list[str] = []
        for child in locs[:5]:
            child_urls, _ = await _sitemap_urls(client, child, depth + 1)
            urls.extend(child_urls)
        return urls or [base], ""
    return locs or [base], ""


def _summarize(pages: list[dict]) -> dict:
    codes = Counter(i["code"] for p in pages for i in p["issues"])
    errors = sum(1 for p in pages for i in p["issues"] if i["severity"] == "error")
    warnings = sum(1 for p in pages for i in p["issues"] if i["severity"] == "warning")
    return {
        "pages_checked": len(pages),
        "pages_ok": sum(1 for p in pages if p.get("status") == 200),
        "issues_total": errors + warnings,
        "errors": errors,
        "warnings": warnings,
        "missing_title": codes.get("title_missing", 0),
        "long_title": codes.get("title_long", 0),
        "short_title": codes.get("title_short", 0),
        "missing_description": codes.get("description_missing", 0),
        "long_description": codes.get("description_long", 0),
        "short_description": codes.get("description_short", 0),
        "canonical_missing": codes.get("canonical_missing", 0),
        "canonical_mismatch": codes.get("canonical_mismatch", 0),
        "h1_issue": codes.get("h1_count", 0),
        "jsonld_invalid": codes.get("jsonld_invalid", 0),
        "jsonld_missing": codes.get("jsonld_missing", 0),
        "og_incomplete": codes.get("og_incomplete", 0),
        "twitter_incomplete": codes.get("twitter_incomplete", 0),
        "noindex": codes.get("noindex", 0),
        "http_errors": codes.get("http_status", 0),
    }


def _recommendations(summary: dict, gsc: dict, bing: dict) -> list[str]:
    out: list[str] = []
    if summary.get("long_title"):
        out.append(f"Shorten {summary['long_title']} title(s) to 65 characters or less.")
    if summary.get("missing_description"):
        out.append(f"Add a meta description to {summary['missing_description']} page(s).")
    if summary.get("long_description"):
        out.append(f"Shorten {summary['long_description']} meta description(s) to 165 characters or less.")
    if summary.get("canonical_missing") or summary.get("canonical_mismatch"):
        out.append("Fix missing or mismatched canonical URLs.")
    if summary.get("h1_issue"):
        out.append("Use exactly one H1 on each page.")
    if summary.get("jsonld_invalid"):
        out.append("Fix invalid JSON-LD blocks.")
    if summary.get("twitter_incomplete"):
        out.append("Add the missing Twitter card, title and description tags.")
    if summary.get("og_incomplete"):
        out.append("Add the missing Open Graph title, description and image tags.")
    if not gsc.get("ok"):
        out.append("Connect Google Search Console read-only to see real queries, clicks and positions.")
    if not bing.get("ok"):
        out.append("Connect Bing Webmaster read-only to see Bing queries and clicks.")
    return out[:10]


async def snapshot(limit: int = 12, use_cache: bool = True) -> dict:
    """Return a read-only SEO snapshot. Safe to call from an agent cycle."""
    if _env("SB_DISABLE_SEO", "0") == "1" or _env("SB_FETCH_SITE", "1") == "0":
        return {"ok": False, "skipped": True,
                "error": "SEO fetch is off (SB_FETCH_SITE=0 or SB_DISABLE_SEO=1)."}
    base = _site()
    limit = max(1, min(int(limit), MAX_PAGES))
    key = f"{base}:{limit}"
    if use_cache:
        hit = _cache_get(key)
        if hit:
            return hit

    async with httpx.AsyncClient(timeout=float(_env("SEO_TIMEOUT", "10")), follow_redirects=True,
                                 headers={"user-agent": "SparkPrepSEOSnapshot/1.0"}) as client:
        sitemap_urls, sitemap_error = await _sitemap_urls(client, base)
        robots_status, robots_text, _ = await _fetch(client, base + "/robots.txt")
        llms_status, llms_text, _ = await _fetch(client, base + "/llms.txt")
        pages = [base]
        seen = {base.rstrip("/")}
        for url in sitemap_urls:
            clean = url.rstrip("/")
            if clean and clean not in seen:
                seen.add(clean)
                pages.append(url)
        pages = pages[:limit]

        sem = asyncio.Semaphore(5)

        async def one(url: str) -> dict:
            async with sem:
                status, text, _ = await _fetch(client, url)
                return _parse_page(url, status, text)

        page_rows = await asyncio.gather(*(one(url) for url in pages))

    gsc, bing = await asyncio.gather(seo_sources.fetch_gsc(), seo_sources.fetch_bing())
    summary = _summarize(page_rows)
    issues = [i for p in page_rows for i in p["issues"]]
    issues.sort(key=lambda i: (0 if i.get("severity") == "error" else 1, i.get("code") or ""))

    out = {
        "ok": bool(page_rows) and any(p.get("status") == 200 for p in page_rows),
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "site": base,
        "sitemap": {"urls": len(sitemap_urls), "error": sitemap_error},
        "robots": {"status": robots_status, "has_sitemap": "sitemap:" in robots_text.lower()},
        "llms": {"status": llms_status, "bytes": len(llms_text.encode("utf-8"))},
        "summary": summary,
        "pages": page_rows,
        "issues": issues[:50],
        "recommendations": _recommendations(summary, gsc, bing),
        "gsc": gsc,
        "bing": bing,
        "sources": seo_sources.status(),
    }
    return _cache_set(key, out)
