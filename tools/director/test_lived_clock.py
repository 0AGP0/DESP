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

    def test_medicine_lived_reduces_illness_rise_and_logs_minute(self) -> None:
        """Gün başında pending yazılan ilaç gün içinde alınınca hastalık artışını telafi etmeli ve dakikayı yazmalı."""
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Refik", "night_owl")
            ag["money"] = 5000
            ag["illness"] = 45
            ag["immunity"] = 20
            ag["needs"]["energy"] = 80
            ag["last_sim_day"] = "2026-12-25"
            agenda = {
                "blocks": [
                    {"start_min": 600, "dur_min": 20, "intent": "hijyen", "atoms": ["tuvalet", "yika"]},
                    {"start_min": 620, "dur_min": 400, "intent": "hobi", "atoms": ["kitap"]},
                    {"start_min": 1120, "dur_min": 320, "intent": "sleep", "atoms": ["uyu"]},
                ]
            }
            w.step_day("a1", "2026-12-26", skip_sleep=True, agenda=agenda)
            illness_before_med = ag["illness"]
            w.apply_due_lived_actions("a1", "2026-12-26", 605, agenda=agenda)
            self.assertEqual(ag.get("meds_day"), "2026-12-26")
            self.assertLess(ag["illness"], illness_before_med)
            med_econ = [e for e in ag["economy_log"] if e.get("kind") == "medicine"]
            self.assertTrue(med_econ and med_econ[-1].get("minute") == 600, med_econ)
            rich = w.take_rich_events("a1")
            med_ev = [e for e in rich if e.get("ref") == "med:2026-12-26"]
            self.assertTrue(med_ev and int(med_ev[0]["minute"]) == 600, med_ev)

    def test_wait_mode_medicine_and_pet_stamp_real_minute(self) -> None:
        """Plan beklenirken (agenda=None) uyanık dakikada ilaç ve evcil bakımı 0 değil gerçek dakikayla yazılmalı."""
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Refik", "night_owl")
            ag["money"] = 5000
            ag["illness"] = 50
            ag["last_sim_day"] = "2026-12-25"
            w.adopt_pet("a1", "2026-12-20", "balık", name="Mırnav")
            ag["_continuity_win"] = {"bedtime": 1130, "wake": 600, "morning_only": True}
            w.step_day("a1", "2026-12-26", skip_sleep=True, agenda=None)
            w.take_rich_events("a1")
            w.apply_due_lived_actions("a1", "2026-12-26", 615, agenda=None)
            rich = w.take_rich_events("a1")
            med_ev = [e for e in rich if e.get("ref") == "med:2026-12-26"]
            pet_ev = [e for e in rich if e.get("ref") == "pet_care:2026-12-26"]
            self.assertTrue(med_ev and int(med_ev[0]["minute"]) == 615, med_ev)
            self.assertTrue(pet_ev and int(pet_ev[0]["minute"]) == 615, pet_ev)
            med_econ = [e for e in ag["economy_log"] if e.get("kind") == "medicine"]
            self.assertTrue(med_econ and med_econ[-1].get("minute") == 615, med_econ)

    def test_wait_day_pet_uses_cast_traits_not_missing_agent_traits(self) -> None:
        """Plansız günde evcil zarı çağıranın kişiliğini kullanır; tür/ad LLM teklifinden gelir."""
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["life_start_day"] = "2026-11-01"
            ag["last_sim_day"] = "2026-11-15"
            ag["money"] = 20000
            ag["debt"] = 0
            ag["mood"] = 70
            ag["pet"] = None
            ag["_continuity_win"] = {"bedtime": 1320, "wake": 480, "morning_only": True}
            w.step_day("a1", "2026-11-16", skip_sleep=True, agenda=None, wait_day=True)
            traits = pers.normalize_traits({"spending_drive": 1.0})
            w.apply_due_lived_actions("a1", "2026-11-16", 600, agenda=None, traits=traits)
            self.assertIsNone(ag.get("pet"))
            self.assertTrue(ag.get("pet_offer_pending"))

        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["life_start_day"] = "2026-11-01"
            ag["last_sim_day"] = "2026-11-15"
            ag["money"] = 20000
            ag["debt"] = 0
            ag["mood"] = 70
            ag["pet"] = None
            ag["_pending_pet_offer"] = {"species": "muhabbet kuşu", "name": "Cıvıltı"}
            ag["_continuity_win"] = {"bedtime": 1320, "wake": 480, "morning_only": True}
            w.step_day("a1", "2026-11-16", skip_sleep=True, agenda=None, wait_day=True)
            traits = pers.normalize_traits({"spending_drive": 1.0})
            w.apply_due_lived_actions("a1", "2026-11-16", 600, agenda=None, traits=traits)
            self.assertIsNotNone(ag.get("pet"))
            self.assertEqual(ag["pet"]["species"], "muhabbet kuşu")
            self.assertEqual(ag["pet"]["name"], "Cıvıltı")

    def test_work_income_waits_until_last_work_block_ends(self) -> None:
        """Maaş son iş bloğunun başında değil, iş bitince yatar."""
        agenda = {
            "blocks": [
                {"start_min": 480, "dur_min": 30, "intent": "uyanma", "atoms": ["yika"]},
                {"start_min": 600, "dur_min": 180, "intent": "is", "atoms": ["mail"]},
                {"start_min": 900, "dur_min": 120, "intent": "is", "atoms": ["ders"]},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"]},
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "desk_bee")
            ag["life_start_day"] = "2026-12-01"
            ag["last_sim_day"] = "2026-12-16"
            ag["career"] = {"status": "employed", "tier": 2, "xp": 10, "title": "Uzman", "hourly": 500}
            ag["money"] = 20000
            traits = pers.normalize_traits({"work_drive": 0.5, "spending_drive": 0.05})
            w.step_day("a1", "2026-12-17", traits=traits, agenda=agenda, skip_sleep=True)
            w.apply_due_lived_actions("a1", "2026-12-17", 899, agenda=agenda, traits=traits)
            before = int(ag["money"])
            w.apply_due_lived_actions("a1", "2026-12-17", 900, agenda=agenda, traits=traits)
            self.assertIsNone(ag.get("income_applied_day"))
            self.assertEqual(int(ag["money"]), before)
            w.apply_due_lived_actions("a1", "2026-12-17", 1019, agenda=agenda, traits=traits)
            self.assertEqual(ag.get("income_applied_day"), "2026-12-17")
            self.assertGreater(int(ag["money"]), before)

    def test_agent_alerts_include_health_and_illness(self) -> None:
        """Sağlık düşük ve hastalık yüksekken SSOT agent_alerts uyarı üretmeli."""
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Refik", "night_owl")
            ag["health"] = 32
            ag["illness"] = 63
            alerts = ws.agent_alerts(ag)
            texts = " | ".join(a["text"] for a in alerts)
            self.assertTrue(any(a["level"] == "bad" and "Sağlık" in a["text"] for a in alerts), texts)
            self.assertTrue(any(a["level"] == "bad" and "Hastalık" in a["text"] for a in alerts), texts)


if __name__ == "__main__":
    unittest.main()
