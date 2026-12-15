#!/usr/bin/env python3
"""DESP life motoru invariant testleri (L1-L4). Ihlalde exit 1."""
from __future__ import annotations

import random
import re
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import scripts.simulate_week as sw  # noqa: E402

FAILS: list[str] = []


def fail(msg: str) -> None:
    FAILS.append(msg)
    print(f"FAIL: {msg}")


def ok(msg: str) -> None:
    print(f"OK: {msg}")


# --- L1 static parity ---
def test_l1_static() -> None:
    fw = (ROOT / "src/life_director.cpp").read_text()
    sim = (ROOT / "scripts/simulate_week.py").read_text()
    view = (ROOT / "src/life_view.cpp").read_text()

    checks = [
        ("fw shop money gate", r"LifeAction::Shop:[\s\S]*?money < 400\) return -1e9", fw),
        ("sim shop money gate", r'action == "shop":[\s\S]*?money < 400', sim),
        ("fw gamble gate", r"LifeAction::Gamble:[\s\S]*?money < 100\) return -1e9", fw),
        ("sim gamble gate", r'action == "gamble":[\s\S]*?money < 100', sim),
        ("fw invest gate", r"LifeAction::Invest:[\s\S]*?money < 200\) return -1e9", fw),
        ("sim invest gate", r'action == "invest":[\s\S]*?money < 200', sim),
        ("fw foodIncoming", r"foodIncoming", fw),
        ("sim food_incoming", r"food_incoming", sim),
        ("fw hunger soft <10", r"needs\.hunger < 10", fw),
        ("sim hunger soft <10", r"hunger < 10", sim),
        ("fw snack/kirinti", r"money >= 50", fw),
        ("sim snack/kirinti", r"money >= 50", sim),
        ("fw shopCommitmentSec helper", r"shopCommitmentSec\s*\(", fw),
        ("fw catchUp uses shopCommitmentSec", r"catchUpWorld[\s\S]*?shopCommitmentSec", fw),
        ("fw OrderFood no startBoxDelivery", None, None),  # special
        ("fw PayRent bakiye", r"PayRent:[\s\S]*?money < 5000\) return -1e9", fw),
        ("fw foodIncoming work ban", r"foodIncoming\) return -1e9f", fw),
        ("sim food_incoming work ban", r"if food_incoming:\s*\n\s*return -1e9", sim),
        ("hud food not kargo for pending food", r"yemek yolda", view),
    ]
    for name, pat, src in checks:
        if name == "fw OrderFood no startBoxDelivery":
            # OrderFood block should not call startBoxDelivery
            m = re.search(
                r"case LifeAction::OrderFood:\s*\{([\s\S]*?)break;\s*\}", fw
            )
            if not m:
                fail("OrderFood case not found")
            elif "startBoxDelivery" in m.group(1):
                fail("OrderFood still calls startBoxDelivery")
            else:
                ok("OrderFood no startBoxDelivery")
            continue
        if not re.search(pat, src, re.S):
            fail(f"L1 missing: {name}")
        else:
            ok(f"L1 {name}")


# --- L2 score units ---
def base_state(**kw) -> sw.State:
    t0 = datetime(2026, 11, 10, 12, 0, 0)
    st = sw.State(
        name="Ada",
        money=kw.get("money", 5000),
        lazy=0.4,
        chronotype=0.3,
        metabolism=0.7,
        social_p=0.5,
        spender=0.4,
        risk=0.3,
        pantry=kw.get("pantry", 0),
        hours_awake=5,
        hunger=kw.get("hunger", 50),
        energy=kw.get("energy", 60),
        social=40,
        stimulation=50,
        mood=60,
        rent_due=t0 + timedelta(days=7),
        food_eta=kw.get("food_eta"),
    )
    sw.recompute_mood_target(st)
    return st


def test_l2_scores() -> None:
    t = datetime(2026, 11, 10, 12, 0, 0)
    eta = t + timedelta(minutes=30)

    st = base_state(hunger=5, money=5000, pantry=0, food_eta=eta)
    for a in ("eat", "order_food", "sleep"):
        sc = sw.score_action(st, a, t)
        if sc > -1e8:
            fail(f"L2 ac+eta: {a} should be banned, got {sc}")
        else:
            ok(f"L2 ac+eta ban {a}")
    for a in ("rest", "pace"):
        sc = sw.score_action(st, a, t)
        if sc < -1e8:
            fail(f"L2 ac+eta: {a} should be allowed, got {sc}")
        else:
            ok(f"L2 ac+eta allow {a}")
    sc_work = sw.score_action(st, "work", t)
    if sc_work > -1e8:
        fail(f"L2 ac+eta: work should be banned, got {sc_work}")
    else:
        ok("L2 ac+eta ban work")

    st2 = base_state(money=50, hunger=70)
    for a in ("shop", "gamble", "invest"):
        sc = sw.score_action(st2, a, t)
        if sc > -1e8:
            fail(f"L2 money50: {a} should be banned, got {sc}")
        else:
            ok(f"L2 money50 ban {a}")

    st3 = base_state(hunger=20, pantry=0, food_eta=t - timedelta(minutes=1))
    sc_eat = sw.score_action(st3, "eat", t)
    sc_rest = sw.score_action(st3, "rest", t)
    if sc_eat <= sc_rest:
        fail(f"L2 delivery_ready eat ({sc_eat}) should beat rest ({sc_rest})")
    else:
        ok("L2 delivery_ready eat dominates")

    # inventory-full shop: sim apply_start must not charge if we model full inv
    st4 = base_state(money=5000, hunger=70)
    st4.inventory = [f"x{i}" for i in range(8)]
    m0 = st4.money
    note = sw.apply_start(st4, "shop", t, random.Random(1), ("seramik kupa", 350), "forum")
    if len(st4.inventory) >= 8 and st4.money < m0 and "aldi" in note:
        # if still charges while full — fail (after fix should not)
        if len(st4.inventory) > 8:
            fail("L2 inventory grew past 8")
        # apply_start after fix should refuse or not charge when full
        if "dolu" not in note and "aldi" in note and len(st4.inventory) == 8:
            # bought replaced? or charged without add — check money
            fail(f"L2 inv-full shop charged without slot: {note} money {m0}->{st4.money}")
        else:
            ok(f"L2 inv-full shop: {note}")
    else:
        ok(f"L2 inv-full shop handled: {note} money {st4.money}")


# --- L3 sim matrix ---
def run_sim(hours: int, seed: int, money: int = 10000, **kw) -> Counter:
    rng = random.Random(seed)
    t0 = datetime(2026, 11, 10, 8, 0, 0)
    st = sw.State(
        name="Ada",
        money=money,
        lazy=kw.get("lazy", 0.45),
        chronotype=kw.get("chrono", 0.28),
        metabolism=0.74,
        social_p=0.5,
        spender=0.4,
        risk=0.35,
        pantry=2,
        hours_awake=2,
        hunger=75,
        energy=72,
        social=55,
        stimulation=58,
        mood=68,
        rent_due=t0 + timedelta(days=7),
    )
    sw.recompute_mood_target(st)
    t, end = t0, t0 + timedelta(hours=hours)
    cur, dur = "rest", 15
    viol = Counter()
    chat_streak = 0
    while t < end and st.alive:
        t_end = min(t + timedelta(minutes=dur), end)
        mins = max(1, int((t_end - t).total_seconds() // 60))
        sw.decay_needs(st, mins)
        sw.on_commitment_end(st, cur, t_end, rng)
        t = t_end
        if t >= end:
            break
        nxt = sw.pick_action(st, t, rng)
        if st.food_eta and t >= st.food_eta:
            nxt = "eat"
            st.eat_delivery = True
        if st.hunger < 10 and nxt in (
            "chat_dm",
            "lobby",
            "browse_profiles",
            "surf",
            "shop",
            "gamble",
            "invest",
            "read",
        ):
            viol["soft@H10"] += 1
        if nxt == "sleep" and st.food_eta and t < st.food_eta:
            viol["sleep_on_eta"] += 1
        if nxt == "order_food" and st.food_eta and t < st.food_eta:
            viol["dbl_order"] += 1
        if nxt == "eat" and st.food_eta and t < st.food_eta:
            viol["eat_incoming"] += 1
        if nxt == "shop" and st.money < 400:
            viol["shop_broke"] += 1
        if nxt == "gamble" and st.money < 100:
            viol["gamble_broke"] += 1
        if nxt == "invest" and st.money < 200:
            viol["invest_broke"] += 1
        if nxt == "work" and st.food_eta and t < st.food_eta:
            viol["work_on_eta"] += 1
        if nxt == "chat_dm":
            chat_streak += 1
            if chat_streak > 4:
                viol["chat_streak"] += 1
        else:
            chat_streak = 0
        sw.apply_start(st, nxt, t, rng, ("seramik kupa", 350), "forum")
        if "alisveris" in (st.label or ""):
            viol["shop_generic"] += 1
        sw.push_recent(st, nxt)
        if nxt == "end_life":
            st.alive = False
            break
        cur, dur = nxt, sw.commitment_dur_min(nxt, rng, st.hunger)
    return viol


def test_l3_matrix() -> None:
    total = Counter()
    for s in range(20):
        total.update(run_sim(6, s))
    for s in range(100, 115):
        total.update(run_sim(24, s))
    for s in range(200, 210):
        total.update(run_sim(24 * 7, s))
    for s in range(5):
        total.update(run_sim(24, 1000 + s, money=-2000))

    hard = [
        "soft@H10",
        "sleep_on_eta",
        "dbl_order",
        "eat_incoming",
        "shop_broke",
        "gamble_broke",
        "invest_broke",
        "shop_generic",
        "chat_streak",
        "work_on_eta",
    ]
    for k in hard:
        n = total[k]
        if n:
            fail(f"L3 {k}={n}")
        else:
            ok(f"L3 {k}=0")


# --- L4 narrative trace ---
def test_l4_shop_trace() -> None:
    rng = random.Random(42)
    t = datetime(2026, 11, 10, 14, 0, 0)
    st = base_state(money=5000, hunger=70, pantry=1)
    m0 = st.money
    note = sw.apply_start(st, "shop", t, rng, ("seramik kupa", 350), "forum")
    if st.money >= m0 and "aldi" in note:
        fail(f"L4 shop should deduct on buy: {note}")
    lab = st.label or ""
    if not re.search(r"aldi:|bakiyor:|pahali:", lab):
        fail(f"L4 shop label not staged: {lab!r}")
    else:
        ok(f"L4 shop label {lab}")
    m1 = st.money
    # decay during shop should not change money
    st.action = "shop"
    sw.decay_needs(st, 30)
    if st.money != m1:
        fail(f"L4 shop money drifted during wait {m1}->{st.money}")
    else:
        ok("L4 shop money stable during wait")


def main() -> int:
    print("=== L1 static ===")
    test_l1_static()
    print("=== L2 scores ===")
    test_l2_scores()
    print("=== L3 matrix ===")
    test_l3_matrix()
    print("=== L4 trace ===")
    test_l4_shop_trace()
    print("---")
    if FAILS:
        print(f"{len(FAILS)} FAIL(s)")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
