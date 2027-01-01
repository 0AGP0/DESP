import json
import tempfile
import unittest
from pathlib import Path

import career_model as crm
import career_v2 as cv
import work_ledger as ledger
import work_schedule as ws
from test_life_mind import CHAR, FakeClient, _brief, CATALOG
import life_mind as lm
from world_sim import WorldState

DAY = "2027-01-04"
ROLE = dict(title="Dizgi", employer="Ada", field="Yayın", shift="gündüz",
            skill_name="Dizgi", tier_names=["A", "B", "C", "D", "E"],
            education="Okul", experience_years=0, starting_tier=1)


def block(start, length, intent="work"):
    return dict(start_min=start, dur_min=length, intent=intent, atoms=["mail"], ai="none", note="Metni düzenliyorum.")


def agenda(ag, day, *blocks):
    result = dict(day=day, agent_id=ag["agent_id"], life=True, blocks=list(blocks))
    ws.prepare(result, cv.plan_context(ag, day))
    return result


class Contracts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "world.json"
        self.world = WorldState(self.path)
        self.aid = CHAR["agent_id"]
        self.ag = self.world.get_agent(self.aid)
        self.p = self.ag["career_v2"] = cv.new_profile()
        self.world.ensure_career(self.aid, DAY, CHAR, FakeClient([json.dumps(ROLE)]))
        self.c = self.p["contract"]

    def run_at(self, minute, *blocks, day=DAY):
        return ledger.settle(self.world, self.ag, day, minute, agenda(self.ag, day, *blocks))

    def test_cash_gap_no_imaginary_income(self):
        self.ag.update(money=2080, rent_amount=5000, invested=9000)
        self.ag["career"]["tier"] = 3
        self.c.update(basis="hourly")
        before = json.dumps(self.ag)
        info = cv.plan_context(self.ag, DAY, 1439)["brief"]
        self.assertEqual(info["kira_açığı_için_taban_brüt_dk"], 281)
        self.assertLessEqual(info["bugün_kalan_azami_iş_dk"], 1)
        self.assertEqual(json.dumps(self.ag), before)
        self.assertEqual(lm.cash_gap(self.ag), 2920)

    def test_salary_and_project_do_not_assume_hourly_pay(self):
        self.c.update(basis="salary", pending=300 * ledger.UNIT)
        info = cv.plan_context(self.ag, DAY)["brief"]
        self.assertEqual(info["bekleyen_brüt"], 300)
        self.assertEqual(info["ödeme_günü"], self.c["due"])
        self.c.update(basis="project")
        self.c["task"].update(progress=60, target=240)
        info = cv.plan_context(self.ag, DAY)["brief"]
        self.assertEqual(info["teslime_kalan_iş_dk"], 180)
        self.assertNotIn("kira_açığı_için_taban_brüt_dk", info)
        self.assertNotIn("bekleyen_brüt", info)

    def test_features_in_both_private_contexts(self):
        import chat_mind as cm
        from personality import LIFE_AXIS_KEYS
        seen = []
        for v in (0.2, 0.8):
            char = dict(CHAR, axes=dict.fromkeys(LIFE_AXIS_KEYS, v))
            ctx = json.loads(lm.brief_text(char, DAY, _brief(money=2080, rent_amount=5000), CATALOG))
            traits = ctx["kim"]["kisilik"]["eğilimlerin"]
            self.assertEqual(len(traits), 8)
            self.assertEqual(traits, cm._self_brief(char, {})["eğilimlerin"])
            self.assertEqual(ctx["kira_için_nakit_açığı"], 2920)
            seen.append(traits)
        self.assertTrue(all(seen[0][k] != seen[1][k] for k in seen[0]))

    def test_night(self):
        cv.timing(self.c, "gece")
        self.run_at(1439, block(1320, 120))
        self.world.save()
        self.world = WorldState(self.path)
        self.ag = self.world.get_agent(self.aid)
        self.run_at(1439, block(1320, 120))
        self.run_at(119, block(30, 90), day=ws.plus(DAY, 1))
        self.assertEqual(sum(x["gross"] for x in self.ag["career_v2"]["payments"]), 1610)

    def test_overlap(self):
        self.run_at(580, block(540, 120))
        self.assertFalse(self.p["payments"])
        self.run_at(659, block(540, 120))
        self.run_at(719, block(630, 90))
        self.run_at(719, block(630, 90))
        self.assertEqual(self.p["ledger"]["intervals"], [[540, 720]])
        self.assertEqual(sum(x["gross"] for x in self.p["payments"]), 1200)

    def test_personal(self):
        self.assertEqual(self.run_at(600, block(540, 60, "hobi")), 0)
        with self.assertRaises(ValueError):
            self.run_at(700, block(0, 30))

    def test_field(self):
        self.c["location"] = "field"
        client = FakeClient([json.dumps(dict(blocks=[block(540, 100)]))])
        plan, meta = lm.decide(CHAR, DAY, 540, _brief(now_min=540, employment=cv.plan_context(self.ag, DAY)),
                               CATALOG, client)
        self.assertIsNotNone(plan, meta)
        self.assertEqual([b["action"] for b in plan["blocks"]], ["to_work", "perform", "to_home"])
        self.assertNotIn("contract_id", ws.device_block(plan["blocks"][1]))
        self.ag["last_sim_day"] = DAY
        self.ag["_lived"] = {"day": DAY, "done": []}
        plan["life"] = True
        self.world.apply_due_lived_actions(self.aid, DAY, 639, plan)
        self.assertEqual(self.p["ledger"]["minutes"], 70)
        self.assertEqual([x["gross"] for x in self.p["payments"]], [-40, 466])
        self.assertFalse(self.ag.get("_work_ledger"))
        self.assertFalse(self.ag.get("out_settled_blocks"))

    def test_salary_leave(self):
        self.c["basis"] = "salary"
        self.run_at(659, block(540, 120))
        self.p["decision"] = "request_leave"
        cv.open_day(self.world, self.ag, ws.plus(DAY, 1))
        self.assertFalse(self.p["payments"])
        cv.open_day(self.world, self.ag, ws.plus(DAY, 7))
        cv.open_day(self.world, self.ag, ws.plus(DAY, 7))
        self.assertEqual([x["gross"] for x in self.p["payments"]], [4800])

    def test_project(self):
        self.c["basis"] = "project"
        self.run_at(659, block(540, 120))
        self.assertFalse(self.p["payments"])
        self.run_at(779, block(660, 120))
        self.assertEqual([x["gross"] for x in self.p["payments"]], [1600])

    def test_business_loss(self):
        self.c["basis"] = "business"
        self.run_at(1439, block(540, 15))
        self.assertEqual(self.p["payments"][0]["gross"], -200)

    def test_hiring(self):
        self.p["search"] = True
        self.world.ensure_career(self.aid, DAY, CHAR, FakeClient([]))
        self.assertEqual(self.ag["career"]["status"], "employed")
        self.world.ensure_career(self.aid, DAY, CHAR, FakeClient([json.dumps(dict(ROLE, title="Grafik"))]))
        for i, action in enumerate(("apply_job", "", "accept_job"), 1):
            if action:
                self.assertTrue(cv.choose(self.world, None, CHAR, self.ag, DAY, {"do": action}))
            cv.open_day(self.world, self.ag, ws.plus(DAY, i))
        self.assertEqual(self.ag["career"]["title"], "Grafik")
        self.assertEqual(self.p["serial"], 2)

    def test_ill_and_retired(self):
        self.ag["illness"] = 91
        cv.open_day(self.world, self.ag, DAY)
        self.assertFalse(ws.windows(self.c, DAY))
        self.ag["retired"] = True
        cv.open_day(self.world, self.ag, ws.plus(DAY, 1))
        self.assertNotIn("contract", self.p)

    def test_shadow_four_agents(self):
        from career_preview import compare, preview_agent
        for i in range(4):
            source = self.world.get_agent(f"fake-{i}")
            source.update(career=crm.parse_llm_career(ROLE), passions=["salsa"], owner="abcd",
                          last_sim_day=ws.plus(DAY, -1), debt=0, messages=["merhaba"],
                          goals=[1, 2], _work_ledger=dict(day=ws.plus(DAY, -1), paid=[720]))
            source["career"]["xp"] = 14
            before = json.dumps(source)
            new = preview_agent(source, DAY)
            self.assertEqual(new, preview_agent(new, DAY))
            del new["career_v2"]
            self.assertEqual(new, source)
            plan = dict(day=DAY, agent_id=source["agent_id"], life=True,
                        blocks=[dict(block(540, 120), activity="work")])
            result = compare(source, plan)
            self.assertEqual(result["legacy"]["xp"], result["v2"]["xp"])
            self.assertEqual(before, json.dumps(source))
            with self.assertRaises(ValueError):
                preview_agent(source, source["last_sim_day"])

    def test_conflicts_cap_and_stale_revision(self):
        plan = agenda(self.ag, DAY, block(540, 120), block(570, 30, "sleep"))
        ledger.settle(self.world, self.ag, DAY, 659, plan)
        self.assertEqual(self.p["ledger"]["minutes"], 90)
        self.c["revision"] += 1
        self.assertFalse(ws.eligible(self.c, DAY, plan["blocks"][0]))
        cv.timing(self.c, "esnek")
        self.run_at(1439, block(660, 700))
        self.assertEqual(self.p["ledger"]["minutes"], 600)

    def test_death_and_successor(self):
        self.ag["alive"] = False
        self.assertEqual(self.run_at(659, block(540, 120)), 0)
        child = self.world.rebirth(self.aid, "new", "Ada", "")
        self.assertNotIn("career_v2", child)
        self.assertFalse(self.p["payments"])

    def test_firing_and_retained_skills(self):
        self.run_at(659, block(540, 120))
        for i in range(1, 4):
            self.p["decision"] = "skip_shift"
            cv.open_day(self.world, self.ag, ws.plus(DAY, i))
        self.assertEqual(self.ag["career"]["status"], "unemployed")
        self.assertGreater(self.p["skills"]["Dizgi"], 0)

    def test_review(self):
        self.ag["career"]["xp"] = 100
        cv.open_day(self.world, self.ag, DAY)
        self.assertEqual(self.ag["career"]["tier"], 1)
        self.p["skills"]["Dizgi"] = 80
        self.c["task"]["completed"] = 2
        cv.open_day(self.world, self.ag, ws.plus(DAY, 1))
        self.assertEqual(self.ag["career"]["tier"], 2)
        self.assertEqual(cv.public(self.ag)["ladder"][1]["pay"], 500)

    def test_low_quality_project(self):
        self.c["basis"] = "project"
        self.ag.update(sleep_debt_min=1000, illness=70, depression=90)
        self.run_at(779, block(540, 240))
        self.assertFalse(self.p["payments"])
        self.assertEqual(self.c["task"]["result"], "Düzeltme istendi")

    def test_shift_change_does_not_create_work_yesterday(self):
        self.p["decision"] = "change_shift"
        tomorrow = ws.plus(DAY, 1)
        cv.open_day(self.world, self.ag, tomorrow)
        self.assertEqual([w["start"] for w in ws.windows(self.c, tomorrow)], [1320])
        self.assertNotIn("change_shift", cv.choices(self.ag, tomorrow))

    def test_month(self):
        from career_scenario import scenario
        for equal in (False, True):
            rows = scenario(equal)
            self.assertEqual(len(rows), 7)
            self.assertTrue(all(not row["missed_rent"] for row in rows))
            if equal:
                self.assertEqual(rows[0]["gross"], rows[3]["gross"])
                self.assertEqual(rows[2]["gross"] + rows[2]["pending"], rows[0]["gross"])
                self.assertEqual({row["attended"] for row in rows}, {22})

    def test_daily_tax_does_not_depend_on_splits(self):
        import econ_model
        self.run_at(1019, block(540, 240), block(780, 240))
        self.assertEqual(sum(x["net"] for x in self.p["payments"]), econ_model.net_after_tax(3200)[0])


STANDING = dict(education="Meslek lisesi", experience_years=1, starting_tier=2)


class Standing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.world = WorldState(Path(tmp.name) / "world.json")
        self.aid = "standing"
        self.ag = self.world.get_agent(self.aid, "Deniz", "")
        self.ag.update(age=34, money=12000, passions=["Salsa dansı", "Ebru"])

    def test_new_hire_keeps_ai_rank_instead_of_forced_intern(self):
        self.ag["career_v2"] = cv.new_profile()
        role = dict(ROLE, **STANDING, basis="hourly", location="home")
        res = self.world.ensure_career(self.aid, DAY, {"agent_id": self.aid, "name": "Deniz"},
                                       FakeClient([json.dumps(role)]))
        self.assertEqual(res["status"], "employed")
        self.assertEqual(self.ag["career"]["title"], ROLE["title"])
        self.assertEqual(self.ag["career"]["tier"], 2)
        self.assertGreaterEqual(self.ag["career"]["xp"], 60)
        self.assertEqual(cv.public(self.ag)["education"], "Meslek lisesi")
        self.assertEqual(self.ag["passions"], ["Salsa dansı", "Ebru"])
        self.assertEqual(self.ag["money"], 12000)

    def test_intern_stays_possible_when_ai_chooses_it(self):
        self.ag["career_v2"] = cv.new_profile()
        role = dict(ROLE, education="Yeni mezun", experience_years=0, starting_tier=1,
                    basis="hourly", location="home")
        self.world.ensure_career(self.aid, DAY, {"agent_id": self.aid, "name": "Deniz"},
                                 FakeClient([json.dumps(role)]))
        self.assertEqual(self.ag["career"]["tier"], 1)
        self.assertEqual(self.ag["career"]["title"], ROLE["title"])

    def test_missing_ai_standing_does_not_silently_intern(self):
        self.ag["career_v2"] = cv.new_profile()
        bare = {k: v for k, v in ROLE.items() if k not in ("education", "experience_years", "starting_tier")}
        res = self.world.ensure_career(self.aid, DAY, {"agent_id": self.aid, "name": "Deniz"},
                                       FakeClient([json.dumps(bare)]))
        self.assertEqual(res["status"], "invalid_response")
        self.assertNotEqual((self.ag.get("career") or {}).get("status"), "employed")

    def test_enrolled_job_and_hobbies_stay_when_rank_is_seeded(self):
        import career_transition as transition
        self.ag["career"] = crm.parse_llm_career(ROLE)
        self.ag["life_goal"] = dict(status="active", measure="tier", title="Stajyerlikten uzmanlığa",
                                    target={"value": 3, "tier": 3})
        transition.enroll(self.ag, DAY)
        self.assertEqual(self.ag["career"]["tier"], 1)
        self.assertTrue(self.world.needs_career(self.aid))
        client = FakeClient([json.dumps(STANDING)])
        res = self.world.ensure_career(self.aid, DAY, {"agent_id": self.aid, "name": "Deniz", "age": 34}, client)
        self.assertEqual(res["status"], "standing")
        self.assertEqual(self.ag["career"]["title"], ROLE["title"])
        self.assertEqual(self.ag["career"]["employer"], ROLE["employer"])
        self.assertEqual(self.ag["career"]["tier"], 2)
        self.assertEqual(self.ag["passions"], ["Salsa dansı", "Ebru"])
        self.assertEqual(self.ag["money"], 12000)
        self.assertEqual(self.ag["career_v2"]["education"], "Meslek lisesi")
        self.assertTrue(self.ag.get("life_goal_regen_pending"))
        self.assertFalse(self.world.needs_career(self.aid))
        again = FakeClient([])
        self.assertEqual(self.world.ensure_career(self.aid, DAY, {"agent_id": self.aid}, again)["status"], "ok")
        self.assertEqual(again.users, [])
        self.ag["life_goal_attempt_day"] = DAY
        goal_client = FakeClient([json.dumps({
            "title": "Kıdemli haritacı olmak", "why": "Kademe değişti, hedef de değişmeli.",
            "milestones": ["İlk iş", "Orta iş", "Son iş"], "measure": "tier", "target": {"value": 4},
        })])
        gres = self.world.ensure_life_goal(self.aid, DAY, {"agent_id": self.aid, "name": "Deniz"}, goal_client)
        self.assertEqual(gres["status"], "active")
        self.assertEqual(self.ag["life_goal"]["title"], "Kıdemli haritacı olmak")
        self.assertFalse(self.ag.get("life_goal_regen_pending"))
        self.ag["life_goal"] = dict(status="active", measure="tier", title="Stajyerlikten uzmanlığa",
                                    target={"value": 3, "tier": 3})
        self.ag["life_goal_regen_pending"] = False
        self.ag["life_goal_attempt_day"] = DAY
        self.assertTrue(self.world.needs_life_goal(self.aid))
        again_goal = FakeClient([json.dumps({
            "title": "Harita arşivini büyütmek", "why": "Stajyer hedefi artık uymuyor.",
            "milestones": ["İlk iş", "Orta iş", "Son iş"], "measure": "tier", "target": {"value": 4},
        })])
        refreshed = self.world.ensure_life_goal(self.aid, DAY, {"agent_id": self.aid, "name": "Deniz"}, again_goal)
        self.assertEqual(refreshed["status"], "active")
        self.assertEqual(self.ag["life_goal"]["title"], "Harita arşivini büyütmek")
