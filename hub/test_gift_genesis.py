#!/usr/bin/env python3
"""Yerel genesis prova: 7 boş slot, yaşam yok, fixture isim yok."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from http.client import HTTPConnection
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))


import live_scheduler as ls  # noqa: E402
import ownership as own  # noqa: E402
import server as hub_server  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402


class GiftGenesisLocalTests(unittest.TestCase):
    def test_empty_data_root_boots_seven_empty_slots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sched = ls.LiveScheduler(data_root=Path(tmp), offline=True, budget_limit=400)
            self.assertEqual(len(sched.cast), 7)
            self.assertEqual(sum(1 for c in sched.cast if own.is_living(c)), 0)
            names = " ".join(str(c.get("name") or "") for c in sched.cast)
            self.assertNotIn("Haldun", names)
            self.assertNotIn("Refik", names)
            blob = (Path(tmp) / "cast.json").read_text(encoding="utf-8")
            self.assertNotIn("cast_v1", blob)

    def test_local_bind_name_tick_and_home(self) -> None:
        old = os.environ.pop("DESP_PUBLIC_HOST", None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                sched = ls.LiveScheduler(
                    data_root=Path(tmp), offline=True, budget_limit=400, client=BirthClient(),
                )
                httpd = hub_server.create_server(sched, host="127.0.0.1", port=0)
                port = httpd.server_address[1]
                th = threading.Thread(target=httpd.serve_forever, daemon=True)
                th.start()
                try:
                    def req(method: str, path: str, body: dict | None = None, headers: dict | None = None):
                        conn = HTTPConnection("127.0.0.1", port, timeout=5)
                        raw = json.dumps(body).encode("utf-8") if body is not None else None
                        hdrs = {"Content-Type": "application/json"}
                        if headers:
                            hdrs.update(headers)
                        conn.request(method, path, body=raw, headers=hdrs)
                        resp = conn.getresponse()
                        data = resp.read()
                        conn.close()
                        parsed = json.loads(data.decode("utf-8")) if data else {}
                        return resp.status, parsed

                    st, bind = req("POST", "/api/device/bind", {"device_id": "esp-gift-prova"})
                    self.assertEqual(st, 200, bind)
                    self.assertEqual(bind.get("portal_host"), "desptv.vercel.app")
                    self.assertRegex(str(bind.get("setup_code") or ""), r"^\d{4}$")
                    st, act = req(
                        "POST",
                        f"/api/setup/{bind['setup_code']}",
                        {"name": "Ayse", "pin": "2468"},
                    )
                    self.assertEqual(st, 200, act)
                    self.assertEqual(act.get("name"), "Ayse")
                    token = str(act.get("viewer_token") or "")
                    self.assertTrue(token)
                    sched.tick_now(datetime(2026, 12, 28, 10, 0))
                    st, home = req(
                        "GET",
                        f"/api/home?agent={bind['agent_id']}",
                        headers={"Authorization": f"Bearer {token}"},
                    )
                    self.assertEqual(st, 200, home)
                    self.assertEqual((home.get("agent") or {}).get("name") or home.get("name"), "Ayse")
                    self.assertEqual(len(sched.cast), 7)
                    self.assertEqual(sum(1 for c in sched.cast if own.is_living(c)), 1)
                finally:
                    httpd.shutdown()
                    httpd.server_close()
        finally:
            if old is not None:
                os.environ["DESP_PUBLIC_HOST"] = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
