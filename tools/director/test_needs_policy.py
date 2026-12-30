"""İhtiyaç SSOT mimarisi: integrate, meal session, uyku relief, enerji, trend clip."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import agenda_model as agm  # noqa: E402
import need_policy as npol  # noqa: E402
import personality as pers  # noqa: E402
import sleep_model as slm  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)
NEEDS = {"hunger": 55, "energy": 40, "hygiene": 60, "fun": 55, "social": 55, "bladder": 55}


def _block(intent: str, atoms: list[str], start: int, dur: int) -> dict:
    return {"intent": intent, "atoms": atoms, "start_min": start, "dur_min": dur}


class NeedsPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = ws.WorldState(Path(tmp.name) / "world.json")
        self.aid = "np1"
        ag = self.w.get_agent(self.aid, "Test", "socialite")
        ag["needs"] = dict(NEEDS)
        ag["sleep_debt_min"] = 0
        ag["food_stock"] = []
        ag["meal_fed_day"] = None
        ag["meal_fed_credit"] = 0

    def test_integrate_splits_work_then_meal(self) -> None:
        """Catch-up tek intent'e yazılmaz: iş + öğün ayrı dilim."""
        agenda = {
            "blocks": [
                _block("is", ["pc_surf"], 600, 30),
                _block("meal", ["ye_masa"], 630, 30),
            ]
        }
        ag = self.w.get_agent(self.aid)
        ag["meal_fed_credit"] = 1
        before = dict(ag["needs"])
        self.w.integrate_needs(self.aid, "2026-12-15", 600, 660, agenda, catalog=CATALOG)
        after = ag["needs"]
        # Öğün credit ile doyurduğu için hunger artmalı (yalnız iş olsaydı düşerdi)
        self.assertGreater(after["hunger"], before["hunger"])

    def test_meal_fed_day_does_not_satiate_later_meal(self) -> None:
        """meal_fed_day gün boyu doyurmaz; ikinci öğün stoksuz aç kalır."""
        ag = self.w.get_agent(self.aid)
        ag["meal_fed_day"] = "2026-12-15"
        ag["food_stock"] = []
        ag["needs"]["hunger"] = 50
        agenda = {"blocks": [_block("meal", ["ye_masa"], 710, 30)]}
        self.w.integrate_needs(self.aid, "2026-12-15", 710, 740, agenda, catalog=CATALOG)
        self.assertLess(self.w.get_agent(self.aid)["needs"]["hunger"], 50)

    def test_meal_stock_alone_does_not_raise_hunger(self) -> None:
        """Integrate stok peek etmez — stok yalnız executor/hard relief düşürür."""
        ag = self.w.get_agent(self.aid)
        ag["food_stock"] = [{"item": "pilav", "portions": 1}]
        ag["meal_fed_credit"] = 0
        ag["needs"]["hunger"] = 50
        agenda = {"blocks": [_block("meal", ["ye_masa"], 710, 30)]}
        self.w.integrate_needs(self.aid, "2026-12-15", 710, 740, agenda, catalog=CATALOG)
        self.assertLess(ag["needs"]["hunger"], 50)
        self.assertEqual(ag["food_stock"][0]["portions"], 1)

    def test_meal_credit_raises_hunger(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["food_stock"] = []
        ag["meal_fed_credit"] = 1
        ag["needs"]["hunger"] = 50
        agenda = {"blocks": [_block("meal", ["ye_masa"], 710, 30)]}
        self.w.integrate_needs(self.aid, "2026-12-15", 710, 740, agenda, catalog=CATALOG)
        self.assertGreater(ag["needs"]["hunger"], 50)
        self.assertEqual(int(ag.get("meal_fed_credit") or 0), 0)

    def test_critical_bladder_backdates_timer(self) -> None:
        """Mesane ≤10 ve since yoksa süre geriye yazılır → aynı tick'te çözülebilir."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 0
        ag["age"] = 30
        agenda = {"blocks": [_block("sleep", ["uyu"], 1100, 300)]}
        ag["_needs_asleep"] = True
        ag.pop("bladder_hard_since_abs", None)
        ag.pop("bladder_hard_relieved", None)
        ag.pop("bladder_sleep_resolved", None)
        ag.pop("bladder_sleep_hold", None)

        class _Toilet:
            def random(self) -> float:
                return 0.08

        applied = self.w.apply_body_interrupt_relief(
            self.aid, "2026-12-15", 1125, agenda=agenda,
            sleep_bladder_rng=_Toilet(),  # type: ignore[arg-type]
        )
        self.assertEqual(applied, ["bladder_night_toilet"])
        self.assertGreater(ag["needs"]["bladder"], 40)

    def test_sleep_bladder_hold_until_morning(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 20
        ag["age"] = 28
        ag["health"] = 90
        ag["illness"] = 0
        agenda = {"blocks": [_block("sleep", ["uyu"], 1100, 300)]}
        ag["_needs_asleep"] = True
        ag["bladder_hard_since_abs"] = ws._abs_min("2026-12-15", 1100)

        class _Hold:
            def random(self) -> float:
                return 0.99

        applied = self.w.apply_body_interrupt_relief(
            self.aid, "2026-12-15", 1125, agenda=agenda,
            sleep_bladder_rng=_Hold(),  # type: ignore[arg-type]
        )
        self.assertEqual(applied, ["bladder_sleep_hold"])
        self.assertLessEqual(self.w.get_agent(self.aid)["needs"]["bladder"], 25)
        self.assertTrue(ag.get("bladder_sleep_hold"))

    def test_sleep_bladder_night_toilet(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 12
        ag["age"] = 55
        agenda = {"blocks": [_block("sleep", ["uyu"], 1100, 300)]}
        ag["_needs_asleep"] = True
        ag["bladder_hard_since_abs"] = ws._abs_min("2026-12-15", 1100)

        class _Toilet:
            def random(self) -> float:
                return 0.05  # kaza eşiğinin üstü, tuvalet bandında

        # p_acc düşük (~0.02) → 0.05 tuvalet
        applied = self.w.apply_body_interrupt_relief(
            self.aid, "2026-12-15", 1125, agenda=agenda,
            sleep_bladder_rng=_Toilet(),  # type: ignore[arg-type]
        )
        self.assertEqual(applied, ["bladder_night_toilet"])
        self.assertGreater(ag["needs"]["bladder"], 50)
        ids = [t["id"] for t in ag.get("thoughts") or []]
        self.assertIn("bladder_night", ids)
        rich = ag.get("_day_rich_events") or []
        self.assertTrue(any(e.get("ref") == "bladder_night_toilet:2026-12-15" for e in rich))
        evs = self.w.body_events_for(self.aid, "2026-12-15", 1125, agenda=agenda)
        # aynı tick'te tekrar resolve yok; night toilet zaten relieved —
        # body_events bir sonraki çağrıda hard basmaz (relieved). İlk çağrıda
        # apply+emit birlikte: yeniden çağrı relief'siz. Gece tuvalet sinyali
        # apply anında üretildi; burada relieved olduğu için hard yok — OK.
        self.assertFalse(any(e.get("kind") == "bladder_hard" for e in evs))

    def test_sleep_bladder_accident(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 5
        ag["needs"]["hygiene"] = 70
        ag["age"] = 70
        ag["illness"] = 60
        ag["health"] = 40
        agenda = {"blocks": [_block("sleep", ["uyu"], 1100, 300)]}
        ag["_needs_asleep"] = True
        ag["bladder_hard_since_abs"] = ws._abs_min("2026-12-15", 1100)

        class _Acc:
            def random(self) -> float:
                return 0.0  # her zaman kaza bandı

        hy_before = ag["needs"]["hygiene"]
        applied = self.w.apply_body_interrupt_relief(
            self.aid, "2026-12-15", 1125, agenda=agenda,
            sleep_bladder_rng=_Acc(),  # type: ignore[arg-type]
        )
        self.assertEqual(applied, ["bladder_sleep_accident"])
        self.assertGreater(ag["needs"]["bladder"], 50)
        self.assertLess(ag["needs"]["hygiene"], hy_before)
        ids = [t["id"] for t in ag.get("thoughts") or []]
        self.assertIn("bladder_accident", ids)

    def test_sleep_bladder_body_event_on_night_toilet(self) -> None:
        """Gece tuvalet tick'inde OLED bladder_hard basılır."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 10
        ag["age"] = 50
        agenda = {"blocks": [_block("sleep", ["uyu"], 1100, 300)]}
        ag["_needs_asleep"] = True
        ag["bladder_hard_since_abs"] = ws._abs_min("2026-12-15", 1100)
        ag.pop("bladder_hard_relieved", None)
        ag.pop("bladder_sleep_resolved", None)
        ag.pop("bladder_sleep_hold", None)

        class _Toilet:
            def random(self) -> float:
                return 0.08

        evs = self.w.body_events_for(
            self.aid, "2026-12-15", 1125, agenda=agenda,
            sleep_bladder_rng=_Toilet(),  # type: ignore[arg-type]
        )
        self.assertTrue(ag.get("bladder_hard_relieved"))
        self.assertTrue(any(e.get("kind") == "bladder_hard" for e in evs))

    def test_hard_timer_crosses_midnight(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 20
        # Absolute: dün 1430'da başladı
        ag["bladder_hard_since_abs"] = ws._abs_min("2026-12-14", 1430)
        # Dakika 10'u kapsayan uyanık blok (gece penceresi sanılmasın)
        agenda = {"blocks": [_block("hobi", ["kitap"], 0, 60)]}
        applied = self.w.apply_body_interrupt_relief(
            self.aid, "2026-12-15", 10, agenda=agenda
        )
        # 1430 → 1440+10 = 20 dk ≥ 12, uyanık → relief
        self.assertIn("bladder_hard_relief", applied)
        self.assertGreater(self.w.get_agent(self.aid)["needs"]["bladder"], 50)

    def test_sleep_energy_capped_at_target(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["sleep_debt_min"] = 400  # düşük target
        ag["needs"]["energy"] = 30
        target = slm.energy_target(400, 0, 0)
        agenda = {"blocks": [_block("sleep", ["uyu"], 1100, 300)]}
        self.w.integrate_needs(self.aid, "2026-12-15", 1100, 1340, agenda)
        e = self.w.get_agent(self.aid)["needs"]["energy"]
        self.assertLessEqual(e, target)
        self.assertGreater(e, 30)

    def test_skip_agenda_needs_stable(self) -> None:
        ag = self.w.get_agent(self.aid)
        snap = dict(ag["needs"])
        agenda = {
            "blocks": [
                _block("meal", ["ye_masa"], 525, 25),
                _block("meal", ["ye_masa"], 710, 25),
                _block("meal", ["ye_masa"], 1010, 30),
                _block("hijyen", ["tuvalet"], 770, 15),
                _block("sleep", ["uyu"], 1100, 340),
            ]
        }
        self.w.step_day(
            self.aid,
            "2026-12-16",
            traits={k: 0.5 for k in pers.TRAIT_KEYS},
            agenda=agenda,
            social_contacts_today=2,
            catalog=CATALOG,
            skip_sleep=True,
            skip_agenda_needs=True,
        )
        after = self.w.get_agent(self.aid)["needs"]
        for k in ("hunger", "hygiene", "fun", "social", "bladder"):
            self.assertEqual(after[k], snap[k], k)

    def test_needs_delta_clips_pre_sleep(self) -> None:
        ag = self.w.get_agent(self.aid)
        day = "2026-12-15"
        # Akşam yemeği öncesi düşük, sonra yüksek — uyku trendi bunu görmemeli
        ag["needs_hist"] = [
            {"d": day, "m": 1000, "n": {k: 40 for k in ws.WorldState.NEEDS_TREND_KEYS}},
            {"d": day, "m": 1080, "n": {k: 80 for k in ws.WorldState.NEEDS_TREND_KEYS}},
            {"d": day, "m": 1120, "n": {k: 78 for k in ws.WorldState.NEEDS_TREND_KEYS}},
        ]
        ag["needs"] = {k: 76 for k in ws.WorldState.NEEDS_TREND_KEYS}
        agenda = {
            "blocks": [
                _block("meal", ["ye_masa"], 1010, 30),
                _block("sleep", ["uyu"], 1100, 340),
            ]
        }
        d = self.w.needs_delta(self.aid, day, 1140, 60, agenda=agenda)
        self.assertIsNotNone(d)
        # Taban yatış (≥1100) sonrası → küçük pencere, hunger sıçraması yok
        self.assertLess(abs(d["delta"]["hunger"]), 10)

    def test_hunger_hard_relief_clears_hysteresis_and_can_reenter(self) -> None:
        """Stoksuz hard relief veto-üstü çıkar; band dışına çıkınca kilit açılır."""
        import need_policy as npol
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 0
        ag["food_stock"] = []
        ag["_needs_asleep"] = False
        ag["hunger_hard_since_abs"] = ws._abs_min("2026-12-15", 600) - 20
        agenda = {"blocks": [_block("is", ["pc_surf"], 600, 240)]}
        applied = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 700, agenda=agenda)
        self.assertIn("hunger_hard_relief", applied)
        self.assertGreater(ag["needs"]["hunger"], npol.VETO_CLEAR_ABOVE)
        self.assertTrue(ag.get("hunger_hard_relieved"))
        applied2 = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 701, agenda=agenda)
        self.assertNotIn("hunger_hard_relief", applied2)
        self.assertFalse(ag.get("hunger_hard_relieved"))
        ag["needs"]["hunger"] = 0
        applied3 = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 720, agenda=agenda)
        self.assertIn("hunger_hard_relief", applied3)

    def test_hunger_hard_relief_does_not_add_meal_credit(self) -> None:
        """Hard relief hunger boost'u öğün kredisi üretmez (çift doyurma yok)."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 0
        ag["food_stock"] = [{"item": "çorba", "portions": 1}]
        ag["_needs_asleep"] = False
        ag["meal_fed_credit"] = 0
        ag["hunger_hard_since_abs"] = ws._abs_min("2026-12-15", 600) - 20
        agenda = {"blocks": [_block("is", ["pc_surf"], 600, 240)]}
        applied = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 700, agenda=agenda)
        self.assertIn("hunger_hard_relief", applied)
        self.assertEqual(int(ag.get("meal_fed_credit") or 0), 0)
        self.assertEqual(ag["food_stock"], [])

    def test_bladder_stale_relieved_does_not_block(self) -> None:
        """Veto içinde kalan bladder_hard_relieved yeni relief'i engellemez."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 0
        ag["_needs_asleep"] = False
        ag["bladder_hard_relieved"] = True
        ag["bladder_hard_since_abs"] = ws._abs_min("2026-12-15", 600) - 20
        agenda = {"blocks": [_block("hobi", ["kitap"], 600, 240)]}
        applied = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 700, agenda=agenda)
        self.assertIn("bladder_hard_relief", applied)
        self.assertGreater(ag["needs"]["bladder"], 50)

    def test_away_blocks_hard_relief(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["presence"] = "away"
        ag["needs"]["hunger"] = 0
        ag["needs"]["bladder"] = 0
        ag["_needs_asleep"] = False
        ag["hunger_hard_since_abs"] = ws._abs_min("2026-12-15", 600) - 20
        ag["bladder_hard_since_abs"] = ws._abs_min("2026-12-15", 600) - 20
        agenda = {"blocks": [_block("is", ["pc_surf"], 600, 240)]}
        applied = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 700, agenda=agenda)
        self.assertEqual(applied, [])
        self.assertEqual(ag["needs"]["hunger"], 0)

    def test_order_cheap_feeds(self) -> None:
        ag = self.w.get_agent(self.aid)
        # Normal menüye yetmez, ucuz menüye yeter
        ag["money"] = int(ws.MEAL_COST_CHEAP) + 5
        ag["rent_due_in_days"] = 7
        ag["food_stock"] = []
        ag["meal_fed_credit"] = 0
        res = self.w.consume_or_order_meal(self.aid, "2026-12-15", "oglen_yemegi")
        self.assertEqual(res["mode"], "order_cheap")
        self.assertGreaterEqual(int(ag.get("meal_fed_credit") or 0), 1)
        self.assertEqual(ag.get("meal_fed_day"), "2026-12-15")

    def test_food_order_not_treated_as_inventory_item(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["last_sim_day"] = "2026-12-16"
        ag["orders"] = [{
            "id": "food-x",
            "kind": "food",
            "item": "Pilav",
            "shop": "Lokanta",
            "price": 220,
            "status": "teslim",
            "delivered_day": "2026-12-15",
        }]
        ag["debt"] = 2500
        ag["money"] = 50
        self.w._queue_inventory_lived(ag, "2026-12-16")
        self.assertIsNone(ag.get("_item_use_pending"))
        sale = ag.get("_distress_sale_pending")
        self.assertTrue(sale is None or sale.get("id") != "food-x")

    def test_integrate_with_empty_agenda_moves_needs(self) -> None:
        """Ajandasız/gece varsayılanı: needs donmaz."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 80
        before = ag["needs"]["hunger"]
        self.w.integrate_needs(self.aid, "2026-12-15", 600, 720, {"blocks": []}, catalog=CATALOG)
        self.assertNotEqual(ag["needs"]["hunger"], before)

    def test_is_meal_block_ssot(self) -> None:
        self.assertTrue(agm.is_meal_block(_block("yemek", [], 700, 30)))
        self.assertTrue(agm.is_meal_block(_block("hobi", ["atistir"], 700, 30)))
        self.assertFalse(agm.is_meal_block(_block("hobi", ["kitap"], 700, 30)))

    def test_meal_soon_boundary_and_unfeedable(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["money"] = 0
        ag["food_stock"] = []
        ag["meal_fed_credit"] = 0
        agenda = {"blocks": [_block("meal", ["ye_masa"], 735, 25)]}
        # 31 dk önce — ufuk dışı
        self.assertFalse(self.w._meal_soon(agenda, 703, ag=ag, day="2026-12-15"))
        # 30 dk içinde ama parasız/stoksuz — erteleme yok
        self.assertFalse(self.w._meal_soon(agenda, 710, ag=ag, day="2026-12-15"))
        ag["money"] = 500
        self.assertTrue(self.w._meal_soon(agenda, 710, ag=ag, day="2026-12-15"))

    def test_harm_minutes_linear_crossing(self) -> None:
        # 50'den -0.1/dk ile 30 eşiğine 200 dk'da iner; harm yalnız son 0?
        # start=50, th=30, rate=-0.1 → cross at (30-50)/(-0.1)=200; below only after
        self.assertEqual(npol.harm_minutes(50, -0.1, 100, 30), 0.0)
        self.assertEqual(npol.harm_minutes(50, -0.1, 250, 30), 50.0)
        self.assertEqual(npol.harm_minutes(20, -0.1, 60, 30), 60.0)
        self.assertEqual(npol.harm_minutes(20, 0.2, 100, 30), 50.0)

    def test_neglect_not_overcounted_on_long_segment(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 50  # harm <30
        ag["need_track_day"] = "2026-12-15"
        ag["neglect_min"] = {k: 0 for k in npol.NEED_KEYS}
        ag["need_min"] = {k: 100 for k in npol.NEED_KEYS}
        agenda = {"blocks": [_block("is", ["pc_surf"], 600, 360)]}
        self.w.integrate_needs(self.aid, "2026-12-15", 600, 960, agenda, catalog=CATALOG)
        # 50 + (-0.08*work?)*360 — iş rate hunger -0.08 → 50-28.8=21.2; cross 30 at (30-50)/(-0.08)=250
        # harm minutes ≈ 360-250 = 110, not full 360
        neglect = int((ag.get("neglect_min") or {}).get("hunger") or 0)
        self.assertLess(neglect, 200)
        self.assertGreater(neglect, 50)

    def test_bladder_hard_event_once_while_veto_holds(self) -> None:
        """Aynı mesane krizinde cihaz her senkronda yeniden banyoya çekilmesin."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 20
        ag["_needs_asleep"] = False
        ag["presence"] = "home"
        agenda = {"blocks": [_block("hijyen", ["dus"], 600, 30)]}
        first = self.w.body_events_for(self.aid, "2026-12-15", 610, agenda=agenda)
        second = self.w.body_events_for(self.aid, "2026-12-15", 611, agenda=agenda)
        self.assertTrue(any(e.get("kind") == "bladder_hard" for e in first), first)
        self.assertFalse(any(e.get("kind") == "bladder_hard" for e in second), second)

    def test_hunger_hard_event_once_while_veto_holds(self) -> None:
        """Aynı açlık krizinde yemek kesicisi her senkronda tekrarlanmasın."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 20
        ag["_needs_asleep"] = False
        ag["presence"] = "home"
        ag["food_stock"] = [{"item": "çorba", "portions": 1}]
        agenda = {"blocks": [_block("hobi", ["kitap"], 600, 40)]}
        first = self.w.body_events_for(self.aid, "2026-12-15", 610, agenda=agenda)
        second = self.w.body_events_for(self.aid, "2026-12-15", 611, agenda=agenda)
        self.assertTrue(any(e.get("kind") == "hunger_hard" for e in first), first)
        self.assertFalse(any(e.get("kind") == "hunger_hard" for e in second), second)

    def test_bladder_relief_does_not_reemit_after_first_signal(self) -> None:
        """İlk sinyal gittiyse 12 dk sonraki rahatlama banyoyu tekrar başlatmasın."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 20
        ag["_needs_asleep"] = False
        ag["presence"] = "home"
        agenda = {"blocks": [_block("hijyen", ["dus"], 600, 30)]}
        first = self.w.body_events_for(self.aid, "2026-12-15", 610, agenda=agenda)
        later = self.w.body_events_for(self.aid, "2026-12-15", 622, agenda=agenda)
        self.assertTrue(any(e.get("kind") == "bladder_hard" for e in first), first)
        self.assertGreater(ag["needs"]["bladder"], npol.VETO_CLEAR_ABOVE)
        self.assertFalse(any(e.get("kind") == "bladder_hard" for e in later), later)

    def test_bladder_hard_event_again_after_recover(self) -> None:
        """Mesane toparlanıp yeniden düşünce yeni kriz sinyali gitsin."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["bladder"] = 20
        ag["_needs_asleep"] = False
        ag["presence"] = "home"
        agenda = {"blocks": [_block("hobi", ["kitap"], 600, 80)]}
        self.w.body_events_for(self.aid, "2026-12-15", 610, agenda=agenda)
        ag["needs"]["bladder"] = 70
        self.w.body_events_for(self.aid, "2026-12-15", 620, agenda=agenda)
        ag["needs"]["bladder"] = 18
        again = self.w.body_events_for(self.aid, "2026-12-15", 640, agenda=agenda)
        self.assertTrue(any(e.get("kind") == "bladder_hard" for e in again), again)

    def test_relief_emits_body_event(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 0
        ag["food_stock"] = []
        ag["money"] = 0
        ag["_needs_asleep"] = False
        ag["hunger_hard_since_abs"] = ws._abs_min("2026-12-15", 600) - 20
        agenda = {"blocks": [_block("is", ["pc_surf"], 600, 240)]}
        evs = self.w.body_events_for(self.aid, "2026-12-15", 700, agenda=agenda)
        self.assertTrue(any(e.get("kind") == "hunger_hard" for e in evs))
        self.assertGreater(ag["needs"]["hunger"], npol.VETO_CLEAR_ABOVE)

    def test_kapida_food_preferred_on_hunger_hard(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 0
        ag["food_stock"] = []
        ag["money"] = 0
        ag["_needs_asleep"] = False
        ag["presence"] = "home"
        ag["hunger_hard_since_abs"] = ws._abs_min("2026-12-15", 600) - 20
        ag["orders"] = [{
            "id": "food-kapida",
            "kind": "food",
            "item": "Pilav",
            "shop": "X",
            "status": "kapida",
            "price": 220,
        }]
        agenda = {"blocks": [_block("is", ["pc_surf"], 600, 240)]}
        applied = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 700, agenda=agenda)
        self.assertIn("hunger_hard_relief", applied)
        self.assertEqual(ag["orders"][0]["status"], "yendi")
        self.assertEqual(ag["food_stock"], [])  # porsiyon yenmiş
        self.assertGreaterEqual(ag["needs"]["hunger"], 55)

    def test_out_unpaid_no_stock(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["money"] = 0
        ag["last_sim_day"] = "2026-12-15"
        ag["food_stock"] = []
        agenda = {
            "blocks": [{
                "intent": "out",
                "atoms": ["disari"],
                "start_min": 700,
                "dur_min": 40,
                "place": "Köşe bakkal",
            }]
        }
        self.w.settle_out_costs(self.aid, "2026-12-15", agenda, minute=740)
        self.assertEqual(ag["food_stock"], [])
        self.assertEqual(ag["money"], 0)

    def test_veto_exit_clears_since(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 50
        ag["hunger_hard_since_abs"] = 999
        ag["_needs_asleep"] = False
        agenda = {"blocks": [_block("is", ["pc_surf"], 600, 240)]}
        self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 700, agenda=agenda)
        self.assertIsNone(ag.get("hunger_hard_since_abs"))

    def test_dm_need_credit_warm_sender_and_recipient(self) -> None:
        """Lived DM aynı tick'te social (+fun) doldurur; alıcı scale ile."""
        peer = "np2"
        sender = self.w.get_agent(self.aid)
        recip = self.w.get_agent(peer, "Peer", "socialite")
        sender["needs"]["social"] = 20
        sender["needs"]["fun"] = 40
        recip["needs"]["social"] = 20
        recip["needs"]["fun"] = 40
        day = "2026-12-17"
        rs = self.w.apply_dm_need_credit(self.aid, day, tone="warm", role="sender")
        rr = self.w.apply_dm_need_credit(peer, day, tone="warm", role="recipient")
        self.assertTrue(rs["applied"])
        self.assertEqual(rs["social"], npol.DM_SOCIAL_BY_TONE["warm"]["social"])
        self.assertEqual(rs["fun"], npol.DM_SOCIAL_BY_TONE["warm"]["fun"])
        self.assertEqual(sender["needs"]["social"], 20 + rs["social"])
        self.assertEqual(sender["days_without_social"], 0)
        expect_r_s = int(round(npol.DM_SOCIAL_BY_TONE["warm"]["social"] * npol.DM_SOCIAL_RECIPIENT_SCALE))
        expect_r_f = int(round(npol.DM_SOCIAL_BY_TONE["warm"]["fun"] * npol.DM_SOCIAL_RECIPIENT_SCALE))
        self.assertEqual(rr["social"], expect_r_s)
        self.assertEqual(rr["fun"], expect_r_f)
        self.assertEqual(recip["needs"]["social"], 20 + expect_r_s)

    def test_dm_need_credit_day_cap(self) -> None:
        """Spam günlük tavanı aşamaz; fun da kotaya göre kısalır."""
        ag = self.w.get_agent(self.aid)
        ag["needs"]["social"] = 10
        ag["needs"]["fun"] = 10
        day = "2026-12-17"
        total_s = 0
        while True:
            r = self.w.apply_dm_need_credit(self.aid, day, tone="warm", role="sender")
            if not r["applied"]:
                self.assertTrue(r.get("capped"))
                break
            total_s += r["social"]
            if total_s > npol.DM_SOCIAL_DAY_CAP + 20:
                self.fail("cap aşılmamalıydı")
        self.assertLessEqual(total_s, npol.DM_SOCIAL_DAY_CAP)
        self.assertLessEqual(int(ag.get("dm_social_credit") or 0), npol.DM_SOCIAL_DAY_CAP)
        # Yeni gün kotayı sıfırlar
        r2 = self.w.apply_dm_need_credit(self.aid, "2026-12-18", tone="warm", role="sender")
        self.assertTrue(r2["applied"])
        self.assertGreater(r2["social"], 0)

    def test_dm_need_credit_hurt_fun_penalty(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["social"] = 50
        ag["needs"]["fun"] = 50
        r = self.w.apply_dm_need_credit(self.aid, "2026-12-17", tone="hurt", role="sender")
        self.assertTrue(r["applied"])
        self.assertEqual(r["social"], npol.DM_SOCIAL_BY_TONE["hurt"]["social"])
        self.assertEqual(r["fun"], npol.DM_SOCIAL_BY_TONE["hurt"]["fun"])
        self.assertEqual(ag["needs"]["fun"], 50 + npol.DM_SOCIAL_BY_TONE["hurt"]["fun"])

    def test_dm_need_credit_dead_skipped(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["alive"] = False
        ag["needs"]["social"] = 10
        r = self.w.apply_dm_need_credit(self.aid, "2026-12-17", tone="warm", role="sender")
        self.assertFalse(r["applied"])
        self.assertEqual(ag["needs"]["social"], 10)


if __name__ == "__main__":
    unittest.main()
