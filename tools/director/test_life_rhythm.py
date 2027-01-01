#!/usr/bin/env python3
"""İhtiyaç saatleri + gün ritmi kabul testleri."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import need_policy as npol  # noqa: E402
import personality as pers  # noqa: E402
import repetition_model as rpm  # noqa: E402
import sleep_model as slm  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


def _block(intent: str, atoms: list[str], start: int, dur: int) -> dict:
    return {"intent": intent, "atoms": atoms, "start_min": start, "dur_min": dur, "ai": "none"}


class NeedPolicyTests(unittest.TestCase):
    def test_watch_harm_veto_are_distinct(self) -> None:
        self.assertEqual(npol.band("hunger", 34), "watch_bad")
        self.assertFalse(npol.is_harm("hunger", 34))
        self.assertFalse(npol.is_veto("hunger", 34))
        self.assertTrue(npol.is_harm("hunger", 29))
        self.assertTrue(npol.is_veto("hunger", 22))
        self.assertIsNone(npol.HARM.get("bladder"))
        self.assertTrue(npol.is_veto("bladder", 25))
        self.assertEqual(npol.WATCH["bad"], 35)
        self.assertEqual(ws.NEED_BANDS["bad"], npol.WATCH["bad"])


class NeglectAndDirectorTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = ws.WorldState(Path(tmp.name) / "world.json")
        self.aid = "rhythm1"
        ag = self.w.get_agent(self.aid, "Test", "socialite")
        ag["needs"] = {"hunger": 70, "energy": 70, "hygiene": 70, "fun": 70, "social": 70, "bladder": 70}

    def test_afternoon_starve_evening_meal_still_neglect(self) -> None:
        ag = self.w.get_agent(self.aid)
        day = "2026-12-15"
        agenda = {
            "blocks": [
                _block("is", ["pc_surf"], 600, 180),
                _block("meal", ["ye_masa"], 1200, 30),
                _block("sleep", ["uyu"], 1340, 100),
            ]
        }
        ag["needs"]["hunger"] = 8
        self.w.integrate_needs(self.aid, day, 780, 1200, agenda, catalog=CATALOG)
        # Akşam yedi: gece yarısı tokluk iyi görünür; fatura öğleden sonraki harm saatlerinden
        ag["needs"]["hunger"] = 72
        self.w.step_day(
            self.aid, "2026-12-16", traits={k: 0.5 for k in pers.TRAIT_KEYS},
            agenda=agenda, catalog=CATALOG, skip_sleep=True, skip_agenda_needs=True,
        )
        nd = ag.get("need_day") or {}
        hunger = (nd.get("needs") or {}).get("hunger") or {}
        self.assertGreaterEqual(float(hunger.get("harm_hours") or 0), 2.0)
        self.assertIn("body_neglect", [t["id"] for t in ag.get("thoughts") or []])

    def test_hunger_34_watch_not_illness_not_veto(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 34
        illness0 = ag["illness"]
        agenda = {"blocks": [_block("hobi", ["kitap"], 800, 40), _block("sleep", ["uyu"], 1340, 100)]}
        evs = self.w.body_events_for(self.aid, "2026-12-15", 800, agenda=agenda)
        self.assertFalse(any(e.get("kind") == "hunger_hard" for e in evs))
        self.w.step_day(
            self.aid, "2026-12-16", traits={k: 0.5 for k in pers.TRAIT_KEYS},
            agenda=agenda, skip_sleep=True, skip_agenda_needs=True,
        )
        self.assertEqual(ag["illness"], illness0)

    def test_meal_soon_defers_hunger_hard(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["hunger"] = 22
        ag["money"] = 500  # doyurulabilir → ertele
        ag["food_stock"] = []
        agenda = {
            "blocks": [
                _block("hobi", ["kitap"], 700, 20),
                _block("meal", ["ye_masa"], 735, 25),
                _block("sleep", ["uyu"], 1340, 100),
            ]
        }
        evs = self.w.body_events_for(self.aid, "2026-12-15", 720, agenda=agenda)
        self.assertFalse(any(e.get("kind") == "hunger_hard" for e in evs))
        applied = self.w.apply_body_interrupt_relief(self.aid, "2026-12-15", 720, agenda=agenda)
        self.assertNotIn("hunger_hard_relief", applied)

    def test_snapshot_has_need_day_not_raw_needs(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["need_day"] = npol.summarize_need_day(
            "2026-12-15", {"hunger": 12}, {"hunger": 180}, {"hunger": 1},
        )
        snap = self.w.snapshot_for_director(self.aid, traits={k: 0.5 for k in pers.TRAIT_KEYS}, day="2026-12-16")
        self.assertNotIn("needs", snap)
        self.assertEqual(snap["need_day"]["needs"]["hunger"]["min"], 12)
        notes = " ".join(snap["guidance"]["notes"])
        self.assertIn("tokluk ihmali", notes)
        self.assertNotIn("hemen ye", notes.lower())

    def test_snapshot_exposes_body_now_for_life_story(self) -> None:
        # Plan anındaki beden: hikâye yazarı enerji/açlık görsün; ham `needs` anahtarı yok.
        ag = self.w.get_agent(self.aid)
        ag["needs"] = {"hunger": 55, "energy": 100, "hygiene": 95, "fun": 100, "social": 99, "bladder": 57}
        ag["last_sleep"] = {"bedtime_min": 1000, "asleep": 808, "day": "2026-12-16"}
        snap = self.w.snapshot_for_director(self.aid, traits={k: 0.5 for k in pers.TRAIT_KEYS}, day="2026-12-16")
        self.assertNotIn("needs", snap)
        self.assertEqual(snap["body_now"]["energy"], 100)
        self.assertEqual(snap["body_now"]["hunger"], 55)
        self.assertEqual(snap["last_bedtime_clock"], "16:40")

    def test_snapshot_gives_planner_lived_facts_without_raw_needs(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["passions"] = ["spor"]
        ag["food_stock"] = [{"item": "patlıcan", "portions": 1, "restaurant": "Mahalle"}]
        ag["media"] = {
            "book": {"title": "Kıyı Defteri", "author": "A", "genre": "roman", "total_pages": 312, "page": 0},
            "series": {"title": "Gece Hattı", "genre": "dram", "total_episodes": 8, "episode": 2},
        }
        ag["career"] = {
            "status": "employed",
            "title": "Bellek Ayıklama Uzmanı",
            "description": "Gece gelen kayıtları ayıklar.",
            "shift": "gece",
            "employer": "Liman",
            "field": "arşiv",
            "tier": 1,
            "tier_names": ["Çırak", "Ayıklayıcı", "Uzman", "Baş", "Usta"],
            "skill_name": "ayıklama",
        }
        snap = self.w.snapshot_for_director(
            self.aid, traits={k: 0.5 for k in pers.TRAIT_KEYS}, day="2026-12-16", minute=16 * 60 + 50,
        )
        self.assertNotIn("needs", snap)
        self.assertEqual(snap["now_min"], 1010)
        self.assertEqual(snap["now_clock"], "16:50")
        self.assertEqual(snap["food_stock"], [{"item": "patlıcan", "portions": 1}])
        self.assertEqual(snap["media"]["book"]["page"], 0)
        self.assertEqual(snap["media"]["series"]["episode"], 2)
        self.assertEqual(snap["career"]["description"], "Gece gelen kayıtları ayıklar.")
        self.assertIn("spor", snap.get("passion_atoms") or {})

    def test_snapshot_brief_states_body_without_ordering_bedtime(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"] = {"hunger": 45, "energy": 100, "hygiene": 91, "fun": 100, "social": 99, "bladder": 50}
        ag["sleep_debt_min"] = 0
        ag["food_stock"] = [{"item": "patlıcan", "portions": 1}]
        ag["last_sleep"] = {"bedtime_min": 1000, "day": "2026-12-27"}
        snap = self.w.snapshot_for_director(self.aid, traits={k: 0.5 for k in pers.TRAIT_KEYS}, day="2026-12-28")
        notes = " ".join(snap["guidance"]["notes"]).lower()
        self.assertIn("enerji 100", notes)
        self.assertIn("yorgun değil", notes)
        self.assertIn("patlıcan", notes)
        self.assertIn("mutfak yok", notes)
        self.assertNotIn("erken yatma", notes)
        self.assertNotIn("18:00", notes)
        self.assertNotIn("16:40", notes)
        self.assertNotIn("dün 16:40 yattı", notes)
        self.assertIn("bugünün yatışını dünkü saat belirlemez", notes)

    def test_guidance_names_low_health_and_near_rent_gap(self) -> None:
        sick = pers.daily_plan_guidance({}, {"health": 20, "illness": 3, "mood": 40, "depression": 0}, "2026-12-16")
        sick_notes = " ".join(sick["notes"]).lower()
        self.assertTrue("sağlık" in sick_notes or "saglik" in sick_notes)
        rent = pers.daily_plan_guidance(
            {},
            {"money": 1474, "rent_amount": 5006, "rent_due_in_days": 5, "debt": 0, "rent_overdue_days": 0},
            "2026-12-16",
        )
        rent_notes = " ".join(rent["notes"]).lower()
        self.assertIn("kira", rent_notes)
        self.assertTrue("nakit" in rent_notes or "yetmiyor" in rent_notes)

    def test_late_plan_does_not_charge_skipped_out_block(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["money"] = 500
        agenda = {
            "blocks": [
                {"intent": "out", "place": "Karaköy rıhtımı", "atoms": ["disari"], "start_min": 11 * 60 + 16, "dur_min": 30},
                {"intent": "sleep", "atoms": ["uyu"], "start_min": 1300, "dur_min": 140},
            ]
        }
        self.w.settle_out_costs(self.aid, "2026-12-16", agenda, minute=17 * 60, arrived_min=16 * 60 + 50)
        self.assertEqual(ag["money"], 500)

    def test_late_plan_work_income_counts_only_lived_blocks(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["career"] = {
            "status": "employed",
            "title": "Arşivci",
            "employer": "Liman",
            "field": "arşiv",
            "description": "Kayıt ayıklar.",
            "shift": "gündüz",
            "tier": 1,
            "tier_names": ["Çırak", "Ayıklayıcı", "Uzman", "Baş", "Usta"],
            "skill_name": "ayıklama",
            "xp": 0.0,
        }
        agenda = {
            "blocks": [
                {"intent": "work", "atoms": ["pc_surf"], "start_min": 10 * 60, "dur_min": 120},
                {"intent": "work", "atoms": ["mail"], "start_min": 17 * 60, "dur_min": 60},
                {"intent": "sleep", "atoms": ["uyu"], "start_min": 1300, "dur_min": 140},
            ]
        }
        earned = self.w.apply_work_income(
            self.aid, agenda, traits={"work_drive": 0.8}, day="2026-12-16", arrived_min=16 * 60 + 50,
        )
        self.assertGreater(earned, 0)
        self.assertEqual(ag["last_work_summary"]["hours"], 1.0)

    def test_hobby_mail_without_work_intent_does_not_pay(self) -> None:
        agenda = {"blocks": [{"intent": "hobi", "atoms": ["mail"], "start_min": 800, "dur_min": 40}]}
        earned = self.w.apply_work_income(self.aid, agenda, traits={"work_drive": 0.8}, day="2026-12-16")
        self.assertEqual(earned, 0)

    def test_sleep_step_does_not_write_energy(self) -> None:
        ag = self.w.get_agent(self.aid)
        ag["needs"]["energy"] = 44
        agenda = {
            "day": "2026-12-15",
            "agent_id": self.aid,
            "blocks": [
                _block("uyanma", ["kahve"], 510, 30),
                _block("meal", ["ye_masa"], 720, 30),
                _block("meal", ["ye_masa"], 1100, 30),
                _block("banyo", ["tuvalet", "yika"], 500, 15),
                _block("sleep", ["uyu"], 1340, 100),
            ],
        }
        self.w.apply_sleep_for_day(self.aid, "2026-12-15", agenda, catalog=CATALOG)
        self.assertEqual(ag["needs"]["energy"], 44)


class RhythmWindowTests(unittest.TestCase):
    def _agenda(self, wake: int, bed: int) -> dict:
        work = wake + 55
        meal1 = work + 200
        hobby = meal1 + 40
        meal2 = min(hobby + 80, bed - 80)
        blocks = [
            _block("uyanma", ["kahve"], wake, 30),
            _block("banyo", ["tuvalet", "yika"], wake + 35, 15),
            _block("is", ["pc_surf", "ders"], work, 190),
            _block("meal", ["ye_masa"], meal1, 30),
            _block("hobi", ["kitap"], hobby, 60),
            _block("meal", ["ye_masa"], meal2, 30),
            _block("sleep", ["uyu"], bed, 1440 - bed),
        ]
        return {"day": "2026-12-16", "agent_id": "x", "blocks": blocks}

    def test_haldun_early_bed_accepted(self) -> None:
        traits = {k: 0.5 for k in pers.TRAIT_KEYS}
        traits["chronotype"] = 0.221
        traits["orderliness"] = 0.55
        g = pers.daily_plan_guidance(traits, {"career": {"status": "employed", "shift": "gündüz"}}, "2026-12-16")
        rhythm = {"wake_pref_min": g["wake_pref_min"], "sleep_pref_min": g["sleep_pref_min"]}
        errs = va.validate(self._agenda(wake=430, bed=1130), CATALOG, rhythm=rhythm)
        self.assertEqual(errs, [])
        self.assertFalse(any(str(e).startswith("rule:bedtime_pref:") for e in errs))
        self.assertFalse(any(str(e).startswith("rule:wake_pref:") for e in errs))

    def test_refik_night_shift_early_bed_accepted(self) -> None:
        traits = {k: 0.5 for k in pers.TRAIT_KEYS}
        traits["chronotype"] = 0.708
        world = {"career": {"status": "employed", "shift": "gece", "title": "çağrı"}}
        g = pers.daily_plan_guidance(traits, world, "2026-12-16")
        self.assertGreaterEqual(g["sleep_pref_min"], 1380)
        rhythm = {"wake_pref_min": g["wake_pref_min"], "sleep_pref_min": g["sleep_pref_min"]}
        errs = va.validate(self._agenda(wake=g["wake_pref_min"], bed=1130), CATALOG, rhythm=rhythm)
        self.assertEqual(errs, [])

    def test_rhythm_prefs_shared(self) -> None:
        a = slm.rhythm_prefs(chronotype=0.5, orderliness=0.6, day="2026-12-16")
        g = pers.daily_plan_guidance({"chronotype": 0.5, "orderliness": 0.6}, {}, "2026-12-16")
        self.assertEqual(a["wake_pref_min"], g["wake_pref_min"])
        self.assertEqual(a["sleep_pref_min"], g["sleep_pref_min"])


class SocialBandTests(unittest.TestCase):
    def test_low_social_need_is_shown_to_the_character(self) -> None:
        import messaging as ms
        import social_state as ss
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = ws.WorldState(Path(tmp.name) / "w.json")
        soc = ss.SocialState(Path(tmp.name) / "s.json")
        aid = "soc1"
        ag = w.get_agent(aid, "S", "socialite")
        char = {"agent_id": aid, "name": "S", "traits": {k: 0.5 for k in pers.TRAIT_KEYS}}
        ag["needs"]["social"] = 10
        ag["depression"] = 90
        ag["depression_stage"] = "severe"
        prompt = ms.build_prompt("2026-12-16", 700, char, [], [], {"blocks": []}, soc,
                                 world_state=w.agent_prompt_state(aid, day="2026-12-16"))
        self.assertIn("çok yalnız", prompt)
        self.assertIn("ağır çökkünlük", prompt)

    def test_hydrate_agendas_k10_schedules_base_sessions(self) -> None:
        """Bugün plan yokken son onaylı ajanda DM kuyruğuna bağlanır."""
        import messaging as ms
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = ws.WorldState(Path(tmp.name) / "w.json")
        aid = "soc2"
        w.get_agent(aid, "S", "socialite")
        char = {"agent_id": aid, "traits": {k: 0.5 for k in pers.TRAIT_KEYS}}
        eng = ms.SessionEngine("2026-12-17", [char], {}, None, root=Path(tmp.name) / "th", world=w)
        self.assertEqual(eng.pending_events(), 0)
        agenda = {
            "blocks": [
                {"start_min": 600, "dur_min": 120, "intent": "is", "atoms": ["pc_surf"], "ai": "none"},
                {"start_min": 800, "dur_min": 60, "intent": "sosyal", "atoms": ["tel_chat"], "ai": "none"},
                {"start_min": 1100, "dur_min": 300, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ]
        }
        n = eng.hydrate_agendas({aid: agenda}, [char])
        self.assertGreater(n, 0)
        self.assertIn(aid, eng.agendas)
        self.assertGreater(eng.pending_events(), 0)

    def test_later_chat_stretch_schedules_new_session(self) -> None:
        """Kısa parça sonra sohbet eklerse DM kuyruğu güncellenir."""
        import messaging as ms
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = ws.WorldState(Path(tmp.name) / "w.json")
        aid = "soc3"
        w.get_agent(aid, "S", "socialite")
        char = {"agent_id": aid, "traits": {k: 0.5 for k in pers.TRAIT_KEYS}}
        eng = ms.SessionEngine("2026-12-29", [char], {}, None, root=Path(tmp.name) / "th", world=w)
        morning = {
            "blocks": [
                {"start_min": 180, "dur_min": 90, "intent": "uyanma", "atoms": ["yika"], "ai": "none"},
            ]
        }
        first = eng.hydrate_agendas({aid: morning}, [char], after_min={aid: 180})
        self.assertGreater(first, 0)
        queued = {m for m, _, _, _ in ((x[0], x[1], x[2], x[3]) for x in eng._queue)}
        later = {
            "blocks": morning["blocks"] + [
                {"start_min": 760, "dur_min": 45, "intent": "sosyal", "atoms": ["tel_chat"], "ai": "chat"},
            ]
        }
        added = eng.hydrate_agendas({aid: later}, [char], after_min={aid: 400})
        self.assertGreater(added, 0)
        chat_minutes = [m for m, _, aid2, trig in eng._queue if aid2 == aid and trig == "base" and 760 <= m < 805]
        self.assertTrue(chat_minutes, "akşam sohbet parçası DM oturumu açmalı")
        self.assertTrue(queued.issubset({m for m, _, _, _ in eng._queue}))


class CloneGateTests(unittest.TestCase):
    def test_similar_agenda_rejected_routine_below_threshold_ok(self) -> None:
        yesterday = {
            "blocks": [
                {"intent": "uyanma", "atoms": ["kahve"]},
                {"intent": "meal", "atoms": ["ye_masa"]},
                {"intent": "is", "atoms": ["pc_surf"]},
                {"intent": "hobi", "atoms": ["dizi"]},
                {"intent": "hobi", "atoms": ["scroll"]},
                {"intent": "sleep", "atoms": ["uyu"]},
            ]
        }
        clone = {
            "blocks": [
                {"intent": "uyanma", "atoms": ["kahve"]},
                {"intent": "meal", "atoms": ["ye_masa"]},
                {"intent": "is", "atoms": ["pc_surf"]},
                {"intent": "hobi", "atoms": ["dizi"]},
                {"intent": "hobi", "atoms": ["scroll"]},
                {"intent": "sleep", "atoms": ["uyu"]},
                {"intent": "banyo", "atoms": ["yika"]},
            ]
        }
        varied = {
            "blocks": [
                {"intent": "uyanma", "atoms": ["kahve"]},
                {"intent": "meal", "atoms": ["ye_masa"]},
                {"intent": "is", "atoms": ["pc_surf"]},
                {"intent": "hobi", "atoms": ["cizim"]},
                {"intent": "hobi", "atoms": ["sudoku"]},
                {"intent": "sleep", "atoms": ["uyu"]},
            ]
        }
        hist = [{
            "day": "2026-12-15",
            "fingerprint": rpm.agenda_fingerprint(yesterday),
            "signature": rpm.agenda_atom_signature(yesterday),
        }]
        self.assertGreaterEqual(
            rpm.jaccard_seq(rpm.agenda_atom_signature(clone), rpm.agenda_atom_signature(yesterday)),
            0.85,
        )
        self.assertIsNotNone(rpm.reject_similar_agenda(hist, clone, "2026-12-16"))
        self.assertLess(
            rpm.jaccard_seq(rpm.agenda_atom_signature(varied), rpm.agenda_atom_signature(yesterday)),
            0.85,
        )
        self.assertIsNone(rpm.reject_similar_agenda(hist, varied, "2026-12-16"))

    def test_full_energy_rejects_invented_fatigue_note(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 1071, "dur_min": 369, "intent": "sleep", "atoms": ["uyu"],
                "note": "Erken saatte uyanmanın getirdiği yorgunlukla erkenden uyudum.",
            }],
        }
        world = {"body_now": {"energy": 100, "hunger": 45}, "sleep_debt_min": 0}
        errs = va.fact_note_errors(agenda, world, CATALOG)
        self.assertTrue(any("yorgun" in e for e in errs), errs)
        agenda["blocks"][0]["note"] = "Günü kapatıp yatıyorum."
        self.assertEqual(va.fact_note_errors(agenda, world, CATALOG), [])

    def test_rested_body_rejects_early_wake_as_sleep_reason(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 1026, "dur_min": 414, "intent": "sleep", "atoms": ["uyu"],
                "note": "Erken kalktığım için huzurlu bir uykuyla günü bitiriyorum.",
            }],
        }
        world = {
            "body_now": {"energy": 100, "hunger": 45},
            "sleep_debt_min": 0,
            "illness": 18,
            "health": 68,
        }
        errs = va.fact_note_errors(agenda, world, CATALOG)
        self.assertTrue(any("sebep" in e for e in errs), errs)

    def test_rested_body_rejects_early_close_as_sleep_reason(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 985, "dur_min": 455, "intent": "sleep", "atoms": ["uyu"],
                "note": "Günü erken kapatıp yatağıma geçtim.",
            }],
        }
        world = {
            "body_now": {"energy": 100, "hunger": 35},
            "sleep_debt_min": 0,
            "illness": 18,
            "health": 68,
        }
        errs = va.fact_note_errors(agenda, world, CATALOG)
        self.assertTrue(any("sebep" in e for e in errs), errs)
        agenda["blocks"][0]["note"] = "Günü kapatıp yatıyorum."
        self.assertEqual(va.fact_note_errors(agenda, world, CATALOG), [])

    def test_rested_body_rejects_yesterday_clock_as_sleep_reason(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 1000, "dur_min": 440, "intent": "sleep", "atoms": ["uyu"],
                "note": "Dün 16:40 yattım, bugün de aynı saatte yatıyorum.",
            }],
        }
        world = {"body_now": {"energy": 100}, "sleep_debt_min": 0, "illness": 0, "health": 80}
        errs = va.fact_note_errors(agenda, world, CATALOG)
        self.assertTrue(any("sebep" in e or "dun" in e for e in errs), errs)

    def test_illness_allows_early_sleep_without_fatigue_claim(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 1080, "dur_min": 360, "intent": "sleep", "atoms": ["uyu"],
                "note": "Hastayım, erken kapanıp dinleniyorum.",
            }],
        }
        world = {"body_now": {"energy": 70}, "sleep_debt_min": 0, "illness": 55, "health": 40}
        self.assertEqual(va.fact_note_errors(agenda, world, CATALOG), [])

    def test_low_energy_allows_fatigue_note(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 1200, "dur_min": 240, "intent": "sleep", "atoms": ["uyu"],
                "note": "Enerjim bitti, yorgun yatıyorum.",
            }],
        }
        world = {"body_now": {"energy": 22, "hunger": 60}, "sleep_debt_min": 0}
        self.assertEqual(va.fact_note_errors(agenda, world, CATALOG), [])

    def test_sleep_debt_allows_fatigue_note_even_if_energy_full(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 1260, "dur_min": 180, "intent": "sleep", "atoms": ["uyu"],
                "note": "Uyku borcum var, yorgun hissediyorum.",
            }],
        }
        world = {"body_now": {"energy": 90}, "sleep_debt_min": 180}
        self.assertEqual(va.fact_note_errors(agenda, world, CATALOG), [])

    def test_kitchen_cook_note_is_rejected(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 456, "dur_min": 30, "intent": "meal", "atoms": ["ye_masa"],
                "note": "Mutfakta yumurta pişirip yedim.",
            }],
        }
        errs = va.fact_note_errors(agenda, {"food_stock": []}, CATALOG)
        self.assertTrue(any("mutfak" in e for e in errs), errs)

    def test_stock_meal_name_must_match_stock_or_order(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 456, "dur_min": 30, "intent": "meal", "atoms": ["ye_masa"],
                "note": "Zeytinyağlı enginar ve ekşi mayalı ekmek yedim.",
            }],
        }
        world = {"food_stock": [{"item": "Zeytinyağlı enginar ve ekşi mayalı ekmek", "portions": 1}]}
        self.assertEqual(va.fact_note_errors(agenda, world, CATALOG), [])
        agenda["blocks"][0]["note"] = "Dünden kalan köfteyi dolaptan çıkarıp yedim."
        errs = va.fact_note_errors(agenda, world, CATALOG)
        self.assertTrue(any("stok" in e for e in errs), errs)
        agenda["blocks"][0]["note"] = "Stok boş, dışarıdan yemek söyledim."
        self.assertEqual(va.fact_note_errors(agenda, {"food_stock": []}, CATALOG), [])

    def test_note_room_must_match_atom_room(self) -> None:
        agenda = {
            "blocks": [{
                "start_min": 1041, "dur_min": 30, "intent": "dinlen", "atoms": ["dinlen"],
                "note": "Yatak odasında sakinleşip günü değerlendirdim.",
            }],
        }
        errs = va.fact_note_errors(agenda, {}, CATALOG)
        self.assertTrue(any("oda" in e for e in errs), errs)
        agenda["blocks"][0]["note"] = "Koltukta sakinleşip günü değerlendirdim."
        self.assertEqual(va.fact_note_errors(agenda, {}, CATALOG), [])

    def test_snow_day_rejects_rain_note(self) -> None:
        agenda = {
            "day": "2026-12-25",
            "agent_id": "a1",
            "blocks": [{
                "start_min": 765, "dur_min": 30, "intent": "out", "place": "Dere yolu",
                "atoms": ["disari"],
                "note": "Yağmurun ardından hafif serin havada tempolu bir yürüyüş yapıyor",
            }],
        }
        errs = va.weather_note_errors(agenda, "kar")
        self.assertTrue(any("hava" in e for e in errs))
        agenda["blocks"][0]["note"] = "Karlı havada kısa bir yürüyüş yapıyor"
        self.assertEqual(va.weather_note_errors(agenda, "kar"), [])

    def test_copied_notes_from_yesterday_are_rejected(self) -> None:
        notes = [
            "Yağmurun ardından hafif serin havada tempolu bir yürüyüş yapıyor",
            "Kulaklığını takıp pencere kenarından dışarıyı izleyerek müzik dinliyor",
            "Sakin bir müzik eşliğinde defterine serbest çizimler karalıyor",
        ]
        agenda = {"blocks": [{"note": n} for n in notes]}
        hist = [{"day": "2026-12-24", "notes": notes}]
        self.assertTrue(rpm.reject_copied_notes(hist, agenda, "2026-12-25"))
        varied = {"blocks": [{"note": "Kar altında kısa yürüyüş yapıyor"}]}
        self.assertIsNone(rpm.reject_copied_notes(hist, varied, "2026-12-25"))


class CriticalLifeFixesTests(unittest.TestCase):
    """Uzun koşum denetiminde bulunan 6 kritik bug'ın regresyon korumaları."""

    def _world(self) -> tuple[tempfile.TemporaryDirectory, ws.WorldState]:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        w = ws.WorldState(Path(td.name) / "world.json")
        w.get_agent("a1", "Mira", "socialite")
        return td, w

    def test_tuvalet_plus_dus_and_yika_restore_hygiene(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["needs"]["hygiene"] = 40.0
        ag["needs"]["bladder"] = 40.0
        agenda_dus = {"blocks": [_block("banyo", ["tuvalet", "dus"], 480, 15)]}
        w._apply_needs_segment("a1", "2026-12-20", 480, 495, agenda_dus)
        self.assertGreater(ag["needs"]["hygiene"], 55.0)
        self.assertGreater(ag["needs"]["bladder"], 60.0)

        ag["needs"]["hygiene"] = 40.0
        agenda_yika = {"blocks": [_block("banyo", ["tuvalet", "yika", "dis_fircala"], 510, 15)]}
        w._apply_needs_segment("a1", "2026-12-20", 510, 525, agenda_yika)
        self.assertGreater(ag["needs"]["hygiene"], 48.0)

    def test_door_take_eaten_on_delivery_restores_hunger_without_meal_block(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["money"] = 2000
        ag["needs"]["hunger"] = 40.0
        ag["food_stock"] = []
        ag["orders"] = [{
            "id": "ord-1",
            "day": "2026-12-20",
            "item": "Izgara",
            "shop": "Lokanta",
            "kind": "food",
            "portions": 1,
            "status": "kapida",
            "arrived_day": "2026-12-20",
            "arrived_min": 720,
        }]
        taken = w.ack_door_take("a1", "2026-12-20", food=True, minute=725)
        self.assertEqual(len(taken), 1)
        self.assertGreaterEqual(ag["needs"]["hunger"], 65.0)
        # İkinci çağrı aynı paketi yeniden saymaz
        h_after = ag["needs"]["hunger"]
        self.assertEqual(w.ack_door_take("a1", "2026-12-20", food=True, minute=730), [])
        self.assertEqual(ag["needs"]["hunger"], h_after)

    def test_social_daily_budget_stays_balanced_with_normal_routine(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["needs"]["social"] = 70.0
        # 8 saat uyku (480 dk) + 15 saat uyanık (900 dk) + 40 dk sohbet bloğu
        agenda = {
            "blocks": [
                _block("sleep", ["uyu"], 0, 480),
                _block("is", ["pc_surf"], 480, 900),
                _block("sosyal", ["tel_chat"], 1380, 40),
            ]
        }
        w._apply_needs_segment("a1", "2026-12-20", 0, 480, agenda)
        w._apply_needs_segment("a1", "2026-12-20", 480, 1380, agenda)
        w._apply_needs_segment("a1", "2026-12-20", 1380, 1420, agenda)
        self.assertGreaterEqual(ag["needs"]["social"], 65.0)

    def test_thought_repeats_cools_daily_and_hedonic_floor_never_zeroes(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        for _ in range(30):
            w.add_thought(ag, "work_done", "işi bitirdi", 6, days=2)
        # Tavan + ±1 taban sayesinde delta asla 0'a kilitlenmez
        th = [t for t in ag["thoughts"] if t["id"] == "work_done"][0]
        self.assertGreaterEqual(int(th["delta"]), 1)
        self.assertLessEqual(int(ag["thought_repeats"]["work_done"]), 12)
        before = int(ag["thought_repeats"]["work_done"])
        w.step_day("a1", "2026-12-21")
        self.assertLess(int(ag["thought_repeats"].get("work_done", 0)), before)

    def test_hunger_hard_relief_charges_money_or_debt_never_free(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["food_stock"] = []
        ag["money"] = 0
        ag["debt"] = 0
        ag["health"] = 80
        ag["needs"]["hunger"] = 10.0
        applied = w.apply_body_interrupt_relief("a1", "2026-12-20", 600, {"hunger": True})
        self.assertIn("hunger_hard_relief", applied)
        self.assertGreater(ag["debt"], 0)
        self.assertLess(ag["health"], 80)
        self.assertTrue(any(t["id"] == "hunger_starving" for t in ag["thoughts"]))

        # Nakit varken borç değil nakit harcanır
        ag["money"] = 1000
        ag["debt"] = 0
        ag["needs"]["hunger"] = 10.0
        ag["hunger_hard_relieved"] = False
        w.apply_body_interrupt_relief("a1", "2026-12-20", 720, {"hunger": True})
        self.assertLess(ag["money"], 1000)
        self.assertEqual(ag["debt"], 0)

    def test_out_spend_is_generic_and_does_not_heal_or_stock(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["money"] = 0
        ag["illness"] = 40
        ag["health"] = 60
        ag["food_stock"] = []
        agenda = {"blocks": [{"intent": "out", "place": "Liman eczanesi", "atoms": ["disari"], "start_min": 600, "dur_min": 25}]}
        w.settle_out_costs("a1", "2026-12-20", agenda, minute=610)
        self.assertEqual(ag["illness"], 40)
        self.assertEqual(ag["health"], 60)
        self.assertEqual(ag["money"], 0)
        self.assertEqual(ag["food_stock"], [])

        ag["money"] = 500
        ag["out_settled_day"] = ""
        ag["out_settled_blocks"] = []
        w.settle_out_costs("a1", "2026-12-20", agenda, minute=610)
        self.assertEqual(ag["illness"], 40)
        self.assertEqual(ag["health"], 60)
        self.assertEqual(ag["money"], 460)
        self.assertEqual(ag["food_stock"], [])

    def test_medicine_taken_yesterday_counts_in_next_night_illness_race(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["illness"] = 45
        ag["immunity"] = 0
        ag["needs"]["energy"] = 70
        ag["meds_day"] = "2026-12-19"
        w._step_physical_health(ag, "2026-12-20", [])
        # Dünkü ilaç (med_bonus +18, rise -6) işlendi: immunity 8+10+18=36, rise=12-6-5=1 → illness=46 (eski bug'da +7 → 52 olurdu)
        self.assertGreaterEqual(ag["immunity"], 36)
        self.assertLessEqual(ag["illness"], 47)

    def test_night_sleep_bladder_decay_does_not_wake_healthy_agent(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["needs"]["bladder"] = 50.0
        agenda = {"blocks": [_block("sleep", ["uyu"], 0, 480)]}
        w._apply_needs_segment("a1", "2026-12-20", 0, 480, agenda)
        self.assertGreaterEqual(ag["needs"]["bladder"], 35.0)

    def test_life_goal_retries_with_previous_error_and_caps_daily_attempt(self) -> None:
        import json as _json
        _, w = self._world()
        char = {"agent_id": "a1", "name": "Mira", "archetype": "socialite", "traits": {}}

        class FixOnSecondTry:
            model = "fake"
            def __init__(self) -> None:
                self.calls = 0
                self.saw_prev_err = False
            def complete(self, system: str, user: str) -> str:
                self.calls += 1
                u = _json.loads(user)
                if u.get("previous_error"):
                    self.saw_prev_err = True
                    return _json.dumps({
                        "measure": "tier", "title": "Zirve", "why": "Büyümek",
                        "milestones": ["İlk adım", "Orta adım", "Son adım"], "target": {"value": 4},
                    })
                return _json.dumps({"measure": "tier", "title": "Eksik", "why": "Kısa", "milestones": ["1", "2"], "target": {"value": 4}})

        c1 = FixOnSecondTry()
        res = w.ensure_life_goal("a1", "2026-12-20", char, c1)
        self.assertEqual(res["status"], "active")
        self.assertTrue(c1.saw_prev_err)
        self.assertEqual(c1.calls, 2)

        # Sürekli geçersiz dönen istemci aynı gün ikinci kez çağrılmaz
        _, w2 = self._world()
        class AlwaysBad:
            model = "fake"
            def __init__(self) -> None:
                self.calls = 0
            def complete(self, system: str, user: str) -> str:
                self.calls += 1
                return "{}"
        c2 = AlwaysBad()
        w2.ensure_life_goal("a1", "2026-12-20", char, c2)
        calls_after_first = c2.calls
        r2 = w2.ensure_life_goal("a1", "2026-12-20", char, c2)
        self.assertEqual(r2["reason"], "already_attempted_today")
        self.assertEqual(c2.calls, calls_after_first)

    def test_reject_similar_agenda_allows_varied_hobbies_with_same_routine(self) -> None:
        base_routine = [
            _block("banyo", ["tuvalet", "yika", "dis_fircala"], 460, 15),
            _block("uyanma", ["giyin", "yatak_topla"], 480, 15),
            _block("meal", ["ye_masa"], 500, 20),
            _block("mola", ["kahve"], 525, 15),
            _block("meal", ["ye_masa"], 780, 25),
            _block("banyo", ["tuvalet", "dus"], 1080, 15),
            _block("meal", ["ye_masa"], 1110, 25),
            _block("sleep", ["uyu"], 1360, 80),
        ]
        day1 = {"blocks": base_routine + [
            _block("hobi", ["kitap"], 900, 45),
            _block("out", ["disari"], 960, 40),
        ]}
        day2_varied = {"blocks": base_routine + [
            _block("hobi", ["cizim"], 900, 45),
            _block("out", ["disari"], 960, 40),
        ]}
        day2_clone = {"blocks": list(day1["blocks"])}
        hist = [{
            "day": "2026-12-19",
            "fingerprint": rpm.agenda_fingerprint(day1),
            "signature": rpm.agenda_atom_signature(day1),
        }]
        self.assertIsNone(rpm.reject_similar_agenda(hist, day2_varied, "2026-12-20"))
        self.assertIsNotNone(rpm.reject_similar_agenda(hist, day2_clone, "2026-12-20"))

    def test_anti_repeat_hint_lists_recent_variable_hobbies_and_places(self) -> None:
        hist = [
            {
                "day": "2026-12-19",
                "signature_preview": "banyo→hobi→out",
                "signature": ["banyo:tuvalet+yika", "hobi:kitap", "out:disari", "sleep:uyu"],
            }
        ]
        hint = rpm.director_anti_repeat_hint(hist)
        self.assertIn("Son 3 gün", hint)
        self.assertIn("kitap", hint)
        self.assertIn("disari", hint)
        self.assertNotIn("tuvalet", hint)

    def test_daytime_bladder_stays_balanced_with_three_bath_blocks(self) -> None:
        _, w = self._world()
        ag = w.get_agent("a1")
        ag["needs"]["bladder"] = 70.0
        agenda = {
            "blocks": [
                _block("banyo", ["tuvalet", "yika"], 480, 15),
                _block("is", ["pc_surf", "mail"], 495, 240),
                _block("banyo", ["tuvalet", "yika"], 735, 10),
                _block("meal", ["ye_masa"], 745, 25),
                _block("is", ["pc_surf", "ders"], 770, 240),
                _block("banyo", ["tuvalet", "dus"], 1010, 15),
                _block("hobi", ["kitap"], 1025, 240),
                _block("sleep", ["uyu"], 1265, 175),
            ]
        }
        for b in agenda["blocks"]:
            w._apply_needs_segment("a1", "2026-12-20", b["start_min"], b["start_min"] + b["dur_min"], agenda)
        self.assertGreaterEqual(ag["needs"]["bladder"], 45.0)


if __name__ == "__main__":
    unittest.main()
