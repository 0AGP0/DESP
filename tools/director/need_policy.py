#!/usr/bin/env python3
"""İhtiyaç politikası SSOT — watch / harm / veto.

Yüksek = iyi. Tüketiciler sabit sayı yazmaz; `band` / eşikler buradan okunur.
Sayılar başlangıçtır (S1 ayarlanır).
"""
from __future__ import annotations

NEED_KEYS = ("hunger", "energy", "hygiene", "bladder", "fun", "social")

# İzleyici (web uyarı / çubuk). Eski NEED_BANDS.
WATCH_BAD = 35
WATCH_WARN = 50
WATCH = {"bad": WATCH_BAD, "warn": WATCH_WARN}

# Gün faturası. Mesane hastalığa girmez.
HARM = {
    "hunger": 30,
    "energy": 30,
    "hygiene": 25,
    "fun": 30,
    "social": 30,
}

# Anlık kesici — yalnız hunger / bladder.
VETO = {
    "hunger": 22,
    "bladder": 25,
}
VETO_CLEAR_ABOVE = 40

ALERT_LABELS = (
    ("hunger", "Tokluk"),
    ("energy", "Enerji"),
    ("hygiene", "Temizlik"),
    ("bladder", "Mesane"),
    ("fun", "Eğlence"),
    ("social", "Sosyal"),
)

# Harm altında bu kadar saat → gün faturası (eski gece yarısı anlık bayrak yerine).
HARM_HOURS_BILL = 2.0
MEAL_SOON_MIN = 30

# Beden kesici süreleri (dakika). world_sim sabit yazmaz.
HARD_INTERRUPT_MIN = 12
SLEEP_BLADDER_RESOLVE_MIN = 18
# since yokken kritik boşluk → süreyi geriye al (hemen çözülebilir)
CRITICAL_NEED = 10

# Lived DM → needs (gönderen + alıcı). Ajanda tel_chat rate ayrı; çift şişirmeyi
# günlük tavan keser. Ton: warm/neutral bağ kurar; cold/hurt temas ama zayıf/acı.
DM_SOCIAL_BY_TONE = {
    "warm": {"social": 8, "fun": 2},
    "neutral": {"social": 5, "fun": 1},
    "cold": {"social": 3, "fun": 0},
    "hurt": {"social": 2, "fun": -1},
}
DM_SOCIAL_RECIPIENT_SCALE = 0.75
DM_SOCIAL_DAY_CAP = 45  # ajan başına günlük social puan (yalnız DM credit)


def watch_tone(value: int | float) -> str:
    """UI: kotu / warn / iyi."""
    v = int(value or 0)
    if v < WATCH_BAD:
        return "bad"
    if v < WATCH_WARN:
        return "warn"
    return "ok"


def is_harm(key: str, value: int | float) -> bool:
    th = HARM.get(key)
    if th is None:
        return False
    return float(value) < float(th)


def is_veto(key: str, value: int | float) -> bool:
    th = VETO.get(key)
    if th is None:
        return False
    return float(value) <= float(th)


def band(key: str, value: int | float) -> str:
    """veto | harm | watch_bad | watch_warn | ok."""
    v = float(value or 0)
    if is_veto(key, v):
        return "veto"
    if is_harm(key, v):
        return "harm"
    if v < WATCH_BAD:
        return "watch_bad"
    if v < WATCH_WARN:
        return "watch_warn"
    return "ok"


def harm_minutes(
    start: float,
    rate_per_min: float,
    delta_min: int | float,
    threshold: float,
) -> float:
    """Lineer dilimde harm eşiğinin altında geçirilen dakika.

    Yüksek=iyi: değer < threshold → harm. Rate pozitif = iyileşme, negatif = düşüş.
    """
    d = float(delta_min)
    if d <= 0:
        return 0.0
    s = float(start)
    r = float(rate_per_min)
    th = float(threshold)
    end = s + r * d

    below_s = s < th
    below_e = end < th
    if below_s and below_e:
        return d
    if (not below_s) and (not below_e):
        return 0.0
    if abs(r) < 1e-12:
        return d if below_s else 0.0
    # Eşiği çaprazlama anı
    t_cross = (th - s) / r
    t_cross = max(0.0, min(d, t_cross))
    if below_s and not below_e:
        # Harm'dan çıkış
        return t_cross
    # Harm'a giriş
    return d - t_cross


def empty_need_day(day: str = "") -> dict:
    keys = {}
    for k in NEED_KEYS:
        keys[k] = {"min": 100, "harm_hours": 0.0, "veto_n": 0}
    return {"day": day, "needs": keys}


def summarize_need_day(
    day: str,
    need_min: dict | None,
    neglect_min: dict | None,
    veto_n: dict | None,
) -> dict:
    out = empty_need_day(day)
    nm = need_min or {}
    ng = neglect_min or {}
    vn = veto_n or {}
    for k in NEED_KEYS:
        row = out["needs"][k]
        if k in nm:
            row["min"] = int(nm[k])
        row["harm_hours"] = round(float(ng.get(k, 0) or 0) / 60.0, 2)
        row["veto_n"] = int(vn.get(k, 0) or 0)
    return out
