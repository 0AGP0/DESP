#!/usr/bin/env python3
"""Admin API uç noktaları: overview, slot ekleme, kimlik/PIN, cihaz bağla/kaldır, izleyici yenile, sil."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import rate_limit as rlim  # noqa: E402
import server as hub_server  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402


class AdminApiTests(unittest.TestCase):
    TOKEN = "admin-gizli-99"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        rlim.CLAIM_BIND._hits.clear()
        rlim.SETUP_CODE._hits.clear()
        self.sched = ls.LiveScheduler(
            data_root=self.root, offline=True, budget_limit=400, client=BirthClient()
        )
        self.httpd = hub_server.create_server(
            self.sched,
            host="127.0.0.1",
            port=0,
            hub_token=self.TOKEN,
            public_host="desp.pages.dev",
        )
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = {"Content-Type": "application/json"}
        if headers:
            hdrs.update(headers)
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        try:
            parsed = json.loads(data.decode("utf-8")) if data else {}
        except Exception:
            parsed = {"_raw": data.decode("utf-8", "replace")}
        return resp.status, parsed

    def admin_h(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.TOKEN}"}

    def test_admin_endpoints_require_admin_token(self):
        # 1 yaşayan kullanıcı oluşturup viewer_token al
        _, b = self.req("POST", "/api/device/bind", {"device_id": "esp-auth-1"})
        _, act = self.req("POST", f"/api/setup/{b['setup_code']}", {"name": "Deniz", "pin": "1111"})
        vt = act["viewer_token"]

        for method, path, body in (
            ("GET", "/api/admin/overview", None),
            ("POST", "/api/admin/slots", {}),
            ("POST", f"/api/admin/slots/{act['agent_id']}/credentials", {"regenerate_pin": True}),
            ("POST", f"/api/admin/slots/{act['agent_id']}/unbind-device", {}),
            ("POST", f"/api/admin/slots/{act['agent_id']}/assign-device", {"device_id": "esp-x"}),
            ("POST", f"/api/admin/slots/{act['agent_id']}/rotate-viewer", {}),
            ("POST", f"/api/admin/slots/{act['agent_id']}/delete", {}),
        ):
            st_anon, _ = self.req(method, path, body)
            self.assertEqual(st_anon, 401, f"anon {method} {path}")
            st_view, _ = self.req(method, path, body, headers={"Authorization": f"Bearer {vt}"})
            self.assertEqual(st_view, 401, f"viewer {method} {path}")

    def test_admin_overview_returns_summary_and_all_slot_states(self):
        # 1 yaşayan karakter
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-ov-1"})
        _, act1 = self.req("POST", f"/api/setup/{b1['setup_code']}", {"name": "Pamuk", "pin": "1234"})
        # 1 cihaz bağlı kurulum bekleyen
        _, b2 = self.req("POST", "/api/device/bind", {"device_id": "esp-ov-2"})
        # Pamuk'un bir ihtiyacını kritik yap + heartbeat at
        ag = self.sched.world.get_agent(act1["agent_id"])
        ag["needs"]["hunger"] = 20
        self.sched.world.save()
        self.req(
            "POST",
            f"/api/device/{act1['agent_id']}/heartbeat",
            {"room": "Salon", "pose": "idle", "fw": "2026.12.28-1"},
            headers={"X-Device-Secret": b1["device_secret"]},
        )

        st, ov = self.req("GET", "/api/admin/overview", headers=self.admin_h())
        self.assertEqual(st, 200)
        self.assertEqual(ov.get("public_host"), "desp.pages.dev")
        self.assertIn("health", ov)
        self.assertIn("budget", ov)
        sm = ov["summary"]
        self.assertEqual(sm["total_slots"], 7)
        self.assertEqual(sm["living_count"], 1)
        self.assertEqual(sm["alive_count"], 1)
        self.assertEqual(sm["pending_count"], 1)
        self.assertEqual(sm["empty_count"], 5)
        self.assertEqual(sm["online_devices"], 1)

        by_id = {s["agent_id"]: s for s in ov["slots"]}
        s1 = by_id[act1["agent_id"]]
        self.assertEqual(s1["name"], "Pamuk")
        self.assertEqual(s1["status"], "active")
        self.assertEqual(s1["portal_pin"], "1234")
        self.assertTrue(s1["device_online"])
        self.assertEqual(s1["device_room"], "Salon")
        self.assertEqual(s1["device_fw"], "2026.12.28-1")
        self.assertTrue(any(cn["key"] == "hunger" and cn["level"] == "bad" for cn in s1["critical_needs"]))
        self.assertIn("money", s1)
        self.assertTrue(s1["view_path"])

        s2 = by_id[b2["agent_id"]]
        self.assertEqual(s2["status"], "pending_setup")
        self.assertEqual(s2["setup_code"], b2["setup_code"])
        self.assertEqual(s2["device_id"], "esp-ov-2")

    def test_admin_create_slot_reserved_and_duplicate_check(self):
        st, created = self.req(
            "POST",
            "/api/admin/slots",
            {"portal_user": "ali", "portal_pin": "2468"},
            headers=self.admin_h(),
        )
        self.assertEqual(st, 201)
        self.assertEqual(created["portal_user"], "ali")
        self.assertEqual(created["portal_pin"], "2468")
        self.assertTrue(created["reserved"])

        # Aynı kullanıcı adı → 409
        st_dup, b_dup = self.req(
            "POST",
            "/api/admin/slots",
            {"portal_user": "ALI", "portal_pin": "1111"},
            headers=self.admin_h(),
        )
        self.assertEqual(st_dup, 409)
        self.assertEqual(b_dup.get("error"), "user_taken")

        # Geçersiz PIN → 400
        st_bad, _ = self.req(
            "POST",
            "/api/admin/slots",
            {"portal_user": "veli", "portal_pin": "12"},
            headers=self.admin_h(),
        )
        self.assertEqual(st_bad, 400)

    def test_admin_update_credentials_and_regenerate_pin(self):
        aid = self.sched.cast[0]["agent_id"]
        st, out = self.req(
            "POST",
            f"/api/admin/slots/{aid}/credentials",
            {"portal_user": "zeynep", "portal_pin": "5555"},
            headers=self.admin_h(),
        )
        self.assertEqual(st, 200)
        self.assertEqual((out["portal_user"], out["portal_pin"]), ("zeynep", "5555"))

        st_login, _ = self.req("POST", "/api/portal/login", {"user": "zeynep", "pin": "5555"})
        self.assertEqual(st_login, 200)

        st_reg, out2 = self.req(
            "POST",
            f"/api/admin/slots/{aid}/credentials",
            {"regenerate_pin": True},
            headers=self.admin_h(),
        )
        self.assertEqual(st_reg, 200)
        self.assertRegex(out2["portal_pin"], r"^\d{4}$")

    def test_admin_unbind_and_assign_device_transfer(self):
        # Yaşayan karakter 1 ve 2
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-live-1"})
        _, act1 = self.req("POST", f"/api/setup/{b1['setup_code']}", {"name": "Limon", "pin": "1234"})
        _, b2 = self.req("POST", "/api/device/bind", {"device_id": "esp-live-2"})
        _, act2 = self.req("POST", f"/api/setup/{b2['setup_code']}", {"name": "Ceviz", "pin": "5678"})
        # Yeni takılmış geçici slottaki cihaz
        _, b3 = self.req("POST", "/api/device/bind", {"device_id": "esp-new-01"})
        temp_aid = b3["agent_id"]

        # Başka yaşayan karakterin cihazını çalmaya çalış → 409 device_in_use
        st_steal, b_steal = self.req(
            "POST",
            f"/api/admin/slots/{act1['agent_id']}/assign-device",
            {"device_id": "esp-live-2"},
            headers=self.admin_h(),
        )
        self.assertEqual(st_steal, 409)
        self.assertEqual(b_steal.get("error"), "device_in_use")

        # Geçici slottaki esp-new-01'i Limon'a aktar
        st_assign, out = self.req(
            "POST",
            f"/api/admin/slots/{act1['agent_id']}/assign-device",
            {"device_id": "esp-new-01"},
            headers=self.admin_h(),
        )
        self.assertEqual(st_assign, 200)
        self.assertEqual(out.get("pending_device_id"), "esp-new-01")
        self.assertIsNone(self.sched.by_id[temp_aid].get("device_id"))
        self.assertIsNone(self.sched.by_id[temp_aid].get("setup_code"))

        # Yeni cihaz tokensız bind attığında doğrudan Limon'a bağlanır
        st_bind, b_new = self.req("POST", "/api/device/bind", {"device_id": "esp-new-01"})
        self.assertEqual(st_bind, 200)
        self.assertEqual(b_new["agent_id"], act1["agent_id"])
        self.assertTrue(b_new["life_started"])

        # unbind-device cihazı ve heartbeat'i temizler
        self.req(
            "POST",
            f"/api/device/{act2['agent_id']}/heartbeat",
            {"room": "Hol"},
            headers={"X-Device-Secret": b2["device_secret"]},
        )
        st_ub, _ = self.req(
            "POST",
            f"/api/admin/slots/{act2['agent_id']}/unbind-device",
            {},
            headers=self.admin_h(),
        )
        self.assertEqual(st_ub, 200)
        self.assertIsNone(self.sched.by_id[act2["agent_id"]].get("device_id"))
        self.assertNotIn(act2["agent_id"], self.sched.device_heartbeats)

    def test_admin_rotate_viewer_invalidates_old_link(self):
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-rot-1"})
        _, act1 = self.req("POST", f"/api/setup/{b1['setup_code']}", {"name": "Kumsal", "pin": "4321"})
        old_vt = act1["viewer_token"]

        st_r, out = self.req(
            "POST",
            f"/api/admin/slots/{act1['agent_id']}/rotate-viewer",
            {},
            headers=self.admin_h(),
        )
        self.assertEqual(st_r, 200)
        new_vt = out["viewer_token"]
        self.assertNotEqual(old_vt, new_vt)

        st_old, _ = self.req("GET", f"/api/home?view={old_vt}")
        st_new, _ = self.req("GET", f"/api/home?view={new_vt}")
        self.assertEqual((st_old, st_new), (401, 200))

    def test_admin_delete_slot_only_unstarted(self):
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-del-1"})
        _, act1 = self.req("POST", f"/api/setup/{b1['setup_code']}", {"name": "Bulut", "pin": "9876"})
        empty_aid = self.sched.cast[5]["agent_id"]

        st_del_empty, _ = self.req(
            "POST",
            f"/api/admin/slots/{empty_aid}/delete",
            {},
            headers=self.admin_h(),
        )
        self.assertEqual(st_del_empty, 200)
        self.assertNotIn(empty_aid, self.sched.by_id)

        st_del_live, b_live = self.req(
            "POST",
            f"/api/admin/slots/{act1['agent_id']}/delete",
            {},
            headers=self.admin_h(),
        )
        self.assertEqual(st_del_live, 409)
        self.assertEqual(b_live.get("error"), "cannot_delete_living")

    def test_admin_ui_route_and_static_assets(self):
        def get_raw(p: str) -> tuple[int, str, bytes]:
            conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
            try:
                conn.request("GET", p)
                resp = conn.getresponse()
                return resp.status, resp.getheader("Content-Type", ""), resp.read()
            finally:
                conn.close()

        for route in ("/admin", "/web/admin.html"):
            st, ct, raw = get_raw(route)
            self.assertEqual(st, 200, route)
            self.assertIn("text/html", ct)
            html = raw.decode("utf-8")
            self.assertIn("Yönetici girişi", html)
            self.assertIn("/web/admin.js", html)
            self.assertIn("/web/admin.css", html)
            self.assertNotIn("super-admin-token", html)

        st_js, ct_js, _ = get_raw("/web/admin.js")
        self.assertEqual(st_js, 200)
        self.assertIn("javascript", ct_js)

        st_css, ct_css, _ = get_raw("/web/admin.css")
        self.assertEqual(st_css, 200)
        self.assertIn("text/css", ct_css)

    def test_admin_js_matches_live_api_contracts(self):
        js = (HUB_DIR / "web" / "admin.js").read_text(encoding="utf-8")
        # 1) Bütçe alanı: /api/admin/overview → budget.requests + pacific_day
        self.assertIn("b.requests", js)
        self.assertIn("b.pacific_day", js)
        # 2) Günlük olayları: /api/home → life_log (zaten yeni→eski)
        self.assertIn("home.life_log", js)
        # 3) Düşünceler: /api/home → thoughts[].label
        self.assertIn("t.label", js)
        # 4) Siparişler: /api/home → orders[].status (yolda/kapida/teslim/yendi)
        self.assertIn("o.status", js)
        for st_key in ("yolda", "kapida", "teslim", "yendi"):
            self.assertIn(st_key, js)
        # 5) Mesajlar: /api/threads → th.pair içinden muhatap adı çözümü
        self.assertIn("th.pair", js)
        # 6) Geniş Türkçe intent haritası
        for k in ("meal:", "is:", "hobi:", "hijyen:", "giyinme:"):
            self.assertIn(k, js)
        # 7) Aynı-origin canlı ekran açılışında sessionStorage korunması için rel="noopener" yok
        self.assertNotIn('rel="noopener"', js)
        # 8) Cihaz yazılım sürümü Türkçe: Yazılım + sürüm; yoksa Bilinmiyor. Ham fw etiketi yok.
        self.assertIn("Yazılım", js)
        self.assertIn("Bilinmiyor", js)
        self.assertIn("device_fw", js)
        self.assertNotRegex(js, r">\s*fw\s*<")
        self.assertNotIn('"fw"', js)

    def test_pending_device_rebind_ignores_stale_claim_token(self):
        """Admin assign-device (pending_device_id) varken cihazın bayat NVS claim_token'ı rebind'ı bozmamalı."""
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-stale-1"})
        _, act1 = self.req("POST", f"/api/setup/{b1['setup_code']}", {"name": "Refik", "pin": "1111"})

        st_as, _ = self.req(
            "POST",
            f"/api/admin/slots/{act1['agent_id']}/assign-device",
            {"device_id": "esp-stale-1"},
            headers=self.admin_h(),
        )
        self.assertEqual(st_as, 200)

        # Cihaz NVS'sinde kalmış eski/geçersiz claim_token gönderse bile admin pending_device_id kazanmalı
        st_b, b_new = self.req(
            "POST",
            "/api/device/bind",
            {"device_id": "esp-stale-1", "claim_token": "eski-bayat-nvs-token"},
        )
        self.assertEqual(st_b, 200, f"Bayat claim_token pending_device_id'yi engellememeli: {b_new}")
        self.assertEqual(b_new["agent_id"], act1["agent_id"])
        self.assertTrue(b_new["life_started"])

    def test_device_rebind_accepts_x_device_secret_header(self):
        """Firmware X-Device-Secret header'ıyla mevcut sırrı gönderdiğinde yaşayan cihaz rebind olabilmeli."""
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-hdr-1"})
        _, act1 = self.req("POST", f"/api/setup/{b1['setup_code']}", {"name": "Haldun", "pin": "2222"})

        st_re, b2 = self.req(
            "POST",
            "/api/device/bind",
            {"device_id": "esp-hdr-1", "claim_token": ""},
            headers={"X-Device-Secret": b1["device_secret"]},
        )
        self.assertEqual(st_re, 200, f"X-Device-Secret header'ı rebind için tanınmalı: {b2}")
        self.assertEqual(b2["agent_id"], act1["agent_id"])
        self.assertNotEqual(b2["device_secret"], b1["device_secret"])


if __name__ == "__main__":
    unittest.main()
