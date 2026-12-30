#!/usr/bin/env python3
"""Hub sunucusu, canlı 1× zamanlayıcı (K11), cihaz sync/heartbeat (K12, T15, T16) ve Web UI (K2, K9) testleri."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import server as srv_mod  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402


class HubIntegrationTests(unittest.TestCase):
    def setUp(self):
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
            client=BirthClient(),
        )
        self.sched.tick_now(datetime(2026, 11, 29, 9, 15))
        self.httpd = srv_mod.create_server(self.sched, host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _get(self, path: str) -> tuple[int, bytes]:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return r.status, r.read()

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_health_agents_threads_memorials_budget(self):
        st, raw = self._get("/api/health")
        self.assertEqual(st, 200)
        h = json.loads(raw)
        self.assertTrue(h["ok"])
        self.assertEqual(h["agents"], 7)
        self.assertEqual(h["alive_count"], 7)
        self.assertEqual(h["game_day"], "2026-11-29")
        self.assertEqual(h["game_minute"], 9 * 60 + 15)
        self.assertIn("data_root", h)
        self.assertIn("offline", h)
        self.assertTrue(h["offline"])
        self.assertIn("uptime_started_at", h)
        self.assertIn("last_tick_iso", h)
        self.assertIn("last_tick_error", h)

        _, raw = self._get("/api/agents")
        agents = json.loads(raw)["agents"]
        self.assertEqual(len(agents), 7)

        _, raw = self._get("/api/agents/desp-cast-01")
        detail = json.loads(raw)
        self.assertEqual(detail["agent_id"], "desp-cast-01")
        self.assertEqual(len(detail["bonds"]), 6)
        self.assertIn("health", detail)
        self.assertIn("mood", detail)
        self.assertIn("depression", detail)
        self.assertIn("invested", detail)
        self.assertIn("gambling_stats", detail)
        self.assertIn("pet", detail)
        self.assertIn("wall_posts", detail)
        self.assertIn("feed_posts", detail)
        import personality as pers
        self.assertEqual(len(detail["traits"]), len(pers.TRAIT_KEYS))

        _, raw = self._get("/api/threads")
        self.assertIn("threads", json.loads(raw))

        _, raw = self._get("/api/feed")
        self.assertIn("posts", json.loads(raw))

        st, raw = self._get("/api/home?agent=desp-cast-01")
        self.assertEqual(st, 200)
        home = json.loads(raw)
        self.assertEqual(home["agent"]["agent_id"], "desp-cast-01")
        self.assertIn("life_log", home)

        _, raw = self._get("/api/threads?agent=desp-cast-01")
        self.assertIn("threads", json.loads(raw))

        _, raw = self._get("/api/memorials")
        self.assertEqual(json.loads(raw)["memorials"], [])

        _, raw = self._get("/api/budget")
        self.assertEqual(json.loads(raw)["limit"], 400)

    def test_web_ui_primary_nav_and_no_game_forms_k9(self):
        st, raw = self._get("/")
        self.assertEqual(st, 200)
        html = raw.decode("utf-8")
        self.assertIn("DESP", html)
        self.assertIn("Giriş", html)
        st, live = self._get("/web/app.html")
        self.assertEqual(st, 200)
        live_html = live.decode("utf-8")
        self.assertIn("api-map.js", live_html)
        self.assertIn("canli.js", live_html)
        self.assertIn("canli.css", live_html)
        st, canli = self._get("/web/lab/canli.js")
        self.assertEqual(st, 200)
        canli_js = canli.decode("utf-8").lower()
        # K9: takip ekranında sipariş/ilişki formu yok
        self.assertNotIn("<form", canli_js)
        self.assertNotIn("type=\"submit\"", canli_js)
        st, cmap = self._get("/web/api-map.js")
        self.assertEqual(st, 200)
        self.assertIn("DESP_API", cmap.decode("utf-8"))
        st, css = self._get("/web/ray.css")
        self.assertEqual(st, 200)
        self.assertIn("#0c0c0e", css.decode("utf-8").lower())
        st, lab = self._get("/web/lab/index.html")
        self.assertEqual(st, 200)
        self.assertIn("sol ray", lab.decode("utf-8").lower())
        st, ray = self._get("/web/lab/sade-ray.html")
        self.assertEqual(st, 200)
        rh = ray.decode("utf-8")
        self.assertIn("sade-ray.js", rh)
        self.assertIn("#0c0c0e", rh.lower())
        self.assertIn("#e8b84a", rh.lower())
        self.assertNotIn("Gün planı", rh)
        st, app = self._get("/web/lab/sade-ray.js")
        self.assertEqual(st, 200)
        js = app.decode("utf-8")
        self.assertIn("Ana", js)
        self.assertIn("Günlük", js)
        self.assertIn("journal", js)
        self.assertIn("data-jfilter", js)
        self.assertIn("j-filters", js)
        self.assertIn("DESP", js)
        self.assertIn("Ekonomi", js)
        self.assertIn("Dünya", js)
        self.assertIn("opts.live", js)
        # Yazışma/Sosyal ayrı sekme değil — tek DESP paneli (NAV’da yok)
        self.assertIn('["desp"', js)
        self.assertNotIn('["yazisma"', js)
        nav_block = js.split("const NAV = [")[1].split("];")[0]
        self.assertNotIn('"sosyal"', nav_block)
        self.assertNotIn('"yazisma"', nav_block)
        # Menü sekmesi yok — tüm sayfalar NAV’da
        self.assertNotRegex(js, r'\["menu"')
        self.assertNotIn('"Menü"', js)
        self.assertNotIn("agendaStrip", js)
        # Yatay şerit yok; Ana’da sabit yükseklik aktivite listesi
        self.assertNotIn('class="strip"', js)
        self.assertIn("act-panel", js)
        self.assertIn("act-scroll", js)
        # Instagram dikey akış — tek post pager yok
        self.assertIn("desp-scroll", js)
        self.assertIn("dm-inbox", js)
        self.assertNotIn("feedPage", js)
        # home API mekanik alanları
        st, home = self._get("/api/home?agent=desp-cast-01")
        self.assertEqual(st, 200)
        body = json.loads(home)
        for key in (
            "needs",
            "agenda_blocks",
            "bonds",
            "career",
            "life_goal",
            "memory_timeline",
            "digest",
            "sleep",
        ):
            self.assertIn(key, body)
        self.assertTrue(body["bonds"])
        self.assertIn("open_loops", body["bonds"][0])
        st, cmap = self._get("/web/api-map.js")
        self.assertEqual(st, 200)
        amap = cmap.decode("utf-8")
        self.assertIn("mapSleep", amap)
        self.assertIn("open_loops", amap)
        self.assertIn("career: \"is\"", amap)
        self.assertIn("mapStoriesFromFeed", amap)
        self.assertIn("mapCompletedGoals", amap)
        self.assertIn("mapPastPets", amap)
        self.assertIn("completed_goals", body)
        self.assertIn("past_pets", body)
        st, rayjs = self._get("/web/lab/sade-ray.js")
        self.assertEqual(st, 200)
        ray_src = rayjs.decode("utf-8")
        self.assertIn("j-digest", ray_src)
        self.assertIn("Birikim hedefi", ray_src)
        self.assertIn("thoughtsHtml", ray_src)
        self.assertIn("Tamamlananlar", ray_src)
        self.assertIn("Geçmiş", ray_src)
        self.assertIn("eco-past-pet", ray_src)
        self.assertIn('class="weather is-pending"', ray_src)
        self.assertIn("[-300:]", (HUB_DIR / "server.py").read_text(encoding="utf-8"))

    def test_api_world_l6(self):
        _, raw = self._get("/api/world")
        body = json.loads(raw)
        self.assertIn("calendar", body)
        self.assertIn("news", body)
        self.assertIn("market", body)
        self.assertIn("season", body["calendar"])
        self.assertIn("weather", body)
        self.assertIn("label", body["weather"])
        self.assertIn("weather", body["calendar"])

    def test_device_sync_contains_no_chat_text_k2_k12(self):
        st, raw = self._get("/api/device/desp-cast-01/sync")
        self.assertEqual(st, 200)
        sync = json.loads(raw)
        self.assertEqual(sync["agent_id"], "desp-cast-01")
        self.assertTrue(sync["alive"])
        self.assertNotIn("messages", sync)
        self.assertNotIn("threads", sync)
        self.assertIn("timeline", sync)
        self.assertIn("sleep", sync)
        self.assertIn("hint_pose", sync)
        self.assertIn("hint_room", sync)

    def test_live_clock_ssot_matches_device_and_home_when_tick_lags(self):
        """Canlıda cihaz, sağlık saati ve şimdi yazısı aynı İstanbul dakikasını kullanır."""
        aid = "desp-cast-01"
        self.sched.offline = False
        self.sched.current_day = "2026-11-29"
        self.sched.current_minute = 600  # yaşanan imleç geride
        frozen = datetime(2026, 11, 29, 10, 7)
        self.sched._game_now = lambda: frozen
        self.sched.agendas[aid] = {
            "day": "2026-11-29",
            "agent_id": aid,
            "blocks": [
                {"start_min": 600, "dur_min": 5, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
                {"start_min": 605, "dur_min": 40, "intent": "hobi", "ai": "none", "atoms": ["kitap"]},
            ],
        }
        sync = self.sched.device_sync_payload(aid)
        health = self.sched.health_snapshot()
        home_st, home_raw = self._get(f"/api/home?agent={aid}")
        self.assertEqual(home_st, 200)
        home = json.loads(home_raw)
        self.assertEqual(sync["game_minute"], 10 * 60 + 7)
        self.assertEqual(health["game_minute"], 10 * 60 + 7)
        self.assertEqual((home.get("now_doing") or {}).get("intent"), "hobi")
        self.assertEqual((home.get("now_doing") or {}).get("start_min"), 605)

    def test_web_poll_tracks_device_sync_cadence(self):
        app = (ROOT / "hub" / "web" / "app.html").read_text(encoding="utf-8")
        admin = (ROOT / "hub" / "web" / "admin.js").read_text(encoding="utf-8")
        start = (ROOT / "deploy" / "railway" / "start.py").read_text(encoding="utf-8")
        self.assertIn("const POLL_MS = 5000;", app)
        self.assertIn("const POLL_MS = 5000;", admin)
        self.assertIn('"--poll", "5"', start)

    def test_device_sync_bladder_hard_once_per_crisis(self):
        """Aynı mesane krizinde ikinci sync banyo kesicisini tekrar basmasın."""
        aid = "desp-cast-01"
        ag = self.sched.world.get_agent(aid)
        ag["needs"]["bladder"] = 20
        ag["presence"] = "home"
        ag["_needs_asleep"] = False
        self.sched.agendas[aid] = {
            "day": self.sched.current_day,
            "agent_id": aid,
            "blocks": [
                {"start_min": 540, "dur_min": 40, "intent": "hijyen", "ai": "none", "atoms": ["dus"]},
            ],
        }
        first = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 9, 15))
        second = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 9, 16))
        self.assertTrue(any(e.get("kind") == "bladder_hard" for e in first.get("body_events") or []), first.get("body_events"))
        self.assertFalse(any(e.get("kind") == "bladder_hard" for e in second.get("body_events") or []), second.get("body_events"))

    def test_device_sync_sleep_hint_from_agenda(self):
        import sleep_model as slm
        aid = "desp-cast-01"
        agenda = {
            "day": "2026-11-29",
            "agent_id": aid,
            "blocks": [
                {"start_min": 480, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
                {"start_min": 600, "dur_min": 60, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
                {"start_min": 720, "dur_min": 60, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.sched.agendas[aid] = agenda
        day_dir = self.sched._day_dir("2026-11-29") / aid
        day_dir.mkdir(parents=True, exist_ok=True)
        (day_dir / "agenda.json").write_text(json.dumps(agenda), encoding="utf-8")
        # Gece: 23:00 → uyu / Yatak
        sync = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 23, 0))
        self.assertEqual(sync["sleep"]["bedtime_min"], 1320)
        self.assertEqual(sync["sleep"]["wake_min"], 480)
        self.assertEqual(sync["hint_pose"], "uyu")
        self.assertEqual(sync["hint_room"], "Yatak")
        self.assertTrue(slm.in_night_window(23 * 60, {"bedtime": 1320, "wake": 480}))
        # Gündüz: hint yok
        sync2 = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 12, 0))
        self.assertIsNone(sync2["hint_pose"])
        self.assertIsNone(sync2["hint_room"])

    def test_device_sync_away_presence(self):
        aid = "desp-cast-01"
        ag = self.sched.world.get_agent(aid)
        ag["presence"] = "away"
        ag["away_place"] = "park"
        sync = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 14, 0))
        self.assertEqual(sync["presence"], "away")
        self.assertEqual(sync["away_place"], "park")
        self.assertEqual(sync["hint_pose"], "away")
        self.assertEqual(sync["hint_room"], "Hol")
        ag["presence"] = "home"
        ag["away_place"] = None
        sync_home = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 14, 0))
        self.assertEqual(sync_home["presence"], "home")
        self.assertIsNone(sync_home["away_place"])

    def test_device_sync_sends_window_but_server_keeps_full_day(self):
        aid = "desp-cast-01"
        blocks = [
            {"start_min": 480 + 30 * i, "dur_min": 30, "intent": "dinlenme", "ai": "none", "atoms": ["dizi"]}
            for i in range(32)
        ]
        agenda = {"day": "2026-11-29", "agent_id": aid, "blocks": blocks}
        self.sched.agendas[aid] = agenda
        # 10:00 = 600. 600'den önce biten bloklar (480–599) cihaza gitmez; süren blok 570–600 bitmiş sayılır.
        sync = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 10, 0))
        got = sync["agenda"]["blocks"]
        self.assertEqual(len(got), ls.DEVICE_AGENDA_WINDOW)
        self.assertEqual(got[0]["start_min"], 600)
        self.assertTrue(all(b["start_min"] + b["dur_min"] > 600 for b in got))
        self.assertEqual(sorted(b["start_min"] for b in got), [b["start_min"] for b in got])
        # Sunucudaki tam plan değişmez
        self.assertEqual(len(self.sched.agendas[aid]["blocks"]), 32)
        # Gün sonu (23:55 = 1435, tüm bloklar bitmiş): boş liste yerine son blok döner
        end_sync = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 23, 55))
        self.assertEqual(len(end_sync["agenda"]["blocks"]), 1)
        self.assertEqual(end_sync["agenda"]["blocks"][0]["start_min"], blocks[-1]["start_min"])

    def test_device_sync_keeps_sleep_longer_than_960(self):
        aid = "desp-cast-01"
        agenda = {
            "day": "2026-11-29",
            "agent_id": aid,
            "blocks": [
                {"start_min": 300, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
                {"start_min": 420, "dur_min": 1020, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.sched.agendas[aid] = agenda
        sync = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 8, 0))
        sleep = [b for b in sync["agenda"]["blocks"] if b["intent"] == "sleep"][0]
        self.assertEqual(sleep["dur_min"], 1020)

    def test_resolve_data_root_layout(self):
        base = Path(self.tmp.name) / "prod"
        paths = ls.resolve_data_paths(base)
        self.assertEqual(paths["data_root"], base)
        self.assertTrue(paths["threads_root"].is_dir())
        self.assertTrue(paths["out_root"].is_dir())
        self.assertEqual(paths["world_path"].name, "world.json")
        self.assertEqual(paths["budget_path"].name, "budget.json")
        self.assertEqual(paths["feed_path"].name, "feed_posts.json")
        # Eski ad uyumu
        legacy = Path(self.tmp.name) / "legacy"
        legacy.mkdir()
        (legacy / "world_state.json").write_text("{}", encoding="utf-8")
        (legacy / "social_state.json").write_text("{}", encoding="utf-8")
        p2 = ls.resolve_data_paths(legacy)
        self.assertEqual(p2["world_path"].name, "world_state.json")
        self.assertEqual(p2["social_path"].name, "social_state.json")

    def test_hub_token_rejects_unauthorized(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = srv_mod.create_server(self.sched, host="127.0.0.1", port=0, hub_token="secret")
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        # HTML açık
        st, _ = self._get("/")
        self.assertEqual(st, 200)
        # API 401
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/health", timeout=5)
        self.assertEqual(ctx.exception.code, 401)
        # Bearer OK
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/health",
            headers={"Authorization": "Bearer secret"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(r.status, 200)
        # query token OK
        st, raw = self._get("/api/health?token=secret")
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(raw)["ok"])

    def test_t15_t16_device_offline_life_and_death_sync(self):
        # Heartbeat cihaz odasını günceller
        st, resp = self._post("/api/device/desp-cast-02/heartbeat", {"room": "Hol", "pose": "dinlen", "needs": {"hunger": 42}})
        self.assertEqual(st, 200)
        self.assertEqual(resp["heartbeat"]["room"], "Hol")

        # T15/T16: Cihaz kapalıyken hub'da fiziksel ihmal ölümü gerçekleşir
        ag = self.sched.world.get_agent("desp-cast-02")
        ag["health"] = 5
        ag["low_health_hours"] = 72
        ag["money"] = 0
        self.sched.world.step_day("desp-cast-02", "2026-11-30", avg_needs=10, current_room="Hol")
        self.sched.world.save()

        # Web memorial hemen görür
        _, raw = self._get("/api/memorials")
        mems = json.loads(raw)["memorials"]
        self.assertEqual(len(mems), 1)
        self.assertEqual(mems[0]["death_room"], "Hol")

        # Cihaz açıldığında sync'te alive=false ve death_room=Hol (DeadFloor) alır
        _, raw = self._get("/api/device/desp-cast-02/sync")
        sync = json.loads(raw)
        self.assertFalse(sync["alive"])
        self.assertEqual(sync["death_room"], "Hol")
        self.assertIsNone(sync["agenda"])

        # 3 gün sonra canlı zamanlayıcı LLM kişi doğurur (T6); zar yok
        self.sched.tick_now(datetime(2026, 12, 3, 10, 0))
        self.assertEqual(len(self.sched.cast), 8)
        new_char = self.sched.cast[-1]
        self.assertNotEqual(new_char["agent_id"], "desp-cast-02")
        self.assertTrue(new_char.get("portrait"))
        import personality as pers
        self.assertEqual(len(new_char["traits"]), len(pers.TRAIT_KEYS))

    def test_tick_now_k10_retry_uses_default_max_cycles(self):
        """Canlı hub probe (2026-12-03): pq.MAX_CYCLES AttributeError → K10 retry kırılıyordu."""
        import pending as pq
        import retry_pending as rp

        calls: list = []

        def fake_retry(*args, **kwargs):
            calls.append({"args": args, "kwargs": kwargs})
            return {"director": [], "surf": []}

        old = rp.retry_day
        rp.retry_day = fake_retry  # type: ignore[assignment]
        try:
            self.sched.client = object()  # truthy → retry yolu açılır
            self.sched._last_retry_minute = -100
            # Aynı gün, ≥10 dk sonra: start_day yeniden çağrılmaz, yalnız retry
            out = self.sched.tick_now(datetime(2026, 11, 29, 9, 30))
            self.assertEqual(out["day"], "2026-11-29")
            self.assertEqual(len(calls), 1)
            # 7. konumsal argüman max_cycles (retry_day imzası)
            self.assertEqual(calls[0]["args"][6], pq.DEFAULT_MAX_CYCLES)
        finally:
            rp.retry_day = old

    def test_canli_digest_sleep_on_status_panel(self):
        st, canli = self._get("/web/lab/canli.js")
        self.assertEqual(st, 200)
        canli_src = canli.decode("utf-8")
        self.assertIn("daySummariesHtml", canli_src)
        bugun = canli_src.split("function pageBugun()")[1].split("function pageDaha()")[0]
        self.assertNotIn("Gün özeti", bugun)
        self.assertNotIn("Uyku özeti", bugun)
        desk = canli_src.split("function deskBodyHtml()")[1].split("function renderStatusBody")[0]
        sheet = canli_src.split("function statusBodyHtml()")[1].split("function deskBodyHtml")[0]
        self.assertIn("daySummariesHtml", desk)
        self.assertIn("daySummariesHtml", sheet)

    def test_home_sleep_summary_hidden_until_wake(self):
        """Uyku özeti sonuçtur: gece penceresinde /api/home sızdırmaz."""
        self.sched.tick_now(datetime(2026, 11, 29, 0, 30))
        st, raw = self._get("/api/home?agent=desp-cast-01")
        self.assertEqual(st, 200)
        night = json.loads(raw)
        self.assertIsNone(night.get("sleep"))
        self.sched.tick_now(datetime(2026, 11, 29, 9, 15))
        st, raw = self._get("/api/home?agent=desp-cast-01")
        self.assertEqual(st, 200)
        day = json.loads(raw)
        self.assertIn("sleep", day)
        if day["sleep"]:
            self.assertIsNotNone(day["sleep"].get("efficiency"))

    def test_device_sync_without_today_plan_sends_null_agenda(self):
        aid = "desp-cast-01"
        self.sched.agendas.pop(aid, None)
        p = self.sched.out_root / self.sched.current_day / aid / "agenda.json"
        if p.exists():
            p.unlink()
        y = self.sched.out_root / "2026-11-28" / aid
        y.mkdir(parents=True, exist_ok=True)
        (y / "agenda.json").write_text(json.dumps({
            "day": "2026-11-28", "agent_id": aid,
            "blocks": [{"start_min": 600, "dur_min": 60, "intent": "is", "atoms": ["pc_surf"], "ai": "none"}],
        }), encoding="utf-8")
        payload = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 10, 0))
        self.assertIsNone(payload["agenda"])
        self.assertEqual(payload["game_day"], "2026-11-29")

    def test_firmware_boot_does_not_load_nvs_plan(self):
        src = (ROOT / "src" / "agenda.cpp").read_text(encoding="utf-8")
        begin = src.split("void agendaBegin()", 1)[1].split("void agendaUpdate()", 1)[0]
        self.assertNotIn("loadAgendaNvs", begin)
        self.assertIn("clearToEmpty", begin)
        clock = (ROOT / "src" / "game_clock.cpp").read_text(encoding="utf-8")
        self.assertIn("agendaClearFromHub", clock)

    def test_firmware_out_intent_and_walk_transit(self):
        agenda = (ROOT / "src" / "agenda.cpp").read_text(encoding="utf-8")
        self.assertIn('!strcmp(intent, "out")', agenda)
        self.assertIn("agendaWalkTowardRoom", agenda)
        hub = (ROOT / "src" / "hub_device.cpp").read_text(encoding="utf-8")
        self.assertIn("agendaWalkTowardRoom", hub)
        transit = hub.split("void stepRoomTransit()", 1)[1].split("void applyPendingPose()", 1)[0]
        live = transit.split("if (roomViewDeadFloor())", 1)[0]
        self.assertNotIn("roomViewSet(", live)
        care = (ROOT / "src" / "oled_care.cpp").read_text(encoding="utf-8")
        self.assertIn("oledCareOnSceneChange", care)
        self.assertIn("kShiftX", care)
        self.assertNotIn("8UL * 60UL * 1000UL", care)
        view = (ROOT / "src" / "room_view.cpp").read_text(encoding="utf-8")
        self.assertIn("oledCareSetDim", view)
        self.assertIn("oledCareOnSceneChange", view)

    def test_firmware_sync_is_faster_than_quarter_minute(self):
        hub = (ROOT / "src" / "hub_device.cpp").read_text(encoding="utf-8")
        self.assertNotIn("kSyncMs = 15000", hub)
        self.assertIn("kSyncMs = 4000", hub)

    def test_now_doing_ssot_handles_short_legacy_sleep_block_without_inverted_end_min(self):
        aid = "desp-cast-01"
        day = self.sched.current_day
        self.sched.agendas[aid] = {
            "day": day,
            "agent_id": aid,
            "blocks": [
                {"start_min": 485, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
                {
                    "start_min": 1080, "dur_min": 254, "intent": "sleep", "ai": "none",
                    "atoms": ["uyu"], "note": "Erken uyudu", "block_id": f"{day}:{aid}:1080",
                },
            ],
        }
        self.sched.current_minute = 1350  # 22:30 (22:14 sonrası)
        st, raw = self._get(f"/api/home?agent={aid}")
        self.assertEqual(st, 200)
        nd = json.loads(raw)["now_doing"]
        self.assertEqual(nd["intent"], "sleep")
        self.assertEqual(nd["start_min"], 1080)
        self.assertEqual(nd["end_min"], 1440)
        self.assertEqual(nd.get("note"), "Erken uyudu")
        st2, raw2 = self._get("/api/admin/overview")
        self.assertEqual(st2, 200)
        slot = [s for s in json.loads(raw2)["slots"] if s["agent_id"] == aid][0]
        self.assertEqual(slot["now_doing"]["start_min"], 1080)
        self.assertEqual(slot["now_doing"]["end_min"], 1440)

    def test_home_and_admin_now_doing_inside_active_block(self):
        """Plan bloğunun içindeyken /api/home ve admin overview 200 dönmeli."""
        aid = "desp-cast-01"
        day = self.sched.current_day
        self.sched.agendas[aid] = {
            "day": day,
            "agent_id": aid,
            "blocks": [
                {"start_min": 480, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
                {
                    "start_min": 570, "dur_min": 60, "intent": "out", "ai": "none",
                    "atoms": ["disari"], "place": "Köşe bakkal",
                },
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.sched.current_minute = 600  # 10:00, dışarı bloğunun içinde
        st, raw = self._get(f"/api/home?agent={aid}")
        self.assertEqual(st, 200)
        nd = json.loads(raw)["now_doing"]
        self.assertEqual(nd["intent"], "out")
        self.assertEqual(nd.get("place"), "Köşe bakkal")
        self.assertEqual(nd["start_min"], 570)
        st2, raw2 = self._get("/api/admin/overview")
        self.assertEqual(st2, 200)
        slot = [s for s in json.loads(raw2)["slots"] if s["agent_id"] == aid][0]
        self.assertEqual(slot["now_doing"]["intent"], "out")
        self.assertEqual(slot["now_doing"].get("place"), "Köşe bakkal")

    def test_home_life_log_sorted_chronologically_and_bond_note_clean(self):
        aid = "desp-cast-01"
        other = "desp-cast-02"
        day = self.sched.current_day
        self.sched.current_minute = 900
        self.sched.social.add_episode(aid, day, 800, "surf", "Sekiz yüz")
        self.sched.social.add_episode(aid, day, 500, "is", "Beş yüz geç yazıldı")
        self.sched.social.add_episode(aid, day, 850, "meal", "Sekiz elli")
        self.sched.social.set_bond_note(aid, other, "Güzel konuşma.", day=day, stage="arkadaş")
        st, raw = self._get(f"/api/home?agent={aid}")
        self.assertEqual(st, 200)
        data = json.loads(raw)
        same_day = [e for e in data["life_log"] if e.get("day") == day]
        mins = [int(e.get("minute") or 0) for e in same_day]
        self.assertEqual(mins, sorted(mins, reverse=True), f"Kronoloji bozuk: {mins}")
        bond_row = [b for b in data["bonds"] if b["peer"] == other][0]
        self.assertNotIn("[not:", str(bond_row.get("note") or ""))
        self.assertEqual(bond_row.get("note"), "Güzel konuşma.")

    def test_head_requests_and_server_hygiene(self):
        from http.client import HTTPConnection

        for p in ("/", "/admin", "/web/manifest.json", "/api/health"):
            conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("HEAD", p)
            resp = conn.getresponse()
            body = resp.read()
            clen = int(resp.getheader("Content-Length") or 0)
            conn.close()
            self.assertEqual(resp.status, 200, f"HEAD {p}")
            self.assertEqual(body, b"", f"HEAD {p} body boş olmalı")
            self.assertGreater(clen, 0, f"HEAD {p} Content-Length pozitif olmalı")

    def test_heartbeat_and_sync_skip_redundant_disk_saves(self):
        """Değişiklik yokken her 4–8 sn sync/heartbeat world.json/social.json'u gereksiz diske yazmamalı."""
        aid = "desp-cast-01"
        ag = self.sched.world.get_agent(aid)
        ag["current_room"] = "Yatak"
        # İlk sync + heartbeat durumu oturtur
        self.sched.device_sync_payload(aid)
        self.sched.record_heartbeat(aid, {"room": "Yatak", "pose": "uyu"})

        world_saves = 0
        social_saves = 0
        orig_ws = self.sched.world.save
        orig_ss = self.sched.social.save

        def count_ws():
            nonlocal world_saves
            world_saves += 1
            return orig_ws()

        def count_ss():
            nonlocal social_saves
            social_saves += 1
            return orig_ss()

        self.sched.world.save = count_ws
        self.sched.social.save = count_ss
        try:
            # Değişiklik yok: 5 sync + 5 aynı oda heartbeat → 0 disk yazımı
            for _ in range(5):
                self.sched.device_sync_payload(aid)
                self.sched.record_heartbeat(aid, {"room": "Yatak", "pose": "uyu"})
            self.assertEqual(world_saves, 0, "Değişiklik yokken world.save() çağrılmamalı")
            self.assertEqual(social_saves, 0, "Değişiklik yokken social.save() çağrılmamalı")

            # Gerçek oda değişikliği → world.save() 1 kez çağrılır
            self.sched.record_heartbeat(aid, {"room": "Salon", "pose": "idle"})
            self.assertEqual(world_saves, 1, "Oda değişince world.save() çağrılmalı")
        finally:
            self.sched.world.save = orig_ws
            self.sched.social.save = orig_ss

        src = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        self.assertEqual(src.count('if path == "/admin":'), 1)
        self.assertNotIn("portal={pu}/{pp}", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
