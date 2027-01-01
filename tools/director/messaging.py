#!/usr/bin/env python3
"""Yazışma motoru: telefona bakış kuyruğu, teslim ve kalıcılık.

Kararı karakter verir (chat_mind). Motor yalnız taşır:
  - Bakış anları karakterin gün kararından gelir (`phone`, sohbet blokları).
  - Gelen mesaj alıcıya bildirilir; uyku ve dışarıda uyanışa/dönüşe kalır.
  - Sonra gönderilecek mesaj bekletilir, vakti gelince teslim edilir.
  - K10: model yazamazsa hiçbir şey yazılmaz; gelen mesaj okunmamış kalır.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import budget as bg  # noqa: E402
import chat_mind as cm  # noqa: E402
import content_tone as ct  # noqa: E402
import media_resolve as mr  # noqa: E402
import run_director as rd  # noqa: E402
import sleep_model as slm  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as wsim  # noqa: E402

ROOT = HERE.parents[1]
THREAD_DIR = ROOT / "state" / "threads"

SESSION_SYSTEM = cm.SYSTEM_PROMPT
SOLO_LOOKS = 4            # yazışacak kimse yokken yalnız akış için bakış
SOLO_GAP_MIN = 150

# Gevşek güvenlik tavanları: ortak istek bütçesi tükenmesin.
MAX_TURNS_PER_PAIR_DAY = 20
MAX_MSGS_PER_AGENT_DAY = 30
BUDGET_SHARE = 0.4
LOOKS_RANGE = (8, 24)
DEFAULT_LOOKS = 20
MAX_ATTEMPTS = 2
NOTIFY_MIN = 2            # bildirimden sonra bakış
MIN_SESSION_GAP_MIN = 2   # iki bakış arası en kısa süre
MERGE_MIN = 20            # az önce baktıysa planlı bakış birleşir
RETRY_MIN = 30
MAX_RETRIES = 3
SESSION_DUR_RANGE = (2, 6)
FALLBACK_GAP_MIN = 240    # karar alanı olmayan eski planlarda bakış aralığı
BURST_SHARE = 0.6         # günlük bakış hakkının hemen kullanılabilen kısmı
PACE_FROM, PACE_TO = 600, 1260  # kalan hak bu aralıkta açılır; akşama da hak kalır

PC_ATOMS = {"pc_surf", "mail", "ders"}
import agenda_model as _agm  # noqa: E402
import out_places as outp  # noqa: E402


def pair_key(a: str, b: str) -> str:
    return ss.pair_key(a, b)


def _thread_file(a: str, b: str, root: Path) -> Path:
    return root / f"{pair_key(a, b)}.json"


def load_all_messages(root: Path) -> list[dict]:
    out = []
    if root.exists():
        for p in sorted(root.glob("*.json")):
            out += json.loads(p.read_text(encoding="utf-8")).get("messages", [])
    return out


def _write_json_atomic(p: Path, data: dict) -> None:
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def _save_message(msg: dict, root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    p = _thread_file(msg["author"], msg["to"], root)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"pair": sorted([msg["author"], msg["to"]]), "messages": []}
    data["messages"].append(msg)
    _write_json_atomic(p, data)


def _tr_dative(name: str) -> str:
    """Türkçe yönelme: Ege'ye, Mira'ya."""
    n = (name or "").strip() or "Birisi"
    vowels = [c for c in n.casefold() if c in "aıoueiöü"]
    back = (vowels[-1] in "aıou") if vowels else True
    vowel_end = n[-1].casefold() in "aıoueiöü"
    if vowel_end:
        suf = "ya" if back else "ye"
    else:
        suf = "a" if back else "e"
    return f"{n}'{suf}"


def _mark_read(agent_id: str, root: Path, only_from: set[str] | None = None) -> None:
    """Gelen kutusu okundu işaretle. only_from verilirse yalnız o yazarların mesajları (çift tavanındakiler kalır)."""
    for p in sorted(root.glob("*.json")) if root.exists() else []:
        data = json.loads(p.read_text(encoding="utf-8"))
        changed = False
        for m in data.get("messages", []):
            if m["to"] == agent_id and not m.get("read"):
                if only_from is not None and m.get("author") not in only_from:
                    continue
                m["read"] = True
                changed = True
        if changed:
            _write_json_atomic(p, data)


def inbox_of(agent_id: str, messages: list[dict]) -> list[dict]:
    return [m for m in messages if m["to"] == agent_id and not m.get("read")]


# ---- Katman 1: Zamanlama (LLM yok) ----

def block_at(agenda: dict, minute: int) -> dict | None:
    for b in agenda.get("blocks", []):
        if b["start_min"] <= minute < b["start_min"] + b["dur_min"]:
            return b
    return None


def activity_mode(agenda: dict, minute: int) -> str:
    """'sleep' | 'away' | 'work' | 'leisure'. Gece dilimi her zaman 'sleep' (L1)."""
    if slm.is_life_agenda(agenda):
        if slm.life_asleep(agenda, minute):
            return "sleep"
    else:
        win = slm.sleep_window(agenda)
        if win is not None and slm.in_night_window(minute, win):
            return "sleep"
    b = block_at(agenda, minute)
    if b is None:
        return "leisure"
    intent = str(b.get("intent", "")).lower()
    if intent == "sleep" or "uyu" in set(b.get("atoms", [])):
        return "sleep"
    if outp.is_out_block(b):
        return "away"
    if _agm.is_work_block(b, agenda):
        return "work"
    return "leisure"


def channel_options(agenda: dict, minute: int) -> list[str]:
    """Telefon uykuda/dışarıdayken kapalı. Bilgisayar yalnız PC atomu varsa."""
    mode = activity_mode(agenda, minute)
    if mode in ("sleep", "away"):
        return []
    b = block_at(agenda, minute)
    atoms = set(b.get("atoms", [])) if b else set()
    opts = ["phone"]
    if atoms & PC_ATOMS:
        opts.append("pc")
    return opts


def next_awake_minute(agenda: dict, minute: int) -> int | None:
    """Uyku veya dışarı bloğundaysa eve/uyanışa kaydırır; gün dışına taşarsa None.
    Gece dilimi: yatıştan sonrası bu gün için None; sabah uyanışından öncesi uyanışa kaydırılır (L1)."""
    m = minute
    if slm.is_life_agenda(agenda):
        run = slm.life_run_at(agenda, m)
        if run is not None:
            if not run["closed"]:
                return None
            m = int(run["end"])
    win = None if slm.is_life_agenda(agenda) else slm.sleep_window(agenda)
    if win is not None and slm.in_night_window(m, win):
        if m >= win["bedtime"]:
            return None
        m = win["wake"]
    for _ in range(6):
        if m >= 1440:
            return None
        b = block_at(agenda, m)
        if b is not None and (
            b.get("intent") == "sleep"
            or "uyu" in set(b.get("atoms", []))
            or outp.is_out_block(b)
        ):
            m = int(b["start_min"]) + int(b.get("dur_min") or 0) + 5
        else:
            return m
    return None if m >= 1440 else m


def seed_rng(day: str, salt: str = "") -> random.Random:
    h = hashlib.sha256(f"{day}|{salt}".encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def build_prompt(day: str, minute: int, me: dict, candidates: list[dict], messages: list[dict],
                 agenda: dict, social: ss.SocialState, allow_new: bool = True,
                 pair_turns_today: dict[str, int] | None = None, errors: list[str] | None = None,
                 world_state: dict | None = None, feed=None, **kw) -> str:
    return cm.build_prompt(day, minute, me, candidates, messages, agenda, social, errors,
                           world_state=world_state, feed=feed, **kw)


def _is_chat_block(b: dict) -> bool:
    return b.get("ai") == "chat" or "tel_chat" in (b.get("atoms") or [])


def planned_looks(agent_id: str, day: str, agenda: dict) -> list[int]:
    """Karakterin telefona bakmaya karar verdiği dakikalar."""
    spans = [(s, e, b) for s, e, b in slm._spans(agenda)
             if not slm.is_sleep_block(b) and not outp.is_out_block(b)]
    picks: list[int] = [s + min(2, max(0, (e - s) // 2)) for s, e, b in spans if _is_chat_block(b)]
    chosen = agenda.get("phone")
    if isinstance(chosen, list):
        picks += [int(m) for m in chosen if isinstance(m, (int, float))]
    else:
        # Karar alanı yok (eski plan ya da model alanı atladı): seyrek, sabit bakış.
        off = int(hashlib.sha256(f"{day}|{agent_id}".encode()).hexdigest()[:6], 16) % 60
        last = None
        for s, e, b in spans:
            m = s + min(10 + off % 20, max(0, (e - s) // 2))
            while m < e:
                if last is None or m - last >= FALLBACK_GAP_MIN:
                    if activity_mode(agenda, m) != "sleep":
                        picks.append(m)
                        last = m
                m += 60
    out: list[int] = []
    for m in sorted(set(picks)):
        if 0 <= m < 1440 and (not out or m - out[-1] >= MERGE_MIN):
            out.append(m)
    return out


def looks_per_day(budget, people: int) -> int:
    limit = getattr(budget, "limit", None)
    if not isinstance(limit, int) or limit <= 0:
        return DEFAULT_LOOKS
    share = int(limit * BUDGET_SHARE) // max(1, people)
    return max(LOOKS_RANGE[0], min(LOOKS_RANGE[1], share))


def looks_open(limit: int, minute: int) -> int:
    """Bu dakikaya kadar kullanılabilecek bakış hakkı."""
    burst = max(1, round(limit * BURST_SHARE))
    frac = max(0.0, min(1.0, (minute - PACE_FROM) / (PACE_TO - PACE_FROM)))
    return min(limit, burst + int((limit - burst) * frac))


def next_open_minute(limit: int, used: int, minute: int) -> int | None:
    for m in range(max(minute, PACE_FROM), PACE_TO + 1):
        if looks_open(limit, m) > used:
            return m
    return None


def _credit_kind(mood: int) -> str:
    """Beden etkisi: karakterin kendi söylediği ruh hali değişiminden okunur."""
    if mood >= 2:
        return "warm"
    if mood <= -5:
        return "hurt"
    if mood <= -2:
        return "cold"
    return "neutral"


class SessionEngine:
    """Oyun dakikası öncelik kuyruğu (hem canlı 1× hem gün içi simülasyon için)."""

    def _peer_display_name(self, peer_id: str) -> str:
        name = str((self.by_id.get(peer_id) or {}).get("name") or "").strip()
        if not name and self.world is not None:
            try:
                name = str(self.world.get_agent(peer_id).get("name") or "").strip()
            except Exception:
                name = ""
        return name or "Birisi"

    def __init__(
        self,
        day: str,
        cast: list[dict],
        agendas: dict[str, dict],
        client,
        root: Path = THREAD_DIR,
        social: ss.SocialState | None = None,
        budget: bg.DailyBudget | None = None,
        out_dir: Path | None = None,
        rng: random.Random | None = None,
        world=None,
        state_path: Path | None = None,
        media_cache_path: Path | None = None,
        feed=None,
        catalog: dict | None = None,
        feed_mind: bool = False,
    ):
        self.day = day
        self.state_path = Path(state_path) if state_path is not None else None
        self._processed: set[str] = set()
        self.cast = cast
        self.by_id = {c["agent_id"]: c for c in cast}
        self.agendas = agendas
        self.client = client
        self.root = root
        self.social = social if social is not None else ss.SocialState()
        self.budget = budget
        self.out_dir = out_dir
        self.rng = rng if rng is not None else seed_rng(day, "sessions")
        self.world = world
        self.catalog = catalog if catalog is not None else va.load_catalog_rows(va.DEFAULT_CATALOG)
        self.media_cache_path = Path(media_cache_path) if media_cache_path else (ROOT / "state" / "media_query_cache.json")
        self.feed = feed
        self.feed_mind = bool(feed_mind and feed is not None)

        self.sent_today: dict[str, int] = {c["agent_id"]: 0 for c in cast}
        self.new_today: dict[str, int] = {c["agent_id"]: 0 for c in cast}
        self.active_peers: dict[str, set[str]] = {c["agent_id"]: set() for c in cast}
        self.pair_turns: dict[str, int] = {}
        self.looks_today: dict[str, int] = {}
        self.retries: dict[str, int] = {}
        self.last_session_min: dict[str, int] = {}
        self.records: list[dict] = []
        self._seq = 0
        self._queue: list[tuple[int, int, str, str]] = []  # (minute, seq, agent_id, trigger)
        self._seen: dict[str, str] = {}
        self.max_looks = looks_per_day(budget, len(cast))

        self._load_state()
        self.hydrate_agendas(dict(agendas))

    # ---- Kuyruk ----

    def _outbox(self) -> list[dict]:
        box = self.social.data.get("dm_outbox")
        if not isinstance(box, list):
            box = []
            self.social.data["dm_outbox"] = box
        return box

    def _queued(self, aid: str, trigger: str | None = None) -> list[int]:
        return [m for m, _, a, t in self._queue if a == aid and (trigger is None or t == trigger)]

    def hydrate_agendas(
        self,
        agendas: dict[str, dict],
        cast: list[dict] | None = None,
        after_min: dict[str, int] | None = None,
        now: int | None = None,
    ) -> int:
        """Plan gelince ya da değişince bakışları günceller. Dönüş: eklenen bakış sayısı."""
        added = 0
        messages = None
        for aid, agenda in (agendas or {}).items():
            if not isinstance(agenda, dict):
                continue
            self.agendas[aid] = agenda
            sig = json.dumps([agenda.get("phone"), [(s, e, b.get("ai")) for s, e, b in slm._spans(agenda)]])
            if self._seen.get(aid) == sig:
                continue
            self._seen[aid] = sig
            cut = int((after_min or {}).get(aid) or 0)
            want = {m for m in planned_looks(aid, self.day, agenda) if m >= cut}
            # İptal edilen bakışlar düşer.
            self._queue = [q for q in self._queue
                           if not (q[2] == aid and q[3] == "base" and q[0] >= cut and q[0] not in want)]
            heapq.heapify(self._queue)
            have = set(self._queued(aid, "base"))
            for m in sorted(want - have):
                if self._session_key(m, aid, "base") in self._processed:
                    continue
                if self.schedule_session(m, aid, trigger="base") is not None:
                    added += 1
            if self.client is not None and not self._queued(aid, "reply"):
                if messages is None:
                    messages = load_all_messages(self.root)
                if any(m.get("author") in self.by_id for m in inbox_of(aid, messages)):
                    start = max(cut, int(now or 0))
                    if not slm.is_life_agenda(agenda):
                        start = max(start, slm.first_awake_min(agenda) or 0)
                    self._notify(aid, start + 5)
        return added

    def _reachable(self, aid: str, minute: int) -> int | None:
        agenda = self.agendas[aid]
        if slm.is_life_agenda(agenda):
            spans = slm._spans(agenda)
            if spans and minute < spans[0][0]:
                minute = spans[0][0]  # günün ilk kararından önce bakılmaz
        return next_awake_minute(agenda, minute)

    def _notify(self, aid: str, minute: int) -> None:
        prev = self.last_session_min.get(aid)
        if prev is not None:
            minute = max(minute, prev + MIN_SESSION_GAP_MIN)
        near = sorted(q for q in self._queue if q[2] == aid and q[0] <= minute + MERGE_MIN)
        if near:
            q = near[0]
            if q[3] == "base":
                # Planlı bakış bildirimi de taşır; birleştirilip düşmesin.
                self._processed.add(self._session_key(q[0], aid, "base"))
                self._queue.remove(q)
                heapq.heappush(self._queue, (q[0], q[1], aid, "reply"))
            return
        self.schedule_session(minute, aid, trigger="reply")

    def schedule_session(self, minute: int, agent_id: str, trigger: str = "reply") -> int | None:
        if agent_id not in self.agendas:
            return None
        m = self._reachable(agent_id, minute)
        if m is None or m >= 1440:
            return None
        self._seq += 1
        heapq.heappush(self._queue, (m, self._seq, agent_id, trigger))
        return m

    def pending_events(self) -> int:
        return len(self._queue)

    # ---- Günlük durum kalıcılığı (restart güvenli) ----

    @staticmethod
    def _session_key(minute: int, agent_id: str, trigger: str) -> str:
        return f"{int(minute)}|{agent_id}|{trigger}"

    def _save_state(self) -> None:
        if self.state_path is None:
            return
        try:
            gv, gstate, ggauss = self.rng.getstate()
            data = {
                "version": 2,
                "day": self.day,
                "sent_today": self.sent_today,
                "new_today": self.new_today,
                "active_peers": {k: sorted(v) for k, v in self.active_peers.items()},
                "pair_turns": self.pair_turns,
                "looks_today": self.looks_today,
                "retries": self.retries,
                "last_session_min": self.last_session_min,
                "seq": self._seq,
                "queue": [list(e) for e in sorted(self._queue)],
                "processed": sorted(self._processed),
                "records": self.records,
                "rng_state": [gv, list(gstate), ggauss],
            }
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_path.with_name(self.state_path.name + ".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(tmp, self.state_path)
        except Exception:
            pass

    def _load_state(self) -> bool:
        if self.state_path is None or not self.state_path.exists():
            return False
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("day") != self.day:
                return False
            queue = [(int(m), int(s), str(a), str(t)) for m, s, a, t in data.get("queue", [])]
            processed = {str(k) for k in data.get("processed", [])}
            rng_state = data.get("rng_state")
            ids = [c["agent_id"] for c in self.cast]
            self.sent_today = {a: int((data.get("sent_today") or {}).get(a, 0)) for a in ids}
            self.new_today = {a: int((data.get("new_today") or {}).get(a, 0)) for a in ids}
            self.active_peers = {a: set((data.get("active_peers") or {}).get(a, [])) for a in ids}
            self.pair_turns = {str(k): int(v) for k, v in (data.get("pair_turns") or {}).items()}
            self.looks_today = {str(k): int(v) for k, v in (data.get("looks_today") or {}).items()}
            self.retries = {str(k): int(v) for k, v in (data.get("retries") or {}).items()}
            self.last_session_min = {str(k): int(v) for k, v in (data.get("last_session_min") or {}).items()}
            self.records = list(data.get("records") or [])
            self._processed = processed
            self._seq = max(int(data.get("seq", 0)), self._seq)
            if isinstance(rng_state, list) and len(rng_state) == 3:
                self.rng.setstate((int(rng_state[0]), tuple(int(x) for x in rng_state[1]), rng_state[2]))
            # Eski motorun zarla kurduğu kuyruk taşınmaz.
            self._queue = [q for q in queue if q[2] in self.by_id] if data.get("version") == 2 else []
            heapq.heapify(self._queue)
            return True
        except Exception:
            return False

    # ---- Bakış ----

    def _room_for(self, a: str, b: str) -> int:
        pk = pair_key(a, b)
        held = sum(1 for h in self._outbox() if pair_key(h["author"], h["to"]) == pk)
        return MAX_TURNS_PER_PAIR_DAY - self.pair_turns.get(pk, 0) - held

    def _retry_later(self, aid: str, minute: int) -> None:
        n = self.retries.get(aid, 0)
        if n < MAX_RETRIES and not self._queued(aid, "reply"):
            self.retries[aid] = n + 1
            self.schedule_session(minute + RETRY_MIN, aid, trigger="reply")

    def _run_one(self, minute: int, agent_id: str, trigger: str) -> dict:
        def rec(status: str, **kw) -> dict:
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": status, "sent": 0, **kw}

        me = self.by_id.get(agent_id)
        agenda = self.agendas.get(agent_id)
        if me is None or agenda is None:
            return rec("skipped_idle")

        prev_m = self.last_session_min.get(agent_id)
        if prev_m is not None and minute - prev_m < (MERGE_MIN if trigger == "base" else MIN_SESSION_GAP_MIN):
            if trigger == "reply":
                self.schedule_session(prev_m + MIN_SESSION_GAP_MIN, agent_id, trigger="reply")
            return rec("merged")

        ch_opts = channel_options(agenda, minute)
        if not ch_opts:
            later = next_awake_minute(agenda, minute)
            if trigger == "reply" and later is not None and later > minute:
                self.schedule_session(later, agent_id, trigger="reply")
            return rec("away" if activity_mode(agenda, minute) == "away" else "asleep")

        held_mine = [h for h in self._outbox() if h["author"] == agent_id]
        sent_left = MAX_MSGS_PER_AGENT_DAY - self.sent_today.get(agent_id, 0) - len(held_mine)
        used = self.looks_today.get(agent_id, 0)
        if (sent_left <= 0 and not self.feed_mind) or used >= self.max_looks:
            return rec("skipped_cap")

        messages = load_all_messages(self.root)
        everyone = [c for c in self.cast if c["agent_id"] != agent_id]
        people = [c for c in everyone if self._room_for(agent_id, c["agent_id"]) > 0]
        if self.feed_mind and sent_left <= 0:
            people = []
        solo = self.feed_mind and not people
        if solo:
            if trigger != "base":
                return rec("skipped_idle")
            if used >= SOLO_LOOKS:
                return rec("skipped_cap")
            if prev_m is not None and minute - prev_m < SOLO_GAP_MIN:
                return rec("merged")
        elif not everyone:
            return rec("skipped_idle")
        elif not people:
            return rec("skipped_pair_cap", reason="no_legal_targets")
        ids = {c["agent_id"]: c.get("name") or "" for c in people}
        inbox_from = {m["author"] for m in inbox_of(agent_id, messages) if m.get("author") in ids}
        if trigger == "reply" and not inbox_from:
            return rec("skipped_idle")
        if not solo and used >= looks_open(self.max_looks, minute):
            later = next_open_minute(self.max_looks, used, minute)
            if later is not None and not any(m <= later + MERGE_MIN for m in self._queued(agent_id)):
                self.schedule_session(later, agent_id, trigger="reply" if inbox_from else "base")
            return rec("deferred")

        if self.client is None:
            return rec("pending", reason="no_llm_config")
        if self.budget is not None and self.budget.remaining() <= 0:
            return rec("skipped_budget", reason="daily_budget_exhausted")

        world_ag = self.world.agent_prompt_state(agent_id, day=self.day) if self.world is not None else None
        peer_worlds = {cid: self.world.get_agent(cid) for cid in ids} if self.world is not None else {}

        stream, index, peer_pets = None, {}, []
        system = SESSION_SYSTEM
        if self.feed_mind:
            import feed_mind as fm
            system = fm.SYSTEM_PROMPT
            stream, index = fm.view(self.feed, agent_id, self.day, minute, self._peer_display_name,
                                    {c["agent_id"] for c in everyone})
            if self.world is not None:
                import pet_model as petm
                peer_pets = [p for p in (petm.living_pet(self.world.get_agent(c["agent_id"]).get("pet"))
                                         for c in everyone) if p]
        fres = None
        partial_feed = None

        errors: list[str] = []
        attempts = 0
        result = None
        partial = None
        channel = "pc" if "pc" in ch_opts else "phone"
        for _ in range(MAX_ATTEMPTS):
            attempts += 1
            user = cm.build_prompt(self.day, minute, me, people, messages, agenda, self.social, errors,
                                   world_state=world_ag, feed=self.feed, peer_worlds=peer_worlds,
                                   trigger=trigger, held=held_mine, stream=stream)
            try:
                raw = rd.llm_complete(self.client, system, user, "dm")
                self.looks_today[agent_id] = self.looks_today.get(agent_id, 0) + 1
                obj = cm.parse_output(raw)
                acts, errs = cm.read_actions(obj, ids, room_for=lambda to: self._room_for(agent_id, to),
                                             sent_left=sent_left,
                                             sent_before=lambda to: [str(m.get("text") or "") for m in
                                                                     cm.thread_of(messages, agent_id, to)[-cm.HISTORY_LEN:]
                                                                     if m.get("author") == agent_id],
                                             drop_duplicates=attempts == MAX_ATTEMPTS)
                if solo:
                    acts, errs = [], []
                if self.feed_mind:
                    fres, ferrs = fm.read(obj, index, self.feed, agent_id, self.day, ag=world_ag,
                                          peer_pets=peer_pets, last_try=attempts == MAX_ATTEMPTS, minute=minute)
                    errs = errs + ferrs
                if obj.get("channel") in ch_opts:
                    channel = obj["channel"]
            except bg.BudgetExhaustedError:
                return rec("skipped_budget", reason="daily_budget_exhausted", attempts=attempts)
            except Exception as exc:
                en = type(exc).__name__
                if en in ("DailyQuotaCooldownError", "PriorityDeferredError"):
                    return rec("infra_deferred", reason=f"{en}:{exc}", attempts=attempts)
                acts, errs = [], [f"content_rejected:exc:{en}:{exc}"]
                fres = None
            if not errs:
                result, errors = acts, errs
                break
            if acts or (fres is not None and fm.has_any(fres)):
                partial = (acts, errs)
                partial_feed = fres
            errors = errs
        if result is None and partial is not None:
            result, errors = partial
            fres = partial_feed

        if result is None:
            if inbox_from:
                self._retry_later(agent_id, minute)
            return rec("content_rejected", reason="llm_failed", attempts=attempts, errors=errors)

        self.last_session_min[agent_id] = minute
        if inbox_from:
            _mark_read(agent_id, self.root, only_from=inbox_from)

        sent: list[dict] = []
        held = 0
        for a in result:
            to_id = a["to"]
            known = bool(cm.thread_of(messages, agent_id, to_id))
            if not known and not a["texts"]:
                continue
            self._apply_view(agent_id, a, read_any=to_id in inbox_from)
            if not a["texts"]:
                continue
            # Aynı kişiye yeni karar, bekleyen eski mesajın yerini alır.
            box = self._outbox()
            box[:] = [h for h in box if not (h["author"] == agent_id and h["to"] == to_id)]
            if to_id not in inbox_from:
                self.new_today[agent_id] = self.new_today.get(agent_id, 0) + 1
            for i, text in enumerate(a["texts"]):
                item = {"author": agent_id, "to": to_id, "text": text, "channel": channel,
                        "credit": _credit_kind(a["mood"]),
                        "image_query": a["image_query"] if i == 0 else None}
                if a["wait"] > 0:
                    due = minute + a["wait"]
                    item["day"] = (date.fromisoformat(self.day) + timedelta(days=due // 1440)).isoformat()
                    item["minute"] = due % 1440
                    box.append(item)
                    held += 1
                else:
                    m = self._deliver(item, minute)
                    if m:
                        sent.append(m)

        did = self._apply_feed(agent_id, minute, fres) if fres is not None else {}
        self.social.save()
        out = rec("sent" if sent else ("held" if held else "idle"),
                  end_min=min(1439, minute + self.rng.randint(*SESSION_DUR_RANGE)),
                  channel=channel, actions=sent, sent=len(sent), held=held, attempts=attempts)
        if did:
            out["feed"] = did
        if errors:
            out["errors"] = errors
        self._write_out(out)
        return out

    def _write_out(self, out: dict) -> None:
        if self.out_dir is not None:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            (self.out_dir / f"{out['minute']:04d}_{out['agent_id']}_{self._seq}.json").write_text(
                json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            )

    def _apply_feed(self, aid: str, minute: int, res: dict) -> dict:
        did: dict = {}
        post = res.get("post")
        if post:
            url = None
            if post["image_query"]:
                try:
                    used = {str(p.get("image_url")) for p in self.feed.data.get("posts", []) if p.get("image_url")}
                    url = mr.resolve_image_url(post["image_query"], cache_path=self.media_cache_path, used_urls=used)
                except Exception:
                    url = None
            self.feed.add_post(aid, self.day, minute, post["text"], post["image_query"], image_url=url)
            self.social.add_episode(aid, self.day, minute, "feed", "Paylaştı: " + post["text"],
                                    room=self._room_at_session(aid, minute), channel="phone")
            did["posted"] = 1
        likes = sum(1 for pid in res.get("like") or [] if self.feed.add_like(pid, aid, self.day))
        if likes:
            did["likes"] = likes
        comments = sum(1 for c in res.get("comment") or []
                       if self.feed.add_comment(c["post"], aid, c["text"], self.day, minute))
        if comments:
            did["comments"] = comments
        if did:
            self.feed.save()
        mood = max(-5, min(5, int(res.get("mood") or 0)))
        if self.world is not None and abs(mood) >= 2:
            try:
                ag = self.world.get_agent(aid)
                old = next((t for t in ag.get("thoughts") or [] if t.get("id") == "dm_feed"), None)
                ag["mood"] = max(0, min(100, int(ag.get("mood", 70)) + mood - (int(old["delta"]) if old else 0)))
                (ag.get("thought_repeats") or {}).pop("dm_feed", None)
                self.world.add_thought(ag, "dm_feed", "sosyal medyada gördükleri iyi geldi" if mood > 0
                                       else "sosyal medyada gördükleri canını sıktı", mood, days=1)
            except Exception:
                pass
        return did

    def _apply_view(self, aid: str, a: dict, *, read_any: bool) -> None:
        to_id, mood = a["to"], a["mood"]
        self.social.set_side(
            aid, to_id, self.day, bond=a["closeness"], label=a["label"], tension=a["tension"],
            memory=a["memory"], topics=a["topics"], feeling=a["feeling"], impression=a.get("impression"),
        )
        if self.world is None:
            return
        try:
            ag = self.world.get_agent(aid)
            if abs(mood) >= 2:
                tid = f"dm_{to_id}"
                old = next((t for t in ag.get("thoughts") or [] if t.get("id") == tid), None)
                who = self._peer_display_name(to_id).split()[0]
                label = ct.truncate_natural(f"{who}: {a['feeling']}" if a["feeling"] else f"{who} ile yazışma", 80)
                ag["mood"] = max(0, min(100, int(ag.get("mood", 70)) + mood - (int(old["delta"]) if old else 0)))
                (ag.get("thought_repeats") or {}).pop(tid, None)
                self.world.add_thought(ag, tid, label, mood, days=2 if abs(mood) >= 6 else 1)
            if read_any:
                self.world.apply_dm_need_credit(aid, self.day, tone=_credit_kind(mood), role="recipient", thought=False)
        except Exception:
            pass

    def _deliver(self, item: dict, minute: int) -> dict | None:
        aid, to_id = item["author"], item["to"]
        iq = item.get("image_query")
        url = None
        if iq:
            try:
                used = {str(m.get("image_url")) for m in load_all_messages(self.root) if m.get("image_url")}
                url = mr.resolve_image_url(iq, cache_path=self.media_cache_path, used_urls=used)
            except Exception:
                url = None
            if not url:
                return None  # fotoğrafı bulunamayan fotoğraflı mesaj gitmez
        n = self.sent_today.get(aid, 0)
        msg = {
            "id": f"{self.day}-{minute:04d}-{aid}-{n}",
            "day": self.day,
            "minute": minute,
            "author": aid,
            "to": to_id,
            "channel": item.get("channel") or "phone",
            "text": item["text"],
            "read": False,
        }
        if url:
            msg["attachment"] = {"status": "ok", "url": url, "query": iq}
            msg["image_query"] = iq
            msg["image_url"] = url
        _save_message(msg, self.root)

        self.sent_today[aid] = n + 1
        self.active_peers.setdefault(aid, set()).add(to_id)
        self.active_peers.setdefault(to_id, set()).add(aid)
        pk = pair_key(aid, to_id)
        self.pair_turns[pk] = self.pair_turns.get(pk, 0) + 1
        self.social.record_mutual_reply(aid, to_id, self.day)
        if self.world is not None:
            try:
                self.world.apply_dm_need_credit(aid, self.day, tone=item.get("credit") or "neutral", role="sender", thought=False)
            except Exception:
                pass
        self.social.add_episode(
            aid, self.day, minute, "dm",
            f"{self._peer_display_name(aid)}, {_tr_dative(self._peer_display_name(to_id))}: {item['text']}",
            room=self._room_at_session(aid, minute),
            channel=msg["channel"],
        )
        self._notify(to_id, minute + NOTIFY_MIN)
        return msg

    def _due_held(self, up_to: int, floor: int = 0) -> tuple[int, dict] | None:
        best = None
        for h in self._outbox():
            d = str(h.get("day") or self.day)
            if d > self.day:
                continue
            m = max(floor, int(h.get("minute") or 0) if d == self.day else 0)
            if h["author"] in self.by_id and h["to"] in self.by_id:
                agenda = self.agendas.get(h["author"])
                if agenda is None:
                    continue
                if d < self.day and not slm.is_life_agenda(agenda):
                    m = max(m, slm.first_awake_min(agenda) or 0)
                m = self._reachable(h["author"], m)
                if m is None:
                    continue
            if m <= up_to and (best is None or m < best[0]):
                best = (m, h)
        return best

    def _deliver_held(self, minute: int, h: dict) -> dict:
        box = self._outbox()
        box[:] = [x for x in box if x is not h]
        aid = h["author"]
        out = {"agent_id": aid, "minute": minute, "trigger": "send", "status": "dropped", "sent": 0}
        if aid in self.by_id and h["to"] in self.by_id:
            opts = channel_options(self.agendas[aid], minute) or ["phone"]
            item = {**h, "channel": "pc" if "pc" in opts else "phone"}
            m = self._deliver(item, minute)
            if m:
                out.update(status="sent", sent=1, actions=[m], channel=m["channel"],
                           end_min=min(1439, minute + self.rng.randint(*SESSION_DUR_RANGE)))
        self.social.save()
        return out

    def _room_at_session(self, agent_id: str, minute: int) -> str | None:
        """DM günlüğü oturum dakikasındaki ajanda odasına yazılır; catch-up anındaki oda değil."""
        agenda = self.agendas.get(agent_id)
        room = wsim.room_for_minute(agenda, int(minute), self.catalog)
        if room:
            return room
        if self.world is not None:
            try:
                return self.world.get_agent(agent_id).get("current_room")
            except Exception:
                return None
        return None

    def step_to(self, up_to_minute: int, floor: int = 0) -> list[dict]:
        """Canlı mod (K11): up_to_minute dahil tüm bakış ve teslimleri işler.
        floor: bekletilmiş mesaj bu dakikadan geriye yazılmaz."""
        ran = []
        while True:
            due = self._due_held(up_to_minute, min(floor, up_to_minute))
            nxt = self._queue[0][0] if self._queue and self._queue[0][0] <= up_to_minute else None
            if due is not None and (nxt is None or due[0] <= nxt):
                rec = self._deliver_held(*due)
            elif nxt is not None:
                minute, _, aid, trigger = heapq.heappop(self._queue)
                at = max(minute, min(floor, up_to_minute)) if trigger == "reply" else minute
                rec = self._run_one(at, aid, trigger)
                self._processed.add(self._session_key(minute, aid, trigger))
            else:
                return ran
            self.records.append(rec)
            ran.append(rec)
            self._save_state()

    def run_all(self) -> list[dict]:
        """Simülasyon/test modu: günün 0..1439 tüm oturumlarını işler."""
        return self.step_to(1439)

    def timeline_for(self, agent_id: str) -> list[dict]:
        """§11.1 cihaz zaman çizelgesi: metin içermez, yalnız poz/kanal/saat."""
        items = []
        for r in self.records:
            if r["agent_id"] != agent_id or r["status"] != "sent":
                continue
            ch = r.get("channel", "phone")
            # Cihaz atom id: tel_chat / pc_surf; session_kind ile DM vs surf ayrılır
            pose = "pc_surf" if ch == "pc" else "tel_chat"
            items.append({
                "start_min": r["minute"],
                "end_min": r.get("end_min", min(1439, r["minute"] + 4)),
                "kind": "session",
                "session_kind": "dm_pc" if ch == "pc" else "dm_phone",
                "pose": pose,
                "channel": ch,
            })
        return items
