#!/usr/bin/env python3
"""M8/L7 günlük özetleyici + haftalık rollup + yıllık bölüm (§10.6, §13.10).

- Agent başına günde 1 LLM çağrısı (digest).
- Haftalık özet: Pazar, 1 LLM çağrısı; fail → weekly_pending (retry), host metni yok.
- Yıllık bölüm: doğum gününde 1 LLM, ≤400 karakter (K10).
- K10: LLM fail → sahte metin yok.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import budget as bg  # noqa: E402
import memory_model as memm  # noqa: E402
import messaging as ms  # noqa: E402
import pet_model as petm  # noqa: E402
import run_director as rd  # noqa: E402
import social_state as ss  # noqa: E402

MAX_ATTEMPTS = 2

SUMMARY_SYSTEM = """Sen DESP hafıza özetleyicisisin. Bir agent'ın bugünkü yaşadıklarını (DM, surf, olaylar) ve eski özetini okuyup yarın için güncel hafıza üret.
Ton aralığı korunur (nazik veya sert/argo); yumuşatma veya abartılı kaos ekleme. Açık cinsel betimleme yok (örtük). Reşit-altı flört/mahrem yok.

Kurallar:
- "digest": en fazla 500 karakter, Türkçe, tek paragraf. Yaşanmamış olay uydurma.
- Evcil türü world_state.pet içinde ad ve tür olarak yazar. Balık veya tavşan için mama deme; yem de. Kedi ve köpek için mama doğru. Türü kediye çevirme.
- DİKKAT: "digest" metninde ASLA "desp-cast-01" gibi teknik agent_id yazma; her zaman karakterlerin gerçek adlarını (örn. Mira, Ege, Kaan) kullan.
- "bond_notes": {"<peer_agent_id>": "en fazla 3 kısa cümle not"} — yalnız bugün etkileşim olan veya değişen kişiler için (anahtar olarak peer_agent_id, metinde gerçek isim kullan).
- "pair_summaries": {"<peer_agent_id>": "bugünkü konuşmanın 1 satırlık özeti"} — yalnız bugün konuşulan kişiler.
- "open_loops_add": {"<peer_agent_id>": ["kısa takip konusu"]} — opsiyonel.
- "open_loops_close": {"<peer_agent_id>": ["kapanan konu"]} — opsiyonel.
- Girdide "reflection_request" varsa "reflection" alanını da yaz: bu önemli olaylardan karakterin çıkardığı kişisel sonuç (1–2 kısa cümle, en fazla 300 karakter; ders, duygu veya karar). Yalnız verilen olaylara dayan, uydurma; teknik agent_id yazma.
- Yalnızca JSON döndür.
"""


def build_summary_prompt(day: str, me: dict, day_messages: list[dict], surf_summaries: list[str],
                         social: ss.SocialState, errors: list[str],
                         world_state: dict | None = None,
                         names: dict[str, str] | None = None,
                         reflection: dict | None = None) -> str:
    my_id = me["agent_id"]
    name_map = dict(names or {})
    name_map.setdefault(my_id, me.get("name") or my_id)
    my_msgs = [m for m in day_messages if m.get("day") == day and (m["author"] == my_id or m["to"] == my_id)]
    peers = sorted({m["to"] if m["author"] == my_id else m["author"] for m in my_msgs})
    peer_ctx = {}
    for pid in peers:
        p = social.get_pair(my_id, pid)
        peer_ctx[pid] = {
            "name": name_map.get(pid, pid),
            "bond": int(p["bond"]),
            "stage": ss.bond_stage(int(p["bond"])),
            "existing_note": social.get_bond_note(my_id, pid),
            "open_loops": [
                ss.loop_topic(x)
                for x in p.get("open_loops", [])
                if not (isinstance(x, dict) and x.get("status") == "expired")
            ],
        }
    today_eps = [
        {k: v for k, v in (("kind", e.get("kind", "")), ("event", e.get("ref", "")), ("text", e.get("text", ""))) if v}
        for e in social.get_agent(my_id).get("episodes", [])
        if e.get("day") == day
        and e.get("kind") != "digest"
        and not str(e.get("ref") or "").startswith("blk_")
    ][-15:]
    payload = {
        "day": day,
        "me": {"agent_id": my_id, "name": me.get("name", "")},
        "previous_digest": social.get_digest(my_id, me.get("digest", "")),
        "today_messages": [
            {
                "minute": m["minute"],
                "from": name_map.get(m["author"], m["author"]),
                "to": name_map.get(m["to"], m["to"]),
                "text": m["text"],
            }
            for m in sorted(my_msgs, key=lambda x: x["minute"])
        ],
        "today_surf": surf_summaries[:8],
        "today_events": today_eps,
        "peers": peer_ctx,
    }
    if world_state is not None:
        payload["world_state"] = {
            "money": world_state.get("money"),
            "debt": world_state.get("debt", 0),
            "invested": world_state.get("invested", 0),
            "savings_goal": (world_state.get("savings_goal") or {}).get("item"),
            "pet": petm.prompt_label(world_state.get("pet")),
            "health": world_state.get("health"),
            "illness": world_state.get("illness", 0),
            "mood": world_state.get("mood"),
            "depression_stage": world_state.get("depression_stage", "none"),
        }
    if reflection:
        # Önem eşiği aşıldı: yalnız önemli olaylar (kimlik yok, ad yok) ve yansıma talebi
        payload["reflection_request"] = {
            "importance_total": int(reflection.get("importance_sum", 0)),
            "important_events": list(reflection.get("events") or []),
        }
    if errors:
        payload["previous_errors"] = errors[:6]
    return json.dumps(payload, ensure_ascii=False, indent=2)


def validate_summary(obj: dict, world_state: dict | None = None) -> list[str]:
    errs: list[str] = []
    dig = obj.get("digest")
    if not isinstance(dig, str) or not dig.strip():
        errs.append("digest:empty")
    elif len(dig.strip()) > ss.MAX_DIGEST_CHARS:
        errs.append(f"digest:too_long:{len(dig.strip())}")
    elif world_state is not None and petm.talk_invents_pet(dig, world_state.get("pet")):
        errs.append("digest:invented_pet")
    for key in ("bond_notes", "pair_summaries", "open_loops_add", "open_loops_close"):
        v = obj.get(key)
        if v is not None and not isinstance(v, dict):
            errs.append(f"{key}:not_dict")
        elif isinstance(v, dict) and world_state is not None:
            for note in v.values():
                texts = note if isinstance(note, list) else [note]
                if any(petm.talk_invents_pet(str(x), world_state.get("pet")) for x in texts):
                    errs.append(f"{key}:invented_pet")
                    break
    return errs


def summarize_agent_day(
    day: str,
    me: dict,
    day_messages: list[dict],
    surf_summaries: list[str],
    social: ss.SocialState,
    client,
    budget: bg.DailyBudget | None = None,
    world_state: dict | None = None,
    names: dict[str, str] | None = None,
) -> dict:
    """Tek agent için gün sonu özetini üretir ve social_state'e işler (K10: fail → değişiklik yok)."""
    my_id = me["agent_id"]
    if client is None:
        return {"agent_id": my_id, "status": "pending", "reason": "no_llm_config"}
    if budget is not None and budget.remaining() <= 0:
        return {"agent_id": my_id, "status": "skipped_budget", "reason": "daily_budget_exhausted"}

    errors: list[str] = []
    attempts = 0
    parsed = None
    # Faz 2: önem eşiği aşıldıysa aynı çağrıda yansıma iste (ek LLM çağrısı yok)
    reflection = memm.reflection_candidates(social.memory_of(my_id), social.get_agent(my_id).get("episodes", []))
    for _ in range(MAX_ATTEMPTS):
        attempts += 1
        prompt = build_summary_prompt(day, me, day_messages, surf_summaries, social, errors,
                                      world_state=world_state, names=names, reflection=reflection)
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, SUMMARY_SYSTEM, prompt, "summary"))
            errs = validate_summary(obj, world_state=world_state)
        except bg.BudgetExhaustedError:
            return {"agent_id": my_id, "status": "skipped_budget", "reason": "daily_budget_exhausted", "attempts": attempts}
        except Exception as exc:
            obj, errs = {}, [f"exc:{type(exc).__name__}:{exc}"]
        if not errs:
            parsed = obj
            break
        errors = errs

    if parsed is None:
        return {"agent_id": my_id, "status": "pending", "reason": "llm_failed", "attempts": attempts, "errors": errors}

    social.set_digest(my_id, day, parsed["digest"])
    for pid, note in (parsed.get("bond_notes") or {}).items():
        if isinstance(note, str) and note.strip() and pid != my_id:
            social.set_bond_note(my_id, pid, note, day=day)
    for pid, sm in (parsed.get("pair_summaries") or {}).items():
        if isinstance(sm, str) and sm.strip() and pid != my_id:
            social.add_conversation_summary(my_id, pid, day, sm)
    for pid, topics in (parsed.get("open_loops_add") or {}).items():
        if isinstance(topics, list) and pid != my_id:
            for t in topics:
                if isinstance(t, str):
                    social.add_open_loop(my_id, pid, t)
    for pid, topics in (parsed.get("open_loops_close") or {}).items():
        if isinstance(topics, list) and pid != my_id:
            for t in topics:
                if isinstance(t, str):
                    social.close_open_loop(my_id, pid, t)
    social.add_episode(my_id, day, 1439, "digest", parsed["digest"])
    # Faz 2: yansıma yalnız LLM metni varsa saklanır ve imleci ilerletir (yoksa eşik sonraki güne kalır)
    reflected = False
    if reflection is not None:
        text = memm.parse_reflection(parsed)
        if text:
            memm.add_reflection(social.memory_of(my_id), day, text, reflection["importance_sum"])
            reflected = True
    # L7: Pazar ise haftalık özet (LLM; fail → weekly_pending, sonraki tick dener)
    weekly_res = maybe_roll_weekly(social, my_id, day, client, budget, me=me)
    social.prune_old_records(day)
    social.save()
    out = {"agent_id": my_id, "status": "done", "attempts": attempts, "digest_len": len(parsed["digest"].strip()),
           "reflection": reflected}
    if weekly_res:
        out["weekly"] = weekly_res
    return out


def maybe_roll_weekly(
    social: ss.SocialState,
    agent_id: str,
    day: str,
    client=None,
    budget: bg.DailyBudget | None = None,
    me: dict | None = None,
) -> dict | None:
    """Pazar günü haftalık özet (yalnız LLM). Pazar değil / bu hafta zaten yazıldıysa None."""
    mem = social.memory_of(agent_id)
    if not memm.should_roll_weekly(mem, day):
        return None
    return generate_weekly(social, agent_id, day, client, budget, me=me)


def generate_weekly(
    social: ss.SocialState,
    agent_id: str,
    week_end: str,
    client,
    budget: bg.DailyBudget | None = None,
    me: dict | None = None,
) -> dict:
    """Haftalık özet: tek LLM çağrısı. Fail/boş → weekly_pending (live scheduler retry eder); host metni yok."""
    from datetime import date, timedelta

    mem = social.memory_of(agent_id)
    already = any(
        isinstance(w, dict) and w.get("week_end") == week_end
        for w in (mem.get("weekly") or [])
    )
    if already or (mem.get("last_weekly_end") == week_end and not mem.get("weekly_pending")):
        mem["weekly_pending"] = False
        mem["weekly_pending_end"] = None
        mem["last_weekly_end"] = week_end
        return {"status": "published", "reason": "already_done"}
    memm.mark_weekly_pending(mem, week_end)
    if client is None:
        return {"status": "pending", "reason": "no_llm_config"}
    if budget is not None and budget.remaining() <= 0:
        return {"status": "skipped_budget"}

    ag = social.get_agent(agent_id)
    cut = (date.fromisoformat(week_end) - timedelta(days=7)).isoformat()
    eps = [
        {"day": e.get("day"), "kind": e.get("kind"), "text": e.get("text", "")}
        for e in ag.get("episodes", [])
        if cut <= str(e.get("day", "")) <= week_end
        and e.get("kind") != "digest" and e.get("text")
    ][-12:]
    prompt = json.dumps({
        "week_end": week_end,
        "name": (me or {}).get("name", ""),
        "digest": social.get_digest(agent_id, (me or {}).get("digest", "")),
        "episodes": eps,
        "previous_weekly": list(mem.get("weekly") or [])[-2:],
    }, ensure_ascii=False, indent=2)
    try:
        obj = rd.parse_json_object(rd.llm_complete(client, memm.WEEKLY_SYSTEM, prompt, "summary"))
    except bg.BudgetExhaustedError:
        return {"status": "skipped_budget"}
    except Exception as exc:
        return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}

    text = memm.parse_weekly_summary(obj)
    if text is None:
        return {"status": "pending", "reason": "invalid_response"}
    row = memm.add_weekly(mem, week_end, text)
    social.add_episode(agent_id, week_end, 1438, "weekly", text[:240])
    return {"status": "published", "weekly": row}


def generate_year_chapter(
    social: ss.SocialState,
    agent_id: str,
    day: str,
    age: int,
    me: dict,
    client,
    budget: bg.DailyBudget | None = None,
    world_state: dict | None = None,
) -> dict:
    """Doğum günü yıllık bölümü (K10)."""
    mem = social.memory_of(agent_id)
    memm.mark_year_chapter_pending(mem, age, day)
    if client is None:
        return {"status": "pending", "reason": "no_llm_config"}
    if budget is not None and budget.remaining() <= 0:
        return {"status": "skipped_budget"}

    weekly = list(mem.get("weekly") or [])[-4:]
    digest = social.get_digest(agent_id, me.get("digest", ""))
    prompt = json.dumps({
        "day": day,
        "age": age,
        "name": me.get("name", ""),
        "digest": digest,
        "recent_weekly": weekly,
        "life_goal": (world_state or {}).get("life_goal"),
        "career": (world_state or {}).get("career"),
        "pet": petm.prompt_label((world_state or {}).get("pet")),
    }, ensure_ascii=False, indent=2)
    try:
        obj = rd.parse_json_object(rd.llm_complete(client, memm.YEARLY_SYSTEM, prompt, "summary"))
    except bg.BudgetExhaustedError:
        return {"status": "skipped_budget"}
    except Exception as exc:
        return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}

    parsed = memm.parse_yearly_chapter(obj)
    if parsed is None:
        return {"status": "invalid_response"}
    row = memm.add_yearly(mem, age, day, parsed["title"], parsed["chapter"])
    social.add_episode(agent_id, day, 1, "yearly", f"{parsed['title']}: {parsed['chapter'][:200]}")
    social.add_wall_post(agent_id, day, "yearly", parsed["title"])
    social.save()
    return {"status": "published", "chapter": row}


TITLE_SYSTEM = """Sen DESP ev-içi yaşam dünyası için iki karakterin ilişkisini tek satırda unvanlıyorsun.
Kurallar: kurgusal, nazik, ≤60 karakter, Türkçe. Yalnız JSON: {"title":str}
"""


def generate_relationship_title(
    social: ss.SocialState,
    a: str,
    b: str,
    day: str,
    names: dict[str, str],
    client,
    budget: bg.DailyBudget | None = None,
) -> dict:
    p = social.get_pair(a, b)
    if not p.get("title_pending") and p.get("relationship_title"):
        return {"status": "ok", "title": p.get("relationship_title")}
    if client is None:
        return {"status": "pending", "reason": "no_llm_config"}
    if budget is not None and budget.remaining() <= 0:
        return {"status": "skipped_budget"}
    prompt = json.dumps({
        "day": day,
        "a": names.get(a, a),
        "b": names.get(b, b),
        "bond": int(p["bond"]),
        "stage": ss.bond_stage(int(p["bond"])),
        "notes": {
            a: social.get_bond_note(a, b),
            b: social.get_bond_note(b, a),
        },
    }, ensure_ascii=False, indent=2)
    try:
        obj = rd.parse_json_object(rd.llm_complete(client, TITLE_SYSTEM, prompt, "title"))
    except bg.BudgetExhaustedError:
        return {"status": "skipped_budget"}
    except Exception as exc:
        return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}
    title = str((obj or {}).get("title") or "").strip()[:80]
    if not title:
        return {"status": "invalid_response"}
    social.set_relationship_title(a, b, title)
    social.save()
    return {"status": "published", "title": title}
