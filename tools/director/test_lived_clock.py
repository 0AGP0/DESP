#!/usr/bin/env python3
"""Yaşanan saat: gece muhasebe, gündüz mutasyon; uyurken evcil/lüks yok."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import personality as pers  # noqa: E402
import world_sim as ws  # noqa: E402

AGENDA = {
    "blocks": [
        {"start_min": 430, "dur_min": 30, "intent": "uyanma", "atoms": ["yika"]},
        {"start_min": 480, "dur_min": 40, "intent": "kahvalti", "atoms": ["ye_masa"]},
        {"start_min": 600, "dur_min": 180, "intent": "work_desk", "atoms": ["pc_is", "ders"]},
        {"start_min": 800, "dur_min": 40, "intent": "meal", "atoms": ["ye_masa"]},
        {"start_min": 900, "dur_min": 90, "intent": "leisure", "atoms": ["pc_surf", "dizi"]},
        {"start_min": 1200, "dur_min": 40, "intent": "meal", "atoms": ["ye_masa"]},
        {"start_min": 1130, "dur_min": 310, "intent": "sleep", "atoms": ["uyu"]},
    ]
}


class LivedClockTests(unittest.TestCase):
    def test_sleeping_midnight_does_not_adopt_or_spend(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["money"] = 20000
            ag["last_sim_day"] = "2026-12-16"
            traits = pers.normalize_traits({"spending_drive": 0.95, "impulsivity": 0.2, "orderliness": 0.8})
            before = int(ag["money"])
            w.step_day("a1", "2026-12-17", traits=traits, agenda=AGENDA, skip_sleep=True, skip_agenda_needs=True)
            w.apply_due_lived_actions("a1", "2026-12-17", 5, agenda=AGENDA, traits=traits)
            self.assertIsNone(ag.get("pet"))
            self.assertEqual(int(ag["money"]), before)
            rich = w.take_rich_events("a1")
            self.assertFalse(any(str(e.get("ref") or "").startswith(("pet_", "luxury:", "gamble:")) for e in rich))

    def test_after_wake_money_and_journal_share_minute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["money"] = 20000
            ag["last_sim_day"] = "2026-12-16"
            w.adopt_pet("a1", "2026-12-10", "balık", name="Mırnav")
            w.take_rich_events("a1")
            traits = pers.normalize_traits({"spending_drive": 0.9})
            before = int(ag["money"])
            w.step_day("a1", "2026-12-17", traits=traits, agenda=AGENDA, skip_sleep=True)
            w.apply_due_lived_actions("a1", "2026-12-17", 5, agenda=AGENDA, traits=traits)
            self.assertEqual(int(ag["money"]), before)
            w.apply_due_lived_actions("a1", "2026-12-17", 900, agenda=AGENDA, traits=traits)
            rich = w.take_rich_events("a1")
            care = [e for e in rich if e.get("ref") == "pet_care:2026-12-17"]
            self.assertTrue(care)
            self.assertGreaterEqual(int(care[0]["minute"]), 430)
            self.assertLess(int(ag["money"]), before)
            money_after = int(ag["money"])
            w.apply_due_lived_actions("a1", "2026-12-17", 901, agenda=AGENDA, traits=traits)
            self.assertEqual(int(ag["money"]), money_after)

    def test_cargo_arrival_uses_eta_minute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["last_sim_day"] = "2026-12-16"
            w.step_day("a1", "2026-12-17", skip_sleep=True)
            ag["orders"] = [{
                "id": "o9", "day": "2026-12-17", "item": "Kitap", "shop": "Dükkân",
                "price": 400, "status": "yolda", "ordered_min": 600, "eta_min": 45,
            }]
            # Uyku penceresinde varış: kapıda kalır (alma uyanık andır)
            sleep_ag = {
                "blocks": [
                    {"start_min": 600, "dur_min": 100, "intent": "sleep", "atoms": ["uyu"]},
                ]
            }
            w.apply_due_lived_actions("a1", "2026-12-17", 644, agenda=sleep_ag)
            self.assertEqual(ag["orders"][0]["status"], "yolda")
            w.apply_due_lived_actions("a1", "2026-12-17", 645, agenda=sleep_ag)
            self.assertEqual(ag["orders"][0]["status"], "kapida")
            rich = w.take_rich_events("a1")
            door = [e for e in rich if e.get("ref") == "at_door:o9"]
            self.assertEqual(len(door), 1)
            self.assertEqual(int(door[0]["minute"]), 645)

    def test_door_take_stamps_ack_minute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["orders"] = [{
                "id": "o3", "day": "2026-12-17", "item": "Kupa", "shop": "Dükkân",
                "price": 200, "status": "kapida",
            }]
            w.ack_door_take("a1", "2026-12-17", parcel=True, minute=702)
            rich = w.take_rich_events("a1")
            taken = [e for e in rich if e.get("ref") == "delivered:o3"]
            self.assertEqual(int(taken[0]["minute"]), 702)

    def test_auto_take_waits_until_after_arrival_minute(self) -> None:
        """Kapıya varış ile alma aynı dakikaya yığılmasın."""
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["last_sim_day"] = "2026-12-16"
            awake = {
                "blocks": [
                    {"start_min": 480, "dur_min": 400, "intent": "is", "atoms": ["pc_is"]},
                ]
            }
            w.step_day("a1", "2026-12-17", skip_sleep=True, agenda=awake)
            ag["orders"] = [{
                "id": "o7", "day": "2026-12-17", "item": "Kitap", "shop": "Dükkân",
                "price": 400, "status": "yolda", "ordered_min": 600, "eta_min": 45,
            }]
            w.apply_due_lived_actions("a1", "2026-12-17", 645, agenda=awake)
            self.assertEqual(ag["orders"][0]["status"], "kapida")
            w.apply_due_lived_actions("a1", "2026-12-17", 646, agenda=awake)
            self.assertEqual(ag["orders"][0]["status"], "teslim")
            rich = w.take_rich_events("a1")
            door = [e for e in rich if e.get("ref") == "at_door:o7"]
            taken = [e for e in rich if e.get("ref") == "delivered:o7"]
            self.assertEqual(int(door[0]["minute"]), 645)
            self.assertEqual(int(taken[0]["minute"]), 646)


if __name__ == "__main__":
    unittest.main()
