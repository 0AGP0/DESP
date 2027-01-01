#!/usr/bin/env python3
"""Ayrı dünyada 7 hayat bir gün: canlı state ve Haldun/Refik yok."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))
sys.path.insert(0, str(ROOT / "scripts"))

import gift_seven_day as prova  # noqa: E402
import run_director as rd  # noqa: E402
from birth_fixture import VALID_BIRTH, birth_for_agent  # noqa: E402
from test_gift_budget import CountClient  # noqa: E402


class ProvaClient(CountClient):
    def complete(self, system: str, user: str, category: str = "general") -> str:
        if category == "birth":
            if self.budget is not None:
                self.budget.consume_or_raise(category)
            self.calls += 1
            try:
                payload = json.loads(user)
            except (TypeError, ValueError):
                payload = {}
            return json.dumps(birth_for_agent(payload.get("agent_id")), ensure_ascii=False)
        return super().complete(system, user, category)


class GiftSevenDayTests(unittest.TestCase):
    def test_project_state_root_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            prova.assert_isolated_root(ROOT / "state")

    def test_seven_lives_share_a_day_without_haldun_refik(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                client = ProvaClient()
                report = prova.run_seven_day(
                    Path(tmp), client=client, day="2026-12-29", step_min=20,
                )
                self.assertEqual(report["living"], 7)
                names = " ".join(report["names"])
                self.assertNotIn("Haldun", names)
                self.assertNotIn("Refik", names)
                self.assertEqual(len(report["lives"]), 7)
                for row in report["lives"]:
                    self.assertTrue(row["name"])
                    self.assertTrue(row["has_agenda"] or row["pending"])
                blob = json.dumps(report, ensure_ascii=False)
                self.assertNotIn("viewer_token", blob)
                self.assertNotIn("portal_pin", blob)
                self.assertNotIn("claim_token", blob)
        finally:
            rd.MIN_INTERVAL_S = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
