#!/usr/bin/env python3
"""Serbest image_query → stok CDN URL (indirme yok).

Pexels öncelikli; Unsplash yedek. Anahtar yoksa None (metin-only post, K10).
Aynı görsel ikinci kez seçilmez.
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
MAX_USED = 800
SEARCH_COUNT = 8


def _load_cache(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_cache(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = [k for k in data.keys() if k != "_used"]
    if len(keys) > MAX_CACHE:
        for k in keys[: len(keys) - MAX_CACHE]:
            data.pop(k, None)
    used = data.get("_used")
    if isinstance(used, list) and len(used) > MAX_USED:
        data["_used"] = used[-MAX_USED:]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _http_json(url: str, headers: dict, timeout: float = 12.0) -> dict | None:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, ValueError):
        return None


def _as_urls(value) -> list[str]:
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    if isinstance(value, list):
        return [str(u).strip() for u in value if str(u or "").strip()]
    if isinstance(value, dict):
        return _as_urls(value.get("urls"))
    return []


def _pexels(query: str, api_key: str) -> list[str]:
    q = urllib.parse.urlencode({"query": query, "per_page": SEARCH_COUNT, "orientation": "portrait"})
    data = _http_json(
        f"https://api.pexels.com/v1/search?{q}",
        {"Authorization": api_key, "User-Agent": "DESP-Hub/1.0"},
    )
    if not data:
        return []
    out = []
    for photo in data.get("photos") or []:
        src = photo.get("src") or {}
        url = src.get("large") or src.get("medium") or src.get("original")
        if url:
            out.append(url)
    return out


def _unsplash(query: str, api_key: str) -> list[str]:
    q = urllib.parse.urlencode({"query": query, "per_page": SEARCH_COUNT, "orientation": "portrait"})
    data = _http_json(
        f"https://api.unsplash.com/search/photos?{q}",
        {"Authorization": f"Client-ID {api_key}", "User-Agent": "DESP-Hub/1.0"},
    )
    if not data:
        return []
    out = []
    for photo in data.get("results") or []:
        urls = photo.get("urls") or {}
        url = urls.get("regular") or urls.get("small") or urls.get("full")
        if url:
            out.append(url)
    return out


def _canonical_url(url: str) -> str:
    """Query/fragment hariç kanonik görsel kimliği (Unsplash ixid vb. değişse de aynı foto)."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urllib.parse.urlsplit(raw)
        if parts.scheme and parts.netloc:
            return f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path.rstrip('/')}"
    except Exception:
        pass
    return raw


def _pick(urls: list[str], used: set[str]) -> str | None:
    used_canon = {_canonical_url(u) for u in used if u}
    for url in urls:
        if url not in used and _canonical_url(url) not in used_canon:
            return url
    return None


def resolve_image_url(
    query: str,
    cache_path: Path | None = None,
    pexels_key: str | None = None,
    unsplash_key: str | None = None,
    used_urls: set[str] | None = None,
) -> str | None:
    """LLM serbest sorgu → CDN URL. Cache hit = 0 ağ. Kullanılmış görsel atlanır."""
    q = (query or "").strip()
    if not q:
        return None
    cache_file = Path(cache_path) if cache_path else DEFAULT_CACHE
    cache = _load_cache(cache_file)
    key = q.lower()
    used = set(used_urls or ())
    used.update(_as_urls(cache.get("_used")))

    candidates = _as_urls(cache.get(key))
    url = _pick(candidates, used)
    if url:
        _remember(cache, cache_file, key, candidates, url, used)
        return url

    pexels_key = pexels_key or os.environ.get("PEXELS_API_KEY", "").strip()
    unsplash_key = unsplash_key or os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()

    fetched: list[str] = []
    if pexels_key:
        fetched = _as_urls(_pexels(q, pexels_key))
    if not fetched and unsplash_key:
        fetched = _as_urls(_unsplash(q, unsplash_key))
    merged = []
    seen_merged: set[str] = set()
    for item in candidates + fetched:
        c_item = _canonical_url(item)
        if item not in merged and c_item not in seen_merged:
            merged.append(item)
            seen_merged.add(c_item)
    url = _pick(merged, used)
    if url:
        _remember(cache, cache_file, key, merged, url, used)
    elif merged:
        cache[key] = merged
        _save_cache(cache_file, cache)
    return url


def _remember(cache: dict, cache_file: Path, key: str, candidates: list[str], url: str, used: set[str]) -> None:
    cache[key] = candidates
    canon = _canonical_url(url)
    seen = list(dict.fromkeys(_as_urls(cache.get("_used")) + ([canon] if canon else [url])))
    cache["_used"] = seen
    used.add(url)
    if canon:
        used.add(canon)
    _save_cache(cache_file, cache)
