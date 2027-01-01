#!/usr/bin/env python3
"""Yaşam kararı: kısa paket, kısmi gün, hayat kapısı yok.

Çalıştırma: python3 tools/director/test_life_mind.py
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import life_mind as lm  # noqa: E402
import validate_agenda as va  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)
CHAR = {
    "agent_id": "desp-cast-01",
    "name": "Haldun",
    "traits": {},
}


class FakeClient:
    model = "fake"

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.users: list[str] = []
        self.systems: list[str] = []

    def complete(self, system: str, user: str, category: str = "general") -> str:
        self.systems.append(system)
        self.users.append(user)
        if not self.replies:
            raise RuntimeError("no more replies")
        return self.replies.pop(0)


def _brief(**kw) -> dict:
    base = {
        "now_min": 175,
        "now_clock": "02:55",
        "asleep": True,
        "body_now": {"hunger": 40, "energy": 100, "hygiene": 80, "bladder": 50, "fun": 80, "social": 80},
        "illness": 18,
        "health": 68,
        "sleep_debt_min": 0,
        "money": 4000,
        "food_stock": [],
        "digest": "Dün erken yattı.",
        "intention": "",
    }
    base.update(kw)
    return base


RICH_CHAR = {
    "agent_id": "desp-cast-01",
    "name": "Haldun Fikret",
    "traits": {"chronotype": 0.22, "orderliness": 0.61, "gregariousness": 0.28},
    "portrait": "Mahallede erken kalkar, işini evden yürütür.",
    "values_text": ["ölçülülüğü önemseyen"],
    "passions": ["muzik", "spor"],
}


def _rich_world(**kw) -> dict:
    world = {
        "now_clock": "06:10",
        "body_now": {"hunger": 57, "energy": 91, "hygiene": 95, "bladder": 69, "fun": 93, "social": 89},
        "illness": 0,
        "health": 64,
        "sleep_debt_min": -120,
        "money": 4554,
        "debt": 0,
        "food_stock": [{"item": "zeytin", "portions": 2}],
        "age": 22,
        "life_stage": "genç_yetişkin",
        "retired": False,
        "mood": 60,
        "career": {
            "status": "employed",
            "title": "Bellek Ayıklama Uzmanı",
            "employer": "Mnemosyne Veri Arıtma",
            "shift": "gündüz",
            "skill_name": "Veri Arıtma",
            "description": "Eski disklerdeki silinmiş anıları ayıklar.",
        },
        "life_goal": {
            "status": "active",
            "title": "Zihinsel Sükunet ve Denge",
            "why": "Stresin zihnimi yormasını engellemek istiyorum.",
        },
        "pet": {"name": "Mırnav", "species": "balık", "stage": "yetişkin"},
        "passions": ["muzik", "spor"],
        "last_sleep": {"asleep": 480, "bedtime_min": 1318, "day": "2026-12-29"},
        "last_bedtime_clock": "21:58",
        "sleep_last3": {"nights": 3, "avg_asleep_min": 450, "short_nights": 0},
        "guidance": {
            "wake_pref_min": 453,
            "sleep_pref_min": 1318,
            "wake_clock": "07:33",
            "sleep_clock": "21:58",
        },
        "memory_retrieval": {
            "bond_notes": [{"peer": "Refik Taner", "note": "puzzle ve Mırnav konuşuyorlar"}],
            "life_goal": "Zihinsel Sükunet ve Denge (85%)",
        },
        "world": {"calendar": {"season": "kış", "weekend": False}},
        "rent_due_in_days": 3,
        "rent_amount": 5007,
    }
    world.update(kw)
    return world


class BriefTests(unittest.TestCase):
    def test_brief_knows_the_whole_character_before_planning(self) -> None:
        world = _rich_world()
        brief = lm.make_brief(
            RICH_CHAR, "2026-12-30", 370, world, "Dün Mırnav ile ilgilendi, Refik'e yazdı.",
            asleep=False,
        )
        text = lm.brief_text(RICH_CHAR, "2026-12-30", brief, CATALOG)
        for needle in (
            "Haldun Fikret",
            "Mahallede erken kalkar",
            "muzik",
            "spor",
            "ölçülülüğü önemseyen",
            "22",
            "genç_yetişkin",
            "Bellek Ayıklama Uzmanı",
            "gündüz",
            "Veri Arıtma",
            "Zihinsel Sükunet ve Denge",
            "Mırnav",
            "balık",
            "07:33",
            "21:58",
            "Refik Taner",
            "kış",
            "Dün Mırnav ile ilgilendi",
        ):
            self.assertIn(needle, text, needle)
        self.assertNotIn("0.22", text)
        self.assertNotIn("anti_repeat", text.lower())
        self.assertIn("kim olduğunu", lm.SYSTEM_PROMPT.lower())

    def test_brief_is_short_and_has_body_not_full_world_dump(self) -> None:
        text = lm.brief_text(CHAR, "2026-12-29", _brief(), CATALOG)
        low = text.lower()
        self.assertIn("02:55", text)
        self.assertIn("enerji", low)
        self.assertIn("100", text)
        self.assertNotIn("anti_repeat", low)
        self.assertLessEqual(len(text), lm.MAX_BRIEF_CHARS)
        self.assertIn("latin", lm.SYSTEM_PROMPT)
        self.assertIn("katalogdaki", lm.SYSTEM_PROMPT)
        self.assertNotIn("kitap/Sofa", text)
        self.assertNotIn("uyu/Bed", text)
        self.assertIn('"id": "kitap"', text)
        self.assertIn("slash", lm.SYSTEM_PROMPT.lower())
        self.assertIn('intent="sleep"', lm.SYSTEM_PROMPT)
        self.assertIn("uyu", lm.SYSTEM_PROMPT)
        self.assertIn('"why"', lm.SYSTEM_PROMPT)
        self.assertIn("neden", lm.SYSTEM_PROMPT.lower())
        self.assertIn('"why"', lm.OPEN_SYSTEM_PROMPT)


class DecideTests(unittest.TestCase):
    def test_asleep_character_can_choose_to_wake(self) -> None:
        reply = json.dumps({
            "intention": "Kalkıp güne bakacağım.",
            "blocks": [
                {"start_min": 175, "dur_min": 20, "intent": "uyanma", "ai": "none",
                 "atoms": ["yika"], "note": "Uyandım, yüzümü yıkıyorum."},
                {"start_min": 195, "dur_min": 30, "intent": "meal", "ai": "none",
                 "atoms": ["ye_masa"], "note": "Karnım acıktı, bir şeyler yiyeceğim."},
            ],
        }, ensure_ascii=False)
        client = FakeClient([reply])
        wire, meta = lm.decide(CHAR, "2026-12-29", 175, _brief(), CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertIsNotNone(wire)
        self.assertGreaterEqual(len(wire["blocks"]), 2)
        self.assertNotEqual(wire["blocks"][0]["intent"], "sleep")

    def test_asleep_character_can_choose_to_keep_sleeping(self) -> None:
        reply = json.dumps({
            "intention": "",
            "blocks": [
                {"start_min": 175, "dur_min": 90, "intent": "sleep", "ai": "none",
                 "atoms": ["uyu"], "note": "Hâlâ uykum var, biraz daha yatacağım."},
            ],
        }, ensure_ascii=False)
        client = FakeClient([reply])
        wire, meta = lm.decide(CHAR, "2026-12-29", 175, _brief(), CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(wire["blocks"][0]["intent"], "sleep")
        self.assertEqual(wire["why"], "Hâlâ uykum var, biraz daha yatacağım.")

    def test_decision_keeps_the_written_reason(self) -> None:
        reply = json.dumps({
            "intention": "Biraz daha uyuyacağım.",
            "why": "Sağlığım düşük, dinlenmeden kalkmak istemiyorum.",
            "blocks": [
                {"start_min": 175, "dur_min": 90, "intent": "sleep", "ai": "none",
                 "atoms": ["uyu"], "note": "Biraz daha yatacağım."},
            ],
        }, ensure_ascii=False)
        wire, meta = lm.decide(CHAR, "2026-12-29", 175, _brief(), CATALOG, FakeClient([reply]))
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(wire["why"], "Sağlığım düşük, dinlenmeden kalkmak istemiyorum.")

    def test_turkish_uyu_sleep_block_is_playable_without_clipping(self) -> None:
        reply = json.dumps({
            "intention": "Yatıyorum.",
            "blocks": [
                {"start_min": 1320, "dur_min": 120, "intent": "uyu", "ai": "none",
                 "atoms": ["uyu"], "note": "Saat 22:00, yatıyorum."},
            ],
        }, ensure_ascii=False)
        client = FakeClient([reply])
        brief = _brief(now_min=1320, now_clock="22:00", asleep=False)
        wire, meta = lm.decide(CHAR, "2026-12-29", 1320, brief, CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertIsNotNone(wire)
        self.assertEqual(wire["blocks"][0]["atoms"], ["uyu"])
        self.assertEqual(wire["blocks"][0]["dur_min"], 120)

    def test_long_uyu_atom_sleep_is_not_clipped_to_480(self) -> None:
        reply = json.dumps({
            "intention": "Uzun uyku.",
            "blocks": [
                {"start_min": 120, "dur_min": 600, "intent": "gece_uykusu", "ai": "none",
                 "atoms": ["uyu"], "note": "Hâlâ uykum var."},
            ],
        }, ensure_ascii=False)
        client = FakeClient([reply])
        brief = _brief(now_min=120, now_clock="02:00", asleep=True)
        wire, meta = lm.decide(CHAR, "2026-12-29", 120, brief, CATALOG, client)
        self.assertEqual(meta["source"], "llm", meta)
        self.assertIsNotNone(wire)
        self.assertEqual(wire["blocks"][0]["dur_min"], 600)

    def test_life_gate_does_not_reject_all_day_rest_choice(self) -> None:
        # Hayat kapısı yok: karakter dinlenmeyi seçerse cihaz fiziği yeterliyse kabul.
        reply = json.dumps({
            "intention": "Bugün dinleneceğim.",
            "blocks": [
                {"start_min": 600, "dur_min": 120, "intent": "dinlenme", "ai": "none",
                 "atoms": ["dinlen"], "note": "Halsizim, koltukta dinleniyorum."},
            ],
        }, ensure_ascii=False)
        client = FakeClient([reply])
        brief = _brief(now_min=600, now_clock="10:00", asleep=False,
                       body_now={"hunger": 50, "energy": 28, "hygiene": 70, "bladder": 60, "fun": 40, "social": 50})
        wire, meta = lm.decide(CHAR, "2026-12-29", 600, brief, CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(wire["blocks"][0]["intent"], "dinlenme")

    def test_catalog_label_with_room_is_read_as_atom_id(self) -> None:
        reply = json.dumps({
            "intention": "Okuyacağım.",
            "blocks": [
                {"start_min": 600, "dur_min": 40, "intent": "okuma", "ai": "none",
                 "atoms": ["kitap/Sofa"], "note": "Kanepeye oturup kitap okuyorum."},
            ],
        }, ensure_ascii=False)
        client = FakeClient([reply])
        brief = _brief(now_min=600, now_clock="10:00", asleep=False)
        wire, meta = lm.decide(CHAR, "2026-12-29", 600, brief, CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(wire["blocks"][0]["atoms"], ["kitap"])

    def test_unknown_atom_is_retried_then_pending(self) -> None:
        bad = json.dumps({
            "blocks": [
                {"start_min": 600, "dur_min": 20, "intent": "is", "ai": "none",
                 "atoms": ["uzay_gemisi"], "note": "Çalışıyorum."},
            ],
        }, ensure_ascii=False)
        client = FakeClient([bad, bad])
        brief = _brief(now_min=600, now_clock="10:00", asleep=False)
        wire, meta = lm.decide(CHAR, "2026-12-29", 600, brief, CATALOG, client)
        self.assertIsNone(wire)
        self.assertEqual(meta["source"], "pending")

    def test_daily_quota_is_pending_without_retry_storm(self) -> None:
        import llm_resilience as lr

        class QuotaClient:
            model = "fake"

            def __init__(self) -> None:
                self.calls = 0

            def complete(self, system: str, user: str, category: str = "general") -> str:
                self.calls += 1
                raise lr.DailyQuotaCooldownError("daily quota")

        client = QuotaClient()
        brief = _brief(now_min=600, now_clock="10:00", asleep=False)
        wire, meta = lm.decide(CHAR, "2026-12-29", 600, brief, CATALOG, client)
        self.assertIsNone(wire)
        self.assertEqual(meta["source"], "pending")
        self.assertEqual(meta["reason"], "daily_quota")
        self.assertEqual(client.calls, 1)

    def test_no_client_is_pending(self) -> None:
        wire, meta = lm.decide(CHAR, "2026-12-29", 175, _brief(), CATALOG, None)
        self.assertIsNone(wire)
        self.assertEqual(meta["reason"], "no_llm_config")


class DecisionScheduleTests(unittest.TestCase):
    def test_asleep_all_day_plan_is_asked_again(self) -> None:
        agenda = {
            "day": "2026-12-29",
            "agent_id": "desp-cast-01",
            "blocks": [
                {"start_min": 175, "dur_min": 1265, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.assertTrue(lm.needs_decision(agenda, 175, asleep=True, last_ask_min=None))
        self.assertFalse(lm.needs_decision(agenda, 200, asleep=True, last_ask_min=175))
        self.assertTrue(lm.needs_decision(agenda, 265, asleep=True, last_ask_min=175))

    def test_new_day_asks_even_if_yesterday_last_ask_is_late(self) -> None:
        # Gece yarısından sonra dakika küçülür; dünkü 22:35 sorusu bugünü kilitlemesin.
        self.assertTrue(lm.needs_decision(None, 5, asleep=True, last_ask_min=1355))
        self.assertTrue(lm.needs_decision(None, 480, asleep=False, last_ask_min=1355))

    def test_short_awake_stretch_is_not_asked_again_until_it_ends(self) -> None:
        agenda = {
            "day": "2026-12-29",
            "agent_id": "desp-cast-01",
            "blocks": [
                {"start_min": 1021, "dur_min": 15, "intent": "nefes", "ai": "none", "atoms": ["nefes"]},
                {"start_min": 1036, "dur_min": 25, "intent": "dinlen", "ai": "none", "atoms": ["dinlen"]},
            ],
        }
        self.assertFalse(lm.needs_decision(agenda, 1022, asleep=False, last_ask_min=1021))
        self.assertFalse(lm.needs_decision(agenda, 1050, asleep=False, last_ask_min=1021))
        self.assertTrue(lm.needs_decision(agenda, 1061, asleep=False, last_ask_min=1021))

    def test_asleep_plan_from_is_now_not_sleep_end(self) -> None:
        agenda = {
            "blocks": [
                {"start_min": 175, "dur_min": 1265, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.assertEqual(lm.plan_from_minute(agenda, 175, asleep=True), 175)


class MergeTests(unittest.TestCase):
    def test_merge_keeps_lived_past_and_appends_future(self) -> None:
        day = {
            "day": "2026-12-29",
            "agent_id": "desp-cast-01",
            "blocks": [
                {"start_min": 100, "dur_min": 40, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
                {"start_min": 140, "dur_min": 40, "intent": "hobi", "ai": "none", "atoms": ["kitap"]},
            ],
        }
        stretch = {
            "day": "2026-12-29",
            "agent_id": "desp-cast-01",
            "blocks": [
                {"start_min": 180, "dur_min": 30, "intent": "hobi", "ai": "none", "atoms": ["muzik"]},
            ],
        }
        merged = lm.merge_day(day, stretch, minute=180)
        starts = [int(b["start_min"]) for b in merged["blocks"]]
        self.assertEqual(starts, [100, 140, 180])

    def test_merge_cuts_in_progress_sleep_when_waking(self) -> None:
        day = {
            "day": "2026-12-29",
            "agent_id": "desp-cast-01",
            "blocks": [
                {"start_min": 175, "dur_min": 1265, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        stretch = {
            "day": "2026-12-29",
            "agent_id": "desp-cast-01",
            "blocks": [
                {"start_min": 265, "dur_min": 25, "intent": "uyanma", "ai": "none", "atoms": ["yika"]},
            ],
        }
        merged = lm.merge_day(day, stretch, minute=265)
        blocks = merged["blocks"]
        self.assertEqual(blocks[0]["intent"], "sleep")
        self.assertEqual(int(blocks[0]["start_min"]) + int(blocks[0]["dur_min"]), 265)
        self.assertEqual(blocks[1]["intent"], "uyanma")
        self.assertEqual(int(blocks[1]["start_min"]), 265)

    def test_sleep_join_keeps_each_reason(self) -> None:
        day = {
            "day": "2026-12-31",
            "agent_id": "desp-cast-02",
            "life": True,
            "blocks": [
                {"start_min": 0, "dur_min": 600, "intent": "sleep", "ai": "none",
                 "atoms": ["uyu"], "note": "Gece yarısı, uyuyorum."},
            ],
            "reasons": [{"min": 9, "text": "Gece vardiyası öncesi dinleniyorum."}],
        }
        stretch = {
            "day": "2026-12-31",
            "agent_id": "desp-cast-02",
            "why": "Sağlığım düşük, biraz daha yatacağım.",
            "blocks": [
                {"start_min": 600, "dur_min": 80, "intent": "sleep", "ai": "none",
                 "atoms": ["uyu"], "note": "Biraz daha uyuyacağım."},
            ],
        }
        merged = lm.merge_day(day, stretch, minute=600)
        self.assertEqual(len(merged["blocks"]), 1)
        self.assertEqual(merged["blocks"][0]["note"], "Sağlığım düşük, biraz daha yatacağım.")
        self.assertEqual(
            [r["text"] for r in merged["reasons"]],
            ["Gece vardiyası öncesi dinleniyorum.", "Sağlığım düşük, biraz daha yatacağım."],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
