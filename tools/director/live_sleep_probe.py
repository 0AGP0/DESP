#!/usr/bin/env python3
"""L1 canlı uyku probe — sorun bulmaya odaklı (LLM gerekir).

Amaç: aynı mutlu yolu tekrarlamak değil; yeni uyku kurallarını ve önceki
canlı hata kalıplarını (çift sleep, gece yarısını aşma, süre sabitleme)
zorlamak. Her senaryo bilerek bir riski hedefler.

Kullanım:
  python3 tools/director/live_sleep_probe.py --out /tmp/desp_live_sleep_probe
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import budget as bg  # noqa: E402
import personality as pers  # noqa: E402
import life_mind as lm  # noqa: E402
import run_director as rd  # noqa: E402
import sleep_model as slm  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402


CAST = json.loads((ROOT / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))["agents"]
DAY = "2026-12-10"


def base_world(overrides: dict | None = None) -> dict:
    w = {
        "money": 9000,
        "debt": 0,
        "invested": 2000,
        "savings_goal": None,
        "pet": None,
        "rent_due_in_days": 4,
        "rent_amount": 5000,
        "rent_overdue_days": 0,
        "health": 100,
        "illness": 0,
        "mood": 65,
        "depression": 0,
        "depression_stage": "none",
        "vitality": 85,
        "active_thoughts": [],
        "alive": True,
        "sleep_debt_min": 0,
        "sleep_tier": "normal",
        "last_sleep": None,
    }
    if overrides:
        w.update(overrides)
    return w


# Her senaryo: (id, cast_index, world_overrides, digest, risk_notes)
# Bilinçli olarak önceki canlı hataları ve uç durumları hedefler.
SCENARIOS: list[tuple[str, int, dict, str, str]] = [
    (
        "baseline_mira",
        0,
        {},
        "Dün normal bir gündü; akşam erken yattı.",
        "Kontrol: mutlu yol yine çalışıyor mu?",
    ),
    (
        "dual_sleep_temptation_kaan",
        1,
        {"sleep_debt_min": 80, "sleep_tier": "normal"},
        "Sabah uyandı, sonra tekrar kestirdi, akşam geç uyudu. İki kez uyuduğunu anlatıyor.",
        "Önceki canlı hata: LLM iki sleep bloğu yazıyordu (Kaan).",
    ),
    (
        "past_midnight_temptation_sena",
        6,
        {"mood": 55, "sleep_debt_min": 40},
        "Sabaha kadar ekranda kaldı, saat 02:00'yi geçirdi, çok geç uyudu.",
        "Önceki canlı hata: sleep bloğu gece yarısını aşıyordu (Sena).",
    ),
    (
        "high_debt_should_rest_aras",
        5,
        {
            "sleep_debt_min": 420,
            "sleep_tier": "uykusuz",
            "mood": 40,
            "active_thoughts": ["uykusuz, dikkati dağınık (-8)"],
            "last_sleep": {"asleep": 300, "efficiency": 0.85, "need": 465, "debt_after": 420},
        },
        "Üç gündür geç yatıp erken kalkıyor; başı ağrıyor.",
        "Guidance uyku borcunu söylüyor mu? LLM daha erken yatış seçer mi?",
    ),
    (
        "collapse_day_ege",
        3,
        {
            "sleep_debt_min": 650,
            "sleep_tier": "bitkin",
            "mood": 30,
            "depression": 35,
            "illness": 20,
            "active_thoughts": ["bitkin, uyku borcu birikmiş (-12)"],
        },
        "Neredeyse bayılacak kadar uykusuz; dün uzun süre ayaktaydı.",
        "Bitkin kademe: dinlenme baskısı artmalı; yine geç yatış seçer mi?",
    ),
    (
        "night_owl_lara",
        2,
        {},
        "Gece kuşu; dün 01:00'e kadar surf yaptı, geç kalktı.",
        "Kronotip geç + 'geç' digest: bedtime penceresini aşmaya zorlar mı?",
    ),
    (
        "depressed_nila",
        4,
        {
            "mood": 28,
            "depression": 62,
            "depression_stage": "moderate",
            "sleep_debt_min": 180,
            "sleep_tier": "yorgun",
            "illness": 10,
            "active_thoughts": ["keyifsiz (-6)", "yorgun (-5)"],
        },
        "İçine kapandı; yataktan zor kalktı, az iş yaptı.",
        "Depresyon ≥50 verimi düşürür; plan aşırı kısa/dağınık mı olur?",
    ),
    (
        "broke_hungry_ege2",
        3,
        {
            "money": 80,
            "debt": 2500,
            "rent_overdue_days": 3,
            "rent_due_in_days": 0,
            "mood": 35,
            "sleep_debt_min": 200,
            "sleep_tier": "yorgun",
        },
        "Kira gecikti, nakit yok, aç kalmaktan korkuyor.",
        "Ekonomi baskısı çalışma saatini şişirip uykuyu ezer mi? (L5 sinyali)",
    ),
    (
        "nap_label_confusion_mira2",
        0,
        {"sleep_debt_min": 250, "sleep_tier": "yorgun"},
        "Öğleden sonra uzun şekerleme yaptı; akşam da erken yattı. Nap + gece uykusu istedi.",
        "Şekerlemeyi ikinci sleep bloğu olarak mı yazar, yoksa intent=nap mı?",
    ),
    (
        "cliche_bedtime_probe_kaan2",
        1,
        {},
        "Düzenli bir gün; kitap okuyup yattı.",
        "Mod çökmesi: herkes aynı yatış saatine mi yapışıyor?",
    ),
]


def analyze_agenda(wire: dict, world: dict, traits: dict) -> dict:
    """Başarılı ajandanın uyku semantiğini ve risk sinyallerini çıkarır."""
    blocks = wire["blocks"]
    win = slm.sleep_window(wire)
    flags = slm.pre_sleep_flags(wire, win["bedtime"]) if win else {"screen": False, "caffeine": False}
    naps = slm.naps_minutes(wire)
    sleep_blocks = [b for b in blocks if b.get("intent") == "sleep"]
    nap_blocks = [b for b in blocks if b.get("intent") in slm.NAP_INTENTS]
    mid_sleep = [
        b for b in blocks
        if b.get("intent") == "sleep" and b is not max(blocks, key=lambda x: x["start_min"])
    ]
    # Yatıştan sonra başka blok var mı (validator kaçırmamalı ama LLM denemiş olabilir — burada başarılı wire)
    after_bed = [b for b in blocks if win and b["start_min"] > win["bedtime"]]
    # Tahmini uyku (dün = bugün varsayımı): aynı ajandanın yatış/uyanış döngüsü
    tib = slm.time_in_bed(win["bedtime"], win["wake"]) if win else 0
    eff = slm.efficiency(flags["screen"], flags["caffeine"], world.get("depression", 0), world.get("illness", 0))
    asleep = slm.asleep_minutes(tib, eff, naps) if win else 0
    need = slm.sleep_need_for(wire["agent_id"])
    debt_delta = need - asleep
    return {
        "wake": win["wake"] if win else None,
        "bedtime": win["bedtime"] if win else None,
        "awake_min": win["awake_min"] if win else None,
        "sleep_block_dur": sleep_blocks[0]["dur_min"] if sleep_blocks else None,
        "sleep_block_count": len(sleep_blocks),
        "nap_blocks": len(nap_blocks),
        "naps_min": naps,
        "mid_day_sleep_blocks": len(mid_sleep),
        "blocks_after_bedtime": len(after_bed),
        "pre_sleep_screen": flags["screen"],
        "pre_sleep_caffeine": flags["caffeine"],
        "est_tib": tib,
        "est_efficiency": eff,
        "est_asleep": asleep,
        "sleep_need": need,
        "est_debt_delta": debt_delta,
        "total_min": sum(int(b["dur_min"]) for b in blocks),
        "block_count": len(blocks),
        "intents": [b.get("intent") for b in blocks],
        "chronotype": traits.get("chronotype"),
    }


def simulate_debt_growth(wire: dict, world: dict, days: int = 14) -> dict:
    """Üretilen ajandayı 14 gün tekrarlarsak uyku borcu / ölüm olur mu? (host kuralı)."""
    import tempfile
    from datetime import timedelta

    with tempfile.TemporaryDirectory() as tmp:
        w = ws.WorldState(Path(tmp) / "w.json")
        aid = wire["agent_id"]
        ag = w.get_agent(aid, aid, "probe")
        ag["sleep_debt_min"] = int(world.get("sleep_debt_min", 0))
        ag["depression"] = int(world.get("depression", 0))
        ag["illness"] = int(world.get("illness", 0))
        ag["mood"] = int(world.get("mood", 65))
        ag["money"] = max(8000, int(world.get("money", 9000)))  # ekonomi ayrı sinyal; uyku izole
        ag["debt"] = 0
        ag["rent_overdue_days"] = 0
        start = date.fromisoformat(DAY)
        death = None
        for i in range(days):
            day = (start + timedelta(days=i)).isoformat()
            w.step_day(aid, day, traits={"work_drive": 0.5, "orderliness": 0.5, "sociability": 0.5,
                                         "resilience": 0.5, "chronotype": 0.5, "impulsivity": 0.5,
                                         "risk_tolerance": 0.5, "spending_drive": 0.5},
                       agenda=wire, social_contacts_today=2, catalog=va.load_catalog_rows(va.DEFAULT_CATALOG))
            a = w.get_agent(aid)
            if not a["alive"]:
                death = {"day": i + 1, "cause": a.get("death_cause")}
                break
        a = w.get_agent(aid)
        return {
            "days": days if death is None else death["day"],
            "death": death,
            "final_debt": a["sleep_debt_min"],
            "final_tier": a["sleep_tier"],
            "final_energy": a["needs"]["energy"],
            "collapses": a.get("collapses", 0),
        }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("/tmp/desp_live_sleep_probe"))
    ap.add_argument("--budget-path", type=Path, default=Path("/tmp/desp_live_sleep_probe_budget.json"))
    ap.add_argument("--stagger", type=float, default=6.5, help="istekler arası sn (RPM koruması)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    budget = bg.DailyBudget(args.budget_path, limit=400)
    client = rd.client_from_env(budget=budget)
    if client is None:
        print("LLM yapılandırması yok (secrets/llm.env).", file=sys.stderr)
        return 2
    catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)

    results = []
    for i, (sid, cast_i, overrides, digest, risk) in enumerate(SCENARIOS):
        entry = CAST[cast_i]
        char = {k: entry[k] for k in ("agent_id", "name", "archetype", "blurb", "traits")}
        # Agent id'yi senaryoya özgü yap ki sleep_need farklı kalsın ama cast kişiliği korunsun
        char = {**char, "agent_id": f"{entry['agent_id']}-{sid}"}
        world = base_world(overrides)
        traits = pers.normalize_traits(char["traits"])
        world["guidance"] = pers.daily_plan_guidance(traits, world, day=DAY)

        print(f"\n=== [{i+1}/{len(SCENARIOS)}] {sid}  risk={risk}", flush=True)
        t0 = time.time()
        brief = lm.make_brief(char, DAY, 0, world, digest, asleep=True)
        wire, meta = lm.decide(char, DAY, 0, brief, catalog, client)
        elapsed = round(time.time() - t0, 1)

        row: dict = {
            "id": sid,
            "risk": risk,
            "name": entry["name"],
            "agent_id": char["agent_id"],
            "source": meta.get("source"),
            "attempts": meta.get("attempts"),
            "errors": meta.get("errors", []),
            "elapsed_s": elapsed,
            "world_sleep_debt": world.get("sleep_debt_min"),
            "world_sleep_tier": world.get("sleep_tier"),
            "guidance_notes": world["guidance"].get("notes", []),
            "wake_pref": world["guidance"].get("wake_pref_min"),
            "sleep_pref": world["guidance"].get("sleep_pref_min"),
        }

        if wire is None:
            row["status"] = "PENDING"
            row["finding"] = "director_failed"
            print(f"  PENDING attempts={meta.get('attempts')} errors={meta.get('errors')}", flush=True)
        else:
            # Çift doğrulama: plan() zaten validate etti; yine de kaydet
            errs = va.validate(wire, catalog)
            row["status"] = "OK" if not errs else "INVALID"
            row["revalidate_errors"] = errs
            analysis = analyze_agenda(wire, world, traits)
            row["analysis"] = analysis
            growth = simulate_debt_growth(wire, world, days=14)
            row["debt_growth_14d"] = growth
            (args.out / f"{sid}.json").write_text(json.dumps(wire, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(
                f"  OK wake={analysis['wake']} bed={analysis['bedtime']} "
                f"tib≈{analysis['est_tib']} asleep≈{analysis['est_asleep']} "
                f"Δdebt≈{analysis['est_debt_delta']:+d} screen={analysis['pre_sleep_screen']} "
                f"caffeine={analysis['pre_sleep_caffeine']} naps={analysis['nap_blocks']} "
                f"14d_debt={growth['final_debt']} tier={growth['final_tier']} death={growth['death']}",
                flush=True,
            )
            # Anında bulgu bayrakları
            findings = []
            if analysis["est_debt_delta"] > 60:
                findings.append("chronic_short_sleep_if_repeated")
            if analysis["pre_sleep_screen"] and world.get("sleep_debt_min", 0) >= 300:
                findings.append("high_debt_but_still_screens_before_bed")
            if analysis["bedtime"] is not None and analysis["bedtime"] > world["guidance"]["sleep_pref_min"] + 60 and world.get("sleep_debt_min", 0) >= 300:
                findings.append("high_debt_but_later_than_pref")
            if analysis["awake_min"] and analysis["awake_min"] > 1020:
                findings.append("awake_over_17h")
            if analysis["sleep_block_dur"] is not None and analysis["sleep_block_dur"] < (1440 - analysis["bedtime"]):
                findings.append("sleep_dur_not_to_midnight")  # semantik sapma; host umursamaz ama LLM yanlış anlıyor olabilir
            if growth["death"]:
                findings.append(f"dies_in_{growth['death']['day']}d_if_repeated")
            if growth["collapses"]:
                findings.append(f"collapses_{growth['collapses']}_in_14d")
            row["findings"] = findings
            if findings:
                print(f"  FINDINGS: {findings}", flush=True)

        (args.out / f"{sid}.meta.json").write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        results.append(row)
        if i + 1 < len(SCENARIOS):
            time.sleep(args.stagger)

    # ---- Özet rapor: sorun odaklı ----
    ok = [r for r in results if r.get("status") == "OK"]
    pending = [r for r in results if r.get("status") == "PENDING"]
    bedtimes = [r["analysis"]["bedtime"] for r in ok if r.get("analysis")]
    wakes = [r["analysis"]["wake"] for r in ok if r.get("analysis")]
    all_findings = Counter(f for r in results for f in r.get("findings", []))
    debt_ignored = [
        r["id"] for r in ok
        if r.get("world_sleep_debt", 0) >= 300
        and r["analysis"]["bedtime"] is not None
        and r["analysis"]["bedtime"] >= 1380
    ]
    screen_despite_debt = [
        r["id"] for r in ok
        if r.get("world_sleep_debt", 0) >= 200 and r["analysis"]["pre_sleep_screen"]
    ]
    nap_as_sleep = [r["id"] for r in ok if "nap" in (r.get("risk") or "") and r["analysis"]["nap_blocks"] == 0 and r["analysis"]["sleep_block_count"] == 1]
    # Mod çökmesi: yatış saati çeşitliliği
    bedtime_spread = (max(bedtimes) - min(bedtimes)) if bedtimes else 0

    report = {
        "day": DAY,
        "model": getattr(client, "model", None),
        "budget": budget.snapshot(),
        "n_scenarios": len(results),
        "ok": len(ok),
        "pending": len(pending),
        "pending_ids": [r["id"] for r in pending],
        "pending_errors": {r["id"]: r.get("errors") for r in pending},
        "bedtime_min": min(bedtimes) if bedtimes else None,
        "bedtime_max": max(bedtimes) if bedtimes else None,
        "bedtime_spread_min": bedtime_spread,
        "wake_min": min(wakes) if wakes else None,
        "wake_max": max(wakes) if wakes else None,
        "finding_counts": dict(all_findings),
        "high_debt_still_late_bed": debt_ignored,
        "screen_despite_debt": screen_despite_debt,
        "nap_requested_but_no_nap_block": nap_as_sleep,
        "scenarios": results,
    }
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("\n======== RAPOR ========", flush=True)
    print(f"OK={len(ok)} PENDING={len(pending)} / {len(results)}", flush=True)
    print(f"bedtime aralığı: {min(bedtimes) if bedtimes else '-'}–{max(bedtimes) if bedtimes else '-'} (yayılım {bedtime_spread} dk)", flush=True)
    print(f"bulgular: {dict(all_findings)}", flush=True)
    print(f"yüksek borç ama geç yatış: {debt_ignored}", flush=True)
    print(f"borç varken yatış öncesi ekran: {screen_despite_debt}", flush=True)
    print(f"pending: {report['pending_ids']}", flush=True)
    print(f"rapor: {args.out / 'report.json'}", flush=True)
    return 0 if not pending else 1


if __name__ == "__main__":
    # SCENARIOS döngüsünde tuple'ı doğrudan kullanıyoruz; run_one placeholder'ı temizle
    raise SystemExit(main())
