#!/usr/bin/env python3
"""Yılbaşı hediye sıfırlaması.

Varsayılan kuru çalışma: ne silineceğini yazar, dosyaya dokunmaz.
Gerçek silme: --apply ve (--i-understand-gift-reset veya DESP_I_UNDERSTAND_GIFT_RESET=1).
Canlı Railway volume'a kendiliğinden bağlanmaz.
DESP_SEED_ID değişirse deploy/railway/start.py diskteki dünyayı yedekleyip seed kopyalar;
hediye dünyasını korumak için tohum kimliğini sıfırlamadan sonra sabitle.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
if str(HUB_DIR) not in sys.path:
    sys.path.insert(0, str(HUB_DIR))
DIRECTOR_DIR = ROOT / "tools" / "director"
if str(DIRECTOR_DIR) not in sys.path:
    sys.path.insert(0, str(DIRECTOR_DIR))

import ownership as own  # noqa: E402
import world_sim as ws  # noqa: E402

BACKUP_NAMES = (
    "world.json",
    "world_state.json",
    "social.json",
    "social_state.json",
    "cast.json",
    "budget.json",
    "feed_posts.json",
    "scheduler_state.json",
    "media_query_cache.json",
)


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def inventory(data_root: Path) -> dict:
    cast = _read_json(data_root / "cast.json")
    agents = cast.get("agents") if isinstance(cast.get("agents"), list) else []
    names = [str(a.get("name") or "").strip() for a in agents if str(a.get("name") or "").strip()]
    living = [a for a in agents if a.get("life_started")]
    threads = list((data_root / "threads").glob("*.json")) if (data_root / "threads").is_dir() else []
    agendas = list((data_root / "out" / "day").glob("*")) if (data_root / "out" / "day").is_dir() else []
    return {
        "data_root": str(data_root),
        "slot_count": len(agents),
        "living_count": len(living),
        "names": names,
        "thread_files": len(threads),
        "agenda_files": len(agendas),
        "has_world": (data_root / "world.json").is_file() or (data_root / "world_state.json").is_file(),
        "has_social": (data_root / "social.json").is_file() or (data_root / "social_state.json").is_file(),
        "has_budget": (data_root / "budget.json").is_file(),
    }


def _print_inventory(info: dict, *, apply: bool) -> None:
    mode = "UYGULA" if apply else "KURU ÇALIŞMA"
    print(f"Hediye sıfırlama — {mode}")
    print(f"Veri kökü: {info['data_root']}")
    print(f"Slot: {info['slot_count']}  yaşam: {info['living_count']}")
    if info["names"]:
        print("Silinecek isimler: " + ", ".join(info["names"]))
    else:
        print("Silinecek isim yok")
    print(f"DM dosyası: {info['thread_files']}  ajanda dosyası: {info['agenda_files']}")
    print("Yedeklenecek: dünya, sosyal, kadro, DM, ajanda, bütçe")
    print("Sonra: 7 boş slot, yaşam yok, eski gazete/anı/akış yok")


def _copy_if_exists(src: Path, dest_dir: Path) -> None:
    if src.exists():
        target = dest_dir / src.name
        if src.is_dir():
            shutil.copytree(src, target, dirs_exist_ok=True)
        else:
            shutil.copy2(src, target)


def backup(data_root: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = data_root.parent / f"gift-reset-backup-{stamp}"
    dest.mkdir(parents=True, exist_ok=False)
    for name in BACKUP_NAMES:
        _copy_if_exists(data_root / name, dest)
    _copy_if_exists(data_root / "threads", dest)
    _copy_if_exists(data_root / "out", dest)
    return dest


def genesis_slots() -> list[dict]:
    slots = []
    for i in range(1, ws.GENESIS_CAST_SIZE + 1):
        slots.append(
            own.empty_slot(
                f"desp-cast-{i:02d}",
                portal_user=f"u{i:02d}",
                portal_pin=own.new_portal_pin(),
            )
        )
    return slots


def apply_reset(data_root: Path) -> Path:
    data_root.mkdir(parents=True, exist_ok=True)
    bak = backup(data_root)
    (data_root / "cast.json").write_text(
        json.dumps({"version": 1, "agents": genesis_slots()}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (data_root / "world.json").write_text(
        json.dumps({"agents": {}, "memorials": []}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (data_root / "social.json").write_text(
        json.dumps(
            {"agents": {}, "pairs": {}, "recent_openings": [], "recent_messages": []},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (data_root / "budget.json").write_text(
        json.dumps({"requests": 0}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (data_root / "feed_posts.json").write_text(
        json.dumps({"posts": [], "meta": {}}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    threads = data_root / "threads"
    if threads.exists():
        shutil.rmtree(threads)
    threads.mkdir(parents=True, exist_ok=True)
    out_day = data_root / "out" / "day"
    if out_day.exists():
        shutil.rmtree(out_day)
    out_day.mkdir(parents=True, exist_ok=True)
    sched = data_root / "scheduler_state.json"
    if sched.exists():
        sched.unlink()
    return bak


def lock_ok(flag: bool) -> bool:
    env = os.environ.get("DESP_I_UNDERSTAND_GIFT_RESET", "").strip().lower()
    return bool(flag) or env in ("1", "true", "yes")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hediye dünyasını 7 boş slota döndürür")
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--i-understand-gift-reset", action="store_true")
    args = ap.parse_args(argv)
    data_root = args.data_root.resolve()
    info = inventory(data_root)
    _print_inventory(info, apply=args.apply)
    if not args.apply:
        print("Kuru çalışma: dosya değişmedi.")
        return 0
    if not lock_ok(args.i_understand_gift_reset):
        print("Reddedildi: --apply için --i-understand-gift-reset veya ortam kilidi gerekir.", file=sys.stderr)
        return 2
    bak = apply_reset(data_root)
    print(f"Yedek: {bak}")
    after = inventory(data_root)
    print(f"Bitti: slot {after['slot_count']} yaşam {after['living_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
