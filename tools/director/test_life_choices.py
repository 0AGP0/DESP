#!/usr/bin/env python3
"""Karakter ne istediğini seçer; dünyada ne olacağına kod karar verir."""
from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import budget as bg  # noqa: E402
import calendar_model as calm  # noqa: E402
import career_model as crm  # noqa: E402
import feed_store as fs  # noqa: E402
import goal_model as glm  # noqa: E402
import life_choices as lc  # noqa: E402
import life_mind as lm  # noqa: E402
import media_model as medm  # noqa: E402
import memory_model as memm  # noqa: E402
import memory_summarizer as msum  # noqa: E402
import messaging as msg  # noqa: E402
import personality as pers  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

DAY = "2027-01-05"
NEXT = "2027-01-06"
A = {"agent_id": "a1", "name": "Ada", "portrait": "Sabırsız ve meraklı biri.", "traits": {}, "passions": ["satranç"]}
B = {"agent_id": "b1", "name": "Bora", "portrait": "Sessiz biri.", "traits": {}}
CAREER = {"title": "Harita Çizeri", "employer": "Pusula Atölye", "field": "haritacılık", "shift": "gündüz",
          "tier_names": ["Çırak", "Kalfa", "Usta", "Başusta", "Pir"], "description": "Harita çizer."}
GOAL = {"title": "Yüz saat satranç çalışmak", "why": "Ustalaşmak istiyor.", "milestones": ["a", "b", "c"],
        "measure": "catalog_minutes", "target": {"value": 6000, "atoms": ["ders"]}}


class Script:
    def __init__(self, *outs):
        self.outs = list(outs)
        self.users: list[dict] = []
        self.systems: list[str] = []

    def complete(self, system, user, category="general"):
        self.systems.append(system)
        self.users.append(json.loads(user.split("\nÖnceki cihaz hatası:")[0]))
        out = self.outs.pop(0) if self.outs else {}
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)


def agenda(phone=()):
    return {"life": True, "day": DAY, "phone": list(phone), "blocks": [
        {"start_min": 480, "dur_min": 960, "intent": "hobi", "ai": "none", "atoms": ["kitap"]}]}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.w = ws.WorldState(self.dir / "w.json")
        self.soc = ss.SocialState(self.dir / "s.json")
        ag = self.w.get_agent("a1", "Ada")
        ag.update(money=30000, rent_due_in_days=6, life_start_day="2026-12-01", last_sim_day=DAY, age=30)
        ag["career"] = crm.parse_llm_career(CAREER)
        ag["life_goal"] = {**glm.parse_llm_goal(GOAL), "set_day": "2026-12-20", "days_active": 16}
        lc.enable(self.w, "a1")
        self.ag = self.w.get_agent("a1")

    def offer(self, day=DAY):
        return lc.offer(self.w, "a1", day)

    def act(self, *rows, day=DAY):
        return lc.apply(self.w, self.soc, A, day, 700, lc.read({"choices": list(rows)}), self.offer(day))

    def refs(self):
        self.soc.add_rich_events("a1", DAY, self.w.take_rich_events("a1"))
        return [str(e.get("ref") or "") for e in self.soc.get_agent("a1").get("episodes", [])]


class WorldStopsDecidingTests(Base):
    def test_no_dice_decisions(self):
        t = {k: 0.95 for k in pers.life_axes({})}
        t["orderliness"] = 0.6
        self.ag["money"] = 90000
        for i in range(40):
            rng = random.Random(i)
            self.assertFalse(self.w._step_gambling(self.ag, DAY, t, rng, [])["played"])
            self.w._step_investment(self.ag, DAY, t, rng, [])
            self.assertIsNone(self.w._step_pet(self.ag, DAY, t, rng, []))
        self.assertNotIn("_invest_deposit_pending", self.ag)
        self.assertFalse(self.ag.get("pet_offer_pending"))

    def test_market_still_moves_investment(self):
        self.ag["invested"] = 50000
        with mock.patch.object(ws.ecom, "portfolio_daily_return", return_value=0.01):
            self.w._step_investment(self.ag, DAY, {}, random.Random(1), [])
        self.assertEqual(self.ag["invested"], 50500 - ws.ecom.portfolio_mgmt_fee(50500))

    def test_hidden_values_removed(self):
        self.ag["values"] = pers.generate_values("x")
        self.ag["thoughts"] = [{"id": "val_luxury_security", "label": "x", "delta": -3, "days_left": 2}]
        lc.enable(self.w, "a1")
        self.w.step_day("a1", NEXT, values={}, skip_sleep=True)
        self.assertFalse(self.ag.get("values"))
        self.assertFalse(self.w.snapshot_for_director("a1", day=NEXT, values={"a": 1})["values"])
        self.assertFalse([t for t in self.ag["thoughts"] if t["id"].startswith("val_")])

    def test_birthday_and_stage_do_not_force(self):
        self.ag.update(age=49, days_into_age=29, life_stage=ws.agem.life_stage(49))
        self.w._step_age(self.ag, DAY, pers.normalize_traits({}), [])
        self.assertFalse(self.ag["career_review_pending"])
        self.assertFalse(self.w.needs_life_goal("a1"))

    def test_legacy_world_untouched(self):
        ag = self.w.get_agent("zz")
        self.w.step_day("zz", DAY, skip_sleep=True)
        self.assertTrue(ag["values"])


class ShoppingTests(Base):
    def test_buy(self):
        self.act({"do": "buy", "item": "Ahşap satranç takımı", "shop": "Tahta Dükkân", "price": 1500, "why": "Çalışmak için."})
        self.assertEqual(self.ag["money"], 28500)
        self.assertEqual(self.ag["orders"][-1]["item"], "Ahşap satranç takımı")
        self.assertEqual(self.ag["orders"][-1]["ordered_min"], 700)
        self.assertTrue(any(r.startswith("order_placed:") for r in self.refs()))
        self.assertEqual(self.soc.recent_wall_posts("a1")[-1]["kind"], "order")

    def test_too_expensive_is_not_turned_into_savings(self):
        self.ag["money"] = 3000
        self.act({"do": "buy", "item": "Teleskop", "shop": "Gök", "price": 9000})
        self.assertEqual(self.ag["money"], 3000)
        self.assertIsNone(self.ag["savings_goal"])
        self.assertIn("Teleskop", json.dumps(lc.brief(self.w, "a1", DAY), ensure_ascii=False))

    def test_save_buy_and_drop(self):
        self.ag["money"] = 4000
        self.act({"do": "save", "item": "Teleskop", "shop": "Gök", "price": 9000, "why": "Yıldızlar."})
        self.assertEqual(self.ag["savings_goal"]["target_price"], 9000)
        self.assertIn("buy", self.offer())
        self.assertNotIn("save", self.offer())
        self.assertNotIn("buy_saved", self.offer())
        self.ag["money"] = 20000
        self.w._step_savings_goal(self.ag, DAY, {}, [])
        self.assertNotIn("_savings_buy_pending", self.ag)
        self.assertEqual(self.ag["savings_goal"]["saved"], 9000)
        self.act({"do": "buy_saved"})
        self.assertIsNone(self.ag["savings_goal"])
        self.assertEqual(self.ag["money"], 11000)
        self.act({"do": "save", "item": "Bisiklet", "shop": "Pedal", "price": 15000}, day=NEXT)
        self.act({"do": "drop_savings", "why": "Hevesim geçti."}, day=NEXT)
        self.assertIsNone(self.ag["savings_goal"])
        self.assertTrue(any(r.startswith("savings_goal_drop") for r in self.refs()))

    def test_savings_protected_from_small_spending(self):
        self.ag["savings_goal"] = {"item": "X", "shop": "Y", "target_price": 25000, "saved": 0}
        self.ag["money"] = 24000
        self.assertEqual(self.w._step_luxury(self.ag, DAY, {"spending_drive": 1.0}, []), 0)

    def test_daily_cap_and_garbage(self):
        for i in range(5):
            self.act({"do": "buy", "item": f"Eşya {i}", "shop": "Dükkân", "price": 200})
        self.assertEqual(len(self.ag["orders"]), lc.MAX_BUYS_PER_DAY)
        self.assertEqual(lc.read({"choices": "yok"}), [])
        self.assertEqual(lc.read({"choices": [None, 3, {"do": "uç"}]}), [])
        self.assertEqual(lc.read({"choices": [{"do": "buy", "item": "sevişelim mi", "price": 100}]}), [])

    def test_owned_items_survive_pruning(self):
        self.ag["orders"] = [{"id": "o1", "item": "Eski radyo", "status": "kullanıldı", "day": "2026-12-01",
                              "used_day": "2026-12-02", "price": 500},
                             {"id": "o2", "item": "Satılan lamba", "status": "satıldı", "day": "2026-12-01",
                              "sold_day": "2026-12-02", "price": 500}]
        self.w.prune_orders(self.ag, DAY)
        self.assertEqual(self.ag["orders"], [])
        self.assertEqual(lc.owned_items(self.ag), ["Eski radyo"])


class BigDecisionTests(Base):
    def test_pet(self):
        self.act({"do": "adopt_pet", "species": "kedi", "name": "Vezir", "why": "Yalnızım."})
        self.assertEqual(self.ag["pet"]["name"], "Vezir")
        self.assertEqual(self.ag["money"], 26500)

    def test_big_decisions_once_a_day(self):
        self.assertIn("adopt_pet", self.offer())
        self.act()
        self.assertNotIn("adopt_pet", self.offer())
        self.assertIn("adopt_pet", self.offer(NEXT))
        self.act({"do": "adopt_pet", "species": "kedi", "name": "Vezir"})
        self.assertIsNone(self.ag["pet"])

    def test_quit_job_and_next_job(self):
        self.ag["career"].update(tier=3, xp=200.0)
        self.act({"do": "quit_job", "why": "Sıkıldım.", "next": "çevirmenlik"})
        self.assertEqual(self.ag["career"]["status"], "unemployed")
        self.assertFalse(self.w.needs_career("a1"))
        self.assertIn("career_quit", self.refs())
        for _ in range(crm.UNEMPLOYED_REHIRE_DAYS):
            crm.tick_unemployed(self.ag["career"])
        self.w.generate_career("a1", NEXT, A, Script("bozuk"))
        c = Script({**CAREER, "title": "Çevirmen", "field": "çeviri"})
        self.assertEqual(self.w.generate_career("a1", NEXT, A, c)["status"], "employed")
        self.assertIn("çevirmenlik", json.dumps(c.users[0], ensure_ascii=False))
        self.assertEqual(self.ag["career"]["tier"], 2)
        self.assertNotIn("quit_job", self.offer("2027-01-08"))

    def test_gamble_outcome_is_code(self):
        with mock.patch.object(ws, "GAMBLE_WIN_PROB", 0.0):
            self.act({"do": "gamble", "stake": 5000, "rounds": 2})
        self.assertEqual(self.ag["money"], 30000 - 2 * ws.GAMBLE_MAX_STAKE)
        self.assertEqual(self.ag["gambling_stats"]["sessions"], 1)
        self.assertIn(f"gamble:{DAY}", self.refs())

    def test_invest_and_withdraw(self):
        self.act({"do": "invest", "amount": 4000})
        self.assertEqual((self.ag["money"], self.ag["invested"]), (26000, 4000))
        self.act({"do": "withdraw", "amount": 1500}, day=NEXT)
        self.assertEqual((self.ag["money"], self.ag["invested"]), (27500, 2500))
        self.assertNotIn("kira", self.ag["economy_log"][-1]["note"])

    def test_no_spending_in_debt_or_first_day(self):
        self.ag["debt"] = 100
        o = self.offer()
        for k in ("buy", "gamble", "invest", "adopt_pet"):
            self.assertNotIn(k, o)
        self.ag.update(debt=0, life_start_day=DAY)
        self.assertEqual(self.offer(), {})


class GoalTests(Base):
    def test_abandon_and_rest(self):
        self.act({"do": "drop_goal", "why": "Artık istemiyorum.", "rest_days": 5})
        self.assertEqual(self.ag["life_goal"]["status"], glm.STATUS_ABANDONED)
        self.assertIn("life_goal_dropped", self.refs())
        self.ag["last_sim_day"] = NEXT
        self.assertFalse(self.w.needs_life_goal("a1"))
        self.assertIn("new_goal", self.offer(NEXT))
        self.ag["last_sim_day"] = "2027-01-10"
        self.assertTrue(self.w.needs_life_goal("a1"))

    def test_switch_goal_with_wish(self):
        self.act({"do": "drop_goal", "why": "Bıktım.", "next": "gitar çalmayı öğrenmek"})
        self.assertTrue(lc.goal_wanted(self.ag, DAY))
        c = Script({**GOAL, "title": "Gitar öğrenmek", "target": {"value": 3000, "atoms": ["enstruman"]}})
        self.assertEqual(self.w.ensure_life_goal("a1", DAY, A, c)["status"], "active")
        self.assertIn("gitar çalmayı öğrenmek", json.dumps(c.users[0], ensure_ascii=False))
        self.assertFalse(lc.goal_wanted(self.ag, DAY))

    def test_may_decline_goal(self):
        self.ag["life_goal"]["status"] = glm.STATUS_COMPLETED
        c = Script({"no_goal": True, "why": "Biraz soluklanmak istiyorum.", "rest_days": 4})
        self.assertEqual(self.w.ensure_life_goal("a1", DAY, A, c)["status"], "resting")
        self.assertFalse(self.w.needs_life_goal("a1"))
        self.assertEqual(lc.goal_rest(self.ag, DAY)["why"], "Biraz soluklanmak istiyorum.")
        self.ag["last_sim_day"] = "2027-01-09"
        self.assertTrue(self.w.needs_life_goal("a1"))


class MediaTests(Base):
    def test_repeat_allowed_and_drop_book(self):
        daily = {"restaurant": "Köşe", "breakfast": "Simit", "lunch": "Pilav", "dinner": "Çorba", "work_focus": "Çizim"}
        music = {"title": "Yol", "artist": "Ece", "genre": "caz"}
        plan = {"blocks": [{"atoms": ["muzik"]}]}
        medm.ensure_media_for_agenda(self.ag, DAY, plan, A, "", Script({"daily": daily, "music": music}))
        c = Script({"daily": daily, "music": music})
        res = medm.ensure_media_for_agenda(self.ag, NEXT, plan, A, "", c)
        self.assertEqual(res["status"], "ok")
        self.assertNotIn("meals", c.users[0]["avoid"])
        self.ag["media"]["book"] = {"title": "Sıkıcı Roman", "page": 40, "total_pages": 300, "started_day": "2027-01-01"}
        self.act({"do": "drop_book", "why": "Sardıramadım."}, day=NEXT)
        self.assertIsNone(self.w.get_agent("a1")["media"]["book"])
        c = Script({"book": {"title": "Yeni", "total_pages": 200}})
        medm.ensure_media_for_agenda(self.ag, NEXT, {"blocks": [{"atoms": ["kitap"]}]}, A, "", c)
        self.assertIn("Sıkıcı Roman", c.users[0]["avoid"]["books"])


class NewsTests(Base):
    def test_relaxed_filters(self):
        recent = [{"headline": "Belediye parkı yeniledi", "body": "Banklar boyandı."}]
        self.assertIsNone(calm.news_problem("Belediye otobüs seferlerini artırdı", "Sabah hatları sıklaştı.",
                                            recent, None, {"condition": "açık"}))
        self.assertIsNone(calm.news_problem("Fırıncılar rekor kar açıkladı", "Karlı bir yıl geçti.", [], None,
                                            {"condition": "açık"}))
        self.assertEqual(calm.news_problem("Kar yağışı yolları kapattı", "Okullar tatil.", [], None,
                                           {"condition": "açık"}), "weather_mismatch")
        self.assertEqual(calm.news_problem("Belediye parkı yeniledi", "Banklar boyandı.", recent, None, {}),
                         "repeated_headline")

    def test_live_news_and_chips(self):
        cal = self.w._calendar()
        cal["news"] = [{"day": "2027-01-04", "tier": "daily", "headline": "Belediye parkı yeniledi", "body": "Banklar boyandı."}]
        c = Script({"headline": "Belediye otobüs seferlerini artırdı", "body": "Sabah hatları sıklaştı.",
                    "axes": {"mood": 2, "social": 0.05, "work": 0.05}})
        res = self.w.generate_world_news(DAY, c)
        self.assertEqual(res["status"], "published")
        self.assertNotIn("banned_topics", c.users[0])
        self.assertEqual(res["news"]["chips"], ["Moral +"])
        self.assertEqual(calm.real_chips(["Sosyal hava", "İş temposu", "Piyasa düşüş", "Evde kalma"]), ["Piyasa düşüş"])


class MemoryTests(Base):
    def test_chosen_memories_and_lessons_reach_decisions(self):
        self.soc.add_episode("a1", "2027-01-01", 600, "career", "Eski terfi", ref="career_promotion")
        for i in range(20):
            self.soc.add_episode("a1", DAY, 600 + i, "dm", f"mesaj {i}")
        self.soc.add_episode("a1", DAY, 500, "pet", "Pamuk öldü", ref="pet_died:x", lines=["Yas başladı."])
        self.soc.add_episode("a1", DAY, 900, "career", "Usta", ref="career_promotion")
        c = Script({"digest": "Zor bir gündü.",
                    "memories": [{"title": "Pamuk'u kaybettim", "text": "Ev çok sessiz kaldı.", "kind": "pet"}],
                    "reflection": "Sevdiklerime daha çok vakit ayırmalıyım."})
        res = msum.summarize_agent_day(DAY, A, [], [], self.soc, c, world_state=self.w.agent_prompt_state("a1", DAY))
        self.assertTrue(res["reflection"])
        self.assertNotIn("reflection_request", c.users[0])
        self.assertIn("Pamuk öldü", json.dumps(c.users[0]["today_events"], ensure_ascii=False))
        mem = self.soc.memory_of("a1")
        rows = [r for r in memm.timeline_for_web(mem, episodes=self.soc.get_agent("a1")["episodes"]) if r["kind"] == "milestone"]
        self.assertEqual([r["text"] for r in rows], ["Pamuk'u kaybettim: Ev çok sessiz kaldı.", "Eski terfi"])
        self.assertEqual(rows[0]["source_kind"], "pet")
        recall = memm.recall(mem, NEXT)
        self.assertIn("vakit", recall["dersler"][0])
        snap = self.w.snapshot_for_director("a1", day=NEXT, minute=600)
        brief = lm.make_brief(A, NEXT, 600, snap, "", asleep=False)
        brief["extra"] = {"hafıza": recall}
        self.assertIn("Pamuk", lm.brief_text(A, NEXT, brief, {}))

    def test_weekly_sees_whole_week(self):
        self.soc.add_episode("a1", "2027-01-06", 1439, "digest", "Çarşamba özeti.")
        memm.keep_memories(self.soc.memory_of("a1"), "2027-01-06", [{"title": "Taşındım", "text": "Yeni ev.", "kind": "home"}])
        c = Script({"text": "Hafta."})
        msum.generate_weekly(self.soc, "a1", "2027-01-10", c, me=A)
        blob = json.dumps(c.users[0], ensure_ascii=False)
        for s in ("Çarşamba özeti.", "Taşındım", "Sabırsız"):
            self.assertIn(s, blob)


class LifeDecisionTests(Base):
    def setUp(self):
        super().setUp()
        self.cat = va.load_catalog_rows(va.DEFAULT_CATALOG)

    def decide(self, out, offer=None):
        snap = self.w.snapshot_for_director("a1", day=DAY, minute=600)
        brief = lm.make_brief(A, DAY, 600, snap, "", asleep=False)
        if offer is not None:
            brief["choices"] = offer
        c = Script(out)
        return (*lm.decide(A, DAY, 600, brief, self.cat, c), c)

    def test_choices_travel_in_meta(self):
        out = {"blocks": [{"start_min": 600, "dur_min": 60, "intent": "hobi", "atoms": ["kitap"]}],
               "choices": [{"do": "invest", "amount": 1000}]}
        wire, meta, c = self.decide(out, self.offer())
        self.assertNotIn("choices", wire)
        self.assertEqual(meta["choices"][0]["do"], "invest")
        self.assertIn("invest", json.dumps(c.users[0]["kararlar"]))
        self.assertIn("choices", c.systems[0])

    def test_longer_outing(self):
        out = {"blocks": [{"start_min": 600, "dur_min": 200, "intent": "out", "atoms": ["disari"], "place": "Sahil"}]}
        wire, meta, _ = self.decide(out)
        self.assertEqual(wire["blocks"][0]["dur_min"], 200, meta)
        self.assertIn('intent="out"', lm.SYSTEM_PROMPT)
        out = {"blocks": [{"start_min": 600, "dur_min": 30, "intent": "out", "atoms": ["kitap"], "place": "Salon"}]}
        wire, meta, _ = self.decide(out)
        self.assertEqual(wire["blocks"][0]["atoms"], ["kitap"], meta)


class FeedTests(Base):
    def setUp(self):
        super().setUp()
        self.feed = fs.FeedStore(self.dir / "f.json")
        self.budget = bg.DailyBudget(self.dir / "b.json", limit=400)

    def engine(self, c, cast=(A, B), a=(700,), b=()):
        return msg.SessionEngine(DAY, list(cast), {"a1": agenda(a), "b1": agenda(b)}, c, self.dir / "t", self.soc,
                                 self.budget, world=self.w, feed=self.feed, feed_mind=True,
                                 media_cache_path=self.dir / "m.json")

    def test_post_like_comment(self):
        c = Script({"actions": [], "feed": {"post": {"text": "Bugün ilk turnuvamı kazandım.", "image_query": "chess"}}},
                   {"actions": [], "feed": {"like": ["1"], "comment": [{"post": "1", "text": "Tebrikler!"}]}},
                   {"actions": []})
        with mock.patch.object(msg.mr, "resolve_image_url", return_value="https://x/1.jpg"):
            self.engine(c, a=(700, 900), b=(800,)).run_all()
        p = self.feed.list_posts()[0]
        self.assertEqual((p["author_id"], p["minute"], p["image_url"]), ("a1", 700, "https://x/1.jpg"))
        self.assertEqual([x["agent_id"] for x in p["likes"]], ["b1"])
        self.assertEqual(p["comments"][0]["text"], "Tebrikler!")
        self.assertIn("Tebrikler!", json.dumps(c.users[2]["akış"], ensure_ascii=False))
        self.assertIn("feed", c.systems[0])
        self.assertTrue(any(e["kind"] == "feed" for e in self.soc.get_agent("a1")["episodes"]))

    def test_limits(self):
        other = self.feed.add_post("b1", DAY, 600, "Merhaba", "")
        c = Script({"feed": {"post": {"text": "Yarın buluşalım mı?"}, "like": ["9"]}},
                   {"feed": {"post": {"text": "Güzel bir gün."}, "like": ["1"]}})
        self.engine(c).run_all()
        self.assertEqual(len(c.users), 2)
        self.assertEqual(self.feed.list_posts()[0]["caption"], "Güzel bir gün.")
        self.assertEqual(len(other["likes"]), 1)
        for i in range(3):
            self.feed.add_post("a1", DAY, 710 + i, f"p{i}", "")
        c = Script({"feed": {"post": {"text": "Bir tane daha."}}})
        eng = self.engine(c, a=(800,))
        eng.run_all()
        self.assertNotIn("Bir tane daha.", [p["caption"] for p in self.feed.list_posts()])

    def test_solo_character_can_post(self):
        c = Script({"feed": {"post": {"text": "Tek başıma bir akşam."}}})
        self.engine(c, cast=(A,), a=range(700, 1300, 60)).run_all()
        self.assertEqual(len(self.feed.list_posts()), 1)
        self.assertLessEqual(len(c.users), msg.SOLO_LOOKS)


if __name__ == "__main__":
    unittest.main()
