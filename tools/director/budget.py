#!/usr/bin/env python3
"""Günlük LLM istek bütçesi (§11.5, §12.2).

- Sayaç Pasifik gece yarısında (America/Los_Angeles) sıfırlanır (Gemini RPD ile uyumlu).
- Varsayılan günlük tavan: 400 istek (ücretsiz ~500 RPD altında güvenlik payı).
- Bütçe dolunca istek reddedilir (K10: sahte içerik üretilmez, oturum/iş atlanır).
- Token kullanımı (prompt/completion/total) ve kategori bazlı çağrı sayıları kalıcı kaydedilir.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import json_store as jstore

PACIFIC = ZoneInfo("America/Los_Angeles")
DEFAULT_LIMIT = 400
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STATE_PATH = ROOT / "state" / "budget.json"


class BudgetExhaustedError(RuntimeError):
    """Günlük LLM bütçesi dolduğunda fırlatılır (K10)."""


def pacific_day(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(PACIFIC).date().isoformat()


class DailyBudget:
    """Thread-safe, kalıcı günlük LLM bütçe sayacı."""

    def __init__(self, path: Path = DEFAULT_STATE_PATH, limit: int = DEFAULT_LIMIT):
        self.path = path
        self.limit = limit
        self._lock = threading.Lock()
        self._state = self._load()

    def _empty(self, pday: str) -> dict:
        return {
            "pacific_day": pday,
            "limit": self.limit,
            "requests": 0,
            "by_category": {},
            "deferred_by_category": {},
            "tokens": {"prompt": 0, "completion": 0, "total": 0},
        }

    def _load(self) -> dict:
        pday = pacific_day()
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("budget root not dict")
                if data.get("pacific_day") == pday:
                    data["limit"] = self.limit
                    return data
            except Exception:
                jstore.aside_corrupt(self.path)
        return self._empty(pday)

    def _save(self) -> None:
        jstore.atomic_write_json(self.path, self._state)

    def _rollover_if_needed(self, now: datetime | None = None) -> None:
        pday = pacific_day(now)
        if self._state.get("pacific_day") != pday:
            self._state = self._empty(pday)

    def remaining(self, now: datetime | None = None) -> int:
        with self._lock:
            self._rollover_if_needed(now)
            return max(0, self.limit - int(self._state["requests"]))

    def snapshot(self, now: datetime | None = None) -> dict:
        with self._lock:
            self._rollover_if_needed(now)
            return json.loads(json.dumps(self._state))

    def try_consume(self, category: str = "general", count: int = 1, now: datetime | None = None) -> bool:
        """Bütçe yeterliyse düşer ve True döner; yetmiyorsa False (değişiklik yok).

        Düşük öncelik kritik rezervin altına düşünce False (PriorityDeferredError yolu).
        """
        import llm_resilience as lr

        with self._lock:
            self._rollover_if_needed(now)
            rem = max(0, self.limit - int(self._state["requests"]))
            pri = lr.priority_for(category)
            if not lr.allow_priority(pri, rem, self.limit):
                return False
            if self._state["requests"] + count > self.limit:
                return False
            self._state["requests"] += count
            cats = self._state.setdefault("by_category", {})
            cats[category] = cats.get(category, 0) + count
            self._state.setdefault("deferred_by_category", {})
            self._save()
            return True

    def consume_or_raise(self, category: str = "general", count: int = 1, now: datetime | None = None) -> None:
        import llm_resilience as lr

        with self._lock:
            self._rollover_if_needed(now)
            rem = max(0, self.limit - int(self._state["requests"]))
            pri = lr.priority_for(category)
            if rem > 0 and not lr.allow_priority(pri, rem, self.limit):
                deferred = self._state.setdefault("deferred_by_category", {})
                deferred[category] = int(deferred.get(category, 0)) + 1
                self._save()
                raise lr.PriorityDeferredError(
                    f"priority deferred category={category} pri={pri} remaining={rem}"
                )
            if self._state["requests"] + count > self.limit:
                raise BudgetExhaustedError(
                    f"daily budget exhausted ({self.limit} requests/day, pacific={pacific_day(now)})"
                )
            self._state["requests"] += count
            cats = self._state.setdefault("by_category", {})
            cats[category] = cats.get(category, 0) + count
            self._save()

    def record_usage(self, prompt_tokens: int = 0, completion_tokens: int = 0, total_tokens: int = 0,
                     now: datetime | None = None) -> None:
        with self._lock:
            self._rollover_if_needed(now)
            tok = self._state.setdefault("tokens", {"prompt": 0, "completion": 0, "total": 0})
            tok["prompt"] += max(0, int(prompt_tokens))
            tok["completion"] += max(0, int(completion_tokens))
            t = int(total_tokens) if total_tokens else (int(prompt_tokens) + int(completion_tokens))
            tok["total"] += max(0, t)
            self._save()
