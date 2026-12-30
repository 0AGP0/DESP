#!/usr/bin/env python3
"""7 yaşam bir gün: istek sayısı ve kota bitince K10 pending."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import calendar_model as calm  # noqa: E402
import live_scheduler as ls  # noqa: E402
import ownership as own  # noqa: E402
import run_director as rd  # noqa: E402
import world_sim as ws  # noqa: E402


def _agenda_for(agent_id: str, day: str) -> dict:
    return {
        "day": day,
        "agent_id": agent_id,
        "blocks": [
            {"start_min": 480, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
            {"start_min": 600, "dur_min": 180, "intent": "work_desk", "ai": "none", "atoms": ["ders"]},
            {"start_min": 800, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
            {"start_min": 960, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
            {"start_min": 1200, "dur_min": 240, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
        ],
    }


class CountClient:
    model = "fake"

    def __init__(self) -> None:
        self.calls = 0
        self.budget = None

    def complete(self, system: str, user: str, category: str = "general") -> str:
        if self.budget is not None:
            self.budget.consume_or_raise(category or "general")
        self.calls += 1
        if system == calm.NEWS_SYSTEM:
            return json.dumps({
                "headline": "Mahallede sakin gün",
                "body": "Hava açık, sokaklar sakindi.",
                "axes": {"mood": 0, "rest": 0.0},
            }, ensure_ascii=False)
        if system == ws.WorldState.MEMORIAL_SYSTEM:
            return json.dumps({"epitaph": "Sessizce ayrıldı."}, ensure_ascii=False)
        if system == rd.SYSTEM_PROMPT or category == "director" or "Yakın saatleri yaz" in system:
            minute = 0
            try:
                payload = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
                minute = int(payload.get("dakika") or 0)
            except Exception:
                minute = 0
            if minute >= 22 * 60:
                blocks = [{
                    "start_min": minute, "dur_min": 1440 - minute, "intent": "sleep",
                    "ai": "none", "atoms": ["uyu"], "note": "Yatıyorum.",
                }]
            else:
                blocks = [
                    {"start_min": minute, "dur_min": 120, "intent": "hobi", "ai": "none",
                     "atoms": ["kitap"], "note": "Okuyorum."},
                    {"start_min": minute + 120, "dur_min": 120, "intent": "hobi", "ai": "none",
                     "atoms": ["muzik"], "note": "Müzik dinliyorum."},
                ]
            return json.dumps({"intention": "Günü yaşıyorum.", "blocks": blocks}, ensure_ascii=False)
        return json.dumps({"ok": True, "text": "kısa"}, ensure_ascii=False)


def _start_seven(root: Path, client: CountClient | None, budget_limit: int) -> ls.LiveScheduler:
    sched = ls.LiveScheduler(
        data_root=root,
        offline=client is None,
        client=client,
        budget_limit=budget_limit,
    )
    for i, row in enumerate(sched.cast, start=1):
        row["name"] = f"Can{i}"
        row["life_started"] = True
        row["claim_token"] = None
        sched.by_id[row["agent_id"]] = row
        ag = sched.world.get_agent(row["agent_id"], row["name"], "")
        ag["alive"] = True
    sched._save_cast()
    sched.world.save()
    return sched


class GiftBudgetDayTests(unittest.TestCase):
    def test_seven_lives_day_stays_under_400(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                client = CountClient()
                sched = _start_seven(Path(tmp), client, 400)
                client.budget = sched.budget
                self.assertEqual(sum(1 for c in sched.cast if own.is_living(c)), 7)
                t = datetime(2026, 12, 28, 0, 5)
                end = datetime(2026, 12, 28, 23, 50)
                while t <= end:
                    sched.tick_now(t)
                    t += timedelta(minutes=20)
                used = int(sched.budget.snapshot().get("requests") or 0)
                counted = max(used, client.calls)
                self.assertLessEqual(counted, 400, f"7 yaşam günü {counted} istek")
                self.assertGreaterEqual(client.calls, 7)
                self.assertEqual(sum(1 for c in sched.cast if sched.today_agenda(c["agent_id"])), 7)
        finally:
            rd.MIN_INTERVAL_S = old

    def test_quota_exhausted_leaves_plan_pending(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                client = CountClient()
                sched = _start_seven(Path(tmp), client, 0)
                client.budget = sched.budget
                sched.tick_now(datetime(2026, 12, 28, 9, 0))
                aid = sched.cast[0]["agent_id"]
                self.assertIsNone(sched.today_agenda(aid))
                meta = Path(tmp) / "out" / "day" / "2026-12-28" / aid / "agenda.meta.json"
                if meta.is_file():
                    blob = json.loads(meta.read_text(encoding="utf-8"))
                    self.assertIn(blob.get("status"), ("pending", "skipped_budget", None))
                    self.assertNotEqual(blob.get("source"), "fixture")
        finally:
            rd.MIN_INTERVAL_S = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
