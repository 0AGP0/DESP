"""Gerçek zamanlı hub'da sürmekte olan bir işi bölme ve yeniden başlatma."""
from datetime import datetime
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from test_career_live import Client, _claim, ls, rd


class BreakClient(Client):
    def complete(self, system, user, category="general"):
        result = super().complete(system, user, category)
        if category == "career":
            return json.dumps(dict(json.loads(result), location="home"))
        return result

    def _stretch(self, payload):
        if payload.get("gün_dengesi", {}).get("öncelik") == "tuvalet":
            return dict(blocks=[dict(intent="tuvalet", start_min=payload["dakika"],
                                     dur_min=10, ai="none", atoms=["tuvalet"], note="Ara verdim.")])
        return super()._stretch(payload)


class Interrupt(unittest.TestCase):
    def test_pay_only_until_break(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rd, "MIN_INTERVAL_S", 0):
            opts = dict(data_root=Path(tmp), offline=False, client=BreakClient(),
                        self_directed=True, career_v2=True)
            hub = ls.LiveScheduler(**opts)
            _claim(hub, "Deneme")
            aid = hub.living_cast()[0]["agent_id"]
            hub.tick_now(datetime(2027, 1, 4, 10))
            ag = hub.world.get_agent(aid)
            ag["needs"]["bladder"] = 31
            hub.tick_now(datetime(2027, 1, 4, 10, 30))
            blocks = hub.today_agenda(aid)["blocks"]
            self.assertEqual(blocks[0]["dur_min"], 30)
            self.assertEqual(blocks[1]["intent"], "tuvalet")
            self.assertEqual([r["gross"] for r in ag["career_v2"]["payments"]], [200])
            restarted = ls.LiveScheduler(**opts)
            restarted.tick_now(datetime(2027, 1, 4, 10, 31))
            self.assertEqual([r["gross"] for r in restarted.world.get_agent(aid)["career_v2"]["payments"]], [200])
