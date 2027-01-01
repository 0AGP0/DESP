#!/usr/bin/env python3
"""Yaşanan gün kalitesi: brief okuyan kişi. Gemini yok. CountClient kanıt değil."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import calendar_model as calm  # noqa: E402
import life_mind as lm  # noqa: E402
import live_scheduler as ls  # noqa: E402
import media_model as medm  # noqa: E402
import memory_summarizer as ms_sum  # noqa: E402
import ownership as own  # noqa: E402
import run_director as rd  # noqa: E402
import sleep_model as slm  # noqa: E402
import world_sim as ws  # noqa: E402
from birth_fixture import VALID_BIRTH, birth_for_agent  # noqa: E402


class JustifiedClient:
    """Saat, uyku ve bedene bakarak kısa parça yazar."""

    model = "scripted"

    def __init__(self) -> None:
        self.calls = 0
        self.budget = None
        self.atom_by_name = {
            "Ayse": "kitap",
            "Deniz": "muzik",
            "Emre": "dizi",
            "Selin": "cizim",
            "Mert": "pc_surf",
            "Elif": "gunluk",
            "Can": "hikaye_yaz",
        }

    def complete(self, system: str, user: str, category: str = "general") -> str:
        if self.budget is not None:
            self.budget.consume_or_raise(category or "general")
        self.calls += 1
        if category == "birth":
            try:
                payload = json.loads(user)
            except (TypeError, ValueError):
                payload = {}
            return json.dumps(birth_for_agent(payload.get("agent_id")), ensure_ascii=False)
        if system == calm.NEWS_SYSTEM:
            return json.dumps({
                "headline": "Mahallede sakin gün",
                "body": "Hava açık, sokaklar sakindi.",
                "axes": {"mood": 0, "rest": 0.0},
            }, ensure_ascii=False)
        if system == ws.WorldState.MEMORIAL_SYSTEM:
            return json.dumps({"epitaph": "Sessizce ayrıldı."}, ensure_ascii=False)
        if system == lm.SYSTEM_PROMPT or category == "director" or "Yakın saatleri yaz" in system:
            payload = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
            return json.dumps(self._stretch(payload), ensure_ascii=False)
        if system == medm.MEDIA_SYSTEM or category == "media":
            payload = json.loads(user)
            name = str(((payload.get("character") or {}).get("name") or "kisi")).strip() or "kisi"
            day = str(payload.get("day") or "gun")
            req = payload.get("requested") or {}
            out = {"book": None, "series": None, "music": None, "daily": None}
            if req.get("book"):
                out["book"] = {"title": f"{name} Kiyi Defteri", "author": f"{name} Yazar", "genre": "anlati", "total_pages": 180}
            if req.get("series"):
                out["series"] = {"title": f"{name} Gece Hatti", "genre": "dram", "total_episodes": 8}
            if req.get("music"):
                out["music"] = {"title": f"{name} {day} Sarki", "artist": f"{name} Ses", "genre": "indie"}
            if req.get("daily"):
                out["daily"] = {
                    "restaurant": f"{name} Mahalle Lokantasi",
                    "breakfast": f"{name} sabah paketi {day}",
                    "lunch": f"{name} ogle paketi {day}",
                    "dinner": f"{name} aksam paketi {day}",
                    "work_focus": f"{name} bugun kendi isine bakti",
                    "luxury_item": f"{name} kucuk keyif",
                }
            return json.dumps(out, ensure_ascii=False)
        if system == ms_sum.SUMMARY_SYSTEM or category == "summary":
            return json.dumps({
                "digest": "Gunu evde gecirdi, yedi, hobisine bakti, gece uyudu.",
                "bond_notes": {},
                "pair_summaries": {},
            }, ensure_ascii=False)
        return json.dumps({"ok": True, "text": "kısa"}, ensure_ascii=False)

    def _stretch(self, payload: dict) -> dict:
        minute = int(payload.get("dakika") or 0)
        clock = str(payload.get("saat") or "")
        asleep = bool(payload.get("uykuda"))
        body = payload.get("beden") or {}
        hunger = int(body.get("tokluk") or 0)
        energy = int(body.get("enerji") or 0)
        name = str(((payload.get("kim") or {}).get("ad") or "")).strip()
        hobby = self.atom_by_name.get(name, "kitap")
        if asleep:
            if energy >= 55 and minute >= 7 * 60:
                return {
                    "intention": "Kalkıyorum.",
                    "blocks": [
                        {"start_min": minute, "dur_min": 20, "intent": "uyanma", "ai": "none",
                         "atoms": ["yika"], "note": f"Saat {clock}, enerjim {energy}, kalkıp yüzümü yıkıyorum."},
                        {"start_min": minute + 20, "dur_min": 30, "intent": "meal", "ai": "none",
                         "atoms": ["ye_masa"], "note": f"Tokluk {hunger}, kahvaltı ediyorum."},
                    ],
                }
            dur = 90 if minute + 90 < 1440 else max(5, 1440 - minute)
            return {
                "intention": "Uyuyorum.",
                "blocks": [{
                    "start_min": minute, "dur_min": dur, "intent": "uyu", "ai": "none",
                    "atoms": ["uyu"], "note": f"Saat {clock}, enerjim {energy}, uyumaya devam.",
                }],
            }
        if minute < 7 * 60 or minute >= 23 * 60:
            dur = max(5, 1440 - minute) if minute >= 23 * 60 else min(90, max(5, 7 * 60 - minute))
            return {
                "intention": "Yatıyorum.",
                "blocks": [{
                    "start_min": minute, "dur_min": dur, "intent": "gece_uykusu", "ai": "none",
                    "atoms": ["uyu"], "note": f"Saat {clock}, gece, uyuyorum.",
                }],
            }
        if hunger <= 40:
            return {
                "intention": "Yemek.",
                "blocks": [{
                    "start_min": minute, "dur_min": 30, "intent": "meal", "ai": "none",
                    "atoms": ["ye_masa"], "note": f"Tokluk {hunger} düştü, yemek yiyorum.",
                }],
            }
        if minute >= 22 * 60 or energy <= 25:
            return {
                "intention": "Yatıyorum.",
                "blocks": [{
                    "start_min": minute, "dur_min": max(5, 1440 - minute), "intent": "uyu", "ai": "none",
                    "atoms": ["uyu"], "note": f"Saat {clock}, enerjim {energy}, yatıyorum.",
                }],
            }
        return {
            "intention": "Günü yaşıyorum.",
            "blocks": [{
                "start_min": minute, "dur_min": 90, "intent": "hobi", "ai": "surf" if hobby == "pc_surf" else "none",
                "atoms": [hobby], "note": f"Saat {clock}, enerjim {energy}, {hobby} ile vakit geçiriyorum.",
            }],
        }


def _claim(sched: ls.LiveScheduler, name: str) -> None:
    row = next(c for c in sched.cast if not own.is_living(c))
    err, _out = sched.claim(str(row.get("claim_token") or ""), name)
    if err not in (None, "already_claimed", "identity_pending"):
        raise RuntimeError(err)
    for _ in range(4):
        if own.is_living(row) or sched.retry_pending_births() == 0:
            break


class LifeDayQualityTests(unittest.TestCase):
    def test_asleep_high_energy_wakes_low_energy_stays(self) -> None:
        client = JustifiedClient()
        import validate_agenda as va
        catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
        char = {"agent_id": "desp-cast-01", "name": "Ayse"}
        high = lm.make_brief(
            char, "2026-12-29", 450,
            {"body_now": {"hunger": 70, "energy": 80, "hygiene": 70, "bladder": 40, "fun": 60, "social": 50},
             "now_clock": "07:30"},
            "", asleep=True,
        )
        low = lm.make_brief(
            char, "2026-12-29", 180,
            {"body_now": {"hunger": 70, "energy": 30, "hygiene": 70, "bladder": 40, "fun": 60, "social": 50},
             "now_clock": "03:00"},
            "", asleep=True,
        )
        wake, meta_w = lm.decide(char, "2026-12-29", 450, high, catalog, client)
        stay, meta_s = lm.decide(char, "2026-12-29", 180, low, catalog, client)
        self.assertEqual(meta_w["source"], "llm")
        self.assertEqual(meta_s["source"], "llm")
        self.assertNotEqual(wake["blocks"][0]["intent"], "sleep")
        self.assertEqual(stay["blocks"][0]["atoms"], ["uyu"])
        self.assertIn("enerjim", stay["blocks"][0]["note"])

    def test_low_hunger_eats_before_hobby(self) -> None:
        client = JustifiedClient()
        import validate_agenda as va
        catalog = va.load_catalog_rows(va.DEFAULT_CATALOG)
        char = {"agent_id": "desp-cast-01", "name": "Ayse"}
        brief = lm.make_brief(
            char, "2026-12-29", 12 * 60,
            {"body_now": {"hunger": 28, "energy": 70, "hygiene": 70, "bladder": 40, "fun": 60, "social": 50},
             "now_clock": "12:00"},
            "", asleep=False,
        )
        wire, meta = lm.decide(char, "2026-12-29", 12 * 60, brief, catalog, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(wire["blocks"][0]["intent"], "meal")
        self.assertIn("Tokluk", wire["blocks"][0]["note"])

    def test_one_person_lives_a_justified_day(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                client = JustifiedClient()
                sched = ls.LiveScheduler(
                    data_root=Path(tmp), offline=False, client=client, budget_limit=400,
                )
                client.budget = sched.budget
                _claim(sched, "Ayse")
                t = datetime(2026, 12, 29, 0, 5)
                end = datetime(2026, 12, 29, 23, 50)
                while t <= end:
                    sched.tick_now(t)
                    t += timedelta(minutes=15)
                aid = next(c["agent_id"] for c in sched.cast if own.is_living(c))
                agenda = sched.today_agenda(aid)
                self.assertIsNotNone(agenda)
                blocks = agenda.get("blocks") or []
                self.assertTrue(blocks)
                notes = " ".join(str(b.get("note") or "") for b in blocks)
                self.assertIn("Saat", notes)
                self.assertTrue(any("uyu" in (b.get("atoms") or []) for b in blocks))
                self.assertTrue(any(b.get("intent") == "meal" or "ye_masa" in (b.get("atoms") or []) for b in blocks))
                win = slm.sleep_window(agenda)
                self.assertIsNotNone(win, "gece yatışı kayda geçmeli")
                asleep_night = sched.world.agent_asleep_at(aid, 23 * 60 + 20, agenda)
                self.assertTrue(asleep_night)
        finally:
            rd.MIN_INTERVAL_S = old

    def test_next_morning_asks_again_and_records_sleep(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                client = JustifiedClient()
                sched = ls.LiveScheduler(
                    data_root=Path(tmp), offline=False, client=client, budget_limit=400,
                )
                client.budget = sched.budget
                _claim(sched, "Ayse")
                t = datetime(2026, 12, 29, 0, 5)
                end = datetime(2026, 12, 30, 8, 0)
                while t <= end:
                    sched.tick_now(t)
                    t += timedelta(minutes=15)
                aid = next(c["agent_id"] for c in sched.cast if own.is_living(c))
                day2 = sched._load_agenda_file(aid, "2026-12-30")
                self.assertIsNotNone(day2, "yeni gün planı dünkü soru dakikasında kilitlenmemeli")
                self.assertTrue((day2 or {}).get("blocks"))
                ag = sched.world.get_agent(aid)
                self.assertIsNotNone(ag.get("last_sleep"), "sabah uyanınca gece uykusu yazılmalı")
                self.assertEqual((ag.get("last_sleep") or {}).get("day"), "2026-12-30")
        finally:
            rd.MIN_INTERVAL_S = old

    def test_seven_justified_lives_are_not_identical_hobbies(self) -> None:
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        names = ("Ayse", "Deniz", "Emre", "Selin", "Mert", "Elif", "Can")
        try:
            with tempfile.TemporaryDirectory() as tmp:
                client = JustifiedClient()
                sched = ls.LiveScheduler(
                    data_root=Path(tmp), offline=False, client=client, budget_limit=400,
                )
                client.budget = sched.budget
                for name in names:
                    _claim(sched, name)
                t = datetime(2026, 12, 29, 0, 5)
                end = datetime(2026, 12, 29, 23, 50)
                while t <= end:
                    sched.tick_now(t)
                    t += timedelta(minutes=20)
                signatures = []
                for c in sched.cast:
                    if not own.is_living(c):
                        continue
                    agenda = sched.today_agenda(c["agent_id"]) or {}
                    atoms = tuple(
                        a for b in (agenda.get("blocks") or []) for a in (b.get("atoms") or [])
                    )
                    signatures.append(atoms)
                    self.assertTrue(any("uyu" in (b.get("atoms") or []) for b in (agenda.get("blocks") or [])))
                self.assertEqual(len(signatures), 7)
                self.assertGreater(len(set(signatures)), 1)
        finally:
            rd.MIN_INTERVAL_S = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
