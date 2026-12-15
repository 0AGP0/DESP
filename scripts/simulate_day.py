#!/usr/bin/env python3
"""DESP — ESKI 1 gunluk sim (v4 parity YOK).

DEPRECATED: tutarlilik / skor / Maslow icin `scripts/simulate_week.py`
veya `scripts/test_life_invariants.py` kullan. Bu dosya yalnizca kaba smoke.

Kullanim (legacy):
  python3 scripts/simulate_day.py --hours 24 --seed 42
"""

from __future__ import annotations

import argparse
import math
import random
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

# hub ideas (opsiyonel)
_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "hub"))

ACTIONS = [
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

REST_LABELS = [
    "telefonda geziyor",
    "dizi izliyor",
    "muzik dinliyor",
    "uzanip dinleniyor",
    "pencereden bakiyor",
    "bos bos oturuyor",
    "yerde uzaniyor",
]
WORK_LABELS = [
    "is yapiyor",
    "mail bakiyor",
    "freelance is",
    "rapor yaziyor",
    "toplantida",
    "kod yaziyor",
]
PACE_LABELS = [
    "odada dolasiyor",
    "kapiya bakiyor",
    "pencereden bakiyor",
    "dolaba bakiyor",
    "oturup dusunuyor",
    "pet'e ugradi",
]
PET_KINDS = ["kedi", "kopek", "balik", "tavsan"]
PET_NAMES = ["Mirmir", "Pati", "Balik", "Pamuk"]
PET_PRICE = 2500


@dataclass
class Needs:
    hunger: int = 72
    energy: int = 70
    social: int = 55
    stimulation: int = 60
    mood: int = 65


@dataclass
class Agent:
    name: str = "Ada"
    money: int = 12000
    invested: int = 0
    alive: bool = True
    needs: Needs = field(default_factory=Needs)
    lazy: float = 0.4
    social: float = 0.5
    spender: float = 0.45
    risk: float = 0.35
    pet: bool = False
    pet_kind: int = 0
    pet_name: str = ""
    pet_fed: bool = True
    rent_due: Optional[datetime] = None
    food_eta: Optional[datetime] = None
    recent: list[str] = field(default_factory=list)
    inventory: list[str] = field(default_factory=list)


def clamp(v: int, lo: int = 0, hi: int = 100) -> int:
    return max(lo, min(hi, v))


def need_pull(v: int, soft: int, hard: int) -> float:
    if v >= soft:
        return 0.05
    if v >= hard:
        return 0.35 + (soft - v) * 0.02
    return 1.2 + (hard - v) * 0.05


def is_night(t: datetime) -> bool:
    return t.hour >= 22 or t.hour < 7


def fetch_ideas(hub: str) -> tuple[Optional[str], Optional[tuple[str, int]]]:
    try:
        with urllib.request.urlopen(f"{hub.rstrip('/')}/ideas", timeout=3) as r:
            import json

            data = json.loads(r.read().decode())
        surf = (data.get("surf") or {}).get("line")
        shop = data.get("shop") or {}
        name, price = shop.get("name"), shop.get("price")
        shop_t = (name, int(price)) if name and price else None
        return surf, shop_t
    except (urllib.error.URLError, TimeoutError, ValueError, TypeError):
        return None, None


def local_surf() -> str:
    try:
        from app import ideas

        return ideas.generate_surf()["line"]
    except Exception:
        return random.choice(
            [
                "kedi videosu izliyor",
                "ucuz ramen ariyor",
                "is ilani ariyor",
                "gece forumunda",
            ]
        )


def local_shop() -> tuple[str, int]:
    try:
        from app import ideas

        s = ideas.generate_shop()
        return s["name"], int(s["price"])
    except Exception:
        return random.choice(["retro kupa", "neon lamba", "mekanik klavye"]), random.randint(
            200, 4000
        )


def duration_min(action: str, rng: random.Random) -> int:
    # v3 Faz A — life_director commitmentDurSec ile ayni bantlar
    if action == "sleep":
        return (6 + rng.randint(0, 3)) * 60
    if action in ("work", "struggle"):
        return 90 + rng.randint(0, 90)
    if action in ("rest", "read", "surf", "shop", "lobby", "invest"):
        return 20 + rng.randint(0, 35)
    if action in ("eat", "order_food", "gamble", "browse_profiles"):
        return 8 + rng.randint(0, 17)
    if action in ("chat_dm", "pace", "pet_pet", "pet_feed", "pay_rent"):
        return 3 + rng.randint(0, 9)
    if action == "end_life":
        return 60
    return 20 + rng.randint(0, 25)


def label_for(
    action: str,
    ag: Agent,
    rng: random.Random,
    surf_line: Optional[str],
    shop: Optional[tuple[str, int]],
) -> str:
    if action == "sleep":
        return "uyuyor" if is_night(datetime.now()) else "kestiriyor"
    if action == "rest":
        return rng.choice(REST_LABELS)
    if action == "work":
        return rng.choice(WORK_LABELS)
    if action == "struggle":
        return rng.choice(["is ariyor", "gecim derdi"])
    if action == "eat":
        return rng.choice(["yemek yiyor", "atistirma yapiyor"])
    if action == "order_food":
        return "yemek siparis"
    if action == "shop":
        if shop:
            return f"aliyor: {shop[0]}"
        return "online alisveris"
    if action == "surf":
        return surf_line or "internette geziyor"
    if action == "pay_rent":
        return "kira oduyor"
    if action == "gamble":
        return rng.choice(["bahis yapiyor", "sans oyununda"])
    if action == "invest":
        return rng.choice(["yatirim bakiyor", "borsa izliyor"])
    if action == "pet_feed":
        return f"{PET_KINDS[ag.pet_kind]} mama veriyor"
    if action == "pet_pet":
        return f"{ag.pet_name or PET_KINDS[ag.pet_kind]} seviyor"
    if action == "pace":
        return rng.choice(PACE_LABELS)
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


def score(action: str, ag: Agent, t: datetime) -> float:
    if not ag.alive and action != "end_life":
        return -1e9
    if ag.alive and action == "end_life":
        if ag.money > -5000 or ag.needs.mood > 20:
            return -1e9

    recent = ag.recent.count(action)
    pen = 1.0 / (1.0 + recent * 1.4)
    if action == "pace":
        pen = 1.0 / (1.0 + recent * 3.0)
    night = is_night(t)
    n = ag.needs
    sc = 0.1

    if action == "sleep":
        sc = need_pull(n.energy, 45, 20)
        if not night and n.energy > 25:
            sc *= 0.15
        if n.stimulation < 35:
            sc *= 0.4
        sc *= 1.0 + ag.lazy
    elif action == "rest":
        sc = need_pull(n.energy, 55, 35) * 0.8
        if night:
            sc *= 0.5
    elif action == "work":
        sc = 0.45 + (100 - n.stimulation) * 0.004
        if ag.money < 8000:
            sc += 0.5
        sc *= 1.2 - ag.lazy
    elif action == "struggle":
        if ag.money > -1000:
            return -1e9
        sc = 1.5
    elif action == "order_food":
        sc = need_pull(n.hunger, 50, 28)
        if ag.money < 200:
            sc *= 0.2
    elif action == "eat":
        if ag.food_eta is None or t < ag.food_eta:
            return -1e9
        sc = 2.0
    elif action == "shop":
        sc = 0.25 + ag.spender * 0.7
        if n.stimulation < 40:
            sc += 0.4
        if not ag.pet and ag.money >= PET_PRICE:
            sc += 0.35
        if ag.money < 1500:
            sc *= 0.3
    elif action == "surf":
        sc = need_pull(n.stimulation, 50, 30) * 0.9 + 0.2
    elif action == "pay_rent":
        if ag.rent_due and t < ag.rent_due:
            return -1e9
        sc = 1.4 if ag.money >= 5000 else 0.8
    elif action == "gamble":
        sc = 0.15 + ag.risk * 0.9
        if ag.money < 500:
            sc *= 0.2
    elif action == "invest":
        sc = 0.2 + (1.0 - ag.spender) * 0.4
        if ag.money < 2000:
            sc *= 0.3
    elif action == "pet_feed":
        if not ag.pet or ag.pet_fed:
            return -1e9
        sc = 1.1
    elif action == "pet_pet":
        if not ag.pet:
            return -1e9
        sc = 0.35 + (100 - n.mood) * 0.006
    elif action == "pace":
        sc = 0.18 if n.stimulation < 40 else 0.06
    elif action == "read":
        sc = 0.3 + (100 - n.stimulation) * 0.003
    elif action in ("browse_profiles", "chat_dm", "lobby"):
        sc = need_pull(n.social, 50, 30) * (0.6 + ag.social)
    elif action == "end_life":
        sc = 1.0 if ag.money < -5000 and n.mood < 20 else -1e9
    else:
        sc = 0.05
    return sc * pen


def pick_action(ag: Agent, t: datetime, rng: random.Random) -> str:
    weights = []
    for a in ACTIONS:
        sc = score(a, ag, t)
        if sc < -1e8:
            weights.append(0.0)
        else:
            weights.append(math.exp(sc * 1.3))
    total = sum(weights)
    if total <= 0:
        return "rest"
    r = rng.random() * total
    acc = 0.0
    for a, w in zip(ACTIONS, weights):
        acc += w
        if r <= acc and w > 0:
            return a
    return "rest"


def decay(ag: Agent, action: str, minutes: int) -> None:
    # firmware: her 5 gercek dk 1 tick → 1:1'de 5 oyun dk = 1 tick
    ticks = max(1, minutes // 5)
    n = ag.needs
    for _ in range(ticks):
        if action != "eat":
            n.hunger = clamp(n.hunger - 1)
        e_loss = 1
        if action in ("work", "struggle"):
            e_loss = 2
        if action == "sleep":
            e_loss = -2
        if action == "rest":
            e_loss = -1
        n.energy = clamp(n.energy - e_loss)
        if action in ("chat_dm", "lobby", "browse_profiles"):
            n.social = clamp(n.social + 2)
        else:
            n.social = clamp(n.social - 1)
        if action in ("surf", "shop", "work"):
            n.stimulation = clamp(n.stimulation + 1)
        elif action != "pace":
            n.stimulation = clamp(n.stimulation - 1)
        m = n.mood
        if ag.money < 0:
            m -= 1
        if ag.money < -3000:
            m -= 1
        if ag.pet and action == "pet_pet":
            m += 2
        if ag.pet and not ag.pet_fed:
            m -= 1
        if n.hunger < 25 or n.energy < 20:
            m -= 1
        n.mood = clamp(m)


def apply_effects(
    ag: Agent,
    action: str,
    t: datetime,
    rng: random.Random,
    shop: Optional[tuple[str, int]],
) -> str:
    note = ""
    if action == "order_food":
        cost = 120 + rng.randint(0, 179)
        ag.money -= cost
        ag.food_eta = t + timedelta(minutes=20 + rng.randint(0, 25))
        note = f"-{cost}TL yemek yolda"
    elif action == "eat":
        ag.needs.hunger = clamp(ag.needs.hunger + 35)
        ag.food_eta = None
        note = "tokluk+35"
    elif action == "work" or action == "struggle":
        pay = 80 + rng.randint(0, 119)
        ag.money += pay
        ag.needs.mood = clamp(ag.needs.mood + 2)
        note = f"+{pay}TL"
    elif action == "shop":
        if not ag.pet and ag.money >= PET_PRICE and rng.random() < 0.2 + ag.spender * 0.5:
            ag.money -= PET_PRICE
            ag.pet = True
            ag.pet_kind = rng.randint(0, 3)
            ag.pet_name = PET_NAMES[ag.pet_kind]
            ag.pet_fed = True
            ag.needs.mood = clamp(ag.needs.mood + 12)
            note = f"pet aldi: {ag.pet_name}"
        else:
            name, price = shop or local_shop()
            if ag.money >= price:
                ag.money -= price
                ag.inventory.append(name)
                ag.needs.mood = clamp(ag.needs.mood + 8)
                note = f"aldi {name} ({price}TL)"
            else:
                note = f"bakti {name} ({price}TL) - para yetmedi"
    elif action == "pay_rent":
        ag.money -= 5000
        ag.rent_due = t + timedelta(days=7)
        note = "-5000TL kira"
    elif action == "gamble":
        bet = 100 + rng.randint(0, 899)
        if ag.money >= bet:
            ag.money -= bet
            if rng.random() < 0.42:
                ag.money += bet * 2
                ag.needs.mood = clamp(ag.needs.mood + 5)
                note = f"kazandi +{bet}"
            else:
                ag.needs.mood = clamp(ag.needs.mood - 4)
                note = f"kaybetti -{bet}"
    elif action == "invest":
        put = 200 + rng.randint(0, 799)
        if ag.money >= put:
            ag.money -= put
            ag.invested += put
            note = f"yatirdi {put}TL"
    elif action == "pet_feed":
        if ag.money >= 50:
            ag.money -= 50
            ag.pet_fed = True
            note = "-50TL mama"
    elif action == "pet_pet":
        ag.needs.mood = clamp(ag.needs.mood + 6)
        note = "mood+6"
    elif action in ("browse_profiles", "chat_dm", "lobby"):
        ag.needs.social = clamp(ag.needs.social + 5)
        note = "sosyal+5"
    elif action == "end_life":
        ag.alive = False
        note = "bitti"
    return note


def simulate(
    hours: float,
    start: str,
    seed: Optional[int],
    hub: Optional[str],
    use_local_ideas: bool,
) -> None:
    rng = random.Random(seed)
    hh, mm = map(int, start.split(":"))
    t0 = datetime.now().replace(hour=hh, minute=mm, second=0, microsecond=0)
    ag = Agent(
        lazy=rng.random(),
        social=rng.random(),
        spender=rng.random(),
        risk=rng.random(),
        rent_due=t0 + timedelta(days=3),
    )
    # isim
    ag.name = rng.choice(["Ada", "Cem", "Elif", "Deniz", "Kaan", "Mert", "Sude", "Yas"])

    end = t0 + timedelta(hours=hours)
    t = t0
    events: list[tuple[datetime, datetime, str, str, str]] = []

    print(f"=== DESP 1-gun sim ===")
    print(
        f"agent={ag.name}  seed={seed}  {t0.strftime('%H:%M')} -> {end.strftime('%H:%M')} ({hours}h)"
    )
    print(
        f"kisilik lazy={ag.lazy:.2f} sosyal={ag.social:.2f} spender={ag.spender:.2f} risk={ag.risk:.2f}"
    )
    print(f"baslangic para={ag.money}TL  ihtiyac H{ag.needs.hunger} E{ag.needs.energy} S{ag.needs.social} I{ag.needs.stimulation} M{ag.needs.mood}")
    print("-" * 72)

    while t < end and ag.alive:
        # gun degince pet mama
        if events and events[-1][0].date() != t.date():
            ag.pet_fed = False

        action = pick_action(ag, t, rng)
        dur = duration_min(action, rng)
        # gun sinirini asmasin (son aksiyonu kisalt)
        left = int((end - t).total_seconds() // 60)
        if dur > left:
            dur = max(5, left)

        surf_line = None
        shop = None
        if action == "surf":
            if hub:
                surf_line, _ = fetch_ideas(hub)
            if not surf_line and use_local_ideas:
                surf_line = local_surf()
            if not surf_line:
                surf_line = local_surf()
        if action == "shop":
            if hub:
                _, shop = fetch_ideas(hub)
            if not shop and use_local_ideas:
                shop = local_shop()

        label = label_for(action, ag, rng, surf_line, shop)
        # sleep label geceye gore
        if action == "sleep":
            label = "uyuyor" if is_night(t) else "kestiriyor"

        note = apply_effects(ag, action, t, rng, shop)
        decay(ag, action, dur)

        ag.recent.append(action)
        if len(ag.recent) > 8:
            ag.recent.pop(0)

        t1 = t + timedelta(minutes=dur)
        events.append((t, t1, action, label, note))
        print(
            f"{t.strftime('%H:%M')}-{t1.strftime('%H:%M')}  {label:<28} "
            f"[{action:<14}] {note:<22} "
            f"₺{ag.money:<7} H{ag.needs.hunger:3} E{ag.needs.energy:3} M{ag.needs.mood:3}"
        )
        t = t1
        if action == "end_life":
            break

    print("-" * 72)
    # ozet
    from collections import Counter

    labels = Counter(e[3] for e in events)
    kinds = Counter(e[2] for e in events)
    total_min = sum(int((e[1] - e[0]).total_seconds() // 60) for e in events)
    print(f"ozet: {len(events)} aksiyon / {total_min} dk (~{total_min/60:.1f} saat)")
    print(f"son: para={ag.money}TL yatirim={ag.invested} canli={ag.alive}")
    print(
        f"ihtiyac: aclik={ag.needs.hunger} enerji={ag.needs.energy} sosyal={ag.needs.social} "
        f"ilgi={ag.needs.stimulation} ruh={ag.needs.mood}"
    )
    if ag.pet:
        print(f"pet: {ag.pet_name} ({PET_KINDS[ag.pet_kind]}) mama={'tok' if ag.pet_fed else 'ac'}")
    if ag.inventory:
        print(f"alisveris: {', '.join(ag.inventory)}")
    print("\nen sik kategoriler:")
    for k, c in kinds.most_common(8):
        print(f"  {k:16} x{c}")
    print("\nen sik etiketler:")
    for k, c in labels.most_common(10):
        print(f"  {k:28} x{c}")


def main() -> None:
    p = argparse.ArgumentParser(description="DESP 1 gun hizlandirilmis sim")
    p.add_argument("--hours", type=float, default=24.0, help="simule edilecek saat (default 24)")
    p.add_argument("--start", default="07:00", help="baslangic saati HH:MM")
    p.add_argument("--seed", type=int, default=None, help="tekrarlanabilir rastgelelik")
    p.add_argument("--hub", nargs="?", const="http://127.0.0.1:8080", default=None,
                   help="hub /ideas kullan (opsiyonel URL)")
    p.add_argument("--no-local-ideas", action="store_true", help="yerel ideas modulunu kullanma")
    args = p.parse_args()
    simulate(
        hours=args.hours,
        start=args.start,
        seed=args.seed,
        hub=args.hub,
        use_local_ideas=not args.no_local_ideas,
    )


if __name__ == "__main__":
    main()
