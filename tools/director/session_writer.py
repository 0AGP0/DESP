#!/usr/bin/env python3
"""M7 Session Writer: ajanda surf paketleri için WEB metin (K2, K4).

- DM 1:1 artık messaging.SessionEngine (bu modülün chat_turns yolu EMEKLİ / yalnız surf).
- Gezinmede konu kapısı yok; metin yazıldığı gibi saklanır. Yalnız sert güvenlik sınırı reddeder.
- Emekli chat yolunda eski kapılar (validate_session IRL denylist) durur.
- Günlük bütçe: agent başına en fazla MAX_SESSIONS_PER_DAY paket (§10 / M7 ≤5).
- Hata → 1 yeniden deneme → pending (sahte içerik yok, K10).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import content_tone as ct  # noqa: E402
import personality as pers  # noqa: E402
import pet_model as petm  # noqa: E402
import run_director as rd  # noqa: E402
import validate_session as vs  # noqa: E402
import world_sim as wsim  # noqa: E402

MAX_SESSIONS_PER_DAY = 5
MAX_ATTEMPTS = 2

SESSION_SYSTEM = (
    "Sen DESP karakterinin internette gezinirken baktıklarını yazıyorsun. Çıktı web uygulamasında okunacak.\n"
    + ct.SURF_TONE
    + """

- Karakterin bu sırada bilgisayarda veya telefonda açtığı başlıkları, aramaları, videoları ve yorumları yaz.
- "block_note" ve "block_atoms" o an ne yaptığını söyler; içerik buna uysun.
- Karakterin kişiliğini, ilgi alanlarını ve dünkü hafızasını (digest) yansıtsın. Her karakter farklı şeylere bakar.
- Türkçe yaz. Kısa, gündelik, doğal.
- "saat" alanı bu bloğun saatidir; vaktine uygun yaz.
- "state" karakterin gerçek durumudur: işi, parası, evcil hayvanı (pet) ve siparişleri (orders). Kendi hayatı hakkında yazarken bunlara uy.
- Yalnızca JSON döndür.

{"hud_line": "kısa başlık", "surf_lines": ["kısa bir satır", ... 3-6 adet]}
"""
)

CHAT_SESSION_SYSTEM = (
    "Sen DESP agent'ının online yaşamını yazıyorsun. Çıktı web uygulamasında okunacak.\n"
    + ct.TONE
    + """

Kurallar (ihlal = reddedilir):
- Yalnızca ONLINE içerik: surf (ilgi çeken başlık/yorum/arama) veya internet üzerinden DM.
- Fiziki buluşma, mekan, randevu, "kahveye gel", "yarın buluşalım" YASAK. Agent'lar sadece internet üzerinden konuşur.
- Karakterin arketipini, özelliklerini ve dünkü hafızasını (digest) yansıtsın. Her agent farklı yazar.
- Türkçe yaz. Kısa, gündelik, doğal.
- "saat" alanı bu bloğun saatidir; öğleden sonra/akşam "sabah" deme, vaktine uygun yaz.
- "state.career" karakterin gerçek iş durumudur (çalışıyorsa iş arıyor veya yeni iş teklifi bekliyor diye uydurma).
- Eşya kargosu yalnız state.orders içindeki gerçek eşya siparişi için yazılır. Yoksa kargo uydurma.
- Evcil türü state.pet içinde yazar. Balığı kedi yapma. Balık veya tavşan için mama deme; yem de.
- Yalnızca JSON döndür.

Surf için: {"hud_line": "<=40 karakter özet", "surf_lines": ["<=80 karakter", ... 3-6 adet]}
Chat için: {"hud_line": "<=40 karakter özet", "chat_turns": [{"role":"self"|"other","text":"<=120 karakter"}, ... 4-8 adet]}
Chat'te "self" = bu agent, "other" = muhatap. İlk replik "self" ya da "other" olabilir; sırayla konuşsunlar.
"""
)


def pick_peer(character: dict, cast: list[dict], day: str) -> dict | None:
    """Host seçimi: deterministik, kendisi hariç. Bond başlangıcı 0 (§10.3)."""
    others = [c for c in cast if c["agent_id"] != character["agent_id"]]
    if not others:
        return None
    import hashlib

    h = int(hashlib.sha256(f"{character['agent_id']}|{day}|peer".encode()).hexdigest(), 16)
    p = others[h % len(others)]
    return {"agent_id": p["agent_id"], "name": p.get("name", ""), "blurb": p.get("blurb", ""), "bond": 0}


def build_prompt(
    kind: str,
    character: dict,
    day: str,
    block: dict,
    digest: str,
    peer: dict | None,
    catalog: dict[str, dict],
    errors: list[str],
    world_state: dict | None = None,
) -> str:
    labels = [catalog[a].get("label", a) for a in block["atoms"] if a in catalog]
    if kind == "surf":
        import block_executor as be
        labels = [be.ATOM_TR.get(a) or catalog[a].get("label", a) for a in block["atoms"] if a in catalog]
    s_min = int(block.get("start_min") or 0)
    payload = {
        "kind": kind,
        "day": day,
        "saat": f"{s_min // 60:02d}:{s_min % 60:02d}",
        "block_intent": block.get("intent", ""),
        "block_atoms": labels,
        "character": {
            "agent_id": character["agent_id"],
            "name": character.get("name", ""),
            "personality": pers.llm_personality_of(character),
        },
        "memory_digest": digest[: rd.MAX_DIGEST_CHARS],
    }
    blk_note = str(block.get("note") or "").strip()[:140]
    if blk_note:
        payload["block_note"] = blk_note
    if world_state is not None:
        career_raw = world_state.get("career") if isinstance(world_state.get("career"), dict) else None
        career_ctx = (
            {
                "status": career_raw.get("status"),
                "title": career_raw.get("title"),
                "employer": career_raw.get("employer"),
                "shift": career_raw.get("shift"),
            }
            if career_raw
            else None
        )
        payload["state"] = {
            "mood": world_state.get("mood", 70),
            "depression_stage": world_state.get("depression_stage", "none"),
            "illness": world_state.get("illness", 0),
            "money": world_state.get("money", 12000),
            "debt": world_state.get("debt", 0),
            "career": career_ctx,
            "savings_goal": (world_state.get("savings_goal") or {}).get("item"),
            "pet": petm.prompt_label(world_state.get("pet")),
            "orders": wsim.WorldState.orders_for_prompt(world_state, day),
        }
        # L6: surf/chat dünya haberi ve kesinti bağlamı
        world = world_state.get("world") if isinstance(world_state.get("world"), dict) else None
        if world:
            payload["world"] = {
                "calendar": world.get("calendar"),
                "latest_news": world.get("latest_news"),
                "outage": bool(world.get("outage")),
            }
            if world.get("outage") and kind == "surf":
                payload["instruction"] = (
                    (payload.get("instruction") or "")
                    + " Ağ kesintisi var: surf satırları kısa, bağlantı şikâyeti içerebilir."
                ).strip()
    if peer is not None:
        payload["peer"] = peer
    if errors:
        payload["previous_errors"] = errors[:10]
        payload["instruction"] = "Önceki denemen reddedildi. previous_errors'ı düzelt."
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _text(x) -> str:
    """Modelin yazdığı metin; kırpılmaz."""
    if isinstance(x, dict):
        x = " ".join(str(v).strip() for v in x.values() if isinstance(v, str) and v.strip())
    return x.strip() if isinstance(x, str) else ""


def _lines(raw) -> list[str]:
    if isinstance(raw, str):
        raw = raw.splitlines()
    if not isinstance(raw, list):
        return []
    return [t for t in (_text(x) for x in raw) if t]


def feedback_line(pack: dict) -> str:
    """Ruh hali geri beslemesi için tek satır; başlık yoksa ilk adım."""
    return str(pack.get("hud_line") or "") or next(iter(pack.get("surf_lines") or []), "")


def normalize(raw: dict, kind: str, character: dict, day: str, block: dict, peer: dict | None) -> dict:
    pack = {
        "agent_id": character["agent_id"],
        "day": day,
        "intent": block.get("intent", ""),
        "kind": kind,
        "hud_line": _text(raw.get("hud_line")) if kind == "surf"
        else ct.truncate_natural(str(raw.get("hud_line", "")), 40),
        "chat_with": peer["agent_id"] if (kind == "chat" and peer) else None,
        "surf_lines": [],
        "chat_turns": [],
    }
    if kind == "surf":
        pack["surf_lines"] = _lines(raw.get("surf_lines"))
    else:
        turns = []
        for t in raw.get("chat_turns", [])[:10]:
            if isinstance(t, dict):
                turns.append({"role": t.get("role"), "text": ct.truncate_natural(str(t.get("text", "")), 120)})
        pack["chat_turns"] = turns
    return pack


def generate(
    character: dict,
    day: str,
    block: dict,
    digest: str,
    catalog: dict[str, dict],
    client,
    peer: dict | None,
    world_state: dict | None = None,
) -> tuple[dict | None, dict]:
    """Döner: (pack | None, meta). Pack varsa validate_session'dan geçmiştir.
    None ise içerik üretilemedi (pending); şablon/fixture ile doldurulmaz (K10)."""
    kind = "chat" if block.get("ai") == "chat" else "surf"
    if kind == "chat" and peer is None:
        raise ValueError("chat session needs a peer")
    errors: list[str] = []
    attempts = 0

    if client is not None:
        for _ in range(MAX_ATTEMPTS):
            attempts += 1
            user = build_prompt(kind, character, day, block, digest, peer, catalog, errors, world_state=world_state)
            try:
                raw = rd.parse_json_object(rd.llm_complete(
                    client, SESSION_SYSTEM if kind == "surf" else CHAT_SESSION_SYSTEM, user, "session"))
                pack = normalize(raw, kind, character, day, block, peer)
                errs = vs.validate(pack)
                if kind == "chat" and world_state is not None and not errs:
                    blob = " ".join(
                        [str(pack.get("hud_line") or "")]
                        + [str(x) for x in (pack.get("surf_lines") or [])]
                        + [str(t.get("text") or "") for t in (pack.get("chat_turns") or []) if isinstance(t, dict)]
                    )
                    if wsim.WorldState.claims_item_parcel(blob) and not wsim.WorldState.has_item_order(world_state):
                        errs = ["invented_order"]
                    elif petm.talk_invents_pet(blob, world_state.get("pet")):
                        errs = ["invented_pet"]
            except Exception as exc:  # ağ / json / şema → fallback
                errs = [f"exc:{type(exc).__name__}:{exc}"]
            if not errs:
                return pack, {
                    "source": "llm",
                    "director_degraded": 0,
                    "attempts": attempts,
                    "kind": kind,
                    "errors": errors,
                }
            errors = errs

    # K10: sahte/şablon içerik YOK. Üretilemediyse pending; kuyruk yeniden dener.
    return None, {
        "source": "pending",
        "reason": "llm_failed" if client is not None else "no_llm_config",
        "attempts": attempts,
        "kind": kind,
        "errors": errors,
    }
