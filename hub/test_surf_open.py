#!/usr/bin/env python3
"""Gezinme içeriği: kelime kapısı yok, metin yazıldığı gibi kalır, işaretsiz blok da içerik alır."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_life_fixes import AID, CATALOG, CHAR, D1, HUB_DIR, B, Base, Client, decide, plan  # noqa: E402

import life_mind as lm  # noqa: E402
import memory_summarizer as ms_sum  # noqa: E402
import session_writer as sw  # noqa: E402

BLOCK = B(600, 60, "hobi", "pc_surf", "surf")
LONG = ("Gece boyunca eski plak arşivlerini karıştırdı ve çocukluğunda dinlediği bir şarkıyı yeniden buldu. " * 3).strip()
CAT = {"orders": [], "pet": {"name": "Pamuk", "species": "kedi", "alive": True}}


class Reply:
    model = "fake"

    def __init__(self, obj):
        self.obj, self.systems = obj, []

    def complete(self, system, user, category="general"):
        self.systems.append(system)
        return self.obj if isinstance(self.obj, str) else json.dumps(self.obj, ensure_ascii=False)


def gen(obj, state=None):
    return sw.generate(CHAR, D1, BLOCK, "", CATALOG, Reply(obj), None, world_state=state)


def journal(home):
    js = ('global.window={};const fs=require("fs");require("vm").runInThisContext(fs.readFileSync("api-map.js","utf8"));'
          'const h=JSON.parse(fs.readFileSync(0,"utf8"));'
          f'const m=window.DESP_API.mapHome(h,{{todayIso:"{D1}",nowMin:900,names:{{}}}});'
          'console.log(JSON.stringify(m));')
    base = {"agent": {"agent_id": AID, "name": "Haldun", "alive": True}, "needs": {}, **home}
    out = subprocess.run(["node", "-e", js], input=json.dumps(base), capture_output=True, text=True,
                         cwd=str(HUB_DIR / "web"))
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


class ContentTests(Base):
    def test_everyday_words_pass(self):
        for line in ["Yeni açılan restoran yorumlarına baktı", "Doktor randevu sistemini araştırdı",
                     "Hafta sonu için mekan önerileri", "Kahveye süt koymak zararlı mı diye aradı",
                     "Kafe önerileri listesi", "Kargo ücretsiz ürünleri süzdü", "Köpek videoları izledi",
                     "Balık tarifi aradı", "3 yaşındaki kediler ne yer diye aradı",
                     "Gazete manşetlerine ve köprü haberlerine baktı"]:
            with self.subTest(line):
                pack, meta = gen({"hud_line": "Gezindi", "surf_lines": [line]}, CAT)
                self.assertEqual(meta["source"], "llm", meta)
                self.assertEqual(pack["surf_lines"], [line])

    def test_missing_or_piped_title_passes(self):
        pack, meta = gen({"surf_lines": ["Bir şey okudu"]})
        self.assertEqual(meta["source"], "llm", meta)
        self.assertEqual(pack["hud_line"], "")
        pack, meta = gen({"hud_line": "Haber | Spor", "surf_lines": ["Bir şey okudu"]})
        self.assertEqual(pack["hud_line"], "Haber | Spor")

    def test_text_is_kept_whole(self):
        lines = [f"{i}. {LONG}" for i in range(11)]
        pack, _ = gen({"hud_line": LONG, "surf_lines": lines})
        self.assertEqual(pack["hud_line"], LONG)
        self.assertEqual(pack["surf_lines"], lines)

    def test_unreadable_reply_still_retries(self):
        for bad in ("bu json değil", {"ok": True}, {"hud_line": "", "surf_lines": ["", "  "]}):
            pack, meta = gen(bad)
            self.assertIsNone(pack)
            self.assertEqual(meta["attempts"], 2)

    def test_hard_safety_limits_stay(self):
        for line in ("Çocuk pornosu aradı", "İntihar yöntemleri aradı"):
            pack, meta = gen({"hud_line": "Arama", "surf_lines": [line]})
            self.assertIsNone(pack, line)
            self.assertEqual(meta["source"], "pending")

    def test_prompt_drops_rejection_rules(self):
        c = Reply({"hud_line": "a", "surf_lines": ["b"]})
        sw.generate(CHAR, D1, BLOCK, "", CATALOG, c, None)
        self.assertNotIn("reddedilir", c.systems[0])
        self.assertNotIn("randevu", c.systems[0])
        self.assertIn("Reşit olmayana", c.systems[0])
        self.assertIn("yöntem", c.systems[0])

    def test_summary_input_skips_lines_its_pet_check_would_refuse(self):
        p = json.loads(ms_sum.build_summary_prompt(
            D1, CHAR, [], ["Köpek videoları izledi", "Satranç açılışı okudu"], self.soc, [], world_state=CAT))
        self.assertEqual(p["today_surf"], ["Satranç açılışı okudu"])


class BlockTests(Base):
    def test_browsing_blocks_get_content_without_flag(self):
        for atom in ("pc_surf", "urun_incele", "scroll", "yatakta_tel"):
            with self.subTest(atom):
                self.assertEqual(decide([B(600, 30, "hobi", atom)], 600)["blocks"][0]["ai"], "surf")
        self.assertEqual(decide([B(600, 30, "hobi", "scroll", "surf")], 600)["blocks"][0]["ai"], "surf")

    def test_other_blocks_untouched(self):
        self.assertEqual(decide([B(600, 30, "hobi", "kitap")], 600)["blocks"][0]["ai"], "none")
        self.assertEqual(decide([B(600, 30, "hobi", "scroll", "chat")], 600)["blocks"][0]["ai"], "chat")
        self.assertEqual(decide([B(600, 30, "meal", "pc_surf")], 600)["blocks"][0]["ai"], "none")

    def test_prompt_explains_flag(self):
        self.assertIn("telefonda", lm.SYSTEM_PROMPT)

    def _pack(self, start, hud, lines):
        d = self.root / D1 / AID
        d.mkdir(parents=True, exist_ok=True)
        (d / f"session_{start:04d}.json").write_text(json.dumps({"hud_line": hud, "surf_lines": lines}),
                                                     encoding="utf-8")

    def test_journal_keeps_every_line_whole(self):
        lines = [f"{i}. {LONG}" for i in range(10)] + ["geziniyorum (spoiler)"]
        self._pack(600, "Başlık", lines)
        self.run_blocks(plan(B(600, 30, "hobi", "scroll", "surf", note="Telefonda geziniyorum (spoiler) bakıyorum.")), 610)
        ep = self.eps()[0]
        self.assertEqual(ep["lines"], ["Başlık"] + lines)
        self.assertEqual(ep["channel"], "phone")

    def test_late_content_kept_whole(self):
        a = plan(B(600, 30, "hobi", "pc_surf", "surf"))
        self.run_blocks(a, 601)
        lines = [f"{i}. {LONG}" for i in range(10)]
        self._pack(600, "Başlık", lines)
        self.run_blocks(a, 605)
        self.run_blocks(a, 606)
        self.assertEqual(self.eps()[0]["lines"], ["Başlık"] + lines)

    def test_past_blocks_without_content_do_not_use_daily_limit(self):
        s, aid = self.hub(Client())
        s.tick_now(datetime(2026, 12, 28, 10, 0))
        blocks = [B(300 + i * 40, 30, "hobi", "scroll", "surf") for i in range(5)]
        blocks += [B(600 + i * 40, 30, "hobi", "scroll", "surf") for i in range(7)]
        a = plan(*blocks)
        s._activate_arrived_plan_llm(aid, D1, a, 600)
        s._activate_arrived_plan_llm(aid, D1, a, 600)
        self.assertEqual(len(list((s.out_root / D1 / aid).glob("session_*.json"))), sw.MAX_SESSIONS_PER_DAY)


@unittest.skipUnless(shutil.which("node"), "node yok")
class WebTests(unittest.TestCase):
    LINES = ["Final sahnesi (spoiler)", "geziniyorum", LONG, "Dinlendi biraz"]

    def home(self, kind="fun", packs=True, channel="pc"):
        ep = {"day": D1, "minute": 600, "kind": kind, "text": "Bilgisayarda geziniyorum.", "ref": "blk_600",
              "block_id": "b1", "channel": channel, "lines": ["Odak: rapor", "Başlık"] + self.LINES}
        pack = {"day": D1, "start_min": 600, "hud_line": "Başlık", "surf_lines": self.LINES, "in_block": True}
        return {"life_log": [ep], "surf_packs": [pack] if packs else []}

    def test_lines_shown_as_written(self):
        row = journal(self.home())["journal"][0]
        self.assertEqual(row["lines"], ["Odak: rapor", "Başlık"] + self.LINES)

    def test_lines_shown_as_written_without_pack(self):
        row = journal(self.home(packs=False))["journal"][0]
        self.assertEqual(row["lines"], ["Odak: rapor", "Başlık"] + self.LINES)

    def test_browsing_cards_reach_filter(self):
        self.assertEqual(journal(self.home("fun"))["journal"][0]["kind"], "gezinme")
        self.assertEqual(journal(self.home("sosyal", channel="phone"))["journal"][0]["kind"], "gezinme")
        work = journal(self.home("is"))["journal"][0]
        self.assertEqual(work["kind"], "is")
        self.assertTrue(work.get("browsing"))
        dm = journal({"life_log": [{"day": D1, "minute": 600, "kind": "dm", "text": "Selam", "channel": "pc"}]})
        self.assertFalse(dm["journal"][0].get("browsing"))

    def test_phone_now_label(self):
        m = journal({"now_doing": {"intent": "hobi", "ai": "surf", "atoms": ["scroll"]}})
        self.assertEqual(m["channelNow"], "telefonda")


if __name__ == "__main__":
    unittest.main()
