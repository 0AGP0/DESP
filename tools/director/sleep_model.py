#!/usr/bin/env python3
"""L1 — Uyku muhasebesi (§13.3). AI yatış ve uyanış saatini seçer; host sonucu hesaplar.

Kurallar:
- Yatış saati: ajandadaki en geç `intent="sleep"` bloğunun başlangıcı (pencere 18:00–23:59).
- Uyanış: ajandadaki en erken bloğun başlangıcı (`uyanma` bloğu olması beklenir).
- Yatakta geçen süre: (1440 − dünkü_yatış) + bugünkü_uyanış, [0, 960] ile sınırlı.
- Uyku verimi: 0,95 taban; ekran (yatıştan önce 60 dk) −0,05; 16:00 sonrası kahve −0,08;
  depresyon ≥ 50 −0,10; hastalık ≥ 40 −0,05; [0,70, 0,95] aralığında.
- Uyku ihtiyacı karaktere özgü (390–480 dk, doğumda RNG). Gece borcu = ihtiyaç − uyku.
- Borç kademeleri: normal < 120; yorgun 120–299; uykusuz 300–599; bitkin 600–1199.
- Borç ≥ 1200: çöküş. Host zorunlu dinlenme uygular (borçtan 600 düşer, o gün iş geliri 0).
- Enerji hedefi borçtan türer; her gün hedefe en fazla +25 / −20 yaklaşır.

Saf fonksiyonlar: Yan etki yok; world_sim ve messaging bunları çağırır.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

DAY_MIN = 1440
BEDTIME_MIN = 1080            # 18:00 (validator penceresi alt sınırı)
BEDTIME_MAX = 1439            # 23:59
TIB_CAP = 960                 # yatakta en fazla 16 saat
# agenda_model: nap / kestir; legacy sekerleme
NAP_INTENTS = ("nap", "sekerleme", "kestir")
NAP_CAP_PER_BLOCK = 90
NAP_MAX_COUNT = 2
SLEEP_NEED_RANGE = (390, 480)
DEBT_FLOOR = -120             # fazla uyku en fazla bu kadar kredi
DEBT_CEIL = 1440
COLLAPSE_DEBT = 1200
COLLAPSE_CREDIT = 600

EFF_BASE = 0.95
EFF_MIN = 0.70
EFF_MAX = 0.95
SCREEN_ATOMS = frozenset({"pc_surf", "scroll", "tel_chat", "dizi"})
CAFFEINE_ATOM = "kahve"
CAFFEINE_AFTER_MIN = 960      # 16:00
SCREEN_WINDOW_MIN = 60        # yatıştan önceki 60 dk

ENERGY_UP = 25
ENERGY_DOWN = 20
AWAKE_LIMIT_MIN = 1020        # 17 saat
AWAKE_PENALTY = 10


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def sleep_need_for(agent_id: str) -> int:
    """Karaktere özgü, deterministik uyku ihtiyacı (dakika)."""
    h = int(hashlib.sha256(f"{agent_id}|sleep_need".encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(h).randint(*SLEEP_NEED_RANGE)


def sleep_window(agenda: dict | None) -> dict | None:
    """Ajandadan yatış/uyanış saatlerini çıkarır. Uyku bloğu yoksa None."""
    if not agenda:
        return None
    blocks = agenda.get("blocks") or []
    sleep_starts = [int(b["start_min"]) for b in blocks if b.get("intent") == "sleep"]
    if not blocks or not sleep_starts:
        return None
    bedtime = max(sleep_starts)
    wake = min(int(b["start_min"]) for b in blocks)
    return {"bedtime": bedtime, "wake": wake, "awake_min": max(0, bedtime - wake)}


def in_night_window(minute: int, win: dict) -> bool:
    """Dakika yatış ile uyanış arasındaysa True (gece dilimi, gün sınırını da kapsar)."""
    return minute >= win["bedtime"] or minute < win["wake"]


def naps_minutes(agenda: dict | None) -> int:
    """Gündüz şekerlemeleri: en fazla NAP_MAX_COUNT blok, her biri NAP_CAP_PER_BLOCK dakika."""
    if not agenda:
        return 0
    naps = [b for b in agenda.get("blocks", []) if b.get("intent") in NAP_INTENTS]
    naps.sort(key=lambda b: int(b["start_min"]))
    total = 0
    for b in naps[:NAP_MAX_COUNT]:
        total += min(NAP_CAP_PER_BLOCK, int(b.get("dur_min", 0) or 0))
    return total


def pre_sleep_flags(agenda: dict | None, bedtime: int) -> dict:
    """Bu gecenin uyku verimini bozan davranışlar: yatıştan önce ekran ve geç kahve."""
    screen = False
    caffeine = False
    if agenda:
        for b in agenda.get("blocks", []):
            start = int(b["start_min"])
            end = start + int(b.get("dur_min", 0) or 0)
            atoms = set(b.get("atoms", []))
            if atoms & SCREEN_ATOMS and end > bedtime - SCREEN_WINDOW_MIN and start < bedtime:
                screen = True
            if CAFFEINE_ATOM in atoms and start >= CAFFEINE_AFTER_MIN:
                caffeine = True
    return {"screen": screen, "caffeine": caffeine}


def time_in_bed(prev_bedtime: int, wake: int) -> int:
    return int(_clamp((DAY_MIN - prev_bedtime) + wake, 0, TIB_CAP))


def efficiency(screen: bool, caffeine: bool, depression: float, illness: float) -> float:
    eff = EFF_BASE
    if screen:
        eff -= 0.05
    if caffeine:
        eff -= 0.08
    if depression >= 50:
        eff -= 0.10
    if illness >= 40:
        eff -= 0.05
    return round(_clamp(eff, EFF_MIN, EFF_MAX), 3)


def asleep_minutes(tib: int, eff: float, naps: int) -> int:
    return int(round(tib * eff)) + int(naps)


@dataclass(frozen=True)
class Tier:
    name: str
    work_mult: float
    social_mult: float
    immunity_penalty: int
    illness_per_day: int
    thought_label: str | None
    thought_delta: int


TIERS = (
    Tier("normal", 1.00, 1.00, 0, 0, None, 0),
    Tier("yorgun", 0.90, 0.90, 0, 0, "yorgun", -5),
    Tier("uykusuz", 0.75, 0.70, 4, 0, "uykusuz, dikkati dağınık", -8),
    Tier("bitkin", 0.55, 0.50, 4, 5, "bitkin, uyku borcu birikmiş", -12),
)


def tier_for(debt: float) -> Tier:
    if debt < 120:
        return TIERS[0]
    if debt < 300:
        return TIERS[1]
    if debt < 600:
        return TIERS[2]
    return TIERS[3]


def energy_target(debt: float, awake_min: int, relief_energy: int) -> int:
    target = 100 - min(100.0, max(0.0, debt) / 10.0)
    if awake_min > AWAKE_LIMIT_MIN:
        target -= AWAKE_PENALTY
    target += min(10, relief_energy // 20)
    return int(_clamp(round(target), 0, 100))


def energy_step(current: int, target: int) -> int:
    delta = _clamp(target - current, -ENERGY_DOWN, ENERGY_UP)
    return int(_clamp(current + delta, 0, 100))


def apply_night(debt: int, need: int, asleep: int) -> int:
    return int(_clamp(debt + need - asleep, DEBT_FLOOR, DEBT_CEIL))


HISTORY_KEEP = 7
PROMPT_NIGHTS = 3


def push_history(history: list | None, night: dict) -> list[dict]:
    """Gece kaydını geçmişe ekler; aynı gün tekrar yazılırsa eskisini değiştirir."""
    hist = [h for h in (history or []) if isinstance(h, dict) and h.get("day") != night.get("day")]
    hist.append(dict(night))
    return hist[-HISTORY_KEEP:]


def recent_summary(history: list | None, n: int = PROMPT_NIGHTS) -> dict | None:
    """Director için son n gecenin sayısal özeti (karar LLM'de; host yalnız ölçer)."""
    nights = [h for h in (history or []) if isinstance(h, dict)][-n:]
    if not nights:
        return None
    asleep = [int(h.get("asleep") or 0) for h in nights]
    need = [int(h.get("need") or 0) for h in nights]
    eff = [float(h.get("efficiency") or 0) for h in nights]
    beds = [int(h["bedtime_min"]) for h in nights if h.get("bedtime_min") is not None]
    return {
        "nights": len(nights),
        "avg_asleep_min": int(round(sum(asleep) / len(asleep))),
        "avg_need_min": int(round(sum(need) / len(need))),
        "avg_efficiency": round(sum(eff) / len(eff), 3),
        "short_nights": sum(1 for a, nd in zip(asleep, need) if a < nd - 60),
        "debt_trend_min": int(nights[-1].get("debt_after") or 0) - int(nights[0].get("debt_after") or 0),
        "avg_bedtime_min": int(round(sum(beds) / len(beds))) if beds else None,
        "nights_detail": [
            {
                "day": h.get("day"),
                "asleep": int(h.get("asleep") or 0),
                "efficiency": float(h.get("efficiency") or 0),
                "debt_after": int(h.get("debt_after") or 0),
            }
            for h in nights
        ],
    }
