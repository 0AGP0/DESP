#!/usr/bin/env python3
"""Gün dönümü olayları uyanınca yazılır; harcamalar adıyla görünür; amaç ölçülebilir kalır."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_life_fixes as T  # noqa: E402
import goal_model as glm  # noqa: E402
import life_mind as lm  # noqa: E402
import media_model as medm  # noqa: E402

B, D1, D2 = T.B, T.D1, T.D2

MEDIA = {
    "daily": {
        "restaurant": "Köşe Lokantası", "breakfast": "Menemen", "lunch": "Mercimek çorbası",
        "dinner": "Kuru fasulye", "work_focus": "Arşivi taradı", "luxury_item": "İkinci el plak",
        "spend_items": [{"name": "İkinci el caz plağı", "price": 500},
                        {"name": "Deri kaplı defter", "price": 250},
                        {"name": "Filtre kahve", "price": 120}],
    },
    "subscriptions": [{"name": "Müzik uygulaması aboneliği", "price": 60},
                      {"name": "Spor salonu üyeliği", "price": 200}],
}
GOAL = {"title": "Yirmi saat gitar çalışmak", "why": "Kendi şarkımı çalmak istiyorum.",
        "milestones": ["İlk akorlar", "İlk parça", "Tam parça"], "measure": "catalog_minutes",
        "target": {"value": 1200, "atoms": ["enstruman", "uydurma_eylem"]}}


class Client(T.Client):
    def __init__(self, fn=None, goal=None):
        super().__init__(fn)
        self.goal = goal
        self.goal_asks = []

    def complete(self, system, user, category="general"):
        if category == "media":
            return json.dumps(MEDIA, ensure_ascii=False)
        if category == "goal" and self.goal:
            self.goal_asks.append(json.loads(user))
            return json.dumps(self.goal, ensure_ascii=False)
        return super().complete(system, user, category)


def night(m, p):
    if m >= 1300:
        return [B(m, 20, "hobi", "kitap"), B(m + 20, 1440 - m - 20 + 450, "sleep", "uyu")]
    if m < 400:
        return [B(m, 450 - m, "sleep", "uyu")]
    return [B(m, 30, "uyanma", "yika"), B(m + 30, 120, "hobi", "kitap")]


class WakeTests(T.Base):
    def _tick(self, s, a, b):
        while a <= b:
            s.tick_now(a)
            a += timedelta(minutes=10)

    def _eps(self, s, aid):
        return [e for e in s.social.get_agent(aid).get("episodes") or [] if e["day"] == D2]

    def test_day_start_events_wait_for_wake(self):
        s, aid = self.hub(Client(night, GOAL))
        s.tick_now(datetime(2026, 12, 28, 22, 0))
        ag = s.world.get_agent(aid)
        ag["life_goal"]["target"]["minutes_done"] = 5000.0
        self._tick(s, datetime(2026, 12, 29, 0, 0), datetime(2026, 12, 29, 5, 0))
        self.assertTrue(s.social.has_held_events(aid))
        self.assertEqual([e for e in self._eps(s, aid) if e["kind"] != "sleep"], [])
        self.assertFalse([p for p in s.social.recent_wall_posts(aid, 30)
                          if p["day"] == D2 and p["kind"] != "world_news"])
        self._tick(s, datetime(2026, 12, 29, 5, 10), datetime(2026, 12, 29, 8, 0))
        self.assertFalse(s.social.has_held_events(aid))
        eps = self._eps(s, aid)
        woke = next(e["minute"] for e in eps if e.get("text") == "Uyandı")
        refs = [e.get("ref") for e in eps]
        self.assertLess(refs.index("life_goal_done"), refs.index("life_goal_new"))
        self.assertTrue(all(e["minute"] >= woke for e in eps if e["kind"] != "sleep"), eps)
        self.assertEqual(ag["completed_goals"][-1]["title"], GOAL["title"])
        self.assertEqual(ag["life_goal"]["status"], "active")

    def test_hold_is_cleared_after_failure(self):
        s, _aid = self.hub(Client())
        def boom(*a, **k):
            s.social.hold_day = D1
            raise RuntimeError("x")
        s._start_day_body = boom
        with self.assertRaises(RuntimeError):
            s.start_day(D1)
        self.assertIsNone(s.social.hold_day)

    def test_due_action_waits_out_a_nap(self):
        self.ag["rent_due_in_days"] = 1
        self.w.step_day(T.AID, D1, skip_sleep=True, skip_agenda_needs=True, wait_day=True)
        a = T.plan(B(450, 60, "hobi", "kitap"), B(510, 60, "sleep", "uyu"), B(570, 300, "hobi", "kitap"))
        self.w.thaw_wait_day(T.AID, D1, traits={}, minute=450)
        res = self.w.apply_due_lived_actions(T.AID, D1, 530, agenda=a, traits={}, catalog=T.CATALOG)
        self.assertFalse(self.w._lived_done(self.ag, D1))
        self.assertNotIn("rent", res["applied"])
        self.w.apply_due_lived_actions(T.AID, D1, 580, agenda=a, traits={}, catalog=T.CATALOG)
        self.assertTrue(self.w._lived_done(self.ag, D1))


class SpendTests(T.Base):
    def test_items_are_named_and_sum_exactly(self):
        self.ag.update(money=40000)
        medm.ensure_media_for_agenda(self.ag, D1, T.plan(B(600, 60, "hobi", "dinlen")), T.CHAR, "", Client())
        spent = self.w._step_luxury(self.ag, D1, {"spending_drive": 0.8}, [])
        self.assertGreater(spent, 0)
        row = self.ag["economy_log"][-1]
        self.assertEqual(sum(i["amount"] for i in row["items"]), spent)
        self.assertEqual([i["name"] for i in row["items"] if i["sub"]], ["Müzik uygulaması aboneliği"])
        title = self.w.take_rich_events(T.AID)[-1]["title"]
        self.assertNotIn("Küçük harcama", title)
        self.assertIn(max(row["items"], key=lambda i: i["amount"])["name"], title)

    def test_subscription_once_a_week(self):
        ag = {"media": {"subscriptions": [{"name": "Dizi aboneliği", "price": 50}],
                        "daily_details": {"day": D1, "luxury_item": "Plak"}}}
        self.assertTrue(medm.spend_breakdown(ag, D1, 200)[0]["sub"])
        self.assertFalse(any(r["sub"] for r in medm.spend_breakdown(ag, D1, 200)))
        ag["media"]["daily_details"]["day"] = "2027-01-04"
        self.assertTrue(medm.spend_breakdown(ag, "2027-01-04", 200)[0]["sub"])

    def test_no_invented_items(self):
        self.assertEqual(medm.spend_breakdown({}, D1, 300), [])


class GoalTests(T.Base):
    def test_unknown_atoms_dropped_and_brief_has_target(self):
        c = Client(goal=GOAL)
        res = self.w.ensure_life_goal(T.AID, D1, T.CHAR, c)
        self.assertEqual(res["status"], "active")
        self.assertIn("enstruman", c.goal_asks[0]["catalog_atoms"])
        self.assertEqual(self.ag["life_goal"]["target"]["atoms"], ["enstruman"])
        brief = lm._goal_brief(glm.summary_for_prompt(self.ag["life_goal"]))
        self.assertIn("20 saat", brief["hedef"])
        self.assertEqual(brief["ilerleten_eylemler"], ["enstruman"])
        self.assertTrue(set(glm.GOAL_ATOMS) <= set(T.CATALOG))


@unittest.skipUnless(shutil.which("node"), "node yok")
class MapTests(unittest.TestCase):
    def test_bank_and_goal_view(self):
        home = {
            "agent": {"agent_id": "a", "name": "Haldun", "money": 5000, "health": 60},
            "passions": ["muzik"],
            "career": {"status": "employed", "tier": 1, "xp": 46, "title": "Uzman", "shift": "gece",
                       "tier_names": ["Çırak", "Ayıklayıcı", "Uzman", "Kıdemli", "Üstat"]},
            "life_goal": {"status": "active", "measure": "health", "title": "X", "target": {"value": 80}},
            "economy_log": [
                {"day": D1, "minute": 700, "kind": "out", "amount": -40, "note": "disari:Karaköy rıhtımı"},
                {"day": D1, "minute": 600, "kind": "work", "amount": 1000, "note": "2.5 sa · Çırak"},
                {"day": D2, "minute": 600, "kind": "luxury", "amount": -60, "note": "otomatik lüks/abonelik",
                 "items": [{"name": "müzik aboneliği", "amount": 60, "sub": True}]},
            ],
            "life_log": [{"day": D1, "minute": 700, "kind": "luxury", "text": "Küçük harcama / abonelik (−90 ₺)",
                          "lines": ["ikinci el plak", "Kalan bakiye: 10 ₺"]}],
        }
        js = ('global.window={};require("vm").runInThisContext(require("fs").readFileSync("api-map.js","utf8"));'
              f'console.log(JSON.stringify(window.DESP_API.mapHome(JSON.parse(require("fs").readFileSync(0,"utf8")),'
              f'{{todayIso:"{D2}",nowMin:700,names:{{}}}})));')
        out = subprocess.run(["node", "-e", js], input=json.dumps(home), capture_output=True, text=True,
                             cwd=str(T.HUB_DIR / "web"))
        self.assertEqual(out.returncode, 0, out.stderr)
        m = json.loads(out.stdout)
        self.assertEqual([r["name"] for r in m["bank"]], ["Müzik aboneliği", "Yol masrafı", "Maaş"])
        self.assertEqual(m["bank"][0]["cat"], "abonelik")
        self.assertEqual(m["bank"][1]["sub"], "Karaköy rıhtımı")
        self.assertIn("2 saat 30 dakika", m["bank"][2]["sub"])
        self.assertEqual(m["career"]["ladder"][0]["pay"], 460)
        self.assertEqual(m["lifeGoal"]["view"]["goal"], "80 / 100")
        self.assertEqual(m["passionLabels"], ["Müzik"])
        self.assertEqual(m["journal"][0]["title"], "İkinci el plak (−90 ₺)")


if __name__ == "__main__":
    unittest.main()
