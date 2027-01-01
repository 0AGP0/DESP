#!/usr/bin/env python3
"""M8/M9/L7 ilişki ve hafıza deposu (§10.3, §10.6, §11.4, §13.10).

Canlı yol: her taraf ilişkiyi kendi gözünden yazar (`sides`, `set_side`).
Aşağıdaki sabit puan kuralları yalnız çevrimdışı uzun simülasyonda kalır.

Kapsam:
- Çift bazlı bond [-100, 100] (başlangıç 0), aşama: cold…close + sırdaş (≥90)
- Host taban bond kuralı (karşılıklı yanıt +1, günde en fazla +3; 3 gün cevapsız -1)
  + LLM ton etiketi (warm/neutral/cold/hurt, en fazla ±8)
- L7: aynı gün 2× hurt → çatışma; 7 gün onarılmazsa bond tavanı düşer; ilişki unvanı
- Bond decay: 7 oyun günü temas yoksa -1/gün, alt sınır -20 (T14)
- Açık konular (open_loops): çift başına en fazla 3 (topic + since_day)
- Agent: günlük digest + haftalık/yıllık bölümler + episode (30 gün ham)
- Tekrar: son 30 açılış/mesaj kelime örtüşmesi + L7 ajanda history
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOCIAL_PATH = ROOT / "state" / "social_state.json"

BOND_MIN = -100
BOND_MAX = 100
DECAY_INACTIVE_DAYS = 7
DECAY_FLOOR = -20
HOST_DAILY_REPLY_CAP = 3
DAILY_TONE_CAP_POS = 6
DAILY_TONE_CAP_NEG = -8
TONE_DELTA = {
    "warm": 2,
    "neutral": 0,
    "cold": -3,
    "hurt": -5,
}
TONE_MAX_ABS = 8
MAX_OPEN_LOOPS = 3
MAX_DIGEST_CHARS = 500
MAX_EPISODE_DAYS = 30
RECENT_WINDOW = 30
OVERLAP_THRESHOLD = 0.72  # Jaccard kelime örtüşmesi eşiği
CONFIDANT_BOND = 90  # sırdaş
CONFLICT_HURT_COUNT = 2
CONFLICT_RESOLVE_DAYS = 7
CONFLICT_BOND_CAP = 70  # onarılmaz çatışma sonrası tavan
BIRTHDAY_BOND_DELTA = 1
MAX_SIDE_LABEL = 40
MAX_SIDE_MEMORY = 600

_WORD_RE = re.compile(r"[a-zçğıöşü0-9]+", re.IGNORECASE)
_TR_LOWER = str.maketrans("IİÇĞÖŞÜ", "ıiçğöşü")


def pair_key(a: str, b: str) -> str:
    x, y = sorted([a, b])
    return f"{x}__{y}"


def clamp_bond(val: int) -> int:
    return max(BOND_MIN, min(BOND_MAX, int(val)))


def bond_stage(bond: int) -> str:
    """§11.4 + L7 sırdaş (≥90)."""
    if bond < -10:
        return "cold"
    if bond <= 9:
        return "stranger"
    if bond <= 29:
        return "acquaintance"
    if bond <= 59:
        return "friend"
    if bond < CONFIDANT_BOND:
        return "close"
    return "sırdaş"


def stage_guidance(stage: str) -> str:
    return {
        "cold": "Soğuk/mesafeli; kısa, temkinli cevap ver, samimi olma.",
        "stranger": "Yabancı; nazik ama kişisel sır/derin dert paylaşma.",
        "acquaintance": "Tanıdık; günlük sohbet rahat, ağır sırlar henüz yok.",
        "friend": "Arkadaş; samimi, önceki konuları hatırlar ve sorar.",
        "close": "Yakın arkadaş; içten, dert/sırrını paylaşır, doğrudan konuşur.",
        "sırdaş": "Sırdaş; en derin güven, kırgınlıklar ağır yaralar, onarım önemli.",
    }.get(stage, "")


def normalize_words(text: str) -> set[str]:
    lowered = text.translate(_TR_LOWER).lower()
    return {w for w in _WORD_RE.findall(lowered) if len(w) >= 2}


def word_overlap(a: str, b: str) -> float:
    wa, wb = normalize_words(a), normalize_words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def is_repetitive(text: str, recent_texts: list[str], threshold: float = OVERLAP_THRESHOLD) -> str | None:
    """Son 30 açılış/mesajla yüksek kelime örtüşmesi varsa eşleşen metni döner."""
    folded = (text or "").strip().casefold()
    for prev in recent_texts[-RECENT_WINDOW:]:
        if (prev or "").strip().casefold() == folded and folded:
            return prev
    w = normalize_words(text)
    if len(w) < 3:
        return None
    for prev in recent_texts[-RECENT_WINDOW:]:
        if word_overlap(text, prev) >= threshold:
            return prev
    return None


def _trim_sentences(text: str, max_sentences: int = 3) -> str:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    return " ".join(parts[:max_sentences])


class SocialState:
    """Kalıcı sosyal grafik + hafıza durumu."""

    def __init__(self, path: Path = DEFAULT_SOCIAL_PATH):
        self.path = path
        self.data = self._load()

    def _load(self) -> dict:
        import json_store as jstore

        empty = {
            "pairs": {},
            "agents": {},
            "recent_openings": [],
            "recent_messages": [],
        }
        if self.path.exists():
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(d, dict):
                    raise ValueError("social root not dict")
                d.setdefault("pairs", {})
                d.setdefault("agents", {})
                d.setdefault("recent_openings", [])
                d.setdefault("recent_messages", [])
                return d
            except Exception:
                jstore.aside_corrupt(self.path)
        return empty

    def save(self) -> None:
        import json_store as jstore

        jstore.atomic_write_json(self.path, self.data)

    # ---- Çift (pair) işlemleri ----

    def get_pair(self, a: str, b: str) -> dict:
        k = pair_key(a, b)
        p = self.data["pairs"].get(k)
        if p is None:
            p = {
                "pair": sorted([a, b]),
                "bond": 0,
                "bond_cap": None,  # L7: çatışma sonrası tavan
                "last_contact_day": None,
                "last_decay_day": None,
                "daily_host_reply_gain": {},  # {day: int}
                "daily_hurt_count": {},  # {day: int} L7
                "unanswered_since_day": None,
                "response_speed_min": 8.0,  # EMA dakika (karşılıklılık profili)
                "open_loops": [],  # max 3: str | {topic, since_day}
                "notes": {},  # {agent_id: "≤3 cümle not"}
                "summaries": [],  # [{day, text}] son 30 gün
                "conflict": None,  # {started_day, resolved_day}
                "relationship_title": None,  # L7 LLM 1 satır
                "title_pending": False,
            }
            self.data["pairs"][k] = p
        else:
            p.setdefault("bond_cap", None)
            p.setdefault("daily_hurt_count", {})
            p.setdefault("conflict", None)
            p.setdefault("relationship_title", None)
            p.setdefault("title_pending", False)
        return p

    def bond_of(self, a: str, b: str) -> int:
        """a'nın b'ye yakınlığı. Taraflı kayıt yoksa eski ortak puan."""
        p = self.get_pair(a, b)
        side = (p.get("sides") or {}).get(a)
        if isinstance(side, dict) and side.get("bond") is not None:
            return int(side["bond"])
        return int(p["bond"])

    # ---- Taraflı ilişki: her karakter kendi gözünden yazar ----

    def has_sides(self, a: str, b: str) -> bool:
        p = self.data["pairs"].get(pair_key(a, b)) or {}
        return bool(p.get("sides"))

    def side_of(self, owner: str, peer: str) -> dict:
        """owner'ın peer hakkındaki görüşü (kopya). Kayıt yoksa eski ortak alanlardan okunur."""
        p = self.get_pair(owner, peer)
        side = (p.get("sides") or {}).get(owner)
        if isinstance(side, dict):
            return {
                "bond": int(side.get("bond") or 0),
                "label": str(side.get("label") or ""),
                "tension": bool(side.get("tension")),
                "memory": str(side.get("memory") or ""),
                "impression": str(side.get("impression") or ""),
                "topics": list(side.get("topics") or []),
                "day": side.get("day"),
            }
        conf = p.get("conflict")
        return {
            "bond": int(p.get("bond") or 0),
            "label": str(p.get("relationship_title") or ""),
            "tension": bool(isinstance(conf, dict) and not conf.get("resolved_day")),
            "memory": "",
            "topics": self.open_loop_topics(owner, peer),
            "day": None,
        }

    def set_side(self, owner: str, peer: str, day: str, *, bond: int | None = None,
                 label: str | None = None, tension: bool | None = None,
                 memory: str | None = None, topics: list[str] | None = None,
                 feeling: str | None = None, impression: str | None = None) -> dict:
        """Karakterin kendi yazdığı ilişkiyi saklar. Verilmeyen alan aynı kalır."""
        p = self.get_pair(owner, peer)
        if not p.get("sides"):
            p["sides"] = {owner: self.side_of(owner, peer), peer: self.side_of(owner, peer)}
            p["bond_cap"] = None
            p["conflict"] = None
            p["title_pending"] = False
        side = p["sides"].setdefault(owner, {"bond": 0, "label": "", "tension": False, "memory": "", "topics": []})
        if side.get("day") != day or "day_start" not in side:
            side["day_start"] = int(side.get("bond") or 0)
        if bond is not None:
            side["bond"] = clamp_bond(bond)
        if label:
            side["label"] = label.strip()[:MAX_SIDE_LABEL]
        if tension is not None:
            side["tension"] = bool(tension)
        if impression is not None:
            side["impression"] = impression.strip()[:180]
        if memory:
            side["memory"] = memory.strip()[:MAX_SIDE_MEMORY]
        if topics is not None:
            side["topics"] = [str(t).strip()[:80] for t in topics if str(t).strip()][:MAX_OPEN_LOOPS]
        side["day"] = day
        if feeling:
            self.set_bond_note(owner, peer, feeling, day=day, stage=bond_stage(int(side.get("bond") or 0)))
        vals = [int(s.get("bond") or 0) for s in p["sides"].values()]
        p["bond"] = clamp_bond(round(sum(vals) / len(vals)))
        return dict(side)

    def bond_at_day_start(self, owner: str, peer: str, day: str) -> int:
        side = (self.get_pair(owner, peer).get("sides") or {}).get(owner) or {}
        if side.get("day") == day and side.get("day_start") is not None:
            return int(side["day_start"])
        return self.bond_of(owner, peer)

    def relation_view(self, owner: str, peer: str) -> dict:
        """API için owner gözünden ilişki."""
        p = self.get_pair(owner, peer)
        side = self.side_of(owner, peer)
        return {
            "bond": side["bond"],
            "peer_bond": self.bond_of(peer, owner),
            "stage": bond_stage(side["bond"]),
            "note": self.get_bond_note(owner, peer, include_meta=False),
            "open_loops": side["topics"],
            "relationship_title": side["label"] or None,
            "last_contact_day": p.get("last_contact_day"),
            "conflict": side["tension"],
        }

    def stage_of(self, a: str, b: str) -> str:
        return bond_stage(self.bond_of(a, b))

    def record_mutual_reply(self, a: str, b: str, day: str, response_delay_min: float | None = None) -> int:
        """Karşılıklı yanıt teması kaydeder. Bağ yalnız ton ile değişir."""
        p = self.get_pair(a, b)
        p["last_contact_day"] = day
        p["unanswered_since_day"] = None
        if response_delay_min is not None and response_delay_min >= 0:
            prev = float(p.get("response_speed_min", 8.0))
            p["response_speed_min"] = round(0.7 * prev + 0.3 * min(240.0, float(response_delay_min)), 1)
        return int(p["bond"])

    def mark_contact(self, a: str, b: str, day: str) -> None:
        p = self.get_pair(a, b)
        p["last_contact_day"] = day
        if p.get("unanswered_since_day") is None:
            p["unanswered_since_day"] = day

    def _apply_bond_cap(self, p: dict) -> None:
        cap = p.get("bond_cap")
        if cap is not None and int(p["bond"]) > int(cap):
            p["bond"] = int(cap)

    def apply_tone(self, a: str, b: str, tone: str | None, custom_delta: int | None = None,
                   day: str | None = None) -> int:
        """LLM ton etiketi: warm/neutral/cold/hurt, ±8 tavanı + çift başına günlük ton tavanı ([-8, +6]).
        L7: aynı gün 2× hurt → çatışma açık konusu; warm ile onarım."""
        if custom_delta is not None:
            delta = max(-TONE_MAX_ABS, min(TONE_MAX_ABS, int(custom_delta)))
        else:
            delta = TONE_DELTA.get(str(tone or "neutral").lower(), 0)
        p = self.get_pair(a, b)
        tone_l = str(tone or "neutral").lower()
        if day is not None and delta != 0:
            gains = p.setdefault("daily_tone_gain", {})
            cur = int(gains.get(day, 0))
            if delta > 0:
                allowed = max(0, DAILY_TONE_CAP_POS - cur)
                delta = min(delta, allowed)
            else:
                allowed = min(0, DAILY_TONE_CAP_NEG - cur)
                delta = max(delta, allowed)
            gains[day] = cur + delta
        p["bond"] = clamp_bond(p["bond"] + delta)
        self._apply_bond_cap(p)

        if day is not None and tone_l == "hurt" and delta < 0:
            hc = p.setdefault("daily_hurt_count", {})
            hc[day] = int(hc.get(day, 0)) + 1
            if hc[day] >= CONFLICT_HURT_COUNT and not (p.get("conflict") and not p["conflict"].get("resolved_day")):
                # Yalnız yapısal bayrak; sabit metin/açık konu yok (UI Çatışma rozeti gösterir).
                p["conflict"] = {"started_day": day, "resolved_day": None}
        if day is not None and tone_l == "warm" and p.get("conflict") and not p["conflict"].get("resolved_day"):
            p["conflict"]["resolved_day"] = day
            p["bond_cap"] = None  # onarım sonrası tavan kalkar (Faz 6)
        # sırdaş eşiği → unvan üretimi beklesin
        if int(p["bond"]) >= CONFIDANT_BOND and not p.get("relationship_title"):
            p["title_pending"] = True
        return int(p["bond"])

    def apply_daily_decay(self, today: str) -> list[dict]:
        """7 oyun günü temas yoksa -1/gün (alt sınır -20); 3 gün cevapsız -1. (T14)"""
        t_date = date.fromisoformat(today)
        changes = []
        for k, p in self.data["pairs"].items():
            if p.get("last_decay_day") == today or p.get("sides"):
                continue
            p["last_decay_day"] = today
            old = int(p["bond"])
            last = p.get("last_contact_day")
            if last:
                gap = (t_date - date.fromisoformat(last)).days
                if gap >= DECAY_INACTIVE_DAYS and p["bond"] > DECAY_FLOOR:
                    p["bond"] = max(DECAY_FLOOR, p["bond"] - 1)
            unans = p.get("unanswered_since_day")
            if unans:
                ugap = (t_date - date.fromisoformat(unans)).days
                if ugap >= 3:
                    p["bond"] = clamp_bond(p["bond"] - 1)
                    p["unanswered_since_day"] = today  # bir kez daha 3 gün sayması için
            # L7: çözülmemiş çatışma 7 gün → bond tavanı
            conf = p.get("conflict")
            if isinstance(conf, dict) and not conf.get("resolved_day") and conf.get("started_day"):
                try:
                    age = (t_date - date.fromisoformat(conf["started_day"])).days
                except Exception:
                    age = 0
                if age >= CONFLICT_RESOLVE_DAYS:
                    p["bond_cap"] = CONFLICT_BOND_CAP
                    self._apply_bond_cap(p)
            if p["bond"] != old:
                changes.append({"pair": k, "old": old, "new": int(p["bond"])})
        return changes

    @staticmethod
    def _loop_topic(loop) -> str:
        if isinstance(loop, dict):
            return str(loop.get("topic") or "")
        return str(loop or "")

    OPEN_LOOP_TTL_DAYS = 10

    def add_open_loop(self, a: str, b: str, topic: str, since_day: str | None = None) -> None:
        topic = topic.strip()[:120]
        if not topic:
            return
        p = self.get_pair(a, b)
        loops: list = p.setdefault("open_loops", [])
        open_loops = [x for x in loops if not (isinstance(x, dict) and x.get("status") == "expired")]
        if any(word_overlap(topic, self._loop_topic(x)) >= 0.65 for x in open_loops):
            return
        day0 = since_day or p.get("last_contact_day") or ""
        lid = f"ol-{abs(hash(topic + day0 + a + b)) % 10_000_000:07d}"
        loops.append({
            "id": lid,
            "topic": topic,
            "created_day": day0,
            "since_day": day0,
            "status": "open",
        })
        open_loops = [x for x in loops if not (isinstance(x, dict) and x.get("status") == "expired")]
        if len(open_loops) > MAX_OPEN_LOOPS:
            drop = open_loops[:-MAX_OPEN_LOOPS]
            drop_ids = {id(x) for x in drop}
            p["open_loops"] = [x for x in loops if id(x) not in drop_ids]

    def close_open_loop(self, a: str, b: str, topic: str) -> bool:
        topic = topic.strip()
        if not topic:
            return False
        p = self.get_pair(a, b)
        loops: list = p.setdefault("open_loops", [])
        for i, x in enumerate(loops):
            if isinstance(x, dict) and x.get("id") == topic:
                loops.pop(i)
                return True
            xt = self._loop_topic(x)
            if topic.lower() in xt.lower() or word_overlap(topic, xt) >= 0.45:
                loops.pop(i)
                return True
        return False

    def expire_open_loops(self, a: str, b: str, day: str) -> int:
        """TTL aşan open → status=expired (prompt dışı; silme yok — denetim/UI)."""
        try:
            today = date.fromisoformat(str(day)[:10])
        except Exception:
            return 0
        p = self.get_pair(a, b)
        loops: list = p.setdefault("open_loops", [])
        n = 0
        kept = []
        for x in loops:
            if not isinstance(x, dict):
                # Eski string format → dict'e yükselt; created_day yoksa bugün say (TTL başlar)
                topic = str(x).strip()[:80]
                if not topic:
                    continue
                kept.append({
                    "id": f"legacy-{len(kept)}",
                    "topic": topic,
                    "created_day": str(day)[:10],
                    "status": "open",
                })
                continue
            if x.get("status") == "expired":
                kept.append(x)  # kayıt kalsın; prompt filtresi status==expired ile eler
                continue
            created = str(x.get("created_day") or x.get("since_day") or "")
            try:
                age = (today - date.fromisoformat(created[:10])).days
            except Exception:
                # Boş/bozuk gün → TTL işlemezdi; created_day'i bugüne sabitle
                x["created_day"] = str(day)[:10]
                age = 0
            if age > self.OPEN_LOOP_TTL_DAYS:
                x = dict(x)
                x["status"] = "expired"
                x["expired_day"] = str(day)[:10]
                n += 1
            kept.append(x)
        p["open_loops"] = kept
        return n

    def set_relationship_title(self, a: str, b: str, title: str) -> None:
        p = self.get_pair(a, b)
        cleaned = title.strip()[:80]
        if cleaned:
            p["relationship_title"] = cleaned
            p["title_pending"] = False

    def birthday_bond_boost(self, birthday_id: str, peer_ids: list[str], day: str) -> list[dict]:
        """L7: doğum gününde peer bond +1 (tavan/cap uygulanır)."""
        out = []
        for pid in peer_ids:
            if pid == birthday_id:
                continue
            p = self.get_pair(birthday_id, pid)
            old = int(p["bond"])
            p["bond"] = clamp_bond(old + BIRTHDAY_BOND_DELTA)
            self._apply_bond_cap(p)
            if int(p["bond"]) != old:
                out.append({"peer": pid, "bond": int(p["bond"])})
        return out

    def record_agenda_history(self, agent_id: str, day: str, agenda: dict | None) -> None:
        """L7 tekrar: ajanda imzası geçmişi."""
        import repetition_model as rpm
        ag = self.get_agent(agent_id)
        hist = ag.setdefault("agenda_history", [])
        sig = rpm.agenda_atom_signature(agenda)
        fp = rpm.agenda_fingerprint(agenda)
        hist = [h for h in hist if h.get("day") != day]
        hist.append({
            "day": day,
            "signature": sig,
            "fingerprint": fp,
            "signature_preview": " → ".join(sig[:6])[:120],
            "notes": rpm.agenda_notes(agenda),
        })
        # 14 gün tut
        cut = (date.fromisoformat(day) - timedelta(days=14)).isoformat()
        ag["agenda_history"] = [h for h in hist if h.get("day", day) >= cut]

    def agenda_history_of(self, agent_id: str) -> list[dict]:
        return list(self.get_agent(agent_id).get("agenda_history") or [])

    def open_loop_topics(self, a: str, b: str) -> list[str]:
        return [
            self._loop_topic(x)
            for x in self.get_pair(a, b).get("open_loops", [])
            if not (isinstance(x, dict) and x.get("status") == "expired")
        ]

    def set_bond_note(self, owner_id: str, peer_id: str, note: str,
                      day: str | None = None, stage: str | None = None) -> None:
        p = self.get_pair(owner_id, peer_id)
        cleaned = _trim_sentences(note, 3)[:320]
        if cleaned:
            st = stage or bond_stage(int(p.get("bond", 0)))
            p.setdefault("notes", {})[owner_id] = {
                "text": cleaned,
                "day": day or p.get("last_contact_day"),
                "stage_at_write": st,
            }

    def get_bond_note(self, owner_id: str, peer_id: str, *, include_meta: bool = True) -> str:
        raw = self.get_pair(owner_id, peer_id).get("notes", {}).get(owner_id, "")
        if isinstance(raw, dict):
            text = str(raw.get("text") or "")
            if not include_meta:
                return text
            d = raw.get("day")
            st = raw.get("stage_at_write")
            if d or st:
                return f"{text} [not:{d or '?'}|{st or '?'}]"
            return text
        text = str(raw or "")
        if not include_meta and "[not:" in text:
            text = re.sub(r"\s*\[not:[^\]]*\]\s*$", "", text).strip()
        return text

    def add_conversation_summary(self, a: str, b: str, day: str, summary: str) -> None:
        summary = summary.strip()[:200]
        if not summary:
            return
        p = self.get_pair(a, b)
        p.setdefault("summaries", []).append({"day": day, "text": summary})

    # ---- Agent hafızası ----

    def get_agent(self, agent_id: str, fallback_digest: str = "") -> dict:
        ag = self.data["agents"].get(agent_id)
        if ag is None:
            ag = {
                "digest": fallback_digest[:MAX_DIGEST_CHARS],
                "digest_day": None,
                "episodes": [],  # [{day, minute, kind, text}]
                "wall_posts": [],  # K8 profil akışı [{day, kind, text}]
                "memory": {  # L7
                    "weekly": [],
                    "yearly": [],
                    "last_weekly_end": None,
                    "year_chapter_pending": False,
                    "year_chapter_pending_age": None,
                },
                "agenda_history": [],
            }
            self.data["agents"][agent_id] = ag
        else:
            ag.setdefault("wall_posts", [])
            ag.setdefault("memory", {
                "weekly": [], "yearly": [], "last_weekly_end": None,
                "year_chapter_pending": False, "year_chapter_pending_age": None,
            })
            ag.setdefault("agenda_history", [])
        return ag

    def memory_of(self, agent_id: str) -> dict:
        import memory_model as memm
        ag = self.get_agent(agent_id)
        ag["memory"] = memm.ensure_memory_ext(ag.get("memory"))
        return ag["memory"]

    def add_wall_post(self, agent_id: str, day: str, kind: str, text: str) -> None:
        """K8 profil akışı: yaşam olayından kısa durum kaydı (ek LLM maliyeti yok)."""
        cleaned = text.strip()[:160]
        if not cleaned:
            return
        ag = self.get_agent(agent_id)
        if getattr(self, "hold_day", None) == day and kind != "world_news":
            self._hold(ag, {"day": day, "wall": kind, "text": cleaned})
            return
        posts = ag.setdefault("wall_posts", [])
        # Idempotency: aynı gün aynı metin bir kez (restart / tekrar start_day).
        if any(p.get("day") == day and p.get("text") == cleaned for p in posts):
            return
        posts.append({"day": day, "kind": kind, "text": cleaned})
        ag["wall_posts"] = posts[-30:]

    def recent_wall_posts(self, agent_id: str, limit: int = 3) -> list[dict]:
        return list(self.get_agent(agent_id).get("wall_posts", [])[-limit:])

    def set_digest(self, agent_id: str, day: str, digest: str) -> None:
        ag = self.get_agent(agent_id)
        ag["digest"] = digest.strip()[:MAX_DIGEST_CHARS]
        ag["digest_day"] = day

    def get_digest(self, agent_id: str, fallback_digest: str = "") -> str:
        ag = self.get_agent(agent_id, fallback_digest)
        return ag.get("digest") or fallback_digest[:MAX_DIGEST_CHARS]

    @staticmethod
    def _hold(ag: dict, row: dict) -> None:
        held = ag.setdefault("held_events", [])
        if row not in held:
            held.append(row)

    def has_held_events(self, agent_id: str) -> bool:
        return bool(self.get_agent(agent_id).get("held_events"))

    def release_held_events(self, agent_id: str, day: str, minute: int) -> int:
        """Gün dönümünde bekletilen olayları karakterin uyandığı dakikaya yazar."""
        held = self.get_agent(agent_id).pop("held_events", None) or []
        prev, self.hold_day = getattr(self, "hold_day", None), None
        try:
            for r in held:
                if r.get("wall"):
                    self.add_wall_post(agent_id, day, r["wall"], r.get("text") or "")
                else:
                    self.add_episode(agent_id, day, minute, r["kind"], r.get("text") or "",
                                     room=r.get("room"), channel=r.get("channel"),
                                     ref=r.get("ref"), lines=r.get("lines"))
        finally:
            self.hold_day = prev
        return len(held)

    def add_episode(
        self,
        agent_id: str,
        day: str,
        minute: int,
        kind: str,
        text: str,
        *,
        room: str | None = None,
        channel: str | None = None,
        ref: str | None = None,
        lines: list[str] | None = None,
        block_id: str | None = None,
        parent_block_id: str | None = None,
        whole_lines: bool = False,
    ) -> None:
        """Episode. `ref`: host olayları için kısa yapısal kod (metin yerine; etiket UI sözlüğünde)."""
        ag = self.get_agent(agent_id)
        # ref upsert: aynı gün+ref+text yoksa yeni; aynı metin varsa üzerine yaz.
        # mourning:friend gibi tür kodları aynı gün iki kişiyi ezmesin (metin ayırır).
        eps = ag.setdefault("episodes", [])
        ref_s = str(ref)[:64] if ref else None
        text_s = (text or "").strip()[:240]
        if getattr(self, "hold_day", None) == day and kind != "surf" and ref_s != "crisis_end_life":
            self._hold(ag, {"day": day, "kind": kind, "text": text_s, "ref": ref_s,
                            "room": room, "channel": channel, "lines": lines})
            return

        def _clean(rows: list[str]) -> list[str]:
            kept = [str(l).strip() for l in rows if str(l or "").strip()]
            return kept if whole_lines else [l[:180] for l in kept][:8]
        if ref_s:
            for i, old in enumerate(eps):
                if (
                    old.get("day") == day
                    and old.get("ref") == ref_s
                    and (old.get("text") or "") == text_s
                ):
                    ep = dict(old)
                    ep.update({
                        "minute": int(minute),
                        "kind": kind,
                        "text": text_s,
                    })
                    if room:
                        ep["room"] = str(room)[:32]
                    if channel:
                        ep["channel"] = str(channel)[:24]
                    if lines is not None:
                        clean = _clean(lines)
                        if clean:
                            ep["lines"] = clean
                        else:
                            ep.pop("lines", None)
                    if block_id:
                        ep["block_id"] = str(block_id)[:96]
                    if parent_block_id:
                        ep["parent_block_id"] = str(parent_block_id)[:96]
                    eps[i] = ep
                    return
        ep: dict = {
            "day": day,
            "minute": int(minute),
            "kind": kind,
            "text": text_s,
        }
        if ref_s:
            ep["ref"] = ref_s
        if room:
            ep["room"] = str(room)[:32]
        if channel:
            ep["channel"] = str(channel)[:24]
        if lines:
            clean = _clean(lines)
            if clean:
                ep["lines"] = clean
        if block_id:
            ep["block_id"] = str(block_id)[:96]
        if parent_block_id:
            ep["parent_block_id"] = str(parent_block_id)[:96]
        eps.append(ep)

    def fill_episode_lines(self, agent_id: str, day: str, block_id: str, lines: list[str]) -> bool:
        """Var olan günlük satırına eksik adımları yazar. Dolu satırı değiştirmez."""
        clean = [str(l).strip()[:180] for l in (lines or []) if str(l or "").strip()][:8]
        if not clean or not block_id:
            return False
        for ep in self.get_agent(agent_id).get("episodes") or []:
            if ep.get("day") != day or ep.get("block_id") != block_id:
                continue
            if ep.get("lines"):
                return False
            ep["lines"] = clean
            return True
        return False

    def add_rich_events(self, agent_id: str, day: str, rich_events: list[dict] | None) -> int:
        """Zengin olayları (başlık + kırılım satırları) ref üzerinden idempotent olarak günlüğe ekler."""
        ag = self.get_agent(agent_id)
        seen = {
            e.get("ref")
            for e in (ag.get("episodes") or [])
            if e.get("day") == day and e.get("ref")
        }
        seen |= {e.get("ref") for e in (ag.get("held_events") or []) if e.get("day") == day and e.get("ref")}
        n = 0
        for ev in rich_events or []:
            if not isinstance(ev, dict):
                continue
            ref = str(ev.get("ref") or "").strip()[:64]
            if ref and ref in seen:
                continue
            self.add_episode(
                agent_id,
                day,
                int(ev.get("minute") or 0),
                str(ev.get("kind") or "world"),
                str(ev.get("title") or ""),
                room=ev.get("room"),
                channel=ev.get("channel"),
                ref=ref or None,
                lines=ev.get("lines"),
            )
            if ref:
                seen.add(ref)
            n += 1
        return n

    def add_world_events(self, agent_id: str, day: str, events: list[str] | None, minute: int = 0) -> int:
        """world_sim.step_day / apply_sleep_for_day olay kodları → yapısal episode (metin yok, duvara yazılmaz)."""
        n = 0
        for code in events or []:
            code = str(code or "").strip()
            if not code:
                continue
            self.add_episode(agent_id, day, minute, "world", "", ref=code)
            n += 1
        return n

    def prune_old_records(self, today: str, keep_days: int = MAX_EPISODE_DAYS) -> int:
        """30 oyun gününden eski ham episode budar; dönüm noktası (milestone) saklanır."""
        cutoff = (date.fromisoformat(today) - timedelta(days=keep_days)).isoformat()
        milestone_kinds = {
            "birthday", "career", "career_hired", "career_promotion", "life_goal",
            "mourning", "rebirth", "crisis", "life_goal_done", "life_goal_lost",
        }
        milestone_ref_prefixes = (
            "birthday:", "career_", "life_goal", "mourning:", "rebirth", "crisis_",
        )
        removed = 0
        for ag in self.data["agents"].values():
            eps = ag.get("episodes", [])
            kept = []
            for e in eps:
                if e.get("day", today) >= cutoff:
                    kept.append(e)
                    continue
                kind = str(e.get("kind") or "")
                ref = str(e.get("ref") or "")
                if kind in milestone_kinds or any(ref.startswith(p) for p in milestone_ref_prefixes):
                    kept.append(e)  # dönüm noktası kalıcı
                else:
                    removed += 1
            ag["episodes"] = kept
            wps = ag.get("wall_posts", [])
            kept_w = [w for w in wps if w.get("day", today) >= cutoff]
            removed += len(wps) - len(kept_w)
            ag["wall_posts"] = kept_w
        for p in self.data["pairs"].values():
            sums = p.get("summaries", [])
            kept_s = [s for s in sums if s.get("day", today) >= cutoff]
            removed += len(sums) - len(kept_s)
            p["summaries"] = kept_s
            # eski daily_host_reply_gain ve daily_tone_gain kayıtlarını temizle
            gains = p.get("daily_host_reply_gain", {})
            p["daily_host_reply_gain"] = {d: v for d, v in gains.items() if d >= cutoff}
            tgains = p.get("daily_tone_gain", {})
            p["daily_tone_gain"] = {d: v for d, v in tgains.items() if d >= cutoff}
            hurts = p.get("daily_hurt_count", {})
            p["daily_hurt_count"] = {d: v for d, v in hurts.items() if d >= cutoff}
        return removed

    # ---- Tekrar kontrolü ----

    def _repeat_pool(self, agent_id: str | None, is_opening: bool) -> list:
        key = "recent_openings" if is_opening else "recent_messages"
        if agent_id:
            ag = self.get_agent(agent_id)
            pool = ag.setdefault(key, [])
            if not isinstance(pool, list):
                pool = []
                ag[key] = pool
            return pool
        return self.data[key]

    def check_repetition(
        self, text: str, is_opening: bool = False, agent_id: str | None = None,
    ) -> str | None:
        return is_repetitive(text, self._repeat_pool(agent_id, is_opening))

    def remember_message(
        self, text: str, is_opening: bool = False, agent_id: str | None = None,
    ) -> None:
        t = text.strip()
        if not t:
            return
        msgs = self._repeat_pool(agent_id, False)
        msgs.append(t)
        if len(msgs) > RECENT_WINDOW:
            del msgs[:-RECENT_WINDOW]
        if is_opening:
            opens = self._repeat_pool(agent_id, True)
            opens.append(t)
            if len(opens) > RECENT_WINDOW:
                del opens[:-RECENT_WINDOW]


def loop_topic(loop) -> str:
    """Modül düzeyi: open_loop str | dict → konu metni."""
    return SocialState._loop_topic(loop)
