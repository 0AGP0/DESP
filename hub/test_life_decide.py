#!/usr/bin/env python3
"""Hub yaşam kararı: tek seferlik gün formu yok; o anki hale sorulur."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import life_mind as lm  # noqa: E402
import live_scheduler as ls  # noqa: E402
import run_director as rd  # noqa: E402


class LifeClient:
    model = "fake"

    def __init__(self) -> None:
        self.calls = 0
        self.fail_n = 0
        self.keep_sleeping = False
        self.users: list[str] = []

    def complete(self, system: str, user: str, category: str = "general") -> str:
        if system == lm.SYSTEM_PROMPT or category == "director":
            self.calls += 1
            self.users.append(user)
            if self.fail_n > 0:
                self.fail_n -= 1
                raise RuntimeError("503")
            minute = 175
            try:
                payload = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
                minute = int(payload.get("dakika") or 175)
            except Exception:
                pass
            if self.keep_sleeping:
                return json.dumps({
                    "intention": "Biraz daha uyuyacağım.",
                    "why": "Sağlığım düşük, dinlenmeden kalkmak istemiyorum.",
                    "blocks": [
                        {"start_min": minute, "dur_min": 80, "intent": "sleep", "ai": "none",
                         "atoms": ["uyu"], "note": "Biraz daha yatacağım."},
                    ],
                }, ensure_ascii=False)
            return json.dumps({
                "intention": "Kalkıp güne bakacağım.",
                "blocks": [
                    {"start_min": minute, "dur_min": 25, "intent": "uyanma", "ai": "none",
                     "atoms": ["kahve"], "note": "Enerjim yerinde, kalkıyorum."},
                    {"start_min": minute + 25, "dur_min": 40, "intent": "meal", "ai": "none",
                     "atoms": ["ye_masa"], "note": "Kahvaltı ediyorum."},
                ],
            }, ensure_ascii=False)
        return json.dumps({"ok": True, "text": "kısa"}, ensure_ascii=False)


class LifeDecideHubTests(unittest.TestCase):
    def test_refresh_only_remaining_minutes_once(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(rd, "MIN_INTERVAL_S", 0):
            client = LifeClient()
            sched = ls.LiveScheduler(data_root=Path(tmp), offline=False, client=client, budget_limit=400)
            row = sched.cast[0]
            row.update(name="Ada", life_started=True, claim_token=None)
            aid = row["agent_id"]
            ag = sched.world.get_agent(aid, "Ada", "")
            ag["alive"] = True
            day = "2026-12-29"
            sched.tick_now(datetime(2026, 12, 29, 2, 55))
            sched._refresh = dict(day=day, until=240, agents=[aid])
            old = sched.today_agenda(aid)
            self.assertFalse(sched._refresh_due(aid, day, 185, old, True))
            self.assertFalse(sched._refresh_due(aid, day, 240, old, False))
            self.assertFalse(sched._refresh_due("other", day, 185, old, False))
            with patch.object(lm, "decide", return_value=(None, {})):
                sched._maybe_life_decide(day, 185)
            self.assertEqual(sched.today_agenda(aid), old)
            sched._maybe_life_decide(day, 195)
            new = sched.today_agenda(aid)
            self.assertEqual(new["refreshed_at"], 195)
            self.assertEqual(new["blocks"][0]["dur_min"], 20)
            self.assertEqual(new["blocks"][1]["start_min"], 195)
            self.assertFalse(sched._refresh_due(aid, day, 196, new, False))

    def test_refresh_waits_through_nap_and_blocks_repeated_hobby(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(rd, "MIN_INTERVAL_S", 0):
            client = LifeClient()
            sched = ls.LiveScheduler(data_root=Path(tmp), offline=False, client=client, budget_limit=400)
            row = sched.cast[0]
            row.update(name="Ada", life_started=True, claim_token=None)
            aid = row["agent_id"]
            ag = sched.world.get_agent(aid, "Ada", "")
            ag.update(alive=True, career_v2={"opened": "2026-12-29"})
            ag["needs"] = {"hunger": 70, "energy": 40, "hygiene": 70, "bladder": 60, "fun": 80, "social": 80}
            day = "2026-12-29"
            nap = {
                "day": day, "agent_id": aid, "life": True, "intention": "Kestiriyorum.",
                "blocks": [
                    {"start_min": 0, "dur_min": 180, "intent": "hobi", "ai": "none",
                     "atoms": ["muzik"], "note": "Plak dinledim."},
                    {"start_min": 180, "dur_min": 40, "intent": "kestir", "ai": "none",
                     "atoms": ["kestir"], "note": "Kısa bir şekerleme."},
                ],
            }
            sched.agendas[aid] = nap
            sched._refresh = dict(day=day, until=240, agents=[aid])
            self.assertFalse(sched._refresh_due(aid, day, 195, nap, False))
            coffee = {
                "day": day, "agent_id": aid, "life": True, "intention": "Kahve içiyorum.",
                "blocks": [
                    {"start_min": 0, "dur_min": 180, "intent": "hobi", "ai": "none",
                     "atoms": ["muzik"], "note": "Plak dinledim."},
                    {"start_min": 180, "dur_min": 30, "intent": "kahve", "ai": "none",
                     "atoms": ["kahve"], "note": "Kahve."},
                    {"start_min": 210, "dur_min": 30, "intent": "hobi", "ai": "none",
                     "atoms": ["muzik"], "note": "Yine plak."},
                ],
            }
            sched.agendas[aid] = coffee
            seen = {}

            def capture(char, day, minute, brief, catalog, client):
                seen["brief"] = brief
                return None, {"reason": "hold"}

            with patch.object(lm, "decide", side_effect=capture):
                sched._maybe_life_decide(day, 195)
            self.assertEqual(seen["brief"]["balance"]["öncelik"], "farklı uğraş")
            self.assertIn("muzik", seen["brief"]["balance"]["tekrarlanan"])
            self.assertEqual(sched.today_agenda(aid), coffee)

    def test_restart_asks_life_mind_not_full_day_form(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Haldun"
                row["life_started"] = True
                row["claim_token"] = None
                sched.by_id[row["agent_id"]] = row
                ag = sched.world.get_agent(row["agent_id"], "Haldun", "")
                ag["alive"] = True
                ag["needs"] = {"hunger": 40, "energy": 100, "hygiene": 80, "bladder": 50, "fun": 80, "social": 80}
                sched._save_cast()
                sched.world.save()
                sched.tick_now(datetime(2026, 12, 29, 2, 55))
                self.assertGreaterEqual(client.calls, 1)
                self.assertTrue(any("enerji" in u.lower() or "Enerji" in u or "enerji" in u for u in client.users))
                agenda = sched.today_agenda(row["agent_id"])
                self.assertIsNotNone(agenda)
                intents = [b.get("intent") for b in agenda.get("blocks") or []]
                self.assertNotEqual(intents, ["sleep"])
                doing = sched.resolve_now_doing(row["agent_id"], 2 * 60 + 55)
                self.assertIsNotNone(doing)
                self.assertNotEqual(doing.get("intent"), "sleep")
        finally:
            rd.MIN_INTERVAL_S = old

    def test_existing_all_day_sleep_is_asked_and_can_wake(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Haldun"
                row["life_started"] = True
                row["claim_token"] = None
                sched.by_id[row["agent_id"]] = row
                ag = sched.world.get_agent(row["agent_id"], "Haldun", "")
                ag["alive"] = True
                ag["needs"] = {"hunger": 12, "energy": 100, "hygiene": 80, "bladder": 26, "fun": 80, "social": 80}
                sched._save_cast()
                sched.world.save()
                adir = root / "out" / "day" / "2026-12-29" / row["agent_id"]
                adir.mkdir(parents=True, exist_ok=True)
                (adir / "agenda.json").write_text(json.dumps({
                    "day": "2026-12-29",
                    "agent_id": row["agent_id"],
                    "blocks": [
                        {"start_min": 175, "dur_min": 1265, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                    ],
                }, ensure_ascii=False), encoding="utf-8")
                sched.tick_now(datetime(2026, 12, 29, 4, 25))
                self.assertGreaterEqual(client.calls, 1)
                agenda = sched.today_agenda(row["agent_id"])
                self.assertIsNotNone(agenda)
                intents = [b.get("intent") for b in agenda.get("blocks") or []]
                self.assertIn("uyanma", intents)
                doing = sched.resolve_now_doing(row["agent_id"], 4 * 60 + 25)
                self.assertIsNotNone(doing)
                self.assertNotEqual(doing.get("intent"), "sleep")
        finally:
            rd.MIN_INTERVAL_S = old

    def test_sleep_reason_is_journaled_while_still_asleep(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                client.keep_sleeping = True
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Refik"
                row["life_started"] = True
                row["claim_token"] = None
                sched.by_id[row["agent_id"]] = row
                ag = sched.world.get_agent(row["agent_id"], "Refik", "")
                ag["alive"] = True
                ag["needs"] = {"hunger": 8, "energy": 100, "hygiene": 80, "bladder": 40, "fun": 80, "social": 80}
                ag["health"] = 16
                sched._save_cast()
                sched.world.save()
                adir = root / "out" / "day" / "2026-12-29" / row["agent_id"]
                adir.mkdir(parents=True, exist_ok=True)
                (adir / "agenda.json").write_text(json.dumps({
                    "day": "2026-12-29",
                    "agent_id": row["agent_id"],
                    "life": True,
                    "blocks": [
                        {"start_min": 0, "dur_min": 1040, "intent": "sleep", "ai": "none",
                         "atoms": ["uyu"], "note": "Gece yarısı uyuyorum."},
                    ],
                }, ensure_ascii=False), encoding="utf-8")
                sched.tick_now(datetime(2026, 12, 29, 16, 20))
                agenda = sched.today_agenda(row["agent_id"])
                self.assertEqual((agenda or {}).get("blocks", [{}])[0].get("intent"), "sleep")
                texts = [e.get("text") for e in sched.social.get_agent(row["agent_id"]).get("episodes") or []]
                self.assertTrue(any("Sağlığım düşük" in str(t) for t in texts), texts)
        finally:
            rd.MIN_INTERVAL_S = old

    def test_failed_life_ask_retries_soon_not_after_ninety_minutes(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                client.fail_n = 2
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Haldun"
                row["life_started"] = True
                row["claim_token"] = None
                sched.by_id[row["agent_id"]] = row
                ag = sched.world.get_agent(row["agent_id"], "Haldun", "")
                ag["alive"] = True
                ag["needs"] = {"hunger": 12, "energy": 100, "hygiene": 80, "bladder": 26, "fun": 80, "social": 80}
                sched._save_cast()
                sched.world.save()
                adir = root / "out" / "day" / "2026-12-29" / row["agent_id"]
                adir.mkdir(parents=True, exist_ok=True)
                (adir / "agenda.json").write_text(json.dumps({
                    "day": "2026-12-29",
                    "agent_id": row["agent_id"],
                    "blocks": [
                        {"start_min": 175, "dur_min": 1265, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                    ],
                }, ensure_ascii=False), encoding="utf-8")
                sched.tick_now(datetime(2026, 12, 29, 16, 58))
                doing = sched.resolve_now_doing(row["agent_id"], 16 * 60 + 58)
                self.assertEqual(doing.get("intent"), "sleep")
                sched.tick_now(datetime(2026, 12, 29, 16, 59))
                doing = sched.resolve_now_doing(row["agent_id"], 16 * 60 + 59)
                self.assertEqual(doing.get("intent"), "sleep")
                sched.tick_now(datetime(2026, 12, 29, 17, 4))
                agenda = sched.today_agenda(row["agent_id"])
                intents = [b.get("intent") for b in (agenda or {}).get("blocks") or []]
                self.assertIn("uyanma", intents)
                doing = sched.resolve_now_doing(row["agent_id"], 17 * 60 + 4)
                self.assertNotEqual(doing.get("intent"), "sleep")
        finally:
            rd.MIN_INTERVAL_S = old

    def test_life_ask_sees_job_pet_rhythm_and_bonds(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                client = LifeClient()
                sched = ls.LiveScheduler(
                    data_root=root, offline=False, client=client, budget_limit=400,
                )
                row = sched.cast[0]
                row["name"] = "Haldun Fikret"
                row["life_started"] = True
                row["claim_token"] = None
                row["portrait"] = "Mahallede erken kalkar, işini evden yürütür."
                row["passions"] = ["muzik", "spor"]
                row["values_text"] = ["ölçülülüğü önemseyen"]
                sched.by_id[row["agent_id"]] = row
                peer = sched.cast[1]
                peer["name"] = "Refik Taner"
                peer["life_started"] = True
                peer["claim_token"] = None
                sched.by_id[peer["agent_id"]] = peer
                ag = sched.world.get_agent(row["agent_id"], "Haldun Fikret", "")
                ag["alive"] = True
                ag["age"] = 22
                ag["life_stage"] = "genç_yetişkin"
                ag["needs"] = {"hunger": 40, "energy": 100, "hygiene": 80, "bladder": 50, "fun": 80, "social": 80}
                ag["career"] = {
                    "status": "employed",
                    "title": "Bellek Ayıklama Uzmanı",
                    "employer": "Mnemosyne Veri Arıtma",
                    "shift": "gündüz",
                    "skill_name": "Veri Arıtma",
                    "description": "Eski disklerdeki silinmiş anıları ayıklar.",
                    "field": "Dijital Hafıza Yönetimi",
                    "tier": 1,
                    "tier_names": ["Çırak", "Ayıklayıcı", "Uzman", "Kıdemli", "Üstat"],
                }
                ag["pet"] = {
                    "name": "Mırnav",
                    "species": "balık",
                    "alive": True,
                    "hunger": 80,
                    "affection": 70,
                    "neglect_days": 0,
                    "adopted_day": "2026-12-01",
                }
                ag["passions"] = ["muzik", "spor"]
                ag["life_goal"] = {
                    "status": "active",
                    "title": "Zihinsel Sükunet ve Denge",
                    "why": "Stresin zihnimi yormasını engellemek istiyorum.",
                    "measure": "health",
                    "progress": 0.85,
                }
                sched.social.set_bond_note(row["agent_id"], peer["agent_id"], "puzzle konuşuyorlar")
                sched._save_cast()
                sched.world.save()
                sched.tick_now(datetime(2026, 12, 29, 2, 55))
                asked = "\n".join(client.users)
                self.assertIn("Bellek Ayıklama Uzmanı", asked)
                self.assertIn("gündüz", asked)
                self.assertIn("Mırnav", asked)
                self.assertIn("Zihinsel Sükunet ve Denge", asked)
                self.assertIn("Mahallede erken kalkar", asked)
                self.assertIn("spor", asked)
                self.assertIn("puzzle konuşuyorlar", asked)
                self.assertNotIn("[not:", asked)
        finally:
            rd.MIN_INTERVAL_S = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
