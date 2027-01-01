#!/usr/bin/env python3
"""DESP: güncel yazılımı derler, takılı ESP32-C3'e yükler ve açılışı test eder.

  desp-yukle             derle, yükle, test et (kayıtlı Wi-Fi korunur)
  desp-yukle --sifirla   kayıtlı Wi-Fi ve eşleşmeyi silip yükle (hediye öncesi)
  desp-yukle --test      yüklemeden yalnız test et
  desp-yukle --izle      cihazın canlı kaydını göster (çıkış: Ctrl+C)

Yalnız Espressif USB JTAG by-id portu kullanılır. CH340 ve ttyUSB* portlarına dokunulmaz.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ESPTOOL_BIN = ROOT / "tools" / "esptool-5.3.1" / "bin"
ESPTOOL = str(ESPTOOL_BIN / "esptool")
PIO = shutil.which("pio") or str(Path.home() / ".platformio" / "penv" / "bin" / "pio")
BUILT = ROOT / ".pio" / "build" / "esp32c3" / "firmware.bin"
MANIFEST = ROOT / "firmware" / "esp32c3" / "manifest.json"
PARTITIONS = ROOT / "partitions" / "desp_c3.csv"
LOG_DIR = ROOT / "out" / "yukle"

BY_ID = "/dev/serial/by-id"
PORT_RE = re.compile(r"^usb-Espressif_USB_JTAG_serial_debug_unit_((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})-if00$")

WAIT_DEVICE_S = 30
TEST_FRESH_S = 25
TEST_SAVED_S = 45

OK, WARN, FAIL = "TAMAM", "UYARI", "HATA"
PERF_RE = re.compile(r"DESP perf up=(\d+)s fps=([\d.]+) .*heapMin=(\d+) rssi=(-?\d+) hub=(.*)")
ERR_PATTERNS = ("Guru Meditation", "abort()", "FATAL", "Brownout", "brownout", "Backtrace:", "invalid header")
HUB_OK = ("sync ok", "isim bekliyor", "bound ", "disari", "DeadFloor")
BOOT_HINT = ("Olmazsa: kabloyu çıkar, karttaki BOOT tuşunu basılı tutarak tak, "
             "tuşu bırak ve komutu tekrar çalıştır.")


class Fail(Exception):
    pass


def say(msg: str = "") -> None:
    print(msg, flush=True)


def ask(prompt: str) -> str:
    if not sys.stdin.isatty():
        return ""
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


# ---------- port ----------

def port_mac(port: str) -> str:
    m = PORT_RE.match(os.path.basename(port))
    return m.group(1).upper() if m else ""


def port_ok(port: str) -> bool:
    return bool(port_mac(port)) and os.path.basename(os.path.realpath(port)).startswith("ttyACM") \
        and os.path.exists(port)


def list_ports(by_id: str = BY_ID) -> list[str]:
    try:
        names = sorted(os.listdir(by_id))
    except OSError:
        return []
    return [p for p in (os.path.join(by_id, n) for n in names) if port_ok(p)]


def wait_ports(seconds: float = WAIT_DEVICE_S) -> list[str]:
    """Boş kartta USB birkaç saniyede bir kopar; kısa aralıklarla tara."""
    end = time.time() + seconds
    told = False
    seen: set[str] = set()
    while time.time() < end:
        seen.update(list_ports())
        if seen:
            # İkinci bir kart o an kopmuşsa kaçırmamak için biraz daha tara.
            settle = time.time() + 2.5
            while time.time() < settle:
                seen.update(list_ports())
                time.sleep(0.1)
            return sorted(seen)
        if not told:
            say(f"Cihaz bekleniyor, USB'ye tak ({int(seconds)} sn)...")
            told = True
        time.sleep(0.1)
    raise Fail("DESP cihazı bulunamadı. Veri taşıyan bir USB kablosuyla takıp tekrar dene.")


def wait_port(port: str, seconds: float = 10) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if port_ok(port):
            return True
        time.sleep(0.05)
    return False


def choose_port(ports: list[str], ask=None) -> str:
    if len(ports) == 1:
        return ports[0]
    ask = ask or globals()["ask"]
    say("Birden fazla cihaz takılı:")
    for i, p in enumerate(ports, 1):
        say(f"  {i}) {port_mac(p)}")
    pick = ask("Hangisi? (numara yaz) ")
    if pick.isdigit() and 1 <= int(pick) <= len(ports):
        return ports[int(pick) - 1]
    raise Fail("Cihaz seçilmedi. Tek cihaz takılı bırakıp tekrar dene.")


# ---------- komutlar ----------

def lock():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(LOG_DIR / ".lock", "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Fail("Başka bir desp-yukle zaten çalışıyor.")
    return fh


def check_tools() -> None:
    if not os.path.isfile(PIO):
        raise Fail(f"PlatformIO bulunamadı: {PIO}")
    if not os.path.isfile(ESPTOOL):
        raise Fail("esptool bulunamadı. Önce scripts/bootstrap_esptool531.sh çalıştır.")
    if not (ROOT / "secrets" / "hub.h").is_file():
        raise Fail("secrets/hub.h eksik. Bu haliyle cihaz sunucuya bağlanamaz.")


def run(cmd: list[str], timeout: float = 900, progress: bool = False) -> tuple[int, str]:
    env = dict(os.environ, PYTHONUNBUFFERED="1", NO_COLOR="1", TERM="dumb")
    env.pop("PLATFORMIO_UPLOAD_PORT", None)
    out: list[str] = []
    shown = -1
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, errors="replace")
    start = time.time()
    try:
        for line in proc.stdout:
            out.append(line)
            if progress and sys.stdout.isatty():
                m = re.search(r"(\d+(?:\.\d+)?)\s?%", line)
                if m and int(float(m.group(1))) != shown:
                    shown = int(float(m.group(1)))
                    print(f"\r  yazılıyor... %{shown:<3}", end="", flush=True)
            if time.time() - start > timeout:
                proc.kill()
                out.append("zaman aşımı\n")
                break
        code = proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if shown >= 0:
            print("\r" + " " * 30 + "\r", end="", flush=True)
    text = "".join(out)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_DIR / "son_yukleme.log", "a", encoding="utf-8") as fh:
        fh.write(f"$ {' '.join(cmd)}\n{text}\n")
    return code, text


def tail(text: str, n: int = 25) -> str:
    return "\n".join(text.strip().splitlines()[-n:])


def fw_version() -> str:
    m = re.search(r'DESP_FW_VERSION=\\"([^"\\]+)', (ROOT / "platformio.ini").read_text())
    return m.group(1) if m else "?"


def nvs_region() -> tuple[str, str]:
    for line in PARTITIONS.read_text().splitlines():
        cols = [c.strip() for c in line.split(",")]
        if len(cols) >= 5 and cols[2] == "nvs":
            return cols[3], cols[4]
    raise Fail("Bölüm tablosunda NVS bulunamadı.")


def ota_warning() -> str:
    try:
        man = json.loads(MANIFEST.read_text())
        sha = hashlib.sha256(BUILT.read_bytes()).hexdigest()
    except (OSError, ValueError):
        return ""
    if man.get("fw") != fw_version():
        return (f"Derlenen sürüm {fw_version()}, kayıtlı OTA sürümü {man.get('fw')}. "
                "Cihaz internete bağlanınca sunucudaki sürüme geçebilir.")
    if man.get("sha256") != sha:
        return f"Kod değişmiş ama sürüm numarası aynı kalmış ({fw_version()})."
    return ""


def build() -> None:
    say("[1/3] Güncel proje derleniyor...")
    code, text = run([PIO, "run", "-e", "esp32c3", "-j", "4"])
    if code != 0:
        raise Fail(f"Derleme başarısız, cihaza dokunulmadı.\n{tail(text)}")
    say(f"  Derlendi. Sürüm {fw_version()}")
    warn = ota_warning()
    if warn:
        say(f"  [{WARN}] {warn}")


def esptool(port: str, *args: str, after: str = "no-reset") -> tuple[int, str]:
    if not wait_port(port):
        return 1, "port görünmüyor"
    return run([ESPTOOL, "--chip", "esp32c3", "--port", port, "--before", "default-reset",
                "--after", after, *args], timeout=120)


def hold_bootloader(port: str) -> None:
    """Çipi doğrula ve yükleme kipinde tut; boş kartın kopma döngüsü durur."""
    text = ""
    for _ in range(6):
        code, text = esptool(port, "chip-id")
        if code == 0:
            return
        m = re.search(r"This chip is (\S+), not", text)
        if m:
            raise Fail(f"Takılı çip {m.group(1)}. Bu proje yalnız ESP32-C3 içindir.")
        time.sleep(0.3)
    raise Fail(f"Cihaza bağlanılamadı.\n{tail(text, 6)}\n{BOOT_HINT}")


def flash(port: str, wipe: bool) -> None:
    say("[2/3] Cihaza yükleniyor, kabloyu çıkarma...")
    hold_bootloader(port)
    if wipe:
        offset, size = nvs_region()
        code, text = esptool(port, "erase-region", offset, size)
        if code != 0:
            raise Fail(f"Kayıtlı ayarlar silinemedi.\n{tail(text, 8)}")
        say("  Kayıtlı Wi-Fi ve eşleşme silindi.")
    text = ""
    for attempt in range(3):
        if attempt:
            say("  Yükleme yarıda kaldı, tekrar deneniyor...")
            hold_bootloader(port)
        if not wait_port(port):
            text = "port görünmüyor"
            continue
        code, text = run([PIO, "run", "-e", "esp32c3", "-t", "upload", "--upload-port", port],
                         timeout=300, progress=True)
        if code == 0:
            say("  Yüklendi ve doğrulandı.")
            return
    raise Fail(f"Yükleme başarısız.\n{tail(text, 10)}\n{BOOT_HINT}")


# ---------- seri test ----------

def redact(line: str) -> str:
    line = re.sub(r"(DESP hub target )\S+", r"\1***", line)
    line = re.sub(r"(DESP hub NVS migrate ).*", r"\1***", line)
    return re.sub(r"(DESP hub endpoint -> ).*", r"\1***", line)


def open_serial(port: str):
    import serial
    end = time.time() + 10
    while time.time() < end:
        if port_ok(port):
            try:
                return serial.Serial(port, 115200, timeout=0.2)
            except (OSError, serial.SerialException):
                pass
        time.sleep(0.1)
    raise Fail(f"Cihazın seri portu açılamadı. {BOOT_HINT}")


def reset_and_open(port: str):
    ser = open_serial(port)
    try:
        ser.dtr = False
        ser.rts = True
        time.sleep(0.2)
        ser.rts = False
    except OSError:
        pass
    finally:
        ser.close()
    time.sleep(0.3)
    return open_serial(port)


def read_lines(port: str, ser, deadline: float | None):
    """Satır üretir. USB koparsa aynı by-id ile yeniden bağlanır."""
    import serial
    buf = b""
    try:
        while deadline is None or time.time() < deadline:
            try:
                chunk = ser.read(ser.in_waiting or 1)
            except (OSError, serial.SerialException):
                ser.close()
                time.sleep(0.3)
                ser = open_serial(port)
                continue
            if not chunk:
                yield None
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                yield raw.decode("utf-8", errors="replace").rstrip("\r")
    finally:
        ser.close()


def parse(lines: list[str]) -> dict:
    starts = [i for i, l in enumerate(lines) if "DESP SYSTEM STARTED" in l]
    body = lines[starts[0]:] if starts else lines
    info = {"starts": len(starts), "oled": False, "ap": "", "saved": False, "perf": [],
            "errors": [], "ota": "", "http": "", "bound": False}
    for l in body:
        if "DESP: tek OLED Presence" in l:
            info["oled"] = True
        if m := re.search(r"DESP SoftAP ON (\S+)", l):
            info["ap"] = m.group(1)
        if "DESP hub target" in l:
            info["saved"] = True
        if "DESP bound agent=" in l:
            info["bound"] = True
        if m := re.search(r"DESP ota: download (\S+)", l):
            info["ota"] = m.group(1)
        if m := re.search(r"DESP hub \S+ \S+ -> (-?\d+)", l):
            info["http"] = m.group(1)
        if m := PERF_RE.search(l):
            info["perf"].append({"up": int(m[1]), "fps": float(m[2]), "heap": int(m[3]),
                                 "rssi": int(m[4]), "hub": m[5].strip()})
        if any(p in l for p in ERR_PATTERNS):
            info["errors"].append(l.strip())
    return info


def hub_ok(info: dict) -> bool:
    return bool(info["perf"]) and info["perf"][-1]["hub"].startswith(HUB_OK)


def finished(lines: list[str]) -> bool:
    info = parse(lines)
    if info["ota"] or (info["starts"] > 1 and info["errors"]):
        return True
    if not info["perf"]:
        return False
    return bool(info["ap"]) or hub_ok(info)


def evaluate(lines: list[str]) -> list[tuple[str, str, str]]:
    info = parse(lines)
    res = []
    if not info["starts"]:
        res.append((FAIL, "Açılış", "Cihazdan açılış mesajı gelmedi."))
    else:
        res.append((OK, "Açılış", "DESP yazılımı başladı."))
        res.append((OK, "Ekran", "Ekran sürücüsü başladı.") if info["oled"]
                   else (FAIL, "Ekran", "Ekran sürücüsü başlamadı."))
    perf = info["perf"]
    if perf:
        res.append((OK, "Çalışma", "Ana döngü çalışıyor."))
        heap = min(p["heap"] for p in perf)
        res.append((OK if heap >= 30000 else FAIL, "Bellek", f"{heap // 1024} KB boş bellek."))
    elif not info["ota"]:
        res.append((FAIL, "Çalışma", "Cihazdan çalışma sinyali gelmedi."))
    if info["starts"] > 1 and not info["ota"]:
        res.append((FAIL, "Kararlılık", f"Cihaz test sırasında {info['starts'] - 1} kez yeniden başladı."))
    elif info["starts"]:
        res.append((OK, "Kararlılık", "Beklenmedik yeniden başlama yok."))
    if info["errors"]:
        res.append((FAIL, "Hata", info["errors"][0][:120]))
    elif info["starts"]:
        res.append((OK, "Hata", "Çökme veya voltaj düşmesi yok."))

    last = perf[-1] if perf else None
    if info["ota"]:
        res.append((WARN, "Bağlantı", f"Cihaz sunucudan {info['ota']} sürümünü indiriyor. Bir süre fişte bırak."))
    elif hub_ok(info):
        res.append((OK, "Bağlantı", f"Wi-Fi ve sunucu bağlı (sinyal {last['rssi']} dBm)."))
    elif info["ap"] and info["saved"]:
        res.append((WARN, "Bağlantı", f"Kayıtlı Wi-Fi'ye bağlanamadı, kurulum ağı açıldı: {info['ap']}"))
    elif info["ap"]:
        res.append((OK, "Bağlantı", f"Kurulum ağı açık: {info['ap']} (şifresiz)"))
    elif info["saved"]:
        if info["http"]:
            res.append((WARN, "Bağlantı", f"Wi-Fi bağlandı ama sunucu hata verdi (kod {info['http']})."))
        elif last and last["rssi"] != 0:
            res.append((WARN, "Bağlantı", f"Wi-Fi bağlandı, sunucu yanıtı henüz gelmedi ({last['hub']})."))
        else:
            res.append((WARN, "Bağlantı", "Kayıtlı Wi-Fi'ye henüz bağlanamadı. Sıfırlamak için: desp-yukle --sifirla"))
    elif info["starts"]:
        res.append((FAIL, "Bağlantı", "Kurulum ağı açılmadı."))
    return res


def capture(port: str) -> list[str]:
    lines: list[str] = []
    start = time.time()
    stream = read_lines(port, reset_and_open(port), start + TEST_SAVED_S)
    try:
        for line in stream:
            if line is not None:
                lines.append(line)
                if finished(lines):
                    break
            spent = time.time() - start
            info = parse(lines)
            if spent > 6 and not info["starts"]:
                break
            if spent > TEST_FRESH_S and not info["saved"]:
                break
    finally:
        stream.close()
    return lines


def device_test(port: str) -> int:
    say("[3/3] Cihaz test ediliyor (15-45 sn)...")
    time.sleep(1.0)
    lines = capture(port)
    if not parse(lines)["starts"]:
        lines = capture(port)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = LOG_DIR / f"{port_mac(port).replace(':', '')}.log"
    log.write_text("\n".join(redact(l) for l in lines) + "\n", encoding="utf-8")

    res = evaluate(lines)
    say()
    for lvl, name, msg in res:
        say(f"  [{lvl:5}] {name:11} {msg}")
    say()
    if any(lvl == FAIL for lvl, _, _ in res):
        say(f"SONUÇ: Test başarısız ({port_mac(port)}). Kayıt: {log}")
        say(BOOT_HINT)
        return 1
    say(f"SONUÇ: Cihaz hazır ({port_mac(port)}).")
    info = parse(lines)
    expect = f"{info['ap']} yazıyor olmalı." if info["ap"] else "görüntü olmalı."
    say(f"Şimdi ekrana bak: {expect} Yazılım, ekranın gerçekten görüntü verip vermediğini algılayamaz.")
    say("Ekran boşsa lehimleri kontrol et: VCC→3V3, GND→GND, SCK→4, SDA→6, RES→3, DC→7, CS→5")
    return 0


def follow(port: str) -> int:
    say("Canlı kayıt. Çıkmak için Ctrl+C.")
    try:
        for line in read_lines(port, reset_and_open(port), None):
            if line is not None:
                say(redact(line))
    except KeyboardInterrupt:
        say()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="desp-yukle", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--sifirla", action="store_true", help="kayıtlı Wi-Fi ve eşleşmeyi sil")
    g.add_argument("--test", action="store_true", help="yalnız test et")
    g.add_argument("--izle", action="store_true", help="canlı kaydı göster")
    args = ap.parse_args(argv)
    try:
        held = lock()  # noqa: F841
        port = choose_port(wait_ports(WAIT_DEVICE_S))
        say(f"Cihaz: {port_mac(port)}")
        if args.izle:
            return follow(port)
        if args.test:
            return device_test(port)
        if args.sifirla and ask("Bu cihazın kayıtlı Wi-Fi'si ve eşleşmesi silinecek. Onay için 'evet' yaz: ").lower() != "evet":
            raise Fail("İptal edildi, cihaza dokunulmadı.")
        check_tools()
        build()
        flash(port, args.sifirla)
        return device_test(port)
    except Fail as exc:
        say(f"\n[{FAIL}] {exc}")
        return 1
    except KeyboardInterrupt:
        say("\nDurduruldu. Yükleme yarıda kaldıysa komutu tekrar çalıştır.")
        return 130


if __name__ == "__main__":
    try:
        import serial  # noqa: F401
    except ImportError:
        py = ESPTOOL_BIN / "python"
        if py.exists() and Path(sys.prefix) != ESPTOOL_BIN.parent:
            os.execv(str(py), [str(py), __file__, *sys.argv[1:]])
        sys.exit("pyserial bulunamadı.")
    sys.exit(main())
