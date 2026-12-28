#!/usr/bin/env python3
"""Sahiplenme: boş slot genesis, claim → hayat, isim kapısı, izleyici gizliliği, cihaz bağlama, rebirth devri."""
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
import ownership as own  # noqa: E402
import server as srv_mod  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402

FIXTURE = ROOT / "data" / "fixtures" / "cast_v1.json"
NOW = datetime(2026, 11, 29, 9, 15)


def product_sched(root: Path) -> ls.LiveScheduler:
    return ls.LiveScheduler(data_root=root, offline=True, budget_limit=400, client=BirthClient())


class GenesisSlotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_genesis_slots_unclaimed_do_not_live(self):
        s = product_sched(self.root)
        self.assertEqual(len(s.cast), 7)
        self.assertTrue(all(not own.is_living(c) for c in s.cast))
        s.tick_now(NOW)
        self.assertEqual(s.world.data["agents"], {})
        self.assertEqual(s.social.data["agents"], {})
        h = s.health_snapshot()
        self.assertEqual((h["agents"], h["life_started_count"], h["alive_count"]), (7, 0, 0))

    def test_missing_cast_with_world_does_not_wipe(self):
        """Faz 0: cast silinince dolu world wipe edilmez; boş slot açılır."""
        s1 = ls.LiveScheduler(cast_path=FIXTURE, data_root=self.root, offline=True, budget_limit=400)
        s1.tick_now(NOW)
        s1.social.get_pair("desp-cast-01", "desp-cast-02")["bond"] = 40
        s1.social.add_episode("desp-cast-01", "2026-11-29", 500, "surf", "eski hayat")
        s1.social.save()
        (self.root / "cast.json").unlink()

        s2 = product_sched(self.root)
        self.assertTrue(all(not own.is_living(c) for c in s2.cast))
        self.assertIn("desp-cast-01", s2.world.data["agents"])
        self.assertEqual(s2.social.get_pair("desp-cast-01", "desp-cast-02")["bond"], 40)

    def test_empty_world_missing_cast_genesis_wipes(self):
        """cast yok + world boş → genesis wipe (zararsız)."""
        s1 = product_sched(self.root)
        self.assertEqual(s1.world.data["agents"], {})
        (self.root / "cast.json").unlink()
        s2 = product_sched(self.root)
        self.assertEqual(len(s2.cast), 7)
        self.assertEqual(s2.world.data["agents"], {})

    def test_fixture_cast_path_lives_and_keeps_old_rows(self):
        s = ls.LiveScheduler(cast_path=FIXTURE, data_root=self.root, offline=True, budget_limit=400)
        self.assertEqual(len(s.living_cast()), 7)
        self.assertTrue(all(c["viewer_token"] and c["claim_token"] for c in s.cast))
        self.assertTrue(all(c["device_secret"] is None for c in s.cast))


class ClaimTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.s = product_sched(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_claim_starts_life_with_user_name(self):
        slot = self.s.cast[2]
        tok = slot["claim_token"]
        self.assertEqual(self.s.claim_status(tok)["status"], "pending_name")
        err, out = self.s.claim(tok, "  Ayşe   Nur ")
        self.assertIsNone(err)
        self.assertEqual(out["name"], "Ayşe Nur")
        self.assertEqual(out["agent_id"], slot["agent_id"])
        self.assertTrue(out["viewer_token"])
        self.assertTrue(slot["life_started"])
        self.assertTrue(slot.get("portrait") and slot["blurb"])
        import personality as pers
        self.assertEqual(set(slot["axes"]), set(pers.LIFE_AXIS_KEYS))
        self.assertEqual(self.s.world.get_agent(slot["agent_id"])["name"], "Ayşe Nur")
        self.assertEqual([c["agent_id"] for c in self.s.living_cast()], [slot["agent_id"]])
        # Eski claim rotate → unknown; yeni claim_token ile active
        self.assertEqual(self.s.claim_status(tok)["status"], "unknown")
        st = self.s.claim_status(slot["claim_token"])
        self.assertEqual((st["status"], st["name"]), ("active", "Ayşe Nur"))
        # Yalnız sahiplenilen dünyaya girer
        self.s.tick_now(NOW)
        self.assertEqual(set(self.s.world.data["agents"]), {slot["agent_id"]})
        # Kalıcı
        s2 = product_sched(self.root)
        self.assertEqual(s2.by_id[slot["agent_id"]]["name"], "Ayşe Nur")
        self.assertEqual(s2.by_id[slot["agent_id"]]["viewer_token"], out["viewer_token"])
        self.assertEqual(len(s2.living_cast()), 1)

    def test_claim_after_day_started_joins_today(self):
        self.s.tick_now(NOW)
        self.assertIsNotNone(self.s.engine)
        err, _ = self.s.claim(self.s.cast[0]["claim_token"], "Deniz")
        self.assertIsNone(err)
        self.assertIsNone(self.s.engine)
        self.s.tick_now(datetime(2026, 11, 29, 9, 16))
        self.assertIsNotNone(self.s.engine)
        self.assertIn(self.s.cast[0]["agent_id"], self.s.world.data["agents"])

    def test_claim_day_has_no_phantom_economy(self):
        """Yeni claim günü: iş ücreti / lüks / pet ledger'a yazılmaz (uyurken sahte geçmiş yok)."""
        import world_sim as ws

        err, _ = self.s.claim(self.s.cast[0]["claim_token"], "Haldun")
        self.assertIsNone(err)
        aid = self.s.cast[0]["agent_id"]
        self.s.tick_now(NOW)
        ag = self.s.world.get_agent(aid)
        self.assertEqual(ag.get("life_start_day"), NOW.date().isoformat())
        self.assertEqual(ag.get("money"), ws.INITIAL_MONEY)
        kinds = [e.get("kind") for e in (ag.get("economy_log") or [])]
        self.assertNotIn("work", kinds)
        self.assertNotIn("luxury", kinds)
        self.assertNotIn("pet_adopt", kinds)
        self.assertIsNone(ag.get("pet"))
        self.assertNotEqual(ag.get("income_applied_day"), NOW.date().isoformat())

    def test_duplicate_and_invalid_names(self):
        a, b = self.s.cast[0], self.s.cast[1]
        self.assertIsNone(self.s.claim(a["claim_token"], "Deniz")[0])
        err, out = self.s.claim(b["claim_token"], "deniz")
        self.assertEqual(err, "name_taken")
        self.assertIn("isim", out["message"])
        self.assertFalse(b["life_started"])
        self.assertEqual(self.s.claim(b["claim_token"], "D")[0], "invalid_name")
        self.assertEqual(self.s.claim(b["claim_token"], "R2-D2")[0], "invalid_name")
        self.assertEqual(self.s.claim(b["claim_token"], "x" * 17)[0], "invalid_name")
        self.assertEqual(self.s.claim(a["claim_token"], "Başka")[0], "already_claimed")
        self.assertEqual(self.s.claim("yok-boyle-token", "Ece")[0], "unknown")
        self.assertEqual(self.s.claim_status("yok-boyle-token")["status"], "unknown")


class HttpBase(unittest.TestCase):
    hub_token: str | None = None

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.s = product_sched(self.root)
        self.s.tick_now(NOW)
        self._serve()

    def _serve(self):
        self.httpd = srv_mod.create_server(self.s, host="127.0.0.1", port=0, hub_token=self.hub_token)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        h = {"Content-Type": "application/json", **(headers or {})}
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read()
            e.close()
            return e.code, json.loads(raw.decode("utf-8") or "{}")

    def claim(self, idx: int, name: str) -> dict:
        tok = self.s.cast[idx]["claim_token"]
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": name})
        self.assertEqual(st, 200, out)
        return out


class ClaimApiAndPrivacyTests(HttpBase):
    def test_claim_api_flow(self):
        tok = self.s.cast[0]["claim_token"]
        st, out = self.req("GET", f"/api/claim/{tok}")
        self.assertEqual((st, out["status"]), (200, "pending_name"))
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": "A"})
        self.assertEqual(st, 400)
        self.assertEqual(out["error"], "invalid_name")
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": "Maya"})
        self.assertEqual(st, 200)
        self.assertTrue(out["viewer_token"])
        self.assertIn("?view=", out["view_path"])
        # Eski claim rotate edildi → unknown (sızıntı kapatma)
        st, out2 = self.req("POST", f"/api/claim/{tok}", {"name": "Maya"})
        self.assertEqual((st, out2["error"]), (404, "unknown"))
        st, out2b = self.req("GET", f"/api/claim/{tok}")
        self.assertEqual(out2b["status"], "unknown")
        # Yaşayan satırdaki yeni claim_token → already_claimed
        st, out2c = self.req("POST", f"/api/claim/{self.s.cast[0]['claim_token']}", {"name": "Başka"})
        self.assertEqual((st, out2c["error"]), (409, "already_claimed"))
        st, out3 = self.req("POST", f"/api/claim/{self.s.cast[1]['claim_token']}", {"name": "MAYA"})
        self.assertEqual((st, out3["error"]), (409, "name_taken"))
        st, out4 = self.req("GET", "/api/claim/bilinmeyen")
        self.assertEqual(out4["status"], "unknown")

    def test_view_privacy(self):
        me = self.claim(0, "Maya")
        other = self.claim(1, "Can")
        mine, theirs = me["agent_id"], other["agent_id"]
        view = me["viewer_token"]

        # Anonim: kişisel uçlar + kadro listesi kapalı; health açık
        for path in (
            "/api/home",
            f"/api/home?agent={mine}",
            "/api/threads",
            f"/api/agents/{mine}",
            "/api/agents",
            "/api/feed",
            "/api/world",
        ):
            st, _ = self.req("GET", path)
            self.assertEqual(st, 401, path)
        st, _ = self.req("GET", "/api/health")
        self.assertEqual(st, 200)

        # İzleyici: yalnız kendi
        st, home = self.req("GET", f"/api/home?view={view}")
        self.assertEqual((st, home["agent"]["agent_id"]), (200, mine))
        st, _ = self.req("GET", f"/api/home?agent={theirs}&view={view}")
        self.assertEqual(st, 403)
        st, _ = self.req("GET", f"/api/agents/{theirs}?view={view}")
        self.assertEqual(st, 403)
        st, det = self.req("GET", f"/api/agents/{mine}", headers={"Authorization": f"Bearer {view}"})
        self.assertEqual((st, det["agent_id"]), (200, mine))
        st, body = self.req("GET", f"/api/agents?view={view}")
        full = [r for r in body["agents"] if r.get("self")]
        self.assertEqual([r["agent_id"] for r in full], [mine])
        self.assertIn("money", full[0])
        self.assertNotIn("money", next(r for r in body["agents"] if r["agent_id"] == theirs))

        # Thread filtresi zorunlu
        for name, pair in (("a.json", [mine, theirs]), ("b.json", [theirs, "desp-cast-03"])):
            (self.s.threads_root / name).write_text(json.dumps({"pair": pair, "messages": []}), encoding="utf-8")
        st, th = self.req("GET", f"/api/threads?view={view}")
        self.assertEqual(st, 200)
        self.assertEqual([t["pair"] for t in th["threads"]], [[mine, theirs]])
        st, _ = self.req("GET", f"/api/threads?agent={theirs}&view={view}")
        self.assertEqual(st, 403)

        # Geçersiz izleyici
        st, _ = self.req("GET", "/api/home?view=sahte")
        self.assertEqual(st, 401)
        # Boş slotun ev sayfası yok, dünyaya girmez
        self.assertNotIn(self.s.cast[3]["agent_id"], self.s.world.data["agents"])

    def test_device_bind_and_secret(self):
        out = self.claim(0, "Maya")
        aid = out["agent_id"]
        st, _ = self.req("GET", f"/api/device/{aid}/sync")
        self.assertEqual(st, 403)  # sahiplenilmiş Desp: bağlanmadan senkron yok
        st, b = self.req("POST", "/api/device/bind", {"viewer_token": out["viewer_token"], "device_id": "esp-01"})
        self.assertEqual(st, 200)
        secret = b["device_secret"]
        self.assertEqual(b["agent_id"], aid)
        st, _ = self.req("GET", f"/api/device/{aid}/sync")
        self.assertEqual(st, 403)
        st, _ = self.req("GET", f"/api/device/{aid}/sync", headers={"X-Device-Secret": "yanlis"})
        self.assertEqual(st, 403)
        st, sync = self.req("GET", f"/api/device/{aid}/sync", headers={"X-Device-Secret": secret})
        self.assertEqual((st, sync["agent_id"]), (200, aid))
        st, _ = self.req("GET", f"/api/device/{aid}/sync?device_secret={secret}")
        self.assertEqual(st, 200)
        st, hb = self.req("POST", f"/api/device/{aid}/heartbeat", {"room": "Hol", "device_secret": secret})
        self.assertEqual((st, hb["heartbeat"]["room"]), (200, "Hol"))
        st, _ = self.req("POST", f"/api/device/{aid}/heartbeat", {"room": "Hol"})
        self.assertEqual(st, 403)
        # Claim öncesi bağlama: slot isim bekliyor
        slot = self.s.cast[4]
        st, b2 = self.req("POST", "/api/device/bind", {"claim_token": slot["claim_token"], "device_id": "esp-02"})
        self.assertEqual((st, b2["life_started"]), (200, False))
        st, s2 = self.req("GET", f"/api/device/{slot['agent_id']}/sync", headers={"X-Device-Secret": b2["device_secret"]})
        self.assertEqual((st, s2["status"]), (200, "pending_name"))
        self.assertNotIn(slot["agent_id"], self.s.world.data["agents"])
        st, _ = self.req("POST", "/api/device/bind", {"claim_token": "yok", "device_id": "x"})
        self.assertEqual(st, 404)
        st, _ = self.req("POST", "/api/device/bind", {"claim_token": slot["claim_token"], "device_id": ""})
        self.assertEqual(st, 400)
        # Hayat sonrası mevcut claim_token ile bind → use_viewer
        living_claim = self.s.cast[0]["claim_token"]
        st, uv = self.req("POST", "/api/device/bind", {"claim_token": living_claim, "device_id": "esp-03"})
        self.assertEqual((st, uv.get("error")), (403, "use_viewer"))


class AdminTokenTests(HttpBase):
    hub_token = "admin-gizli"

    def test_admin_sees_all_viewer_still_scoped(self):
        me = self.claim(0, "Maya")
        other = self.claim(1, "Can")
        st, _ = self.req("GET", "/api/agents")
        self.assertEqual(st, 401)
        st, h = self.req("GET", f"/api/home?agent={other['agent_id']}", headers={"Authorization": "Bearer admin-gizli"})
        self.assertEqual((st, h["agent"]["name"]), (200, "Can"))
        st, h = self.req("GET", f"/api/home?view={me['viewer_token']}")
        self.assertEqual((st, h["agent"]["name"]), (200, "Maya"))
        st, _ = self.req("GET", f"/api/home?agent={other['agent_id']}&view={me['viewer_token']}")
        self.assertEqual(st, 403)
        st, c = self.req("GET", "/api/admin/claims?token=admin-gizli")
        self.assertEqual(st, 200)
        self.assertEqual(sum(1 for x in c["claims"] if x["status"] == "pending_name"), 5)
        st, _ = self.req("GET", f"/api/home?agent={self.s.cast[5]['agent_id']}&token=admin-gizli")
        self.assertEqual(st, 409)


class RebirthHandoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.s = product_sched(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def _kill(self, aid: str) -> None:
        ag = self.s.world.get_agent(aid)
        ag["health"] = 5
        ag["low_health_hours"] = 72
        ag["money"] = 0
        self.s.world.step_day(aid, "2026-11-30", avg_needs=10, current_room="Hol")
        self.s.world.save()
        self.assertFalse(ag["alive"])

    def test_rebirth_keeps_name_and_moves_keys(self):
        old = self.s.cast[0]
        _, out = self.s.claim(old["claim_token"], "Maya")
        # Claim sonrası rotate edilmiş token (eski link geçersiz)
        claim_tok = old["claim_token"]
        _, bind = self.s.bind_device(out["viewer_token"], "esp-01")
        secret = bind["device_secret"]
        self.s.tick_now(NOW)
        self._kill(old["agent_id"])
        self.s.tick_now(datetime(2026, 12, 3, 10, 0))

        new = self.s.cast[-1]
        self.assertNotEqual(new["agent_id"], old["agent_id"])
        self.assertEqual(new["name"], "Maya")
        self.assertEqual(self.s.world.get_agent(new["agent_id"])["name"], "Maya")
        self.assertTrue(new["life_started"])
        self.assertEqual(new["viewer_token"], out["viewer_token"])
        self.assertEqual(new["claim_token"], claim_tok)
        self.assertEqual((new["device_id"], new["device_secret"]), ("esp-01", secret))
        self.assertEqual(new["predecessor"], old["agent_id"])
        self.assertEqual(old["reborn_as"], new["agent_id"])
        for k in ("claim_token", "viewer_token", "device_id", "device_secret"):
            self.assertIsNone(old[k], k)
        self.assertEqual(self.s.row_for_viewer(out["viewer_token"])["agent_id"], new["agent_id"])
        self.assertEqual(self.s.claim_status(claim_tok)["agent_id"], new["agent_id"])

        # Eski kimlikle gelen cihaz aynı sırla doğrulanır ve halefi öğrenir
        self.assertTrue(self.s.check_device_secret(old["agent_id"], secret))
        sync = self.s.device_sync_payload(old["agent_id"])
        self.assertFalse(sync["alive"])
        self.assertEqual(sync["successor"], {"agent_id": new["agent_id"], "device_secret": secret})
        self.assertIsNone(self.s.device_sync_payload(new["agent_id"])["successor"])

        # Restart: eski satır anahtarsız kalır
        s2 = product_sched(self.root)
        o2, n2 = s2.by_id[old["agent_id"]], s2.by_id[new["agent_id"]]
        for k in ("claim_token", "viewer_token", "device_secret"):
            self.assertIsNone(o2[k], k)
        self.assertEqual(n2["viewer_token"], out["viewer_token"])
        self.assertEqual(s2.row_for_viewer(out["viewer_token"])["agent_id"], new["agent_id"])


class WebViewerClientTests(unittest.TestCase):
    def test_api_map_viewer_scopes_cast_and_appends_view(self):
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node yok")
        script = r"""
const fs = require("fs");
const vm = require("vm");
const calls = [];
const store = {};
global.window = {
  location: { search: "?view=izle-1" },
  sessionStorage: { getItem() { return null; }, setItem() {} },
  localStorage: { getItem(k) { return store[k] || null; }, setItem(k, v) { store[k] = v; }, removeItem(k) { delete store[k]; } },
};
const replies = {
  "/api/health": { game_day: "2026-11-29", game_minute: 555 },
  "/api/agents": { agents: [
    { agent_id: "a1", name: "Maya", life_started: true, alive: true, self: true, money: 10 },
    { agent_id: "a2", name: "Can", life_started: true, alive: true },
    { agent_id: "a3", name: "", life_started: false, alive: false },
  ] },
  "/api/world": { day: "2026-11-29" },
  "/api/feed": { posts: [] },
  "/api/memorials": { memorials: [] },
  "/api/home": { agent: { agent_id: "a1", name: "Maya", alive: true }, needs: {} },
  "/api/threads": { threads: [] },
};
global.fetch = async (url) => {
  calls.push(url);
  const key = url.split("?")[0];
  return { ok: true, status: 200, json: async () => replies[key] || {} };
};
vm.runInThisContext(fs.readFileSync("api-map.js", "utf8"));
(async () => {
  const A = window.DESP_API;
  if (A.viewerToken() !== "izle-1") throw new Error("view okunmadı");
  if (store.desp_viewer_token !== "izle-1") throw new Error("localStorage yok");
  const b = await A.loadBundle("a2");
  if (b.cast.length !== 1 || b.cast[0].id !== "a1") throw new Error("seçici sızdı: " + JSON.stringify(b.cast));
  if (b.primaryId !== "a1") throw new Error("primary " + b.primaryId);
  if (b.names.a2 !== "Can") throw new Error("isim sözlüğü");
  if (!calls.every((u) => u.includes("view=izle-1"))) throw new Error("view eklenmedi " + calls.join(","));
  if (calls.some((u) => u.includes("agent=a2"))) throw new Error("başka desp istendi");
  console.log("ok");
})().catch((e) => { console.error(e); process.exit(1); });
"""
        r = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=20, cwd=str(HUB_DIR / "web"))
        self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
        self.assertIn("ok", r.stdout)

    def test_app_html_claim_and_link_gate(self):
        html = (HUB_DIR / "web" / "app.html").read_text(encoding="utf-8")
        self.assertIn("Giriş gerekli", html)
        self.assertIn('href="/"', html)
        self.assertIn("Desp’ine isim ver", html)
        self.assertIn("desp_viewer_token", html)
        self.assertIn("claimRequest", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
