#!/usr/bin/env python3
"""Canlı zamanlayıcıda karakterin kendi kararları."""
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime
from pathlib import Path
from unittest import mock

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(HUB_DIR.parent / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import server as srv  # noqa: E402
from birth_fixture import VALID_BIRTH, birth_for_agent  # noqa: E402

GOAL = {"title": "Yüz saat satranç çalışmak", "why": "Ustalaşmak istiyor.", "milestones": ["a", "b", "c"],
        "measure": "catalog_minutes", "target": {"value": 6000, "atoms": ["ders"]}}


class Client:
    model = "fake"

    def __init__(self):
        self.seen: dict[str, list] = {}
        self.choices: list[list] = []
        self.goals: list[dict] = []

    def complete(self, system, user, category="general"):
        try:
            p = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
        except ValueError:
            return "{}"
        self.seen.setdefault(category, []).append(p)
        out: dict = {}
        if category == "birth":
            out = {**birth_for_agent(p.get("agent_id")), "manner": "Kısa yazar."}
        elif category == "director":
            m = int(p.get("dakika") or 0)
            ada = p["kim"]["ad"] == "Ada"
            out = {"intention": "Dinleneceğim.", "phone": [m + 5] if ada else [m + 30], "blocks": [
                {"start_min": m, "dur_min": 120, "intent": "hobi", "ai": "none", "atoms": ["kitap"],
                 "note": "Kitap okuyacağım."}]}
            if ada and p.get("kararlar") and self.choices:
                out["choices"] = self.choices.pop(0)
        elif category == "dm":
            if p["sen"]["ad"] == "Ada":
                out = {"actions": [], "feed": {"post": {"text": "Bugün uzun uzun okudum."}}}
            elif (p.get("akış") or {}).get("paylaşımlar"):
                out = {"actions": [], "feed": {"like": ["1"], "comment": [{"post": "1", "text": "Ne okuyorsun?"}]}}
        elif category == "goal":
            out = self.goals.pop(0) if self.goals else GOAL
        elif category == "summary":
            out = {"digest": "Sakin bir gündü.", "text": "Sakin bir haftaydı.",
                   "memories": [{"title": "İlk satranç takımım", "text": "Çok sevindim.", "kind": "home"}],
                   "reflection": "Paramı sevdiğim şeylere harcamalıyım."}
        elif category == "media":
            n = len(self.seen["media"])
            out = {"book": {"title": f"Kitap {n}", "author": "Yazar", "total_pages": 200},
                   "daily": {"restaurant": "Köşe", "breakfast": "Simit", "lunch": "Pilav", "dinner": "Çorba",
                             "work_focus": f"İş {n}"}}
        return json.dumps(out, ensure_ascii=False)


class ChoicesLiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.c = Client()
        self.s = self.boot()
        for row, name in zip(self.s.cast[:2], ("Ada", "Bora")):
            self.assertIsNone(self.s.claim(row["claim_token"], name)[0])
        self.a, self.b = self.s.cast[0]["agent_id"], self.s.cast[1]["agent_id"]

    def boot(self):
        return ls.LiveScheduler(data_root=self.root, offline=False, client=self.c, budget_limit=400,
                                self_directed=True)

    def tick(self, d, h, m=0):
        return self.s.tick_now(datetime(2027, 1, d, h, m))

    def test_private_plan_survives_reboot(self):
        original = self.c.complete
        def reply(system, user, category="general"):
            out = json.loads(original(system, user, category))
            if category == "director" and json.loads(user)["kim"]["ad"] == "Ada":
                out["money_plan"] = dict(action="set", aim="Gece vardiyası", why="Kira yaklaşıyor")
                out["self_note"] = "Son ana bırakıyorum."
            return json.dumps(out)
        with mock.patch.object(self.c, "complete", reply):
            self.tick(5, 10)
        restored = self.boot()
        self.assertEqual(restored.world.get_agent(self.a)["private_decisions"]["plan"]["aim"], "Gece vardiyası")
        self.assertNotIn("private_decisions", restored.world.get_agent(self.b))

    def refs(self, aid):
        return [str(e.get("ref") or "") for e in self.s.social.get_agent(aid)["episodes"]]

    def get(self, path):
        httpd = srv.create_server(self.s, host="127.0.0.1", port=0, hub_token="t")
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            sep = "&" if "?" in path else "?"
            with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}{path}{sep}token=t") as r:
                return json.loads(r.read().decode())
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_days(self):
        with mock.patch.object(ls.feed_soc, "run_daily_posts") as old_feed, \
                mock.patch.object(ls.feed_soc, "try_comment_batch") as old_comments, \
                mock.patch.object(ls.ws.WorldState, "generate_ai_order") as old_shop:
            self.tick(4, 12)
            self.tick(4, 12, 6)
            self.assertEqual(self.tick(4, 12, 31)["feed_comments"], 1)
            post = self.s.feed.list_posts()[0]
            self.assertEqual((post["author_id"], post["likes"][0]["agent_id"]), (self.a, self.b))

            ag = self.s.world.get_agent(self.a)
            ag.update(money=40000, life_start_day="2026-12-01", rent_due_in_days=6)
            ag["life_goal"]["set_day"] = "2026-12-01"
            ag["choices"]["last"] = {}
            ag["media"]["book"]["started_day"] = "2026-12-30"
            old_book = ag["media"]["book"]["title"]
            self.c.choices = [
                [{"do": "buy", "item": "Ahşap satranç takımı", "shop": "Tahta", "price": 900},
                 {"do": "drop_goal", "why": "Bıktım.", "next": "gitar öğrenmek"},
                 {"do": "drop_book", "why": "Sıkıldım."}],
                [{"do": "invest", "amount": 2000}],
            ]
            self.c.goals = [{**GOAL, "title": "Gitar öğrenmek"}]
            self.tick(4, 15)
            self.assertEqual(ag["life_goal"]["status"], "active")  # vakti gelmedi
            self.s.world.save()
            self.s = self.boot()  # yeniden başlatma kararı kaybetmez
            ag = self.s.world.get_agent(self.a)
            self.tick(4, 16, 1)
            self.assertTrue(any(o["item"] == "Ahşap satranç takımı" for o in ag["orders"]))
            self.assertEqual(ag["life_goal"]["title"], "Gitar öğrenmek")
            self.assertIn("gitar öğrenmek", self.c.seen["goal"][-1]["instruction"])
            self.assertNotEqual(ag["media"]["book"]["title"], old_book)
            refs = self.refs(self.a)
            self.assertIn("life_goal_dropped", refs)
            self.assertEqual(refs.count("life_goal_new"), 2)
            self.assertFalse(ag.get("values"))

            self.tick(5, 12)
            self.assertIn("İlk satranç takımım", json.dumps(self.c.seen["director"][-1]["hafıza"], ensure_ascii=False))
            self.assertIn("harcamalıyım", json.dumps(self.c.seen["director"][-1]["hafıza"], ensure_ascii=False))
            self.assertGreater(ag["invested"], 0)
            old_feed.assert_not_called()
            old_comments.assert_not_called()
            old_shop.assert_not_called()

        log = self.s.log_path.read_text() if self.s.log_path.exists() else ""
        self.assertNotIn("_err", log)

        ls.lch.rest_from_goals(ag, "2027-01-05", "Soluklanıyorum.", 3)
        ag["life_goal"]["status"] = "abandoned"
        home = self.get(f"/api/home?agent={self.a}")
        self.assertEqual(home["goal_rest"]["why"], "Soluklanıyorum.")
        self.assertIn("İlk satranç takımım", json.dumps(home, ensure_ascii=False))
        self.s.world._calendar()["news"] = [{"day": "2027-01-04", "headline": "x", "chips": ["Sosyal hava", "Moral +"]}]
        self.assertEqual(self.get("/api/world")["news"][0]["chips"], ["Moral +"])

    def test_resting_is_journaled(self):
        self.c.goals = [{"no_goal": True, "why": "Acelem yok.", "rest_days": 3}]
        self.tick(4, 12)
        self.tick(4, 12, 5)
        self.assertIn("life_goal_rest", self.refs(self.a))


if __name__ == "__main__":
    unittest.main()
