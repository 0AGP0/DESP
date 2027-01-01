#!/usr/bin/env python3
"""desp_yukle host testi. Gerçek porta dokunmaz."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import desp_yukle as dy  # noqa: E402

MAC_A = "48:F6:EE:13:D3:18"
MAC_B = "B8:1F:3F:FE:39:E8"


def perf(up=11, hub="AP DESP-13D318", fps=0.5, heap=150000, rssi=0):
    return (f"DESP perf up={up}s fps={fps} loopMax=45ms hubMax=2ms httpMax=0ms "
            f"stalls=0 heap={heap} heapMin={heap} rssi={rssi} hub={hub}")


BOOT = ["ESP-ROM:esp32c3-api1-20210207", "rst:0x15 (USB_UART_CHIP_RESET),boot:0xc (SPI_FAST_FLASH_BOOT)",
        "DESP SYSTEM STARTED", f"Factory eFuse MAC: {MAC_A}", "DESP: tek OLED Presence"]
FRESH = BOOT + ["DESP SoftAP ON DESP-13D318 (open) tx=8.5dBm window=300s", "DESP hub status: AP DESP-13D318"]
SAVED = BOOT + ["DESP hub target ornek.host:12345 device=esp-13D318 bound=1", "DESP hub status: wifi: boot"]


def levels(results):
    return {name: lvl for lvl, name, _ in results}


class PortTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dev = Path(self.tmp.name)
        self.byid = self.dev / "by-id"
        self.byid.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, name, node):
        (self.dev / node).touch()
        (self.byid / name).symlink_to(self.dev / node)
        return str(self.byid / name)

    def esp(self, mac, node="ttyACM0"):
        return self.add(f"usb-Espressif_USB_JTAG_serial_debug_unit_{mac}-if00", node)

    def test_ignores_ch340(self):
        self.add("usb-1a86_USB_Serial-if00-port0", "ttyUSB0")
        self.add("usb-Other_Serial-if00", "ttyACM5")
        self.assertEqual(dy.list_ports(str(self.byid)), [])

    def test_rejects_espressif_name_on_ttyusb(self):
        p = self.esp(MAC_A, "ttyUSB1")
        self.assertEqual(dy.list_ports(str(self.byid)), [])
        self.assertFalse(dy.port_ok(p))

    def test_finds_any_espressif(self):
        self.add("usb-1a86_USB_Serial-if00-port0", "ttyUSB0")
        p = self.esp(MAC_B)
        self.assertEqual(dy.list_ports(str(self.byid)), [p])
        self.assertEqual(dy.port_mac(p), MAC_B)

    def test_missing_dir(self):
        self.assertEqual(dy.list_ports(str(self.dev / "yok")), [])

    def test_single_port_no_question(self):
        p = self.esp(MAC_A)
        self.assertEqual(dy.choose_port([p], ask=lambda _: self.fail("sormamalı")), p)

    def test_two_ports_asks(self):
        a, b = self.esp(MAC_A), self.esp(MAC_B, "ttyACM1")
        self.assertEqual(dy.choose_port([a, b], ask=lambda _: "2"), b)
        with self.assertRaises(dy.Fail):
            dy.choose_port([a, b], ask=lambda _: "")


class EvalTest(unittest.TestCase):
    def test_fresh_board_passes(self):
        res = dy.evaluate(FRESH + [perf()])
        self.assertFalse([r for r in res if r[0] != dy.OK], res)
        self.assertTrue(any("DESP-13D318" in m for _, _, m in res))
        self.assertTrue(dy.finished(FRESH + [perf()]))
        self.assertFalse(dy.finished(FRESH))

    def test_saved_board_waits_for_hub(self):
        self.assertFalse(dy.finished(SAVED + [perf(hub="wifi: boot")]))
        lines = SAVED + [perf(hub="wifi: boot"), perf(up=21, hub="sync ok", fps=18, rssi=-55)]
        self.assertTrue(dy.finished(lines))
        self.assertEqual(levels(dy.evaluate(lines))["Bağlantı"], dy.OK)

    def test_saved_board_no_wifi_warns(self):
        res = dy.evaluate(SAVED + [perf(hub="wifi: boot")])
        self.assertEqual(levels(res)["Bağlantı"], dy.WARN)
        self.assertFalse(any("ornek.host" in m for _, _, m in res))

    def test_no_boot_fails(self):
        self.assertEqual(levels(dy.evaluate([]))["Açılış"], dy.FAIL)

    def test_no_perf_fails(self):
        self.assertEqual(levels(dy.evaluate(FRESH))["Çalışma"], dy.FAIL)

    def test_crash_and_reboot_fail(self):
        lines = FRESH + [perf(), "Guru Meditation Error: Core 0 panic'ed", "DESP SYSTEM STARTED"]
        lv = levels(dy.evaluate(lines))
        self.assertEqual(lv["Hata"], dy.FAIL)
        self.assertEqual(lv["Kararlılık"], dy.FAIL)

    def test_ota_reboot_is_not_failure(self):
        lines = SAVED + [perf(hub="sync ok"), "DESP ota: download 2027.01.01-1", "DESP ota: reboot", "DESP SYSTEM STARTED"]
        self.assertEqual(levels(dy.evaluate(lines))["Kararlılık"], dy.OK)

    def test_low_heap_fails(self):
        self.assertEqual(levels(dy.evaluate(FRESH + [perf(heap=10000)]))["Bellek"], dy.FAIL)

    def test_redact(self):
        self.assertNotIn("ornek.host", dy.redact(SAVED[-2]))
        self.assertIn("device=esp-13D318", dy.redact(SAVED[-2]))
        self.assertNotIn("12345", dy.redact("DESP hub NVS migrate 1.2.3.4:80 -> ornek.host:12345"))


class FlowTest(unittest.TestCase):
    PORT = f"/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_{MAC_B}-if00"

    def run_main(self, argv, build_ok=True, answer=""):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            if "upload" not in cmd and "run" in cmd and not build_ok:
                return 1, "error: bozuk"
            return 0, f"MAC: {MAC_B.lower()}"

        with mock.patch.multiple(dy, run=run, wait_ports=lambda *_: [self.PORT],
                                 wait_port=lambda *_: True, check_tools=lambda: None,
                                 lock=lambda: None, ask=lambda _: answer,
                                 device_test=lambda port: calls.append(["test", port]) or 0,
                                 say=lambda *a, **k: None), \
                mock.patch.object(dy.time, "sleep", lambda _: None):
            code = dy.main(argv)
        return code, calls

    def test_build_then_upload_to_found_port(self):
        code, calls = self.run_main([])
        self.assertEqual(code, 0)
        self.assertIn("run", calls[0])
        up = [c for c in calls if "upload" in c]
        self.assertEqual(len(up), 1)
        self.assertEqual(up[0][up[0].index("--upload-port") + 1], self.PORT)
        self.assertFalse(any("erase-region" in c for c in calls))
        self.assertEqual(calls[-1], ["test", self.PORT])

    def test_failed_build_never_touches_device(self):
        code, calls = self.run_main([], build_ok=False)
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 1)

    def test_wipe_needs_confirmation(self):
        code, calls = self.run_main(["--sifirla"], answer="hayir")
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])
        code, calls = self.run_main(["--sifirla"], answer="evet")
        self.assertEqual(code, 0)
        self.assertTrue(any("erase-region" in c for c in calls))

    def test_only_test(self):
        code, calls = self.run_main(["--test"])
        self.assertEqual((code, calls), (0, [["test", self.PORT]]))


if __name__ == "__main__":
    unittest.main()
