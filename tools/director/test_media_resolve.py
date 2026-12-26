#!/usr/bin/env python3
"""Stok foto: aynı görsel ikinci kez dönmesin."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import media_resolve as mr  # noqa: E402


class MediaResolveUniqueTests(unittest.TestCase):
    def test_same_query_second_call_picks_another_photo(self) -> None:
        photos = [
            "https://cdn.example/a.jpg",
            "https://cdn.example/b.jpg",
        ]
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / "cache.json"
            with patch.object(mr, "_pexels", return_value=photos):
                first = mr.resolve_image_url(
                    "balık", cache_path=cache, pexels_key="k", unsplash_key=""
                )
                second = mr.resolve_image_url(
                    "balık", cache_path=cache, pexels_key="k", unsplash_key=""
                )
        self.assertEqual(first, "https://cdn.example/a.jpg")
        self.assertEqual(second, "https://cdn.example/b.jpg")
        self.assertNotEqual(first, second)

    def test_used_url_is_skipped_even_if_cached(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / "cache.json"
            cache.write_text('{"balık": "https://cdn.example/old.jpg"}\n', encoding="utf-8")
            with patch.object(mr, "_pexels", return_value=["https://cdn.example/old.jpg", "https://cdn.example/new.jpg"]):
                url = mr.resolve_image_url(
                    "balık",
                    cache_path=cache,
                    pexels_key="k",
                    unsplash_key="",
                    used_urls={"https://cdn.example/old.jpg"},
                )
        self.assertEqual(url, "https://cdn.example/new.jpg")


if __name__ == "__main__":
    unittest.main()
