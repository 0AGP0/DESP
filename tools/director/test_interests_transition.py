from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

import birth_model
import career_transition as transition
import career_model
import life_choices
import work_ledger
from test_birth import VALID
from test_career_v2 import DAY, ROLE, block
from world_sim import WorldState


class Transition(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.world = WorldState(self.root / "world.json")
        self.ag = self.world.get_agent("fixture")
        self.ag.update(passions=["Salsa dansı", "Ebru", "Kaya tırmanışı"],
                       career=career_model.parse_llm_career(ROLE), last_sim_day=DAY,
                       life_start_day="2026-12-01")

    def test_unlimited(self):
        names = [f"Merak {i}" for i in range(9)]
        self.assertEqual(birth_model.parse_birth(dict(VALID, passions=names))["passions"], names)

    def test_quiet_day_does_not_ask_hobby_change(self):
        transition.enroll(self.ag, DAY)
        offered = life_choices.offer(self.world, "fixture", DAY)
        self.assertNotIn("new_interest", offered)
        self.assertNotIn("pause_interest", offered)
        self.assertNotIn("resume_interest", offered)

    def test_hobby_change_opens_after_lived_event(self):
        transition.enroll(self.ag, DAY)
        life_choices.note_interest_life(self.ag, DAY)
        offered = life_choices.offer(self.world, "fixture", DAY)
        self.assertIn("new_interest", offered)
        rows = life_choices.read({"choices": [dict(do="new_interest", name="Taş baskı",
                                                   why="Bunu birlikte denedik.")]})
        self.assertTrue(life_choices.apply(self.world, None, {"agent_id": "fixture"}, DAY, 700, rows, offered))
        self.assertIn("Taş baskı", self.ag["passions"])
        self.assertNotIn("new_interest", life_choices.offer(self.world, "fixture", DAY))

    def test_copied_hobby_cannot_be_added_when_two_peers_hold_it(self):
        photo = "Sokak fotoğrafçılığı"
        other = self.world.get_agent("peer-a", "Ada")
        third = self.world.get_agent("peer-b", "Bora")
        other["passions"] = [photo]
        third["passions"] = ["Cadde fotoğrafçılığı"]
        transition.enroll(self.ag, DAY)
        life_choices.note_interest_life(self.ag, DAY)
        offered = life_choices.offer(self.world, "fixture", DAY)
        rows = life_choices.read({"choices": [dict(do="new_interest", name=photo,
                                                   why="Sokakta çekmek istedim.")]})
        self.assertFalse(life_choices.apply(self.world, None, {"agent_id": "fixture"}, DAY, 700, rows, offered))
        self.assertNotIn(photo, self.ag["passions"])

    def test_neglected_salsa_can_pause_without_special_lock(self):
        transition.enroll(self.ag, DAY)
        self.ag["kept_interests"] = ["Salsa dansı"]
        self.ag["passion_sat"] = {"Salsa dansı": 12.0, "Ebru": 70.0, "Kaya tırmanışı": 70.0}
        offered = life_choices.offer(self.world, "fixture", DAY)
        self.assertIn("pause_interest", offered)
        self.assertIn("Salsa dansı", offered["pause_interest"])
        rows = life_choices.read({"choices": [dict(do="pause_interest", name="Salsa dansı",
                                                   why="Uzun süredir içimden gelmiyor.")]})
        self.assertTrue(life_choices.apply(self.world, None, {"agent_id": "fixture"}, DAY, 700, rows, offered))
        self.assertNotIn("Salsa dansı", self.ag["passions"])
        self.assertIn("Salsa dansı", self.ag["paused_interests"])

    def test_restart_paid_and_open(self):
        ag = self.ag
        ag.update(_work_ledger=dict(day=DAY, paid=[540], mins=60), income_applied_day=DAY)
        plan = dict(day=DAY, agent_id="fixture", life=True,
                    blocks=[dict(block(s, 60), activity="work") for s in (540, 600)])
        original = deepcopy(ag)
        self.world.save()
        transition.backup(self.root, self.root/"world.json")
        with zipfile.ZipFile(next((self.root/".career-backups").glob("*.zip"))) as z:
            self.assertEqual(z.read("world.json"), (self.root/"world.json").read_bytes())
        transition.enroll(ag, DAY, plan)
        self.assertEqual(original, {k:v for k,v in ag.items() if k!="career_v2"})
        work_ledger.settle(self.world, ag, DAY, 630, plan)
        self.world.save()
        world = WorldState(self.root/"world.json")
        ag = world.get_agent("fixture")
        transition.enroll(ag, DAY, plan)
        work_ledger.settle(world, ag, DAY, 659, plan)
        self.assertEqual(ag["career_v2"]["ledger"]["minutes"], 120)
        self.assertEqual([x["gross"] for x in ag["career_v2"]["payments"]], [400])
