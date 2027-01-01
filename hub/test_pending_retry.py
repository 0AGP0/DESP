#!/usr/bin/env python3
"""K10 pending retry: dünya haberi / anıt metni / yıllık bölüm (tick'te) + sunucuda pending surf paketleri."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta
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
                "headline": "Şehirde sağanak",
                "body": "Bütün gün yağmur yağdı.",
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
        self.assertEqual(self._active()["headline"], "Şehirde sağanak")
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


class DayPlanLockTests(unittest.TestCase):
    AID = "desp-cast-01"

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.s = ls.LiveScheduler(
            cast_path=FIXTURE, data_root=base, offline=True, budget_limit=1000,
        )

    def test_missing_today_agenda_does_not_replay_yesterday(self) -> None:
        ydir = self.s.out_root / "2026-11-28" / self.AID
        ydir.mkdir(parents=True, exist_ok=True)
        yesterday = {
            "day": "2026-11-28",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 540, "dur_min": 60, "intent": "disari", "atoms": ["yuru"], "ai": "none",
                 "note": "Yağmurda yürüyüş"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        (ydir / "agenda.json").write_text(json.dumps(yesterday), encoding="utf-8")
        today_agenda = self.s.out_root / "2026-11-29" / self.AID / "agenda.json"
        if today_agenda.exists():
            today_agenda.unlink()
        self.s.agendas.pop(self.AID, None)
        before = list(self.s.social.get_agent(self.AID).get("episodes") or [])
        self.s.tick_now(datetime(2026, 11, 29, 10, 0))
        after = list(self.s.social.get_agent(self.AID).get("episodes") or [])
        new_today = [e for e in after if e not in before and e.get("day") == "2026-11-29"]
        self.assertFalse(any("Yağmurda yürüyüş" in str(e.get("text") or "") for e in new_today))
        self.assertIsNone(self.s.today_agenda(self.AID))
        self.assertIsNone(self.s.device_sync_payload(self.AID, now=datetime(2026, 11, 29, 10, 0))["agenda"])
        self.assertEqual(self.s._dm_agendas(), {})
        httpd = srv_mod.create_server(self.s, host="127.0.0.1", port=0)
        self.addCleanup(httpd.server_close)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home?agent={self.AID}", timeout=5) as r:
            home = json.loads(r.read())
        self.assertNotEqual((home.get("now_doing") or {}).get("intent"), "wait")
        self.assertNotEqual((home.get("now_doing") or {}).get("note"), "Bugünün planı bekleniyor")
        self.assertNotEqual((home.get("now_doing") or {}).get("intent"), "disari")

    def test_missing_plan_keeps_last_night_sleep_at_0630(self) -> None:
        ydir = self.s.out_root / "2026-11-28" / self.AID
        ydir.mkdir(parents=True, exist_ok=True)
        yesterday = {
            "day": "2026-11-28",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 430, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
                {"start_min": 540, "dur_min": 60, "intent": "disari", "atoms": ["yuru"], "ai": "none",
                 "note": "Yağmurda yürüyüş"},
                {"start_min": 1130, "dur_min": 310, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        (ydir / "agenda.json").write_text(json.dumps(yesterday), encoding="utf-8")
        today_agenda = self.s.out_root / "2026-11-29" / self.AID / "agenda.json"
        if today_agenda.exists():
            today_agenda.unlink()
        self.s.agendas.pop(self.AID, None)
        self.s.tick_now(datetime(2026, 11, 29, 6, 30))
        httpd = srv_mod.create_server(self.s, host="127.0.0.1", port=0)
        self.addCleanup(httpd.server_close)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home?agent={self.AID}", timeout=5) as r:
            home = json.loads(r.read())
        self.assertEqual(home["now_doing"]["intent"], "sleep")
        self.assertEqual(home["now_doing"]["room"], "Yatak")
        payload = self.s.device_sync_payload(self.AID, now=datetime(2026, 11, 29, 6, 30))
        self.assertIsNone(payload["agenda"])
        self.assertEqual(payload["hint_pose"], "uyu")
        self.assertEqual(payload["hint_room"], "Yatak")

    def test_no_lived_night_does_not_invent_clock(self) -> None:
        self.s.agendas.pop(self.AID, None)
        today_agenda = self.s.out_root / "2026-11-29" / self.AID / "agenda.json"
        if today_agenda.exists():
            today_agenda.unlink()
        ydir = self.s.out_root / "2026-11-28" / self.AID / "agenda.json"
        if ydir.exists():
            ydir.unlink()
        self.s.world.get_agent(self.AID)["current_room"] = "Yatak"
        self.s.tick_now(datetime(2026, 11, 29, 6, 30))
        self.assertIsNone(self.s.continuity_night(self.AID))
        httpd = srv_mod.create_server(self.s, host="127.0.0.1", port=0)
        self.addCleanup(httpd.server_close)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home?agent={self.AID}", timeout=5) as r:
            home = json.loads(r.read())
        self.assertNotEqual((home.get("now_doing") or {}).get("intent"), "wait")
        self.assertNotEqual((home.get("now_doing") or {}).get("intent"), "sleep")
        self.assertEqual((home.get("now_doing") or {}).get("room"), "Yatak")

    def test_missing_plan_wakes_and_does_not_resleep_tonight(self) -> None:
        ydir = self.s.out_root / "2026-11-28" / self.AID
        ydir.mkdir(parents=True, exist_ok=True)
        yesterday = {
            "day": "2026-11-28",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 430, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
                {"start_min": 1130, "dur_min": 310, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        (ydir / "agenda.json").write_text(json.dumps(yesterday), encoding="utf-8")
        today_agenda = self.s.out_root / "2026-11-29" / self.AID / "agenda.json"
        if today_agenda.exists():
            today_agenda.unlink()
        self.s.agendas.pop(self.AID, None)
        self.s.tick_now(datetime(2026, 11, 29, 10, 0))
        httpd = srv_mod.create_server(self.s, host="127.0.0.1", port=0)
        self.addCleanup(httpd.server_close)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        port = httpd.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home?agent={self.AID}", timeout=5) as r:
            home = json.loads(r.read())
        self.assertNotEqual(home["now_doing"]["intent"], "sleep")
        self.assertNotEqual(home["now_doing"]["intent"], "wait")
        self.assertEqual(home["now_doing"]["intent"], "idle")
        self.assertEqual(home["now_doing"]["room"], "Salon")
        self.s.tick_now(datetime(2026, 11, 29, 19, 0))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home?agent={self.AID}", timeout=5) as r:
            evening = json.loads(r.read())
        self.assertNotEqual(evening["now_doing"]["intent"], "sleep")
        payload = self.s.device_sync_payload(self.AID, now=datetime(2026, 11, 29, 19, 0))
        self.assertIsNone(payload["agenda"])
        self.assertNotEqual(payload.get("hint_pose"), "uyu")

    def test_wait_day_pays_rent_and_keeps_needs_and_care(self) -> None:
        ydir = self.s.out_root / "2026-11-28" / self.AID
        ydir.mkdir(parents=True, exist_ok=True)
        yesterday = {
            "day": "2026-11-28",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 430, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
                {"start_min": 1130, "dur_min": 310, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        (ydir / "agenda.json").write_text(json.dumps(yesterday), encoding="utf-8")
        ag = self.s.world.get_agent(self.AID)
        ag["rent_due_in_days"] = 1
        ag["money"] = 20000
        ag["illness"] = 20
        hunger_before = int(ag["needs"]["hunger"])
        pet = ag.get("pet")
        if not isinstance(pet, dict):
            ag["pet"] = {"species": "balık", "name": "Mırnav", "hunger": 80, "affection": 80,
                         "alive": True, "stage": "yavru"}
            pet = ag["pet"]
        pet_hunger = int(pet.get("hunger") or 0)
        money_before = int(ag["money"])
        self.s.tick_now(datetime(2026, 11, 29, 7, 10))
        self.s.tick_now(datetime(2026, 11, 29, 11, 0))
        ag = self.s.world.get_agent(self.AID)
        rent = int(ag["rent_amount"])
        self.assertLessEqual(int(ag["money"]), money_before - rent)
        self.assertGreaterEqual(money_before - int(ag["money"]), rent)
        self.assertEqual(int(ag["needs"]["hunger"]), hunger_before)
        self.assertEqual(int(ag["illness"]), 20)
        if isinstance(ag.get("pet"), dict):
            self.assertNotEqual(int(ag["pet"].get("hunger") or 0), pet_hunger)
        eps = [e for e in self.s.social.get_agent(self.AID).get("episodes") or [] if e.get("day") == "2026-11-29"]
        self.assertTrue(any(e.get("kind") == "rent" for e in eps))
        self.assertFalse(any(e.get("kind") in {"meal", "work", "order", "surf", "dm"} for e in eps))
        self.assertFalse(any("Yağmurda yürüyüş" in str(e.get("text") or "") for e in eps))

    def test_late_plan_still_tries_shop_after_arrival(self) -> None:
        """Geç gelen planda sipariş denemesi traits yüzünden atlanmaz."""
        self.s.tick_now(datetime(2026, 11, 29, 14, 0))
        ag = self.s.world.get_agent(self.AID)
        ag["money"] = 20000
        ag["debt"] = 0
        ag["rent_overdue_days"] = 0
        ag["savings_goal"] = None
        ag.pop("ai_order_day", None)

        class OrderClient:
            model = "fake"

            def complete(self, system: str, user: str, category: str = "general") -> str:
                if system == ws.ORDER_SYSTEM:
                    return json.dumps({
                        "order": {"shop": "Dükkan", "item": "Seramik çaydanlık", "price": 400, "reason": "çay"},
                    }, ensure_ascii=False)
                raise RuntimeError("unrouted")

        self.s.client = OrderClient()
        wire = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 480, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
                {"start_min": 900, "dur_min": 50, "intent": "leisure", "atoms": ["pc_surf"], "ai": "surf"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        self.s.activate_arrived_plan(self.AID, "2026-11-29", wire, 840)
        pending = self.s.world.get_agent(self.AID).get("_pending_shop")
        ordered = [o for o in (self.s.world.get_agent(self.AID).get("orders") or []) if o.get("item") == "Seramik çaydanlık"]
        self.assertTrue(pending or ordered)

    def test_late_plan_applies_future_surf_feedback_and_episode(self) -> None:
        """Geç planda henüz gelmemiş surf bloğu geri besleme ve günlük satırı alır."""
        import session_writer as sw

        self.s.tick_now(datetime(2026, 11, 29, 14, 0))
        fun_before = int(self.s.world.get_agent(self.AID)["needs"]["fun"])

        class SurfClient:
            model = "fake"

            def complete(self, system: str, user: str, category: str = "general") -> str:
                if system == sw.SESSION_SYSTEM:
                    return json.dumps({
                        "hud_line": "yağmur listesi",
                        "surf_lines": ["çalma listesi", "kısa mola", "hava durumu"],
                    }, ensure_ascii=False)
                raise RuntimeError("unrouted")

        self.s.client = SurfClient()
        wire = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 480, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
                {"start_min": 900, "dur_min": 50, "intent": "leisure", "atoms": ["pc_surf"], "ai": "surf"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        self.s.activate_arrived_plan(self.AID, "2026-11-29", wire, 840)
        adir = self.s.out_root / "2026-11-29" / self.AID
        self.assertTrue((adir / "session_0900.json").exists())
        eps = [e for e in self.s.social.get_agent(self.AID).get("episodes") or [] if e.get("kind") == "surf"]
        self.assertTrue(any("yağmur listesi" in str(e.get("text") or "") for e in eps), eps)
        thoughts = [t.get("id") for t in self.s.world.get_agent(self.AID).get("thoughts") or []]
        self.assertIn("surf_enjoy", thoughts)
        self.assertGreaterEqual(int(self.s.world.get_agent(self.AID)["needs"]["fun"]), fun_before)

    def test_late_plan_goal_set_writes_savings_episode(self) -> None:
        """Geç planda birikim hedefi günlüğe yazılır."""
        self.s.tick_now(datetime(2026, 11, 29, 14, 0))
        ag = self.s.world.get_agent(self.AID)
        ag["money"] = 19000  # Kira sonrası 17.000 kalır, 18.000 için birikim gerekir.
        ag["debt"] = 0
        ag["rent_overdue_days"] = 0
        ag["rent_due_in_days"] = 3
        ag["savings_goal"] = None
        ag.pop("ai_order_day", None)

        class GoalClient:
            model = "fake"

            def complete(self, system: str, user: str, category: str = "general") -> str:
                if system == ws.ORDER_SYSTEM:
                    return json.dumps({
                        "order": {"shop": "Dükkan", "item": "Antika pusula", "price": 18000, "reason": "koleksiyon"},
                    }, ensure_ascii=False)
                raise RuntimeError("unrouted")

        self.s.client = GoalClient()
        wire = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 900, "dur_min": 50, "intent": "dinlen", "atoms": ["dinlen"], "ai": "none"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        self.s.activate_arrived_plan(self.AID, "2026-11-29", wire, 840)
        goal = self.s.world.get_agent(self.AID).get("savings_goal") or {}
        self.assertEqual(goal.get("item"), "Antika pusula")
        eps = [e for e in self.s.social.get_agent(self.AID).get("episodes") or [] if e.get("kind") == "goal"]
        self.assertTrue(any(str(e.get("ref") or "").startswith("savings_goal_set:") for e in eps), eps)

    def test_late_plan_skips_missed_morning_and_starts_rest(self) -> None:
        self.s.tick_now(datetime(2026, 11, 29, 14, 0))
        wire = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 480, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
                {"start_min": 765, "dur_min": 40, "intent": "disari", "atoms": ["yuru"], "ai": "none",
                 "note": "Oglen yuruyusu"},
                {"start_min": 900, "dur_min": 50, "intent": "surf", "atoms": ["pc_surf"], "ai": "surf"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        adir = self.s.out_root / "2026-11-29" / self.AID
        adir.mkdir(parents=True, exist_ok=True)
        (adir / "agenda.json").write_text(json.dumps(wire), encoding="utf-8")
        self.s.agendas[self.AID] = wire
        self.s.current_minute = 840  # 14:00
        self.s.activate_arrived_plan(self.AID, "2026-11-29", wire, 840)
        self.s._record_agenda_progress("2026-11-29", 840)
        eps = [e for e in self.s.social.get_agent(self.AID).get("episodes") or [] if e.get("day") == "2026-11-29"]
        self.assertFalse(any("Oglen yuruyusu" in str(e.get("text") or e.get("note") or "") for e in eps))
        self.assertFalse(any(int(e.get("minute") or 0) == 765 for e in eps))
        self.assertEqual(self.s.world.get_agent(self.AID).get("sleep_applied_day"), "2026-11-29")
        self.assertFalse((adir / "session_0765.json").exists())

    def test_late_plan_minute_does_not_skip_next_morning(self) -> None:
        self.s.tick_now(datetime(2026, 11, 29, 14, 0))
        late = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 900, "dur_min": 50, "intent": "dinlen", "atoms": ["dinlen"], "ai": "none",
                 "note": "Aksam dinlenme"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        adir = self.s.out_root / "2026-11-29" / self.AID
        adir.mkdir(parents=True, exist_ok=True)
        (adir / "agenda.json").write_text(json.dumps(late), encoding="utf-8")
        self.s.agendas[self.AID] = late
        self.s.activate_arrived_plan(self.AID, "2026-11-29", late, 840)
        nxt = {
            "day": "2026-11-30",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 540, "dur_min": 40, "intent": "kahvalti", "atoms": ["ye_masa"], "ai": "none",
                 "note": "Sabah kahvaltisi"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        ndir = self.s.out_root / "2026-11-30" / self.AID
        ndir.mkdir(parents=True, exist_ok=True)
        (ndir / "agenda.json").write_text(json.dumps(nxt), encoding="utf-8")
        self.s.tick_now(datetime(2026, 11, 30, 0, 0))
        self.s.tick_now(datetime(2026, 11, 30, 9, 30))
        eps = [e for e in self.s.social.get_agent(self.AID).get("episodes") or [] if e.get("day") == "2026-11-30"]
        breakfast = [e for e in eps if e.get("kind") == "yemek" and int(e.get("minute") or 0) == 540]
        self.assertTrue(breakfast, msg=eps)
        self.assertNotIn("yiyor", str(breakfast[0].get("text") or ""))

    def test_yesterday_mastery_hours_close_even_if_today_waits(self) -> None:
        ydir = self.s.out_root / "2026-11-28" / self.AID
        ydir.mkdir(parents=True, exist_ok=True)
        yesterday = {
            "day": "2026-11-28",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 600, "dur_min": 180, "intent": "hobi", "atoms": ["kitap"], "ai": "none"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        (ydir / "agenda.json").write_text(json.dumps(yesterday), encoding="utf-8")
        today = self.s.out_root / "2026-11-29" / self.AID / "agenda.json"
        if today.exists():
            today.unlink()
        self.s.agendas[self.AID] = yesterday
        ag = self.s.world.get_agent(self.AID)
        ag["life_goal"] = {
            "status": "active",
            "kind": "catalog_minutes",
            "measure": "catalog_minutes",
            "title": "Kitap",
            "why": "ustalik",
            "progress": 0.0,
            "target": {"atoms": ["kitap"], "value": 4800.0, "minutes_done": 0.0},
        }
        self.s.tick_now(datetime(2026, 11, 29, 0, 5))
        done = float((self.s.world.get_agent(self.AID).get("life_goal") or {}).get("target", {}).get("minutes_done") or 0)
        self.assertGreater(done, 0.0)

    def test_late_plan_skips_past_dm_sessions(self) -> None:
        self.s.tick_now(datetime(2026, 11, 29, 14, 0))
        wire = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 480, "dur_min": 40, "intent": "kahvalti", "atoms": ["ye_masa"], "ai": "none"},
                {"start_min": 600, "dur_min": 120, "intent": "hobi", "atoms": ["kitap"], "ai": "none"},
                {"start_min": 900, "dur_min": 50, "intent": "dinlen", "atoms": ["dinlen"], "ai": "none"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        adir = self.s.out_root / "2026-11-29" / self.AID
        adir.mkdir(parents=True, exist_ok=True)
        (adir / "agenda.json").write_text(json.dumps(wire), encoding="utf-8")
        self.s.agendas[self.AID] = wire
        self.s.activate_arrived_plan(self.AID, "2026-11-29", wire, 840)
        self.s.tick_now(datetime(2026, 11, 29, 14, 1))
        self.assertIsNotNone(self.s.engine)
        past = [
            rec for rec in (self.s.engine.records or [])
            if rec.get("agent_id") == self.AID and int(rec.get("minute") or 0) < 840
        ]
        queued = [
            m for m, _seq, aid, trig in self.s.engine._queue
            if aid == self.AID and trig == "base" and int(m) < 840
        ]
        self.assertEqual(past, [])
        self.assertEqual(queued, [])

    def test_restart_midday_keeps_blocks_finished_during_downtime(self) -> None:
        wire = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 720, "dur_min": 40, "intent": "dinlen", "atoms": ["dinlen"], "ai": "none",
                 "note": "Ogle dinlenmesi"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        adir = self.s.out_root / "2026-11-29" / self.AID
        adir.mkdir(parents=True, exist_ok=True)
        (adir / "agenda.json").write_text(json.dumps(wire), encoding="utf-8")
        self.s.tick_now(datetime(2026, 11, 29, 10, 0))
        root = self.s.data_root
        restarted = ls.LiveScheduler(cast_path=FIXTURE, data_root=root, offline=True, budget_limit=1000)
        restarted.tick_now(datetime(2026, 11, 29, 15, 0))
        eps = [e for e in restarted.social.get_agent(self.AID).get("episodes") or [] if e.get("day") == "2026-11-29"]
        self.assertTrue(
            any("Ogle dinlenmesi" in str(e.get("text") or e.get("note") or "") for e in eps),
            msg=eps,
        )

    def test_tomorrow_plan_waits_for_morning_life(self) -> None:
        today = {
            "day": "2026-11-29",
            "agent_id": self.AID,
            "blocks": [
                {"start_min": 430, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
                {"start_min": 600, "dur_min": 40, "intent": "dinlen", "atoms": ["dinlen"], "ai": "none"},
                {"start_min": 1130, "dur_min": 310, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ],
        }
        adir = self.s.out_root / "2026-11-29" / self.AID
        adir.mkdir(parents=True, exist_ok=True)
        (adir / "agenda.json").write_text(json.dumps(today), encoding="utf-8")
        (adir / "agenda.meta.json").write_text(
            json.dumps({"source": "llm", "day": "2026-11-29", "status": "done"}),
            encoding="utf-8",
        )
        self.s.agendas[self.AID] = today
        tomorrow_meta = self.s.out_root / "2026-11-30" / self.AID / "agenda.meta.json"
        tomorrow_agenda = self.s.out_root / "2026-11-30" / self.AID / "agenda.json"
        self.s.tick_now(datetime(2026, 11, 29, 18, 0))
        self.assertFalse(tomorrow_meta.exists())
        self.assertFalse(tomorrow_agenda.exists())
        self.s.tick_now(datetime(2026, 11, 29, 19, 0))
        self.assertFalse(tomorrow_meta.exists())
        self.assertFalse(tomorrow_agenda.exists())
        self.assertEqual(self.s.today_agenda(self.AID).get("day"), "2026-11-29")

    def test_quota_cooldown_does_not_exhaust_news_retry_cap(self) -> None:
        """Kota kapalıyken 6 deneme tavanı dolmamalı; kota açılınca haber yazılmalı."""
        import llm_resilience as lr

        class QuotaThenNews:
            model = "fake"

            def __init__(self) -> None:
                self.quota = True
                self.news_calls = 0

            def complete(self, system: str, user: str, category: str = "general") -> str:
                if self.quota:
                    raise lr.DailyQuotaCooldownError("daily quota")
                if system == calm.NEWS_SYSTEM:
                    self.news_calls += 1
                    headlines = (
                        ("Karaköy iskelesinde martı sürüsü bekledi", "Sabah vapuru yanaşırken yolcular güvertede bekledi."),
                        ("Çay ocağında yeni demlik kaynadı", "Esnaf öğleden sonra sırayla çay molası verdi."),
                        ("Belediye otobüsü durakta biraz bekledi", "Yolcular kartlarını basıp sessizce bindi."),
                    )
                    headline, body = headlines[min(self.news_calls - 1, len(headlines) - 1)]
                    return json.dumps({
                        "headline": headline,
                        "body": body,
                        "axes": {"mood": 1},
                    }, ensure_ascii=False)
                raise RuntimeError("unrouted")

        client = QuotaThenNews()
        with tempfile.TemporaryDirectory() as tmp:
            s = ls.LiveScheduler(cast_path=FIXTURE, data_root=Path(tmp), client=client, budget_limit=1000)
            seed_pendings(s)
            start = datetime(2026, 11, 29, 0, 5)
            for i in range(0, 11 * 60 - 5, 5):
                now = start + timedelta(minutes=i)
                s.retry_world_pendings(DAY, now=now)
            self.assertTrue(self._pending_daily_or_weekly(s))
            self.assertTrue(
                s._world_retry_due("world_news", DAY, datetime(2026, 11, 29, 11, 0)),
                "kota 11:00'de açılınca haber yeniden denenmeli",
            )
            client.quota = False
            out = s.retry_world_pendings(DAY, now=datetime(2026, 11, 29, 11, 0))
            self.assertGreaterEqual(out["news"], 1)
            self.assertGreaterEqual(client.news_calls, 1)

    def _pending_daily_or_weekly(self, sched: ls.LiveScheduler) -> bool:
        cal = sched.world._calendar()
        for key in ("weekly_event", "daily_bulletin", "active_event"):
            slot = cal.get(key)
            if isinstance(slot, dict) and slot.get("news_pending"):
                return True
        return False

    def test_world_pending_retry_applies_backoff_and_daily_cap(self) -> None:
        """Sürekli fail olan world_news her tick'te LLM spam'lemez; backoff + günlük tavan uygular."""
        fail_client = RoutedClient(ok=False)
        with tempfile.TemporaryDirectory() as tmp:
            s = ls.LiveScheduler(cast_path=FIXTURE, data_root=Path(tmp), client=fail_client, budget_limit=1000)
            seed_pendings(s)
            # 1 gün boyunca 20 dk arayla 72 kez çağır -> günde en fazla WORLD_RETRY_MAX_PER_DAY deneme (slot başına)
            for m in range(10, 1440, 20):
                s.retry_world_pendings(DAY, now=datetime(2026, 11, 29, m // 60, m % 60))
            news_calls = [c for c in fail_client.calls if c == calm.NEWS_SYSTEM[:40]]
            self.assertGreaterEqual(len(news_calls), 1)
            self.assertLessEqual(len(news_calls), ls.LiveScheduler.WORLD_RETRY_MAX_PER_DAY * 2)

    def test_first_day_retry_does_not_summarize_unlived_previous_day(self) -> None:
        """İlk günde hiç yaşanmamış (day0 - 1) gün için daily_digest LLM çağrısı yapılmaz."""
        client = RoutedClient(ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            s = ls.LiveScheduler(cast_path=FIXTURE, data_root=Path(tmp), client=client, budget_limit=1000)
            s.current_day = DAY
            out = s.retry_world_pendings(DAY, now=datetime(2026, 11, 29, 10, 0))
            self.assertEqual(out["daily_digest"], 0)
            self.assertEqual(len(client.calls), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
