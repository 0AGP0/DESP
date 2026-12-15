#!/usr/bin/env python3
"""M6 Director stub (LLM yok): arketip + memory_digest → agenda.json.

Gerçek LLM bu arayüzü değiştirir; çıktı aynı sözleşme + validate_agenda.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _shift(blocks: list[dict], delta: int) -> list[dict]:
    out = []
    for b in blocks:
        # Blok gün sınırını (1440) aşmasın: uyku bloğu gün sonunda sabit kalır (§13.3)
        start = max(0, min(1439, 1440 - int(b["dur_min"]), b["start_min"] + delta))
        out.append({**b, "start_min": start})
    return out


TEMPLATES: dict[str, list[dict]] = {
    "desk_bee": [
        {"start_min": 450, "dur_min": 30, "intent": "uyanma", "ai": "none",
         "atoms": ["kahve"], "interrupt": "soft"},
        {"start_min": 485, "dur_min": 15, "intent": "banyo", "ai": "none",
         "atoms": ["tuvalet", "yika"], "interrupt": "soft"},
        {"start_min": 600, "dur_min": 80, "intent": "work_desk", "ai": "none",
         "atoms": ["ders", "pc_surf", "mail"], "interrupt": "soft"},
        {"start_min": 680, "dur_min": 35, "intent": "meal", "ai": "none",
         "atoms": ["ye_masa"], "interrupt": "soft"},
        {"start_min": 720, "dur_min": 85, "intent": "work_desk", "ai": "surf",
         "atoms": ["pc_surf", "ders", "mail"], "interrupt": "soft"},
        {"start_min": 810, "dur_min": 40, "intent": "break", "ai": "none",
         "atoms": ["kahve", "cam", "kitap"], "interrupt": "soft"},
        {"start_min": 855, "dur_min": 30, "intent": "meal", "ai": "none",
         "atoms": ["ye_masa", "atistir"], "interrupt": "soft"},
        {"start_min": 900, "dur_min": 55, "intent": "leisure", "ai": "chat",
         "atoms": ["tel_chat", "dizi", "muzik"], "interrupt": "soft"},
        {"start_min": 970, "dur_min": 80, "intent": "work_desk", "ai": "surf",
         "atoms": ["pc_surf", "ders"], "interrupt": "soft"},
        {"start_min": 1060, "dur_min": 45, "intent": "wind_down", "ai": "none",
         "atoms": ["kitap", "dinlen", "scroll"], "interrupt": "soft"},
        {"start_min": 1380, "dur_min": 60, "intent": "sleep", "ai": "none",
         "atoms": ["uyu"], "interrupt": "soft"},
    ],
    "night_owl": [
        {"start_min": 580, "dur_min": 15, "intent": "banyo", "ai": "none",
         "atoms": ["tuvalet", "dus"], "interrupt": "soft"},
        {"start_min": 600, "dur_min": 45, "intent": "uyanma", "ai": "none",
         "atoms": ["kestir", "dinlen", "scroll"], "interrupt": "soft"},
        {"start_min": 650, "dur_min": 35, "intent": "meal", "ai": "none",
         "atoms": ["atistir", "ye_masa"], "interrupt": "soft"},
        {"start_min": 690, "dur_min": 75, "intent": "leisure", "ai": "chat",
         "atoms": ["tel_chat", "dizi", "muzik"], "interrupt": "soft"},
        {"start_min": 780, "dur_min": 35, "intent": "meal", "ai": "none",
         "atoms": ["ye_masa"], "interrupt": "soft"},
        {"start_min": 830, "dur_min": 100, "intent": "night_surf", "ai": "surf",
         "atoms": ["pc_surf", "mail", "dizi"], "interrupt": "soft"},
        {"start_min": 950, "dur_min": 50, "intent": "leisure", "ai": "chat",
         "atoms": ["tel_chat", "kitap", "scroll"], "interrupt": "soft"},
        {"start_min": 1010, "dur_min": 85, "intent": "night_surf", "ai": "surf",
         "atoms": ["pc_surf", "dizi"], "interrupt": "soft"},
        {"start_min": 1110, "dur_min": 40, "intent": "wind_down", "ai": "none",
         "atoms": ["yatakta_oku"], "interrupt": "soft"},
        {"start_min": 1410, "dur_min": 30, "intent": "sleep", "ai": "none",
         "atoms": ["uyu"], "interrupt": "soft"},
    ],
    "socialite": [
        {"start_min": 480, "dur_min": 30, "intent": "uyanma", "ai": "none",
         "atoms": ["kahve"], "interrupt": "soft"},
        {"start_min": 515, "dur_min": 15, "intent": "banyo", "ai": "none",
         "atoms": ["tuvalet", "yika"], "interrupt": "soft"},
        {"start_min": 600, "dur_min": 50, "intent": "social_am", "ai": "chat",
         "atoms": ["tel_chat", "scroll", "dinlen"], "interrupt": "soft"},
        {"start_min": 655, "dur_min": 30, "intent": "meal", "ai": "none",
         "atoms": ["ye_masa"], "interrupt": "soft"},
        {"start_min": 690, "dur_min": 70, "intent": "light_work", "ai": "surf",
         "atoms": ["pc_surf", "mail", "ders"], "interrupt": "soft"},
        {"start_min": 770, "dur_min": 55, "intent": "social_pm", "ai": "chat",
         "atoms": ["tel_chat", "dizi", "muzik"], "interrupt": "soft"},
        {"start_min": 840, "dur_min": 30, "intent": "meal", "ai": "none",
         "atoms": ["atistir", "ye_masa"], "interrupt": "soft"},
        {"start_min": 880, "dur_min": 90, "intent": "hangout", "ai": "chat",
         "atoms": ["tel_chat", "dizi", "dinlen", "scroll"], "interrupt": "soft"},
        {"start_min": 990, "dur_min": 50, "intent": "surf", "ai": "surf",
         "atoms": ["pc_surf", "mail"], "interrupt": "soft"},
        {"start_min": 1050, "dur_min": 50, "intent": "social_eve", "ai": "chat",
         "atoms": ["tel_chat", "kitap", "muzik"], "interrupt": "soft"},
        {"start_min": 1410, "dur_min": 30, "intent": "sleep", "ai": "none",
         "atoms": ["uyu"], "interrupt": "soft"},
    ],
}


def apply_digest(blocks: list[dict], digest: str) -> list[dict]:
    """M8 stub: digest anahtar kelimeleri planı kaydırır."""
    d = digest.lower()
    delta = 0
    if "geç yatt" in d or "gec yatt" in d or "late" in d:
        delta += 40
    if "erken" in d:
        delta -= 30
    if "stres" in d or "kira" in d:
        delta -= 10  # biraz daha erken ritim
    if delta:
        blocks = _shift(blocks, delta)
    return blocks


def build(archetype: str, agent_id: str, day: str, digest: str) -> dict:
    if archetype not in TEMPLATES:
        raise SystemExit(f"unknown archetype: {archetype}")
    blocks = [dict(b) for b in TEMPLATES[archetype]]
    blocks = apply_digest(blocks, digest)
    seed = hashlib.sha256(f"{agent_id}|{day}|{digest}".encode()).hexdigest()[:12]
    return {
        "day": day,
        "agent_id": agent_id,
        "seed": seed,
        "memory_digest": digest.strip()[:500],
        "blocks": blocks,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archetype", required=True, choices=sorted(TEMPLATES))
    ap.add_argument("--agent-id", default="desp-fixture")
    ap.add_argument("--day", default=date.today().isoformat())
    ap.add_argument(
        "--digest",
        default="",
        help="M8 memory digest metni (veya --digest-file)",
    )
    ap.add_argument("--digest-file", type=Path)
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()

    digest = args.digest
    if args.digest_file:
        digest = args.digest_file.read_text(encoding="utf-8")

    agenda = build(args.archetype, args.agent_id, args.day, digest)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    # schema additionalProperties false — strip digest before validate? 
    # Keep digest out of wire schema file used for validate:
    wire = {k: agenda[k] for k in ("day", "agent_id", "seed", "blocks")}
    args.out.write_text(json.dumps(wire, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    meta = args.out.with_suffix(".meta.json")
    meta.write_text(
        json.dumps(
            {"memory_digest": agenda.get("memory_digest", ""), "archetype": args.archetype},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"wrote {args.out} blocks={len(wire['blocks'])} seed={wire['seed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
