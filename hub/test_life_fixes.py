#!/usr/bin/env python3
"""Yaşam planı düzeltmeleri: sağlık, ücret, uyku, enerji, yemek, özet, gezinme."""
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

import agenda_model as agm  # noqa: E402
import block_executor as bex  # noqa: E402
import life_mind as lm  # noqa: E402
import live_scheduler as ls  # noqa: E402
import memory_summarizer as ms_sum  # noqa: E402
import messaging as msg  # noqa: E402
import run_director as rd  # noqa: E402
import sleep_model as slm  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)
AID = "desp-cast-01"
CHAR = {"agent_id": AID, "name": "Haldun", "traits": {}}
D1, D2 = "2026-12-28", "2026-12-29"


def B(s, d, intent, atom, ai="none", note="", **kw):
    return {"start_min": s, "dur_min": d, "intent": intent, "ai": ai, "atoms": [atom], "note": note, **kw}


class Client:
    model = "fake"

    def __init__(self, fn=None):
        self.fn = fn or (lambda m, p: [B(m, 60, "hobi", "kitap")])
        self.asks = []

    def complete(self, system, user, category="general"):
        if system == lm.SYSTEM_PROMPT:
            p = json.loads(user.split("\nÖnceki cihaz hatası:")[0])
            self.asks.append(p)
            return json.dumps({"intention": "Gün.", "blocks": self.fn(int(p["dakika"]), p)}, ensure_ascii=False)
        if category == "session":
            return json.dumps({"hud_line": "Forumlara baktı", "surf_lines": ["Eski ilanları okudu", "Sayfayı kapattı"]},
                              ensure_ascii=False)
        return json.dumps({"ok": True})


def decide(blocks, minute, day=D1, asleep=False):
    brief = lm.make_brief(CHAR, day, minute, {"guidance": {"wake_pref_min": 450, "sleep_pref_min": 1380}},
                          "", asleep=asleep)
    wire, meta = lm.decide(CHAR, day, minute, brief, CATALOG, Client(lambda m, p: blocks))
    assert wire is not None, meta
    return wire


def plan(*blocks, day=D1):
    out = []
    for b in blocks:
        nb = agm.enrich_block(dict(b), day, AID, CATALOG)
        nb["activity"] = agm.life_activity(nb, CATALOG)
        out.append(nb)
    return {"day": day, "agent_id": AID, "blocks": out, "life": True}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        old = rd.MIN_INTERVAL_S
        rd.MIN_INTERVAL_S = 0.0
        self.addCleanup(lambda: setattr(rd, "MIN_INTERVAL_S", old))
        self.w = ws.WorldState(self.root / "w.json")
        self.soc = ss.SocialState(self.root / "s.json")
        self.ag = self.w.get_agent(AID, "Haldun", "desk_bee")
        self.ag.update(life_start_day="2026-12-01", last_sim_day="2026-12-27", money=20000, debt=0,
                       rent_due_in_days=6, food_stock=[])

    def run_blocks(self, agenda, minute, day=D1):
        bex.execute_due_blocks(day=day, minute=minute, agendas={AID: agenda}, by_id={AID: CHAR},
                               world=self.w, social=self.soc, catalog=CATALOG, out_root=self.root)

    def live(self, agenda, a, b, day=D1):
        for m in range(a, b):
            self.w.apply_due_lived_actions(AID, day, m, agenda=agenda, traits={}, catalog=CATALOG, arrived_min=m)
            self.soc.add_rich_events(AID, day, self.w.take_rich_events(AID))
            self.run_blocks(agenda, m, day)
            self.w.integrate_needs(AID, day, m, m + 1, agenda, traits={}, catalog=CATALOG)

    def eps(self, day=D1):
        return [e for e in self.soc.get_agent(AID).get("episodes") or [] if e["day"] == day]

    def hub(self, client):
        s = ls.LiveScheduler(data_root=self.root / "hub", offline=False, client=client, budget_limit=400)
        row = s.cast[0]
        row.update(name="Haldun", life_started=True, claim_token=None)
        s.by_id[row["agent_id"]] = row
        ag = s.world.get_agent(row["agent_id"], "Haldun", "")
        ag.update(alive=True, last_sim_day="2026-12-27", life_start_day="2026-12-01")
        s._save_cast()
        s.world.save()
        return s, row["agent_id"]


class HealthTests(Base):
    def test_first_plan_runs_daily_health_once(self):
        s, aid = self.hub(Client())
        ag = s.world.get_agent(aid)
        ag.update(health=60, illness=0, sleep_debt_min=0)
        s.tick_now(datetime(2026, 12, 28, 9, 0))
        self.assertNotIn("_wait_thaw_day", ag)
        self.assertEqual(ag["health"], 64)
        s.tick_now(datetime(2026, 12, 28, 10, 5))
        self.assertEqual(ag["health"], 64)

    def test_unplanned_day_stays_frozen(self):
        self.ag.update(health=60, illness=0)
        self.w.step_day(AID, D1, skip_sleep=True, skip_agenda_needs=True, wait_day=True)
        self.w.apply_due_lived_actions(AID, D1, 900, agenda=None)
        self.assertEqual(self.ag["health"], 60)


class PayTests(Base):
    def setUp(self):
        super().setUp()
        self.ag["career"] = {"status": "employed", "tier": 2, "xp": 10, "title": "Uzman", "hourly": 500}
        self.w.step_day(AID, D1, skip_sleep=True, skip_agenda_needs=True, wait_day=True)

    def test_every_stretch_is_paid_and_summary_once(self):
        a = plan(B(540, 120, "mesai", "pc_surf"))
        self.live(a, 655, 665)
        self.assertEqual(self.ag["last_work_summary"]["hours"], 2.0)
        first = self.ag["last_work_summary"]["earned_net"]
        a["blocks"] += plan(B(800, 60, "proje", "mail"), B(1380, 60, "sleep", "uyu"))["blocks"]
        self.live(a, 855, 865)
        self.live(a, 1380, 1385)
        s = self.ag["last_work_summary"]
        self.assertEqual(s["hours"], 3.0)
        self.assertGreater(s["earned_net"], first)
        rows = [e for e in self.eps() if e.get("ref") == f"day_work:{D1}"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["minute"], 859)

    def test_low_perf_counts_once_per_day(self):
        self.ag.update(illness=90, depression=90, mood=0)
        a = plan(B(540, 60, "work", "mail"), B(700, 60, "work", "mail"), B(800, 60, "work", "mail"))
        self.w.apply_due_lived_actions(AID, D1, 900, agenda=a, traits={}, catalog=CATALOG)
        self.assertLessEqual(int(self.ag["career"].get("low_perf_days") or 0), 1)

    def test_classification(self):
        act = lambda i, atom, note="": agm.life_activity(B(600, 60, i, atom, note=note), CATALOG)
        self.assertEqual(act("mesai", "pc_surf"), "work")
        self.assertEqual(act("sabah_isi", "ders"), "work")
        self.assertEqual(act("bilgisayar", "pc_surf", "Mesaiye başlıyorum."), "work")
        self.assertEqual(act("hobi", "mail"), "leisure")
        self.assertEqual(act("bilgisayar", "pc_surf", "Videolara bakıyorum."), "leisure")
        self.assertEqual(act("gitar_calisma", "enstruman"), "leisure")
        self.assertIn('intent="work"', lm.SYSTEM_PROMPT)


class SleepTests(Base):
    def test_no_reask_until_near_wake(self):
        a = lm.merge_day(None, decide([B(60, 420, "sleep", "uyu")], 60), 60)
        self.assertFalse(lm.needs_decision(a, 61, asleep=True, last_ask_min=60))
        self.assertFalse(lm.needs_decision(a, 300, asleep=True, last_ask_min=None))
        self.assertTrue(lm.needs_decision(a, 460, asleep=True, last_ask_min=60))

    def test_pieces_join_and_journal_once(self):
        a = lm.merge_day(None, decide([B(60, 120, "sleep", "uyu")], 60), 60)
        a = lm.merge_day(a, decide([B(160, 200, "sleep", "uyu")], 160, asleep=True), 160)
        self.assertEqual(len(a["blocks"]), 1)
        self.assertEqual(a["blocks"][0]["dur_min"], 300)
        a = lm.merge_day(a, decide([B(340, 30, "uyanma", "yika")], 340, asleep=True), 340)
        self.run_blocks(a, 350)
        self.run_blocks(a, 360)
        self.assertEqual([e["text"] for e in self.eps() if e["kind"] == "sleep"], ["Uykuya daldı", "Uyandı"])

    def test_overnight_is_one_night(self):
        a = lm.merge_day(None, decide([B(1300, 60, "hobi", "kitap"), B(1360, 500, "sleep", "uyu")], 1300), 1300)
        self.assertEqual(slm.sleep_window(a)["bedtime"], 1360)
        self.w.close_life_night(AID, D1, a)
        b = lm.carry_sleep(a, D2)
        self.assertEqual(b["blocks"][0]["dur_min"], 420)
        self.assertFalse(lm.needs_decision(b, 5, asleep=True, last_ask_min=None))
        brief = lm.make_brief(CHAR, D2, 400, {}, "", asleep=True, agenda=b)
        self.assertEqual(brief["today"]["bu_gece_yatış"], "22:40")
        self.assertEqual(brief["today"]["uyuduğu_süre"], "8 saat")
        b = lm.merge_day(b, decide([B(400, 30, "uyanma", "yika")], 400, D2, True), 400)
        self.w.apply_sleep_for_day(AID, D2, b, minute=400)
        self.assertEqual(self.ag["last_sleep"]["time_in_bed"], 480)
        self.assertEqual(self.ag["last_sleep"]["bedtime_min"], 1360)
        self.run_blocks(b, 410, D2)
        self.assertEqual([e["text"] for e in self.eps(D2) if e["kind"] == "sleep"], ["Uyandı"])

    def test_sleep_after_midnight(self):
        self.w.close_life_night(AID, D1, plan(B(1300, 140, "hobi", "kitap")))
        b = plan(B(0, 90, "hobi", "kitap"), B(90, 420, "sleep", "uyu"), day=D2)
        self.w.apply_sleep_for_day(AID, D2, b, minute=200)
        self.assertNotEqual(self.ag.get("sleep_applied_day"), D2)
        b["blocks"] += plan(B(510, 30, "uyanma", "yika"), day=D2)["blocks"]
        self.w.apply_sleep_for_day(AID, D2, b, minute=510)
        self.assertEqual(self.ag["last_sleep"]["time_in_bed"], 420)
        self.assertEqual(self.ag["last_sleep"]["bedtime_min"], 90)

    def test_bedtime_is_first_piece(self):
        a = {"blocks": [B(450, 60, "hobi", "kitap"), B(1320, 60, "sleep", "uyu"), B(1380, 60, "sleep", "uyu")]}
        self.assertEqual(slm.sleep_window(a)["bedtime"], 1320)

    def test_last_ask_survives_restart(self):
        c = Client(lambda m, p: [B(m, 60, "hobi", "kitap")])
        s, aid = self.hub(c)
        s.tick_now(datetime(2026, 12, 28, 9, 0))
        c2 = Client()
        s2 = ls.LiveScheduler(data_root=self.root / "hub", offline=False, client=c2, budget_limit=400)
        s2.tick_now(datetime(2026, 12, 28, 9, 10))
        self.assertEqual(s2._life_ask_min.get(aid), 540)
        self.assertEqual(c2.asks, [])

    def test_upgrade_after_midnight_keeps_night(self):
        c = Client(lambda m, p: [B(m, 400, "sleep", "uyu")] if m < 300 else [B(m, 30, "uyanma", "yika")])
        s, aid = self.hub(c)
        s.tick_now(datetime(2026, 12, 29, 0, 5))
        for day, blocks in ((D1, [B(450, 550, "hobi", "kitap"), B(1000, 200, "sleep", "uyu"),
                                  B(1200, 240, "sleep", "uyu")]),
                            (D2, [B(0, 475, "sleep", "uyu")])):
            d = s.out_root / day / aid
            d.mkdir(parents=True, exist_ok=True)
            (d / "agenda.json").write_text(json.dumps({"day": day, "agent_id": aid, "blocks": blocks}))
        ag = s.world.get_agent(aid)
        ag.pop("life_night", None)
        ag["last_bedtime_min"] = 1200
        s._life_ask_min = {}
        s.world.save()
        s._save_scheduler_state()
        s2 = ls.LiveScheduler(data_root=self.root / "hub", offline=False, client=c, budget_limit=400)
        self.assertEqual(s2._awake_planned_ids(s2.living_cast(), 10), set())
        s2.tick_now(datetime(2026, 12, 29, 0, 10))
        self.assertEqual(slm.sleep_carry(s2.today_agenda(aid)), 440)
        s2.tick_now(datetime(2026, 12, 29, 6, 40))
        s2.tick_now(datetime(2026, 12, 29, 6, 45))
        woke = [e for e in s2.social.get_agent(aid)["episodes"] if e.get("text") == "Uyandı"]
        self.assertEqual(len(woke), 1)
        self.assertEqual(woke[0]["lines"], [f"{slm.duration_text(440 + woke[0]['minute'])} uyudu"])
        self.assertEqual(s2.world.get_agent(aid)["last_sleep"]["bedtime_min"], 1000)

    def test_messages_wait_during_morning_sleep(self):
        self.assertEqual(msg.activity_mode(plan(B(0, 400, "sleep", "uyu")), 100), "sleep")


class EnergyTests(Base):
    def delta(self, intent, atom, dur=60):
        self.ag["needs"]["energy"] = 60
        self.ag["_needs_frac"] = {}
        a = plan(B(600, dur, intent, atom))
        self.w.integrate_needs(AID, D1, 600, 600 + dur, a, traits={}, catalog=CATALOG)
        return self.ag["needs"]["energy"] + self.ag["_needs_frac"].get("energy", 0) - 60

    def test_order(self):
        ex, work, norm, calm = (self.delta("spor", "egzersiz"), self.delta("mesai", "pc_surf"),
                                self.delta("hobi", "cizim"), self.delta("hobi", "kitap"))
        self.assertLess(ex, work)
        self.assertLess(work, norm)
        self.assertLess(norm, calm)
        self.assertLess(calm, 0)
        self.assertGreater(self.delta("dinlenme", "dinlen", 30), 0)
        self.assertLess(self.delta("dinlenme", "dinlen", 240), 3)
        self.assertGreater(self.delta("nap", "kestir", 30), 2)


class FoodTests(Base):
    def setUp(self):
        super().setUp()
        self.w.step_day(AID, D1, skip_sleep=True, skip_agenda_needs=True)
        self.ag["food_stock"] = []
        self.ag["needs"]["hunger"] = 40

    def test_planned_meal_arrives_on_time(self):
        a = plan(B(700, 40, "hobi", "kitap"), B(740, 30, "meal", "ye_masa"))
        self.live(a, 700, 775)
        o = next(o for o in self.ag["orders"] if o.get("kind") == "food")
        self.assertEqual(o["ordered_min"], 710)
        self.assertEqual(self.ag["last_meal"], {"day": D1, "min": 740})
        self.assertEqual(len([e for e in self.eps() if e["text"] == "Yemeğini yedi"]), 1)
        self.assertGreater(self.ag["needs"]["hunger"], 60)

    def test_immediate_meal_eaten_inside(self):
        a = plan(B(740, 30, "meal", "ye_masa", note="Kahvaltımı hazırlıyorum."))
        self.live(a, 740, 775)
        self.assertLess(self.ag["last_meal"]["min"], 770)
        texts = [e["text"] for e in self.eps() if e["kind"] == "yemek"]
        self.assertTrue(texts[0].startswith("Dışardan söyledi"))
        self.assertEqual(texts[1], "Yemeğini yedi")
        self.assertGreater(self.ag["needs"]["hunger"], 60)

    def test_late_meal_eaten_on_pickup(self):
        a = plan(B(740, 30, "meal", "ye_masa"), B(770, 120, "hobi", "kitap"))
        self.live(a, 740, 741)
        o = next(o for o in self.ag["orders"] if o.get("kind") == "food")
        o["eta_min"] = 50
        self.live(a, 741, 800)
        self.assertEqual(self.ag["last_meal"]["min"], 790)
        ate = [e for e in self.eps() if e["text"] == "Yemeğini yedi"]
        self.assertEqual(ate[0]["minute"], 790)
        self.assertGreater(self.ag["needs"]["hunger"], 60)


class BriefTests(Base):
    def test_brief(self):
        a = plan(B(0, 420, "sleep", "uyu"), B(420, 30, "meal", "ye_masa"), B(450, 120, "work", "mail"))
        snap = self.w.snapshot_for_director(AID, day=D1, minute=600)
        snap["body_now"]["energy"] = 35
        p = json.loads(lm.brief_text(CHAR, D1, lm.make_brief(CHAR, D1, 600, snap, "", asleep=False, agenda=a), CATALOG))
        self.assertIn("tokluk", p["beden"])
        self.assertNotIn("açlık", p["beden"])
        self.assertEqual(p["his"]["enerji"], "yorgun")
        self.assertIn("durum", p["hava"])
        self.assertEqual(p["bugün"]["uyanık_olduğu_süre"], "3 saat")
        self.assertEqual(p["bugün"]["bugünkü_iş"], "2 saat")
        self.assertIn("07:00", p["bugün"]["son_yemek"])
        self.assertEqual(len(p["bugün"]["yaptıkları"]), 3)

    def test_summary_sees_day(self):
        a = plan(B(0, 420, "sleep", "uyu"), B(450, 120, "work", "mail"),
                 B(700, 60, "out", "disari", place="park"), B(1380, 60, "sleep", "uyu"))
        p = json.loads(ms_sum.build_summary_prompt(D1, CHAR, [], [], self.soc, [], agenda=a))
        f = p["today_activities"]
        self.assertEqual((f["woke_at"], f["worked"], f["went_to_sleep_at"]), ("07:00", "2 saat", "23:00"))
        self.assertIn("park", f["went_out"][0])

    def test_long_plan_trimmed(self):
        w = decide([B(480, 120, "work", "mail"), B(600, 180, "work", "mail"), B(780, 60, "hobi", "kitap"),
                    B(1300, 140, "sleep", "uyu")], 480)
        self.assertEqual(lm.plan_horizon_end(w, 480), 720)
        self.assertNotIn("sleep_plan", w)


class SurfTests(Base):
    def test_only_computer_and_once(self):
        w = decide([B(600, 60, "hobi", "kitap", "surf")], 600)
        self.assertEqual(w["blocks"][0]["ai"], "none")
        c = Client(lambda m, p: [B(m, 60, "hobi", "pc_surf", "surf", note="Bilgisayarda geziniyorum.")])
        s, aid = self.hub(c)
        s.tick_now(datetime(2026, 12, 28, 10, 0))
        s.tick_now(datetime(2026, 12, 28, 10, 1))
        eps = [e for e in s.social.get_agent(aid)["episodes"] if "Eski ilanları okudu" in (e.get("lines") or [])]
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0]["channel"], "pc")
        import shutil, subprocess, threading, urllib.request
        import server as srv
        s.offline = True
        httpd = srv.create_server(s, host="127.0.0.1", port=0, hub_token="t")
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            s.social.add_episode(aid, D1, 600, "order", "Sonra olan", ref="x1")
            with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/api/home?agent={aid}&token=t") as r:
                raw = r.read().decode()
        finally:
            httpd.shutdown()
            httpd.server_close()
        home = json.loads(raw)
        same = [e["text"] for e in home["life_log"] if e["minute"] == 600]
        self.assertEqual(same[0], "Sonra olan")
        self.assertTrue(home["surf_packs"][0]["in_block"])
        if shutil.which("node"):
            js = ('global.window={};const fs=require("fs");require("vm").runInThisContext(fs.readFileSync("api-map.js","utf8"));'
                  'const h=JSON.parse(fs.readFileSync(0,"utf8"));'
                  f'const m=window.DESP_API.mapHome(h,{{todayIso:"{D1}",nowMin:601,names:{{}}}});'
                  'console.log(JSON.stringify(m.journal));')
            out = subprocess.run(["node", "-e", js], input=raw, capture_output=True, text=True, cwd=str(HUB_DIR / "web"))
            self.assertEqual(out.returncode, 0, out.stderr)
            rows = [j for j in json.loads(out.stdout) if any("Eski ilanları" in x for x in (j.get("lines") or []))]
            self.assertEqual(len(rows), 1)
        s._drop_stale_surf(aid, D1, plan(B(600, 60, "hobi", "kitap")), 600)
        self.assertFalse(list((s.out_root / D1 / aid).glob("session_*.json")))


if __name__ == "__main__":
    unittest.main()
