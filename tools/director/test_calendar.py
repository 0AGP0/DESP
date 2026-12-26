#!/usr/bin/env python3
"""L6 takvim / günlük-haftalık dünya / haber testleri (§13.8).

Çalıştırma:  python3 tools/director/test_calendar.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import calendar_model as calm  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import personality as pers  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


class FakeClient:
    def __init__(self, payload: dict | None = None, fail: bool = False):
        self.payload = payload or {
            "headline": "Sis Ağı'nda gece festivali",
            "body": "Ev-içi sakinler sanal fenerlerle kutlama yaptı.",
            "axes": {"mood": 6, "social": 0.1},
        }
        self.fail = fail
        self.calls = 0

    def complete(self, system: str, prompt: str) -> str:
        self.calls += 1
        if self.fail:
            raise RuntimeError("boom")
        return json.dumps(self.payload, ensure_ascii=False)


class CalendarModelTests(unittest.TestCase):
    def test_seasons_and_weekend(self) -> None:
        c = calm.day_context("2026-12-05")
        self.assertEqual(c["season"], "kış")
        self.assertTrue(c["weekend"])
        self.assertTrue(c["is_off"])
        self.assertIn("kış", c["catalog_tag"])
        c2 = calm.day_context("2026-07-15")
        self.assertEqual(c2["season"], "yaz")
        self.assertFalse(c2["weekend"])

    def test_weather_for_day_deterministic(self) -> None:
        a = calm.weather_for_day("2026-12-05")
        b = calm.weather_for_day("2026-12-05")
        self.assertEqual(a, b)
        self.assertIn("label", a)
        summer = calm.weather_for_day("2026-07-15")
        self.assertEqual(summer["season"], "yaz")

    def test_fixed_and_bayram_holidays(self) -> None:
        self.assertEqual(calm.day_context("2026-10-29")["holiday"], "Cumhuriyet Bayramı")
        self.assertEqual(calm.day_context("2026-03-20")["holiday"], "Ramazan Bayramı")

    def test_weekend_weight_bias_skips_night_shift(self) -> None:
        ctx = calm.day_context("2026-12-05")
        day = calm.weight_bias_for_day(ctx, night_shift=False)
        night = calm.weight_bias_for_day(ctx, night_shift=True)
        self.assertLess(day["work"], 0)
        self.assertEqual(night["work"], 0.0)

    def test_winter_mood_penalty(self) -> None:
        ctx = {"season": "kış"}
        self.assertGreater(calm.winter_mood_penalty(ctx, 0.2), calm.winter_mood_penalty(ctx, 0.9))

    def test_parse_news_and_clamp(self) -> None:
        self.assertIsNone(calm.parse_llm_news({"headline": "x"}))
        p = calm.parse_llm_news({
            "headline": "Başlık",
            "body": "Gövde metni.",
            "axes": {"mood": 20, "prices": True, "market": "bull", "net": True},
        })
        self.assertEqual(p["headline"], "Başlık")
        daily = calm.clamp_axes("daily", p["axes"])
        self.assertNotIn("inflation_shock", daily)
        self.assertNotIn("market_force", daily)
        self.assertNotIn("outage_days", daily)
        self.assertLessEqual(abs(int(daily["thought"][2])), 4)
        weekly = calm.clamp_axes("weekly", p["axes"])
        self.assertGreater(weekly["inflation_shock"], 0)
        self.assertEqual(weekly["market_force"], "bull")
        self.assertEqual(weekly["outage_days"], 2)

    def test_legacy_event_effects_bridge(self) -> None:
        eff = calm.event_effects("enflasyon_sicrama")
        self.assertGreater(eff["inflation_shock"], 0)

    def test_ensure_calendar_migrates_active_to_weekly(self) -> None:
        raw = {
            "active_event": {
                "day": "2026-12-07",
                "tag": "festival",
                "headline": "Eski",
                "body": "Metin",
                "effects": calm.event_effects("festival"),
                "news_pending": False,
            },
            "news": [],
        }
        kept = calm.ensure_calendar(raw)
        self.assertIsNotNone(kept["weekly_event"])
        self.assertEqual(kept["weekly_event"]["headline"], "Eski")
        self.assertEqual(kept["weekly_event"]["tier"], "weekly")
        self.assertEqual(kept["active_event"], kept["weekly_event"])

    def test_should_spawn_weekly_monday_once(self) -> None:
        cal = calm.empty_calendar_state()
        self.assertTrue(calm.should_spawn_weekly(cal, "2026-12-07"))  # Pzt
        self.assertFalse(calm.should_spawn_weekly(cal, "2026-12-08"))  # Sal
        cal["last_weekly_week"] = calm.iso_week_key("2026-12-07")
        self.assertFalse(calm.should_spawn_weekly(cal, "2026-12-07"))


class CalendarWorldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")
        self.catalog = CATALOG

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_ensure_world_day_opens_daily(self) -> None:
        a = self.w.ensure_world_day("2026-12-02")  # Salı
        self.assertEqual(a["calendar"]["season"], "kış")
        self.assertIsNotNone(a["daily"])
        self.assertTrue(a["daily"]["news_pending"])
        self.assertEqual(a["daily"]["tier"], "daily")
        self.assertIsNone(a["event"])  # Salı → weekly yok
        b = self.w.ensure_world_day("2026-12-02")
        self.assertEqual(a["calendar"], b["calendar"])
        self.assertEqual(a["daily"]["day"], b["daily"]["day"])

    def test_weekly_spawns_on_monday(self) -> None:
        res = self.w.ensure_world_day("2026-12-07")  # Pazartesi
        self.assertIsNotNone(res["event"])
        self.assertEqual(res["event"]["tier"], "weekly")
        self.assertTrue(res["event"]["news_pending"])
        self.assertEqual(res["event"].get("headline"), "")
        self.assertEqual(self.w._calendar().get("last_weekly_week"), "2026-W50")
        # Aynı hafta Salı: yeni weekly yok, daily yenilenir
        self.w.ensure_world_day("2026-12-08")
        weekly = self.w._calendar()["weekly_event"]
        self.assertEqual(weekly["day"], "2026-12-07")
        daily = self.w._calendar()["daily_bulletin"]
        self.assertEqual(daily["day"], "2026-12-08")

    def test_seven_days_seven_dailies(self) -> None:
        start = calm.parse_day("2026-12-07")
        for i in range(7):
            day = (start + __import__("datetime").timedelta(days=i)).isoformat()
            self.w.ensure_world_day(day)
            d = self.w._calendar()["daily_bulletin"]
            self.assertEqual(d["day"], day)
            self.assertTrue(d["news_pending"])
        self.assertEqual(self.w._calendar()["weekly_event"]["day"], "2026-12-07")

    def test_inflation_shock_raises_prices(self) -> None:
        cal = self.w._calendar()
        cal["sim_day"] = "2026-12-02"
        cal["today"] = calm.day_context("2026-12-02")
        cal["inflation_shock"] = 0.025
        cal["inflation_shock_days"] = 14
        base = self.w._inflated(1000, "2026-12-02")
        self.assertGreaterEqual(base, 1025)

    def test_holiday_thought_on_step(self) -> None:
        aid = "hol"
        ag = self.w.get_agent(aid, "Ada", "desk_bee")
        day = "2026-10-29"
        agenda = fx.build("desk_bee", aid, day, "")
        self.w.step_day(aid, day, traits=pers.normalize_traits({}), agenda=agenda, catalog=self.catalog)
        self.assertTrue(any(t.get("id") == "holiday" for t in ag["thoughts"]))

    def test_generate_news_k10_and_publish(self) -> None:
        self.w.ensure_world_day("2026-12-07")
        cal = self.w._calendar()
        res = self.w.generate_world_news("2026-12-07", None)
        self.assertEqual(res["status"], "pending")
        self.assertTrue(cal["weekly_event"]["news_pending"])
        self.assertTrue(cal["daily_bulletin"]["news_pending"])
        self.assertEqual(cal.get("news"), [])

        class TwoNews(FakeClient):
            def complete(self, system: str, prompt: str) -> str:
                self.calls += 1
                if self.calls == 1:
                    return json.dumps({
                        "headline": "Sis Ağı'nda gece festivali",
                        "body": "Ev-içi sakinler sanal fenerlerle kutlama yaptı.",
                        "axes": {"mood": 6, "social": 0.1},
                    }, ensure_ascii=False)
                return json.dumps({
                    "headline": "Mahalle fırını sabah erken açıldı",
                    "body": "Sıcak ekmek kuyruğu kısa sürdü.",
                    "axes": {"mood": 2},
                }, ensure_ascii=False)

        client = TwoNews()
        res2 = self.w.generate_world_news("2026-12-07", client)
        cal = self.w._calendar()
        self.assertEqual(res2["status"], "published")
        self.assertGreaterEqual(client.calls, 2)  # weekly + daily
        self.assertFalse(cal["weekly_event"]["news_pending"])
        self.assertFalse(cal["daily_bulletin"]["news_pending"])
        self.assertGreaterEqual(len(cal["news"]), 2)
        self.assertIn("social_bias", cal["weekly_event"]["effects"])

    def test_llm_fail_no_fake_news(self) -> None:
        self.w.ensure_world_day("2026-12-07")
        cal = self.w._calendar()
        res = self.w.generate_world_news("2026-12-07", FakeClient(fail=True))
        self.assertEqual(res["status"], "pending")
        self.assertTrue(cal["weekly_event"]["news_pending"])
        self.assertEqual(cal["weekly_event"].get("headline"), "")
        self.assertEqual(cal.get("news"), [])

    def test_daily_cannot_apply_economy_axes(self) -> None:
        self.w.ensure_world_day("2026-12-08")  # Salı — yalnız daily
        client = FakeClient({
            "headline": "Semt hattı aksadı",
            "body": "Sabah saatlerinde yoğunluk oluştu.",
            "axes": {"mood": -3, "prices": True, "market": "bear", "net": True},
        })
        res = self.w.generate_world_news("2026-12-08", client)
        self.assertEqual(res["status"], "published")
        daily = self.w._calendar()["daily_bulletin"]
        self.assertNotIn("inflation_shock", daily["effects"])
        self.assertNotIn("market_force", daily["effects"])
        self.assertNotIn("outage_days", daily["effects"])
        self.assertFalse(self.w._calendar().get("outage"))

    def test_daily_news_rejects_repeated_headline(self) -> None:
        self.w.ensure_world_day("2026-12-08")
        cal = self.w._calendar()
        cal["news"] = [{
            "day": "2026-12-07",
            "tier": "daily",
            "headline": "Simitçi krizinde şok: Tezgâhlar tamamen boş kaldı",
            "body": "Tezgâhlar açılmadı.",
        }]
        cal["weekly_event"] = {
            "day": "2026-12-07", "tier": "weekly", "news_pending": False,
            "headline": "Simitçi grevi", "body": "Grev sürüyor.", "effects": {},
        }
        self.w.data["calendar"] = cal
        client = FakeClient({
            "headline": "Simitçi krizinde şok: Tezgâhlar tamamen boş kaldı",
            "body": "Sabah yine tezgâh yok.",
            "axes": {},
        })
        res = self.w.generate_world_news("2026-12-08", client)
        self.assertEqual(res["status"], "pending")
        self.assertTrue(self.w._calendar()["daily_bulletin"]["news_pending"])

    def test_daily_news_rejects_near_copy_of_yesterday(self) -> None:
        """Aynı olayın birkaç kelimesi değişmiş hali yeni haber sayılmaz."""
        self.w.ensure_world_day("2026-12-08")
        cal = self.w._calendar()
        cal["news"] = [{
            "day": "2026-12-07",
            "tier": "daily",
            "headline": "Kar altında simit kuyruğu: Fırınlar açılır açılmaz tükendi",
            "body": "Günlerdir süren krizin ardından sıcak simit kokusuyla uyanan sokaklarda, kar yağışına rağmen uzun kuyruklar oluştu. Esnaf stokların tükendiğini belirtti.",
        }]
        self.w.data["calendar"] = cal
        client = FakeClient({
            "headline": "Kar altında simit kuyruğu: Fırınlar açılır açılmaz yine tükendi",
            "body": "Günlerdir süren krizin ardından sıcak simit kokusuyla uyanan sokaklarda, kar yağışına rağmen uzun kuyruklar oluştu. Esnaf stokların yine tükendiğini belirtti.",
            "axes": {},
        })
        res = self.w.generate_world_news("2026-12-08", client)
        self.assertEqual(res["status"], "pending")
        self.assertTrue(self.w._calendar()["daily_bulletin"]["news_pending"])

        self.w.ensure_world_day("2026-12-08")
        cal = self.w._calendar()
        cal["daily_bulletin"]["news_pending"] = True
        cal["news"] = [{
            "day": "2026-12-07",
            "tier": "daily",
            "headline": "Kar altında simit kuyruğu: Fırınlar açılır açılmaz tükendi",
            "body": "Günlerdir süren krizin ardından sıcak simit kokusuyla uyanan sokaklarda, kar yağışına rağmen uzun kuyruklar oluştu. Esnaf stokların tükendiğini belirtti.",
        }]
        self.w.data["calendar"] = cal
        fresh = FakeClient({
            "headline": "Mahalle kütüphanesi gece açık kaldı",
            "body": "Sınav haftasında öğrenciler geç saate kadar salonda çalıştı. Görevli kapıyı gece yarısından sonra kilitledi.",
            "axes": {},
        })
        ok = self.w.generate_world_news("2026-12-08", fresh)
        self.assertEqual(ok["status"], "published")

    def test_daily_news_cannot_end_open_weekly_crisis(self) -> None:
        """Açık haftalık kriz sürerken günlük gazete olayı bitmiş yazamaz."""
        self.assertTrue(
            calm.news_contradicts_open_weekly(
                "Simitçi krizinde tatlı son: Fırıncılar anlaşmaya varıldı",
                "Günlerdir süren simitçi grevi sona erdi.",
                {
                    "headline": "Simitçi krizinde şok: Tezgâhlar tamamen boş kaldı",
                    "body": "Günlerdir süren simitçi grevinde taraflar uzlaşamadı.",
                },
            )
        )
        self.w.ensure_world_day("2026-12-08")
        cal = self.w._calendar()
        cal["weekly_event"] = {
            "day": "2026-12-07", "tier": "weekly", "news_pending": False,
            "headline": "Simitçi krizinde şok: Tezgâhlar tamamen boş kaldı",
            "body": "Günlerdir süren simitçi grevinde taraflar uzlaşamadı.",
            "effects": {},
        }
        self.w.data["calendar"] = cal
        client = FakeClient({
            "headline": "Simitçi krizinde tatlı son: Fırıncılar anlaşmaya varıldı",
            "body": "Günlerdir süren simitçi grevi sona erdi.",
            "axes": {},
        })
        res = self.w.generate_world_news("2026-12-08", client)
        self.assertEqual(res["status"], "pending")
        self.assertEqual(res.get("reason"), "contradicts_weekly")
        self.assertTrue(self.w._calendar()["daily_bulletin"]["news_pending"])

    def test_daily_news_prompt_keeps_open_weekly_event(self) -> None:
        self.w.ensure_world_day("2026-12-07")
        cal = self.w._calendar()
        cal["weekly_event"] = {
            "day": "2026-12-07",
            "tier": "weekly",
            "news_pending": False,
            "headline": "Simit tezgâhları boş",
            "body": "Grev altıncı gününde, tezgâhlar kapalı.",
            "effects": {},
        }
        self.w.data["calendar"] = cal
        self.w.ensure_world_day("2026-12-08")

        class Rec(FakeClient):
            def __init__(self):
                super().__init__()
                self.prompts = []

            def complete(self, system: str, prompt: str) -> str:
                self.prompts.append(prompt)
                return super().complete(system, prompt)

        client = Rec()
        res = self.w.generate_world_news("2026-12-08", client)
        self.assertEqual(res["status"], "published")
        joined = "\n".join(client.prompts)
        self.assertIn("Simit tezgâhları boş", joined)
        self.assertIn("çelişmesin", calm.NEWS_SYSTEM)

    def test_guidance_includes_weekend_and_season(self) -> None:
        snap = {
            "money": 10000, "debt": 0, "rent_due_in_days": 5, "rent_amount": 5000,
            "rent_overdue_days": 0, "illness": 0, "mood": 70, "depression": 0,
            "savings_goal": None, "sleep_debt_min": 0, "age": 30, "life_stage": "yetişkin",
            "retired": False, "career": None, "life_goal": None,
            "world": calm.summary_for_prompt(self.w._calendar(), "2026-12-05"),
        }
        g = pers.daily_plan_guidance(pers.normalize_traits({"work_drive": 0.5}), snap, day="2026-12-05")
        self.assertTrue(any("Hafta sonu" in n for n in g["notes"]))
        self.assertTrue(any("Mevsim" in n for n in g["notes"]))

    def _guidance_with_weekly(self, axes: dict, event_day: str, day: str) -> dict:
        cal = self.w._calendar()
        cal["weekly_event"] = {
            "day": event_day,
            "tier": "weekly",
            "headline": "Test",
            "body": "Gövde",
            "effects": calm.clamp_axes("weekly", axes),
            "news_pending": False,
        }
        cal["active_event"] = cal["weekly_event"]
        snap = {
            "money": 10000, "debt": 0, "rent_due_in_days": 5, "rent_amount": 5000,
            "rent_overdue_days": 0, "illness": 0, "mood": 70, "depression": 0,
            "savings_goal": None, "sleep_debt_min": 0, "age": 30, "life_stage": "yetişkin",
            "retired": False, "career": None, "life_goal": None,
            "world": calm.summary_for_prompt(cal, day),
        }
        return pers.daily_plan_guidance(pers.normalize_traits({"work_drive": 0.5}), snap, day=day)

    def test_event_bias_wired_into_guidance_weights(self) -> None:
        day = "2026-12-02"
        base = self._guidance_with_weekly({"mood": 1}, day, day)
        fest = self._guidance_with_weekly({"mood": 8, "social": 0.1}, day, day)
        rain = self._guidance_with_weekly({"mood": -3, "rest": 0.08}, day, day)
        trend = self._guidance_with_weekly({"mood": 3, "spend": 0.05}, day, day)
        self.assertAlmostEqual(fest["weights"]["social"] - base["weights"]["social"], 0.1, places=6)
        self.assertAlmostEqual(rain["weights"]["rest"] - base["weights"]["rest"], 0.08, places=6)
        self.assertAlmostEqual(trend["weights"]["spend"] - base["weights"]["spend"], 0.05, places=6)
        self.assertAlmostEqual(trend["spend_bias"], 0.05, places=6)

    def test_event_bias_expires_after_window(self) -> None:
        old = self._guidance_with_weekly({"social": 0.1}, "2026-12-02", "2026-12-02")
        later = self._guidance_with_weekly({"social": 0.1}, "2026-12-02", "2026-12-10")
        self.assertGreater(old["weights"]["social"], later["weights"]["social"])
        cal = {
            "weekly_event": {
                "day": "2026-12-02",
                "tier": "weekly",
                "effects": calm.clamp_axes("weekly", {"social": 0.1}),
            }
        }
        self.assertEqual(
            calm.active_event_bias(cal, "2026-12-10"),
            {"social": 0.0, "rest": 0.0, "spend": 0.0},
        )
        self.assertEqual(calm.active_event_bias(cal, "2026-12-04")["social"], 0.1)

    def test_market_force_via_weekly_publish(self) -> None:
        self.w.ensure_world_day("2026-12-07")
        eco = self.w._economy("2026-12-07")
        eco["market"] = {"regime": "bear", "days_left": 10, "last_pct": 0.0}
        client = FakeClient({
            "headline": "Piyasalar toparlandı",
            "body": "Risk iştahı geri geldi.",
            "axes": {"mood": 4, "market": "bull"},
        })
        # Yalnız weekly doldur: daily'yi önce kapat
        self.w._calendar()["daily_bulletin"]["news_pending"] = False
        self.w._calendar()["daily_bulletin"]["headline"] = "x"
        self.w._calendar()["daily_bulletin"]["body"] = "y"
        res = self.w.generate_world_news("2026-12-07", client)
        self.assertEqual(res["status"], "published")
        self.assertEqual(self.w._calendar()["weekly_event"]["effects"]["market_force"], "bull")
        pct = self.w._ensure_market_day("2026-12-07")
        eco2 = self.w._economy("2026-12-07")
        self.assertEqual(eco2["market"]["regime"], "bull")
        self.assertGreater(pct, 0)

    def test_outage_expires_across_days(self) -> None:
        cal = self.w._calendar()
        cal["outage"] = True
        cal["outage_days"] = 2
        cal["sim_day"] = "2026-12-03"
        cal["today"] = calm.day_context("2026-12-03")
        cal["last_weekly_week"] = "2026-W49"
        self.w.ensure_world_day("2026-12-04")
        self.assertTrue(self.w._calendar()["outage"])
        self.assertEqual(self.w._calendar()["outage_days"], 1)
        self.w.ensure_world_day("2026-12-05")
        self.assertFalse(self.w._calendar()["outage"])
        self.assertEqual(self.w._calendar()["outage_days"], 0)

    def test_longrun_sees_calendar(self) -> None:
        import sim_longrun as sl
        report = sl.simulate(45, seed="L6")
        self.assertIn("calendar_season", report["final"])
        self.assertEqual(report["final"]["calendar_season"], "kış")


if __name__ == "__main__":
    unittest.main()
