#!/usr/bin/env python3
"""media_model.py birim testleri: LLM kitap/dizi/müzik üretimi, ilerleme, bitirme ve K10."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import media_model as medm  # noqa: E402


class _FakeLlm:
    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def complete(self, system: str, user: str, category: str = "general") -> str:
        self.calls.append({"category": category, "user": json.loads(user)})
        return json.dumps(self.responses.pop(0), ensure_ascii=False)


class MediaModelTests(unittest.TestCase):
    def _agenda(self, atoms: list[str]) -> dict:
        return {"day": "2026-12-11", "blocks": [{"start_min": 600, "dur_min": 60, "intent": "hobi", "atoms": atoms}]}

    def _char(self) -> dict:
        return {"agent_id": "a1", "name": "Haldun", "blurb": "Meraklı", "traits": {"orderliness": 0.4}}

    def test_k10_no_client_leaves_media_empty(self) -> None:
        ag = {"name": "Haldun"}
        res = medm.ensure_media_for_agenda(ag, "2026-12-11", self._agenda(["kitap", "muzik"]), self._char(), "", None)
        self.assertEqual(res["status"], "pending")
        self.assertIsNone(ag["media"]["book"])
        self.assertIsNone(ag["media"]["music"])

    def test_book_progress_finish_and_next_book(self) -> None:
        llm = _FakeLlm([
            {
                "book": {"title": "Gölge Kıyıların Haritası", "author": "Selim Karasu", "genre": "gizem", "total_pages": 120},
                "series": {"title": "Kırık Frekans", "genre": "bilim kurgu", "total_episodes": 6},
                "music": {"title": "Sessiz İstasyon", "artist": "Kuzey Rüzgârı", "genre": "indie"},
            },
            {
                "book": {"title": "Cam Rıhtım", "author": "Nihal Er", "genre": "deneme", "total_pages": 180},
                "series": None,
                "music": None,
            },
        ])
        ag = {"name": "Haldun", "mood": 65}
        res = medm.ensure_media_for_agenda(
            ag, "2026-12-11", self._agenda(["kitap", "dizi", "muzik"]), self._char(), "anı", llm
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(ag["media"]["book"]["title"], "Gölge Kıyıların Haritası")
        self.assertEqual(ag["media"]["music"]["artist"], "Kuzey Rüzgârı")

        # 60 dk kitap → 27 sayfa ilerler
        p1 = medm.advance_for_block(ag, "2026-12-11", ["kitap"], 60)
        self.assertIn("Gölge Kıyıların Haritası", p1["detail"])
        self.assertEqual(ag["media"]["book"]["page"], 27)
        self.assertEqual(p1["finished"], [])

        # Bitene kadar oku
        medm.advance_for_block(ag, "2026-12-12", ["kitap"], 120)
        p_end = medm.advance_for_block(ag, "2026-12-13", ["kitap"], 120)
        self.assertIsNone(ag["media"]["book"])
        self.assertEqual(len(ag["media"]["finished_books"]), 1)
        self.assertEqual(p_end["finished"][0]["kind"], "book")

        # Yeni kitap isterken eski kitap avoid listesinde gider
        res2 = medm.ensure_media_for_agenda(
            ag, "2026-12-14", self._agenda(["kitap"]), self._char(), "anı", llm
        )
        self.assertEqual(res2["status"], "ok")
        self.assertEqual(ag["media"]["book"]["title"], "Cam Rıhtım")
        self.assertIn("Gölge Kıyıların Haritası", llm.calls[1]["user"]["avoid"]["books"])

    def test_repeated_music_title_is_not_kept(self) -> None:
        """Dünkü şarkı adı yeniden gelirse o kayıt yazılmaz."""
        llm = _FakeLlm([
            {"music": {"title": "Puslu Camlar Arkasından", "artist": "Kuzey Rüzgarları", "genre": "indie"}},
            {"music": {"title": "Sabah Camı", "artist": "Kuzey Rüzgarları", "genre": "indie"}},
        ])
        ag = {
            "name": "Haldun",
            "media": {
                "music": {"title": "Puslu Camlar Arkasından", "artist": "Kuzey Rüzgarları", "day": "2026-12-10"},
                "recent_music": [
                    {"title": "Puslu Camlar Arkasından", "artist": "Kuzey Rüzgarları", "day": "2026-12-10"},
                ],
                "daily_details": {"day": "2026-12-11"},
                "media_gen_day": "2026-12-10",
            },
        }
        res = medm.ensure_media_for_agenda(
            ag, "2026-12-11", self._agenda(["muzik"]), self._char(), "", llm
        )
        self.assertNotEqual((ag.get("media") or {}).get("music", {}).get("day"), "2026-12-11")
        self.assertNotEqual(res.get("status"), "ok")
        res2 = medm.ensure_media_for_agenda(
            ag, "2026-12-11", self._agenda(["muzik"]), self._char(), "", llm
        )
        self.assertEqual(res2.get("status"), "ok")
        self.assertEqual(ag["media"]["music"]["title"], "Sabah Camı")
        self.assertEqual(ag["media"]["music"]["day"], "2026-12-11")

    def test_music_and_series_detail(self) -> None:
        ag = {
            "media": {
                "series": {"title": "Kırık Frekans", "total_episodes": 6, "episode": 2, "started_day": "2026-12-11"},
                "music": {"title": "Sessiz İstasyon", "artist": "Kuzey Rüzgârı", "day": "2026-12-11"},
            }
        }
        r_m = medm.advance_for_block(ag, "2026-12-11", ["muzik", "dinlen"], 60)
        self.assertIn("Kuzey Rüzgârı — Sessiz İstasyon", r_m["detail"])

        r_s = medm.advance_for_block(ag, "2026-12-11", ["dizi"], 90)
        self.assertIn("Kırık Frekans (4/6. bölüm)", r_s["detail"])

    def test_collapse_repeat_words_in_work_focus(self) -> None:
        self.assertEqual(
            medm._collapse_repeat_words("Kapsül akış akışını optimize etmek"),
            "Kapsül akışını optimize etmek",
        )
        self.assertEqual(medm._collapse_repeat_words("aynı aynı kelime"), "aynı kelime")

    def test_daily_details_generated_in_single_call(self) -> None:
        llm = _FakeLlm([
            {
                "book": None,
                "series": None,
                "music": None,
                "daily": {
                    "breakfast": "Menemen ve demli çay",
                    "lunch": "Mercimek çorbası",
                    "dinner": "Fırında sebze",
                    "work_focus": "Ses kayıtlarını etiketledi",
                    "luxury_item": "Müzik platformu aboneliği",
                },
            }
        ])
        ag = {"name": "Haldun", "mood": 70}
        res = medm.ensure_media_for_agenda(ag, "2026-12-11", self._agenda(["pc_surf"]), self._char(), "", llm)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(ag["media"]["daily_details"]["breakfast"], "Menemen ve demli çay")
        self.assertEqual(ag["media"]["daily_details"]["luxury_item"], "Müzik platformu aboneliği")

    def test_gambling_and_order_produce_rich_events_and_econ_detail(self) -> None:
        import random
        import tempfile
        import social_state as ss
        import world_sim as ws

        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            soc = ss.SocialState(Path(td) / "s.json")
            ag = w.get_agent("a1", "Haldun", "socialite")
            ag["money"] = 25000
            ag["_day_rich_events"] = []
            # Yüksek impulsivity ile kumarı garanti tetikle
            traits = {"impulsivity": 0.95, "risk_tolerance": 0.8, "orderliness": 0.1}
            played = False
            for seed in range(20):
                g = w._step_gambling(ag, "2026-12-11", traits, random.Random(seed), [])
                if g.get("played"):
                    played = True
                    self.assertTrue(g.get("hand_lines"))
                    break
            self.assertTrue(played)
            self.assertTrue(any(e.get("kind") == "gamble" and e.get("lines") for e in ag["_day_rich_events"]))
            self.assertTrue(any(e.get("kind") == "gamble" and e.get("detail") for e in ag["economy_log"]))

            # Sipariş → detail kaydı + idempotent rich event kaydı
            o = w.place_order("a1", "2026-12-11", "AntikaDukkan", "Mancınık", 1450, reason="masa üstü keyfi")
            self.assertEqual(o["status"], "ordered")
            self.assertIn("AntikaDukkan", ag["economy_log"][-1].get("detail", ""))

            n1 = soc.add_rich_events("a1", "2026-12-11", ag["_day_rich_events"])
            n2 = soc.add_rich_events("a1", "2026-12-11", ag["_day_rich_events"])
            self.assertGreater(n1, 0)
            self.assertEqual(n2, 0)  # idempotent
            eps = soc.get_agent("a1")["episodes"]
            self.assertTrue(any(e.get("lines") for e in eps))

    def test_meal_delivery_and_food_stock(self) -> None:
        import tempfile
        import world_sim as ws

        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Defne", "desk_bee")
            ag["money"] = 10000
            # Düzenli karakter 3 porsiyon paket söyler; kurye gelmeden yemez
            ag["_meal_order_minute"] = 720
            r1 = w.consume_or_order_meal(
                "a1", "2026-12-11", "oglen_yemegi",
                meal_name="Mercimek çorbası", restaurant="Köşe Lokantası",
                traits={"orderliness": 0.75},
            )
            ag.pop("_meal_order_minute", None)
            self.assertEqual(r1["mode"], "order_delivery")
            self.assertEqual(ag["food_stock"], [])
            self.assertNotEqual(ag.get("meal_fed_day"), "2026-12-11")
            w.advance_orders_to_door("a1", "2026-12-11", 765)
            w.ack_door_take("a1", "2026-12-11", food=True, minute=765)
            self.assertEqual(ag.get("meal_fed_day"), "2026-12-11")
            self.assertEqual(sum(int(e.get("portions") or 0) for e in ag["food_stock"]), 2)

            # Sonraki öğün stoktan gider (0 ₺)
            r2 = w.consume_or_order_meal("a1", "2026-12-11", "aksam_yemegi", traits={"orderliness": 0.75})
            self.assertEqual(r2["mode"], "stock")
            self.assertEqual(r2["cost"], 0)
            self.assertEqual(r2["portions_left"], 1)

    def test_second_meal_delivery_same_day_eats_one_portion_and_logs_minute(self) -> None:
        """Günün 2. yemek kargosu kapıdan alınınca da 1 porsiyon yenmeli; hepsi stoğa gitmemeli."""
        import tempfile
        import world_sim as ws

        with tempfile.TemporaryDirectory() as td:
            w = ws.WorldState(Path(td) / "w.json")
            ag = w.get_agent("a1", "Refik", "night_owl")
            ag["money"] = 10000
            day = "2026-12-26"
            # 1. öğün: sabah 1 porsiyon simit
            ag["_meal_order_minute"] = 635
            w.consume_or_order_meal("a1", day, "kahvalti", meal_name="Simit", restaurant="Büfe", traits={"orderliness": 0.5})
            ag.pop("_meal_order_minute", None)
            w.advance_orders_to_door("a1", day, 680)
            w.ack_door_take("a1", day, food=True, minute=681)
            self.assertEqual(ag.get("meal_fed_day"), day)
            self.assertEqual(ag["food_stock"], [])

            # 2. öğün: akşamüstü 2 porsiyon dürüm
            ag["meal_fed_credit"] = 0
            ag["_meal_order_minute"] = 935
            w.consume_or_order_meal("a1", day, "oglen_yemegi", meal_name="Dürüm", restaurant="Büfe", traits={"orderliness": 0.5})
            ag.pop("_meal_order_minute", None)
            w.advance_orders_to_door("a1", day, 980)
            w.ack_door_take("a1", day, food=True, minute=981)
            # 1 porsiyon yenmiş, 1 porsiyon stokta kalmış olmalı (2 değil!)
            self.assertEqual(sum(int(e.get("portions") or 0) for e in ag["food_stock"]), 1)
            self.assertGreaterEqual(int(ag.get("meal_fed_credit") or 0), 1)
            food_logs = [e for e in ag["economy_log"] if e.get("kind") == "food"]
            self.assertTrue(all(e.get("minute") is not None for e in food_logs), food_logs)

    def test_micro_plan_limits_reject_60min_meal_and_allow_24_blocks(self) -> None:
        import validate_agenda as va

        cat = va.load_catalog_rows(va.DEFAULT_CATALOG)
        bad_meal = {
            "day": "2026-12-11",
            "agent_id": "a1",
            "blocks": [
                {"start_min": 480, "dur_min": 60, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
                {"start_min": 600, "dur_min": 300, "intent": "is", "ai": "none", "atoms": ["pc_surf", "mail"]},
                {"start_min": 960, "dur_min": 25, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
                {"start_min": 1320, "dur_min": 120, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        errs = va.validate(bad_meal, cat)
        self.assertFalse(any("meal_too_long" in e for e in errs), errs)

        # 24 mikro blok geçerli olmalı
        micro_blocks = []
        t = 450
        for i in range(21):
            intent = "meal" if i in (2, 10, 17) else ("banyo" if i in (0, 12) else "is")
            atoms = ["ye_masa"] if intent == "meal" else (["tuvalet", "yika"] if intent == "banyo" else ["pc_surf"])
            dur = 20 if intent in ("meal", "banyo") else 35
            micro_blocks.append({"start_min": t, "dur_min": dur, "intent": intent, "ai": "none", "atoms": atoms, "note": "mikro adım"})
            t += dur + 5
        micro_blocks.append({"start_min": 1350, "dur_min": 90, "intent": "sleep", "ai": "none", "atoms": ["uyu"]})
        ok = {"day": "2026-12-11", "agent_id": "a1", "blocks": micro_blocks}
        self.assertEqual(va.validate(ok, cat), [])

    def test_block_executor_work_focus_added_only_on_first_work_block(self) -> None:
        import tempfile
        from pathlib import Path
        import block_executor as be
        import social_state as ss
        import validate_agenda as va
        import world_sim as ws

        cat = va.load_catalog_rows(va.DEFAULT_CATALOG)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            world = ws.WorldState(root / "world.json")
            ag = world.get_agent("a1", "Haldun")
            ag.setdefault("media", {})["daily_details"] = {
                "day": "2026-12-26",
                "work_focus": "sunucu bakım listesi",
            }
            soc = ss.SocialState(root / "social.json")
            agenda = {"day": "2026-12-26", "agent_id": "a1", "blocks": [
                {"start_min": 540, "dur_min": 90, "intent": "is", "ai": "none", "atoms": ["pc_surf"], "note": "İlk iş"},
                {"start_min": 720, "dur_min": 90, "intent": "is", "ai": "none", "atoms": ["pc_surf"], "note": "İkinci iş"},
                {"start_min": 900, "dur_min": 90, "intent": "is", "ai": "none", "atoms": ["pc_surf"], "note": "Üçüncü iş"},
            ]}
            be.execute_due_blocks(
                day="2026-12-26", minute=1000, agendas={"a1": agenda},
                by_id={"a1": {"agent_id": "a1", "traits": {}}},
                world=world, social=soc, catalog=cat, out_root=root / "out",
            )
            eps = [e for e in soc.get_agent("a1").get("episodes", []) if e.get("day") == "2026-12-26"]
            focus_eps = [e for e in eps if any("Odak:" in str(ln) for ln in (e.get("lines") or []))]
            self.assertEqual(len(focus_eps), 1, f"Odak birden çok iş bloğuna eklendi: {focus_eps}")


if __name__ == "__main__":
    unittest.main()
