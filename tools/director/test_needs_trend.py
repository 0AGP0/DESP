"""İhtiyaç trendi (web ↑/↓) ve anı zaman çizelgesi (Anılar ≠ Günlük) birim testleri."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import memory_model as memm  # noqa: E402
import world_sim as ws  # noqa: E402

DAY = "2026-12-07"
NEEDS = {"hunger": 50, "energy": 60, "hygiene": 70, "fun": 40, "social": 30, "bladder": 80}


class NeedsTrendTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = ws.WorldState(Path(tmp.name) / "world.json")
        self.w.data["agents"]["a1"] = {"alive": True, "needs": dict(NEEDS)}

    def _set(self, **kv: int) -> None:
        self.w.data["agents"]["a1"]["needs"].update(kv)

    def test_snapshot_one_per_fifteen_minute_bucket(self) -> None:
        self.assertEqual(self.w.record_needs_snapshot(DAY, 600), 1)
        self.assertEqual(self.w.record_needs_snapshot(DAY, 605), 0)  # aynı 15 dk kovası
        self.assertEqual(self.w.record_needs_snapshot(DAY, 615), 1)
        self.assertEqual(len(self.w.data["agents"]["a1"]["needs_hist"]), 2)

    def test_snapshot_skips_dead_and_history_is_capped(self) -> None:
        self.w.data["agents"]["ölü"] = {"alive": False, "needs": dict(NEEDS)}
        self.w.record_needs_snapshot(DAY, 0)
        self.assertNotIn("needs_hist", self.w.data["agents"]["ölü"])
        for k in range(1, 201):  # her biri ayrı 15 dk kovası → gerçekten kırpma tetiklenir
            self._set(hunger=50 + (k % 7))
            self.assertEqual(self.w.record_needs_snapshot(DAY, k * 15), 1)
        hist = self.w.data["agents"]["a1"]["needs_hist"]
        self.assertEqual(len(hist), self.w.NEEDS_SNAP_KEEP)
        self.assertEqual(hist[-1]["m"], 200 * 15)

    def test_delta_uses_snapshot_at_least_window_old(self) -> None:
        self.w.record_needs_snapshot(DAY, 600)  # hunger 50
        self._set(hunger=62, social=15)
        self.w.record_needs_snapshot(DAY, 660)
        d = self.w.needs_delta("a1", DAY, 660, 60)
        self.assertIsNotNone(d)
        self.assertEqual(d["window_min"], 60)
        self.assertEqual(d["delta"]["hunger"], 12)
        self.assertEqual(d["delta"]["social"], -15)
        self.assertEqual(d["delta"]["hygiene"], 0)

    def test_delta_none_without_history_or_too_recent(self) -> None:
        self.assertIsNone(self.w.needs_delta("a1", DAY, 600, 60))
        self.w.record_needs_snapshot(DAY, 600)
        self.assertIsNone(self.w.needs_delta("a1", DAY, 605, 60))  # 10 dk'dan yeni taban yok

    def test_delta_falls_back_to_oldest_when_window_not_yet_full(self) -> None:
        self.w.record_needs_snapshot(DAY, 600)
        self._set(fun=31)
        d = self.w.needs_delta("a1", DAY, 615, 60)  # 15 dk var; 60 dk yok → en eski taban
        self.assertEqual(d["window_min"], 15)
        self.assertEqual(d["delta"]["fun"], -9)

    def test_delta_crosses_midnight(self) -> None:
        self.w.record_needs_snapshot("2026-12-06", 1430)  # hunger 50
        self._set(hunger=47)
        self.w.record_needs_snapshot(DAY, 20)
        d = self.w.needs_delta("a1", DAY, 20, 60)
        self.assertEqual(d["window_min"], 30)
        self.assertEqual(d["delta"]["hunger"], -3)

    def test_abs_min_handles_bad_input(self) -> None:
        self.assertIsNone(ws._abs_min(None, 5))
        self.assertIsNone(ws._abs_min("kötü", 5))
        self.assertEqual(ws._abs_min(DAY, 60) - ws._abs_min(DAY, 0), 60)


class MemoryTimelineTests(unittest.TestCase):
    def test_timeline_keeps_distilled_and_milestones_only(self) -> None:
        episodes = [
            {"kind": "surf", "day": DAY, "minute": 700, "text": "Yağmur listesi"},
            {"kind": "dm", "day": DAY, "minute": 800, "text": "Sena ile yazıştı"},
            {"kind": "digest", "day": DAY, "minute": 0, "text": "Gün özeti"},
            {"kind": "career", "day": DAY, "minute": 0, "text": "Gece Nöbetçisi", "ref": "career_hired"},
            {"kind": "birthday", "day": DAY, "minute": 0, "text": "", "ref": "birthday:31"},
        ]
        rows = memm.timeline_for_web(None, digest="Gün özeti", digest_day=DAY, episodes=episodes)
        kinds = [r["kind"] for r in rows]
        self.assertNotIn("digest", kinds)
        self.assertNotIn("surf", kinds)
        self.assertNotIn("dm", kinds)
        milestones = [r for r in rows if r["kind"] == "milestone"]
        self.assertEqual([m["source_kind"] for m in milestones], ["birthday", "career"])  # en yeni üstte
        self.assertEqual(milestones[1]["ref"], "career_hired")
        self.assertEqual(milestones[1]["text"], "Gece Nöbetçisi")


if __name__ == "__main__":
    unittest.main()
