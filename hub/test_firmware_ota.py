#!/usr/bin/env python3
"""Firmware OTA sözleşmesi: bölüm tablosu, sürüm, indirme kapıları."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
import tempfile
import threading
import unittest
import os
import urllib.error
import urllib.request
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import server as srv_mod  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402

PARTITIONS = ROOT / "partitions" / "desp_c3.csv"
FLASH_SIZE = 4 * 1024 * 1024
MIN_SLOT = 1_658_880  # 27 Aralık imaj + 128 KiB


def _partition_rows() -> list[dict[str, str]]:
    text = PARTITIONS.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    reader = csv.reader(io.StringIO("\n".join(lines)))
    rows = []
    for raw in reader:
        cols = [c.strip() for c in raw]
        if len(cols) < 5:
            continue
        rows.append(
            {
                "name": cols[0],
                "type": cols[1],
                "subtype": cols[2],
                "offset": cols[3],
                "size": cols[4],
            }
        )
    return rows


def _parse_int(value: str) -> int:
    return int(value, 0)


def _src(name: str) -> str:
    return (ROOT / "src" / name).read_text(encoding="utf-8")


class FirmwareOtaPartitionTests(unittest.TestCase):
    def test_csv_has_ota_0_and_ota_1_slots(self) -> None:
        rows = _partition_rows()
        subtypes = [r["subtype"] for r in rows]
        self.assertIn("ota_0", subtypes)
        self.assertIn("ota_1", subtypes)
        names = [r["name"] for r in rows]
        self.assertIn("nvs", names)
        self.assertIn("otadata", names)
        app_rows = [r for r in rows if r["type"] == "app"]
        self.assertEqual(len(app_rows), 2)
        self.assertEqual({r["subtype"] for r in app_rows}, {"ota_0", "ota_1"})

    def test_ota_slots_fit_firmware_and_4k_aligned(self) -> None:
        rows = _partition_rows()
        end = 0
        for r in rows:
            offset = _parse_int(r["offset"])
            size = _parse_int(r["size"])
            self.assertEqual(offset % 4096, 0, r["name"])
            self.assertEqual(size % 4096, 0, r["name"])
            end = max(end, offset + size)
            if r["subtype"] in ("ota_0", "ota_1"):
                self.assertGreaterEqual(size, MIN_SLOT, r["name"])
        self.assertLessEqual(end, FLASH_SIZE)


class FirmwareOtaClientContractTests(unittest.TestCase):
    def test_heartbeat_carries_fw(self) -> None:
        hub = _src("hub_device.cpp")
        hb = hub.split("bool dispatchHeartbeat()", 1)[1].split("void pollHubDone()", 1)[0]
        self.assertIn('doc["fw"]', hb)
        self.assertIn("otaFirmwareVersion", hb)
        self.assertNotIn('doc["needs"]', hb)

    def test_ota_skips_update_without_url_or_hash(self) -> None:
        src = _src("ota_update.cpp")
        self.assertIn("Update.begin", src)
        begin_at = src.find("Update.begin")
        gate = src[:begin_at]
        self.assertIn("url", gate)
        self.assertIn("sha256", gate)
        self.assertRegex(gate, r"https://")

    def test_ota_skips_download_when_fw_matches(self) -> None:
        src = _src("ota_update.cpp")
        self.assertIn("otaFirmwareVersion", src)
        match = src.split("otaOnSync", 1)[1]
        self.assertRegex(match, r"strcmp|equals|fw")
        self.assertIn("return", match.split("Update.begin", 1)[0])


def _write_firmware_dir(base: Path, fw: str, blob: bytes) -> Path:
    fw_dir = base / "firmware" / "esp32c3"
    fw_dir.mkdir(parents=True)
    (fw_dir / "firmware.bin").write_bytes(blob)
    digest = hashlib.sha256(blob).hexdigest()
    (fw_dir / "manifest.json").write_text(
        json.dumps({"fw": fw, "sha256": digest, "size": len(blob)}),
        encoding="utf-8",
    )
    return fw_dir


class HubFirmwareOtaTests(unittest.TestCase):
    TARGET_FW = "2026.12.28-2"
    BLOB = b"desp-ota-image-bytes"

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.fw_dir = _write_firmware_dir(self.root, self.TARGET_FW, self.BLOB)
        self._old_fw_dir = os.environ.get("DESP_FIRMWARE_DIR")
        self._old_ota_base = os.environ.get("DESP_OTA_BASE_URL")
        os.environ["DESP_FIRMWARE_DIR"] = str(self.fw_dir)
        os.environ["DESP_OTA_BASE_URL"] = "https://hub.example.test"
        self.sched = ls.LiveScheduler(
            data_root=self.root / "state", offline=True, budget_limit=400, client=BirthClient(),
        )
        self.httpd = srv_mod.create_server(
            self.sched,
            host="127.0.0.1",
            port=0,
        )
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.agent_id, self.secret = self._birth()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._old_fw_dir is None:
            os.environ.pop("DESP_FIRMWARE_DIR", None)
        else:
            os.environ["DESP_FIRMWARE_DIR"] = self._old_fw_dir
        if self._old_ota_base is None:
            os.environ.pop("DESP_OTA_BASE_URL", None)
        else:
            os.environ["DESP_OTA_BASE_URL"] = self._old_ota_base
        self.tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = {"Content-Type": "application/json"}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers=hdrs,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                raw = r.read()
                return r.status, raw
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def _json(self, method: str, path: str, body: dict | None = None, headers: dict | None = None):
        st, raw = self._req(method, path, body, headers)
        parsed = json.loads(raw.decode("utf-8")) if raw else {}
        return st, parsed

    def _birth(self) -> tuple[str, str]:
        st, bind = self._json("POST", "/api/device/bind", {"device_id": "esp-ota-1"})
        self.assertEqual(st, 200, bind)
        st, act = self._json(
            "POST",
            f"/api/setup/{bind['setup_code']}",
            {"name": "OtaDen", "pin": "4242"},
        )
        self.assertEqual(st, 200, act)
        secret = bind.get("device_secret") or act.get("device_secret") or ""
        self.assertTrue(secret)
        return bind["agent_id"], secret

    def _dev_headers(self) -> dict[str, str]:
        return {"X-Device-Secret": self.secret}

    def test_legacy_heartbeat_without_fw_still_200_and_sync_has_no_ota(self) -> None:
        st, hb = self._json(
            "POST",
            f"/api/device/{self.agent_id}/heartbeat",
            {"room": "Hol", "pose": "idle"},
            self._dev_headers(),
        )
        self.assertEqual(st, 200, hb)
        st, sync = self._json(
            "GET",
            f"/api/device/{self.agent_id}/sync",
            headers=self._dev_headers(),
        )
        self.assertEqual(st, 200, sync)
        self.assertFalse(sync.get("ota"))

    def test_old_fw_gets_ota_offer_with_hash_and_size(self) -> None:
        st, hb = self._json(
            "POST",
            f"/api/device/{self.agent_id}/heartbeat",
            {"room": "Hol", "pose": "idle", "fw": "old"},
            self._dev_headers(),
        )
        self.assertEqual(st, 200, hb)
        self.assertEqual(self.sched.device_heartbeats[self.agent_id]["fw"], "old")
        st, sync = self._json(
            "GET",
            f"/api/device/{self.agent_id}/sync",
            headers=self._dev_headers(),
        )
        self.assertEqual(st, 200, sync)
        ota = sync.get("ota") or {}
        self.assertEqual(ota.get("fw"), self.TARGET_FW)
        self.assertEqual(ota.get("sha256"), hashlib.sha256(self.BLOB).hexdigest())
        self.assertEqual(ota.get("size"), len(self.BLOB))
        self.assertTrue(str(ota.get("url") or "").startswith("https://"))

    def test_current_fw_gets_no_ota(self) -> None:
        st, _ = self._json(
            "POST",
            f"/api/device/{self.agent_id}/heartbeat",
            {"room": "Salon", "pose": "idle", "fw": self.TARGET_FW},
            self._dev_headers(),
        )
        self.assertEqual(st, 200)
        st, sync = self._json(
            "GET",
            f"/api/device/{self.agent_id}/sync",
            headers=self._dev_headers(),
        )
        self.assertEqual(st, 200, sync)
        self.assertFalse(sync.get("ota"))

    def test_firmware_bin_rejects_wrong_secret(self) -> None:
        st, _ = self._req("GET", f"/api/device/firmware/{self.TARGET_FW}.bin")
        self.assertIn(st, (401, 403))
        st, _ = self._req(
            "GET",
            f"/api/device/firmware/{self.TARGET_FW}.bin",
            headers={"X-Device-Secret": "yanlis-sir"},
        )
        self.assertIn(st, (401, 403))

    def test_firmware_bin_accepts_device_secret(self) -> None:
        st, raw = self._req(
            "GET",
            f"/api/device/firmware/{self.TARGET_FW}.bin",
            headers=self._dev_headers(),
        )
        self.assertEqual(st, 200)
        self.assertEqual(raw, self.BLOB)


class GiftNvsProcedureTests(unittest.TestCase):
    def test_nvs_erase_script_is_dry_by_default_and_rejects_ch340(self) -> None:
        script = ROOT / "scripts" / "gift_nvs_erase.py"
        self.assertTrue(script.is_file())
        src = script.read_text(encoding="utf-8")
        self.assertIn("Espressif_USB_JTAG_serial_debug_unit", src)
        self.assertIn("ttyUSB", src)
        self.assertIn("1a86", src)
        self.assertIn("--apply", src)
        doc = (ROOT / "docs" / "HEDIYE_NVS.md").read_text(encoding="utf-8")
        self.assertIn("/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_", doc)
        self.assertIn("erase_flash", doc)
        self.assertNotIn("ttyUSB1", doc)

    def test_softap_page_is_turkish_wifi_and_baglan(self) -> None:
        src = (ROOT / "src" / "hub_device.cpp").read_text(encoding="utf-8")
        self.assertIn("Wi-Fi agini sec", src)
        self.assertIn("Wi-Fi sifresi", src)
        self.assertIn(">Baglan</button>", src)
        self.assertNotIn(">Connect</button>", src)
        card = (ROOT / "docs" / "HEDIYE_KURULUM.md").read_text(encoding="utf-8")
        self.assertIn("DESP-XXXX", card)
        self.assertIn("desptv.vercel.app", card)
        self.assertNotIn("desp.pages.dev", card)
        self.assertNotIn("PIN", card)


if __name__ == "__main__":
    unittest.main(verbosity=2)
