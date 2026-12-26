#!/usr/bin/env python3
"""K10 kuyruk durumu: pending kayıtların deneme takvimi (dosya tabanlı, kalıcı).

Her pending kayıt şu alanları taşır:
  status        : "pending" | "failed"
  cycles        : kaç kez (kuyruk turu) denendi
  next_try_at   : ISO UTC; bu zamandan önce tekrar denenmez
  last_errors   : son deneme hataları

Geri çekilme: 5, 15, 45, 120, 360, 720 dk. max_cycles aşılınca status=failed
(içerik üretilmez; operatör görür). Sahte içerik hiçbir durumda yazılmaz.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

BACKOFF_MIN = [5, 15, 45, 120, 360, 720]
DEFAULT_MAX_CYCLES = 6


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def backoff_minutes(cycles: int) -> int:
    return BACKOFF_MIN[min(max(cycles, 1) - 1, len(BACKOFF_MIN) - 1)]


def new_pending(now: datetime, errors: list[str] | None = None, cycles: int = 1) -> dict:
    """İlk başarısızlıktan sonra yazılacak alanlar."""
    return {
        "status": "pending",
        "cycles": cycles,
        "next_try_at": iso(now + timedelta(minutes=backoff_minutes(cycles))),
        "last_errors": errors or [],
    }


def bump(item: dict, now: datetime, errors: list[str], max_cycles: int = DEFAULT_MAX_CYCLES) -> dict:
    """Yeniden denemesi de başarısız olan kaydı ilerletir."""
    cycles = int(item.get("cycles", 1)) + 1
    out = {**item, "cycles": cycles, "last_errors": errors}
    if cycles >= max_cycles:
        out["status"] = "failed"
        out.pop("next_try_at", None)
    else:
        out["status"] = "pending"
        out["next_try_at"] = iso(now + timedelta(minutes=backoff_minutes(cycles)))
    return out


def bump_agenda(item: dict, now: datetime, errors: list[str]) -> dict:
    """Ajanda denemesi: cycles artar, failed olmaz; 720 dk tavanında yeniden dener."""
    cycles = int(item.get("cycles", 1)) + 1
    return {
        **item,
        "status": "pending",
        "cycles": cycles,
        "last_errors": errors,
        "next_try_at": iso(now + timedelta(minutes=backoff_minutes(cycles))),
    }


def defer_infra(item: dict, now: datetime, errors: list[str], wait_min: int = 30) -> dict:
    """Altyapı/kota: cycles artmaz, failed olmaz; sonra tekrar dene."""
    return {
        **item,
        "status": "pending",
        "cycles": int(item.get("cycles", 1)),
        "next_try_at": iso(now + timedelta(minutes=wait_min)),
        "last_errors": errors,
        "infra_deferred": True,
    }


def is_due(item: dict, now: datetime) -> bool:
    if item.get("status") != "pending":
        return False
    nt = item.get("next_try_at")
    if not nt:
        return True
    return datetime.fromisoformat(nt) <= now
