#!/usr/bin/env python3
"""Bugünün planını saate göre baştan üret: eski plan kenara, yeni plan şu andan devam."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import calendar_model as calm  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import live_scheduler as ls  # noqa: E402
import life_mind as lm  # noqa: E402
import run_director as rd  # noqa: E402
import sleep_model as slm  # noqa: E402
import world_sim as ws  # noqa: E402

DAY = "2026-12-28"
TOMORROW = "2026-12-29"
AID = "desp-cast-01"
OLD_BED = 16 * 60 + 41  # 16:41
NOW = datetime(2026, 12, 28, 16, 50)
NOW_MIN = 16 * 60 + 50


def _old_agenda(agent_id: str, day: str) -> dict:
    wire = fx.build("desk_bee", agent_id, day, "")
    blocks = [dict(b) for b in wire["blocks"] if b.get("intent") != "sleep"]
    last_end = max(int(b["start_min"]) + int(b["dur_min"]) for b in blocks)
    if last_end > OLD_BED:
        blocks = [b for b in blocks if int(b["start_min"]) + int(b["dur_min"]) <= OLD_BED]
    blocks.append({
        "start_min": OLD_BED,
        "dur_min": 1440 - OLD_BED,
        "intent": "sleep",
        "ai": "none",
        "atoms": ["uyu"],
    })
    return {"day": day, "agent_id": agent_id, "blocks": blocks}


def _seed(root: Path, agent_id: str, day: str, wire: dict) -> None:
    adir = root / "out" / "day" / day / agent_id
    adir.mkdir(parents=True, exist_ok=True)
    (adir / "agenda.json").write_text(json.dumps(wire, ensure_ascii=False), encoding="utf-8")
    (adir / "agenda.meta.json").write_text(
        json.dumps({"source": "llm", "day": day, "status": "done"}, ensure_ascii=False),
        encoding="utf-8",
    )


class ReplanClient:
    model = "fake"

    def __init__(self) -> None:
        self.director_calls = 0

    def complete(self, system: str, user: str, category: str = "general") -> str:
        if system == calm.NEWS_SYSTEM:
            return json.dumps({
                "headline": "Mahallede sakin gün",
                "body": "Hava açık.",
                "axes": {"mood": 0, "rest": 0.0},
            }, ensure_ascii=False)
        if system == ws.WorldState.MEMORIAL_SYSTEM:
            return json.dumps({"epitaph": "Sessizce ayrıldı."}, ensure_ascii=False)
        if system == lm.SYSTEM_PROMPT or system == rd.SYSTEM_PROMPT or category == "director":
            self.director_calls += 1
            minute = NOW_MIN
            try:
                payload = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
                minute = int(payload.get("dakika") or NOW_MIN)
            except Exception:
                minute = NOW_MIN
            return json.dumps({
                "intention": "Kalan günü yaşayacağım.",
                "blocks": [
                    {"start_min": minute, "dur_min": 40, "intent": "hobi", "ai": "none",
                     "atoms": ["kitap"], "note": "Kalktım, biraz okuyorum."},
                    {"start_min": minute + 40, "dur_min": 50, "intent": "hobi", "ai": "none",
                     "atoms": ["muzik"], "note": "Müzik dinliyorum."},
                ],
            }, ensure_ascii=False)
        return json.dumps({"ok": True, "text": "kısa"}, ensure_ascii=False)


def _boot(root: Path, client=None) -> ls.LiveScheduler:
    sched = ls.LiveScheduler(
        data_root=root,
        offline=client is None,
        client=client,
        budget_limit=400,
    )
    row = sched.cast[0]
    row["name"] = "Haldun"
    row["archetype"] = "desk_bee"
    row["life_started"] = True
    row["claim_token"] = None
    sched.by_id[row["agent_id"]] = row
    sched._save_cast()
    ag = sched.world.get_agent(row["agent_id"], row["name"], "desk_bee")
    ag["alive"] = True
    sched.world.save()
    return sched


class DayReplanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self._old_interval = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        self.addCleanup(lambda: setattr(rd, "MIN_INTERVAL_S", self._old_interval))

    def _lived_old_day(self) -> ls.LiveScheduler:
        sched = _boot(self.root)
        _seed(self.root, AID, DAY, _old_agenda(AID, DAY))
        _seed(self.root, AID, TOMORROW, fx.build("desk_bee", AID, TOMORROW, ""))
        sched.tick_now(NOW)
        self.assertEqual(sched.resolve_now_doing(AID, NOW_MIN)["intent"], "sleep")
        self.assertEqual(int(sched.world.get_agent(AID)["last_bedtime_min"]), OLD_BED)
        return sched

    def test_restart_without_flag_keeps_today_plan(self) -> None:
        self._lived_old_day()
        again = _boot(self.root)
        again.tick_now(NOW)
        win = slm.sleep_window(again.today_agenda(AID))
        self.assertEqual(int(win["bedtime"]), OLD_BED)
        self.assertEqual(again.resolve_now_doing(AID, NOW_MIN)["intent"], "sleep")

    def test_replan_flag_rewrites_today_and_continues_from_clock(self) -> None:
        first = self._lived_old_day()
        debt = int(first.world.get_agent(AID)["sleep_debt_min"])
        client = ReplanClient()
        with patch.dict(os.environ, {"DESP_REPLAN_DAY": DAY}):
            again = _boot(self.root, client=client)
            again.tick_now(NOW)
        self.assertGreaterEqual(client.director_calls, 1)
        agenda = again.today_agenda(AID)
        self.assertIsNotNone(agenda)
        starts = [int(b.get("start_min") or 0) for b in (agenda.get("blocks") or [])]
        self.assertTrue(starts)
        self.assertGreaterEqual(min(starts), NOW_MIN)
        self.assertEqual(int(again._plan_arrived_min.get(AID) or -1), NOW_MIN)
        doing = again.resolve_now_doing(AID, NOW_MIN)
        self.assertNotEqual(doing["intent"], "sleep")
        self.assertEqual(int(again.world.get_agent(AID)["sleep_debt_min"]), debt)
        day_dir = self.root / "out" / "day" / DAY / AID
        self.assertTrue(list(day_dir.glob("agenda.json.replaced-*")))
        self.assertFalse((self.root / "out" / "day" / TOMORROW / AID / "agenda.json").exists())

    def test_replan_flag_runs_once(self) -> None:
        self._lived_old_day()
        client = ReplanClient()
        with patch.dict(os.environ, {"DESP_REPLAN_DAY": DAY}):
            first = _boot(self.root, client=client)
            first.tick_now(NOW)
            first_starts = [int(b.get("start_min") or 0) for b in (first.today_agenda(AID).get("blocks") or [])]
            calls = client.director_calls
            second_client = ReplanClient()
            second = _boot(self.root, client=second_client)
            second.tick_now(NOW)
        second_starts = [int(b.get("start_min") or 0) for b in (second.today_agenda(AID).get("blocks") or [])]
        self.assertEqual(second_starts[:len(first_starts)], first_starts)
        self.assertGreaterEqual(min(second_starts), NOW_MIN)
        self.assertGreaterEqual(calls, 1)
        day_dir = self.root / "out" / "day" / DAY / AID
        self.assertEqual(len(list(day_dir.glob("agenda.json.replaced-*"))), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
