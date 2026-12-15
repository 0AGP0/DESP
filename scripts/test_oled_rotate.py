#!/usr/bin/env python3
"""room_view.cpp rotate180() mantığının host testi (aynası).

SSD1306 128x64 tamponu sayfa-sıralı: index = (y/8)*128 + x, bit = y%8.
Tüm diziyi ters çevirip her baytın bitlerini çevirmek 180° rotasyondur.
Her piksel (x,y) → (127-x, 63-y) olmalı.
"""

import unittest

W, H = 128, 64


def rev8(v: int) -> int:
    return int(f"{v:08b}"[::-1], 2)


def rotate180(buf: list[int]) -> list[int]:
    b = list(buf)
    n = len(b)
    i, j = 0, n - 1
    while i < j:
        a = b[i]
        b[i] = rev8(b[j])
        b[j] = rev8(a)
        i += 1
        j -= 1
    if n & 1:
        b[n // 2] = rev8(b[n // 2])
    return b


class Rotate180Test(unittest.TestCase):
    def test_rev8(self):
        self.assertEqual(rev8(0b00000001), 0b10000000)
        self.assertEqual(rev8(0b10110000), 0b00001101)
        self.assertEqual(rev8(0xFF), 0xFF)

    def test_every_pixel_maps_to_opposite_corner(self):
        for x in range(W):
            for y in range(H):
                buf = [0] * (W * H // 8)
                buf[(y // 8) * W + x] |= 1 << (y % 8)
                out = rotate180(buf)
                hits = [i for i, v in enumerate(out) if v]
                self.assertEqual(len(hits), 1, f"piksel ({x},{y})")
                i = hits[0]
                bit = out[i].bit_length() - 1
                px, py = i % W, (i // W) * 8 + bit
                self.assertEqual((px, py), (W - 1 - x, H - 1 - y), f"piksel ({x},{y})")

    def test_double_rotation_is_identity(self):
        buf = [(i * 37 + 11) & 0xFF for i in range(W * H // 8)]
        self.assertEqual(rotate180(rotate180(buf)), buf)


if __name__ == "__main__":
    unittest.main()
