#!/usr/bin/env python3
"""M12: validate → #AGN wire → ESP32.

serial_follow kapalı olmalı (port exclusive).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import serial

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from desp_serial_port import find_desp_port  # noqa: E402
from validate_agenda import load_catalog_rows, validate  # noqa: E402


def to_wire(agenda: dict) -> list[str]:
    lines = [f"#AGN BEGIN {len(agenda['blocks'])}"]
    for b in agenda["blocks"]:
        ai = b.get("ai", "none")
        atoms = ",".join(b["atoms"])
        lines.append(
            f"#AGN B {b['start_min']} {b['dur_min']} {ai} {b['intent']} {atoms}"
        )
    lines.append("#AGN END")
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("agenda", type=Path)
    ap.add_argument("--port", default=None, help="Varsayılan: Espressif by-id (ttyUSB yasak)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--catalog", type=Path, default=ROOT / "data" / "catalog_v1.json")
    ap.add_argument("--timeout", type=float, default=8.0)
    args = ap.parse_args()

    agenda = json.loads(args.agenda.read_text(encoding="utf-8"))
    errs = validate(agenda, load_catalog_rows(args.catalog))
    if errs:
        for e in errs:
            print(e, file=sys.stderr)
        return 1

    port = args.port or find_desp_port()
    if args.port and ("ttyUSB" in args.port or "CH340" in args.port.upper()):
        print("Güvenlik: ttyUSB/CH340 reddedildi; Espressif by-id kullan.", file=sys.stderr)
        return 3
    lines = to_wire(agenda)
    ser = serial.Serial(port, args.baud, timeout=0.2)
    time.sleep(0.3)
    ser.reset_input_buffer()

    for line in lines:
        ser.write((line + "\n").encode("utf-8"))
        ser.flush()
        time.sleep(0.05)

    deadline = time.time() + args.timeout
    buf = ""
    ok = False
    while time.time() < deadline:
        chunk = ser.read(512)
        if chunk:
            text = chunk.decode("utf-8", errors="replace")
            sys.stdout.write(text)
            sys.stdout.flush()
            buf += text
            if "DESP AGENDA_RX ok source=push" in buf:
                ok = True
                break
            if "DESP AGENDA_RX err" in buf:
                break
        time.sleep(0.05)

    ser.close()
    if not ok:
        print("PUSH_FAILED", file=sys.stderr)
        return 2
    print("PUSH_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
