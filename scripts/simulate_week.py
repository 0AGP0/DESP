#!/usr/bin/env python3
"""DESP life_director birebir-yakin hizlandirilmis simülasyon (1 hafta).

Kaynak: src/life_director.cpp (skor, sure, decay, efekt, etiket).
Baslangic: hub mirror (Ada) veya --fresh.

  python3 scripts/simulate_week.py
  python3 scripts/simulate_week.py --days 7 --agent ag_31f8ceae
  python3 scripts/simulate_week.py --days 7 --fresh --seed 1
  python3 scripts/simulate_week.py --verbose   # her aksiyon
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
HUB_DB = ROOT / "hub" / "data" / "hub.db"
sys.path.insert(0, str(ROOT / "hub"))

# --- firmware enum sirasi (life_director.h) ---
A = [
    "sleep",
    "rest",
    "work",
    "eat",
    "order_food",
    "shop",
    "surf",
    "pay_rent",
    "gamble",
    "invest",
    "pet_feed",
    "pet_pet",
    "pace",
    "read",
    "browse_profiles",
    "chat_dm",
    "lobby",
    "struggle",
    "end_life",
]

REST_FLAVOR = [
    "telefonda geziyor",
    "dizi izliyor",
    "muzik dinliyor",
    "uzanip dinleniyor",  # yatak LieBed
    "pencereden bakiyor",
    "bos bos oturuyor",
    "yerde uzaniyor",
]
WORK_LABEL = [
    "is yapiyor",
    "mail bakiyor",
    "freelance is",
    "rapor yaziyor",
    "toplantida",
    "kod yaziyor",
]
PACE_LABEL = [
    "odada dolasiyor",
    "kapiya bakiyor",
    "pencereden bakiyor",
    "dolaba bakiyor",
    "oturup dusunuyor",
    "pet'e ugradi",
]
# firmware offline fallback pool
SURF_POOL = [
    "ucuz ramen ariyor",
    "ikinci el bakiyor",
    "kedi videosu izliyor",
    "borsa meme bakiyor",
    "gece forumunda",
    "ev dekor bakiyor",
    "is ilani ariyor",
    "absurt urun bakiyor",
]
SHOP_NAMES = [
    "at eyeri",
    "retro konsol",
    "neon tabela",
    "seramik kupa",
    "mekanik klavye",
    "poster set",
    "akvaryum tasi",
    "vinyl",
]
SHOP_PRICES = [8500, 4200, 1800, 350, 2200, 600, 400, 1500]
PET_KIND = ["cat", "dog", "fish", "rabbit"]
PET_KIND_TR = ["kedi", "kopek", "balik", "tavsan"]
PET_NAMES = ["Mirmir", "Pati", "Balik", "Pamuk"]
PET_PRICE = 2500
TICK_MIN = 10  # decayNeeds: her 10 dk 1 tick (Sims motor)


def clampu8(v: int) -> int:
    return max(0, min(100, v))


def urgency_need(v: int) -> float:
    x = (100.0 - v) / 100.0
    return x * x


def is_night(t: datetime) -> bool:
    return t.hour >= 22 or t.hour < 7


@dataclass
class State:
    name: str = "Ada"
    agent_id: str = ""
    alive: bool = True
    money: int = 12000
    invested: int = 0
    hunger: int = 72
    energy: int = 70
    social: int = 55
    stimulation: int = 60
    mood: int = 65
    mood_target: int = 60
    lazy: float = 0.5
    social_p: float = 0.5
    spender: float = 0.5
    risk: float = 0.5
    chronotype: float = 0.5
    metabolism: float = 1.0
    hours_awake: float = 3.0
    pantry: int = 1
    pet: bool = False
    pet_kind: int = 0
    pet_name: str = ""
    pet_fed: bool = True
    action: str = "rest"
    label: str = "bos bos oturuyor"
    recent: list[str] = field(default_factory=list)
    inventory: list[str] = field(default_factory=list)
    food_eta: Optional[datetime] = None
    eat_delivery: bool = False
    rent_due: Optional[datetime] = None
    last_rent_pen_day: Optional[object] = None
    surf_line: str = ""
    rest_flavor: int = 0
    hunger_acc: float = 0.0
    energy_acc: float = 0.0
    social_acc: float = 0.0
    stim_acc: float = 0.0


def load_hub_agent(agent_id: Optional[str]) -> State:
    if not HUB_DB.exists():
        raise SystemExit(f"hub db yok: {HUB_DB}")
    conn = sqlite3.connect(HUB_DB)
    conn.row_factory = sqlite3.Row
    if agent_id:
        row = conn.execute("SELECT * FROM agents WHERE agent_id=?", (agent_id,)).fetchone()
    else:
        # gercek cihaz: Ada (Smoke test degil)
        row = conn.execute(
            "SELECT * FROM agents WHERE agent_id!='ag_d4a0d7c971' ORDER BY last_seen_ms DESC"
        ).fetchone()
        if not row:
            row = conn.execute("SELECT * FROM agents ORDER BY last_seen_ms DESC").fetchone()
    conn.close()
    if not row:
        raise SystemExit("hub'da agent yok")
    m = json.loads(row["mirror_json"] or "{}")
    needs = m.get("needs") or {}
    pers = m.get("personality") or {}
    pet = m.get("pet")
    st = State(
        name=m.get("name") or row["name"],
        agent_id=row["agent_id"],
        alive=bool(m.get("alive", True)),
        money=int(m.get("money", 12000)),
        invested=int(m.get("invested", 0)),
        hunger=int(needs.get("hunger", 72)),
        energy=int(needs.get("energy", 70)),
        social=int(needs.get("social", 55)),
        stimulation=int(needs.get("stimulation", 60)),
        mood=int(needs.get("mood", 65)),
        lazy=float(pers.get("lazy", 0.5)),
        social_p=float(pers.get("social", 0.5)),
        spender=float(pers.get("spender", 0.5)),
        risk=float(pers.get("risk", 0.5)),
        chronotype=float(pers.get("chronotype", 0.5)),
        metabolism=float(pers.get("metabolism", 1.0)),
        hours_awake=float(m.get("hours_awake", 3.0)),
        pantry=int(m.get("pantry", 1)),
        mood_target=int(needs.get("mood_target", needs.get("mood", 65))),
        action=m.get("action") or "rest",
        label=m.get("action_label") or "dinleniyor",
        surf_line=m.get("surf_line") or "",
    )
    if isinstance(pet, dict) and pet.get("kind"):
        st.pet = True
        kind = pet.get("kind")
        if isinstance(kind, str):
            st.pet_kind = PET_KIND.index(kind) if kind in PET_KIND else 0
        else:
            st.pet_kind = int(kind) % 4
        st.pet_name = pet.get("name") or PET_NAMES[st.pet_kind]
        st.pet_fed = bool(pet.get("fed_today", True))
    # rent_due_at_ms cihaz millis — simde "yakin/gecikmis" varsay
    # negatif para + struggle → kira baskisi: 6 saat icinde due
    st.rent_due = datetime.now() + timedelta(hours=6)
    return st


def hub_ideas(hub: str) -> tuple[str, tuple[str, int]]:
    try:
        with urllib.request.urlopen(f"{hub.rstrip('/')}/ideas", timeout=2) as r:
            data = json.loads(r.read().decode())
        line = (data.get("surf") or {}).get("line") or random.choice(SURF_POOL)
        shop = data.get("shop") or {}
        name = shop.get("name") or random.choice(SHOP_NAMES)
        price = int(shop.get("price") or 500)
        return line, (name, price)
    except Exception:
        try:
            from app import ideas

            s = ideas.generate_surf()["line"]
            sh = ideas.generate_shop()
            return s, (sh["name"], int(sh["price"]))
        except Exception:
            return random.choice(SURF_POOL), (
                random.choice(SHOP_NAMES),
                random.choice(SHOP_PRICES),
            )


def commitment_dur_min(action: str, rng: random.Random, hunger: int = 100) -> int:
    # commitmentDurSec / 60 — v3 Faz A bantlari (firmware birebir)
    if action == "sleep":
        return (6 + rng.randint(0, 3)) * 60  # 6-9 saat
    if action in ("work", "struggle"):
        mins = 90 + rng.randint(0, 90)  # 90-180 dk
        if hunger < 20 and mins > 50:
            mins = 35 + rng.randint(0, 19)
        return mins
    if action == "shop":
        return 8 + rng.randint(0, 17)  # satin alma kisa; bakinma da kisaldi
    if action in ("rest", "read", "surf", "lobby", "invest"):
        return 20 + rng.randint(0, 35)  # 20-55 dk
    if action in ("eat", "order_food", "gamble", "browse_profiles"):
        return 8 + rng.randint(0, 17)  # 8-25 dk
    if action in ("chat_dm", "pace", "pet_pet", "pet_feed", "pay_rent"):
        return 3 + rng.randint(0, 9)  # 3-12 dk
    if action == "end_life":
        return 60
    return 20 + rng.randint(0, 25)


def money_urgency(st: State) -> float:
    if st.money >= 6000:
        return 0.05
    if st.money >= 0:
        return 0.25 + (6000 - st.money) * 0.00008
    if st.money >= -4000:
        return 0.7 + (-st.money) * 0.00005
    return 1.2 + (-st.money - 4000) * 0.00004


def recompute_mood_target(st: State) -> None:
    t = 42.0
    t += st.hunger * 0.12
    t += st.energy * 0.12
    t += st.social * 0.08
    t += st.stimulation * 0.08
    if st.money < 0:
        t -= 12.0
    if st.money < -4000:
        t -= 10.0
    if st.money > 15000:
        t += 4.0
    if st.pet and not st.pet_fed:
        t -= 8.0
    if st.pet and st.pet_fed:
        t += 3.0
    if st.hours_awake > 18.0:
        t -= 6.0
    if st.hunger < 8:
        t -= 22.0
    elif st.hunger < 18:
        t -= 10.0
    st.mood_target = clampu8(int(t))


def score_action(st: State, action: str, t: datetime) -> float:
    if not st.alive and action != "end_life":
        return -1e9
    if st.alive and action == "end_life":
        if st.money > -9000 or st.mood > 8 or st.mood_target > 18:
            return -1e9

    recent = st.recent.count(action)
    if action in ("browse_profiles", "chat_dm", "lobby"):
        recent = (
            st.recent.count("browse_profiles")
            + st.recent.count("chat_dm")
            + st.recent.count("lobby")
        )
    pen = 1.0 / (1.0 + recent * (3.0 if action == "pace" else 1.4))
    delivery_ready = st.food_eta is not None and t >= st.food_eta
    food_incoming = st.food_eta is not None and not delivery_ready
    chrono, lazy, social_p, spender, risk = (
        st.chronotype,
        st.lazy,
        st.social_p,
        st.spender,
        st.risk,
    )
    sleep_thresh = 11.0 + chrono * 10.0  # v3 Faz C

    def trait_mul(t: float, lo: float, hi: float) -> float:
        return lo + t * (hi - lo)

    ah = ae = aso = ast = am = amo = 0.0
    bias = 1.0
    soft_want = True

    if action == "sleep":
        ae = 2.2
        soft_want = False
        bias *= trait_mul(lazy, 0.75, 2.1)
        if st.hours_awake > sleep_thresh:
            ae += 1.4 + (st.hours_awake - sleep_thresh) * 0.35
        elif st.hours_awake < 8.0 and st.energy > 35:
            bias *= 0.10
        elif st.energy > 55:
            bias *= 0.22
        if chrono > 0.65 and st.hours_awake < sleep_thresh - 2.0:
            bias *= 0.35
        if chrono < 0.35 and st.hours_awake > 14.0:
            bias *= 1.55
        if st.hunger < 22 and st.energy > 28:
            bias *= 0.12
        if st.hunger < 16 and st.energy > 22 and not delivery_ready:
            bias *= 0.05
        if st.hunger < 12 and st.energy > 18:
            return -1e9
        if food_incoming or delivery_ready:
            return -1e9
    elif action == "rest":
        ae = 1.1
        ast = 0.35
        bias *= trait_mul(lazy, 0.45, 2.0)
        if chrono > 0.6:
            bias *= 1.25
    elif action == "work":
        am = 1.85
        ast = 0.35
        ae = -0.25
        soft_want = False
        bias *= trait_mul(lazy, 1.65, 0.22)
        if chrono < 0.4 and 2.0 <= st.hours_awake <= 12.0:
            bias *= 1.35
        if chrono > 0.7 and st.hours_awake < 6.0:
            bias *= 0.55
        if st.hunger < 10:
            bias *= 0.06
        elif st.hunger < 16 and st.pantry == 0 and not delivery_ready:
            if st.money < 150:
                bias *= 1.2
            else:
                bias *= 0.12
        if food_incoming:
            return -1e9
    elif action == "struggle":
        if st.money > -800:
            return -1e9
        if food_incoming:
            return -1e9
        am = 2.0
        soft_want = False
        bias = 1.3 * trait_mul(lazy, 1.2, 0.7)
    elif action == "order_food":
        if delivery_ready or food_incoming or st.pantry > 0:
            return -1e9
        if st.money < 300:
            return -1e9
        ah = 1.7
        soft_want = False
        bias *= trait_mul(spender, 0.75, 1.55)
        if st.hunger < 18:
            bias *= 2.4
    elif action == "eat":
        if food_incoming:
            return -1e9
        if delivery_ready:
            ah = 2.8
            soft_want = False
            bias = 2.4
        elif st.pantry > 0:
            ah = 2.2
            soft_want = False
            if st.hunger < 18:
                bias *= 2.2
        elif st.hunger < 55:
            ah = 1.8
            soft_want = False
            if st.money < 40:
                bias *= 0.55
            if st.hunger < 12:
                bias *= 2.6
            if st.hunger < 10:
                bias *= 2.0
        else:
            return -1e9
    elif action == "shop":
        if st.money < 400:
            return -1e9
        ast = 0.9
        amo = 0.4
        bias *= trait_mul(spender, 0.18, 2.4)
        if not st.pet and st.money >= PET_PRICE:
            bias *= 1.35
        if st.money < 1200:
            bias *= 0.22
    elif action == "surf":
        ast = 1.6
        bias *= trait_mul(lazy, 0.65, 1.7)
        if chrono > 0.6:
            bias *= 1.3
    elif action == "pay_rent":
        if st.rent_due and t < st.rent_due:
            return -1e9
        if st.money < 5000:
            return -1e9
        am = 0.3
        amo = 1.4
        soft_want = False
        bias = 1.5
    elif action == "gamble":
        if st.money < 100:
            return -1e9
        amo = 0.3
        ast = 0.7
        bias *= trait_mul(risk, 0.12, 2.6)
        if st.money < 400:
            bias *= 0.12
    elif action == "invest":
        if st.money < 200:
            return -1e9
        am = 0.5
        bias *= trait_mul(spender, 1.7, 0.28)
        bias *= trait_mul(risk, 0.7, 1.35)
        if st.money < 1800:
            bias *= 0.25
    elif action == "pet_feed":
        if not st.pet or st.pet_fed:
            return -1e9
        amo = 1.3
        soft_want = False
    elif action == "pet_pet":
        if not st.pet:
            return -1e9
        amo = 1.0
        aso = 0.4
        bias *= trait_mul(social_p, 0.7, 1.4)
    elif action == "pace":
        ast = 0.35
        bias = 0.35 * trait_mul(lazy, 0.8, 1.3)
    elif action == "read":
        ast = 1.1
        bias *= trait_mul(lazy, 1.45, 0.4)
    elif action in ("browse_profiles", "chat_dm", "lobby"):
        aso = 1.8
        bias *= trait_mul(social_p, 0.15, 2.5)
    elif action == "end_life":
        if st.money < -9000 and st.mood < 8 and st.mood_target <= 18:
            return 0.85 * pen
        return -1e9
    else:
        return 0.05 * pen

    score = (
        ah * urgency_need(st.hunger)
        + ae * urgency_need(st.energy)
        + aso * urgency_need(st.social)
        + ast * urgency_need(st.stimulation)
        + am * money_urgency(st)
        + amo * urgency_need(st.mood)
    )
    score = max(score, 0.02) * bias
    critical = st.hunger < 22 or st.energy < 18
    if critical and soft_want:
        if st.hunger < 10:
            if food_incoming and action in ("rest", "pace"):
                score *= 0.8
            else:
                return -1e9
        else:
            score *= 0.04 if st.hunger < 12 else 0.12
    if not critical and st.hunger > 60 and st.energy > 55:
        if action in (
            "surf",
            "shop",
            "read",
            "browse_profiles",
            "chat_dm",
            "lobby",
            "pace",
        ):
            score *= 1.35
    return score * pen


def pick_action(st: State, t: datetime, rng: random.Random) -> str:
    weights = []
    best_a, best_s = "rest", -1e30
    for a in A:
        sc = score_action(st, a, t)
        if sc < -1e8:
            weights.append(0.0)
            continue
        w = math.exp(sc * 1.3)
        weights.append(w)
        if sc > best_s:
            best_s, best_a = sc, a
    total = sum(weights)
    if total <= 0:
        return "rest"
    r = rng.random() * total
    acc = 0.0
    for a, w in zip(A, weights):
        acc += w
        if r <= acc and w > 0:
            return a
    return best_a


def decay_needs(st: State, minutes: int) -> None:
    # firmware: 10 dk tick + hoursAwake + mood chase
    if st.action == "sleep":
        st.hours_awake = 0.0
    else:
        st.hours_awake += minutes / 60.0

    ticks = minutes // TICK_MIN
    rem = minutes % TICK_MIN
    # kalan dakikayi hours_awake'e ekledik; tick olmayan kisim icin ek is yok
    _ = rem
    meta = 0.55 + st.metabolism * 0.9
    for _ in range(ticks):
        if st.action == "eat":
            pass
        elif st.action == "sleep":
            st.hunger_acc += meta * 0.40
        else:
            st.hunger_acc += meta * 0.85
        while st.hunger_acc >= 1.0:
            st.hunger_acc -= 1.0
            st.hunger = clampu8(st.hunger - 1)

        if st.action == "sleep":
            st.energy_acc -= 2.4
        elif st.action == "rest":
            st.energy_acc -= 0.9
        elif st.action in ("work", "struggle"):
            st.energy_acc += 1.15 + st.lazy * 0.35
        else:
            st.energy_acc += 0.55 + st.lazy * 0.2
        while st.energy_acc >= 1.0:
            st.energy_acc -= 1.0
            st.energy = clampu8(st.energy - 1)
        while st.energy_acc <= -1.0:
            st.energy_acc += 1.0
            st.energy = clampu8(st.energy + 1)

        if st.action in ("chat_dm", "lobby", "browse_profiles"):
            st.social_acc -= 1.6
        else:
            st.social_acc += 0.45 + st.social_p * 0.25
        while st.social_acc >= 1.0:
            st.social_acc -= 1.0
            st.social = clampu8(st.social - 1)
        while st.social_acc <= -1.0:
            st.social_acc += 1.0
            st.social = clampu8(st.social + 1)

        if st.action in ("surf", "shop", "work", "read", "gamble"):
            st.stim_acc -= 1.2
        elif st.action == "sleep":
            st.stim_acc += 0.15
        elif st.action != "pace":
            st.stim_acc += 0.5
        while st.stim_acc >= 1.0:
            st.stim_acc -= 1.0
            st.stimulation = clampu8(st.stimulation - 1)
        while st.stim_acc <= -1.0:
            st.stim_acc += 1.0
            st.stimulation = clampu8(st.stimulation + 1)

        recompute_mood_target(st)
        if st.mood < st.mood_target:
            st.mood = clampu8(st.mood + 1)
        elif st.mood > st.mood_target:
            st.mood = clampu8(st.mood - 1)


def compose_label(st: State, action: str, rng: random.Random, t: datetime) -> str:
    if action == "sleep":
        return "uyuyor" if is_night(t) else "kestiriyor"
    if action == "rest":
        return REST_FLAVOR[st.rest_flavor % 7]
    if action == "work":
        return rng.choice(WORK_LABEL)
    if action == "struggle":
        return rng.choice(["is ariyor", "gecim derdi"])
    if action == "eat":
        return rng.choice(["yemek yiyor", "atistirma yapiyor"])
    if action == "order_food":
        return "yemek siparis"
    if action == "shop":
        return "online bakiniyor"
    if action == "surf":
        return st.surf_line or "internette geziyor"
    if action == "pay_rent":
        return "kira oduyor"
    if action == "gamble":
        return rng.choice(["bahis yapiyor", "sans oyununda"])
    if action == "invest":
        return rng.choice(["yatirim bakiyor", "borsa izliyor"])
    if action == "pet_feed":
        return f"{PET_KIND_TR[st.pet_kind]} mama veriyor"
    if action == "pet_pet":
        return f"{st.pet_name or PET_KIND_TR[st.pet_kind]} seviyor"
    if action == "pace":
        return rng.choice(PACE_LABEL)
    if action == "read":
        return rng.choice(["kitap okuyor", "dergi okuyor"])
    if action == "browse_profiles":
        return "profillere bakiyor"
    if action == "chat_dm":
        return rng.choice(["mesaj yaziyor", "dm atiyor"])
    if action == "lobby":
        return rng.choice(["komsu sohbeti", "lobide takiliyor"])
    if action == "end_life":
        return "hayat bitti"
    return action


def apply_start(
    st: State,
    action: str,
    t: datetime,
    rng: random.Random,
    shop: tuple[str, int],
    surf: str,
) -> str:
    """applyActionEffects — baslangic yan etkileri (maas HARIC; o end'de)."""
    note = ""
    st.action = action
    if action == "rest":
        st.rest_flavor = rng.randint(0, 6)
    if action == "surf":
        st.surf_line = surf
    if action == "order_food":
        cost = 120 + rng.randint(0, 179)
        if st.money < cost:
            note = "siparis yok para"
        else:
            st.money -= cost
            st.food_eta = t + timedelta(minutes=20 + rng.randint(0, 25))
            note = f"siparis -{cost}TL"
    elif action == "eat":
        delivery = st.eat_delivery or (st.food_eta is not None and t >= st.food_eta)
        if delivery:
            st.hunger = clampu8(st.hunger + 40)
            st.mood = clampu8(st.mood + 3)
            note = "yemek+40"
        elif st.pantry > 0:
            st.pantry -= 1
            st.hunger = clampu8(st.hunger + 32)
            note = "kiler+32"
        elif st.money >= 50:
            cost = 25 + rng.randint(0, 39)
            st.money -= cost
            st.hunger = clampu8(st.hunger + 22)
            note = f"snack+22 -{cost}"
        else:
            st.hunger = clampu8(st.hunger + 16)
            st.mood = clampu8(st.mood - 2)
            note = "kirinti+16"
        st.food_eta = None
        st.eat_delivery = False
    elif action == "shop":
        if not st.pet and st.money >= PET_PRICE and rng.randint(0, 99) < (
            20 + int(st.spender * 50)
        ):
            st.money -= PET_PRICE
            st.pet = True
            st.pet_kind = rng.randint(0, 3)
            st.pet_name = PET_NAMES[st.pet_kind]
            st.pet_fed = True
            st.mood = clampu8(st.mood + 12)
            note = f"pet:{st.pet_name}"
        else:
            name, price = shop
            if st.money >= price:
                if len(st.inventory) >= 8:
                    note = f"dolu {name}"
                else:
                    st.money -= price
                    st.inventory.append(name)
                    st.mood = clampu8(st.mood + 8)
                    note = f"aldi {name} {price}TL"
            else:
                note = f"bakti {name} {price}TL"
    elif action == "pay_rent":
        if st.money >= 5000:
            st.money -= 5000
            st.rent_due = t + timedelta(days=7)
            note = "kira -5000"
        else:
            note = "kira odemedi"
    elif action == "gamble":
        bet = 100 + rng.randint(0, 899)
        if st.money >= bet:
            st.money -= bet
            if rng.randint(0, 99) < 42:
                st.money += bet * 2
                st.mood = clampu8(st.mood + 5)
                note = f"kazandi +{bet}"
            else:
                st.mood = clampu8(st.mood - 4)
                note = f"kaybetti -{bet}"
    elif action == "invest":
        put = 200 + rng.randint(0, 799)
        if st.money >= put:
            st.money -= put
            st.invested += put
            note = f"yatirim {put}"
    elif action == "pet_feed":
        if st.money >= 50:
            st.money -= 50
            st.pet_fed = True
            note = "mama -50"
    elif action == "pet_pet":
        st.mood = clampu8(st.mood + 6)
        note = "sevgi +6"
    elif action in ("browse_profiles", "chat_dm", "lobby"):
        st.social = clampu8(st.social + 5)
        note = "sosyal+5"
    elif action == "end_life":
        st.alive = False
        note = "END"
    st.label = compose_label(st, action, rng, t)
    if action == "surf" and st.surf_line:
        st.label = st.surf_line
    if action == "shop" and note.startswith("aldi"):
        st.label = f"aldi: {note.split(' ', 1)[1].rsplit(' ', 1)[0]}"
    elif action == "shop" and note.startswith("bakti"):
        st.label = f"bakiyor: {note.split(' ', 1)[1].rsplit(' ', 1)[0]}"
    elif action == "shop" and note.startswith("pet:"):
        st.label = f"aldi: {note.split(':', 1)[1]}"
    return note


def on_commitment_end(st: State, action: str, t: datetime, rng: random.Random) -> str:
    """onCommitmentEnd — maas / yatirim dalga / kira soft-fail (gunde 1)."""
    note = ""
    if action == "work":
        pay = 160 + rng.randint(0, 139)
        st.money += pay
        st.mood = clampu8(st.mood + 2)
        note = f"maas +{pay}"
    elif action == "struggle":
        pay = 90 + rng.randint(0, 109)
        st.money += pay
        st.mood = clampu8(st.mood + 1)
        note = f"ucret +{pay}"
    if st.invested > 0 and rng.randint(0, 19) == 0:
        delta = (rng.randint(0, 20) - 8) * (st.invested // 100)
        st.invested = max(0, st.invested + delta)
        note = (note + f" yatirimΔ{delta}").strip()
    if st.rent_due and t > st.rent_due + timedelta(hours=12):
        day = t.date()
        if st.last_rent_pen_day != day:
            st.last_rent_pen_day = day
            st.money -= 200
            st.mood = clampu8(st.mood - 3)
            recompute_mood_target(st)
            note = (note + " kiraHatirlat-200").strip()
    return note


def push_recent(st: State, action: str) -> None:
    st.recent.append(action)
    if len(st.recent) > 8:
        st.recent = st.recent[-8:]


def run(days: float, agent_id: Optional[str], fresh: bool, seed: Optional[int], hub: str, verbose: bool) -> None:
    rng = random.Random(seed)
    t0 = datetime.now().replace(second=0, microsecond=0)
    if fresh:
        st = State(
            name=rng.choice(["Ada", "Cem", "Elif", "Deniz", "Kaan", "Mert", "Sude", "Yas"]),
            lazy=rng.random(),
            social_p=rng.random(),
            spender=rng.random(),
            risk=rng.random(),
            chronotype=rng.random(),
            metabolism=0.5 + rng.random(),
            hours_awake=2.0 + rng.random() * 4,
            pantry=2,
            rent_due=t0 + timedelta(days=7),
        )
        src = "fresh"
    else:
        st = load_hub_agent(agent_id)
        src = f"hub:{st.agent_id}"

    recompute_mood_target(st)
    end = t0 + timedelta(days=days)
    t = t0
    # mevcut aksiyonu bitirip devam (hub'daki struggle ile basla)
    if st.action in A and st.action != "end_life":
        cur = st.action
    else:
        cur = "rest"
        st.rest_flavor = rng.randint(0, 6)
    st.label = compose_label(st, cur, rng, t)
    push_recent(st, cur)
    dur = commitment_dur_min(cur, rng, st.hunger)
    # baslangic aksiyonunun kalanini rastgele kisa tut (yeni commitment gibi)
    dur = min(dur, 60 + rng.randint(0, 60))

    print("=== DESP life_director WEEK SIM (Sims motor) ===")
    print(f"kaynak={src}  agent={st.name}  seed={seed}  {days} gun")
    print(
        f"baslangic: ₺{st.money} yat={st.invested} H{st.hunger} E{st.energy} "
        f"S{st.social} I{st.stimulation} M{st.mood}/{st.mood_target} "
        f"action={st.action}/{st.label}"
    )
    print(
        f"kisilik lazy={st.lazy:.2f} sosyal={st.social_p:.2f} spender={st.spender:.2f} "
        f"risk={st.risk:.2f} chrono={st.chronotype:.2f} meta={st.metabolism:.2f}"
    )
    if st.pet:
        print(f"pet={st.pet_name} ({PET_KIND_TR[st.pet_kind]}) fed={st.pet_fed}")
    print("-" * 78)

    events = 0
    day_stats: dict[str, dict] = {}
    log_lines: list[str] = []
    last_day = t.date()
    pending_start_note = ""

    def day_key(tt: datetime) -> str:
        return tt.strftime("%Y-%m-%d")

    while t < end and st.alive:
        if t.date() != last_day:
            st.pet_fed = False  # firmware: yeni takvim gunu
            last_day = t.date()

        surf, shop = hub_ideas(hub)

        t_end = min(t + timedelta(minutes=dur), end)
        mins = int((t_end - t).total_seconds() // 60)
        if mins < 1:
            break

        dk = day_key(t)
        day_stats.setdefault(dk, {"actions": [], "money0": st.money})

        decay_needs(st, mins)
        end_note = on_commitment_end(st, cur, t_end, rng)
        notes = " ".join(x for x in (pending_start_note, end_note) if x)
        pending_start_note = ""

        line = (
            f"{t.strftime('%m-%d %H:%M')}-{t_end.strftime('%H:%M')}  "
            f"{st.label:<28} [{cur:<14}] "
            f"{notes:<22} "
            f"₺{st.money:<7} H{st.hunger:3} E{st.energy:3} M{st.mood:3}"
        )
        log_lines.append(line)
        day_stats[dk]["actions"].append(cur)
        if verbose:
            print(line)

        events += 1
        t = t_end
        if t >= end:
            break

        nxt = pick_action(st, t, rng)
        if st.food_eta and t >= st.food_eta:
            nxt = "eat"
            st.eat_delivery = True

        pending_start_note = apply_start(st, nxt, t, rng, shop, surf)
        push_recent(st, nxt)
        cur = nxt
        dur = commitment_dur_min(cur, rng, st.hunger)
        day_stats[dk].setdefault("notes", []).append(f"{st.label}:{pending_start_note}")

        # end_life basladiysa bir sonraki turda islenip loglanir; alive=False ile cikar
        if nxt == "end_life":
            # kisa olum sahnesini hemen yaz
            t_die = min(t + timedelta(minutes=dur), end)
            decay_needs(st, int((t_die - t).total_seconds() // 60))
            line = (
                f"{t.strftime('%m-%d %H:%M')}-{t_die.strftime('%H:%M')}  "
                f"{'hayat bitti':<28} [end_life      ] "
                f"{'END':<22} "
                f"₺{st.money:<7} H{st.hunger:3} E{st.energy:3} M{st.mood:3}"
            )
            log_lines.append(line)
            day_stats[day_key(t)]["actions"].append("end_life")
            if verbose:
                print(line)
            events += 1
            t = t_die
            break

    # gunluk ozet
    print("\n=== GUNLUK OZET ===")
    from collections import Counter

    for dk, info in sorted(day_stats.items()):
        c = Counter(info["actions"])
        top = ", ".join(f"{k}×{v}" for k, v in c.most_common(5))
        print(f"{dk}  aksiyon={len(info['actions']):3}  top: {top}")

    if not verbose:
        print("\n=== ORNEK AKIS (ilk 20 + son 20) ===")
        show = log_lines[:20] + (["..."] if len(log_lines) > 40 else []) + log_lines[-20:]
        for L in show:
            print(L)

    print("-" * 78)
    print(
        f"SON: ₺{st.money} yat={st.invested} canli={st.alive} "
        f"H{st.hunger} E{st.energy} S{st.social} I{st.stimulation} "
        f"M{st.mood}/{st.mood_target} awake={st.hours_awake:.1f}h pantry={st.pantry}"
    )
    if st.pet:
        print(f"pet={st.pet_name} ({PET_KIND_TR[st.pet_kind]}) fed={st.pet_fed}")
    if st.inventory:
        print(f"yeni alimlar ({len(st.inventory)}): {', '.join(st.inventory[-12:])}")
    print(f"toplam commitment: {events}")
    all_a = Counter(a for info in day_stats.values() for a in info["actions"])
    print("hafta aksiyon dagilimi:")
    for k, v in all_a.most_common():
        print(f"  {k:16} {v}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=float, default=7.0)
    p.add_argument("--agent", default=None, help="hub agent_id (default: Ada/cihaz)")
    p.add_argument("--fresh", action="store_true", help="hub yerine sifirdan agent")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--hub", default="http://127.0.0.1:8080")
    p.add_argument("--verbose", "-v", action="store_true")
    args = p.parse_args()
    run(args.days, args.agent, args.fresh, args.seed, args.hub, args.verbose)


if __name__ == "__main__":
    main()
