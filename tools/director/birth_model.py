#!/usr/bin/env python3
"""Doğum: LLM kişi yazısı. Host yaş/uyku/eksen sıkıştırır. K10: üretim yoksa pending."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import content_tone as ct  # noqa: E402
import personality as pers  # noqa: E402
import run_director as rd  # noqa: E402

AGE_RANGE = (20, 44)
REBIRTH_AGE_RANGE = (20, 26)
SLEEP_NEED_RANGE = (390, 480)
PORTRAIT_MIN = 8
PORTRAIT_MAX = 400
MANNER_MAX = 400
MAX_OTHERS = 6
# Model tek başına hep içine kapanık kişiler yazıyor. Dünyada en az bulunan eğilim önerilir.
SOCIAL_LEANS = (
    ("dışa dönük: insanlarla kolay kaynaşır, ilk adımı atmaktan çekinmez", 0.65, 1.01),
    ("seçici: herkese açılmaz ama ilgisini çeken kişiye kendisi yazar", 0.4, 0.65),
    ("içe dönük: az kişiyle, yavaş yakınlaşır", -0.01, 0.4),
)
VALUES_MAX = 6

SYSTEM_PROMPT = """Sen DESP için bir yetişkin kişi yazarsın. Türkçe yaz.
Kişinin adı girdideki "name" alanındadır. Başka ad uydurma; portrait ve manner içinde ad kullanma.
Kapalı kişilik listesi, arketip kodu veya IPIP skoru kullanma.
Yalnız JSON nesnesi döndür:
{
  "portrait": "3-4 cümle, en fazla 380 karakter kişi yazısı",
  "manner": "2-3 cümle, en fazla 380 karakter",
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
Gerçek, akılda kalan bir insan yaz. Belirgin bir huyu, sevilen bir yanı ve insani bir kusuru olsun. "En büyük kusuru", "çelişen yanı" gibi kalıplarla yazma; kişiyi doğrudan anlat.
axes değerleri bu kişiye uysun; en az ikisi belirgin biçimde yüksek ya da düşük olsun.
manner: insanlarla arası nasıl, yeni birine nasıl yaklaşır, neye alınır, neye güler ve mesajlaşırken nasıl yazar (uzunluk, yazım, mizah, cevap verme alışkanlığı). Girdideki "social_lean" eğilimi bir öneridir.
Girdide "others" varsa bunlar aynı dünyada yaşayan kişilerdir. Onları taklit etme; huyu, kusuru, neye alınıp neye güldüğü, emoji ve cevap alışkanlığı onlardan farklı olsun. İlgilerin sayısı ve konusu kişiye göre değişsin. Ortak ilgi şart değil. İlgileri kişinin geçmişinden ve günlük yaşamından çıkar. forbidden_interests bu dünyada fazla yaygınlaşmış hobilerdir; bunları alma. axes değerleri yaşayan kişilerin eksenlerine fazla yakın olmasın. Davranışın ve sociability değerin tutarlı olsun.
Kurallar: yaş 20-44 (yeniden doğumda 20-26); uyku ihtiyacı 390-480 dakika;
En az bir tutku; 1-6 değer cümlesi; gerçek marka yok; tek başına yaşayan bir yetişkin."""


def social_lean(key: str, taken: list[float] | None = None) -> str:
    """Dünyada en az temsil edilen sosyal eğilim."""
    vals = [float(v) for v in (taken or []) if isinstance(v, (int, float))]
    counts = [sum(1 for v in vals if lo <= v < hi) for _, lo, hi in SOCIAL_LEANS]
    free = [i for i, n in enumerate(counts) if n == min(counts)]
    h = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
    return SOCIAL_LEANS[free[h % len(free)]][0]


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


def _clean_texts(raw: Any, *, max_n: int | None, max_len: int) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        s = " ".join(str(item or "").split())
        if not s:
            continue
        out.append(s[:max_len])
        if max_n is not None and len(out) >= max_n:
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
    passions = list(dict.fromkeys(_clean_texts(obj.get("passions"), max_n=None, max_len=80)))
    values_text = _clean_texts(obj.get("values_text"), max_n=VALUES_MAX, max_len=80)
    if not passions or not values_text:
        return None
    out = {
        "portrait": portrait,
        "values_text": values_text,
        "passions": passions,
        "age": age,
        "sleep_need_min": sleep,
        "axes": axes,
    }
    manner = obj.get("manner")
    manner = ct.truncate_natural(manner, MANNER_MAX) if isinstance(manner, str) else ""
    if manner and not ct.refuses_chat_content(manner):
        out["manner"] = manner
    return out


def pending_result(reason: str = "llm_unavailable") -> dict:
    return {"status": "pending", "reason": reason}


AXIS_CLOSE = 0.12
AXIS_DISTINCT = 0.15
AXIS_DISTINCT_MIN = 2
INTEREST_CAP = 2
STREET_PHOTO_KEY = "sokak fotoğrafçılığı"
STREET_PHOTO_TRIM = {"desp-cast-01": "Şeyhmus", "desp-cast-03": "Neo", "desp-cast-04": "Zekai Şahin"}
COPIED_INTEREST_TRIM = "2027-01-01"


def interest_key(value: str) -> str:
    text = " ".join(value.casefold().replace("ı", "i").replace("\u0307", "").split())
    if "foto" in text and ("sokak" in text or "cadde" in text):
        return STREET_PHOTO_KEY
    return text


def interest_counts(peer_passions: list[list[str]] | None) -> Counter:
    return Counter(k for group in peer_passions or [] for k in {interest_key(p) for p in group if str(p).strip()})


def interest_limit(peer_count: int) -> int:
    """Küçük grupta iki kişi, büyüdükçe yaklaşık üçte bir."""
    return max(INTEREST_CAP, (peer_count + 2) // 3)


def forbidden_interests(peer_passions: list[list[str]] | None) -> list[str]:
    return [k for k, n in interest_counts(peer_passions).items() if n >= interest_limit(len(peer_passions or []))]


def axes_too_flat(axes: dict | None) -> bool:
    got = pers.life_axes(axes)
    return sum(1 for key in pers.LIFE_AXIS_KEYS if abs(got[key] - 0.5) >= AXIS_DISTINCT) < AXIS_DISTINCT_MIN


def axes_too_close(axes: dict | None, peer_axes: list[dict] | None) -> bool:
    got = pers.life_axes(axes)
    for peer in peer_axes or []:
        if not isinstance(peer, dict) or not peer:
            continue
        other = pers.life_axes(peer)
        mean = sum(abs(got[key] - other[key]) for key in pers.LIFE_AXIS_KEYS) / len(pers.LIFE_AXIS_KEYS)
        if mean < AXIS_CLOSE:
            return True
    return False


def _copied_passions(passions: list[str], forbidden: set[str]) -> list[str]:
    return [p for p in passions if interest_key(p) in forbidden]


def _unique_passions(passions: list[str], forbidden: set[str]) -> list[str]:
    return [p for p in passions if interest_key(p) not in forbidden]


def _axes_rejected(axes: dict | None, peer_axes: list[dict] | None) -> bool:
    return axes_too_flat(axes) or axes_too_close(axes, peer_axes)


def generate_birth(
    client: Any,
    *,
    name: str,
    agent_id: str,
    rebirth: bool = False,
    others: list[str] | None = None,
    taken_sociability: list[float] | None = None,
    peer_passions: list[list[str]] | None = None,
    peer_axes: list[dict] | None = None,
) -> dict:
    if client is None:
        return pending_result("no_client")
    band = "20-26" if rebirth else "20-44"
    payload = {
        "name": name,
        "agent_id": agent_id,
        "rebirth": bool(rebirth),
        "age_band": band,
        "sleep_need_min_band": list(SLEEP_NEED_RANGE),
        "social_lean": social_lean(f"{agent_id}|{name}", taken_sociability),
    }
    seen = [str(o).strip()[:500] for o in (others or []) if str(o or "").strip()]
    if seen:
        payload["others"] = seen[-MAX_OTHERS:]
    forbidden = forbidden_interests(peer_passions)
    payload["forbidden_interests"] = forbidden
    payload["common_interests"] = list(forbidden)
    person = None
    for _attempt in range(2):
        try:
            raw = rd.llm_complete(client, SYSTEM_PROMPT, json.dumps(payload, ensure_ascii=False), category="birth")
            person = parse_birth(rd.parse_json_object(raw), rebirth=rebirth)
        except Exception:
            return pending_result("llm_failed")
        if person is None:
            return pending_result("invalid_birth")
        copied = _copied_passions(person["passions"], set(forbidden))
        if copied:
            payload["tekrar_eden_ilgiler"] = copied
        if _axes_rejected(person["axes"], peer_axes):
            payload["önceki_eksenler"] = person["axes"]
            payload["yeniden_dene"] = "Önceki huylar çok benzer veya belirsizdi. Hikâyeyle tutarlı farklı bir kişilik kur."
        if not copied and not _axes_rejected(person["axes"], peer_axes):
            return {"status": "born", "person": person}
    if person is None:
        return pending_result("invalid_birth")
    unique = _unique_passions(person["passions"], set(forbidden))
    if not unique or _axes_rejected(person["axes"], peer_axes):
        return pending_result("invalid_birth")
    person = dict(person)
    person["passions"] = unique
    return {"status": "born", "person": person}


def _drop_interest(row: dict, key: str) -> bool:
    passions = [p for p in (row.get("passions") or []) if interest_key(str(p)) != key]
    paused = [p for p in (row.get("paused_interests") or []) if interest_key(str(p)) != key]
    sat = row.get("passion_sat") if isinstance(row.get("passion_sat"), dict) else None
    changed = passions != list(row.get("passions") or []) or paused != list(row.get("paused_interests") or [])
    if sat is not None:
        kept_sat = {name: val for name, val in sat.items() if interest_key(str(name)) != key}
        if kept_sat != sat:
            row["passion_sat"] = kept_sat
            changed = True
    if passions != list(row.get("passions") or []):
        row["passions"] = passions
    if "paused_interests" in row and paused != list(row.get("paused_interests") or []):
        row["paused_interests"] = paused
    return changed


def trim_copied_street_photo(cast: list[dict], world: Any) -> bool:
    """Tek sefer: sokak fotoğrafçılığı yalnız onaylı iki kişide kalır."""
    data = getattr(world, "data", None)
    if isinstance(data, dict) and data.get("copied_interest_trim") == COPIED_INTEREST_TRIM:
        return False
    living = [row for row in cast if row.get("life_started") and str(row.get("name") or "").strip()]
    holders = [row for row in living if any(interest_key(str(p)) == STREET_PHOTO_KEY for p in (row.get("passions") or []))]
    changed = False
    if len(holders) > INTEREST_CAP:
        for row in holders:
            if STREET_PHOTO_TRIM.get(row.get("agent_id")) != row.get("name"):
                continue
            leftover = [p for p in (row.get("passions") or []) if interest_key(str(p)) != STREET_PHOTO_KEY]
            if not leftover:
                continue
            if _drop_interest(row, STREET_PHOTO_KEY):
                changed = True
            aid = row.get("agent_id")
            agents = data.get("agents") if isinstance(data, dict) else None
            ag = agents.get(aid) if isinstance(agents, dict) else None
            if isinstance(ag, dict) and _drop_interest(ag, STREET_PHOTO_KEY):
                changed = True
    if isinstance(data, dict):
        data["copied_interest_trim"] = COPIED_INTEREST_TRIM
    return changed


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
        **({"manner": person["manner"]} if person.get("manner") else {}),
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
