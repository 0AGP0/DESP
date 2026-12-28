#!/usr/bin/env python3
"""L2 yaş / yaşam evresi testleri (§13.4). LLM yok.

Çalıştırma:  python3 tools/director/test_age.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import age_model as agem  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import personality as pers  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


class AgeModelUnitTests(unittest.TestCase):
    def test_clamp_age_not_slot_hash(self) -> None:
        self.assertEqual(agem.clamp_age(90, rebirth=False), 44)
        self.assertEqual(agem.clamp_age(12, rebirth=False), 20)
        self.assertEqual(agem.clamp_age(40, rebirth=True), 26)
        self.assertNotEqual(agem.clamp_age(29), agem.clamp_age(29) + 1)

    def test_life_stages(self) -> None:
        self.assertEqual(agem.life_stage(22), "genç_yetişkin")
        self.assertEqual(agem.life_stage(40), "yetişkin")
        self.assertEqual(agem.life_stage(55), "orta_yaş")
        self.assertEqual(agem.life_stage(70), "yaşlı")

    def test_birthday_trait_drift_capped(self) -> None:
        traits = {k: 0.5 for k in pers.TRAIT_KEYS}
        drift: dict[str, float] = {}
        for _ in range(20):
            res = agem.apply_birthday(30, traits, drift, 420)
            for k, d in res.trait_deltas.items():
                traits[k] = traits[k] + d
                drift[k] = drift.get(k, 0.0) + d
        for k, v in drift.items():
            self.assertLessEqual(abs(v), agem.TRAIT_DRIFT_LIFETIME_CAP + 1e-6, k)

    def test_pension_and_health_cost(self) -> None:
        self.assertEqual(agem.daily_health_cost(40), 0)
        self.assertEqual(agem.daily_health_cost(55), 40)
        self.assertEqual(agem.daily_health_cost(70), 80)
        p = agem.pension_daily(1.0)
        self.assertGreater(p, 500)
        self.assertLess(p, 2000)

    def test_natural_death_zero_before_70_positive_after(self) -> None:
        self.assertEqual(agem.natural_death_probability(69, 100, 0), 0.0)
        self.assertGreater(agem.natural_death_probability(70, 100, 0), 0.0)
        self.assertGreater(
            agem.natural_death_probability(85, 20, 800),
            agem.natural_death_probability(70, 100, 0),
        )

    def test_immunity_cap_declines(self) -> None:
        self.assertEqual(agem.immunity_cap(40), 100)
        self.assertLess(agem.immunity_cap(60), 100)
        self.assertGreaterEqual(agem.immunity_cap(80), 60)


class AgeWorldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "w.json")
        self.catalog = CATALOG

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_new_agent_age_is_not_slot_hash(self) -> None:
        a = self.w.get_agent("desp-cast-01", "Mira", "socialite")
        b = self.w.get_agent("desp-cast-02", "Kaan", "socialite")
        self.assertEqual(a["age"], b["age"])
        self.assertTrue(agem.START_AGE_RANGE[0] <= a["age"] <= agem.START_AGE_RANGE[1])
        self.assertIn(a["life_stage"], {s[0] for s in agem.STAGE_BANDS})

    def test_birthday_after_30_days(self) -> None:
        aid = "age-bday"
        ag = self.w.get_agent(aid, "Ada", "desk_bee")
        ag["age"] = 30
        ag["days_into_age"] = agem.AGE_DAYS_PER_YEAR - 1
        ag["life_stage"] = "yetişkin"
        start = date(2026, 12, 1)
        agenda = fx.build("desk_bee", aid, start.isoformat(), "")
        res = self.w.step_day(aid, start.isoformat(), traits=pers.normalize_traits({}),
                             agenda=agenda, social_contacts_today=2, catalog=self.catalog)
        self.assertTrue(res["birthday"])
        self.assertEqual(res["age"], 31)
        self.assertTrue(self.w.get_agent(aid)["birthday_today"])
        # Doğum günü host cümlesi events'e basılmaz (hub yapısal birthday ref yazar).
        self.assertFalse(any(" " in e for e in res["events"]), res["events"])

    def test_retirement_at_65_pays_pension_not_work(self) -> None:
        aid = "retiree"
        ag = self.w.get_agent(aid, "Can", "desk_bee")
        ag["age"] = 64
        ag["days_into_age"] = agem.AGE_DAYS_PER_YEAR - 1
        ag["retired"] = False
        ag["money"] = 5000
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        traits = pers.normalize_traits({"work_drive": 0.8})
        res = self.w.step_day(aid, day, traits=traits, agenda=agenda,
                              social_contacts_today=2, catalog=self.catalog)
        self.assertTrue(res["retired"])
        before = self.w.get_agent(aid)["money"]
        earned = self.w.apply_work_income(aid, agenda, traits=traits, day=day)
        after = self.w.get_agent(aid)["money"]
        self.assertEqual(earned, after - before)
        self.assertTrue(any(x["kind"] == "pension" for x in self.w.get_agent(aid)["economy_log"]))
        # Emekli ajanda işi ayrıca ücretlendirmedı (pension tek gelir)
        self.assertFalse(any(x["kind"] == "work" for x in self.w.get_agent(aid)["economy_log"]))

    def test_age_health_cost_charged(self) -> None:
        aid = "elder-cost"
        ag = self.w.get_agent(aid, "Ece", "desk_bee")
        ag["age"] = 60
        ag["money"] = 5000
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        self.w.step_day(aid, day, traits=pers.normalize_traits({}), agenda=agenda,
                        social_contacts_today=2, catalog=self.catalog)
        self.assertTrue(any(x["kind"] == "age_health" for x in self.w.get_agent(aid)["economy_log"]))

    def test_natural_death_can_trigger_for_elder(self) -> None:
        # 1) Saf model: yüksek riskte yeterince denemede en az bir ölüm
        rng = __import__("random").Random(0)
        hits = sum(
            1 for _ in range(500)
            if agem.roll_natural_death(95, 15, 900, rng)
        )
        self.assertGreater(hits, 0)
        # 2) world_sim: roll True olunca cause=old_age yazılır
        aid = "elder-force"
        ag = self.w.get_agent(aid, "Yaşlı", "desk_bee")
        ag["age"] = 95
        ag["health"] = 80
        ag["illness"] = 0
        ag["low_health_hours"] = 0
        ag["money"] = 20000
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        real = agem.roll_natural_death
        agem.roll_natural_death = lambda *a, **k: True  # type: ignore[assignment]
        try:
            res = self.w.step_day(aid, day, avg_needs=80, traits=pers.normalize_traits({}),
                                  agenda=agenda, social_contacts_today=2, catalog=self.catalog)
        finally:
            agem.roll_natural_death = real  # type: ignore[assignment]
        self.assertTrue(res["died"])
        self.assertEqual(res["death_cause"], "old_age")
        self.assertFalse(self.w.get_agent(aid)["alive"])

    def test_rebirth_age_in_young_range(self) -> None:
        old = "desp-cast-09"
        ag = self.w.get_agent(old, "Eski", "desk_bee")
        self.w._trigger_death(ag, "2026-12-01", cause="old_age", note="test")
        from birth_fixture import VALID_BIRTH
        new = self.w.rebirth_if_ready(old, "2026-12-04", set(), birth=VALID_BIRTH)
        self.assertIsNotNone(new)
        born = self.w.get_agent(new["agent_id"])
        self.assertTrue(agem.REBIRTH_AGE_RANGE[0] <= born["age"] <= agem.REBIRTH_AGE_RANGE[1])

    def test_second_rebirth_does_not_stack_r_suffix(self) -> None:
        """İkinci doğum kimliği -r2-r2 diye uzamaz."""
        old = "desp-cast-09"
        ag = self.w.get_agent(old, "Eski", "desk_bee")
        self.w._trigger_death(ag, "2026-12-01", cause="old_age", note="test")
        from birth_fixture import VALID_BIRTH
        first = self.w.rebirth_if_ready(old, "2026-12-04", {old}, birth=VALID_BIRTH)
        self.assertIsNotNone(first)
        self.assertEqual(first["agent_id"], "desp-cast-09-r2")
        born = self.w.get_agent(first["agent_id"])
        self.w._trigger_death(born, "2026-12-10", cause="old_age", note="test")
        second = self.w.rebirth_if_ready(
            first["agent_id"], "2026-12-13", {old, first["agent_id"]}, birth=VALID_BIRTH
        )
        self.assertIsNotNone(second)
        self.assertEqual(second["agent_id"], "desp-cast-09-r3")
        self.assertNotIn("-r2-r", second["agent_id"])

    def test_snapshot_and_guidance_include_age(self) -> None:
        ag = self.w.get_agent("desp-cast-02", "Kaan", "desk_bee")
        snap = self.w.snapshot_for_director("desp-cast-02", traits=ag and {}, day="2026-12-01")
        self.assertIn("age", snap)
        self.assertIn("life_stage", snap)
        g = snap["guidance"]
        self.assertTrue(g.get("notes"))
        self.assertIn("age", g)


class AgeHarnessGateTests(unittest.TestCase):
    def test_365_days_ages_cohort_by_about_12_years(self) -> None:
        import sim_longrun as sl
        with tempfile.TemporaryDirectory() as tmp:
            lr = sl.LongRun(sl.load_cast(), Path(tmp))
            ages0 = {aid: lr.world.get_agent(aid)["age"] for aid in lr.roster}
            lr.run(365)
            ages1 = {aid: lr.world.get_agent(aid)["age"] for aid in ages0 if lr.world.get_agent(aid)["alive"]}
            # Hayatta kalan başlangıç kadrosu ~12 yaşlanmalı (±1 doğum günü fazı)
            for aid, a0 in ages0.items():
                if aid not in ages1:
                    continue
                delta = ages1[aid] - a0
                self.assertGreaterEqual(delta, 11)
                self.assertLessEqual(delta, 13)


if __name__ == "__main__":
    unittest.main(verbosity=2)
