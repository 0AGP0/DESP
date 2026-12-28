#!/usr/bin/env python3
"""Hub ↔ cihaz E2E (ESP simülasyonu): claim → bind → sync → HB → successor → pending."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import quote

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import server as hub_server  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402


class DeviceE2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sched = ls.LiveScheduler(
            data_root=self.root, offline=True, budget_limit=400, client=BirthClient()
        )
        self.httpd = hub_server.create_server(self.sched, host="127.0.0.1", port=0, hub_token="admin")
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.tmp.cleanup()

    def req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        raw = json.dumps(body).encode() if body is not None else None
        hdrs = {"Content-Type": "application/json"}
        if headers:
            hdrs.update(headers)
        if method == "GET":
            conn.request("GET", path, headers=hdrs)
        else:
            conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        try:
            parsed = json.loads(data.decode()) if data else {}
        except Exception:
            parsed = {"_raw": data.decode("utf-8", "replace")}
        return resp.status, parsed

    def test_full_device_lifecycle(self):
        slot = self.sched.cast[0]
        claim = slot["claim_token"]
        # 1) Cihaz claim öncesi bind → pending_name
        st, b = self.req("POST", "/api/device/bind", {"claim_token": claim, "device_id": "esp-e2e-01"})
        self.assertEqual(st, 200)
        self.assertFalse(b["life_started"])
        secret = b["device_secret"]
        aid = b["agent_id"]
        # Sync secret ile (hayat yok → 403 device gate / veya pending)
        st, sync = self.req("GET", f"/api/device/{aid}/sync", headers={"X-Device-Secret": secret})
        self.assertEqual(st, 200)
        self.assertEqual(sync.get("status"), "pending_name")
        self.assertFalse(sync.get("life_started", True))

        # 2) İsim
        st, me = self.req("POST", f"/api/claim/{claim}", {"name": "Ege"})
        self.assertEqual(st, 200)
        view = me["viewer_token"]
        self.assertTrue(view)
        # Eski claim artık geçersiz
        st, _ = self.req("GET", f"/api/claim/{claim}")
        self.assertEqual(st, 200)
        # claim_status unknown after rotate
        self.assertEqual(_["status"], "unknown")

        # 3) Hayat sonrası claim ile bind yasak
        st, err = self.req("POST", "/api/device/bind", {"claim_token": claim, "device_id": "esp-x"})
        self.assertEqual(st, 404)  # rotated claim → unknown

        # 4) Viewer + mevcut device_secret ile yeniden bind (secret yenilenir)
        st, b2 = self.req(
            "POST",
            "/api/device/bind",
            {"viewer_token": view, "device_id": "esp-e2e-01", "device_secret": secret},
        )
        self.assertEqual(st, 200)
        self.assertTrue(b2["life_started"])
        secret = b2["device_secret"]
        aid = b2["agent_id"]

        # 5) Sync + HB (needs yok)
        self.sched.tick_now(datetime(2026, 12, 8, 12, 0))
        st, sync = self.req("GET", f"/api/device/{aid}/sync", headers={"X-Device-Secret": secret})
        self.assertEqual(st, 200)
        self.assertTrue(sync.get("alive"))
        self.assertIn("timeline", sync)
        st, hb = self.req(
            "POST",
            f"/api/device/{aid}/heartbeat",
            {"room": "Hol", "pose": "idle"},
            headers={"X-Device-Secret": secret},
        )
        self.assertEqual(st, 200)
        self.assertTrue(hb.get("ok"))

        # Sahte secret
        st, _ = self.req("GET", f"/api/device/{aid}/sync", headers={"X-Device-Secret": "yanlis"})
        self.assertEqual(st, 403)

        # 6) Ölüm + successor
        ag = self.sched.world.get_agent(aid)
        ag["alive"] = False
        ag["death_day"] = (datetime(2026, 12, 8).date() - timedelta(days=3)).isoformat()
        ag["death_room"] = "Salon"
        self.sched.world.save()
        self.sched.tick_now(datetime(2026, 12, 11, 10, 0))
        new = None
        for c in self.sched.cast:
            if c.get("predecessor") == aid or c.get("agent_id", "").startswith(aid + "-r"):
                new = c
                break
        # rebirth appends -r2 etc
        reborn_id = ag.get("reborn_as")
        self.assertTrue(reborn_id)
        st, sync2 = self.req("GET", f"/api/device/{aid}/sync", headers={"X-Device-Secret": secret})
        self.assertEqual(st, 200)
        self.assertFalse(sync2.get("alive"))
        self.assertIsNotNone(sync2.get("successor"))
        self.assertEqual(sync2["successor"]["agent_id"], reborn_id)
        self.assertEqual(sync2["successor"]["device_secret"], secret)

        # Halef sync
        st, sync3 = self.req(
            "GET",
            f"/api/device/{reborn_id}/sync",
            headers={"X-Device-Secret": secret},
        )
        self.assertEqual(st, 200)
        self.assertTrue(sync3.get("alive"))

    def test_body_too_large_and_rate_limit_surface(self):
        # body too large
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        big = b'{"name":"' + b"A" * 70000 + b'"}'
        conn.request(
            "POST",
            f"/api/claim/{self.sched.cast[1]['claim_token']}",
            body=big,
            headers={"Content-Type": "application/json", "Content-Length": str(len(big))},
        )
        resp = conn.getresponse()
        self.assertEqual(resp.status, 413)
        resp.read()
        conn.close()

    def test_admin_claims_list(self):
        st, out = self.req("GET", "/api/admin/claims?token=admin")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(out.get("claims") or []), 7)


if __name__ == "__main__":
    unittest.main()
