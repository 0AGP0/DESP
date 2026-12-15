#!/usr/bin/env python3
"""M7 Session Writer stub — içerik WEB için; IRL buluşma yasak (K4)."""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path


def build_chat(agent_id: str, day: str, peer_id: str, intent: str) -> dict:
    # Yalnızca online yazışma — fiziki buluşma / mekan teklifi yok
    turns = [
        {"role": "other", "text": "bugun nasil geciyor?"},
        {"role": "self", "text": "masadayim, biraz yogunum."},
        {"role": "other", "text": "ben de scroll dayim :/"},
        {"role": "self", "text": "dm den devam edelim."},
    ]
    return {
        "agent_id": agent_id,
        "day": day,
        "intent": intent,
        "kind": "chat",
        "chat_with": peer_id,
        "hud_line": "dm: nasil geciyor?",
        "surf_lines": [],
        "chat_turns": turns,
    }


def build_surf(agent_id: str, day: str, intent: str) -> dict:
    lines = [
        "forum: esp32 power tips",
        "feed: desk setup photos",
        "video: lo-fi 1h",
        "shop tab: usb hub",
    ]
    return {
        "agent_id": agent_id,
        "day": day,
        "intent": intent,
        "kind": "surf",
        "chat_with": None,
        "hud_line": "forum: esp32 tips",
        "surf_lines": lines,
        "chat_turns": [],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kind", choices=("chat", "surf"), required=True)
    ap.add_argument("--agent-id", default="desp-fixture")
    ap.add_argument("--day", default=date.today().isoformat())
    ap.add_argument(
        "--peer",
        default="desp-peer",
        help="Online muhatap agent_id (IRL isim/mekan degil)",
    )
    ap.add_argument("--intent", default="")
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()

    if args.kind == "chat":
        pack = build_chat(
            args.agent_id, args.day, args.peer, args.intent or "social_am"
        )
    else:
        pack = build_surf(args.agent_id, args.day, args.intent or "surf")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {args.out} kind={pack['kind']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
