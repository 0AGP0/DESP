#!/usr/bin/env python3
"""Doğum LLM + K10: zar kişilik yok."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DIR))

import birth_model as birth  # noqa: E402
import personality as pers  # noqa: E402
import world_sim as ws  # noqa: E402



VALID = {
    "portrait": "Sakin, geç yatan, işini kendi temposunda yürüten biri.",
    "values_text": ["ölçülülüğü önemser", "özgürlüğüne düşkün"],
    "passions": ["gece yürüyüşü", "eski plaklar"],
    "age": 29,
    "sleep_need_min": 430,
    "axes": {
        "orderliness": 0.42,
        "sociability": 0.38,
        "impulsivity": 0.51,
        "risk_tolerance": 0.33,
        "spending_drive": 0.40,
        "work_drive": 0.61,
        "resilience": 0.57,
        "chronotype": 0.78,
    },
}


class _OkClient:
    def complete(self, system, user, category="general"):
        import json
        return json.dumps(VALID, ensure_ascii=False)


class _BadClient:
    def complete(self, system, user, category="general"):
        return "not-json"


class BirthParseTests(unittest.TestCase):
    def test_parse_valid_birth(self) -> None:
        got = birth.parse_birth(VALID, rebirth=False)
        self.assertIsNotNone(got)
        assert got is not None
        self.assertEqual(got["portrait"], VALID["portrait"])
        self.assertEqual(got["age"], 29)
        self.assertEqual(got["sleep_need_min"], 430)
        self.assertEqual(set(got["axes"]), set(pers.LIFE_AXIS_KEYS))
        self.assertEqual(got["passions"], ["gece yürüyüşü", "eski plaklar"])

    def test_clamp_age_and_sleep(self) -> None:
        raw = dict(VALID)
        raw["age"] = 90
        raw["sleep_need_min"] = 100
        got = birth.parse_birth(raw, rebirth=False)
        self.assertIsNotNone(got)
        assert got is not None
        self.assertEqual(got["age"], 44)
        self.assertEqual(got["sleep_need_min"], 390)

    def test_rebirth_age_band(self) -> None:
        raw = dict(VALID)
        raw["age"] = 40
        got = birth.parse_birth(raw, rebirth=True)
        self.assertIsNotNone(got)
        assert got is not None
        self.assertEqual(got["age"], 26)

    def test_reject_missing_portrait(self) -> None:
        raw = dict(VALID)
        raw["portrait"] = ""
        self.assertIsNone(birth.parse_birth(raw, rebirth=False))

    def test_generate_birth_ok(self) -> None:
        got = birth.generate_birth(_OkClient(), name="Ayşe", agent_id="desp-cast-01")
        self.assertEqual(got["status"], "born")
        self.assertEqual(got["person"]["portrait"], VALID["portrait"])

    def test_generate_birth_no_client_pending(self) -> None:
        got = birth.generate_birth(None, name="Ayşe", agent_id="desp-cast-01")
        self.assertEqual(got["status"], "pending")
        self.assertNotIn("person", got)

    def test_generate_birth_bad_json_pending(self) -> None:
        got = birth.generate_birth(_BadClient(), name="Ayşe", agent_id="desp-cast-01")
        self.assertEqual(got["status"], "pending")

    def test_born_character_without_llm_is_pending_not_dice(self) -> None:
        char = ws.born_character("desp-cast-01", "claim|x", "Ayşe")
        self.assertEqual(char.get("birth_status"), "pending")
        self.assertFalse(char.get("portrait"))
        self.assertNotEqual(char.get("archetype"), "balanced")

    def test_born_character_with_injected_birth(self) -> None:
        char = ws.born_character("desp-cast-01", "claim|x", "Ayşe", birth=VALID)
        self.assertEqual(char.get("birth_status"), "born")
        self.assertEqual(char["portrait"], VALID["portrait"])
        self.assertEqual(char["age"], 29)
        self.assertEqual(char["passions"], VALID["passions"])


class ClaimBirthTests(unittest.TestCase):
    def test_claim_without_llm_stays_pending(self) -> None:
        import tempfile
        from pathlib import Path
        hub = Path(__file__).resolve().parents[2] / "hub"
        sys.path.insert(0, str(hub))
        import live_scheduler as ls

        with tempfile.TemporaryDirectory() as tmp:
            s = ls.LiveScheduler(data_root=Path(tmp), offline=True, budget_limit=400)
            tok = s.cast[0]["claim_token"]
            err, out = s.claim(tok, "Ayşe")
            self.assertEqual(err, "identity_pending")
            self.assertEqual(out["status"], "pending_identity")
            self.assertFalse(s.cast[0].get("life_started"))
            self.assertEqual(s.cast[0].get("name"), "Ayşe")
            self.assertEqual(s.world.data.get("agents") or {}, {})

    def test_claim_with_llm_starts_life(self) -> None:
        import tempfile
        from pathlib import Path
        hub = Path(__file__).resolve().parents[2] / "hub"
        sys.path.insert(0, str(hub))
        import live_scheduler as ls
        from birth_fixture import BirthClient

        with tempfile.TemporaryDirectory() as tmp:
            s = ls.LiveScheduler(
                data_root=Path(tmp), offline=True, budget_limit=400, client=BirthClient()
            )
            tok = s.cast[0]["claim_token"]
            err, out = s.claim(tok, "Ayşe")
            self.assertIsNone(err)
            self.assertEqual(out["status"], "active")
            self.assertTrue(s.cast[0]["life_started"])
            self.assertEqual(s.cast[0]["portrait"], VALID["portrait"])
            ag = s.world.get_agent(s.cast[0]["agent_id"])
            self.assertEqual(ag["age"], 29)
            self.assertEqual(ag["passions"], VALID["passions"])
            self.assertEqual(pers.life_axes(s.cast[0]["axes"])["impulsivity"], VALID["axes"]["impulsivity"])
            pack = pers.llm_personality_of(s.cast[0])
            self.assertEqual(pack.get("portrait"), VALID["portrait"])
            drifted = pers.life_axes(s.cast[0]["traits"])["impulsivity"]
            self.assertNotAlmostEqual(drifted, VALID["axes"]["impulsivity"], places=2)
            self.assertAlmostEqual(
                ls.formula_axes(s.cast[0])["impulsivity"], VALID["axes"]["impulsivity"], places=3
            )
            pers.ensure_values(s.cast[0])
            self.assertFalse(s.cast[0].get("values"))

    def test_pending_birth_retries_when_llm_returns(self) -> None:
        import tempfile
        from pathlib import Path
        hub = Path(__file__).resolve().parents[2] / "hub"
        sys.path.insert(0, str(hub))
        import live_scheduler as ls
        from birth_fixture import BirthClient
        from datetime import datetime

        with tempfile.TemporaryDirectory() as tmp:
            s = ls.LiveScheduler(data_root=Path(tmp), offline=True, budget_limit=400)
            tok = s.cast[0]["claim_token"]
            err, out = s.claim(tok, "Ayşe")
            self.assertEqual(err, "identity_pending")
            s.client = BirthClient()
            s.tick_now(datetime(2026, 12, 28, 10, 0))
            s.tick_now(datetime(2026, 12, 28, 10, 10))
            self.assertTrue(s.cast[0].get("life_started"))
            self.assertEqual(s.cast[0].get("portrait"), VALID["portrait"])


class PortraitPromptTests(unittest.TestCase):
    def test_session_and_shop_prompts_include_portrait(self) -> None:
        import json
        import tempfile
        from pathlib import Path
        import session_writer as sw
        import validate_agenda as va

        catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
        character = {
            "agent_id": "a1",
            "name": "Ayşe",
            "traits": {},
            "axes": VALID["axes"],
            "portrait": VALID["portrait"],
            "values_text": VALID["values_text"],
            "passions": VALID["passions"],
            "values": {},
        }
        prompt = sw.build_prompt(
            "surf",
            character,
            "2026-12-28",
            {"intent": "surf", "atoms": ["pc_surf"], "start_min": 600, "dur_min": 30},
            "",
            None,
            catalog,
            [],
        )
        self.assertIn(VALID["portrait"], prompt)

        captured: list[str] = []

        class Cap:
            def complete(self, system, user, category="general"):
                captured.append(user)
                return "{}"

        with tempfile.TemporaryDirectory() as tmp:
            w = ws.WorldState(Path(tmp) / "world.json")
            ag = w.get_agent("a1", "Ayşe", "")
            ag["money"] = 20000
            ag["debt"] = 0
            ag["rent_overdue_days"] = 0
            w.generate_ai_order("a1", "2026-12-28", character, "", Cap())
        self.assertTrue(captured)
        self.assertIn(VALID["portrait"], captured[0])
        blob = json.loads(captured[0])
        self.assertEqual(blob["me"]["personality"]["portrait"], VALID["portrait"])


class CopiedInterestTrimTests(unittest.TestCase):
    def test_street_photo_stays_with_keepers_only(self) -> None:
        import tempfile
        from pathlib import Path

        photo = "Sokak fotoğrafçılığı"
        cast = [
            {"agent_id": "desp-cast-01", "name": "Şeyhmus", "life_started": True,
             "passions": ["Mekanik saat tamiri", photo, "Analog ses sistemleri"],
             "axes": dict(VALID["axes"]), "age": 34},
            {"agent_id": "desp-cast-02", "name": "Tralala", "life_started": True,
             "passions": [photo, "Salsa dansı", "Sokak lezzetleri keşfi"],
             "axes": dict(VALID["axes"]), "age": 28},
            {"agent_id": "desp-cast-03", "name": "Neo", "life_started": True,
             "passions": [photo, "Siber güvenlik", "Botanik bahçesi bakımı"],
             "axes": dict(VALID["axes"]), "age": 27},
            {"agent_id": "desp-cast-04", "name": "Zekai Şahin", "life_started": True,
             "passions": [photo, "Antika harita restorasyonu", "Fermente sos yapımı"],
             "axes": dict(VALID["axes"]), "age": 36},
            {"agent_id": "desp-cast-08", "name": "Efronya", "life_started": True,
             "passions": ["Vitray cam boyama", "Botanik eskizleri", "Demleme çay çeşitleri"],
             "axes": dict(VALID["axes"]), "age": 30},
            {"agent_id": "desp-cast-09", "name": "Ramiz Birazeski", "life_started": True,
             "passions": [photo, "Gece yürüyüşleri", "Mutfak eşyası modifiyesi"],
             "axes": dict(VALID["axes"]), "age": 31},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            world = ws.WorldState(Path(tmp) / "world.json")
            for row in cast:
                ag = world.get_agent(row["agent_id"], row["name"], "")
                ag["passions"] = list(row["passions"])
                ag["passion_sat"] = {p: 55.0 for p in row["passions"]}
                ag["money"] = 1200
                ag["axes"] = dict(row["axes"])
            changed = birth.trim_copied_street_photo(cast, world)
            self.assertTrue(changed)
            by_name = {row["name"]: row for row in cast}
            self.assertIn(photo, by_name["Tralala"]["passions"])
            self.assertIn(photo, by_name["Ramiz Birazeski"]["passions"])
            self.assertNotIn(photo, by_name["Şeyhmus"]["passions"])
            self.assertEqual(by_name["Şeyhmus"]["passions"], ["Mekanik saat tamiri", "Analog ses sistemleri"])
            self.assertNotIn(photo, by_name["Neo"]["passions"])
            self.assertNotIn(photo, by_name["Zekai Şahin"]["passions"])
            self.assertEqual(by_name["Efronya"]["passions"][0], "Vitray cam boyama")
            for row in cast:
                ag = world.get_agent(row["agent_id"])
                self.assertEqual(ag["passions"], row["passions"])
                self.assertEqual(ag["money"], 1200)
                self.assertEqual(ag["axes"], VALID["axes"])
                self.assertEqual(row["age"], {"Şeyhmus": 34, "Tralala": 28, "Neo": 27,
                                              "Zekai Şahin": 36, "Efronya": 30,
                                              "Ramiz Birazeski": 31}[row["name"]])
                self.assertNotIn(photo, ag["passion_sat"] if photo not in row["passions"] else [])
            self.assertFalse(birth.trim_copied_street_photo(cast, world))


if __name__ == "__main__":
    unittest.main(verbosity=2)
