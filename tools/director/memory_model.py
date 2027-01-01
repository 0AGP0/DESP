#!/usr/bin/env python3
"""L7 — Hafıza bölümleri (§13.10).

Katmanlar:
- günlük digest (mevcut M8)
- haftalık özet: Pazar günü 1 LLM çağrısı; fail → pending/retry (host metni yok, K10)
- yıllık bölüm: doğum gününde 1 LLM çağrısı, ≤400 karakter (K10)

Retrieval (sabit boyut): son digest + son 2 haftalık + son yıllık + yaşam amacı + 3 bond notu.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

MAX_WEEKLY_CHARS = 360
MAX_YEARLY_CHARS = 400
MAX_WEEKLY_KEEP = 12
MAX_YEARLY_KEEP = 20
RETRIEVAL_DIGEST_CHARS = 500
RETRIEVAL_WEEKLY_CHARS = 220
RETRIEVAL_YEARLY_CHARS = 400
RETRIEVAL_GOAL_CHARS = 120
RETRIEVAL_BOND_NOTE_CHARS = 100
RETRIEVAL_REFLECTIONS = 2
RETRIEVAL_REFLECTION_CHARS = 220

WEEKLY_SYSTEM = """Sen DESP karakterisin. Pazar günü geçen haftanın kısa özetini yazıyorsun.
Soft sansür yok; "sakin/huzurlu hafta" cilası sürme. Açık cinsel betimleme yok.

Kurallar:
- Yalnızca verilen digest/olaylara dayan; uydurma.
- ≤360 karakter, Türkçe, tek paragraf.
- Teknik agent_id yazma; isimleri kullan.
- Yalnızca JSON: {"text":str}
"""

YEARLY_SYSTEM = """Sen DESP karakterisin. Doğum gününde bir yıllık hayat bölümü yazıyorsun.

Kurallar:
- Tamamen yaşanmış olaylara dayan; uydurma.
- ≤400 karakter, Türkçe, 1–2 kısa paragraf.
- Teknik agent_id yazma; isimleri kullan.
- "title" boş olamaz (≤80 karakter, sen yaz).
- Yalnızca JSON: {"chapter":str,"title":str}
"""


def empty_memory_ext() -> dict[str, Any]:
    return {
        "weekly": [],   # [{week_end, text}] — yalnız LLM metni
        "yearly": [],   # [{age, day, title, text}]
        "reflections": [],  # [{day, text, importance}] — önem eşiği aşılınca LLM yansıması
        "reflected_upto": None,  # [day, minute] — bu ana kadarki deneyimler yansımaya işlendi
        "last_weekly_end": None,
        "weekly_pending": False,
        "weekly_pending_end": None,
        "year_chapter_pending": False,
        "year_chapter_pending_age": None,
        "year_chapter_pending_day": None,
    }


def ensure_memory_ext(raw: dict | None) -> dict[str, Any]:
    m = empty_memory_ext()
    if isinstance(raw, dict):
        m.update({k: raw[k] for k in m.keys() if k in raw})
        if not isinstance(m.get("weekly"), list):
            m["weekly"] = []
        if not isinstance(m.get("yearly"), list):
            m["yearly"] = []
        if not isinstance(m.get("reflections"), list):
            m["reflections"] = []
        if raw.get("kept_since"):
            m["kept_since"] = str(raw["kept_since"])
            m["kept"] = [r for r in raw.get("kept") or [] if isinstance(r, dict)]
    return m


def week_end_of(day: str) -> str:
    """Haftanın Pazar'ı (ISO: Pazartesi=0 → Pazar=6)."""
    d = date.fromisoformat(day)
    end = d + timedelta(days=(6 - d.weekday()))
    return end.isoformat()


def should_roll_weekly(mem: dict, day: str) -> bool:
    """Pazar günü ve henüz bu hafta için özet yoksa."""
    if date.fromisoformat(day).weekday() != 6:
        return False
    return mem.get("last_weekly_end") != day


def parse_weekly_summary(obj: dict) -> str | None:
    """Haftalık özet yalnız LLM'den (K10). Boş/geçersiz → None (pending/retry)."""
    if not isinstance(obj, dict):
        return None
    text = str(obj.get("text") or obj.get("summary") or "").strip()[:MAX_WEEKLY_CHARS]
    return text or None


def mark_weekly_pending(mem: dict, week_end: str) -> None:
    """Bekleyen haftalık özet işareti (retry için)."""
    mem["weekly_pending"] = True
    mem["weekly_pending_end"] = week_end


def parse_yearly_chapter(obj: dict) -> dict[str, str] | None:
    """Yıllık bölüm: chapter ve title ikisi de LLM'den dolu olmalı; host title uydurmaz (K10)."""
    if not isinstance(obj, dict):
        return None
    chapter = str(obj.get("chapter", "")).strip()[:MAX_YEARLY_CHARS]
    title = str(obj.get("title", "")).strip()[:80]
    if not chapter or not title:
        return None
    return {"chapter": chapter, "title": title}


def mark_year_chapter_pending(mem: dict, age: int, day: str | None = None) -> None:
    """Bekleyen yıllık bölüm işareti. Aynı yaş için tekrar çağrı (retry) ilk günü korur."""
    same = bool(mem.get("year_chapter_pending")) and mem.get("year_chapter_pending_age") == int(age)
    mem["year_chapter_pending"] = True
    mem["year_chapter_pending_age"] = int(age)
    if day and not (same and mem.get("year_chapter_pending_day")):
        mem["year_chapter_pending_day"] = day


def add_weekly(mem: dict, week_end: str, text: str) -> dict:
    """Aynı week_end için tek kayıt (pending retry çifte yazmasın)."""
    row = {"week_end": week_end, "text": text[:MAX_WEEKLY_CHARS]}
    rows = list(mem.get("weekly") or [])
    replaced = False
    for i, prev in enumerate(rows):
        if isinstance(prev, dict) and prev.get("week_end") == week_end:
            rows[i] = row
            replaced = True
            break
    if not replaced:
        rows.append(row)
    mem["weekly"] = rows[-MAX_WEEKLY_KEEP:]
    mem["last_weekly_end"] = week_end
    mem["weekly_pending"] = False
    mem["weekly_pending_end"] = None
    return row


def add_yearly(mem: dict, age: int, day: str, title: str, text: str) -> dict:
    row = {
        "age": int(age),
        "day": day,
        "title": title[:80],
        "text": text[:MAX_YEARLY_CHARS],
    }
    mem.setdefault("yearly", []).append(row)
    mem["yearly"] = mem["yearly"][-MAX_YEARLY_KEEP:]
    mem["year_chapter_pending"] = False
    mem["year_chapter_pending_age"] = None
    mem["year_chapter_pending_day"] = None
    return row


def build_retrieval(
    digest: str,
    mem: dict | None,
    life_goal: dict | None = None,
    bond_notes: list[dict] | None = None,
) -> dict[str, Any]:
    """Director/DM için sabit boyutlu retrieval paketi."""
    m = ensure_memory_ext(mem)
    weekly = list(m.get("weekly") or [])[-2:]
    yearly = list(m.get("yearly") or [])[-1:]
    goal_line = ""
    if isinstance(life_goal, dict) and life_goal.get("status") == "active" and life_goal.get("title"):
        goal_line = f"{life_goal.get('title')} ({float(life_goal.get('progress') or 0.0):.0%})"[:RETRIEVAL_GOAL_CHARS]
    notes = []
    for bn in (bond_notes or [])[:3]:
        if not isinstance(bn, dict):
            continue
        peer = str(bn.get("peer") or bn.get("name") or "")
        note = str(bn.get("note") or "")[:RETRIEVAL_BOND_NOTE_CHARS]
        if peer and note:
            notes.append({"peer": peer, "note": note})
    reflections = list(m.get("reflections") or [])[-RETRIEVAL_REFLECTIONS:]
    return {
        "digest": (digest or "")[:RETRIEVAL_DIGEST_CHARS],
        "weekly": [{"week_end": w.get("week_end"), "text": str(w.get("text", ""))[:RETRIEVAL_WEEKLY_CHARS]} for w in weekly],
        "yearly": [{"age": y.get("age"), "title": y.get("title"), "text": str(y.get("text", ""))[:RETRIEVAL_YEARLY_CHARS]} for y in yearly],
        "reflections": [{"day": r.get("day"), "text": str(r.get("text", ""))[:RETRIEVAL_REFLECTION_CHARS]} for r in reflections],
        "life_goal": goal_line or None,
        "bond_notes": notes,
    }


def retrieval_flat_text(bundle: dict) -> str:
    """Tek string (eski digest yuvasına sığdırılabilir ipucu)."""
    parts = []
    if bundle.get("digest"):
        parts.append(f"Bugün özeti: {bundle['digest']}")
    for w in bundle.get("weekly") or []:
        parts.append(f"Hafta ({w.get('week_end')}): {w.get('text')}")
    for y in bundle.get("yearly") or []:
        parts.append(f"Yıllık [{y.get('age')}]: {y.get('title')} — {y.get('text')}")
    for r in bundle.get("reflections") or []:
        parts.append(f"Yansıma ({r.get('day')}): {r.get('text')}")
    if bundle.get("life_goal"):
        parts.append(f"Amaç: {bundle['life_goal']}")
    for n in bundle.get("bond_notes") or []:
        parts.append(f"{n.get('peer')}: {n.get('note')}")
    return "\n".join(parts)[:1800]


def enrich_director_world(
    snap: dict,
    *,
    digest: str,
    mem: dict | None,
    life_goal: dict | None,
    bond_notes: list[dict],
    agenda_history: list[dict],
) -> dict:
    """Director snapshot'ına L7 retrieval + anti-repeat ipucu ekler."""
    import repetition_model as rpm
    out = dict(snap)
    bundle = build_retrieval(digest, mem, life_goal, bond_notes)
    out["memory_retrieval"] = bundle
    out["agenda_history"] = list(agenda_history or [])
    out["anti_repeat_hint"] = rpm.director_anti_repeat_hint(agenda_history or [])
    return out


# --- Faz 2: önem puanı, yansıma tetikleyicisi, dönüm noktası (Generative Agents 2023 ilhamı) ---
# Her deneyimin 1–10 önem puanı kural tabanlıdır (deterministik, test edilebilir). Metin üretmez.
EPISODE_IMPORTANCE_BASE: dict[str, int] = {
    "agenda": 1, "yemek": 1, "digest": 1, "is": 2, "surf": 2, "feed": 2,
    "dm": 3, "sosyal": 3, "order": 3, "world": 4, "goal": 5, "weekly": 5,
    "career": 6, "life_goal": 6, "yearly": 6, "birthday": 7,
    "rebirth": 9, "crisis": 9, "mourning": 9,
}
EPISODE_IMPORTANCE_REF: dict[str, int] = {
    "career_stay": 2, "career_change": 6, "career_hired": 7, "career_promotion": 7, "career_fired": 8,
    "life_goal_new": 7, "life_goal_milestone": 6, "life_goal_done": 9, "life_goal_lost": 9,
    "crisis_struggle": 9, "crisis_end_life": 10,
}
# Bu türler deneyim değil, damıtılmış kayıttır: önem puanı yansımaya ve dönüm noktasına girmez.
NON_EXPERIENCE_KINDS = ("digest", "weekly", "yearly", "reflection")
MILESTONE_MIN_IMPORTANCE = 6
MILESTONES_KEEP = 40
# Yansıma: işlenmemiş deneyimlerin önem toplamı bu eşiği geçince özetleyici (gün sonu, aynı LLM
# çağrısında) 1–2 cümlelik kişisel yansıma ister. Tipik gün ≈ 30–40 puan (≈10 ajanda bloğu + gezinme
# + DM); eşik 60 → kabaca 1,5–2 günde bir yansıma. Ayarlanabilir sabit.
REFLECTION_THRESHOLD = 60
REFLECTION_EVENTS = 6
REFLECTION_KEEP = 12
MAX_REFLECTION_CHARS = 300


def episode_importance(e: dict) -> int:
    """Deneyimin önem puanı (1–10). Önce yapısal ref, sonra tür; bilinmeyen tür 2 sayılır."""
    ref = str(e.get("ref") or "")
    if ref in EPISODE_IMPORTANCE_REF:
        return EPISODE_IMPORTANCE_REF[ref]
    kind = str(e.get("kind") or "")
    return int(EPISODE_IMPORTANCE_BASE.get(kind, 2))


def _is_milestone(e: dict) -> bool:
    return e.get("kind") not in NON_EXPERIENCE_KINDS and episode_importance(e) >= MILESTONE_MIN_IMPORTANCE


def _episode_key(e: dict) -> tuple[str, int]:
    return (str(e.get("day") or ""), int(e.get("minute") or 0))


def unreflected_experiences(mem: dict | None, episodes: list | None) -> list[dict]:
    """`reflected_upto` ana kadar yapılmış yansımaların dışındaki deneyimler (kronolojik)."""
    m = ensure_memory_ext(mem)
    cur = m.get("reflected_upto")
    cur_key = (str(cur[0]), int(cur[1])) if isinstance(cur, (list, tuple)) and len(cur) == 2 else ("", -1)
    rows = [e for e in list(episodes or []) if e.get("kind") not in NON_EXPERIENCE_KINDS and _episode_key(e) > cur_key]
    return sorted(rows, key=_episode_key)


def reflection_candidates(mem: dict | None, episodes: list | None) -> dict | None:
    """Eşik aşıldıysa {importance_sum, events}; aşılmadıysa None. Olaylar önem sırasıyla (en fazla 6)."""
    items = unreflected_experiences(mem, episodes)
    total = sum(episode_importance(e) for e in items)
    if total < REFLECTION_THRESHOLD:
        return None
    # Önce en yeni, sonra önem (kararlı sıralama): önem eşitse yeni olay üstte
    newest_first = sorted(items, key=_episode_key, reverse=True)
    top = sorted(newest_first, key=episode_importance, reverse=True)
    events = []
    for e in top[:REFLECTION_EVENTS]:
        events.append({
            "day": e.get("day"),
            "minute": int(e.get("minute") or 0),
            "kind": e.get("kind"),
            "importance": episode_importance(e),
            "event": str(e.get("text") or e.get("ref") or "")[:240],
        })
    return {"importance_sum": int(total), "events": events}


def parse_reflection(obj: dict) -> str | None:
    """Yansıma yalnız LLM'den (K10). Boş/geçersiz → None; yapısal alan yok sayılır."""
    if not isinstance(obj, dict):
        return None
    text = str(obj.get("reflection") or "").strip()[:MAX_REFLECTION_CHARS]
    return text or None


def add_reflection(mem: dict, day: str, text: str, importance_sum: int) -> dict:
    """Yansımayı saklar ve imleci gün sonuna taşır (bu güne kadarki deneyimler işlendi)."""
    row = {"day": day, "text": text.strip()[:MAX_REFLECTION_CHARS], "importance": int(importance_sum)}
    mem.setdefault("reflections", []).append(row)
    mem["reflections"] = mem["reflections"][-REFLECTION_KEEP:]
    mem["reflected_upto"] = [day, 1439]
    return row


def timeline_for_web(mem: dict | None, digest: str = "", digest_day: str | None = None,
                     episodes: list | None = None) -> list[dict]:
    """Anılar sekmesi: yalnız damıtılmış kayıtlar — yıllık bölüm, haftalık özet, yansıma, dönüm noktaları.
    Dönüm noktası = önem puanı ≥ MILESTONE_MIN_IMPORTANCE olan deneyim (Faz 2).

    Eskiden son episode'ları ve günlük özeti de basıyordu; bu, Günlük sekmesiyle aynı içeriği
    tekrar ediyordu. Artık `digest` / `digest_day` parametreleri geriye dönük uyumluluk için
    kabul edilir ama kullanılmaz (gün özeti Günlük'te gösterilir).
    """
    m = ensure_memory_ext(mem)
    rows: list[dict] = []
    for y in reversed(list(m.get("yearly") or [])[-5:]):
        rows.append({
            "kind": "yearly",
            "day": y.get("day"),
            "age": y.get("age"),
            "title": y.get("title", ""),
            "text": y.get("text", ""),
        })
    seen_weeks: set[str] = set()
    for w in reversed(list(m.get("weekly") or [])[-6:]):
        we = str(w.get("week_end") or "")
        if we and we in seen_weeks:
            continue
        if we:
            seen_weeks.add(we)
        rows.append({
            "kind": "weekly",
            "day": w.get("week_end"),
            "text": w.get("text", ""),
        })
    for r in reversed(list(m.get("reflections") or [])[-6:]):
        rows.append({
            "kind": "reflection",
            "day": r.get("day"),
            "text": r.get("text", ""),
        })
    since = m.get("kept_since")
    milestones = [e for e in list(episodes or [])
                  if _is_milestone(e) and (not since or str(e.get("day") or "") < since)]
    if since:
        milestones += [{"kind": r.get("kind") or "world", "day": r.get("day"), "minute": 0, "ref": "",
                        "text": kept_text(r)} for r in m.get("kept") or []]
        milestones.sort(key=lambda e: str(e.get("day") or ""))
    milestones = milestones[-MILESTONES_KEEP:]
    for e in reversed(milestones):
        rows.append({
            "kind": "milestone",
            "source_kind": e.get("kind"),
            "day": e.get("day"),
            "minute": e.get("minute"),
            "ref": e.get("ref", ""),
            "text": e.get("text", ""),
        })
    return rows


# --- Karakterin kendi seçtiği anılar ---
KEPT_PER_DAY = 2
KEPT_LIMIT = 60
KEPT_KINDS = {"work": "career", "goal": "life_goal", "money": "goal", "people": "social", "love": "love",
              "loss": "mourning", "pet": "pet", "health": "health", "home": "home", "birthday": "birthday",
              "other": "world"}


def kept_text(r: dict) -> str:
    return f"{r.get('title')}: {r.get('text')}" if r.get("text") else str(r.get("title") or "")


def read_kept(raw: Any) -> list[dict]:
    import content_tone as ct
    out: list[dict] = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("title"), str):
            continue
        title = ct.truncate_natural(r["title"].replace(": ", " - "), 70)
        text = ct.truncate_natural(r.get("text") if isinstance(r.get("text"), str) else "", 200)
        if not title or ct.refuses_chat_content(f"{title} {text}"):
            continue
        kind = str(r.get("kind") or "other").strip().lower()
        out.append({"title": title, "text": text, "kind": kind if kind in KEPT_KINDS else "other"})
    return out[:KEPT_PER_DAY]


def keep_memories(mem: dict, day: str, rows: list[dict]) -> None:
    """O gün karakterin saklamayı seçtiği anılar. Boş liste de bir seçimdir."""
    mem.setdefault("kept_since", day)
    old = [r for r in mem.get("kept") or [] if r.get("day") != day]
    seen = {str(r.get("title") or "").casefold() for r in old}
    new = [{"day": day, "title": r["title"], "text": r.get("text", "")[:160], "kind": KEPT_KINDS.get(r.get("kind"), "world")}
           for r in rows if r["title"].casefold() not in seen]
    mem["kept"] = sorted(old + new, key=lambda r: str(r.get("day") or ""))[-KEPT_LIMIT:]


def _ago(a: Any, b: str) -> str:
    try:
        n = (date.fromisoformat(b) - date.fromisoformat(str(a))).days
    except (TypeError, ValueError):
        return ""
    return "bugün" if n <= 0 else "dün" if n == 1 else f"{n} gün önce"


def recall(mem: dict | None, day: str) -> dict:
    """Sonraki kararlara taşınan anılar ve dersler."""
    m = ensure_memory_ext(mem)

    def line(d, t, n):
        when = _ago(d, day)
        return (f"{when}: " if when else "") + str(t)[:n]

    out = {
        "anılar": [line(r.get("day"), kept_text(r), 180) for r in (m.get("kept") or [])[-5:]],
        "dersler": [line(r.get("day"), r.get("text"), 220) for r in m["reflections"][-3:] if r.get("text")],
    }
    if m["weekly"]:
        out["geçen_hafta"] = str(m["weekly"][-1].get("text") or "")[:240]
    if m["yearly"]:
        y = m["yearly"][-1]
        out["geçen_yıl"] = f"{y.get('title')}: {y.get('text')}"[:260]
    return {k: v for k, v in out.items() if v}
