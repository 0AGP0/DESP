#!/usr/bin/env python3
"""Çoklu Wi-Fi ve internetsiz ağ kurtarma: gerçek hub_device.cpp sahte ortamda çalışır."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIM = ROOT / "tools" / "wifi_sim"
JSON_INC = ROOT / ".pio" / "libdeps" / "esp32c3" / "ArduinoJson" / "src"

SCENARIOS = [
    "legacy", "roam", "typo", "full", "new_nonet", "new_nohub", "firewall", "hub403",
    "known_nonet", "hub_down", "flap", "failover", "failover_alone", "lost", "form",
]


@unittest.skipUnless(shutil.which("g++") and JSON_INC.is_dir(), "g++ ve ArduinoJson gerekli")
class FirmwareWifiSimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.exe = str(Path(cls.tmp.name) / "wifi_sim")
        build = subprocess.run(
            ["g++", "-std=gnu++17", "-O1", "-g", "-pthread", "-fsanitize=address,undefined",
             "-fno-sanitize-recover=all", "-w",
             "-I", str(SIM), "-I", str(ROOT / "include"), "-I", str(ROOT / "src"), "-I", str(JSON_INC),
             str(SIM / "main.cpp"), "-o", cls.exe],
            capture_output=True, text=True,
        )
        if build.returncode:
            raise AssertionError(build.stderr)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()


def _make(name: str):
    def test(self) -> None:
        r = subprocess.run([self.exe, name], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
    return test


for _n in SCENARIOS:
    setattr(FirmwareWifiSimTests, f"test_{_n}", _make(_n))

if __name__ == "__main__":
    unittest.main(verbosity=2)
