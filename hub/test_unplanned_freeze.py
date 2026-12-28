#!/usr/bin/env python3
"""Plansız gün: ihtiyaç ve hastalık donar (Faz 1 B)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import ownership as own  # noqa: E402


class UnplannedDayFreezeTests(unittest.TestCase):
    def test_needs_and_illness_freeze_without_today_plan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sched = ls.LiveScheduler(data_root=root, offline=True, budget_limit=400)
            # Bir slotu yaşat
            row = sched.cast[0]
            row["name"] = "Ayse"
            row["life_started"] = True
            row["claim_token"] = None
            sched.by_id[row["agent_id"]] = row
            sched._save_cast()
            ag = sched.world.get_agent(row["agent_id"], "Ayse", "")
            ag["alive"] = True
            ag["needs"] = {"hunger": 80, "energy": 80, "hygiene": 80, "bladder": 80, "fun": 80, "social": 80}
            ag["illness"] = 12
            ag["health"] = 90
            sched.world.save()
            sched.current_day = "2026-12-28"
            sched.current_minute = 10 * 60
            sched.agendas.pop(row["agent_id"], None)
            before_needs = dict(ag["needs"])
            before_ill = int(ag["illness"])
            sched.tick_now(datetime(2026, 12, 28, 12, 0))
            ag2 = sched.world.get_agent(row["agent_id"])
            self.assertEqual(dict(ag2["needs"]), before_needs)
            self.assertEqual(int(ag2["illness"]), before_ill)
            sched.tick_now(datetime(2026, 12, 29, 0, 5))
            ag3 = sched.world.get_agent(row["agent_id"])
            self.assertEqual(dict(ag3["needs"]), before_needs)
            self.assertEqual(int(ag3["illness"]), before_ill)
            self.assertTrue(own.is_living(row))


if __name__ == "__main__":
    unittest.main(verbosity=2)
