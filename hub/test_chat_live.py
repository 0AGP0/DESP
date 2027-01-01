#!/usr/bin/env python3
"""Canlı zamanlayıcıda yazışma: gün kararı → telefona bakış → mesaj → cevap."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(HUB_DIR.parent / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import messaging as msg  # noqa: E402
from birth_fixture import VALID_BIRTH, birth_for_agent  # noqa: E402


class Client:
    model = "fake"

    def __init__(self):
        self.seen: dict[str, list] = {}

    def complete(self, system, user, category="general"):
        try:
            p = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
        except ValueError:
            return "{}"
        self.seen.setdefault(category, []).append(p)
        if category == "birth":
            return json.dumps({**birth_for_agent(p.get("agent_id")), "manner": f"{p['name']} kısa yazar."}, ensure_ascii=False)
        if category == "director":
            m = int(p.get("dakika") or 600)
            first = p["kim"]["ad"] == "Ada"
            return json.dumps({"intention": "Dinleneceğim.", "phone": [m + 5] if first else [], "blocks": [
                {"start_min": m, "dur_min": 180, "intent": "hobi", "ai": "none", "atoms": ["kitap"],
                 "note": "Kitap okuyacağım."}]}, ensure_ascii=False)
        if category == "dm":
            peer = p["kişiler"][0]["id"]
            if p["sen"]["ad"] == "Ada" and "yeni_mesaj" in p["kişiler"][0]:
                return json.dumps({"actions": []})
            return json.dumps({"actions": [{"to": peer, "text": ["selam"], "closeness": 15, "label": "yeni tanış"}]},
                              ensure_ascii=False)
        return "{}"


class ChatLiveTests(unittest.TestCase):
    def test_full_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = Client()
            s = ls.LiveScheduler(data_root=Path(tmp), offline=False, client=c, budget_limit=400)
            for row, name in zip(s.cast[:2], ("Ada", "Bora")):
                err, _ = s.claim(row["claim_token"], name)
                self.assertIsNone(err)
            self.assertTrue(c.seen["birth"][1].get("others"))
            a, b = s.cast[0]["agent_id"], s.cast[1]["agent_id"]
            for m in (0, 6, 10):
                s.tick_now(datetime(2027, 1, 4, 12, m))
            asked = c.seen["director"][0]
            self.assertEqual(asked["ilişkiler"][0]["kim"], "Bora")
            self.assertEqual(asked["kim"]["kisilik"]["manner"], "Ada kısa yazar.")
            self.assertEqual(s.today_agenda(a)["phone"], [725])
            self.assertNotIn("phone", ls.device_agenda_window(s.today_agenda(a), 730))
            self.assertEqual([m["author"] for m in msg.load_all_messages(s.threads_root)], [a, b])
            self.assertEqual(s.social.relation_view(b, a)["relationship_title"], "yeni tanış")
            self.assertIn("geçmiş", c.seen["goal"][0]["peers"][0])
            later = s._goal_peers(a, "2027-01-05", s.living_cast())[0]["goal_context"]
            self.assertEqual(later["karşı_tarafın_yakınlığı"], 15)


if __name__ == "__main__":
    unittest.main()
