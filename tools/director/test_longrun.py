#!/usr/bin/env python3
"""L0 uzun ömür harness testleri (LLM yok, deterministik, geçici dizin).

Çalıştırma:  python3 tools/director/test_longrun.py

Not: `expectedFailure` olan testler bilinen denge hatalarını belgeler. İlgili aşama (L1, L5...)
düzeltilince test "unexpected success" verir; o zaman dekoratör kaldırılır.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sim_longrun as sl  # noqa: E402
import social_state as ss  # noqa: E402
import world_sim as ws  # noqa: E402

CAST = sl.load_cast()
COHORT_IDS = [e["agent_id"] for e in CAST]


def _stat(path: Path) -> tuple[bool, float | None]:
    if not path.exists():
        return (False, None)
    return (True, os.path.getmtime(path))


class HarnessBasicsTests(unittest.TestCase):
    def test_365_day_run_has_12_snapshots_and_schema(self) -> None:
        report = sl.simulate(365)
        self.assertEqual(report["days"], 365)
        self.assertEqual(report["age_days_per_year"], 30)
        self.assertEqual([s["day"] for s in report["snapshots"]], list(range(30, 361, 30)))
        required = {
            "alive", "roster", "deaths_total", "deaths_by_cause", "rebirths", "money_median",
            "wealth_max", "wealth_top_share", "invested_max", "mood_median", "mood_min", "mood_max",
            "energy_mean", "energy_min", "illness_max", "depression_stages", "orders_total",
        }
        self.assertTrue(required <= set(report["final"].keys()))
        self.assertGreaterEqual(report["final"]["roster"], len(COHORT_IDS))
        self.assertLessEqual(report["final"]["alive"], report["final"]["roster"])

    def test_same_seed_is_deterministic(self) -> None:
        a = sl.simulate(120, seed="det")
        b = sl.simulate(120, seed="det")
        self.assertEqual(a, b)

    def test_seed_affects_run(self) -> None:
        a = sl.simulate(90, seed="det-a")
        b = sl.simulate(90, seed="det-b")
        self.assertNotEqual(a["final"], b["final"])

    def test_does_not_touch_real_state_files(self) -> None:
        before = (_stat(ws.DEFAULT_WORLD_PATH), _stat(ss.DEFAULT_SOCIAL_PATH))
        sl.simulate(60)
        after = (_stat(ws.DEFAULT_WORLD_PATH), _stat(ss.DEFAULT_SOCIAL_PATH))
        self.assertEqual(before, after)

    def test_template_for_maps_known_and_unknown_archetypes(self) -> None:
        neutral = {"chronotype": 0.3, "sociability": 0.3}
        self.assertEqual(sl.template_for("desk_bee", neutral), "desk_bee")
        self.assertEqual(sl.template_for("risk_taker", neutral), "night_owl")
        self.assertEqual(sl.template_for("planner", neutral), "desk_bee")
        self.assertEqual(sl.template_for("Gece Nöbetçisi", {"chronotype": 0.9, "sociability": 0.1}), "night_owl")
        self.assertEqual(sl.template_for("Gece Nöbetçisi", {"chronotype": 0.1, "sociability": 0.9}), "socialite")
        self.assertEqual(sl.template_for("Gece Nöbetçisi", {"chronotype": 0.1, "sociability": 0.1}), "desk_bee")


class RebirthAndSpendingTests(unittest.TestCase):
    def test_forced_death_leads_to_rebirth_after_delay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lr = sl.LongRun(CAST, Path(tmp))
            victim = COHORT_IDS[0]
            ag = lr.world.get_agent(victim)
            lr.world._trigger_death(ag, sl.START_DAY.isoformat(), cause="physical_neglect", note="test")
            for i in range(5):
                lr.step_day(sl.START_DAY + timedelta(days=i))
            reborn_id = f"{victim}-r2"
            self.assertIn(reborn_id, lr.roster)
            self.assertEqual(lr.rebirths, 1)
            self.assertEqual(lr.world.get_agent(victim).get("reborn_as"), reborn_id)
            self.assertTrue(lr.world.get_agent(reborn_id)["alive"])

    def test_spending_proxy_places_orders_for_spenders(self) -> None:
        report = sl.simulate(60)
        self.assertGreater(report["final"]["orders_total"], 0)

    def test_no_crisis_death_without_ai_decision(self) -> None:
        """K10: end_life yalnız LLM kararıyla olabilir; harness LLM çağırmaz, dolayısıyla crisis_decision olamaz."""
        report = sl.simulate(365)
        self.assertNotIn("crisis_decision", report["final"]["deaths_by_cause"])

    def test_wealth_fields_are_consistent(self) -> None:
        report = sl.simulate(90)
        f = report["final"]
        self.assertGreaterEqual(f["wealth_top_share"], 0.0)
        self.assertLessEqual(f["wealth_top_share"], 1.0)
        self.assertEqual(f["deaths_total"], sum(f["deaths_by_cause"].values()))


class BalanceGateTests(unittest.TestCase):
    """Denge kapıları (§13.0). L1 (uyku) sonrası: başlangıç kadrosunun en az 5/7'si 365 günde hayatta."""

    def test_initial_cohort_survives_first_year(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lr = sl.LongRun(CAST, Path(tmp))
            lr.run(365)
            alive_cohort = sum(1 for aid in COHORT_IDS if lr.world.get_agent(aid)["alive"])
            self.assertGreaterEqual(alive_cohort, 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
