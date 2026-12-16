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
            self.w.step_day("p1", f"2026-12-{d:02d}", avg_needs=60, traits=t, catalog=CATALOG)
            if ag["pet"] is None:
                break
        self.assertIsNone(ag["pet"])
        self.assertTrue(petm.mourning_active(ag, "2026-12-07"))
        self.assertEqual(self.w.adopt_pet("p1", "2026-12-07", "balık")["status"], "mourning")
        # yas bitince
        self.assertFalse(petm.mourning_active(ag, ag["pet_mourning_until"]))
        ag["money"] = 20000
        ok = self.w.adopt_pet("p1", ag["pet_mourning_until"], "balık", traits=t)
        self.assertEqual(ok["status"], "adopted")

    def test_natural_death_chance_ramps(self) -> None:
        self.assertEqual(petm.natural_death_chance("balık", "2026-01-01", "2026-01-20"), 0.0)
        self.assertGreater(petm.natural_death_chance("balık", "2026-01-01", "2026-04-01"), 0.0)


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


if __name__ == "__main__":
    unittest.main()
