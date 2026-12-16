"""İhtiyaç SSOT mimarisi: integrate, meal session, uyku relief, enerji, trend clip."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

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
        self.w.get_agent(self.aid)["food_stock"] = [
            {"item": "çorba", "portions": 1, "restaurant": "X"}
        ]
        before = dict(self.w.get_agent(self.aid)["needs"])
        self.w.integrate_needs(self.aid, "2026-12-15", 600, 660, agenda, catalog=CATALOG)
        after = self.w.get_agent(self.aid)["needs"]
        # Öğün doyurduğu için hunger artmalı (yalnız iş olsaydı düşerdi)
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

    def test_meal_with_stock_raises_hunger(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["food_stock"] = [{"item": "pilav", "portions": 1}]
        ag["needs"]["hunger"] = 50
        agenda = {"blocks": [_block("meal", ["ye_masa"], 710, 30)]}
        self.w.integrate_needs(self.aid, "2026-12-15", 710, 740, agenda, catalog=CATALOG)
        self.assertGreater(self.w.get_agent(self.aid)["needs"]["hunger"], 50)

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


if __name__ == "__main__":
    unittest.main()
