#!/usr/bin/env python3
"""Derin sürdürülebilirlik / advers testler (L0–L7 sonrası).

Amaç: oyunu bozmaya çalış — uzun koşu, seed sweep, yoksulluk/servet uçları,
uykusuzluk, çatışma, invariant. Bulunan denge hataları kapı testine yazılır.

Çalıştırma:  python3 tools/director/test_sustainability.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import econ_model as ecom  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import personality as pers  # noqa: E402
import sim_longrun as sl  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CAST = sl.load_cast()
COHORT = [e["agent_id"] for e in CAST]
CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


class SeedAndInvariantTests(unittest.TestCase):
    def test_different_seeds_diverge(self) -> None:
        a = sl.simulate(90, seed="alpha")
        b = sl.simulate(90, seed="beta")
        self.assertNotEqual(a["final"], b["final"])

    def test_same_seed_still_deterministic(self) -> None:
        a = sl.simulate(60, seed="same")
        b = sl.simulate(60, seed="same")
        self.assertEqual(a, b)

    def test_400_days_no_invariant_violations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lr = sl.LongRun(CAST, Path(tmp), seed="inv")
            lr.run(400)
            self.assertEqual(lr.invariant_violations, [])
            self.assertEqual(lr.metrics()["invariant_violations"], 0)


class WealthBalanceTests(unittest.TestCase):
    """Servet tek kişide çözülmesin; portföy sink çalışsın."""

    def test_portfolio_fee_and_deposit_scale(self) -> None:
        self.assertEqual(ecom.portfolio_mgmt_fee(10000), 0)
        self.assertGreater(ecom.portfolio_mgmt_fee(200000), 0)
        self.assertLess(ecom.deposit_scale(300000), ecom.deposit_scale(10000))

    def test_asset_luxury_drains_fat_portfolio(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            w = ws.WorldState(Path(tmp) / "w.json")
            ag = w.get_agent("rich", "Rich", "desk_bee")
            ag["money"] = 3000  # nakit dar → klasik lüks yok
            ag["invested"] = 200000
            ag["invest_basis"] = 100000
            ag["debt"] = 0
            ag["rent_amount"] = 5000
            traits = pers.normalize_traits({"spending_drive": 0.2, "orderliness": 0.9})
            spent = w._step_luxury(ag, "2026-12-01", traits, [])
            self.assertGreater(spent, 0)
            self.assertLess(ag["invested"], 200000)

    def test_365_wealth_top_share_soft_cap(self) -> None:
        """Yumuşak kapı: 365g en zengin payı %48 altı; max servet < 220k (IPIP N5 birleşimi ~210k)."""
        report = sl.simulate(365, seed="wealth")
        self.assertLess(report["final"]["wealth_top_share"], 0.48)
        self.assertLess(report["final"]["wealth_max"], 220000)

    def test_1095_not_millionaire_trap(self) -> None:
        """3 yılda milyonluk kaçış yok (önce ~1,4M); eşitsizlik kalabilir ama tavan tutulur."""
        report = sl.simulate(1095, seed="long")
        f = report["final"]
        self.assertLess(f["wealth_max"], 250000)
        self.assertLess(f["wealth_top_share"], 0.60)
        self.assertGreaterEqual(f["alive"], 5)
        self.assertEqual(f["invariant_violations"], 0)


class SurvivalStressTests(unittest.TestCase):
    def test_cohort_year_survival_with_careers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lr = sl.LongRun(CAST, Path(tmp), seed="surv")
            lr.run(365)
            alive_cohort = sum(1 for aid in COHORT if lr.world.get_agent(aid)["alive"])
            self.assertGreaterEqual(alive_cohort, 5)
            self.assertGreaterEqual(lr.metrics()["career_employed"], 5)

    def test_seed_sweep_no_total_wipe(self) -> None:
        """5 seed × 180g: hiçbiri 0 canlıya düşmesin."""
        for seed in ("s1", "s2", "s3", "s4", "s5"):
            f = sl.simulate(180, seed=seed)["final"]
            self.assertGreaterEqual(f["alive"], 4, msg=f"seed={seed}")
            self.assertEqual(f["invariant_violations"], 0, msg=f"seed={seed}")

    def test_forced_sleepless_can_collapse_but_not_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            w = ws.WorldState(Path(tmp) / "w.json")
            aid = "sleep-victim"
            ag = w.get_agent(aid, "Uyku", "night_owl")
            t = pers.normalize_traits({"chronotype": 0.9, "resilience": 0.2, "work_drive": 0.8})
            # kısa uyku ajandası: fixture night_owl'u kaydır
            for i in range(25):
                day = (sl.START_DAY + timedelta(days=i)).isoformat()
                agenda = fx.build("night_owl", aid, day, "stress")
                # uykuyu agresif kısalt
                for b in agenda["blocks"]:
                    if b.get("intent") == "sleep":
                        b["start_min"] = 1380
                        b["dur_min"] = 60
                w.step_day(aid, day, traits=t, agenda=agenda, catalog=CATALOG)
                ag = w.get_agent(aid)
                self.assertGreaterEqual(ag["money"], 0)
                self.assertTrue(0 <= ag["mood"] <= 100)
                if not ag["alive"]:
                    break
            # ya çökmüştür ya da ağır borçlu/uykusuz — state bozulmamış olmalı
            self.assertTrue(ag["alive"] or ag.get("death_cause") in ("physical_neglect", "old_age", "crisis_decision", None))


class SocialConflictStressTests(unittest.TestCase):
    def test_hurt_storm_caps_bond(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            social = ss.SocialState(Path(tmp) / "s.json")
            p = social.get_pair("a", "b")
            p["bond"] = 80
            for i in range(10):
                day = f"2026-12-{i+1:02d}"
                social.apply_tone("a", "b", "hurt", day=day)
                social.apply_tone("a", "b", "hurt", day=day)
                social.apply_daily_decay(day)
            self.assertIsNotNone(p.get("bond_cap"))
            self.assertLessEqual(p["bond"], ss.CONFLICT_BOND_CAP + 5)

    def test_longrun_creates_some_social_activity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lr = sl.LongRun(CAST, Path(tmp), seed="soc")
            lr.run(60)
            pairs = lr.social.data.get("pairs") or {}
            contacted = sum(1 for p in pairs.values() if p.get("last_contact_day"))
            self.assertGreater(contacted, 0)


class CalendarAndPetStressTests(unittest.TestCase):
    def test_multi_agent_same_day_calendar_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            w = ws.WorldState(Path(tmp) / "w.json")
            day = "2026-12-05"
            for i in range(7):
                w.get_agent(f"a{i}", f"A{i}", "desk_bee")
                w.step_day(f"a{i}", day, traits=pers.normalize_traits({}), catalog=CATALOG)
            cal = w._calendar()
            daily_day = (cal.get("daily_bulletin") or {}).get("day")
            w.ensure_world_day(day)
            self.assertEqual(w._calendar().get("sim_day"), day)
            self.assertEqual(
                (w._calendar().get("daily_bulletin") or {}).get("day"),
                daily_day or day,
            )

    def test_pet_mourning_blocks_readopt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            w = ws.WorldState(Path(tmp) / "w.json")
            ag = w.get_agent("p", "P", "desk_bee")
            w.adopt_pet("p", "2026-12-01", "balık", name="Bal")
            ag["money"] = 0
            ag["depression"] = 90
            death_day = None
            for d in range(2, 12):
                day = f"2026-12-{d:02d}"
                w.step_day("p", day, avg_needs=50, catalog=CATALOG)
                w.apply_due_lived_actions(
                    "p", day, 1439, catalog=CATALOG,
                    agenda={"blocks": [{"start_min": 480, "dur_min": 60, "intent": "dinlen", "atoms": ["dinlen"]}]},
                )
                if ag.get("pet") is None:
                    death_day = day
                    break
            self.assertIsNone(ag.get("pet"))
            self.assertIsNotNone(ag.get("pet_mourning_until"))
            self.assertIsNotNone(death_day)
            ag["money"] = 50000
            from datetime import date
            d0 = date.fromisoformat(death_day) + timedelta(days=1)
            self.assertEqual(w.adopt_pet("p", d0.isoformat(), "kedi", name="Pamuk")["status"], "mourning")


class PovertyTrapObservationTests(unittest.TestCase):
    """Gözlem: harcama/kumar eğilimli karakterler borç+ihmal riski taşır — state bozulmaz."""

    def test_risk_spender_path_stays_consistent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lr = sl.LongRun(CAST, Path(tmp), seed="poor")
            # Ege'yi zorla fakirleştir
            ege = lr.world.get_agent("desp-cast-04")
            ege["money"] = 500
            ege["debt"] = 2000
            ege["invested"] = 0
            lr.run(120)
            ag = lr.world.get_agent("desp-cast-04")
            if ag["alive"]:
                self.assertGreaterEqual(ag["money"], 0)
                self.assertGreaterEqual(ag["debt"], 0)
            else:
                self.assertIn(ag.get("death_cause"), ("physical_neglect", "crisis_decision", "old_age"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
