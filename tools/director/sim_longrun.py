#!/usr/bin/env python3
"""L0+ — Uzun ömür / sürdürülebilirlik harness'i (çevrimdışı, LLM'siz, deterministik).

Amaç: oyunu günlük host kurallarıyla aylar/yıllar boyunca koşturup denge metriklerini ölçmek.
L3–L7 host mekanikleri burada stub kariyer/hedef + sosyal ton ile zorlanır (LLM içeriği uydurulmaz;
yalnız mekanik alanlar doldurulur — K10 üretim yolu değil).

Çalıştırma:
  python3 tools/director/sim_longrun.py --days 365
  python3 tools/director/sim_longrun.py --days 1095 --seed stress7 --out /tmp/longrun.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import sys
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import career_model as crm  # noqa: E402
from birth_fixture import VALID_BIRTH  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import goal_model as glm  # noqa: E402
import personality as pers  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CAST_PATH = ROOT / "data" / "fixtures" / "cast_v1.json"
START_DAY = date(2026, 12, 1)
AGE_DAYS_PER_YEAR = 30
SNAPSHOT_EVERY_DAYS = AGE_DAYS_PER_YEAR
DAILY_SOCIAL_CONTACTS = 2
SPENDING_EVERY_DAYS = 7
SPENDING_DRIVE_MIN = 0.5
ORDER_PRICE_CAP = 1500
ORDER_PRICE_MIN = 200

ARCHETYPE_FALLBACK = {"risk_taker": "night_owl", "planner": "desk_bee"}

HARNESS_GOAL_MEASURES = (
    "catalog_minutes",
    "health",
    "tier",
    "money",
)


def _seed_rng(seed: str, *parts: str) -> random.Random:
    h = hashlib.sha256("|".join((seed, *parts)).encode("utf-8")).hexdigest()
    return random.Random(int(h[:16], 16))


def template_for(archetype: str, traits: dict[str, float]) -> str:
    traits = pers.life_axes(traits)
    if archetype in fx.TEMPLATES:
        return archetype
    if archetype in ARCHETYPE_FALLBACK:
        return ARCHETYPE_FALLBACK[archetype]
    if traits["chronotype"] >= 0.6:
        return "night_owl"
    if traits["sociability"] >= 0.6:
        return "socialite"
    return "desk_bee"


def load_cast(path: Path = CAST_PATH) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["agents"]


def harness_career_for(agent_id: str, traits: dict[str, float], seed: str) -> dict:
    """Offline host stub meslek (LLM değil; yalnızca mekanik alanlar)."""
    traits = pers.life_axes(traits)
    rng = _seed_rng(seed, agent_id, "career")
    shift = "gece" if traits["chronotype"] >= 0.65 else ("esnek" if traits["orderliness"] < 0.4 else "gündüz")
    tier = 1 + (1 if traits["work_drive"] >= 0.7 else 0)
    c = crm.empty_career()
    c.update({
        "status": "employed",
        "title": f"Masa-{agent_id[-2:]}",
        "employer": f"EvAğı-{rng.randint(10, 99)}",
        "field": rng.choice(("veri", "tasarım", "destek", "içerik")),
        "description": "harness stub",
        "shift": shift,
        "tier_names": ["Çırak", "Usta", "Kıdemli", "Uzman", "Usta+"],
        "skill_name": "odak",
        "tier": tier,
        "xp": float(crm.XP_THRESHOLDS[tier - 1]),
    })
    return c


def harness_goal_for(agent_id: str, traits: dict[str, float], seed: str) -> dict:
    rng = _seed_rng(seed, agent_id, "goal")
    measure = rng.choice(HARNESS_GOAL_MEASURES)
    g = glm.empty_goal()
    g.update({
        "status": glm.STATUS_ACTIVE,
        "kind": measure,
        "measure": measure,
        "title": f"Hedef-{measure}-{agent_id[-2:]}",
        "why": "harness",
        "progress": round(rng.uniform(0.05, 0.35), 3),
        "milestones": ["başlangıç", "orta", "son"],
        "metrics": {"days_active": 0, "stall_days": 0},
    })
    if measure == "money":
        g["target"] = {"item": f"parça-{agent_id[-2:]}", "price": rng.randint(3000, 12000), "value": rng.randint(3000, 12000)}
    elif measure == "tier":
        g["target"] = {"value": 4, "tier": 4}
    elif measure == "catalog_minutes":
        g["target"] = {"atoms": ["ders", "pc_surf"], "value": 4800, "minutes_done": 0.0}
    elif measure == "health":
        g["target"] = {"value": 70}
    return glm.normalize_goal(g)


class LongRun:
    """Tek bir çevrimdışı yaşam koşusu. Tüm durum geçici dizinde tutulur."""

    def __init__(self, cast: list[dict], workdir: Path, seed: str = "L0") -> None:
        self.seed = seed
        self.catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
        self.world = ws.WorldState(workdir / "world.json")
        self.social = ss.SocialState(workdir / "social.json")
        self.roster: list[str] = []
        self.traits: dict[str, dict[str, float]] = {}
        self.templates: dict[str, str] = {}
        self.notified: set[str] = set()
        self.rebirths = 0
        self.invariant_violations: list[dict] = []
        self._names: dict[str, str] = {}
        for e in cast:
            self._add(e["agent_id"], e["name"], e["archetype"], e["traits"])
            self._install_host_life(e["agent_id"], START_DAY.isoformat())

    def _add(self, agent_id: str, name: str, archetype: str, raw_traits: dict) -> None:
        facets = pers.normalize_traits(raw_traits)
        axes = pers.life_axes(facets)
        self.traits[agent_id] = facets
        self.templates[agent_id] = template_for(archetype, axes)
        self.world.get_agent(agent_id, name, archetype)
        self._names[agent_id] = name
        if agent_id not in self.roster:
            self.roster.append(agent_id)

    def _install_host_life(self, aid: str, day: str) -> None:
        ag = self.world.get_agent(aid)
        axes = pers.life_axes(self.traits[aid])
        if not ag.get("career") or (ag.get("career") or {}).get("status") in ("none", None, "pending"):
            ag["career"] = harness_career_for(aid, axes, self.seed)
        if not ag.get("life_goal") or (ag.get("life_goal") or {}).get("status") in (
            glm.STATUS_NONE, glm.STATUS_PENDING, None,
        ):
            ag["life_goal"] = harness_goal_for(aid, axes, self.seed)

    def step_day(self, day: date) -> None:
        day_s = day.isoformat()
        self.world.ensure_world_day(day_s)
        self.social.apply_daily_decay(day_s)
        alive_ids = [aid for aid in self.roster if self.world.get_agent(aid)["alive"]]

        for aid in list(self.roster):
            ag = self.world.get_agent(aid)
            if not ag["alive"]:
                if aid not in self.notified:
                    self.notified.add(aid)
                    self.world.notify_death_to_peers(aid, day_s, self.social)
                new = self.world.rebirth_if_ready(
                    aid, day_s, set(self.roster),
                    client=getattr(self, "client", None),
                    birth=VALID_BIRTH,
                )
                if new:
                    self.rebirths += 1
                    self._add(new["agent_id"], new["name"], new["archetype"], new["traits"])
                    self._install_host_life(new["agent_id"], day_s)
                continue

            facets = self.traits[aid]
            axes = pers.life_axes(facets)
            # seed'e bağlı hafif ajanda kayması (fixture template + offset)
            agenda = fx.build(self.templates[aid], aid, day_s, self.seed)
            contacts = DAILY_SOCIAL_CONTACTS
            rng = _seed_rng(self.seed, day_s, aid, "social")
            if axes["sociability"] < 0.35 and rng.random() < 0.35:
                contacts = 0
            elif axes["sociability"] > 0.7 and rng.random() < 0.4:
                contacts = 3

            wres = self.world.step_day(
                aid, day_s, traits=facets, agenda=agenda,
                social_contacts_today=contacts, catalog=self.catalog,
            )
            if wres.get("birthday") and isinstance(wres.get("traits_after"), dict):
                self.traits[aid] = pers.normalize_traits(wres["traits_after"])
                axes = pers.life_axes(self.traits[aid])
                peers = [x for x in alive_ids if x != aid]
                self.social.birthday_bond_boost(aid, peers, day_s)

            # kariyer yoksa / işsiz hazır → harness stub (LLM yolu değil)
            career = crm.normalize_career(ag.get("career"))
            if career.get("status") in ("none", "pending") or (
                career.get("status") == "unemployed" and int(career.get("unemployed_days") or 0) >= crm.UNEMPLOYED_REHIRE_DAYS
            ):
                ag["career"] = harness_career_for(aid, axes, self.seed + "|rehire|" + day_s)
            goal = glm.normalize_goal(ag.get("life_goal"))
            if goal.get("status") in (glm.STATUS_NONE, glm.STATUS_PENDING, glm.STATUS_COMPLETED, glm.STATUS_LOST, glm.STATUS_ABANDONED):
                ag["life_goal"] = harness_goal_for(aid, axes, self.seed + "|goal|" + day_s)

            self.world.apply_due_lived_actions(
                aid, day_s, 1439, agenda=agenda, traits=facets, catalog=self.catalog,
            )
            self.world.apply_surf_feedback(aid, day_s, "internet")
            self._spending_proxy(aid, day, day_s, axes)
            self._social_proxy(aid, day_s, alive_ids, axes)
            self.social.record_agenda_history(aid, day_s, agenda)

            ag = self.world.get_agent(aid)
            if not ag["alive"] and aid not in self.notified:
                self.notified.add(aid)
                self.world.notify_death_to_peers(aid, day_s, self.social)

        self._check_invariants(day_s)

    def _spending_proxy(self, aid: str, day: date, day_s: str, t: dict[str, float]) -> None:
        rng = _seed_rng(self.seed, day_s, aid, "spend")
        offset = self.roster.index(aid)
        if (day.toordinal() + offset + rng.randint(0, 2)) % SPENDING_EVERY_DAYS != 0:
            return
        ag = self.world.get_agent(aid)
        drive = t["spending_drive"] + rng.uniform(-0.05, 0.05)
        if drive < SPENDING_DRIVE_MIN or ag.get("savings_goal") or ag["debt"] > 0:
            return
        price = min(ORDER_PRICE_CAP, ag["money"] // 6)
        if price < ORDER_PRICE_MIN:
            return
        self.world.place_order(aid, day_s, "Oyun içi mağaza", f"Harcama vekili {day_s}", price)

    def _social_proxy(self, aid: str, day_s: str, alive_ids: list[str], t: dict[str, float]) -> None:
        peers = [p for p in alive_ids if p != aid]
        if not peers:
            return
        rng = _seed_rng(self.seed, day_s, aid, "tone")
        if rng.random() > 0.55 + 0.35 * t["sociability"]:
            return
        peer = rng.choice(peers)
        # kırılgan / dürtüsel → hurt riski
        if t["impulsivity"] > 0.7 and t["resilience"] < 0.45 and rng.random() < 0.22:
            tone = "hurt"
        elif t["sociability"] > 0.6 and rng.random() < 0.55:
            tone = "warm"
        elif rng.random() < 0.15:
            tone = "cold"
        else:
            tone = "neutral"
        self.social.mark_contact(aid, peer, day_s)
        self.social.apply_tone(aid, peer, tone, day=day_s)

    def _check_invariants(self, day_s: str) -> None:
        for aid in self.roster:
            ag = self.world.get_agent(aid)
            if not ag["alive"]:
                continue
            bad = None
            if ag["money"] < 0:
                bad = f"money_neg:{ag['money']}"
            elif ag["debt"] < 0:
                bad = "debt_neg"
            elif ag["invested"] < 0:
                bad = "invest_neg"
            elif not (0 <= ag["mood"] <= 100):
                bad = f"mood_oob:{ag['mood']}"
            elif not (0 <= ag["depression"] <= 100):
                bad = f"dep_oob:{ag['depression']}"
            elif int(ag.get("age") or 0) < 18:
                bad = f"age_low:{ag.get('age')}"
            elif ag.get("pet") and ag.get("pet_mourning_until"):
                try:
                    import pet_model as petm
                    if petm.mourning_active(ag, day_s):
                        bad = "pet_while_mourning"
                except Exception:
                    pass
            if bad:
                self.invariant_violations.append({"day": day_s, "agent_id": aid, "err": bad})

    def metrics(self) -> dict[str, Any]:
        agents = [self.world.get_agent(aid) for aid in self.roster]
        alive = [a for a in agents if a["alive"]]
        memorials = self.world.data["memorials"]
        wealth = [a["money"] + a["invested"] - a["debt"] for a in alive]
        positive_wealth = sum(max(0, w) for w in wealth)
        moods = [a["mood"] for a in alive]
        energies = [a["needs"]["energy"] for a in alive]
        pets = sum(1 for a in alive if a.get("pet"))
        conflicts = sum(
            1 for p in self.social.data.get("pairs", {}).values()
            if isinstance(p.get("conflict"), dict) and not p["conflict"].get("resolved_day")
        )
        return {
            "alive": len(alive),
            "roster": len(self.roster),
            "deaths_total": len(memorials),
            "deaths_by_cause": dict(Counter(m["death_cause"] for m in memorials)),
            "rebirths": self.rebirths,
            "money_median": int(statistics.median(a["money"] for a in alive)) if alive else 0,
            "wealth_max": max(wealth) if wealth else 0,
            "wealth_top_share": round(max(wealth) / positive_wealth, 3) if positive_wealth > 0 else 0.0,
            "invested_max": max((a["invested"] for a in alive), default=0),
            "mood_median": int(statistics.median(moods)) if moods else 0,
            "mood_min": min(moods, default=0),
            "mood_max": max(moods, default=0),
            "energy_mean": round(statistics.mean(energies), 1) if energies else 0.0,
            "energy_min": min(energies, default=0),
            "illness_max": max((a["illness"] for a in alive), default=0),
            "depression_stages": dict(Counter(a.get("depression_stage", "none") for a in alive)),
            "orders_total": sum(len(a.get("orders", [])) for a in agents),
            "age_min": min((int(a.get("age") or 0) for a in alive), default=0),
            "age_max": max((int(a.get("age") or 0) for a in alive), default=0),
            "retired": sum(1 for a in alive if a.get("retired")),
            "life_stages": dict(Counter(a.get("life_stage", "?") for a in alive)),
            "deaths_old_age": sum(1 for m in memorials if m.get("death_cause") == "old_age"),
            "career_statuses": dict(Counter(
                ((a.get("career") or {}).get("status") or "none") for a in alive
            )),
            "career_employed": sum(
                1 for a in alive if (a.get("career") or {}).get("status") == "employed"
            ),
            "life_goal_statuses": dict(Counter(
                ((a.get("life_goal") or {}).get("status") or "none") for a in alive
            )),
            "life_goals_completed_total": sum(len(a.get("completed_goals") or []) for a in agents),
            "life_satisfaction_median": (
                int(statistics.median(float(a.get("life_satisfaction") or 55) for a in alive))
                if alive else 0
            ),
            "luxury_spent_total": sum(int(a.get("luxury_spent_total") or 0) for a in agents),
            "tax_events": sum(
                1 for a in agents for x in (a.get("economy_log") or []) if x.get("kind") == "income_tax"
            ),
            "portfolio_fee_events": sum(
                1 for a in agents for x in (a.get("economy_log") or []) if x.get("kind") == "portfolio_fee"
            ),
            "market_regime": ((self.world.data.get("economy") or {}).get("market") or {}).get("regime"),
            "wealth_median": int(statistics.median(wealth)) if wealth else 0,
            "world_events": len((self.world.data.get("calendar") or {}).get("news") or []),
            "calendar_season": ((self.world.data.get("calendar") or {}).get("today") or {}).get("season"),
            "pets_alive": pets,
            "open_conflicts": conflicts,
            "invariant_violations": len(self.invariant_violations),
        }

    def run(self, days: int, start: date = START_DAY) -> dict[str, Any]:
        snapshots: list[dict[str, Any]] = []
        for i in range(days):
            day = start + timedelta(days=i)
            self.step_day(day)
            if (i + 1) % SNAPSHOT_EVERY_DAYS == 0:
                snapshots.append({"day": i + 1, "date": day.isoformat(), **self.metrics()})
        return {
            "seed": self.seed,
            "days": days,
            "start": start.isoformat(),
            "age_days_per_year": AGE_DAYS_PER_YEAR,
            "snapshots": snapshots,
            "final": self.metrics(),
            "invariant_samples": self.invariant_violations[:20],
            "deaths": [
                {k: m[k] for k in ("agent_id", "name", "death_day", "death_cause", "death_room")}
                for m in self.world.data["memorials"]
            ],
        }


def simulate(days: int = 365, seed: str = "L0", cast: list[dict] | None = None) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="desp_longrun_") as tmp:
        lr = LongRun(cast or load_cast(), Path(tmp), seed=seed)
        return lr.run(days)


def format_table(report: dict[str, Any]) -> str:
    lines = [f"{'gün':>5} {'canlı':>7} {'ölüm':>5} {'doğum':>6} {'nakit_med':>10} "
             f"{'servet_max':>11} {'top_pay':>8} {'mood_med':>9} {'enerji_ort':>10} {'hasta_max':>10}"]
    for s in report["snapshots"]:
        lines.append(
            f"{s['day']:>5} {s['alive']:>3}/{s['roster']:<3} {s['deaths_total']:>5} {s['rebirths']:>6} "
            f"{s['money_median']:>10} {s['wealth_max']:>11} {s['wealth_top_share']:>8} "
            f"{s['mood_median']:>9} {s['energy_mean']:>10} {s['illness_max']:>10}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--seed", default="L0")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    report = simulate(args.days, seed=args.seed)
    print(format_table(report))
    print(f"final: {json.dumps(report['final'], ensure_ascii=False)}")
    if args.out:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"rapor: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
