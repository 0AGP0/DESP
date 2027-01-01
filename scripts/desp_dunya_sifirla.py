#!/usr/bin/env python3
"""DESP: canlı dünyayı yedekleyip sıfırlar. Onay yazılmadan hiçbir şey değişmez.

  desp-dunya-sifirla            karakterleri göster, onay al, dünyayı sıfırla
  desp-dunya-sifirla --durum    yalnız dünyadaki karakterleri göster
  desp-dunya-sifirla --geri-al  son sıfırlamadan önceki dünyayı geri getir

Canlıdaki yazılımın birebir kopyası, tek seferlik bir istekle yeniden yayınlanır.
İstek hub açılmadan önce uygulanır; eski dünya sunucu diskinde yedek kalır.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESET_MODULE = ROOT / "deploy" / "railway" / "world_reset.py"
HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "desp"
BUNDLE = HOME / "canli-paket"
STATE = HOME / "dunya-sifirla.json"
LOG = HOME / "son-sifirlama.log"

RAILWAY = shutil.which("railway") or str(Path.home() / ".local" / "bin" / "railway")
TARGET = ["--project", "13578e74-c165-41ce-974c-979109937151",
          "--environment", "production", "--service", "desp-hub"]
HUB = "https://desp-hub-production.up.railway.app"
SITE = "https://desptv.vercel.app"

MSG_PREFIX = "desp-dunya-sifirla "
REQUEST_TTL_S = 30 * 60
WAIT_S = 240
HOOK = "    place_seed()\n"
HOOKED = ("    import world_reset\n"
          "    world_reset.apply(APP, DATA)\n"
          "    place_seed()\n")
BUSY = {"BUILDING", "DEPLOYING", "INITIALIZING", "QUEUED", "WAITING"}
DEAD = {"FAILED", "CRASHED", "REMOVED", "SKIPPED"}

REFUSALS = {
    "sure doldu": "Yayın çok uzun sürdü, istek zaman aşımına uğradı.",
    "karakterler degisti": "Sen onayladıktan sonra dünyadaki karakterler değişti.",
    "yedek bulunamadi": "Yedek sunucuda bulunamadı.",
    "kadro okunamadi": "Sunucudaki karakter listesi okunamadı.",
}


class Fail(Exception):
    pass


class NotApplied(Fail):
    """Sunucunun isteği uygulamadığı kesin."""


def say(msg: str = "") -> None:
    print(msg, flush=True)


def ask(prompt: str) -> str:
    if not sys.stdin.isatty():
        return ""
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def norm(text: str) -> str:
    return " ".join(text.replace("İ", "i").lower().replace("ı", "i").replace("ü", "u").split())


def lock():
    HOME.mkdir(parents=True, exist_ok=True)
    fh = open(HOME / ".lock", "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Fail("Başka bir desp-dunya-sifirla zaten çalışıyor.")
    return fh


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Fail(f"Canlı yazılım kaydı bulunamadı: {STATE}")


def save_state(state: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE)


# ---------- Railway ve hub ----------

def railway(*args: str, timeout: float = 60, cwd: str | None = None) -> tuple[int, str, str]:
    if not os.path.isfile(RAILWAY):
        raise Fail("Railway komutu bulunamadı.")
    try:
        p = subprocess.run([RAILWAY, *args, *TARGET], cwd=cwd, capture_output=True, text=True,
                           errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        return 124, out, "zaman aşımı"
    return p.returncode, p.stdout, p.stderr


def railway_json(*args: str):
    code, out, err = railway(*args, "--json")
    if code != 0:
        hint = " Terminale 'railway login' yazıp giriş yap." if re.search(
            r"unauthori|login|logged", out + err, re.I) else ""
        raise Fail(f"Railway'e bağlanılamadı.{hint}\n{(err or out).strip()[-300:]}")
    try:
        return json.loads(out)
    except ValueError:
        raise Fail("Railway beklenmeyen bir yanıt verdi.")


def hub_token() -> str:
    data = railway_json("variable", "list")
    if isinstance(data, list):
        data = {x.get("name"): x.get("value") for x in data}
    token = str(data.get("DESP_HUB_TOKEN") or "").strip()
    if not token:
        raise Fail("Sunucu erişim anahtarı bulunamadı.")
    return token


def overview(token: str) -> dict:
    req = urllib.request.Request(HUB + "/api/admin/overview",
                                 headers={"Authorization": f"Bearer {token}", "User-Agent": "desp-cli"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except (OSError, ValueError) as exc:
        raise Fail(f"Sunucuya ulaşılamadı ({type(exc).__name__}). Biraz sonra tekrar dene.")


def active_slots(ov: dict) -> list[dict]:
    return [s for s in ov.get("slots") or [] if not s.get("reborn_as")]


def characters(ov: dict) -> list[list[str]]:
    return sorted(
        [str(s.get("agent_id") or ""), str(s.get("name") or "").strip(), str(s.get("claimed_at") or "")]
        for s in active_slots(ov) if str(s.get("name") or "").strip()
    )


def show(ov: dict) -> None:
    slots = active_slots(ov)
    chars = [s for s in slots if str(s.get("name") or "").strip()]
    say(f"Canlı dünya: {len(chars)} karakter, {len(slots) - len(chars)} boş yer")
    for s in chars:
        bits = []
        if s.get("age"):
            bits.append(f"{s['age']} yaş")
        if s.get("status") == "dead":
            bits.append("vefat etti")
        if s.get("claimed_at"):
            bits.append(f"başlangıç {str(s['claimed_at'])[:10]}")
        say(f"  - {s['name']}" + (f" ({', '.join(bits)})" if bits else ""))


# ---------- yayın ----------

def deployments() -> list[dict]:
    rows = railway_json("deployment", "list", "--limit", "20")
    return sorted(rows, key=lambda r: str(r.get("createdAt") or ""), reverse=True)


def message(dep: dict) -> str:
    return str((dep.get("meta") or {}).get("cliMessage") or "")


def check_live_code(state: dict, deps: list[dict]) -> None:
    """Kayıtlı kopya canlıdakiyle aynı değilse eski yazılımı geri yüklememek için dur."""
    if not (BUNDLE / "start.py").is_file() or not RESET_MODULE.is_file():
        raise Fail(f"Canlı yazılımın kopyası eksik: {BUNDLE}")
    if any(d.get("status") in BUSY for d in deps):
        raise Fail("Sunucuda şu an başka bir yayın sürüyor. Birkaç dakika sonra tekrar dene.")
    live = next((d for d in deps if d.get("status") == "SUCCESS"), None)
    if live is None:
        raise Fail("Çalışan bir sunucu yayını bulunamadı.")
    ours = {MSG_PREFIX + h["id"] for h in state.get("history") or []}
    digest = (live.get("meta") or {}).get("imageDigest")
    if live.get("id") == state.get("deployment_id") or message(live) in ours \
            or (digest and digest == state.get("image_digest")):
        return
    raise Fail("Bu komut hazırlandıktan sonra sunucuya yeni bir yazılım yüklenmiş.\n"
               "Eski yazılımı geri yüklememek için durdum, dünyaya dokunulmadı.\n"
               "Asistana 'desp-dunya-sifirla komutunu güncelle' demen yeterli.")


def build_package(dest: Path, request: dict) -> None:
    shutil.copytree(BUNDLE, dest, ignore=shutil.ignore_patterns("__pycache__", "seed-state"))
    start = dest / "start.py"
    src = start.read_text(encoding="utf-8")
    if src.count(HOOK) != 1:
        raise Fail("Başlatıcı dosya beklenen biçimde değil, dünyaya dokunulmadı.")
    start.write_text(src.replace(HOOK, HOOKED), encoding="utf-8")
    shutil.copy2(RESET_MODULE, dest / "world_reset.py")
    (dest / "reset_request.json").write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")


def deploy(pkg: Path, rid: str) -> None:
    code, out, err = railway("up", "--ci", "--no-gitignore", "--message", MSG_PREFIX + rid,
                             timeout=900, cwd=str(pkg))
    LOG.write_text(out + err, encoding="utf-8")
    end = time.time() + 600
    while True:
        dep = next((d for d in deployments() if message(d) == MSG_PREFIX + rid), None)
        status = (dep or {}).get("status")
        if status == "SUCCESS":
            return
        if dep is None or status in DEAD:
            raise (NotApplied if dep is None and code not in (0, 124) else Fail)(f"Yayın tamamlanamadı. Durumu görmek için: desp-dunya-sifirla --durum\nKayıt: {LOG}")
        if time.time() > end:
            raise Fail("Yayın hâlâ sürüyor. Birkaç dakika sonra bak: desp-dunya-sifirla --durum")
        time.sleep(10)


def outcome(rid: str) -> tuple[str, str]:
    _, out, _ = railway("logs", "--lines", "500")
    m = re.search(rf"DESP sifirlama {rid} (TAMAM|RED) ?([^\r\n]*)", out)
    return (m.group(1), m.group(2).strip()) if m else ("", "")


def wait_result(token: str, rid: str, before: dict, want: list[list[str]]) -> dict:
    old_start = (before.get("health") or {}).get("uptime_started_at")
    end = time.time() + WAIT_S
    while time.time() < end:
        try:
            ov = overview(token)
        except Fail:
            time.sleep(5)
            continue
        health = ov.get("health") or {}
        if health.get("uptime_started_at") != old_start:
            status, detail = outcome(rid)
            if status == "RED":
                why = REFUSALS.get(detail, f"Sunucu isteği uygulamadı ({detail}).")
                raise NotApplied(f"{why} Dünyaya dokunulmadı.")
            if characters(ov) == want:
                if health.get("last_tick_error") or not health.get("background_alive"):
                    raise Fail("Dünya değişti ama sunucu hata bildiriyor. Biraz sonra bak: desp-dunya-sifirla --durum")
                return ov
            if status == "TAMAM":
                return ov
        time.sleep(5)
    raise Fail("Sonuç doğrulanamadı. Birkaç dakika sonra bak: desp-dunya-sifirla --durum")


def run_request(state: dict, token: str, before: dict, action: str,
                want: list[list[str]], backup: str = "") -> dict:
    rid = secrets.token_hex(6)
    request = {"id": rid, "action": action, "backup": backup,
               "expected": characters(before), "expires": int(time.time()) + REQUEST_TTL_S}
    entry = {"id": rid, "action": action, "backup": backup, "before": request["expected"],
             "at": datetime.now().isoformat(timespec="minutes"), "done": False}
    with tempfile.TemporaryDirectory(prefix="desp-sifirla-") as tmp:
        pkg = Path(tmp) / "paket"
        build_package(pkg, request)
        state.setdefault("history", []).append(entry)
        save_state(state)
        say("Sunucu yeniden başlatılıyor, 1-3 dakika sürebilir. Beklerken kapatma...")
        try:
            deploy(pkg, rid)
            ov = wait_result(token, rid, before, want)
        except NotApplied:
            entry["failed"] = True
            save_state(state)
            raise
    entry["done"] = True
    save_state(state)
    return ov


def last_reset(state: dict) -> dict | None:
    history = state.get("history") or []
    undone = {h.get("backup") for h in history if h.get("action") == "restore" and h.get("done")}
    for h in reversed(history):
        if h.get("action") == "reset" and h["id"] not in undone and not h.get("failed"):
            return h
    return None


# ---------- komutlar ----------

def do_reset(state: dict, token: str, ov: dict) -> int:
    chars = characters(ov)
    if not chars and not any(s.get("device_id") for s in active_slots(ov)):
        say("Dünya zaten boş, yapılacak bir şey yok.")
        return 0
    check_live_code(state, deployments())
    say("\nBu karakterler, mesajları ve anıları canlı dünyadan kaldırılacak.")
    say("Eski dünya sunucuda yedeklenir. Gerekirse geri alabilirsin: desp-dunya-sifirla --geri-al")
    if norm(ask("Onaylamak için 'dünyayı sıfırla' yaz: ")) != "dunyayi sifirla":
        say("İptal edildi, dünyaya dokunulmadı.")
        return 1
    after = run_request(state, token, ov, "reset", [])
    say("\n[TAMAM] Dünya sıfırlandı.")
    show(after)
    say("\nSıradaki adım: daha önce kullanılmış cihazlara 'desp-yukle --sifirla' çalıştır.")
    say(f"Arkadaşların artık {SITE} üzerinden kurulum yapabilir.")
    return 0


def do_restore(state: dict, token: str, ov: dict) -> int:
    entry = last_reset(state)
    if entry is None:
        raise Fail("Geri alınacak bir sıfırlama yok.")
    check_live_code(state, deployments())
    names = ", ".join(c[1] for c in entry["before"]) or "boş dünya"
    say(f"\n{entry['at'].replace('T', ' ')} tarihli yedek geri gelecek: {names}")
    if characters(ov):
        say("Şu anki karakterler canlıdan kaldırılıp yedeğe alınacak.")
    if norm(ask("Onaylamak için 'geri al' yaz: ")) != "geri al":
        say("İptal edildi, dünyaya dokunulmadı.")
        return 1
    after = run_request(state, token, ov, "restore", sorted(entry["before"]), backup=entry["id"])
    say("\n[TAMAM] Eski dünya geri geldi.")
    show(after)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="desp-dunya-sifirla", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--durum", action="store_true", help="yalnız durumu göster")
    g.add_argument("--geri-al", action="store_true", help="son sıfırlamayı geri al")
    args = ap.parse_args(argv)
    try:
        held = lock()  # noqa: F841
        say("Sunucuya bağlanılıyor...")
        token = hub_token()
        ov = overview(token)
        show(ov)
        if args.durum:
            return 0
        state = load_state()
        return (do_restore if args.geri_al else do_reset)(state, token, ov)
    except Fail as exc:
        say(f"\n[HATA] {exc}")
        return 1
    except KeyboardInterrupt:
        say("\nDurduruldu. Onay verdiysen işlem sunucuda sürebilir. Bakmak için: desp-dunya-sifirla --durum")
        return 130


if __name__ == "__main__":
    sys.exit(main())
