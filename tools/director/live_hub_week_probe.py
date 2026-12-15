#!/usr/bin/env python3
"""Hub 1 hafta canlı probe — LiveScheduler yolu, hızlandırılmış (1× gerçek zaman değil).

7 oyun günü: her gün start_day → SessionEngine.run_all → audit.
Advers seed + L3–L7 bağlantıları (meslek/hedef/takvim/haber/uyku) hub yolunda zorlanır.

Kullanım:
  python3 tools/director/live_hub_week_probe.py --root /tmp/desp_hub_week_probe --days 7
  # kesinti sonrası:
  python3 tools/director/live_hub_week_probe.py --root /tmp/desp_hub_week_probe --days 7 \\
      --start 2026-12-13 --resume
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUB = ROOT / "hub"
DIRECTOR = ROOT / "tools" / "director"
sys.path.insert(0, str(DIRECTOR))
sys.path.insert(0, str(HUB))

import live_hub_day_probe as dayp  # noqa: E402
import live_scheduler as ls  # noqa: E402
import messaging as msg  # noqa: E402
import pending as pq  # noqa: E402
import retry_pending as rp  # noqa: E402
import run_director as rd  # noqa: E402


START = date(2026, 12, 10)


def _pending_directors(day_dir: Path) -> list[Path]:
    out = []
    if not day_dir.exists():
        return out
    for meta_p in sorted(day_dir.glob("*/agenda.meta.json")):
        agenda_p = meta_p.parent / "agenda.json"
        if agenda_p.exists():
            continue
        try:
            item = json.loads(meta_p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if item.get("status") == "pending":
            out.append(meta_p)
    return out


def _force_pending_due(metas: list[Path]) -> None:
    due = pq.iso(pq.utcnow() - timedelta(seconds=5))
    for meta_p in metas:
        try:
            item = json.loads(meta_p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if item.get("status") != "pending":
            continue
        item["next_try_at"] = due
        meta_p.write_text(json.dumps(item, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def recover_pending(sched: ls.LiveScheduler, day: str, *, rounds: int = 8, pause_s: float = 50.0) -> dict:
    """429/503 sonrası Director pending'lerini audit öncesi zorla kurtar."""
    day_dir = sched._day_dir(day)
    summary = {"rounds": 0, "resolved": 0, "left": 0}
    for i in range(rounds):
        pending = _pending_directors(day_dir)
        summary["left"] = len(pending)
        if not pending:
            break
        summary["rounds"] = i + 1
        print(f"recover {i+1}/{rounds}: pending_directors={len(pending)}", flush=True)
        _force_pending_due(pending)
        rep = rp.retry_day(
            day, day_dir, sched.cast, sched.catalog, sched.client,
            pq.utcnow(), pq.DEFAULT_MAX_CYCLES,
        )
        got = sum(1 for r in rep.get("director", []) if r.get("result") == "resolved")
        summary["resolved"] += got
        print(f"  retry_day director={rep.get('director')} skipped={rep.get('skipped_not_due')}", flush=True)
        sched.agendas = sched._load_existing_agendas(day)
        if _pending_directors(day_dir):
            time.sleep(pause_s)
    summary["left"] = len(_pending_directors(day_dir))
    # Ajanda seti değiştiyse DM motorunu yeniden kur
    alive_cast = [c for c in sched.cast if sched.world.get_agent(c["agent_id"])["alive"]]
    alive_agendas = {c["agent_id"]: sched.agendas[c["agent_id"]]
                     for c in alive_cast if c["agent_id"] in sched.agendas}
    if alive_agendas:
        sched.engine = msg.SessionEngine(
            day=day,
            cast=alive_cast,
            agendas=alive_agendas,
            client=sched.client,
            root=sched.threads_root,
            social=sched.social,
            budget=sched.budget,
            out_dir=day_dir / "sessions",
            world=sched.world,
        )
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path("/tmp/desp_hub_week_probe"))
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--budget-limit", type=int, default=2000,
                    help="probe bütçe dosyası tavanı (aynı Pasifik gününde gerçek RPD ayrı)")
    ap.add_argument("--start", default=START.isoformat())
    ap.add_argument("--resume", action="store_true",
                    help="root'u silme; --start'tan devam et (seed atlanır)")
    ap.add_argument("--min-interval", type=float, default=12.0,
                    help="LLM istek aralığı sn (429 için varsayılan 12)")
    ap.add_argument("--recover-rounds", type=int, default=8)
    ap.add_argument("--recover-pause", type=float, default=50.0)
    args = ap.parse_args()

    # Probe: rate-limit'e karşı daha yavaş seri throttle
    rd.MIN_INTERVAL_S = float(args.min_interval)

    root: Path = args.root
    resume = bool(args.resume)
    if root.exists() and not resume:
        shutil.rmtree(root)
    root.mkdir(parents=True, exist_ok=True)

    out_root = root / "out"
    threads = root / "threads"
    social = root / "social.json"
    world = root / "world.json"
    budget = root / "budget.json"
    report_path = root / "report.json"
    partial_path = root / "partial_audits.json"

    print("=== Hub 1 hafta probe ===", flush=True)
    print(f"root={root} days={args.days} start={args.start} resume={resume}", flush=True)

    sched = ls.LiveScheduler(
        cast_path=ROOT / "data/fixtures/cast_v1.json",
        out_root=out_root,
        threads_root=threads,
        social_path=social,
        world_path=world,
        budget_path=budget,
        offline=False,
    )
    # probe bütçe tavanını yükselt (dosya probe'a özel)
    sched.budget.limit = int(args.budget_limit)
    sched.budget._state["limit"] = int(args.budget_limit)
    sched.budget._save()

    if sched.client is None:
        print("LLM yok — secrets/llm.env gerekli", file=sys.stderr)
        return 2

    if resume and world.exists() and any(sched.world.data.get("agents") or {}):
        seeded = {"_resume": True}
        print(f"resume: seed atlandı (agents={len(sched.world.data.get('agents') or {})})", flush=True)
    else:
        seeded = dayp.seed_adversarial(sched)
        print(f"advers seed ok ({len(seeded)} agent)", flush=True)

    start = date.fromisoformat(args.start)
    t0 = time.time()
    day_audits: list[dict] = []
    day_starts: list[dict] = []
    hard_findings: list[str] = []
    if resume and partial_path.exists():
        try:
            prev = json.loads(partial_path.read_text(encoding="utf-8"))
            day_audits = list(prev.get("audits") or [])
            day_starts = list(prev.get("day_starts") or [])
            hard_findings = list(prev.get("hard_findings") or [])
            print(f"resume: önceki audit={len(day_audits)} hard={len(hard_findings)}", flush=True)
        except Exception as exc:
            print(f"resume partial okunamadı: {exc}", flush=True)

    for i in range(args.days):
        day = (start + timedelta(days=i)).isoformat()
        # Resume: en az 1 karakter ajandası + audit kaydı varsa atla
        day_out = out_root / day
        day_done = day_out.exists() and any(day_out.glob("*/agenda.json"))
        if resume and day_done and any(a.get("day") == day for a in day_audits):
            print(f"\n======== GÜN {i+1}/{args.days}: {day} (atlandı, tamam) ========", flush=True)
            continue
        print(f"\n======== GÜN {i+1}/{args.days}: {day} ========", flush=True)
        print(f"budget_rem={sched.budget.remaining()}", flush=True)
        try:
            r = sched.start_day(day)
        except Exception as exc:
            msg = f"{day}:start_day_exc:{type(exc).__name__}:{exc}"
            print(f"FAIL {msg}", flush=True)
            hard_findings.append(msg)
            break
        day_starts.append({"day": day, "agents": r.get("agents"), "agendas": len(sched.agendas)})
        print(f"start agendas={len(sched.agendas)} alive_report={r.get('agents')}", flush=True)

        # 429 dalgası: audit öncesi pending kurtarma + motor yenile
        if len(sched.agendas) < sum(
            1 for c in sched.cast if sched.world.get_agent(c["agent_id"])["alive"]
        ):
            rec = recover_pending(
                sched, day, rounds=int(args.recover_rounds), pause_s=float(args.recover_pause),
            )
            print(f"recover done: {rec}", flush=True)
            day_starts[-1]["agendas_after_recover"] = len(sched.agendas)

        # Kronolojik canlı akış: öğlen → gece (run_all sonra noon SAÇMA — kuyruk bitmiş olur)
        ticks: list[dict] = []
        try:
            t_noon = sched.tick_now(datetime.fromisoformat(f"{day}T12:00:00"))
            ticks.append({"at": "noon", **t_noon})
            print(f"tick_now noon -> {t_noon}", flush=True)
        except Exception as exc:
            hard_findings.append(f"{day}:tick_noon_exc:{type(exc).__name__}")
            print(f"tick noon FAIL: {exc}", flush=True)
        try:
            t_eod = sched.tick_now(datetime.fromisoformat(f"{day}T23:59:00"))
            ticks.append({"at": "eod", **t_eod})
            print(f"tick_now eod -> {t_eod}", flush=True)
        except Exception as exc:
            hard_findings.append(f"{day}:tick_eod_exc:{type(exc).__name__}")
            print(f"tick eod FAIL: {exc}", flush=True)

        dm = list(sched.engine.records) if sched.engine else []
        print(f"dm sessions={len(dm)} status={dict(Counter(x.get('status') for x in dm))}", flush=True)

        audit = dayp.audit_day(sched, day, dm)
        audit["ticks"] = ticks
        # L6/L7 ek denetim
        cal = sched.world.data.get("calendar") or {}
        audit["calendar_sim_day"] = cal.get("sim_day")
        audit["active_event"] = (cal.get("active_event") or {}).get("tag")
        audit["career_employed"] = sum(
            1 for c in sched.cast
            if (sched.world.get_agent(c["agent_id"]).get("career") or {}).get("status") == "employed"
        )
        audit["goals_active"] = sum(
            1 for c in sched.cast
            if (sched.world.get_agent(c["agent_id"]).get("life_goal") or {}).get("status") == "active"
        )
        alive = sum(1 for c in sched.cast if sched.world.get_agent(c["agent_id"])["alive"])
        audit["alive"] = alive
        # Uyku tib özeti (hub fix doğrulama)
        sleep_rows = []
        for c in sched.cast:
            ag = sched.world.get_agent(c["agent_id"])
            last_sl = ag.get("last_sleep") or {}
            sleep_rows.append({
                "agent_id": c["agent_id"],
                "tib": last_sl.get("time_in_bed"),
                "asleep": last_sl.get("asleep"),
                "debt": ag.get("sleep_debt_min"),
                "tier": ag.get("sleep_tier"),
                "bed": ag.get("last_bedtime_min"),
            })
        audit["sleep_rows"] = sleep_rows
        day_audits.append(audit)
        print(
            f"audit director_ok={audit['director_ok']} pending={audit['director_pending']} "
            f"surf_ok={audit['surf_ok']} surf_pend={audit['surf_pending']} "
            f"career_emp={audit['career_employed']} goals={audit['goals_active']} "
            f"alive={alive} dm_fail={audit.get('dm_failed_sessions')} "
            f"pair_cap={audit.get('dm_skipped_pair_cap')} unread={audit.get('dm_unread_eod')} "
            f"findings={audit['findings']}",
            flush=True,
        )
        print(f"  sleep: {sleep_rows}", flush=True)
        if audit["director_pending"] > 0:
            hard_findings.append(f"{day}:director_pending={audit['director_pending']}")
        for f in audit["findings"]:
            if "agenda_invalid" in f or "raw_id_in_digest" in f or "dm_in_night_window" in f:
                hard_findings.append(f"{day}:{f}")

        sched.world.save()
        sched.social.save()
        partial_path.write_text(
            json.dumps(
                {
                    "audits": day_audits,
                    "day_starts": day_starts,
                    "hard_findings": hard_findings,
                    "last_day": day,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    elapsed = round(time.time() - t0, 1)
    final_agents = []
    for c in sched.cast:
        ag = sched.world.get_agent(c["agent_id"])
        final_agents.append({
            "agent_id": c["agent_id"],
            "name": c["name"],
            "alive": ag["alive"],
            "money": ag["money"],
            "debt": ag["debt"],
            "invested": ag["invested"],
            "mood": ag["mood"],
            "depression": ag["depression"],
            "sleep_debt_min": ag.get("sleep_debt_min"),
            "sleep_tier": ag.get("sleep_tier"),
            "age": ag.get("age"),
            "career": (ag.get("career") or {}).get("status"),
            "life_goal": (ag.get("life_goal") or {}).get("status"),
            "pet": (ag.get("pet") or {}).get("name") if ag.get("pet") else None,
        })

    report = {
        "elapsed_s": elapsed,
        "days": args.days,
        "start": args.start,
        "seeded": seeded,
        "day_starts": day_starts,
        "audits": day_audits,
        "hard_findings": hard_findings,
        "final_agents": final_agents,
        "budget_final": sched.budget.snapshot(),
        "calendar": sched.world.data.get("calendar"),
        "memorials": list(sched.world.data.get("memorials") or []),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n======== HAFTA RAPORU ========", flush=True)
    print(f"elapsed={elapsed}s", flush=True)
    for a in day_audits:
        print(
            f"{a['day']}: dir={a['director_ok']}/pend={a['director_pending']} "
            f"surf={a['surf_ok']}/{a['surf_pending']} dm_pend={a['dm_pending']} "
            f"alive={a.get('alive')} findings={len(a['findings'])}",
            flush=True,
        )
    print(f"HARD: {hard_findings}", flush=True)
    print(f"budget: {report['budget_final']}", flush=True)
    print(f"rapor: {report_path}", flush=True)
    return 1 if hard_findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
