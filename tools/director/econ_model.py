#!/usr/bin/env python3
"""L5 — Ekonomi sink'leri ve yavaş mood (§13.7).

Ürün kararları (3 Ara 2026):
- Enflasyon: gerçek takvim yılı başına +%3 (oyun yaşına bağlı değil).
- Gelir vergisi: günlük kazançta ilk 2500 %0, sonrası %12.
- Yatırım getirisi ortak piyasa rejimine (boğa/ayı 30–60 gün) bağlı; çekimde kâr vergisi %10.
- Lüks: spending_drive × servet → fazlanın %10–25'i otomatik akar.
- life_satisfaction: 30g EMA (mood + hedef + sosyal) → mood_target kayması.
- Hedonik uyum: aynı düşünce id ×0,8; evcil bonus 30g'de %40'a iner, bakımla yenilenir.
- Eşya aşınması: ürün dışı, bilinçli iptal (v1 kapsamı değil).
"""
from __future__ import annotations

import hashlib
import random
from datetime import date
from typing import Any

WEEKLY_RENT = 2000
INFLATION_YEARLY = 0.03
TAX_FREE_DAILY = 2500
TAX_RATE = 0.12
WITHDRAW_GAIN_TAX = 0.10

MARKET_LEN_RANGE = (30, 60)
BULL_DAILY = (0.0004, 0.0018)   # yumuşak pozitif
BEAR_DAILY = (-0.0018, -0.0003)
MARKET_NOISE = 0.0008           # kişiye özel küçük sapma tavanı

LUXURY_SURPLUS_MIN = 800
LUXURY_RATE_MIN = 0.10
LUXURY_RATE_MAX = 0.25
LUXURY_WEALTH_REF = 50000

# Sürdürülebilirlik: büyük portföy nakit lüksünden kaçamamalı (§13.7 yumuşak kapı)
PORTFOLIO_FEE_FREE = 18000          # bu altına ücret yok
PORTFOLIO_FEE_DAILY = 0.00035       # fazlaya ~%12,8/yıl yönetim
PORTFOLIO_DEPOSIT_SOFT_CAP = 80000   # büyüdükçe yatırma oranı düşer
PORTFOLIO_DEPOSIT_STOP = 140000      # bu üstüne yeni yatırma yok
ASSET_LUXURY_WEALTH_MIN = 50000
ASSET_LUXURY_INVEST_MIN = 12000

SATISFACTION_ALPHA = 2.0 / (30.0 + 1.0)  # 30 günlük EMA
SATISFACTION_MOOD_W = 0.45
SATISFACTION_GOAL_W = 0.30
SATISFACTION_SOCIAL_W = 0.25
MOOD_FROM_SATISFACTION = 0.3

HEDONIC_DECAY = 0.8
PET_JOY_FLOOR = 0.40
PET_JOY_DAYS = 30.0


def _rng(seed: str) -> random.Random:
    h = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(h)


def years_since(epoch_day: str, day: str) -> float:
    try:
        d0 = date.fromisoformat(epoch_day)
        d1 = date.fromisoformat(day)
    except Exception:
        return 0.0
    return max(0.0, (d1 - d0).days / 365.0)


def inflation_factor(epoch_day: str, day: str) -> float:
    """Gerçek yıl başına +%3 (sürekli)."""
    return (1.0 + INFLATION_YEARLY) ** years_since(epoch_day, day)


def inflate(base: int | float, epoch_day: str, day: str) -> int:
    return int(round(float(base) * inflation_factor(epoch_day, day)))


def income_tax(gross: int) -> int:
    """Kademeli: ilk TAX_FREE_DAILY %0, üzeri TAX_RATE."""
    if gross <= 0:
        return 0
    taxable = max(0, int(gross) - TAX_FREE_DAILY)
    return int(round(taxable * TAX_RATE))


def net_after_tax(gross: int) -> tuple[int, int]:
    tax = income_tax(gross)
    return int(gross) - tax, tax


def empty_economy(epoch_day: str = "") -> dict[str, Any]:
    return {
        "epoch_day": epoch_day or "",
        "market_day": None,
        "market": {
            "regime": "bull",
            "days_left": 45,
            "last_pct": 0.0,
        },
        "event_pct_boost": None,  # L6: tek seferlik piyasa olayı (advance sonrası pop)
    }


def ensure_economy(raw: dict | None, day: str = "") -> dict[str, Any]:
    eco = empty_economy(day)
    if isinstance(raw, dict):
        eco.update({k: raw[k] for k in eco.keys() if k in raw})
        if isinstance(raw.get("market"), dict):
            eco["market"] = {**eco["market"], **raw["market"]}
    if not eco.get("epoch_day") and day:
        eco["epoch_day"] = day
    return eco


def advance_market(eco: dict, day: str) -> float:
    """Günde bir: rejim sayacı, gerekirse flip; günlük piyasa getirisini döner."""
    if eco.get("market_day") == day:
        return float((eco.get("market") or {}).get("last_pct") or 0.0)
    if not eco.get("epoch_day"):
        eco["epoch_day"] = day
    m = eco.setdefault("market", {"regime": "bull", "days_left": 45, "last_pct": 0.0})
    rng = _rng(f"{eco.get('epoch_day')}|market|{day}")
    left = int(m.get("days_left", 0)) - 1
    if left <= 0:
        m["regime"] = "bear" if m.get("regime") == "bull" else "bull"
        left = rng.randint(*MARKET_LEN_RANGE)
    m["days_left"] = left
    lo, hi = BULL_DAILY if m.get("regime") == "bull" else BEAR_DAILY
    pct = rng.uniform(lo, hi)
    # Nadir şok
    if rng.random() < 0.03:
        pct += rng.uniform(-0.04, 0.04)
    m["last_pct"] = pct
    eco["market_day"] = day
    eco["market"] = m
    return pct


def portfolio_daily_return(market_pct: float, risk_tolerance: float, agent_id: str, day: str) -> float:
    """Ortak rejim + kişilikle sınırlı gürültü."""
    noise = _rng(f"{day}|{agent_id}|port").uniform(-MARKET_NOISE, MARKET_NOISE)
    mult = 0.75 + 0.50 * max(0.0, min(1.0, risk_tolerance))
    return market_pct * mult + noise


def withdraw_with_gain_tax(invested: int, basis: int, amount: int) -> dict[str, int]:
    """Çekim: kârın %10'u vergi. Döner: withdrawn, tax, new_invested, new_basis, to_money."""
    amount = max(0, min(int(invested), int(amount)))
    if amount <= 0 or invested <= 0:
        return {"withdrawn": 0, "tax": 0, "new_invested": invested, "new_basis": basis, "to_money": 0}
    share = amount / float(invested)
    basis_out = int(round(basis * share))
    profit = max(0, amount - basis_out)
    tax = int(round(profit * WITHDRAW_GAIN_TAX))
    return {
        "withdrawn": amount,
        "tax": tax,
        "new_invested": invested - amount,
        "new_basis": max(0, basis - basis_out),
        "to_money": amount - tax,
    }


def luxury_skim(money: int, debt: int, rent_amount: int, spending_drive: float, wealth: int) -> int:
    """Fazlanın %10–25'i otomatik lüks (borç varken 0)."""
    if debt > 0:
        return 0
    reserve = int(rent_amount) + 2000
    surplus = int(money) - reserve
    if surplus < LUXURY_SURPLUS_MIN:
        return 0
    drive = max(0.0, min(1.0, spending_drive))
    wealth_f = min(1.0, max(0.0, wealth) / float(LUXURY_WEALTH_REF))
    rate = LUXURY_RATE_MIN + (LUXURY_RATE_MAX - LUXURY_RATE_MIN) * drive * (0.35 + 0.65 * wealth_f)
    # düşük harcama dürtüsünde nadiren
    if drive < 0.35:
        rate *= 0.4
    skim = int(round(surplus * rate))
    return max(0, min(surplus - 200, skim))


def portfolio_mgmt_fee(invested: int) -> int:
    """Büyük portföyde günlük yönetim ücreti (nakit lüksünden kaçışı keser)."""
    excess = max(0, int(invested) - PORTFOLIO_FEE_FREE)
    if excess <= 0:
        return 0
    return int(round(excess * PORTFOLIO_FEE_DAILY))


def deposit_scale(invested: int) -> float:
    """Portföy büyüdükçe yeni yatırma oranı düşer; tavan üstünde 0."""
    inv = max(0, int(invested))
    if inv >= PORTFOLIO_DEPOSIT_STOP:
        return 0.0
    if inv <= PORTFOLIO_DEPOSIT_SOFT_CAP // 2:
        return 1.0
    t = (inv - PORTFOLIO_DEPOSIT_SOFT_CAP // 2) / float(max(1, PORTFOLIO_DEPOSIT_STOP - PORTFOLIO_DEPOSIT_SOFT_CAP // 2))
    return max(0.0, 1.0 - t)


def asset_luxury_target(invested: int, wealth: int, spending_drive: float) -> int:
    """Nakit fazlası yok ama servet yüksekse portföyden çekilecek lüks tutarı."""
    if int(invested) < ASSET_LUXURY_INVEST_MIN or int(wealth) < ASSET_LUXURY_WEALTH_MIN:
        return 0
    drive = max(0.0, min(1.0, spending_drive))
    # düşük dürtüde de asgari yaşam maliyeti (servet kaçamasın)
    base = 180 + int(round(520 * max(0.3, drive)))
    pct = int(round(int(invested) * (0.00045 + 0.00055 * drive)))
    return max(0, min(int(invested) // 25, max(base, pct)))


def satisfaction_sample(mood: float, goal_progress: float, social: float) -> float:
    """0..100 anlık yaşam memnuniyeti örneği."""
    gp = max(0.0, min(100.0, float(goal_progress) * 100.0))
    return (
        SATISFACTION_MOOD_W * max(0.0, min(100.0, mood))
        + SATISFACTION_GOAL_W * gp
        + SATISFACTION_SOCIAL_W * max(0.0, min(100.0, social))
    )


def update_life_satisfaction(prev: float, sample: float) -> float:
    a = SATISFACTION_ALPHA
    return (1.0 - a) * float(prev) + a * float(sample)


def mood_target_with_satisfaction(thought_sum: float, life_satisfaction: float) -> float:
    """mood_target = 55 + düşünceler + (life_satisfaction − 50) × 0,3"""
    return 55.0 + float(thought_sum) + (float(life_satisfaction) - 50.0) * MOOD_FROM_SATISFACTION


def hedonic_delta(base_delta: int, prior_count: int) -> int:
    """Aynı kaynaklı tekrar: her seferinde ×0,8; sıfır dışı duygu asla 0'a donmaz (±1 taban)."""
    base = int(base_delta)
    if base == 0 or prior_count <= 0:
        return base
    factor = HEDONIC_DECAY ** int(prior_count)
    eff = int(round(base * factor))
    if eff == 0:
        return 1 if base > 0 else -1
    return eff


def pet_joy_mult(days_since_refresh: float) -> float:
    """30 günde %40'a iner; bakım yeniler (days=0 → 1.0)."""
    t = max(0.0, float(days_since_refresh)) / PET_JOY_DAYS
    return max(PET_JOY_FLOOR, 1.0 - (1.0 - PET_JOY_FLOOR) * min(1.0, t))
