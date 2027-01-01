#!/usr/bin/env python3
"""L7 hafıza / evcil döngü / ilişki / tekrar testleri (§13.10).

Çalıştırma:  python3 tools/director/test_life_depth.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import fixture_agenda as fx  # noqa: E402
import memory_model as memm  # noqa: E402
import memory_summarizer as ms_sum  # noqa: E402
import personality as pers  # noqa: E402
import pet_model as petm  # noqa: E402
import repetition_model as rpm  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)


class FakeClient:
    def __init__(self, payloads: list):
        self.payloads = list(payloads)
        self.calls = 0

    def complete(self, system: str, prompt: str) -> str:
        self.calls += 1
        if not self.payloads:
            raise RuntimeError("no payload")
        p = self.payloads.pop(0)
        return p if isinstance(p, str) else json.dumps(p, ensure_ascii=False)


class MemoryModelTests(unittest.TestCase):
    def test_weekly_roll_on_sunday(self) -> None:
        mem = memm.empty_memory_ext()
        self.assertTrue(memm.should_roll_weekly(mem, "2026-12-06"))  # Pazar
        self.assertFalse(memm.should_roll_weekly(mem, "2026-12-05"))
        row = memm.add_weekly(mem, "2026-12-06", "LLM haftalık metni")
        self.assertEqual(row["week_end"], "2026-12-06")
        self.assertNotIn("source", row)  # host kaynağı yok
        self.assertFalse(memm.should_roll_weekly(mem, "2026-12-06"))
        memm.add_weekly(mem, "2026-12-06", "Aynı hafta ikinci yazım")
        self.assertEqual(len(mem["weekly"]), 1)
        self.assertEqual(mem["weekly"][0]["text"], "Aynı hafta ikinci yazım")
        tl = [r for r in memm.timeline_for_web(mem) if r["kind"] == "weekly"]
        self.assertEqual(len(tl), 1)

    def test_retrieval_bundle(self) -> None:
        mem = memm.empty_memory_ext()
        memm.add_weekly(mem, "2026-11-29", "Hafta A")
        memm.add_weekly(mem, "2026-12-06", "Hafta B")
        memm.add_yearly(mem, 31, "2026-12-01", "Otuz bir", "Bir yıl dolu geçti.")
        b = memm.build_retrieval(
            "Bugün özeti",
            mem,
            {"status": "active", "title": "Kitap yaz", "progress": 0.4},
            [{"peer": "Mira", "note": "Yakın arkadaş"}],
        )
        self.assertEqual(len(b["weekly"]), 2)
        self.assertEqual(len(b["yearly"]), 1)
        self.assertIn("Kitap", b["life_goal"] or "")
        self.assertEqual(len(b["bond_notes"]), 1)

    def test_year_chapter_k10(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        social = ss.SocialState(Path(tmp.name) / "s.json")
        res = ms_sum.generate_year_chapter(
            social, "a1", "2026-12-01", 31, {"name": "Ada", "digest": ""}, None,
        )
        self.assertEqual(res["status"], "pending")
        client = FakeClient([{"chapter": "Bu yıl iş ve dostluk büyüdü.", "title": "Büyüme"}])
        res2 = ms_sum.generate_year_chapter(
            social, "a1", "2026-12-01", 31, {"name": "Ada"}, client,
        )
        self.assertEqual(res2["status"], "published")
        self.assertEqual(social.memory_of("a1")["yearly"][-1]["title"], "Büyüme")
        tmp.cleanup()

    def test_yearly_empty_title_rejected_no_host_title(self) -> None:
        self.assertIsNone(memm.parse_yearly_chapter({"chapter": "Dolu bir yıl.", "title": ""}))
        self.assertIsNone(memm.parse_yearly_chapter({"chapter": "Dolu bir yıl.", "title": "   "}))
        self.assertIsNone(memm.parse_yearly_chapter({"chapter": "Dolu bir yıl."}))
        self.assertIsNone(memm.parse_yearly_chapter({"chapter": "", "title": "Başlık"}))
        tmp = tempfile.TemporaryDirectory()
        social = ss.SocialState(Path(tmp.name) / "s.json")
        bad = FakeClient([{"chapter": "Bu yıl dolu geçti.", "title": ""}])
        res = ms_sum.generate_year_chapter(social, "a1", "2026-12-01", 31, {"name": "Ada"}, bad)
        self.assertEqual(res["status"], "invalid_response")
        mem = social.memory_of("a1")
        self.assertEqual(mem["yearly"], [])
        self.assertTrue(mem["year_chapter_pending"])  # retry edilecek
        self.assertNotIn("Bir yıl daha", json.dumps(mem, ensure_ascii=False))
        tmp.cleanup()


class PetLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self.tmp.name) / "w.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_closed_pet_lists_are_gone(self) -> None:
        self.assertFalse(hasattr(petm, "PET_CATALOG"))
        self.assertFalse(hasattr(petm, "PET_NAMES"))
        self.assertFalse(hasattr(ws, "PET_CATALOG"))

    def test_free_species_gets_host_care_numbers(self) -> None:
        stats = petm.care_stats("muhabbet kuşu")
        self.assertGreater(stats["price"], 0)
        self.assertGreater(stats["daily_food"], 0)
        self.assertGreater(stats["lifespan_years"], 0)
        self.assertEqual(petm.care_stats("muhabbet kuşu"), stats)
        ag = self.w.get_agent("bird", "Ada")
        ag["money"] = 20000
        r = self.w.adopt_pet("bird", "2026-12-01", "muhabbet kuşu", name="Cıvıltı")
        self.assertEqual(r["status"], "adopted")
        self.assertEqual(ag["pet"]["species"], "muhabbet kuşu")
        self.assertEqual(ag["pet"]["name"], "Cıvıltı")

    def test_stages_and_lifespan(self) -> None:
        self.assertEqual(petm.lifespan_days("balık"), 4 * 30)
        self.assertEqual(petm.stage_of("balık", "2026-01-01", "2026-01-10"), "yavru")
        # balık ömrü 120g; %68 sonrası yaşlı
        self.assertEqual(petm.stage_of("balık", "2026-01-01", "2026-04-20"), "yaşlı")

    def test_compatibility_and_mourning(self) -> None:
        t = pers.normalize_traits({"sociability": 0.9, "orderliness": 0.2})
        self.assertGreater(petm.compatibility("köpek", t), petm.compatibility("balık", t))
        ag = self.w.get_agent("p1", "Ada")
        r = self.w.adopt_pet("p1", "2026-12-01", "kedi", name="Pamuk", traits=t)
        self.assertEqual(r["status"], "adopted")
        self.assertIn("compat", ag["pet"])
        # ihmal ölümü → yas
        ag["money"] = 0
        ag["depression"] = 80
        for d in range(2, 8):
            day = f"2026-12-{d:02d}"
            self.w.step_day("p1", day, avg_needs=60, traits=t, catalog=CATALOG)
            self.w.apply_due_lived_actions(
                "p1", day, 1439, traits=t, catalog=CATALOG,
                agenda={"blocks": [{"start_min": 480, "dur_min": 60, "intent": "dinlen", "atoms": ["dinlen"]}]},
            )
            if ag["pet"] is None:
                break
        self.assertIsNone(ag["pet"])
        self.assertTrue(petm.mourning_active(ag, "2026-12-07"))
        self.assertEqual(self.w.adopt_pet("p1", "2026-12-07", "balık", name="Mırnav")["status"], "mourning")
        # yas bitince
        self.assertFalse(petm.mourning_active(ag, ag["pet_mourning_until"]))
        ag["money"] = 20000
        ok = self.w.adopt_pet("p1", ag["pet_mourning_until"], "balık", name="Mırnav", traits=t)
        self.assertEqual(ok["status"], "adopted")

    def test_natural_death_chance_ramps(self) -> None:
        self.assertEqual(petm.natural_death_chance("balık", "2026-01-01", "2026-01-20"), 0.0)
        self.assertGreater(petm.natural_death_chance("balık", "2026-01-01", "2026-04-01"), 0.0)

    def test_free_species_name_keeps_own_animal_talk(self) -> None:
        """Serbest tür adı kapalı listedeki sözcüğü içeriyorsa kendi hayvanından söz etmek uydurma sayılmaz."""
        cat = {"name": "Mırnav", "species": "tekir kedi", "alive": True}
        fish = {"name": "Zeytin", "species": "japon balığı", "alive": True}
        self.assertFalse(petm.text_invents_pet("Kedim mama yedi", cat))
        self.assertFalse(petm.text_invents_pet("Balığıma yem verdim", fish))
        self.assertTrue(petm.text_invents_pet("Mırnav klasik kedi gibi bakıyor", fish))

    def test_missing_species_is_not_invented_as_cat(self) -> None:
        pet = petm.normalize_pet({"name": "Mırnav", "alive": True, "adopted_day": "2026-12-01"})
        self.assertNotEqual(pet.get("species"), "kedi")
        ag = self.w.get_agent("p1", "Ada")
        ag["money"] = 20000
        ag["pet"] = {"name": "Mırnav", "species": "balık", "alive": True, "adopted_day": "2026-12-01", "hunger": 80, "affection": 70}
        import random
        self.w._step_pet(ag, "2026-12-02", pers.normalize_traits({}), random.Random(1), [])
        self.assertEqual(ag["pet"]["species"], "balık")
        care = next(
            e for e in (ag.get("_day_rich_events") or [])
            if str(e.get("ref") or "").startswith("pet_care")
        )
        joined = " ".join(care.get("lines") or [])
        self.assertNotIn("Mama", joined)
        self.assertIn("Yem", joined)
        econ = [
            row for row in (ag.get("economy_log") or [])
            if row.get("kind") == "pet_food"
        ]
        self.assertTrue(econ)
        note = str(econ[-1].get("note") or "")
        self.assertIn("yemi", note.lower())
        self.assertNotIn("mama", note.lower())
        self.assertNotIn("mamai", note.lower())

    def test_cat_food_economy_note_says_mamasi(self) -> None:
        """Kedi bakımı ekonomide mama diye yazılır; bozuk ek kullanılmaz."""
        ag = self.w.get_agent("p1", "Ada")
        ag["money"] = 20000
        ag["pet"] = {
            "name": "Pamuk", "species": "kedi", "alive": True,
            "adopted_day": "2026-12-01", "hunger": 80, "affection": 70,
        }
        import random
        self.w._step_pet(ag, "2026-12-02", pers.normalize_traits({}), random.Random(1), [])
        econ = [
            row for row in (ag.get("economy_log") or [])
            if row.get("kind") == "pet_food"
        ]
        self.assertTrue(econ)
        note = str(econ[-1].get("note") or "")
        self.assertIn("maması", note.lower())
        self.assertNotIn("mamai", note.lower())

    def test_prompts_keep_pet_species(self) -> None:
        """Ad tek başına türü söylemez; sohbet ve özet türü de görmeli."""
        import messaging as msg
        import session_writer as sw

        self.w.adopt_pet("p1", "2026-12-01", "balık", name="Mırnav")
        state = self.w.agent_prompt_state("p1", day="2026-12-02")
        social = ss.SocialState(Path(self.tmp.name) / "s.json")
        me = {"agent_id": "p1", "name": "Haldun", "traits": {}}
        dm = msg.build_prompt(
            "2026-12-02", 720, me, [{"agent_id": "p2", "name": "Refik", "blurb": ""}],
            [], {"blocks": []}, social, True, {}, [], world_state=state,
        )
        surf = sw.build_prompt(
            "surf", me, "2026-12-02",
            {"start_min": 600, "dur_min": 40, "intent": "leisure", "ai": "surf", "atoms": ["pc_surf"]},
            "", None, CATALOG, [], world_state=state,
        )
        summary = ms_sum.build_summary_prompt(
            "2026-12-02", me, [], [], social, [], world_state=state,
        )
        for prompt in (dm, surf, summary):
            self.assertIn("Mırnav", prompt)
            self.assertIn("balık", prompt)
        self.assertIn("yem de", ms_sum.SUMMARY_SYSTEM)
        self.assertIn("kediye çevirme", ms_sum.SUMMARY_SYSTEM)

        captured = []

        class Rec:
            def complete(self, system: str, prompt: str) -> str:
                captured.append(prompt)
                return json.dumps({"title": "Bir yıl", "chapter": "Balıkla geçen yıl."}, ensure_ascii=False)

        ms_sum.generate_year_chapter(
            social, "p1", "2026-12-02", 31, me, Rec(), None, world_state=state,
        )
        self.assertTrue(captured)
        self.assertIn("Mırnav (balık)", captured[0])

    def test_digest_rejects_fish_called_cat_or_mama(self) -> None:
        social = ss.SocialState(Path(self.tmp.name) / "digest.json")
        me = {"agent_id": "p1", "name": "Haldun", "traits": {}}
        bad = json.dumps({
            "digest": "Mırnav yine mamasına burun kıvırdı, klasik kedi gibi takıldı.",
            "bond_notes": {},
            "pair_summaries": {},
        }, ensure_ascii=False)
        client = FakeClient([bad, bad])
        res = ms_sum.summarize_agent_day(
            "2026-12-06", me, [], [], social, client, None,
            world_state={"pet": {"name": "Mırnav", "species": "balık", "alive": True}},
        )
        self.assertNotEqual(res.get("status"), "done")
        self.assertFalse(social.get_digest("p1", ""))


class BondConflictTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.s = ss.SocialState(Path(self.tmp.name) / "s.json")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_confidant_and_conflict_cap(self) -> None:
        p = self.s.get_pair("a", "b")
        p["bond"] = 90
        self.s.apply_tone("a", "b", "warm", day="2026-12-01")
        self.assertEqual(self.s.stage_of("a", "b"), "sırdaş")
        self.assertTrue(p.get("title_pending") or p.get("relationship_title"))

        p2 = self.s.get_pair("c", "d")
        p2["bond"] = 40
        self.s.apply_tone("c", "d", "hurt", day="2026-12-01")
        self.s.apply_tone("c", "d", "hurt", day="2026-12-01")
        self.assertIsNotNone(p2.get("conflict"))
        self.assertFalse(p2["conflict"].get("resolved_day"))
        # Sabit "kırgınlık…" metni yok: yalnız conflict bayrağı; open_loops'a yazılmaz.
        self.assertNotIn("topic", p2["conflict"])
        self.assertFalse(any("çatışma" in self.s._loop_topic(x) or "kırgın" in self.s._loop_topic(x)
                             for x in p2["open_loops"]))
        self.assertEqual(self.s.open_loop_topics("c", "d"), [])

        # 7 gün onarılmaz → tavan
        for i in range(1, 9):
            self.s.apply_daily_decay(f"2026-12-{i+1:02d}")
        self.assertEqual(p2.get("bond_cap"), ss.CONFLICT_BOND_CAP)
        p2["bond"] = 95
        self.s._apply_bond_cap(p2)
        self.assertEqual(p2["bond"], ss.CONFLICT_BOND_CAP)

        # warm onarır
        p3 = self.s.get_pair("e", "f")
        p3["bond"] = 30
        self.s.apply_tone("e", "f", "hurt", day="2026-12-10")
        self.s.apply_tone("e", "f", "hurt", day="2026-12-10")
        self.s.apply_tone("e", "f", "warm", day="2026-12-11")
        self.assertIsNotNone(p3["conflict"].get("resolved_day"))

    def test_birthday_bond_boost(self) -> None:
        self.s.get_pair("a", "b")["bond"] = 10
        out = self.s.birthday_bond_boost("a", ["b", "c"], "2026-12-01")
        self.assertEqual(self.s.bond_of("a", "b"), 11)
        self.assertTrue(any(x["peer"] == "b" for x in out))

    def test_relationship_title_llm(self) -> None:
        p = self.s.get_pair("a", "b")
        p["bond"] = 92
        p["title_pending"] = True
        client = FakeClient([{"title": "gece sohbet sırdaşları"}])
        res = ms_sum.generate_relationship_title(
            self.s, "a", "b", "2026-12-01", {"a": "Ada", "b": "Ege"}, client,
        )
        self.assertEqual(res["status"], "published")
        self.assertEqual(p["relationship_title"], "gece sohbet sırdaşları")


class ShortRepeatTests(unittest.TestCase):
    def test_identical_short_greeting_is_repetitive(self) -> None:
        self.assertEqual(
            ss.is_repetitive("Günaydın Refik!", ["Günaydın Refik!"]),
            "Günaydın Refik!",
        )


class RepetitionTests(unittest.TestCase):
    def test_ngram_and_identical_agenda(self) -> None:
        msgs = [
            {"day": "2026-12-01", "text": "akşam dizi izledim sonra kahve yaptım"},
            {"day": "2026-12-02", "text": "akşam dizi izledim sonra kahve yaptım yine"},
        ]
        dm = rpm.dm_ngram_score(msgs, "2026-12-03")
        self.assertGreater(dm["score"], 0.4)

        agenda = {
            "blocks": [
                {"intent": "work", "atoms": ["pc_is"]},
                {"intent": "meal", "atoms": ["ye_masa"]},
                {"intent": "sleep", "atoms": ["uyu"]},
            ]
        }
        fp = rpm.agenda_fingerprint(agenda)
        hist = [
            {"day": "2026-12-01", "fingerprint": fp, "signature": rpm.agenda_atom_signature(agenda)},
            {"day": "2026-12-02", "fingerprint": fp, "signature": rpm.agenda_atom_signature(agenda)},
        ]
        rej = rpm.reject_identical_agenda(hist, agenda, "2026-12-03")
        self.assertIsNotNone(rej)
        near = {
            "blocks": [
                {"intent": "work", "atoms": ["pc_is"]},
                {"intent": "meal", "atoms": ["ye_masa"]},
                {"intent": "sleep", "atoms": ["uyu"]},
                {"intent": "fun", "atoms": ["dizi"]},
            ]
        }
        base_sig = rpm.agenda_atom_signature(agenda)
        # Jaccard 3/4 = 0.75 < 0.85 → benzerlik reddi yok; birebir değil
        sim_hist = [{"day": "2026-12-02", "fingerprint": "aaaa", "signature": base_sig}]
        self.assertIsNone(rpm.reject_similar_agenda(sim_hist, near, "2026-12-03"))
        clone = {
            "blocks": [
                {"intent": "work", "atoms": ["pc_is"]},
                {"intent": "meal", "atoms": ["ye_masa"]},
                {"intent": "sleep", "atoms": ["uyu"]},
            ]
        }
        # aynı imza → Jaccard 1.0
        self.assertIsNotNone(rpm.reject_similar_agenda(sim_hist, clone, "2026-12-03"))
        self.assertTrue(str(rpm.reject_clone_agenda(sim_hist, clone, "2026-12-03")).startswith("agenda_similar")
                        or rpm.reject_identical_agenda(sim_hist, clone, "2026-12-03"))
        hint = rpm.director_anti_repeat_hint([
            {"day": "2026-12-01", "signature_preview": "work→meal"},
            {"day": "2026-12-02", "signature_preview": "work→meal"},
        ])
        self.assertIn("Son 3 gün", hint)

    def test_order_concentration_and_report(self) -> None:
        orders = [{"item": "Kahve X", "shop": "Cafe"}, {"item": "Kahve Y", "shop": "Cafe"},
                  {"item": "Kahve Z", "shop": "Cafe"}, {"item": "Kitap", "shop": "Lib"}]
        oc = rpm.order_category_concentration(orders)
        self.assertTrue(oc["warn"] or oc["concentration"] >= 0.5)
        rep = rpm.evaluate_report(
            today="2026-12-03",
            messages=[],
            agenda_history=[],
            orders=orders,
            pairs={},
        )
        self.assertIn("day", rep)


class WeeklySummarizerHookTests(unittest.TestCase):
    DIGEST = json.dumps({
        "digest": "Pazar sakin geçti, kitap ve çay.",
        "bond_notes": {},
        "pair_summaries": {},
    })

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.social = ss.SocialState(Path(self.tmp.name) / "s.json")
        self.a = {"agent_id": "a1", "name": "Ada", "archetype": "desk_bee"}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_sunday_weekly_from_summarize_is_llm(self) -> None:
        weekly = {"text": "Hafta boyunca Ada kitap okudu ve dinlendi."}
        client = FakeClient([self.DIGEST, weekly])
        # 2026-12-06 Pazar
        res = ms_sum.summarize_agent_day("2026-12-06", self.a, [], [], self.social, client, None)
        self.assertEqual(res["status"], "done")
        self.assertEqual(res["weekly"]["status"], "published")
        self.assertEqual(client.calls, 2)  # digest + haftalık
        rows = self.social.memory_of("a1")["weekly"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], weekly["text"])
        self.assertNotIn("source", rows[0])
        self.assertFalse(self.social.memory_of("a1")["weekly_pending"])

    def test_weekly_llm_fail_goes_pending_no_host_text(self) -> None:
        # digest tamam, haftalık çağrı hata → host 'Sakin bir hafta' yazılmaz
        client = FakeClient([self.DIGEST])  # ikinci çağrı: RuntimeError
        res = ms_sum.summarize_agent_day("2026-12-06", self.a, [], [], self.social, client, None)
        self.assertEqual(res["status"], "done")
        self.assertEqual(res["weekly"]["status"], "pending")
        mem = self.social.memory_of("a1")
        self.assertEqual(mem["weekly"], [])
        self.assertTrue(mem["weekly_pending"])
        self.assertEqual(mem["weekly_pending_end"], "2026-12-06")
        self.assertIsNone(mem["last_weekly_end"])
        self.assertNotIn("Sakin bir hafta", json.dumps(self.social.data, ensure_ascii=False))

    def test_weekly_empty_text_pending_then_retry_publishes(self) -> None:
        bad = FakeClient([self.DIGEST, {"text": "  "}])
        ms_sum.summarize_agent_day("2026-12-06", self.a, [], [], self.social, bad, None)
        mem = self.social.memory_of("a1")
        self.assertTrue(mem["weekly_pending"])
        self.assertEqual(mem["weekly"], [])
        ok = FakeClient([{"text": "Geç gelen haftalık özet."}])
        res = ms_sum.generate_weekly(self.social, "a1", mem["weekly_pending_end"], ok, None, me=self.a)
        self.assertEqual(res["status"], "published")
        mem = self.social.memory_of("a1")
        self.assertEqual(mem["weekly"][-1]["text"], "Geç gelen haftalık özet.")
        self.assertFalse(mem["weekly_pending"])
        self.assertEqual(mem["last_weekly_end"], "2026-12-06")

    def test_weekly_no_client_pending(self) -> None:
        res = ms_sum.generate_weekly(self.social, "a1", "2026-12-06", None, None, me=self.a)
        self.assertEqual(res["status"], "pending")
        self.assertEqual(self.social.memory_of("a1")["weekly"], [])
        self.assertTrue(self.social.memory_of("a1")["weekly_pending"])

    def test_non_sunday_no_weekly(self) -> None:
        client = FakeClient([self.DIGEST])
        res = ms_sum.summarize_agent_day("2026-12-05", self.a, [], [], self.social, client, None)
        self.assertNotIn("weekly", res)
        self.assertEqual(client.calls, 1)


class HurtDmLifeTests(unittest.TestCase):
    def test_hurt_dm_lowers_recipient_mood_without_social_gain(self) -> None:
        """Alıcı okuyunca kırıldığını söylerse ruh hali düşer; sosyal çubuğu dolmaz."""
        import budget as bg
        import messaging as msg

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        world = ws.WorldState(root / "world.json")
        social = ss.SocialState(root / "social.json")
        budget = bg.DailyBudget(root / "budget.json", limit=20)
        a = {"agent_id": "a1", "name": "Ada", "archetype": "socialite", "blurb": "", "traits": {}, "digest": ""}
        b = {"agent_id": "b1", "name": "Bora", "archetype": "socialite", "blurb": "", "traits": {}, "digest": ""}
        for row in (a, b):
            ag = world.get_agent(row["agent_id"], row["name"])
            ag["mood"] = 70
            ag["needs"]["social"] = 50
        agenda = {
            "blocks": [
                {"start_min": 600, "dur_min": 200, "intent": "leisure", "atoms": ["tel_chat"], "ai": "chat"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ]
        }
        msg._save_message({
            "id": "in1", "day": "2026-12-02", "minute": 640, "author": "a1", "to": "b1",
            "channel": "phone", "text": "bugun konusabilir miyiz biraz", "read": False,
        }, root / "threads")
        reply = json.dumps({
            "actions": [{"to": "a1", "text": "simdi ugrasma benimle lutfen", "mood": 0}],
        }, ensure_ascii=False)
        hurt = json.dumps({
            "actions": [{"to": "b1", "text": [], "mood": -8, "feeling": "Bu cevap çok kırıcıydı."}],
        }, ensure_ascii=False)
        eng = msg.SessionEngine(
            "2026-12-02", [a, b], {"a1": agenda, "b1": agenda},
            FakeClient([reply, hurt]), root / "threads", social, budget, world=world,
        )
        eng._queue.clear()
        eng.schedule_session(700, "b1", "reply")
        ran = eng.step_to(700)
        self.assertEqual(ran[0]["status"], "sent")
        self.assertEqual(int(world.get_agent("a1")["mood"]), 70)  # henüz okumadı
        eng.step_to(710)
        recipient = world.get_agent("a1")
        self.assertLess(int(recipient["mood"]), 70)
        self.assertLessEqual(int(recipient["needs"]["social"]), 50)

    def test_delayed_dm_episode_uses_room_at_session_minute(self) -> None:
        """Toplu step_to geçmiş DM'yi o anki odaya değil, oturum dakikasındaki odaya yazar."""
        import budget as bg
        import messaging as msg

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        world = ws.WorldState(root / "world.json")
        social = ss.SocialState(root / "social.json")
        budget = bg.DailyBudget(root / "budget.json", limit=20)
        a = {"agent_id": "a1", "name": "Ada", "archetype": "socialite", "blurb": "", "traits": {}, "digest": ""}
        b = {"agent_id": "b1", "name": "Bora", "archetype": "socialite", "blurb": "", "traits": {}, "digest": ""}
        for row in (a, b):
            world.get_agent(row["agent_id"], row["name"])
        world.get_agent("b1")["current_room"] = "Banyo"
        agenda = {
            "blocks": [
                {"start_min": 600, "dur_min": 80, "intent": "is", "atoms": ["mail"], "ai": "none"},
                {"start_min": 680, "dur_min": 30, "intent": "banyo", "atoms": ["dus"], "ai": "none"},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
            ]
        }
        msg._save_message({
            "id": "in1", "day": "2026-12-02", "minute": 610, "author": "a1", "to": "b1",
            "channel": "phone", "text": "toplantı notunu gördün mü", "read": False,
        }, root / "threads")
        reply = json.dumps({
            "channel": "phone",
            "actions": [{"type": "reply", "to": "a1", "text": "gördüm birazdan dönerim", "tone": "neutral"}],
        }, ensure_ascii=False)
        eng = msg.SessionEngine(
            "2026-12-02", [a, b], {"a1": agenda, "b1": agenda},
            FakeClient([reply]), root / "threads", social, budget, world=world,
        )
        eng._queue.clear()
        eng.schedule_session(630, "b1", "reply")
        ran = eng.step_to(700)
        self.assertEqual(ran[0]["status"], "sent")
        dm_eps = [e for e in social.get_agent("b1")["episodes"] if e.get("kind") == "dm"]
        self.assertTrue(dm_eps)
        self.assertEqual(dm_eps[-1].get("minute"), 630)
        self.assertEqual(dm_eps[-1].get("room"), "Salon")
        self.assertNotEqual(dm_eps[-1].get("room"), "Banyo")


if __name__ == "__main__":
    unittest.main()
