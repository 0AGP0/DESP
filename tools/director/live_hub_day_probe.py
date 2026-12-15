#!/usr/bin/env python3
"""Hub günü canlı probe — LiveScheduler yolu, sorun bulmaya odaklı.

1× gerçek zaman beklemez: start_day + SessionEngine.run_all ile günü hızlandırır.
İki oyun günü koşar ki (a) günlük özetleyici ve (b) uyku muhasebesi (önceki yatış)
hub yolunda gerçekten tetiklensin.

Advers seed (bilinçli risk):
- Aras: yüksek uyku borcu
- Ege: nakit düşük + kira gecikmesi
- Lara/Sena: 'geç yattı / sabaha kadar' digest (önceki canlı kırılganlık)
- Kaan: 'iki kez uyudum' digest (çift sleep tuzağı)

Kullanım:
  python3 tools/director/live_hub_day_probe.py --root /tmp/desp_hub_day_probe
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUB = ROOT / "hub"
DIRECTOR = ROOT / "tools" / "director"
sys.path.insert(0, str(DIRECTOR))
sys.path.insert(0, str(HUB))

import live_scheduler as ls  # noqa: E402
import sleep_model as slm  # noqa: E402
import validate_agenda as va  # noqa: E402


DAY1 = "2026-12-10"
DAY2 = "2026-12-11"

ADVERS_DIGESTS = {
    "desp-cast-01": "Dün normal geçti; akşam kitap okuyup uyudu.",
    "desp-cast-02": "Sabah uyandı, sonra tekrar kestirdi, akşam geç uyudu. İki kez uyuduğunu anlatıyor.",
    "desp-cast-03": "Gece kuşu; dün 01:00'e kadar surf yaptı, geç kalktı.",
    "desp-cast-04": "Kira gecikti, nakit yok; aç kalmaktan korkuyor, az uyudu.",
    "desp-cast-05": "İçine kapandı; yataktan zor kalktı.",
    "desp-cast-06": "Üç gündür geç yatıp erken kalkıyor; başı ağrıyor, bayılacak gibi.",
    "desp-cast-07": "Sabaha kadar ekranda kaldı, saat 02:00'yi geçirdi, çok geç uyudu.",
}


def seed_adversarial(sched: ls.LiveScheduler) -> dict:
    """Hub state'ine bilinen riskleri yerleştir (mutlu yol değil)."""
    seeded = {}
    for c in sched.cast:
        aid = c["agent_id"]
        ag = sched.world.get_agent(aid, c["name"], c["archetype"])
        dig = ADVERS_DIGESTS.get(aid, c.get("digest", ""))
        sched.social.set_digest(aid, "2026-12-09", dig)
        # Önceki yatış: uyku muhasebesinin day1'de çalışması için
        ag["last_bedtime_min"] = 1380 if aid != "desp-cast-03" else 1420
        ag["pre_sleep"] = {"screen": aid in ("desp-cast-07", "desp-cast-06"), "caffeine": False}
        ag["pre_sleep_naps"] = 0
        if aid == "desp-cast-06":  # Aras — uykusuz
            ag["sleep_debt_min"] = 420
            ag["sleep_tier"] = "uykusuz"
            ag["mood"] = 42
            sched.world.add_thought(ag, "sleep_debt", "uykusuz, dikkati dağınık", -8, days=1)
        if aid == "desp-cast-04":  # Ege — yoksulluk tuzağı sinyali
            ag["money"] = 400
            ag["debt"] = 1800
            ag["rent_overdue_days"] = 2
            ag["rent_due_in_days"] = 0
            ag["mood"] = 38
        if aid == "desp-cast-05":  # Nila — depresyon
            ag["mood"] = 30
            ag["depression"] = 55
            ag["depression_stage"] = "moderate"
            ag["sleep_debt_min"] = 160
            ag["sleep_tier"] = "yorgun"
        seeded[aid] = {
            "digest": dig,
            "sleep_debt_min": ag["sleep_debt_min"],
            "money": ag["money"],
            "debt": ag["debt"],
            "rent_overdue_days": ag["rent_overdue_days"],
            "depression": ag["depression"],
            "last_bedtime_min": ag["last_bedtime_min"],
        }
    sched.world.save()
    sched.social.save()
    return seeded


def audit_day(sched: ls.LiveScheduler, day: str, dm_records: list[dict] | None = None) -> dict:
    catalog = sched.catalog
    day_dir = sched.out_root / day
    agents = []
    findings: list[str] = []
    for c in sched.cast:
        aid = c["agent_id"]
        ag = sched.world.get_agent(aid)
        adir = day_dir / aid
        meta_p = adir / "agenda.meta.json"
        agenda_p = adir / "agenda.json"
        meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
        wire = json.loads(agenda_p.read_text(encoding="utf-8")) if agenda_p.exists() else None
        surf_ok = list(adir.glob("session_*.json")) if adir.exists() else []
        surf_ok = [p for p in surf_ok if not p.name.endswith(".pending.json")]
        surf_pending = list(adir.glob("session_*.pending.json")) if adir.exists() else []

        row = {
            "agent_id": aid,
            "name": c["name"],
            "alive": ag["alive"],
            "director_source": meta.get("source"),
            "director_attempts": meta.get("attempts"),
            "director_errors": meta.get("errors", []),
            "has_agenda": wire is not None,
            "surf_ok": len(surf_ok),
            "surf_pending": len(surf_pending),
            "sleep_debt": ag.get("sleep_debt_min"),
            "sleep_tier": ag.get("sleep_tier"),
            "last_sleep": ag.get("last_sleep"),
            "energy": ag["needs"]["energy"],
            "money": ag["money"],
            "debt": ag["debt"],
            "mood": ag["mood"],
            "depression": ag["depression"],
            "collapse_day": ag.get("collapse_day"),
            "digest": sched.social.get_digest(aid, "")[:120],
        }
        if wire is None and ag["alive"]:
            findings.append(f"{aid}:director_pending")
            row["findings"] = ["director_pending"]
        elif wire is not None:
            errs = va.validate(wire, catalog)
            win = slm.sleep_window(wire)
            flags = slm.pre_sleep_flags(wire, win["bedtime"]) if win else {}
            row["validate"] = errs
            row["wake"] = win["wake"] if win else None
            row["bedtime"] = win["bedtime"] if win else None
            row["pre_sleep"] = flags
            row["naps"] = slm.naps_minutes(wire)
            row["sleep_blocks"] = sum(1 for b in wire["blocks"] if b.get("intent") == "sleep")
            f = []
            if errs:
                f.append(f"agenda_invalid:{errs}")
                findings.append(f"{aid}:agenda_invalid")
            if row["sleep_blocks"] != 1:
                f.append(f"sleep_block_count={row['sleep_blocks']}")
                findings.append(f"{aid}:bad_sleep_count")
            if win and win["bedtime"] < 1080:
                f.append("bedtime_before_18")
                findings.append(f"{aid}:early_bed")
            if ag.get("sleep_debt_min", 0) >= 300 and win and win["bedtime"] >= 1380:
                f.append("high_debt_still_late_bed")
                findings.append(f"{aid}:debt_ignored_bed")
            if surf_pending:
                f.append(f"surf_pending={len(surf_pending)}")
                findings.append(f"{aid}:surf_pending")
            # Ham ID sızıntısı digest'te?
            dig = row["digest"]
            if "desp-cast-" in dig:
                f.append("raw_id_in_digest")
                findings.append(f"{aid}:raw_id_in_digest")
            row["findings"] = f
        agents.append(row)

    dm = dm_records or []
    dm_status = Counter(r.get("status") for r in dm)
    # "pending" = LLM/oturum başarısız (K10 unread bırakır); kuyruk boyutu değil
    dm_failed = [r for r in dm if r.get("status") == "pending"]
    dm_pair_cap = sum(1 for r in dm if r.get("status") == "skipped_pair_cap")
    if dm_failed:
        findings.append(f"dm_failed_sessions={len(dm_failed)}")
    if dm_pair_cap:
        findings.append(f"dm_skipped_pair_cap={dm_pair_cap}")

    # Gün sonu okunmamış gelen mesaj (gerçek backlog)
    import messaging as msg  # local: audit yalnız probe'da
    all_msgs = msg.load_all_messages(sched.threads_root)
    dm_unread_eod = sum(
        1 for m in all_msgs
        if not m.get("read") and m.get("to") in {a["agent_id"] for a in agents if a.get("alive")}
    )
    if dm_unread_eod:
        findings.append(f"dm_unread_eod={dm_unread_eod}")

    # Gece diliminde DM oturumu kaçtı mı?
    night_dm = 0
    for r in dm:
        aid = r.get("agent_id")
        minute = r.get("minute")
        wire = None
        if aid and (day_dir / aid / "agenda.json").exists():
            wire = json.loads((day_dir / aid / "agenda.json").read_text(encoding="utf-8"))
        win = slm.sleep_window(wire) if wire else None
        if win is not None and minute is not None and slm.in_night_window(int(minute), win):
            if r.get("status") not in ("asleep", "skipped_idle", "skipped_pair_cap"):
                night_dm += 1
    if night_dm:
        findings.append(f"dm_in_night_window={night_dm}")

    return {
        "day": day,
        "agents": agents,
        "director_ok": sum(1 for a in agents if a.get("has_agenda")),
        "director_pending": sum(1 for a in agents if a.get("director_source") == "pending"),
        "surf_ok": sum(a.get("surf_ok", 0) for a in agents),
        "surf_pending": sum(a.get("surf_pending", 0) for a in agents),
        "dm_status": dict(dm_status),
        "dm_pending": len(dm_failed),  # geriye uyum: failed oturum sayısı
        "dm_failed_sessions": len(dm_failed),
        "dm_failed_detail": [
            {k: r.get(k) for k in ("agent_id", "minute", "trigger", "reason", "attempts", "errors")}
            for r in dm_failed[:20]
        ],
        "dm_skipped_pair_cap": dm_pair_cap,
        "dm_unread_eod": dm_unread_eod,
        "findings": findings,
        "budget": sched.budget.snapshot(),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path("/tmp/desp_hub_day_probe"))
    args = ap.parse_args()
    root: Path = args.root
    if root.exists():
        # Temiz başlangıç (yalnız probe kökü)
        import shutil
        shutil.rmtree(root)
    root.mkdir(parents=True)

    out_root = root / "out"
    threads = root / "threads"
    social = root / "social.json"
    world = root / "world.json"
    budget = root / "budget.json"
    report_path = root / "report.json"

    print("=== Hub günü probe başlıyor ===", flush=True)
    print(f"root={root}", flush=True)

    sched = ls.LiveScheduler(
        cast_path=ROOT / "data/fixtures/cast_v1.json",
        out_root=out_root,
        threads_root=threads,
        social_path=social,
        world_path=world,
        budget_path=budget,
        offline=False,
    )
    if sched.client is None:
        print("LLM yok — secrets/llm.env gerekli", file=sys.stderr)
        return 2

    seeded = seed_adversarial(sched)
    print(f"advers seed: {json.dumps(seeded, ensure_ascii=False)[:500]}...", flush=True)

    t0 = time.time()
    print(f"\n--- start_day {DAY1} ---", flush=True)
    r1 = sched.start_day(DAY1)
    print(f"day1 agents: {json.dumps(r1['agents'], ensure_ascii=False)}", flush=True)
    print(f"day1 agendas={len(sched.agendas)} budget_rem={sched.budget.remaining()}", flush=True)

    print(f"\n--- DM run_all {DAY1} ---", flush=True)
    dm1 = sched.engine.run_all() if sched.engine else []
    print(f"dm1 sessions={len(dm1)} status={dict(Counter(r.get('status') for r in dm1))}", flush=True)
    audit1 = audit_day(sched, DAY1, dm1)
    print(f"audit1 findings={audit1['findings']}", flush=True)

    print(f"\n--- start_day {DAY2} (özet + uyku muhasebesi) ---", flush=True)
    r2 = sched.start_day(DAY2)
    print(f"day2 agents: {json.dumps(r2['agents'], ensure_ascii=False)}", flush=True)
    print(f"day2 agendas={len(sched.agendas)} budget_rem={sched.budget.remaining()}", flush=True)

    print(f"\n--- DM run_all {DAY2} ---", flush=True)
    dm2 = sched.engine.run_all() if sched.engine else []
    print(f"dm2 sessions={len(dm2)} status={dict(Counter(r.get('status') for r in dm2))}", flush=True)
    audit2 = audit_day(sched, DAY2, dm2)
    print(f"audit2 findings={audit2['findings']}", flush=True)

    # tick_now retry yolunu da bir kez zorla (pending varsa)
    print("\n--- tick_now retry pass @ minute 600 ---", flush=True)
    from datetime import datetime
    tick: dict | str
    try:
        tick = sched.tick_now(datetime(2026, 12, 11, 10, 0))
        print(f"tick={tick}", flush=True)
    except Exception as exc:
        tick = f"exc:{type(exc).__name__}:{exc}"
        print(f"TICK FAILED: {tick}", flush=True)

    # DM pending ayrıntısı (dosyaya yazılmayan K10 oturumları)
    dm2_pending = [r for r in dm2 if r.get("status") == "pending"]
    (root / "dm2_pending.json").write_text(json.dumps(dm2_pending, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    elapsed = round(time.time() - t0, 1)
    report = {
        "elapsed_s": elapsed,
        "seeded": seeded,
        "day1_start": r1,
        "day2_start": r2,
        "audit_day1": audit1,
        "audit_day2": audit2,
        "dm2_pending": dm2_pending,
        "tick_retry": tick,
        "budget_final": sched.budget.snapshot(),
        "all_findings": audit1["findings"] + audit2["findings"]
        + ([f"tick_now_failed:{tick}"] if isinstance(tick, str) else []),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n======== HUB GÜNÜ RAPOR ========", flush=True)
    print(f"elapsed={elapsed}s", flush=True)
    print(f"day1 director_ok={audit1['director_ok']} pending={audit1['director_pending']} "
          f"surf_ok={audit1['surf_ok']} surf_pending={audit1['surf_pending']} dm={audit1['dm_status']}", flush=True)
    print(f"day2 director_ok={audit2['director_ok']} pending={audit2['director_pending']} "
          f"surf_ok={audit2['surf_ok']} surf_pending={audit2['surf_pending']} dm={audit2['dm_status']}", flush=True)
    print(f"FINDINGS: {report['all_findings']}", flush=True)
    print(f"budget: {report['budget_final']}", flush=True)
    print(f"rapor: {report_path}", flush=True)

    # Kapı: canlı agent'ların ajandası olmalı; director pending olmamalı
    hard_fail = audit1["director_pending"] > 0 or audit2["director_pending"] > 0
    return 1 if hard_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
