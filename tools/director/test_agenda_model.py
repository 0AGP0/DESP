#!/usr/bin/env python3
"""agenda_model: activity, block_id, presence, catalog brief."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import agenda_model as agm  # noqa: E402
import run_director as rd  # noqa: E402
import validate_agenda as va  # noqa: E402

CATALOG = {a["id"]: a for a in json.loads((ROOT / "data" / "catalog_v1.json").read_text())["atoms"]}


class AgendaModelTests(unittest.TestCase):
    def test_infer_work_meal_out_sleep(self):
        self.assertEqual(agm.infer_activity({"intent": "is", "atoms": ["pc_surf"]}, CATALOG), "work")
        self.assertEqual(agm.infer_activity({"intent": "kahvalti", "atoms": ["ye_masa"]}, CATALOG), "meal")
        self.assertEqual(
            agm.infer_activity({"intent": "out", "place": "Köşe bakkal", "atoms": ["disari"]}, CATALOG),
            "out",
        )
        self.assertEqual(agm.infer_activity({"intent": "sleep", "atoms": ["uyu"]}, CATALOG), "sleep")

    def test_normalize_writes_activity_and_block_id(self):
        raw = {
            "blocks": [
                {"start_min": 600, "dur_min": 60, "intent": "is", "ai": "surf", "atoms": ["pc_surf"]},
                {"start_min": 720, "dur_min": 30, "intent": "out", "place": "Sahil parkı", "atoms": ["disari"]},
            ]
        }
        out = rd.normalize(raw, {"agent_id": "desp-x"}, "2026-12-12", "", catalog=CATALOG)
        self.assertEqual(out["blocks"][0]["activity"], "work")
        self.assertEqual(out["blocks"][0]["block_id"], "2026-12-12:desp-x:600")
        self.assertEqual(out["blocks"][1]["activity"], "out")
        self.assertEqual(out["blocks"][1]["block_id"], "2026-12-12:desp-x:720")

    def test_resolve_presence(self):
        ag = {
            "blocks": [
                {"start_min": 700, "dur_min": 60, "intent": "out", "place": "Köşe bakkal",
                 "atoms": ["disari"], "activity": "out"},
                {"start_min": 800, "dur_min": 30, "intent": "fun", "atoms": ["dizi"], "activity": "leisure"},
            ]
        }
        self.assertEqual(agm.resolve_presence(ag, 720)["presence"], "away")
        self.assertEqual(agm.resolve_presence(ag, 720)["away_place"], "Köşe bakkal")
        self.assertEqual(agm.resolve_presence(ag, 810)["presence"], "home")
        self.assertIsNone(agm.resolve_presence(ag, 810)["away_place"])

    def test_brief_from_catalog_role(self):
        brief = agm.brief_atom_ids(CATALOG)
        self.assertIn("sehpa", brief)
        self.assertIn("lamba", brief)
        self.assertNotIn("dus", brief)
        # validator uses catalog max_block_min
        bad = {
            "day": "2026-12-12",
            "agent_id": "a",
            "blocks": [
                {"start_min": 600, "dur_min": 60, "intent": "chore", "ai": "none",
                 "atoms": ["sehpa"], "activity": "leisure", "block_id": "x"},
            ],
        }
        errs = va.validate(bad, CATALOG)
        self.assertTrue(any("brief_atom_in_long_block:sehpa" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
