#!/usr/bin/env python3
"""M7/M9 oturum tabanlı asenkron DM motoru (§10.3, §11.3, §11.4).

İki katmanlı mimari:
  Katman 1 (Zamanlama — LLM yok):
    - Ajanda taban oranı: uyku 0, iş düşük, boş zaman yüksek.
    - Kendini uyarma (burst): oturum sonrası kısa süre yeni oturum.
    - Gelen mesaj uyarması: ağır kuyruklu gecikme (~%70 dakika, ~%25 1–3 sa, ~%5 ertesi gün),
      çiftin yanıt hızı profili ve bond ile modüle edilir; uykudaysa uyanışa kayar.
    - Host başlatma tetiği: sosyal eğilim, yalnızlık ve günlük sınırlar.
  Katman 2 (Oturum — 1 LLM çağrısı):
    - Gelen kutusu boş ve başlatma yoksa LLM çağrılmaz (sıfır maliyet).
    - Girdi: gelen kutusu, son 6 mesaj, karakter, digest, bond + aşama + bond notu + açık konular,
      kanal seçenekleri (phone her zaman; pc yalnız PC atomu varsa).
    - Sınırlar: konuşma ≤15 tur/gün, agent ≤25 mesaj/gün, ≤4 aktif konuşma/gün, ≤2 yeni başlatma/gün,
      mesaj ≤120 kr, K4 IRL denylist, okunmamışa new yasak, son 30 mesaj tekrar kontrolü.
    - K10: başarısız oturum veya bütçe dolumu hiçbir şey yazmaz; gelen kutusu okunmamış kalır.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import os
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import budget as bg  # noqa: E402
import content_tone as ct  # noqa: E402
import media_resolve as mr  # noqa: E402
import need_policy as npol  # noqa: E402
import personality as pers  # noqa: E402
import pet_model as petm  # noqa: E402
import run_director as rd  # noqa: E402
import sleep_model as slm  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import validate_session as vs  # noqa: E402
import world_sim as wsim  # noqa: E402

ROOT = HERE.parents[1]
THREAD_DIR = ROOT / "state" / "threads"

MAX_ACTIONS_PER_SESSION = 3
MAX_TURNS_PER_PAIR_DAY = 8
MAX_MSGS_PER_AGENT_DAY = 12
MAX_ACTIVE_PEERS_DAY = 3
MAX_NEW_CONV_PER_AGENT_DAY = 2
TEXT_MAX = 240
IMAGE_QUERY_MAX = 120
MAX_ATTEMPTS = 2
MIN_SESSION_GAP_MIN = 12
SESSION_DUR_RANGE = (2, 8)  # oyun dakikası

PC_ATOMS = {"pc_surf", "mail", "ders"}
import agenda_model as _agm  # noqa: E402 — activity SSOT
import out_places as outp  # noqa: E402 — away / out_* DM kesimi
WORK_INTENTS = set(_agm.WORK_INTENTS)
VALID_TONES = {"warm", "neutral", "cold", "hurt"}

SESSION_SYSTEM = (
    "Sen bir DESP agent'ısın. Şu an oyun saatinde telefonunu ya da bilgisayarını açtın (oturum).\n"
    "Online mesajlaşabilirsin. Yazmak ZORUNLU değil; istemezsen boş actions döndür.\n"
    + ct.TONE
    + """

Kurallar (ihlal = reddedilir):
- Yalnızca internet üzerinden mesaj. Fiziki buluşma, mekan, kahve, dışarı çıkma, yüz yüze görüşme YASAK.
- En fazla 3 eylem. Her mesaj en fazla 120 karakter, Türkçe, doğal, kısa, robotik kalıplardan uzak.
- "channel" alanı yalnızca "channel_options" listesinden seçilebilir.
- "to" alanı yalnızca "candidates" listesindeki bir agent_id olabilir.
- type="reply" yalnızca "inbox" içinde sana okunmamış mesajı olan biri için kullanılabilir.
- "inbox" içinde sana okunmamış mesajı olan birine type="new" YAZAMAZSIN; ona yalnız type="reply" yazabilirsin.
- type="new" yalnızca "allow_new" true ise kullanılabilir.
- Her adayın "stage" (ilişki aşaması), "bond_note" ve "open_loops" (açık konular) bilgisini dikkate al:
  yabancıya sır anlatma; arkadaş/yakına önceki konuları sor, açık konuları takip et.
- GÖRSEL: Bir fotoğraf/görsel göndermek istiyorsan aynı eylemde "image_query" doldur
  (kısa görsel tarifi, TR/EN). Karşı taraf recent_with'te has_image=true görür.
  "Az sonra foto atarım / atıyorum şimdi" deyip image_query boş bırakmak YASAK —
  ya şimdi görseli gönder, ya görsel vaadi olmadan konuş.
- "tone": "warm" | "neutral" | "cold" | "hurt". Bağ yüksek olsa da kişilik mesafeliyse her mesaj sıcak olmak zorunda değil.
- Evcil türü state.pet ve adayların pet alanında yazar. Balığı kedi yapma. Balık veya tavşan için mama deme; yem de. Kedi ve köpek için mama doğru.
- Eşya kargosu yalnız state.orders içindeki gerçek eşya siparişi için konuşulur. Listede yoksa kargo geldi deme. Yemek siparişi ayrıdır.
- "Aleykümselam" yalnız "selamün aleyküm" karşılığıdır; günaydın, selam veya selamlar için kullanma.
- Aynı gün ikinci kez aynı selamı veya birebir aynı cümleyi yazma.
- "close_thread": konuşma doğal bittiyse true (örn. "sonra yazarım", "iyi geceler"), sürüyorsa false.
- İsteğe bağlı: "open_loop_add" (takip edilecek kısa yeni konu, ≤80 kr), "open_loop_close" (kapanan açık konu),
  "image_query" (görsel gönderirken, ≤120 kr).
- Yalnızca JSON döndür.

Çıktı:
{"channel":"phone"|"pc","actions":[{"type":"reply"|"new","to":"<agent_id>","text":"...","tone":"warm|neutral|cold|hurt","close_thread":false,"open_loop_add":null,"open_loop_close":null,"image_query":null}]}
"""
)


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
    if _agm.is_work_intent(intent):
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
    win = slm.sleep_window(agenda)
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


_HYGIENE_ATOMS = frozenset({"tuvalet", "dus", "yika", "dis_fircala"})


def base_sessions_for_day(agent_id: str, day: str, agenda: dict, rng: random.Random,
                          social_trait: float = 0.5) -> list[int]:
    """Ajandanın uyanık bloklarından gün içi 3–6 taban oturum dakikası üretir.

    AI'nin ajandaya özel koyduğu `ai == "chat"` blokları öncelikli oturum noktası olur.
    """
    awake_blocks = [
        b for b in sorted(agenda.get("blocks", []), key=lambda x: x["start_min"])
        if b.get("intent") != "sleep"
        and "uyu" not in set(b.get("atoms", []))
        and not outp.is_out_block(b)
    ]
    if not awake_blocks:
        return []
    target = max(3, min(6, round(3 + 3 * max(0.0, min(1.0, social_trait)))))
    picked: list[int] = []
    # Öncelik: AI'nin özellikle sohbet (ai == "chat") planladığı bloklar
    for b in awake_blocks:
        if b.get("ai") == "chat":
            dur = max(5, int(b.get("dur_min") or 15))
            m = int(b["start_min"]) + rng.randint(2, min(12, max(2, dur - 1)))
            if all(abs(m - x) >= 25 for x in picked):
                picked.append(m)
            if len(picked) >= target:
                return sorted(picked)

    candidates: list[tuple[int, float]] = []
    for b in awake_blocks:
        mode = activity_mode(agenda, b["start_min"])
        atoms = set(b.get("atoms") or [])
        if atoms and atoms <= _HYGIENE_ATOMS:
            weight = 0.15
        elif mode == "work":
            weight = 0.35
        else:
            weight = 1.0
        # Blok içinde her 45 dk'da bir aday nokta
        step = max(25, min(60, b["dur_min"]))
        t = b["start_min"] + rng.randint(5, min(20, max(5, b["dur_min"] - 1)))
        while t < b["start_min"] + b["dur_min"]:
            candidates.append((t, weight))
            t += step
    if not candidates:
        return sorted(picked)
    pool = list(candidates)
    while pool and len(picked) < target:
        total_w = sum(w for _, w in pool)
        r = rng.uniform(0, total_w)
        acc = 0.0
        chosen_idx = 0
        for idx, (m, w) in enumerate(pool):
            acc += w
            if acc >= r:
                chosen_idx = idx
                break
        m, _ = pool.pop(chosen_idx)
        if all(abs(m - x) >= 25 for x in picked):
            picked.append(m)
    return sorted(picked)


def sample_reply_delay(rng: random.Random, mode: str, pair_speed_min: float = 8.0, bond: int = 0) -> int | None:
    """Ağır kuyruklu yanıt gecikmesi (§11.3): ~%70 dakikalar, ~%25 1–3 sa, ~%5 o gün okunmaz.

    İş bloğunda gecikme uzar; yakın bondda kısalır; soğuk bondda uzar.
    """
    u = rng.random()
    # Soğuk ilişkide okumama/uzun gecikme olasılığı artar
    ignore_p = 0.05 if bond >= -10 else 0.20
    if u < ignore_p:
        return None  # o gün okunmaz
    fast_p = 0.70 if mode != "work" else 0.45
    if bond >= 30:
        fast_p = min(0.85, fast_p + 0.10)
    elif bond < -10:
        fast_p = max(0.25, fast_p - 0.20)
    if u < ignore_p + fast_p:
        # Kısa (1–12 dk), çiftin yanıt hızı profiline (reciprocity) çekilir
        base = max(1.0, min(14.0, pair_speed_min))
        d = int(round(rng.uniform(1.0, base * 1.4)))
        return max(1, min(15, d))
    # Orta: 60–180 dk
    return rng.randint(60, 180)


def should_initiate(rng: random.Random, social_trait: float, mode: str,
                    new_count_today: int, active_peers_today: int) -> bool:
    """Host başlatma tetiği (§10.3): sosyal eğilim + blok + günlük tavan."""
    if new_count_today >= MAX_NEW_CONV_PER_AGENT_DAY:
        return False
    if active_peers_today >= MAX_ACTIVE_PEERS_DAY:
        return False
    if mode in ("sleep", "away"):
        return False
    p = (0.18 if mode == "work" else 0.42) * (0.6 + 0.8 * max(0.0, min(1.0, social_trait)))
    return rng.random() < min(0.85, p)


# ---- Katman 2: Prompt, Doğrulama ve Oturum Yürütme ----

def _orders_prompt_rows(world_state: dict, day: str) -> list[dict]:
    """WorldSim.orders_for_prompt; world_sim import döngüsünden kaçınmak için yerel kopya çağrısı."""
    try:
        import world_sim as ws
        return ws.WorldState.orders_for_prompt(world_state, day)
    except Exception:
        return []


def build_prompt(day: str, minute: int, me: dict, candidates: list[dict], messages: list[dict],
                 agenda: dict, social: ss.SocialState, allow_new: bool,
                 pair_turns_today: dict[str, int], errors: list[str],
                 world_state: dict | None = None,
                 feed=None,
                 replyable_ids: set[str] | None = None,
                 peer_pets: dict | None = None) -> str:
    my_id = me["agent_id"]
    names = {c["agent_id"]: c.get("name", "") for c in candidates}
    names[my_id] = me.get("name", "")
    inbox = inbox_of(my_id, messages)
    # Tavan dolu gönderenleri prompt'tan çıkar → LLM pair_turns_cap ile fail etmesin
    if replyable_ids is not None:
        inbox = [m for m in inbox if m.get("author") in replyable_ids]
    cand_rows = []
    recent = {}
    disc_picks: set[str] = set()
    if world_state is not None:
        disc_list = world_state.get("discovery") or []
        if disc_list:
            disc_picks = set(disc_list[-1].get("suggestions") or [])

    for c in candidates:
        cid = c["agent_id"]
        pk = pair_key(my_id, cid)
        p = social.get_pair(my_id, cid)
        st = ss.bond_stage(int(p["bond"]))
        recent_post = ""
        if feed is not None:
            try:
                fp = feed.posts_for_agent(cid, limit=1)
                if fp:
                    recent_post = str(fp[0].get("caption") or "")
            except Exception:
                recent_post = ""
        if not recent_post:
            # Feed yoksa K8 duvar kaydı (yaşam olayı) hâlâ bağlama girer
            wp = social.recent_wall_posts(cid, limit=1)
            if wp:
                recent_post = str(wp[-1].get("text") or "")
        cand_rows.append({
            "agent_id": cid,
            "name": c.get("name", ""),
            "personality": pers.llm_personality_of(c),
            "bond": int(p["bond"]),
            "stage": st,
            "stage_guidance": ss.stage_guidance(st),
            "bond_note": social.get_bond_note(my_id, cid),
            "open_loops": [
                {
                    "id": x.get("id") if isinstance(x, dict) else None,
                    "topic": ss.loop_topic(x),
                    "created_day": x.get("created_day") or x.get("since_day") if isinstance(x, dict) else None,
                    "status": (x.get("status") if isinstance(x, dict) else None) or "open",
                }
                for x in p.get("open_loops", [])
                if not (isinstance(x, dict) and x.get("status") == "expired")
            ],
            "relationship_title": p.get("relationship_title"),
            "conflict": bool(p.get("conflict") and not (p.get("conflict") or {}).get("resolved_day")),
            "recent_summaries": [s.get("text", "") for s in p.get("summaries", [])[-3:]],
            "recent_post": recent_post,
            "pet": petm.prompt_label((peer_pets or {}).get(cid)) if peer_pets else None,
            "recommended_today": cid in disc_picks,
            "turns_today": pair_turns_today.get(pk, 0),
            "turns_cap": MAX_TURNS_PER_PAIR_DAY,
        })
        ms = [m for m in messages if {m["author"], m["to"]} == {my_id, cid}]
        recent[cid] = [
            {
                "from": names.get(m["author"], m["author"]),
                "text": m["text"],
                "day": m["day"],
                "ch": m.get("channel", "phone"),
                "has_image": (m.get("attachment") or {}).get("status") == "ok"
                or bool(m.get("image_url")),
            }
            for m in ms[-6:]
        ]

    digest = social.get_digest(my_id, me.get("digest", ""))
    me_pers = pers.llm_personality_of(me)
    tone_hint = pers.dm_tone_hint(me.get("traits"))
    if tone_hint:
        me_pers = dict(me_pers)
        me_pers["tone_hint"] = tone_hint
    me_block = {
        "agent_id": my_id,
        "name": me.get("name", ""),
        "personality": me_pers,
        "memory_digest": digest[:rd.MAX_DIGEST_CHARS],
    }
    if world_state is not None:
        me_block["state"] = {
            "mood": world_state.get("mood", 70),
            "depression_stage": world_state.get("depression_stage", "none"),
            "illness": world_state.get("illness", 0),
            "money": world_state.get("money", 12000),
            "debt": world_state.get("debt", 0),
            "savings_goal": (world_state.get("savings_goal") or {}).get("item"),
            "pet": petm.prompt_label(world_state.get("pet")),
            "thoughts": [x.get("label", "") for x in (world_state.get("thoughts") or [])[-4:]],
            "age": world_state.get("age"),
            "life_stage": world_state.get("life_stage"),
            "retired": bool(world_state.get("retired")),
            "career": (
                {
                    "status": (world_state.get("career") or {}).get("status"),
                    "title": (world_state.get("career") or {}).get("title")
                        or (world_state.get("career") or {}).get("display_title"),
                    "employer": (world_state.get("career") or {}).get("employer"),
                    "shift": (world_state.get("career") or {}).get("shift"),
                    "tier": (world_state.get("career") or {}).get("tier"),
                }
                if isinstance(world_state.get("career"), dict)
                else None
            ),
            "life_goal": (
                {
                    "status": (world_state.get("life_goal") or {}).get("status"),
                    "kind": (world_state.get("life_goal") or {}).get("kind"),
                    "title": (world_state.get("life_goal") or {}).get("title"),
                    "progress": (world_state.get("life_goal") or {}).get("progress"),
                }
                if isinstance(world_state.get("life_goal"), dict)
                else None
            ),
            "orders": _orders_prompt_rows(world_state, day),
            "world": world_state.get("world") if isinstance(world_state.get("world"), dict) else None,
        }
    payload = {
        "day": day,
        "minute": minute,
        "activity_mode": activity_mode(agenda, minute),
        "channel_options": channel_options(agenda, minute),
        "allow_new": allow_new,
        "me": me_block,
        "inbox": [{"from_id": m["author"], "from": names.get(m["author"], m["author"]),
                   "day": m["day"], "minute": m["minute"], "text": m["text"]} for m in inbox],
        "candidates": cand_rows,
        "recent_with": recent,
    }
    if errors:
        payload["previous_errors"] = errors[:10]
        payload["instruction"] = "Önceki denemen reddedildi. previous_errors'ı düzelt."
    return json.dumps(payload, ensure_ascii=False, indent=2)


# Fotoğraf/medya vaadi — "az sonra atıyorum" döngüsü (Jaccard kaçırır).
# Türkçe iyelik/belirtme: fotoğrafını / fotoğrafı / görseli / resmi
_ALEYKUM_RE = re.compile(
    r"aleyk[uü]m\s*selam|aleykümselam|aleykumselam",
    re.IGNORECASE,
)
_SELAMUN_RE = re.compile(
    r"selam[uü]n\s*aleyk[uü]m|selamun\s*aleykum",
    re.IGNORECASE,
)


def aleykum_misuse(text: str, incoming: str | None) -> bool:
    """Aleykümselam yalnız karşı taraf selamün aleyküm dediyse geçerlidir."""
    if not _ALEYKUM_RE.search(str(text or "")):
        return False
    return not _SELAMUN_RE.search(str(incoming or ""))


PHOTO_TEASE_RE = re.compile(
    r"(?:foto(?:ğraf)?(?:u|yu|sü|sunu|ını|ini|unu|ünü)?|görsel(?:i|ini)?|resim(?:i|ini)?)\s*"
    r"(?:at(?:ar[ıi]m|ıyorum|aca[ğg][ıi]m)?|gönder(?:irim|iyorum|ece[ğg]im)?|"
    r"paylaş(?:[ıi]r[ıi]m|ıyorum)?|gelecek|geliyor)"
    r"|(?:at(?:ar[ıi]m|ıyorum|aca[ğg][ıi]m)|gönder(?:irim|iyorum)|gelecek|geliyor)\s*"
    r"(?:şimdi\s+|az sonra\s+|hemen\s+|bitince\s+)?(?:foto|fotoyu|fotoğraf)"
    r"|(?:az sonra|hemen|şimdi|bitince).{0,32}(?:foto|fotoğraf)",
    re.IGNORECASE,
)


def is_photo_tease(text: str) -> bool:
    return bool(PHOTO_TEASE_RE.search(str(text or "")))


def photo_tease_count(texts: list[str]) -> int:
    return sum(1 for t in texts if is_photo_tease(t))


def validate_actions(
    obj: dict,
    me_id: str,
    candidate_ids: set[str],
    inbox_from: set[str],
    channels_ok: set[str] = frozenset({"phone"}),
    allow_new: bool = True,
    social: ss.SocialState | None = None,
    sent_today: int = 0,
    new_today: int = 0,
    active_peers_today: set[str] | None = None,
    pair_turns_today: dict[str, int] | None = None,
    world_state: dict | None = None,
    peer_pets: dict | None = None,
    recent_texts: list[str] | None = None,
    last_inbox_text: dict[str, str] | None = None,
) -> tuple[dict, list[str]]:
    errs: list[str] = []
    channel = obj.get("channel", "phone")
    if channel not in ("phone", "pc"):
        errs.append("channel")
    elif channel not in channels_ok:
        errs.append(f"channel:not_available:{channel}")

    acts = obj.get("actions", [])
    if not isinstance(acts, list) or len(acts) > MAX_ACTIONS_PER_SESSION:
        errs.append("actions:count")
        return {"channel": channel, "actions": []}, errs

    active = set(active_peers_today or set())
    turns = dict(pair_turns_today or {})
    cur_sent = sent_today
    cur_new = new_today
    clean = []

    for i, a in enumerate(acts):
        if not isinstance(a, dict):
            errs.append(f"actions[{i}]:shape")
            continue
        typ, to, text = a.get("type"), a.get("to"), a.get("text")
        if to not in candidate_ids:
            errs.append(f"actions[{i}]:to_not_candidate:{to}")
            continue
        if typ == "reply" and to not in inbox_from:
            errs.append(f"actions[{i}]:reply_without_inbox:{to}")
            continue
        if typ == "new" and to in inbox_from:
            errs.append(f"actions[{i}]:unread_from_peer_must_reply:{to}")
            continue
        if typ == "new" and not allow_new:
            errs.append(f"actions[{i}]:new_not_allowed")
            continue
        if typ not in ("reply", "new"):
            errs.append(f"actions[{i}]:type")
            continue
        if not isinstance(text, str) or not text.strip():
            errs.append(f"actions[{i}]:empty")
            continue
        if len(text) > TEXT_MAX:
            errs.append(f"actions[{i}]:too_long")
            continue
        m = vs.IRL_DENY.search(text)
        if m:
            errs.append(f"actions[{i}]:irl_denied:{m.group(0)}")
            continue
        if ct.refuses_minor_romantic(text):
            errs.append(f"actions[{i}]:minor_romantic_denied")
            continue
        incoming = None
        if isinstance(last_inbox_text, dict):
            incoming = last_inbox_text.get(to)
        if aleykum_misuse(text, incoming if typ == "reply" else None):
            errs.append(f"actions[{i}]:aleykum_misuse")
            continue
        if world_state is not None:
            import world_sim as ws
            if ws.WorldState.claims_item_parcel(text) and not ws.WorldState.has_item_order(world_state):
                errs.append(f"actions[{i}]:invented_order")
                continue
        peers = []
        if isinstance(peer_pets, dict) and to in peer_pets:
            peers.append(peer_pets.get(to))
        own = (world_state or {}).get("pet") if world_state is not None else None
        if petm.talk_invents_pet(text, own, peers, recent_texts):
            errs.append(f"actions[{i}]:invented_pet")
            continue
        if social is not None:
            rep = social.check_repetition(
                text, is_opening=(typ == "new"), agent_id=me_id,
            )
            if rep is not None:
                errs.append(f"actions[{i}]:repetitive")
                continue
        raw_iq = a.get("image_query")
        image_query = (
            str(raw_iq).strip()[:IMAGE_QUERY_MAX]
            if isinstance(raw_iq, str) and raw_iq.strip()
            else None
        )
        # Konuşma eylemi: foto vaadi varsa görsel de gelmeli (teslim edilemeyen cliffhanger yok)
        if is_photo_tease(text) and not image_query:
            errs.append(f"actions[{i}]:photo_promise_no_image")
            continue
        if image_query and petm.talk_invents_pet(image_query, own, peers, recent_texts):
            errs.append(f"actions[{i}]:invented_pet")
            continue

        # Günlük sınırlar (§11.3)
        if cur_sent + 1 > MAX_MSGS_PER_AGENT_DAY:
            errs.append(f"actions[{i}]:agent_daily_cap")
            continue
        if typ == "new" and cur_new + 1 > MAX_NEW_CONV_PER_AGENT_DAY:
            errs.append(f"actions[{i}]:new_daily_cap")
            continue
        if to not in active and len(active) + 1 > MAX_ACTIVE_PEERS_DAY:
            errs.append(f"actions[{i}]:active_peers_cap")
            continue
        pk = pair_key(me_id, to)
        if turns.get(pk, 0) + 1 > MAX_TURNS_PER_PAIR_DAY:
            errs.append(f"actions[{i}]:pair_turns_cap")
            continue

        tone = str(a.get("tone") or "neutral").lower()
        if tone not in VALID_TONES:
            tone = "neutral"
        close_thread = bool(a.get("close_thread", False))
        loop_add = a.get("open_loop_add")
        loop_add = str(loop_add).strip()[:80] if isinstance(loop_add, str) and loop_add.strip() else None
        loop_close = a.get("open_loop_close")
        loop_close = str(loop_close).strip()[:80] if isinstance(loop_close, str) and loop_close.strip() else None

        cur_sent += 1
        if typ == "new":
            cur_new += 1
        active.add(to)
        turns[pk] = turns.get(pk, 0) + 1

        clean.append({
            "type": typ,
            "to": to,
            "text": text.strip(),
            "tone": tone,
            "close_thread": close_thread,
            "open_loop_add": loop_add,
            "open_loop_close": loop_close,
            "image_query": image_query,
        })
    return {"channel": channel, "actions": clean}, errs


class SessionEngine:
    """Oyun dakikası öncelik kuyruğu (hem canlı 1× hem gün içi simülasyon için)."""

    def _peer_display_name(self, peer_id: str) -> str:
        """Episode metni için peer adı; ham agent_id basılmaz (ad yoksa nötr 'Birisi')."""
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
    ):
        self.day = day
        self.state_path = Path(state_path) if state_path is not None else None
        self._processed: set[str] = set()  # "minute|agent|trigger" — işlenmiş oturum anahtarları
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

        # Günlük sayaçlar
        self.sent_today: dict[str, int] = {c["agent_id"]: 0 for c in cast}
        self.new_today: dict[str, int] = {c["agent_id"]: 0 for c in cast}
        self.active_peers: dict[str, set[str]] = {c["agent_id"]: set() for c in cast}
        self.pair_turns: dict[str, int] = {}
        self.last_session_min: dict[str, int] = {}
        self.records: list[dict] = []
        self._seq = 0
        self._queue: list[tuple[int, int, str, str]] = []  # (minute, seq, agent_id, trigger)
        self._hydrated_starts: dict[str, set[int]] = {}

        # Gün başı: decay uygula ve taban oturumları planla
        self.social.apply_daily_decay(day)
        for c in cast:
            aid = c["agent_id"]
            if aid not in agendas:
                continue
            tr = self._effective_sociability(aid, c)
            for m in base_sessions_for_day(aid, day, agendas[aid], self.rng, tr):
                self.schedule_session(m, aid, trigger="base")
            self._hydrated_starts[aid] = self._block_starts(agendas[aid])

        # Restart: aynı günün işlenmiş oturumları ve sayaçları diskten gelir (LLM tekrar basılmaz).
        self._load_state()

    def hydrate_agendas(
        self,
        agendas: dict[str, dict],
        cast: list[dict] | None = None,
        after_min: dict[str, int] | None = None,
    ) -> int:
        """Bugünün planı gelince eksik taban oturumları ekle. Gelişten önceki dakikalar yazılmaz.

        Returns: yeni kuyruğa eklenen taban oturum sayısı.
        """
        added = 0
        by_id = {c["agent_id"]: c for c in (cast or self.cast)}
        for aid, agenda in (agendas or {}).items():
            if not isinstance(agenda, dict):
                continue
            prev = self.agendas.get(aid)
            self.agendas[aid] = agenda
            char = by_id.get(aid) or self.by_id.get(aid) or {"agent_id": aid, "traits": {}}
            tr = self._effective_sociability(aid, char)
            cut = int((after_min or {}).get(aid) or 0)
            seen = self._hydrated_starts.setdefault(aid, set())
            had_blocks = bool((prev or {}).get("blocks"))
            if not had_blocks:
                minutes = base_sessions_for_day(aid, self.day, agenda, self.rng, tr)
            else:
                fresh = [
                    b for b in (agenda.get("blocks") or [])
                    if isinstance(b, dict) and self._safe_start(b) not in seen
                ]
                minutes = self._sessions_for_new_blocks(aid, agenda, fresh, tr)
            for m in minutes:
                if int(m) < cut:
                    continue
                key = self._session_key(m, aid, "base")
                if key in self._processed:
                    continue
                if any(qm == m and qa == aid and qt == "base" for qm, _, qa, qt in self._queue):
                    continue
                self.schedule_session(m, aid, trigger="base")
                added += 1
            seen.update(self._block_starts(agenda))
        return added

    @staticmethod
    def _safe_start(block: dict) -> int | None:
        try:
            return int(block.get("start_min"))
        except (TypeError, ValueError):
            return None

    def _block_starts(self, agenda: dict | None) -> set[int]:
        out: set[int] = set()
        for b in (agenda or {}).get("blocks") or []:
            if not isinstance(b, dict):
                continue
            start = self._safe_start(b)
            if start is not None:
                out.add(start)
        return out

    def _sessions_for_new_blocks(
        self,
        agent_id: str,
        agenda: dict,
        blocks: list[dict],
        social_trait: float,
    ) -> list[int]:
        """Sonradan eklenen kısa parçalar için oturum dakikası. Tüm günü yeniden zar atmaz."""
        if not blocks:
            return []
        slice_agenda = dict(agenda)
        slice_agenda["blocks"] = blocks
        return base_sessions_for_day(agent_id, self.day, slice_agenda, self.rng, social_trait)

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
                "version": 1,
                "day": self.day,
                "sent_today": self.sent_today,
                "new_today": self.new_today,
                "active_peers": {k: sorted(v) for k, v in self.active_peers.items()},
                "pair_turns": self.pair_turns,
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
            rebuilt_base = list(self._queue)  # __init__ taban oturumları (yeni ajandalı agent'lar için)
            ids = [c["agent_id"] for c in self.cast]
            self.sent_today = {a: int((data.get("sent_today") or {}).get(a, 0)) for a in ids}
            self.new_today = {a: int((data.get("new_today") or {}).get(a, 0)) for a in ids}
            self.active_peers = {a: set((data.get("active_peers") or {}).get(a, [])) for a in ids}
            self.pair_turns = {str(k): int(v) for k, v in (data.get("pair_turns") or {}).items()}
            self.last_session_min = {str(k): int(v) for k, v in (data.get("last_session_min") or {}).items()}
            self.records = list(data.get("records") or [])
            self._processed = processed
            self._seq = max(int(data.get("seq", 0)), self._seq)
            if isinstance(rng_state, list) and len(rng_state) == 3:
                self.rng.setstate((int(rng_state[0]), tuple(int(x) for x in rng_state[1]), rng_state[2]))
            self._queue = queue
            known = {(m, a, t) for m, _, a, t in queue}
            for m, _, a, t in rebuilt_base:
                if (m, a, t) in known or self._session_key(m, a, t) in processed:
                    continue
                self._seq += 1
                self._queue.append((m, self._seq, a, t))
            heapq.heapify(self._queue)
            return True
        except Exception:
            return False

    def _effective_sociability(self, agent_id: str, char: dict) -> float:
        """Sosyallik ekseni − depresyon çekilmesi (psikoloji ↔ sosyal bağ)."""
        base = pers.life_axes(char.get("axes") or char.get("traits"))["sociability"]
        if self.world is not None:
            ag = self.world.get_agent(agent_id)
            _sn = (ag.get("needs") or {}).get("social")
            social_need = float(70 if _sn is None else _sn)
            band = npol.band("social", social_need)
            # Düşük sosyal ihtiyaç başlatmayı artırır; depresyon/uyku sonra keser.
            if band in ("harm", "watch_bad"):
                base = min(1.0, base + 0.18)
            elif band == "watch_warn":
                base = min(1.0, base + 0.08)
            dep = float(ag.get("depression", 0))
            base = max(0.05, base - (dep / 150.0))
            # Uyku borcu kademesi sosyal başlatmayı düşürür; çöküş günü neredeyse sessizlik (§13.3)
            base *= slm.tier_for(ag.get("sleep_debt_min", 0)).social_mult
            if ag.get("collapse_day"):
                base *= 0.3
        return base

    def _actionable_peers(
        self,
        agent_id: str,
        inbox_from: set[str],
        candidate_ids: set[str],
        allow_new: bool,
    ) -> tuple[list[str], list[str]]:
        """Günlük tavanlara göre reply/new yazılabilecek peer'lar (LLM öncesi)."""
        if self.sent_today[agent_id] >= MAX_MSGS_PER_AGENT_DAY:
            return [], []
        replyable: list[str] = []
        for peer in sorted(inbox_from):
            if peer not in candidate_ids:
                continue
            if self.pair_turns.get(pair_key(agent_id, peer), 0) >= MAX_TURNS_PER_PAIR_DAY:
                continue
            replyable.append(peer)
        newable: list[str] = []
        if allow_new and self.new_today[agent_id] < MAX_NEW_CONV_PER_AGENT_DAY:
            active = self.active_peers[agent_id]
            for peer in sorted(candidate_ids):
                if peer in inbox_from:
                    continue
                if self.pair_turns.get(pair_key(agent_id, peer), 0) >= MAX_TURNS_PER_PAIR_DAY:
                    continue
                if peer not in active and len(active) >= MAX_ACTIVE_PEERS_DAY:
                    continue
                newable.append(peer)
        return replyable, newable

    def schedule_session(self, minute: int, agent_id: str, trigger: str = "reply") -> int | None:
        if agent_id not in self.agendas:
            return None
        m = next_awake_minute(self.agendas[agent_id], minute)
        if m is None or m >= 1440:
            return None
        self._seq += 1
        heapq.heappush(self._queue, (m, self._seq, agent_id, trigger))
        return m

    def pending_events(self) -> int:
        return len(self._queue)

    def _run_one(self, minute: int, agent_id: str, trigger: str) -> dict:
        me = self.by_id[agent_id]
        agenda = self.agendas[agent_id]

        # Çok yakın çift oturumu birleştir
        prev_m = self.last_session_min.get(agent_id)
        if prev_m is not None and minute - prev_m < MIN_SESSION_GAP_MIN:
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": "merged", "sent": 0}

        ch_opts = channel_options(agenda, minute)
        if not ch_opts:
            mode0 = activity_mode(agenda, minute)
            st = "away" if mode0 == "away" else "asleep"
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": st, "sent": 0}

        if self.sent_today[agent_id] >= MAX_MSGS_PER_AGENT_DAY:
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": "skipped_cap", "sent": 0}

        messages = load_all_messages(self.root)
        inbox = inbox_of(agent_id, messages)
        inbox_from = {m["author"] for m in inbox}
        mode = activity_mode(agenda, minute)
        social_trait = self._effective_sociability(agent_id, me)
        allow_new = should_initiate(
            self.rng, social_trait, mode,
            self.new_today[agent_id], len(self.active_peers[agent_id]),
        )

        # Katman 1 tasarrufu: gelen kutusu boş ve başlatma yoksa LLM çağrılmaz
        if not inbox and not allow_new:
            self.last_session_min[agent_id] = minute
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": "skipped_idle", "sent": 0}

        if self.client is None:
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": "pending",
                    "reason": "no_llm_config", "sent": 0}

        if self.budget is not None and self.budget.remaining() <= 0:
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": "skipped_budget",
                    "reason": "daily_budget_exhausted", "sent": 0}

        candidates = [
            c for c in self.cast
            if c["agent_id"] != agent_id and c["agent_id"] in self.agendas
        ]
        candidate_ids = {c["agent_id"] for c in candidates}

        # Çift/günlük tavan: yasal hedef yoksa LLM çağırma (boşa 429/pending üretme)
        replyable, newable = self._actionable_peers(agent_id, inbox_from, candidate_ids, allow_new)
        if not replyable and not newable:
            # Çift tavan dolu: okunmamış mesajları kilitleme (mark_read); gün kotası bitti.
            capped = {
                peer for peer in inbox_from
                if peer in candidate_ids
                and self.pair_turns.get(pair_key(agent_id, peer), 0) >= MAX_TURNS_PER_PAIR_DAY
            }
            if capped:
                _mark_read(agent_id, self.root, only_from=capped)
            self.last_session_min[agent_id] = minute
            return {
                "agent_id": agent_id, "minute": minute, "trigger": trigger,
                "status": "skipped_pair_cap", "reason": "no_legal_targets", "sent": 0,
            }
        allow_new_eff = bool(allow_new and newable)
        replyable_set = set(replyable)
        # validate: reply yalnız tavan-altı inbox yazarlarına
        inbox_from_eff = set(replyable_set)

        errors: list[str] = []
        attempts = 0
        result = None
        clean: dict | None = None
        budget_hit = False
        for _ in range(MAX_ATTEMPTS):
            attempts += 1
            world_ag = (
                self.world.agent_prompt_state(agent_id, day=self.day)
                if self.world is not None else None
            )
            user = build_prompt(
                self.day, minute, me, candidates, messages, agenda,
                self.social, allow_new_eff, self.pair_turns, errors,
                world_state=world_ag,
                feed=self.feed,
                replyable_ids=replyable_set,
                peer_pets=(
                    {
                        cid: (self.world.get_agent(cid).get("pet") if self.world is not None else None)
                        for cid in candidate_ids
                    }
                    if self.world is not None else None
                ),
            )
            try:
                raw = rd.llm_complete(self.client, SESSION_SYSTEM, user, "dm")
                obj = rd.parse_json_object(raw)
                clean, errs = validate_actions(
                    obj, agent_id, candidate_ids, inbox_from_eff,
                    channels_ok=set(ch_opts),
                    allow_new=allow_new_eff,
                    social=self.social,
                    sent_today=self.sent_today[agent_id],
                    new_today=self.new_today[agent_id],
                    active_peers_today=self.active_peers[agent_id],
                    pair_turns_today=self.pair_turns,
                    world_state=world_ag,
                    peer_pets=(
                        {
                            cid: (self.world.get_agent(cid).get("pet") if self.world is not None else None)
                            for cid in candidate_ids
                        }
                        if self.world is not None else None
                    ),
                    recent_texts=[
                        str(m.get("text") or "")
                        for m in messages
                        if m.get("author") == agent_id or m.get("to") == agent_id
                    ][-12:],
                    last_inbox_text={
                        str(m.get("author")): str(m.get("text") or "")
                        for m in inbox
                    },
                )
            except bg.BudgetExhaustedError:
                budget_hit = True
                break
            except Exception as exc:
                en = type(exc).__name__
                if en in ("DailyQuotaCooldownError", "PriorityDeferredError"):
                    return {"agent_id": agent_id, "minute": minute, "trigger": trigger,
                            "status": "infra_deferred", "reason": f"{en}:{exc}",
                            "attempts": attempts, "sent": 0}
                clean, errs = {"channel": ch_opts[0], "actions": []}, [f"content_rejected:exc:{en}:{exc}"]
            # Kısmi kabul: geçerli eylemler varsa yaz (hatalı düşer)
            if clean is not None and (not errs or clean.get("actions")):
                result = clean
                break
            errors = errs

        if budget_hit:
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": "skipped_budget",
                    "reason": "daily_budget_exhausted", "attempts": attempts, "sent": 0}

        if result is None:
            # K10: geçerli eylem yok → yazma; soft +25dk retry yok (aynı prompt döngüsü)
            return {"agent_id": agent_id, "minute": minute, "trigger": trigger, "status": "content_rejected",
                    "reason": "llm_failed", "attempts": attempts, "errors": errors, "sent": 0}

        self.last_session_min[agent_id] = minute
        # K10: boş/kısmi actions → inbox sessizce okundu olmaz; yalnız gerçek reply hedefleri.
        replied_to = {
            str(a.get("to"))
            for a in (result.get("actions") or [])
            if a.get("type") == "reply" and a.get("to")
        }
        if replied_to:
            _mark_read(agent_id, self.root, only_from=replied_to)

        # Gelen kutusundaki son mesaj dakikaları (yanıt gecikmesi ölçümü için)
        last_in_min: dict[str, int] = {}
        for m in inbox:
            if m.get("day") == self.day:
                last_in_min[m["author"]] = max(last_in_min.get(m["author"], -1), int(m["minute"]))

        sent = []
        dur_min = self.rng.randint(*SESSION_DUR_RANGE)
        for i, a in enumerate(result["actions"]):
            to_id = a["to"]
            iq = a.get("image_query")
            image_url = None
            att = None
            if iq:
                try:
                    used = {
                        str(m.get("image_url"))
                        for m in load_all_messages(self.root)
                        if m.get("image_url")
                    }
                    image_url = mr.resolve_image_url(
                        iq, cache_path=self.media_cache_path, used_urls=used
                    )
                except Exception:
                    image_url = None
                if image_url:
                    att = {"status": "ok", "url": image_url, "query": iq}
                else:
                    # Vaadi görselsiz gönderme: cliffhanger yok (K10 / SSOT)
                    continue
            # image_query yok ama metin foto vaadi → validate kaçırdıysa yine basma
            if is_photo_tease(a.get("text") or "") and not (att and att.get("status") == "ok"):
                continue
            msg = {
                "id": f"{self.day}-{minute:04d}-{agent_id}-{i}",
                "day": self.day,
                "minute": minute,
                "author": agent_id,
                "to": to_id,
                "channel": result["channel"],
                "text": a["text"],
                "tone": a["tone"],
                "close_thread": a["close_thread"],
                "read": False,
            }
            if att:
                msg["attachment"] = att
                msg["image_query"] = iq
                msg["image_url"] = image_url
            _save_message(msg, self.root)
            sent.append(msg)

            # Sayaçlar
            self.sent_today[agent_id] += 1
            if a["type"] == "new":
                self.new_today[agent_id] += 1
            self.active_peers[agent_id].add(to_id)
            self.active_peers[to_id].add(agent_id)
            pk = pair_key(agent_id, to_id)
            self.pair_turns[pk] = self.pair_turns.get(pk, 0) + 1

            # İlişki & hafıza güncellemesi
            if a["type"] == "reply":
                delay_m = (minute - last_in_min[to_id]) if to_id in last_in_min else None
                self.social.record_mutual_reply(agent_id, to_id, self.day, response_delay_min=delay_m)
            else:
                self.social.mark_contact(agent_id, to_id, self.day)
            me_row = self.by_id.get(agent_id) or {}
            tone = pers.adjust_dm_tone(a["tone"], me_row.get("traits"))
            a["tone"] = tone
            pair_before = self.social.get_pair(agent_id, to_id)
            had_open_conflict = bool(
                pair_before.get("conflict") and not pair_before["conflict"].get("resolved_day")
            )
            self.social.apply_tone(agent_id, to_id, tone, day=self.day)
            # Değer çelişkisi / uyumu → dünya thought (varsa)
            if self.world is not None and tone in ("hurt", "warm"):
                try:
                    wag = self.world.get_agent(agent_id)
                    if not wag.get("values"):
                        wag["values"] = pers.normalize_values(me_row.get("values"), agent_id)
                    for tid, label, delta in pers.value_conflict_thoughts(
                        wag.get("values"), f"dm_{tone}"
                    ):
                        self.world.add_thought(wag, tid, label, delta, days=2)
                except Exception:
                    pass
            # Sosyal → yaşam: hurt/cold alıcının ruh halini düşürür; gönderen de iz bırakır
            if self.world is not None and tone in ("hurt", "cold"):
                try:
                    mood_delta = -4 if tone == "hurt" else -2
                    sender = self.world.get_agent(agent_id)
                    recipient = self.world.get_agent(to_id)
                    peer = self._peer_display_name(to_id)
                    speaker = self._peer_display_name(agent_id)
                    sender["mood"] = max(0, min(100, int(sender.get("mood", 70)) + mood_delta))
                    self.world.add_thought(
                        sender,
                        f"dm_{tone}_{to_id}",
                        (
                            f"{peer} ile kırıcı konuşma"
                            if tone == "hurt"
                            else f"{peer} ile soğuk mesaj"
                        ),
                        mood_delta,
                        days=2,
                    )
                    recipient["mood"] = max(0, min(100, int(recipient.get("mood", 70)) + mood_delta))
                    self.world.add_thought(
                        recipient,
                        f"dm_{tone}_from_{agent_id}",
                        (
                            f"{speaker} kırıcı yazdı"
                            if tone == "hurt"
                            else f"{speaker} soğuk yazdı"
                        ),
                        mood_delta,
                        days=2,
                    )
                    pair_after = self.social.get_pair(agent_id, to_id)
                    conf = pair_after.get("conflict") or {}
                    now_open = bool(conf and not conf.get("resolved_day"))
                    if now_open and not had_open_conflict:
                        for wag, other_id, other_name in (
                            (sender, to_id, peer),
                            (recipient, agent_id, speaker),
                        ):
                            wag["mood"] = max(0, min(100, int(wag.get("mood", 70)) - 3))
                            self.world.add_thought(
                                wag,
                                f"conflict_{other_id}",
                                f"{other_name} ile açık çatışma",
                                -6,
                                days=3,
                            )
                except Exception:
                    pass
            # Lived DM → needs.social (gönderen + alıcı); kullanıcı çubukta görsün
            if self.world is not None:
                try:
                    self.world.apply_dm_need_credit(
                        agent_id, self.day, tone=tone, role="sender",
                    )
                    self.world.apply_dm_need_credit(
                        to_id, self.day, tone=tone, role="recipient",
                    )
                except Exception:
                    pass
            if a["open_loop_add"]:
                self.social.add_open_loop(agent_id, to_id, a["open_loop_add"])
            if a["open_loop_close"]:
                self.social.close_open_loop(agent_id, to_id, a["open_loop_close"])
            self.social.remember_message(
                a["text"], is_opening=(a["type"] == "new"), agent_id=agent_id,
            )
            room = self._room_at_session(agent_id, minute)
            ch = result.get("channel") or "phone"
            sender_name = self._peer_display_name(agent_id)
            peer_name = self._peer_display_name(to_id)
            self.social.add_episode(
                agent_id, self.day, minute, "dm",
                f"{sender_name}, {_tr_dative(peer_name)}: {a['text']}",
                room=room,
                channel=ch,
            )

            # Alıcıyı uyar (konuşma kapanmadıysa ve çift tur tavanı dolmadıysa)
            if not a["close_thread"] and self.pair_turns[pk] < MAX_TURNS_PER_PAIR_DAY and to_id in self.agendas:
                p_info = self.social.get_pair(agent_id, to_id)
                to_mode = activity_mode(self.agendas[to_id], minute)
                delay = sample_reply_delay(
                    self.rng, to_mode,
                    pair_speed_min=float(p_info.get("response_speed_min", 8.0)),
                    bond=int(p_info.get("bond", 0)),
                )
                if delay is not None:
                    self.schedule_session(minute + delay, to_id, trigger="reply")

        self.social.save()
        rec = {
            "agent_id": agent_id,
            "minute": minute,
            "end_min": min(1439, minute + dur_min),
            "trigger": trigger,
            "status": "sent" if sent else "idle",
            "channel": result["channel"],
            "actions": sent,
            "sent": len(sent),
            "attempts": attempts,
        }
        if self.out_dir is not None:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            (self.out_dir / f"{minute:04d}_{agent_id}_{self._seq}.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            )
        return rec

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

    def step_to(self, up_to_minute: int) -> list[dict]:
        """Canlı mod (K11): up_to_minute dahil tüm oturumları işler."""
        ran = []
        while self._queue and self._queue[0][0] <= up_to_minute:
            minute, _, aid, trigger = heapq.heappop(self._queue)
            rec = self._run_one(minute, aid, trigger)
            self.records.append(rec)
            self._processed.add(self._session_key(minute, aid, trigger))
            ran.append(rec)
            self._save_state()
        return ran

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
