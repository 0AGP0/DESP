#!/usr/bin/env python3
"""Yeni kullanıcı kurulum akışı: otomatik bind, 4 haneli setup_code, auto_grow, Türkçe isimle giriş, proxy IP."""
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
import ownership as own  # noqa: E402
import rate_limit as rlim  # noqa: E402
import server as hub_server  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402


class SetupHttpBase(unittest.TestCase):
    hub_token: str | None = "admin-test"
    public_host: str = "desp.pages.dev"
    provision_key: str | None = None
    trust_proxy: bool = False
    max_pending_slots: int = 30

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sched = ls.LiveScheduler(
            data_root=self.root, offline=True, budget_limit=400, client=BirthClient()
        )
        # Hız sınırlayıcıları her test başında temizle
        rlim.CLAIM_BIND._hits.clear()
        if hasattr(rlim, "SETUP_CODE"):
            rlim.SETUP_CODE._hits.clear()
        self.httpd = hub_server.create_server(
            self.sched,
            host="127.0.0.1",
            port=0,
            hub_token=self.hub_token,
            public_host=self.public_host,
            provision_key=self.provision_key,
            trust_proxy=self.trust_proxy,
            max_pending_slots=self.max_pending_slots,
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


class SetupFlowTests(SetupHttpBase):
    def test_two_devices_auto_bind_get_distinct_slots_and_setup_codes(self):
        st1, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-111111"})
        st2, b2 = self.req("POST", "/api/device/bind", {"device_id": "esp-222222"})
        self.assertEqual((st1, st2), (200, 200))
        self.assertNotEqual(b1["agent_id"], b2["agent_id"])
        self.assertRegex(str(b1.get("setup_code") or ""), r"^\d{4}$")
        self.assertRegex(str(b2.get("setup_code") or ""), r"^\d{4}$")
        self.assertNotEqual(b1["setup_code"], b2["setup_code"])
        self.assertEqual(b1.get("portal_host"), "desp.pages.dev")
        self.assertFalse(b1["life_started"])

        st_s, sync1 = self.req(
            "GET",
            f"/api/device/{b1['agent_id']}/sync",
            headers={"X-Device-Secret": b1["device_secret"]},
        )
        self.assertEqual(st_s, 200)
        self.assertEqual(sync1.get("status"), "pending_name")
        self.assertEqual(sync1.get("setup_code"), b1["setup_code"])
        self.assertEqual(sync1.get("portal_host"), "desp.pages.dev")

    def test_same_pending_device_rebind_reuses_slot_without_duplicating(self):
        st1, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-same-01"})
        st2, b2 = self.req("POST", "/api/device/bind", {"device_id": "esp-same-01"})
        self.assertEqual((st1, st2), (200, 200))
        self.assertEqual(b1["agent_id"], b2["agent_id"])
        self.assertEqual(b1["setup_code"], b2["setup_code"])
        self.assertEqual(len(self.sched.cast), 7)

    def test_reserved_slot_skipped_by_auto_bind(self):
        self.sched.cast[0]["reserved"] = True
        self.sched._save_cast()
        st, b = self.req("POST", "/api/device/bind", {"device_id": "esp-skip-res"})
        self.assertEqual(st, 200)
        self.assertNotEqual(b["agent_id"], self.sched.cast[0]["agent_id"])

    def test_setup_code_lookup_and_activation_starts_life_and_consumes_code(self):
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-act-01"})
        _, b2 = self.req("POST", "/api/device/bind", {"device_id": "esp-act-02"})
        code1 = b1["setup_code"]

        st_get, info = self.req("GET", f"/api/setup/{code1}")
        self.assertEqual(st_get, 200)
        self.assertEqual(info.get("status"), "ready")
        self.assertEqual(info.get("agent_id"), b1["agent_id"])
        self.assertNotIn("claim_token", info)
        self.assertNotIn("device_secret", info)

        # Geçersiz PIN
        st_bad, _ = self.req("POST", f"/api/setup/{code1}", {"name": "İpek", "pin": "12"})
        self.assertEqual(st_bad, 400)

        # Aktivasyon
        st_act, out = self.req("POST", f"/api/setup/{code1}", {"name": "İpek", "pin": "1357"})
        self.assertEqual(st_act, 200)
        self.assertEqual(out.get("status"), "active")
        self.assertEqual(out.get("name"), "İpek")
        self.assertTrue(out.get("viewer_token"))
        row1 = self.sched.by_id[b1["agent_id"]]
        self.assertTrue(row1["life_started"])
        self.assertIsNone(row1.get("setup_code"))

        # Aynı kod bir daha kullanılamaz
        st_again, _ = self.req("POST", f"/api/setup/{code1}", {"name": "Baska", "pin": "2222"})
        self.assertEqual(st_again, 404)

        # İkinci cihazın kodu etkilenmez
        st_other, info2 = self.req("GET", f"/api/setup/{b2['setup_code']}")
        self.assertEqual((st_other, info2.get("agent_id")), (200, b2["agent_id"]))

    def test_portal_login_by_turkish_name_and_legacy_portal_user(self):
        _, b1 = self.req("POST", "/api/device/bind", {"device_id": "esp-tr-01"})
        _, b2 = self.req("POST", "/api/device/bind", {"device_id": "esp-tr-02"})
        self.req("POST", f"/api/setup/{b1['setup_code']}", {"name": "İpek", "pin": "1357"})
        self.req("POST", f"/api/setup/{b2['setup_code']}", {"name": "Irmak", "pin": "2468"})

        for query_name in ("ipek", "İPEK", "  İpek  ", self.sched.by_id[b1["agent_id"]]["portal_user"]):
            st, body = self.req("POST", "/api/portal/login", {"user": query_name, "pin": "1357"})
            self.assertEqual(st, 200, f"failed for {query_name}: {body}")
            self.assertEqual(body["agent_id"], b1["agent_id"])

        for query_name in ("ırmak", "IRMAK", "Irmak"):
            st, body = self.req("POST", "/api/portal/login", {"user": query_name, "pin": "2468"})
            self.assertEqual(st, 200, f"failed for {query_name}: {body}")
            self.assertEqual(body["agent_id"], b2["agent_id"])


class AutoGrowCapTests(SetupHttpBase):
    max_pending_slots = 8

    def test_auto_grow_creates_8th_slot_and_respects_pending_cap(self):
        ids = []
        for i in range(1, 9):
            st, b = self.req("POST", "/api/device/bind", {"device_id": f"esp-grow-{i:02d}"})
            self.assertEqual(st, 200, f"slot {i}: {b}")
            ids.append(b["agent_id"])
        self.assertIn("desp-cast-08", ids)
        self.assertEqual(len(self.sched.cast), 8)

        # 9. bekleyen cihaz tavana takılır
        st9, b9 = self.req("POST", "/api/device/bind", {"device_id": "esp-grow-09"})
        self.assertEqual(st9, 429)
        self.assertEqual(b9.get("error"), "pending_slots_full")


class ProvisionKeyTests(SetupHttpBase):
    provision_key = "gizli-prov-123"

    def test_provision_key_required_when_env_set(self):
        st_no, b_no = self.req("POST", "/api/device/bind", {"device_id": "esp-pk-01"})
        self.assertEqual(st_no, 403)
        self.assertEqual(b_no.get("error"), "provision_key_required")

        st_ok, b_ok = self.req(
            "POST",
            "/api/device/bind",
            {"device_id": "esp-pk-01"},
            headers={"X-Provision-Key": "gizli-prov-123"},
        )
        self.assertEqual(st_ok, 200)
        self.assertTrue(b_ok.get("setup_code"))

        # Açık claim_token ile gelen bind provision key olmadan da çalışır (geriye uyumlu)
        slot = self.sched.cast[2]
        st_tok, _ = self.req(
            "POST",
            "/api/device/bind",
            {"claim_token": slot["claim_token"], "device_id": "esp-pk-02"},
        )
        self.assertEqual(st_tok, 200)


class ProxyRateLimitTests(SetupHttpBase):
    trust_proxy = True

    def test_setup_code_rate_limit_and_trust_proxy_ips(self):
        for i in range(10):
            st, _ = self.req("GET", "/api/setup/0000", headers={"CF-Connecting-IP": "1.1.1.1"})
            self.assertEqual(st, 404, f"try {i}")
        st_11, b_11 = self.req("GET", "/api/setup/0000", headers={"CF-Connecting-IP": "1.1.1.1"})
        self.assertEqual(st_11, 429)
        self.assertEqual(b_11.get("error"), "rate_limited")

        # Farklı istemci IP'si engellenmemeli
        st_other, _ = self.req("GET", "/api/setup/0000", headers={"CF-Connecting-IP": "2.2.2.2"})
        self.assertEqual(st_other, 404)


class WebSetupAndPwaTests(SetupHttpBase):
    def _get_raw(self, path: str) -> tuple[int, str, bytes]:
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            return resp.status, resp.getheader("Content-Type", ""), resp.read()
        finally:
            conn.close()

    def test_index_has_new_device_setup_and_no_jargon(self):
        st, ct, raw = self._get_raw("/")
        self.assertEqual(st, 200)
        self.assertIn("text/html", ct)
        html = raw.decode("utf-8")
        self.assertIn("Yeni DESP cihazı kur", html)
        self.assertIn("manifest.json", html)
        self.assertIn("ör. Pamuk", html)
        self.assertNotIn("SoftAP", html)
        self.assertNotIn("ör. u01", html)

    def test_pwa_manifest_and_icon(self):
        st, ct, raw = self._get_raw("/web/manifest.json")
        self.assertEqual(st, 200)
        self.assertIn("json", ct)
        manifest = json.loads(raw.decode("utf-8"))
        self.assertEqual(manifest.get("display"), "standalone")
        self.assertEqual(manifest.get("short_name"), "DESP")

        st_ico, ct_ico, raw_ico = self._get_raw("/web/icon.svg")
        self.assertEqual(st_ico, 200)
        self.assertIn("image/svg+xml", ct_ico)
        self.assertIn(b"<svg", raw_ico)

    def test_app_html_supports_admin_agent_param(self):
        st, _, raw = self._get_raw("/web/app.html")
        self.assertEqual(st, 200)
        html = raw.decode("utf-8")
        self.assertIn('params.get("agent")', html)
        self.assertIn("loadBundle(preferredAgent)", html)


if __name__ == "__main__":
    unittest.main()
