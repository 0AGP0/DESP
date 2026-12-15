#!/usr/bin/env python3
"""DESP serial log follow — yalnız Espressif USB JTAG by-id portu."""
import glob
import os
import sys
import time

import serial

PORT_GLOB = "/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_*-if00"
BAUD = 115200
LOG = "/tmp/desp_serial.log"


def find_port() -> str:
    matches = sorted(glob.glob(PORT_GLOB))
    if not matches:
        raise SystemExit("DESP C3 by-id portu görünmüyor (Espressif_USB_JTAG).")
    port = matches[0]
    if "Espressif" not in port or "ttyUSB" in os.path.realpath(port):
        raise SystemExit(f"Güvenlik: beklenmeyen port reddedildi: {port}")
    return port


def main() -> None:
    port = find_port()
    ser = serial.Serial(port, BAUD, timeout=0.5)
    with open(LOG, "w", buffering=1) as log:
        log.write(f"# DESP follow start {time.strftime('%H:%M:%S')} port={port}\n")
        print(f"DESP_LOG_FOLLOW {port} -> {LOG}", flush=True)
        while True:
            data = ser.read(1024)
            if not data:
                continue
            text = data.decode("utf-8", errors="replace")
            sys.stdout.write(text)
            sys.stdout.flush()
            log.write(text)
            log.flush()


if __name__ == "__main__":
    main()
