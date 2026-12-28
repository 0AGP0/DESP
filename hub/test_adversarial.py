#!/usr/bin/env python3
"""Hata avı / adversarial: token sızıntısı, rate-limit, gövde, gizlilik, cihaz kapısı."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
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

NOW = datetime(2026, 11, 28, 12, 0, 0)


def product_sched(root: Path) -> ls.LiveScheduler:
    return ls.LiveScheduler(data_root=root, offline=True, budget_limit=400, client=BirthClient())


class AdvHttp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.s = product_sched(self.root)
        self.httpd = hub_server.create_server(self.s, host="127.0.0.1", port=0, hub_token="adv-admin")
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
        r = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, headers=h, method=method
        )
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raw = e.read()
            e.close()
            try:
                parsed = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                parsed = {"_raw": raw.decode("utf-8", "replace")}
            return e.code, parsed


class AnonSurfaceTests(unittest.TestCase):
    """Ürün hub (token yok, genesis): anon yalnız health."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.s = product_sched(self.root)
        self.httpd = hub_server.create_server(self.s, host="127.0.0.1", port=0, hub_token=None)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def req(self, path: str):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="GET")
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")

    def test_anon_only_health(self):
        self.assertEqual(self.req("/api/health")[0], 200)
        for path in ("/api/agents", "/api/feed", "/api/world", "/api/budget", "/api/memorials"):
            self.assertEqual(self.req(path)[0], 401, path)


class ClaimLeakTests(AdvHttp):
    def test_claim_rotate_blocks_reuse_and_status(self):
        tok = self.s.cast[0]["claim_token"]
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": "Mira"})
        self.assertEqual(st, 200)
        view = out["viewer_token"]
        st, again = self.req("POST", f"/api/claim/{tok}", {"name": "Mira"})
        self.assertEqual((st, again.get("error")), (404, "unknown"))
        st, stbody = self.req("GET", f"/api/claim/{tok}")
        self.assertEqual(stbody["status"], "unknown")
        # Viewer ile erişim çalışır
        st, home = self.req("GET", f"/api/home?view={view}")
        self.assertEqual((st, home["agent"]["name"]), (200, "Mira"))

    def test_living_claim_bind_requires_viewer(self):
        tok = self.s.cast[1]["claim_token"]
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": "Can"})
        self.assertEqual(st, 200)
        living_claim = self.s.cast[1]["claim_token"]
        st, b = self.req(
            "POST",
            "/api/device/bind",
            {"claim_token": living_claim, "device_id": "esp-leak"},
        )
        self.assertEqual((st, b.get("error")), (403, "use_viewer"))
        st, b2 = self.req(
            "POST",
            "/api/device/bind",
            {"viewer_token": out["viewer_token"], "device_id": "esp-ok"},
        )
        self.assertEqual(st, 200)
        self.assertTrue(b2["life_started"])


class HardenSurfaceTests(AdvHttp):
    def test_body_too_large(self):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        big = b'{"name":"' + b"Z" * 70000 + b'"}'
        conn.request(
            "POST",
            f"/api/claim/{self.s.cast[2]['claim_token']}",
            body=big,
            headers={"Content-Type": "application/json", "Content-Length": str(len(big))},
        )
        resp = conn.getresponse()
        self.assertEqual(resp.status, 413)
        body = json.loads(resp.read().decode() or "{}")
        self.assertEqual(body.get("error"), "body_too_large")
        conn.close()

    def test_rate_limit_claim_bind(self):
        old = rlim.CLAIM_BIND
        rlim.CLAIM_BIND = rlim.RateLimiter(3, 60.0)
        try:
            tok = self.s.cast[3]["claim_token"]
            codes = []
            for i in range(5):
                st, _ = self.req(
                    "POST",
                    "/api/device/bind",
                    {"claim_token": tok, "device_id": f"esp-rl-{i}"},
                )
                codes.append(st)
            self.assertIn(429, codes)
            self.assertTrue(any(c == 200 for c in codes[:3]))
        finally:
            rlim.CLAIM_BIND = old

    def test_malformed_json_and_empty_name(self):
        tok = self.s.cast[4]["claim_token"]
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(
            "POST",
            f"/api/claim/{tok}",
            body=b"{not-json",
            headers={"Content-Type": "application/json", "Content-Length": "9"},
        )
        resp = conn.getresponse()
        self.assertIn(resp.status, (400, 413))
        resp.read()
        conn.close()
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": ""})
        self.assertEqual(st, 400)
        self.assertEqual(out.get("error"), "invalid_name")


class DeviceGateTests(AdvHttp):
    def test_wrong_secret_and_cross_agent(self):
        a = self.s.cast[0]
        b = self.s.cast[1]
        _, ca = self.s.claim(a["claim_token"], "Ada")
        _, cb = self.s.claim(b["claim_token"], "Bora")
        _, ba = self.s.bind_device(ca["viewer_token"], "esp-a")
        _, bb = self.s.bind_device(cb["viewer_token"], "esp-b")
        # Yanlış secret
        st, _ = self.req(
            "GET",
            f"/api/device/{a['agent_id']}/sync",
            headers={"X-Device-Secret": "x"},
        )
        self.assertEqual(st, 403)
        # Başka ajanın secret'ı
        st, _ = self.req(
            "GET",
            f"/api/device/{a['agent_id']}/sync",
            headers={"X-Device-Secret": bb["device_secret"]},
        )
        self.assertEqual(st, 403)
        st, sync = self.req(
            "GET",
            f"/api/device/{a['agent_id']}/sync",
            headers={"X-Device-Secret": ba["device_secret"]},
        )
        self.assertEqual(st, 200)
        self.assertEqual(sync["agent_id"], a["agent_id"])

    def test_viewer_cannot_read_other_home(self):
        _, ca = self.s.claim(self.s.cast[0]["claim_token"], "Ada")
        _, cb = self.s.claim(self.s.cast[1]["claim_token"], "Bora")
        st, _ = self.req(
            "GET",
            f"/api/home?agent={self.s.cast[1]['agent_id']}&view={ca['viewer_token']}",
        )
        self.assertEqual(st, 403)
        st, agents = self.req("GET", f"/api/agents?view={ca['viewer_token']}")
        self.assertEqual(st, 200)
        names = {r["agent_id"]: r.get("name", "") for r in agents["agents"]}
        self.assertEqual(names[self.s.cast[0]["agent_id"]], "Ada")
        # Diğer yaşayan isim görünür (sosyal) ama empty slot boş
        self.assertEqual(names[self.s.cast[1]["agent_id"]], "Bora")
        empty = next(c for c in self.s.cast if not c.get("life_started"))
        self.assertEqual(names[empty["agent_id"]], "")


class OwnershipUnitAdv(unittest.TestCase):
    def test_name_edge_cases(self):
        self.assertEqual(own.validate_name("  A  ")[1], "İsim en az 2 karakter olmalı.")
        ok, err = own.validate_name("Ayşe Nur")
        self.assertIsNone(err)
        self.assertEqual(ok, "Ayşe Nur")
        self.assertIsNotNone(own.validate_name("x" * 17)[1])
        self.assertIsNotNone(own.validate_name("R2D2!")[1])


class NeedsSsotTests(AdvHttp):
    def test_device_heartbeat_cannot_write_needs(self):
        tok = self.s.cast[0]["claim_token"]
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": "Needs"})
        self.assertEqual(st, 200)
        st, b = self.req(
            "POST",
            "/api/device/bind",
            {"viewer_token": out["viewer_token"], "device_id": "esp-needs"},
        )
        self.assertEqual(st, 200)
        aid = b["agent_id"]
        secret = b["device_secret"]
        before = dict(self.s.world.get_agent(aid)["needs"])
        st, _ = self.req(
            "POST",
            f"/api/device/{aid}/heartbeat",
            {
                "room": "Hol",
                "pose": "idle",
                "needs": {k: 0 for k in before},
                "device_secret": secret,
            },
        )
        self.assertEqual(st, 200)
        after = self.s.world.get_agent(aid)["needs"]
        self.assertEqual(before, after)


class SyncPayloadShapeTests(AdvHttp):
    def test_living_sync_has_clock_agenda_fields(self):
        tok = self.s.cast[2]["claim_token"]
        st, out = self.req("POST", f"/api/claim/{tok}", {"name": "Sync"})
        self.assertEqual(st, 200)
        st, b = self.req(
            "POST",
            "/api/device/bind",
            {"viewer_token": out["viewer_token"], "device_id": "esp-sync"},
        )
        secret = b["device_secret"]
        aid = b["agent_id"]
        self.s.tick_now(NOW)
        st, sync = self.req(
            "GET",
            f"/api/device/{aid}/sync",
            headers={"X-Device-Secret": secret},
        )
        self.assertEqual(st, 200)
        for k in ("game_minute", "alive", "timeline", "hint_pose", "agenda"):
            self.assertIn(k, sync)
        self.assertNotIn("status", sync)  # pending değil


if __name__ == "__main__":
    unittest.main()
