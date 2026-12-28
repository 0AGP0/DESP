#!/usr/bin/env python3
"""Kalıcılık / idempotency testleri: cast.json, start_day çift uygulama, SessionEngine restart, current_day."""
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

import budget as bg  # noqa: E402
import fixture_agenda as fx  # noqa: E402
import live_scheduler as ls  # noqa: E402
import messaging as msg  # noqa: E402
import social_state as ss  # noqa: E402
import world_sim as ws  # noqa: E402
from birth_fixture import BirthClient  # noqa: E402

ARCH = next(iter(fx.TEMPLATES))
FIXTURE = ROOT / "data" / "fixtures" / "cast_v1.json"
DAY = "2026-11-29"


def make_sched(data_root: Path, cast_path: Path = FIXTURE, **kw) -> ls.LiveScheduler:
    kw.setdefault("client", BirthClient())
    return ls.LiveScheduler(cast_path=cast_path, data_root=data_root, offline=True, budget_limit=400, **kw)


def seed_agenda(sched: ls.LiveScheduler, day: str, agent_id: str) -> dict:
    """Offline hub'da plan üretilmez (K10); diskteki ajandayı start_day yükler."""
    c = sched.by_id[agent_id]
    wire = fx.build(ARCH, agent_id, day, "")
    wire = {k: wire[k] for k in ("day", "agent_id", "blocks")}
    p = sched.out_root / day / agent_id / "agenda.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(wire, ensure_ascii=False), encoding="utf-8")
    return wire


class CastPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_first_boot_writes_cast_json_from_fixture(self):
        s = make_sched(self.root)
        p = self.root / "cast.json"
        self.assertTrue(p.exists())
        saved = json.loads(p.read_text(encoding="utf-8"))["agents"]
        self.assertEqual([c["agent_id"] for c in saved], [c["agent_id"] for c in s.cast])

    def test_fixture_not_used_when_cast_json_exists(self):
        s1 = make_sched(self.root)
        s1.cast[0]["traits"] = dict(s1.cast[0]["traits"], sociability=0.123)
        s1.cast.append({**s1.cast[0], "agent_id": "desp-cast-01-r2", "name": "Yeni"})
        s1._save_cast()
        # Fixture yolu artık yok: kalıcı cast esas kaynak olmalı.
        s2 = make_sched(self.root, cast_path=self.root / "yok.json")
        self.assertEqual(len(s2.cast), len(s1.cast))
        self.assertIn("desp-cast-01-r2", s2.by_id)
        self.assertAlmostEqual(s2.cast[0]["traits"]["sociability"], 0.123)

    def test_empty_cast_json_falls_back_to_fixture(self):
        (self.root / "cast.json").write_text(json.dumps({"agents": []}), encoding="utf-8")
        s = make_sched(self.root)
        self.assertEqual(len(s.cast), 7)
        self.assertEqual(len(json.loads((self.root / "cast.json").read_text(encoding="utf-8"))["agents"]), 7)

    def test_product_first_boot_is_empty_slots_not_fixture(self):
        s = ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400)
        self.assertEqual(len(s.cast), 7)
        for c in s.cast:
            self.assertEqual(c["name"], "")
            self.assertFalse(c["life_started"])
            self.assertTrue(c["claim_token"])
            self.assertIsNone(c["viewer_token"])
        self.assertEqual(len({c["claim_token"] for c in s.cast}), 7)
        self.assertEqual(s.living_cast(), [])
        self.assertEqual(s.world.data["agents"], {})
        saved = json.loads((self.root / "cast.json").read_text(encoding="utf-8"))["agents"]
        self.assertEqual(saved, s.cast)
        s2 = ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400)
        self.assertEqual(s2.cast, s.cast)

    def test_missing_cast_with_empty_world_genesis(self):
        """cast.json yok + world boş → genesis boş slot; wipe zararsız."""
        s = ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400)
        self.assertEqual(len(s.cast), 7)
        self.assertEqual(s.world.data["agents"], {})

    def test_missing_cast_with_existing_world_does_not_wipe(self):
        """cast.json silinince dolu world wipe edilmez (Faz 0)."""
        s1 = make_sched(self.root)
        poisoned = s1.cast[0]["agent_id"]
        s1.world.get_agent(poisoned)["money"] = 99999
        s1.world.save()
        (self.root / "cast.json").unlink()
        s2 = ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400)
        self.assertEqual(len(s2.cast), 7)
        self.assertTrue(all(not c["life_started"] for c in s2.cast))
        self.assertEqual(s2.world.data["agents"][poisoned]["money"], 99999)

    def test_corrupt_cast_json_is_set_aside_not_silently_lost(self):
        """Test cast_path ile: bozuk store kenara alınır, fixture kadro yüklenir."""
        (self.root / "cast.json").write_text("{bozuk", encoding="utf-8")
        s = make_sched(self.root)
        self.assertEqual(len(s.cast), 7)
        self.assertTrue(list(self.root.glob("cast.json.corrupt-*")))

    def test_product_corrupt_cast_raises_no_wipe(self):
        """Ürün yolu: bozuk cast wipe etmez, CorruptCastError."""
        s1 = ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400)
        aid = s1.cast[0]["agent_id"]
        # Claim benzeri: world'e ajan yaz
        s1.world.get_agent(aid, "Test", "office")["money"] = 777
        s1.world.save()
        s1.cast[0]["life_started"] = True
        s1.cast[0]["name"] = "Test"
        s1._save_cast()
        (self.root / "cast.json").write_text("{bozuk", encoding="utf-8")
        with self.assertRaises(ls.CorruptCastError):
            ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400)
        self.assertTrue(list(self.root.glob("cast.json.corrupt-*")))
        # World silinmedi
        w = json.loads((self.root / "world.json").read_text(encoding="utf-8"))
        self.assertEqual(w["agents"][aid]["money"], 777)

    def test_rebirth_append_persists_across_restart(self):
        s1 = make_sched(self.root)
        s1.tick_now(datetime(2026, 11, 29, 9, 15))
        ag = s1.world.get_agent("desp-cast-02")
        ag["health"] = 5
        ag["low_health_hours"] = 72
        ag["money"] = 0
        s1.world.step_day("desp-cast-02", "2026-11-30", avg_needs=10, current_room="Hol")
        s1.world.save()
        s1.tick_now(datetime(2026, 12, 3, 10, 0))
        self.assertEqual(len(s1.cast), 8)
        new_id = s1.cast[-1]["agent_id"]

        s2 = make_sched(self.root, cast_path=self.root / "yok.json")
        self.assertEqual(len(s2.cast), 8)
        self.assertEqual(s2.cast[-1]["agent_id"], new_id)
        self.assertEqual(s2.cast[-1]["traits"], s1.cast[-1]["traits"])
        # Aynı gün tekrar: ikinci doğum olmaz
        s2.tick_now(datetime(2026, 12, 3, 10, 5))
        self.assertEqual(len(s2.cast), 8)

    def test_trait_drift_on_birthday_persists(self):
        s1 = make_sched(self.root)
        aid = "desp-cast-01"
        ag = s1.world.get_agent(aid)
        ag["days_into_age"] = ws.agem.AGE_DAYS_PER_YEAR - 1
        s1.world.save()
        before = dict(s1.by_id[aid]["traits"])
        s1.tick_now(datetime(2026, 11, 29, 9, 0))
        after = dict(s1.by_id[aid]["traits"])
        self.assertTrue(s1.world.get_agent(aid)["birthday_today"])
        self.assertNotEqual(before, after)
        s2 = make_sched(self.root, cast_path=self.root / "yok.json")
        self.assertEqual(s2.by_id[aid]["traits"], after)


class StartDayIdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_world_work_income_once_per_day(self):
        w = ws.WorldState(self.root / "world.json")
        agenda = {"blocks": [{"start_min": 540, "dur_min": 480, "intent": "work", "atoms": ["mail"], "ai": "none"}]}
        w.get_agent("a1", "A", "x")
        first = w.apply_work_income("a1", agenda, day=DAY)
        money = w.get_agent("a1")["money"]
        log_len = len(w.get_agent("a1")["economy_log"])
        self.assertGreater(first, 0)
        self.assertEqual(w.apply_work_income("a1", agenda, day=DAY), 0)
        self.assertEqual(w.get_agent("a1")["money"], money)
        self.assertEqual(len(w.get_agent("a1")["economy_log"]), log_len)
        self.assertEqual(w.get_agent("a1")["income_applied_day"], DAY)
        # Ertesi gün tekrar çalışır
        self.assertGreater(w.apply_work_income("a1", agenda, day="2026-11-30"), 0)

    def test_world_sleep_once_per_day(self):
        w = ws.WorldState(self.root / "world.json")
        w.get_agent("a1", "A", "x")
        c = {"archetype": "x"}
        agenda = fx.build(ARCH, "a1", DAY, "")
        w.apply_sleep_for_day("a1", "2026-11-28", agenda)
        w.apply_sleep_for_day("a1", DAY, agenda)
        ag = w.get_agent("a1")
        snap = {k: json.dumps(ag[k], sort_keys=True) for k in (
            "sleep_debt_min", "last_sleep", "last_bedtime_min", "collapse_day", "collapses", "needs", "thoughts",
        )}
        self.assertEqual(ag["sleep_applied_day"], DAY)
        self.assertEqual(w.apply_sleep_for_day("a1", DAY, agenda), [])
        ag = w.get_agent("a1")
        for k, v in snap.items():
            self.assertEqual(json.dumps(ag[k], sort_keys=True), v, k)
        del c

    def test_world_ai_order_once_per_day(self):
        w = ws.WorldState(self.root / "world.json")
        ag = w.get_agent("a1", "A", "x")
        ag["money"] = 100000
        calls: list[str] = []

        class Client:
            def complete(self, system, prompt):
                calls.append(prompt)
                return json.dumps({"order": {"shop": "Dükkan", "item": "Lamba", "price": 500, "reason": "güzel"}})

        char = {"name": "A", "archetype": "x", "blurb": "", "traits": {}}
        r1 = w.generate_ai_order("a1", DAY, char, "", Client())
        self.assertEqual(r1["status"], "ordered")
        money, n_orders = ag["money"], len(ag["orders"])
        r2 = w.generate_ai_order("a1", DAY, char, "", Client())
        self.assertEqual(r2["status"], "already_done_today")
        self.assertEqual(len(calls), 1)
        self.assertEqual((ag["money"], len(ag["orders"])), (money, n_orders))

    def test_scheduler_second_start_day_same_day_no_double_effects(self):
        s = make_sched(self.root)
        aid = "desp-cast-01"
        seed_agenda(s, DAY, aid)
        s.start_day(DAY)
        ag = s.world.get_agent(aid)
        # Gelir yaşanan iş dakikasında uygulanır (start_day yalnız niyet); uyku hâlâ gün başı
        self.assertEqual(ag["sleep_applied_day"], DAY)
        snap = json.dumps({k: ag[k] for k in ("money", "debt", "economy_log", "sleep_debt_min", "last_sleep", "orders")},
                          sort_keys=True)
        engine = s.engine
        again = s.start_day(DAY)
        self.assertEqual(again.get("skipped"), "already_started")
        self.assertIs(s.engine, engine)
        # Motor kaybolmuş gibi (restart benzeri) zorla yeniden kurulum: world guard'ları tutar
        s.engine = None
        s.start_day(DAY)
        ag = s.world.get_agent(aid)
        self.assertEqual(
            json.dumps({k: ag[k] for k in ("money", "debt", "economy_log", "sleep_debt_min", "last_sleep", "orders")},
                       sort_keys=True),
            snap,
        )

    def test_restart_same_day_no_double_effects_and_engine_rebuilt(self):
        s1 = make_sched(self.root)
        aid = "desp-cast-01"
        seed_agenda(s1, DAY, aid)
        s1.tick_now(datetime(2026, 11, 29, 9, 0))
        ag1 = s1.world.get_agent(aid)
        money, log = ag1["money"], json.dumps(ag1["economy_log"])
        debt_min, last_sleep = ag1["sleep_debt_min"], json.dumps(ag1["last_sleep"])
        hunger1 = int(ag1["needs"]["hunger"])

        s2 = make_sched(self.root)
        self.assertEqual(s2.current_day, DAY)
        self.assertIsNone(s2.engine)
        # Aynı gün resume: start_day dakikayı sıfırlamaz (needs 00:00 replay yok)
        self.assertEqual(s2.current_minute, s1.current_minute)
        s2.tick_now(datetime(2026, 11, 29, 9, 30))
        self.assertIsNotNone(s2.engine)  # engine None + aynı gün → yeniden kurulur
        ag2 = s2.world.get_agent(aid)
        self.assertEqual(ag2["money"], money)
        self.assertEqual(json.dumps(ag2["economy_log"]), log)
        self.assertEqual(ag2["sleep_debt_min"], debt_min)
        self.assertEqual(json.dumps(ag2["last_sleep"]), last_sleep)
        # 09:00→09:30 küçük dilim; gün başından yeniden entegre edilmemiş olmalı
        self.assertLess(abs(int(ag2["needs"]["hunger"]) - hunger1), 25)

    def test_same_day_start_day_preserves_minute(self):
        s = make_sched(self.root)
        aid = "desp-cast-01"
        seed_agenda(s, DAY, aid)
        s.start_day(DAY)
        s.current_minute = 555
        s._save_scheduler_state()
        s.engine = None
        s.start_day(DAY)
        self.assertEqual(s.current_minute, 555)

    def test_sticky_minute_restart_does_not_reintegrate(self):
        """Sticky current_minute + restart: needs imleci aynı dilimi ikinci kez basmaz."""
        s1 = make_sched(self.root)
        aid = "desp-cast-01"
        seed_agenda(s1, DAY, aid)
        s1.tick_now(datetime(2026, 11, 29, 10, 0))  # 600
        social_after = int(s1.world.get_agent(aid)["needs"]["social"])
        self.assertEqual(s1.needs_integ_day, DAY)
        self.assertEqual(s1.needs_integ_min, 600)
        s1._save_scheduler_state()

        s2 = make_sched(self.root)
        self.assertEqual(s2.needs_integ_min, 600)
        # Sticky saat: diskte / bellekte eski dakikaya düşmüş gibi
        s2.current_minute = 330
        before = int(s2.world.get_agent(aid)["needs"]["social"])
        self.assertEqual(before, social_after)
        s2.tick_now(datetime(2026, 11, 29, 10, 15))  # 615 — 330→615 replay olmamalı
        after = int(s2.world.get_agent(aid)["needs"]["social"])
        # ~15 dk sosyal decay (~0.6); 330→615 catch-up (~10+ puan) değil
        self.assertLess(abs(after - before), 5)
        self.assertEqual(s2.needs_integ_min, 615)


class CurrentDayPersistTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_current_day_persisted_and_restored(self):
        s1 = make_sched(self.root)
        self.assertIsNone(s1.current_day)
        s1.tick_now(datetime(2026, 11, 29, 9, 0))
        st = json.loads((self.root / "scheduler_state.json").read_text(encoding="utf-8"))
        self.assertEqual(st["current_day"], DAY)
        s2 = make_sched(self.root)
        self.assertEqual(s2.current_day, DAY)

    def test_summary_not_repeated_after_restart_next_day(self):
        s1 = make_sched(self.root)
        s1.tick_now(datetime(2026, 11, 29, 9, 0))
        calls: list[str] = []

        import memory_summarizer as ms_sum
        orig = ms_sum.summarize_agent_day
        ms_sum.summarize_agent_day = lambda day, *a, **k: calls.append(day) or {"status": "ok"}
        try:
            s2 = make_sched(self.root)
            s2.tick_now(datetime(2026, 11, 30, 0, 1))
            n_first = len(calls)
            self.assertGreater(n_first, 0)
            self.assertTrue(all(d == DAY for d in calls))
            s3 = make_sched(self.root)  # aynı gün restart: özet tekrar yok
            s3.tick_now(datetime(2026, 11, 30, 0, 5))
            self.assertEqual(len(calls), n_first)
        finally:
            ms_sum.summarize_agent_day = orig

    def test_corrupt_scheduler_state_ignored(self):
        (self.root / "scheduler_state.json").write_text("{x", encoding="utf-8")
        s = make_sched(self.root)
        self.assertIsNone(s.current_day)

    def test_plan_arrived_min_survives_restart(self):
        """Geç gelen plan dakikası restart'ta silinmesin; DM/surf o andan sonrası kalsın."""
        s1 = make_sched(self.root)
        s1.tick_now(datetime(2026, 11, 29, 9, 0))
        s1._plan_arrived_min["desp-cast-01"] = 540
        s1._save_scheduler_state()
        saved = json.loads((self.root / "scheduler_state.json").read_text(encoding="utf-8"))
        self.assertEqual(saved.get("plan_arrived_min", {}).get("desp-cast-01"), 540)

        s2 = make_sched(self.root)
        self.assertEqual(s2._plan_arrived_min.get("desp-cast-01"), 540)

    def test_genesis_boot_saves_scheduler_state_without_error(self):
        """İlk boot wipe kaydı plan varış haritası yokken düşmesin."""
        s = ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400)
        log = (self.root / "hub.log").read_text(encoding="utf-8") if (self.root / "hub.log").exists() else ""
        self.assertNotIn("scheduler_state_save_err", log)
        st = json.loads((self.root / "scheduler_state.json").read_text(encoding="utf-8"))
        self.assertEqual(st.get("plan_arrived_min"), {})
        self.assertEqual(s._plan_arrived_min, {})


class _CountClient:
    model = "fake"

    def __init__(self):
        self.calls = 0  # yalnız oturum (DM) çağrıları

    def complete(self, system: str, user: str) -> str:
        if system == msg.SESSION_SYSTEM:
            self.calls += 1
        return json.dumps({"channel": "phone", "actions": []})


class SessionEnginePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        cast = json.loads(FIXTURE.read_text(encoding="utf-8"))["agents"][:2]
        self.cast = cast
        self.a, self.b = cast[0]["agent_id"], cast[1]["agent_id"]
        self.agendas = {
            c["agent_id"]: {k: v for k, v in fx.build(ARCH, c["agent_id"], DAY, "").items()
                            if k in ("day", "agent_id", "blocks")}
            for c in cast
        }
        self.threads = self.root / "threads"
        self.threads.mkdir()
        self.state = self.root / "engine_state.json"
        self._orig_init = msg.should_initiate
        msg.should_initiate = lambda *a, **k: True  # her oturumda LLM çağrısı olsun

    def tearDown(self):
        msg.should_initiate = self._orig_init
        self.tmp.cleanup()

    def engine(self, client, state_path=True) -> msg.SessionEngine:
        return msg.SessionEngine(
            DAY, self.cast, self.agendas, client, self.threads,
            ss.SocialState(self.root / "social.json"),
            bg.DailyBudget(self.root / "budget.json", limit=500),
            state_path=self.state if state_path else None,
        )

    def test_restart_does_not_rerun_processed_sessions(self):
        c1 = _CountClient()
        e1 = self.engine(c1)
        e1.step_to(900)
        ran1 = len(e1.records)
        self.assertGreater(ran1, 0)
        self.assertGreater(c1.calls, 0)
        self.assertTrue(self.state.exists())
        st = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(st["day"], DAY)
        self.assertEqual(len(st["records"]), ran1)

        c2 = _CountClient()
        e2 = self.engine(c2)
        self.assertEqual(len(e2.records), ran1)  # kayıtlar geri yüklendi (timeline_for)
        ran2 = e2.step_to(900)
        self.assertEqual(ran2, [])
        self.assertEqual(c2.calls, 0)
        # Kalan gün normal devam eder, geçmiş tekrar basılmaz
        before_calls = c2.calls
        e2.step_to(1439)
        self.assertGreaterEqual(c2.calls, before_calls)
        done_keys = {(r["minute"], r["agent_id"], r["trigger"]) for r in e1.records}
        later = {(r["minute"], r["agent_id"], r["trigger"]) for r in e2.records[ran1:]}
        self.assertFalse(done_keys & later)

    def test_counters_restored(self):
        e1 = self.engine(_CountClient())
        e1.sent_today[self.a] = 7
        e1.new_today[self.b] = 1
        e1.pair_turns[msg.pair_key(self.a, self.b)] = 3
        e1.active_peers[self.a].add(self.b)
        e1.step_to(0)  # kuyruk boş değilse bile durumu yazdırmak için
        e1._save_state()
        e2 = self.engine(_CountClient())
        self.assertEqual(e2.sent_today[self.a], 7)
        self.assertEqual(e2.new_today[self.b], 1)
        self.assertEqual(e2.pair_turns[msg.pair_key(self.a, self.b)], 3)
        self.assertIn(self.b, e2.active_peers[self.a])

    def test_other_day_state_ignored(self):
        e1 = self.engine(_CountClient())
        e1.step_to(900)
        data = json.loads(self.state.read_text(encoding="utf-8"))
        data["day"] = "2026-11-28"
        self.state.write_text(json.dumps(data), encoding="utf-8")
        c = _CountClient()
        e2 = self.engine(c)
        self.assertEqual(e2.records, [])
        self.assertGreater(e2.pending_events(), 0)

    def test_no_state_path_keeps_old_behaviour(self):
        e = self.engine(_CountClient(), state_path=False)
        e.step_to(900)
        self.assertFalse(self.state.exists())

    def test_corrupt_state_ignored(self):
        self.state.write_text("{x", encoding="utf-8")
        e = self.engine(_CountClient())
        self.assertGreater(e.pending_events(), 0)

    def test_hub_restart_does_not_call_llm_for_past_sessions(self):
        data_root = self.root / "hub"
        client = _CountClient()
        s1 = ls.LiveScheduler(cast_path=FIXTURE, data_root=data_root, client=client, offline=False, budget_limit=1000)
        for c in s1.cast:
            seed_agenda(s1, DAY, c["agent_id"])
        s1.tick_now(datetime(2026, 11, 29, 20, 0))
        calls_after_first = client.calls
        self.assertGreater(calls_after_first, 0)
        self.assertTrue((data_root / "out" / "day" / DAY / "engine_state.json").exists())

        client2 = _CountClient()
        s2 = ls.LiveScheduler(cast_path=FIXTURE, data_root=data_root, client=client2, offline=False, budget_limit=1000)
        s2.tick_now(datetime(2026, 11, 29, 20, 5))
        # 20:00'a kadar işlenmiş oturumlar yeniden LLM'e basılmaz; yalnız 20:00-20:05 arası yeni olay olabilir
        self.assertLessEqual(client2.calls, 2)


if __name__ == "__main__":
    unittest.main()
