from pathlib import Path
import tempfile
import unittest
import life_choices as choices
import life_balance as balance
import sleep_model as sleep
import career_v2
import work_ledger
from world_sim import WorldState
from test_career_v2 import DAY, ROLE, block, agenda, FakeClient, CHAR
import json


class Repairs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = WorldState(Path(tmp.name)/"world.json")
        self.ag = self.w.get_agent(CHAR["agent_id"])
        self.ag.update(career_v2=career_v2.new_profile(), money=12000, last_sim_day=DAY)
        self.w.ensure_career(CHAR["agent_id"], DAY, CHAR, FakeClient([json.dumps(ROLE)]))

    def test_lens(self):
        name = "Geniş Açılı Sabit Lens"
        self.ag.update(life_goal=dict(status="active", measure="money", kind="money", title=name,
                                      target=dict(item=name, price=67183, unique_id="lens")),
                       orders=[dict(item=name, status="teslim", price=9500)], money=2220,
                       _life_goal_buy_pending=dict(day=DAY, price=67183, item=name))
        self.w._apply_life_goal_buy_lived(self.ag, DAY)
        self.assertEqual(self.ag["life_goal"]["status"], "completed")
        self.assertFalse(self.w.reconcile_purchase(self.ag, DAY))
        self.assertEqual(len(self.ag["completed_goals"]), 1)
        self.assertEqual(self.ag["money"], 2220)
        self.assertEqual(choices.spendable(self.ag), 0)

    def test_reserve(self):
        self.ag.update(rent_due_in_days=5, rent_amount=5000)
        self.assertLess(choices.spendable(self.ag), 9500)

    def test_split(self):
        ag = self.ag
        main = dict(start=-60, end=160, tib=220)
        ag.update(sleep_applied_day=DAY, _life_main=dict(day=DAY, main=main), sleep_debt_min=240,
                  last_sleep=dict(day=DAY, efficiency=.82, time_in_bed=220, wake_min=160, asleep=180))
        plan = dict(life=True,blocks=[dict(block(340,500,"sleep"), atoms=["uyu"]),block(840,60,"hobi")])
        for m in [800, 840, 845]:
            self.w._step_life_sleep(ag,DAY,plan,[],minute=m)
            self.assertEqual(ag["last_sleep"]["asleep"], 180 if m<840 else 590)
        self.assertEqual(sleep.life_naps(plan,main),0)

    def test_break(self):
        plan=agenda(self.ag,DAY,block(540,120),block(660,120))
        self.ag["needs"]["bladder"]=32
        self.assertEqual(balance.reconsider(self.ag,plan,700),"tuvalet")
        work_ledger.settle(self.w,self.ag,DAY,699,plan)
        for _ in range(2):
            work_ledger.close_piece(self.w,self.ag,DAY,699)
        self.assertEqual(sum(x["gross"] for x in self.ag["career_v2"]["payments"]),1066)

    def test_hobby(self):
        plan=agenda(self.ag,DAY,block(540,120,"hobi"),block(660,15,"mola"),block(675,110,"hobi"))
        plan["blocks"][1]["atoms"]=["goz_molasi"]
        for b in plan["blocks"]:
            b["activity"]="leisure"
        self.assertEqual(balance.reconsider(self.ag,plan,738),"farklı uğraş")
        b=plan["blocks"][0]
        b.update(atoms=["cam"],note="Vitray boyama")
        balance.adapt(plan,{},{"cizim":{}})
        self.assertEqual(b["atoms"],["cizim"])

    def test_item_price_and_rent_at_checkout(self):
        import goal_model
        g = goal_model.parse_llm_goal(dict(title="Objektif", why="Kuşları çekmek",
            milestones=["A","B","C"], measure="money", target=dict(item="Lens",price=9500)),
            daily_surplus=1100, market_price=True)
        self.assertEqual(g["target"]["price"],9500)
        self.ag.update(life_goal=g, rent_amount=5000, money=12000,
                        _life_goal_buy_pending=dict(day=DAY,item="Lens",price=9500,goal_title=g["title"]))
        self.w._apply_life_goal_buy_lived(self.ag,DAY)
        self.assertEqual(self.ag["money"],12000)
        self.assertEqual(g["status"],"active")
