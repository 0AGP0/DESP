#!/usr/bin/env python3
"""L1 uyku muhasebesi testleri (§13.3). LLM yok; geçici durum dosyaları.

Çalıştırma:  python3 tools/director/test_sleep.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import messaging as ms  # noqa: E402
import sleep_model as slm  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


def make_agenda(wake: int, bed: int, extra: list[dict] | None = None) -> dict:
    """Uyanma → iş → 2 öğün → yatış. Yatış bloğu gün sonuna kadar sürer."""
    blocks = [
        {"start_min": wake, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
        {"start_min": 600, "dur_min": 240, "intent": "work_desk", "ai": "surf", "atoms": ["ders", "pc_surf"]},
        {"start_min": 900, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
        {"start_min": 960, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
        {"start_min": 1040, "dur_min": 60, "intent": "leisure", "ai": "none", "atoms": ["dizi", "dinlen"]},
        {"start_min": bed, "dur_min": 1440 - bed, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
    ]
    if extra:
        blocks.extend(extra)
    return {"day": "2026-12-01", "agent_id": "x", "blocks": blocks}


class SleepModelTests(unittest.TestCase):
    def test_sleep_window_from_agenda(self) -> None:
        win = slm.sleep_window(make_agenda(wake=450, bed=1410))
        self.assertEqual(win, {"bedtime": 1410, "wake": 450, "awake_min": 960})

    def test_sleep_window_none_without_sleep_block(self) -> None:
        a = make_agenda(450, 1410)
        a["blocks"] = [b for b in a["blocks"] if b["intent"] != "sleep"]
        self.assertIsNone(slm.sleep_window(a))

    def test_uyu_atom_counts_as_sleep_even_if_intent_is_turkish(self) -> None:
        a = {
            "day": "2026-12-29",
            "agent_id": "x",
            "blocks": [
                {"start_min": 90, "dur_min": 360, "intent": "gece_uykusu", "ai": "none", "atoms": ["uyu"]},
                {"start_min": 450, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["yika"]},
                {"start_min": 1380, "dur_min": 60, "intent": "uyu", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.assertEqual(slm.first_awake_min(a), 450)
        win = slm.sleep_window(a)
        self.assertEqual(win, {"bedtime": 1380, "wake": 450, "awake_min": 930})

    def test_garbage_start_min_does_not_crash_sleep_window(self) -> None:
        a = {
            "blocks": [
                {"intent": None, "atoms": None, "start_min": "x", "dur_min": 5},
                {"start_min": 450, "dur_min": 30, "intent": "uyanma", "atoms": ["yika"]},
                {"start_min": 1380, "dur_min": 60, "intent": "sleep", "atoms": ["uyu"]},
            ]
        }
        self.assertEqual(slm.first_awake_min(a), 450)
        self.assertEqual(slm.sleep_window(a), {"bedtime": 1380, "wake": 450, "awake_min": 930})

    def test_morning_sleep_remnant_is_not_tonight_bedtime(self) -> None:
        a = {
            "day": "2026-12-29",
            "agent_id": "x",
            "blocks": [
                {"start_min": 175, "dur_min": 90, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                {"start_min": 265, "dur_min": 25, "intent": "uyanma", "ai": "none", "atoms": ["yika"]},
            ],
        }
        win = slm.sleep_window(a)
        self.assertIsNone(win)
        self.assertEqual(slm.first_awake_min(a), 265)

    def test_sleep_only_agenda_does_not_invent_wake_from_bedtime(self) -> None:
        a = {
            "day": "2026-12-29",
            "agent_id": "x",
            "blocks": [{
                "start_min": 175,
                "dur_min": 1265,
                "intent": "sleep",
                "ai": "none",
                "atoms": ["uyu"],
            }],
        }
        self.assertIsNone(slm.sleep_window(a))

    def test_night_shift_wake_is_first_awake_block(self) -> None:
        a = {
            "day": "2026-12-29",
            "agent_id": "x",
            "blocks": [
                {"start_min": 80, "dur_min": 25, "intent": "hijyen", "ai": "none", "atoms": ["tuvalet"]},
                {"start_min": 480, "dur_min": 960, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        win = slm.sleep_window(a)
        self.assertEqual(win, {"bedtime": 480, "wake": 80, "awake_min": 400})

    def test_time_in_bed_crosses_midnight(self) -> None:
        self.assertEqual(slm.time_in_bed(1380, 450), 60 + 450)

    def test_time_in_bed_is_capped(self) -> None:
        self.assertEqual(slm.time_in_bed(1080, 1400), slm.TIB_CAP)

    def test_efficiency_penalties_and_clamp(self) -> None:
        self.assertEqual(slm.efficiency(False, False, 0, 0), 0.95)
        self.assertEqual(slm.efficiency(True, False, 0, 0), 0.90)
        self.assertEqual(slm.efficiency(False, True, 0, 0), 0.87)
        self.assertEqual(slm.efficiency(False, False, 60, 0), 0.85)
        self.assertEqual(slm.efficiency(False, False, 0, 50), 0.90)
        self.assertEqual(slm.efficiency(True, True, 60, 50), slm.EFF_MIN)

    def test_naps_capped_per_block_and_count(self) -> None:
        a = {"blocks": [
            {"start_min": 800, "dur_min": 120, "intent": "nap", "atoms": ["uyu"]},
            {"start_min": 900, "dur_min": 60, "intent": "sekerleme", "atoms": ["uyu"]},
            {"start_min": 1000, "dur_min": 60, "intent": "nap", "atoms": ["uyu"]},
        ]}
        # 120 → 90 (cap), 60, üçüncü blok sayılmaz (en fazla 2)
        self.assertEqual(slm.naps_minutes(a), 90 + 60)

    def test_pre_sleep_flags_screen_and_late_caffeine(self) -> None:
        bed = 1410
        screen = {"blocks": [{"start_min": 1370, "dur_min": 30, "intent": "leisure", "atoms": ["pc_surf"]}]}
        early_screen = {"blocks": [{"start_min": 600, "dur_min": 30, "intent": "leisure", "atoms": ["pc_surf"]}]}
        late_coffee = {"blocks": [{"start_min": 1000, "dur_min": 30, "intent": "break", "atoms": ["kahve"]}]}
        early_coffee = {"blocks": [{"start_min": 900, "dur_min": 30, "intent": "break", "atoms": ["kahve"]}]}
        self.assertTrue(slm.pre_sleep_flags(screen, bed)["screen"])
        self.assertFalse(slm.pre_sleep_flags(early_screen, bed)["screen"])
        self.assertTrue(slm.pre_sleep_flags(late_coffee, bed)["caffeine"])
        self.assertFalse(slm.pre_sleep_flags(early_coffee, bed)["caffeine"])

    def test_tier_thresholds(self) -> None:
        self.assertEqual(slm.tier_for(0).name, "normal")
        self.assertEqual(slm.tier_for(150).name, "yorgun")
        self.assertEqual(slm.tier_for(350).name, "uykusuz")
        self.assertEqual(slm.tier_for(700).name, "bitkin")

    def test_energy_target_and_rate_limit(self) -> None:
        self.assertEqual(slm.energy_target(0, 600, 0), 100)
        self.assertEqual(slm.energy_target(500, 600, 0), 50)
        self.assertEqual(slm.energy_target(0, 1100, 0), 90)  # uyanıklık > 17 sa
        self.assertEqual(slm.energy_step(100, 40), 80)       # düşüş en fazla −20
        self.assertEqual(slm.energy_step(40, 100), 65)       # yükseliş en fazla +25

    def test_sleep_need_clamps_not_slot_hash(self) -> None:
        self.assertEqual(slm.clamp_sleep_need(100), 390)
        self.assertEqual(slm.clamp_sleep_need(900), 480)
        self.assertEqual(slm.clamp_sleep_need(430), 430)


class SleepWorldTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self._tmp.name) / "world.json")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, aid: str, agenda: dict, days: int, start_day: int = 1, need: int | None = None,
             debt: int | None = None) -> list[dict]:
        ag = self.w.get_agent(aid, aid, "night_owl")
        if need is not None:
            ag["sleep_need_min"] = need
        if debt is not None:
            ag["sleep_debt_min"] = debt
        out = []
        traits = {"work_drive": 0.5, "spending_drive": 0.2}
        for d in range(start_day, start_day + days):
            day = f"2026-12-{d:02d}" if d <= 31 else f"2027-01-{d - 31:02d}"
            self.w.step_day(aid, day, traits=traits, agenda=agenda,
                            social_contacts_today=2, catalog=CATALOG)
            # L5 sink'ler gelir olmadan parayı eritir → hastalık/uyku yan etkisi; iş geliri uygula
            self.w.apply_work_income(aid, agenda, traits=traits, day=day)
            out.append(dict(self.w.get_agent(aid)))
        return out

    def test_good_sleeper_keeps_debt_normal(self) -> None:
        hist = self._run("good", make_agenda(wake=420, bed=1380), days=30, need=420)
        self.assertTrue(all(h["sleep_tier"] == "normal" for h in hist))
        self.assertLessEqual(hist[-1]["sleep_debt_min"], 120)
        self.assertGreaterEqual(hist[-1]["needs"]["energy"], 70)

    def test_chronic_short_sleeper_builds_debt_and_tiers(self) -> None:
        # Yatış 23:30, uyanış 06:30 → yatakta 420 dk × 0,95 ≈ 399 dk uyku; ihtiyaç 450 → günde ~+51 borç
        hist = self._run("short", make_agenda(wake=390, bed=1410), days=14, need=450)
        debts = [h["sleep_debt_min"] for h in hist]
        self.assertTrue(all(b2 >= b1 for b1, b2 in zip(debts[1:], debts[2:])), debts)
        self.assertNotEqual(hist[3]["sleep_tier"], "normal")
        self.assertIn(hist[-1]["sleep_tier"], ("uykusuz", "bitkin"))
        self.assertLess(hist[-1]["needs"]["energy"], 100)

    def test_insufficient_sleep_reduces_work_income(self) -> None:
        rested = ws.WorldState(Path(self._tmp.name) / "rested.json")
        tired = ws.WorldState(Path(self._tmp.name) / "tired.json")
        agenda = make_agenda(wake=390, bed=1410)
        rested.get_agent("r", "r", "x")["sleep_debt_min"] = 0
        tired.get_agent("t", "t", "x")["sleep_debt_min"] = 700
        earned_rested = rested.apply_work_income("r", agenda, traits={"work_drive": 0.5}, day="2026-12-01")
        earned_tired = tired.apply_work_income("t", agenda, traits={"work_drive": 0.5}, day="2026-12-01")
        self.assertGreater(earned_rested, earned_tired)
        self.assertGreater(earned_tired, 0)

    def test_collapse_grants_credit_and_zero_income_that_day(self) -> None:
        aid = "collapse"
        agenda = make_agenda(wake=390, bed=1410)
        ag = self.w.get_agent(aid, aid, "night_owl")
        ag["sleep_need_min"] = 450
        ag["sleep_debt_min"] = 1150
        self.w.step_day(aid, "2026-12-01", traits={"work_drive": 0.5}, agenda=agenda, catalog=CATALOG)
        # İlk gün: önceki gece yok, borç 1150 (çöküş yok).
        self.assertFalse(self.w.get_agent(aid)["collapse_day"])
        # İkinci gün: dünkü gece hesaplanır → 1150 + ~51 ≥ 1200 → çöküş, borçtan 600 kredi düşülür.
        res = self.w.step_day(aid, "2026-12-02", traits={"work_drive": 0.5}, agenda=agenda, catalog=CATALOG)
        ag = self.w.get_agent(aid)
        self.assertTrue(ag["collapse_day"])
        self.assertEqual(ag["collapses"], 1)
        self.assertLess(ag["sleep_debt_min"], 1200)
        self.assertIn("sleep_collapse", res["events"])
        self.assertEqual(self.w.apply_work_income(aid, agenda, traits={"work_drive": 0.5}, day="2026-12-02"), 0)

    def test_collapse_day_resets_next_day(self) -> None:
        aid = "reset"
        self._run(aid, make_agenda(wake=390, bed=1410), days=1, need=450, debt=1150)
        self._run(aid, make_agenda(wake=390, bed=1410), days=1, start_day=2, need=450)
        self.assertTrue(self.w.get_agent(aid)["collapse_day"])
        self._run(aid, make_agenda(wake=390, bed=1410), days=1, start_day=3, need=450)
        self.assertFalse(self.w.get_agent(aid)["collapse_day"])

    def test_no_invented_night_without_sleep_window(self) -> None:
        agenda = {
            "day": "2026-12-27",
            "agent_id": "a1",
            "blocks": [
                {"start_min": 600, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
            ],
        }
        end = ws.WorldState._segment_end(agenda, 400, 500)
        self.assertEqual(end, 500)
        end_night = ws.WorldState._segment_end(agenda, 1300, 1400)
        self.assertEqual(end_night, 1400)

        self.w.get_agent("a1", "A", "night_owl")
        self.assertIsNone(self.w._asleep_since_abs("2026-12-27", 1410, agenda))
        self.assertFalse(self.w.agent_asleep_at("a1", 1410, None))

        self.w.get_agent("a1")["_continuity_win"] = {"bedtime": 1130, "wake": 600, "morning_only": True}
        self.assertTrue(self.w.agent_asleep_at("a1", 200, None))
        self.assertFalse(self.w.agent_asleep_at("a1", 700, None))

    def test_no_sleep_block_skips_accounting(self) -> None:
        aid = "nosleep"
        a = make_agenda(450, 1410)
        a["blocks"] = [b for b in a["blocks"] if b["intent"] != "sleep"]
        self._run(aid, a, days=3, need=450, debt=200)
        ag = self.w.get_agent(aid)
        self.assertEqual(ag["sleep_debt_min"], 200)
        self.assertIsNone(ag["last_bedtime_min"])

    def test_morning_wake_without_tonight_sleep_accounts_last_night(self) -> None:
        aid = "stretchwake"
        ag = self.w.get_agent(aid, aid, "x")
        ag["last_bedtime_min"] = 1200
        ag["pre_sleep"] = {"screen": False, "caffeine": False}
        ag["pre_sleep_naps"] = 0
        ag["sleep_need_min"] = 420
        agenda = {
            "day": "2026-12-29",
            "agent_id": aid,
            "blocks": [
                {"start_min": 175, "dur_min": 90, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                {"start_min": 265, "dur_min": 25, "intent": "uyanma", "ai": "none", "atoms": ["yika"]},
            ],
        }
        self.w.apply_sleep_for_day(aid, "2026-12-29", agenda, catalog=CATALOG)
        ag2 = self.w.get_agent(aid)
        self.assertIsNotNone(ag2.get("last_sleep"))
        self.assertEqual(ag2["last_sleep"]["time_in_bed"], slm.time_in_bed(1200, 265))
        self.assertEqual(ag2["last_bedtime_min"], 1200)

    def test_hub_style_skip_sleep_then_today_agenda(self) -> None:
        """Hub: step_day(skip_sleep) + apply_sleep_for_day(bugünün uyanışı)."""
        import sleep_model as slm
        aid = "hubsleep"
        ag = self.w.get_agent(aid, aid, "x")
        ag["last_bedtime_min"] = 1200  # dün 20:00
        ag["pre_sleep"] = {"screen": False, "caffeine": False}
        ag["pre_sleep_naps"] = 0
        ag["sleep_need_min"] = 420
        day1 = make_agenda(wake=480, bed=1380)
        day2 = make_agenda(wake=500, bed=1320)
        # Gün 1: dünya adımı uykusuz, sonra bugünün ajandasıyla uyku
        self.w.step_day(aid, "2026-12-10", traits={"work_drive": 0.5}, agenda=day1,
                        catalog=CATALOG, skip_sleep=True)
        self.assertIsNone(self.w.get_agent(aid).get("last_sleep"))
        self.w.apply_sleep_for_day(aid, "2026-12-10", day1, catalog=CATALOG)
        ls1 = self.w.get_agent(aid)["last_sleep"]
        self.assertEqual(ls1["time_in_bed"], slm.time_in_bed(1200, 480))
        self.assertEqual(self.w.get_agent(aid)["last_bedtime_min"], 1380)
        # Gün 2: dünkü yatış 1380 + bugün uyanış 500
        self.w.step_day(aid, "2026-12-11", traits={"work_drive": 0.5}, agenda=day1,
                        catalog=CATALOG, skip_sleep=True)
        self.w.apply_sleep_for_day(aid, "2026-12-11", day2, catalog=CATALOG)
        ls2 = self.w.get_agent(aid)["last_sleep"]
        self.assertEqual(ls2["time_in_bed"], slm.time_in_bed(1380, 500))
        self.assertEqual(ls2["time_in_bed"], 560)  # 1440-1380+500

    def test_screen_before_bed_lowers_next_night_efficiency(self) -> None:
        plain = make_agenda(wake=420, bed=1380)
        screen = make_agenda(wake=420, bed=1380, extra=[
            {"start_min": 1330, "dur_min": 45, "intent": "leisure", "ai": "surf", "atoms": ["pc_surf", "dizi"]},
        ])
        h1 = self._run("plain", plain, days=2, need=420)
        h2 = self._run("screen", screen, days=2, need=420)
        self.assertLess(h2[-1]["last_sleep"]["efficiency"], h1[-1]["last_sleep"]["efficiency"])

    def test_energy_recovers_for_rested_and_falls_for_chronic(self) -> None:
        """Uyku adımı enerji yazmaz; dakika integrate uyurken hedefe yaklaşır."""
        aid = "ok"
        ag = self.w.get_agent(aid, aid, "x")
        agenda = make_agenda(wake=420, bed=1380)
        ag["needs"]["energy"] = 40
        before = ag["needs"]["energy"]
        self.w.apply_sleep_for_day(aid, "2026-12-01", agenda, catalog=CATALOG)
        self.assertEqual(self.w.get_agent(aid)["needs"]["energy"], before)
        self.w.integrate_needs(aid, "2026-12-01", 1380, 1440, agenda)
        self.w.integrate_needs(aid, "2026-12-02", 0, 420, agenda)
        self.assertGreater(self.w.get_agent(aid)["needs"]["energy"], before)

    def test_sleep_history_feeds_director_last3_summary(self) -> None:
        self._run("hist", make_agenda(wake=390, bed=1410), days=10, need=480)
        ag = self.w.get_agent("hist")
        hist = ag["sleep_history"]
        self.assertEqual(len(hist), 7)  # son 7 gece tutulur
        self.assertEqual(hist[-1], ag["last_sleep"])
        self.assertEqual(hist[-1]["bedtime_min"], 1410)
        snap = self.w.snapshot_for_director("hist", traits={}, day=ag["last_sleep"]["day"])
        s3 = snap["sleep_last3"]
        self.assertEqual(s3["nights"], 3)
        self.assertEqual([n["day"] for n in s3["nights_detail"]], [h["day"] for h in hist[-3:]])
        self.assertLess(s3["avg_asleep_min"], s3["avg_need_min"])
        self.assertEqual(s3["short_nights"], 3)
        self.assertGreaterEqual(s3["debt_trend_min"], 0)
        self.assertEqual(s3["avg_bedtime_min"], 1410)
        self.assertTrue(any(n.startswith("Son 3 gece:") for n in snap["guidance"]["notes"]))

    def test_sleep_history_idempotent_per_day_and_migrates_last_sleep(self) -> None:
        import sleep_model as slm
        h = slm.push_history([], {"day": "2026-12-01", "asleep": 300})
        h = slm.push_history(h, {"day": "2026-12-01", "asleep": 320})
        self.assertEqual(len(h), 1)
        self.assertEqual(h[0]["asleep"], 320)
        self.assertIsNone(slm.recent_summary([]))
        ag = {"agent_id": "legacy", "last_sleep": {"day": "2026-12-01", "asleep": 400, "need": 420,
                                                   "efficiency": 0.9, "debt_after": 20}}
        self.w.data["agents"]["legacy"] = ag
        self.assertEqual(len(self.w.get_agent("legacy")["sleep_history"]), 1)


class SleepMessagingTests(unittest.TestCase):
    def test_night_window_is_sleep_mode_and_not_scheduled(self) -> None:
        agenda = make_agenda(wake=450, bed=1410)
        self.assertEqual(ms.activity_mode(agenda, 180), "sleep")    # gece 03:00
        self.assertEqual(ms.activity_mode(agenda, 1420), "sleep")   # 23:40
        self.assertEqual(ms.next_awake_minute(agenda, 60), 450)     # sabah uyanışına kaydır
        self.assertIsNone(ms.next_awake_minute(agenda, 1420))       # yatış sonrası bu gün yok

    def test_day_time_unaffected(self) -> None:
        agenda = make_agenda(wake=450, bed=1410)
        self.assertNotEqual(ms.activity_mode(agenda, 700), "sleep")
        self.assertEqual(ms.next_awake_minute(agenda, 700), 700)


class SleepPromptTests(unittest.TestCase):
    def test_prompt_has_no_fixed_sleep_minimum_and_defines_bedtime(self) -> None:
        import run_director as rd  # noqa: E402
        self.assertNotIn("180 dk", rd.SYSTEM_PROMPT)
        self.assertIn("sleep_pref_min", rd.SYSTEM_PROMPT)
        self.assertIn("wake_pref_min", rd.SYSTEM_PROMPT)
        self.assertNotIn("mutlak güvenlik 1080–1439", rd.SYSTEM_PROMPT)
        self.assertIn("ipucu", rd.SYSTEM_PROMPT)
        self.assertIn("dur_min uyku süresi değildir", rd.SYSTEM_PROMPT)
        self.assertIn('intent tam olarak "meal"', rd.SYSTEM_PROMPT)
        self.assertIn("sebep", rd.SYSTEM_PROMPT.lower())
        self.assertNotIn("18:00", rd.SYSTEM_PROMPT)


class LiveBugRegressionTests(unittest.TestCase):
    """Canlı probe'da bulunan hataların regresyon kilitleri (2026-12-03)."""

    def test_turkish_meal_intent_counts_via_food_atoms(self) -> None:
        # Canlı: LLM kahvalti/oglen_yemegi yazınca gün pending kalıyordu.
        ag = {
            "day": "2026-12-01",
            "agent_id": "x",
            "blocks": [
                {"start_min": 480, "dur_min": 15, "intent": "banyo", "ai": "none", "atoms": ["tuvalet", "yika"]},
                {"start_min": 500, "dur_min": 40, "intent": "kahvalti", "ai": "none", "atoms": ["kahve", "atistir"]},
                {"start_min": 600, "dur_min": 200, "intent": "work", "ai": "surf", "atoms": ["pc_surf", "ders"]},
                {"start_min": 900, "dur_min": 40, "intent": "oglen_yemegi", "ai": "none", "atoms": ["ye_masa"]},
                {"start_min": 1000, "dur_min": 80, "intent": "fun", "ai": "none", "atoms": ["dizi"]},
                {"start_min": 1200, "dur_min": 100, "intent": "sosyal", "ai": "chat", "atoms": ["tel_chat"]},
                {"start_min": 1380, "dur_min": 60, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.assertEqual(va.validate(ag, CATALOG), [])

    def test_normalize_clamps_bedtime_1440_and_past_midnight_sleep(self) -> None:
        import run_director as rd  # noqa: E402
        raw = {"blocks": [
            {"start_min": 500, "dur_min": 30, "intent": "meal", "atoms": ["ye_masa"]},
            {"start_min": 900, "dur_min": 30, "intent": "meal", "atoms": ["ye_masa"]},
            {"start_min": 1440, "dur_min": 60, "intent": "sleep", "atoms": ["uyu"]},
        ]}
        n = rd.normalize(raw, {"agent_id": "x"}, "2026-12-01", "")
        sleep = [b for b in n["blocks"] if b["intent"] == "sleep"][0]
        self.assertEqual(sleep["start_min"], 1435)
        self.assertEqual(sleep["dur_min"], 5)
        self.assertLessEqual(sleep["start_min"] + sleep["dur_min"], 1440)

    def test_normalize_trims_sleep_past_midnight(self) -> None:
        import run_director as rd  # noqa: E402
        n = rd.normalize(
            {"blocks": [{"start_min": 1420, "dur_min": 60, "intent": "sleep", "atoms": ["uyu"]}]},
            {"agent_id": "x"}, "2026-12-01", "",
        )
        sleep = n["blocks"][0]
        self.assertEqual(sleep["start_min"], 1420)
        self.assertEqual(sleep["dur_min"], 20)  # 1440-1420


class SleepValidatorTests(unittest.TestCase):
    def _blocks(self, sleep_start: int, sleep_dur: int, extra: list[dict] | None = None,
                    meals: tuple[int, int] = (1010, 1050)) -> dict:
        blocks = [
            {"start_min": 450, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
            {"start_min": 485, "dur_min": 15, "intent": "banyo", "ai": "none", "atoms": ["tuvalet", "yika"]},
            {"start_min": 600, "dur_min": 400, "intent": "work_desk", "ai": "surf", "atoms": ["ders", "pc_surf"]},
            {"start_min": meals[0], "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
            {"start_min": meals[1], "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
            {"start_min": sleep_start, "dur_min": sleep_dur, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
        ]
        if extra:
            blocks.extend(extra)
        return {"day": "2026-12-01", "agent_id": "x", "blocks": blocks}

    def test_valid_short_sleep_block_passes_without_min_duration(self) -> None:
        errs = va.validate(self._blocks(1410, 30), CATALOG)
        self.assertEqual(errs, [])
        errs = va.validate(self._blocks(1435, 5), CATALOG)
        self.assertEqual(errs, [])

    def test_day_must_end_with_sleep(self) -> None:
        extra = [{"start_min": 1100, "dur_min": 30, "intent": "leisure", "ai": "none", "atoms": ["dizi"]}]
        errs = va.validate(self._blocks(1000, 60, extra), CATALOG)
        self.assertIn("rule:day_must_end_with_sleep", errs)

    def test_bedtime_before_18_accepted_if_day_ends_with_sleep(self) -> None:
        # Yatış saati yapay zekânındır; 18:00 tabanı red nedeni değildir.
        errs = va.validate(self._blocks(1000, 60, meals=(800, 850)), CATALOG)
        self.assertFalse(any(str(e).startswith("rule:bedtime_window:") for e in errs), errs)
        self.assertFalse(any(str(e).startswith("rule:bedtime_pref:") for e in errs), errs)

    def test_ai_bedtime_1640_and_0700_are_accepted(self) -> None:
        cases = (
            (480, 1000),
            (300, 420),
        )
        rhythm = {"wake_pref_min": 450, "sleep_pref_min": 1380}
        for wake, bed in cases:
            agenda = {
                "day": "2026-12-27",
                "agent_id": "x",
                "blocks": [
                    {"start_min": wake, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
                    {"start_min": bed, "dur_min": 1440 - bed, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                ],
            }
            self.assertEqual(va.validate(agenda, CATALOG), [], bed)
            self.assertEqual(va.validate(agenda, CATALOG, rhythm=rhythm), [], bed)

    def test_past_midnight_rejected(self) -> None:
        errs = va.validate(self._blocks(1420, 60), CATALOG)
        self.assertTrue(any(e.endswith(":past_midnight") for e in errs), errs)

    def test_one_sleep_block_only(self) -> None:
        extra = [{"start_min": 800, "dur_min": 30, "intent": "sleep", "ai": "none", "atoms": ["uyu"]}]
        errs = va.validate(self._blocks(1410, 30, extra), CATALOG)
        self.assertIn("rule:one_sleep_block", errs)

    def test_normalize_extends_terminal_sleep_to_midnight_preserving_ai_bedtime(self) -> None:
        """AI yatış saatini seçer; son sleep bloğu gün sonuna (1440) tamamlanır ve 480 sınırına takılmaz."""
        import run_director as rd  # noqa: E402

        raw = {"blocks": [
            {"start_min": 485, "dur_min": 30, "intent": "meal", "atoms": ["ye_masa"]},
            {"start_min": 1080, "dur_min": 254, "intent": "sleep", "atoms": ["uyu"]},
        ]}
        norm = rd.normalize(raw, {"agent_id": "x"}, "2026-12-26", "")
        sleep = [b for b in norm["blocks"] if b["intent"] == "sleep"][0]
        self.assertEqual(sleep["start_min"], 1080)
        self.assertEqual(sleep["dur_min"], 360)
        self.assertEqual(va.validate(norm, CATALOG), [])

        early = {"blocks": [
            {"start_min": 480, "dur_min": 30, "intent": "meal", "atoms": ["ye_masa"]},
            {"start_min": 900, "dur_min": 180, "intent": "sleep", "atoms": ["uyu"]},
        ]}
        norm_early = rd.normalize(early, {"agent_id": "x"}, "2026-12-26", "")
        sleep_e = [b for b in norm_early["blocks"] if b["intent"] == "sleep"][0]
        self.assertEqual(sleep_e["start_min"], 900)
        self.assertEqual(sleep_e["dur_min"], 540)
        self.assertEqual(va.validate(norm_early, CATALOG), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
