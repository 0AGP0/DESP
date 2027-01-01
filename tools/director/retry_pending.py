#!/usr/bin/env python3
"""K10 kuyruk işçisi: pending kayıtları vakti gelince yeniden dener.

Kaynaklar (out/day/<day>/):
  <agent>/agenda.meta.json       → Director planı (source=pending)
  <agent>/session_HHMM.pending.json → Surf paketi (status=pending)
Bağlam: world/social verilirse (canlı hub) gerçek world_state + social digest + memory pack kullanılır
(live_scheduler ile aynı builder: director_context / surf_context). Verilmezse (bağımsız CLI, state yok)
eski davranış: DEFAULT_WORLD + cast digest.
DM (tick) başarısızlıkları burada değil: okunmamış mesaj bir sonraki tick'te telafi edilir.

Başarı: kalıcı dosya yazılır, pending dosyası kaldırılır/güncellenir.
Başarısızlık: pending.bump ile geri çekilme; max_cycles sonrası failed.
Sahte içerik üretilmez.

Kullanım:
  python3 tools/director/retry_pending.py --day 2026-12-01
  (cron ile periyodik çağrılabilir; uygun olmayan kayıtlar atlanır)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import memory_model as memm  # noqa: E402
import pending as pq  # noqa: E402
import personality as pers  # noqa: E402
import life_mind as lm  # noqa: E402
import run_director as rd  # noqa: E402
import session_writer as sw  # noqa: E402
import validate_agenda as va  # noqa: E402

ROOT = va.ROOT
DEFAULT_CAST = ROOT / "data" / "fixtures" / "cast_v1.json"
DEFAULT_OUT = ROOT / "out" / "day"


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _save(p: Path, obj: dict) -> None:
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _character(entry: dict) -> dict:
    return {k: entry[k] for k in ("agent_id", "name", "archetype", "blurb", "traits")}


def bond_notes_for(agent_id: str, cast: list[dict], social) -> list[dict]:
    notes = []
    for o in cast:
        if o["agent_id"] == agent_id:
            continue
        n = social.get_bond_note(agent_id, o["agent_id"], include_meta=False)
        if n:
            notes.append({"peer": o.get("name", o["agent_id"]), "note": n})
    return notes


def director_context(
    entry: dict,
    day: str,
    world,
    social,
    cast: list[dict],
    minute: int | None = None,
    live_day: str = "",
) -> tuple[dict, str, list[dict]]:
    """Director planı bağlamı: (snapshot+memory pack, social digest, ajanda geçmişi).
    live_scheduler.start_day ve retry_day aynı builder'ı kullanır."""
    aid = entry["agent_id"]
    traits = pers.normalize_traits(entry.get("traits"))
    values = pers.normalize_values(entry.get("values"), aid)
    digest = social.get_digest(aid, entry.get("digest", ""))
    history = social.agenda_history_of(aid)
    snap = memm.enrich_director_world(
        world.snapshot_for_director(aid, traits=traits, values=values, day=day, minute=minute),
        digest=digest,
        mem=social.memory_of(aid),
        life_goal=world.get_agent(aid).get("life_goal"),
        bond_notes=bond_notes_for(aid, cast, social),
        agenda_history=history,
    )
    if minute is not None:
        live = live_day or day
        snap["plan_scope"] = "remaining" if day == live and int(minute) > 0 else "full"
    return snap, digest, history


def surf_context(entry: dict, day: str, world, social) -> tuple[str, dict]:
    """Surf paketi bağlamı: (social digest, world agent_prompt_state)."""
    aid = entry["agent_id"]
    return social.get_digest(aid, entry.get("digest", "")), world.agent_prompt_state(aid, day=day)


def retry_day(
    day: str,
    day_dir: Path,
    cast: list[dict],
    catalog: dict[str, dict],
    client,
    now: datetime,
    max_cycles: int = pq.DEFAULT_MAX_CYCLES,
    world=None,
    social=None,
    minute: int | None = None,
) -> dict:
    live_ctx = world is not None and social is not None
    by_id = {e["agent_id"]: e for e in cast}
    rep = {"director": [], "surf": [], "skipped_not_due": 0}

    # 1) Director
    for aid in by_id:
        adir = day_dir / aid
        meta_p = adir / "agenda.meta.json"
        agenda_p = adir / "agenda.json"
        if agenda_p.exists() or not meta_p.exists():
            continue
        item = _load(meta_p)
        if item.get("status") == "failed" and not agenda_p.exists():
            item["status"] = "pending"
            item.setdefault("next_try_at", pq.iso(now))
        if item.get("status") != "pending":
            continue
        if not pq.is_due(item, now):
            rep["skipped_not_due"] += 1
            continue
        if client is None:
            rep["director"].append({"agent_id": aid, "result": "no_client"})
            continue
        minute_now = int(minute or 0)
        if live_ctx:
            snap, digest, hist = director_context(
                by_id[aid], day, world, social, cast, minute=minute_now, live_day=day,
            )
            asleep = False
            try:
                asleep = bool(world.agent_asleep_at(aid, minute_now, None))
            except Exception:
                asleep = False
            brief = lm.make_brief(
                by_id[aid], day, minute_now, snap, digest, asleep=asleep,
            )
            char = {k: by_id[aid][k] for k in ("agent_id", "name", "archetype", "blurb", "traits", "axes", "portrait", "values", "values_text", "passions") if k in by_id[aid]}
            if snap.get("passions") and not char.get("passions"):
                char["passions"] = list(snap.get("passions") or [])
            wire, m = lm.decide(char, day, minute_now, brief, catalog, client)
        else:
            brief = lm.make_brief(
                by_id[aid], day, minute_now, dict(rd.DEFAULT_WORLD), by_id[aid].get("digest", ""),
                asleep=False,
            )
            wire, m = lm.decide(_character(by_id[aid]), day, minute_now, brief, catalog, client)
        if wire is not None:
            if live_ctx:
                wire = lm.merge_day(None, wire, minute_now)
            _save(agenda_p, wire)
            _save(meta_p, {**m, "day": day, "status": "done", "cycles": item.get("cycles", 1)})
            # DayActivation: gelir/uyku/history (canlı hydrate callback)
            if live_ctx and hasattr(world, "activate_day_agenda"):
                try:
                    world.activate_day_agenda(aid, day, wire, by_id[aid], social, catalog)
                except Exception:
                    pass
            rep["director"].append({"agent_id": aid, "result": "resolved"})
        else:
            if m.get("infra") or m.get("reason") == "infra_deferred":
                new = pq.defer_infra(item, now, m.get("errors", []))
            else:
                new = pq.bump_agenda(item, now, m.get("errors", []))
            _save(meta_p, {**new, "day": day, "reason": m.get("reason")})
            rep["director"].append({"agent_id": aid, "result": new["status"], "cycles": new["cycles"]})

    # Ajandalar (bu noktadan sonra mevcut olanlar)
    agendas = {}
    for aid in by_id:
        p = day_dir / aid / "agenda.json"
        if p.exists():
            agendas[aid] = _load(p)

    # 2) Surf paketleri (pending dosyaları)
    for aid, wire in agendas.items():
        adir = day_dir / aid
        for pend_p in sorted(adir.glob("session_*.pending.json")):
            item = _load(pend_p)
            if item.get("status") != "pending":
                continue
            if not pq.is_due(item, now):
                rep["skipped_not_due"] += 1
                continue
            if client is None:
                rep["surf"].append({"file": pend_p.name, "result": "no_client"})
                continue
            import agenda_model as agm
            block = next((b for b in wire["blocks"] if b["start_min"] == item["block_start"] and agm.surf_allowed(b)), None)
            if block is None:
                rep["surf"].append({"file": pend_p.name, "result": "block_missing"})
                continue
            if live_ctx:
                digest, wstate = surf_context(by_id[aid], day, world, social)
                pack, sm = sw.generate(
                    _character(by_id[aid]), day, block, digest, catalog, client, None, world_state=wstate,
                )
            else:
                pack, sm = sw.generate(_character(by_id[aid]), day, block, by_id[aid].get("digest", ""), catalog, client, None)
            if pack is not None:
                _save(adir / pend_p.name.replace(".pending.json", ".json"), pack)
                pend_p.unlink()
                if live_ctx:
                    hud = pack.get("hud_line", "")
                    world.apply_surf_feedback(aid, day, sw.feedback_line(pack))
                    # live_scheduler ile aynı: surf child yalnız leisure;
                    # work+surf satırları BlockExecutor iş kartına gömer.
                    import agenda_model as agm
                    import world_sim as ws_mod
                    act = agm.activity_of(block, catalog)
                    if hud and act == "leisure" and not wire.get("life"):
                        room = (
                            ws_mod.room_for_block(block, catalog)
                            or world.get_agent(aid).get("current_room")
                        )
                        bid = block.get("block_id") or agm.block_id_for(
                            day, aid, int(block.get("start_min", 0))
                        )
                        import block_executor as be
                        social.add_episode(
                            aid, day, int(block.get("start_min", 0)), "surf", hud,
                            room=room, channel=agm.surf_channel(block),
                            block_id=bid, ref=f"surf:{bid}",
                            lines=be.surf_step_lines(pack) or None,
                        )
                rep["surf"].append({"file": pend_p.name, "result": "resolved"})
            else:
                new = pq.bump(item, now, sm.get("errors", []), max_cycles)
                _save(pend_p, new)
                rep["surf"].append({"file": pend_p.name, "result": new["status"], "cycles": new["cycles"]})

    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", required=True)
    ap.add_argument("--cast", type=Path, default=DEFAULT_CAST)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--max-cycles", type=int, default=pq.DEFAULT_MAX_CYCLES)
    ap.add_argument("--data-root", type=Path, default=None,
                    help="hub data-root (world.json + social.json); verilirse gerçek bağlamla retry")
    args = ap.parse_args()

    cast = json.loads(args.cast.read_text(encoding="utf-8"))["agents"]
    catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
    client = rd.client_from_env()
    day_dir = args.out / args.day
    if not day_dir.exists():
        raise SystemExit(f"no such day dir: {day_dir}")
    world = social = None
    if args.data_root is not None:
        import social_state as ss
        import world_sim as ws
        root = args.data_root
        wp = root / "world.json" if (root / "world.json").exists() else root / "world_state.json"
        sp = root / "social.json" if (root / "social.json").exists() else root / "social_state.json"
        world, social = ws.WorldState(wp), ss.SocialState(sp)
    rep = retry_day(args.day, day_dir, cast, catalog, client, pq.utcnow(), args.max_cycles, world=world, social=social)
    if world is not None:
        world.save()
        social.save()
    _save(day_dir / "retry_report.json", {"day": args.day, "at": pq.iso(pq.utcnow()), **rep})
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
