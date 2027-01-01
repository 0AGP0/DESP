#!/usr/bin/env python3
"""L5 ekonomi sink'leri + yavaş mood testleri (§13.7).

Çalıştırma:  python3 tools/director/test_econ.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import econ_model as ecom  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import personality as pers  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


class EconModelUnitTests(unittest.TestCase):
    def test_inflation_grows_with_calendar_year(self) -> None:
        f0 = ecom.inflation_factor("2026-12-01", "2026-12-01")
        f1 = ecom.inflation_factor("2026-12-01", "2027-12-01")
        self.assertAlmostEqual(f0, 1.0, places=5)
        self.assertAlmostEqual(f1, 1.03, places=3)
        self.assertEqual(ecom.inflate(1000, "2026-12-01", "2026-12-01"), 1000)
        self.assertEqual(ecom.inflate(1000, "2026-12-01", "2027-12-01"), 1030)

    def test_income_tax_brackets(self) -> None:
        self.assertEqual(ecom.income_tax(2000), 0)
        self.assertEqual(ecom.income_tax(2500), 0)
        self.assertEqual(ecom.income_tax(3500), int(round(1000 * 0.12)))
        net, tax = ecom.net_after_tax(3500)
        self.assertEqual(net + tax, 3500)

    def test_withdraw_gain_tax(self) -> None:
        # 1000 yatır, değer 2000 varsay → 1000 çek, baz 500, kâr 500 → vergi 50
        w = ecom.withdraw_with_gain_tax(invested=2000, basis=1000, amount=1000)
        self.assertEqual(w["withdrawn"], 1000)
        self.assertEqual(w["tax"], 50)
        self.assertEqual(w["to_money"], 950)
        self.assertEqual(w["new_invested"], 1000)
        self.assertEqual(w["new_basis"], 500)

    def test_luxury_skim_scales_with_drive(self) -> None:
        low = ecom.luxury_skim(20000, 0, 5000, 0.2, 20000)
        high = ecom.luxury_skim(20000, 0, 5000, 0.9, 60000)
        self.assertGreater(high, low)
        self.assertEqual(ecom.luxury_skim(20000, 100, 5000, 0.9, 60000), 0)

    def test_hedonic_and_pet_joy(self) -> None:
        self.assertEqual(ecom.hedonic_delta(10, 0), 10)
        self.assertEqual(ecom.hedonic_delta(10, 1), 8)
        self.assertAlmostEqual(ecom.pet_joy_mult(0), 1.0)
        self.assertAlmostEqual(ecom.pet_joy_mult(30), 0.4)
        self.assertGreater(ecom.pet_joy_mult(15), 0.4)

    def test_pet_care_refreshes_joy_days(self) -> None:
        import random

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = ws.WorldState(Path(tmp.name) / "w.json")
        ag = w.get_agent("p1", "Ada")
        ag["money"] = 20000
        ag["depression"] = 0
        w.adopt_pet("p1", "2026-12-01", "balık", name="Mırnav")
        ag["pet"]["joy_days"] = 12.0
        w._step_pet(ag, "2026-12-02", pers.normalize_traits({}), random.Random(1), [])
        self.assertEqual(ag["pet"]["joy_days"], 0.0)
        self.assertAlmostEqual(ecom.pet_joy_mult(ag["pet"]["joy_days"]), 1.0)

    def test_satisfaction_ema_and_mood_target(self) -> None:
        s0 = 50.0
        sample = ecom.satisfaction_sample(80, 0.5, 70)
        s1 = ecom.update_life_satisfaction(s0, sample)
        self.assertNotEqual(s1, s0)
        mt = ecom.mood_target_with_satisfaction(10, 70)
        self.assertAlmostEqual(mt, 55 + 10 + (70 - 50) * 0.3)

    def test_market_advances_once_per_day(self) -> None:
        eco = ecom.empty_economy("2026-12-01")
        p1 = ecom.advance_market(eco, "2026-12-01")
        p2 = ecom.advance_market(eco, "2026-12-01")
        self.assertEqual(p1, p2)
        p3 = ecom.advance_market(eco, "2026-12-02")
        self.assertIn(eco["market"]["regime"], ("bull", "bear"))


class EconWorldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")
        self.catalog = CATALOG

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_credit_income_pays_tax_above_threshold(self) -> None:
        aid = "taxed"
        ag = self.w.get_agent(aid, "Ada", "desk_bee")
        before = ag["money"]
        gross = 3500
        net = self.w._credit_income(ag, "2026-12-01", gross, "work", "test")
        self.assertEqual(net, gross - ecom.income_tax(gross))
        self.assertEqual(ag["money"], before + net)
        self.assertTrue(any(x["kind"] == "income_tax" for x in ag["economy_log"]))

    def test_shared_market_same_day_for_two_agents(self) -> None:
        a = self.w.get_agent("a", "A", "desk_bee")
        b = self.w.get_agent("b", "B", "desk_bee")
        a["invested"] = 10000
        a["invest_basis"] = 10000
        b["invested"] = 10000
        b["invest_basis"] = 10000
        day = "2026-12-01"
        traits = pers.normalize_traits({"orderliness": 0.2, "risk_tolerance": 0.5})
        ra = self.w._step_investment(a, day, traits, __import__("random").Random(1), [])
        rb = self.w._step_investment(b, day, traits, __import__("random").Random(2), [])
        self.assertEqual(ra["market_pct"], rb["market_pct"])

    def test_weekly_rent_existing_tenant(self):
        ag = self.w.get_agent("old")
        ag.update(money=3400, rent_amount=5000, rent_due_in_days=1, debt=100)
        self.w.save()
        world = ws.WorldState(self.w.path)
        ag = world.get_agent("old")
        self.assertEqual((ag["money"], ag["debt"], ag["rent_due_in_days"], ag["rent_amount"]), (3400,100,1,2000))
        day = "2027-01-02"
        world._step_food_and_rent(ag, day, None, [])
        world._pay_rent_lived(ag, day)
        world._pay_rent_lived(ag, day)
        self.assertEqual((ag["money"], ag["rent_due_in_days"]), (1400,7))
        self.assertEqual(world.get_agent("new")["rent_amount"], 2000)

    def test_weekly_rent_stays_fixed_after_year(self) -> None:
        aid = "renter"
        ag = self.w.get_agent(aid, "Can", "desk_bee")
        ag["rent_due_in_days"] = 1
        ag["money"] = 100000
        day0 = "2026-12-01"
        self.w._economy(day0)["epoch_day"] = day0
        self.w._step_food_and_rent(ag, day0, fx.build("desk_bee", aid, day0, ""), [])
        rent0 = ag["rent_amount"]
        # Bir yıl sonra
        ag2 = self.w.get_agent("renter2", "Can2", "desk_bee")
        ag2["rent_due_in_days"] = 1
        ag2["money"] = 100000
        day1 = "2027-12-01"
        self.w._step_food_and_rent(ag2, day1, fx.build("desk_bee", "renter2", day1, ""), [])
        self.assertEqual((rent0, ag2["rent_amount"]), (2000, 2000))
        self.assertGreater(ecom.inflate(1000, day0, day1), 1000)

    def test_hedonic_repeat_reduces_thought_delta(self) -> None:
        ag = self.w.get_agent("h", "H", "desk_bee")
        self.w.add_thought(ag, "surf_enjoy", "x", +10, days=2)
        d1 = next(t["delta"] for t in ag["thoughts"] if t["id"] == "surf_enjoy")
        self.w.add_thought(ag, "surf_enjoy", "y", +10, days=2)
        d2 = next(t["delta"] for t in ag["thoughts"] if t["id"] == "surf_enjoy")
        self.assertEqual(d1, 10)
        self.assertEqual(d2, 8)

    def test_life_satisfaction_moves_mood_target(self) -> None:
        ag = self.w.get_agent("s", "S", "desk_bee")
        ag["mood"] = 60
        ag["life_satisfaction"] = 80.0
        ag["thoughts"] = []
        ag["depression"] = 0
        traits = pers.normalize_traits({"resilience": 0.5})
        self.w._step_psychology(ag, "2026-12-01", traits, [])
        # yüksek memnuniyet → mood_target > 55 → mood yükselir
        self.assertGreaterEqual(ag["mood"], 60)

    def test_luxury_keeps_grand_purchase_cash(self) -> None:
        """Lüks kesinti grand_purchase fiyatını yemez."""
        ag = self.w.get_agent("gp", "Ada")
        ag["money"] = 13000
        ag["debt"] = 0
        ag["rent_amount"] = 5000
        ag["life_goal"] = {
            "kind": "money",
            "measure": "money",
            "status": "active",
            "title": "Plak",
            "target": {"item": "Plak", "price": 12000, "unique_id": "u-plak"},
            "progress": 13000 / 12000,
        }
        traits = pers.normalize_traits({"spending_drive": 0.95})
        self.w._step_luxury(ag, "2026-12-02", traits, [])
        self.assertGreaterEqual(ag["money"], 12000)

    def test_luxury_spend_on_rich_spender(self) -> None:
        ag = self.w.get_agent("lux", "L", "desk_bee")
        ag["money"] = 80000
        ag["debt"] = 0
        ag["rent_amount"] = 5000
        traits = pers.normalize_traits({"spending_drive": 0.95})
        before = ag["money"]
        skim = self.w._step_luxury(ag, "2026-12-01", traits, [])
        self.assertGreater(skim, 0)
        self.assertEqual(ag["money"], before - skim)
        self.assertTrue(any(x["kind"] == "luxury" for x in ag["economy_log"]))

    def test_portfolio_fee_on_large_invested(self) -> None:
        ag = self.w.get_agent("fee", "F", "desk_bee")
        ag["invested"] = 200000
        ag["invest_basis"] = 200000
        ag["money"] = 5000
        traits = pers.normalize_traits({"orderliness": 0.2, "risk_tolerance": 0.2})
        # piyasayı dondur: fee'nin düşürdüğünü net gör
        eco = self.w._economy("2026-12-01")
        eco["market_day"] = "2026-12-01"
        eco["market"] = {"regime": "bear", "days_left": 10, "last_pct": 0.0}
        before = ag["invested"]
        self.w._step_investment(ag, "2026-12-01", traits, __import__("random").Random(0), [])
        self.assertLess(ag["invested"], before)
        self.assertTrue(any(x["kind"] == "portfolio_fee" for x in ag["economy_log"]))

    def test_withdraw_tax_on_rent_pull(self) -> None:
        ag = self.w.get_agent("pull", "P", "desk_bee")
        ag["money"] = 100
        ag["invested"] = 10000
        ag["invest_basis"] = 4000  # büyük kâr
        ag["rent_due_in_days"] = 1
        ag["rent_amount"] = 5000
        day = "2026-12-01"
        self.w._step_food_and_rent(ag, day, fx.build("desk_bee", "pull", day, ""), [])
        ag["_lived_minute"] = 480
        self.w._pay_rent_lived(ag, day)
        ag.pop("_lived_minute", None)
        self.assertTrue(any(x["kind"] == "invest_gain_tax" for x in ag["economy_log"]))


if __name__ == "__main__":
    unittest.main()
