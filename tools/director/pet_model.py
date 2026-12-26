#!/usr/bin/env python3
"""L7 — Evcil yaşam döngüsü + uyum (§13.10).

Ölçek: 1 oyun yaşı = AGE_DAYS_PER_YEAR (30) gerçek gün.
Tür ömürleri (oyun yılı): kedi 15, köpek 13, tavşan 9, balık 4.
Aşamalar: yavru / yetişkin / yaşlı; yaşa bağlı veteriner; doğal ölüm; yas ≥5 gün.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import age_model as agem  # noqa: E402

# Tür kataloğu: fiyat/mama/mood + L7 ömür
PET_CATALOG: dict[str, dict[str, Any]] = {
    "kedi": {
        "price": 3500, "daily_food": 60, "mood_bonus": 6,
        "lifespan_years": 15, "vet_base": 80,
        "prefer": {"resilience": 0.55, "orderliness": 0.4, "sociability": 0.35},
    },
    "köpek": {
        "price": 4000, "daily_food": 75, "mood_bonus": 7,
        "lifespan_years": 13, "vet_base": 100,
        "prefer": {"sociability": 0.7, "impulsivity": 0.45, "work_drive": 0.4},
    },
    "tavşan": {
        "price": 2000, "daily_food": 45, "mood_bonus": 5,
        "lifespan_years": 9, "vet_base": 60,
        "prefer": {"orderliness": 0.55, "resilience": 0.45, "spending_drive": 0.3},
    },
    "balık": {
        "price": 1000, "daily_food": 25, "mood_bonus": 4,
        "lifespan_years": 4, "vet_base": 40,
        "prefer": {"orderliness": 0.6, "chronotype": 0.4, "sociability": 0.25},
    },
}

PET_NAMES = ("Pamuk", "Mırnav", "Boncuk", "Limon", "Bulut", "Kömür", "Zeytin", "Pati", "Maviş", "Fındık")
MOURNING_DAYS = 5
STAGE_YAVRU_FRAC = 0.18
STAGE_YASLI_FRAC = 0.32  # ömrün son %32'si yaşlı


def lifespan_days(species: str) -> int:
    years = float(PET_CATALOG.get(species, {}).get("lifespan_years", 10))
    return max(agem.AGE_DAYS_PER_YEAR, int(round(years * agem.AGE_DAYS_PER_YEAR)))


def days_owned(adopted_day: str, day: str) -> int:
    try:
        return max(0, (date.fromisoformat(day) - date.fromisoformat(adopted_day)).days)
    except Exception:
        return 0


def pet_age_years(adopted_day: str, day: str) -> float:
    return days_owned(adopted_day, day) / float(agem.AGE_DAYS_PER_YEAR)


def stage_of(species: str, adopted_day: str, day: str) -> str:
    life = lifespan_days(species)
    owned = days_owned(adopted_day, day)
    if owned < life * STAGE_YAVRU_FRAC:
        return "yavru"
    if owned >= life * (1.0 - STAGE_YASLI_FRAC):
        return "yaşlı"
    return "yetişkin"


def compatibility(species: str, traits: dict[str, float]) -> float:
    """0..1 — kişilik ile tür tercihi örtüşmesi (life axes; prefer map axis adları)."""
    import personality as pers
    axes = pers.life_axes(traits)
    pref = PET_CATALOG.get(species, {}).get("prefer") or {}
    if not pref:
        return 0.5
    score = 0.0
    n = 0
    for k, target in pref.items():
        n += 1
        have = float(axes.get(k, 0.5))
        score += 1.0 - min(1.0, abs(have - float(target)))
    return round(score / max(1, n), 3)


def mood_bonus_scaled(species: str, compat: float, stage: str) -> int:
    base = int(PET_CATALOG.get(species, {}).get("mood_bonus", 5))
    mult = 0.7 + 0.6 * max(0.0, min(1.0, compat))
    if stage == "yavru":
        mult *= 1.1
    elif stage == "yaşlı":
        mult *= 0.85
    return max(1, int(round(base * mult)))


def vet_cost(species: str, stage: str, day_inflated_fn=None) -> int:
    base = int(PET_CATALOG.get(species, {}).get("vet_base", 60))
    if stage == "yavru":
        raw = int(round(base * 0.6))
    elif stage == "yaşlı":
        raw = int(round(base * 1.8))
    else:
        raw = base
    if day_inflated_fn is not None:
        return int(day_inflated_fn(raw))
    return raw


def should_charge_vet(adopted_day: str, day: str, last_vet_day: str | None, stage: str) -> bool:
    """Yetişkin: ~60 günde bir; yaşlı: ~25; yavru: ~40."""
    owned = days_owned(adopted_day, day)
    if owned < 10:
        return False
    gap = {"yavru": 40, "yetişkin": 60, "yaşlı": 25}.get(stage, 60)
    if not last_vet_day:
        return owned >= gap
    return days_owned(last_vet_day, day) >= gap


def natural_death_chance(species: str, adopted_day: str, day: str) -> float:
    """Ömür sonuna yaklaşınca artan günlük risk (0..~0.08)."""
    life = lifespan_days(species)
    owned = days_owned(adopted_day, day)
    if owned < life * 0.55:
        return 0.0
    # ömrün %55'inden sonra ramp
    t = (owned - life * 0.55) / max(1.0, life * 0.45)
    return min(0.08, 0.002 + 0.06 * (t ** 2))


def mourning_active(ag: dict, day: str) -> bool:
    until = ag.get("pet_mourning_until")
    if not until:
        return False
    try:
        return date.fromisoformat(day) < date.fromisoformat(str(until))
    except Exception:
        return False


def mourning_until(death_day: str) -> str:
    return (date.fromisoformat(death_day) + timedelta(days=MOURNING_DAYS)).isoformat()


def normalize_pet(raw: dict | None, day: str = "") -> dict | None:
    if not isinstance(raw, dict) or not raw.get("alive", True):
        return None if not isinstance(raw, dict) else raw
    pet = dict(raw)
    species = str(pet.get("species") or "").strip()
    adopted = str(pet.get("adopted_day") or day or "")
    d = day or adopted
    pet.setdefault("species", species)
    pet.setdefault("name", "Pati")
    pet.setdefault("hunger", 85)
    pet.setdefault("affection", 75)
    pet.setdefault("neglect_days", 0)
    pet.setdefault("alive", True)
    pet.setdefault("joy_days", 0.0)
    pet.setdefault("last_vet_day", None)
    pet.setdefault("compat", 0.5)
    if adopted and d:
        pet["age_years"] = round(pet_age_years(adopted, d), 2)
        pet["stage"] = stage_of(species, adopted, d)
        pet["lifespan_years"] = float(PET_CATALOG.get(species, {}).get("lifespan_years", 10))
    return pet


def food_word(species: str) -> str:
    """Balık ve tavşan mama yemez; günlük satırı türe uyar."""
    if str(species or "").strip() in ("balık", "tavşan"):
        return "Yem"
    return "Mama"


def food_note(name: str, species: str) -> str:
    """Ekonomi satırı: kedi maması, balık yemi."""
    who = str(name or "").strip() or "Evcil"
    if food_word(species) == "Yem":
        return f"{who} yemi"
    return f"{who} maması"


_SPECIES_PATTERNS: dict[str, tuple[str, ...]] = {
    "kedi": (r"kedi(?:si|sin[aei]|sinden|sinde|yi|ye|nin|nde|nden|ler(?:i|in|e)?|m(?:i|e|in)?|n(?:i|e|in)?)?", r"cats?", r"kittens?"),
    "köpek": (r"köpe[kğ](?:i|im(?:i|e|in)?|in(?:i|e)?|e|ler(?:i|in|e)?|te|ten)?", r"kope[kg](?:i|im|in|e|ler)?", r"dogs?", r"pupp(?:y|ies)"),
    "balık": (r"balı[kğ](?:ı|ım(?:ı|a|ın)?|ın(?:ı|a)?|a|lar(?:ı|ın|a)?|ta|tan)?", r"bali[kg](?:i|im|in|a|lar)?", r"fish(?:es)?"),
    "tavşan": (r"tavşan(?:ı|ım(?:ı|a|ın)?|ın(?:ı|a)?|a|lar(?:ı|ın|a)?|da|dan)?", r"tavsan(?:i|im|in|a|lar)?", r"rabbits?", r"bunn(?:y|ies)"),
}


def living_pet(pet) -> dict | None:
    if not isinstance(pet, dict) or not pet.get("alive", True):
        return None
    if not str(pet.get("species") or "").strip():
        return None
    return pet


def text_invents_pet(text: str, pet) -> bool:
    """Evcil türünü başka hayvana çevirmek veya yanlış yem sözcüğü kullanmak."""
    p = living_pet(pet)
    if not p:
        return False
    t = str(text or "").lower()
    if not t:
        return False
    species = str(p.get("species") or "").strip()
    for other, pats in _SPECIES_PATTERNS.items():
        if other == species:
            continue
        if any(re.search(rf"(^|[^a-zçğıöşü])(?:{pat})([^a-zçğıöşü]|$)", t) for pat in pats):
            return True
    if food_word(species) == "Yem" and re.search(r"(^|[^a-zçğıöşü])mama", t):
        return True
    return False


def talk_invents_pet(
    text: str,
    own_pet=None,
    peer_pets: list | None = None,
    recent_texts: list | None = None,
) -> bool:
    if text_invents_pet(text, own_pet):
        return True
    blob_recent = " ".join(str(x or "") for x in (recent_texts or [])).lower()
    current = str(text or "").lower()
    for pet in peer_pets or []:
        p = living_pet(pet)
        if not p:
            continue
        name = str(p.get("name") or "").strip().lower()
        owner_raw = str(p.get("owner_name") or "").strip().lower()
        owner_first = owner_raw.split()[0] if owner_raw else ""
        named = bool(name) and (name in current or name in blob_recent)
        owner_mentioned = bool(owner_first) and (owner_first in current or owner_first in blob_recent)
        if (named or owner_mentioned) and text_invents_pet(text, p):
            return True
    return False


def prompt_label(pet) -> str | None:
    """Sohbet ve özette ad ile tür birlikte görünsün."""
    if not pet:
        return None
    if isinstance(pet, str):
        return pet.strip() or None
    if not isinstance(pet, dict):
        return None
    name = str(pet.get("name") or "").strip()
    species = str(pet.get("species") or "").strip()
    if name and species:
        return f"{name} ({species})"
    return name or species or None


def summary_for_prompt(pet: dict | None, day: str = "") -> dict | None:
    p = normalize_pet(pet, day)
    if not p or not p.get("alive", True):
        return None
    return {
        "name": p.get("name"),
        "species": p.get("species"),
        "stage": p.get("stage"),
        "age_years": p.get("age_years"),
        "hunger": p.get("hunger"),
        "affection": p.get("affection"),
        "compat": p.get("compat"),
    }
