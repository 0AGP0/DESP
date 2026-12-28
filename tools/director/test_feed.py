#!/usr/bin/env python3
"""K8 feed store / likes / post+comment LLM tavanı birim testleri."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import budget as bg
import feed_social as feed_soc
import feed_store as fs
import social_state as ss


class FakeClient:
    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        if not self.replies:
            raise RuntimeError("no replies")
        return self.replies.pop(0)


class FeedStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "feed.json"
        self.feed = fs.FeedStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_list_like_comment(self):
        p = self.feed.add_post("a1", "2026-12-06", 600, "Mercimek çorbası", "steaming lentil soup", None)
        self.feed.save()
        self.assertEqual(self.feed.posts_today_count("a1"), 1)
        listed = self.feed.list_posts(limit=10)
        self.assertEqual(listed[0]["id"], p["id"])
        self.assertTrue(self.feed.add_like(p["id"], "a2", "2026-12-06"))
        self.assertFalse(self.feed.add_like(p["id"], "a2", "2026-12-06"))
        c = self.feed.add_comment(p["id"], "a2", "afiyet olsun", "2026-12-06", 700)
        self.assertIsNotNone(c)
        self.assertEqual(len(self.feed.get_post(p["id"])["comments"]), 1)


class FeedLivenessTests(unittest.TestCase):
    """K11: current_minute'ten ileri postlar/yorumlar görünmez."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.feed = fs.FeedStore(Path(self.tmp.name) / "feed.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_future_posts_hidden_until_minute(self):
        old = self.feed.add_post("a1", "2026-12-05", 1400, "dünkü", "q", None)
        p = self.feed.add_post("a1", "2026-12-06", 600, "bugün 10:00", "q", None)
        self.feed.add_comment(p["id"], "a2", "erken yorum", "2026-12-06", 610)
        self.feed.add_comment(p["id"], "a3", "geç yorum", "2026-12-06", 900)
        ids = lambda now: [x["id"] for x in self.feed.list_posts(now=now)]  # noqa: E731
        self.assertEqual(ids(("2026-12-06", 599)), [old["id"]])
        self.assertEqual(ids(("2026-12-06", 600)), [p["id"], old["id"]])
        texts = [c["text"] for c in self.feed.list_posts(now=("2026-12-06", 700))[0]["comments"]]
        self.assertEqual(texts, ["erken yorum"])
        texts = [c["text"] for c in self.feed.list_posts(now=("2026-12-06", 900))[0]["comments"]]
        self.assertEqual(texts, ["erken yorum", "geç yorum"])
        # kaynak veri değişmez (süzgeç kopya döner)
        self.assertEqual(len(self.feed.get_post(p["id"])["comments"]), 2)
        self.assertEqual([x["id"] for x in self.feed.posts_for_agent("a1", now=("2026-12-06", 0))], [old["id"]])
        # süzgeçsiz çağrı eski davranış
        self.assertEqual(len(self.feed.list_posts()), 2)

    def test_future_day_hidden(self):
        self.feed.add_post("a1", "2026-12-07", 0, "yarın", "q", None)
        self.assertEqual(self.feed.list_posts(now=("2026-12-06", 1439)), [])

    def test_liveness_episode_filter(self):
        import liveness as lv
        eps = [
            {"day": "2026-12-05", "minute": 1439, "kind": "digest"},
            {"day": "2026-12-06", "minute": 540, "kind": "surf"},
            {"day": "2026-12-06", "minute": 900, "kind": "surf"},
        ]
        got = lv.filter_episodes(eps, "2026-12-06", 600)
        self.assertEqual([(e["day"], e["minute"]) for e in got], [("2026-12-05", 1439), ("2026-12-06", 540)])
        self.assertEqual(lv.surf_start_minute("session_0900.json"), 900)
        self.assertEqual(lv.surf_start_minute("session_0900.pending.json"), 900)
        self.assertEqual(lv.surf_start_minute("x.json", {"block_start": 30}), 30)


class FeedSocialTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.feed = fs.FeedStore(root / "feed.json")
        self.social = ss.SocialState(root / "social.json")
        self.budget = bg.DailyBudget(root / "budget.json", limit=400)
        self.cast = [
            {"agent_id": "a1", "name": "Mira", "blurb": "x", "traits": {"sociability": 0.9}, "digest": ""},
            {"agent_id": "a2", "name": "Kaan", "blurb": "y", "traits": {"sociability": 0.8}, "digest": ""},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def test_reserve_blocks_feed(self):
        # remaining < 80
        for _ in range(330):
            self.budget.try_consume("llm")
        self.assertFalse(feed_soc.feed_budget_ok(self.budget))

    def test_post_with_llm_and_likes(self):
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Bugün güzel bir çorba yaptım",
                "image_query": "homemade soup bowl steam",
            })
        ])
        ag = {
            "alive": True, "mood": 80, "depression": 0, "money": 9000,
            "current_room": "Salon", "pet": {"name": "Zeytin", "species": "balık"},
            "orders": [], "savings_goal": None,
        }
        with patch.object(feed_soc.mr, "resolve_image_url", return_value="https://cdn.example/soup.jpg"):
            # force want_share
            with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
                post = feed_soc.try_create_post(
                    feed=self.feed,
                    character=self.cast[0],
                    ag=ag,
                    day="2026-12-06",
                    minute=600,
                    digest="",
                    episodes=[],
                    surf_huds=[],
                    client=client,
                    budget=self.budget,
                )
        self.assertIsNotNone(post)
        self.assertEqual(post["image_url"], "https://cdn.example/soup.jpg")
        self.assertEqual(client.calls, 1)
        n = feed_soc.apply_rule_likes(
            feed=self.feed, cast=self.cast, social=self.social, day="2026-12-06"
        )
        self.assertGreaterEqual(n, 0)
        # second likes pass same day = 0
        self.assertEqual(
            feed_soc.apply_rule_likes(
                feed=self.feed, cast=self.cast, social=self.social, day="2026-12-06"
            ),
            0,
        )

    def test_alive_agent_likes_control(self):
        self.cast[1]["traits"] = {"sociability": 1.0}
        self.social.get_pair("a2", "a1")["bond"] = 90  # skor ≥ 1: canlıysa kesin beğenir
        p = self.feed.add_post("a1", "2026-12-06", 600, "selam", "desk", None)
        self.feed.save()
        # Kontrol: canlı a2 beğenir
        n_alive = feed_soc.apply_rule_likes(
            feed=self.feed, cast=self.cast, social=self.social, day="2026-12-06",
            world_alive={"a1": True, "a2": True},
        )
        self.assertEqual(n_alive, 1)
        self.assertEqual([x["agent_id"] for x in self.feed.get_post(p["id"])["likes"]], ["a2"])

    def test_run_daily_posts_applies_rule_likes_alive_only(self):
        """apply_rule_likes start_day akışında (run_daily_posts) gerçekten çalışır; ölü beğenmez."""
        self.cast[1]["traits"] = {"sociability": 1.0}
        self.cast.append({"agent_id": "a3", "name": "Ece", "blurb": "z", "traits": {"sociability": 1.0}, "digest": ""})
        self.social.get_pair("a2", "a1")["bond"] = 90
        self.social.get_pair("a3", "a1")["bond"] = 90
        p = self.feed.add_post("a1", "2026-12-06", 600, "selam", "desk", None)

        class W:
            def get_agent(self, aid):
                return {"alive": aid != "a3", "current_room": None}

        feed_soc.run_daily_posts(
            feed=self.feed, cast=self.cast, world=W(), social=self.social, day="2026-12-06",
            minute=600, client=FakeClient([]), budget=self.budget, surf_hud_fn=None,
        )
        likers = [x["agent_id"] for x in self.feed.get_post(p["id"])["likes"]]
        self.assertEqual(likers, ["a2"])
        self.assertEqual(self.feed.data["meta"]["likes_done_day"], "2026-12-06")

    def test_dead_agent_like_skipped(self):
        self.cast[1]["traits"] = {"sociability": 1.0}
        self.social.get_pair("a2", "a1")["bond"] = 90
        p = self.feed.add_post("a1", "2026-12-06", 600, "selam", "desk", None)
        self.feed.save()
        n = feed_soc.apply_rule_likes(
            feed=self.feed, cast=self.cast, social=self.social, day="2026-12-06",
            world_alive={"a1": True, "a2": False},
        )
        self.assertEqual(n, 0)
        self.assertEqual(len(self.feed.get_post(p["id"]).get("likes") or []), 0)

    def test_comment_batch_respects_candidates(self):
        p = self.feed.add_post("a1", "2026-12-06", 600, "selam", "desk", None)
        self.feed.save()
        client = FakeClient([
            json.dumps({
                "comments": [
                    {"post_id": p["id"], "author_id": "a2", "text": "çok iyi"},
                    {"post_id": "fake", "author_id": "a2", "text": "yok"},
                ]
            })
        ])
        self.social.get_pair("a1", "a2")["bond"] = 40
        got = feed_soc.try_comment_batch(
            feed=self.feed,
            cast=self.cast,
            social=self.social,
            world_alive={"a1": True, "a2": True},
            day="2026-12-06",
            minute=800,
            client=client,
            budget=self.budget,
        )
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["text"], "çok iyi")

    def test_likes_apply_to_posts_created_later_same_day(self):
        """Regresyon: gün içinde sonradan gelen postlar beğenisiz kalmamalı (eski gün bayrağı bug'ı)."""
        self.cast[1]["traits"] = {"sociability": 1.0}
        self.social.get_pair("a2", "a1")["bond"] = 90
        # 1) Sabah: henüz post yok → beğeni çağrısı 0 üretir
        self.assertEqual(
            feed_soc.apply_rule_likes(feed=self.feed, cast=self.cast, social=self.social,
                                      day="2026-12-06"),
            0,
        )
        # 2) Sonra (ör. yeniden başlatma) post gelir → aynı gün beğeni almalı
        p = self.feed.add_post("a1", "2026-12-06", 919, "yeni paylaşım", "desk", None)
        self.feed.save()
        n = feed_soc.apply_rule_likes(feed=self.feed, cast=self.cast, social=self.social,
                                      day="2026-12-06")
        self.assertEqual(n, 1)
        self.assertEqual([x["agent_id"] for x in self.feed.get_post(p["id"])["likes"]], ["a2"])

    def test_run_daily_posts_once_per_day(self):
        """Regresyon: yeniden başlatmada aynı gün ikinci kez post üretilmez."""
        client = FakeClient([
            json.dumps({"share": True, "caption": "Sabah kahvesini yudumladım.", "image_query": ""}),
            json.dumps({"share": True, "caption": "Otobüs yine geç geldi.", "image_query": ""}),
        ])
        ag = {"alive": True, "mood": 80, "depression": 0, "money": 9000, "current_room": None,
              "orders": [], "savings_goal": None}

        class W:
            def get_agent(self, aid):
                return dict(ag)

        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            first = feed_soc.run_daily_posts(
                feed=self.feed, cast=self.cast, world=W(), social=self.social,
                day="2026-12-06", minute=919, client=client, budget=self.budget, surf_hud_fn=None,
            )
            second = feed_soc.run_daily_posts(
                feed=self.feed, cast=self.cast, world=W(), social=self.social,
                day="2026-12-06", minute=930, client=client, budget=self.budget, surf_hud_fn=None,
            )
        self.assertEqual(len(first), 2)
        self.assertEqual(second, [])
        self.assertEqual(client.calls, 2)
        self.assertEqual(self.feed.data["meta"]["posts_done_day"], "2026-12-06")

    def test_post_prompt_has_clock_peers_and_no_blurb_echo(self):
        """Prompt: saat bağlamı + bugünkü diğer paylaşımlar var; kişilik cümlesi (blurb) echo edilmez."""
        seen = {}

        class Capture:
            def complete(self, system, user):
                seen["user"] = user
                return json.dumps({"share": False})

        ag = {"alive": True, "mood": 80, "depression": 0, "money": 9000, "current_room": None,
              "orders": [], "savings_goal": None}
        self.cast[0]["blurb"] = "oldukça gece kuşu"
        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            feed_soc.try_create_post(
                feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06", minute=919,
                digest="", episodes=[], surf_huds=[], client=Capture(), budget=self.budget,
                others_today=["Kaan: Gece yarısı kripto..."],
            )
        payload = json.loads(seen["user"])
        self.assertEqual(payload["saat"], "15:19")
        self.assertEqual(payload["bugun_diger_paylasimlar"], ["Kaan: Gece yarısı kripto..."])
        self.assertNotIn("blurb", payload["character"])
        self.assertNotIn("gece kuşu", seen["user"])

    def test_invented_cargo_post_is_rejected(self):
        """Gerçek eşya siparişi yokken kargo paylaşımı yazılmaz."""
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Yeni sipariş ettiğim bin parçalık yapboz kargodan geldi.",
                "image_query": "jigsaw puzzle pieces on table",
            })
        ])
        ag = {
            "alive": True, "mood": 80, "depression": 0, "money": 9000,
            "current_room": "Salon", "orders": [], "savings_goal": None,
        }
        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            post = feed_soc.try_create_post(
                feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06",
                minute=600, digest="", episodes=[], surf_huds=[],
                client=client, budget=self.budget,
            )
        self.assertIsNone(post)
        self.assertEqual(self.feed.posts_today_count("a1"), 0)

    def test_real_item_order_allows_cargo_post(self):
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Yapboz kargodan geldi, masayı açtım.",
                "image_query": "jigsaw puzzle pieces on table",
            })
        ])
        ag = {
            "alive": True, "mood": 80, "depression": 0, "money": 9000,
            "current_room": "Salon",
            "orders": [{
                "id": "ord-1", "item": "Yapboz", "kind": "item",
                "status": "teslim", "day": "2026-12-05",
            }],
            "savings_goal": None,
        }
        with patch.object(feed_soc.mr, "resolve_image_url", return_value="https://cdn.example/puzzle.jpg"):
            with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
                post = feed_soc.try_create_post(
                    feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06",
                    minute=600, digest="", episodes=[], surf_huds=[],
                    client=client, budget=self.budget,
                )
        self.assertIsNotNone(post)
        self.assertIn("kargo", post["caption"])

    def test_food_share_without_item_order_is_kept(self):
        """Yemek siparişi paylaşımı, eşya kargosu yok diye silinmez."""
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Sabah erken saatte sipariş ettiğim zeytin ezmeli sandviç buz gibi geldi.",
                "image_query": "cold olive paste sandwich on plate",
            })
        ])
        ag = {
            "alive": True, "mood": 80, "depression": 0, "money": 9000,
            "current_room": "Salon", "orders": [], "savings_goal": None,
        }
        with patch.object(feed_soc.mr, "resolve_image_url", return_value="https://cdn.example/sandwich.jpg"):
            with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
                post = feed_soc.try_create_post(
                    feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06",
                    minute=600, digest="", episodes=[], surf_huds=[],
                    client=client, budget=self.budget,
                )
        self.assertIsNotNone(post)
        self.assertIn("sandviç", post["caption"])

    def test_free_species_cat_post_is_kept(self):
        """Tür 'tekir kedi' iken kendi kedisinden söz eden paylaşım silinmez."""
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Kedim mama kabının başında bekliyor.",
                "image_query": "tabby cat waiting by food bowl",
            })
        ])
        ag = {
            "alive": True, "mood": 80, "depression": 0, "money": 9000,
            "current_room": "Salon",
            "pet": {"name": "Mırnav", "species": "tekir kedi", "alive": True},
            "orders": [], "savings_goal": None,
        }
        with patch.object(feed_soc.mr, "resolve_image_url", return_value="https://cdn.example/cat.jpg"):
            with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
                post = feed_soc.try_create_post(
                    feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06",
                    minute=600, digest="", episodes=[], surf_huds=[],
                    client=client, budget=self.budget,
                )
        self.assertIsNotNone(post)
        self.assertIn("Kedim", post["caption"])

    def test_post_prompt_includes_portrait(self):
        seen = {}

        class Capture:
            def complete(self, system, user):
                seen["user"] = user
                return json.dumps({"share": False})

        self.cast[0]["portrait"] = "Mahallede geç yatar, kimseye hesap vermez."
        self.cast[0]["passions"] = ["gece yürüyüşü"]
        self.cast[0]["values_text"] = ["Sözünü tutar."]
        ag = {"alive": True, "mood": 80, "depression": 0, "money": 9000, "current_room": None,
              "orders": [], "savings_goal": None}
        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            feed_soc.try_create_post(
                feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06", minute=919,
                digest="", episodes=[], surf_huds=[], client=Capture(), budget=self.budget,
            )
        payload = json.loads(seen["user"])
        pers = payload["character"]["personality"]
        self.assertIn("geç yatar", pers.get("portrait") or "")
        self.assertIn("gece yürüyüşü", pers.get("passions") or [])

    def test_comment_prompt_includes_author_portrait(self):
        seen = {}

        class Capture:
            def complete(self, system, user):
                seen["user"] = user
                return json.dumps({"comments": []})

        p = self.feed.add_post("a1", "2026-12-06", 600, "Çorba kaynadı.", "soup", None)
        self.feed.save()
        self.cast[1]["portrait"] = "Kısa konuşur, kırınca sonra yumuşar."
        self.cast[1]["passions"] = ["radyo tamiri"]
        self.social.get_pair("a1", "a2")["bond"] = 40
        feed_soc.try_comment_batch(
            feed=self.feed,
            cast=self.cast,
            social=self.social,
            world_alive={"a1": True, "a2": True},
            day="2026-12-06",
            minute=800,
            client=Capture(),
            budget=self.budget,
        )
        self.assertIn("Kısa konuşur", seen.get("user") or "")
        self.assertIn("radyo tamiri", seen.get("user") or "")

    def test_fish_called_cat_post_is_rejected(self):
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Mırnav klasik kedi gibi bakıyor, mamasını bekliyor.",
                "image_query": "orange cat waiting by food bowl",
            })
        ])
        ag = {
            "alive": True, "mood": 80, "depression": 0, "money": 9000,
            "current_room": "Salon",
            "pet": {"name": "Mırnav", "species": "balık", "alive": True},
            "orders": [], "savings_goal": None,
        }
        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            post = feed_soc.try_create_post(
                feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06",
                minute=600, digest="", episodes=[], surf_huds=[],
                client=client, budget=self.budget,
            )
        self.assertIsNone(post)
        self.assertEqual(self.feed.posts_today_count("a1"), 0)

    def test_food_order_does_not_allow_item_cargo_post(self):
        """Yemek siparişi, eşya kargosu paylaşımını meşru kılmaz."""
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Yeni sipariş ettiğim bin parçalık yapboz kargodan geldi.",
                "image_query": "jigsaw puzzle pieces on table",
            })
        ])
        ag = {
            "alive": True, "mood": 80, "depression": 0, "money": 9000,
            "current_room": "Salon",
            "orders": [{
                "id": "food-1", "item": "Mercimek çorbası", "kind": "food",
                "status": "teslim", "day": "2026-12-06",
            }],
            "savings_goal": None,
        }
        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            post = feed_soc.try_create_post(
                feed=self.feed, character=self.cast[0], ag=ag, day="2026-12-06",
                minute=600, digest="", episodes=[], surf_huds=[],
                client=client, budget=self.budget,
            )
        self.assertIsNone(post)
        self.assertEqual(self.feed.posts_today_count("a1"), 0)

    def test_invented_cargo_comment_is_dropped(self):
        """Eşya siparişi yokken ve paylaşım kargo değilken kargo yorumu yazılmaz."""
        p = self.feed.add_post("a1", "2026-12-06", 600, "Mercimek çorbası", "soup", None)
        self.feed.save()
        client = FakeClient([
            json.dumps({
                "comments": [{
                    "post_id": p["id"],
                    "author_id": "a2",
                    "text": "Yapbozunun kargosunu takip ediyorum, geldi mi?",
                }]
            })
        ])
        self.social.get_pair("a1", "a2")["bond"] = 40
        got = feed_soc.try_comment_batch(
            feed=self.feed,
            cast=self.cast,
            social=self.social,
            world_alive={"a1": True, "a2": True},
            day="2026-12-06",
            minute=800,
            client=client,
            budget=self.budget,
            world_orders={"a1": [], "a2": []},
        )
        self.assertEqual(got, [])
        self.assertEqual(len(self.feed.get_post(p["id"]).get("comments") or []), 0)

    def test_comment_on_real_cargo_post_can_mention_cargo(self):
        p = self.feed.add_post(
            "a1", "2026-12-06", 600, "Yapboz kargodan geldi, masayı açtım.", "puzzle", None
        )
        self.feed.save()
        client = FakeClient([
            json.dumps({
                "comments": [{
                    "post_id": p["id"],
                    "author_id": "a2",
                    "text": "Kargon hayırlı olsun, hangi resmi seçtin?",
                }]
            })
        ])
        self.social.get_pair("a1", "a2")["bond"] = 40
        got = feed_soc.try_comment_batch(
            feed=self.feed,
            cast=self.cast,
            social=self.social,
            world_alive={"a1": True, "a2": True},
            day="2026-12-06",
            minute=800,
            client=client,
            budget=self.budget,
            world_orders={
                "a1": [{
                    "id": "ord-1", "item": "Yapboz", "kind": "item", "status": "teslim",
                }],
                "a2": [],
            },
        )
        self.assertEqual(len(got), 1)
        self.assertIn("Kargon", got[0]["text"])

    def test_comment_calling_fish_a_cat_is_dropped(self):
        p = self.feed.add_post("a1", "2026-12-06", 600, "Mırnav akvaryumda sakin.", "aquarium fish", None)
        self.feed.save()
        client = FakeClient([
            json.dumps({
                "comments": [{
                    "post_id": p["id"],
                    "author_id": "a2",
                    "text": "Klasik kedi işte, bakışı yeter.",
                }]
            })
        ])
        self.social.get_pair("a1", "a2")["bond"] = 40
        got = feed_soc.try_comment_batch(
            feed=self.feed,
            cast=self.cast,
            social=self.social,
            world_alive={"a1": True, "a2": True},
            day="2026-12-06",
            minute=800,
            client=client,
            budget=self.budget,
            world_orders={"a1": [], "a2": []},
            world_pets={"a1": {"name": "Mırnav", "species": "balık", "alive": True}, "a2": None},
        )
        self.assertEqual(got, [])
        self.assertEqual(len(self.feed.get_post(p["id"]).get("comments") or []), 0)

    def test_media_resolve_canonical_url_deduplicates_query_params(self):
        import media_resolve as mr

        cache_file = Path(self.tmp.name) / "media_cache.json"
        u1 = "https://images.unsplash.com/photo-123456?ixid=AAA&w=1080"
        u2 = "https://images.unsplash.com/photo-123456?ixid=BBB&w=1080"
        u3 = "https://images.unsplash.com/photo-999999?ixid=CCC&w=1080"
        with patch.object(mr, "_pexels", return_value=[]), patch.object(mr, "_unsplash", return_value=[u2, u3]):
            picked = mr.resolve_image_url(
                "coffee desk", cache_path=cache_file, unsplash_key="k", used_urls={u1},
            )
        self.assertEqual(picked, u3)

    def test_post_rejects_peer_pet_species_hallucination(self):
        """Refik'in evcili yokken Haldun'un balığını kedi diye paylaşması reddedilir."""
        client = FakeClient([
            json.dumps({
                "share": True,
                "caption": "Haldun'un kedisi çok sevimli, az önce onu konuştuk.",
                "image_query": "cute cat window",
            })
        ])
        ag = {
            "alive": True, "mood": 75, "depression": 0, "money": 9000,
            "current_room": "Salon", "pet": None, "orders": [], "savings_goal": None,
        }
        peer_pets = [{"owner_name": "Haldun Fikret", "name": "Mırnav", "species": "balık", "alive": True}]
        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            post = feed_soc.try_create_post(
                feed=self.feed, character=self.cast[1], ag=ag, day="2026-12-06", minute=720,
                digest="", episodes=[], surf_huds=[], client=client, budget=self.budget,
                peer_pets=peer_pets,
            )
        self.assertIsNone(post)

    def test_run_daily_posts_respects_awake_ids_and_does_not_seal_when_sleeping(self):
        """Uyurken (awake_ids boş) 0 post atar ve günü mühürlemez; uyanınca gerçek saatle paylaşır."""
        class W:
            def get_agent(self, aid):
                return {"alive": True, "mood": 80, "depression": 0, "money": 9000, "current_room": "Salon", "pet": None, "orders": []}

        client = FakeClient([
            json.dumps({"share": True, "caption": "Kahve demledim.", "image_query": ""}),
        ])
        with patch.object(feed_soc, "_want_share", return_value=(True, "forced")):
            first = feed_soc.run_daily_posts(
                feed=self.feed, cast=self.cast, world=W(), social=self.social,
                day="2026-12-06", minute=15, client=client, budget=self.budget,
                surf_hud_fn=None, awake_ids=set(),
            )
            self.assertEqual(first, [])
            self.assertNotEqual(self.feed.data.get("meta", {}).get("posts_done_day"), "2026-12-06")

            second = feed_soc.run_daily_posts(
                feed=self.feed, cast=self.cast, world=W(), social=self.social,
                day="2026-12-06", minute=540, client=client, budget=self.budget,
                surf_hud_fn=None, awake_ids={"a1"},
            )
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0]["minute"], 540)
        self.assertEqual(second[0]["author_id"], "a1")


if __name__ == "__main__":
    unittest.main()
