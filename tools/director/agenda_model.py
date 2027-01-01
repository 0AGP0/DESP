#!/usr/bin/env python3
"""Ajanda blok sözleşmesi: activity, block_id, presence, catalog brief/role.

Tek gerçek kaynak hub; tüketiciler serbest intent yerine activity okur.
"""
from __future__ import annotations

from typing import Any

import out_places as outp

ACTIVITIES = frozenset({
    "work", "meal", "bath", "social", "leisure", "out", "sleep", "nap",
})

# Tek SSOT: gelir / needs / DM activity_mode aynı intent kümesi
WORK_INTENTS = frozenset({
    "work", "work_desk", "study", "focus", "ders", "office", "chore",
    "is", "calisma",  # LLM Türkçe intent
})


def is_work_intent(intent: str | None) -> bool:
    s = str(intent or "").strip().lower()
    return s in WORK_INTENTS or s.startswith("work")

MEAL_ATOMS = frozenset({"ye_masa", "atistir"})
MEAL_INTENTS = frozenset({
    "meal", "kahvalti", "oglen", "oglen_yemegi", "aksam", "aksam_yemegi", "yemek",
})
BATH_ATOMS = frozenset({
    "tuvalet", "yika", "dus", "dis_fircala", "cilt_bakim", "tirnak_kes", "lavabo_temizle",
})
SLEEP_ATOMS = frozenset({"uyu"})
NAP_ATOMS = frozenset({"kestir"})
WORK_ATOMS = frozenset({"pc_surf", "mail", "ders"})
SOCIAL_ATOMS = frozenset({
    "tel_chat", "scroll", "yatakta_tel", "bilmece", "ortak_oyku",
})

# Serbest LLM intent → kapalı activity
_INTENT_ACTIVITY: dict[str, str] = {
    "sleep": "sleep",
    "nap": "nap",
    "kestir": "nap",
    "meal": "meal",
    "kahvalti": "meal",
    "oglen": "meal",
    "oglen_yemegi": "meal",
    "aksam": "meal",
    "aksam_yemegi": "meal",
    "yemek": "meal",
    "bath": "bath",
    "banyo": "bath",
    "bakim": "bath",
    "hygiene": "bath",
    "out": "out",
    "work": "work",
    "is": "work",
    "calisma": "work",
    "office": "work",
    "study": "work",
    "ders": "work",
    "focus": "work",
    "work_desk": "work",
    "chore": "work",
    "social": "social",
    "chat": "social",
    "fun": "leisure",
    "leisure": "leisure",
    "hobby": "leisure",
    "hobi": "leisure",
}


def is_meal_block(block: dict | None) -> bool:
    """Öğün SSOT (catalog yok): intent veya ye_masa/atistir atomu.

    needs / meal_soon / session aynı kümeyi kullanır; catalog Eat tod'u
    yalnızca activity_of zenginleştirmesinde kalır.
    """
    if not isinstance(block, dict):
        return False
    intent = str(block.get("intent") or "").strip().lower()
    if intent in MEAL_INTENTS:
        return True
    atoms = block.get("atoms") if isinstance(block.get("atoms"), list) else []
    return bool(MEAL_ATOMS & {str(a) for a in atoms if a})


def block_id_for(day: str, agent_id: str, start_min: int) -> str:
    return f"{day}:{agent_id}:{int(start_min)}"


def infer_activity(block: dict, catalog: dict[str, dict] | None = None) -> str:
    """Host: atom + place + intent → kapalı activity."""
    if outp.is_out_block(block):
        return "out"
    atoms = [str(a) for a in (block.get("atoms") or []) if a]
    intent = str(block.get("intent") or "").strip().lower()
    atom_set = set(atoms)

    if SLEEP_ATOMS & atom_set or intent == "sleep":
        return "sleep"
    if NAP_ATOMS & atom_set or intent in ("nap", "kestir"):
        return "nap"
    if is_meal_block({"intent": intent, "atoms": atoms}):
        return "meal"
    if (atom_set and atom_set.issubset(BATH_ATOMS)) or intent in ("bath", "banyo", "bakim", "hygiene"):
        return "bath"
    if intent in _INTENT_ACTIVITY:
        act = _INTENT_ACTIVITY[intent]
        if act in ACTIVITIES:
            return act
    if WORK_ATOMS & atom_set:
        return "work"
    if SOCIAL_ATOMS & atom_set:
        return "social"
    # Catalog tod ipucu
    if catalog:
        tods = {str((catalog.get(a) or {}).get("tod") or "") for a in atoms}
        if "Work" in tods:
            return "work"
        if "Social" in tods:
            return "social"
        if "Eat" in tods:
            return "meal"
        if "Hygiene" in tods:
            return "bath"
        if "Sleep" in tods:
            return "sleep"
        if "Fun" in tods:
            return "leisure"
    return "leisure"


def enrich_block(
    block: dict,
    day: str,
    agent_id: str,
    catalog: dict[str, dict] | None = None,
) -> dict:
    """normalize sonrası: activity + block_id + primary_atom yazar (mevcutu korur)."""
    b = dict(block)
    start = b.get("start_min")
    if isinstance(start, (int, float)):
        b["block_id"] = b.get("block_id") or block_id_for(day, agent_id, int(start))
    act = b.get("activity")
    if act not in ACTIVITIES:
        b["activity"] = infer_activity(b, catalog)
    atoms = [str(a) for a in (b.get("atoms") or []) if a]
    if atoms and catalog:
        brief = brief_atom_ids(catalog)
        primaries = [a for a in atoms if a not in brief]
        accents = [a for a in atoms if a in brief]
        # Birden fazla primary korunur (pc_surf+ders budanmaz); brief accent sonda.
        if primaries:
            ordered = primaries + [a for a in accents if a not in primaries]
        else:
            ordered = atoms
        b["primary_atom"] = ordered[0]
        b["accent_atoms"] = [a for a in ordered[1:] if a in brief]
        b["atoms"] = ordered[:5]
    elif atoms:
        b["primary_atom"] = atoms[0]
        b["accent_atoms"] = []
    return b


def enrich_agenda(agenda: dict, catalog: dict[str, dict] | None = None) -> dict:
    day = str(agenda.get("day") or "")
    agent_id = str(agenda.get("agent_id") or "")
    blocks = []
    for b in agenda.get("blocks") or []:
        if isinstance(b, dict):
            blocks.append(enrich_block(b, day, agent_id, catalog))
    out = dict(agenda)
    out["blocks"] = blocks
    return out


def brief_atom_ids(catalog: dict[str, dict]) -> frozenset[str]:
    """role=accent veya max_block_min set → kısa atom."""
    ids: set[str] = set()
    for aid, row in catalog.items():
        role = str(row.get("role") or "").lower()
        if role == "accent":
            ids.add(aid)
            continue
        mb = row.get("max_block_min")
        if isinstance(mb, int) and mb <= 30:
            ids.add(aid)
    return frozenset(ids)


def atom_max_block_min(row: dict, default: int | None = None) -> int | None:
    mb = row.get("max_block_min")
    if isinstance(mb, int):
        return mb
    if str(row.get("role") or "").lower() == "accent":
        return 30
    return default


def block_at_minute(agenda: dict | None, minute: int) -> dict | None:
    if not agenda:
        return None
    for b in agenda.get("blocks") or []:
        try:
            s = int(b.get("start_min", -1))
            d = int(b.get("dur_min", 0))
        except (TypeError, ValueError):
            continue
        if s <= minute < s + d:
            return b
    return None


def resolve_presence(agenda: dict | None, minute: int) -> dict[str, Any]:
    """Tek presence çözümleyici: {presence, away_place}."""
    b = block_at_minute(agenda, minute)
    if b and outp.is_out_block(b):
        place = outp.place_of_block(b) or b.get("place")
        return {"presence": "away", "away_place": place or None}
    return {"presence": "home", "away_place": None}


def activity_of(block: dict | None, catalog: dict[str, dict] | None = None) -> str:
    if not block:
        return "leisure"
    act = block.get("activity")
    if act in ACTIVITIES:
        return str(act)
    return infer_activity(block, catalog)


# ---- Yaşam planı: iş ve bilgisayar kararı yapılan işe bakar ----

COMPUTER_ATOMS = frozenset({"pc_surf", "mail", "ders", "pc_is", "urun_incele"})
_WORK_WORDS = (
    "mesai", "calis", "work", "job", "gorev", "proje", "toplanti",
    "vardiya", "ofis", "office", "meslek", "rapor", "odak", "focus", "study",
)
_WORK_TOKENS = frozenset({"is", "isi", "isim", "isler", "ise", "isleri", "islerim"})
_NOT_WORK_WORDS = (
    "hobi", "hobby", "eglence", "gezin", "surf", "leisure", "dinlen", "mola",
    "oyun", "ev_is", "temizlik", "is_ara", "is_sonra", "is_cikis", "isten",
    "spor", "egzersiz", "bos_zaman", "keyif",
)
_NOT_WORK_TOKENS = frozenset({"fun", "rest", "bos", "ara"})
_WORK_NOTE_WORDS = (
    "mesai", "işe başl", "işe otur", "işe koyul", "işimi", "işlerimi", "işinin", "işine",
    "işime", "işe dön", "işe devam", "iş baş", "iş dosya", "iş rapor", "iş proje",
    "çalışmaya", "çalışıyor", "çalışacağ", "müşteri", "patron",
    "rapor hazırl", "raporu", "toplantı", "vardiya", "görevlerimi", "görevlerini",
)


def is_computer_block(block: dict | None) -> bool:
    if not isinstance(block, dict) or outp.is_out_block(block):
        return False
    return bool(COMPUTER_ATOMS & {str(a).lower() for a in (block.get("atoms") or [])})


PHONE_ATOMS = frozenset({"scroll", "yatakta_tel", "tel_chat"})
# İşaret konmasa da gezinme içeriği yazılan işler.
BROWSE_ATOMS = frozenset({"pc_surf", "urun_incele", "scroll", "yatakta_tel"})


def _atoms(block: dict) -> set[str]:
    return {str(a).lower() for a in (block.get("atoms") or [])}


def surf_allowed(block: dict | None) -> bool:
    """Gezinme içeriği bilgisayarda veya telefonda yapılan işe bağlanır."""
    if not isinstance(block, dict) or block.get("ai") != "surf" or outp.is_out_block(block):
        return False
    return bool((COMPUTER_ATOMS | PHONE_ATOMS) & _atoms(block))


def is_browse_block(block: dict) -> bool:
    """Karakterin internette gezindiği blok."""
    if outp.is_out_block(block) or activity_of(block) in ("sleep", "nap", "meal", "bath", "out"):
        return False
    return bool(BROWSE_ATOMS & _atoms(block))


def surf_channel(block: dict) -> str:
    return "pc" if is_computer_block(block) else "phone"


def life_activity(block: dict, catalog: dict[str, dict] | None = None) -> str:
    """Yaşam planı bloğunun etkinliği. İş kararı niyet, atom ve nota birlikte bakar."""
    base = infer_activity(block, catalog)
    if base in ("sleep", "nap", "meal", "bath", "out"):
        return base
    intent = str(block.get("intent") or "").strip().lower()
    atoms = {str(a).lower() for a in (block.get("atoms") or [])}
    tokens = set(intent.split("_"))
    if is_work_intent(intent):
        return "work"
    at_desk = bool((WORK_ATOMS | {"pc_is"}) & atoms)
    not_work = any(w in intent for w in _NOT_WORK_WORDS) or bool(tokens & _NOT_WORK_TOKENS)
    if not_work:
        if base == "work":
            return "social" if (SOCIAL_ATOMS & atoms) else "leisure"
        return base
    named = bool(tokens & _WORK_TOKENS) or any(w in intent for w in _WORK_WORDS)
    if named and (at_desk or "mesai" in intent or "vardiya" in intent):
        return "work"
    if base == "work":
        note = str(block.get("note") or "").casefold()
        if "mail" in atoms or "pc_is" in atoms or any(w in note for w in _WORK_NOTE_WORDS):
            return "work"
        return "leisure"
    return base


def is_work_block(block: dict | None, agenda: dict | None = None) -> bool:
    """Ücret ve enerji için iş bloğu. Yaşam planında etkinlik, eski planda niyet."""
    if not isinstance(block, dict):
        return False
    if isinstance(agenda, dict) and agenda.get("life"):
        return activity_of(block) == "work"
    return is_work_intent(block.get("intent"))
