#!/usr/bin/env python3
"""Ayrı dünyada 7 hayat bir gün. Canlı state ve Haldun/Refik yok."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = ROOT / "hub"
DIRECTOR = ROOT / "tools" / "director"
sys.path.insert(0, str(HUB))
sys.path.insert(0, str(DIRECTOR))

import live_scheduler as ls  # noqa: E402
import ownership as own  # noqa: E402
import run_director as rd  # noqa: E402

PROVA_NAMES = ("Ayşe", "Deniz", "Emre", "Selin", "Mert", "Elif", "Can")
FORBIDDEN_NAMES = ("haldun", "refik")
LIVE_STATE = (ROOT / "state").resolve()


def assert_isolated_root(root: Path | str | None) -> Path:
    raw = "" if root is None else str(root).strip()
    if not raw:
        raise ValueError("prova kökü boş olamaz")
    path = Path(raw).expanduser().resolve()
    if path == ROOT.resolve() or path == LIVE_STATE or LIVE_STATE in path.parents:
        raise ValueError("prova kökü canlı state olamaz")
    if path == Path("/"):
        raise ValueError("prova kökü geçersiz")
    return path


def _claim_seven(sched: ls.LiveScheduler) -> None:
    slots = [row for row in sched.cast if not own.is_living(row)]
    if len(sched.cast) != 7:
        raise RuntimeError(f"7 yuva beklenirdi, {len(sched.cast)} var")
    for row, name in zip(sched.cast, PROVA_NAMES):
        key = own.normalize_login_key(name)
        if any(bad in key for bad in FORBIDDEN_NAMES):
            raise RuntimeError("prova ismi yasak")
        token = str(row.get("claim_token") or "")
        err, _out = sched.claim(token, name)
        if err not in (None, "already_claimed", "identity_pending"):
            raise RuntimeError(f"isim yazılamadı {row.get('agent_id')}: {err}")
    for _ in range(4):
        if sched.retry_pending_births() == 0 and all(
            own.is_living(c) for c in sched.cast
        ):
            break


def _life_row(sched: ls.LiveScheduler, row: dict, day: str) -> dict:
    aid = row["agent_id"]
    agenda = sched.today_agenda(aid)
    pending = agenda is None
    minute = int(sched.current_minute or 0)
    doing = sched.resolve_now_doing(aid, minute) or {}
    if not doing:
        ag = sched.world.get_agent(aid)
        doing = {"intent": "idle", "room": ag.get("current_room") or "Salon"}
    blocks = list((agenda or {}).get("blocks") or [])
    last = blocks[-1] if blocks else {}
    last_end = int(last.get("start_min") or 0) + int(last.get("dur_min") or 0)
    return {
        "agent_id": aid,
        "name": row.get("name") or "",
        "has_agenda": bool(blocks),
        "pending": pending,
        "blocks": len(blocks),
        "last_end_min": last_end,
        "now": doing.get("intent") or "",
        "room": doing.get("room") or "",
        "day": day,
    }


def run_seven_day(
    root: Path,
    *,
    client,
    day: str,
    step_min: int = 15,
) -> dict:
    root = assert_isolated_root(root)
    root.mkdir(parents=True, exist_ok=True)
    sched = ls.LiveScheduler(
        data_root=root,
        offline=client is None,
        client=client,
        budget_limit=400,
    )
    if client is not None and getattr(client, "budget", None) is None:
        client.budget = sched.budget
    names_blob = " ".join(str(c.get("name") or "") for c in sched.cast)
    if "Haldun" in names_blob or "Refik" in names_blob:
        raise RuntimeError("prova dünyasında Haldun/Refik var")
    _claim_seven(sched)
    start = datetime.fromisoformat(f"{day}T00:05:00")
    end = datetime.fromisoformat(f"{day}T23:50:00")
    t = start
    while t <= end:
        sched.tick_now(t)
        t += timedelta(minutes=max(1, int(step_min)))
    living = [c for c in sched.cast if own.is_living(c)]
    cal = sched.world._calendar() if hasattr(sched.world, "_calendar") else {}
    bulletin = cal.get("daily_bulletin") if isinstance(cal, dict) else None
    news_state = "yok"
    headline = ""
    if isinstance(bulletin, dict):
        if bulletin.get("news_pending") or bulletin.get("pending") or bulletin.get("status") == "pending":
            news_state = "bekliyor"
        elif bulletin.get("headline"):
            news_state = "var"
            headline = str(bulletin.get("headline") or "")
    report = {
        "root": str(root),
        "day": day,
        "living": len(living),
        "names": [str(c.get("name") or "") for c in living],
        "lives": [_life_row(sched, c, day) for c in living],
        "news": news_state,
        "headline": headline,
        "budget": sched.budget.snapshot(),
    }
    (root / "prova-rapor.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Ayrı dünyada 7 hayat bir gün")
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--day", default=datetime.now().date().isoformat())
    ap.add_argument("--step-min", type=int, default=15)
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    client = None if args.offline else rd.client_from_env()
    if not args.offline and client is None:
        print("LLM yapılandırması yok.", file=sys.stderr)
        return 2
    report = run_seven_day(
        args.root, client=client, day=args.day, step_min=args.step_min,
    )
    print(json.dumps({
        "living": report["living"],
        "names": report["names"],
        "news": report["news"],
        "headline": report["headline"],
        "budget": (report.get("budget") or {}).get("requests"),
        "lives": [
            {
                "name": row["name"],
                "blocks": row["blocks"],
                "now": row["now"],
                "room": row["room"],
                "pending": row["pending"],
            }
            for row in report["lives"]
        ],
    }, ensure_ascii=False, indent=2))
    return 0 if report["living"] == 7 else 1


if __name__ == "__main__":
    raise SystemExit(main())
