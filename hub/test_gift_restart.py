#!/usr/bin/env python3
"""Hub kalkışı hediye dünyasını silmez; DESP_SEED_ID uyarısı yazılıdır."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START = ROOT / "deploy" / "railway" / "start.py"


class GiftRestartPreserveTests(unittest.TestCase):
    def _place(self, data: Path, seed_id: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["DESP_DATA_ROOT"] = str(data)
        env["DESP_SEED_ID"] = seed_id
        code = (
            "import importlib.util, pathlib, sys\n"
            f"p = pathlib.Path({str(START)!r})\n"
            "spec = importlib.util.spec_from_file_location('railway_start', p)\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "mod.place_seed()\n"
        )
        return subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_same_seed_keeps_gift_world(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "state"
            data.mkdir()
            (data / "world.json").write_text('{"agents":{"keep":true},"memorials":[]}\n', encoding="utf-8")
            (data / ".seed_id").write_text("gift-2026\n", encoding="utf-8")
            proc = self._place(data, "gift-2026")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("diskteki dünya korunuyor", proc.stdout)
            blob = (data / "world.json").read_text(encoding="utf-8")
            self.assertIn("keep", blob)

    def test_missing_packaged_seed_keeps_disk_world(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "state"
            data.mkdir()
            (data / "world.json").write_text('{"agents":{"gift":1},"memorials":[]}\n', encoding="utf-8")
            (data / ".seed_id").write_text("old\n", encoding="utf-8")
            proc = self._place(data, "yeni-seed")
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertTrue((data / "world.json").is_file())
            self.assertIn("gift", (data / "world.json").read_text(encoding="utf-8"))

    def test_reset_docs_warn_about_seed_id(self) -> None:
        reset_src = (ROOT / "hub" / "gift_reset.py").read_text(encoding="utf-8")
        self.assertIn("DESP_SEED_ID", reset_src)
        start_src = START.read_text(encoding="utf-8")
        self.assertIn("DESP_SEED_ID", start_src)
        self.assertIn("diskteki dünya korunuyor", start_src)


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    return port


class GiftWatchdogRestartTests(unittest.TestCase):
    def test_hub_exit_restarts_and_keeps_disk_world(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            data = Path(tmp) / "state"
            hub = app / "hub"
            hub.mkdir(parents=True)
            data.mkdir()
            shutil.copy2(START, app / "start.py")
            (data / "world.json").write_text(
                '{"agents":{"gift":1},"memorials":[]}\n', encoding="utf-8"
            )
            (data / ".seed_id").write_text("gift-2026\n", encoding="utf-8")
            (hub / "server.py").write_text(
                "\n".join(
                    [
                        "import os, sys, time",
                        "from pathlib import Path",
                        "data = Path(os.environ['DESP_DATA_ROOT'])",
                        "boots = data / 'boots.txt'",
                        "n = int(boots.read_text(encoding='utf-8')) if boots.exists() else 0",
                        "n += 1",
                        "boots.write_text(str(n), encoding='utf-8')",
                        "if n == 1:",
                        "    raise SystemExit(7)",
                        "(data / 'ready').write_text('ok', encoding='utf-8')",
                        "time.sleep(30)",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["DESP_DATA_ROOT"] = str(data)
            env["DESP_SEED_ID"] = "gift-2026"
            env["DESP_KEEPALIVE_URL"] = ""
            env["PORT"] = str(_free_port())
            proc = subprocess.Popen(
                [sys.executable, str(app / "start.py")],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            try:
                deadline = time.time() + 20
                while time.time() < deadline and not (data / "ready").exists():
                    if proc.poll() is not None:
                        break
                    time.sleep(0.1)
                out = ""
                if proc.poll() is not None and proc.stdout is not None:
                    out = proc.stdout.read()
                self.assertTrue((data / "ready").exists(), out)
                self.assertGreaterEqual(int((data / "boots.txt").read_text(encoding="utf-8")), 2)
                blob = (data / "world.json").read_text(encoding="utf-8")
                self.assertIn("gift", blob)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                if proc.stdout is not None:
                    proc.stdout.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
