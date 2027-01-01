#!/usr/bin/env python3
"""desp_dunya_sifirla testi. Canlı sunucuya dokunmaz; sahte Railway yerel hub açar."""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desp_dunya_sifirla as dd  # noqa: E402

ROOT = dd.ROOT
sys.path.insert(0, str(ROOT / "deploy" / "railway"))
import world_reset as wr  # noqa: E402


def make_world(data: Path, names=("Haldun", "Refik")) -> None:
    data.mkdir(parents=True, exist_ok=True)
    rows = [{"agent_id": f"desp-cast-{i:02d}", "name": n, "life_started": True,
             "claimed_at": "2026-12-20T10:00:00"} for i, n in enumerate(names, 1)]
    (data / "cast.json").write_text(json.dumps({"version": 1, "agents": rows}))
    (data / "world.json").write_text(json.dumps({"agents": {}, "memorials": []}))
    (data / ".seed_id").write_text("eski-tohum")
    (data / "threads").mkdir(exist_ok=True)
    (data / "threads" / "a__b.json").write_text('{"messages": []}')


class ServerSideTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.app = self.base / "app"
        self.app.mkdir()
        (self.app / "hub").symlink_to(ROOT / "hub")
        self.data = self.base / "vol" / "state"
        make_world(self.data)
        self.chars = wr.characters(self.data)

    def apply(self, rid="a" * 12, **kw) -> str:
        req = {"id": rid, "action": "reset", "expected": self.chars, "expires": time.time() + 60, **kw}
        (self.app / "reset_request.json").write_text(json.dumps(req))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            wr.apply(self.app, self.data)
        return buf.getvalue()

    def test_reset_once_and_keep_backup(self):
        self.assertIn("TAMAM", self.apply())
        rows = json.loads((self.data / "cast.json").read_text())["agents"]
        self.assertEqual(len(rows), 7)
        self.assertEqual(wr.characters(self.data), [])
        self.assertEqual(list((self.data / "threads").iterdir()), [])
        self.assertEqual((self.data / ".seed_id").read_text(), "eski-tohum")
        self.assertFalse([p for p in self.data.iterdir() if p.name.startswith("gift-reset")])
        self.assertEqual(wr.characters(wr.backup_dir(self.data, "a" * 12)), self.chars)
        make_world(self.data, ("Yeni",))
        self.assertIn("ONCEDEN", self.apply(expected=wr.characters(self.data)))
        self.assertEqual(wr.characters(self.data)[0][1], "Yeni")

    def test_refuses_changed_or_expired(self):
        self.assertIn("karakterler degisti", self.apply(expected=[]))
        self.assertIn("ONCEDEN", self.apply())
        self.assertIn("sure doldu", self.apply("b" * 12, expires=1))
        self.assertIn("yedek bulunamadi", self.apply("c" * 12, action="restore", backup="d" * 12))
        self.assertEqual(wr.characters(self.data), self.chars)

    def test_finishes_interrupted_swap(self):
        stage = self.data.with_name("state-yeni-" + "a" * 12)
        make_world(stage, ())
        self.data.rename(wr.backup_dir(self.data, "a" * 12))
        self.apply()
        self.assertEqual(wr.characters(self.data), [])

    def test_restore(self):
        self.apply()
        self.assertIn("TAMAM", self.apply("b" * 12, action="restore", backup="a" * 12, expected=[]))
        self.assertEqual(wr.characters(self.data), self.chars)


class ClientTest(unittest.TestCase):
    """Komutu uçtan uca çalıştırır: yayın yerine yerel start.py + hub."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        home = base / "home"
        bundle = home / "canli-paket"
        bundle.mkdir(parents=True)
        shutil.copy2(ROOT / "deploy" / "railway" / "start.py", bundle / "start.py")
        skip = shutil.ignore_patterns("__pycache__", "test_*", ".venv", "web")
        for name in ("hub", "tools/director", "data"):
            shutil.copytree(ROOT / name, bundle / name, ignore=skip)
        self.data = base / "vol" / "state"
        make_world(self.data)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.deps = [{"id": "ilk", "status": "SUCCESS", "createdAt": "0", "meta": {}}]
        self.proc, self.logfile, self.runs = None, base / "hub.out", 0
        self.base = base
        self.boot(bundle)
        for k, v in {"HOME": home, "BUNDLE": bundle, "STATE": home / "s.json", "LOG": home / "l",
                     "HUB": f"http://127.0.0.1:{self.port}", "WAIT_S": 60,
                     "railway": self.fake_railway}.items():
            p = mock.patch.object(dd, k, v)
            p.start()
            self.addCleanup(p.stop)
        dd.save_state({"deployment_id": "ilk", "history": []})
        self.addCleanup(self.stop)

    def boot(self, app: Path):
        self.stop()
        env = {k: v for k, v in os.environ.items() if not k.startswith("DESP_")}
        env.update(DESP_DATA_ROOT=str(self.data), DESP_SEED_ID="eski-tohum", DESP_KEEPALIVE_URL="",
                   PORT=str(self.port), DESP_HUB_TOKEN="deneme", DESP_LLM_API_KEY="",
                   DESP_BUDGET_LIMIT="0")
        with open(self.logfile, "w") as fh:
            self.proc = subprocess.Popen([sys.executable, str(app / "start.py")], env=env,
                                         stdout=fh, stderr=subprocess.STDOUT)
        for _ in range(300):
            if "listening" in self.logfile.read_text():
                return
            time.sleep(0.1)
        self.fail(self.logfile.read_text())

    def stop(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait(timeout=20)
            self.proc = None

    def fake_railway(self, *args, timeout=60, cwd=None):
        if args[0] == "variable":
            return 0, json.dumps({"DESP_HUB_TOKEN": "deneme"}), ""
        if args[0] == "deployment":
            return 0, json.dumps(self.deps), ""
        if args[0] == "logs":
            return 0, self.logfile.read_text(), ""
        if args[0] == "up":
            self.runs += 1
            app = self.base / f"run{self.runs}"
            shutil.copytree(cwd, app)
            self.deps[0]["status"] = "REMOVED"
            self.deps.insert(0, {"id": f"d{self.runs}", "status": "SUCCESS", "createdAt": str(self.runs),
                                 "meta": {"cliMessage": args[args.index("--message") + 1]}})
            time.sleep(1.1)
            self.boot(app)
            return 0, "Deploy complete", ""
        raise AssertionError(args)

    def cli(self, *argv, answer=""):
        buf = io.StringIO()
        with mock.patch.object(dd, "ask", return_value=answer), contextlib.redirect_stdout(buf):
            code = dd.main(list(argv))
        return code, buf.getvalue()

    def test_flow(self):
        code, out = self.cli("--durum")
        self.assertEqual(code, 0)
        self.assertIn("Haldun", out)
        self.assertEqual(self.cli(answer="evet")[0], 1)
        self.assertEqual(self.cli("--geri-al", answer="geri al")[0], 1)
        self.deps[0]["id"] = "baska"
        self.assertIn("yeni bir yazılım", self.cli(answer="dünyayı sıfırla")[1])
        self.deps[0]["id"] = "ilk"
        self.assertEqual(self.runs, 0)

        code, out = self.cli(answer="Dünyayı sıfırla")
        self.assertEqual(code, 0, out)
        self.assertIn("0 karakter, 7 boş yer", out)
        self.assertNotIn("deneme", out)
        self.assertIn("zaten boş", self.cli()[1])

        self.boot(self.base / "run1")
        self.assertIn("ONCEDEN", self.logfile.read_text())

        code, out = self.cli("--geri-al", answer="geri al")
        self.assertEqual(code, 0, out)
        self.assertEqual([c[1] for c in wr.characters(self.data)], ["Haldun", "Refik"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
