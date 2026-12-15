#!/usr/bin/env python3
"""K10 pending retry: dünya haberi / anıt metni / yıllık bölüm (tick'te) + sunucuda pending surf paketleri."""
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

import calendar_model as calm  # noqa: E402
import live_scheduler as ls  # noqa: E402
import memory_model as memm  # noqa: E402
import pending as pq  # noqa: E402
import server as srv_mod  # noqa: E402
import world_sim as ws  # noqa: E402

DAY = "2026-11-29"
AID = "desp-cast-01"
FIXTURE = ROOT / "data" / "fixtures" / "cast_v1.json"


class RoutedClient:
    """Sistem istemine göre cevap verir; ok=False iken her şey hata fırlatır."""

    model = "fake"

    def __init__(self, ok: bool = True):
        self.ok = ok
        self.calls: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append(system[:40])
        if not self.ok:
            raise RuntimeError("llm_down")
        if system == calm.NEWS_SYSTEM:
            return json.dumps({
                "headline": "Şehirde büyük kar",
                "body": "Bütün gün kar yağdı.",
                "axes": {"mood": -2, "rest": 0.05},
            }, ensure_ascii=False)
        if system == ws.WorldState.MEMORIAL_SYSTEM:
            return json.dumps({"epitaph": "Sessizce ayrıldı."}, ensure_ascii=False)
        if system == memm.WEEKLY_SYSTEM:
            return json.dumps({"text": "Hafta sakin ve verimli geçti."}, ensure_ascii=False)
        if system == memm.YEARLY_SYSTEM:
            return json.dumps({"title": "Yeni yaş", "chapter": "Bir yıl daha geçti."}, ensure_ascii=False)
        raise RuntimeError("unrouted")


def make_sched(root: Path) -> ls.LiveScheduler:
    s = ls.LiveScheduler(cast_path=FIXTURE, data_root=root, offline=True, budget_limit=1000)
    s.tick_now(datetime(2026, 11, 29, 9, 15))
    return s


def seed_pendings(s: ls.LiveScheduler) -> None:
    cal = s.world._calendar()
    slot = {
        "day": DAY,
        "tier": "weekly",
        "headline": "",
        "body": "",
        "effects": {},
        "axes": {},
        "news_pending": True,
    }
    cal["weekly_event"] = slot
    cal["active_event"] = slot
    cal["daily_bulletin"] = {
        "day": DAY,
        "tier": "daily",
        "headline": "x",
        "body": "y",
        "effects": {},
        "news_pending": False,
    }
    s.world.data["calendar"] = cal
    dead = s.cast[1]["agent_id"]
    s.world._trigger_death(s.world.get_agent(dead), DAY, "physical_neglect")
    mem = s.social.memory_of(AID)
    memm.mark_year_chapter_pending(mem, 25, "2026-11-20")


class WorldPendingRetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = make_sched(Path(self.tmp.name))
        seed_pendings(self.s)
        self.dead = self.s.cast[1]["agent_id"]

    def tearDown(self):
        self.tmp.cleanup()

    def _active(self):
        return self.s.world._calendar().get("weekly_event") or self.s.world._calendar()["active_event"]

    def test_failure_leaves_everything_pending(self):
        self.s.client = RoutedClient(ok=False)
        out = self.s.retry_world_pendings(DAY)
        self.assertEqual(sum(out.values()), 0)
        self.assertTrue(self._active()["news_pending"])
        self.assertTrue(self.s.world.get_agent(self.dead)["memorial_pending"])
        self.assertTrue(self.s.social.memory_of(AID)["year_chapter_pending"])
        self.assertEqual(self.s.social.memory_of(AID)["year_chapter_pending_day"], "2026-11-20")

    def test_success_after_failure_next_tick(self):
        self.s.client = RoutedClient(ok=False)
        self.s.retry_world_pendings(DAY)
        self.s.client = RoutedClient(ok=True)
        out = self.s.retry_world_pendings(DAY)
        self.assertEqual(out, {"news": 1, "memorial": 1, "year_chapter": 1, "weekly": 0, "daily_digest": 0})
        self.assertFalse(self._active()["news_pending"])
        self.assertEqual(self._active()["headline"], "Şehirde büyük kar")
        dead = self.s.world.get_agent(self.dead)
        self.assertFalse(dead["memorial_pending"])
        self.assertEqual(dead["death_note"], "Sessizce ayrıldı.")
        mem = self.s.social.memory_of(AID)
        self.assertFalse(mem["year_chapter_pending"])
        self.assertEqual(mem["yearly"][-1]["day"], "2026-11-20")
        posts = self.s.social.get_agent(AID).get("wall_posts", [])
        self.assertTrue(any(p["kind"] == "world_news" for p in posts))
        # Çift yayın yok
        self.assertEqual(sum(self.s.retry_world_pendings(DAY).values()), 0)

    def test_weekly_pending_retried_by_scheduler(self):
        """Haftalık özet fail → pending; scheduler retry'ı LLM ile yayınlar (host metni yok)."""
        mem = self.s.social.memory_of(AID)
        memm.mark_weekly_pending(mem, "2026-11-29")
        self.s.client = RoutedClient(ok=False)
        out = self.s.retry_world_pendings(DAY)
        self.assertEqual(out["weekly"], 0)
        mem = self.s.social.memory_of(AID)
        self.assertTrue(mem["weekly_pending"])
        self.assertEqual(mem["weekly"], [])
        self.s.client = RoutedClient(ok=True)
        out = self.s.retry_world_pendings(DAY)
        self.assertEqual(out["weekly"], 1)
        mem = self.s.social.memory_of(AID)
        self.assertFalse(mem["weekly_pending"])
        self.assertEqual(mem["weekly"][-1]["week_end"], "2026-11-29")
        self.assertEqual(mem["weekly"][-1]["text"], "Hafta sakin ve verimli geçti.")
        self.assertEqual(self.s.retry_world_pendings(DAY)["weekly"], 0)

    def test_no_client_is_noop(self):
        self.s.client = None
        self.assertEqual(sum(self.s.retry_world_pendings(DAY).values()), 0)
        self.assertTrue(self._active()["news_pending"])

    def test_tick_runs_world_retry(self):
        self.s.client = RoutedClient(ok=True)
        self.s._last_retry_minute = -100
        out = self.s.tick_now(datetime(2026, 11, 29, 9, 30))
        self.assertEqual(out["retried_world"], 3)
        self.assertFalse(self._active()["news_pending"])
        self.assertFalse(self.s.world.get_agent(self.dead)["memorial_pending"])

    def test_tick_failure_then_next_tick_succeeds(self):
        client = RoutedClient(ok=False)
        self.s.client = client
        self.s._last_retry_minute = -100
        out = self.s.tick_now(datetime(2026, 11, 29, 9, 30))
        self.assertEqual(out["retried_world"], 0)
        self.assertTrue(self._active()["news_pending"])
        client.ok = True
        out = self.s.tick_now(datetime(2026, 11, 29, 9, 45))
        self.assertEqual(out["retried_world"], 3)


class PendingSurfPacksServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = make_sched(Path(self.tmp.name))
        self.httpd = srv_mod.create_server(self.s, host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.adir = self.s.out_root / self.s.current_day / AID
        self.adir.mkdir(parents=True, exist_ok=True)
        self.s.current_minute = 1439  # gün sonu: tüm paketler 'yaşanmış' (K11 süzgeci devre dışı)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _packs(self) -> list[dict]:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/home?agent={AID}", timeout=5) as r:
            return json.loads(r.read())["surf_packs"]

    def _pending(self, start: int) -> dict:
        return {
            "agent_id": AID, "day": self.s.current_day, "kind": "surf", "block_start": start,
            "reason": "llm_failed", **pq.new_pending(pq.utcnow(), ["secret-error"]),
        }

    def test_pending_json_included_as_pending(self):
        (self.adir / "session_0900.pending.json").write_text(json.dumps(self._pending(900)), encoding="utf-8")
        packs = self._packs()
        self.assertEqual(len(packs), 1)
        self.assertEqual(packs[0]["status"], "pending")
        self.assertTrue(packs[0]["pending"])
        self.assertEqual(packs[0]["block_start"], 900)
        self.assertNotIn("secret-error", json.dumps(packs))

    def test_resolved_pack_hides_stale_pending(self):
        (self.adir / "session_0900.pending.json").write_text(json.dumps(self._pending(900)), encoding="utf-8")
        (self.adir / "session_0900.json").write_text(
            json.dumps({"kind": "surf", "hud_line": "tamam", "surf_lines": ["x"]}), encoding="utf-8")
        packs = self._packs()
        self.assertEqual([p.get("hud_line") for p in packs], ["tamam"])

    def test_pending_and_ready_mix(self):
        (self.adir / "session_0900.pending.json").write_text(json.dumps(self._pending(900)), encoding="utf-8")
        (self.adir / "session_0830.json").write_text(
            json.dumps({"kind": "surf", "hud_line": "hazır", "surf_lines": ["x"]}), encoding="utf-8")
        packs = self._packs()
        self.assertEqual(len(packs), 2)
        self.assertEqual(sorted(p["status"] if "status" in p else "ready" for p in packs), ["pending", "ready"])

    def test_future_packs_hidden_until_minute(self):
        """K11: current_minute sonrasına ait surf paketleri (hazır ya da pending) görünmez (dosya adı = start_min)."""
        (self.adir / "session_1000.json").write_text(
            json.dumps({"kind": "surf", "hud_line": "gelecek", "surf_lines": ["x"]}), encoding="utf-8")
        (self.adir / "session_1100.pending.json").write_text(json.dumps(self._pending(1100)), encoding="utf-8")
        self.s.current_minute = 555
        self.assertEqual(self._packs(), [])
        self.s.current_minute = 1010
        packs = self._packs()
        self.assertEqual([p.get("hud_line") for p in packs], ["gelecek"])
        self.s.current_minute = 1100
        self.assertEqual(len(self._packs()), 2)


class LiveVisibilityServerTests(unittest.TestCase):
    """K11: start_day'de önceden üretilen gelecek-dakikalı içerik 'şimdi'den sonra görünmez."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = make_sched(Path(self.tmp.name))  # 09:15 → current_minute=555
        self.day = self.s.current_day
        self.httpd = srv_mod.create_server(self.s, host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.s.feed.add_post(AID, self.day, 500, "geçmiş post", "q", None)
        post = self.s.feed.add_post(AID, self.day, 600, "gelecek post", "q", None)
        self.s.feed.add_comment(post["id"], "x", "yorum", self.day, 700)
        self.s.social.add_episode(AID, self.day, 540, "surf", "Surf: geçmiş")
        self.s.social.add_episode(AID, self.day, 900, "surf", "Surf: gelecek")
        self.s.social.add_episode(AID, self.day, 600, "feed", "Paylaşım: gelecek")

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return json.loads(r.read())

    def test_feed_hides_future_posts(self):
        caps = [p["caption"] for p in self._get("/api/feed")["posts"]]
        self.assertEqual(caps, ["geçmiş post"])
        self.s.current_minute = 600
        caps = [p["caption"] for p in self._get("/api/feed")["posts"]]
        self.assertEqual(caps, ["gelecek post", "geçmiş post"])
        self.assertEqual(self._get("/api/feed")["posts"][0]["comments"], [])
        self.s.current_minute = 700
        self.assertEqual(len(self._get("/api/feed")["posts"][0]["comments"]), 1)

    def test_agent_detail_hides_future_feed_and_episodes(self):
        d = self._get(f"/api/agents/{AID}")
        self.assertEqual([p["caption"] for p in d["feed_posts"]], ["geçmiş post"])
        texts = [e["text"] for e in d["episodes"]]
        self.assertIn("Surf: geçmiş", texts)
        self.assertNotIn("Surf: gelecek", texts)
        self.assertNotIn("Paylaşım: gelecek", texts)

    def test_home_life_log_hides_future(self):
        h = self._get(f"/api/home?agent={AID}")
        texts = [e["text"] for e in h["life_log"]]
        self.assertIn("Surf: geçmiş", texts)
        self.assertNotIn("Surf: gelecek", texts)
        self.assertNotIn("Paylaşım: gelecek", texts)
        timeline_texts = [m.get("text") for m in h["memory_timeline"]]
        self.assertNotIn("Surf: gelecek", timeline_texts)
        self.s.current_minute = 1000
        h = self._get(f"/api/home?agent={AID}")
        self.assertIn("Surf: gelecek", [e["text"] for e in h["life_log"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
