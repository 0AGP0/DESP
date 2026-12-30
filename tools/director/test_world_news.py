#!/usr/bin/env python3
"""Dünya gazetesi: konu kilidi, çelişki, hava, gün boşluğu, canlı etki etiketleri."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import calendar_model as calm  # noqa: E402
import world_sim as ws  # noqa: E402

# Canlı 16–27 Aralık 2026 arşivi: 12/12 simit. Host bunu konu kilidi saymalı.
LIVE_SIMIT_NEWS = [
    {
        "day": "2026-12-16",
        "tier": "daily",
        "headline": "Sokak simitçileri yağmurda buhar bastı",
        "body": "Aralık yağmuruna teslim olan mahallede taze simit kokusu kalabalıkları saçak altlarına topladı.",
    },
    {
        "day": "2026-12-17",
        "tier": "daily",
        "headline": "Kadıköy'de bayat simit isyanı: 'Bu fiyata bu zulüm'",
        "body": "Sabah ayazında tezgâh açan esnaf artan un maliyetleriyle köşeye sıkıştı.",
    },
    {
        "day": "2026-12-18",
        "tier": "daily",
        "headline": "Simitçi esnafından kepenk kapatma eylemi",
        "body": "Un ve susam zamlarına karşı mahalle simitçileri bugün tezgah açmadı.",
    },
    {
        "day": "2026-12-21",
        "tier": "weekly",
        "headline": "Simitçi krizinde şok: Tezgâhlar tamamen boş kaldı",
        "body": "Günlerdir süren simitçi grevinde taraflar uzlaşamadı. Tezgâhlar açılmadı.",
    },
    {
        "day": "2026-12-26",
        "tier": "daily",
        "headline": "Kar altında simit kuyruğu: Fırınlar açılır açılmaz tükendi",
        "body": "Kar yağışına rağmen uzun kuyruklar oluştu. Esnaf stokların tükendiğini belirtti.",
    },
]

TODAY_SIMIT = {
    "headline": "Pazar sabahı: Fırın önlerinde simit kuyruğu uzuyor",
    "body": "Hafta sonu soğuk havaya rağmen mahalle fırınlarının önünde taze simit almak isteyenler uzun kuyruklar oluşturdu.",
    "axes": {},
}

FRESH_DAILY = {
    "headline": "Mahalle kütüphanesi gece açık kaldı",
    "body": "Sınav haftasında öğrenciler geç saate kadar salonda çalıştı. Görevli kapıyı gece yarısından sonra kilitledi.",
    "axes": {"mood": 2},
}


class ScriptedClient:
    def __init__(self, payloads: list[dict]):
        self.payloads = list(payloads)
        self.prompts: list[str] = []
        self.systems: list[str] = []

    def complete(self, system: str, prompt: str) -> str:
        self.systems.append(system)
        self.prompts.append(prompt)
        if not self.payloads:
            raise RuntimeError("senaryo bitti")
        return json.dumps(self.payloads.pop(0), ensure_ascii=False)


class WorldNewsGateTests(unittest.TestCase):
    def test_live_simit_queue_is_topic_lock_not_a_new_story(self) -> None:
        self.assertFalse(
            calm.news_repeats_story(
                TODAY_SIMIT["headline"], TODAY_SIMIT["body"], LIVE_SIMIT_NEWS
            ),
            "eski ngram kapısı bu canlı örneği yeni haber sanıyordu; konu kapısı ayrı olmalı",
        )
        self.assertTrue(
            calm.news_repeats_topic(
                TODAY_SIMIT["headline"], TODAY_SIMIT["body"], LIVE_SIMIT_NEWS
            )
        )
        self.assertFalse(
            calm.news_repeats_topic(
                FRESH_DAILY["headline"], FRESH_DAILY["body"], LIVE_SIMIT_NEWS
            )
        )
        self.assertTrue(
            calm.news_repeats_topic(
                "Pazar sabahı fırın önü uzadı",
                "Mahallede simit kuyruğu yine uzadı.",
                LIVE_SIMIT_NEWS,
            ),
            "konu yalnız gövdede kalsa da simit kilidi sürmeli",
        )

    def test_daily_must_not_retell_open_weekly_event(self) -> None:
        weekly = LIVE_SIMIT_NEWS[3]
        self.assertTrue(
            calm.daily_echoes_weekly(
                TODAY_SIMIT["headline"], TODAY_SIMIT["body"], weekly
            )
        )
        self.assertFalse(
            calm.daily_echoes_weekly(
                FRESH_DAILY["headline"], FRESH_DAILY["body"], weekly
            )
        )
        self.assertNotIn("kaldı", calm.news_topic_tokens(FRESH_DAILY["headline"]))
        self.assertNotIn("kaldı", calm.news_topic_tokens(weekly["headline"]))
        self.assertFalse(
            calm.daily_echoes_weekly(
                "Tramvay sinyal yenilemesi",
                "Kavşak ışıkları senkronize edildi, geçiş süresi iki dakika kısaldı.",
                {
                    "headline": "Su kesintisi uyarısı",
                    "body": "Ana boru yenilemesi yüzünden üç sokakta öğleden sonra basınç düştü.",
                    "news_pending": False,
                },
            ),
            "haftalık gövdedeki genel fiil günlük başka haberi yankı saymamalı",
        )

    def test_weather_claim_must_match_calendar(self) -> None:
        snow = {"condition": "kar", "temp_c": -1}
        cloud = {"condition": "bulutlu", "temp_c": 1}
        self.assertTrue(
            calm.news_contradicts_weather(
                "Kar altında simit kuyruğu",
                "Kar yağışına rağmen uzun kuyruklar oluştu.",
                cloud,
            )
        )
        self.assertFalse(
            calm.news_contradicts_weather(
                "Kar altında vapur seferi",
                "Kar yağışı iskele tahtasını beyaza kesti.",
                snow,
            )
        )
        self.assertTrue(
            calm.news_contradicts_weather(
                "Güneşli pazarda çiçek",
                "Güneşli havada tezgâhlar erken açıldı.",
                snow,
            )
        )

    def test_weekly_bias_covers_full_iso_week(self) -> None:
        cal = {
            "weekly_event": {
                "day": "2026-12-21",
                "tier": "weekly",
                "effects": calm.clamp_axes("weekly", {"social": 0.1}),
            }
        }
        self.assertEqual(calm.WEEKLY_BIAS_DAYS, 7)
        self.assertEqual(calm.active_event_bias(cal, "2026-12-27")["social"], 0.1)
        self.assertEqual(
            calm.active_event_bias(cal, "2026-12-28"),
            {"social": 0.0, "rest": 0.0, "spend": 0.0},
        )

    def test_live_chips_drop_expired_price_shock(self) -> None:
        effects = {
            "thought": ["world_news", "dünya baskısı", -3],
            "social_bias": 0.05,
            "inflation_shock": 0.022,
            "market_force": "bull",
        }
        stale = calm.touch_chips(effects)
        self.assertIn("Fiyatlar sert", stale)
        live = calm.live_touch_chips(effects, {"inflation_shock": 0.0, "outage": False})
        self.assertNotIn("Fiyatlar sert", live)
        self.assertIn("Piyasa yükseliş", live)
        still = calm.live_touch_chips(effects, {"inflation_shock": 0.022, "outage": False})
        self.assertIn("Fiyatlar sert", still)

    def test_prompt_separates_daily_paper_from_weekly_card(self) -> None:
        self.assertIn("çelişmesin", calm.NEWS_SYSTEM)
        self.assertNotIn("devamını veya mahalledeki izini yaz", calm.NEWS_SYSTEM)
        self.assertIn("günlük gazete haftalık olayın kopyası değildir", calm.NEWS_SYSTEM.lower())


class WorldNewsPublishTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "world.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _seed_live_week(self, day: str = "2026-12-27") -> None:
        self.w.ensure_world_day("2026-12-21")
        cal = self.w._calendar()
        weekly = LIVE_SIMIT_NEWS[3]
        cal["weekly_event"] = {
            **weekly,
            "news_pending": False,
            "effects": {"social_bias": 0.05, "inflation_shock": 0.022},
            "axes": {},
        }
        cal["news"] = [dict(row) for row in LIVE_SIMIT_NEWS]
        cal["last_weekly_week"] = calm.iso_week_key("2026-12-21")
        cal["sim_day"] = "2026-12-26"
        self.w.data["calendar"] = cal
        self.w.ensure_world_day(day)

    def test_live_simit_daily_stays_pending(self) -> None:
        self._seed_live_week()
        client = ScriptedClient([TODAY_SIMIT, TODAY_SIMIT, TODAY_SIMIT])
        res = self.w.generate_world_news("2026-12-27", client)
        self.assertEqual(res["status"], "pending")
        self.assertIn(res.get("reason"), ("repeated_topic", "echoes_weekly"))
        self.assertTrue(self.w._calendar()["daily_bulletin"]["news_pending"])
        self.assertGreaterEqual(len(client.prompts), 2)
        self.assertIn("banned_topics", client.prompts[0])

    def test_fresh_daily_publishes_beside_open_weekly(self) -> None:
        self._seed_live_week()
        client = ScriptedClient([FRESH_DAILY])
        res = self.w.generate_world_news("2026-12-27", client)
        self.assertEqual(res["status"], "published")
        daily = self.w._calendar()["daily_bulletin"]
        self.assertEqual(daily["headline"], FRESH_DAILY["headline"])
        self.assertFalse(daily["news_pending"])

    def test_weather_mismatch_stays_pending(self) -> None:
        self.w.ensure_world_day("2026-12-27")  # bulutlu
        client = ScriptedClient([
            {
                "headline": "Kar altında vapur seferleri aksadı",
                "body": "Kar yağışı iskele tahtasını örttü, sabah seferleri seyreldi.",
                "axes": {},
            },
            {
                "headline": "Kar altında vapur seferleri aksadı",
                "body": "Kar yağışı iskele tahtasını örttü, sabah seferleri seyreldi.",
                "axes": {},
            },
            {
                "headline": "Kar altında vapur seferleri aksadı",
                "body": "Kar yağışı iskele tahtasını örttü, sabah seferleri seyreldi.",
                "axes": {},
            },
        ])
        res = self.w.generate_world_news("2026-12-27", client)
        self.assertEqual(res["status"], "pending")
        self.assertEqual(res.get("reason"), "weather_mismatch")

    def test_unpublished_daily_survives_day_roll(self) -> None:
        self.w.ensure_world_day("2026-12-20")
        daily = self.w._calendar()["daily_bulletin"]
        self.assertTrue(daily["news_pending"])
        self.w.ensure_world_day("2026-12-21")
        news = self.w._calendar().get("news") or []
        missed = [n for n in news if n.get("day") == "2026-12-20"]
        self.assertTrue(missed, "yayımlanmayan 20 Aralık gazetesi arşivden silinmemeli")
        self.assertTrue(missed[0].get("news_pending"))
        self.assertEqual(self.w._calendar()["daily_bulletin"]["day"], "2026-12-21")

    def test_topic_lock_then_fresh_retry_publishes(self) -> None:
        self._seed_live_week()
        client = ScriptedClient([TODAY_SIMIT, FRESH_DAILY])
        res = self.w.generate_world_news("2026-12-27", client)
        self.assertEqual(res["status"], "published")
        self.assertEqual(len(client.prompts), 2)
        self.assertIn("previous_error", client.prompts[1])
        self.assertEqual(
            self.w._calendar()["daily_bulletin"]["headline"], FRESH_DAILY["headline"]
        )

    def test_seven_day_simit_llm_cannot_relock_topic(self) -> None:
        """Aynı konuyu her gün yeni cümleyle yazan LLM gazeteyi kilitleyemesin."""
        self._seed_live_week("2026-12-21")
        start = calm.parse_day("2026-12-21")
        variants = [
            ("Simitçi kepenk indirdi", "Mahalle simitçileri zam yüzünden tezgâh açmadı."),
            ("Simit kuyruğu uzadı", "Fırın önünde taze simit bekleyenler sokağa taştı."),
            ("Simit krizi sertleşti", "Simitçi esnafı direnişi sürdürüyor, kahvaltı bulunamadı."),
            ("Simit kokusu geri geldi", "Krizin ardından fırınlar yeniden simit çıkardı."),
            ("Kar altında simit bitti", "Kar yağışında simit kuyruğu açılır açılmaz tükendi."),
            ("Pazar simit kuyruğu", "Hafta sonu fırın önünde simit kuyruğu uzadı."),
            ("Simit tezgâhı boş", "Cadde üzerindeki simit tezgâhları yine açılmadı."),
        ]
        published = 0
        for i, (headline, body) in enumerate(variants):
            day = (start + timedelta(days=i)).isoformat()
            self.w.ensure_world_day(day)
            cal = self.w._calendar()
            payloads = []
            if (cal.get("weekly_event") or {}).get("news_pending"):
                payloads.append({
                    "headline": "Limanda vinç değişimi",
                    "body": "Dev sarı vinç gece römorkörle çekilip rıhtımın ucuna kuruldu.",
                    "axes": {},
                })
            payloads.extend([
                {"headline": headline, "body": body, "axes": {}},
                {"headline": headline, "body": body, "axes": {}},
                {"headline": headline, "body": body, "axes": {}},
            ])
            res = self.w.generate_world_news(day, ScriptedClient(payloads))
            daily = self.w._calendar()["daily_bulletin"]
            if daily.get("news_pending"):
                continue
            published += 1
            blob = f"{daily.get('headline')} {daily.get('body')}".lower()
            self.assertNotIn("simit", blob)
        self.assertEqual(published, 0)

    def test_weekly_publish_survives_failed_daily(self) -> None:
        """Haftalık olay yazıldıysa günlük gazete takılsa da durum published kalmalı."""
        day = "2026-12-28"
        self.w.ensure_world_day(day)
        cal = self.w._calendar()
        cal["weekly_event"] = {
            "day": day, "tier": "weekly", "headline": "", "body": "",
            "effects": {}, "axes": {}, "news_pending": True,
        }
        cal["active_event"] = cal["weekly_event"]
        cal["daily_bulletin"] = {
            "day": day, "tier": "daily", "headline": "", "body": "",
            "effects": {}, "axes": {}, "news_pending": True,
        }
        self.w.data["calendar"] = cal
        client = ScriptedClient([
            {
                "headline": "Karaköy rıhtımında buzlanma kazalara yol açtı",
                "body": "Sabah ayazında rıhtım kayganlaştı, birkaç yaya düşerek yaralandı.",
                "axes": {"mood": -1},
            },
            {"headline": "", "body": "", "axes": {}},
            {"headline": "", "body": "", "axes": {}},
            {"headline": "", "body": "", "axes": {}},
        ])
        res = self.w.generate_world_news(day, client)
        weekly = self.w._calendar()["weekly_event"]
        daily = self.w._calendar()["daily_bulletin"]
        self.assertFalse(weekly.get("news_pending"))
        self.assertTrue(weekly.get("headline"))
        self.assertTrue(daily.get("news_pending"))
        self.assertEqual(res["status"], "published")
        headlines = [row.get("headline") for row in (res.get("all") or [])]
        self.assertIn(weekly["headline"], headlines)


if __name__ == "__main__":
    unittest.main()
