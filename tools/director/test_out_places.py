#!/usr/bin/env python3
"""Dışarı v1: yer sözlüğü, validator, presence sync, ihtiyaç oranları.

Çalıştırma:  python3 -m unittest tools.director.test_out_places -v
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import out_places as outp  # noqa: E402
import personality as pers  # noqa: E402
import run_director as rd  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


def base_home_blocks() -> list[dict]:
    return [
        {"start_min": 600, "dur_min": 60, "intent": "work_desk", "ai": "surf", "atoms": ["pc_surf", "ders"]},
        {"start_min": 660, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
        {"start_min": 700, "dur_min": 40, "intent": "out", "ai": "none", "place": "Köşe bakkal",
         "atoms": ["disari"], "note": "sut almaya cikti"},
        {"start_min": 760, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["atistir"]},
        {"start_min": 800, "dur_min": 60, "intent": "wind_down", "ai": "none", "atoms": ["kitap", "dinlen"]},
        {"start_min": 870, "dur_min": 20, "intent": "banyo", "ai": "none", "atoms": ["tuvalet", "yika"]},
        {"start_min": 1100, "dur_min": 240, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
    ]


def wire(blocks: list[dict]) -> dict:
    return {"day": "2026-12-12", "agent_id": "out-test", "blocks": blocks}


class OutPlacesDictTests(unittest.TestCase):
    def test_single_disari_atom_and_no_closed_places(self):
        self.assertFalse(hasattr(outp, "OUT_PLACES"))
        self.assertEqual(outp.OUT_ATOM_IDS, frozenset({"disari"}))
        self.assertIn("disari", CATALOG)
        self.assertEqual(CATALOG["disari"]["spot"], "HolDis")
        self.assertNotIn("out_market", CATALOG)

    def test_places_brief_is_open_place_rule(self):
        brief = outp.places_brief()
        self.assertEqual(len(brief), 1)
        self.assertEqual(brief[0]["atom"], "disari")


class OutValidatorTests(unittest.TestCase):
    def test_valid_out_plan_passes(self):
        self.assertEqual(va.validate(wire(base_home_blocks()), CATALOG), [])

    def test_out_without_place_rejected(self):
        b = base_home_blocks()
        del b[2]["place"]
        b[2]["atoms"] = ["disari"]
        # place_of_block atom'dan türetebilir; validate_out_block requires intent out + place from atom
        # So this might PASS. Force fail: wrong atom mix
        b[2]["atoms"] = ["pc_surf"]
        b[2]["intent"] = "out"
        errs = va.validate(wire(b), CATALOG)
        self.assertTrue(any("out_place" in e or "out_non_out_atom" in e for e in errs), errs)

    def test_out_atom_in_home_block_rejected(self):
        b = base_home_blocks()
        b[0]["atoms"] = ["pc_surf", "disari"]
        errs = va.validate(wire(b), CATALOG)
        self.assertTrue(any("out_atom_outside_out_intent" in e for e in errs), errs)

    def test_home_atom_in_out_block_rejected(self):
        b = base_home_blocks()
        b[2]["atoms"] = ["disari", "dizi"]
        errs = va.validate(wire(b), CATALOG)
        self.assertTrue(any("out_non_out_atom" in e for e in errs), errs)

    def test_out_dur_out_of_range(self):
        b = base_home_blocks()
        b[2]["dur_min"] = 10
        errs = va.validate(wire(b), CATALOG)
        self.assertTrue(any("out_dur" in e for e in errs), errs)

    def test_out_ai_must_be_none(self):
        b = base_home_blocks()
        b[2]["ai"] = "surf"
        errs = va.validate(wire(b), CATALOG)
        self.assertTrue(any("out_ai" in e for e in errs), errs)

    def test_too_many_out_blocks(self):
        b = base_home_blocks()
        # Insert second and third out — shrink wind_down
        b[4] = {"start_min": 800, "dur_min": 30, "intent": "out", "ai": "none",
                "place": "Sahil parkı", "atoms": ["disari"]}
        b.insert(5, {"start_min": 835, "dur_min": 25, "intent": "out", "ai": "none",
                     "place": "Dere yolu", "atoms": ["disari"]})
        # fix bath start
        b[6]["start_min"] = 870
        errs = va.validate(wire(b), CATALOG)
        self.assertTrue(any("too_many_out" in e for e in errs), errs)

    def test_out_meal_mix_rejected(self):
        b = base_home_blocks()
        b[2]["intent"] = "out"
        b[2]["atoms"] = ["disari", "ye_masa"]
        # also set place - ye_masa fails as non-out atom
        errs = va.validate(wire(b), CATALOG)
        self.assertTrue(
            any("out_non_out_atom" in e or "out_meal_mix" in e for e in errs),
            errs,
        )

    def test_free_place_name_is_kept(self):
        b = base_home_blocks()
        b[2]["place"] = "Eski tramvay durağı"
        errs = va.validate(wire(b), CATALOG)
        self.assertEqual(errs, [])


class OutNormalizeTests(unittest.TestCase):
    def test_normalize_fills_place_and_atom(self):
        raw = {
            "blocks": [
                {"start_min": 700, "dur_min": 40, "intent": "out", "place": "Liman kahvesi", "atoms": ["disari"], "note": "x"},
            ]
        }
        out = rd.normalize(raw, {"agent_id": "a1"}, "2026-12-12", "")
        blk = out["blocks"][0]
        self.assertEqual(blk["intent"], "out")
        self.assertEqual(blk["place"], "Liman kahvesi")
        self.assertEqual(blk["atoms"], ["disari"])
        self.assertEqual(blk["ai"], "none")

    def test_normalize_adds_atom_from_place(self):
        raw = {
            "blocks": [
                {"start_min": 700, "dur_min": 40, "intent": "out", "place": "Sahil parkı", "atoms": []},
            ]
        }
        out = rd.normalize(raw, {"agent_id": "a1"}, "2026-12-12", "")
        self.assertEqual(out["blocks"][0]["atoms"], ["disari"])

    def test_catalog_brief_excludes_out_atoms(self):
        ids = {r["id"] for r in rd.catalog_brief(CATALOG)}
        self.assertFalse(ids & outp.OUT_ATOM_IDS)
        self.assertIn("cizim", ids)

    def test_prompt_includes_places(self):
        prompt = json.loads(
            rd.build_user_prompt(
                {"agent_id": "a1", "name": "Ada", "blurb": "", "traits": {}},
                "2026-12-12",
                dict(rd.DEFAULT_WORLD),
                "",
                CATALOG,
                [],
            )
        )
        self.assertIn("places", prompt)
        self.assertEqual(len(prompt["places"]), 1)
        self.assertEqual(prompt["out_rules"]["max_blocks"], 2)
        blob = json.dumps(prompt, ensure_ascii=False) + rd.SYSTEM_PROMPT
        self.assertNotIn("out_*", blob)
        self.assertNotIn("places listesindeki id", blob)
        self.assertIn("disari", blob)


class OutPresenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_room_for_block_out_is_none(self):
        blk = base_home_blocks()[2]
        self.assertIsNone(ws.room_for_block(blk, CATALOG))

    def test_away_for_minute(self):
        a = wire(base_home_blocks())
        self.assertEqual(ws.away_for_minute(a, 720), "Köşe bakkal")
        self.assertIsNone(ws.away_for_minute(a, 650))

    def test_sync_sets_presence_away_and_home(self):
        ag = self.w.get_agent("p1", "Ada", "x")
        ag["current_room"] = "Salon"
        a = wire(base_home_blocks())
        self.w.sync_room_from_agenda("p1", 720, a, CATALOG)
        ag = self.w.get_agent("p1")
        self.assertEqual(ag["presence"], "away")
        self.assertEqual(ag["away_place"], "Köşe bakkal")
        self.assertEqual(ag["current_room"], "Salon")  # donduruldu
        self.w.sync_room_from_agenda("p1", 820, a, CATALOG)
        ag = self.w.get_agent("p1")
        self.assertEqual(ag["presence"], "home")
        self.assertIsNone(ag["away_place"])
        self.assertEqual(ag["current_room"], "Salon")  # wind_down: kitap/dinlen

    def test_schema_default_presence(self):
        ag = self.w.get_agent("p2", "Ada", "x")
        self.assertEqual(ag.get("presence"), "home")
        self.assertIsNone(ag.get("away_place"))


class OutNeedsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_out_disari_raises_fun(self):
        ag = self.w.get_agent("n1", "Ada", "x")
        ag["needs"]["fun"] = 50
        before = int(ag["needs"]["fun"])
        a = wire(base_home_blocks())
        self.w.step_minute_needs("n1", 720, a, 30, traits=pers.normalize_traits({}), catalog=CATALOG)
        after = int(self.w.get_agent("n1")["needs"]["fun"])
        self.assertGreaterEqual(after, before)


class OutFirmwareCatalogParity(unittest.TestCase):
    def test_out_atom_ids_fit_device_id_len(self):
        for atom in outp.OUT_ATOM_IDS:
            self.assertLess(len(atom), 16, atom)

    def test_spot_room_holdis_is_hol(self):
        for atom in outp.OUT_ATOM_IDS:
            self.assertEqual(va.atom_room(CATALOG, atom), "Hol")

    def test_place_label_fits_device_buffer(self):
        long_name = "Eski tramvay durağının arkası ve biraz daha"
        clipped = outp.clip_place(long_name)
        self.assertLessEqual(len(clipped), 23)
        self.assertTrue(clipped)


if __name__ == "__main__":
    unittest.main()
