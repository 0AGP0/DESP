#!/usr/bin/env python3
"""Host olay kodları (metin yok), cihazsız oda (ajanda → atom → spot → oda), mesaj/çatışma temizliği.

Çalıştırma:  python3 tools/director/test_event_room.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import personality as pers  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


def agenda_with_rooms() -> dict:
    # pc_surf/ders → Salon (Desk), kitap/dinlen → ?, uyu → Yatak (Bed)
    return {
        "day": "2026-12-01", "agent_id": "x",
        "blocks": [
            {"start_min": 600, "dur_min": 60, "intent": "work_desk", "ai": "surf", "atoms": ["pc_surf", "ders"]},
            {"start_min": 660, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
            {"start_min": 800, "dur_min": 60, "intent": "wind_down", "ai": "none", "atoms": ["yatakta_oku"]},
            {"start_min": 1100, "dur_min": 340, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
        ],
    }


class RoomFromAgendaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_block_room_uses_catalog_spot(self) -> None:
        a = agenda_with_rooms()
        self.assertEqual(ws.room_for_block(a["blocks"][0], CATALOG), va.atom_room(CATALOG, "pc_surf"))
        self.assertEqual(ws.room_for_block(a["blocks"][2], CATALOG), "Yatak")
        self.assertEqual(ws.room_for_block(a["blocks"][3], CATALOG), "Yatak")
        self.assertIsNone(ws.room_for_block({"atoms": ["uydurma_atom"]}, CATALOG))
        self.assertIsNone(ws.room_for_block(a["blocks"][0], None))

    def test_room_for_minute_blocks_gaps_and_night(self) -> None:
        a = agenda_with_rooms()
        desk_room = va.atom_room(CATALOG, "pc_surf")
        self.assertEqual(ws.room_for_minute(a, 620, CATALOG), desk_room)
        self.assertEqual(ws.room_for_minute(a, 820, CATALOG), "Yatak")
        # Blok arası serbest zaman: oda türetilmez (mevcut oda korunur)
        self.assertIsNone(ws.room_for_minute(a, 950, CATALOG))
        # İlk bloktan önce / son bloktan sonra: uyku bloğu var → Yatak
        self.assertEqual(ws.room_for_minute(a, 10, CATALOG), "Yatak")
        self.assertEqual(ws.room_for_minute(a, 1439, CATALOG), "Yatak")

    def test_sync_room_updates_world_and_not_always_salon(self) -> None:
        ag = self.w.get_agent("r1", "Ada", "x")
        self.assertEqual(ag["current_room"], "Salon")
        a = agenda_with_rooms()
        room = self.w.sync_room_from_agenda("r1", 820, a, CATALOG)
        self.assertEqual(room, "Yatak")
        self.assertEqual(self.w.get_agent("r1")["current_room"], "Yatak")
        # Türetilemeyen dakikada dokunmaz
        self.assertIsNone(self.w.sync_room_from_agenda("r1", 950, a, CATALOG))
        self.assertEqual(self.w.get_agent("r1")["current_room"], "Yatak")

    def test_step_day_derives_room_without_device(self) -> None:
        self.w.get_agent("r2", "Ada", "x")
        a = agenda_with_rooms()
        self.w.step_day("r2", "2026-12-01", traits=pers.normalize_traits({}), agenda=a, catalog=CATALOG, minute=820)
        self.assertEqual(self.w.get_agent("r2")["current_room"], "Yatak")

    def test_step_day_default_minute_midnight_is_bed(self) -> None:
        self.w.get_agent("r3", "Ada", "x")
        self.w.step_day("r3", "2026-12-01", traits=pers.normalize_traits({}),
                        agenda=agenda_with_rooms(), catalog=CATALOG)
        self.assertEqual(self.w.get_agent("r3")["current_room"], "Yatak")

    def test_explicit_room_wins(self) -> None:
        self.w.get_agent("r4", "Ada", "x")
        self.w.step_day("r4", "2026-12-01", traits=pers.normalize_traits({}),
                        agenda=agenda_with_rooms(), catalog=CATALOG, current_room="Hol", minute=820)
        self.assertEqual(self.w.get_agent("r4")["current_room"], "Hol")

    def test_dead_agent_room_not_synced(self) -> None:
        ag = self.w.get_agent("r5", "Ada", "x")
        ag["alive"] = False
        ag["current_room"] = "Banyo"
        self.assertIsNone(self.w.sync_room_from_agenda("r5", 820, agenda_with_rooms(), CATALOG))
        self.assertEqual(ag["current_room"], "Banyo")


class WorldEventCodeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_routine_economy_not_in_events_and_codes_have_no_prose(self) -> None:
        ag = self.w.get_agent("e1", "Ada", "x")
        ag["invested"] = 20000
        ag["invest_basis"] = 20000
        ag["money"] = 90000
        t = pers.normalize_traits({"risk_tolerance": 1.0, "impulsivity": 1.0, "spending_drive": 1.0})
        for i in range(1, 15):
            day = f"2026-12-{i:02d}"
            res = self.w.step_day("e1", day, traits=t, catalog=CATALOG)
            self.w.apply_due_lived_actions("e1", day, 1439, traits=t, catalog=CATALOG)
            for e in res.get("events") or []:
                self.assertNotIn(" ", e, e)  # host cümlesi yok
                self.assertNotIn("birim", e)
        econ = self.w.get_agent("e1").get("economy_log") or []
        self.assertTrue(econ)  # ekonomi kaydı economy_log'da kalır

    def test_critical_codes_emitted(self) -> None:
        ag = self.w.get_agent("e2", "Ada", "x")
        ag["money"] = 0
        ag["debt"] = 0
        ag["rent_due_in_days"] = 1
        res = self.w.step_day("e2", "2026-12-01", traits=pers.normalize_traits({}), catalog=CATALOG)
        self.assertIn("rent_overdue", res["events"])
        # Parasız öğün denemesi: sabit gün başı gideri yok; öğünde para yetmezse no_money (açlık cezası)
        r = self.w.consume_or_order_meal("e2", "2026-12-01", "oglen_yemegi", traits=pers.normalize_traits({}))
        self.assertEqual(r["mode"], "no_money")

    def test_world_headline_not_in_events(self) -> None:
        self.w.get_agent("e3", "Ada", "x")
        cal = self.w._calendar()
        cal["sim_day"] = "2026-12-01"
        cal["active_event"] = {
            "day": "2026-12-01", "tag": "x", "headline": "Başlık", "body": "g", "news_pending": False,
            "effects": {},
        }
        self.w.data["calendar"] = cal
        res = self.w.step_day("e3", "2026-12-01", traits=pers.normalize_traits({}), catalog=CATALOG)
        self.assertFalse(any("Dünya" in e or "Başlık" in e for e in res["events"]), res["events"])


class SocialEventAndConflictTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.s = ss.SocialState(Path(self.tmp.name) / "s.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_add_world_events_structured_episode_no_wall(self) -> None:
        n = self.s.add_world_events("a", "2026-12-01", ["rent_overdue", "", "sleep_collapse"])
        self.assertEqual(n, 2)
        eps = self.s.get_agent("a")["episodes"]
        self.assertEqual([(e["kind"], e["text"], e["ref"]) for e in eps],
                         [("world", "", "rent_overdue"), ("world", "", "sleep_collapse")])
        self.assertEqual(self.s.get_agent("a").get("wall_posts", []), [])

    def test_conflict_has_no_fixed_topic_and_no_open_loop(self) -> None:
        self.s.get_pair("a", "b")["bond"] = 40
        self.s.apply_tone("a", "b", "hurt", day="2026-12-01")
        self.s.apply_tone("a", "b", "hurt", day="2026-12-01")
        p = self.s.get_pair("a", "b")
        self.assertEqual(p["conflict"], {"started_day": "2026-12-01", "resolved_day": None})
        self.assertEqual(self.s.open_loop_topics("a", "b"), [])
        self.s.apply_tone("a", "b", "warm", day="2026-12-02")
        self.assertEqual(p["conflict"]["resolved_day"], "2026-12-02")


if __name__ == "__main__":
    unittest.main()
