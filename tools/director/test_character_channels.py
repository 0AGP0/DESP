"""Faz 1 karakter kanalları: kişilik → ihtiyaç hızı, katalog traits_boost, kişisel tutkular.

Ar-Ge (2026-12) önerisinin ilk fazı. Kapsam: nötr kişilikte eski davranış korunur; sosyal/eğlence/
hijyen düşüşü özelliğe göre yönlenir; traits_boost yalnız kazancı ölçekler; tutku doygunluğu
karşılanınca artar, uyanıkken yapılmazsa azalır; eski kayıtlar tutkuyu kayıpsız kazanır.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import personality as pers  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

DAY = "2026-12-07"
CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)
NEEDS = {"hunger": 70, "energy": 70, "hygiene": 80, "fun": 80, "social": 70, "bladder": 80}


def _block(intent: str, atoms: list[str], start: int, dur: int) -> dict:
    return {"intent": intent, "atoms": atoms, "start_min": start, "dur_min": dur}


class ChannelMathTests(unittest.TestCase):
    def test_neutral_traits_give_unit_multipliers(self) -> None:
        self.assertEqual(set(pers.need_decay_multipliers(None).values()), {1.0})
        neutral = {k: 0.5 for k in pers.TRAIT_KEYS}
        self.assertEqual(set(pers.need_decay_multipliers(neutral).values()), {1.0})

    def test_multipliers_stay_in_band_and_point_the_right_way(self) -> None:
        sociable = pers.need_decay_multipliers({"sociability": 1.0, "impulsivity": 1.0, "orderliness": 1.0})
        introvert = pers.need_decay_multipliers({"sociability": 0.0, "impulsivity": 0.0, "orderliness": 0.0})
        for m in (sociable, introvert):
            for v in m.values():
                self.assertTrue(0.7 <= v <= 1.3, v)
        self.assertGreater(sociable["social"], 1.0)   # sosyal insan sosyal ihtiyacı hızlı tüketir
        self.assertGreater(introvert["social"], 0.0)
        self.assertLess(introvert["social"], 1.0)
        self.assertGreater(sociable["fun"], 1.0)      # dürtüsel → sıkılma hızlı
        self.assertLess(sociable["hygiene"], 1.0)     # düzenli → temizlik daha uzun korunur
        self.assertGreater(introvert["hygiene"], 1.0)

    def test_atom_boost_factor_band(self) -> None:
        self.assertEqual(pers.atom_boost_factor([], {"resilience": 1.0}), 1.0)
        self.assertEqual(pers.atom_boost_factor(["resilience"], {"resilience": 0.5}), 1.0)
        self.assertEqual(pers.atom_boost_factor(["sociability"], {"sociability": 1.0}), 1.2)
        self.assertEqual(pers.atom_boost_factor(["sociability"], {"sociability": 0.0}), 0.8)
        self.assertEqual(pers.atom_boost_factor(["uydurma"], {"sociability": 1.0}), 1.0)

    def test_passions_are_not_derived_from_slot_id(self) -> None:
        self.assertFalse(hasattr(pers, "derive_passions") and pers.derive_passions("desp-cast-01"))

    def test_free_passion_binds_to_catalog_atoms(self) -> None:
        bound = pers.bind_passion("eski plaklar", CATALOG)
        self.assertTrue(set(bound) & {"muzik", "yatakta_muzik"})
        self.assertEqual(pers.bind_passion("uzay madenciliği", CATALOG), [])

    def test_passions_met_by_block_atoms(self) -> None:
        met = pers.passions_met_by(["yatakta_oku"], passions=["eski kitaplar", "uzay madenciliği"], catalog=CATALOG)
        self.assertEqual(met, ["eski kitaplar"])
        self.assertEqual(pers.passions_met_by(["pc_surf", "ders"], passions=["eski kitaplar"], catalog=CATALOG), [])


class StepMinuteChannelTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = ws.WorldState(Path(tmp.name) / "world.json")

    def _agent(self, aid: str, passions: list[str] | None = None, sat: float = 60.0, **needs: int) -> None:
        ag = self.w.get_agent(aid, aid.upper(), "socialite")
        ag["needs"] = {**NEEDS, **needs}
        ag["passions"] = list(passions if passions is not None else ["muzik", "spor"])
        ag["passion_sat"] = {p: float(sat) for p in ag["passions"]}

    def test_neutral_or_missing_channels_keep_old_rates(self) -> None:
        self._agent("n1")
        self._agent("n2")
        self.w.step_minute_needs("n1", 600, None, 60)
        self.w.step_minute_needs("n2", 600, None, 60, traits={k: 0.5 for k in pers.TRAIT_KEYS}, catalog=CATALOG)
        self.assertEqual(self.w.get_agent("n1")["needs"], self.w.get_agent("n2")["needs"])

    def test_sociable_agent_loses_social_faster_than_introvert(self) -> None:
        self._agent("soc")
        self._agent("int")
        self.w.step_minute_needs("soc", 600, None, 240, traits={"sociability": 0.95})
        self.w.step_minute_needs("int", 600, None, 240, traits={"sociability": 0.05})
        self.assertLess(self.w.get_agent("soc")["needs"]["social"], self.w.get_agent("int")["needs"]["social"])

    def test_orderly_agent_keeps_hygiene_longer(self) -> None:
        self._agent("tidy", hygiene=80)
        self._agent("messy", hygiene=80)
        self.w.step_minute_needs("tidy", 600, None, 240, traits={"orderliness": 0.95})
        self.w.step_minute_needs("messy", 600, None, 240, traits={"orderliness": 0.05})
        self.assertGreater(self.w.get_agent("tidy")["needs"]["hygiene"],
                           self.w.get_agent("messy")["needs"]["hygiene"])

    def test_trait_boost_scales_gain_of_matching_atom_only(self) -> None:
        block = [_block("dinlenme", ["dinlen"], 600, 60)]
        agenda = {"blocks": block}
        self._agent("hi", passions=[], fun=40)
        self._agent("lo", passions=[], fun=40)
        self._agent("neu", passions=[], fun=40)
        # Tam blok içi dilim (piecewise: önceki boşluğu karıştırma)
        self.w.integrate_needs("hi", DAY, 600, 630, agenda, traits={"resilience": 0.95}, catalog=CATALOG)
        self.w.integrate_needs("lo", DAY, 600, 630, agenda, traits={"resilience": 0.05}, catalog=CATALOG)
        self.w.integrate_needs("neu", DAY, 600, 630, agenda, traits={"resilience": 0.95}, catalog=None)
        hi = self.w.get_agent("hi")["needs"]["fun"]
        lo = self.w.get_agent("lo")["needs"]["fun"]
        neu = self.w.get_agent("neu")["needs"]["fun"]
        self.assertGreater(hi, lo)
        self.assertEqual(neu, 40 + int(0.35 * 30))  # katalog verilmezse kazanç ölçeklenmez

    def test_met_passion_raises_saturation_and_idle_lowers_it(self) -> None:
        self._agent("p1", passions=["muzik", "spor"], sat=60.0)
        agenda = {"blocks": [_block("dinlenme", ["muzik"], 600, 60)]}
        self.w.integrate_needs("p1", DAY, 600, 630, agenda, traits={}, catalog=CATALOG)
        sat = self.w.get_agent("p1")["passion_sat"]
        self.assertGreater(sat["muzik"], 60.0)
        self.assertLess(sat["spor"], 60.0)

    def test_passion_does_not_decay_while_asleep(self) -> None:
        self._agent("sl", passions=["muzik"], sat=60.0)
        # Sabit 450/1380 saat kuralı yok: uyku ajanda sleep bloğu veya _continuity_win ile tanımlanır.
        self.w.get_agent("sl")["_continuity_win"] = {"bedtime": 1380, "wake": 450}
        self.w.step_minute_needs("sl", 200, None, 60)  # gece penceresi → uyku
        self.assertEqual(self.w.get_agent("sl")["passion_sat"]["muzik"], 60.0)

    def test_sleep_only_energy_rises(self) -> None:
        """Uyurken tokluk/mesane/temizlik/sosyal artmaz; enerji toparlanır."""
        self._agent("zz", hunger=70, energy=40, hygiene=70, fun=70, social=70, bladder=70)
        agenda = {"blocks": [_block("sleep", ["uyu"], 1100, 300)]}
        before = dict(self.w.get_agent("zz")["needs"])
        self.w.step_minute_needs("zz", 1120, agenda, 60)
        after = self.w.get_agent("zz")["needs"]
        self.assertGreater(after["energy"], before["energy"])
        self.assertLess(after["hunger"], before["hunger"])
        self.assertLess(after["bladder"], before["bladder"])
        self.assertLessEqual(after["hygiene"], before["hygiene"])
        self.assertLessEqual(after["fun"], before["fun"])
        self.assertLessEqual(after["social"], before["social"])

    def test_leisure_catalog_fun_atoms_raise_fun(self) -> None:
        """Canlı ihtiyaç katalog Fun atomunu ve leisure niyetini boşta bırakmaz."""
        cases = (
            ("leisure", ["cizim"]),
            ("leisure", ["sudoku"]),
            ("leisure", ["pencere"]),
            ("egzersiz", ["egzersiz"]),
        )
        for intent, atoms in cases:
            aid = "fun_" + atoms[0]
            self._agent(aid, passions=[], fun=50, energy=50)
            agenda = {"blocks": [_block(intent, atoms, 600, 30)]}
            self.w.integrate_needs(
                aid, DAY, 600, 630, agenda, traits={}, catalog=CATALOG,
            )
            needs = self.w.get_agent(aid)["needs"]
            self.assertGreater(needs["fun"], 50, f"{intent} {atoms} fun={needs['fun']}")
            # Uyanık her etkinlik biraz enerji götürür.
            self.assertLess(
                needs["energy"], 50, f"{intent} {atoms} energy={needs['energy']}",
            )

    def test_leisure_pc_surf_is_not_work_drain(self) -> None:
        """Boş zaman pc_surf iş gibi enerji yakmaz; iş niyeti yakar."""
        self._agent("surf", passions=[], energy=70, fun=50)
        self._agent("job", passions=[], energy=70, fun=50)
        surf = {"blocks": [_block("surf", ["pc_surf"], 900, 30)]}
        job = {"blocks": [_block("is", ["pc_surf"], 900, 30)]}
        self.w.integrate_needs("surf", DAY, 900, 930, surf, traits={}, catalog=CATALOG)
        self.w.integrate_needs("job", DAY, 900, 930, job, traits={}, catalog=CATALOG)
        self.assertGreater(self.w.get_agent("surf")["needs"]["fun"], 50)
        self.assertLess(self.w.get_agent("job")["needs"]["energy"], 70)
        self.assertGreater(
            self.w.get_agent("surf")["needs"]["energy"],
            self.w.get_agent("job")["needs"]["energy"],
        )

    def test_skip_agenda_needs_no_midnight_dump(self) -> None:
        """Canlı hub: step_day dünkü öğün bonusunu ihtiyaçlara basmasın (uyurken ▲)."""
        aid = "mid"
        self._agent(aid, hunger=60, energy=50, hygiene=60, fun=60, social=60, bladder=50)
        agenda = {
            "blocks": [
                _block("meal", ["ye_masa"], 525, 25),
                _block("meal", ["ye_masa"], 710, 25),
                _block("meal", ["ye_masa"], 1010, 30),
                _block("hijyen", ["tuvalet"], 770, 15),
                _block("sosyal", ["tel_chat"], 985, 25),
                _block("sleep", ["uyu"], 1100, 340),
            ]
        }
        traits = {k: 0.5 for k in pers.TRAIT_KEYS}
        snap = dict(self.w.get_agent(aid)["needs"])
        self.w.step_day(
            aid, "2026-12-15",
            traits=traits,
            agenda=agenda,
            social_contacts_today=2,
            catalog=CATALOG,
            skip_sleep=True,
            skip_agenda_needs=True,
        )
        after = self.w.get_agent(aid)["needs"]
        for k in ("hunger", "hygiene", "fun", "social", "bladder"):
            self.assertEqual(after[k], snap[k], k)
        # Sayacı yine işler
        self.assertEqual(self.w.get_agent(aid)["days_without_social"], 0)

    def test_starved_passion_speeds_up_fun_decay(self) -> None:
        self._agent("ok", passions=["muzik"], sat=60.0, fun=80)
        self._agent("starved", passions=["muzik"], sat=10.0, fun=80)
        # Gündüz dilimi (gece penceresine taşma yok)
        self.w.integrate_needs("ok", DAY, 500, 740, None)
        self.w.integrate_needs("starved", DAY, 500, 740, None)
        self.assertLess(self.w.get_agent("starved")["needs"]["fun"], self.w.get_agent("ok")["needs"]["fun"])

    def test_block_boost_factor_empty_without_catalog_or_atoms(self) -> None:
        self.assertEqual(ws.WorldState._block_boost_factor(["dinlen"], None, {"resilience": 1.0}), 1.0)
        self.assertEqual(ws.WorldState._block_boost_factor([], CATALOG, {"resilience": 1.0}), 1.0)
        self.assertEqual(ws.WorldState._block_boost_factor(["teslimat"], CATALOG, {"spending_drive": 1.0}), 1.2)


class SchemaAndGuidanceTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = ws.WorldState(Path(tmp.name) / "world.json")

    def test_old_agent_record_gains_passions_without_loss(self) -> None:
        self.w.data["agents"]["old1"] = {"agent_id": "old1", "alive": True, "name": "Eski", "needs": dict(NEEDS)}
        ag = self.w.get_agent("old1")
        self.assertEqual(ag["passions"], [])
        self.assertEqual(ag["passion_sat"], {})
        self.assertEqual(ag["name"], "Eski")
        self.assertEqual(ag["needs"]["hunger"], NEEDS["hunger"])

    def test_guidance_names_passions_and_flags_starved_ones(self) -> None:
        g = pers.daily_plan_guidance({}, {"passions": ["eski plaklar", "spor"], "passion_sat": {"eski plaklar": 12, "spor": 80}}, DAY)
        notes = " | ".join(g["notes"])
        self.assertIn("Kişisel tutkuları: eski plaklar, spor.", notes)
        self.assertIn("Tutkusu uzun süredir karşılanmadı (eski plaklar)", notes)
        self.assertNotIn("(spor)", notes)

    def test_guidance_silent_without_passions(self) -> None:
        g = pers.daily_plan_guidance({}, {"money": 12000}, DAY)
        self.assertFalse(any("tutku" in n.lower() for n in g["notes"]))

    def test_walk_passion_binds_disari_and_short_stem_does_not_overmatch(self) -> None:
        walk = pers.bind_passion("gece yürüyüşü", CATALOG)
        self.assertIn("disari", walk)
        self.assertNotIn("pencere", walk)
        school = pers.bind_passion("okul sonrası", CATALOG)
        self.assertNotIn("kitap", school)
        self.assertNotIn("yatakta_oku", school)

    def test_snapshot_for_director_exposes_passions(self) -> None:
        ag = self.w.get_agent("snap1", "Snap", "socialite")
        ag["passions"] = ["eski plaklar"]
        ag["passion_sat"] = {"eski plaklar": 60.0}
        snap = self.w.snapshot_for_director("snap1", {}, DAY)
        self.assertEqual(snap["passions"], ["eski plaklar"])
        self.assertEqual(set(snap["passion_sat"]), {"eski plaklar"})


if __name__ == "__main__":
    unittest.main()
