import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import birth_model as birth
from birth_fixture import BirthClient, VALID_BIRTH
import json
from unittest.mock import Mock
import life_mind as lm
import goal_model as gm
import world_sim as ws

DAY = "2027-01-01"


def block(start, length, intent="hobi", atom="kitap"):
    return dict(start_min=start, dur_min=length, intent=intent, atoms=[atom], ai="none")


class Balance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.w = ws.WorldState(Path(temp.name) / "world.json")
        self.a = self.w.get_agent("x", "Ada")

    def test_copied_interest_retries_then_keeps_unique(self):
        photo = "Sokak fotoğrafçılığı"
        client = Mock()
        client.complete.side_effect = [
            json.dumps(dict(VALID_BIRTH, passions=[photo, "Koro", "Tango"])),
            json.dumps(dict(VALID_BIRTH, passions=[photo, "Satranç", "Koro"],
                            axes=dict(VALID_BIRTH["axes"], sociability=0.82)))]
        result = birth.generate_birth(
            client, name="Ada", agent_id="x", taken_sociability=[0.35, 0.92, 0.31],
            peer_passions=[[photo], ["SOKAK FOTOĞRAFÇILIĞI"]],
            peer_axes=[
                {
                    "orderliness": 0.88, "sociability": 0.91, "impulsivity": 0.16,
                    "risk_tolerance": 0.84, "spending_drive": 0.87, "work_drive": 0.18,
                    "resilience": 0.21, "chronotype": 0.19,
                },
                {
                    "orderliness": 0.14, "sociability": 0.86, "impulsivity": 0.83,
                    "risk_tolerance": 0.17, "spending_drive": 0.15, "work_drive": 0.89,
                    "resilience": 0.81, "chronotype": 0.22,
                },
            ],
        )
        person = result["person"]
        self.assertEqual(client.complete.call_count, 2)
        self.assertNotIn(photo, person["passions"])
        self.assertEqual(person["passions"], ["Satranç", "Koro"])
        self.assertEqual(person["axes"]["sociability"], 0.82)
        payload = json.loads(client.complete.call_args_list[0].args[1])
        self.assertIn(birth.interest_key(photo), payload["forbidden_interests"])

    def test_copied_interest_with_no_unique_left_is_pending(self):
        result = birth.generate_birth(
            BirthClient(), name="Ayla", agent_id="desp-cast-01",
            peer_passions=[VALID_BIRTH["passions"]] * 2,
        )
        self.assertEqual(result["status"], "pending")
        self.assertNotIn("person", result)

    def test_interest_held_by_one_peer_may_be_shared(self):
        photo = "Sokak fotoğrafçılığı"
        client = Mock()
        client.complete.return_value = json.dumps(dict(VALID_BIRTH, passions=[photo, "Koro"]))
        result = birth.generate_birth(
            client, name="Ada", agent_id="x",
            peer_passions=[[photo, "Salsa"]],
            peer_axes=[dict(VALID_BIRTH["axes"], chronotype=0.18, sociability=0.88)],
        )
        self.assertEqual(result["status"], "born")
        self.assertIn(photo, result["person"]["passions"])
        self.assertEqual(client.complete.call_count, 1)

    def test_close_axes_retry_then_pending(self):
        client = Mock()
        twin = dict(VALID_BIRTH, passions=["Seramik", "Kuş gözlemi"])
        client.complete.return_value = json.dumps(twin)
        result = birth.generate_birth(
            client, name="Ada", agent_id="x",
            peer_passions=[["Salsa"]],
            peer_axes=[VALID_BIRTH["axes"]],
        )
        self.assertEqual(result["status"], "pending")
        self.assertEqual(client.complete.call_count, 2)

    def test_large_cast_can_share_interests(self):
        self.assertIn("salsa", birth.forbidden_interests([["Salsa"]] * 2 + [[]] * 4))
        self.assertNotIn("salsa", birth.forbidden_interests([["Salsa"]] * 2 + [[]] * 5))
        self.assertIn("salsa", birth.forbidden_interests([["Salsa"]] * 3 + [[]] * 4))

    def test_street_and_avenue_photo_share_one_key(self):
        self.assertEqual(
            birth.interest_key("Cadde fotoğrafçılığı"),
            birth.interest_key("Sokak fotoğrafçılığı"),
        )

    def test_yesterday_leisure(self):
        history = lm.leisure_history({"blocks":[block(10,30),block(40,15),block(55,90,"work","mail")]})
        self.assertEqual(len(history),1)
        self.assertIn("45 dk",history[0])

    def test_night_shift(self):
        world = {"career":{"status":"employed","shift":"gece"},"sleep_need_min":420}
        prefs = lm._rhythm_brief({},world,DAY)
        self.assertLess(lm._clock_min(prefs["yatış"]),360)
        self.assertGreaterEqual(lm._clock_min(prefs["uyanış"])-lm._clock_min(prefs["yatış"]),420)
        world["world"] = {"calendar":{"holiday":"Yılbaşı"}}
        self.assertGreater(lm._clock_min(lm._rhythm_brief({},world,DAY)["yatış"]),1200)

    def test_midnight_sleep_energy(self):
        agenda = dict(life=True, sleep_carry={"min":60}, blocks=[block(0,160,"sleep","uyu"),block(160,60)])
        self.a.update(life_night={"day":"2026-12-31","carry":60},sleep_need_min=420)
        self.a["needs"]["energy"]=100
        brief=lm.make_brief({},DAY,140,{"body_now":{"energy":100}},"",asleep=True,agenda=agenda)
        self.assertEqual(brief["sleep_elapsed"],200)
        self.assertLess(brief["body_now"]["energy"],80)
        self.w.apply_sleep_for_day("x",DAY,agenda,minute=161)
        self.assertGreater(self.a["sleep_debt_min"],180)
        self.assertLess(self.a["needs"]["energy"],82)

    def test_old_sleep_corrected_once(self):
        self.a.update(sleep_applied_day=DAY, last_sleep={"day":DAY}, sleep_debt_min=240)
        self.a["needs"]["energy"]=95
        agenda={"life":True,"blocks":[block(160,60)]}
        self.w.apply_sleep_for_day("x",DAY,agenda,minute=190)
        self.assertEqual(self.a["needs"]["energy"],76)
        self.a["needs"]["energy"]=81
        self.w.apply_sleep_for_day("x",DAY,agenda,minute=205)
        self.assertEqual(self.a["needs"]["energy"],81)

    def test_fun_gain_and_chunking(self):
        agenda=dict(life=True,day=DAY,blocks=[block(0,120)])
        self.w.integrate_needs("x",DAY,0,120,agenda)
        self.assertLess(self.a["needs"]["fun"],90)
        b=self.w.get_agent("y")
        for m in range(120):
            self.w.integrate_needs("y",DAY,m,m+1,agenda)
        self.assertEqual(b["needs"]["fun"],self.a["needs"]["fun"])

    def test_leisure_and_work(self):
        a={"blocks":[block(156,120),block(276,120)]}
        lm.limit_leisure(a,{"now_min":156})
        self.assertEqual(len(a["blocks"]),1)
        recent=lm.leisure_tail(a,276)
        next_plan = {"blocks":[block(276,30)]}
        lm.limit_leisure(next_plan,{"recent_leisure":recent,"now_min":276})
        self.assertEqual(next_plan["blocks"][0]["atoms"],["goz_molasi"])
        work={"blocks":[block(0,180,"work","mail")]}
        lm.limit_leisure(work,{})
        self.assertEqual(work["blocks"][0]["dur_min"],180)

    def test_product_overlap(self):
        self.assertTrue(gm.similar_purchase("Geniş Açılı Sabit Lens","Sokak Fotoğrafçılığı Seti"))
        self.assertFalse(gm.similar_purchase("Mekanik Saat Bakım Seti","Sokak Fotoğrafçılığı Seti"))

    def prepare_purchase(self):
        goal=gm.parse_llm_goal(dict(title="Müzik seti",why="Müzik dinlemek istiyorum.",
            measure="money",target={"item":"Pikap","price":9000,"value":9000},milestones=["A","B","C"]),daily_surplus=200)
        self.a.update(life_goal=goal,money=50000)
        self.w._step_life_goal(self.a, DAY, {"life":True,"blocks":[]},{},{},[])
        self.assertEqual(self.a["life_goal"]["status"],"active")
        self.assertFalse(self.a.get("completed_goals"))
        return goal["target"]["price"]

    def test_payment_once(self):
        price=self.prepare_purchase()
        for _ in range(2):
            self.w._apply_life_goal_buy_lived(self.a,DAY)
        self.assertEqual(self.a["money"],50000-price)
        self.assertEqual(len(self.a["completed_goals"]),1)

    def test_insufficient_cash(self):
        self.prepare_purchase()
        self.a["money"]=1
        self.w._apply_life_goal_buy_lived(self.a,DAY)
        self.assertFalse(self.a.get("completed_goals"))
        self.assertEqual(self.a["life_goal"]["status"],"active")
