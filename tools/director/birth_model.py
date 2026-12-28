#!/usr/bin/env python3
"""Doğum: LLM kişi yazısı. Host yaş/uyku/eksen sıkıştırır. K10: üretim yoksa pending."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import personality as pers  # noqa: E402
import run_director as rd  # noqa: E402

AGE_RANGE = (20, 44)
REBIRTH_AGE_RANGE = (20, 26)
SLEEP_NEED_RANGE = (390, 480)
PORTRAIT_MIN = 8
PORTRAIT_MAX = 400
PASSION_MAX = 4
VALUES_MAX = 6

SYSTEM_PROMPT = """Sen DESP için bir yetişkin kişi yazarsın. Türkçe yaz.
Kapalı kişilik listesi, arketip kodu veya IPIP skoru kullanma.
Yalnız JSON nesnesi döndür:
{
  "portrait": "2-4 cümle kişi yazısı",
  "values_text": ["kısa değer cümlesi", "..."],
  "passions": ["serbest tutku adı", "..."],
  "age": 29,
  "sleep_need_min": 430,
  "axes": {
    "orderliness": 0.0-1.0,
    "sociability": 0.0-1.0,
    "impulsivity": 0.0-1.0,
    "risk_tolerance": 0.0-1.0,
    "spending_drive": 0.0-1.0,
    "work_drive": 0.0-1.0,
    "resilience": 0.0-1.0,
    "chronotype": 0.0-1.0
  }
}
Kurallar: yaş 20-44 (yeniden doğumda 20-26); uyku ihtiyacı 390-480 dakika;
1-4 tutku; 1-6 değer cümlesi; gerçek marka yok; evden yaşayan bir yetişkin."""


def _clamp_int(v: Any, lo: int, hi: int) -> int | None:
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return max(lo, min(hi, n))


def _clamp_axis(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(max(0.0, min(1.0, x)), 3)


def _clean_texts(raw: Any, *, max_n: int, max_len: int) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        s = " ".join(str(item or "").split())
        if not s:
            continue
        out.append(s[:max_len])
        if len(out) >= max_n:
            break
    return out


def parse_birth(obj: Any, *, rebirth: bool = False) -> dict | None:
    if not isinstance(obj, dict):
        return None
    portrait = " ".join(str(obj.get("portrait") or "").split())
    if len(portrait) < PORTRAIT_MIN:
        return None
    portrait = portrait[:PORTRAIT_MAX]
    axes_in = obj.get("axes") if isinstance(obj.get("axes"), dict) else {}
    axes: dict[str, float] = {}
    for key in pers.LIFE_AXIS_KEYS:
        val = _clamp_axis(axes_in.get(key))
        if val is None:
            return None
        axes[key] = val
    lo, hi = REBIRTH_AGE_RANGE if rebirth else AGE_RANGE
    age = _clamp_int(obj.get("age"), lo, hi)
    sleep = _clamp_int(obj.get("sleep_need_min"), SLEEP_NEED_RANGE[0], SLEEP_NEED_RANGE[1])
    if age is None or sleep is None:
        return None
    passions = _clean_texts(obj.get("passions"), max_n=PASSION_MAX, max_len=40)
    values_text = _clean_texts(obj.get("values_text"), max_n=VALUES_MAX, max_len=80)
    if not passions or not values_text:
        return None
    return {
        "portrait": portrait,
        "values_text": values_text,
        "passions": passions,
        "age": age,
        "sleep_need_min": sleep,
        "axes": axes,
    }


def pending_result(reason: str = "llm_unavailable") -> dict:
    return {"status": "pending", "reason": reason}


def generate_birth(
    client: Any,
    *,
    name: str,
    agent_id: str,
    rebirth: bool = False,
) -> dict:
    if client is None:
        return pending_result("no_client")
    band = "20-26" if rebirth else "20-44"
    user = json.dumps(
        {
            "name": name,
            "agent_id": agent_id,
            "rebirth": bool(rebirth),
            "age_band": band,
            "sleep_need_min_band": list(SLEEP_NEED_RANGE),
        },
        ensure_ascii=False,
    )
    try:
        raw = rd.llm_complete(client, SYSTEM_PROMPT, user, category="birth")
        obj = rd.parse_json_object(raw)
    except Exception:
        return pending_result("llm_failed")
    person = parse_birth(obj, rebirth=rebirth)
    if person is None:
        return pending_result("invalid_birth")
    return {"status": "born", "person": person}


def character_from_person(agent_id: str, name: str, person: dict) -> dict:
    axes = dict(person["axes"])
    traits = pers.normalize_traits(axes)
    portrait = str(person["portrait"])
    blurb = portrait.split(".")[0].strip()
    if blurb:
        blurb = blurb + "."
    else:
        blurb = portrait[:120]
    return {
        "agent_id": agent_id,
        "name": name,
        "birth_status": "born",
        "portrait": portrait,
        "blurb": blurb[:200],
        "archetype": pers.derive_label(axes),
        "traits": traits,
        "axes": axes,
        "values": {},
        "values_text": list(person["values_text"]),
        "passions": list(person["passions"]),
        "age": int(person["age"]),
        "sleep_need_min": int(person["sleep_need_min"]),
        "digest": "",
    }


def pending_character(agent_id: str, name: str) -> dict:
    return {
        "agent_id": agent_id,
        "name": name,
        "birth_status": "pending",
        "portrait": "",
        "blurb": "",
        "archetype": "",
        "traits": {},
        "axes": {},
        "values": {},
        "values_text": [],
        "passions": [],
        "age": None,
        "sleep_need_min": None,
        "digest": "",
    }
