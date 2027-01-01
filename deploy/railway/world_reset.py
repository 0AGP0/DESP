"""Tek seferlik dünya sıfırlama. desp-dunya-sifirla bu dosyayı yayın paketine koyar.

start.py, hub açılmadan önce apply() çağırır. İstek kimliği diskte bir kez uygulanır;
aynı paketle yeniden açılış dünyaya dokunmaz. Eski dünya bütünüyle yan klasöre taşınır.
DESP_SEED_ID değişmez, .seed_id yeni dünyaya kopyalanır.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

TAG = "DESP sifirlama"
ID_RE = re.compile(r"^[0-9a-f]{12}$")


def say(rid: str, status: str, detail: str = "") -> None:
    print(f"{TAG} {rid} {status} {detail}".rstrip(), flush=True)


def characters(data: Path) -> list[list[str]]:
    raw = json.loads((data / "cast.json").read_text(encoding="utf-8"))
    rows = raw["agents"] if isinstance(raw, dict) else raw
    return sorted(
        [str(r.get("agent_id") or ""), str(r.get("name") or "").strip(), str(r.get("claimed_at") or "")]
        for r in rows
        if not r.get("reborn_as") and str(r.get("name") or "").strip()
    )


def backup_dir(data: Path, rid: str) -> Path:
    return data.with_name(f"{data.name}-yedek-{rid}")


def _fresh_world(app: Path, stage: Path) -> None:
    sys.path.insert(0, str(app / "hub"))
    import gift_reset

    inner = stage / "state"
    gift_reset.apply_reset(inner)
    for child in list(inner.iterdir()):
        child.rename(stage / child.name)
    inner.rmdir()
    for extra in stage.glob("gift-reset-backup-*"):
        shutil.rmtree(extra)


def _keep(src: Path, dst: Path, names: tuple[str, ...] = ()) -> None:
    for child in src.iterdir():
        if child.is_file() and (child.name.startswith(".") or child.name in names):
            shutil.copy2(child, dst / child.name)


def apply(app: Path, data: Path) -> None:
    req_path = app / "reset_request.json"
    if not req_path.is_file():
        return
    req = json.loads(req_path.read_text(encoding="utf-8"))
    rid = str(req.get("id") or "")
    if not ID_RE.match(rid):
        say("?", "RED", "gecersiz kimlik")
        return

    ledger = data.parent / "desp-sifirlama" / f"{rid}.json"
    backup = backup_dir(data, rid)
    stage = data.with_name(f"{data.name}-yeni-{rid}")

    if ledger.exists() or backup.exists():
        if not data.exists() and backup.exists():
            # İki taşıma arasında kesilmiş: yarım kalanı tamamla.
            (stage if stage.exists() else backup).rename(data)
        say(rid, "ONCEDEN")
        return

    def record(status: str) -> None:
        ledger.parent.mkdir(exist_ok=True)
        ledger.write_text(json.dumps({"id": rid, "action": req.get("action"), "status": status,
                                      "at": int(time.time())}), encoding="utf-8")
        os.sync()

    def refuse(detail: str) -> None:
        # Reddedilen istek sonraki açılışlarda da uygulanmaz.
        record("RED")
        say(rid, "RED", detail)

    if time.time() > float(req.get("expires") or 0):
        refuse("sure doldu")
        return
    try:
        have = characters(data)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        refuse("kadro okunamadi")
        return
    if have != sorted(req.get("expected") or []):
        refuse("karakterler degisti")
        return

    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    try:
        if req.get("action") == "restore":
            src_id = str(req.get("backup") or "")
            src = backup_dir(data, src_id)
            if not ID_RE.match(src_id) or not (src / "cast.json").is_file():
                shutil.rmtree(stage)
                refuse("yedek bulunamadi")
                return
            shutil.copytree(src, stage, dirs_exist_ok=True)
            _keep(data, stage)
        elif req.get("action") == "reset":
            _fresh_world(app, stage)
            _keep(data, stage, ("budget.json",))
        else:
            raise ValueError("bilinmeyen islem")
        if not (stage / "world.json").is_file() or not (stage / "cast.json").is_file():
            raise ValueError("yeni dunya eksik")
    except Exception as exc:
        shutil.rmtree(stage, ignore_errors=True)
        refuse(f"hazirlanamadi {type(exc).__name__}")
        return

    record("TAMAM")
    data.rename(backup)
    stage.rename(data)
    os.sync()
    say(rid, "TAMAM", str(backup))
