#!/usr/bin/env python3
"""LibreSprite .ase -> include/anim_clips.h (20x24, 1-bit packed)."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASE_DIR = ROOT / "docs" / "anim-preview"
OUT = ROOT / "include" / "anim_clips.h"

CLIPS = [
    ("idle", "Idle"),
    ("walk", "Walk"),
    ("dinlen", "Dinlen"),
    ("telefon", "Telefon"),
    ("kitap", "Kitap"),
    ("goz", "Goz"),
    ("cizim", "Cizim"),
    ("ye-masa", "YeMasa"),
    ("atistir", "Atistir"),
    ("uyu", "Uyu"),
    ("tuvalet", "Tuvalet"),
    ("yika", "Yika"),
    ("dis", "Dis"),
    ("cilt", "Cilt"),
    ("tirnak", "Tirnak"),
    ("lavabo-sil", "LavaboSil"),
    ("look", "Look"),
    ("exercise", "Exercise"),
    ("giyin", "Giyin"),
    ("dolap", "Dolap"),
    ("kahve", "Kahve"),
    ("silme", "Silme"),
    ("lamba", "Lamba"),
    ("kapi", "Kapi"),
    ("teslimat", "Teslimat"),
    ("disari", "Disari"),
    ("dans", "Dans"),
    ("yoga", "Yoga"),
    ("enstruman", "Enstruman"),
    ("olum", "Olum"),
    ("endl", "Endl"),
]

# Oda 50 ms kare. ASE önizleme hızlı, eski /12 oturma dört karede ağır kaldı.
PLAYBACK_TICKS = {
    "Idle": 3,
    "Walk": 2,
    "Dinlen": 6,
    "Telefon": 6,
    "Kitap": 6,
    "Goz": 6,
    "Cizim": 6,
    "YeMasa": 6,
    "Atistir": 6,
    "Uyu": 7,
    "Tuvalet": 6,
    "Yika": 3,
    "Dis": 3,
    "Cilt": 3,
    "Tirnak": 3,
    "LavaboSil": 3,
    "Look": 5,
    "Exercise": 3,
    "Giyin": 3,
    "Dolap": 3,
    "Kahve": 3,
    "Silme": 3,
    "Lamba": 3,
    "Kapi": 3,
    "Teslimat": 3,
    "Disari": 3,
    "Dans": 4,
    "Yoga": 5,
    "Enstruman": 6,
    "Olum": 4,
    "Endl": 8,
}


def decode_ase(path: Path) -> tuple[int, list[list[int]], list[int]]:
    data = path.read_bytes()
    _size, magic, nframes, w, h, depth = struct.unpack_from("<IHHHHH", data, 0)
    if magic != 0xA5E0 or (w, h, depth) != (20, 24, 32):
        raise SystemExit(f"{path.name}: beklenen 20x24 RGBA ASE değil")
    off = 128
    frames: list[list[int]] = []
    durs: list[int] = []
    for _ in range(nframes):
        fbytes, fmagic, oldn, dur = struct.unpack_from("<IHHH", data, off)
        if fmagic != 0xF1FA:
            raise SystemExit(f"{path.name}: frame magic bozuk")
        newn = struct.unpack_from("<I", data, off + 12)[0]
        nchunks = newn or oldn
        coff = off + 16
        packed = [0] * 72
        found = False
        for _ci in range(nchunks):
            csize, ctype = struct.unpack_from("<IH", data, coff)
            payload = data[coff + 6 : coff + csize]
            if ctype == 0x2005:
                celtype = struct.unpack_from("<H", payload, 7)[0]
                cw, ch = struct.unpack_from("<HH", payload, 16)
                raw = zlib.decompress(payload[20:]) if celtype == 2 else payload[20:]
                if (cw, ch) != (20, 24) or len(raw) != 20 * 24 * 4:
                    raise SystemExit(f"{path.name}: cel boyutu {cw}x{ch}")
                for y in range(24):
                    for x in range(20):
                        i = (y * 20 + x) * 4
                        r, g, b, a = raw[i : i + 4]
                        if a > 128 and (r + g + b) > 300:
                            packed[y * 3 + (x >> 3)] |= 0x80 >> (x & 7)
                found = True
            coff += csize
        if not found:
            raise SystemExit(f"{path.name}: cel yok")
        frames.append(packed)
        durs.append(max(int(dur), 50))
        off += fbytes
    return nframes, frames, durs


def emit() -> None:
    lines = [
        "#pragma once",
        "#include <Arduino.h>",
        "#include <stdint.h>",
        "",
        "// Üretilmiş: tools/ase_to_anim_clips.py <- docs/anim-preview/*.ase",
        "",
        "enum class AnimClip : uint8_t {",
    ]
    for i, (_stem, name) in enumerate(CLIPS):
        lines.append(f"  {name} = {i},")
    lines += ["  Count", "};", ""]

    meta = []
    for stem, name in CLIPS:
        n, frames, durs = decode_ase(ASE_DIR / f"{stem}.ase")
        arr = f"kClip{name}"
        lines.append(f"static const uint8_t {arr}[{n}][72] PROGMEM = {{")
        for fi, frame in enumerate(frames):
            body = ", ".join(f"0x{b:02X}" for b in frame)
            lines.append(f"  {{ {body} }},  // {fi}")
        lines.append("};")
        lines.append("")
        ase_tick = max(1, durs[0] // 50)
        tick = max(PLAYBACK_TICKS[name], ase_tick)
        meta.append((name, arr, n, tick, tick * 50))

    lines.append("struct AnimClipDef {")
    lines.append("  const uint8_t *frames;")
    lines.append("  uint8_t n;")
    lines.append("  uint8_t ticks;  // 50 ms çizim karesi")
    lines.append("};")
    lines.append("")
    lines.append("static const AnimClipDef kAnimClips[] = {")
    for name, arr, n, tick, dur in meta:
        lines.append(
            f"  {{ &{arr}[0][0], {n}, {tick} }},  // {name} {dur} ms"
        )
    lines.append("};")
    lines.append("")
    lines.append("inline const AnimClipDef &animClipDef(AnimClip clip) {")
    lines.append("  const uint8_t i = static_cast<uint8_t>(clip);")
    lines.append("  if (i >= static_cast<uint8_t>(AnimClip::Count)) return kAnimClips[0];")
    lines.append("  return kAnimClips[i];")
    lines.append("}")
    lines.append("")
    lines.append("inline const uint8_t *animClipFrame(AnimClip clip, uint8_t bob) {")
    lines.append("  const AnimClipDef &d = animClipDef(clip);")
    lines.append("  const uint8_t fi = d.n ? (uint8_t)((bob / d.ticks) % d.n) : 0;")
    lines.append("  return d.frames + fi * 72;")
    lines.append("}")
    lines.append("")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} clips={len(CLIPS)}")


if __name__ == "__main__":
    emit()
