#!/usr/bin/env python3
"""Tek gün, çok agent. Dört aşama (K10: sahte içerik yok, başarısızlık = pending):

  A) Director: her agent için günlük ajanda (paralel, agent başına 1 çağrı)
  B) Surf: her agent'ın surf bloklarından en fazla MAX_SESSIONS_PER_DAY paket (paralel)
  C) Oturum Tabanlı Asenkron DM (messaging.SessionEngine): oyun dakikası sırasıyla
     oturumlar, bond/açık konular/tekrar kontrolü/bütçe; cihaz zaman çizelgesi (timeline.json).
  D) Günlük Özetleyici (memory_summarizer): agent başına 1 çağrı → digest + bond notları.

Kullanım:
  python3 tools/director/run_day.py --day 2026-11-29 --workers 7 --force
  python3 tools/director/run_day.py --day 2026-11-29 --offline   # LLM yok → hepsi pending

Rapor: <out>/<day>/report.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import budget as bg  # noqa: E402
import memory_model as memm  # noqa: E402
import memory_summarizer as ms_sum  # noqa: E402
import messaging as msg  # noqa: E402
import pending as pq  # noqa: E402
import repetition_model as rpm  # noqa: E402
import life_mind as lm  # noqa: E402
import retry_pending as rp  # noqa: E402
import run_director as rd  # noqa: E402
import session_writer as sw  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import personality as pers  # noqa: E402
import world_sim as ws  # noqa: E402

ROOT = va.ROOT
DEFAULT_CAST = ROOT / "data" / "fixtures" / "cast_v1.json"
DEFAULT_OUT = ROOT / "out" / "day"


def character_of(entry: dict) -> dict:
    return {k: entry[k] for k in ("agent_id", "name", "archetype", "blurb", "traits")}


def _director_snap(social: ss.SocialState, world: ws.WorldState, entry: dict, day: str, cast: list) -> dict:
    aid = entry["agent_id"]
    snap = world.snapshot_for_director(
        aid, traits=entry.get("traits"), values=entry.get("values"), day=day,
    )
    notes = []
    for o in cast:
        if o["agent_id"] == aid:
            continue
        n = social.get_bond_note(aid, o["agent_id"])
        if n:
            notes.append({"peer": o.get("name", o["agent_id"]), "note": n})
    return memm.enrich_director_world(
        snap,
        digest=social.get_digest(aid, entry.get("digest", "")),
        mem=social.memory_of(aid),
        life_goal=world.get_agent(aid).get("life_goal"),
        bond_notes=notes,
        agenda_history=social.agenda_history_of(aid),
    )


def plan_agent(idx: int, entry: dict, day: str, digest: str, catalog: dict, client,
               agent_dir: Path, stagger_s: float, force: bool, world_snap: dict | None = None,
               agenda_history: list | None = None) -> dict:
    """Aşama A: yaşam kararı. Başarısızsa agenda yazılmaz (pending)."""
    time.sleep(idx * stagger_s)
    t0 = time.time()
    agent_dir.mkdir(parents=True, exist_ok=True)
    agenda_path = agent_dir / "agenda.json"
    if not force and rd.already_planned(agenda_path, day):
        return {"agent_id": entry["agent_id"], "name": entry["name"], "archetype": entry["archetype"],
                "director": {"source": "cached"}, "elapsed_s": 0.0}
    world = world_snap or dict(rd.DEFAULT_WORLD)
    char = character_of(entry)
    brief = lm.make_brief(char, day, 0, world, digest, asleep=False)
    wire, meta = lm.decide(char, day, 0, brief, catalog, client)
    if wire is not None:
        agenda_path.write_text(json.dumps(wire, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        status_fields = {"status": "done"}
    else:
        status_fields = pq.new_pending(pq.utcnow(), meta.get("errors", []))
    agenda_path.with_suffix(".meta.json").write_text(
        json.dumps({**meta, **status_fields, "day": day}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"agent_id": entry["agent_id"], "name": entry["name"], "archetype": entry["archetype"],
            "director": {"source": meta["source"], "attempts": meta["attempts"], "reason": meta.get("reason"), "errors": meta["errors"]},
            "elapsed_s": round(time.time() - t0, 1)}


def surf_agent(entry: dict, wire: dict, day: str, digest: str, catalog: dict, client, agent_dir: Path,
               world_state: dict | None = None) -> list[dict]:
    """Aşama B: yalnız surf blokları (dünya/ruh hali bağlı)."""
    out = []
    surf_blocks = [b for b in wire["blocks"] if b.get("ai") == "surf"][: sw.MAX_SESSIONS_PER_DAY]
    for block in surf_blocks:
        pack, smeta = sw.generate(character_of(entry), day, block, digest, catalog, client, None, world_state=world_state)
        if pack is None:
            name = f"session_{block['start_min']:04d}.pending.json"
            payload = {"agent_id": entry["agent_id"], "day": day, "kind": "surf",
                       "block_start": block["start_min"], "reason": smeta.get("reason"),
                       **pq.new_pending(pq.utcnow(), smeta.get("errors", []))}
        else:
            name = f"session_{block['start_min']:04d}.json"
            payload = pack
        (agent_dir / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        out.append({"file": name, "kind": "surf", "source": smeta["source"], "attempts": smeta["attempts"],
                    "reason": smeta.get("reason"), "errors": smeta["errors"],
                    "hud_line": pack.get("hud_line", "") if pack else "",
                    "start_min": int(block.get("start_min") or 0)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", default=date.today().isoformat())
    ap.add_argument("--cast", type=Path, default=DEFAULT_CAST)
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--stagger", type=float, default=0.0)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--skip-summary", action="store_true", help="Aşama D günlük özetleyiciyi atla")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--threads", type=Path, default=msg.THREAD_DIR, help="kalıcı mesaj deposu")
    ap.add_argument("--social", type=Path, default=ss.DEFAULT_SOCIAL_PATH, help="kalıcı sosyal/hafıza deposu")
    ap.add_argument("--world", type=Path, default=ws.DEFAULT_WORLD_PATH, help="kalıcı dünya/ekonomi deposu")
    ap.add_argument("--budget-file", type=Path, default=bg.DEFAULT_STATE_PATH, help="günlük bütçe dosyası")
    ap.add_argument("--budget-limit", type=int, default=bg.DEFAULT_LIMIT)
    args = ap.parse_args()

    t0 = time.time()
    cast = json.loads(args.cast.read_text(encoding="utf-8"))["agents"]
    by_id = {e["agent_id"]: e for e in cast}
    catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
    social = ss.SocialState(args.social)
    world = ws.WorldState(args.world)
    budget = bg.DailyBudget(args.budget_file, limit=args.budget_limit)
    client = None if args.offline else rd.client_from_env(budget=budget)
    day_dir = args.out / args.day
    day_dir.mkdir(parents=True, exist_ok=True)

    # L6 takvim / dünya haberi
    world.ensure_world_day(args.day)
    news_res = world.generate_world_news(args.day, client, budget)
    if news_res.get("status") == "published" and client is not None:
        headline = str(news_res["news"].get("headline") or "").strip()
        for e in cast:
            if headline and world.get_agent(e["agent_id"])["alive"]:
                social.add_wall_post(e["agent_id"], args.day, "world_news", headline)

    # Dünya adımı (ekonomi, sağlık, psikoloji, yas, keşif, kriz, L3 kariyer, L4 amaç)
    all_ids = [e["agent_id"] for e in cast if world.get_agent(e["agent_id"], e.get("name", ""), e.get("archetype", ""))["alive"]]
    for e in cast:
        aid = e["agent_id"]
        bonds_map = {o["agent_id"]: social.bond_of(aid, o["agent_id"]) for o in cast if o["agent_id"] != aid}
        # Hub ile aynı: uyku/çöküş prev ajandayla yanlış hesaplanmasın → skip_sleep;
        # bugünün planı çıktıktan sonra apply_sleep + deferred kumar/lüks.
        pers.ensure_values(e)
        wres = world.step_day(
            aid, args.day, traits=e.get("traits"), values=e.get("values"),
            catalog=catalog, bonds=bonds_map,
            skip_sleep=True,
            skip_agenda_needs=True,  # hub ile aynı: ihtiyaçlar dakika SSOT
        )
        if wres.get("birthday") and isinstance(wres.get("traits_after"), dict):
            e["traits"] = wres["traits_after"]
            by_id[aid]["traits"] = wres["traits_after"]
            social.add_episode(aid, args.day, 0, "birthday", "", ref=f"birthday:{wres.get('age')}")
            # L7: doğum günü bond +1 + yıllık bölüm
            peers = [o["agent_id"] for o in cast if o["agent_id"] != aid and world.get_agent(o["agent_id"])["alive"]]
            social.birthday_bond_boost(aid, peers, args.day)
            ms_sum.generate_year_chapter(
                social, aid, args.day, int(wres.get("age") or 0), e, client, budget,
                world_state=world.agent_prompt_state(aid, day=args.day),
            )
            if world.get_agent(aid).get("career_review_pending"):
                rev = world.review_career_on_birthday(aid, args.day, e, client, budget)
                if rev.get("decision") == "alan_degistir":
                    social.add_episode(aid, args.day, 0, "career", "", ref="career_change")
                elif rev.get("decision") == "kal":
                    social.add_episode(aid, args.day, 0, "career", "", ref="career_stay")
        social.add_world_events(aid, args.day, wres.get("events"))
        social.add_rich_events(aid, args.day, wres.get("rich_events"))
        if wres.get("died"):
            world.notify_death_to_peers(aid, args.day, social)
        if wres.get("crisis_eligible"):
            bonds_sum = [{"peer": o["name"], "bond": social.bond_of(aid, o["agent_id"])} for o in cast if o["agent_id"] != aid]
            cres = world.evaluate_crisis_decision(aid, args.day, e, social.get_digest(aid, e.get("digest", "")), bonds_sum, client, budget)
            if cres.get("decision") == "end_life":
                world.notify_death_to_peers(aid, args.day, social)
        if world.get_agent(aid)["alive"]:
            # Duvar/anı yalnız consume_career_events (hired) ile — çift ilan yok (hub ile aynı).
            world.ensure_career(aid, args.day, e, client, budget)
            gres = world.ensure_life_goal(aid, args.day, e, client, budget, peers=cast)
            if gres.get("status") == "active":
                gt = (gres.get("life_goal") or {}).get("title", "")
                social.add_wall_post(aid, args.day, "life_goal_new", gt)
                social.add_episode(aid, args.day, 0, "life_goal", gt, ref="life_goal_new")
            for gev in world.consume_goal_events(aid):
                gk = gev.get("kind")
                if gk == "completed":
                    social.add_wall_post(aid, args.day, "life_goal_done", str(gev.get("title") or ""))
                    social.add_episode(aid, args.day, 0, "life_goal", str(gev.get("title") or ""), ref="life_goal_done")
                elif gk == "lost":
                    social.add_wall_post(aid, args.day, "life_goal_lost", str(gev.get("title") or ""))
                    social.add_episode(aid, args.day, 0, "life_goal", str(gev.get("title") or ""), ref="life_goal_lost")
                elif gk == "milestone":
                    social.add_episode(aid, args.day, 0, "life_goal", str(gev.get("milestone") or ""), ref="life_goal_milestone")
            world.daily_discovery(aid, args.day, all_ids, count=3)
    world.save()
    social.save()

    alive_cast = [e for e in cast if world.get_agent(e["agent_id"])["alive"]]

    # L7 ilişki unvanı (sırdaş pending)
    name_map_early = {x["agent_id"]: x.get("name", x["agent_id"]) for x in cast}
    for a in alive_cast:
        for b in alive_cast:
            if a["agent_id"] >= b["agent_id"]:
                continue
            p = social.get_pair(a["agent_id"], b["agent_id"])
            if p.get("title_pending"):
                ms_sum.generate_relationship_title(
                    social, a["agent_id"], b["agent_id"], args.day, name_map_early, client, budget,
                )

    # A) Director (paralel, canlı agent'lar)
    results: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {
            ex.submit(
                plan_agent, i, e, args.day,
                social.get_digest(e["agent_id"], e.get("digest", "")),
                catalog, client, day_dir / e["agent_id"], args.stagger, args.force,
                _director_snap(social, world, e, args.day, cast),
                social.agenda_history_of(e["agent_id"]),
            ): e["agent_id"]
            for i, e in enumerate(alive_cast)
        }
        for f in as_completed(futs):
            try:
                r = f.result()
                results[r["agent_id"]] = r
            except Exception as exc:
                results[futs[f]] = {"agent_id": futs[f], "error": f"{type(exc).__name__}: {exc}"}

    agendas: dict[str, dict] = {}
    for e in alive_cast:
        aid = e["agent_id"]
        p = day_dir / aid / "agenda.json"
        if p.exists():
            agendas[aid] = json.loads(p.read_text(encoding="utf-8"))
            social.record_agenda_history(aid, args.day, agendas[aid])
            # Uyku muhasebesi gece; kumar/lüks/iş ücreti yaşanan yürüyüşte
            sleep_ev = world.apply_sleep_for_day(
                aid, args.day, agendas[aid], catalog=catalog,
                chronotype=float((e.get("traits") or {}).get("chronotype", 0.5)),
            )
            social.add_world_events(aid, args.day, sleep_ev)
            social.add_rich_events(aid, args.day, world.take_rich_events(aid))
            ag_now = world.get_agent(aid)
            if ag_now.get("savings_goal") is None and client is not None and ws.should_try_shop(
                aid, args.day, float(pers.life_axes(e.get("traits")).get("spending_drive", 0.5))
            ):
                ord_res = world.generate_ai_order(
                    aid, args.day, e, social.get_digest(aid, e.get("digest", "")), client, budget, defer=True,
                )
                if ord_res.get("status") == "goal_set":
                    g = ord_res["savings_goal"]
                    wake = world.lived_wake_minute(ag_now, args.day, agendas[aid], e.get("traits"))
                    social.add_episode(aid, args.day, wake, "goal", str(g["item"]), ref=f"savings_goal_set:{int(g['target_price'])}")
    world.save()

    # B) Surf (paralel, dünya/ruh hali bağlı)
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {
            ex.submit(
                surf_agent, by_id[aid], wire, args.day,
                social.get_digest(aid, by_id[aid].get("digest", "")),
                catalog, client, day_dir / aid, world.agent_prompt_state(aid, day=args.day),
            ): aid
            for aid, wire in agendas.items()
        }
        for f in as_completed(futs):
            aid = futs[f]
            s_list = f.result()
            results[aid]["sessions"] = s_list
            for s in s_list:
                if s.get("hud_line"):
                    world.apply_surf_feedback(aid, args.day, s["hud_line"])
                    social.add_episode(
                        aid, args.day, int(s.get("start_min") or 0), "surf", s["hud_line"],
                    )
    world.save()

    # B2) K10 Pending kurtarma turu (geçici 503/429 yüzünden bekleyen Director/Surf varsa)
    if client is not None and budget.remaining() > 0:
        for _retry_pass in range(2):
            has_pending = any((day_dir / aid / "agenda.json").exists() is False for aid in by_id if world.get_agent(aid)["alive"]) or any(
                (day_dir / aid).glob("session_*.pending.json")
                for aid in agendas
            )
            if not has_pending:
                break
            time.sleep(15)
            rp.retry_day(args.day, day_dir, alive_cast, catalog, client, pq.utcnow() + timedelta(minutes=15), pq.DEFAULT_MAX_CYCLES)
            # Çözülen ajanda ve surf paketlerini sonuçlara yansıt
            for e in alive_cast:
                aid = e["agent_id"]
                ap = day_dir / aid / "agenda.json"
                if aid not in agendas and ap.exists():
                    agendas[aid] = json.loads(ap.read_text(encoding="utf-8"))
                    results[aid]["director"]["source"] = "llm"
                adir = day_dir / aid
                if adir.exists():
                    rebuilt = []
                    for sp in sorted(adir.glob("session_*.json")):
                        if sp.name.endswith(".pending.json"):
                            rebuilt.append({"file": sp.name, "kind": "surf", "source": "pending", "hud_line": "",
                                            "start_min": int(sp.name[8:12]) if sp.name[8:12].isdigit() else 0})
                        else:
                            pk = json.loads(sp.read_text(encoding="utf-8"))
                            rebuilt.append({"file": sp.name, "kind": "surf", "source": "llm", "hud_line": pk.get("hud_line", ""),
                                            "start_min": int(sp.name[8:12]) if sp.name[8:12].isdigit() else 0})
                    if rebuilt:
                        results[aid]["sessions"] = rebuilt
        world.save()

    # Yaşanan gün yürüyüşü: hub tick ile aynı kapı
    for e in alive_cast:
        aid = e["agent_id"]
        wire = agendas.get(aid)
        for minute in range(0, 1440):
            world.apply_due_lived_actions(
                aid, args.day, minute, agenda=wire,
                traits=e.get("traits"), catalog=catalog,
            )
            social.add_rich_events(aid, args.day, world.take_rich_events(aid))
        entry = e
        for cev in world.consume_career_events(aid):
            kind = cev.get("kind")
            stamp = world.lived_due_minutes(
                world.get_agent(aid), args.day, wire, entry.get("traits"), catalog,
            ).get("income", 0)
            if kind == "promotion":
                social.add_wall_post(aid, args.day, "career_promotion", str(cev.get("title") or ""))
                social.add_episode(aid, args.day, int(stamp), "career", str(cev.get("title") or ""), ref="career_promotion")
            elif kind == "fired":
                social.add_episode(aid, args.day, int(stamp), "career", "", ref="career_fired")
            elif kind == "hired":
                social.add_wall_post(aid, args.day, "career_hired", str(cev.get("title") or ""))
                social.add_episode(aid, args.day, int(stamp), "career", str(cev.get("title") or ""), ref="career_hired")
        shop_orders = [
            o for o in (world.get_agent(aid).get("orders") or [])
            if o.get("day") == args.day and o.get("kind") != "food"
        ]
        if shop_orders:
            social.add_wall_post(aid, args.day, "order", str(shop_orders[-1].get("item") or ""))
    world.save()
    social.save()

    sessions_dir = day_dir / "sessions"
    engine = msg.SessionEngine(
        day=args.day,
        cast=alive_cast,
        agendas=agendas,
        client=client,
        root=args.threads,
        social=social,
        budget=budget,
        out_dir=sessions_dir,
        world=world,
    )
    dm_records = engine.run_all()
    for aid in agendas:
        tl = engine.timeline_for(aid)
        (day_dir / aid / "timeline.json").write_text(
            json.dumps({"day": args.day, "agent_id": aid, "sessions": tl}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    # D) Günlük Özetleyici (sıralı, agent başına 1 çağrı — olaylar, dünya state'i ve isimler dahil)
    summaries_out = []
    if not args.skip_summary:
        all_msgs = msg.load_all_messages(args.threads)
        name_map = {x["agent_id"]: x.get("name", x["agent_id"]) for x in cast}
        for e in alive_cast:
            aid = e["agent_id"]
            surf_lines = [s["hud_line"] for s in results.get(aid, {}).get("sessions", []) if s.get("hud_line")]
            summaries_out.append(
                ms_sum.summarize_agent_day(
                    args.day, e, all_msgs, surf_lines, social, client, budget,
                    world_state=world.get_agent(aid), names=name_map,
                )
            )
        # Hub ile aynı: özet sonrası open_loop TTL (status=expired)
        for a in alive_cast:
            for b in alive_cast:
                if a["agent_id"] >= b["agent_id"]:
                    continue
                social.expire_open_loops(a["agent_id"], b["agent_id"], args.day)
        social.save()

    wall = round(time.time() - t0, 1)
    results_list = sorted(results.values(), key=lambda r: r["agent_id"])
    llm_packs = sum(1 for r in results_list for s in r.get("sessions", []) if s["source"] == "llm")
    dm_sent = sum(r.get("sent", 0) for r in dm_records)
    pending = (
        sum(1 for r in results_list if r.get("director", {}).get("source") == "pending")
        + sum(1 for r in results_list for s in r.get("sessions", []) if s["source"] == "pending")
        + sum(1 for r in dm_records if r["status"] == "pending")
        + sum(1 for s in summaries_out if s["status"] == "pending")
    )
    # L7 tekrar metrikleri (eşikli)
    all_msgs_rep = msg.load_all_messages(args.threads)
    rep_flags = []
    for e in alive_cast:
        aid = e["agent_id"]
        ag = world.get_agent(aid)
        rep = rpm.evaluate_report(
            today=args.day,
            messages=[m for m in all_msgs_rep if m.get("author") == aid or m.get("to") == aid],
            agenda_history=social.agenda_history_of(aid),
            orders=list(ag.get("orders") or []),
            pairs=social.data.get("pairs") or {},
        )
        if not rep["ok"]:
            rep_flags.append({"agent_id": aid, **rep})
    report = {
        "day": args.day,
        "mode": "offline" if client is None else "llm",
        "model": getattr(client, "model", None),
        "agents": len(cast),
        "workers": args.workers,
        "wall_s": wall,
        "director_ok": sum(1 for r in results_list if r.get("director", {}).get("source") in ("llm", "cached")),
        "session_packs_llm": llm_packs,
        "dm_sessions_total": len(dm_records),
        "dm_sent_messages": dm_sent,
        "summaries": summaries_out,
        "pending_items": pending,
        "repetition": {"flagged": len(rep_flags), "details": rep_flags[:12]},
        "budget": budget.snapshot(),
        "client_stats": client.stats if client is not None else None,
        "results": results_list,
    }
    (day_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"day={args.day} mode={report['mode']} agents={len(cast)} wall={wall}s")
    print(f"director_ok={report['director_ok']}/{len(cast)} surf_llm={llm_packs} dm_sessions={len(dm_records)} dm_sent={dm_sent} pending={pending} budget_rem={budget.remaining()}")
    if client is not None:
        st = client.stats
        print(f"http_requests={st['http_requests']} retries={st['retries']} http_errors={st['http_errors']} tokens={st.get('total_tokens', 0)}")
    print(f"report: {day_dir / 'report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
