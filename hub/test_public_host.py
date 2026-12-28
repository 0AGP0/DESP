#!/usr/bin/env python3
"""Resmi adres kilidi: boş DESP_PUBLIC_HOST → desptv.vercel.app."""
from __future__ import annotations

import os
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


class PublicHostLockTests(unittest.TestCase):
    def test_default_public_host_is_desptv_vercel(self) -> None:
        old = os.environ.pop("DESP_PUBLIC_HOST", None)
        rlim.CLAIM_BIND._hits.clear()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                sched = ls.LiveScheduler(data_root=Path(tmp), offline=True, budget_limit=400)
                httpd = hub_server.create_server(sched, host="127.0.0.1", port=0)
                port = httpd.server_address[1]
                th = threading.Thread(target=httpd.serve_forever, daemon=True)
                th.start()
                try:
                    conn = HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("POST", "/api/device/bind", body=b'{"device_id":"esp-host-1"}', headers={"Content-Type": "application/json"})
                    resp = conn.getresponse()
                    raw = resp.read()
                    conn.close()
                    self.assertEqual(resp.status, 200, raw)
                    import json
                    body = json.loads(raw.decode("utf-8"))
                    self.assertEqual(body.get("portal_host"), "desptv.vercel.app")
                    self.assertNotEqual(body.get("portal_host"), "desp.pages.dev")
                finally:
                    httpd.shutdown()
                    httpd.server_close()
        finally:
            if old is not None:
                os.environ["DESP_PUBLIC_HOST"] = old

    def test_firmware_fallback_portal_host(self) -> None:
        src = (ROOT / "src" / "hub_device.cpp").read_text(encoding="utf-8")
        self.assertIn('#define DESP_PORTAL_HOST "desptv.vercel.app"', src)
        self.assertNotIn("desp.pages.dev", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
