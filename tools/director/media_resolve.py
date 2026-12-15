#!/usr/bin/env python3
"""Serbest image_query → stok CDN URL (indirme yok).

Pexels öncelikli; Unsplash yedek. Anahtar yoksa None (metin-only post, K10).
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CACHE = ROOT / "state" / "media_query_cache.json"
MAX_CACHE = 200


def _load_cache(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_cache(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(data.keys())
    if len(keys) > MAX_CACHE:
        for k in keys[: len(keys) - MAX_CACHE]:
            data.pop(k, None)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _http_json(url: str, headers: dict, timeout: float = 12.0) -> dict | None:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, ValueError):
        return None


def _pexels(query: str, api_key: str) -> str | None:
    q = urllib.parse.urlencode({"query": query, "per_page": 1, "orientation": "portrait"})
    data = _http_json(
        f"https://api.pexels.com/v1/search?{q}",
        {"Authorization": api_key, "User-Agent": "DESP-Hub/1.0"},
    )
    if not data:
        return None
    photos = data.get("photos") or []
    if not photos:
        return None
    src = photos[0].get("src") or {}
    return src.get("large") or src.get("medium") or src.get("original")


def _unsplash(query: str, api_key: str) -> str | None:
    q = urllib.parse.urlencode({"query": query, "per_page": 1, "orientation": "portrait"})
    data = _http_json(
        f"https://api.unsplash.com/search/photos?{q}",
        {"Authorization": f"Client-ID {api_key}", "User-Agent": "DESP-Hub/1.0"},
    )
    if not data:
        return None
    results = data.get("results") or []
    if not results:
        return None
    urls = results[0].get("urls") or {}
    return urls.get("regular") or urls.get("small") or urls.get("full")


def resolve_image_url(
    query: str,
    cache_path: Path | None = None,
    pexels_key: str | None = None,
    unsplash_key: str | None = None,
) -> str | None:
    """LLM serbest sorgu → CDN URL. Cache hit = 0 ağ. Anahtar yok = None."""
    q = (query or "").strip()
    if not q:
        return None
    cache_file = Path(cache_path) if cache_path else DEFAULT_CACHE
    cache = _load_cache(cache_file)
    key = q.lower()
    if key in cache and cache[key]:
        return cache[key]

    pexels_key = pexels_key or os.environ.get("PEXELS_API_KEY", "").strip()
    unsplash_key = unsplash_key or os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()

    url = None
    if pexels_key:
        url = _pexels(q, pexels_key)
    if not url and unsplash_key:
        url = _unsplash(q, unsplash_key)

    if url:
        cache[key] = url
        _save_cache(cache_file, cache)
    return url
