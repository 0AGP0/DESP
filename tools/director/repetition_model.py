#!/usr/bin/env python3
"""L7 — Tekrar metrikleri (§13.10).

- DM 3-gram benzerliği (14 gün)
- Ajanda atom dizisi benzerliği (7 gün)
- Birebir aynı ajanda 3 gün üst üste → red
- Son 3 günden herhangi biriyle atom imza Jaccard ≥ 0.85 → red
- Sipariş kategori dağılımı (yoğunluk)
- Açık konu yaşı
- Director ipucu: son 3 günün özeti; aynısını yapma
"""
from __future__ import annotations

import hashlib
from collections import Counter
from datetime import date, timedelta
from typing import Any

DM_NGRAM_DAYS = 14
AGENDA_SIM_DAYS = 7
IDENTICAL_STREAK_REJECT = 3
DM_NGRAM_THRESHOLD = 0.55
AGENDA_SIM_THRESHOLD = 0.85
ORDER_CONCENTRATION_WARN = 0.65
OPEN_LOOP_AGE_WARN_DAYS = 10


def _day_cut(today: str, days: int) -> str:
    return (date.fromisoformat(today) - timedelta(days=days)).isoformat()


def char_ngrams(text: str, n: int = 3) -> set[str]:
    t = "".join(ch.lower() for ch in text if ch.isalnum() or ch.isspace())
    t = " ".join(t.split())
    if len(t) < n:
        return set()
    return {t[i : i + n] for i in range(len(t) - n + 1)}


def ngram_similarity(a: str, b: str, n: int = 3) -> float:
    ga, gb = char_ngrams(a, n), char_ngrams(b, n)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def agenda_atom_signature(agenda: dict | None) -> list[str]:
    """Blok intent + atom id dizisi (sıralı)."""
    if not isinstance(agenda, dict):
        return []
    sig: list[str] = []
    for b in agenda.get("blocks") or []:
        if not isinstance(b, dict):
            continue
        intent = str(b.get("intent") or "")
        atoms = b.get("atoms") if isinstance(b.get("atoms"), list) else []
        atom_s = "+".join(str(a) for a in atoms)
        sig.append(f"{intent}:{atom_s}")
    return sig


def agenda_fingerprint(agenda: dict | None) -> str:
    sig = "|".join(agenda_atom_signature(agenda))
    return hashlib.sha256(sig.encode("utf-8")).hexdigest()[:16]


def jaccard_seq(a: list[str], b: list[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def dm_ngram_score(messages: list[dict], today: str, window_days: int = DM_NGRAM_DAYS) -> dict[str, Any]:
    """Son N gündeki DM metinlerinde en yüksek 3-gram benzerliği (ardışık olmayan çiftler)."""
    cut = _day_cut(today, window_days)
    texts = [
        str(m.get("text") or "")
        for m in messages
        if isinstance(m, dict) and str(m.get("day") or "") >= cut and m.get("text")
    ]
    best = 0.0
    pair = None
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            s = ngram_similarity(texts[i], texts[j])
            if s > best:
                best = s
                pair = (texts[i][:40], texts[j][:40])
    return {
        "score": round(best, 3),
        "over_threshold": best >= DM_NGRAM_THRESHOLD,
        "sample_pair": pair,
        "n_messages": len(texts),
    }


def agenda_similarity_score(history: list[dict], today: str) -> dict[str, Any]:
    """history: [{day, signature:list[str]|fingerprint:str}] son günler."""
    cut = _day_cut(today, AGENDA_SIM_DAYS)
    rows = [h for h in history if str(h.get("day") or "") >= cut]
    best = 0.0
    identical_streak = 1
    fps = [h.get("fingerprint") or agenda_fingerprint({"blocks": []}) for h in rows]
    # streak from end
    if fps:
        last = fps[-1]
        identical_streak = 1
        for prev in reversed(fps[:-1]):
            if prev == last:
                identical_streak += 1
            else:
                break
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            sa = rows[i].get("signature") or []
            sb = rows[j].get("signature") or []
            s = jaccard_seq(list(sa), list(sb))
            if s > best:
                best = s
    return {
        "score": round(best, 3),
        "over_threshold": best >= AGENDA_SIM_THRESHOLD,
        "identical_streak": identical_streak,
        "reject_identical": identical_streak >= IDENTICAL_STREAK_REJECT,
        "n_days": len(rows),
    }


def order_category_concentration(orders: list[dict], categories_hint: list[str] | None = None) -> dict[str, Any]:
    """Son siparişlerde kategori/etiket yoğunluğu (max pay)."""
    labels: list[str] = []
    for o in orders[-20:]:
        if not isinstance(o, dict):
            continue
        cat = o.get("category") or o.get("shop") or ""
        item = str(o.get("item") or "")
        label = str(cat).strip().lower() if cat else item.split(" ")[0].lower()
        if label:
            labels.append(label[:40])
    if not labels:
        return {"concentration": 0.0, "top": None, "warn": False, "n": 0}
    c = Counter(labels)
    top, n = c.most_common(1)[0]
    conc = n / float(len(labels))
    return {
        "concentration": round(conc, 3),
        "top": top,
        "warn": conc >= ORDER_CONCENTRATION_WARN and len(labels) >= 4,
        "n": len(labels),
    }


def open_loop_ages(pairs: dict, today: str) -> dict[str, Any]:
    """Açık konuların yaşı — open_loops şu an string; conflict/meta ile yaş tutulabilir.
    Geriye uyum: summaries son gününe göre yaklaşık yaş.
    """
    aged: list[dict] = []
    for k, p in (pairs or {}).items():
        if not isinstance(p, dict):
            continue
        loops = p.get("open_loops") or []
        # structured loops: {topic, since_day}
        for loop in loops:
            if isinstance(loop, dict):
                topic = str(loop.get("topic") or "")
                since = str(loop.get("since_day") or today)
            else:
                topic = str(loop)
                since = str(p.get("last_contact_day") or today)
            try:
                age = (date.fromisoformat(today) - date.fromisoformat(since)).days
            except Exception:
                age = 0
            aged.append({"pair": k, "topic": topic[:80], "age_days": age})
    aged.sort(key=lambda x: -x["age_days"])
    oldest = aged[0]["age_days"] if aged else 0
    return {
        "oldest_days": oldest,
        "warn": oldest >= OPEN_LOOP_AGE_WARN_DAYS,
        "loops": aged[:8],
    }


def director_anti_repeat_hint(recent_days: list[dict]) -> str:
    """recent_days: [{day, signature_preview:str, signature?:list[str]}] en yeni sonda."""
    if not recent_days:
        return ""
    lines = []
    avoid_atoms: list[str] = []
    seen_atoms: set[str] = set()
    for row in recent_days[-3:]:
        prev = str(row.get("signature_preview") or "")[:90]
        lines.append(f"{row.get('day')}: {prev}")
        for item in _variable_signature(list(row.get("signature") or [])):
            _, _, atom_s = str(item).partition(":")
            for a in atom_s.split("+"):
                a = a.strip()
                if a and a not in seen_atoms and a not in ("pc_surf", "mail", "ders", "tel_chat"):
                    seen_atoms.add(a)
                    avoid_atoms.append(a)
    joined = " | ".join(lines)
    suffix = ""
    if avoid_atoms:
        suffix = " — yeni hobi/mekan seç, son günlerdekileri tekrarlama: " + ", ".join(avoid_atoms[:10])
    return ("Son 3 günün ajanda özeti (aynısını yapma): " + joined + suffix)[:420]


CLONE_SIM_DAYS = 3
_ROUTINE_INTENTS = frozenset({
    "sleep", "meal", "kahvalti", "oglen", "oglen_yemegi", "aksam", "aksam_yemegi", "yemek",
    "banyo", "bath", "bakim", "hygiene", "uyanma", "temizlik",
})
_ROUTINE_ATOMS = frozenset({
    "uyu", "ye_masa", "atistir", "tuvalet", "yika", "dus", "dis_fircala", "cilt_bakim",
    "tirnak_kes", "giyin", "yatak_topla", "kahve",
})


def _variable_signature(sig: list[str]) -> list[str]:
    """Zorunlu biyolojik rutin dışı (hobi, dışarı, dinlenme, sosyal, iş) blok imzaları."""
    out: list[str] = []
    for item in sig or []:
        intent, _, atom_s = str(item).partition(":")
        atoms = [a for a in atom_s.split("+") if a]
        if intent.lower() in _ROUTINE_INTENTS or (atoms and all(a in _ROUTINE_ATOMS for a in atoms)):
            continue
        out.append(str(item))
    return out


def reject_similar_agenda(history: list[dict], candidate: dict, today: str) -> str | None:
    """Son 3 günden herhangi biriyle atom imza Jaccard ≥ eşik ise red.

    Zorunlu banyo/öğün/uyku rutini doğal olarak her gün tekrarlanır; hobi/dışarı/boş zaman
    blokları anlamlı ölçüde farklılaştıysa (<0.70) sahte klon reddi üretilmez.
    """
    sig = agenda_atom_signature(candidate)
    if not sig:
        return None
    var_sig = _variable_signature(sig)
    cut = _day_cut(today, CLONE_SIM_DAYS)
    best = 0.0
    best_day = ""
    for h in history:
        day = str(h.get("day") or "")
        if not day or day >= today or day < cut:
            continue
        other = list(h.get("signature") or [])
        s = jaccard_seq(list(sig), other)
        if s >= AGENDA_SIM_THRESHOLD:
            other_var = _variable_signature(other)
            if var_sig and other_var and jaccard_seq(var_sig, other_var) < 0.70:
                continue
        if s > best:
            best = s
            best_day = day
    if best >= AGENDA_SIM_THRESHOLD:
        return f"agenda_similar:{best:.3f}:{best_day}"
    return None


def _note_key(note: str) -> str:
    return " ".join(str(note or "").lower().split())


def agenda_notes(agenda: dict | None) -> list[str]:
    out: list[str] = []
    if not isinstance(agenda, dict):
        return out
    for block in agenda.get("blocks") or []:
        if not isinstance(block, dict):
            continue
        key = _note_key(block.get("note") or "")
        if key:
            out.append(key)
    return out


def reject_copied_notes(history: list[dict], candidate: dict, today: str) -> str | None:
    """Dünkü notların çoğu aynen duruyorsa red."""
    notes = set(agenda_notes(candidate))
    if len(notes) < 3:
        return None
    cut = _day_cut(today, CLONE_SIM_DAYS)
    for row in history or []:
        day = str(row.get("day") or "")
        if not day or day >= today or day < cut:
            continue
        prev = {_note_key(n) for n in (row.get("notes") or []) if _note_key(n)}
        if not prev:
            continue
        copied = notes & prev
        if len(copied) >= 3:
            return f"agenda_copied_notes:{day}:{len(copied)}"
    return None


def reject_clone_agenda(history: list[dict], candidate: dict, today: str) -> str | None:
    ident = reject_identical_agenda(history, candidate, today)
    if ident:
        return ident
    copied = reject_copied_notes(history, candidate, today)
    if copied:
        return copied
    return reject_similar_agenda(history, candidate, today)


def reject_identical_agenda(history: list[dict], candidate: dict, today: str) -> str | None:
    """Aynı fingerprint 2 önceki günle birlikte 3'e tamamlanıyorsa red nedeni."""
    fp = agenda_fingerprint(candidate)
    cut = _day_cut(today, AGENDA_SIM_DAYS)
    recent_fps = [
        h.get("fingerprint")
        for h in history
        if str(h.get("day") or "") >= cut and h.get("day") != today
    ]
    streak = 0
    for prev in reversed(recent_fps):
        if prev == fp:
            streak += 1
        else:
            break
    if streak + 1 >= IDENTICAL_STREAK_REJECT:
        return f"agenda_identical_streak:{streak + 1}"
    return None


def evaluate_report(
    *,
    today: str,
    messages: list[dict],
    agenda_history: list[dict],
    orders: list[dict],
    pairs: dict,
) -> dict[str, Any]:
    """report.json'a yazılacak eşikli özet."""
    dm = dm_ngram_score(messages, today)
    ag = agenda_similarity_score(agenda_history, today)
    ord_c = order_category_concentration(orders)
    loops = open_loop_ages(pairs, today)
    flags = []
    if dm["over_threshold"]:
        flags.append("dm_ngram")
    if ag["over_threshold"]:
        flags.append("agenda_sim")
    if ag["reject_identical"]:
        flags.append("agenda_identical")
    if ord_c["warn"]:
        flags.append("order_concentration")
    if loops["warn"]:
        flags.append("open_loop_age")
    return {
        "day": today,
        "dm_ngram": dm,
        "agenda_sim": ag,
        "order_categories": ord_c,
        "open_loops": {"oldest_days": loops["oldest_days"], "warn": loops["warn"]},
        "flags": flags,
        "ok": len(flags) == 0,
    }
