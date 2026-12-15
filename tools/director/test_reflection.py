"""Faz 2: önem puanı, yansıma tetikleyicisi ve önem tabanlı dönüm noktaları (Generative Agents ilhamı).

Kapsam: deterministik önem tablosu; eşik ve `reflected_upto` imleci; yansımanın yalnız LLM metninden
saklanması (K10); dönüm noktası = önem ≥ 6 (yıllık/haftalık/yansıma/dijest hariç); özetleyicinin
aynı çağrıda yansıma istemesi.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import memory_model as memm  # noqa: E402
import memory_summarizer as ms  # noqa: E402
import social_state as ss  # noqa: E402

DAY = "2026-12-07"  # Pazartesi (haftalık özet tetiklenmez)
NEXT = "2026-12-08"
AID = "a1"
ME = {"agent_id": AID, "name": "Mira", "archetype": "socialite"}


class FakeClient:
    model = "fake-model"

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.users: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.users.append(user)
        if not self.replies:
            raise RuntimeError("no more replies")
        return self.replies.pop(0)


def ep(kind: str, minute: int = 0, day: str = DAY, ref: str = "", text: str = "") -> dict:
    return {"day": day, "minute": minute, "kind": kind, "ref": ref, "text": text}


class ImportanceTests(unittest.TestCase):
    def test_importance_table_is_deterministic_and_bounded(self) -> None:
        cases = [
            (ep("birthday", ref="birthday:31"), 7),
            (ep("career", ref="career_stay"), 2),
            (ep("career", ref="career_fired"), 8),
            (ep("career", ref="career_hired"), 7),
            (ep("life_goal", ref="life_goal_done"), 9),
            (ep("life_goal", ref="life_goal_milestone"), 6),
            (ep("crisis", ref="crisis_end_life"), 10),
            (ep("mourning", ref="mourning:friend"), 9),
            (ep("surf", text="Yağmur listesi"), 2),
            (ep("agenda", ref="blk_600"), 1),
            (ep("uydurma_tur"), 2),
        ]
        for e, want in cases:
            with self.subTest(e=e):
                got = memm.episode_importance(e)
                self.assertEqual(got, want)
                self.assertTrue(1 <= got <= 10)


class MilestoneTests(unittest.TestCase):
    def test_milestones_follow_importance_not_kind_list(self) -> None:
        episodes = [
            ep("surf", 10, text="gezinme"),
            ep("dm", 20, text="sohbet"),
            ep("digest", 1439, text="gün özeti"),
            ep("yearly", 1, text="Bölüm: metin"),
            ep("weekly", 1438, text="hafta"),
            ep("career", 100, ref="career_stay"),
            ep("career", 110, ref="career_hired"),
            ep("goal", 120, ref="savings_goal_set:500", text="Bisiklet"),
            ep("life_goal", 200, ref="life_goal_milestone", text="Kilometre taşı"),
            ep("rebirth", 300, ref="rebirth"),
        ]
        rows = memm.timeline_for_web(None, episodes=episodes)
        milestones = [r for r in rows if r["kind"] == "milestone"]
        self.assertEqual([m["ref"] for m in milestones], ["rebirth", "life_goal_milestone", "career_hired"])
        self.assertNotIn("yearly", [m["source_kind"] for m in milestones])  # damıtılmış kayıt dönüm noktası olmaz
        self.assertNotIn("digest", [m["source_kind"] for m in milestones])
        self.assertNotIn("savings_goal_set:500", [m["ref"] for m in milestones])  # önem 5 < eşik 6

    def test_reflections_appear_in_timeline_newest_first(self) -> None:
        mem = memm.empty_memory_ext()
        memm.add_reflection(mem, "2026-12-05", "Eski yansıma.", 61)
        memm.add_reflection(mem, "2026-12-06", "Yeni yansıma.", 70)
        rows = [r for r in memm.timeline_for_web(mem, episodes=[]) if r["kind"] == "reflection"]
        self.assertEqual([r["text"] for r in rows], ["Yeni yansıma.", "Eski yansıma."])


class ReflectionTriggerTests(unittest.TestCase):
    def test_below_threshold_no_reflection(self) -> None:
        episodes = [ep("agenda", m, ref=f"blk_{m}") for m in range(3)] + [ep("surf", 50, text="x")]
        self.assertIsNone(memm.reflection_candidates(None, episodes))

    def test_threshold_triggers_with_top_events_only(self) -> None:
        episodes = [ep("agenda", 1, ref="blk_1")]
        episodes += [ep("dm", 100 + m, text=f"sohbet {m}") for m in range(12)]  # 36
        episodes += [ep("career", 300, ref="career_hired", text="Gece"), ep("career", 310, ref="career_hired")]  # 14
        episodes += [ep("mourning", 500, ref="mourning:x", text="Kayıp")]  # 9
        cand = memm.reflection_candidates(None, episodes)
        self.assertIsNotNone(cand)
        self.assertEqual(cand["importance_sum"], 60)
        self.assertEqual(len(cand["events"]), memm.REFLECTION_EVENTS)
        self.assertEqual(cand["events"][0]["kind"], "mourning")
        self.assertEqual(cand["events"][0]["importance"], 9)
        for e in cand["events"]:
            self.assertEqual(set(e), {"day", "minute", "kind", "importance", "event"})  # kimlik/ad yok

    def test_cursor_excludes_already_reflected_days(self) -> None:
        episodes = ([ep("mourning", 500, text="Kayıp")] + [ep("dm", 100 + m) for m in range(12)]
                    + [ep("career", 9, ref="career_hired"), ep("career", 10, ref="career_hired"), ep("agenda", 1, ref="blk_1")])  # 60
        mem = memm.empty_memory_ext()
        self.assertIsNotNone(memm.reflection_candidates(mem, episodes))
        memm.add_reflection(mem, DAY, "Bugün zor bir gündü.", 60)
        self.assertEqual(mem["reflected_upto"], [DAY, 1439])
        self.assertIsNone(memm.reflection_candidates(mem, episodes))  # aynı gün tekrar sayılmaz
        later = ([ep("mourning", 5, day=NEXT, text="Yeni kayıp")] + [ep("dm", m, day=NEXT) for m in range(12)]
                 + [ep("career", 7, day=NEXT, ref="career_hired"), ep("career", 8, day=NEXT, ref="career_hired"),
                    ep("agenda", 9, day=NEXT, ref="blk_9")])  # 60
        cand = memm.reflection_candidates(mem, episodes + later)
        self.assertIsNotNone(cand)
        self.assertTrue(all(e["day"] == NEXT for e in cand["events"]))

    def test_non_experience_kinds_never_count(self) -> None:
        episodes = [ep("digest", m, text="d") for m in range(50)] + [ep("yearly", 1, text="y")] * 5
        self.assertIsNone(memm.reflection_candidates(None, episodes))


class StorageTests(unittest.TestCase):
    def test_parse_reflection_rules(self) -> None:
        self.assertEqual(len(memm.parse_reflection({"reflection": "x" * 400})), memm.MAX_REFLECTION_CHARS)
        self.assertIsNone(memm.parse_reflection({"reflection": "   "}))
        self.assertIsNone(memm.parse_reflection({}))
        self.assertIsNone(memm.parse_reflection("bad"))  # type: ignore[arg-type]

    def test_reflections_capped_and_retrieval_gets_last_two(self) -> None:
        mem = memm.empty_memory_ext()
        for i in range(memm.REFLECTION_KEEP + 2):
            memm.add_reflection(mem, f"2026-11-{i + 1:02d}", f"Yansıma {i}", 60)
        self.assertEqual(len(mem["reflections"]), memm.REFLECTION_KEEP)
        bundle = memm.build_retrieval("", mem)
        self.assertEqual([r["text"] for r in bundle["reflections"]],
                         [f"Yansıma {memm.REFLECTION_KEEP}", f"Yansıma {memm.REFLECTION_KEEP + 1}"])
        self.assertIn("Yansıma (", memm.retrieval_flat_text(bundle))

    def test_ensure_keeps_reflections_from_raw_record(self) -> None:
        raw = {"weekly": [], "reflections": [{"day": DAY, "text": "Kayıtlı yansıma."}], "reflected_upto": [DAY, 1439]}
        m = memm.ensure_memory_ext(raw)
        self.assertEqual(m["reflections"][0]["text"], "Kayıtlı yansıma.")
        self.assertEqual(m["reflected_upto"], [DAY, 1439])
        self.assertEqual(memm.ensure_memory_ext({"reflections": "bozuk"})["reflections"], [])


class SummarizerIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.social = ss.SocialState(Path(tmp.name) / "social.json")

    def _seed_important_day(self) -> None:
        for m in range(12):
            self.social.add_episode(AID, DAY, 100 + m, "dm", f"sohbet {m}")
        self.social.add_episode(AID, DAY, 500, "mourning", "Kayıp", ref="mourning:x")
        # Aynı ref ama farklı metin → upsert ezmez; eşik için iki kariyer puanı gerekir
        self.social.add_episode(AID, DAY, 300, "career", "Gece Nöbetçisi", ref="career_hired")
        self.social.add_episode(AID, DAY, 310, "career", "İkinci işe alındı", ref="career_hired")
        self.social.add_episode(AID, DAY, 1, "agenda", "", ref="blk_1")

    def _digest(self, **extra) -> str:
        obj = {"digest": "Bugün Mira çok konuştu ve yeni işe başladı; akşam yorgun döndü."}
        obj.update(extra)
        return json.dumps(obj, ensure_ascii=False)

    def test_threshold_requests_and_stores_reflection(self) -> None:
        self._seed_important_day()
        reply = self._digest(reflection="Kayıp beni sohbete yaklaştırdı; yeni işe alışmak sabır istiyor.")
        client = FakeClient([reply])
        res = ms.summarize_agent_day(DAY, ME, [], [], self.social, client)
        self.assertEqual(res["status"], "done")
        self.assertTrue(res["reflection"])
        self.assertIn("reflection_request", client.users[0])
        mem = self.social.memory_of(AID)
        self.assertEqual(mem["reflections"][-1]["text"], "Kayıp beni sohbete yaklaştırdı; yeni işe alışmak sabır istiyor.")
        self.assertEqual(mem["reflected_upto"], [DAY, 1439])
        # Yansıma metni deneyim değildir: sonraki sayımda ağırlığı yoktur
        self.assertIsNone(memm.reflection_candidates(mem, self.social.get_agent(AID)["episodes"]))

    def test_missing_reflection_keeps_threshold_for_next_day(self) -> None:
        self._seed_important_day()
        client = FakeClient([self._digest()])  # LLM yansıma yazmadı
        res = ms.summarize_agent_day(DAY, ME, [], [], self.social, client)
        self.assertEqual(res["status"], "done")
        self.assertFalse(res["reflection"])
        mem = self.social.memory_of(AID)
        self.assertEqual(mem["reflections"], [])
        self.assertIsNone(mem["reflected_upto"])  # imleç ilerlemez → eşik sonraki güne kalır
        self.assertIsNotNone(memm.reflection_candidates(mem, self.social.get_agent(AID)["episodes"]))

    def test_below_threshold_prompt_has_no_reflection_request(self) -> None:
        self.social.add_episode(AID, DAY, 10, "surf", "Hafif gezinme")
        client = FakeClient([self._digest()])
        res = ms.summarize_agent_day(DAY, ME, [], [], self.social, client)
        self.assertFalse(res["reflection"])
        self.assertNotIn("reflection_request", client.users[0])


if __name__ == "__main__":
    unittest.main()
