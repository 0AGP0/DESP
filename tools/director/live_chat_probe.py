#!/usr/bin/env python3
"""Yazışma provası: ayrı bir dünyada birkaç karakter birkaç gün yaşar ve yazışır.

Gerçek zamanlayıcı çalışır. İstek tasarrufu için yalnız doğum, iş, amaç, gün kararı,
yazışma ve gün özeti modele gider. Canlı dünyaya dokunmaz.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "hub"))
sys.path.insert(0, str(HERE))

import live_scheduler as ls  # noqa: E402
import llm_resilience as lr  # noqa: E402
import messaging as msg  # noqa: E402
import ownership as own  # noqa: E402
import run_director as rd  # noqa: E402

NAMES = ("Ayşe", "Emre", "Selin", "Mert", "Elif", "Can")
ALLOWED = {"birth", "career", "goal", "director", "dm", "summary"}


class ProbeClient:
    def __init__(self, inner, log: Path, max_calls: int):
        self.inner, self.log, self.max_calls = inner, log, max_calls
        self.calls: Counter = Counter()
        self.clock = ""

    def complete(self, system: str, user: str, category: str = "general") -> str:
        if category not in ALLOWED or sum(self.calls.values()) >= self.max_calls:
            raise lr.PriorityDeferredError(f"probe:{category}")
        self.calls[category] += 1
        out = self.inner.complete(system, user, category=category)
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"at": self.clock, "cat": category, "user": user, "out": out}, ensure_ascii=False) + "\n")
        print(f"[{self.clock}] {category} #{sum(self.calls.values())}", flush=True)
        return out


def relations(sched) -> list[dict]:
    cast = sched.living_cast()
    rows = []
    for a in cast:
        for b in cast:
            if a is b or not sched.social.has_sides(a["agent_id"], b["agent_id"]):
                continue
            side = sched.social.side_of(a["agent_id"], b["agent_id"])
            side["feeling"] = sched.social.get_bond_note(a["agent_id"], b["agent_id"], include_meta=False)
            rows.append({"who": a["name"], "about": b["name"], **side})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Ayrı dünyada yazışma provası")
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--day", default="2027-01-04")
    ap.add_argument("--days", type=int, default=2)
    ap.add_argument("--people", type=int, default=3)
    ap.add_argument("--start-hour", type=int, default=9)
    ap.add_argument("--step-min", type=int, default=20)
    ap.add_argument("--looks", type=int, default=8, help="kişi başı günlük bakış tavanı")
    ap.add_argument("--max-calls", type=int, default=110)
    args = ap.parse_args()

    root = args.root.expanduser().resolve()
    live = (ROOT / "state").resolve()
    if root in (ROOT.resolve(), live, Path("/")) or live in root.parents:
        print("Prova kökü canlı state olamaz.", file=sys.stderr)
        return 2
    root.mkdir(parents=True, exist_ok=True)
    inner = rd.client_from_env()
    if inner is None:
        print("LLM yapılandırması yok.", file=sys.stderr)
        return 2
    client = ProbeClient(inner, root / "calls.jsonl", args.max_calls)
    msg.LOOKS_RANGE = (min(args.looks, 8), args.looks)
    sched = ls.LiveScheduler(data_root=root, offline=False, client=client, budget_limit=400)
    inner.budget = sched.budget

    slots = [r for r in sched.cast if not own.is_living(r)]
    have = len(sched.living_cast())  # aynı kökte kaldığı yerden sürer
    for row, name in zip(slots, NAMES[have: args.people]):
        err, _ = sched.claim(str(row.get("claim_token") or ""), name)
        if err:
            print(f"{name}: {err}", flush=True)
    sched.retry_pending_births()

    report: dict = {"people": [{k: c.get(k) for k in ("agent_id", "name", "age", "portrait", "manner", "passions")}
                               for c in sched.living_cast()], "days": []}
    first = datetime.fromisoformat(f"{args.day}T00:00:00")
    for d in range(args.days):
        base = first + timedelta(days=d)
        t = base + timedelta(hours=args.start_hour if d == 0 else 0, minutes=5)
        while t < base + timedelta(days=1):
            client.clock = t.strftime("%m-%d %H:%M")
            sched.tick_now(t)
            t += timedelta(minutes=args.step_min)
        eng = sched.engine
        recs = list(eng.records) if eng else []
        report["days"].append({
            "day": base.date().isoformat(),
            "phone": {c["name"]: (sched.today_agenda(c["agent_id"]) or {}).get("phone") for c in sched.living_cast()},
            "status": dict(Counter(f"{r['trigger']}:{r['status']}" for r in recs)),
            "errors": [r["errors"] for r in recs if r.get("errors")],
            "relations": relations(sched),
        })
        names = {c["agent_id"]: c["name"] for c in sched.living_cast()}
        report["messages"] = [
            f"{m['day']} {m['minute'] // 60:02d}:{m['minute'] % 60:02d} {names.get(m['author'])} → {names.get(m['to'])}: {m['text']}"
            for m in sorted(msg.load_all_messages(sched.threads_root), key=lambda m: (m["day"], m["minute"]))
        ]
        report["calls"] = dict(client.calls)
        (root / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"gün bitti {base.date()} mesaj={len(report['messages'])}", flush=True)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
