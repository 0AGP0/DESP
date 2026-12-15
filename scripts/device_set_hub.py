#!/usr/bin/env python3
"""DESP cihazının hub adresini seri üzerinden değiştirir (yalnız by-id Espressif portu).

Kullanım:
  python3 scripts/device_set_hub.py 34.123.45.67 8080

Cihaz '#HUB host port' satırını alır, NVS'e yazar ve bir sonraki döngüde yeni hub'a
senkronlar. Yeniden flash gerekmez. Cihaz bu komutu ancak yeni firmware ile tanır.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import serial

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from device_selftest import BAUD, find_port  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("host", help="hub IP veya alan adı")
    ap.add_argument("port", type=int, nargs="?", default=8080)
    args = ap.parse_args()

    port = find_port()
    ser = serial.Serial(port, BAUD, timeout=0.3)
    try:
        ser.write(f"#HUB {args.host} {args.port}\n".encode("ascii"))
        ser.flush()
        end = time.time() + 3.0
        buf = b""
        while time.time() < end:
            buf += ser.read(256)
            if b"DESP hub endpoint" in buf or b"DESP #HUB format" in buf:
                break
    finally:
        ser.close()

    text = buf.decode("utf-8", errors="replace")
    for line in text.splitlines():
        if "DESP hub endpoint" in line or "DESP #HUB" in line:
            print(line.strip())
            return 0 if "endpoint" in line else 1
    print("Cevap gelmedi. Firmware #HUB komutunu içeriyor mu? (pio run -t upload)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
