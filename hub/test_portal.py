#!/usr/bin/env python3
"""Portal giriş + SoftAP PIN ile cihaz eşleştirme."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from hub import live_scheduler as ls
from hub import ownership as own
from hub import server as hub_server
import sys
from pathlib import Path as _P
sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "tools" / "director"))
from birth_fixture import BirthClient


class PortalLoginTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.s = ls.LiveScheduler(offline=True, data_root=root, client=BirthClient())
        # Bilinen hesap
        self.s.cast[0]["portal_user"] = "ayse"
        self.s.cast[0]["portal_pin"] = "4242"
        self.s._save_cast()

    def tearDown(self):
        self.tmp.cleanup()

    def test_login_pending_name(self):
        err, out = self.s.portal_login("ayse", "4242")
        self.assertIsNone(err)
        self.assertEqual(out["status"], "pending_name")
        self.assertIn("claim_path", out)

    def test_login_active_returns_viewer(self):
        err, _ = self.s.claim(self.s.cast[0]["claim_token"], "Ayse")
        self.assertIsNone(err)
        err, out = self.s.portal_login("AYSE", "4242")  # kullanıcı büyük/küçük duyarsız
        self.assertIsNone(err)
        self.assertEqual(out["status"], "active")
        self.assertTrue(out["viewer_token"])

    def test_login_bad_pin(self):
        err, _ = self.s.portal_login("ayse", "0000")
        self.assertEqual(err, "unknown")

    def test_bind_by_portal_pin(self):
        err, out = self.s.bind_device("", "esp-pin-01", pair_pin="4242")
        self.assertIsNone(err)
        self.assertEqual(out["agent_id"], self.s.cast[0]["agent_id"])
        self.assertEqual(self.s.cast[0]["device_id"], "esp-pin-01")

    def test_bind_claim_field_as_pin(self):
        """Firmware SoftAP claim alanına PIN yazar."""
        tok = self.s.resolve_bind_token("4242")
        self.assertEqual(tok, self.s.cast[0]["claim_token"])
        err, out = self.s.bind_device("4242", "esp-pin-02")
        self.assertIsNone(err)
        self.assertEqual(out["agent_id"], self.s.cast[0]["agent_id"])


class PortalHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = ls.LiveScheduler(offline=True, data_root=Path(self.tmp.name))
        self.s.cast[1]["portal_user"] = "kaan"
        self.s.cast[1]["portal_pin"] = "7777"
        self.s._save_cast()
        self.httpd = hub_server.create_server(self.s, host="127.0.0.1", port=0, hub_token=None)
        self.port = self.httpd.server_address[1]
        import threading
        self.t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.t.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.tmp.cleanup()

    def test_login_http(self):
        import urllib.request
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/portal/login",
            data=json.dumps({"user": "kaan", "pin": "7777"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as r:
            body = json.loads(r.read().decode())
        self.assertEqual(body["status"], "pending_name")


if __name__ == "__main__":
    unittest.main()
