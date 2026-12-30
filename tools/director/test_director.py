#!/usr/bin/env python3
"""M6 Director testleri (LLM çağrısı yok; sahte istemci).

Çalıştırma:  python3 tools/director/test_director.py
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import run_director as rd  # noqa: E402
import validate_agenda as va  # noqa: E402
import fixture_agenda as fx  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)
CHAR = json.loads((ROOT / "data/fixtures/character_example.json").read_text(encoding="utf-8"))


def good_blocks() -> list[dict]:
    return [
        {"start_min": 600, "dur_min": 180, "intent": "work_desk", "ai": "surf", "atoms": ["pc_surf", "ders"]},
        {"start_min": 790, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
        {"start_min": 830, "dur_min": 90, "intent": "leisure", "ai": "chat", "atoms": ["tel_chat", "dizi"]},
        {"start_min": 930, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["atistir"]},
        {"start_min": 970, "dur_min": 90, "intent": "wind_down", "ai": "none", "atoms": ["kitap", "dinlen"]},
        {"start_min": 1070, "dur_min": 15, "intent": "banyo", "ai": "none", "atoms": ["tuvalet", "yika"]},
        {"start_min": 1340, "dur_min": 100, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
    ]


class FakeClient:
    model = "fake-model"

    def __init__(self, replies: list[str]):
        self.replies = list(replies)
        self.users: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.users.append(user)
        if not self.replies:
            raise RuntimeError("no more replies")
        return self.replies.pop(0)


def as_reply(blocks: list[dict]) -> str:
    return json.dumps({"blocks": blocks}, ensure_ascii=False)


class ValidatorTests(unittest.TestCase):
    def wire(self, blocks):
        return {"day": "2026-11-26", "agent_id": "x", "blocks": blocks}

    def test_good_plan_passes(self):
        self.assertEqual(va.validate(self.wire(good_blocks()), CATALOG), [])

    def test_missing_bath_block_accepted(self):
        blocks = [b for b in good_blocks() if b["intent"] != "banyo"]
        errs = va.validate(self.wire(blocks), CATALOG)
        self.assertEqual(errs, [])

    def test_sleep_without_uyu_rejected(self):
        blocks = [dict(b) for b in good_blocks()]
        blocks[-1]["atoms"] = ["dinlen"]
        errs = va.validate(self.wire(blocks), CATALOG)
        self.assertTrue(any("sleep_missing_uyu" in e for e in errs), errs)

    def test_sleep_only_day_rejected(self):
        # Canlı Haldun 29 Aralık: kalan gün tek sleep bloğu, uyanış yok.
        blocks = [{
            "start_min": 175,
            "dur_min": 1265,
            "intent": "sleep",
            "ai": "none",
            "atoms": ["uyu"],
            "note": "Erken saatte uykusunu alıp huzurla dinlenmeye devam ediyor.",
        }]
        errs = va.validate(self.wire(blocks), CATALOG)
        self.assertTrue(any(e == "rule:need_awake_block" for e in errs), errs)

    def test_fixtures_pass_for_all_archetypes(self):
        for arch in fx.TEMPLATES:
            agenda = fx.build(arch, "x", "2026-11-26", "")
            errs = va.validate({k: agenda[k] for k in ("day", "agent_id", "blocks")}, CATALOG)
            self.assertEqual(errs, [], arch)

    def test_mixed_rooms_rejected(self):
        b = good_blocks()
        b[4]["atoms"] = ["yatakta_oku", "dizi"]  # Yatak + Salon
        errs = va.validate(self.wire(b), CATALOG)
        self.assertTrue(any(e.startswith("blocks[4]:mixed_rooms") for e in errs), errs)

    def test_banned_atom_rejected(self):
        b = good_blocks()
        b[0]["atoms"] = ["pc_surf", "teslimat"]
        errs = va.validate(self.wire(b), CATALOG)
        self.assertTrue(any("banned_atom:teslimat" in e for e in errs), errs)

    def test_one_meal_accepted(self):
        b = good_blocks()
        b[3]["intent"] = "snack"
        b[3]["atoms"] = ["kitap"]
        errs = va.validate(self.wire(b), CATALOG)
        self.assertEqual(errs, [])

    def test_short_total_minutes_accepted(self):
        b = good_blocks()
        for x in b:
            x["dur_min"] = 5
        b[-1]["dur_min"] = 1440 - b[-1]["start_min"]
        errs = va.validate(self.wire(b), CATALOG)
        self.assertFalse(any(str(e).startswith("rule:total_minutes") for e in errs), errs)

    def test_spot_room_map_matches_firmware(self):
        src = (ROOT / "src/spots.cpp").read_text(encoding="utf-8")
        pairs = re.findall(r"\{SpotId::(\w+), DespRoom::(\w+)", src)
        self.assertGreater(len(pairs), 15)
        room_names = {"Yatak": "Yatak", "Salon": "Salon", "Banyo": "Banyo", "Hol": "Hol"}
        for spot, room in pairs:
            self.assertEqual(va.SPOT_ROOM.get(spot), room_names[room], spot)
        for atom in CATALOG.values():
            self.assertIn(atom["spot"], va.SPOT_ROOM, atom["id"])


class DirectorTests(unittest.TestCase):
    def test_llm_success_first_try(self):
        client = FakeClient([as_reply(good_blocks())])
        wire, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "dün geç yattı", CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(meta["director_degraded"], 0)
        self.assertEqual(meta["attempts"], 1)
        self.assertEqual(wire["agent_id"], CHAR["agent_id"])
        self.assertEqual(wire["day"], "2026-11-26")
        self.assertEqual(len(wire["seed"]), 12)

    def test_retry_gets_previous_errors(self):
        bad = good_blocks()
        bad[0]["atoms"] = ["uydurma_atom"]
        client = FakeClient([as_reply(bad), as_reply(good_blocks())])
        _, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "", CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(meta["attempts"], 2)
        self.assertIn("previous_errors", client.users[1])
        self.assertIn("unknown_atom:uydurma_atom", client.users[1])

    def test_pending_when_llm_fails_no_fallback(self):
        # K10: şablon fallback yok; plan üretilemezse wire None, source pending
        client = FakeClient(["not json", "still not json", "again not json"])
        wire, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "", CATALOG, client)
        self.assertIsNone(wire)
        self.assertEqual(meta["source"], "pending")
        self.assertEqual(meta["reason"], "llm_failed")
        self.assertEqual(meta["attempts"], 3)

    def test_agenda_retry_stays_pending_after_six_cycles(self) -> None:
        import pending as pq
        item = pq.new_pending(pq.utcnow(), ["agenda_similar:1.000:2026-12-16"])
        now = pq.utcnow()
        for _ in range(8):
            item = pq.bump_agenda(item, now, ["agenda_similar:1.000:2026-12-16"])
        self.assertEqual(item["status"], "pending")
        self.assertIn("next_try_at", item)
        self.assertGreaterEqual(item["cycles"], 8)

    def test_http_402_is_infra_deferred(self) -> None:
        import io
        import urllib.error

        class PayClient:
            model = "fake"

            def complete(self, system, user, category="general"):
                raise urllib.error.HTTPError(
                    "https://example.test/chat", 402, "Payment Required",
                    hdrs={}, fp=io.BytesIO(b""),
                )

        wire, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "", CATALOG, PayClient())
        self.assertIsNone(wire)
        self.assertTrue(meta.get("infra"))
        self.assertEqual(meta.get("reason"), "infra_deferred")

    def test_raw_timeout_is_infra_deferred(self) -> None:
        class TimeoutClient:
            model = "fake"

            def complete(self, system, user, category="general"):
                raise TimeoutError("timed out")

        wire, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "", CATALOG, TimeoutClient())
        self.assertIsNone(wire)
        self.assertTrue(meta.get("infra"))
        self.assertEqual(meta.get("reason"), "infra_deferred")

    def test_pending_without_llm_config(self):
        wire, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "", CATALOG, None)
        self.assertIsNone(wire)
        self.assertEqual(meta["source"], "pending")
        self.assertEqual(meta["reason"], "no_llm_config")

    def test_fenced_json_is_accepted(self):
        text = "```json\n" + as_reply(good_blocks()) + "\n```"
        self.assertEqual(len(rd.parse_agenda_json(text)["blocks"]), len(good_blocks()))

    def test_bare_block_list_is_accepted(self):
        # Canlı Gemini bazen {"blocks":[...]} yerine doğrudan blok dizisi döndürüyor.
        text = json.dumps(good_blocks(), ensure_ascii=False)
        parsed = rd.parse_agenda_json(text)
        self.assertEqual(len(parsed["blocks"]), len(good_blocks()))
        self.assertEqual(parsed["blocks"][0]["atoms"], good_blocks()[0]["atoms"])

    def test_plan_accepts_bare_block_list(self):
        client = FakeClient([json.dumps(good_blocks(), ensure_ascii=False)])
        wire, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "", CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertIsNotNone(wire)
        self.assertEqual(len(wire["blocks"]), len(good_blocks()))

    def test_prompt_contains_digest_and_catalog_without_banned(self):
        prompt = json.loads(rd.build_user_prompt(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "x" * 5000, CATALOG, []))
        self.assertEqual(len(prompt["memory_digest"]), rd.MAX_DIGEST_CHARS)
        ids = {a["id"] for a in prompt["catalog"]}
        self.assertNotIn("teslimat", ids)
        self.assertIn("pc_surf", ids)
        self.assertNotIn("previous_errors", prompt)

    def test_prompt_asks_for_character_life_story(self):
        # Plan tablo doldurma değil; bu kişinin o günkü hayatı yazılır.
        text = rd.SYSTEM_PROMPT.lower()
        self.assertIn("bu insan bugün nasıl", text)
        self.assertIn("sebep", text)
        self.assertIn("erken yat", text)
        self.assertNotIn("18:00", rd.SYSTEM_PROMPT)
        self.assertNotIn("erken yatış redd", text)

    def test_prompt_shows_clock_hints_not_only_minutes(self):
        world = dict(rd.DEFAULT_WORLD)
        world["guidance"] = {
            "wake_pref_min": 411,
            "sleep_pref_min": 1297,
            "notes": [],
        }
        world["last_sleep"] = {"bedtime_min": 1000, "asleep": 808}
        world["body_now"] = {"energy": 100, "hunger": 55}
        world["career"] = {"status": "employed", "shift": "gündüz"}
        prompt = json.loads(rd.build_user_prompt(CHAR, "2026-12-28", world, "dün", CATALOG, []))
        g = prompt["world"]["guidance"]
        self.assertEqual(g["wake_clock"], "06:51")
        self.assertEqual(g["sleep_clock"], "21:37")
        self.assertNotIn("last_bedtime_clock", prompt["world"])
        last = prompt["world"].get("last_sleep") or {}
        self.assertNotIn("bedtime_min", last)
        self.assertEqual(prompt["world"]["body_now"]["energy"], 100)
        self.assertIn("dünkü yatış saati", rd.SYSTEM_PROMPT.lower())
        self.assertEqual(prompt["world"]["career"]["shift"], "gündüz")

    def test_prompt_lets_character_choose_freely_with_reason_and_cost(self):
        # Gün şablon değil: bütün gün dizi serbest; sebep ve sonuç bilgisi var.
        text = rd.SYSTEM_PROMPT.lower()
        self.assertIn("bütün gün dizi", text)
        self.assertIn("sonuç", text)
        self.assertNotIn("dizi/scroll/pc_surf'a yapışma", rd.SYSTEM_PROMPT)
        self.assertNotIn("en az 1–2 farklı blok", rd.SYSTEM_PROMPT)
        self.assertNotIn("18–26 mikro", rd.SYSTEM_PROMPT)
        self.assertNotIn("bütün günü sadece salonda geçirme", text)
        self.assertNotIn("18:00", rd.SYSTEM_PROMPT)

    def test_prompt_carries_now_stock_media_and_remaining_day(self):
        world = dict(rd.DEFAULT_WORLD)
        world["now_min"] = 16 * 60 + 50
        world["now_clock"] = "16:50"
        world["plan_scope"] = "remaining"
        world["food_stock"] = [{"item": "patlıcan", "portions": 1}]
        world["media"] = {"book": {"title": "Kıyı Defteri", "page": 0, "total_pages": 312}}
        world["career"] = {
            "status": "employed",
            "shift": "gece",
            "description": "Gece gelen kayıtları ayıklar.",
        }
        prompt = json.loads(rd.build_user_prompt(CHAR, "2026-12-28", world, "dün", CATALOG, []))
        self.assertEqual(prompt["world"]["now_clock"], "16:50")
        self.assertEqual(prompt["world"]["food_stock"][0]["item"], "patlıcan")
        self.assertEqual(prompt["world"]["media"]["book"]["page"], 0)
        self.assertEqual(prompt["world"]["career"]["description"], "Gece gelen kayıtları ayıklar.")
        self.assertIn("kalan", json.dumps(prompt, ensure_ascii=False).lower())
        remaining = json.dumps(prompt, ensure_ascii=False).lower()
        self.assertIn("uyan", remaining)
        self.assertIn("yalnız uyku", remaining)

    def test_invented_fatigue_is_retried_then_accepted(self):
        tired = good_blocks()
        for b in tired:
            b["note"] = "Sakin bir blok."
        tired[-1]["note"] = "Günün yorgunluğunu atmak için erken yatıyorum."
        honest = good_blocks()
        for b in honest:
            b["note"] = "Sakin bir blok."
        honest[-1]["note"] = "Günü kapatıp yatıyorum."
        world = dict(rd.DEFAULT_WORLD)
        world["body_now"] = {"energy": 100, "hunger": 60}
        world["sleep_debt_min"] = 0
        client = FakeClient([as_reply(tired), as_reply(honest)])
        wire, meta = rd.plan(CHAR, "2026-11-26", world, "", CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(meta["attempts"], 2)
        self.assertIn("yorgun", client.users[1].lower())
        self.assertEqual(wire["blocks"][-1]["note"], "Günü kapatıp yatıyorum.")

    def test_early_wake_sleep_reason_is_retried_when_rested(self):
        copied = good_blocks()
        for b in copied:
            b["note"] = "Sakin bir blok."
        copied[-1]["note"] = "Erken kalktığım için huzurlu bir uykuyla günü bitiriyorum."
        honest = good_blocks()
        for b in honest:
            b["note"] = "Sakin bir blok."
        honest[-1]["note"] = "Günü kapatıp yatıyorum."
        world = dict(rd.DEFAULT_WORLD)
        world["body_now"] = {"energy": 100, "hunger": 60}
        world["sleep_debt_min"] = 0
        world["illness"] = 10
        world["health"] = 80
        client = FakeClient([as_reply(copied), as_reply(honest)])
        wire, meta = rd.plan(CHAR, "2026-11-26", world, "", CATALOG, client)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(meta["attempts"], 2)
        self.assertIn("sebep", client.users[1].lower())
        self.assertEqual(wire["blocks"][-1]["note"], "Günü kapatıp yatıyorum.")

    def test_cache_skips_same_day_llm_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "agenda.json"
            out.write_text(json.dumps({"day": "2026-11-26", "agent_id": "a", "seed": "s", "blocks": good_blocks()}), encoding="utf-8")
            out.with_suffix(".meta.json").write_text(json.dumps({"source": "llm"}), encoding="utf-8")
            self.assertTrue(rd.already_planned(out, "2026-11-26"))
            self.assertFalse(rd.already_planned(out, "2026-11-27"))
            out.with_suffix(".meta.json").write_text(json.dumps({"source": "fixture"}), encoding="utf-8")
            self.assertFalse(rd.already_planned(out, "2026-11-26"))


class SessionTests(unittest.TestCase):
    CAST = json.loads((ROOT / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))["agents"]

    def setUp(self):
        import session_writer as sw
        import validate_session as vs
        self.sw = sw
        self.vs = vs
        self.char = self.CAST[0]
        self.peer = sw.pick_peer(self.char, self.CAST, "2026-11-28")
        self.chat_block = {"start_min": 700, "dur_min": 60, "intent": "social_pm", "ai": "chat", "atoms": ["tel_chat", "dizi"]}
        self.surf_block = {"start_min": 600, "dur_min": 60, "intent": "surf", "ai": "surf", "atoms": ["pc_surf", "mail"]}

    def test_irl_denied_in_validator(self):
        pack = {"kind": "chat", "hud_line": "x", "agent_id": "a", "chat_with": "b",
                "chat_turns": [{"role": "self", "text": "yarın kahve içelim mi, buluşalım"}]}
        errs = self.vs.validate(pack)
        self.assertTrue(any(e.startswith("irl_denied") for e in errs), errs)

    def test_online_chat_passes(self):
        pack = {"kind": "chat", "hud_line": "dm: plan", "agent_id": "a", "chat_with": "b",
                "chat_turns": [{"role": "self", "text": "dizinin son bölümü çok iyiydi"}]}
        self.assertEqual(self.vs.validate(pack), [])

    def test_peer_never_self_and_deterministic(self):
        for c in self.CAST:
            p = self.sw.pick_peer(c, self.CAST, "2026-11-28")
            self.assertNotEqual(p["agent_id"], c["agent_id"])
            self.assertEqual(p, self.sw.pick_peer(c, self.CAST, "2026-11-28"))

    def test_chat_llm_success(self):
        reply = json.dumps({"hud_line": "dm: dizi tartışması", "chat_turns": [
            {"role": "other", "text": "son bölümü gördün mü?"},
            {"role": "self", "text": "gördüm, sonu beklemediğim kadar kötüydü"}]})
        pack, meta = self.sw.generate(self.char, "2026-11-28", self.chat_block, "", {}, FakeClient([reply]), self.peer)
        self.assertEqual(meta["source"], "llm")
        self.assertEqual(pack["chat_with"], self.peer["agent_id"])
        self.assertEqual(self.vs.validate(pack), [])

    def test_surf_irl_retry_then_pending(self):
        bad = json.dumps({"hud_line": "forum", "surf_lines": ["yarın kafeye gel"]})
        client = FakeClient([bad, bad])
        pack, meta = self.sw.generate(self.char, "2026-11-28", self.surf_block, "", {}, client, None)
        self.assertIsNone(pack)
        self.assertEqual(meta["source"], "pending")
        self.assertEqual(meta["attempts"], 2)

    def test_no_client_pending(self):
        pack, meta = self.sw.generate(self.char, "2026-11-28", self.surf_block, "", {}, None, None)
        self.assertIsNone(pack)
        self.assertEqual(meta["source"], "pending")
        self.assertEqual(meta["reason"], "no_llm_config")

    def test_no_content_guardrail_in_surf_prompt(self):
        # Kullanıcı kararı: surf'te içerik guardrail'i yok (arama serbest)
        self.assertNotIn("GUARDRAIL", self.sw.SESSION_SYSTEM.upper())
        self.assertNotIn("siyasi", self.sw.SESSION_SYSTEM.lower())

    def test_surf_prompt_includes_orders(self):
        user = self.sw.build_prompt(
            "surf", self.char, "2026-11-28", self.surf_block, "", None, {},
            [], world_state={
                "orders": [{
                    "id": "ord-1", "item": "Yapboz", "kind": "item",
                    "status": "kapida", "day": "2026-11-28",
                }],
            },
        )
        payload = json.loads(user)
        self.assertTrue(any(r.get("status") == "kapida" for r in payload["state"]["orders"]), payload["state"])

    def test_surf_invented_cargo_is_pending(self):
        bad = json.dumps({
            "hud_line": "kargo takibi",
            "surf_lines": ["Yapboz kargosu yolda görünüyor", "teslimat saatine bakıyorum"],
        })
        pack, meta = self.sw.generate(
            self.char, "2026-11-28", self.surf_block, "", {},
            FakeClient([bad, bad]), None, world_state={"orders": []},
        )
        self.assertIsNone(pack)
        self.assertEqual(meta["source"], "pending")
        self.assertTrue(any("invented_order" in e for e in meta.get("errors") or []), meta)

    def test_surf_fish_called_cat_is_pending(self):
        bad = json.dumps({
            "hud_line": "kedi videosu",
            "surf_lines": ["Mırnav klasik kedi gibi bakıyor", "mama kabı boş kalmış"],
        })
        pack, meta = self.sw.generate(
            self.char, "2026-11-28", self.surf_block, "", {},
            FakeClient([bad, bad]), None,
            world_state={"pet": {"name": "Mırnav", "species": "balık", "alive": True}},
        )
        self.assertIsNone(pack)
        self.assertEqual(meta["source"], "pending")
        self.assertTrue(any("invented_pet" in e for e in meta.get("errors") or []), meta)

    def test_chat_invented_cargo_is_pending(self):
        bad = json.dumps({
            "hud_line": "dm: yapboz",
            "chat_turns": [
                {"role": "self", "text": "Yapboz kargosu geldi, az önce teslim aldım."},
                {"role": "other", "text": "hayırlı olsun"},
            ],
        })
        pack, meta = self.sw.generate(
            self.char, "2026-11-28", self.chat_block, "", {},
            FakeClient([bad, bad]), self.peer, world_state={"orders": []},
        )
        self.assertIsNone(pack)
        self.assertEqual(meta["source"], "pending")
        self.assertTrue(any("invented_order" in e for e in meta.get("errors") or []), meta)


class BudgetTests(unittest.TestCase):
    """Günlük LLM istek bütçesi (§11.5, Pasifik sıfırlama)."""

    def setUp(self):
        import budget as bg
        self.bg = bg
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "budget.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_consume_and_exhaust(self):
        b = self.bg.DailyBudget(self.path, limit=3)
        self.assertEqual(b.remaining(), 3)
        self.assertTrue(b.try_consume("dm"))
        self.assertTrue(b.try_consume("dm"))
        self.assertTrue(b.try_consume("director"))
        self.assertEqual(b.remaining(), 0)
        self.assertFalse(b.try_consume("dm"))
        with self.assertRaises(self.bg.BudgetExhaustedError):
            b.consume_or_raise("dm")
        b.record_usage(100, 20, 120)
        snap = b.snapshot()
        self.assertEqual(snap["tokens"]["total"], 120)
        self.assertEqual(snap["by_category"]["dm"], 2)

    def test_pacific_midnight_rollover(self):
        from datetime import datetime, timezone
        b = self.bg.DailyBudget(self.path, limit=2)
        t1 = datetime(2026, 11, 29, 7, 59, tzinfo=timezone.utc)  # 23:59 PST (28 Kas)
        t2 = datetime(2026, 11, 29, 8, 1, tzinfo=timezone.utc)   # 00:01 PST (29 Kas)
        self.assertTrue(b.try_consume("dm", now=t1))
        self.assertTrue(b.try_consume("dm", now=t1))
        self.assertEqual(b.remaining(now=t1), 0)
        self.assertEqual(b.remaining(now=t2), 2)


class SocialStateTests(unittest.TestCase):
    """Bond, aşama, T14 decay, açık konular, tekrar kontrolü ve 30 gün budama."""

    def setUp(self):
        import social_state as ss
        self.ss = ss
        self.tmp = tempfile.TemporaryDirectory()
        self.state = ss.SocialState(Path(self.tmp.name) / "social.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_bond_stages(self):
        self.assertEqual(self.ss.bond_stage(-11), "cold")
        self.assertEqual(self.ss.bond_stage(-10), "stranger")
        self.assertEqual(self.ss.bond_stage(9), "stranger")
        self.assertEqual(self.ss.bond_stage(10), "acquaintance")
        self.assertEqual(self.ss.bond_stage(29), "acquaintance")
        self.assertEqual(self.ss.bond_stage(30), "friend")
        self.assertEqual(self.ss.bond_stage(59), "friend")
        self.assertEqual(self.ss.bond_stage(60), "close")
        self.assertEqual(self.ss.bond_stage(89), "close")
        self.assertEqual(self.ss.bond_stage(90), "sırdaş")

    def test_host_reply_cap_and_tone_clip(self):
        for _ in range(5):
            self.state.record_mutual_reply("a", "b", "2026-11-29", response_delay_min=5.0)
        self.assertEqual(self.state.bond_of("a", "b"), 0)  # yanıt tek başına bağı şişirmez
        self.state.apply_tone("a", "b", "warm", custom_delta=20)
        self.assertEqual(self.state.bond_of("a", "b"), 8)  # ±8 tavanı
        self.state.apply_tone("a", "b", "hurt")
        self.assertEqual(self.state.bond_of("a", "b"), 3)  # 8-5=3

    def test_t14_bond_decay_stops_at_minus_20(self):
        self.state.mark_contact("a", "b", "2026-11-01")
        p = self.state.get_pair("a", "b")
        p["bond"] = -18
        p["unanswered_since_day"] = None
        # 7 gün sonra: -19
        self.state.apply_daily_decay("2026-11-08")
        self.assertEqual(self.state.bond_of("a", "b"), -19)
        # 8 gün sonra: -20
        self.state.apply_daily_decay("2026-11-09")
        self.assertEqual(self.state.bond_of("a", "b"), -20)
        # 9 gün sonra: -20'de durur
        self.state.apply_daily_decay("2026-11-10")
        self.assertEqual(self.state.bond_of("a", "b"), -20)

    def test_open_loops_max_three_and_close(self):
        topics = [
            "kira ödemesi beş gün sonra",
            "bilim kurgu dizisi final bölümü",
            "yeni kahve makinesi siparişi",
            "gece forum tartışması sonucu",
        ]
        for t in topics:
            self.state.add_open_loop("a", "b", t)
        # aynı konu tekrar eklenirse dedupe olmalı
        self.state.add_open_loop("a", "b", "gece forum tartışması sonucu")
        loops = self.state.get_pair("a", "b")["open_loops"]
        self.assertEqual(len(loops), 3)
        self.assertTrue(self.state.close_open_loop("a", "b", "kahve makinesi"))
        self.assertEqual(len(self.state.get_pair("a", "b")["open_loops"]), 2)

    def test_expired_open_loops_do_not_fill_quota_or_prompt(self):
        topics = [
            "kira ödemesi beş gün sonra",
            "bilim kurgu dizisi final bölümü",
            "yeni kahve makinesi siparişi",
        ]
        for t in topics:
            self.state.add_open_loop("a", "b", t, since_day="2026-11-01")
        self.state.expire_open_loops("a", "b", "2026-11-20")
        self.assertEqual(self.state.open_loop_topics("a", "b"), [])
        self.state.add_open_loop("a", "b", "hafta sonu konser bileti", since_day="2026-11-20")
        self.state.add_open_loop("a", "b", "iş görüşmesi sonucu", since_day="2026-11-20")
        self.state.add_open_loop("a", "b", "kargo teslim saati", since_day="2026-11-20")
        self.assertEqual(
            self.state.open_loop_topics("a", "b"),
            ["hafta sonu konser bileti", "iş görüşmesi sonucu", "kargo teslim saati"],
        )

    def test_daily_hurt_count_pruned_with_old_records(self):
        p = self.state.get_pair("a", "b")
        p["daily_hurt_count"] = {"2026-10-01": 2, "2026-11-25": 1}
        self.state.prune_old_records("2026-11-29")
        self.assertEqual(p["daily_hurt_count"], {"2026-11-25": 1})

    def test_repetition_detection(self):
        self.state.remember_message("Ben de yeni kendime geldim gece uzun olacak", is_opening=False)
        hit = self.state.check_repetition("ben de yeni kendime geldim gece uzun olacak!", is_opening=False)
        self.assertIsNotNone(hit)
        self.assertIsNone(self.state.check_repetition("kira için bütçeyi tekrar hesapladım", is_opening=False))

    def test_repetition_pool_is_per_agent(self):
        phrase = "Ben de yeni kendime geldim gece uzun olacak"
        self.state.remember_message(phrase, agent_id="a")
        self.assertIsNotNone(self.state.check_repetition(phrase, agent_id="a"))
        self.assertIsNone(self.state.check_repetition(phrase, agent_id="b"))

    def test_prune_30_days(self):
        self.state.add_episode("a", "2026-10-01", 600, "dm", "eski olay")
        self.state.add_episode("a", "2026-11-25", 600, "dm", "yeni olay")
        removed = self.state.prune_old_records("2026-11-29")
        self.assertEqual(removed, 1)
        self.assertEqual(len(self.state.get_agent("a")["episodes"]), 1)


class MessagingTests(unittest.TestCase):
    """Oturum tabanlı asenkron DM motoru (§11.3, messaging.py)."""
    CAST = json.loads((ROOT / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))["agents"]

    def setUp(self):
        import budget as bg
        import messaging as ms
        import social_state as ss
        self.bg = bg
        self.ms = ms
        self.ss = ss
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "threads"
        self.out = Path(self.tmp.name) / "sessions"
        self.social = ss.SocialState(Path(self.tmp.name) / "social.json")
        self.budget = bg.DailyBudget(Path(self.tmp.name) / "budget.json", limit=100)
        self.a, self.b = self.CAST[0], self.CAST[3]
        self.agenda = {"blocks": good_blocks()}

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def reply(channel, actions):
        return json.dumps({"channel": channel, "actions": actions}, ensure_ascii=False)

    def test_base_sessions_skip_sleep(self):
        rng = self.ms.seed_rng("2026-11-29", "a")
        mins = self.ms.base_sessions_for_day("a", "2026-11-29", self.agenda, rng, 0.7)
        self.assertTrue(len(mins) >= 1)
        self.assertTrue(all(self.ms.activity_mode(self.agenda, m) != "sleep" for m in mins))
        self.assertEqual(mins, sorted(mins))

    def test_channel_options_sleep_and_pc(self):
        self.assertEqual(self.ms.channel_options(self.agenda, 1380), [])  # uyku
        self.assertEqual(self.ms.channel_options(self.agenda, 980), ["phone"])
        self.assertEqual(self.ms.channel_options(self.agenda, 620), ["phone", "pc"])

    def test_validate_rules_and_caps(self):
        cand = {self.b["agent_id"], "desp-x"}
        ok, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "new", "to": self.b["agent_id"], "text": "selam"}]},
            "me", cand, set(),
        )
        self.assertEqual(errs, [])
        self.assertEqual(len(ok["actions"]), 1)
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "new", "to": "uydurma", "text": "x"}]}, "me", cand, set(),
        )
        self.assertTrue(any("to_not_candidate" in e for e in errs), errs)
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "reply", "to": self.b["agent_id"], "text": "x"}]}, "me", cand, set(),
        )
        self.assertTrue(any("reply_without_inbox" in e for e in errs), errs)
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "new", "to": self.b["agent_id"], "text": "selam"}]},
            "me", cand, {self.b["agent_id"]},
        )
        self.assertTrue(any("unread_from_peer_must_reply" in e for e in errs), errs)
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "new", "to": self.b["agent_id"], "text": "dışarı çıkalım mı"}]},
            "me", cand, set(),
        )
        self.assertTrue(any("irl_denied" in e for e in errs), errs)
        _, errs = self.ms.validate_actions(
            {"channel": "pc", "actions": []}, "me", cand, set(), channels_ok={"phone"},
        )
        self.assertIn("channel:not_available:pc", errs)
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "new", "to": self.b["agent_id"], "text": "selam"}]},
            "me", cand, set(), allow_new=False,
        )
        self.assertTrue(any("new_not_allowed" in e for e in errs), errs)
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "reply", "to": self.b["agent_id"], "text": "tamam"}]},
            "me", cand, {self.b["agent_id"]},
            pair_turns_today={self.ms.pair_key("me", self.b["agent_id"]): self.ms.MAX_TURNS_PER_PAIR_DAY},
        )
        self.assertTrue(any("pair_turns_cap" in e for e in errs), errs)
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "reply", "to": self.b["agent_id"], "text": "tamam"}]},
            "me", cand, {self.b["agent_id"]},
            sent_today=self.ms.MAX_MSGS_PER_AGENT_DAY,
        )
        self.assertTrue(any("agent_daily_cap" in e for e in errs), errs)

    def test_photo_promise_requires_image_query(self):
        peer = self.b["agent_id"]
        cand = {peer}
        tease = "Az sonra foto atarım kurulum bitince"
        self.assertTrue(self.ms.is_photo_tease(tease))
        self.assertTrue(self.ms.is_photo_tease("atıyorum şimdi fotoyu bekle"))
        self.assertTrue(self.ms.is_photo_tease("bitince fotoğrafını atarım hemen"))
        self.assertFalse(self.ms.is_photo_tease("kurulum bitti ekran görüntüsü atmayacağım"))
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{"type": "new", "to": peer, "text": tease}]},
            "me", cand, set(),
        )
        self.assertTrue(any("photo_promise_no_image" in e for e in errs), errs)
        ok, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Bak kurulum bitti, foto bu",
                "image_query": "wooden trebuchet model on table",
            }]},
            "me", cand, set(),
        )
        self.assertEqual(errs, [])
        self.assertEqual(ok["actions"][0]["image_query"], "wooden trebuchet model on table")
        ok2, errs2 = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer, "text": "kurulum bitti sonunda",
            }]},
            "me", cand, set(),
        )
        self.assertEqual(errs2, [])
        self.assertIsNone(ok2["actions"][0]["image_query"])

    def test_invented_cargo_dm_is_rejected(self):
        """Eşya siparişi yokken kargo geldi demek reddedilir."""
        peer = self.b["agent_id"]
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Yapboz kargosu geldi, az önce teslim aldım.",
            }]},
            "me", {peer}, set(),
            world_state={"orders": []},
        )
        self.assertTrue(any("invented_order" in e for e in errs), errs)
        ok, errs_ok = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Yapboz kargosu geldi, az önce teslim aldım.",
            }]},
            "me", {peer}, set(),
            world_state={"orders": [{
                "id": "ord-1", "item": "Yapboz", "kind": "item", "status": "teslim",
            }]},
        )
        self.assertEqual(errs_ok, [])
        self.assertEqual(len(ok["actions"]), 1)

    def test_fish_called_cat_or_mama_is_rejected(self):
        """Balık kediye çevrilmez; yem yerine mama denmez."""
        peer = self.b["agent_id"]
        fish = {"pet": {"name": "Mırnav", "species": "balık", "alive": True}}
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Klasik kedi işte, mamayı görünce keyfi geldi.",
            }]},
            "me", {peer}, set(),
            world_state=fish,
        )
        self.assertTrue(any("invented_pet" in e for e in errs), errs)
        ok, errs_ok = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Mırnav yemini yedi, akvaryum sakin.",
            }]},
            "me", {peer}, set(),
            world_state=fish,
        )
        self.assertEqual(errs_ok, [])
        self.assertEqual(len(ok["actions"]), 1)
        cat = {"pet": {"name": "Pamuk", "species": "kedi", "alive": True}}
        ok_cat, errs_cat = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Klasik kedi işte, mamayı görünce keyfi geldi.",
            }]},
            "me", {peer}, set(),
            world_state=cat,
        )
        self.assertEqual(errs_cat, [])
        self.assertEqual(len(ok_cat["actions"]), 1)

    def test_peer_fish_called_cat_is_rejected(self):
        """Karşı tarafın balığı da kedi diye yazılmaz."""
        peer = self.b["agent_id"]
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Klasik kedi işte, neyi beğenmiş ki?",
            }]},
            "me", {peer}, set(),
            world_state={"pet": None},
            peer_pets={peer: {"name": "Mırnav", "species": "balık", "alive": True}},
            recent_texts=["Mırnav'ın yeni sarayını merak ediyorum."],
        )
        self.assertTrue(any("invented_pet" in e for e in errs), errs)

    def test_fish_cat_photo_is_rejected(self):
        peer = self.b["agent_id"]
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "new", "to": peer,
                "text": "Al bak bakalım tipine.",
                "image_query": "orange cat sitting on a throne",
            }]},
            "me", {peer}, set(),
            world_state={"pet": {"name": "Mırnav", "species": "balık", "alive": True}},
        )
        self.assertTrue(any("invented_pet" in e for e in errs), errs)

    def test_aleykum_reply_without_selamun_is_rejected(self):
        """Aleykümselam yalnız selamün aleyküm karşılığıdır."""
        peer = self.b["agent_id"]
        _, errs = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "reply", "to": peer,
                "text": "Aleykümselam, nasılsın?",
            }]},
            "me", {peer}, {peer},
            last_inbox_text={peer: "Günaydın, uyandın mı?"},
        )
        self.assertTrue(any("aleykum_misuse" in e for e in errs), errs)
        ok, errs_ok = self.ms.validate_actions(
            {"channel": "phone", "actions": [{
                "type": "reply", "to": peer,
                "text": "Aleykümselam, iyiyim.",
            }]},
            "me", {peer}, {peer},
            last_inbox_text={peer: "Selamün aleyküm, müsait misin?"},
        )
        self.assertEqual(errs_ok, [])
        self.assertEqual(len(ok["actions"]), 1)

    def test_engine_reply_chain_and_bond_and_timeline(self):
        a_id, b_id = self.a["agent_id"], self.b["agent_id"]
        cast2 = [self.a, self.b]
        agendas = {a_id: self.agenda, b_id: self.agenda}
        client = FakeClient([
            self.reply("pc", [{"type": "new", "to": b_id, "text": "dizinin son bölümü çok iyiydi",
                               "tone": "warm", "close_thread": False, "open_loop_add": "dizi finali"}]),
            self.reply("phone", [{"type": "reply", "to": a_id, "text": "sonunu hiç beklemiyordum cidden",
                                  "tone": "warm", "close_thread": True}]),
        ])
        eng = self.ms.SessionEngine(
            "2026-11-29", cast2, agendas, client, self.root, self.social, self.budget, self.out,
        )
        eng._queue.clear()
        # A 620'de (pc bloğu) başlatsın
        eng.schedule_session(620, a_id, "base")
        # should_initiate kesin True olsun diye tek seferlik rng ayarı
        orig = self.ms.should_initiate
        self.ms.should_initiate = lambda *args, **kwargs: True
        try:
            ran = eng.step_to(620)
            self.assertEqual(ran[0]["status"], "sent")
            self.assertEqual(ran[0]["channel"], "pc")
            # B'ye reply oturumu kuyruğa eklenmiş olmalı (veya manuel tetik)
            if eng.pending_events() == 0:
                eng.schedule_session(630, b_id, "reply")
            eng.step_to(1439)
        finally:
            self.ms.should_initiate = orig

        msgs = self.ms.load_all_messages(self.root)
        self.assertEqual(len(msgs), 2)
        self.assertTrue(msgs[0]["read"])  # B okudu
        self.assertGreater(self.social.bond_of(a_id, b_id), 0)  # bond arttı
        self.assertEqual(self.social.open_loop_topics(a_id, b_id), ["dizi finali"])
        # Episode: gönderenin adı yazılır, ham agent_id basılmaz
        dm_eps = [e for e in self.social.get_agent(a_id)["episodes"] if e["kind"] == "dm"]
        self.assertTrue(dm_eps)
        self.assertTrue(dm_eps[0]["text"].startswith(self.a["name"]), dm_eps[0]["text"])
        self.assertIn(self.b["name"], dm_eps[0]["text"])
        self.assertFalse(dm_eps[0]["text"].startswith(f"{self.b['name']}: "), dm_eps[0]["text"])
        self.assertNotIn(b_id, dm_eps[0]["text"])
        # Kanal kodu metne basılmaz (UI'da İngilizce "phone/pc" görünmesin); alan olarak taşınır.
        self.assertNotIn("(phone)", dm_eps[0]["text"])
        self.assertIn(dm_eps[0].get("channel"), ("phone", "pc"))
        tl_a = eng.timeline_for(a_id)
        self.assertEqual(len(tl_a), 1)
        self.assertEqual(tl_a[0]["pose"], "pc_surf")
        self.assertNotIn("text", tl_a[0])  # §11.1 metin yok

    def test_failed_session_keeps_inbox_unread_k10(self):
        a_id, b_id = self.a["agent_id"], self.b["agent_id"]
        cast2 = [self.a, self.b]
        agendas = {a_id: self.agenda, b_id: self.agenda}
        self.ms._save_message({
            "id": "m1", "day": "2026-11-29", "minute": 600, "author": a_id, "to": b_id,
            "channel": "phone", "text": "selam orada mısın", "read": False,
        }, self.root)
        bad = self.reply("phone", [{"type": "reply", "to": "desp-zz", "text": "x"}])
        eng = self.ms.SessionEngine(
            "2026-11-29", cast2, agendas, FakeClient([bad, bad]), self.root, self.social, self.budget,
        )
        eng._queue.clear()
        eng.schedule_session(700, b_id, "reply")
        ran = eng.step_to(700)
        self.assertIn(ran[0]["status"], ("pending", "content_rejected"))
        msgs = self.ms.load_all_messages(self.root)
        self.assertEqual(len(msgs), 1)
        self.assertFalse(msgs[0]["read"])  # K10: okunmamış kalır

    def test_pair_cap_skips_llm_marks_capped_read(self):
        """Çift 15/15 ve başka hedef yoksa LLM yok; tavanlı inbox okundu (kilit yok)."""
        a_id, b_id = self.a["agent_id"], self.b["agent_id"]
        cast2 = [self.a, self.b]
        agendas = {a_id: self.agenda, b_id: self.agenda}
        self.ms._save_message({
            "id": "m1", "day": "2026-11-29", "minute": 600, "author": a_id, "to": b_id,
            "channel": "phone", "text": "selam", "read": False,
        }, self.root)
        client = FakeClient([])  # complete çağrılırsa RuntimeError
        eng = self.ms.SessionEngine(
            "2026-11-29", cast2, agendas, client, self.root, self.social, self.budget,
        )
        eng.pair_turns[self.ms.pair_key(a_id, b_id)] = self.ms.MAX_TURNS_PER_PAIR_DAY
        eng._queue.clear()
        eng.schedule_session(700, b_id, "reply")
        ran = eng.step_to(700)
        self.assertEqual(ran[0]["status"], "skipped_pair_cap")
        self.assertEqual(client.users, [])
        msgs = self.ms.load_all_messages(self.root)
        self.assertTrue(msgs[0]["read"])

    def test_mixed_inbox_cap_does_not_block_other_reply(self):
        """Bir peer tavan doluysa diğerinin mesajı yanıtlanır; tavanlı okunmamış kalır."""
        a_id, b_id = self.a["agent_id"], self.b["agent_id"]
        c = {
            "agent_id": "desp-cast-03", "name": "Lara", "archetype": "x",
            "blurb": "", "traits": {"sociability": 0.5}, "digest": "",
        }
        cast3 = [self.a, self.b, c]
        agendas = {a_id: self.agenda, b_id: self.agenda, c["agent_id"]: self.agenda}
        self.ms._save_message({
            "id": "m-cap", "day": "2026-11-29", "minute": 600, "author": a_id, "to": b_id,
            "channel": "phone", "text": "tavanlik", "read": False,
        }, self.root)
        self.ms._save_message({
            "id": "m-ok", "day": "2026-11-29", "minute": 610, "author": c["agent_id"], "to": b_id,
            "channel": "phone", "text": "merhaba", "read": False,
        }, self.root)
        good = self.reply("phone", [{"type": "reply", "to": c["agent_id"], "text": "selam lara", "tone": "warm"}])
        client = FakeClient([good])
        eng = self.ms.SessionEngine(
            "2026-11-29", cast3, agendas, client, self.root, self.social, self.budget,
        )
        eng.pair_turns[self.ms.pair_key(a_id, b_id)] = self.ms.MAX_TURNS_PER_PAIR_DAY
        eng._queue.clear()
        eng.schedule_session(700, b_id, "reply")
        ran = eng.step_to(700)
        self.assertEqual(ran[0]["status"], "sent")
        msgs = {m["id"]: m for m in self.ms.load_all_messages(self.root)}
        self.assertFalse(msgs["m-cap"]["read"])
        self.assertTrue(msgs["m-ok"]["read"])

    def test_budget_exhausted_skips_session_k10(self):
        a_id, b_id = self.a["agent_id"], self.b["agent_id"]
        cast2 = [self.a, self.b]
        agendas = {a_id: self.agenda, b_id: self.agenda}
        self.ms._save_message({
            "id": "m1", "day": "2026-11-29", "minute": 600, "author": a_id, "to": b_id,
            "channel": "phone", "text": "selam", "read": False,
        }, self.root)
        empty_budget = self.bg.DailyBudget(Path(self.tmp.name) / "b0.json", limit=0)
        client = FakeClient([self.reply("phone", [{"type": "reply", "to": a_id, "text": "ok"}])])
        eng = self.ms.SessionEngine(
            "2026-11-29", cast2, agendas, client, self.root, self.social, empty_budget,
        )
        eng._queue.clear()
        eng.schedule_session(700, b_id, "reply")
        ran = eng.step_to(700)
        self.assertEqual(ran[0]["status"], "skipped_budget")
        self.assertEqual(client.users, [])


class MemorySummarizerTests(unittest.TestCase):
    """M8 günlük özetleyici (§11.4)."""
    CAST = json.loads((ROOT / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))["agents"]

    def setUp(self):
        import budget as bg
        import memory_summarizer as ms_sum
        import social_state as ss
        self.bg = bg
        self.ms_sum = ms_sum
        self.tmp = tempfile.TemporaryDirectory()
        self.social = ss.SocialState(Path(self.tmp.name) / "social.json")
        self.budget = bg.DailyBudget(Path(self.tmp.name) / "budget.json", limit=10)
        self.a, self.b = self.CAST[0], self.CAST[3]

    def tearDown(self):
        self.tmp.cleanup()

    def test_summarize_updates_digest_and_bond_note(self):
        msgs = [{"day": "2026-11-29", "minute": 700, "author": self.a["agent_id"],
                 "to": self.b["agent_id"], "text": "kira meselesini konuştuk"}]
        reply = json.dumps({
            "digest": "Bugün Ege ile kira stresini konuştu, akşam kitap okuyup dinlendi.",
            "bond_notes": {self.b["agent_id"]: "Ege ile arası iyi. Kira konusunda dertleştiler."},
            "pair_summaries": {self.b["agent_id"]: "Kira ve akşam planları konuşuldu."},
            "open_loops_add": {self.b["agent_id"]: ["kira ödemesi 5 gün sonra"]},
        }, ensure_ascii=False)
        res = self.ms_sum.summarize_agent_day(
            "2026-11-29", self.a, msgs, ["kira hesaplama"], self.social, FakeClient([reply]), self.budget,
        )
        self.assertEqual(res["status"], "done")
        self.assertIn("kira stresini", self.social.get_digest(self.a["agent_id"]))
        self.assertIn("Ege ile arası iyi", self.social.get_bond_note(self.a["agent_id"], self.b["agent_id"]))
        self.assertEqual(
            self.social.open_loop_topics(self.a["agent_id"], self.b["agent_id"]),
            ["kira ödemesi 5 gün sonra"],
        )

    def test_summarize_fail_keeps_old_digest_k10(self):
        self.social.set_digest(self.a["agent_id"], "2026-11-28", "Eski geçerli özet.")
        res = self.ms_sum.summarize_agent_day(
            "2026-11-29", self.a, [], [], self.social, FakeClient(["bad", "bad"]), self.budget,
        )
        self.assertEqual(res["status"], "pending")
        self.assertEqual(self.social.get_digest(self.a["agent_id"]), "Eski geçerli özet.")

    def test_summarize_prompt_omits_expired_open_loops(self):
        a_id, b_id = self.a["agent_id"], self.b["agent_id"]
        self.social.add_open_loop(a_id, b_id, "eski kira konusu", since_day="2026-11-01")
        self.social.expire_open_loops(a_id, b_id, "2026-11-29")
        self.social.add_open_loop(a_id, b_id, "yeni konser bileti", since_day="2026-11-29")
        reply = json.dumps({
            "digest": "Bugün kısa konuştu.",
            "bond_notes": {},
            "pair_summaries": {b_id: "Kısa konuşma."},
        }, ensure_ascii=False)
        client = FakeClient([reply])
        msgs = [{"day": "2026-11-29", "minute": 700, "author": a_id, "to": b_id, "text": "selam nasılsın"}]
        res = self.ms_sum.summarize_agent_day(
            "2026-11-29", self.a, msgs, [], self.social, client, self.budget,
        )
        self.assertEqual(res["status"], "done")
        self.assertTrue(client.users)
        blob = client.users[0]
        self.assertIn("yeni konser bileti", blob)
        self.assertNotIn("eski kira konusu", blob)


class WorldSimTests(unittest.TestCase):
    """M9/M10 ekonomi, kurgusal sipariş, keşif, vitality ve ölüm (T5, T6, T10, T11, T12)."""

    LIVED_AGENDA = {
        "blocks": [
            {"start_min": 430, "dur_min": 30, "intent": "uyanma", "atoms": ["yika"]},
            {"start_min": 480, "dur_min": 40, "intent": "kahvalti", "atoms": ["ye_masa"]},
            {"start_min": 900, "dur_min": 90, "intent": "leisure", "atoms": ["pc_surf", "dizi"]},
            {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"]},
        ]
    }

    def setUp(self):
        import world_sim as ws
        self.ws = ws
        self.tmp = tempfile.TemporaryDirectory()
        self.world = ws.WorldState(Path(self.tmp.name) / "world.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_t10_fictional_order_balance_check_and_holdis_delivery(self):
        ag = self.world.get_agent("a1", "Mira", "socialite")
        self.assertEqual(ag["money"], 12000)
        # Bakiye aşımı reddedilir
        bad = self.world.place_order("a1", "2026-11-29", "KuzeyPazar", "Antika Lamba", 99999)
        self.assertEqual(bad["status"], "rejected_insufficient_funds")
        self.assertEqual(ag["money"], 12000)
        # Geçerli sipariş
        ok = self.world.place_order("a1", "2026-11-29", "KuzeyPazar", "Bitki Çayı Seti", 350)
        self.assertEqual(ok["status"], "ordered")
        self.assertEqual(ag["money"], 11650)
        self.assertEqual(ok["order"]["delivery_spot"], "HolDis")
        # Ertesi gün kapı varışı yaşanan dakikada; teslim yalnız Take ack ile
        self.world.step_day("a1", "2026-11-30", avg_needs=80)
        self.world.apply_due_lived_actions("a1", "2026-11-30", 1439, agenda=self.LIVED_AGENDA)
        self.assertEqual(ag["orders"][0]["status"], "kapida")
        prompt_orders = self.ws.WorldState.orders_for_prompt(ag, "2026-11-30")
        self.assertTrue(any(r.get("status") == "kapida" for r in prompt_orders), prompt_orders)
        self.world.ack_door_take("a1", "2026-11-30", parcel=True, minute=500)
        self.assertEqual(ag["orders"][0]["status"], "teslim")

    def test_t5_rent_overdue_builds_debt_and_lowers_mood_vitality(self):
        ag = self.world.get_agent("a1", "Mira", "socialite")
        ag["money"] = 1500  # yemek almaya yeter ama 5000 kiraya yetmez
        ag["rent_due_in_days"] = 1
        start_vit = ag["vitality"]
        for d in range(1, 9):
            self.world.step_day("a1", f"2026-11-{d:02d}", avg_needs=50)
        self.assertGreaterEqual(ag["rent_overdue_days"], 7)
        self.assertGreaterEqual(ag["debt"], 3500)
        self.assertLess(ag["mood"], 55)
        self.assertLess(ag["vitality"], start_vit)

    def test_t6_t11_t12_physical_death_room_and_memorial_and_rebirth(self):
        # T11: Salon'da fiziksel ihmal ölümü
        ag = self.world.get_agent("a1", "Mira", "socialite")
        ag["health"] = 5
        ag["low_health_hours"] = 48
        ag["money"] = 0
        self.world.step_day("a1", "2026-11-01", avg_needs=10, current_room="Salon")
        self.assertFalse(ag["alive"])
        self.assertEqual(ag["death_room"], "Salon")
        self.assertEqual(ag["death_cause"], "physical_neglect")
        self.assertEqual(len(self.world.data["memorials"]), 1)
        # K10: host epitaph yok; LLM gelene kadar boş + memorial_pending
        self.assertEqual(ag["death_note"], "")
        self.assertTrue(ag.get("memorial_pending"))
        self.assertEqual(self.world.data["memorials"][0]["death_note"], "")
        self.assertTrue(self.world.data["memorials"][0].get("memorial_pending"))
        # T12: Hol'de ölüm
        ag2 = self.world.get_agent("a2", "Kaan", "desk_bee")
        ag2["illness"] = 95
        ag2["money"] = 0
        self.world.step_day("a2", "2026-11-01", avg_needs=10, current_room="Hol")
        self.assertFalse(ag2["alive"])
        self.assertEqual(ag2["death_room"], "Hol")
        # T6: Yeniden doğum = yeni agent_id
        reborn = self.world.rebirth("a1", "a1-v2", "Mira II", "socialite")
        self.assertTrue(reborn["alive"])
        self.assertEqual(reborn["health"], 100)
        self.assertEqual(reborn["money"], 12000)

    def test_order_prompt_leads_with_real_order_example(self):
        """Sipariş istemi ilk örnekte boş sipariş göstermesin; alışveriş gününde ürün çıksın."""
        blob = self.ws.ORDER_SYSTEM
        first = blob.split("Çıktı:", 1)[-1]
        self.assertLess(first.find('"shop"'), first.find('"order": null'), first)
        self.assertIn("zorunlu değil", blob)

    def test_ai_order_savings_goal_and_auto_purchase(self):
        ag = self.world.get_agent("a1", "Mira", "socialite")
        # L8 sonrası: kira rezervi altındaysa sipariş LLM çağrısı bile açılmaz.
        # Hedef kurmak için rezervin üstünde, ürün fiyatının altında kal.
        ag["money"] = 7600
        ag["rent_due_in_days"] = 3
        # Pahalı arzu (8000) → reddedilmez, birikim hedefi olur
        client = FakeClient([json.dumps({"order": {"shop": "NebulaSepet", "item": "At Eyeri", "price": 8000, "reason": "koleksiyon"}})])
        res = self.world.generate_ai_order("a1", "2026-11-29", {"name": "Mira", "traits": {"orderliness": 0.7}}, "", client)
        self.assertEqual(res["status"], "goal_set")
        self.assertEqual(ag["savings_goal"]["item"], "At Eyeri")
        # Para birikince (kira rezervi 5000 + hedef 8000) otomatik satın alınır
        ag["money"] = 14000
        self.world.step_day("a1", "2026-11-30", avg_needs=80, traits={"orderliness": 0.7, "impulsivity": 0.1})
        lived = self.world.apply_due_lived_actions(
            "a1", "2026-11-30", 1439, agenda=self.LIVED_AGENDA,
            traits={"orderliness": 0.7, "impulsivity": 0.1},
        )
        self.assertEqual(lived.get("savings_event"), "purchased")
        self.assertIsNone(ag["savings_goal"])
        self.assertEqual(ag["orders"][0]["item"], "At Eyeri")

    def test_work_income_scales_with_drive_and_depression(self):
        agenda = {"blocks": [{"intent": "work_desk", "dur_min": 180, "atoms": ["ders"]}]}
        ag_ok = self.world.get_agent("w1", "Kaan")
        earned_ok = self.world.apply_work_income("w1", agenda, traits={"work_drive": 0.9})
        ag_dep = self.world.get_agent("w2", "Aras")
        ag_dep["depression"] = 80
        ag_dep["mood"] = 20
        earned_dep = self.world.apply_work_income("w2", agenda, traits={"work_drive": 0.9})
        self.assertGreater(earned_ok, 1500)
        self.assertLess(earned_dep, earned_ok)

    def test_gambling_and_investment_active(self):
        # Dürtüsel + risk alan karakter birden fazla günde kumar oynar
        ag = self.world.get_agent("g1", "Ege")
        traits_g = {"impulsivity": 0.9, "risk_tolerance": 0.9, "orderliness": 0.1, "resilience": 0.5}
        for d in range(1, 15):
            day = f"2026-11-{d:02d}"
            self.world.step_day("g1", day, avg_needs=60, traits=traits_g)
            self.world.apply_due_lived_actions("g1", day, 1439, agenda=self.LIVED_AGENDA, traits=traits_g)
        self.assertGreater(ag["gambling_stats"]["sessions"], 0)

        # Düzenli + risk toleransı yüksek ve nakdi bol karakter yatırım yapar, kira sıkışınca çeker
        ag2 = self.world.get_agent("i1", "Nila")
        ag2["money"] = 15000
        traits_i = {"orderliness": 0.9, "risk_tolerance": 0.6, "impulsivity": 0.1, "resilience": 0.8}
        for d in range(1, 6):
            day = f"2026-11-{d:02d}"
            self.world.step_day("i1", day, avg_needs=80, traits=traits_i)
            self.world.apply_due_lived_actions("i1", day, 1439, agenda=self.LIVED_AGENDA, traits=traits_i)
        self.assertGreater(ag2["invested"], 0)
        # Nakit bitip kira gelince yatırımdan çeker
        ag2["money"] = 1000
        ag2["rent_due_in_days"] = 1
        inv_before = ag2["invested"]
        self.world.step_day("i1", "2026-11-06", avg_needs=80, traits=traits_i)
        self.world.apply_due_lived_actions("i1", "2026-11-06", 1439, agenda=self.LIVED_AGENDA, traits=traits_i)
        self.assertLess(ag2["invested"], inv_before)

    def test_psychological_crisis_requires_ai_decision_no_fallback(self):
        ag = self.world.get_agent("c1", "Aras")
        ag["depression"] = 85
        ag["mood"] = 10
        ag["severe_crisis_days"] = 3
        self.assertTrue(self.world.is_crisis_eligible(ag))

        # K10: LLM yoksa (offline) asla otomatik ölmez
        pend = self.world.evaluate_crisis_decision("c1", "2026-12-01", {"name": "Aras"}, "", [], client=None)
        self.assertEqual(pend["status"], "pending")
        self.assertTrue(ag["alive"])

        # AI "struggle" derse hayatta kalır ve toparlanma düşüncesi eklenir
        c_struggle = FakeClient([json.dumps({"decision": "struggle", "reason": "toparlanmak istiyorum"})])
        r1 = self.world.evaluate_crisis_decision("c1", "2026-12-01", {"name": "Aras"}, "", [], client=c_struggle)
        self.assertEqual(r1["decision"], "struggle")
        self.assertTrue(ag["alive"])
        self.assertEqual(ag["severe_crisis_days"], 0)

        # Tekrar ağır krizde AI "end_life" derse soyut ölüm + memorial oluşur
        ag["depression"] = 90
        ag["severe_crisis_days"] = 4
        ag["current_room"] = "Yatak"
        c_end = FakeClient([json.dumps({"decision": "end_life", "reason": "devam etmek istemiyor"})])
        r2 = self.world.evaluate_crisis_decision("c1", "2026-12-02", {"name": "Aras"}, "", [], client=c_end)
        self.assertEqual(r2["decision"], "end_life")
        self.assertFalse(ag["alive"])
        self.assertEqual(ag["death_cause"], "crisis_decision")
        self.assertEqual(ag["death_room"], "Yatak")
        self.assertEqual(self.world.data["memorials"][-1]["death_cause"], "crisis_decision")

    def test_crisis_reason_strips_method_detail(self):
        import content_tone as ct
        self.assertIn("soyut", ct.sanitize_crisis_reason("ip ile asmayı düşünüyor"))
        self.assertEqual(ct.sanitize_crisis_reason("devam etmek istemiyor"), "devam etmek istemiyor")
        ag = self.world.get_agent("c2", "Deniz")
        ag["depression"] = 90
        ag["mood"] = 5
        ag["severe_crisis_days"] = 4
        ag["current_room"] = "Salon"
        c_end = FakeClient([json.dumps({
            "decision": "end_life",
            "reason": "hap içerek bitirmek istiyor",
        })])
        r = self.world.evaluate_crisis_decision("c2", "2026-12-03", {"name": "Deniz"}, "", [], client=c_end)
        self.assertEqual(r["decision"], "end_life")
        self.assertIn("soyut", r["reason"])
        self.assertNotIn("hap", r["reason"].lower())

    def test_minor_romantic_refused(self):
        import content_tone as ct
        self.assertTrue(ct.refuses_minor_romantic("14 yaşındaki kıza flört ediyorum"))
        self.assertFalse(ct.refuses_minor_romantic("manzara bok gibi olmuş"))

    def test_daily_discovery(self):
        picks = self.world.daily_discovery("a1", "2026-11-29", ["a1", "a2", "a3", "a4", "a5"], count=3)
        self.assertEqual(len(picks), 3)
        self.assertNotIn("a1", picks)

    def test_pet_adopt_care_neglect_and_trauma(self):
        ag = self.world.get_agent("p1", "Mira")
        r = self.world.adopt_pet("p1", "2026-12-01", "kedi", name="Pamuk")
        self.assertEqual(r["status"], "adopted")
        self.assertEqual(ag["pet"]["name"], "Pamuk")
        self.assertEqual(ag["money"], 12000 - 3500)
        self.assertTrue(any(e.get("ref") == "pet_adopt:2026-12-01" for e in (ag.get("_day_rich_events") or [])))
        self.world.take_rich_events("p1")
        # Normal günde mama alır ve mutlu olur
        self.world.step_day("p1", "2026-12-02", avg_needs=80)
        lived = self.world.apply_due_lived_actions("p1", "2026-12-02", 1439, agenda=self.LIVED_AGENDA)
        rich = self.world.take_rich_events("p1")
        self.assertEqual(lived.get("pet_event"), "cared")
        self.assertTrue(any(e.get("ref") == "pet_care:2026-12-02" for e in rich))
        self.assertTrue(all(int(e.get("minute") or 0) > 0 for e in rich if str(e.get("ref") or "").startswith("pet_")))
        # Parasız ve ağır depresyonda 4 gün ihmal → evcil ölür, ağır travma
        ag["money"] = 0
        ag["depression"] = 80
        for d in range(3, 8):
            # Parasız ajan öğünde yemek alamaz: no_money → açlık cezası + "parası kalmadı" düşüncesi
            day = f"2026-12-{d:02d}"
            self.world.consume_or_order_meal("p1", day, "oglen_yemegi")
            self.world.step_day("p1", day, avg_needs=60)
            self.world.apply_due_lived_actions("p1", day, 1439, agenda=self.LIVED_AGENDA)
            if ag["pet"] is None:
                break
        self.assertIsNone(ag["pet"])
        self.assertEqual(len(ag["past_pets"]), 1)
        self.assertGreaterEqual(ag["depression"], 80)
        self.assertTrue(any(t.get("id") == "pet_died" for t in ag.get("thoughts") or []))

    def test_inventory_placement_lifecycle_and_distress_sale(self):
        ag = self.world.get_agent("inv1", "Kaan")
        r1 = self.world.place_order("inv1", "2026-12-01", "EvDükkan", "Masa Lambası", 1200)
        r2 = self.world.place_order("inv1", "2026-12-01", "GaripÇarşı", "At Eyeri", 3000)
        self.assertEqual(r1["order"]["placement"], "oda")
        self.assertEqual(r2["order"]["placement"], "dolap")
        # Gün 2: kapıda
        self.world.step_day("inv1", "2026-12-02", avg_needs=80)
        self.world.apply_due_lived_actions("inv1", "2026-12-02", 1439, agenda=self.LIVED_AGENDA)
        self.assertEqual(ag["orders"][0]["status"], "kapida")
        self.world.ack_door_take("inv1", "2026-12-02", parcel=True, minute=510)
        self.assertEqual(ag["orders"][0]["status"], "teslim")
        # Gün 3: kullanıldı
        self.world.step_day("inv1", "2026-12-03", avg_needs=80)
        self.world.apply_due_lived_actions("inv1", "2026-12-03", 1439, agenda=self.LIVED_AGENDA)
        self.assertEqual(ag["orders"][0]["status"], "kullanıldı")
        # Borç krizi → en pahalı eşya (At Eyeri, 3000) 1500'e satılır
        ag["debt"] = 2500
        ag["money"] = 200
        self.world.step_day("inv1", "2026-12-04", avg_needs=80)
        self.world.apply_due_lived_actions("inv1", "2026-12-04", 1439, agenda=self.LIVED_AGENDA)
        self.assertEqual(sum(1 for o in ag["orders"] if o["status"] == "satıldı"), 1)
        self.assertEqual(ag["orders"][1]["status"], "satıldı")
        self.assertLess(ag["debt"], 2500)

    def test_death_mourning_and_delayed_rng_rebirth(self):
        import social_state as ss
        social = ss.SocialState(Path(self.tmp.name) / "social.json")
        self.world.get_agent("d1", "Mira")
        f_close = self.world.get_agent("d2", "Sena")
        f_stranger = self.world.get_agent("d3", "Kaan")
        social.get_pair("d1", "d2")["bond"] = 65
        social.get_pair("d1", "d3")["bond"] = 0
        # Ölüm + yas bildirimi
        self.world._trigger_death(self.world.get_agent("d1"), "2026-12-01", cause="physical_neglect")
        affected = self.world.notify_death_to_peers("d1", "2026-12-01", social)
        self.assertEqual([a["agent_id"] for a in affected], ["d2"])
        self.assertGreater(f_close["depression"], 0)
        self.assertEqual(f_stranger["depression"], 0)
        # 2 gün sonra henüz yeniden doğmaz; 3 gün sonra RNG sürekli kişilikle doğar
        self.assertIsNone(self.world.rebirth_if_ready("d1", "2026-12-03", {"d1", "d2", "d3"}))
        from birth_fixture import VALID_BIRTH
        reborn = self.world.rebirth_if_ready(
            "d1", "2026-12-04", {"d1", "d2", "d3"}, birth=VALID_BIRTH
        )
        self.assertIsNotNone(reborn)
        self.assertNotEqual(reborn["agent_id"], "d1")
        self.assertEqual(reborn.get("portrait"), VALID_BIRTH["portrait"])
        self.assertEqual(len(reborn["traits"]), len(__import__("personality").TRAIT_KEYS))
        # K10: yeni doğana host geçmiş/anı cümlesi yazılmaz; isim canlılarla çakışmaz
        self.assertEqual(reborn["digest"], "")
        self.assertNotIn(reborn["name"], {"Sena", "Kaan"})
        # Yas episode'u yapısal: ref + ölen adı (host cümlesi yok)
        ep = [e for e in social.get_agent("d2")["episodes"] if e["kind"] == "mourning"][-1]
        self.assertEqual(ep["ref"], "mourning:close")
        self.assertEqual(ep["text"], "Mira")

    def test_genesis_cast_without_llm_is_pending_not_dice(self):
        import world_sim as ws
        from birth_fixture import VALID_BIRTH
        pending = ws.genesis_cast("2026-12-07T04:00:00")
        self.assertEqual(len(pending), ws.GENESIS_CAST_SIZE)
        self.assertTrue(all(c.get("birth_status") == "pending" for c in pending))
        births = [dict(VALID_BIRTH) for _ in range(ws.GENESIS_CAST_SIZE)]
        cast = ws.genesis_cast("2026-12-07T04:00:00", births=births)
        fixture = json.loads((ROOT / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))["agents"]
        self.assertEqual(len({c["name"] for c in cast}), len(cast))
        self.assertEqual(len({c["agent_id"] for c in cast}), len(cast))
        for c in cast:
            self.assertEqual(c["digest"], "")
            self.assertEqual(c.get("birth_status"), "born")
            self.assertEqual(c["portrait"], VALID_BIRTH["portrait"])
            self.assertIn(c["name"], ws.BIRTH_NAMES)
            self.assertNotIn(c["blurb"], {f["blurb"] for f in fixture})

    def test_cross_module_connections_episodes_discovery_wall_surf_catalog(self):
        import memory_summarizer as ms_sum
        import messaging as msg
        import session_writer as sw
        import social_state as ss

        social = ss.SocialState(Path(self.tmp.name) / "social2.json")
        ag = self.world.get_agent("a1", "Mira")
        ag["mood"] = 30
        ag["depression"] = 55
        ag["depression_stage"] = "moderate"
        # Katalog relief + bladder dinamik güncelleme
        res = self.world.step_day("a1", "2026-12-01", agenda={"blocks": good_blocks()}, catalog=CATALOG)
        self.assertTrue(res["alive"])
        self.assertNotEqual(ag["needs"]["bladder"], 85)
        # Episodes → memory_summarizer prompt'una girer
        social.add_episode("a1", "2026-12-01", 10, "world", "İnternette kumarda 600 birim kaybetti.")
        sprompt = ms_sum.build_summary_prompt("2026-12-01", {"agent_id": "a1", "name": "Mira"}, [], [], social, [], world_state=ag)
        self.assertIn("kumarda 600 birim kaybetti", sprompt)
        self.assertIn("depression_stage", sprompt)
        # Discovery + pair_summaries + wall_posts → messaging prompt'una girer
        self.world.daily_discovery("a1", "2026-12-01", ["a1", "a2"], count=1)
        social.add_conversation_summary("a1", "a2", "2026-11-30", "Dün kira planını konuştular.")
        social.add_wall_post("a2", "2026-12-01", "world", "Yeni evcil hayvan sahiplendi.")
        mprompt = msg.build_prompt(
            "2026-12-01", 720,
            {"agent_id": "a1", "name": "Mira", "traits": {}},
            [{"agent_id": "a2", "name": "Kaan", "blurb": ""}],
            [], {"blocks": good_blocks()}, social, True, {}, [], world_state=ag,
        )
        self.assertIn("Dün kira planını konuştular.", mprompt)
        self.assertIn("Yeni evcil hayvan sahiplendi.", mprompt)
        self.assertIn('"recommended_today": true', mprompt)
        # Surf prompt → dünya/ruh hali state'ini alır (danışmanlık sonrası güncel evre yansır)
        surf_p = sw.build_prompt("surf", {"agent_id": "a1", "name": "Mira", "traits": {}}, "2026-12-01", good_blocks()[0], "", None, CATALOG, [], world_state=ag)
        self.assertIn(f'"depression_stage": "{ag["depression_stage"]}"', surf_p)
        self.assertIn('"money":', surf_p)

    def test_daily_tone_cap_order_diversity_and_summary_names(self):
        import memory_summarizer as ms_sum
        import social_state as ss

        # 1) Günlük ton tavanı: 15 warm mesaj 1 günde bond'u +60 yapamaz, +6'da durur
        social = ss.SocialState(Path(self.tmp.name) / "social_cap.json")
        for _ in range(15):
            social.apply_tone("a1", "a2", "warm", day="2026-12-01")
        self.assertEqual(social.bond_of("a1", "a2"), ss.DAILY_TONE_CAP_POS)
        # Ertesi gün yeni tavan açılır
        social.apply_tone("a1", "a2", "warm", day="2026-12-02")
        self.assertGreater(social.bond_of("a1", "a2"), ss.DAILY_TONE_CAP_POS)

        # 2) Sipariş prompt'unda kapalı ilham kategorisi yok; köydeki son ürünler (avoid_items) gider
        self.assertFalse(hasattr(self.ws, "ORDER_CATEGORIES"))
        self.world.place_order("a1", "2026-12-01", "EskiÇarşı", "Antika Pusula", 900)
        client = FakeClient([json.dumps({"order": {"shop": "SesAtölyesi", "item": "Retro Caz Plağı", "price": 750, "reason": "müzik"}})])
        self.world.generate_ai_order("a2", "2026-12-01", {"name": "Kaan", "traits": {}}, "", client)
        self.assertNotIn("inspiration_category", client.users[0])
        self.assertIn("Antika Pusula", client.users[0])

        # 3) Özetleyici prompt'u ham agent_id yerine karakter adlarını geçirir
        msgs = [{"day": "2026-12-01", "minute": 600, "author": "desp-cast-01", "to": "desp-cast-02", "text": "selam"}]
        p = ms_sum.build_summary_prompt(
            "2026-12-01", {"agent_id": "desp-cast-01", "name": "Mira"}, msgs, [], social, [],
            names={"desp-cast-01": "Mira", "desp-cast-02": "Kaan"},
        )
        self.assertIn('"from": "Mira"', p)
        self.assertIn('"to": "Kaan"', p)
        self.assertIn('"name": "Kaan"', p)


class PersonalityTests(unittest.TestCase):
    def test_generate_sparse_descriptors_and_guidance(self):
        import personality as pers
        p1 = pers.generate_personality("seed-alpha")
        p2 = pers.generate_personality("seed-alpha")
        self.assertEqual(p1, p2)
        for k in pers.TRAIT_KEYS:
            self.assertIn(k, p1["traits"])
            self.assertGreaterEqual(p1["traits"][k], 0.0)
            self.assertLessEqual(p1["traits"][k], 1.0)
        # Nötr profil sessiz kalır
        neutral = {k: 0.5 for k in pers.TRAIT_KEYS}
        self.assertEqual(pers.describe_traits(neutral), ["dengeli ve orta halli"])
        # Borç çalışma ağırlığını, depresyon dinlenme ağırlığını artırıp sosyal ağırlığı düşürür
        g_ok = pers.daily_plan_guidance(neutral, {"money": 12000, "debt": 0, "depression": 0, "illness": 0}, "2026-12-01")
        g_bad = pers.daily_plan_guidance(neutral, {"money": 100, "debt": 6000, "rent_overdue_days": 3, "depression": 70, "illness": 50}, "2026-12-01")
        self.assertGreater(g_bad["weights"]["rest"], g_ok["weights"]["rest"])
        self.assertLess(g_bad["weights"]["social"], g_ok["weights"]["social"])




class RetryQueueTests(unittest.TestCase):
    CAST = json.loads((ROOT / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))["agents"]

    def setUp(self):
        import pending as pq
        import retry_pending as rp
        self.pq = pq
        self.rp = rp
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.day = "2026-12-05"
        self.day_dir = self.root / self.day
        self.day_dir.mkdir()
        self.now = self.pq.utcnow()
        self.past = self.pq.iso(self.now - timedelta(hours=1))
        self.future = self.pq.iso(self.now + timedelta(hours=1))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, p: Path, obj: dict):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def test_backoff_schedule(self):
        seq = [self.pq.backoff_minutes(c) for c in range(1, 8)]
        self.assertEqual(seq, [5, 15, 45, 120, 360, 720, 720])

    def test_due_director_pending_resolves(self):
        a = self.CAST[0]
        self.write(self.day_dir / a["agent_id"] / "agenda.meta.json",
                   {"source": "pending", "status": "pending", "cycles": 1, "next_try_at": self.past, "errors": []})
        client = FakeClient([as_reply(good_blocks())])
        rep = self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6)
        self.assertEqual(rep["director"][0]["result"], "resolved")
        self.assertTrue((self.day_dir / a["agent_id"] / "agenda.json").exists())
        meta = json.loads((self.day_dir / a["agent_id"] / "agenda.meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "done")

    def test_not_due_is_not_called(self):
        a = self.CAST[0]
        self.write(self.day_dir / a["agent_id"] / "agenda.meta.json",
                   {"source": "pending", "status": "pending", "cycles": 1, "next_try_at": self.future, "errors": []})
        client = FakeClient([])
        rep = self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6)
        self.assertEqual(client.users, [])
        self.assertEqual(rep["skipped_not_due"], 1)

    def test_reaches_failed_after_max_cycles(self):
        a = self.CAST[0]
        self.write(self.day_dir / a["agent_id"] / "agenda.meta.json",
                   {"source": "pending", "status": "pending", "cycles": 5, "next_try_at": self.past, "errors": []})
        client = FakeClient(["bad", "bad"])
        rep = self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6)
        self.assertEqual(rep["director"][0]["result"], "pending")
        meta = json.loads((self.day_dir / a["agent_id"] / "agenda.meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "pending")
        self.assertIn("next_try_at", meta)

    def test_failed_agenda_meta_is_retried(self):
        a = self.CAST[0]
        self.write(self.day_dir / a["agent_id"] / "agenda.meta.json",
                   {"source": "pending", "status": "failed", "cycles": 6, "next_try_at": self.past, "errors": []})
        client = FakeClient(["bad", "bad"])
        self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6)
        self.assertTrue(client.users)

    def test_surf_pending_resolves(self):
        a = self.CAST[0]
        adir = self.day_dir / a["agent_id"]
        self.write(adir / "agenda.json", {"day": self.day, "agent_id": a["agent_id"], "blocks": [
            {"start_min": 600, "dur_min": 60, "intent": "surf", "ai": "surf", "atoms": ["pc_surf", "mail"]}]})
        self.write(adir / "session_0600.pending.json", {"agent_id": a["agent_id"], "day": self.day, "kind": "surf",
                   "block_start": 600, "status": "pending", "cycles": 1, "next_try_at": self.past, "last_errors": []})
        client = FakeClient([json.dumps({"hud_line": "forum", "surf_lines": ["bir arama"]})])
        rep = self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6)
        self.assertEqual(rep["surf"][0]["result"], "resolved")
        self.assertTrue((adir / "session_0600.json").exists())
        self.assertFalse((adir / "session_0600.pending.json").exists())

    # ---- Gerçek bağlam (world_state + social digest + memory pack) ----

    def _live_state(self):
        import social_state as ss
        import world_sim as ws
        world = ws.WorldState(self.root / "world.json")
        social = ss.SocialState(self.root / "social.json")
        a = self.CAST[0]
        ag = world.get_agent(a["agent_id"], a.get("name", ""), a.get("archetype", ""))
        ag["money"] = 7731
        social.set_digest(a["agent_id"], "2026-12-04", "DUN-ONEMLI-DIGEST-XYZ")
        return a, world, social

    def test_director_retry_uses_real_world_and_social_digest(self):
        a, world, social = self._live_state()
        self.write(self.day_dir / a["agent_id"] / "agenda.meta.json",
                   {"source": "pending", "status": "pending", "cycles": 1, "next_try_at": self.past, "errors": []})
        client = FakeClient([as_reply(good_blocks())])
        rep = self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6,
                                world=world, social=social)
        self.assertEqual(rep["director"][0]["result"], "resolved")
        prompt = client.users[0]
        self.assertIn("DUN-ONEMLI-DIGEST-XYZ", prompt)
        self.assertIn("7731", prompt)
        self.assertIn("enerji", prompt.lower())
        self.assertNotIn("memory_retrieval", prompt)

    def test_director_retry_without_state_keeps_legacy_context(self):
        a = self.CAST[0]
        self.write(self.day_dir / a["agent_id"] / "agenda.meta.json",
                   {"source": "pending", "status": "pending", "cycles": 1, "next_try_at": self.past, "errors": []})
        client = FakeClient([as_reply(good_blocks())])
        self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6)
        self.assertNotIn("DUN-ONEMLI-DIGEST-XYZ", client.users[0])

    def test_surf_retry_uses_real_state_and_applies_feedback(self):
        a, world, social = self._live_state()
        adir = self.day_dir / a["agent_id"]
        # leisure+surf → ayrı surf episode; work+surf BlockExecutor'a gömülür (çift satır yok)
        self.write(adir / "agenda.json", {"day": self.day, "agent_id": a["agent_id"], "blocks": [
            {"start_min": 600, "dur_min": 60, "intent": "leisure", "ai": "surf", "atoms": ["pc_surf"]}]})
        self.write(adir / "session_0600.pending.json", {"agent_id": a["agent_id"], "day": self.day, "kind": "surf",
                   "block_start": 600, "status": "pending", "cycles": 1, "next_try_at": self.past, "last_errors": []})
        client = FakeClient([json.dumps({"hud_line": "forum", "surf_lines": ["bir arama"]})])
        rep = self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6,
                                world=world, social=social)
        self.assertEqual(rep["surf"][0]["result"], "resolved")
        self.assertIn("DUN-ONEMLI-DIGEST-XYZ", client.users[0])
        self.assertIn("7731", client.users[0])
        self.assertFalse((adir / "session_0600.pending.json").exists())
        eps = social.get_agent(a["agent_id"]).get("episodes", [])
        surf = next(e for e in eps if e.get("kind") == "surf")
        self.assertIn("bir arama", surf.get("lines") or [])

    def test_surf_retry_failure_stays_pending_with_real_state(self):
        a, world, social = self._live_state()
        adir = self.day_dir / a["agent_id"]
        self.write(adir / "agenda.json", {"day": self.day, "agent_id": a["agent_id"], "blocks": [
            {"start_min": 600, "dur_min": 60, "intent": "leisure", "ai": "surf", "atoms": ["pc_surf"]}]})
        self.write(adir / "session_0600.pending.json", {"agent_id": a["agent_id"], "day": self.day, "kind": "surf",
                   "block_start": 600, "status": "pending", "cycles": 1, "next_try_at": self.past, "last_errors": []})
        client = FakeClient(["bad", "bad"])
        rep = self.rp.retry_day(self.day, self.day_dir, self.CAST, CATALOG, client, self.now, 6,
                                world=world, social=social)
        self.assertEqual(rep["surf"][0]["result"], "pending")
        self.assertTrue((adir / "session_0600.pending.json").exists())
        self.assertFalse((adir / "session_0600.json").exists())


class CastTests(unittest.TestCase):
    def test_cast_has_seven_continuous_personality_profiles(self):
        import personality as pers
        cast = json.loads((ROOT / "data/fixtures/cast_v1.json").read_text(encoding="utf-8"))["agents"]
        self.assertEqual(len(cast), 7)
        self.assertEqual(len({c["agent_id"] for c in cast}), 7)
        for c in cast:
            for k in pers.TRAIT_KEYS:
                self.assertIn(k, c["traits"], (c["agent_id"], k))
                self.assertGreaterEqual(c["traits"][k], 0.0)
                self.assertLessEqual(c["traits"][k], 1.0)


class Packet3ArchitectureTests(unittest.TestCase):
    def test_bond_note_include_meta_false_strips_technical_stamp(self):
        import social_state as ss

        with tempfile.TemporaryDirectory() as td:
            soc = ss.SocialState(Path(td) / "social.json")
            soc.set_bond_note("a1", "a2", "Samimi sohbet oldu.", day="2026-12-26", stage="arkadaş")
            self.assertIn("[not:2026-12-26|arkadaş]", soc.get_bond_note("a1", "a2"))
            self.assertEqual(soc.get_bond_note("a1", "a2", include_meta=False), "Samimi sohbet oldu.")

    def test_session_writer_prompt_includes_clock_note_and_career_and_natural_truncate(self):
        import content_tone as ct
        import session_writer as sw

        ch = {"agent_id": "a1", "name": "Haldun", "traits": {"sociability": 0.5}}
        blk = {"start_min": 905, "dur_min": 45, "intent": "surf", "ai": "surf", "atoms": ["pc_surf"], "note": "Akşamüstü mola"}
        ws_state = {
            "mood": 70, "money": 5000, "debt": 0,
            "career": {"status": "employed", "title": "Sistem Operatörü", "employer": "Kuzey", "shift": "gunduz"},
        }
        prompt = json.loads(sw.build_prompt("surf", ch, "2026-12-26", blk, "özet", None, CATALOG, [], world_state=ws_state))
        self.assertEqual(prompt["saat"], "15:05")
        self.assertEqual(prompt["block_note"], "Akşamüstü mola")
        self.assertEqual(prompt["state"]["career"]["title"], "Sistem Operatörü")
        cut = ct.truncate_natural("Sabah kahvesi içerken uzun uzun düşündü ve plan yaptı", 40)
        self.assertLessEqual(len(cut), 40)
        self.assertFalse(cut.endswith("düşün"))  # kelime ortasından kesme yok

    def test_base_sessions_prioritizes_ai_chat_blocks(self):
        import messaging as ms

        agenda = {"blocks": [
            {"start_min": 480, "dur_min": 25, "intent": "banyo", "ai": "none", "atoms": ["tuvalet", "dus"]},
            {"start_min": 540, "dur_min": 180, "intent": "is", "ai": "none", "atoms": ["pc_surf"]},
            {"start_min": 780, "dur_min": 40, "intent": "chat", "ai": "chat", "atoms": ["tel_chat"]},
            {"start_min": 900, "dur_min": 180, "intent": "is", "ai": "none", "atoms": ["pc_surf"]},
            {"start_min": 1380, "dur_min": 60, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
        ]}
        rng = ms.seed_rng("2026-12-26", "a1")
        picks = ms.base_sessions_for_day("a1", "2026-12-26", agenda, rng, social_trait=0.3)
        self.assertTrue(any(780 <= m < 820 for m in picks), f"ai=chat bloğu seçilmedi: {picks}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
