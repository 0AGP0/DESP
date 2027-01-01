#!/usr/bin/env python3
"""IPIP-NEO 30 facet SSOT: saklama, migrate, life_axes, GARP çip sınırı, bağlantı."""
from __future__ import annotations

import unittest

import personality as pers


class IpipStorageTests(unittest.TestCase):
    def test_trait_keys_are_30_facets_plus_chronotype(self):
        self.assertEqual(len(pers.FACET_KEYS), 30)
        self.assertEqual(len(pers.TRAIT_KEYS), 31)
        self.assertIn("chronotype", pers.TRAIT_KEYS)
        self.assertIn("gregariousness", pers.TRAIT_KEYS)
        self.assertIn("immoderation", pers.TRAIT_KEYS)

    def test_generate_writes_full_facet_bag(self):
        p = pers.generate_personality("ipip-seed-a")
        self.assertEqual(set(p["traits"]), set(pers.TRAIT_KEYS))
        self.assertEqual(pers.generate_personality("ipip-seed-a"), p)
        self.assertNotEqual(
            pers.generate_personality("ipip-seed-a")["traits"],
            pers.generate_personality("ipip-seed-b")["traits"],
        )

    def test_migrate_legacy_eight_to_facets_and_life_axes_roundtrip(self):
        legacy = {
            "orderliness": 0.85,
            "sociability": 0.30,
            "impulsivity": 0.20,
            "risk_tolerance": 0.25,
            "spending_drive": 0.28,
            "work_drive": 0.88,
            "resilience": 0.72,
            "chronotype": 0.35,
        }
        facets = pers.normalize_traits(legacy)
        self.assertEqual(set(facets), set(pers.TRAIT_KEYS))
        self.assertNotIn("spending_drive", facets)  # life axis, saklanmaz
        axes = pers.life_axes(facets)
        self.assertAlmostEqual(axes["orderliness"], 0.85, places=2)
        self.assertAlmostEqual(axes["sociability"], 0.30, places=2)
        # impulsivity+spending → N5 ortalama; blend sonrası yakın
        self.assertAlmostEqual(axes["impulsivity"], 0.232, places=2)
        self.assertAlmostEqual(axes["spending_drive"], 0.217, places=2)
        self.assertAlmostEqual(axes["work_drive"], 0.88, places=2)
        self.assertAlmostEqual(axes["resilience"], 0.72, places=2)
        self.assertAlmostEqual(axes["chronotype"], 0.35, places=2)

    def test_migrate_old6_lazy_social(self):
        facets = pers.normalize_traits({"lazy": 0.2, "social": 0.8, "spender": 0.6, "risk": 0.4, "chronotype": 0.7})
        axes = pers.life_axes(facets)
        self.assertGreater(axes["orderliness"], 0.7)
        self.assertGreater(axes["sociability"], 0.7)
        self.assertAlmostEqual(axes["chronotype"], 0.7, places=2)

    def test_ensure_traits_writeback_replaces_eight(self):
        row = {"traits": {"sociability": 0.9, "orderliness": 0.4, "chronotype": 0.5}}
        out = pers.ensure_traits(row)
        self.assertEqual(set(row["traits"]), set(pers.TRAIT_KEYS))
        self.assertEqual(out, row["traits"])
        self.assertAlmostEqual(pers.life_axes(row["traits"])["sociability"], 0.9, places=2)

    def test_partial_impulsivity_override_reaches_life_axis(self):
        axes = pers.life_axes({"impulsivity": 0.9})
        self.assertAlmostEqual(axes["impulsivity"], 0.9, places=2)
        # spending = blend(immoderation, -orderliness); nötr düzen → yüksek ama birebir değil
        self.assertGreaterEqual(axes["spending_drive"], 0.75)

    def test_partial_spending_override_without_impulsivity(self):
        axes = pers.life_axes({"spending_drive": 0.85})
        self.assertGreaterEqual(axes["spending_drive"], 0.75)
        self.assertLessEqual(axes["spending_drive"], 0.90)


class IpipDescribeTests(unittest.TestCase):
    def test_neutral_silent(self):
        neutral = {k: 0.5 for k in pers.TRAIT_KEYS}
        self.assertEqual(pers.describe_traits(neutral), ["dengeli ve orta halli"])

    def test_chip_cap(self):
        extreme = {k: 0.95 for k in pers.TRAIT_KEYS}
        chips = pers.describe_traits(extreme)
        self.assertLessEqual(len(chips), pers.MAX_DESC_CHIPS)
        self.assertGreater(len(chips), 0)

    def test_spectrum_not_thirty_bars(self):
        extreme = {k: 0.9 for k in pers.TRAIT_KEYS}
        rows = pers.identity_spectrum(extreme)
        self.assertLessEqual(len(rows), pers.MAX_SPECTRUM_ROWS)
        self.assertTrue(all(r.get("strong") for r in rows))

    def test_llm_personality_has_chips_and_punch_no_floats(self):
        bag = pers.llm_personality({"chronotype": 0.9, "sociability": 0.2})
        self.assertIn("descriptors", bag)
        self.assertIn("punch_line", bag)
        self.assertIsInstance(bag["descriptors"], list)
        self.assertTrue(str(bag["punch_line"]).endswith(".") or bag["punch_line"])
        self.assertNotIn("traits", bag)
        self.assertNotIn("blurb", bag)


class IpipPromptHygieneTests(unittest.TestCase):
    def test_director_prompt_no_raw_traits_or_blurb(self):
        import json
        import run_director as rd
        import validate_agenda as va
        catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
        char = {
            "agent_id": "a1",
            "name": "Ada",
            "blurb": "BU BLURB PROMPT'A GIRMEMELI",
            "traits": pers.generate_personality("prompt-hygiene")["traits"],
        }
        prompt = json.loads(rd.build_user_prompt(char, "2026-12-15", dict(rd.DEFAULT_WORLD), "", catalog, []))
        ch = prompt["character"]
        self.assertNotIn("traits", ch)
        self.assertNotIn("blurb", ch)
        self.assertNotIn("personality_descriptors", ch)
        self.assertIn("personality", ch)
        self.assertIn("descriptors", ch["personality"])
        self.assertIn("punch_line", ch["personality"])
        self.assertNotIn("BU BLURB", json.dumps(prompt, ensure_ascii=False))
        g = prompt.get("world", {}).get("guidance") or {}
        self.assertNotIn("descriptors", g)

    def test_session_prompt_personality_packet(self):
        import json
        import session_writer as sw
        import validate_agenda as va
        catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
        block = {"start_min": 600, "dur_min": 60, "intent": "surf", "ai": "surf", "atoms": ["pc_surf"]}
        char = {"agent_id": "a1", "name": "Ada", "blurb": "GIZLI", "traits": {"chronotype": 0.8}}
        payload = json.loads(sw.build_prompt("surf", char, "2026-12-15", block, "", None, catalog, []))
        self.assertNotIn("traits", payload["character"])
        self.assertNotIn("blurb", payload["character"])
        self.assertIn("descriptors", payload["character"]["personality"])

    def test_born_blurb_is_punch_line(self):
        import world_sim as ws
        from birth_fixture import VALID_BIRTH
        c = ws.born_character("desp-cast-99", "birth-blurb-seed", "TestAd", birth=VALID_BIRTH)
        self.assertEqual(c["portrait"], VALID_BIRTH["portrait"])
        self.assertTrue(c["blurb"])
        self.assertEqual(set(c["axes"]), set(pers.LIFE_AXIS_KEYS))

    def test_portrait_identity_shows_eight_axes_not_blank_facets(self):
        from birth_fixture import VALID_BIRTH
        ident = pers.identity_for_api(
            VALID_BIRTH["axes"],
            VALID_BIRTH["passions"],
            portrait=VALID_BIRTH["portrait"],
            values_text=VALID_BIRTH["values_text"],
        )
        keys = [row["key"] for row in ident["identity_spectrum"]]
        self.assertEqual(keys, list(pers.LIFE_AXIS_KEYS))
        self.assertTrue(all(row["key"] in pers.LIFE_AXIS_KEYS for row in ident["identity_spectrum"]))
        blank = {"anxiety", "imagination", "trust", "altruism", "intellect"}
        self.assertFalse(blank.intersection(keys))
        self.assertEqual(ident["portrait"], VALID_BIRTH["portrait"])
        by_key = {row["key"]: row["v"] for row in ident["identity_spectrum"]}
        self.assertAlmostEqual(by_key["chronotype"], VALID_BIRTH["axes"]["chronotype"])
        self.assertAlmostEqual(by_key["work_drive"], VALID_BIRTH["axes"]["work_drive"])


class IpipValuesAndSoftTests(unittest.TestCase):
    def test_new_birth_does_not_dice_fill_closed_values(self):
        row = {
            "agent_id": "born-1",
            "values": {},
            "values_text": ["ölçülülüğü önemser"],
            "portrait": "Sakin biri.",
        }
        pers.ensure_values(row)
        self.assertFalse(row.get("values"))
        other = dict(row)
        other["agent_id"] = "born-2"
        pers.ensure_values(other)
        self.assertEqual(row.get("values") or {}, other.get("values") or {})

    def test_values_ensure_and_chips(self):
        row = {"agent_id": "v1", "traits": {}}
        pers.ensure_traits(row)
        vals = pers.ensure_values(row)
        self.assertEqual(set(row["values"]), set(pers.VALUE_KEYS))
        self.assertEqual(vals, row["values"])
        extreme = {k: 0.5 for k in pers.VALUE_KEYS}
        extreme["temperance"] = 0.9
        chips = pers.describe_values(extreme)
        self.assertTrue(any("ölçülü" in c for c in chips))
        self.assertLessEqual(len(chips), pers.MAX_VALUE_CHIPS)

    def test_value_conflict_on_gamble_loss(self):
        vals = {k: 0.5 for k in pers.VALUE_KEYS}
        vals["temperance"] = 0.9
        vals["security"] = 0.8
        thoughts = pers.value_conflict_thoughts(vals, "gamble_loss")
        self.assertGreaterEqual(len(thoughts), 2)
        self.assertTrue(all(t[2] < 0 for t in thoughts))

    def test_value_thoughts_hit_world_after_gamble(self):
        import tempfile
        from pathlib import Path
        import world_sim as ws
        tmp = tempfile.TemporaryDirectory()
        w = ws.WorldState(Path(tmp.name) / "w.json")
        aid = "val-g1"
        ag = w.get_agent(aid, "Val", "balanced")
        ag["values"] = {k: 0.5 for k in pers.VALUE_KEYS}
        ag["values"]["temperance"] = 0.95
        w._apply_value_event(ag, "gamble_loss")
        ids = [t["id"] for t in ag.get("thoughts", [])]
        self.assertTrue(any(i.startswith("val_gamble_loss") for i in ids))
        tmp.cleanup()

    def test_soft_life_guidance_note(self):
        soft = pers.daily_plan_guidance(
            {k: 0.5 for k in pers.TRAIT_KEYS},
            {
                "money": 40000, "debt": 0, "rent_amount": 5000, "rent_overdue_days": 0,
                "mood": 80, "depression": 0, "illness": 0,
            },
            "2026-12-15",
        )
        hard = pers.daily_plan_guidance(
            {k: 0.5 for k in pers.TRAIT_KEYS},
            {
                "money": 100, "debt": 5000, "rent_amount": 5000, "rent_overdue_days": 3,
                "mood": 30, "depression": 60, "illness": 40,
            },
            "2026-12-15",
        )
        self.assertTrue(any("konfor kopyası" in n or "rahat" in n for n in soft["notes"]))
        self.assertFalse(any("konfor kopyası" in n for n in hard["notes"]))
        self.assertFalse(any("sürtünme" in n for n in soft["notes"]))

    def test_llm_personality_includes_value_chips_when_extreme(self):
        vals = {k: 0.5 for k in pers.VALUE_KEYS}
        vals["kindness"] = 0.9
        bag = pers.llm_personality({k: 0.5 for k in pers.TRAIT_KEYS}, vals)
        self.assertIn("value_chips", bag)
        self.assertTrue(any("iyilik" in c or "önemseyen" in c for c in bag["value_chips"]))


class IpipLifeWiredTests(unittest.TestCase):
    def test_need_decay_uses_life_axes(self):
        high_social = pers.normalize_traits({"sociability": 1.0})
        low_social = pers.normalize_traits({"sociability": 0.0})
        hi = pers.need_decay_multipliers(high_social)
        lo = pers.need_decay_multipliers(low_social)
        self.assertGreater(hi["social"], lo["social"])
        self.assertAlmostEqual(hi["social"], 1.3, places=2)
        self.assertAlmostEqual(lo["social"], 0.7, places=2)

    def test_atom_boost_accepts_life_axis_names(self):
        traits = pers.normalize_traits({"spending_drive": 1.0})
        fac = pers.atom_boost_factor(["spending_drive"], traits)
        self.assertGreaterEqual(fac, 1.15)
        self.assertLessEqual(fac, 1.2)
        self.assertEqual(pers.atom_boost_factor(["not_a_trait"], traits), 1.0)

    def test_guidance_spend_weight_tracks_immoderation(self):
        high = pers.daily_plan_guidance({"impulsivity": 1.0}, {"money": 12000}, "2026-12-01")
        low = pers.daily_plan_guidance({"impulsivity": 0.0}, {"money": 12000}, "2026-12-01")
        self.assertGreater(high["weights"]["spend"], low["weights"]["spend"])

    def test_dm_tone_adjust_and_hint_wired(self):
        raw = {k: 0.5 for k in pers.TRAIT_KEYS}
        raw["cooperation"] = 0.9
        raw["anger"] = 0.2
        self.assertEqual(pers.adjust_dm_tone("hurt", raw), "cold")
        raw2 = {k: 0.5 for k in pers.TRAIT_KEYS}
        raw2["cooperation"] = 0.2
        raw2["anger"] = 0.85
        self.assertEqual(pers.adjust_dm_tone("warm", raw2), "neutral")
        self.assertEqual(pers.adjust_dm_tone("cold", raw2), "hurt")
        reserved = {k: 0.5 for k in pers.TRAIT_KEYS}
        reserved["friendliness"] = 0.15
        reserved["gregariousness"] = 0.15
        reserved["cooperation"] = 0.3
        self.assertEqual(pers.adjust_dm_tone("warm", reserved), "neutral")
        hint = pers.dm_tone_hint(raw)
        self.assertIn("uzlaşma", hint)

    def test_dm_tone_hint_uses_friendliness_when_a_n_m_are_neutral(self):
        reserved = {k: 0.5 for k in pers.TRAIT_KEYS}
        reserved["friendliness"] = 0.15
        reserved["gregariousness"] = 0.2
        hint = pers.dm_tone_hint(reserved)
        self.assertTrue(hint, "nötr A/Ö/Ahlak'ta mesafeli kişilik ipucu boş kalmamalı")
        warm = {k: 0.5 for k in pers.TRAIT_KEYS}
        warm["friendliness"] = 0.9
        warm["gregariousness"] = 0.85
        self.assertTrue(pers.dm_tone_hint(warm))

    def test_cast_fixture_is_facet_bag(self):
        import json
        from pathlib import Path
        cast = json.loads((Path(__file__).resolve().parents[2] / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))
        for ag in cast["agents"]:
            self.assertEqual(set(ag["traits"]), set(pers.TRAIT_KEYS), ag["agent_id"])
            axes = pers.life_axes(ag["traits"])
            for k in pers.LIFE_AXIS_KEYS:
                self.assertGreaterEqual(axes[k], 0.0)
                self.assertLessEqual(axes[k], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
