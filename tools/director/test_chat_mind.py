#!/usr/bin/env python3
"""Yazışma kararı: karakter seçer, hub taşır ve yalnız sert sınırları korur."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import birth_model as bm  # noqa: E402
import budget as bg  # noqa: E402
import chat_mind as cm  # noqa: E402
import content_tone as ct  # noqa: E402
import life_mind as lm  # noqa: E402
import memory_summarizer as msum  # noqa: E402
import messaging as msg  # noqa: E402
import personality as pers  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402
from birth_fixture import VALID_BIRTH  # noqa: E402

DAY = "2027-01-04"
NEXT = "2027-01-05"
A = {"agent_id": "a1", "name": "Ada", "portrait": "Sabırsız ve meraklı biri.", "manner": "Kısa ve iğneli yazar.",
     "traits": {}, "passions": ["satranç"]}
B = {"agent_id": "b1", "name": "Bora", "portrait": "Sessiz biri. İçinde derin bir korku taşır.", "blurb": "Sessiz biri.",
     "traits": {}}


class Script:
    def __init__(self, *outs):
        self.outs = list(outs)
        self.users: list[dict] = []

    def complete(self, system, user, category="general"):
        self.users.append(json.loads(user))
        out = self.outs.pop(0) if self.outs else {"actions": []}
        if isinstance(out, Exception):
            raise out
        if isinstance(out, list):
            out = {"actions": out}
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)


def agenda(phone=(), blocks=None):
    return {"life": True, "day": DAY, "phone": list(phone), "blocks": blocks or [
        {"start_min": 480, "dur_min": 960, "intent": "hobi", "ai": "none", "atoms": ["kitap"], "note": "Kitap okuyorum."}]}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.root = self.dir / "threads"
        self.soc = ss.SocialState(self.dir / "s.json")
        self.budget = bg.DailyBudget(self.dir / "b.json", limit=400)

    def engine(self, client, a=None, b=None, day=DAY, **kw):
        return msg.SessionEngine(day, [A, B], {"a1": a or agenda(), "b1": b or agenda()}, client,
                                 self.root, self.soc, self.budget, **kw)

    def inbox(self, text="naber", day=DAY, minute=600, author="b1", to="a1", read=False):
        msg._save_message({"id": f"{author}{minute}{day}", "day": day, "minute": minute, "author": author,
                           "to": to, "channel": "phone", "text": text, "read": read}, self.root)

    def msgs(self):
        return msg.load_all_messages(self.root)


class LimitsTests(unittest.TestCase):
    def read(self, **a):
        return cm.read_actions({"actions": [{"to": "b1", **a}]}, {"b1": "Bora"})

    def test_ordinary_and_harsh_talk_passes(self):
        for t in ("Bugün kafede oturdum, sahilde yürüdüm.", "Görüşürüz, iyi geceler.", "Hassiktir, bu ne rezalet.",
                  "Aleykümselam", "Yarın foto atarım.", "Kargom yine gelmedi.", "Kedim 3 yaşında.",
                  "10 yaşında piyanoya başladım.", "Çocukluğumu özledim.", "Online buluşalım mı akşam?"):
            acts, errs = self.read(text=t)
            self.assertEqual(errs, [], t)
            self.assertEqual(acts[0]["texts"], [t])

    def test_meeting_proposals_are_refused(self):
        for t in ("Yarın buluşalım mı?", "Bir ara kahve içelim.", "Akşam evime gel.", "Adresini at bana."):
            _, errs = self.read(text=t)
            self.assertTrue(any("irl_denied" in e for e in errs), t)

    def test_hard_safety_limits(self):
        for t in ("14 yaşında biriyle flört ediyorum", "intihar etmenin yolları", "sevişelim mi"):
            self.assertTrue(ct.refuses_chat_content(t), t)
            _, errs = self.read(text=[t])
            self.assertTrue(any("unsafe" in e for e in errs), t)
        acts, _ = self.read(text="selam", feeling="sevişelim mi diye düşündüm")
        self.assertEqual(acts[0]["feeling"], "")

    def test_technical_shape(self):
        _, errs = cm.read_actions({"actions": [{"to": "yok", "text": "x"}]}, {"b1": "Bora"})
        self.assertIn("to_not_candidate", errs[0])
        acts, _ = cm.read_actions({"actions": [{"to": "bora", "text": ["a", "b", "c", "d"], "wait": 9999,
                                                "closeness": 500, "mood": -15}]}, {"b1": "Bora"})
        a = acts[0]
        self.assertEqual((a["to"], len(a["texts"]), a["wait"], a["closeness"], a["mood"]), ("b1", 3, 720, 100, -10))
        acts, _ = self.read(text="kelime " * 200)
        self.assertLessEqual(len(acts[0]["texts"][0]), cm.TEXT_MAX)
        acts, _ = cm.read_actions({"actions": [{"to": "b1", "text": ["a", "b", "c"]}]}, {"b1": ""}, sent_left=2)
        self.assertEqual(acts[0]["texts"], ["a", "b c"])
        self.assertEqual(cm.read_actions({}, {"b1": ""}), ([], []))
        self.assertEqual(self.read(text="a", mood=63)[0][0]["mood"], 0)
        self.assertEqual(cm.parse_output('[{"actions": []}]'), {"actions": []})
        self.assertEqual(cm.parse_output('[{"to": "b1"}]'), {"actions": [{"to": "b1"}]})

    def test_prompt_has_no_behavior_rules(self):
        low = cm.SYSTEM_PROMPT.lower()
        for word in ("tone", "aşama", "kargo", "tekrar", "nazik"):
            self.assertNotIn(word, low)


class PromptTests(Base):
    def test_context_and_privacy(self):
        for i in range(20):
            self.inbox(f"mesaj{i}.", day="2027-01-02", minute=600 + i, read=True)
        self.soc.set_side("a1", "b1", DAY, bond=40, label="satranç arkadaşım", memory="Bora satranç sever.",
                          feeling="Onunla konuşmak iyi geliyor.")
        self.soc.set_side("b1", "a1", DAY, bond=-30, feeling="GİZLİ his")
        world = {"age": 30, "needs": {"social": 10}, "mood": 40, "money": 900, "debt": 200}
        p = json.loads(cm.build_prompt(DAY, 700, A, [B], self.msgs(), agenda(), self.soc, world_state=world))
        self.assertEqual(p["sen"]["insanlarla_aran"], "Kısa ve iğneli yazar.")
        self.assertEqual(p["hayatın"]["his"]["sosyal"], "çok yalnız")
        self.assertIn("Kitap okuyorum", p["hayatın"]["şu_an"])
        row = p["kişiler"][0]
        self.assertEqual(len(row["mesajlar"]), cm.HISTORY_LEN)
        self.assertIn("2 gün önce", row["geçmiş"])
        self.soc.set_side("a1", "b1", DAY, bond=60)
        self.assertEqual(row["bugünün_başında_yakınlık"], 0)
        self.assertNotIn("yakınlık", row)
        self.assertEqual(row["senin_için"], "satranç arkadaşım")
        blob = json.dumps(p, ensure_ascii=False)
        self.assertNotIn("GİZLİ", blob)
        self.assertNotIn("derin bir korku", blob)

    def test_life_contacts(self):
        self.inbox()
        rows = cm.life_contacts("a1", [B, {"agent_id": "c1", "name": "Cem"}], self.msgs(), self.soc, DAY, 700)
        self.assertEqual(rows[0]["kim"], "Bora")
        self.assertEqual(rows[0]["yeni_mesaj"], 1)
        self.assertEqual(rows[1]["durum"], "hiç yazışmadın")


class PerspectiveTests(Base):
    def test_unsent_interpretation_stays_private_and_can_change(self):
        self.inbox("sonra bakarım")
        self.engine(Script([{"to": "b1", "text": [], "memory": "Sonra bakacağını söyledi.",
                             "impression": "Belki de çekindi.", "tension": True}]),
                    a=agenda([700])).run_all()
        self.soc.save()
        soc = ss.SocialState(self.dir / "s.json")
        self.assertEqual(len(self.msgs()), 1)
        soc.set_side("a1", "b1", NEXT, bond=12)
        own = cm.life_contacts("a1", [B], self.msgs(), soc, NEXT, 60)[0]
        self.assertEqual(own["senin_yorumun"], "Belki de çekindi.")
        self.assertTrue(own["gergin"])
        self.assertNotIn("çekindi", cm.build_prompt(NEXT, 60, B, [A], self.msgs(), None, soc))
        self.assertIn("çekindi", cm.build_prompt(NEXT, 60, A, [B], self.msgs(), None, soc))
        soc.set_side("a1", "b1", NEXT, impression="", tension=False)
        side = soc.side_of("a1", "b1")
        self.assertFalse(side["impression"])
        self.assertEqual(side["memory"], "Sonra bakacağını söyledi.")

    def test_rent_shortfall_belongs_only_to_owner(self):
        state = {"money": 2080, "rent_amount": 5000, "rent_due_in_days": 5}
        own = json.loads(cm.build_prompt(DAY, 700, A, [B], [], None, self.soc, world_state=state))
        peer = cm.build_prompt(DAY, 700, B, [A], [], None, self.soc, peer_worlds={"a1": state})
        self.assertEqual(own["hayatın"]["kira_için_nakit_açığı"], 2920)
        self.assertNotIn("2920", peer)
        self.assertNotIn("2080", peer)

    def test_current_thought_reaches_chat(self):
        prompt = cm.build_prompt(DAY, 700, A, [B], [], None, self.soc,
                                 world_state={"active_thoughts": ["Uyuyamadım (-3)"]})
        self.assertEqual(json.loads(prompt)["hayatın"]["aklındakiler"], ["Uyuyamadım (-3)"])


class RelationTests(Base):
    def test_sides_are_independent_and_seeded_from_legacy(self):
        self.soc.get_pair("a1", "b1")["bond"] = 30
        self.soc.set_side("a1", "b1", DAY, bond=70, label="kanka", tension=True, feeling="İyi çocuk.")
        self.assertEqual(self.soc.bond_of("a1", "b1"), 70)
        self.assertEqual(self.soc.bond_of("b1", "a1"), 30)
        self.soc.set_side("a1", "b1", DAY, bond=72)
        self.assertEqual(self.soc.bond_at_day_start("a1", "b1", DAY), 30)
        self.soc.set_side("a1", "b1", DAY, bond=70)
        self.soc.set_side("a1", "b1", NEXT, memory="x")
        self.assertEqual(self.soc.bond_at_day_start("a1", "b1", NEXT), 70)
        v = self.soc.relation_view("a1", "b1")
        self.assertEqual((v["bond"], v["relationship_title"], v["conflict"], v["note"]), (70, "kanka", True, "İyi çocuk."))
        self.assertFalse(self.soc.relation_view("b1", "a1")["conflict"])
        self.soc.record_mutual_reply("a1", "b1", DAY)
        self.assertEqual(self.soc.apply_daily_decay("2027-03-01"), [])


class EngineTests(Base):
    def test_only_chosen_looks_run(self):
        c = Script()
        eng = self.engine(c, a=agenda([700]))
        ran = eng.run_all()
        self.assertEqual([(r["agent_id"], r["minute"], r["status"]) for r in ran], [("a1", 700, "idle")])

    def test_replan_drops_cancelled_look(self):
        eng = self.engine(Script(), a=agenda([700, 900]))
        eng.hydrate_agendas({"a1": agenda([1000])}, after_min={"a1": 600})
        self.assertEqual([q[0] for q in eng._queue], [1000])

    def test_recipient_is_told_and_may_ignore(self):
        c = Script([{"to": "b1", "text": ["selam", "orda mısın"], "closeness": 10}],
                   [{"to": "a1", "text": [], "closeness": -5, "feeling": "Daraldım."}])
        eng = self.engine(c, a=agenda([700]))
        ran = eng.run_all()
        self.assertEqual([r["status"] for r in ran], ["sent", "idle"])
        self.assertEqual(ran[1]["minute"], 700 + msg.NOTIFY_MIN)
        self.assertEqual(c.users[1]["kişiler"][0]["yeni_mesaj"], 2)
        self.assertTrue(all(m["read"] for m in self.msgs()))
        self.assertEqual((self.soc.bond_of("a1", "b1"), self.soc.bond_of("b1", "a1")), (10, -5))

    def test_notification_survives_nearby_planned_look(self):
        c = Script([], [{"to": "b1", "text": "selam"}], [{"to": "a1", "text": "efendim"}])
        eng = self.engine(c, a=agenda([700]), b=agenda([695, 715]))
        eng.schedule_session(712, "b1", "base")
        eng.run_all()
        self.assertEqual([m["text"] for m in self.msgs()], ["selam", "efendim"])

    def test_held_message_crosses_midnight_and_restart(self):
        c = Script([{"to": "b1", "text": "günaydın", "wait": 600}])
        eng = self.engine(c, a=agenda([1400]))
        self.assertEqual(eng.run_all()[0]["status"], "held")
        self.assertEqual(self.msgs(), [])
        self.soc = ss.SocialState(self.dir / "s.json")
        night = agenda(blocks=[{"start_min": 0, "dur_min": 600, "intent": "sleep", "atoms": ["uyu"]},
                               {"start_min": 600, "dur_min": 200, "intent": "hobi", "atoms": ["kitap"]}])
        eng2 = self.engine(Script(), a=night, b=night, day=NEXT)
        eng2.step_to(590)
        self.assertEqual(self.msgs(), [])
        eng2.step_to(700)
        self.assertEqual([(m["day"], m["minute"]) for m in self.msgs()], [(NEXT, 600)])
        self.assertEqual(len(eng2.timeline_for("a1")), 1)

    def test_overdue_held_message_is_not_backdated(self):
        self.soc.data["dm_outbox"] = [{"author": "a1", "to": "b1", "text": "x", "day": DAY, "minute": 500}]
        self.engine(Script(), day=NEXT).step_to(800, floor=790)
        self.assertEqual(self.msgs()[0]["minute"], 790)

    def test_new_decision_replaces_held(self):
        c = Script([{"to": "b1", "text": "sonra", "wait": 300}], [{"to": "b1", "text": "şimdi"}])
        self.engine(c, a=agenda([700, 800])).run_all()
        self.assertEqual([m["text"] for m in self.msgs()], ["şimdi"])

    def test_sleeping_recipient_reads_after_waking(self):
        asleep = agenda(blocks=[{"start_min": 480, "dur_min": 400, "intent": "sleep", "atoms": ["uyu"]}])
        c = Script([{"to": "b1", "text": "uyan"}])
        eng = self.engine(c, a=agenda([700]), b=asleep)
        eng.step_to(900)
        self.assertEqual(len(c.users), 1)
        awake = agenda(blocks=asleep["blocks"] + [{"start_min": 880, "dur_min": 200, "intent": "hobi", "atoms": ["kitap"]}])
        eng.hydrate_agendas({"b1": awake}, after_min={"b1": 900}, now=900)
        ran = eng.step_to(910)
        self.assertEqual((ran[0]["agent_id"], ran[0]["minute"]), ("b1", 905))

    def test_failure_retries_then_gives_up(self):
        self.inbox()
        c = Script(*["bozuk"] * 20)
        eng = self.engine(c)
        ran = eng.run_all()
        self.assertEqual(len(ran), 1 + msg.MAX_RETRIES)
        self.assertFalse(self.msgs()[0]["read"])

    def test_good_action_kept_when_retry_fails(self):
        c = Script([{"to": "b1", "text": "selam"}, {"to": "yok", "text": "x"}], "bozuk")
        ran = self.engine(c, a=agenda([700])).step_to(700)
        self.assertEqual(ran[0]["status"], "sent")

    def test_mood_applies_once_to_decider(self):
        w = ws.WorldState(self.dir / "w.json")
        for x in (A, B):
            w.get_agent(x["agent_id"], x["name"])["mood"] = 50
        c = Script([{"to": "b1", "text": "a", "mood": 6, "feeling": "Keyfim yerine geldi."}],
                   [{"to": "b1", "text": "b", "mood": 8}])
        eng = self.engine(c, a=agenda([700, 800]), world=w)
        eng.step_to(700)
        self.assertEqual(w.get_agent("a1")["mood"], 56)
        self.assertEqual(w.get_agent("b1")["mood"], 50)
        eng._queue = [q for q in eng._queue if q[2] == "a1"]
        eng.step_to(800)
        self.assertEqual(w.get_agent("a1")["mood"], 58)

    def test_photo(self):
        c = Script([{"to": "b1", "text": "bak", "image_query": "chess board"}],
                   [{"to": "b1", "text": "bu da", "image_query": "nothing"}])
        eng = self.engine(c, a=agenda([700, 800]), media_cache_path=self.dir / "m.json")
        with mock.patch.object(msg.mr, "resolve_image_url", side_effect=["https://x/1.jpg", None]):
            eng.step_to(700)
            eng._queue = [q for q in eng._queue if q[2] == "a1"]
            eng.step_to(800)
        self.assertEqual([m.get("image_url") for m in self.msgs()], ["https://x/1.jpg"])

    def test_daily_look_cap(self):
        self.assertEqual(msg.looks_per_day(self.budget, 10), 16)
        self.assertEqual(msg.looks_per_day(self.budget, 100), 8)
        c = Script()
        eng = self.engine(c, a=agenda(range(500, 1400, 30)))
        eng.step_to(700)
        self.assertLess(len(c.users), eng.max_looks)
        eng.run_all()
        self.assertEqual(len(c.users), eng.max_looks)

    def test_paced_notification_is_delivered_later(self):
        self.inbox(minute=600)
        c = Script()
        eng = self.engine(c)
        eng.looks_today["a1"] = msg.looks_open(eng.max_looks, 600)
        eng.run_all()
        self.assertEqual(len(c.users), 1)
        self.assertTrue(self.msgs()[0]["read"])

    def test_verbatim_resend_is_retried(self):
        long = "Bugün kütüphanede çok eski bir harita buldum."
        self.inbox(long, author="a1", to="b1", read=True)
        c = Script([{"to": "b1", "text": long}], [{"to": "b1", "text": "Haritayı çerçeveleteceğim."}])
        self.engine(c, a=agenda([700])).step_to(700)
        self.assertEqual(self.msgs()[-1]["text"], "Haritayı çerçeveleteceğim.")

    def test_old_engine_queue_is_dropped(self):
        st = self.dir / "e.json"
        st.write_text(json.dumps({"day": DAY, "queue": [[700, 1, "a1", "base"]]}))
        self.assertEqual(self.engine(Script(), state_path=st).pending_events(), 0)


class LifeTests(unittest.TestCase):
    def test_phone_decision_flows_into_day(self):
        cat = va.load_catalog_rows(va.DEFAULT_CATALOG)
        char = {"agent_id": "a1", "name": "Ada", "traits": {}}
        brief = lm.make_brief(char, DAY, 600, {}, "", asleep=False)
        brief["contacts"] = [{"kim": "Bora", "durum": "hiç yazışmadın"}]
        out = {"intention": "Dinleneceğim.", "phone": [650, "11:30", 100, 2000],
               "blocks": [{"start_min": 600, "dur_min": 180, "intent": "hobi", "ai": "none", "atoms": ["kitap"],
                           "note": "Kitap okuyacağım."}]}
        c = Script(out)
        stretch, meta = lm.decide(char, DAY, 600, brief, cat, c)
        self.assertIsNotNone(stretch, meta)
        self.assertEqual(c.users[0]["ilişkiler"][0]["kim"], "Bora")
        self.assertEqual(stretch["phone"], [650, 690])
        day = lm.merge_day(None, stretch, 600)
        nxt = {"day": DAY, "agent_id": "a1", "phone": [800],
               "blocks": [{"start_min": 780, "dur_min": 60, "intent": "hobi", "atoms": ["kitap"]}]}
        self.assertEqual(lm.merge_day(day, nxt, 780)["phone"], [650, 690, 800])
        self.assertEqual(lm.phone_looks({"phone": []}, stretch, 600), [])
        self.assertIsNone(lm.phone_looks({}, stretch, 600))
        self.assertIsNone(lm.phone_looks({"phone": ["sonra"]}, stretch, 600))


class SummaryTests(Base):
    def test_quiet_relation_can_drift_by_choice(self):
        self.inbox(day="2027-01-01", read=True)
        self.soc.set_side("a1", "b1", "2027-01-01", bond=50, feeling="Severim.")
        c = Script({"digest": "Sakin bir gündü.", "relations": {"b1": {"closeness": 45, "feeling": "Özledim."},
                                                                 "zz": {"closeness": 90}}})
        res = msum.summarize_agent_day(DAY, A, self.msgs(), [], self.soc, c, names={"a1": "Ada", "b1": "Bora"})
        self.assertEqual(res["status"], "done")
        self.assertEqual(c.users[0]["peers"]["b1"]["days_since_last_message"], 3)
        self.assertIn("kimsin", c.users[0]["me"])
        self.assertEqual(self.soc.bond_of("a1", "b1"), 45)
        self.assertFalse(self.soc.has_sides("a1", "zz"))

    def test_summary_keeps_todays_own_feeling(self):
        self.inbox(text="Sokakta bir kedi gördüm.")
        self.soc.set_side("a1", "b1", DAY, bond=50, feeling="Kendi hissim.")
        c = Script({"digest": "Bora bir kedi gördüğünü anlattı.", "bond_notes": {"b1": "başka"},
                    "relations": {"b1": {"closeness": 0, "feeling": "başka", "memory": "Kedi anlattı."}}})
        res = msum.summarize_agent_day(DAY, A, self.msgs(), [], self.soc, c,
                                       world_state={"pet": {"name": "Mırnav", "species": "balık", "alive": True}})
        self.assertEqual(res["status"], "done")
        self.assertEqual(self.soc.bond_of("a1", "b1"), 50)
        self.assertEqual(self.soc.get_bond_note("a1", "b1", include_meta=False), "Kendi hissim.")
        self.assertEqual(self.soc.side_of("a1", "b1")["memory"], "Kedi anlattı.")


class BirthTests(unittest.TestCase):
    def test_manner_and_others(self):
        c = Script({**VALID_BIRTH, "manner": "Uzun yazar, geç döner."})
        char = ws.born_character("x", "", "Ece", client=c, others=["Sabırsız biri."])
        self.assertEqual(c.users[0]["others"], ["Sabırsız biri."])
        self.assertEqual(pers.llm_personality_of(char)["manner"], "Uzun yazar, geç döner.")
        self.assertNotIn("manner", bm.parse_birth(VALID_BIRTH))
        self.assertTrue(bm.social_lean("k", [0.2, 0.5]).startswith("dışa dönük"))


if __name__ == "__main__":
    unittest.main()
