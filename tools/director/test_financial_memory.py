import json
from unittest.mock import patch

import chat_mind
import financial_memory as fm
import life_choices as lc
import world_sim as ws
from test_life_choices import Base, A, B, DAY, NEXT


class Decisions(Base):
    def test_retry_cannot_pay_or_gamble_twice(self):
        row = dict(do="gamble", stake=500, rounds=2)
        for chance, delta in [(0, -1000), (1, 1000)]:
            day = DAY if not chance else NEXT
            start = self.ag["money"]
            with patch.object(ws, "GAMBLE_WIN_PROB", chance):
                self.assertEqual(self.act(row, day=day), ["gamble"])
                self.assertFalse(lc.apply(self.w, self.soc, A, day, 750, [row]))
            self.assertEqual(self.ag["money"], start + delta)
            self.assertEqual(fm.context(self.ag, day)["son_kumar"]["net"], delta)
        self.assertEqual(self.ag["gambling_stats"]["net"], 0)
        self.assertEqual(len([e for e in self.ag["economy_log"] if e["kind"] == "gamble"]), 2)
        self.w.save()
        saved = ws.WorldState(self.dir / "w.json").get_agent("a1")
        self.assertEqual(fm.context(saved, NEXT)["son_kumar"]["net"], 1000)

    def test_protected_cash_and_changed_eligibility(self):
        row = dict(do="gamble", stake=1000, rounds=3)
        for changes in (dict(debt=1), dict(rent_overdue_days=1), dict(life_start_day=DAY)):
            with patch.dict(self.ag, changes):
                self.assertFalse(lc.apply(self.w, self.soc, A, DAY, 700, [row]))
        floor = lc.reserve(self.ag)
        self.ag["money"] = floor + 150
        with patch.object(ws, "GAMBLE_WIN_PROB", 0):
            self.assertEqual(self.act(row), ["gamble"])
        self.assertEqual(self.ag["money"], floor)
        self.assertEqual(fm.context(self.ag, DAY)["son_kumar"]["el"], 1)

    def test_intent_is_not_a_transaction(self):
        before = self.ag["money"]
        note = "Harcarken kendi bahaneme inanıyorum."
        plan = {"action":"set","aim":"Kira için mesai","why":"Açık var","review_days":1}
        fm.commit(self.ag, DAY, fm.read({"money_plan":plan,"self_note":note}))
        fm.commit(self.ag, DAY, fm.read({"money_plan":{"action":"drop"}}))
        self.assertEqual(before, self.ag["money"])
        self.assertFalse(fm.context(self.ag, DAY)["niyet_detayı"]["gözden_geçir"])
        self.assertTrue(fm.context(self.ag, NEXT)["niyet_detayı"]["gözden_geçir"])
        own = chat_mind.build_prompt(DAY, 800, A, [B], [], None, self.soc, world_state=self.ag)
        other = chat_mind.build_prompt(DAY, 800, B, [A], [], None, self.soc, peer_worlds={"a1":self.ag})
        self.assertIn(note, own)
        self.assertNotIn(note, other)
        fm.commit(self.ag, NEXT, fm.read({"money_plan":{"action":"drop","why":"Vazgeçtim."}}))
        self.assertNotIn("mali_niyetin", fm.context(self.ag, NEXT))
        self.assertEqual(fm.context(self.ag, NEXT)["önceki_niyet"]["amaç"], plan["aim"])

    def test_no_double_tax_or_future_pay(self):
        self.ag["career_v2"] = {"payments":[dict(day=DAY, net=900, gross=1000),
            dict(day=DAY, net=-40), dict(day=NEXT, net=80)]}
        self.assertEqual(fm.context(self.ag, DAY)["bugün_iş"], {"net_ödeme":900,"gider":40})
        self.assertFalse(fm.read({"money_plan": {"action":"set","aim":"x","why":"y","review_days":False}}))
