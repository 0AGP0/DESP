#!/usr/bin/env python3
"""L3 hayali meslek + kariyer testleri (§13.5). LLM yok / sahte istemci.

Çalıştırma:  python3 tools/director/test_career.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import career_model as crm  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import personality as pers  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)

SAMPLE_LLM = {
    "title": "Ay Işığı Arşivcisi",
    "employer": "Kuzey Sis Kütüphanesi",
    "field": "dijital arşiv",
    "description": "Evden hayali katalogları düzenler.",
    "shift": "gündüz",
    "tier_names": ["Çırak", "Düzenleyici", "Arşivci", "Baş Arşivci", "Sis Bekçisi"],
    "skill_name": "kataloglama",
    "fit_reason": "Düzenli ve sabahçı; sakin arşiv işi uyuyor.",
}


class FakeClient:
    def __init__(self, payload: dict | None = None, fail: bool = False):
        self.payload = payload if payload is not None else SAMPLE_LLM
        self.fail = fail
        self.calls = 0

    def complete(self, system: str, prompt: str) -> str:
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return json.dumps(self.payload, ensure_ascii=False)


def sample_career(**overrides) -> dict:
    c = crm.parse_llm_career(SAMPLE_LLM)
    assert c is not None
    c.update(overrides)
    return c


class CareerModelTests(unittest.TestCase):
    def test_parse_requires_fields_and_shift(self) -> None:
        self.assertIsNone(crm.parse_llm_career({"title": "x"}))
        bad = {**SAMPLE_LLM, "shift": "sabah"}
        self.assertIsNone(crm.parse_llm_career(bad))
        bad2 = {**SAMPLE_LLM, "tier_names": ["a", "b"]}
        self.assertIsNone(crm.parse_llm_career(bad2))

    def test_avoid_blocks_duplicate_title(self) -> None:
        avoid = [{"title": SAMPLE_LLM["title"], "employer": "X", "field": "Y"}]
        self.assertIsNone(crm.parse_llm_career(SAMPLE_LLM, avoid=avoid))

    def test_tier_from_xp_thresholds(self) -> None:
        self.assertEqual(crm.tier_from_xp(0), 1)
        self.assertEqual(crm.tier_from_xp(59.9), 1)
        self.assertEqual(crm.tier_from_xp(60), 2)
        self.assertEqual(crm.tier_from_xp(180), 3)
        self.assertEqual(crm.tier_from_xp(400), 4)
        self.assertEqual(crm.tier_from_xp(800), 5)

    def test_hourly_shift_mult(self) -> None:
        day = sample_career(shift="gündüz", tier=1)
        night = sample_career(shift="gece", tier=1)
        flex = sample_career(shift="esnek", tier=1)
        self.assertEqual(crm.hourly_rate(day), 400)
        self.assertAlmostEqual(crm.hourly_rate(night), 400 * 1.15)
        self.assertAlmostEqual(crm.hourly_rate(flex), 400 * 0.95)

    def test_promotion_on_xp(self) -> None:
        c = sample_career(xp=55.0, tier=1)
        res = crm.apply_work_day(c, hours=8, perf=1.0)
        self.assertTrue(res["promoted"])
        self.assertEqual(c["tier"], 2)
        self.assertEqual(res["new_title"], "Düzenleyici")

    def test_fire_after_low_perf_days(self) -> None:
        c = sample_career()
        for _ in range(crm.PERF_FIRE_DAYS - 1):
            res = crm.apply_work_day(c, hours=4, perf=0.5)
            self.assertFalse(res["fired"])
            self.assertEqual(c["status"], "employed")
        res = crm.apply_work_day(c, hours=4, perf=0.5)
        self.assertTrue(res["fired"])
        self.assertEqual(c["status"], "unemployed")

    def test_unemployed_rehire_ready(self) -> None:
        c = sample_career(status="unemployed", unemployed_days=0)
        self.assertFalse(crm.tick_unemployed(c)["ready_for_rehire"])  # gün 1
        self.assertTrue(crm.tick_unemployed(c)["ready_for_rehire"])   # gün 2 = eşik

    def test_night_shift_sleep_penalty_morning_person(self) -> None:
        c = sample_career(shift="gece")
        self.assertGreater(crm.night_shift_sleep_penalty(c, 0.2), 0)
        self.assertEqual(crm.night_shift_sleep_penalty(c, 0.8), 0.0)
        self.assertEqual(crm.night_shift_sleep_penalty(sample_career(shift="gündüz"), 0.1), 0.0)

    def test_pension_from_career_uses_tier(self) -> None:
        c = sample_career(tier=5, status="retired")
        stub = lambda wd: 999
        p = crm.pension_from_career(c, 1.0, stub)
        self.assertEqual(p, int(round(900 * 4.0 * 0.5)))
        self.assertEqual(crm.pension_from_career(None, 1.0, stub), 999)

    def test_personality_bias_ordinary_vs_absurd(self) -> None:
        bal = crm.career_personality_bias({k: 0.5 for k in pers.LIFE_AXIS_KEYS})
        self.assertEqual(bal["tone_allowed"], "ordinary")
        self.assertEqual(set(bal["allowed_shifts"]), {"gündüz", "gece", "esnek"})
        # Life-axis override (facet torbasına impulsivity yazılmaz; migrate yolu)
        night = crm.career_personality_bias({
            "chronotype": 0.85,
            "impulsivity": 0.9,
            "risk_tolerance": 0.9,
            "sociability": 0.1,
            "orderliness": 0.1,
        })
        self.assertIn(night["tone_allowed"], ("quirky", "absurd"))
        self.assertEqual(night["allowed_shifts"], ["gece", "esnek"])
        morning = crm.career_personality_bias({
            **{k: 0.5 for k in pers.LIFE_AXIS_KEYS},
            "chronotype": 0.2,
        })
        self.assertEqual(morning["allowed_shifts"], ["gündüz", "esnek"])

    def test_parse_rejects_shift_outside_bias(self) -> None:
        night_job = {**SAMPLE_LLM, "shift": "gece"}
        self.assertIsNone(crm.parse_llm_career(night_job, allowed_shifts=["gündüz", "esnek"]))
        ok = crm.parse_llm_career(SAMPLE_LLM, allowed_shifts=["gündüz", "esnek"])
        self.assertIsNotNone(ok)
        self.assertEqual(ok["fit_reason"], SAMPLE_LLM["fit_reason"])

    def test_punch_line_from_traits(self) -> None:
        line = pers.punch_line({"chronotype": 0.9, "sociability": 0.2})
        self.assertTrue(line.endswith("."))
        self.assertIn("gece", line.lower())


class CareerWorldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")
        self.catalog = CATALOG

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_k10_no_client_stays_pending_bootstrap_pay(self) -> None:
        aid = "jobless"
        ag = self.w.get_agent(aid, "Ada", "desk_bee")
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        res = self.w.ensure_career(aid, day, {"agent_id": aid, "name": "Ada", "traits": {}}, None)
        self.assertEqual(res["status"], "pending")
        self.assertEqual(ag["career"]["status"], "pending")
        before = ag["money"]
        earned = self.w.apply_work_income(aid, agenda, traits=pers.normalize_traits({"work_drive": 0.8}), day=day)
        self.assertGreater(earned, 0)
        self.assertEqual(ag["money"], before + earned)
        self.assertTrue(any(x["kind"] == "work" for x in ag["economy_log"]))

    def test_unemployed_earns_zero(self) -> None:
        aid = "fired"
        ag = self.w.get_agent(aid, "Can", "desk_bee")
        ag["career"] = sample_career(status="unemployed")
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        earned = self.w.apply_work_income(aid, agenda, traits=pers.normalize_traits({}), day=day)
        self.assertEqual(earned, 0)
        self.assertTrue(any(x["kind"] == "work_skipped" for x in ag["economy_log"]))

    def test_employed_tier_pay_and_xp(self) -> None:
        aid = "worker"
        ag = self.w.get_agent(aid, "Ece", "desk_bee")
        ag["career"] = sample_career(tier=3, xp=180.0, shift="gündüz")
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        # desk_bee ~ çalışma saatleri sabit
        earned = self.w.apply_work_income(
            aid, agenda, traits=pers.normalize_traits({"work_drive": 1.0}), day=day,
        )
        self.assertGreater(earned, 0)
        self.assertGreater(ag["career"]["xp"], 180.0)
        self.assertTrue(any(x["kind"] == "work" for x in ag["economy_log"]))

    def test_generate_career_with_fake_client(self) -> None:
        aid = "newbie"
        self.w.get_agent(aid, "Mert", "desk_bee")
        client = FakeClient()
        res = self.w.generate_career(
            aid, "2026-12-01",
            {"agent_id": aid, "name": "Mert", "traits": {"work_drive": 0.7, "chronotype": 0.5}},
            client,
        )
        self.assertEqual(res["status"], "employed")
        ag = self.w.get_agent(aid)
        self.assertEqual(ag["career"]["title"], SAMPLE_LLM["title"])
        self.assertEqual(ag["career"]["status"], "employed")
        self.assertEqual(ag["career"]["fit_reason"], SAMPLE_LLM["fit_reason"])

    def test_generate_career_rejects_night_for_morning_person(self) -> None:
        aid = "early"
        self.w.get_agent(aid, "Ela", "planner")
        payload = {**SAMPLE_LLM, "shift": "gece", "title": "Gece Denetçisi"}
        client = FakeClient(payload=payload)
        res = self.w.generate_career(
            aid, "2026-12-01",
            {"agent_id": aid, "name": "Ela", "traits": {"chronotype": 0.15}},
            client,
        )
        self.assertEqual(res["status"], "invalid_response")

    def test_k10_llm_fail_keeps_unemployed(self) -> None:
        aid = "retry"
        ag = self.w.get_agent(aid, "Selin", "desk_bee")
        ag["career"] = sample_career(status="unemployed", unemployed_days=5)
        client = FakeClient(fail=True)
        res = self.w.generate_career(
            aid, "2026-12-01",
            {"agent_id": aid, "name": "Selin", "traits": {}},
            client,
        )
        self.assertEqual(res["status"], "pending")
        self.assertEqual(ag["career"]["status"], "unemployed")

    def test_avoid_rejects_village_duplicate(self) -> None:
        a = self.w.get_agent("a1", "A", "desk_bee")
        a["career"] = sample_career()
        b = self.w.get_agent("b1", "B", "desk_bee")
        client = FakeClient(payload=SAMPLE_LLM)  # aynı title
        res = self.w.generate_career(
            "b1", "2026-12-01",
            {"agent_id": "b1", "name": "B", "traits": {}},
            client,
        )
        self.assertEqual(res["status"], "invalid_response")
        self.assertIn(b["career"]["status"], ("pending", "none"))

    def test_night_shift_lowers_sleep_efficiency(self) -> None:
        """Aynı ajan: gece vardiyası sabahçıda uyku verimini düşürür."""
        day1, day2 = "2026-12-01", "2026-12-02"
        traits = pers.normalize_traits({"chronotype": 0.15})
        aid = "shift-cmp"
        ag = self.w.get_agent(aid, "N", "desk_bee")
        ag["career"] = sample_career(shift="gündüz")
        agenda1 = fx.build("desk_bee", aid, day1, "")
        agenda2 = fx.build("desk_bee", aid, day2, "")
        self.w.step_day(aid, day1, traits=traits, agenda=agenda1, catalog=self.catalog)
        self.w.step_day(aid, day2, traits=traits, agenda=agenda2, catalog=self.catalog)
        day_eff = float((ag.get("last_sleep") or {}).get("efficiency") or 0)
        day_debt = int(ag["sleep_debt_min"])

        # Aynı ajanda gece vardiyasına geç; ikinci geceyi yeniden hesapla
        tmp = tempfile.TemporaryDirectory()
        w2 = ws.WorldState(Path(tmp.name) / "w.json")
        ag2 = w2.get_agent(aid, "N", "desk_bee")
        ag2["career"] = sample_career(shift="gece")
        ag2["sleep_need_min"] = ag["sleep_need_min"]
        ag2["base_sleep_need_min"] = ag.get("base_sleep_need_min")
        w2.step_day(aid, day1, traits=traits, agenda=agenda1, catalog=self.catalog)
        w2.step_day(aid, day2, traits=traits, agenda=agenda2, catalog=self.catalog)
        night_eff = float((ag2.get("last_sleep") or {}).get("efficiency") or 0)
        night_pen = float((ag2.get("last_sleep") or {}).get("night_shift_penalty") or 0)
        night_debt = int(ag2["sleep_debt_min"])
        tmp.cleanup()

        self.assertGreater(night_pen, 0)
        self.assertLess(night_eff, day_eff)
        self.assertGreaterEqual(night_debt, day_debt)

    def test_retirement_pension_from_tier(self) -> None:
        aid = "retiree-c"
        ag = self.w.get_agent(aid, "Can", "desk_bee")
        ag["age"] = 64
        ag["days_into_age"] = 29  # AGE_DAYS_PER_YEAR - 1
        ag["retired"] = False
        ag["career"] = sample_career(tier=4, status="employed")
        ag["money"] = 5000
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        traits = pers.normalize_traits({"work_drive": 1.0})
        res = self.w.step_day(aid, day, traits=traits, agenda=agenda, catalog=self.catalog)
        self.assertTrue(res["retired"])
        self.assertEqual(ag["career"]["status"], "retired")
        before = ag["money"]
        earned = self.w.apply_work_income(aid, agenda, traits=traits, day=day)
        expected = int(round(750 * 4.0 * 0.5 * 1.0))
        self.assertEqual(earned, expected)
        self.assertEqual(ag["money"], before + expected)
        self.assertFalse(any(x["kind"] == "work" for x in ag["economy_log"]))

    def test_birthday_review_field_change(self) -> None:
        aid = "switcher"
        ag = self.w.get_agent(aid, "Defne", "desk_bee")
        ag["career"] = sample_career(tier=3, xp=200)
        client = FakeClient(payload={"decision": "alan_degistir", "reason": "sıkıldım"})
        res = self.w.review_career_on_birthday(
            aid, "2026-12-01",
            {"agent_id": aid, "name": "Defne", "traits": {}},
            client,
        )
        self.assertEqual(res["decision"], "alan_degistir")
        self.assertEqual(ag["career"]["status"], "unemployed")
        self.assertEqual(ag["career"]["tier"], 2)
        self.assertEqual(ag["career"]["pending_reason"], "field_change")

    def test_guidance_includes_career(self) -> None:
        snap = {
            "money": 10000, "debt": 0, "rent_due_in_days": 5, "rent_amount": 5000,
            "rent_overdue_days": 0, "illness": 0, "mood": 70, "depression": 0,
            "savings_goal": None, "sleep_debt_min": 0, "age": 30, "life_stage": "yetişkin",
            "retired": False,
            "career": crm.summary_for_prompt(sample_career(shift="gece")),
        }
        g = pers.daily_plan_guidance(pers.normalize_traits({"chronotype": 0.2}), snap, day="2026-12-01")
        self.assertTrue(any("Meslek" in n or "vardiya" in n for n in g["notes"]))


if __name__ == "__main__":
    unittest.main()
