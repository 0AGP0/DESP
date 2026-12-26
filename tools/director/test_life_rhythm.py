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

    def test_haldun_early_bed_rejected(self) -> None:
        traits = {k: 0.5 for k in pers.TRAIT_KEYS}
        traits["chronotype"] = 0.221
        traits["orderliness"] = 0.55
        g = pers.daily_plan_guidance(traits, {"career": {"status": "employed", "shift": "gündüz"}}, "2026-12-16")
        rhythm = {"wake_pref_min": g["wake_pref_min"], "sleep_pref_min": g["sleep_pref_min"]}
        errs = va.validate(self._agenda(wake=g["wake_pref_min"], bed=1100), CATALOG, rhythm=rhythm)
        self.assertTrue(any(e.startswith("rule:bedtime_pref:") for e in errs), errs)
        ok = va.validate(self._agenda(wake=g["wake_pref_min"], bed=g["sleep_pref_min"]), CATALOG, rhythm=rhythm)
        self.assertEqual(ok, [])

    def test_refik_night_shift_early_bed_rejected(self) -> None:
        traits = {k: 0.5 for k in pers.TRAIT_KEYS}
        traits["chronotype"] = 0.708
        world = {"career": {"status": "employed", "shift": "gece", "title": "çağrı"}}
        g = pers.daily_plan_guidance(traits, world, "2026-12-16")
        self.assertGreaterEqual(g["sleep_pref_min"], 1380)
        rhythm = {"wake_pref_min": g["wake_pref_min"], "sleep_pref_min": g["sleep_pref_min"]}
        errs = va.validate(self._agenda(wake=g["wake_pref_min"], bed=1130), CATALOG, rhythm=rhythm)
        self.assertTrue(any(e.startswith("rule:bedtime_pref:") for e in errs), errs)

    def test_rhythm_prefs_shared(self) -> None:
        a = slm.rhythm_prefs(chronotype=0.5, orderliness=0.6, day="2026-12-16")
        g = pers.daily_plan_guidance({"chronotype": 0.5, "orderliness": 0.6}, {}, "2026-12-16")
        self.assertEqual(a["wake_pref_min"], g["wake_pref_min"])
        self.assertEqual(a["sleep_pref_min"], g["sleep_pref_min"])


class SocialBandTests(unittest.TestCase):
    def test_low_social_need_raises_initiation_before_depression_cut(self) -> None:
        import messaging as ms
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = ws.WorldState(Path(tmp.name) / "w.json")
        aid = "soc1"
        ag = w.get_agent(aid, "S", "socialite")
        char = {"agent_id": aid, "traits": {k: 0.5 for k in pers.TRAIT_KEYS}}
        eng = ms.SessionEngine("2026-12-16", [char], {}, None, root=Path(tmp.name) / "th", world=w)
        ag["needs"]["social"] = 80
        ag["depression"] = 0
        high = eng._effective_sociability(aid, char)
        ag["needs"]["social"] = 20
        low = eng._effective_sociability(aid, char)
        self.assertGreater(low, high)
        ag["depression"] = 90
        cut = eng._effective_sociability(aid, char)
        self.assertLess(cut, low)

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

    def test_snow_day_rejects_rain_note(self) -> None:
        agenda = {
            "day": "2026-12-25",
            "agent_id": "a1",
            "blocks": [{
                "start_min": 765, "dur_min": 30, "intent": "out", "place": "yuruyus",
                "atoms": ["out_yuruyus"],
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


if __name__ == "__main__":
    unittest.main()
