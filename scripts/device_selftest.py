#!/usr/bin/env python3
"""DESP canlı cihaz testi — yalnız DESP ESP32-C3 (by-id Espressif) portu.

CH340 / ttyUSB asla kullanılmaz (.cursor/rules/desp-usb-port.mdc).

Kullanım:
  python3 scripts/device_selftest.py                  # 90 sn dinle, RTS reset yapar
  python3 scripts/device_selftest.py --seconds 180
  python3 scripts/device_selftest.py --no-reset       # çalışan cihazı reset'siz izle

Kontroller (PASS / WARN / FAIL):
  BOOT   açılış satırları (OLED, hub hedefi, kimlik)
  ALIVE  10 sn'de bir DESP perf satırı kesintisiz geliyor mu
  REBOOT pencere içinde yeniden başlama yok (uptime monoton, SYSTEM STARTED yok)
  FPS    ortalama kare hızı
  STALL  ana döngüde takılma (>250 ms boşluk) yok
  HUB    hub HTTP süresi, hub durumu (sync ok), /api/health
  HEAP   serbest heap alt sınırı
  RSSI   Wi-Fi sinyali
  ERR    Guru Meditation / abort / FATAL / brownout yok

Çıkış kodu: 0 = FAIL yok.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import serial

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT_GLOB = "/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_*-if00"
BAUD = 115200

# Eşikler
MIN_FPS_PASS = 12.0
MIN_FPS_WARN = 8.0
STALL_GAP_MS = 250
HTTP_WARN_MS = 1500
HEAP_MIN_PASS = 60_000
HEAP_MIN_WARN = 30_000
RSSI_PASS = -75
RSSI_WARN = -85

PERF_RE = re.compile(
    r"DESP perf up=(\d+)s fps=([\d.]+) loopMax=(\d+)ms hubMax=(\d+)ms "
    r"httpMax=(\d+)ms stalls=(\d+) heap=(\d+) heapMin=(\d+) rssi=(-?\d+) hub=(.*)"
)
STALL_RE = re.compile(r"DESP STALL gap=(\d+)ms")
# rst:0x... boot satırı bilerek yok: test RTS reset'i ROM boot satırı üretir.
# Gerçek çökme 'Guru Meditation' / 'Backtrace' ile gelir; yeniden başlama REBOOT'ta sayılır.
ERR_PATTERNS = [
    "Guru Meditation",
    "abort()",
    "FATAL",
    "Brownout",
    "brownout",
    "Backtrace:",
]


def find_port() -> str:
    matches = sorted(glob.glob(PORT_GLOB))
    if not matches:
        raise SystemExit(
            "DESP C3 by-id portu yok (Espressif_USB_JTAG). CH340'a dokunulmaz; "
            "kabloyu/USB'yi kontrol et."
        )
    port = matches[0]
    if "Espressif" not in port or "ttyUSB" in os.path.realpath(port):
        raise SystemExit(f"Güvenlik: beklenmeyen port reddedildi: {port}")
    return port


def hub_target() -> tuple[str, int]:
    host, port = "192.168.1.114", 8080
    try:
        text = open(os.path.join(ROOT, "secrets", "hub.h"), encoding="utf-8").read()
        m = re.search(r'DESP_HUB_HOST\s+"([^"]+)"', text)
        if m:
            host = m.group(1)
        m = re.search(r"DESP_HUB_PORT\s+(\d+)", text)
        if m:
            port = int(m.group(1))
    except OSError:
        pass
    return host, port


def check_hub_health(host: str, port: int) -> tuple[str, str]:
    url = f"http://{host}:{port}/api/health"
    # Token'lı hub (VM): DESP_HUB_TOKEN ortam değişkeniyle ver (sunucudaki /etc/desp-hub.env)
    token = os.environ.get("DESP_HUB_TOKEN", "").strip()
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            body = r.read().decode("utf-8", errors="replace")
            code = r.status
    except (urllib.error.URLError, OSError) as exc:
        return "FAIL", f"{url} ulaşılamadı: {exc}"
    if code != 200:
        return "FAIL", f"{url} -> {code}"
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return "WARN", "health JSON değil"
    if data.get("ok") is not True:
        return "FAIL", "health ok=false"
    return "PASS", f"{url} -> ok (oyun günü {data.get('game_day')}, dakika {data.get('game_minute')})"


def capture(port: str, seconds: int, reset: bool) -> list[str]:
    ser = serial.Serial(port, BAUD, timeout=0.2)
    lines: list[str] = []
    buf = b""
    try:
        if reset:
            # Yalnız by-id porta RTS darbesi (pio upload ile aynı hard reset yolu)
            ser.dtr = False
            ser.rts = True
            time.sleep(0.12)
            ser.rts = False
        end = time.time() + seconds
        while time.time() < end:
            chunk = ser.read(512)
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", errors="replace").rstrip("\r")
                lines.append(line)
                print(line, flush=True)
    finally:
        ser.close()
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=int, default=90, help="dinleme süresi (sn)")
    ap.add_argument("--no-reset", action="store_true", help="RTS reset yapma")
    ap.add_argument("--hub", metavar="HOST:PORT", help="hub adresini elle ver (varsayılan: secrets/hub.h)")
    args = ap.parse_args()

    port = find_port()
    if args.hub:
        h, _, p = args.hub.rpartition(":")
        host, hport = (h or args.hub), int(p) if p.isdigit() else 8080
    else:
        host, hport = hub_target()
    print(f"== DESP canlı test  port={port}  süre={args.seconds}s  reset={not args.no_reset}")
    print(f"== hub hedefi {host}:{hport}")

    results: list[tuple[str, str, str]] = []  # (kategori, durum, açıklama)

    def add(cat: str, status: str, msg: str) -> None:
        results.append((cat, status, msg))

    lines = capture(port, args.seconds, reset=not args.no_reset)

    # --- BOOT ---
    boot_ok = any("DESP: tek OLED Presence" in l for l in lines)
    if args.no_reset:
        add("BOOT", "PASS" if boot_ok else "WARN", "açılış satırı (reset'siz; yoksa önemsiz)")
    else:
        add("BOOT", "PASS" if boot_ok else "FAIL", "OLED init 'tek OLED Presence'")
    add(
        "BOOT",
        "PASS" if any("DESP hub target" in l for l in lines) else "WARN",
        "hub hedefi loglandı",
    )

    # --- ALIVE / FPS / STALL / HUB / HEAP / RSSI ---
    perf = []
    for l in lines:
        m = PERF_RE.search(l)
        if m:
            perf.append(
                dict(
                    up=int(m.group(1)),
                    fps=float(m.group(2)),
                    loop_max=int(m.group(3)),
                    hub_max=int(m.group(4)),
                    http_max=int(m.group(5)),
                    stalls=int(m.group(6)),
                    heap=int(m.group(7)),
                    heap_min=int(m.group(8)),
                    rssi=int(m.group(9)),
                    hub=m.group(10).strip(),
                )
            )
    expected = max(1, args.seconds // 10 - 1)
    if len(perf) == 0:
        add("ALIVE", "FAIL", "hiç DESP perf satırı gelmedi (MCU takılmış ya da log kapalı)")
    else:
        pct = 100 * len(perf) / expected
        status = "PASS" if pct >= 80 else ("WARN" if pct >= 50 else "FAIL")
        add("ALIVE", status, f"{len(perf)} perf satırı (beklenen ~{expected}, %{pct:.0f})")

    # REBOOT: dinleme penceresinde yeniden başlama olmamalı.
    #  - reset modunda test kendi RTS reset'ini yapar: ilk 'SYSTEM STARTED' bu reset'tir,
    #    ondan öncesi eski oturum; sonrası için ek başlangıç = FAIL.
    #  - reset'siz modda pencere içinde bir 'SYSTEM STARTED' (perf'ten sonra) = FAIL.
    #  Uptime de geriye gitmemeli.
    starts = [i for i, l in enumerate(lines) if "DESP SYSTEM STARTED" in l]
    perf_idx = [(i, p["up"]) for i, p in zip(
        [i for i, l in enumerate(lines) if PERF_RE.search(l)], perf)]
    if args.no_reset:
        bad_starts = [i for i in starts if any(pi < i for pi, _ in perf_idx)]
        ups = [u for _, u in perf_idx]
    else:
        base = starts[0] if starts else 0
        bad_starts = [i for i in starts if i > base]
        ups = [u for i, u in perf_idx if i > base]
    monotonic = all(b >= a for a, b in zip(ups, ups[1:]))
    if not bad_starts and monotonic:
        add("REBOOT", "PASS", "dinleme penceresinde yeniden başlama yok")
    else:
        add(
            "REBOOT",
            "FAIL",
            f"pencerede ek başlangıç={len(bad_starts)}, uptime geriye gitti={not monotonic}",
        )

    if perf:
        fps_vals = [p["fps"] for p in perf[1:]] or [perf[0]["fps"]]
        fps = sum(fps_vals) / len(fps_vals)
        status = "PASS" if fps >= MIN_FPS_PASS else ("WARN" if fps >= MIN_FPS_WARN else "FAIL")
        add("FPS", status, f"ortalama {fps:.1f} kare/sn (hedef ≥{MIN_FPS_PASS:.0f})")

        stall_lines = [int(m.group(1)) for l in lines if (m := STALL_RE.search(l))]
        worst = max(stall_lines) if stall_lines else 0
        n_stall = len(stall_lines)
        if n_stall == 0:
            add("STALL", "PASS", f"döngü boşluğu >{STALL_GAP_MS} ms yok")
        else:
            add(
                "STALL",
                "FAIL",
                f"{n_stall} takılma, en uzun {worst} ms (animasyon donar)",
            )

        # HTTP artık arka plan görevinde: süre ana döngüyü bloklamaz (STALL ile ayrı ölçülür).
        http_worst = max(p["http_max"] for p in perf)
        status = "PASS" if http_worst < HTTP_WARN_MS else "WARN"
        add("HUB", status, f"en uzun HTTP {http_worst} ms (arka plan; animasyonu etkilemez)")
        last_hub = perf[-1]["hub"]
        add(
            "HUB",
            "PASS" if "sync ok" in last_hub else "WARN",
            f"son durum: {last_hub}",
        )

        heap_min = min(p["heap_min"] for p in perf)
        status = "PASS" if heap_min >= HEAP_MIN_PASS else ("WARN" if heap_min >= HEAP_MIN_WARN else "FAIL")
        add("HEAP", status, f"en düşük serbest heap {heap_min} bayt")

        rssi_last = perf[-1]["rssi"]
        status = "PASS" if rssi_last >= RSSI_PASS else ("WARN" if rssi_last >= RSSI_WARN else "FAIL")
        add("RSSI", status, f"Wi-Fi {rssi_last} dBm")

    # --- ERR ---
    hits = [l for l in lines if any(p in l for p in ERR_PATTERNS)]
    if hits:
        add("ERR", "FAIL", f"{len(hits)} hata satırı, ilki: {hits[0][:120]}")
    else:
        add("ERR", "PASS", "crash / FATAL / brownout yok")

    # --- Hub sağlık ---
    st, msg = check_hub_health(host, hport)
    add("HUB", st, msg)

    # --- Rapor ---
    print()
    print("== SONUÇ ==")
    width = max(len(c) for c, _, _ in results)
    for cat, status, msg in results:
        print(f"[{status:4}] {cat.ljust(width)}  {msg}")
    fails = sum(1 for _, s, _ in results if s == "FAIL")
    warns = sum(1 for _, s, _ in results if s == "WARN")
    print(f"\nFAIL={fails} WARN={warns} PASS={len(results) - fails - warns}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
