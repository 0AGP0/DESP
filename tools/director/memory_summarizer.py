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
import chat_mind as cm  # noqa: E402
import content_tone as ct  # noqa: E402
import memory_model as memm  # noqa: E402
import messaging as ms  # noqa: E402
import pet_model as petm  # noqa: E402
import run_director as rd  # noqa: E402
import social_state as ss  # noqa: E402

MAX_ATTEMPTS = 2

SUMMARY_SYSTEM = """Sen DESP hafıza özetleyicisisin. Bir agent'ın bugünkü yaşadıklarını (DM, surf, olaylar) ve eski özetini okuyup yarın için güncel hafıza üret.
Yaşananı olduğu gibi aktar. Açık cinsel betimleme yazma. Reşit olmayanlarla ilgili romantik veya cinsel hiçbir şey yazma.

Kurallar:
- "digest": en fazla 500 karakter, Türkçe, tek paragraf. Yaşanmamış olay uydurma.
- "today_activities" günün gerçek akışıdır: ne zaman uyandığı, çalışıp çalışmadığı, dışarı çıkıp çıkmadığı, ne zaman yattığı. Özet buna dayansın, bununla çelişmesin.
- Evcil türü world_state.pet içinde ad ve tür olarak yazar. Balık veya tavşan için mama deme; yem de. Kedi ve köpek için mama doğru. Türü kediye çevirme.
- DİKKAT: "digest" metninde ASLA "desp-cast-01" gibi teknik agent_id yazma; her zaman karakterlerin gerçek adlarını (örn. Mira, Ege, Kaan) kullan.
- "pair_summaries": {"<peer_agent_id>": "bugünkü konuşmanın 1 satırlık özeti"} — yalnız bugün konuşulan kişiler (anahtar olarak peer_agent_id, metinde gerçek isim kullan).
- "relations": {"<peer_agent_id>": {"closeness":int,"label":str,"feeling":str,"memory":str,"topics":[str],"tension":bool}} — opsiyonel. "peers" içindeki kişiler hakkında karakterin gün sonundaki hissini onun gözünden düşün. Yalnız değişen kişiyi ve değişen alanı yaz; değişen yoksa boş bırak. Bugün yazışılan kişilerde karakter hissini zaten yazdı; orada yalnız "memory" alanını güncelleyebilirsin.
  closeness: ilişkinin bütününe göre -100..100 arası değer (""" + cm.CLOSENESS_SCALE + """). label: bu kişi onun için kim (1-4 kelime). feeling: birinci tekil şahısla 1-2 cümle. memory: eski hafızayı koruyarak güncellenmiş hali, en fazla 500 karakter. topics: en fazla 3 kısa konu. tension: gerginlik varsa true.
- Girdide "reflection_request" varsa "reflection" alanını da yaz: bu önemli olaylardan karakterin çıkardığı kişisel sonuç (1–2 kısa cümle, en fazla 300 karakter; ders, duygu veya karar). Yalnız verilen olaylara dayan, uydurma; teknik agent_id yazma.
- Yalnızca JSON döndür.
"""


_OLD_REFLECTION = SUMMARY_SYSTEM[SUMMARY_SYSTEM.index('- Girdide "reflection_request"'):SUMMARY_SYSTEM.index("- Yalnızca JSON")]
SUMMARY_SYSTEM_OPEN = SUMMARY_SYSTEM.replace(_OLD_REFLECTION, """- "memories": [{"title":str,"text":str,"kind":str}] — bugün yaşananlardan bu kişinin aylar sonra da hatırlayacağı en fazla 2 olay. Neyin önemli olduğuna onun gözünden karar ver. Günün en güzel anını seçmek zorunda değilsin; sıradan iş, yemek, gezinti ve günlük sohbet anı olmaz. Çoğu gün boş liste olur. title en fazla 60 karakter, text o anı neden unutmayacağını anlatan tek cümle (en fazla 180 karakter); ikisi de birinci tekil şahısla. kind: work, goal, money, people, love (yalnız romantik ilişki), loss, pet, health, home, birthday, other. remembered içinde olanı yeniden yazma.
- "reflection": bu kişinin yaşadıklarından çıkardığı ve bundan sonraki davranışını etkileyebilecek kişisel sonuç, 1-2 kısa cümle, birinci tekil şahıs. lessons içindekini yineleme. Yeni bir sonuç çıkmadıysa boş bırak. Yaşanmamış olay uydurma.
""")

_EVENT_TR = {
    "rebirth": "Burada yeni bir hayata başladı", "sleep_collapse": "Uykusuzluktan bayıldı",
    "no_food_money": "Yemek parası kalmadı", "rent_overdue": "Kirayı ödeyemedi",
    "distress_sale": "Para sıkıntısıyla eşya sattı", "retired": "Emekli oldu",
    "job_search_ready": "İş aramaya başladı", "career_fired": "İşten çıkarıldı",
    "career_hired": "Yeni işe başladı", "career_promotion": "Terfi aldı", "career_quit": "İşinden ayrıldı",
    "career_change": "Alan değiştirmeye karar verdi", "career_stay": "Mesleğinde devam etmeye karar verdi",
    "life_goal_new": "Yeni bir hayat amacı edindi", "life_goal_done": "Hayat amacına ulaştı",
    "life_goal_lost": "Hayat amacı elinden gitti", "life_goal_dropped": "Hayat amacından vazgeçti",
    "life_goal_rest": "Bir süre amaçsız kalmaya karar verdi", "life_goal_milestone": "Amacında bir adım ilerledi",
    "crisis_struggle": "Ağır bir dönemde toparlanmaya karar verdi", "order_placed": "Sipariş verdi",
    "savings_goal_set": "Para biriktirmeye başladı", "mourning": "Bir tanıdığını kaybetti",
    "birthday": "Doğum günü, yeni yaşı", "life_stage": "Yeni bir hayat evresine girdi",
}
_ROUTINE = ("blk_", "wake_", "ate:", "preorder:", "out_spend:", "pet_care:", "surf:", "bladder_night_toilet:", "at_door:")


def _open_events(episodes: list, day: str, has_messages: bool) -> list[str]:
    """Günün bütün olayları; mesajlar zaten ayrı listede."""
    rows: list[str] = []
    for e in sorted((e for e in episodes if e.get("day") == day), key=lambda e: int(e.get("minute") or 0)):
        ref, kind = str(e.get("ref") or ""), e.get("kind")
        if kind in memm.NON_EXPERIENCE_KINDS or kind == "surf" or (kind == "dm" and has_messages):
            continue
        lines = [str(x) for x in e.get("lines") or []]
        if ref.startswith(_ROUTINE) or e.get("block_id"):
            rows += [x for x in lines if "bitirdi" in x]
            continue
        code, _, arg = ref.partition(":")
        label = _EVENT_TR.get(code, "")
        text = str(e.get("text") or "")
        if code == "birthday":
            text = arg
        elif code == "life_stage":
            text = arg.replace("_", " ")
        head = f"{label}: {text}" if label and text else (label or text)
        if head:
            rows.append(head + (f" ({'; '.join(lines[:3])})" if lines else ""))
    return rows[-30:]


def day_flow(agenda: dict | None) -> dict:
    """Özet için günün akışı: uyanış, iş, dışarı, yatış ve etkinlik listesi."""
    import life_mind as lm
    import sleep_model as slm
    rows = lm.day_activities(agenda)
    if not rows:
        return {}
    out: dict = {}
    runs = slm.sleep_runs(agenda)
    woke = [r for r in runs if r["closed"]]
    if woke:
        r = max(woke, key=lambda r: r["end"] - slm.run_start(agenda, r))
        out["woke_at"] = slm.clock_hhmm(r["end"])
    elif slm.first_awake_min(agenda) is not None:
        out["day_started_at"] = slm.clock_hhmm(slm.first_awake_min(agenda))
    worked = sum(r["end"] - r["start"] for r in rows if r["act"] == "work")
    out["worked"] = slm.duration_text(worked) if worked else "çalışmadı"
    outs = [f"{slm.clock_hhmm(r['start'])} {r['label']}" for r in rows if r["act"] == "out"]
    out["went_out"] = outs or "dışarı çıkmadı"
    tail = slm.trailing_sleep(agenda)
    out["went_to_sleep_at"] = slm.clock_hhmm(tail["start"]) if tail else "gece yarısına kadar yatmadı"
    awake = [r for r in rows if r["act"] != "sleep"]
    if len(awake) > 16:
        keep = sorted(sorted(awake, key=lambda r: r["end"] - r["start"], reverse=True)[:16], key=lambda r: r["start"])
    else:
        keep = awake
    out["list"] = [
        f"{slm.clock_hhmm(r['start'])}-{slm.clock_hhmm(r['end'])} {r['label']}" + (f": {r['note']}" if r["note"] else "")
        for r in keep
    ]
    return out


MAX_QUIET_PEERS = 6


def _summary_peers(day: str, my_id: str, messages: list[dict], social: ss.SocialState,
                   names: dict[str, str] | None) -> tuple[list[str], list[str]]:
    """(bugün yazışılanlar, daha önce yazışılıp bugün yazışılmayanlar)."""
    today: set[str] = set()
    last: dict[str, str] = {}
    for m in messages:
        if my_id not in (m.get("author"), m.get("to")):
            continue
        pid = m["to"] if m["author"] == my_id else m["author"]
        d = str(m.get("day") or "")
        if d == day:
            today.add(pid)
        elif d < day and (names is None or pid in names):
            last[pid] = max(last.get(pid, ""), d)
    quiet = sorted((pid for pid in last if pid not in today), key=lambda pid: last[pid], reverse=True)
    return sorted(today), quiet[:MAX_QUIET_PEERS]


def _last_contact(my_id: str, pid: str, messages: list[dict], social: ss.SocialState) -> str | None:
    thread = cm.thread_of(messages, my_id, pid)
    return thread[-1].get("day") if thread else social.get_pair(my_id, pid).get("last_contact_day")


def build_summary_prompt(day: str, me: dict, day_messages: list[dict], surf_summaries: list[str],
                         social: ss.SocialState, errors: list[str],
                         world_state: dict | None = None,
                         names: dict[str, str] | None = None,
                         reflection: dict | None = None,
                         agenda: dict | None = None) -> str:
    my_id = me["agent_id"]
    name_map = dict(names or {})
    name_map.setdefault(my_id, me.get("name") or my_id)
    my_msgs = [m for m in day_messages if m.get("day") == day and (m["author"] == my_id or m["to"] == my_id)]
    peers, quiet = _summary_peers(day, my_id, day_messages, social, names)
    peer_ctx = {}
    for pid in peers + quiet:
        side = social.side_of(my_id, pid)
        row = {
            "name": name_map.get(pid, pid),
            "closeness": side["bond"],
            "existing_note": social.get_bond_note(my_id, pid, include_meta=False),
            "topics": side["topics"],
        }
        if side["label"]:
            row["label"] = side["label"]
        if side["memory"]:
            row["memory"] = side["memory"]
        if side["tension"]:
            row["tension"] = True
        if pid in quiet:
            row["days_since_last_message"] = cm._days_between(_last_contact(my_id, pid, day_messages, social), day)
        peer_ctx[pid] = row
    today_eps = [
        {k: v for k, v in (("kind", e.get("kind", "")), ("event", e.get("ref", "")), ("text", e.get("text", ""))) if v}
        for e in social.get_agent(my_id).get("episodes", [])
        if e.get("day") == day
        and e.get("kind") != "digest"
        and not str(e.get("ref") or "").startswith("blk_")
    ][-15:]
    payload = {
        "day": day,
        "me": {"agent_id": my_id, "name": me.get("name", ""), **_who(me, world_state)},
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
        # Özetin evcil denetimine takılacak gezinme satırı gün özetini kilitlemesin.
        "today_surf": [
            x for x in surf_summaries
            if world_state is None or not petm.talk_invents_pet(str(x), world_state.get("pet"))
        ][:8],
        "today_events": today_eps,
        "peers": peer_ctx,
    }
    free = bool((world_state or {}).get("self_directed"))
    if free:
        payload["today_events"] = _open_events(social.get_agent(my_id).get("episodes", []), day, bool(my_msgs))
        mem = social.memory_of(my_id)
        payload["remembered"] = [memm.kept_text(r) for r in (mem.get("kept") or [])[-8:]]
        payload["lessons"] = [str(r.get("text")) for r in (mem.get("reflections") or [])[-4:]]
    flow = day_flow(agenda)
    if flow:
        payload["today_activities"] = flow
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
        if free:
            career = world_state.get("career") or {}
            goal = world_state.get("life_goal") or {}
            payload["world_state"]["job"] = f"{career.get('title') or ''} ({career.get('status') or ''})".strip()
            if goal.get("status") == "active":
                payload["world_state"]["life_goal"] = goal.get("title")
            payload["world_state"]["thoughts"] = [str(t.get("label")) for t in (world_state.get("thoughts") or [])[-6:]]
    if reflection:
        # Önem eşiği aşıldı: yalnız önemli olaylar (kimlik yok, ad yok) ve yansıma talebi
        payload["reflection_request"] = {
            "importance_total": int(reflection.get("importance_sum", 0)),
            "important_events": list(reflection.get("events") or []),
        }
    if errors:
        payload["previous_errors"] = errors[:6]
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _who(me: dict, world_state: dict | None) -> dict:
    try:
        who = cm._self_brief(me, world_state)
    except Exception:
        return {}
    who.pop("ad", None)
    return who


def validate_summary(obj: dict, world_state: dict | None = None, chat_texts: list[str] | None = None) -> list[str]:
    errs: list[str] = []
    dig = obj.get("digest")
    pet = (world_state or {}).get("pet")
    # Yazışmada başka bir hayvandan söz edildiyse özet bunu aktarabilir.
    chatted = any(petm.talk_invents_pet(str(t), pet) for t in (chat_texts or []))
    if not isinstance(dig, str) or not dig.strip():
        errs.append("digest:empty")
    elif len(dig.strip()) > ss.MAX_DIGEST_CHARS:
        errs.append(f"digest:too_long:{len(dig.strip())}")
    elif world_state is not None and not chatted and petm.talk_invents_pet(dig, pet):
        errs.append("digest:invented_pet")
    elif ct.refuses_chat_content(dig):
        errs.append("digest:unsafe")
    for key in ("bond_notes", "pair_summaries", "open_loops_add", "open_loops_close"):
        v = obj.get(key)
        if v is not None and not isinstance(v, dict):
            errs.append(f"{key}:not_dict")
    return errs


def _apply_relations(day: str, my_id: str, parsed: dict, messages: list[dict],
                     social: ss.SocialState, names: dict[str, str] | None) -> None:
    """Gün sonunda karakterin gözünden değişen ilişkiler."""
    today, quiet = _summary_peers(day, my_id, messages, social, names)
    rel = parsed.get("relations")
    rows = [{**v, "to": pid, "text": []} for pid, v in rel.items()
            if isinstance(v, dict) and pid in today + quiet] if isinstance(rel, dict) else []
    for row in rows:
        acts, _ = cm.read_actions({"actions": [row]}, {row["to"]: ""})
        for a in acts:
            pid = a["to"]
            side = social.side_of(my_id, pid)
            if side["day"] and str(side["day"]) >= day:
                # Karakter o gün ya da sonrasında kendi hissini yazdı.
                if a["memory"] and str(side["day"]) == day:
                    social.set_side(my_id, pid, day, memory=a["memory"])
                continue
            social.set_side(my_id, pid, day, bond=a["closeness"], label=a["label"], tension=a["tension"],
                            memory=a["memory"], topics=a["topics"], feeling=a["feeling"])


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
    agenda: dict | None = None,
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
    free = bool((world_state or {}).get("self_directed"))
    reflection = None if free else memm.reflection_candidates(
        social.memory_of(my_id), social.get_agent(my_id).get("episodes", []))
    chat_texts = [str(m.get("text") or "") for m in day_messages
                  if m.get("day") == day and my_id in (m.get("author"), m.get("to"))]
    for _ in range(MAX_ATTEMPTS):
        attempts += 1
        prompt = build_summary_prompt(day, me, day_messages, surf_summaries, social, errors,
                                      world_state=world_state, names=names, reflection=reflection,
                                      agenda=agenda)
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, SUMMARY_SYSTEM_OPEN if free else SUMMARY_SYSTEM, prompt, "summary"))
            errs = validate_summary(obj, world_state=world_state, chat_texts=chat_texts)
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
    _apply_relations(day, my_id, parsed, day_messages, social, names)
    # Eski biçimdeki alanlar: taraflı ilişkide karakterin kendi yazdığına dokunmaz.
    for pid, note in (parsed.get("bond_notes") or {}).items():
        if isinstance(note, str) and note.strip() and pid != my_id and not social.has_sides(my_id, pid):
            if not ct.refuses_chat_content(note):
                social.set_bond_note(my_id, pid, note, day=day)
    for pid, sm in (parsed.get("pair_summaries") or {}).items():
        if isinstance(sm, str) and sm.strip() and pid != my_id and not ct.refuses_chat_content(sm):
            social.add_conversation_summary(my_id, pid, day, sm)
    for pid, topics in (parsed.get("open_loops_add") or {}).items():
        if isinstance(topics, list) and pid != my_id and not social.has_sides(my_id, pid):
            for t in topics:
                if isinstance(t, str):
                    social.add_open_loop(my_id, pid, t)
    for pid, topics in (parsed.get("open_loops_close") or {}).items():
        if isinstance(topics, list) and pid != my_id and not social.has_sides(my_id, pid):
            for t in topics:
                if isinstance(t, str):
                    social.close_open_loop(my_id, pid, t)
    social.add_episode(my_id, day, 1439, "digest", parsed["digest"])
    # Faz 2: yansıma yalnız LLM metni varsa saklanır ve imleci ilerletir (yoksa eşik sonraki güne kalır)
    reflected = False
    if free:
        mem = social.memory_of(my_id)
        memm.keep_memories(mem, day, memm.read_kept(parsed.get("memories")))
        text = cm._private(parsed.get("reflection"), memm.MAX_REFLECTION_CHARS)
        if text and not any(r.get("day") == day or r.get("text") == text for r in mem.get("reflections") or []):
            memm.add_reflection(mem, day, text, 0)
            reflected = True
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
    payload = {
        "week_end": week_end,
        "name": (me or {}).get("name", ""),
        "digest": social.get_digest(agent_id, (me or {}).get("digest", "")),
        "episodes": eps,
        "previous_weekly": list(mem.get("weekly") or [])[-2:],
    }
    if mem.get("kept_since"):
        payload["me"] = _who(me or {}, None)
        payload["days"] = [{"day": e.get("day"), "digest": e.get("text", "")} for e in ag.get("episodes", [])
                           if e.get("kind") == "digest" and cut < str(e.get("day", "")) <= week_end]
        if payload["days"]:
            payload.pop("episodes")
        payload.update(_kept_between(mem, cut, week_end))
    prompt = json.dumps(payload, ensure_ascii=False, indent=2)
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


def _kept_between(mem: dict, start: str, end: str) -> dict:
    return {
        "memories": [f"{r.get('day')} {memm.kept_text(r)}" for r in mem.get("kept") or []
                     if start < str(r.get("day")) <= end][-12:],
        "lessons": [str(r.get("text")) for r in mem.get("reflections") or [] if start < str(r.get("day")) <= end][-6:],
    }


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
    payload = {
        "day": day,
        "age": age,
        "name": me.get("name", ""),
        "digest": digest,
        "recent_weekly": weekly,
        "life_goal": (world_state or {}).get("life_goal"),
        "career": (world_state or {}).get("career"),
        "pet": petm.prompt_label((world_state or {}).get("pet")),
    }
    if mem.get("kept_since") or (world_state or {}).get("self_directed"):
        from datetime import date, timedelta
        payload["me"] = _who(me, world_state)
        payload.update(_kept_between(mem, (date.fromisoformat(day) - timedelta(days=31)).isoformat(), day))
    prompt = json.dumps(payload, ensure_ascii=False, indent=2)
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
