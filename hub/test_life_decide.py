#!/usr/bin/env python3
"""Hub yaşam kararı: tek seferlik gün formu yok; o anki hale sorulur."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import life_mind as lm  # noqa: E402
import live_scheduler as ls  # noqa: E402
import run_director as rd  # noqa: E402


class LifeClient:
    model = "fake"

    def __init__(self) -> None:
        self.calls = 0
        self.fail_n = 0
        self.users: list[str] = []

    def complete(self, system: str, user: str, category: str = "general") -> str:
        if system == lm.SYSTEM_PROMPT or category == "director":
            self.calls += 1
            self.users.append(user)
            if self.fail_n > 0:
                self.fail_n -= 1
                raise RuntimeError("503")
            minute = 175
            try:
                payload = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
                minute = int(payload.get("dakika") or 175)
            except Exception:
                pass
            return json.dumps({
                "intention": "Kalkıp güne bakacağım.",
                "blocks": [
                    {"start_min": minute, "dur_min": 25, "intent": "uyanma", "ai": "none",
                     "atoms": ["kahve"], "note": "Enerjim yerinde, kalkıyorum."},
                    {"start_min": minute + 25, "dur_min": 40, "intent": "meal", "ai": "none",
                     "atoms": ["ye_masa"], "note": "Kahvaltı ediyorum."},
                ],
            }, ensure_ascii=False)
        return json.dumps({"ok": True, "text": "kısa"}, ensure_ascii=False)


class LifeDecideHubTests(unittest.TestCase):
    def test_restart_asks_life_mind_not_full_day_form(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Haldun"
                row["life_started"] = True
                row["claim_token"] = None
                sched.by_id[row["agent_id"]] = row
                ag = sched.world.get_agent(row["agent_id"], "Haldun", "")
                ag["alive"] = True
                ag["needs"] = {"hunger": 40, "energy": 100, "hygiene": 80, "bladder": 50, "fun": 80, "social": 80}
                sched._save_cast()
                sched.world.save()
                sched.tick_now(datetime(2026, 12, 29, 2, 55))
                self.assertGreaterEqual(client.calls, 1)
                self.assertTrue(any("enerji" in u.lower() or "Enerji" in u or "enerji" in u for u in client.users))
                agenda = sched.today_agenda(row["agent_id"])
                self.assertIsNotNone(agenda)
                intents = [b.get("intent") for b in agenda.get("blocks") or []]
                self.assertNotEqual(intents, ["sleep"])
                doing = sched.resolve_now_doing(row["agent_id"], 2 * 60 + 55)
                self.assertIsNotNone(doing)
                self.assertNotEqual(doing.get("intent"), "sleep")
        finally:
            rd.MIN_INTERVAL_S = old

    def test_existing_all_day_sleep_is_asked_and_can_wake(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Haldun"
                row["life_started"] = True
                row["claim_token"] = None
                sched.by_id[row["agent_id"]] = row
                ag = sched.world.get_agent(row["agent_id"], "Haldun", "")
                ag["alive"] = True
                ag["needs"] = {"hunger": 12, "energy": 100, "hygiene": 80, "bladder": 26, "fun": 80, "social": 80}
                sched._save_cast()
                sched.world.save()
                adir = root / "out" / "day" / "2026-12-29" / row["agent_id"]
                adir.mkdir(parents=True, exist_ok=True)
                (adir / "agenda.json").write_text(json.dumps({
                    "day": "2026-12-29",
                    "agent_id": row["agent_id"],
                    "blocks": [
                        {"start_min": 175, "dur_min": 1265, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                    ],
                }, ensure_ascii=False), encoding="utf-8")
                sched.tick_now(datetime(2026, 12, 29, 4, 25))
                self.assertGreaterEqual(client.calls, 1)
                agenda = sched.today_agenda(row["agent_id"])
                self.assertIsNotNone(agenda)
                intents = [b.get("intent") for b in agenda.get("blocks") or []]
                self.assertIn("uyanma", intents)
                doing = sched.resolve_now_doing(row["agent_id"], 4 * 60 + 25)
                self.assertIsNotNone(doing)
                self.assertNotEqual(doing.get("intent"), "sleep")
        finally:
            rd.MIN_INTERVAL_S = old

    def test_failed_life_ask_retries_soon_not_after_ninety_minutes(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                client.fail_n = 2
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Haldun"
                row["life_started"] = True
                row["claim_token"] = None
                sched.by_id[row["agent_id"]] = row
                ag = sched.world.get_agent(row["agent_id"], "Haldun", "")
                ag["alive"] = True
                ag["needs"] = {"hunger": 12, "energy": 100, "hygiene": 80, "bladder": 26, "fun": 80, "social": 80}
                sched._save_cast()
                sched.world.save()
                adir = root / "out" / "day" / "2026-12-29" / row["agent_id"]
                adir.mkdir(parents=True, exist_ok=True)
                (adir / "agenda.json").write_text(json.dumps({
                    "day": "2026-12-29",
                    "agent_id": row["agent_id"],
                    "blocks": [
                        {"start_min": 175, "dur_min": 1265, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                    ],
                }, ensure_ascii=False), encoding="utf-8")
                sched.tick_now(datetime(2026, 12, 29, 16, 58))
                doing = sched.resolve_now_doing(row["agent_id"], 16 * 60 + 58)
                self.assertEqual(doing.get("intent"), "sleep")
                sched.tick_now(datetime(2026, 12, 29, 16, 59))
                doing = sched.resolve_now_doing(row["agent_id"], 16 * 60 + 59)
                self.assertEqual(doing.get("intent"), "sleep")
                sched.tick_now(datetime(2026, 12, 29, 17, 4))
                agenda = sched.today_agenda(row["agent_id"])
                intents = [b.get("intent") for b in (agenda or {}).get("blocks") or []]
                self.assertIn("uyanma", intents)
                doing = sched.resolve_now_doing(row["agent_id"], 17 * 60 + 4)
                self.assertNotEqual(doing.get("intent"), "sleep")
        finally:
            rd.MIN_INTERVAL_S = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
