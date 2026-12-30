#!/usr/bin/env python3
"""Yaşam kararı: karakter o anki haline bakıp yakın saatleri yazar.

Tek seferlik gün formu yok. Hub hayat kararı için kapı tutmaz.
Cihaz fiziği `validate_playable` ile bakılır. K10: yazılamazsa pending.
"""
from __future__ import annotations

import json
from typing import Any

import personality as pers
import run_director as rd
import sleep_model as slm
import validate_agenda as va

MAX_ATTEMPTS = 2
LOOKAHEAD_MIN = 90
SLEEP_ASK_EVERY = 90
FAIL_RETRY_MIN = 5
MAX_BRIEF_CHARS = 3500

SYSTEM_PROMPT = """Sen bu karaktersin. Şu anki haline bak: saat, uyku, beden, hastalık, para, ev, dün.
Şimdi ne yapacağını kendin seç. Gerekçen bu hale dayansın. Uydurma hal yazma.
Yakın saatleri yaz. Bütün günü tek listede doldurma.
Uykudaysan kalkıp kalkmayacağına sen karar ver.
Uykuya yatıyorsan intent="sleep" ve atoms=["uyu"] yaz. Uyanıkken uyku yazma.
intent yalnız küçük latin harf, rakam ve alt çizgi olsun. atoms katalogdaki kimlikler olsun. atoms içine yalnız id yaz; slash ve oda adı yazma.
Yalnızca JSON döndür:
{"intention":"kısa niyet","blocks":[{"start_min":int,"dur_min":int,"intent":str,"ai":"none|surf|chat","atoms":[str,...],"note":str,"place":str?}]}
"""


def make_brief(
    character: dict,
    day: str,
    minute: int,
    world: dict,
    digest: str,
    *,
    asleep: bool,
    intention: str = "",
) -> dict:
    body = world.get("body_now") if isinstance(world.get("body_now"), dict) else {}
    stock = []
    for e in world.get("food_stock") or []:
        if isinstance(e, dict) and int(e.get("portions") or 0) > 0:
            stock.append(str(e.get("item") or ""))
    return {
        "day": day,
        "now_min": int(minute),
        "now_clock": world.get("now_clock") or "",
        "asleep": bool(asleep),
        "body_now": {k: int(body.get(k) or 0) for k in ("hunger", "energy", "hygiene", "bladder", "fun", "social")},
        "illness": int(world.get("illness") or 0),
        "health": int(world.get("health") or 100),
        "sleep_debt_min": int(world.get("sleep_debt_min") or 0),
        "money": int(world.get("money") or 0),
        "food_stock": [x for x in stock if x][:6],
        "digest": str(digest or "")[:400],
        "intention": str(intention or world.get("day_intention") or "")[:160],
        "name": character.get("name") or "",
    }


def brief_text(character: dict, day: str, brief: dict, catalog: dict[str, dict]) -> str:
    body = brief.get("body_now") or {}
    cat = []
    for atom_id, row in sorted(catalog.items()):
        if atom_id in va.BANNED_IN_AGENDA:
            continue
        cat.append({
            "id": atom_id,
            "oda": va.SPOT_ROOM.get(row.get("spot", ""), ""),
        })
    payload = {
        "kim": {
            "ad": character.get("name") or brief.get("name") or "",
            "kisilik": pers.llm_personality_of(character),
        },
        "saat": brief.get("now_clock"),
        "dakika": brief.get("now_min"),
        "uykuda": bool(brief.get("asleep")),
        "beden": {
            "açlık": body.get("hunger"),
            "enerji": body.get("energy"),
            "temizlik": body.get("hygiene"),
            "mesane": body.get("bladder"),
            "eğlence": body.get("fun"),
            "sosyal": body.get("social"),
        },
        "hastalık": brief.get("illness"),
        "sağlık": brief.get("health"),
        "uyku_borcu_dk": brief.get("sleep_debt_min"),
        "para": brief.get("money"),
        "stok": brief.get("food_stock") or [],
        "dün": brief.get("digest") or "",
        "niyet": brief.get("intention") or "",
        "katalog": cat[:80],
        "gün": day,
    }
    text = json.dumps(payload, ensure_ascii=False)
    return text[:MAX_BRIEF_CHARS]


def _atom_id(raw: object, catalog: dict) -> str:
    atom = str(raw or "").strip()
    if atom in catalog:
        return atom
    if "/" in atom:
        left = atom.split("/", 1)[0].strip()
        if left in catalog:
            return left
    return atom


def _normalize_stretch(raw: dict, character: dict, day: str, digest: str, catalog: dict) -> dict:
    cleaned = dict(raw)
    blocks = []
    for b in raw.get("blocks") or []:
        if not isinstance(b, dict):
            continue
        nb = dict(b)
        atoms = nb.get("atoms")
        if isinstance(atoms, list):
            nb["atoms"] = [_atom_id(a, catalog) for a in atoms]
        blocks.append(nb)
    cleaned["blocks"] = blocks
    agenda = rd.normalize(cleaned, character, day, digest, catalog=catalog)
    raw_blocks = [b for b in (raw.get("blocks") or []) if isinstance(b, dict)]
    blocks = list(agenda.get("blocks") or [])
    if raw_blocks and blocks:
        raw_last = raw_blocks[-1]
        last = max(blocks, key=lambda b: int(b.get("start_min") or 0))
        if slm.is_sleep_block(last) and isinstance(raw_last.get("dur_min"), (int, float)):
            start = int(last.get("start_min") or 0)
            last["dur_min"] = max(5, min(1440 - start, int(raw_last["dur_min"])))
    return agenda


def device_errors(agenda: dict, catalog: dict, minute: int) -> list[str]:
    errs = va.validate_playable(agenda, catalog)
    for i, b in enumerate(agenda.get("blocks") or []):
        try:
            start = int(b.get("start_min"))
        except (TypeError, ValueError):
            continue
        if start + 1 < int(minute):
            errs.append(f"blocks[{i}]:before_now")
    return errs


def merge_day(existing: dict | None, stretch: dict, minute: int) -> dict:
    day = str(stretch.get("day") or (existing or {}).get("day") or "")
    aid = str(stretch.get("agent_id") or (existing or {}).get("agent_id") or "")
    stretch_starts: list[int] = []
    for b in stretch.get("blocks") or []:
        try:
            stretch_starts.append(int(b.get("start_min") or 0))
        except (TypeError, ValueError):
            continue
    stretch_from = min(stretch_starts) if stretch_starts else int(minute)
    kept: list[dict] = []
    if existing:
        for b in existing.get("blocks") or []:
            try:
                start = int(b.get("start_min") or 0)
                end = start + int(b.get("dur_min") or 0)
            except (TypeError, ValueError):
                continue
            if end <= int(minute):
                kept.append(dict(b))
                continue
            if start <= int(minute) < end:
                nb = dict(b)
                if stretch_from < end:
                    new_dur = int(minute) - start
                    if new_dur >= 5:
                        nb["dur_min"] = new_dur
                        kept.append(nb)
                else:
                    kept.append(nb)
    cut = int(minute)
    if kept:
        last = max(kept, key=lambda b: int(b.get("start_min") or 0))
        cut = max(cut, int(last.get("start_min") or 0) + int(last.get("dur_min") or 0))
    added = []
    for b in stretch.get("blocks") or []:
        nb = dict(b)
        start = int(nb.get("start_min") or 0)
        if start < cut:
            continue
        added.append(nb)
    blocks = kept + added
    blocks.sort(key=lambda b: int(b.get("start_min") or 0))
    out = {
        "day": day,
        "agent_id": aid,
        "seed": stretch.get("seed") or (existing or {}).get("seed") or "",
        "blocks": blocks,
    }
    if stretch.get("intention"):
        out["intention"] = stretch.get("intention")
    elif existing and existing.get("intention"):
        out["intention"] = existing.get("intention")
    return out


def plan_horizon_end(agenda: dict | None, minute: int) -> int | None:
    if not agenda:
        return None
    ends = []
    for b in agenda.get("blocks") or []:
        try:
            ends.append(int(b.get("start_min") or 0) + int(b.get("dur_min") or 0))
        except (TypeError, ValueError):
            continue
    if not ends:
        return None
    return max(ends)


def plan_from_minute(agenda: dict | None, minute: int, *, asleep: bool = False) -> int:
    if asleep or not agenda:
        return int(minute)
    for b in agenda.get("blocks") or []:
        try:
            start = int(b.get("start_min") or 0)
            end = start + int(b.get("dur_min") or 0)
        except (TypeError, ValueError):
            continue
        if start <= int(minute) < end:
            return end
    return int(minute)


def needs_decision(agenda: dict | None, minute: int, *, asleep: bool, last_ask_min: int | None) -> bool:
    # Gece yarısı dakika geri sarılır; dünkü soru saati bugünü kilitlemesin.
    if last_ask_min is not None and int(minute) < int(last_ask_min):
        last_ask_min = None
    if asleep or agenda is None:
        if last_ask_min is None:
            return True
        if int(minute) - int(last_ask_min) >= SLEEP_ASK_EVERY:
            return True
        if agenda is None:
            return False
    end = plan_horizon_end(agenda, minute)
    if end is None:
        return True
    if int(minute) >= int(end):
        return True
    if end >= 1440:
        return False
    if int(end) - int(minute) > LOOKAHEAD_MIN:
        return False
    # Kısa parça yazıldıktan sonra ufuk dolana kadar yeniden sorma.
    if last_ask_min is not None and int(last_ask_min) >= int(end) - LOOKAHEAD_MIN:
        return False
    return True


def decide(
    character: dict,
    day: str,
    minute: int,
    brief: dict,
    catalog: dict[str, dict],
    client: Any,
) -> tuple[dict | None, dict]:
    if client is None:
        return None, {"source": "pending", "reason": "no_llm_config", "attempts": 0, "errors": []}
    errors: list[str] = []
    attempts = 0
    digest = str(brief.get("digest") or "")
    for _ in range(MAX_ATTEMPTS):
        attempts += 1
        user = brief_text(character, day, brief, catalog)
        if errors:
            user += "\nÖnceki cihaz hatası: " + "; ".join(errors[:8])
            user += "\natoms yalnız katalog id olsun; kitap/Sofa yazma, kitap yaz."
        try:
            raw = rd.parse_agenda_json(rd.llm_complete(client, SYSTEM_PROMPT, user, "director"))
            agenda = _normalize_stretch(raw, character, day, digest, catalog)
            if isinstance(raw.get("intention"), str) and raw.get("intention").strip():
                agenda["intention"] = raw.get("intention").strip()[:160]
            errs = device_errors(agenda, catalog, minute)
        except Exception as exc:
            name = type(exc).__name__
            if name in ("DailyQuotaCooldownError", "BudgetExhaustedError", "PriorityDeferredError"):
                reason = {
                    "DailyQuotaCooldownError": "daily_quota",
                    "BudgetExhaustedError": "budget",
                    "PriorityDeferredError": "priority_deferred",
                }[name]
                return None, {
                    "source": "pending",
                    "reason": reason,
                    "attempts": attempts,
                    "errors": [f"{name}:{exc}"],
                }
            errs = [f"content_rejected:exc:{name}:{exc}"]
            agenda = None
        if agenda is not None and not errs:
            return rd.wire_only(agenda) | ({"intention": agenda["intention"]} if agenda.get("intention") else {}), {
                "source": "llm",
                "attempts": attempts,
                "errors": [],
            }
        errors = errs
    return None, {"source": "pending", "reason": "llm_failed", "attempts": attempts, "errors": errors}
