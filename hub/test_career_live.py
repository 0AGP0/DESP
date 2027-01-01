"""Yerel hub, sahte model ve bağlı cihaz olmadan kariyer akışı."""
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_life_day_quality import JustifiedClient, _claim, ls, rd


class Client(JustifiedClient):
    def complete(self, system, user, category="general"):
        if category == "career":
            return json.dumps(dict(title="Baskı", field="Matbaa", employer="Kâğıt", shift="gündüz",
                                   tier_names=list("ABCDE"), location="workplace", basis="hourly",
                                   education="Okul", experience_years=0, starting_tier=1))
        return super().complete(system, user, category)

    def _stretch(self, payload):
        minute = int(payload["dakika"])
        if payload.get("çalışma", {}).get("mesai") and minute == 600:
            return dict(blocks=[dict(intent="work", start_min=minute, dur_min=90, ai="none",
                                     atoms=["mail"], note="Baskıyı kontrol ediyorum.")])
        return super()._stretch(payload)


class LiveCareer(unittest.TestCase):
    def test_claim_work_reboot(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rd, "MIN_INTERVAL_S", 0):
            opts = dict(data_root=Path(tmp), offline=False, client=Client(), self_directed=True)
            hub = ls.LiveScheduler(**opts, career_v2=True)
            _claim(hub, "Deniz")
            aid = hub.living_cast()[0]["agent_id"]
            hub.tick_now(datetime(2027, 1, 4, 10))
            plan = hub.today_agenda(aid)
            self.assertEqual(plan["blocks"][1]["action"], "perform", plan)
            device = ls.device_agenda_window(plan, 620)
            self.assertEqual(device["blocks"][0]["activity"], "out")
            self.assertNotIn("contract_id", str(device))
            hub.tick_now(datetime(2027, 1, 4, 11, 30))
            wages = hub.world.get_agent(aid)["career_v2"]["payments"]
            self.assertEqual([x["gross"] for x in wages], [-40, 400])
            restarted = ls.LiveScheduler(**opts)
            restarted.tick_now(datetime(2027, 1, 4, 11, 31))
            self.assertEqual(restarted.world.get_agent(aid)["career_v2"]["payments"], wages)

    def test_hobby_lock_clears_and_quiet_day_skips_hobby_ask(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rd, "MIN_INTERVAL_S", 0):
            opts = dict(data_root=Path(tmp), offline=False, client=Client(), self_directed=True)
            hub = ls.LiveScheduler(**opts, career_v2=True)
            _claim(hub, "Tralala")
            aid = hub.living_cast()[0]["agent_id"]
            ag = hub.world.get_agent(aid)
            ag["passions"] = ["Salsa dansı", "Sokak fotoğrafçılığı"]
            ag["kept_interests"] = ["Salsa dansı"]
            ag["life_start_day"] = "2026-12-01"
            restarted = ls.LiveScheduler(**opts, career_v2=True)
            ag = restarted.world.get_agent(aid)
            self.assertNotIn("kept_interests", ag)
            offered = ls.lch.offer(restarted.world, aid, "2027-01-04")
            self.assertNotIn("new_interest", offered)
            self.assertNotIn("resume_interest", offered)
