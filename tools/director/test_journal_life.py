#!/usr/bin/env python3
"""Günlük SSOT: yaşam olayı kuyruğa yazılır, episode'a boşaltılır; ekonomi defteri günlük üretmez."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "hub"))

import live_scheduler as ls  # noqa: E402
import social_state as ss  # noqa: E402
import world_sim as ws  # noqa: E402


class JournalLifeEventTests(unittest.TestCase):
    def test_deferred_luxury_stays_in_queue_until_flush(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["money"] = 20000
            ag["_impulse_spend_pending"] = True
            ag["collapse_day"] = None
            traits = {"spending_drive": 0.9, "impulsivity": 0.2, "risk_tolerance": 0.2, "orderliness": 0.8}
            out = w.apply_deferred_impulse_spend("a1", "2026-12-17", traits=traits)
            self.assertGreater(int(out.get("lux") or 0), 0)
            self.assertNotIn("rich_events", out)
            rich = w.take_rich_events("a1")
            self.assertTrue(any(e.get("ref") == "luxury:2026-12-17" for e in rich))
            self.assertFalse(ag.get("_day_rich_events"))

    def test_step_day_keeps_unflushed_queue(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            w._push_rich(ag, "bakim", "Gece tuvalete kalktı", ref="bladder_night_toilet:2026-12-16", minute=120)
            res = w.step_day("a1", "2026-12-17", avg_needs=80, skip_sleep=True)
            refs = {e.get("ref") for e in (res.get("rich_events") or [])}
            self.assertIn("bladder_night_toilet:2026-12-16", refs)

    def test_boot_flushes_queue_not_economy_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            w = ws.WorldState(root / "world.json")
            ag = w.get_agent("desp-cast-01", "Haldun", "socialite")
            ag["money"] = 10483
            ag["economy_log"] = [
                {"day": "2026-12-17", "kind": "pet_adopt", "amount": -1000,
                 "note": "evcil hayvan sahiplendi: Mırnav (balık)"},
            ]
            ag["_day_rich_events"] = [{
                "kind": "luxury",
                "title": "Küçük harcama / abonelik (−546 ₺)",
                "minute": 0,
                "ref": "luxury:2026-12-17",
                "lines": ["Abonelik ve küçük günlük harcamalar"],
            }]
            w.save()
            ss.SocialState(root / "social.json").save()
            (root / "cast.json").write_text(
                '{"version":1,"agents":[{"agent_id":"desp-cast-01","name":"Haldun","archetype":"socialite",'
                '"life_started":true,"claim_status":"claimed"}]}',
                encoding="utf-8",
            )
            (root / "scheduler_state.json").write_text(
                '{"version":1,"current_day":"2026-12-17","current_minute":1}',
                encoding="utf-8",
            )
            sched = ls.LiveScheduler(data_root=root, offline=True, budget_limit=40)
            eps = sched.social.get_agent("desp-cast-01").get("episodes") or []
            refs = {e.get("ref") for e in eps if e.get("day") == "2026-12-17"}
            self.assertIn("luxury:2026-12-17", refs)
            self.assertNotIn("pet_adopt:2026-12-17", refs)
            leftover = sched.world.get_agent("desp-cast-01").get("_day_rich_events")
            self.assertFalse(leftover)

    def test_pet_death_writes_one_journal_event(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            w.adopt_pet("a1", "2026-12-01", "balık", name="Mırnav")
            w.take_rich_events("a1")
            events: list[str] = []
            w._kill_pet(ag, "2026-12-10", ag["pet"], "neglect", events)
            self.assertNotIn("pet_died", events)
            rich = w.take_rich_events("a1")
            died = [e for e in rich if str(e.get("ref") or "").startswith("pet_died")]
            self.assertEqual(len(died), 1)
            self.assertIn("Mırnav", died[0]["title"])

    def test_leisure_surf_written_early_still_gets_step_lines(self) -> None:
        """Sabah yazılan gezinme satırı blok saatinde adımları kaybetmesin."""
        import block_executor as be
        import validate_agenda as va

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            w = ws.WorldState(root / "w.json")
            social = ss.SocialState(root / "social.json")
            aid = "a1"
            day = "2026-12-17"
            w.get_agent(aid, "Haldun", "socialite")
            bid = f"{day}:{aid}:600"
            social.add_episode(
                aid, day, 600, "surf", "Forumlara baktı",
                room="Salon", channel="pc", block_id=bid, ref=f"surf:{bid}",
            )
            adir = root / day / aid
            adir.mkdir(parents=True)
            (adir / "session_0600.json").write_text(
                json.dumps({
                    "hud_line": "Forumlara baktı",
                    "surf_lines": ["eski ilanlara baktı", "yorum bıraktı"],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
            be.execute_due_blocks(
                day=day,
                minute=660,
                agendas={aid: {"blocks": [{
                    "start_min": 600, "dur_min": 60, "intent": "leisure",
                    "ai": "surf", "atoms": ["pc_surf"], "block_id": bid,
                }]}},
                by_id={aid: {"agent_id": aid, "traits": {}}},
                world=w,
                social=social,
                catalog=catalog,
                out_root=root,
            )
            surf = next(e for e in social.get_agent(aid)["episodes"] if e.get("kind") == "surf")
            self.assertIn("eski ilanlara baktı", surf.get("lines") or [])
            self.assertIn("yorum bıraktı", surf.get("lines") or [])

    def test_meal_journal_waits_for_courier(self) -> None:
        """Kurye yoldayken günlük 'yedi' demesin."""
        import block_executor as be
        import validate_agenda as va

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            w = ws.WorldState(root / "w.json")
            social = ss.SocialState(root / "social.json")
            aid = "a1"
            day = "2026-12-17"
            ag = w.get_agent(aid, "Haldun", "socialite")
            ag["money"] = 20000
            ag["food_stock"] = []
            catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
            be.execute_due_blocks(
                day=day,
                minute=480,
                agendas={aid: {"blocks": [{
                    "start_min": 480, "dur_min": 30, "intent": "meal",
                    "ai": "none", "atoms": ["ye_masa"],
                    "note": "Simit tabağını masada yiyor",
                }]}},
                by_id={aid: {"agent_id": aid, "traits": {"orderliness": 0.1}}},
                world=w,
                social=social,
                catalog=catalog,
                out_root=root,
            )
            meal = next(e for e in social.get_agent(aid)["episodes"] if e.get("kind") == "yemek")
            self.assertNotIn("yiyor", meal.get("text") or "")
            self.assertTrue(any("Kurye yolda" in (ln or "") for ln in (meal.get("lines") or [])))
            self.assertNotEqual(ag.get("meal_fed_day"), day)

    def test_stock_meal_title_names_the_food_eaten(self) -> None:
        """Stoktan yerken başlık menü notu değil, gerçekten yenen yemek olsun."""
        import block_executor as be
        import validate_agenda as va

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            w = ws.WorldState(root / "w.json")
            social = ss.SocialState(root / "social.json")
            aid = "a1"
            day = "2026-12-24"
            ag = w.get_agent(aid, "Haldun", "socialite")
            ag["food_stock"] = [{
                "id": "f-prev",
                "item": "Akşam paketi",
                "restaurant": "Köşe Lokantası",
                "portions": 1,
            }]
            catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
            be.execute_due_blocks(
                day=day,
                minute=480,
                agendas={aid: {"blocks": [{
                    "start_min": 480, "dur_min": 30, "intent": "kahvalti",
                    "ai": "none", "atoms": ["ye_masa"],
                    "note": "Simit tabağını masada yiyor",
                }]}},
                by_id={aid: {"agent_id": aid, "traits": {}}},
                world=w,
                social=social,
                catalog=catalog,
                out_root=root,
            )
            meal = next(e for e in social.get_agent(aid)["episodes"] if e.get("kind") == "yemek")
            self.assertIn("Akşam paketi", meal.get("text") or "")
            self.assertNotIn("Simit", meal.get("text") or "")

    def test_matching_meal_note_is_not_replaced_by_stock_template(self) -> None:
        """Yenen yemek notla uyuyorsa özgün öğün cümlesi şablona ezilmez."""
        import block_executor as be
        import validate_agenda as va

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            w = ws.WorldState(root / "w.json")
            social = ss.SocialState(root / "social.json")
            aid = "a1"
            day = "2026-12-24"
            ag = w.get_agent(aid, "Haldun", "socialite")
            ag["food_stock"] = [{
                "id": "f-soup",
                "item": "Mercimek çorbası",
                "restaurant": "Köşe Lokantası",
                "portions": 1,
            }]
            catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
            note = "Mercimek çorbasını masada içiyor"
            be.execute_due_blocks(
                day=day,
                minute=480,
                agendas={aid: {"blocks": [{
                    "start_min": 480, "dur_min": 30, "intent": "kahvalti",
                    "ai": "none", "atoms": ["ye_masa"],
                    "note": note,
                }]}},
                by_id={aid: {"agent_id": aid, "traits": {}}},
                world=w,
                social=social,
                catalog=catalog,
                out_root=root,
            )
            meal = next(e for e in social.get_agent(aid)["episodes"] if e.get("kind") == "yemek")
            self.assertEqual(meal.get("text"), note)
            self.assertTrue(any("Mercimek çorbası" in str(ln) for ln in (meal.get("lines") or [])))

    def test_catchup_journal_keeps_block_minute(self) -> None:
        """Hub geriden gelince sabah bloğu öğlen dakikasına yığılmasın."""
        import block_executor as be
        import validate_agenda as va

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            w = ws.WorldState(root / "w.json")
            social = ss.SocialState(root / "social.json")
            aid = "a1"
            day = "2026-12-17"
            w.get_agent(aid, "Haldun", "socialite")
            catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
            be.execute_due_blocks(
                day=day,
                minute=700,
                agendas={aid: {"blocks": [
                    {
                        "start_min": 480, "dur_min": 30, "intent": "kahvalti",
                        "ai": "none", "atoms": ["ye_masa"],
                        "note": "Kahvaltıya oturdu",
                    },
                    {
                        "start_min": 600, "dur_min": 90, "intent": "is",
                        "ai": "none", "atoms": ["pc_is"],
                        "note": "Masada çalışmaya oturdu",
                    },
                ]}},
                by_id={aid: {"agent_id": aid, "traits": {"orderliness": 0.1}}},
                world=w,
                social=social,
                catalog=catalog,
                out_root=root,
            )
            eps = social.get_agent(aid)["episodes"]
            breakfast = next(e for e in eps if e.get("kind") == "yemek")
            work = next(e for e in eps if e.get("kind") == "is")
            self.assertEqual(int(breakfast.get("minute") or 0), 480)
            self.assertEqual(int(work.get("minute") or 0), 600)

    def test_diary_and_tidying_are_not_fun(self) -> None:
        """Günlük yazmak düşünce, sehpa silmek bakım; ikisi de eğlence değil."""
        import block_executor as be
        import validate_agenda as va

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            w = ws.WorldState(root / "w.json")
            social = ss.SocialState(root / "social.json")
            aid = "a1"
            day = "2026-12-17"
            w.get_agent(aid, "Haldun", "socialite")
            catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
            be.execute_due_blocks(
                day=day,
                minute=1200,
                agendas={aid: {"blocks": [
                    {
                        "start_min": 1100, "dur_min": 20, "intent": "leisure",
                        "ai": "none", "atoms": ["gunluk"],
                        "note": "Günün hislerini ve düşüncelerini günlüğüne not ediyor",
                    },
                    {
                        "start_min": 1140, "dur_min": 15, "intent": "leisure",
                        "ai": "none", "atoms": ["sehpa_sil"],
                        "note": "Ekrandan başını kaldırıp gözlerini dinlendiriyor ve sehpayı siliyor",
                    },
                ]}},
                by_id={aid: {"agent_id": aid, "traits": {}}},
                world=w,
                social=social,
                catalog=catalog,
                out_root=root,
            )
            eps = social.get_agent(aid)["episodes"]
            diary = next(e for e in eps if "günlüğüne" in (e.get("text") or ""))
            tidy = next(e for e in eps if "sehpayı" in (e.get("text") or ""))
            self.assertEqual(diary.get("kind"), "thought")
            self.assertEqual(tidy.get("kind"), "bakim")
            self.assertNotEqual(diary.get("kind"), "fun")
            self.assertNotEqual(tidy.get("kind"), "fun")


class FeedJournalCaptionTests(unittest.TestCase):
    def test_share_episode_keeps_full_caption(self) -> None:
        src = (HERE / "feed_social.py").read_text(encoding="utf-8")
        self.assertNotIn('post["caption"][:80]', src)
        self.assertIn("Paylaştı:", src)


if __name__ == "__main__":
    unittest.main()
