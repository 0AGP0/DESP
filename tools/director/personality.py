#!/usr/bin/env python3
"""M3 Kişilik — hayat eksenleri (formül) ve eski IPIP torbası (uyum).

Yeni doğum SSOT: axes + portrait. Hayat formülleri life_axes() okur.
Eski kayıtlar 30 facet torbasından blend edilir.
"""
from __future__ import annotations

from econ_model import WEEKLY_RENT

import hashlib
import json
import random
from pathlib import Path

_DATA_PATH = Path(__file__).resolve().parent / "data" / "ipip_neo_30.json"


def _load_facet_table() -> list[dict]:
    raw = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
    facets = list(raw.get("facets") or [])
    if len(facets) != 30:
        raise RuntimeError(f"ipip_neo_30.json expected 30 facets, got {len(facets)}")
    return facets


_FACET_ROWS: list[dict] = _load_facet_table()
FACET_KEYS: tuple[str, ...] = tuple(str(r["id"]) for r in _FACET_ROWS)
_FACET_BY_ID: dict[str, dict] = {str(r["id"]): r for r in _FACET_ROWS}

CHRONOTYPE_KEY = "chronotype"
# Saklanan anahtarlar (tek skor torbası)
TRAIT_KEYS: tuple[str, ...] = FACET_KEYS + (CHRONOTYPE_KEY,)

# Hayat simülasyonu eksenleri (saklanmaz; life_axes ile türetilir)
LIFE_AXIS_KEYS: tuple[str, ...] = (
    "orderliness",
    "sociability",
    "impulsivity",
    "risk_tolerance",
    "spending_drive",
    "work_drive",
    "resilience",
    "chronotype",
)

# facet → life axis (yüksek kaldıraç). Negatif ağırlık: (1 - facet).
# v1: ~12 facet bu blend’lerde; kalanlar yalnız GARP/çipler.
_AXIS_BLEND: dict[str, list[tuple[str, float]]] = {
    "orderliness": [("orderliness", 1.0)],
    "sociability": [("gregariousness", 0.8), ("friendliness", 0.2)],
    "impulsivity": [("immoderation", 0.8), ("cautiousness", -0.2)],
    "risk_tolerance": [("excitement_seeking", 0.65), ("adventurousness", 0.35)],
    "spending_drive": [("immoderation", 0.75), ("orderliness", -0.25)],
    "work_drive": [("achievement_striving", 0.7), ("self_discipline", 0.3)],
    "resilience": [("vulnerability", -0.85), ("anxiety", -0.15)],
}

_LEGACY_AXIS_KEYS = frozenset(LIFE_AXIS_KEYS)
_OLD6_KEYS = frozenset({"lazy", "social", "spender", "risk", "metabolism"})

MAX_DESC_CHIPS = 6
MAX_SPECTRUM_ROWS = 8

# GARP kutupları (facet) — JSON low/high
_TRAIT_POLES: dict[str, tuple[str, str]] = {
    str(r["id"]): (str(r["low"]), str(r["high"])) for r in _FACET_ROWS
}
_TRAIT_POLES[CHRONOTYPE_KEY] = ("erken kalkan", "gece kuşu")

_TRAIT_UI: dict[str, dict[str, str]] = {
    str(r["id"]): {
        "label": str(r["label"]),
        "low": str(r["ui_low"]),
        "high": str(r["ui_high"]),
        "mid": str(r["ui_mid"]),
    }
    for r in _FACET_ROWS
}
_TRAIT_UI[CHRONOTYPE_KEY] = {
    "label": "Uyku saati",
    "low": "Erken uyanır; sabah saatleri ona uyar.",
    "high": "Gece kuşu; geç saatlerde daha canlıdır.",
    "mid": "Uyku saati esnek; aşırı erken veya geç dayatılmaz.",
}


def _clamp01(v: float) -> float:
    return round(max(0.0, min(1.0, float(v))), 3)


def _blend(facets: dict[str, float], parts: list[tuple[str, float]]) -> float:
    num = 0.0
    den = 0.0
    for key, w in parts:
        v = float(facets.get(key, 0.5))
        aw = abs(float(w))
        if w < 0:
            v = 1.0 - v
        num += v * aw
        den += aw
    if den <= 0:
        return 0.5
    return _clamp01(num / den)


def _coerce_legacy_axes(src: dict) -> dict[str, float]:
    """Eski 8 / 6 / kısmi eksen sözlüğünü 8 life axis'e çevirir (migrate girdisi)."""
    out: dict[str, float] = {}
    out["orderliness"] = _clamp01(src["orderliness"]) if "orderliness" in src else _clamp01(1.0 - float(src.get("lazy", 0.5)))
    out["sociability"] = _clamp01(src["sociability"]) if "sociability" in src else _clamp01(float(src.get("social", 0.5)))
    out["impulsivity"] = _clamp01(src["impulsivity"]) if "impulsivity" in src else _clamp01(
        0.5 * float(src.get("spender", 0.5)) + 0.5 * float(src.get("risk", 0.5))
    )
    out["risk_tolerance"] = _clamp01(src["risk_tolerance"]) if "risk_tolerance" in src else _clamp01(float(src.get("risk", 0.5)))
    out["spending_drive"] = _clamp01(src["spending_drive"]) if "spending_drive" in src else _clamp01(float(src.get("spender", 0.5)))
    out["work_drive"] = _clamp01(src["work_drive"]) if "work_drive" in src else _clamp01(1.0 - float(src.get("lazy", 0.5)))
    out["resilience"] = _clamp01(src["resilience"]) if "resilience" in src else 0.55
    out["chronotype"] = _clamp01(src["chronotype"]) if "chronotype" in src else 0.5
    return out


def _axes_to_facets(axes: dict[str, float], src: dict | None = None) -> dict[str, float]:
    """8 life axis → 30 facet + chronotype (yaklaşık ters; birincil facet'ler birebir)."""
    src = src or {}
    f = {k: 0.5 for k in FACET_KEYS}
    f["orderliness"] = axes["orderliness"]
    f["gregariousness"] = axes["sociability"]
    f["friendliness"] = axes["sociability"]
    # N5: tek kanal. İkisi de varsa ortalama (cast ekonomisi); tek override varsa o.
    if "impulsivity" in src and ("spending_drive" in src or "spender" in src):
        f["immoderation"] = _clamp01(0.5 * axes["impulsivity"] + 0.5 * axes["spending_drive"])
    elif "impulsivity" in src:
        f["immoderation"] = axes["impulsivity"]
    elif "spending_drive" in src or "spender" in src:
        f["immoderation"] = axes["spending_drive"]
        # spending blend = 0.75*immod + 0.25*(1-order); yalnız spend override'da order'ı tersle
        if "orderliness" not in src and "lazy" not in src:
            f["orderliness"] = _clamp01(1.0 - axes["spending_drive"])
    else:
        f["immoderation"] = axes["impulsivity"]
    f["excitement_seeking"] = axes["risk_tolerance"]
    f["adventurousness"] = axes["risk_tolerance"]
    f["achievement_striving"] = axes["work_drive"]
    f["self_discipline"] = axes["work_drive"]
    f["vulnerability"] = _clamp01(1.0 - axes["resilience"])
    f["anxiety"] = _clamp01(1.0 - axes["resilience"])
    f["cautiousness"] = _clamp01(1.0 - axes["impulsivity"])
    out = {k: _clamp01(f[k]) for k in FACET_KEYS}
    out[CHRONOTYPE_KEY] = _clamp01(axes["chronotype"])
    return out


def _is_facet_bag(src: dict) -> bool:
    """Tam (veya neredeyse tam) IPIP torbası mı? orderliness hem eski eksen hem C2 — anxiety ile ayırt."""
    hits = sum(1 for k in FACET_KEYS if k in src)
    return hits >= 20 and ("anxiety" in src or "gregariousness" in src or "immoderation" in src)


def normalize_traits(raw: dict | None) -> dict[str, float]:
    """Tek skor torbası: 30 facet + chronotype. Eski 8/6/kısmi eksen → migrate."""
    src = dict(raw or {})
    if _is_facet_bag(src):
        out = {k: _clamp01(src[k]) if k in src else 0.5 for k in FACET_KEYS}
        out[CHRONOTYPE_KEY] = _clamp01(src[CHRONOTYPE_KEY]) if CHRONOTYPE_KEY in src else 0.5
        return out
    axes = _coerce_legacy_axes(src)
    return _axes_to_facets(axes, src)


def life_axes(raw: dict | None) -> dict[str, float]:
    """Davranış eksenleri (hayat formülleri). Yeni doğumda axes SSOT; eski IPIP torbası blend edilir."""
    src = dict(raw or {})
    if all(k in src for k in LIFE_AXIS_KEYS) and not _is_facet_bag(src):
        return {k: _clamp01(src[k]) for k in LIFE_AXIS_KEYS}
    facets = normalize_traits(raw)
    out: dict[str, float] = {}
    for axis, parts in _AXIS_BLEND.items():
        out[axis] = _blend(facets, parts)
    out[CHRONOTYPE_KEY] = _clamp01(facets.get(CHRONOTYPE_KEY, 0.5))
    return out


def axis(raw: dict | None, name: str) -> float:
    """Tek life axis oku (facet veya eski anahtar)."""
    if name == CHRONOTYPE_KEY:
        return life_axes(raw)[CHRONOTYPE_KEY]
    if name not in _AXIS_BLEND:
        raise KeyError(name)
    return life_axes(raw)[name]


def ensure_traits(container: dict, key: str = "traits") -> dict[str, float]:
    """Normalize + cast'e writeback (eski 8/6 kalmasın)."""
    norm = normalize_traits(container.get(key) if isinstance(container, dict) else None)
    if not isinstance(container, dict):
        return norm
    prev = container.get(key)
    if not isinstance(prev, dict) or set(prev.keys()) != set(TRAIT_KEYS) or any(
        abs(float(prev.get(k, -1)) - norm[k]) > 1e-9 for k in TRAIT_KEYS
    ):
        container[key] = dict(norm)
    return norm


def generate_personality(seed: str) -> dict:
    """Doğumda deterministik RNG: 30 facet + chronotype + 10 değer."""
    h = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16], 16)
    rng = random.Random(h)
    traits = {k: _clamp01(rng.betavariate(1.6, 1.6)) for k in TRAIT_KEYS}
    values = generate_values(seed)
    return {
        "traits": traits,
        "values": values,
        "summary_label": derive_label(traits),
        "descriptors": describe_traits(traits),
    }


def _qualifier(dist: float) -> str:
    if dist >= 0.35:
        return "çok"
    if dist >= 0.25:
        return "oldukça"
    return "biraz"


def describe_traits(raw_traits: dict | None) -> list[str]:
    """GARP seyrek çipler: uç facet'ler; max MAX_DESC_CHIPS. Nötr → tek denge cümlesi."""
    t = normalize_traits(raw_traits)
    scored: list[tuple[float, str]] = []
    for k in TRAIT_KEYS:
        v = t[k]
        if v <= 0.35:
            scored.append((abs(v - 0.5), f"{_qualifier(0.5 - v)} {_TRAIT_POLES[k][0]}"))
        elif v >= 0.65:
            scored.append((abs(v - 0.5), f"{_qualifier(v - 0.5)} {_TRAIT_POLES[k][1]}"))
    scored.sort(key=lambda x: x[0], reverse=True)
    out = [s for _, s in scored[:MAX_DESC_CHIPS]]
    return out or ["dengeli ve orta halli"]


def derive_label(raw_traits: dict | None) -> str:
    """Kısa özet etiket (life axes üzerinden)."""
    t = life_axes(raw_traits)
    if t["chronotype"] >= 0.72:
        return "night_owl"
    if t["sociability"] >= 0.68:
        return "socialite"
    if t["work_drive"] >= 0.68 and t["orderliness"] >= 0.60:
        return "desk_bee"
    if t["impulsivity"] >= 0.68 and t["risk_tolerance"] >= 0.62:
        return "risk_taker"
    if t["orderliness"] >= 0.68 and t["spending_drive"] <= 0.35:
        return "planner"
    return "balanced"


def punch_line(raw_traits: dict | None) -> str:
    """Kısa başlık: kimlik özetinin ilk cümlesi."""
    port = identity_portrait(raw_traits)
    lines = port.get("paragraphs") or []
    if lines:
        return lines[0]
    return "Dengeli ve orta halli biri."


def _lean(v: float) -> str:
    if v <= 0.35:
        return "low"
    if v >= 0.65:
        return "high"
    if v <= 0.45:
        return "soft_low"
    if v >= 0.55:
        return "soft_high"
    return "mid"


_AXIS_UI: dict[str, dict[str, str]] = {
    "orderliness": {
        "label": "Düzen",
        "low": "Dağınık",
        "high": "Düzenli",
        "phrase_low": "Plansız yaşar, sıkı kurallar onu bunaltır.",
        "phrase_high": "Her şeyin yerli yerinde ve planlı olmasını ister.",
    },
    "sociability": {
        "label": "Sosyal hayat",
        "low": "İçe dönük",
        "high": "Dışa dönük",
        "phrase_low": "Yalnız kalmayı sever, kalabalık onu yorar.",
        "phrase_high": "İnsanlarla vakit geçirdikçe enerjisi artar.",
    },
    "impulsivity": {
        "label": "Karar verirken",
        "low": "Düşünerek karar verir",
        "high": "Anlık karar verir",
        "phrase_low": "Harekete geçmeden önce düşünür.",
        "phrase_high": "Aklına eseni hemen yapar.",
    },
    "risk_tolerance": {
        "label": "Risk",
        "low": "Garantici",
        "high": "Risk sever",
        "phrase_low": "Bildiği, güvenli yolu seçer.",
        "phrase_high": "Kaybetmeyi göze alıp şansını dener.",
    },
    "spending_drive": {
        "label": "Para",
        "low": "Tutumlu",
        "high": "Eli açık",
        "phrase_low": "Parasını harcamadan önce iki kez düşünür.",
        "phrase_high": "Kendine para harcamayı sever.",
    },
    "work_drive": {
        "label": "Çalışma",
        "low": "Dinlenmeyi sever",
        "high": "Çalışkan",
        "phrase_low": "Çalışmaktan çok dinlenmeye önem verir.",
        "phrase_high": "Çalışmayı sever, işine çok vakit ayırır.",
    },
    "resilience": {
        "label": "Stres altında",
        "low": "Hassas",
        "high": "Dayanıklı",
        "phrase_low": "Stres onu hemen etkiler, toparlanması uzun sürer.",
        "phrase_high": "Zor bir şey yaşayınca çabuk toparlanır.",
    },
    "chronotype": {
        "label": "Gün düzeni",
        "low": "Erkenci",
        "high": "Gececi",
        "phrase_low": "Sabah erken kalkar, en verimli saatleri sabahlarıdır.",
        "phrase_high": "Geç yatar, en verimli saatleri akşam ve gecedir.",
    },
}


def axis_spectrum(raw_traits: dict | None) -> list[dict]:
    """Kimlik sayfası: yalnız gerçek 8 hayat ekseni."""
    axes = life_axes(raw_traits)
    rows: list[dict] = []
    for key in LIFE_AXIS_KEYS:
        v = axes[key]
        lean = _lean(v)
        ui = _AXIS_UI[key]
        hi = v >= 0.5
        rows.append({
            "key": key,
            "label": ui["label"],
            "low": ui["low"],
            "high": ui["high"],
            "v": v,
            "lean": lean,
            "phrase": ui["phrase_high"] if hi else ui["phrase_low"],
            "strong": lean in ("low", "high"),
        })
    return rows


def identity_spectrum(raw_traits: dict | None) -> list[dict]:
    """Yalnız belirgin sapmalı facet (+ chronotype); max MAX_SPECTRUM_ROWS — 30 şerit yok."""
    t = normalize_traits(raw_traits)
    rows: list[dict] = []
    for k in TRAIT_KEYS:
        v = t[k]
        lean = _lean(v)
        if lean not in ("low", "high"):
            continue
        low, high = _TRAIT_POLES[k]
        ui = _TRAIT_UI[k]
        phrase = ui["low"] if lean == "low" else ui["high"]
        rows.append({
            "key": k,
            "label": ui["label"],
            "low": low,
            "high": high,
            "v": v,
            "lean": lean,
            "phrase": phrase,
            "strong": True,
        })
    rows.sort(key=lambda r: abs(float(r["v"]) - 0.5), reverse=True)
    return rows[:MAX_SPECTRUM_ROWS]


def identity_portrait(raw_traits: dict | None, passions: list[str] | None = None) -> dict:
    """Okunur kimlik: özet paragraflar + uç çipler + seyrek spektrum."""
    t = normalize_traits(raw_traits)
    spectrum = identity_spectrum(t)
    highlights = describe_traits(t)

    paragraphs: list[str] = []
    used: set[str] = set()
    for row in spectrum:
        if len(paragraphs) >= 4:
            break
        ph = str(row["phrase"])
        if ph in used:
            continue
        used.add(ph)
        paragraphs.append(ph)
    if not paragraphs:
        # Soft lean'lerden bir cümle
        ranked = sorted(TRAIT_KEYS, key=lambda k: abs(t[k] - 0.5), reverse=True)
        for k in ranked[:4]:
            lean = _lean(t[k])
            ui = _TRAIT_UI[k]
            if lean == "mid":
                continue
            ph = ui["low"] if lean in ("low", "soft_low") else ui["high"]
            if ph not in used:
                paragraphs.append(ph)
                used.add(ph)
            if len(paragraphs) >= 2:
                break
    if not paragraphs:
        paragraphs = ["Belirgin uçları az; gününü dengeli ve orta halli sürdürür."]

    passion_labels: list[str] = [str(p).strip() for p in (passions or []) if str(p).strip()]

    return {
        "paragraphs": paragraphs,
        "highlights": highlights if highlights != ["dengeli ve orta halli"] else [],
        "spectrum": spectrum,
        "passions": passion_labels,
    }


def identity_for_api(
    raw_traits: dict | None,
    passions: list[str] | None = None,
    *,
    portrait: str | None = None,
    values_text: list[str] | None = None,
) -> dict:
    """Hub/web için tek paket. Yeni doğumda kişi yazısı SSOT."""
    port = identity_portrait(raw_traits, passions)
    text = " ".join(str(portrait or "").split())
    if text:
        paras = [s.strip() for s in text.replace("!", ".").replace("?", ".").split(".") if s.strip()]
        paras = [p if p.endswith(".") else p + "." for p in paras][:4]
    else:
        paras = list(port.get("paragraphs") or [])
    chips = [str(v).strip() for v in (values_text or []) if str(v).strip()]
    if not chips:
        chips = list(port.get("highlights") or []) or describe_traits(raw_traits)
    passion_labels = [str(p).strip() for p in (passions or []) if str(p).strip()]
    return {
        "descriptors": chips[:6],
        "punch_line": paras[0] if paras else "Dengeli ve orta halli biri.",
        "identity_paragraphs": paras,
        "identity_spectrum": axis_spectrum(raw_traits) if text else list(port.get("spectrum") or []),
        "passions": passion_labels,
        "portrait": text,
    }


def decision_traits(character: dict) -> dict:
    """Kişisel karar bağlamı. Ölçülmemiş eksenleri tamamlamaz."""
    axes = character.get("axes")
    if not isinstance(axes, dict):
        return {}
    out = {}
    for key in LIFE_AXIS_KEYS:
        if key not in axes:
            continue
        lean = _lean(_clamp01(axes[key]))
        if lean not in ("low", "high", "soft_low", "soft_high"):
            continue
        ui = _AXIS_UI[key]
        out[ui["label"]] = ("Biraz " if lean.startswith("soft") else "") + ui[lean.split("_")[-1]]
    return out


def llm_personality_of(character: dict | None) -> dict:
    """Cast/karakter kaydından LLM kişilik paketi."""
    c = character if isinstance(character, dict) else {}
    out = llm_personality(
        c.get("axes") or c.get("traits"),
        c.get("values"),
        portrait=c.get("portrait"),
        values_text=c.get("values_text"),
        passions=c.get("passions"),
    )
    manner = str(c.get("manner") or "").strip()
    if manner:
        out["manner"] = manner
    return out


def llm_personality(
    raw_traits: dict | None,
    raw_values: dict | None = None,
    *,
    portrait: str | None = None,
    values_text: list[str] | None = None,
    passions: list[str] | None = None,
) -> dict:
    """LLM'e giden tek kişilik paketi: kişi yazısı + değer/tutku. Ham float yok."""
    ident = identity_for_api(
        raw_traits, passions, portrait=portrait, values_text=values_text
    )
    out = {
        "descriptors": ident["descriptors"],
        "punch_line": ident["punch_line"],
        "portrait": ident.get("portrait") or "",
        "passions": ident["passions"],
    }
    vchips = list(values_text or []) or describe_values(raw_values)
    if vchips:
        out["value_chips"] = vchips
    return out


# --- Değerler (ince katman; traits torbasından ayrı, cast.values) ---

VALUE_KEYS: tuple[str, ...] = (
    "honesty",
    "loyalty",
    "achievement",
    "family",
    "freedom",
    "security",
    "kindness",
    "curiosity",
    "temperance",
    "tradition",
)

_VALUE_POLES: dict[str, tuple[str, str]] = {
    "honesty": ("stratejik konuşan", "doğruluğu önemseyen"),
    "loyalty": ("bağları gevşek tutan", "sadakati önemseyen"),
    "achievement": ("rahat başarı temposu", "başarıya bağlı"),
    "family": ("yakın çevreyi az öne alan", "yakınları önceleyen"),
    "freedom": ("düzenli çerçeveyi seven", "özgürlüğe düşkün"),
    "security": ("belirsizliğe açık", "güvenliği önceleyen"),
    "kindness": ("sert ve mesafeli", "iyiliği önemseyen"),
    "curiosity": ("bilinenle yetinen", "meraka açık"),
    "temperance": ("keyfine düşkün", "ölçülülüğü önemseyen"),
    "tradition": ("yeniliğe açık", "alışkanlık ve istikrarı seven"),
}

MAX_VALUE_CHIPS = 2

# Olay → (değer, eşik, etiket, mood delta). Değer ≥ eşik ise thought basılır.
_VALUE_EVENT_RULES: tuple[tuple[str, str, float, str, int], ...] = (
    ("gamble_loss", "temperance", 0.65, "ölçülülük değeriyle çelişen kumar kaybı", -6),
    ("gamble_loss", "security", 0.65, "güvenlik ihtiyacı kumarla sarsıldı", -5),
    ("gamble_win", "honesty", 0.70, "kolay kazanç vicdanını biraz rahatsız etti", -3),
    ("luxury", "temperance", 0.65, "ölçülü yaşam değeriyle çelişen harcama", -4),
    ("luxury", "security", 0.70, "güvenlik birikimini zayıflatma kaygısı", -3),
    ("dm_hurt", "kindness", 0.65, "kırıcı sözleri yüzünden pişman", -5),
    ("dm_hurt", "loyalty", 0.70, "yakınına sert davranmak ağır geldi", -4),
    ("dm_warm", "loyalty", 0.65, "yakınlık / sadakat değeri besledi", +3),
    ("dm_warm", "kindness", 0.65, "iyilik göstermek iyi hissettirdi", +2),
)


def normalize_values(raw: dict | None, seed: str = "") -> dict[str, float]:
    """Cast.values SSOT: 10 değer 0..1. Eksikse seed ile doğur (boşta kalmasın)."""
    src = dict(raw or {})
    if sum(1 for k in VALUE_KEYS if k in src) >= 8:
        return {k: _clamp01(src[k]) if k in src else 0.5 for k in VALUE_KEYS}
    h = int(hashlib.sha256(f"values|{seed}".encode("utf-8")).hexdigest()[:16], 16)
    rng = random.Random(h)
    out: dict[str, float] = {}
    for k in VALUE_KEYS:
        if k in src:
            out[k] = _clamp01(src[k])
        else:
            out[k] = _clamp01(rng.betavariate(1.6, 1.6))
    return out


def ensure_values(container: dict, seed: str = "") -> dict[str, float]:
    """Normalize + cast.values writeback. Yeni doğumda values_text SSOT; zar yok."""
    if isinstance(container, dict):
        texts = container.get("values_text")
        portrait = str(container.get("portrait") or "").strip()
        if (isinstance(texts, list) and any(str(x).strip() for x in texts)) or portrait:
            raw = container.get("values")
            if not isinstance(raw, dict) or not raw:
                container["values"] = {}
                return {}
    sid = seed or str(container.get("agent_id") or container.get("name") or "anon")
    norm = normalize_values(container.get("values") if isinstance(container, dict) else None, sid)
    if not isinstance(container, dict):
        return norm
    prev = container.get("values")
    if not isinstance(prev, dict) or set(prev.keys()) != set(VALUE_KEYS) or any(
        abs(float(prev.get(k, -1)) - norm[k]) > 1e-9 for k in VALUE_KEYS
    ):
        container["values"] = dict(norm)
    return norm


def generate_values(seed: str) -> dict[str, float]:
    return normalize_values(None, seed)


def describe_values(raw_values: dict | None) -> list[str]:
    """GARP değer çipleri: yalnız uçlar; max MAX_VALUE_CHIPS. Yok/nötr → boş."""
    if not isinstance(raw_values, dict) or not raw_values:
        return []
    v = normalize_values(raw_values, "describe")
    scored: list[tuple[float, str]] = []
    for k in VALUE_KEYS:
        x = v[k]
        low, high = _VALUE_POLES[k]
        if x <= 0.35:
            scored.append((abs(x - 0.5), f"{_qualifier(0.5 - x)} {low}"))
        elif x >= 0.65:
            scored.append((abs(x - 0.5), f"{_qualifier(x - 0.5)} {high}"))
    scored.sort(key=lambda t: t[0], reverse=True)
    return [s for _, s in scored[:MAX_VALUE_CHIPS]]


def value_conflict_thoughts(raw_values: dict | None, event: str) -> list[tuple[str, str, int]]:
    """(thought_id, label, delta) — olay değeriyle çelişince mood thought."""
    if not isinstance(raw_values, dict) or not raw_values:
        return []
    v = normalize_values(raw_values, "conflict")
    out: list[tuple[str, str, int]] = []
    for ev, key, thr, label, delta in _VALUE_EVENT_RULES:
        if ev != event:
            continue
        if float(v.get(key, 0.5)) >= thr:
            out.append((f"val_{ev}_{key}", label, delta))
    return out


def value_guidance_notes(raw_values: dict | None) -> list[str]:
    """Gün planına en fazla 2 değer notu."""
    chips = describe_values(raw_values)
    if not chips:
        return []
    return [f"Önemsediği değerler: {', '.join(chips)}."]


def dm_tone_hint(raw_traits: dict | None) -> str:
    """DM oturumu için tek soft ipucu (A/N facet). Bond delta değil."""
    f = normalize_traits(raw_traits)
    bits: list[str] = []
    coop = float(f.get("cooperation", 0.5))
    anger = float(f.get("anger", 0.5))
    morality = float(f.get("morality", 0.5))
    if coop >= 0.65:
        bits.append("uzlaşmaya yatkın; kırıcı tondan uzak durur")
    elif coop <= 0.35:
        bits.append("direşken; tartışmada kolay yumuşamaz")
    if anger >= 0.65:
        bits.append("çabuk kızar; soğuk veya kırıcı ton riski yüksek")
    elif anger <= 0.35 and coop >= 0.55:
        bits.append("öfkesi geç yanar; sıcak ton daha doğal")
    if morality >= 0.65:
        bits.append("dürüst/açık sözlü olmayı önemser")
    friend = float(f.get("friendliness", 0.5))
    greg = float(f.get("gregariousness", 0.5))
    if friend >= 0.65 or greg >= 0.65:
        bits.append("sıcak ve sokulgan; mesafeli tondan uzak durur")
    elif friend <= 0.35 or greg <= 0.35:
        bits.append("mesafeli; samimi tona hemen geçmez")
    return "; ".join(bits[:2])


def adjust_dm_tone(tone: str, raw_traits: dict | None) -> str:
    """LLM tonunu apply_tone öncesi bir kez yumuşat/sertleştir (ikinci bond yolu yok)."""
    t = (tone or "neutral").strip().lower()
    if t not in ("warm", "neutral", "cold", "hurt"):
        return "neutral"
    f = normalize_traits(raw_traits)
    coop = float(f.get("cooperation", 0.5))
    anger = float(f.get("anger", 0.5))
    sociability = float(life_axes(raw_traits).get("sociability", 0.5))
    # Uzlaşmacı: hurt → cold (çatışma eşiğine daha az itilir)
    if t == "hurt" and coop >= 0.70:
        return "cold"
    # Mesafeli kişilik her mesajı sıcak etiketlese de bağ şişmez
    if t == "warm" and (coop <= 0.40 or sociability <= 0.35):
        return "neutral"
    # Öfkeli + düşük uzlaşma: warm zor gelir
    if t == "warm" and anger >= 0.70 and coop <= 0.35:
        return "neutral"
    # Direşken + öfkeli: cold → hurt (kırıcıya kayma)
    if t == "cold" and anger >= 0.70 and coop <= 0.30:
        return "hurt"
    return t


# --- Hayat kanal bağları: ihtiyaç hızı, atom kazancı, tutku ---

NEED_DECAY_CHANNELS: dict[str, tuple[str, int]] = {
    "social": ("sociability", +1),
    "fun": ("impulsivity", +1),
    "hygiene": ("orderliness", -1),
}
NEED_DECAY_SPAN = 0.3
ATOM_BOOST_SPAN = 0.4

PASSION_STARVED_BELOW = 30.0
_PASSION_HINTS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("müzik", "muzik", "plak", "şarkı", "sarki", "radyo"), ("muzik", "yatakta_muzik")),
    (("gitar", "enstrüman", "enstruman", "piyano", "keman"), ("enstruman",)),
    (("dans", "salsa", "tango"), ("dans",)),
    (("harita", "kartografya"), ("cizim", "kitap")),
    (("mekanik", "tamir"), ("sehpa", "urun_incele")),
    (("analog", "akustik"), ("muzik",)),
    (("botanik", "bahçe"), ("disari", "kitap")),
    (("siber", "yazılım"), ("ders",)),
    (("fermente", "gastronomi", "lezzet"), ("urun_incele",)),
    (("kitap", "roman", "öykü", "oyku", "oku"), ("kitap", "yatakta_oku")),
    (("dizi", "film", "sinema"), ("dizi",)),
    (("spor", "egzersiz", "koşu", "kosu"), ("egzersiz",)),
    (("yoga",), ("yoga", "egzersiz")),
    (("sohbet", "konuş", "konus"), ("tel_chat", "yatakta_tel")),
    (("çizim", "cizim", "resim"), ("cizim",)),
    (("hikaye", "hikâye", "yazı", "yazi", "günlük", "gunluk"), ("hikaye_yaz", "gunluk")),
    (("sudoku", "bulmaca"), ("sudoku", "bilmece")),
    (("foto", "fotoğraf", "fotograf"), ("foto_arsiv",)),
    (("oyun", "turnuva"), ("turnuva",)),
    (("yürüyüş", "yuruyus", "gezinti"), ("disari",)),
)


def _fold_tr(text: str) -> str:
    return (
        str(text or "")
        .casefold()
        .replace("ı", "i")
        .replace("İ", "i")
    )


def need_decay_multipliers(raw_traits: dict | None) -> dict[str, float]:
    """Sosyal / eğlence / hijyen düşüş çarpanları — life axes üzerinden."""
    t = life_axes(raw_traits)
    out: dict[str, float] = {}
    for need, (trait, sign) in NEED_DECAY_CHANNELS.items():
        dev = (t[trait] - 0.5) * 2.0
        out[need] = round(1.0 + sign * NEED_DECAY_SPAN * dev, 3)
    return out


def atom_boost_factor(boost_traits: list | None, raw_traits: dict | None) -> float:
    """traits_boost: life axis veya facet id; bilinmeyen id yok sayılır (sessiz 1.0 değil bağlı)."""
    axes = life_axes(raw_traits)
    facets = normalize_traits(raw_traits)
    vals: list[float] = []
    for k in boost_traits or []:
        if k in axes:
            vals.append(axes[k])
        elif k in facets:
            vals.append(facets[k])
    if not vals:
        return 1.0
    avg = sum(vals) / len(vals)
    return round(1.0 + ATOM_BOOST_SPAN * (avg - 0.5), 3)


def _hint_in_text(text: str, key: str) -> bool:
    k = _fold_tr(key)
    if not k or not text:
        return False
    import re
    tokens = re.findall(r"[a-z0-9çğıöşü]+", text)
    for tok in tokens:
        if tok == k:
            return True
        if len(k) >= 4 and tok.startswith(k):
            return True
    return False


def bind_passion(name: str, catalog: dict | None = None) -> list[str]:
    """Serbest tutku adını katalog atomlarına bağlar. Bağ yoksa boş liste."""
    text = _fold_tr(name)
    if not text:
        return []
    hits: list[str] = []
    cat = catalog or {}
    for keys, atoms in _PASSION_HINTS:
        if any(_hint_in_text(text, k) for k in keys):
            for atom in atoms:
                if (not cat or atom in cat) and atom not in hits:
                    hits.append(atom)
    for atom_id, row in cat.items():
        aid = str(atom_id)
        label = _fold_tr(str((row or {}).get("label") or ""))
        if _hint_in_text(text, aid) or (label and len(label) >= 4 and _hint_in_text(text, label)):
            if aid not in hits:
                hits.append(aid)
    return hits


def passions_met_by(
    atoms: list[str] | tuple[str, ...],
    passions: list[str] | None = None,
    catalog: dict | None = None,
) -> list[str]:
    present = set(atoms or [])
    names = list(passions or [])
    out: list[str] = []
    for p in names:
        bound = bind_passion(p, catalog)
        if present.intersection(bound) or p in present:
            out.append(p)
    return out


def daily_plan_guidance(raw_traits: dict | None, world: dict | None, day: str = "") -> dict:
    """Kişilik + ekonomi + sağlık → günlük ağırlıklı plan (life axes + facet chips)."""
    facets = normalize_traits(raw_traits)
    t = life_axes(facets)
    w = world or {}

    money = int(w.get("money", 12000))
    debt = int(w.get("debt", 0))
    rent_due = int(w.get("rent_due_in_days", 7))
    rent_amt = int(w.get("rent_amount", WEEKLY_RENT))
    rent_overdue = int(w.get("rent_overdue_days", 0))
    mood = int(w.get("mood", 70))
    depression = int(w.get("depression", 0))
    illness = int(w.get("illness", 0))
    health = int(w.get("health", 100) or 100)
    goal = w.get("savings_goal")

    econ_pressure = 0.0
    if rent_overdue > 0 or debt > 0:
        econ_pressure += 0.45
    elif rent_due <= 7 and money < rent_amt:
        econ_pressure += 0.35
    elif goal and money < int(goal.get("target_price", 0)) + rent_amt:
        econ_pressure += 0.20

    health_brake = (illness / 160.0) + (depression / 200.0) + (max(0, 40 - health) / 200.0)
    anger = float(facets.get("anger", 0.5))
    # İnce anger bağları: zorunlu kavga yok; iş/sosyal prior kayması
    anger_work = max(0.0, (anger - 0.55) * 0.12)
    anger_social = max(0.0, (anger - 0.60) * 0.10)
    work_weight = _clamp01(0.25 + 0.45 * t["work_drive"] + econ_pressure - health_brake + anger_work)
    social_weight = _clamp01(
        0.15 + 0.65 * t["sociability"] - (depression / 140.0) - anger_social
    )
    rest_weight = _clamp01(0.15 + (illness / 110.0) + max(0, 50 - mood) / 100.0 + (depression / 150.0))

    notes: list[str] = []
    spend_bias = 0.0
    # Sayısal baskılar — Director'a birinci sınıf (flavor değil)
    if econ_pressure >= 0.35:
        notes.append(
            f"Ekonomik baskı yüksek (skor {econ_pressure:.2f}): iş/gelir öncelikli; "
            "lüks out ve gereksiz harcama düşük."
        )
    if illness >= 40:
        notes.append("Hasta hissediyor; dinlenme/uyku ve hafif tempo öncelikli.")
    elif health <= 35:
        notes.append(f"Sağlık düşük ({health}); dinlenme ve hafif tempo bu hale uyar.")
    if depression >= 50:
        notes.append("Ruh hali ağır; sosyal çekilme ve düşük enerji eğilimi var.")
    elif mood <= 35:
        notes.append("Keyifsiz; sakin/rahatlatıcı bloklar veya sevdiği uğraşlar öne çıkabilir.")
    if rent_overdue > 0 or debt >= 2000:
        notes.append("Borç/kira baskısı yüksek; gelir getirecek çalışma blokları kritik.")
    elif rent_due <= 7 and money < rent_amt:
        notes.append(
            f"Kira {rent_due} gün sonra {rent_amt}; nakit {money} yetmiyor. "
            "Çalışmak ücret getirir, çalışmamak getirmez."
        )
    if goal:
        notes.append(f"Birikim hedefi var: {goal.get('item', '')} ({goal.get('target_price', 0)} birim).")
    if anger >= 0.70:
        notes.append("Öfke eğilimi yüksek; sosyal ton soğuk/kırıcı olabilir, iş temposu sertleşebilir.")

    # Değer çipleri (cast.values → snap.values)
    notes.extend(value_guidance_notes(w.get("values")))

    # Soft-life: yalnız anti-klon — sürtünme kotası / zen cezası yok
    if (
        debt <= 0
        and rent_overdue <= 0
        and money >= rent_amt + 8000
        and mood >= 65
        and depression <= 20
        and illness <= 15
    ):
        notes.append(
            "Hayat şu an rahat; dünkü konfor kopyasını çekme — traits ve o günkü "
            "küçük değişimleri (uyku, günlük uğraşlar, sosyal hayat) izle. Sakin gün de geçerli."
        )

    passions = [str(p).strip() for p in (w.get("passions") or []) if str(p).strip()]
    if passions:
        sat = w.get("passion_sat") if isinstance(w.get("passion_sat"), dict) else {}
        notes.append(f"Kişisel tutkuları: {', '.join(passions)}.")
        starved = [p for p in passions if float(sat.get(p, 100.0)) < PASSION_STARVED_BELOW]
        if starved:
            notes.append(
                f"Tutkusu uzun süredir karşılanmadı ({', '.join(starved)}); "
                "bu uğraşlardan birine plan içinde yer açmak doğal olur."
            )

    body = w.get("body_now") if isinstance(w.get("body_now"), dict) else {}
    if body:
        energy_now = int(body.get("energy") or 0)
        hunger_now = int(body.get("hunger") or 0)
        debt_now = int(w.get("sleep_debt_min", 0) or 0)
        if energy_now >= 50 and debt_now < 120:
            notes.append(f"Şu an enerji {energy_now}: yorgun değil. Tokluk {hunger_now}.")
        elif energy_now <= 35:
            notes.append(f"Şu an enerji {energy_now}: beden yorgun. Tokluk {hunger_now}.")
        else:
            notes.append(f"Şu an enerji {energy_now}. Tokluk {hunger_now}.")
        last = w.get("last_sleep") if isinstance(w.get("last_sleep"), dict) else {}
        asleep = last.get("asleep_min", last.get("asleep"))
        try:
            asleep_n = int(asleep) if asleep is not None else None
        except (TypeError, ValueError):
            asleep_n = None
        if asleep_n:
            notes.append(
                f"Dün {asleep_n} dk uyudu. Uyku borcu {debt_now} dk. "
                "Bugünün yatışını dünkü saat belirlemez."
            )
        else:
            notes.append(
                f"Uyku borcu {debt_now} dk. Bugünün yatışını dünkü saat belirlemez."
            )
        stock_rows = [
            e for e in (w.get("food_stock") or [])
            if isinstance(e, dict) and int(e.get("portions") or 0) > 0
        ]
        if stock_rows:
            stock_txt = ", ".join(
                f"{e.get('item')} ({int(e.get('portions') or 0)} porsiyon)" for e in stock_rows
            )
            notes.append(f"Evde mutfak yok. Stok: {stock_txt}.")
        else:
            notes.append("Evde mutfak yok. Stok boş; yerse dışarıdan söyler.")

    sleep_debt = int(w.get("sleep_debt_min", 0) or 0)
    if sleep_debt >= 300:
        notes.append(f"Uyku borcu {sleep_debt} dk: dikkat ve iş verimi düşük; erken yatış ya da dinlenme düşünebilir.")
    elif sleep_debt >= 120:
        notes.append(f"Biraz uykusuz (borç {sleep_debt} dk); yatış saatini gözden geçirebilir.")
    last3 = w.get("sleep_last3") if isinstance(w.get("sleep_last3"), dict) else None
    if last3 and int(last3.get("nights") or 0) >= 2:
        trend = int(last3.get("debt_trend_min") or 0)
        trend_s = "artıyor" if trend > 30 else ("azalıyor" if trend < -30 else "sabit")
        notes.append(
            f"Son {last3['nights']} gece: ortalama {last3.get('avg_asleep_min', 0)} dk uyku "
            f"(ihtiyaç {last3.get('avg_need_min', 0)} dk), {last3.get('short_nights', 0)} kısa gece; borç {trend_s}."
        )

    try:
        import age_model as agem
        age = int(w.get("age") or 0)
        stage = str(w.get("life_stage") or (agem.life_stage(age) if age else ""))
        if stage:
            g = agem.stage_guidance(stage)
            if g:
                notes.append(g)
        if w.get("retired"):
            notes.append("Emekli: tempo düşük; uzun dinlenme ve sakin uğraşlar doğal.")
            rest_weight = _clamp01(rest_weight + 0.15)
            work_weight = _clamp01(work_weight - 0.25)
    except Exception:
        pass

    career = w.get("career") if isinstance(w.get("career"), dict) else None
    if career and not w.get("retired"):
        st = career.get("status")
        if st == "employed":
            title = career.get("display_title") or career.get("title") or "işi"
            shift = career.get("shift") or "gündüz"
            notes.append(f"Meslek: {title} ({career.get('employer', '')}, {shift} vardiya, kademe {career.get('tier', 1)}).")
            if shift == "gece":
                notes.append("Gece vardiyası: iş ve uyku saatini bu vardiyaya göre sen seçersin.")
            elif shift == "esnek":
                notes.append("Esnek vardiya: çalışma saatleri serbestçe dağılabilir.")
        elif st == "unemployed":
            notes.append("İşsiz; iş arayışı / düşük tempo günü; gelir yok.")
            work_weight = _clamp01(work_weight - 0.2)
            rest_weight = _clamp01(rest_weight + 0.1)
        elif st in ("none", "pending"):
            notes.append("Meslek henüz net değil; geçici çalışma geliriyle idare ediyor.")

    world_block = w.get("world") if isinstance(w.get("world"), dict) else {}
    cal = world_block.get("calendar") if isinstance(world_block.get("calendar"), dict) else {}
    if cal:
        try:
            import calendar_model as calm
            night_shift = bool(
                isinstance(w.get("career"), dict)
                and w["career"].get("status") == "employed"
                and w["career"].get("shift") == "gece"
            )
            bias = calm.weight_bias_for_day(cal, night_shift=night_shift)
            work_weight = _clamp01(work_weight + bias.get("work", 0.0))
            social_weight = _clamp01(social_weight + bias.get("social", 0.0))
            rest_weight = _clamp01(rest_weight + bias.get("rest", 0.0))
            if cal.get("holiday"):
                notes.append(f"Resmî tatil: {cal['holiday']}; sosyal/dinlenme doğal.")
            elif cal.get("weekend"):
                notes.append("Hafta sonu: iş temposu düşük, sosyal/dinlenme öne çıkabilir.")
            if cal.get("season"):
                notes.append(f"Mevsim: {cal['season']}" + (f" ({cal.get('catalog_tag')})" if cal.get("catalog_tag") else ""))
            if world_block.get("outage"):
                notes.append("Ağ kesintisi: surf/sohbet kısıtlı; ev içi uğraşlar.")
            weekly = world_block.get("weekly_event") or world_block.get("active_event")
            daily = world_block.get("daily_bulletin")
            latest = world_block.get("latest_news")
            if isinstance(weekly, dict) and weekly.get("headline"):
                notes.append(f"Haftalık dünya: {weekly.get('headline')}")
            elif isinstance(latest, dict) and latest.get("headline"):
                notes.append(f"Dünya haberi: {latest.get('headline')}")
            if isinstance(daily, dict) and daily.get("headline"):
                notes.append(f"Bugünün gazetesi: {daily.get('headline')}")
            ev = calm.active_event_bias(world_block, day)
            if ev["social"]:
                social_weight = _clamp01(social_weight + ev["social"])
                notes.append("Dünya olayı: sosyal çekim arttı.")
            if ev["rest"]:
                rest_weight = _clamp01(rest_weight + ev["rest"])
                notes.append("Dünya olayı: evde kalma / dinlenme eğilimi arttı.")
            spend_bias = ev["spend"]
            if spend_bias:
                notes.append("Dünya olayı: harcama isteği arttı.")
        except Exception:
            pass

    life_goal = w.get("life_goal") if isinstance(w.get("life_goal"), dict) else None
    if life_goal:
        try:
            import goal_model as glm
            bias = glm.weight_bias(life_goal)
            work_weight = _clamp01(work_weight + bias.get("work", 0.0))
            social_weight = _clamp01(social_weight + bias.get("social", 0.0))
            rest_weight = _clamp01(rest_weight + bias.get("rest", 0.0))
            st = life_goal.get("status")
            if st == "active" and life_goal.get("title"):
                prog = float(life_goal.get("progress") or 0.0)
                notes.append(
                    f"Yaşam amacı ({life_goal.get('measure') or life_goal.get('kind')}): {life_goal.get('title')} "
                    f"— ilerleme %{int(prog * 100)}."
                )
                if bias.get("save", 0) > 0:
                    notes.append("Birikim/amaç alışverişi için nakit korumaya eğilimli.")
            elif st == "pending":
                notes.append("Yaşam amacı henüz netleşmedi; arayışta.")
            elif st == "lost":
                notes.append("Yakın zamanda yaşam amacını kaybetti; yas ve yeniden yön arayışı.")
        except Exception:
            pass

    need_day = w.get("need_day") if isinstance(w.get("need_day"), dict) else None
    nd_needs = (need_day or {}).get("needs") if isinstance((need_day or {}).get("needs"), dict) else {}
    hunger_h = float((nd_needs.get("hunger") or {}).get("harm_hours") or 0)
    energy_h = float((nd_needs.get("energy") or {}).get("harm_hours") or 0)
    hygiene_h = float((nd_needs.get("hygiene") or {}).get("harm_hours") or 0)
    fun_h = float((nd_needs.get("fun") or {}).get("harm_hours") or 0)
    social_h = float((nd_needs.get("social") or {}).get("harm_hours") or 0)
    if hunger_h >= 2.0:
        rest_weight = _clamp01(rest_weight + 0.08)
        notes.append(
            f"Dün tokluk ihmali {hunger_h:.1f} saat sürdü; bugün öğün temposu daha düzenli olsun."
        )
    if energy_h >= 2.0:
        rest_weight = _clamp01(rest_weight + 0.10)
        notes.append(
            f"Dün enerji {energy_h:.1f} saat kritik düşük kaldı; bugün dinlenme ve uyku temposu daha dengeli olsun."
        )
    if hygiene_h >= 2.0:
        notes.append(
            f"Dün temizlik ihmali {hygiene_h:.1f} saat sürdü; bakım blokları doğal yer bulsun."
        )
    if fun_h >= 3.0:
        rest_weight = _clamp01(rest_weight + 0.06)
        notes.append("Dün eğlence uzun süre düşük kaldı; sevdiği uğraşa yer açmak doğal.")
    if social_h >= 3.0:
        social_weight = _clamp01(social_weight + 0.10)
        notes.append("Dün sosyal ihtiyaç uzun süre düşük kaldı; kısa sohbet bloğu doğal.")

    import sleep_model as slm
    shift = ""
    if isinstance(career, dict) and career.get("status") == "employed" and not w.get("retired"):
        shift = str(career.get("shift") or "")
    prefs = slm.rhythm_prefs(
        chronotype=float(t["chronotype"]),
        orderliness=float(t["orderliness"]),
        day=day,
        age=int(w.get("age") or 0),
        shift=shift,
    )

    return {
        "wake_pref_min": prefs["wake_pref_min"],
        "sleep_pref_min": prefs["sleep_pref_min"],
        "weights": {
            "work": work_weight,
            "social": social_weight,
            "rest": rest_weight,
            "spend": _clamp01(0.15 + 0.6 * t["spending_drive"] + spend_bias),
        },
        "spend_bias": spend_bias,
        "descriptors": describe_traits(facets),
        "notes": notes,
        "age": w.get("age"),
        "life_stage": w.get("life_stage"),
        "retired": bool(w.get("retired")),
        "career": career,
        "life_goal": life_goal,
        "world": world_block or None,
    }
