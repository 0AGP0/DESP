#!/usr/bin/env python3
"""LLM dayanıklılık: sınıflandırma, cooldown, öncelik rezervi, istemci retry."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import budget as bg  # noqa: E402
import llm_resilience as lr  # noqa: E402
import run_director as rd  # noqa: E402


class ClassifyTests(unittest.TestCase):
    def test_429_minute_vs_day(self):
        self.assertEqual(lr.classify_http(429, "rate limit per minute rpm"), "transient_429")
        self.assertEqual(lr.classify_http(429, "Exceeded requests per day RPD"), "daily_quota")
        self.assertEqual(lr.classify_http(429, "You exceeded your current quota for the day"), "daily_quota")
        self.assertEqual(lr.classify_http(503, ""), "server_5xx")
        self.assertEqual(lr.classify_http(401, ""), "auth")
        self.assertEqual(lr.classify_http(400, "bad json"), "bad_request")

    def test_should_retry(self):
        self.assertTrue(lr.should_retry("transient_429", 0))
        self.assertTrue(lr.should_retry("transient_429", 2))
        self.assertFalse(lr.should_retry("transient_429", 3))
        self.assertFalse(lr.should_retry("daily_quota", 0))
        self.assertFalse(lr.should_retry("auth", 0))

    def test_retry_after_parse(self):
        self.assertEqual(lr.parse_retry_after({"Retry-After": "12"}), 12.0)
        self.assertEqual(lr.parse_retry_after({}, '"retryDelay": "5s"'), 5.0)


class PriorityTests(unittest.TestCase):
    def test_priority_map(self):
        self.assertEqual(lr.priority_for("director"), 1)
        self.assertEqual(lr.priority_for("crisis"), 1)
        self.assertEqual(lr.priority_for("session"), 2)
        self.assertEqual(lr.priority_for("feed"), 3)

    def test_allow_priority_reserve(self):
        limit = 400
        self.assertTrue(lr.allow_priority(1, 5, limit))
        self.assertFalse(lr.allow_priority(3, 20, limit))  # <= reserve_p1 (40)
        self.assertTrue(lr.allow_priority(3, 50, limit))
        self.assertFalse(lr.allow_priority(2, 10, limit))  # <= reserve_p2 (20)
        self.assertTrue(lr.allow_priority(2, 25, limit))


class CooldownTests(unittest.TestCase):
    def test_daily_quota_until_pacific_midnight(self):
        cd = lr.ModelCooldown()
        now = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)  # 12:00 PST
        until = cd.set_daily_quota("gemini-x", now=now)
        self.assertTrue(cd.is_blocked("gemini-x", now=now))
        self.assertGreater(until, now)
        # Ertesi Pasifik günü
        later = datetime(2026, 12, 9, 8, 1, tzinfo=timezone.utc)  # 00:01 PST
        self.assertFalse(cd.is_blocked("gemini-x", now=later))


class BudgetPriorityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "budget.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_feed_deferred_when_reserve_low(self):
        b = bg.DailyBudget(self.path, limit=40)
        # 20 director tüket → remaining 20 = reserve_p1 → feed deferred
        for _ in range(20):
            b.consume_or_raise("director")
        self.assertEqual(b.remaining(), 20)
        with self.assertRaises(lr.PriorityDeferredError):
            b.consume_or_raise("feed")
        # director hâlâ gidebilir
        b.consume_or_raise("director")
        self.assertEqual(b.remaining(), 19)
        snap = b.snapshot()
        self.assertGreaterEqual(snap.get("deferred_by_category", {}).get("feed", 0), 1)


class ClientResilienceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.budget = bg.DailyBudget(Path(self.tmp.name) / "b.json", limit=50)

    def tearDown(self):
        self.tmp.cleanup()

    def _client(self, **kw):
        return rd.OpenAICompatClient(
            "https://example.test/v1",
            "key",
            "model-a",
            budget=self.budget,
            timeout=5.0,
            **kw,
        )

    def test_daily_quota_sets_cooldown_no_retry_storm(self):
        client = self._client()
        body = b'{"error":{"message":"You exceeded your current quota per day"}}'
        err = urllib.error.HTTPError(
            "https://example.test/v1/chat/completions",
            429,
            "Too Many",
            hdrs={"Content-Type": "application/json"},  # type: ignore[arg-type]
            fp=BytesIO(body),
        )
        # HTTPError.headers may need email.message - simulate via patch of urlopen
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with mock.patch.object(lr, "backoff_seconds", return_value=0):
                with self.assertRaises(lr.DailyQuotaCooldownError):
                    client.complete("sys", "user", category="director")
        self.assertTrue(client.cooldown.is_blocked("model-a"))
        self.assertGreaterEqual(client.stats["kinds"].get("daily_quota", 0), 1)
        self.assertGreaterEqual(client.stats["quota_blocks"], 1)
        # İkinci çağrı bütçe yakmadan cooldown'da
        reqs = client.stats["http_requests"]
        with self.assertRaises(lr.DailyQuotaCooldownError):
            client.complete("sys", "user", category="feed")
        self.assertEqual(client.stats["http_requests"], reqs)

    def test_ok_path_and_snapshot(self):
        client = self._client()
        ok_body = json.dumps(
            {
                "choices": [{"message": {"content": '{"blocks":[]}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }
        ).encode()

        class Resp:
            def read(self):
                return ok_body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        with mock.patch("urllib.request.urlopen", return_value=Resp()):
            out = client.complete("sys", "user", category="director")
        self.assertIn("blocks", out)
        snap = client.resilience_snapshot()
        self.assertEqual(snap["stats"]["ok"], 1)
        self.assertEqual(self.budget.snapshot()["by_category"]["director"], 1)


if __name__ == "__main__":
    unittest.main()
