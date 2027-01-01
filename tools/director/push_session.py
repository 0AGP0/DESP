#!/usr/bin/env python3
"""M7: validate session pack → #SES SET (yalnız HUD özeti)."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import serial

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desp_serial_port import find_desp_port  # noqa: E402
from validate_session import validate  # noqa: E402


def to_wire(pack: dict) -> str:
    kind = pack["kind"]
    with_ = pack.get("chat_with") or "-"
    if " " in str(with_):
        raise ValueError("chat_with must be single token")
    hud = " ".join(pack["hud_line"].replace("|", " ").split())[:40] or kind
    return f"#SES SET {kind} {with_} {hud}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("session", type=Path)
    ap.add_argument("--port", default=None, help="Varsayılan: Espressif by-id (ttyUSB yasak)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--clear", action="store_true")
    args = ap.parse_args()

    port = args.port or find_desp_port()
    if args.port and ("ttyUSB" in args.port or "CH340" in args.port.upper()):
        print("Güvenlik: ttyUSB/CH340 reddedildi; Espressif by-id kullan.", file=sys.stderr)
        return 3
    ser = serial.Serial(port, args.baud, timeout=0.2)
    time.sleep(0.25)
    ser.reset_input_buffer()

    if args.clear:
        line = "#SES CLEAR"
    else:
        pack = json.loads(args.session.read_text(encoding="utf-8"))
        errs = validate(pack)
        if errs:
            for e in errs:
                print(e, file=sys.stderr)
            return 1
        line = to_wire(pack)

    ser.write((line + "\n").encode("utf-8"))
    ser.flush()

    deadline = time.time() + args.timeout
    buf = ""
    ok = False
    while time.time() < deadline:
        chunk = ser.read(256)
        if chunk:
            text = chunk.decode("utf-8", errors="replace")
            sys.stdout.write(text)
            sys.stdout.flush()
            buf += text
            if "DESP SES_RX ok" in buf or "DESP SES_RX cleared" in buf:
                ok = True
                break
            if "DESP SES_RX err" in buf:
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
