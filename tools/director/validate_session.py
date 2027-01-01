#!/usr/bin/env python3
"""M7 validator: session pack ↔ schema kuralları."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


# K4: yalnız online. "mekanik" false positive yok (mekan(?!ik)); "görüşelim" yasak.
IRL_DENY = re.compile(
    r"(?:^|[^a-zçğıöşüA-ZÇĞİÖŞÜ])"
    r"(?:buluş(?:alım|ma)?|randevu|kahveye|kahvede|kahve\s+içelim|"
    r"kafeye|kafede|kafe\s+|"
    r"mekan(?!ik)|yarın\s+kahve|yarın\s+kafe|"
    r"gel(?:ir)?\s+misin|gelsene|evine\s+gel|evime\s+gel|sana\s+gel(?:eyim|irim)|yanıma\s+gel|"
    r"bara\s+gel|dışarı\s+çık(?:alım|sak)|yüz\s+yüze|görüşelim|oturalım\s+mı|"
    r"sinemaya|restoran|yürüyüşe\s+çık|(?<![a-z])kafe)"
    r"(?![a-zçğıöşüA-ZÇĞİÖŞÜ])",
    re.IGNORECASE,
)


def _texts(pack: dict) -> list[str]:
    out = [str(pack.get("hud_line", ""))]
    out += [str(x) for x in pack.get("surf_lines", []) or []]
    out += [str(t.get("text", "")) for t in pack.get("chat_turns", []) or [] if isinstance(t, dict)]
    return out


def _validate_surf(pack: dict) -> list[str]:
    """Gezinme: konu, başlık ve uzunluk serbest. Okunur metin ve sert güvenlik sınırı aranır."""
    import content_tone

    errs: list[str] = []
    hud = pack["hud_line"]
    if not isinstance(hud, str):
        errs.append("hud_line")
    day = pack.get("day")
    if day is not None and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(day)):
        errs.append("day")
    sl = pack.get("surf_lines", [])
    if not isinstance(sl, list):
        return errs + ["surf_lines"]
    if not any(str(x or "").strip() for x in sl) and not str(hud or "").strip():
        errs.append("surf_lines:empty")
    if any(content_tone.refuses_surf_content(t) for t in _texts(pack)):
        errs.append("unsafe_content")
    return errs


def validate(pack: dict) -> list[str]:
    errs: list[str] = []
    for k in ("kind", "hud_line", "agent_id"):
        if k not in pack:
            errs.append(f"missing:{k}")
    if errs:
        return errs
    if pack["kind"] == "surf":
        return _validate_surf(pack)

    if pack["kind"] not in ("surf", "chat"):
        errs.append("kind")
    hud = pack["hud_line"]
    if not isinstance(hud, str) or not (1 <= len(hud) <= 40):
        errs.append("hud_line:len")
    if "|" in hud:
        errs.append("hud_line:pipe_forbidden")

    with_ = pack.get("chat_with")
    if pack["kind"] == "chat":
        if not with_ or not isinstance(with_, str) or len(with_) > 20:
            errs.append("chat_with:required")
    if with_ is not None and with_ != "" and (
        not isinstance(with_, str) or len(with_) > 20 or " " in with_
    ):
        errs.append("chat_with:token")

    day = pack.get("day")
    if day is not None and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(day)):
        errs.append("day")

    sl = pack.get("surf_lines", [])
    if not isinstance(sl, list) or len(sl) > 8:
        errs.append("surf_lines")
    ct = pack.get("chat_turns", [])
    if not isinstance(ct, list) or len(ct) > 10:
        errs.append("chat_turns")
    for i, t in enumerate(ct):
        if not isinstance(t, dict) or t.get("role") not in ("self", "other"):
            errs.append(f"chat_turns[{i}]:role")
        if not isinstance(t.get("text"), str) or len(t["text"]) > 120:
            errs.append(f"chat_turns[{i}]:text")

    if pack["kind"] == "surf" and not sl:
        errs.append("surf_lines:empty")
    if pack["kind"] == "chat" and not ct:
        errs.append("chat_turns:empty")

    for t in _texts(pack):
        m = IRL_DENY.search(t)
        if m:
            errs.append(f"irl_denied:{m.group(0)}")
            break

    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("session", type=Path)
    args = ap.parse_args()
    pack = json.loads(args.session.read_text(encoding="utf-8"))
    errs = validate(pack)
    if errs:
        for e in errs:
            print(e, file=sys.stderr)
        print(f"INVALID ({len(errs)})", file=sys.stderr)
        return 1
    print(f"OK kind={pack['kind']} hud={pack['hud_line']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
