#!/usr/bin/env python3
"""Hediye kartı NVS/flash silme yordamı.

Varsayılan kuru çalışma: komutu yazar, karta dokunmaz.
Gerçek silme yalnız --apply ve --i-understand-gift-nvs ile.
Yalnız Espressif USB JTAG by-id. ttyUSB ve CH340 (1a86) yasak.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESPTOOL = ROOT / "tools" / "esptool-5.3.1" / "bin" / "esptool"
BY_ID_PREFIX = "/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_"


def allowed_port(port: str) -> bool:
    p = str(port or "")
    if "ttyUSB" in p or "1a86" in p or "CH340" in p.upper():
        return False
    return p.startswith(BY_ID_PREFIX)


def erase_cmd(port: str) -> list[str]:
    return [
        str(ESPTOOL),
        "--chip",
        "esp32c3",
        "--port",
        port,
        "erase_flash",
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hediye kartı flash silme (varsayılan kuru)")
    ap.add_argument("--port", required=True, help="Espressif by-id yolu")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--i-understand-gift-nvs", action="store_true")
    args = ap.parse_args(argv)
    if not allowed_port(args.port):
        print("Reddedildi: yalnız Espressif USB JTAG by-id. ttyUSB/CH340 yasak.", file=sys.stderr)
        return 2
    cmd = erase_cmd(args.port)
    print("Komut:")
    print(" ".join(cmd))
    print("Sonra: pio run -e esp32c3 -t upload --upload-port " + args.port)
    if not args.apply:
        print("Kuru çalışma: karta yazılmadı.")
        return 0
    env_ok = os.environ.get("DESP_I_UNDERSTAND_GIFT_NVS", "").strip().lower() in ("1", "true", "yes")
    if not args.i_understand_gift_nvs and not env_ok:
        print("Reddedildi: --apply için --i-understand-gift-nvs gerekir.", file=sys.stderr)
        return 2
    if not ESPTOOL.is_file():
        print("esptool yok: scripts/bootstrap_esptool531.sh", file=sys.stderr)
        return 2
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
