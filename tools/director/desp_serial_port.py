"""DESP işlemci seri portu — yalnız Espressif USB JTAG by-id (CH340 yasak)."""
from __future__ import annotations

import glob
import os


PORT_GLOB = "/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_*-if00"


def find_desp_port() -> str:
    matches = sorted(glob.glob(PORT_GLOB))
    if not matches:
        raise SystemExit(
            "DESP C3 by-id portu yok (Espressif_USB_JTAG). CH340'a dokunulmaz; "
            "kabloyu/USB'yi kontrol et."
        )
    port = matches[0]
    real = os.path.realpath(port)
    if "Espressif" not in port or "ttyUSB" in real:
        raise SystemExit(f"Güvenlik: beklenmeyen port reddedildi: {port} -> {real}")
    return port
