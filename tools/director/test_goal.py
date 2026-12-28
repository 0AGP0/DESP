#!/usr/bin/env python3
"""L4 yaşam amacı testleri (§13.6). Ölçüt dünya niceliğidir; 5 tür yok.

Çalıştırma:  python3 tools/director/test_goal.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import fixture_agenda as fx  # noqa: E402
import goal_model as glm  # noqa: E402
import personality as pers  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


def sample_llm(measure: str = "catalog_minutes", **target_extra) -> dict:
    targets = {
        "tier": {"value": 4},
        "money": {"value": 12000, "item": "Gümüş Sessizlik Plağı", "price": 12000},
        "bond": {"value": 70, "peer_id": "peer-1"},
        "catalog_minutes": {"value": 600, "atoms": ["ders", "pc_surf"]},
        "health": {"value": 80},
        "debt": {"value": 0},
    }
    target = {**targets[measure], **target_extra}
    return {
        "title": f"Test amacı {measure}",
        "why": "Bu işi kendi temposunda bitirmek istiyor.",
        "milestones": ["Başlangıç", "Orta basamak", "Zirve yaklaşımı", "Tamamlama eşiği"],
        "measure": measure,
        "target": target,
    }


class FakeClient:
    def __init__(self, payload: dict | None = None, fail: bool = False):
        self.payload = payload if payload is not None else sample_llm()
        self.fail = fail
        self.calls = 0

    def complete(self, system: str, prompt: str) -> str:
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return json.dumps(self.payload, ensure_ascii=False)


class GoalModelUnitTests(unittest.TestCase):
    def test_five_kinds_are_gone(self) -> None:
        self.assertFalse(hasattr(glm, "GOAL_KINDS"))
        self.assertEqual(
            set(glm.GOAL_MEASURES),
            {"tier", "money", "bond", "catalog_minutes", "health", "debt"},
        )
        self.assertNotIn("career_peak", glm.GOAL_SYSTEM)

    def test_parse_rejects_unknown_measure_and_short_milestones(self) -> None:
        self.assertIsNone(glm.parse_llm_goal({
            "measure": "happiness", "title": "a", "why": "b",
            "milestones": ["1", "2", "3"], "target": {"value": 1},
        }))
        bad = sample_llm()
        bad["milestones"] = ["a", "b"]
        self.assertIsNone(glm.parse_llm_goal(bad))

    def test_price_band_clamp(self) -> None:
        p = glm.clamp_purchase_price(10, daily_surplus=100)
        self.assertGreaterEqual(p, glm.PURCHASE_PRICE_FLOOR)
        self.assertGreaterEqual(p, 100 * glm.PURCHASE_MIN_DAYS)
        p2 = glm.clamp_purchase_price(10**9, daily_surplus=100)
        self.assertLessEqual(p2, min(glm.PURCHASE_PRICE_CEIL, 100 * glm.PURCHASE_MAX_DAYS))

    def test_tier_completes_at_target(self) -> None:
        g = glm.parse_llm_goal(sample_llm("tier", value=3))
        assert g is not None
        res = glm.evaluate_day(g, {"career_tier": 2, "agent_id": "a"})
        self.assertFalse(res["completed"])
        self.assertAlmostEqual(res["progress"], 2 / 3, places=3)
        res2 = glm.evaluate_day(g, {"career_tier": 3, "agent_id": "a"})
        self.assertTrue(res2["completed"])
        self.assertEqual(g["status"], glm.STATUS_COMPLETED)

    def test_money_progress_and_unique_loss(self) -> None:
        g = glm.parse_llm_goal(sample_llm("money"), daily_surplus=200)
        assert g is not None
        price = int(g["target"]["price"])
        res = glm.evaluate_day(g, {"money": price // 2, "agent_id": "a", "unique_owners": {}})
        self.assertGreater(res["progress"], 0)
        self.assertFalse(res["completed"])
        g2 = glm.parse_llm_goal(sample_llm("money"), daily_surplus=200)
        assert g2 is not None
        lost = glm.evaluate_day(
            g2,
            {"money": 999999, "agent_id": "a", "unique_owners": {g2["target"]["unique_id"]: "other"}},
        )
        self.assertTrue(lost["lost"])
        self.assertEqual(g2["status"], glm.STATUS_LOST)

    def test_bond_reaches_target(self) -> None:
        g = glm.parse_llm_goal(
            sample_llm("bond", value=70),
            peers=[{"agent_id": "peer-1", "name": "P"}],
        )
        assert g is not None
        res = glm.evaluate_day(g, {"bond_to_peer": 40, "agent_id": "a"})
        self.assertFalse(res["completed"])
        res = glm.evaluate_day(g, {"bond_to_peer": 70, "agent_id": "a"})
        self.assertTrue(res["completed"])

    def test_catalog_minutes_accumulate(self) -> None:
        g = glm.parse_llm_goal(sample_llm("catalog_minutes", value=60))
        assert g is not None
        res = glm.evaluate_day(g, {"atom_minutes": {"ders": 30}, "agent_id": "a"})
        self.assertFalse(res["completed"])
        self.assertGreater(res["progress"], 0.4)
        res2 = glm.evaluate_day(g, {"atom_minutes": {"ders": 30}, "agent_id": "a"})
        self.assertTrue(res2["completed"])

    def test_health_and_debt_measures(self) -> None:
        gh = glm.parse_llm_goal(sample_llm("health", value=80))
        assert gh is not None
        self.assertFalse(glm.evaluate_day(gh, {"health": 70, "agent_id": "a"})["completed"])
        self.assertTrue(glm.evaluate_day(gh, {"health": 80, "agent_id": "a"})["completed"])
        gd = glm.parse_llm_goal(sample_llm("debt", value=0))
        assert gd is not None
        glm.evaluate_day(gd, {"debt": 400, "agent_id": "a"})
        self.assertFalse(gd["status"] == glm.STATUS_COMPLETED)
        self.assertTrue(glm.evaluate_day(gd, {"debt": 0, "agent_id": "a"})["completed"])

    def test_already_met_health_and_debt_goals_are_rejected(self) -> None:
        self.assertIsNone(glm.parse_llm_goal(sample_llm("health", value=80), health=100))
        self.assertIsNone(glm.parse_llm_goal(sample_llm("debt", value=0), debt=0))
        gh = glm.parse_llm_goal(sample_llm("health", value=80), health=70)
        self.assertIsNotNone(gh)
        gd = glm.parse_llm_goal(sample_llm("debt", value=0), debt=400)
        self.assertIsNotNone(gd)

    def test_healthy_newborn_does_not_complete_health_goal_on_day_one(self) -> None:
        self.assertIsNone(glm.parse_llm_goal(sample_llm("health", value=80), health=100))
        gh2 = glm.parse_llm_goal(sample_llm("health", value=95))
        assert gh2 is not None
        self.assertFalse(glm.evaluate_day(gh2, {"health": 100, "agent_id": "a"})["completed"])

    def test_zero_debt_does_not_complete_debt_goal_on_first_eval(self) -> None:
        gd = glm.parse_llm_goal(sample_llm("debt", value=0))
        assert gd is not None
        self.assertFalse(glm.evaluate_day(gd, {"debt": 0, "agent_id": "a"})["completed"])

    def test_catalog_minutes_requires_explicit_atoms_and_minutes(self) -> None:
        raw = sample_llm("catalog_minutes")
        raw["target"] = {"value": 600}
        self.assertIsNone(glm.parse_llm_goal(raw))
        raw2 = sample_llm("catalog_minutes")
        raw2["target"] = {"atoms": ["ders"]}
        self.assertIsNone(glm.parse_llm_goal(raw2))

    def test_stall_after_30_days(self) -> None:
        g = glm.parse_llm_goal(sample_llm("tier", value=5))
        assert g is not None
        glm.evaluate_day(g, {"career_tier": 1, "agent_id": "a"})
        for _ in range(glm.STALL_DAYS):
            res = glm.evaluate_day(g, {"career_tier": 1, "agent_id": "a"})
        self.assertTrue(res["stalled"])

    def test_weight_bias_by_measure(self) -> None:
        g = glm.parse_llm_goal(sample_llm("bond"), peers=[{"agent_id": "peer-1"}])
        bias = glm.weight_bias(g)
        self.assertGreater(bias["social"], 0)
        g2 = glm.parse_llm_goal(sample_llm("money"), daily_surplus=150)
        self.assertGreater(glm.weight_bias(g2)["save"], 0)


class GoalWorldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")
        self.catalog = CATALOG

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_k10_no_client_pending(self) -> None:
        aid = "g1"
        self.w.get_agent(aid, "Ada", "desk_bee")
        res = self.w.ensure_life_goal(aid, "2026-12-01", {"agent_id": aid, "name": "Ada", "traits": {}}, None)
        self.assertEqual(res["status"], "pending")
        self.assertEqual(self.w.get_agent(aid)["life_goal"]["status"], "pending")

    def test_generate_with_fake_client(self) -> None:
        aid = "g2"
        ag = self.w.get_agent(aid, "Can", "desk_bee")
        ag["health"] = 70
        client = FakeClient(sample_llm("health"))
        res = self.w.generate_life_goal(
            aid, "2026-12-01",
            {"agent_id": aid, "name": "Can", "traits": {}},
            client,
        )
        self.assertEqual(res["status"], "active")
        self.assertEqual(self.w.get_agent(aid)["life_goal"]["measure"], "health")

    def test_llm_fail_stays_pending(self) -> None:
        aid = "g3"
        self.w.get_agent(aid, "Ece", "desk_bee")
        res = self.w.generate_life_goal(
            aid, "2026-12-01",
            {"agent_id": aid, "name": "Ece", "traits": {}},
            FakeClient(fail=True),
        )
        self.assertEqual(res["status"], "pending")

    def test_catalog_minutes_via_step_day(self) -> None:
        aid = "g4"
        ag = self.w.get_agent(aid, "Mert", "desk_bee")
        g = glm.parse_llm_goal(sample_llm("catalog_minutes", value=60))
        assert g is not None
        ag["life_goal"] = g
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        res = self.w.step_day(aid, day, traits=pers.normalize_traits({}), agenda=agenda, catalog=self.catalog)
        self.assertIn(res["goal_event"]["status"], ("active", "completed"))
        self.assertTrue(
            any(t.get("id") in ("life_purpose", "goal_milestone", "goal_complete") for t in ag["thoughts"])
            or res["goal_event"].get("progress", 0) > 0
            or res["goal_event"].get("completed")
        )

    def test_unique_conflict_marks_lost_and_regen(self) -> None:
        a = self.w.get_agent("owner", "A", "desk_bee")
        b = self.w.get_agent("rival", "B", "desk_bee")
        g = glm.parse_llm_goal(sample_llm("money"), daily_surplus=300)
        assert g is not None
        uid = g["target"]["unique_id"]
        self.w.data["unique_items"][uid] = "owner"
        b["life_goal"] = g
        b["money"] = 999999
        day = "2026-12-01"
        agenda = fx.build("desk_bee", "rival", day, "")
        res = self.w.step_day("rival", day, traits=pers.normalize_traits({}), agenda=agenda, catalog=self.catalog)
        self.assertTrue(res["goal_event"].get("lost"))
        self.assertEqual(b["life_goal"]["status"], "lost")
        self.assertTrue(b["life_goal_regen_pending"])
        self.assertGreater(b["goal_loss_days"], 0)

    def test_complete_purchase_registers_unique(self) -> None:
        aid = "buyer"
        ag = self.w.get_agent(aid, "Defne", "desk_bee")
        g = glm.parse_llm_goal(sample_llm("money"), daily_surplus=500)
        assert g is not None
        price = int(g["target"]["price"])
        ag["money"] = price + 50000
        ag["life_goal"] = g
        day = "2026-12-01"
        res = self.w.step_day(
            aid, day, traits=pers.normalize_traits({}),
            agenda=fx.build("desk_bee", aid, day, ""), catalog=self.catalog,
        )
        self.assertTrue(res["goal_event"].get("completed"))
        self.w.apply_due_lived_actions(aid, day, 1439, agenda=fx.build("desk_bee", aid, day, ""), catalog=self.catalog)
        uid = g["target"]["unique_id"]
        self.assertEqual(self.w.data["unique_items"].get(uid), aid)
        self.assertTrue(any(x["title"] == g["title"] for x in ag["completed_goals"]))
        self.assertTrue(ag["life_goal_regen_pending"])

    def test_money_not_completed_if_rent_eats_price(self) -> None:
        aid = "rentbuy"
        ag = self.w.get_agent(aid, "Defne", "desk_bee")
        g = glm.parse_llm_goal(sample_llm("money"), daily_surplus=500)
        assert g is not None
        price = int(g["target"]["price"])
        ag["life_goal"] = g
        ag["money"] = price + 1000
        ag["rent_amount"] = 5000
        ag["rent_due_in_days"] = 1
        ag["invested"] = 0
        day = "2026-12-01"
        agenda = fx.build("desk_bee", aid, day, "")
        self.w.step_day(aid, day, traits=pers.normalize_traits({}), agenda=agenda, catalog=self.catalog)
        self.w.apply_due_lived_actions(aid, day, 1439, agenda=agenda, catalog=self.catalog)
        uid = g["target"]["unique_id"]
        goal = ag["life_goal"]
        owned = self.w.data.get("unique_items", {}).get(uid) == aid
        paid = any(x.get("kind") == "life_goal_purchase" for x in ag.get("economy_log") or [])
        if goal.get("status") == "completed":
            self.assertTrue(paid)
            self.assertTrue(owned)
            self.assertLessEqual(ag["money"], price + 1000 - 5000 - price)
        else:
            self.assertFalse(owned)
            self.assertFalse(paid)

    def test_depression_shield_with_active_goal(self) -> None:
        bare = self.w.get_agent("bare", "X", "desk_bee")
        shielded = self.w.get_agent("shield", "Y", "desk_bee")
        g = glm.parse_llm_goal(sample_llm("health"))
        assert g is not None
        shielded["life_goal"] = g
        traits = pers.normalize_traits({"resilience": 0.3})
        for ag in (bare, shielded):
            ag["mood"] = 20
            ag["depression"] = 40
            ag["thoughts"] = []
            ag["money"] = 500
            ag["debt"] = 0
        self.w._step_psychology(bare, "2026-12-01", traits, [])
        self.w._step_psychology(shielded, "2026-12-01", traits, [])
        self.assertGreater(bare["depression"], shielded["depression"])

    def test_guidance_includes_life_goal(self) -> None:
        g = glm.parse_llm_goal(sample_llm("tier"))
        snap = {
            "money": 10000, "debt": 0, "rent_due_in_days": 5, "rent_amount": 5000,
            "rent_overdue_days": 0, "illness": 0, "mood": 70, "depression": 0,
            "savings_goal": None, "sleep_debt_min": 0, "age": 30, "life_stage": "yetişkin",
            "retired": False, "career": None,
            "life_goal": glm.summary_for_prompt(g),
        }
        guide = pers.daily_plan_guidance(pers.normalize_traits({"work_drive": 0.5}), snap, day="2026-12-01")
        self.assertTrue(any("Yaşam amacı" in n for n in guide["notes"]))
        self.assertGreater(guide["weights"]["work"], 0.25)

    def test_stage_change_sets_regen(self) -> None:
        aid = "aging"
        ag = self.w.get_agent(aid, "Selin", "desk_bee")
        ag["age"] = 29
        ag["days_into_age"] = 29
        ag["life_stage"] = "genç_yetişkin"
        ag["life_goal"] = glm.parse_llm_goal(sample_llm("catalog_minutes"))
        day = "2026-12-01"
        res = self.w.step_day(
            aid, day, traits=pers.normalize_traits({}),
            agenda=fx.build("desk_bee", aid, day, ""), catalog=self.catalog,
        )
        self.assertTrue(res["birthday"])
        self.assertEqual(ag["life_stage"], "yetişkin")
        self.assertTrue(ag["life_goal_regen_pending"])


if __name__ == "__main__":
    unittest.main()
