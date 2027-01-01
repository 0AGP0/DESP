#!/usr/bin/env python3
"""Dışarı: tek katalog atomu `disari` + serbest yer adı.

OLED ev penceresidir: dışarıdayken Hol kapı / away ipucu; detay web'de.
Cihaz etiketi en fazla 24 karakter.
"""
from __future__ import annotations

OUT_ATOM = "disari"
OUT_ATOM_IDS = frozenset({OUT_ATOM})
OUT_ATOMS: dict[str, str] = {OUT_ATOM: OUT_ATOM}
MAX_OUT_BLOCKS_PER_DAY = 2
PLACE_LABEL_MAX = 23  # s_awayLabel[24] includes NUL
DUR_LO = 15
DUR_HI = 90
# Yaşam kararında süre karakterindir; üst sınır tek kararın ufkudur.
LIFE_DUR_LO = 5
LIFE_DUR_HI = 240
OUT_COST = 40
OUT_RATES = {"fun": 0.18, "social": 0.06, "energy": -0.08, "hunger": -0.04}
OUT_TRAITS_BOOST = ["resilience"]


def clip_place(place: str | None) -> str:
    return " ".join(str(place or "").split())[:PLACE_LABEL_MAX]


def is_out_block(block: dict | None) -> bool:
    if not isinstance(block, dict):
        return False
    intent = str(block.get("intent") or "").lower()
    atoms = [str(a) for a in (block.get("atoms") or [])]
    place = clip_place(block.get("place"))
    out_atoms = OUT_ATOM_IDS & set(atoms)
    home_atoms = [a for a in atoms if a not in OUT_ATOM_IDS]
    if intent == "out":
        return True
    if place and not home_atoms and (out_atoms or intent == "out"):
        return True
    if out_atoms and not home_atoms:
        return True
    return False


def place_of_block(block: dict | None) -> str | None:
    if not isinstance(block, dict):
        return None
    place = clip_place(block.get("place"))
    if place:
        return place
    atoms = [str(a) for a in (block.get("atoms") or [])]
    if OUT_ATOM in atoms:
        return "Dışarı"
    return None


def atom_for_place(place_id: str) -> str | None:
    return OUT_ATOM if clip_place(place_id) or place_id == OUT_ATOM else OUT_ATOM


def label_for_place(place_id: str | None) -> str:
    lab = clip_place(place_id)
    return lab or "Dışarı"


def places_brief() -> list[dict]:
    return [
        {
            "atom": OUT_ATOM,
            "place": "serbest yer adı",
            "dur_min": f"{DUR_LO}-{DUR_HI}",
            "note": "Yer adını Türkçe yaz; katalog atomu yalnız disari.",
        }
    ]


def validate_out_block(block: dict, pref: str, lo: int = DUR_LO, hi: int = DUR_HI) -> list[str]:
    errs: list[str] = []
    intent = str(block.get("intent") or "").lower()
    if intent != "out":
        errs.append(f"{pref}:out_intent")
    place = place_of_block(block)
    if not place:
        errs.append(f"{pref}:out_place")
        return errs
    atoms = block.get("atoms") if isinstance(block.get("atoms"), list) else []
    if not atoms:
        errs.append(f"{pref}:out_atoms_empty")
    else:
        for a in atoms:
            if a not in OUT_ATOM_IDS:
                errs.append(f"{pref}:out_non_out_atom:{a}")
        if OUT_ATOM not in atoms:
            errs.append(f"{pref}:out_missing_place_atom:{OUT_ATOM}")
    dur = block.get("dur_min")
    if isinstance(dur, int):
        if dur < lo or dur > hi:
            errs.append(f"{pref}:out_dur:{dur}")
    ai = block.get("ai", "none")
    if ai not in ("none",):
        errs.append(f"{pref}:out_ai")
    return errs
