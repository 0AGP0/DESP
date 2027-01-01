#!/usr/bin/env python3
"""L6 — Takvim + yaşayan dünya (§13.8).

Ürün:
- Gerçek takvim (Europe/Istanbul): mevsim, hafta sonu, tatil, hava.
- LLM taslak yazar (filtresiz konu; dördüncü duvar yok). Host editördür:
  konu kilidi, haftalık/günlük ayrımı, hava tutarlılığı, tekrar ve sayısal tavan.
- Ritim: günlük gazete / Pazartesi büyük olay. Sabit EVENT_TAGS / arketip olay listesi yok.
"""
from __future__ import annotations

import hashlib
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent
if str(_DIR) not in sys.path:
    sys.path.insert(0, str(_DIR))
import repetition_model as rpm  # noqa: E402

# Yaşam dokunuş eksenleri (hikâye değil — denge sözlüğü)
AXIS_KEYS = (
    "mood",
    "social",
    "rest",
    "spend",
    "work",
    "outdoor",
    "prices",
    "market",
    "net",
)

DAILY_BIAS_DAYS = 1
WEEKLY_BIAS_DAYS = 7  # ISO haftası: Pazartesi olay, Pazar hâlâ aynı hafta

# Sabit ay-gün tatilleri (her yıl)
FIXED_HOLIDAYS = {
    (1, 1): "Yılbaşı",
    (4, 23): "Ulusal Egemenlik ve Çocuk Bayramı",
    (5, 1): "Emek ve Dayanışma Günü",
    (5, 19): "Atatürk'ü Anma, Gençlik ve Spor Bayramı",
    (8, 30): "Zafer Bayramı",
    (10, 29): "Cumhuriyet Bayramı",
}

BAYRAM_WINDOWS: tuple[tuple[int, int, int, int, str], ...] = (
    (2026, 3, 20, 3, "Ramazan Bayramı"),
    (2026, 5, 27, 4, "Kurban Bayramı"),
    (2027, 3, 9, 3, "Ramazan Bayramı"),
    (2027, 5, 16, 4, "Kurban Bayramı"),
    (2028, 2, 26, 3, "Ramazan Bayramı"),
    (2028, 5, 5, 4, "Kurban Bayramı"),
    (2029, 2, 14, 3, "Ramazan Bayramı"),
    (2029, 4, 24, 4, "Kurban Bayramı"),
    (2030, 2, 4, 3, "Ramazan Bayramı"),
    (2030, 4, 13, 4, "Kurban Bayramı"),
)

SEASON_BY_MONTH = {
    12: "kış", 1: "kış", 2: "kış",
    3: "ilkbahar", 4: "ilkbahar", 5: "ilkbahar",
    6: "yaz", 7: "yaz", 8: "yaz",
    9: "sonbahar", 10: "sonbahar", 11: "sonbahar",
}

SEASON_CATALOG_TAG = {
    "kış": "kış / sıcak içecek / yün",
    "ilkbahar": "bahar / hafif açık hava / çiçek",
    "yaz": "yaz / serinletici / açık hava",
    "sonbahar": "sonbahar / sıcak içecek / kitap",
}

NEWS_SYSTEM = """Yaşayan bir şehir için gündem/mahalle haberi yaz. Konu serbest — soft sansür yok.
Suç, ekonomi baskısı, skandal, grev, nefret, şiddet haberi, dijital drama serbest.
Yalnız açık cinsel/mahrem betimleme yazma (örtük kalabilir). Wellness klişesi yok.

Kurallar:
- Metinde asla "kurgusal", "hayali", "simülasyon", "oyun" kelimeleri geçmesin (dördüncü duvar).
- tier=daily → küçük günlük gazete (yerel/şehir/dijital gündem).
- tier=weekly → daha büyük haftalık olay; şehirde herkes hisseder.
- headline ≤80 karakter, body ≤220 karakter, Türkçe.
- Günlük gazete haftalık olayın kopyası değildir. Haftalık kart büyük olayı taşır; günlük gazete başka bir mahalle/şehir haberi yazar.
- Açık haftalık olay varsa günlük gazete onunla çelişmesin: bitmiş gibi yazma, tersine çevirme, aynı olayı yeniden anlatma. Kriz sürerken "sona erdi" veya "anlaşmaya varıldı" yazma.
- recent_headlines ve banned_topics içindeki konuyu tekrar etme. Aynı konu yeni cümleyle de yeni haber sayılmaz.
- Hava takvimdeki haliyle kalsın; kar yokken kar, kar varken güneşli deme.
- axes: habere uygun yaşam dokunuşu öner (yoksa boş {} gönder).
  Anahtarlar: mood (-8..8 tam sayı), social/rest/spend/work/outdoor (0..0.2 float),
  prices (bool), market ("bull"|"bear"|null), net (bool).
- Yalnızca JSON döndür.

Çıktı:
{"headline":str,"body":str,"axes":object}
"""

NEWS_SYSTEM_OPEN = (
    NEWS_SYSTEM
    .replace('Kriz sürerken "sona erdi" veya "anlaşmaya varıldı" yazma.\n', "\n")
    .replace("- recent_headlines ve banned_topics içindeki konuyu tekrar etme. Aynı konu yeni cümleyle de yeni haber sayılmaz.",
             "- recent_headlines içindeki olayları yeniden yazma. Aynı kurum ya da yer başka bir olayda geçebilir.")
    .replace("- Hava takvimdeki haliyle kalsın; kar yokken kar, kar varken güneşli deme.",
             "- Havadan söz edersen takvimdeki havaya uy.")
    .replace("  Anahtarlar: mood (-8..8 tam sayı), social/rest/spend/work/outdoor (0..0.2 float),\n"
             '  prices (bool), market ("bull"|"bear"|null), net (bool).',
             '  Anahtarlar: mood (-8..8 tam sayı). Yalnız tier=weekly için ayrıca: prices (fiyatlar artarsa true), '
             'market ("bull"|"bear"|null), net (internet kesintisi varsa true).')
)

# Eski tag → eksen (migrate / test köprüsü)
_LEGACY_TAG_AXES: dict[str, dict[str, Any]] = {
    "piyasa_yukselis": {"mood": 4, "market": "bull"},
    "piyasa_dusus": {"mood": -5, "market": "bear"},
    "enflasyon_sicrama": {"mood": -6, "prices": True},
    "cevrimici_kesinti": {"mood": -4, "net": True},
    "festival": {"mood": 8, "social": 0.1},
    "hava_uyarisi": {"mood": -3, "rest": 0.08, "outdoor": -0.05},
    "dijital_moda": {"mood": 3, "spend": 0.05},
}


def _rng(seed: str) -> random.Random:
    h = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(h)


def parse_day(day: str) -> date:
    return date.fromisoformat(day)


def season_of(d: date) -> str:
    return SEASON_BY_MONTH[d.month]


def is_weekend(d: date) -> bool:
    return d.weekday() >= 5


def iso_week_key(day: str) -> str:
    d = parse_day(day)
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def holiday_name(d: date) -> str | None:
    fixed = FIXED_HOLIDAYS.get((d.month, d.day))
    if fixed:
        return fixed
    for y, m, day0, length, name in BAYRAM_WINDOWS:
        if d.year != y:
            continue
        start = date(y, m, day0)
        if start <= d < start + timedelta(days=length):
            return name
    return None


WEATHER_BY_SEASON: dict[str, tuple[tuple[str, int], ...]] = {
    "kış": (("kar", -1), ("bulutlu", 4), ("yağmur", 6), ("açık", 8)),
    "ilkbahar": (("yağmur", 12), ("bulutlu", 15), ("açık", 18), ("rüzgarlı", 14)),
    "yaz": (("açık", 28), ("sıcak", 32), ("bulutlu", 26), ("yağmur", 23)),
    "sonbahar": (("yağmur", 14), ("bulutlu", 16), ("açık", 18), ("rüzgarlı", 13)),
}


def weather_for_day(day: str, season: str | None = None) -> dict[str, Any]:
    d = parse_day(day)
    seas = season or season_of(d)
    opts = WEATHER_BY_SEASON.get(seas) or WEATHER_BY_SEASON["ilkbahar"]
    rng = _rng(f"weather|{day}")
    cond, base = rng.choice(opts)
    temp = int(base) + rng.randint(-3, 3)
    label = f"{cond[0].upper()}{cond[1:]} · {temp}°C"
    return {
        "condition": cond,
        "temp_c": temp,
        "season": seas,
        "label": label,
    }


def day_context(day: str) -> dict[str, Any]:
    d = parse_day(day)
    season = season_of(d)
    hol = holiday_name(d)
    weekend = is_weekend(d)
    weather = weather_for_day(day, season)
    return {
        "day": day,
        "weekday": d.weekday(),
        "weekday_name": ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")[d.weekday()],
        "season": season,
        "weekend": weekend,
        "holiday": hol,
        "is_off": weekend or hol is not None,
        "catalog_tag": SEASON_CATALOG_TAG.get(season, ""),
        "weather": weather,
    }


def weight_bias_for_day(ctx: dict, night_shift: bool = False) -> dict[str, float]:
    bias = {"work": 0.0, "social": 0.0, "rest": 0.0}
    if ctx.get("is_off") and not night_shift:
        bias["work"] = -0.18
        bias["social"] = 0.16
        bias["rest"] = 0.08
    if ctx.get("holiday"):
        bias["social"] += 0.05
        bias["rest"] += 0.05
    if ctx.get("season") == "kış":
        bias["rest"] += 0.04
    return bias


def winter_mood_penalty(ctx: dict, resilience: float) -> float:
    if ctx.get("season") != "kış":
        return 0.0
    frag = 1.0 - max(0.0, min(1.0, resilience))
    return round(6.0 * frag, 2)


def empty_calendar_state() -> dict[str, Any]:
    return {
        "daily_bulletin": None,
        "weekly_event": None,
        "active_event": None,  # weekly alias (eski okuyucular)
        "last_weekly_week": None,
        "news": [],
        "inflation_shock": 0.0,
        "inflation_shock_days": 0,
        "outage": False,
        "outage_days": 0,
        "sim_day": None,
        "today": None,
        # legacy alanlar (okunur, yazılmaz)
        "last_event_day": None,
        "next_event_due": None,
    }


def ensure_calendar(raw: dict | None) -> dict[str, Any]:
    c = empty_calendar_state()
    if isinstance(raw, dict):
        c.update({k: raw[k] for k in c.keys() if k in raw})
        if not isinstance(c.get("news"), list):
            c["news"] = []
        # Eski active_event → weekly
        if c.get("weekly_event") is None and isinstance(raw.get("active_event"), dict):
            c["weekly_event"] = dict(raw["active_event"])
            if not c["weekly_event"].get("tier"):
                c["weekly_event"]["tier"] = "weekly"
        if c.get("weekly_event") and not c.get("last_weekly_week"):
            d0 = (c["weekly_event"] or {}).get("day")
            if d0:
                try:
                    c["last_weekly_week"] = iso_week_key(str(d0))
                except Exception:
                    pass
    c["active_event"] = c.get("weekly_event")
    return c


def open_bulletin_slot(day: str, tier: str) -> dict[str, Any]:
    """Host boş slot — hikâye ve eksen LLM'den (K10)."""
    return {
        "day": day,
        "tier": tier,
        "headline": "",
        "body": "",
        "effects": {},
        "axes": {},
        "news_pending": True,
    }


def should_spawn_weekly(cal: dict, day: str) -> bool:
    """Pazartesi ve bu ISO hafta için henüz weekly yok."""
    try:
        d = parse_day(day)
    except Exception:
        return False
    if d.weekday() != 0:
        return False
    return cal.get("last_weekly_week") != iso_week_key(day)


def _fclamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _iclamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(v)))


def clamp_axes(tier: str, raw: dict | None) -> dict[str, Any]:
    """LLM eksen önerisini host tavanına sıkıştır → effects bag."""
    raw = raw if isinstance(raw, dict) else {}
    weekly = tier == "weekly"
    mood_lo, mood_hi = (-8, 8) if weekly else (-4, 4)
    bias_cap = 0.15 if weekly else 0.06

    effects: dict[str, Any] = {}
    try:
        mood = _iclamp(int(float(raw.get("mood", 0) or 0)), mood_lo, mood_hi)
    except (TypeError, ValueError):
        mood = 0

    for key in ("social", "rest", "spend", "work"):
        try:
            v = _fclamp(float(raw.get(key, 0) or 0), -bias_cap, bias_cap)
        except (TypeError, ValueError):
            v = 0.0
        if abs(v) >= 0.01:
            effects[f"{key}_bias"] = round(v, 4)

    try:
        outdoor = _fclamp(float(raw.get("outdoor", 0) or 0), -bias_cap, bias_cap)
    except (TypeError, ValueError):
        outdoor = 0.0
    if outdoor <= -0.02:
        effects["rest_bias"] = round(
            max(effects.get("rest_bias", 0.0), abs(outdoor) * 0.8), 4
        )
    elif outdoor >= 0.02:
        effects["social_bias"] = round(
            max(effects.get("social_bias", 0.0), outdoor * 0.6), 4
        )

    if weekly and raw.get("prices") in (True, 1, "1", "true", "True"):
        effects["inflation_shock"] = 0.022
        effects["shock_days"] = 10

    if weekly:
        m = raw.get("market")
        if m in ("bull", "bear"):
            effects["market_force"] = m
            effects["market_boost"] = 0.012 if m == "bull" else -0.012

    if weekly and raw.get("net") in (True, 1, "1", "true", "True"):
        effects["outage_days"] = 2

    if mood != 0:
        label = "dünya gündemi" if mood >= 0 else "dünya baskısı"
        effects["thought"] = ("world_news", label, mood)
    elif not effects:
        effects["thought"] = ("world_news", "dünyada bir şeyler oluyor", 0)

    return effects


def legacy_tag_to_axes(tag: str) -> dict[str, Any]:
    return dict(_LEGACY_TAG_AXES.get(tag) or {})


def event_effects(tag: str) -> dict[str, Any]:
    """Eski API köprüsü — tag → clamp(weekly)."""
    return clamp_axes("weekly", legacy_tag_to_axes(tag))


# Geriye dönük isim
EVENT_BIAS_DAYS = WEEKLY_BIAS_DAYS
EVENT_TAGS = tuple(_LEGACY_TAG_AXES.keys())


def _bias_from_effects(effects: dict | None) -> dict[str, float]:
    out = {"social": 0.0, "rest": 0.0, "spend": 0.0}
    if not isinstance(effects, dict):
        return out
    src = effects.get("bias") if isinstance(effects.get("bias"), dict) else effects
    for key in out:
        try:
            out[key] = float(src.get(f"{key}_bias", src.get(key, 0.0)) or 0.0)
        except (TypeError, ValueError):
            pass
    return out


def _age_ok(event_day: str, day: str, window: int) -> bool:
    try:
        age = (parse_day(day) - parse_day(str(event_day))).days
    except Exception:
        return False
    return 0 <= age < window


def active_event_bias(cal: dict | None, day: str = "") -> dict[str, float]:
    """Weekly + daily bias birleşimi (social/rest/spend)."""
    out = {"social": 0.0, "rest": 0.0, "spend": 0.0}
    if not isinstance(cal, dict):
        return out

    def _add(ev: dict | None, window: int) -> None:
        if not isinstance(ev, dict):
            return
        # summary_for_prompt sadeleştirilmiş biçim: bias doğrudan
        if isinstance(ev.get("bias"), dict) and not ev.get("effects"):
            src = ev["bias"]
            if day and ev.get("day") and not _age_ok(str(ev["day"]), day, window):
                return
            for k in out:
                out[k] += float(src.get(k, 0.0) or 0.0)
            return
        if day and ev.get("day") and not _age_ok(str(ev["day"]), day, window):
            return
        b = _bias_from_effects(ev.get("effects") if isinstance(ev.get("effects"), dict) else ev)
        for k in out:
            out[k] += b[k]

    # summary şekli: active_event = weekly özeti
    weekly = cal.get("weekly_event")
    if weekly is None and isinstance(cal.get("active_event"), dict):
        weekly = cal["active_event"]
    _add(weekly if isinstance(weekly, dict) else None, WEEKLY_BIAS_DAYS)
    daily = cal.get("daily_bulletin")
    _add(daily if isinstance(daily, dict) else None, DAILY_BIAS_DAYS)
    return {k: round(v, 4) for k, v in out.items()}


def live_touch_chips(effects: dict | None, cal: dict | None = None) -> list[str]:
    """Kart etiketleri canlı şok/kesinti durumunu yansıtır; slot üzerindeki eski bayrak yetmez."""
    chips = touch_chips(effects)
    state = cal if isinstance(cal, dict) else {}
    if not float(state.get("inflation_shock") or 0):
        chips = [c for c in chips if c != "Fiyatlar sert"]
    if not state.get("outage"):
        chips = [c for c in chips if c != "Bağlantı zor"]
    return chips[:4]


def public_world_slot(slot: dict | None, cal: dict | None = None) -> dict | None:
    """API kopyası: metin aynı kalır, etiketler canlı takvimden hesaplanır."""
    if not isinstance(slot, dict):
        return None
    out = dict(slot)
    out["chips"] = live_touch_chips(
        slot.get("effects") if isinstance(slot.get("effects"), dict) else {},
        cal,
    )
    return out


def touch_chips(effects: dict | None) -> list[str]:
    """UI için kısa Türkçe dokunuş etiketleri."""
    if not isinstance(effects, dict):
        return []
    chips: list[str] = []
    th = effects.get("thought")
    if isinstance(th, (list, tuple)) and len(th) >= 3 and int(th[2]) != 0:
        chips.append("Moral +" if int(th[2]) > 0 else "Moral −")
    if float(effects.get("social_bias") or 0) >= 0.02:
        chips.append("Sosyal hava")
    if float(effects.get("rest_bias") or 0) >= 0.02:
        chips.append("Evde kalma")
    if float(effects.get("spend_bias") or 0) >= 0.02:
        chips.append("Harcama isteği")
    if float(effects.get("work_bias") or 0) <= -0.02:
        chips.append("İş yavaş")
    elif float(effects.get("work_bias") or 0) >= 0.02:
        chips.append("İş temposu")
    if effects.get("inflation_shock"):
        chips.append("Fiyatlar sert")
    if effects.get("market_force") == "bull":
        chips.append("Piyasa yükseliş")
    elif effects.get("market_force") == "bear":
        chips.append("Piyasa düşüş")
    if effects.get("outage_days"):
        chips.append("Bağlantı zor")
    return chips[:4]


_WEEKLY_ONGOING = re.compile(
    r"grev|kriz|direniş|direnis|kepenk|uzlaşamad|uzlasamad|anlaşamad|anlasamad",
    re.IGNORECASE,
)
_WEEKLY_ENDED = re.compile(
    r"sona erdi|anlaşmaya var|anlasmaya var|tatlı son|tatli son|tam kapasite|geri getirdi",
    re.IGNORECASE,
)


def news_contradicts_open_weekly(headline: str, body: str, weekly: dict | None) -> bool:
    """Açık haftalık kriz sürerken günlük gazete olayı bitmiş yazamaz."""
    if not isinstance(weekly, dict):
        return False
    weekly_text = f"{weekly.get('headline') or ''} {weekly.get('body') or ''}"
    daily_text = f"{headline or ''} {body or ''}"
    weekly_ongoing = bool(_WEEKLY_ONGOING.search(weekly_text)) and not bool(_WEEKLY_ENDED.search(weekly_text))
    daily_ended = bool(_WEEKLY_ENDED.search(daily_text))
    return weekly_ongoing and daily_ended


def headline_repeats(headline: str, recent: list) -> bool:
    """Aynı günlük başlık yeniden yayımlanmasın."""
    want = " ".join(str(headline or "").lower().split())
    if not want:
        return False
    for row in recent or []:
        if not isinstance(row, dict):
            continue
        got = " ".join(str(row.get("headline") or "").lower().split())
        if got and got == want:
            return True
    return False


NEWS_STORY_SIM = 0.78


def news_repeats_story(headline: str, body: str, recent: list) -> bool:
    """Aynı olayın birkaç kelimesi değişmiş hali yeni haber sayılmaz."""
    if headline_repeats(headline, recent):
        return True
    blob = f"{headline or ''} {body or ''}".strip()
    if not blob:
        return False
    for row in recent or []:
        if not isinstance(row, dict):
            continue
        other = f"{row.get('headline') or ''} {row.get('body') or ''}".strip()
        if other and rpm.ngram_similarity(blob, other) >= NEWS_STORY_SIM:
            return True
    return False


_NEWS_STOP = frozenset({
    "acaba", "açık", "açıldı", "açılmaz", "açmadı", "açılmadı", "aldı", "almak",
    "altı", "altında", "ancak", "arasında", "ardından", "artık", "başladı",
    "belirtti", "bile", "birçok", "birkaç", "bitti", "boş", "bugün", "bulutlu",
    "buna", "bunu", "daha", "dedi", "değil", "diye", "dolayı", "emin", "etti",
    "fakat", "gece", "geldi", "gibi", "gitti", "göre", "günlerdir", "hala",
    "hâlâ", "hafta", "haftanın", "hava", "havaya", "iken", "için", "ile",
    "kadar", "kaldı", "kalan", "karşı", "kendi", "kent", "kısa", "mahalle",
    "mahallenin", "oldu", "olarak", "oluştu", "oluşturdu", "önce", "önünde",
    "rağmen", "saat", "sabah", "sabahı", "sonra", "söyledi", "sürdü", "süren",
    "sürüyor", "şehir", "tamamen", "taraf", "taraflar", "taze", "üzere",
    "üzerinde", "üzerindeki", "yağmur", "yağışına", "yaptı", "yerine", "yine",
    "yoksa", "zaman", "zamanda", "istanbul", "istanbullular", "gidenler",
    "işe", "semt", "sokak", "sokakta", "sokaklara", "cadde", "yeni", "eski",
    "uzun", "bir", "bu", "şu", "ve", "ile", "şok",
})


def _fold_tr(text: str) -> str:
    return (
        str(text or "")
        .replace("İ", "i")
        .replace("I", "ı")
        .replace("Ş", "ş")
        .replace("Ğ", "ğ")
        .replace("Ü", "ü")
        .replace("Ö", "ö")
        .replace("Ç", "ç")
        .lower()
    )


def news_topic_tokens(text: str) -> set[str]:
    """Haberdeki ayırt edici konu kökleri. Simit / simitçi aynı konu sayılır."""
    folded = _fold_tr(text)
    words = re.findall(r"[0-9a-zçğıöşüâîû]+", folded)
    out: set[str] = set()
    for word in words:
        if word in _NEWS_STOP or len(word) < 4:
            continue
        out.add(word)
        if len(word) >= 6:
            stem = word[:5]
            if stem not in _NEWS_STOP:
                out.add(stem)
    return out


_NEWS_VERB = re.compile(
    r"(dı|di|du|dü|tı|ti|tu|tü|mış|miş|muş|müş|yor|acak|ecek)$"
)


def news_story_topics(headline: str, body: str = "") -> set[str]:
    """Konu kimliği: çekimli fiil ve kısa bağlaç değil, en az beş harflik kök."""
    folded = _fold_tr(f"{headline or ''} {body or ''}")
    words = re.findall(r"[0-9a-zçğıöşüâîû]+", folded)
    out: set[str] = set()
    for word in words:
        if word in _NEWS_STOP or len(word) < 4 or _NEWS_VERB.search(word):
            continue
        if len(word) >= 5:
            out.add(word)
        if len(word) >= 6:
            stem = word[:5]
            if stem not in _NEWS_STOP and len(stem) >= 5:
                out.add(stem)
    return out


def _token_overlap(left: set[str], right: set[str]) -> set[str]:
    hits: set[str] = set()
    for a in left:
        for b in right:
            if a == b or (len(a) >= 5 and len(b) >= 5 and (a in b or b in a)):
                hits.add(a if len(a) <= len(b) else b)
                break
    return hits


def news_repeats_topic(headline: str, body: str, recent: list) -> bool:
    """Aynı konu dün geçtiyse veya pencerede iki haberde duruyorsa kilitlenir."""
    cand = news_story_topics(headline, body)
    if not cand:
        return False
    key_hits: dict[str, int] = {}
    yesterday_overlap = False
    rows = [r for r in (recent or []) if isinstance(r, dict)]
    for i, row in enumerate(rows):
        other = news_story_topics(str(row.get("headline") or ""), str(row.get("body") or ""))
        overlap = _token_overlap(cand, other)
        if not overlap:
            continue
        for key in overlap:
            key_hits[key] = key_hits.get(key, 0) + 1
        if i == len(rows) - 1:
            yesterday_overlap = True
    return yesterday_overlap or any(n >= 2 for n in key_hits.values())


def banned_news_topics(recent: list, weekly: dict | None = None) -> list[str]:
    counts: dict[str, int] = {}
    for row in recent or []:
        if not isinstance(row, dict):
            continue
        for tok in news_story_topics(str(row.get("headline") or ""), str(row.get("body") or "")):
            counts[tok] = counts.get(tok, 0) + 1
    banned = {tok for tok, n in counts.items() if n >= 2}
    if isinstance(weekly, dict):
        banned |= news_story_topics(str(weekly.get("headline") or ""), str(weekly.get("body") or ""))
    return sorted(banned)


def daily_echoes_weekly(headline: str, body: str, weekly: dict | None) -> bool:
    """Günlük gazete açık haftalık olayın konusunu yeniden anlatamaz."""
    if not isinstance(weekly, dict):
        return False
    if weekly.get("news_pending") or not (weekly.get("headline") or weekly.get("body")):
        return False
    cand = news_story_topics(headline, body)
    # Haftalık olayın kimliği başlıktadır; gövde ayrıntısı günlük başka haberi kilitlemez.
    other = news_story_topics(str(weekly.get("headline") or ""))
    if not other:
        other = news_story_topics("", str(weekly.get("body") or ""))
    return bool(_token_overlap(cand, other))


_WEATHER_CLAIMS = (
    ("kar", re.compile(r"\bkar\b|karlı|kar yağ", re.IGNORECASE)),
    ("yağmur", re.compile(r"yağmur|sağanak", re.IGNORECASE)),
    ("açık", re.compile(r"güneşli|güneş aç", re.IGNORECASE)),
)


def news_contradicts_weather(headline: str, body: str, weather: dict | None) -> bool:
    """Haber takvimdeki havayı tersine çeviremez."""
    if not isinstance(weather, dict):
        return False
    cond = str(weather.get("condition") or "").strip().lower()
    text = f"{headline or ''} {body or ''}"
    claimed = [name for name, rx in _WEATHER_CLAIMS if rx.search(text)]
    if not claimed:
        return False
    if "kar" in claimed and cond != "kar":
        return True
    if "açık" in claimed and cond in ("kar", "yağmur"):
        return True
    return False


_IDLE_CHIPS = frozenset({"Sosyal hava", "Evde kalma", "Harcama isteği", "İş yavaş", "İş temposu"})


def real_chips(chips: list | None) -> list[str]:
    """Yalnız dünyada gerçekten karşılığı olan etiketler."""
    return [c for c in chips or [] if c not in _IDLE_CHIPS]


def public_world_slot_open(slot: dict | None, cal: dict | None = None) -> dict | None:
    out = public_world_slot(slot, cal)
    if out is not None:
        fx = {k: v for k, v in (slot.get("effects") or {}).items() if not str(k).endswith("_bias")}
        out["chips"] = live_touch_chips(fx, cal)
    return out


_SNOW_RE = re.compile(
    r"\bkar (?:yag\w*|firtina\w*|kalinlig\w*|ortu\w*|altinda|kutle\w*|temizle\w*|kureme|nedeniyle|yuzunden|sebebiyle|"
    r"hayati|yollar\w*|sehir\w*|kent\w*|bastir\w*|basla\w*|etkili|tuttu|eridi)"
    r"|\b(?:yogun|siddetli|lapa lapa|ilk|sulu|kuvvetli|beklenen) kar\b"
    r"|\bkarla (?:kapl|ortu|mucadele)\w*|\bkarin (?:altinda|kalinlig)\w*|\btipu\b|\bkardan adam\w*"
    r"|\bkarli (?:hava|yol|sokak|cadde|dag|tepe|zemin|sabah|gece|kis)\w*"
)
_SUN_RE = re.compile(r"\bgunesli\b|\bgunes acti\b")
_COMMON_NEWS = ("beled", "mahal", "sehir", "kent", "ilce", "sakin", "vatan", "insan", "yetki", "acikl", "duyur",
                "bugun", "hafta", "basla", "devam", "sonra", "neden", "ilgil", "boyun", "birco", "herke")


def _news_fold(text: str) -> str:
    import content_tone as ct
    return ct.fold_tr(text)


def _news_keys(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"\w+", _news_fold(text))
            if len(w) >= 4 and not w.startswith(_COMMON_NEWS) and not re.search(r"(di|ti|du|tu|yor|mis|mus)$", w)}


def _same_story(a: str, b: str) -> bool:
    ka, kb = _news_keys(a), _news_keys(b)
    both = ka & kb
    return len(both) >= 2 and len(both) / max(1, min(len(ka), len(kb))) >= 0.6


NEWS_PROBLEM_TR = {
    "weather_mismatch": "Önceki haber bugünün havasıyla çelişti. Havadan söz etmeden yaz.",
    "repeated_headline": "Önceki haber son haberlerden birini tekrarladı. Başka bir olay yaz.",
    "echoes_weekly": "Önceki haber haftalık olayı yeniden anlattı. Başka bir günlük olay yaz.",
}


def news_problem(headline: str, body: str, recent: list, weekly: dict | None, weather: dict | None) -> str | None:
    """Gevşek denetim: açık hava çelişkisi ve aynı olayın yeniden yazılması."""
    cond = str((weather or {}).get("condition") or "").strip().lower()
    text = _news_fold(f"{headline} . {body}")
    if cond and cond != "kar" and _SNOW_RE.search(text):
        return "weather_mismatch"
    if cond in ("kar", "yağmur") and _SUN_RE.search(text):
        return "weather_mismatch"
    if news_repeats_story(headline, body, recent):
        return "repeated_headline"
    rows = [r for r in recent or [] if isinstance(r, dict)]
    if any(_same_story(headline, str(r.get("headline") or "")) for r in rows[-5:]):
        return "repeated_headline"
    if isinstance(weekly, dict) and _same_story(headline, str(weekly.get("headline") or "")):
        return "echoes_weekly"
    return None


def parse_llm_news(obj: dict) -> dict[str, Any] | None:
    """headline/body zorunlu; axes isteğe bağlı."""
    if not isinstance(obj, dict):
        return None
    headline = str(obj.get("headline", "")).strip()[:80]
    body = str(obj.get("body", "")).strip()[:220]
    if not headline or not body:
        return None
    axes = obj.get("axes") if isinstance(obj.get("axes"), dict) else {}
    return {"headline": headline, "body": body, "axes": axes}


def summary_for_prompt(cal: dict | None, day: str = "") -> dict[str, Any]:
    c = ensure_calendar(cal)
    ctx = day_context(day) if day else {}
    weekly = c.get("weekly_event") if isinstance(c.get("weekly_event"), dict) else None
    daily = c.get("daily_bulletin") if isinstance(c.get("daily_bulletin"), dict) else None
    latest = (c.get("news") or [])[-1] if c.get("news") else None

    def _brief(ev: dict | None, window: int) -> dict | None:
        if not isinstance(ev, dict):
            return None
        bias = active_event_bias(
            {"weekly_event": ev if ev.get("tier") == "weekly" else None,
             "daily_bulletin": ev if ev.get("tier") == "daily" else None,
             "active_event": ev if ev.get("tier") != "daily" else None},
            day,
        ) if day else _bias_from_effects(ev.get("effects"))
        # Yeniden hesap: tek olay
        if day and ev.get("day"):
            if not _age_ok(str(ev["day"]), day, window):
                bias = {"social": 0.0, "rest": 0.0, "spend": 0.0}
            else:
                bias = _bias_from_effects(ev.get("effects"))
        return {
            "tier": ev.get("tier"),
            "headline": ev.get("headline"),
            "day": ev.get("day"),
            "bias": {k: v for k, v in bias.items() if v},
            "chips": touch_chips(ev.get("effects")),
        }

    weekly_brief = _brief(weekly, WEEKLY_BIAS_DAYS)
    daily_brief = _brief(daily, DAILY_BIAS_DAYS)
    return {
        "calendar": ctx,
        "weekly_event": weekly_brief,
        "daily_bulletin": daily_brief,
        "active_event": weekly_brief,  # eski alan
        "latest_news": (
            {
                "headline": latest.get("headline"),
                "body": latest.get("body"),
                "tier": latest.get("tier"),
            }
            if isinstance(latest, dict)
            else None
        ),
        "outage": bool(c.get("outage")),
        "inflation_shock": float(c.get("inflation_shock") or 0.0),
    }


# --- Eski isimler (import kırılmasın; davranış emekli) ---

def schedule_next_event(cal: dict, day: str) -> None:
    """Emekli no-op (weekly Pazartesi)."""
    cal["next_event_due"] = None


def should_spawn_event(cal: dict, day: str) -> bool:
    return should_spawn_weekly(cal, day)


def pick_event_tag(day: str, season: str, market_regime: str) -> str:
    """Emekli — LLM karar verir; test köprüsü rastgele legacy tag."""
    rng = _rng(f"{day}|legacy_tag")
    return rng.choice(list(EVENT_TAGS))
