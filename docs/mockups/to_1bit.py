#!/usr/bin/env python3
"""Tarayıcı olmadan: GPT PNG → sert 1-bit 128x64.

Kullanım:
  python3 docs/mockups/to_1bit.py "ChatGPT ....png"
  python3 docs/mockups/to_1bit.py --all
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "rooms_1bit"
W, H = 128, 64


def load128(path: Path) -> np.ndarray:
    g = np.array(Image.open(path).convert("L"))
    h, w = g.shape
    if (w, h) == (W, H):
        return g
    if w == W and h > H:
        return g[h - H : h, :]
    if w == W and h < H:
        c = np.zeros((H, W), np.uint8)
        c[H - h :] = g
        return c
    # nearest to width 128 then crop/pad height
    nh = max(1, int(round(h * (W / w))))
    scaled = np.array(Image.fromarray(g, "L").resize((W, nh), Image.Resampling.NEAREST))
    if nh >= H:
        return scaled[nh - H : nh, :]
    c = np.zeros((H, W), np.uint8)
    c[H - nh :] = scaled
    return c


def stretch(lum: np.ndarray) -> np.ndarray:
    mn, mx = float(lum.min()), float(lum.max())
    if mx <= mn:
        return lum.astype(np.float32)
    return ((lum.astype(np.float32) - mn) / (mx - mn) * 255.0)


def hysteresis(lum: np.ndarray, hi: float, lo: float) -> np.ndarray:
    strong = lum >= hi
    weak = (lum >= lo) & ~strong
    out = strong.copy()
    changed = True
    while changed:
        changed = False
        # dilate kept mask, keep weak that touch it
        from numpy.lib.stride_tricks import sliding_window_view

        # simple neighbor OR expand
        padded = np.pad(out, 1, constant_values=False)
        neigh = False
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                neigh = neigh | padded[1 + dy : 1 + dy + H, 1 + dx : 1 + dx + W]
        add = weak & neigh & ~out
        if add.any():
            out |= add
            changed = True
    return out


def convert(path: Path, hi: float = 130, lo: float = 55, contrast: bool = True) -> Path:
    g = load128(path)
    lum = g.astype(np.float32)
    if contrast:
        lum = stretch(lum)
    if lo >= hi:
        lo = max(20, hi - 30)
    mask = hysteresis(lum, hi, lo)
    a = (mask.astype(np.uint8) * 255)
    OUT.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^\w\-]+", "_", path.stem)[:40]
    dest = OUT / f"{stem}_128x64_1bit.png"
    Image.fromarray(a, "L").convert("1").save(dest)
    preview = OUT / f"{stem}_preview.png"
    Image.fromarray(a, "L").resize((512, 256), Image.Resampling.NEAREST).convert("RGB").save(preview)
    print(f"OK {path.name} → {dest}  white%={100 * mask.mean():.1f}")
    return dest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", help="PNG dosyaları")
    ap.add_argument("--all", action="store_true", help="proje kökündeki ChatGPT*.png")
    ap.add_argument("--hi", type=float, default=130)
    ap.add_argument("--lo", type=float, default=55)
    args = ap.parse_args()
    paths: list[Path] = []
    if args.all:
        paths = sorted(ROOT.glob("ChatGPT*.png"))
    paths += [Path(p) for p in args.paths]
    if not paths:
        ap.error("PNG ver veya --all")
    for p in paths:
        convert(p, hi=args.hi, lo=args.lo)


if __name__ == "__main__":
    main()
