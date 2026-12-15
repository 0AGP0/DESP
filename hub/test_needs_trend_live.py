"""Canlı zamanlayıcı (tick_now) → ihtiyaç anlık görüntüsü → /api/home needs_trend zinciri."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import server as srv_mod  # noqa: E402


class NeedsTrendLiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.sched = ls.LiveScheduler(
            cast_path=ROOT / "data" / "fixtures" / "cast_v1.json",
            out_root=base / "out",
            threads_root=base / "threads",
            social_path=base / "social.json",
            world_path=base / "world.json",
            budget_path=base / "budget.json",
            feed_path=base / "feed_posts.json",
            media_cache_path=base / "media_query_cache.json",
            budget_limit=400,
            offline=True,
        )
        self.sched.tick_now(datetime(2026, 11, 29, 9, 15))
        self.httpd = srv_mod.create_server(self.sched, host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def test_ticks_feed_snapshots_and_home_exposes_trend(self) -> None:
        s = self.sched
        day = "2026-12-07"
        s.tick_now(datetime(2026, 12, 7, 10, 0))
        s.tick_now(datetime(2026, 12, 7, 10, 20))
        s.tick_now(datetime(2026, 12, 7, 11, 5))  # 665 şimdi; 60 dk kuralı → taban 600 (65 dk önce)

        alive = [c["agent_id"] for c in s.cast if s.world.get_agent(c["agent_id"])["alive"]]
        self.assertTrue(alive)
        aid = alive[0]
        hist = s.world.data["agents"][aid].get("needs_hist") or []
        self.assertGreaterEqual(len(hist), 1)
        self.assertEqual(hist[-1]["d"], day)

        # setUp'taki 29 Kasım kaydı geçmiş olarak kalır; bu günün kayıtları [600, 620, 665]
        self.assertEqual(sorted(h["m"] for h in hist if h["d"] == day), [600, 620, 665])
        d = s.world.needs_delta(aid, day, 665, 60)
        self.assertIsNotNone(d)
        self.assertEqual(d["window_min"], 65)  # en yeni "≥60 dk eski" görüntü: 600
        self.assertEqual(set(d["delta"]), set(s.world.NEEDS_TREND_KEYS))

        # Web: /api/home → needs_trend (yerel sunucu, token'sız açık fixture modu)
        s.current_day, s.current_minute = day, 665
        url = f"http://127.0.0.1:{self.port}/api/home?agent={aid}"
        with urllib.request.urlopen(url, timeout=5) as r:
            body = json.loads(r.read())
        self.assertIn("needs_trend", body)
        self.assertEqual(body["needs_trend"]["window_min"], 65)
        self.assertEqual(set(body["needs_trend"]["delta"]), set(s.world.NEEDS_TREND_KEYS))


if __name__ == "__main__":
    unittest.main()
