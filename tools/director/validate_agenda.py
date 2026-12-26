#!/usr/bin/env python3
"""M6 validator: agenda JSON ↔ catalog + ürün kuralları.

Exit 0 = geçerli. Stderr'e hatalar.
ARCHITECTURE_PRODUCT.md M6 kabul kuralları + §10.1 (oda) + §10.2 (süre).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

DEFAULT_CATALOG = ROOT / "data" / "catalog_v1.json"
INTENT_RE = re.compile(r"^[a-z0-9_]{1,23}$")

import out_places as outp  # noqa: E402

# Transit / kapı teslimatı yalnız interrupt — ajanda bloğunda yasak
# out_* atomlar ajandada intent=out ile serbest (HolDis spot; teslimat değil)
BANNED_IN_AGENDA = {
    "teslimat",
    "hol_s",
    "hol_b",
    "hol_y",
    "banyoya",
    "salona",
    "yataga",
}

# Catalog role=accent / max_block_min yoksa geriye dönük varsayılan
_BRIEF_FALLBACK = frozenset({
    "sehpa", "komodin", "lamba", "dolap", "masa_topla", "goz_molasi", "sehpa_sil",
    "yatak_topla", "nefes", "dis_fircala", "cilt_bakim", "tirnak_kes", "lavabo_temizle",
})
BRIEF_MAX_DUR_MIN = 30
# Hijyen / banyo ziyareti (lavabo temizliği de banyoya uğrar)
BATH_ATOMS = frozenset({
    "tuvalet", "yika", "dus", "dis_fircala", "cilt_bakim", "tirnak_kes", "lavabo_temizle",
})
BATH_MAX_DUR_MIN = 30
MEAL_MAX_DUR_MIN = 40
MAX_BLOCKS = 32

import agenda_model as agm  # noqa: E402
import sleep_model as slm  # noqa: E402

# Geriye dönük testler / prompt metni
BRIEF_ATOMS = _BRIEF_FALLBACK

# Spot → oda (firmware src/spots.cpp ile aynı; test_director.py doğrular)
SPOT_ROOM: dict[str, str] = {
    "Bed": "Yatak",
    "Night": "Yatak",
    "Closet": "Yatak",
    "Door": "Yatak",
    "Window": "Yatak",
    "Lamp": "Yatak",
    "Desk": "Salon",
    "Sofa": "Salon",
    "Table": "Salon",
    "SalonDoor": "Salon",
    "SalonWindow": "Salon",
    "Sink": "Banyo",
    "Shower": "Banyo",
    "Toilet": "Banyo",
    "BanyoDoor": "Banyo",
    "HolYatak": "Hol",
    "HolBanyo": "Hol",
    "HolSalon": "Hol",
    "HolDis": "Hol",  # out_* atomlar Hol kapıda temsil; presence=away hub'da
}

# §10.2: toplam planlı süre 8–18 saat (dakika). Kalan boşluk serbest zaman.
TOTAL_MIN_LO = 480
TOTAL_MIN_HI = 1080
BEDTIME_LO = 1080   # 18:00: yatış penceresi (§13.3)
BEDTIME_HI = 1439   # 23:59
MEAL_ATOMS = frozenset({"ye_masa", "atistir"})  # LLM intent'i Türkçe uydurabiliyor; atom gerçeği söyler


def load_catalog_rows(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {a["id"]: a for a in data["atoms"]}


def load_catalog(path: Path) -> set[str]:
    return set(load_catalog_rows(path).keys())


def atom_room(catalog: dict[str, dict], atom_id: str) -> str | None:
    row = catalog.get(atom_id)
    if row is None:
        return None
    return SPOT_ROOM.get(row.get("spot", ""))


_WEATHER_FORBID = {
    "kar": ("yağmur", "yagmur", "güneş", "gunes"),
    "yağmur": ("kar ", "karlı", "karli", "güneşli", "gunesli"),
    "açık": ("karlı", "karli"),
    "sıcak": ("kar", "karlı"),
}


def weather_note_errors(agenda: dict, condition: str) -> list[str]:
    """Blok notu o günün havasıyla çelişmesin."""
    cond = str(condition or "").strip().lower()
    banned = _WEATHER_FORBID.get(cond) or ()
    if not banned:
        return []
    errs: list[str] = []
    for i, block in enumerate(agenda.get("blocks") or []):
        note = str((block or {}).get("note") or "").lower()
        if any(word in note for word in banned):
            errs.append(f"hava:{i}:{cond}")
    return errs


def validate(agenda: dict, catalog: dict[str, dict], rhythm: dict | None = None) -> list[str]:
    errs: list[str] = []

    for key in ("day", "agent_id", "blocks"):
        if key not in agenda:
            errs.append(f"missing:{key}")
    if errs:
        return errs

    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(agenda["day"])):
        errs.append("day:bad_format")

    blocks = agenda["blocks"]
    if not isinstance(blocks, list) or not (1 <= len(blocks) <= MAX_BLOCKS):
        errs.append("blocks:count")
        return errs

    meal_n = 0
    bath_n = 0
    sleep_n = 0
    out_n = 0
    total_min = 0
    covered = []

    for i, b in enumerate(blocks):
        pref = f"blocks[{i}]"
        for req in ("start_min", "dur_min", "intent", "atoms"):
            if req not in b:
                errs.append(f"{pref}:missing:{req}")
                continue
        if "start_min" not in b:
            continue
        start = b["start_min"]
        dur = b["dur_min"]
        if not isinstance(start, int) or not (0 <= start <= 1439):
            errs.append(f"{pref}:start_min")
        if not isinstance(dur, int) or not (5 <= dur <= 480):
            errs.append(f"{pref}:dur_min")
        intent = b.get("intent", "")
        if not INTENT_RE.match(str(intent)):
            errs.append(f"{pref}:intent")
        # Öğün: intent=="meal" VEYA ye_masa/atistir atomu (canlı LLM sıkça kahvalti/oglen_yemegi yazar)
        atoms_list = b.get("atoms") if isinstance(b.get("atoms"), list) else []
        is_out = outp.is_out_block(b)
        is_meal = intent == "meal" or bool(MEAL_ATOMS & set(atoms_list))
        if is_meal and is_out:
            errs.append(f"{pref}:out_meal_mix")
        if is_meal:
            meal_n += 1
            if isinstance(dur, int) and dur > MEAL_MAX_DUR_MIN:
                errs.append(f"{pref}:meal_too_long:{dur}")
        if intent in ("banyo", "bakim") or (set(atoms_list) and set(atoms_list).issubset(BATH_ATOMS)):
            if isinstance(dur, int) and dur > BATH_MAX_DUR_MIN:
                errs.append(f"{pref}:bath_too_long:{dur}")
        if BATH_ATOMS & set(atoms_list):
            bath_n += 1
        if intent == "sleep":
            sleep_n += 1
            if "uyu" not in atoms_list:
                errs.append(f"{pref}:sleep_missing_uyu")
            if is_out:
                errs.append(f"{pref}:out_sleep_mix")

        ai = b.get("ai", "none")
        if ai not in ("none", "surf", "chat"):
            errs.append(f"{pref}:ai")

        atoms = b.get("atoms")
        if not isinstance(atoms, list) or not (1 <= len(atoms) <= 5):
            errs.append(f"{pref}:atoms_count")
            continue

        if is_out:
            out_n += 1
            errs.extend(outp.validate_out_block(b, pref))
            for a in atoms:
                if a not in catalog:
                    errs.append(f"{pref}:unknown_atom:{a}")
        else:
            # Ev bloğunda out_* yasak
            for a in atoms:
                if a in outp.OUT_ATOM_IDS:
                    errs.append(f"{pref}:out_atom_outside_out_intent:{a}")
            rooms: set[str] = set()
            for a in atoms:
                if a not in catalog:
                    errs.append(f"{pref}:unknown_atom:{a}")
                    continue
                if a in BANNED_IN_AGENDA:
                    errs.append(f"{pref}:banned_atom:{a}")
                row = catalog.get(a) or {}
                max_b = agm.atom_max_block_min(row)
                if max_b is None and a in _BRIEF_FALLBACK:
                    max_b = BRIEF_MAX_DUR_MIN
                if isinstance(dur, int) and max_b is not None and dur > max_b:
                    errs.append(f"{pref}:brief_atom_in_long_block:{a}")
                r = atom_room(catalog, a)
                if r is None:
                    errs.append(f"{pref}:no_room:{a}")
                else:
                    rooms.add(r)
            if len(rooms) > 1:
                errs.append(f"{pref}:mixed_rooms:{','.join(sorted(rooms))}")

        if isinstance(start, int) and isinstance(dur, int):
            covered.append((start, start + dur, i))
            total_min += dur
            if start + dur > 1440:
                errs.append(f"{pref}:past_midnight")

    if meal_n < 2:
        errs.append("rule:need_2_meal_blocks")
    # Acil tuvalet M5 interrupt (hub); ajandada hijyen/duş önerilir ama zorunlu tuvalet yok.
    # En az bir hijyen/banyo atomu (dus/yika/…) beklenir — yalnız "tuvalet" zorunlu değil.
    if bath_n < 1:
        errs.append("rule:need_bath_block")
    if out_n > outp.MAX_OUT_BLOCKS_PER_DAY:
        errs.append(f"rule:too_many_out:{out_n}")
    if sleep_n < 1:
        errs.append("rule:need_sleep_block")
    elif sleep_n > 1:
        errs.append("rule:one_sleep_block")
    if sleep_n == 1 and all(isinstance(b.get("start_min"), int) for b in blocks if "start_min" in b):
        # Uyku minimum süre ile değil, yatış saatiyle doğrulanır (§13.3): AI süreyi seçer, sonucu host hesaplar.
        last = max(blocks, key=lambda b: b.get("start_min", -1))
        if last.get("intent") != "sleep":
            errs.append("rule:day_must_end_with_sleep")
        elif not (BEDTIME_LO <= last["start_min"] <= BEDTIME_HI):
            errs.append(f"rule:bedtime_window:{last['start_min']}")
        else:
            win = slm.character_rhythm_window(rhythm) if rhythm else None
            if win is not None:
                bed = int(last["start_min"])
                if not (win["bed_lo"] <= bed <= win["bed_hi"]):
                    errs.append(f"rule:bedtime_pref:{bed}")
                first = min(blocks, key=lambda b: b.get("start_min", 10**9))
                wake = int(first.get("start_min") or 0)
                if not (win["wake_lo"] <= wake <= win["wake_hi"]):
                    errs.append(f"rule:wake_pref:{wake}")
    if not (TOTAL_MIN_LO <= total_min <= TOTAL_MIN_HI):
        errs.append(f"rule:total_minutes:{total_min}")

    covered.sort()
    for j in range(1, len(covered)):
        prev_end = covered[j - 1][1]
        cur_start = covered[j][0]
        if cur_start < prev_end:
            errs.append(
                f"rule:overlap:{covered[j - 1][2]}x{covered[j][2]}"
            )

    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("agenda", type=Path)
    ap.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    args = ap.parse_args()

    agenda = json.loads(args.agenda.read_text(encoding="utf-8"))
    catalog = load_catalog_rows(args.catalog)
    errs = validate(agenda, catalog)
    if errs:
        for e in errs:
            print(e, file=sys.stderr)
        print(f"INVALID ({len(errs)} errors)", file=sys.stderr)
        return 1
    print(f"OK blocks={len(agenda['blocks'])} day={agenda['day']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
