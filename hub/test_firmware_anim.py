#!/usr/bin/env python3
"""Firmware OLED klip temposu.

C3 Arduino kodu host'ta çalışmaz; test üretilmiş başlıktaki 50 ms kare
bölücülerini kilitler. İlk klip temposu (çoğu 100 ms) hızlı kaldı; eski
iki karelik oturma bölücüsü dört karede döngüyü uzattı. Orta tempo:
idle 150 ms, yürüme 100 ms, oturma 300 ms, uyku 350 ms, iş/yıkama 150 ms.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = ROOT / "include" / "anim_clips.h"
SPRITES = ROOT / "include" / "agent_sprites.h"
ROOM_VIEW = ROOT / "src" / "room_view.cpp"

MID_TICKS = {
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


def _clip_ticks() -> dict[str, int]:
    src = HEADER.read_text(encoding="utf-8")
    table = src.split("static const AnimClipDef kAnimClips[] = {", 1)[1].split("};", 1)[0]
    found = {}
    for m in re.finditer(
        r"\{ &kClip(\w+)\[0\]\[0\], \d+, (\d+) \},  // \1 ",
        table,
    ):
        found[m.group(1)] = int(m.group(2))
    return found


def _parse_frames(src: str, name: str) -> list[bytes]:
    block = src.split(f"static const uint8_t {name}", 1)[1].split("};", 1)[0]
    frames: list[bytes] = []
    for chunk in re.split(r"\{\s*(?://[^\n]*)?", block)[1:]:
        hexes = re.findall(r"0x([0-9A-Fa-f]{2})", chunk)
        if len(hexes) >= 72:
            frames.append(bytes(int(h, 16) for h in hexes[:72]))
    return frames


def _clip_frames(name: str) -> list[bytes]:
    return _parse_frames(HEADER.read_text(encoding="utf-8"), f"kClip{name}")


def _old_sit_frames() -> list[bytes]:
    return _parse_frames(SPRITES.read_text(encoding="utf-8"), "kAgentSit")


class FirmwareAnimTempoTests(unittest.TestCase):
    def test_clip_ticks_use_middle_oled_cadence(self) -> None:
        ticks = _clip_ticks()
        self.assertEqual(ticks, MID_TICKS)

    def test_phone_and_book_clips_are_not_the_old_sit_sheet(self) -> None:
        sit = _old_sit_frames()
        dinlen = _clip_frames("Dinlen")
        telefon = _clip_frames("Telefon")
        kitap = _clip_frames("Kitap")
        self.assertEqual(len(telefon), 4)
        self.assertEqual(len(kitap), 4)
        self.assertNotEqual(telefon, sit)
        self.assertNotEqual(kitap, sit)
        self.assertNotEqual(telefon, dinlen)
        self.assertNotEqual(kitap, dinlen)
        self.assertNotEqual(telefon, kitap)
        # Bacaklar onaylanan oturuş tipinde kalır.
        for frames in (telefon, kitap):
            for frame in frames:
                self.assertEqual(frame[19 * 3 :], sit[0][19 * 3 :])
        # Kitap okurken el oynamaz: dört kare aynı gövde.
        self.assertEqual(len(set(kitap)), 1)

    def test_phone_and_book_overlays_are_shaped_props(self) -> None:
        src = ROOM_VIEW.read_text(encoding="utf-8")
        self.assertIn("kPhoneProp", src)
        self.assertIn("kBookProp", src)
        self.assertNotIn("blob(d, sx(15), top + 11, 4, 6)", src)
        self.assertNotIn("blob(d, sx(3), top + 14, 8, 5)", src)
        # 1-bit açık kitap: iki sayfa tepesi, dış kenar, orta sırt, alt kapak.
        self.assertIn(".##......##.", src)
        self.assertIn("#.########.#", src)
        self.assertIn("####.##.####", src)
        self.assertIn("....####....", src)
        # Telefon overlay: dış çerçeve + iç boşluk; eski dolu blob değil.
        self.assertIn('"#..#"', src)
        self.assertNotIn("blob(d, sx(15), top + 11, 4, 6)", src)

    def test_death_and_endl_clips_exist(self) -> None:
        olum = _clip_frames("Olum")
        endl = _clip_frames("Endl")
        self.assertEqual(len(olum), 8)
        self.assertEqual(len(endl), 1)
        # İlk ölüm: ayakta başlar, sonda yatay gövde + sinek pikselleri.
        self.assertNotEqual(olum[0], olum[4])
        self.assertGreater(sum(olum[0][: 8 * 3]), 0)
        self.assertGreater(sum(olum[4][14 * 3 :]), 0)

    def test_deadfloor_plays_collapse_or_hanging_scene(self) -> None:
        src = ROOM_VIEW.read_text(encoding="utf-8")
        self.assertIn("AnimClip::Olum", src)
        self.assertIn("AnimClip::Endl", src)
        self.assertNotIn("s_room.fillCircle(64 + ox, fy - 10, 6, SSD1306_WHITE)", src)
        self.assertIn("crisis_decision", src)
        update = src.split("void roomViewUpdate()", 1)[1].split("uint32_t roomViewFrames()", 1)[0]
        self.assertNotIn("s_deadFloor || s_away) ? 2000UL", update)

    def test_desk_study_uses_book_clip(self) -> None:
        anim = (ROOT / "src" / "agent_anim.cpp").read_text(encoding="utf-8")
        clip = anim.split("AnimClip agentClipForAtom(", 1)[1].split("void agentSetClipAtom(", 1)[0]
        self.assertIn('"ders"', clip)
        kitap = clip.split("AnimClip::Kitap", 1)[0]
        self.assertIn('"ders"', kitap)
        goz = clip.split("AnimClip::Goz", 1)[0].split("AnimClip::Kitap", 1)[1]
        self.assertNotIn('"ders"', goz)


if __name__ == "__main__":
    unittest.main(verbosity=2)
