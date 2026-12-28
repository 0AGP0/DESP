#!/usr/bin/env python3
"""L2 — Yaş ve yaşam evreleri (§13.4).

Ürün kararları (3 Ara 2026):
- 1 oyun yaşı = 30 gerçek gün (takvim 1:1 kalır).
- İlk yaş doğum LLM; host 20–44 sıkıştırır. Yeniden doğum 20–26. Slot hash yok.
- Emeklilik 65+: L3 meslek gelene kadar stub emekli maaşı
  (WORK bandı ortası × 4 sa × %50 × work_drive). Ajanda iş geliri emeklide yok.
- Doğal ölüm 70+: Gompertz-benzeri günlük risk; cause=`old_age`.
- Doğum günü: host olayı; sosyal yazımı çağıran katman (hub/run_day) yapar.

Saf fonksiyonlar; world_sim çağırır.
"""
from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass

AGE_DAYS_PER_YEAR = 30
START_AGE_RANGE = (20, 44)
REBIRTH_AGE_RANGE = (20, 26)
RETIREMENT_AGE = 65
NATURAL_DEATH_AGE = 70
HEALTH_COST_AGE = 55
IMMUNITY_SOFT_AGE = 55

# Gompertz: yıllık hazard ≈ BASE * 2**((age-70)/DOUBLE_YEARS); günlük = yıllık / AGE_DAYS_PER_YEAR
GOMPERtz_BASE_YEARLY = 0.025
GOMPERtz_DOUBLE_YEARS = 8.0

# Facet id'leri (cast.traits SSOT). resilience↑ ≡ vulnerability↓.
TRAIT_DRIFT_PER_BIRTHDAY = {
    "excitement_seeking": -0.02,
    "immoderation": -0.015,
    "vulnerability": -0.01,
    "chronotype": -0.02,  # sabaha kayış (düşük chronotype = erken)
}
TRAIT_DRIFT_LIFETIME_CAP = 0.15

STAGE_BANDS = (
    ("genç_yetişkin", 18, 29),
    ("yetişkin", 30, 49),
    ("orta_yaş", 50, 64),
    ("yaşlı", 65, 200),
)


def _rng(seed: str) -> random.Random:
    h = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(h)


def clamp_age(age: int | float | None, rebirth: bool = False) -> int:
    lo, hi = REBIRTH_AGE_RANGE if rebirth else START_AGE_RANGE
    try:
        n = int(round(float(age)))
    except (TypeError, ValueError):
        n = 23 if rebirth else 32
    return max(lo, min(hi, n))


def initial_age(agent_id: str, rebirth: bool = False) -> int:
    """Eski imza: slot hash yok; doğum yaşı yoksa host varsayılanı."""
    del agent_id
    return clamp_age(None, rebirth=rebirth)


def initial_days_into_age(agent_id: str) -> int:
    del agent_id
    return 0


def life_stage(age: int) -> str:
    for name, lo, hi in STAGE_BANDS:
        if lo <= age <= hi:
            return name
    return "yetişkin"


def stage_guidance(stage: str) -> str:
    return {
        "genç_yetişkin": "Genç yetişkin: keşif, arkadaşlık ve deneme öncelikli; dil daha rahat.",
        "yetişkin": "Yetişkin: iş/düzen ve ilişkiler dengede; pratik öncelikler.",
        "orta_yaş": "Orta yaş: sağlık, istikrar ve birikim daha görünür; tempo biraz yavaşlar.",
        "yaşlı": "Yaşlı: dinlenme, alışkanlıklar ve yakın bağlar önde; tempo düşük.",
    }.get(stage, "")


@dataclass(frozen=True)
class BirthdayResult:
    age: int
    stage: str
    retired: bool
    trait_deltas: dict[str, float]
    sleep_need_delta: int
    notes: list[str]


def apply_birthday(age_before: int, traits: dict[str, float], drift_so_far: dict[str, float],
                   sleep_need: int) -> BirthdayResult:
    """Bir doğum günü: yaş +1, evre, emeklilik, sınırlı kişilik kayması, uyku ihtiyacı."""
    age = age_before + 1
    stage = life_stage(age)
    retired = age >= RETIREMENT_AGE
    deltas: dict[str, float] = {}
    notes = [f"{age} yaşına girdi ({stage})."]
    if retired and age_before < RETIREMENT_AGE:
        notes.append("Emekli oldu.")

    for key, step in TRAIT_DRIFT_PER_BIRTHDAY.items():
        used = float(drift_so_far.get(key, 0.0))
        room = TRAIT_DRIFT_LIFETIME_CAP - abs(used)
        if room <= 0:
            continue
        d = max(-room, min(room, step))
        # İşaret korunur: negatif step negatif birikir
        if step < 0:
            d = -min(room, abs(step))
        else:
            d = min(room, step)
        new_v = max(0.0, min(1.0, float(traits.get(key, 0.5)) + d))
        deltas[key] = round(new_v - float(traits.get(key, 0.5)), 4)

    # Uyku ihtiyacı yaşla hafif azalır (yılda ~2 dk, taban 360'ın altına inmez)
    sleep_delta = -2 if sleep_need > 360 else 0
    if age >= 65:
        notes.append("Uyku daha bölük; dinlenme baskısı artabilir.")
    return BirthdayResult(age=age, stage=stage, retired=retired, trait_deltas=deltas,
                          sleep_need_delta=sleep_delta, notes=notes)


def sleep_need_for_age(base_need: int, age: int) -> int:
    """Doğumdaki ihtiyaca göre yaş düzeltmesi (her yıl −2 dk, taban 360)."""
    years_over_20 = max(0, age - 20)
    return max(360, int(base_need - years_over_20 * 2))


def immunity_cap(age: int) -> int:
    if age < IMMUNITY_SOFT_AGE:
        return 100
    # 55'te 90, 75'te 70
    return int(max(60, 100 - (age - IMMUNITY_SOFT_AGE)))


def daily_health_cost(age: int) -> int:
    if age < HEALTH_COST_AGE:
        return 0
    # 55+ : 40/gün, 65+ : 80/gün
    return 80 if age >= RETIREMENT_AGE else 40


def pension_daily(work_drive: float, hourly_min: int = 400, hourly_max: int = 700) -> int:
    """L3 öncesi stub: ortalama saatlik × 4 sa × %50 × work_drive."""
    mid = (hourly_min + hourly_max) / 2.0
    return int(round(mid * 4.0 * 0.5 * max(0.35, min(1.0, work_drive))))


def natural_death_probability(age: int, health: float, sleep_debt_min: float) -> float:
    """Günlük ölüm olasılığı (0..1). 70 altında 0."""
    if age < NATURAL_DEATH_AGE:
        return 0.0
    yearly = GOMPERtz_BASE_YEARLY * (2.0 ** ((age - NATURAL_DEATH_AGE) / GOMPERtz_DOUBLE_YEARS))
    daily = yearly / float(AGE_DAYS_PER_YEAR)
    # Sağlık ve uyku borcu çarpanı
    health_mult = 1.0 + max(0.0, (40.0 - health) / 40.0)  # sağlık <40 ise artar
    debt_mult = 1.0 + min(1.0, max(0.0, sleep_debt_min) / 1200.0)
    return max(0.0, min(0.35, daily * health_mult * debt_mult))


def roll_natural_death(age: int, health: float, sleep_debt_min: float, rng: random.Random) -> bool:
    p = natural_death_probability(age, health, sleep_debt_min)
    return p > 0 and rng.random() < p


def chronotype_age_bias(age: int) -> float:
    """Guidance için: yaş arttıkça uyanış erken (negatif chronotype kayması)."""
    return -min(0.35, max(0.0, (age - 30) * 0.008))
