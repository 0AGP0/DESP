#!/usr/bin/env python3
"""L3 — Hayali meslek ve kariyer (§13.5).

Ürün kararları (3 Ara 2026):
- Mekanikler host'ta sabit; unvan/kurum/alan LLM kurgusu (K10: yoksa sahte meslek uydurulmaz).
- Kademe ücretleri: 400, 500, 625, 750, 900 (mevcut 400–700 bandı + üst açılım).
- Vardiya: gündüz ×1.0, gece ×1.15, esnek ×0.95.
- XP eşikleri (saat): 60 / 180 / 400 / 800 → kademe 1..5.
- 14 gün üst üste verim < 0.65 → işten çıkarma; 2 gün sonra yeniden üretim denenebilir.
- Emeklilik maaşı: varsa son kademe ücreti × 4 sa × %50; yoksa age_model stub.
- Offline/pending: meslek yokken eski ajanda geliri devam eder (bootstrap); `unemployed` iken iş geliri yok.
"""
from __future__ import annotations

from typing import Any

import personality as pers  # noqa: E402

TIER_PAY = (400, 500, 625, 750, 900)
XP_THRESHOLDS = (0, 60, 180, 400, 800)  # index = kademe-1 için minimum XP
SHIFT_MULT = {"gündüz": 1.0, "gece": 1.15, "esnek": 0.95}
VALID_SHIFTS = frozenset(SHIFT_MULT)
PERF_FIRE_THRESHOLD = 0.65
PERF_FIRE_DAYS = 14
UNEMPLOYED_REHIRE_DAYS = 2
MAX_TIER = 5
VALID_TONES = frozenset({"ordinary", "quirky", "absurd"})

CAREER_SYSTEM = """Evden çalışan bir karakter için kişiliğine uyan bir meslek ve kurum oluştur.

Kurallar:
- Karakter evden çıkmaz; işi internet/ev bilgisayarı/telefon üzerinden yapılır.
- Meslek, verilen descriptors ve career_bias.role_bias ile açıklanabilir olsun; rastgele süs değil.
- tone_allowed=ordinary → günümüz home-office meslekleri tercih (çeviri, destek, muhasebe yardımcı, içerik düzenleme, uzaktan müşteri yazışması, veri denetimi, tasarım, eğitim…). Absürt unvan zorunlu değil; özgün kurum adı yeter.
- tone_allowed=quirky → alan veya kurum biraz niş/tuhaflaşabilir; yine evden/internet.
- tone_allowed=absurd → yalnız bu izin varken unvan/alan belirgin absürt olabilir; yine evden.
- shift yalnız career_bias.allowed_shifts içinden seç.
- Düşük çalışma azmi (role_bias'ta hafif tempo) → “zirve/yıldız/kaçınılmaz” dili yok.
- Gerçek şirket/marka kopyalama; distopya/gözetim cehennemi varsayılanı yok.
- avoid listesindeki title/employer/field değerlerini tekrarlama.
- tier_names tam 5 basamak (junior → zirve), Türkçe, kısa.
- description: mesleğin ne olduğu ve gün içinde ne yaptığı, 1–2 sade cümle (max 190 karakter).
- fit_reason: kişilik → bu iş, max 120 karakter, Türkçe.
- Metinde ASLA "kurgusal", "hayali", "simülasyon", "oyun", "yapay" kullanma.
- Yalnızca JSON döndür.

Çıktı:
{"title":str,"employer":str,"field":str,"description":str,"shift":"gündüz|gece|esnek",
 "tier_names":[str,str,str,str,str],"skill_name":str,"fit_reason":str}
"""

CAREER_REVIEW_SYSTEM = """Sen DESP karakterisin. Doğum gününde işini gözden geçiriyorsun.
Yalnızca JSON: {"decision":"kal"|"alan_degistir","reason":str}
alan_degistir = alanı bırakıp yeni meslek arayışına girmek (kademe 1 düşer, sonra yeni üretim).
"""


def empty_career() -> dict[str, Any]:
    return {
        "status": "none",          # none|pending|employed|unemployed|retired
        "title": "",
        "employer": "",
        "field": "",
        "description": "",
        "shift": "gündüz",
        "tier_names": [],
        "skill_name": "",
        "fit_reason": "",
        "tier": 1,
        "xp": 0.0,
        "low_perf_days": 0,
        "unemployed_days": 0,
        "last_perf": 1.0,
        "pending_reason": "",
    }


def career_personality_bias(raw_traits: dict | None) -> dict[str, Any]:
    """Kişilik → meslek üretim bias'ı (tone, vardiya, rol eğilimi)."""
    # Tone sayacı life axes üzerinde (30 facet'te herkes absurd olmasın)
    t = pers.life_axes(raw_traits)
    axis_keys = [k for k in pers.LIFE_AXIS_KEYS if k != "chronotype"]
    extremes = sum(1 for k in axis_keys if abs(t[k] - 0.5) >= 0.30)
    chaos = (t["impulsivity"] + t["risk_tolerance"]) / 2.0
    if extremes >= 4 or (extremes >= 3 and chaos >= 0.65):
        tone = "absurd"
    elif extremes >= 2:
        tone = "quirky"
    else:
        tone = "ordinary"

    chrono = t["chronotype"]
    if chrono >= 0.65:
        allowed_shifts = ["gece", "esnek"]
    elif chrono <= 0.35:
        allowed_shifts = ["gündüz", "esnek"]
    else:
        allowed_shifts = ["gündüz", "gece", "esnek"]

    role_bias: list[str] = []
    if t["sociability"] >= 0.65:
        role_bias.append("insan ve iletişim odaklı uzaktan iş")
    elif t["sociability"] <= 0.35:
        role_bias.append("yalnız ve derin odak isteyen iş")
    if t["orderliness"] >= 0.65:
        role_bias.append("süreç, kalite veya operasyon düzeni")
    elif t["orderliness"] <= 0.35:
        role_bias.append("esnek ve yaratıcı tempo")
    if t["work_drive"] <= 0.35:
        role_bias.append("hafif tempo; zirve/yıldız dili yok")
    elif t["work_drive"] >= 0.65:
        role_bias.append("çalışkan ve ilerleme odaklı")
    if t["risk_tolerance"] >= 0.65 and t["impulsivity"] >= 0.60:
        role_bias.append("spekülatif veya değişken alan izni")

    return {
        "tone_allowed": tone,
        "allowed_shifts": allowed_shifts,
        "role_bias": role_bias,
        "descriptors": pers.describe_traits(raw_traits),
        "extremes": extremes,
    }


def normalize_career(raw: dict | None) -> dict[str, Any]:
    c = empty_career()
    if not isinstance(raw, dict):
        return c
    c.update({k: raw[k] for k in c.keys() if k in raw})
    if c["status"] not in ("none", "pending", "employed", "unemployed", "retired"):
        c["status"] = "none"
    if c["shift"] not in VALID_SHIFTS:
        c["shift"] = "gündüz"
    c["tier"] = int(max(1, min(MAX_TIER, int(c.get("tier") or 1))))
    c["xp"] = float(max(0.0, c.get("xp") or 0.0))
    c["fit_reason"] = str(c.get("fit_reason") or "")[:120]
    names = c.get("tier_names") or []
    if not isinstance(names, list):
        names = []
    c["tier_names"] = [str(x)[:40] for x in names[:5]]
    while len(c["tier_names"]) < 5:
        c["tier_names"].append(f"Kademe {len(c['tier_names'])+1}")
    return c


def parse_llm_career(
    obj: dict,
    avoid: list[dict] | None = None,
    allowed_shifts: list[str] | frozenset[str] | None = None,
) -> dict[str, Any] | None:
    """LLM çıktısını doğrular; geçersizse None (K10)."""
    if not isinstance(obj, dict):
        return None
    title = str(obj.get("title", "")).strip()[:60]
    employer = str(obj.get("employer", "")).strip()[:60]
    field = str(obj.get("field", "")).strip()[:40]
    desc = str(obj.get("description", "")).strip()[:200]
    shift = str(obj.get("shift", "")).strip().lower()
    skill = str(obj.get("skill_name", "")).strip()[:40]
    fit = str(obj.get("fit_reason", "")).strip()[:120]
    names = obj.get("tier_names")
    if not title or not employer or not field:
        return None
    if shift not in VALID_SHIFTS:
        return None
    if allowed_shifts is not None and shift not in set(allowed_shifts):
        return None
    if not isinstance(names, list) or len(names) < 5:
        return None
    # avoid: tam aynı title veya employer tekrarı
    for a in avoid or []:
        if title.lower() == str(a.get("title", "")).lower():
            return None
        if employer.lower() == str(a.get("employer", "")).lower() and field.lower() == str(a.get("field", "")).lower():
            return None
    c = empty_career()
    c.update({
        "status": "employed",
        "title": title,
        "employer": employer,
        "field": field,
        "description": desc or title,
        "shift": shift,
        "tier_names": [str(x).strip()[:40] for x in names[:5]],
        "skill_name": skill or field,
        "fit_reason": fit,
        "tier": 1,
        "xp": 0.0,
        "low_perf_days": 0,
        "unemployed_days": 0,
        "last_perf": 1.0,
        "pending_reason": "",
    })
    return c


def tier_from_xp(xp: float) -> int:
    tier = 1
    for i, thr in enumerate(XP_THRESHOLDS):
        if xp >= thr:
            tier = i + 1
    return min(MAX_TIER, tier)


def title_for_tier(career: dict) -> str:
    names = career.get("tier_names") or []
    idx = max(0, min(len(names) - 1, int(career.get("tier", 1)) - 1))
    return names[idx] if names else career.get("title", "")


def hourly_rate(career: dict) -> float:
    tier = int(career.get("tier", 1))
    base = TIER_PAY[max(0, min(MAX_TIER, tier) - 1)]
    return base * SHIFT_MULT.get(career.get("shift", "gündüz"), 1.0)


def performance(illness: float, depression: float, mood: float, sleep_work_mult: float) -> float:
    """0.55..1.05 bandı × uyku kademesi (mevcut world_sim ile uyumlu)."""
    perf = 1.0 - (illness / 250.0) - (depression / 220.0) + ((mood - 60) / 400.0)
    perf = max(0.55, min(1.05, perf))
    return perf * max(0.3, min(1.0, sleep_work_mult))


def apply_work_day(career: dict, hours: float, perf: float) -> dict[str, Any]:
    """Çalışma günü: ücret, XP, olası terfi, düşük verim sayacı. career'ı yerinde günceller."""
    out: dict[str, Any] = {"earned": 0, "promoted": False, "fired": False, "new_title": "", "xp_gain": 0.0}
    if career.get("status") != "employed" or hours <= 0:
        return out
    rate = hourly_rate(career)
    earned = int(round(hours * rate * perf))
    out["earned"] = earned
    xp_gain = hours * perf
    career["xp"] = float(career.get("xp", 0.0)) + xp_gain
    out["xp_gain"] = xp_gain
    career["last_perf"] = perf
    old_tier = int(career.get("tier", 1))
    new_tier = tier_from_xp(career["xp"])
    if new_tier > old_tier:
        career["tier"] = new_tier
        out["promoted"] = True
        out["new_title"] = title_for_tier(career)
    if perf < PERF_FIRE_THRESHOLD:
        career["low_perf_days"] = int(career.get("low_perf_days", 0)) + 1
    else:
        career["low_perf_days"] = 0
    if int(career["low_perf_days"]) >= PERF_FIRE_DAYS:
        career["status"] = "unemployed"
        career["unemployed_days"] = 0
        career["low_perf_days"] = 0
        out["fired"] = True
    return out


def tick_unemployed(career: dict) -> dict[str, Any]:
    """İşsiz gün sayacı; rehire denemesi hazır mı?"""
    if career.get("status") != "unemployed":
        return {"ready_for_rehire": False}
    career["unemployed_days"] = int(career.get("unemployed_days", 0)) + 1
    return {"ready_for_rehire": career["unemployed_days"] >= UNEMPLOYED_REHIRE_DAYS}


def demote_for_field_change(career: dict) -> dict[str, Any]:
    """alan_degistir: kademe 1 düşer, status unemployed (yeni üretim bekler)."""
    career["tier"] = max(1, int(career.get("tier", 1)) - 1)
    # XP'yi yeni kademe tabanına çek
    career["xp"] = float(XP_THRESHOLDS[career["tier"] - 1])
    career["status"] = "unemployed"
    career["unemployed_days"] = UNEMPLOYED_REHIRE_DAYS  # hemen arayabilsin
    career["low_perf_days"] = 0
    return career


def pension_from_career(career: dict | None, work_drive: float, stub_fn) -> int:
    """Emekli maaşı: son günlük ücret × %50; yoksa kademe × 4sa × %50; yoksa stub."""
    c = normalize_career(career)
    last = c.get("last_daily_pay") or c.get("daily_pay") or c.get("last_wage")
    if last is not None:
        try:
            return max(1, int(round(float(last) * 0.5)))
        except (TypeError, ValueError):
            pass
    if c.get("tier_names") or c.get("title") or c.get("status") == "retired":
        tier = int(c.get("tier", 1))
        base = TIER_PAY[max(0, min(MAX_TIER, tier) - 1)]
        return int(round(base * 4.0 * 0.5 * max(0.35, min(1.0, work_drive))))
    return int(stub_fn(work_drive))


def night_shift_sleep_penalty(career: dict | None, chronotype: float) -> float:
    """Erken kronotip + gece vardiyası → uyku verimine ceza (0..0.08)."""
    c = normalize_career(career)
    if c.get("status") != "employed" or c.get("shift") != "gece":
        return 0.0
    # chronotype düşük = sabahçı
    if chronotype >= 0.55:
        return 0.0
    return round(0.08 * (0.55 - chronotype) / 0.55, 3)


def summary_for_prompt(career: dict | None) -> dict[str, Any] | None:
    c = normalize_career(career)
    if c["status"] in ("none", "pending") and not c["title"]:
        return {"status": c["status"]}
    return {
        "status": c["status"],
        "title": c["title"],
        "display_title": title_for_tier(c) if c["status"] == "employed" else c["title"],
        "employer": c["employer"],
        "field": c["field"],
        "shift": c["shift"],
        "tier": c["tier"],
        "skill_name": c["skill_name"],
        "fit_reason": c.get("fit_reason") or "",
        "xp": int(c["xp"]),
    }
