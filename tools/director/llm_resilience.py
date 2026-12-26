#!/usr/bin/env python3
"""LLM hata sınıflandırma, backoff, Pasifik kota cooldown, çağrı önceliği (K10).

Kullanıcıya yansımaz; hub pending / «Bekliyor» / «Sessiz» ile yaşam akar.
"""
from __future__ import annotations

import random
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")

# Düşük sayı = önce harcanır (vücut SSOT)
CATEGORY_PRIORITY: dict[str, int] = {
    "director": 1,
    "crisis": 1,
    "session": 2,
    "dm": 2,
    "career": 2,
    "goal": 2,
    "media": 2,
    "feed": 3,
    "news": 3,
    "memorial": 3,
    "summary": 3,
    "order": 3,
    "title": 3,
    "llm": 2,
    "general": 2,
}

Kind = str  # transient_429 | daily_quota | server_5xx | timeout | auth | bad_request | other


class PriorityDeferredError(RuntimeError):
    """Bütçe kritik rezervde; düşük öncelikli çağrı ertelendi (K10 pending)."""


class DailyQuotaCooldownError(RuntimeError):
    """Model günlük kotası bitmiş; Pasifik gece yarısına kadar çağrı yok."""


def priority_for(category: str) -> int:
    return CATEGORY_PRIORITY.get((category or "general").strip().lower(), 2)


def allow_priority(priority: int, remaining: int, limit: int) -> bool:
    """Kritik rezerv: düşük öncelik erken kesilir; director/crisis sona kadar gider.

    limit < 40 (test / dar bütçe): öncelik kesme yok — yalnız remaining.
    """
    if remaining <= 0:
        return False
    if priority <= 1:
        return True
    if int(limit) < 40:
        return True
    reserve_p1 = max(20, int(limit) // 10)
    if priority >= 3 and remaining <= reserve_p1:
        return False
    reserve_p2 = max(10, int(limit) // 20)
    if priority == 2 and remaining <= reserve_p2:
        return False
    return True


def next_pacific_midnight(now: datetime | None = None) -> datetime:
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    local = dt.astimezone(PACIFIC)
    nxt = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return nxt.astimezone(timezone.utc)


def classify_http(code: int, body: str = "", headers: dict | None = None) -> Kind:
    text = (body or "").lower()
    if code in (401, 403):
        return "auth"
    if code == 400:
        return "bad_request"
    if code == 402:
        return "daily_quota"
    if code == 408:
        return "timeout"
    if code == 429:
        # Dakika/TPM vs günlük RPD
        if re.search(r"per[\s_]?minute|per[\s_]?min\b|\brpm\b|tokens?\s*per\s*minute|\btpm\b", text):
            return "transient_429"
        if re.search(
            r"per[\s_]?day|\brpd\b|daily|per[\s_]?day|quota.*?day|day.*?quota|free_tier.*day",
            text,
        ):
            return "daily_quota"
        # Gemini sık: generate_content_free_tier_requests — metinde day yoksa transient varsay
        if "exceeded your current quota" in text and "day" in text:
            return "daily_quota"
        return "transient_429"
    if code in (500, 502, 503, 504):
        return "server_5xx"
    return "other"


def classify_url_error(exc: BaseException) -> Kind:
    msg = str(exc).lower()
    if "timed out" in msg or "timeout" in msg:
        return "timeout"
    return "timeout"


def parse_retry_after(headers: dict | None, body: str = "") -> float | None:
    if headers:
        raw = headers.get("Retry-After") or headers.get("retry-after")
        if raw is not None:
            try:
                return max(1.0, min(60.0, float(raw)))
            except (TypeError, ValueError):
                pass
    m = re.search(r"retry[\s_-]?after[\"'\s:]*([0-9]+(?:\.[0-9]+)?)\s*s?", (body or "").lower())
    if m:
        try:
            return max(1.0, min(60.0, float(m.group(1))))
        except ValueError:
            pass
    m = re.search(r'"retryDelay"\s*:\s*"(\d+)s"', body or "")
    if m:
        try:
            return max(1.0, min(60.0, float(m.group(1))))
        except ValueError:
            pass
    return None


def backoff_seconds(attempt: int, retry_after: float | None = None) -> float:
    """attempt 0 = ilk bekleme (retry öncesi). Jitter'lı üstel, tavan 60 sn."""
    if retry_after is not None:
        return min(60.0, max(1.0, retry_after) + random.uniform(0, 0.5))
    base = min(60.0, float(2 ** max(0, attempt)))
    return base + random.uniform(0, 0.25 * base)


def should_retry(kind: Kind, attempt_index: int, max_transient: int = 3) -> bool:
    """attempt_index: 0 = ilk başarısız deneme sonrası tekrar düşünülüyor."""
    if kind in ("auth", "bad_request", "daily_quota", "other"):
        return False
    if kind in ("transient_429", "server_5xx", "timeout"):
        return attempt_index < max_transient
    return False


class ModelCooldown:
    """Model başına cooldown (özellikle daily_quota → Pasifik gece yarısı)."""

    def __init__(self) -> None:
        self._until: dict[str, datetime] = {}

    def blocked_until(self, model: str, now: datetime | None = None) -> datetime | None:
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        until = self._until.get(model)
        if until is None:
            return None
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        if now >= until:
            self._until.pop(model, None)
            return None
        return until

    def is_blocked(self, model: str, now: datetime | None = None) -> bool:
        return self.blocked_until(model, now) is not None

    def set_until(self, model: str, until: datetime) -> None:
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        self._until[model] = until

    def set_daily_quota(self, model: str, now: datetime | None = None) -> datetime:
        until = next_pacific_midnight(now)
        self.set_until(model, until)
        return until

    def snapshot(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(timezone.utc)
        out = {}
        for m in list(self._until):
            u = self.blocked_until(m, now)
            if u is not None:
                out[m] = u.isoformat()
        return out
