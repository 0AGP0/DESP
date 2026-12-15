#!/usr/bin/env python3
"""Dışarı v1: kapalı yer sözlüğü + out_* atom eşlemesi.

LLM yer/atom uydurmaz; yalnız bu listeden seçer.
OLED ev penceresidir: dışarıdayken Hol kapı / away ipucu; detay web'de.
"""
from __future__ import annotations

# place_id → meta. atom_id her zaman f"out_{place_id}".
OUT_PLACES: dict[str, dict] = {
    "market": {
        "label": "Market",
        "atom": "out_market",
        "dur_lo": 25,
        "dur_hi": 60,
        "cost_hint": 40,
        "rates": {"fun": 0.12, "social": 0.05, "energy": -0.08, "hunger": -0.05},
        "traits_boost": ["spending_drive"],
        "why": "Kisa alisveris / eksik malzeme",
    },
    "yuruyus": {
        "label": "Yuruyus",
        "atom": "out_yuruyus",
        "dur_lo": 20,
        "dur_hi": 50,
        "cost_hint": 0,
        "rates": {"fun": 0.22, "energy": -0.10, "social": 0.04},
        "traits_boost": ["resilience"],
        "why": "Hava almak, tempolu yuruyus",
    },
    "kafe": {
        "label": "Kafe",
        "atom": "out_kafe",
        "dur_lo": 35,
        "dur_hi": 90,
        "cost_hint": 80,
        "rates": {"fun": 0.28, "social": 0.20, "energy": 0.04, "hunger": 0.08},
        "traits_boost": ["sociability", "spending_drive"],
        "why": "Oturup bir seyler icmek / kisa sosyal",
    },
    "park": {
        "label": "Park",
        "atom": "out_park",
        "dur_lo": 25,
        "dur_hi": 70,
        "cost_hint": 0,
        "rates": {"fun": 0.30, "energy": 0.06, "social": 0.08},
        "traits_boost": ["resilience"],
        "why": "Bankta oturmak, yesillik",
    },
    "eczane": {
        "label": "Eczane",
        "atom": "out_eczane",
        "dur_lo": 15,
        "dur_hi": 40,
        "cost_hint": 60,
        "rates": {"fun": -0.02, "energy": -0.05, "hygiene": 0.05},
        "traits_boost": ["orderliness"],
        "why": "Ilac / bakim urunu",
    },
}

OUT_ATOMS: dict[str, str] = {meta["atom"]: place_id for place_id, meta in OUT_PLACES.items()}
OUT_ATOM_IDS = frozenset(OUT_ATOMS)
MAX_OUT_BLOCKS_PER_DAY = 2


def is_out_block(block: dict | None) -> bool:
    """True yalnız saf dışarı blokları için.

    Ev atomu + out_* karışımı False döner; validator ev yolunda out_*'yi reddeder.
    """
    if not isinstance(block, dict):
        return False
    intent = str(block.get("intent") or "").lower()
    atoms = [str(a) for a in (block.get("atoms") or [])]
    place = str(block.get("place") or "").strip().lower()
    out_atoms = OUT_ATOM_IDS & set(atoms)
    home_atoms = [a for a in atoms if a not in OUT_ATOM_IDS]
    if intent == "out":
        return True
    if place in OUT_PLACES and not home_atoms:
        return True
    if out_atoms and not home_atoms:
        return True
    return False


def place_of_block(block: dict | None) -> str | None:
    """Bloktan yer id'si: place alanı veya out_* atom."""
    if not isinstance(block, dict):
        return None
    place = str(block.get("place") or "").strip().lower()
    if place in OUT_PLACES:
        return place
    for a in block.get("atoms") or []:
        pid = OUT_ATOMS.get(str(a))
        if pid:
            return pid
    return None


def atom_for_place(place_id: str) -> str | None:
    meta = OUT_PLACES.get(place_id)
    return meta["atom"] if meta else None


def label_for_place(place_id: str | None) -> str:
    if not place_id:
        return "Disari"
    meta = OUT_PLACES.get(place_id)
    return meta["label"] if meta else "Disari"


def places_brief() -> list[dict]:
    """Director prompt için kısa yer listesi."""
    rows = []
    for pid, meta in OUT_PLACES.items():
        rows.append(
            {
                "place": pid,
                "atom": meta["atom"],
                "label": meta["label"],
                "dur_min": f"{meta['dur_lo']}-{meta['dur_hi']}",
                "cost_hint": meta["cost_hint"],
                "why": meta["why"],
            }
        )
    return rows


def validate_out_block(block: dict, pref: str) -> list[str]:
    """Tek dışarı bloğu kuralları. Boş liste = OK."""
    errs: list[str] = []
    intent = str(block.get("intent") or "").lower()
    if intent != "out":
        errs.append(f"{pref}:out_intent")
    place = place_of_block(block)
    if place is None:
        errs.append(f"{pref}:out_place")
        return errs
    meta = OUT_PLACES[place]
    atoms = block.get("atoms") if isinstance(block.get("atoms"), list) else []
    if not atoms:
        errs.append(f"{pref}:out_atoms_empty")
    else:
        for a in atoms:
            if a not in OUT_ATOM_IDS:
                errs.append(f"{pref}:out_non_out_atom:{a}")
            elif OUT_ATOMS[a] != place:
                errs.append(f"{pref}:out_atom_place_mismatch:{a}")
        # Yer atomu zorunlu
        if meta["atom"] not in atoms:
            errs.append(f"{pref}:out_missing_place_atom:{meta['atom']}")
    dur = block.get("dur_min")
    if isinstance(dur, int):
        if dur < meta["dur_lo"] or dur > meta["dur_hi"]:
            errs.append(f"{pref}:out_dur:{dur}")
    ai = block.get("ai", "none")
    if ai not in ("none",):
        errs.append(f"{pref}:out_ai")
    # place alanını senkron tut (yoksa atom'dan türetildi)
    if str(block.get("place") or "").strip().lower() not in ("", place):
        errs.append(f"{pref}:out_place_mismatch")
    return errs
