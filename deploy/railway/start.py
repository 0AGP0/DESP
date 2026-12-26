#!/usr/bin/env python3
"""Railway başlatıcısı ve bekçisi.

1. Dünyayı kalıcı diske yerleştirir.
2. Uyanık tutma isteği atar: ücretsiz plan, 5 dk dışarı trafiği olmayan servisi uyutur.
3. Hub'ı alt süreç olarak çalıştırır; kapanır, donar veya dünya ilerlemez olursa yeniden başlatır.
   Ücretsiz planda Railway en fazla 10 kez yeniden başlattığı için bu süreç hiç çıkmaz.

Ortam değişkenleri:
  DESP_DATA_ROOT            kalıcı disk üzerindeki veri kökü (varsayılan /data/state)
  DESP_SEED_ID              değiştiğinde paketteki seed-state diske kopyalanır (eski veri yedeklenir)
  DESP_KEEPALIVE_URL        boş bırakılırsa uyanık tutma kapanır
  DESP_KEEPALIVE_SECONDS    240
  DESP_WATCH_SECONDS        bekçi yoklama aralığı, 240
  DESP_WATCH_GRACE_SECONDS  açılıştan sonra yoklamaya başlamadan bekleme, 900
  DESP_WATCH_STALE_SECONDS  son dünya turu bundan eskiyse sağlıksız, 1800
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent
DATA = Path(os.environ.get("DESP_DATA_ROOT") or "/data/state")
SEED = APP / "seed-state"
PORT = os.environ.get("PORT", "8080")
KEEPALIVE_URL = os.environ.get("DESP_KEEPALIVE_URL", "https://www.gstatic.com/generate_204")
KEEPALIVE_SECONDS = int(os.environ.get("DESP_KEEPALIVE_SECONDS", "240"))
WATCH_SECONDS = int(os.environ.get("DESP_WATCH_SECONDS", "240"))
WATCH_GRACE_SECONDS = int(os.environ.get("DESP_WATCH_GRACE_SECONDS", "900"))
WATCH_STALE_SECONDS = int(os.environ.get("DESP_WATCH_STALE_SECONDS", "1800"))
WATCH_FAILS = 3

stopping = threading.Event()
child: subprocess.Popen | None = None
child_started = 0.0


def log(msg: str) -> None:
    print(f"DESP bekçi: {msg}", flush=True)


def place_seed() -> None:
    seed_id = os.environ.get("DESP_SEED_ID", "").strip()
    marker = DATA / ".seed_id"
    has_world = (DATA / "world.json").exists()
    current = marker.read_text(encoding="utf-8").strip() if marker.exists() else ""
    if has_world and (not seed_id or seed_id == current):
        log(f"diskteki dünya korunuyor ({DATA})")
        return
    if not (SEED / "world.json").exists():
        if has_world:
            log("pakette dünya yok, diskteki korunuyor")
            return
        raise SystemExit("DESP bekçi: diskte de pakette de dünya yok; boş dünya başlatılmadı")
    if has_world:
        backup = DATA.with_name(f"{DATA.name}-onceki-{int(time.time())}")
        DATA.rename(backup)
        log(f"eski dünya yedeklendi: {backup}")
    shutil.copytree(SEED, DATA, dirs_exist_ok=True)
    marker.write_text(seed_id, encoding="utf-8")
    log(f"dünya diske yerleştirildi (seed={seed_id or '-'})")


def keepalive() -> None:
    while not stopping.is_set():
        try:
            with urllib.request.urlopen(KEEPALIVE_URL, timeout=15):
                pass
        except Exception as exc:  # ağ hatası hub'ı düşürmesin
            log(f"uyanık tutma isteği başarısız: {exc}")
        stopping.wait(KEEPALIVE_SECONDS)


def health_problem() -> str | None:
    """Hub sağlıklıysa None, değilse nedeni."""
    token = os.environ.get("DESP_HUB_TOKEN", "").strip()
    url = f"http://127.0.0.1:{PORT}/api/health"
    if token:
        url += "?token=" + urllib.parse.quote(token)
    try:
        with urllib.request.urlopen(url, timeout=120) as resp:
            data = json.load(resp)
    except Exception as exc:
        return f"yanıt yok ({exc})"
    if not data.get("background_alive"):
        return "dünya zamanlayıcısı durmuş"
    last = data.get("last_tick_iso")
    if last:
        age = (datetime.now() - datetime.fromisoformat(last)).total_seconds()
        if age > WATCH_STALE_SECONDS:
            return f"dünya {int(age)} sn'dir ilerlemiyor"
    return None


def watchdog() -> None:
    fails = 0
    watched = None
    while not stopping.wait(WATCH_SECONDS):
        proc = child
        if proc is None or proc.poll() is not None or time.time() - child_started < WATCH_GRACE_SECONDS:
            fails = 0
            continue
        if proc is not watched:
            watched, fails = proc, 0
        problem = health_problem()
        if problem is None:
            fails = 0
            continue
        fails += 1
        log(f"sağlık sorunu {fails}/{WATCH_FAILS}: {problem}")
        if fails >= WATCH_FAILS and proc.poll() is None:
            log("hub yeniden başlatılıyor")
            proc.kill()
            fails = 0


def stop(*_args) -> None:
    stopping.set()
    if child is not None and child.poll() is None:
        child.terminate()


def supervise() -> None:
    global child, child_started
    cmd = [sys.executable, str(APP / "hub" / "server.py"), "--host", "0.0.0.0", "--port", PORT,
           "--data-root", str(DATA), "--poll", "30"]
    delay = 5
    while not stopping.is_set():
        child_started = time.time()
        child = subprocess.Popen(cmd)
        code = child.wait()
        if stopping.is_set():
            break
        if time.time() - child_started > 600:
            delay = 5
        log(f"hub kapandı (kod {code}); {delay} sn sonra yeniden açılacak")
        stopping.wait(delay)
        delay = min(delay * 2, 300)


def main() -> int:
    place_seed()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if KEEPALIVE_URL:
        threading.Thread(target=keepalive, daemon=True).start()
    threading.Thread(target=watchdog, daemon=True).start()
    supervise()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
