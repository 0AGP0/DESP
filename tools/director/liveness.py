#!/usr/bin/env python3
"""K11 canlılık süzgeci: 'şimdi'den (gün + dakika) sonraki kayıtlar web'e sızmaz.

start_day içeriği (surf paketleri, feed postları, surf episode'ları) gün başında üretilir ama
oyun dakikası ilerledikçe görünür olmalıdır. Hepsi aynı kuralı kullanır:
  - gün < şimdiki gün      → görünür
  - gün > şimdiki gün      → gizli
  - gün == şimdiki gün     → yalnız dakika <= şimdiki dakika görünür
"""
from __future__ import annotations

from typing import Any, Iterable


def _minute(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def is_past(day: str | None, minute: Any, now_day: str | None, now_minute: int) -> bool:
    """Kayıt (day, minute) şimdiye kadar yaşanmış mı? Gün bilinmiyorsa görünür sayılır."""
    if not day or not now_day:
        return True
    if day < now_day:
        return True
    if day > now_day:
        return False
    return _minute(minute) <= int(now_minute)


def filter_episodes(eps: Iterable[dict], now_day: str | None, now_minute: int) -> list[dict]:
    return [e for e in eps if is_past(e.get("day"), e.get("minute"), now_day, now_minute)]


def filter_feed_posts(posts: Iterable[dict], now_day: str | None, now_minute: int) -> list[dict]:
    """Gelecek postları düşür; görünür postların gelecek yorumlarını da gizle (kopya döner)."""
    out: list[dict] = []
    for p in posts:
        if not is_past(p.get("day"), p.get("minute"), now_day, now_minute):
            continue
        comments = [
            c for c in (p.get("comments") or [])
            if is_past(c.get("day") or p.get("day"), c.get("minute"), now_day, now_minute)
        ]
        if len(comments) != len(p.get("comments") or []):
            p = {**p, "comments": comments}
        out.append(p)
    return out


def surf_start_minute(filename: str, obj: dict | None = None) -> int | None:
    """session_HHMM(.pending).json → başlangıç dakikası; yoksa paketteki block_start."""
    stem = filename.split(".", 1)[0]
    if stem.startswith("session_"):
        raw = stem[len("session_"):]
        if raw.isdigit():
            return _minute(raw)
    if isinstance(obj, dict) and obj.get("block_start") is not None:
        return _minute(obj.get("block_start"))
    return None
