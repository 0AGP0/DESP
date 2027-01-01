#!/usr/bin/env python3
"""Web/API adversarial: boş agent, null alanlar, bozuk istek → çökme yok."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent
ROOT = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT / "tools" / "director"))

import live_scheduler as ls  # noqa: E402
import server as srv_mod  # noqa: E402


class WebAdversarialTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.sched = ls.LiveScheduler(
            cast_path=ROOT / "data" / "fixtures" / "cast_v1.json",
            out_root=base / "out",
            threads_root=base / "threads",
            social_path=base / "social.json",
            world_path=base / "world.json",
            budget_path=base / "budget.json",
            feed_path=base / "feed_posts.json",
            media_cache_path=base / "media_query_cache.json",
            budget_limit=400,
            offline=True,
        )
        self.sched.tick_now(datetime(2026, 11, 29, 9, 15))
        self.httpd = srv_mod.create_server(self.sched, host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _get(self, path: str) -> tuple[int, bytes]:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_home_requires_agent(self) -> None:
        st, raw = self._get("/api/home")
        self.assertEqual(st, 400)
        self.assertIn(b"agent", raw.lower())

    def test_home_unknown_agent(self) -> None:
        st, _ = self._get("/api/home?agent=no-such-desp")
        self.assertEqual(st, 400)

    def test_home_null_savings_and_sleep_ok(self) -> None:
        st, raw = self._get("/api/home?agent=desp-cast-01")
        self.assertEqual(st, 200)
        body = json.loads(raw)
        self.assertIn("savings_goal", body)
        self.assertIn("sleep", body)
        self.assertTrue(body["bonds"])
        self.assertIn("open_loops", body["bonds"][0])
        amap = (HUB_DIR / "web" / "api-map.js").read_text(encoding="utf-8")
        self.assertIn("mapSleep", amap)
        ray = (HUB_DIR / "web" / "lab" / "sade-ray.js").read_text(encoding="utf-8")
        self.assertIn("saveGoal", ray)
        self.assertNotIn(
            "S.savingsGoal.target * S.savingsGoal.progress",
            ray,
        )

    def test_world_weather_always(self) -> None:
        st, raw = self._get("/api/world")
        self.assertEqual(st, 200)
        body = json.loads(raw)
        self.assertIn("weather", body)
        self.assertTrue(body["weather"]["label"])

    def test_feed_threads_empty_ok(self) -> None:
        st, raw = self._get("/api/feed?limit=5")
        self.assertEqual(st, 200)
        self.assertIn("posts", json.loads(raw))
        st, raw = self._get("/api/threads?agent=desp-cast-01")
        self.assertEqual(st, 200)
        self.assertIn("threads", json.loads(raw))

    def test_api_map_stories_helper(self) -> None:
        amap = (HUB_DIR / "web" / "api-map.js").read_text(encoding="utf-8")
        self.assertIn("function mapStoriesFromFeed", amap)
        self.assertIn("mapStoriesFromFeed(feed, meName)", amap)

    def test_surf_pack_hud_line_not_false_pending(self) -> None:
        """session_writer hud_line taşıyor; map note boş sanıp Bekliyor dememeli."""
        day = self.sched.current_day
        aid = "desp-cast-01"
        adir = self.sched.out_root / day / aid
        adir.mkdir(parents=True, exist_ok=True)
        pack = {
            "kind": "surf",
            "hud_line": "Yağmur listesi açtı",
            "surf_lines": ["çalma listesi", "kısa mola"],
            "ai": "pc_surf",
        }
        # Dosya adı = block start_min (dakika); sunucu saati 09:15=555 → 0500 yaşanmış (K11 süzgeci)
        (adir / "session_0500.json").write_text(
            json.dumps(pack, ensure_ascii=False), encoding="utf-8"
        )
        st, raw = self._get(f"/api/home?agent={aid}")
        self.assertEqual(st, 200)
        home = json.loads(raw)
        self.assertTrue(home["surf_packs"])
        self.assertEqual(home["surf_packs"][0]["hud_line"], "Yağmur listesi açtı")
        amap = (HUB_DIR / "web" / "api-map.js").read_text(encoding="utf-8")
        self.assertIn("p.hud_line", amap)
        self.assertIn("surf_lines", amap)

    def test_past_day_surf_pack_reaches_home(self) -> None:
        """Günlük yaşam boyu; dünkü gezinme adımları da ev yükünde olmalı."""
        aid = "desp-cast-01"
        past = "2026-11-28"
        adir = self.sched.out_root / past / aid
        adir.mkdir(parents=True, exist_ok=True)
        (adir / "session_0700.json").write_text(
            json.dumps({
                "kind": "surf",
                "hud_line": "Dünkü forum",
                "surf_lines": ["dünkü ilan", "dünkü yorum"],
                "day": past,
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        self.sched.social.add_episode(
            aid, past, 700, "surf", "Dünkü forum",
            channel="pc", block_id=f"{past}:{aid}:700", ref=f"surf:{past}:{aid}:700",
        )
        st, raw = self._get(f"/api/home?agent={aid}")
        self.assertEqual(st, 200)
        home = json.loads(raw)
        days = {p.get("day") for p in home["surf_packs"]}
        self.assertIn(past, days)
        past_pack = next(p for p in home["surf_packs"] if p.get("day") == past)
        self.assertIn("dünkü ilan", past_pack.get("surf_lines") or [])

    def test_api_map_now_trend_surf_detail_order(self) -> None:
        """Şimdi (başlangıç/bitiş), ihtiyaç eğilimi, gezinme adımları + sohbet, yeni→eski sıra, gün başı."""
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const ctx = { todayIso: "2026-12-07", nowMin: 960, names: { "desp-cast-02": "Sena" } };
const home = {
  agent: { agent_id: "a", name: "Ada", alive: true },
  now_doing: { intent: "work", ai: "pc_is", atoms: ["pc_is", "mail"], room: "Salon", start_min: 901, end_min: 940 },
  needs: { hunger: 62, energy: 40, hygiene: 70, fun: 40, social: 30 },
  needs_trend: { window_min: 60, delta: { hunger: 12, energy: -8, hygiene: 0, fun: 3, social: -15 } },
  life_log: [
    { day: "2026-12-06", minute: 900, kind: "work", text: "Dün çalıştı", ref: "" },
    { day: "2026-12-07", minute: 0, kind: "career", text: "Gece Nöbetçisi", ref: "career_hired" },
    { day: "2026-12-07", minute: 700, kind: "surf", text: "Yağmur listesi açtı", ref: "" },
    { day: "2026-12-07", minute: 820, kind: "dm", text: "Sena ile yazıştı", ref: "" },
    { day: "2026-12-07", minute: 1439, kind: "digest", text: "Gün özeti satırı akışa sızmamalı", ref: "" },
    { day: "2026-12-07", minute: 1438, kind: "weekly", text: "Bu hafta özeti akışa sızmamalı", ref: "" },
  ],
  surf_packs: [
    { day: "2026-12-07", start_min: 700, hud_line: "Yağmur listesi açtı", surf_lines: ["çalma listesi", "kısa mola"],
      chat_with: "desp-cast-02", chat_turns: [{ role: "self", text: "Merhaba" }, { role: "other", text: "Selam" }] },
    { day: "2026-12-07", start_min: 905, pending: true, status: "pending", kind: "surf" },
  ],
  memory_timeline: [],
};
const m = A.mapHome(home, ctx);
if (m.doingSince !== "15:01" || m.doingUntil !== "15:40") throw new Error("şimdi saatleri " + m.doingSince + "/" + m.doingUntil);
if (m.doingDetail !== "bilgisayarda çalışıyor, e-postalara bakıyor") throw new Error("şimdi ayrıntı " + m.doingDetail);
if (!m.needsTrend || m.needsTrend.delta.social !== -15 || m.needsTrend.windowMin !== 60) throw new Error("trend");
const T = m.journal.map((j) => j.title);
const wantT = ["Gezinme oturumu", "Sena ile yazıştı", "Yağmur listesi açtı", "Yeni işe başladı: Gece Nöbetçisi", "Dün çalıştı"];
if (JSON.stringify(T) !== JSON.stringify(wantT)) throw new Error("journal sırası " + JSON.stringify(T));
const surf = m.journal[2];
if (surf.lines.length !== 2 || surf.chat.length !== 2 || surf.chat[0].role !== "self" || surf.chat[0].who !== "Ada") throw new Error("gezinme ayrıntısı " + JSON.stringify(surf));
if (surf.chatWith !== "Sena") throw new Error("sohbet kişisi");
if (!m.journal[0].pending || m.journal[0].lines !== null) throw new Error("bekleyen oturum");
if (m.journal[3].t !== "Gün başı") throw new Error("gün başı etiketi " + m.journal[3].t);
if (m.lifeLog.length !== 4 || m.lifeLog[0].pending !== true) throw new Error("az önce bugün/üstte " + JSON.stringify(m.lifeLog));
if (m.surf !== undefined) throw new Error("eski surf alanı kalmış");
const pastHome = {
  agent: home.agent, now_doing: home.now_doing, needs: home.needs,
  life_log: [
    { day: "2026-12-06", minute: 700, kind: "surf", text: "Dünkü forum", ref: "",
      lines: ["dünkü ilan", "dünkü yorum"] },
    { day: "2026-12-06", minute: 800, kind: "feed", text: "Paylaştı: Bugün uzun bir yürüyüş yaptım ve marketten ekmek aldım, dönüşte komşuya uğradım.", channel: "pc", ref: "" },
  ],
  surf_packs: [],
  memory_timeline: [],
};
const pastMap = A.mapHome(pastHome, ctx);
const pastSurf = pastMap.journal.find((j) => j.title === "Dünkü forum");
if (!pastSurf || pastSurf.lines.length !== 2) throw new Error("eski gezinme adımı " + JSON.stringify(pastSurf));
const share = pastMap.journal.find((j) => /Paylaştı:/.test(j.title || ""));
if (!share || share.kind === "gezinme") throw new Error("paylaşım gezinme sanıldı " + JSON.stringify(share));
if (!/komşuya uğradım/.test(share.title)) throw new Error("paylaşım kısaldı " + share.title);
if (T.some((t) => /akışa sızmamalı/.test(t))) throw new Error("digest/weekly journal'a sızdı");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_ray_renders_trend_detail_and_memory_split(self) -> None:
        """Ana: eğilim okları + şimdi ayrıntısı + tam metin; Günlük: gezinme adımları (ayrı blok yok); Anılar: Günlük'ten ayrı."""
        out = self._run_node(API_NODE_PRELUDE + RAY_LOAD + RAY_NODE_HELPERS + r"""
const A = window.DESP_API;
const ctx = { todayIso: "2026-12-07", nowMin: 960, names: { "desp-cast-02": "Sena" } };
const home = {
  agent: { agent_id: "a", name: "Ada", alive: true },
  now_doing: { intent: "work", ai: "pc_is", atoms: ["pc_is", "mail"], room: "Salon", start_min: 901, end_min: 940 },
  needs: { hunger: 62, energy: 40, hygiene: 70, fun: 40, social: 30 },
  needs_trend: { window_min: 60, delta: { hunger: 12, energy: -8, hygiene: 0, fun: 3, social: -15 } },
  life_log: [
    { day: "2026-12-07", minute: 0, kind: "career", text: "Gece Nöbetçisi", ref: "career_hired" },
    { day: "2026-12-07", minute: 700, kind: "surf", text: "Yağmur listesi açtı", ref: "" },
    { day: "2026-12-07", minute: 820, kind: "dm", text: "Sena ile yazıştı çok uzun bir cümle olsun diye ekliyorum ve sonu gözükmeli", ref: "" },
  ],
  surf_packs: [
    { day: "2026-12-07", start_min: 700, hud_line: "Yağmur listesi açtı", surf_lines: ["çalma listesi", "kısa mola"],
      chat_with: "desp-cast-02", chat_turns: [{ role: "self", text: "Merhaba" }, { role: "other", text: "Selam" }] },
  ],
  memory_timeline: [
    { kind: "milestone", source_kind: "career", day: "2026-12-07", minute: 0, text: "Gece Nöbetçisi", ref: "career_hired" },
    { kind: "weekly", day: "2026-12-06", text: "Haftalık özet metni" },
  ],
};
const cast = [{ id: "a", name: "Ada", hue: 40, alive: true }];
const sample = A.mapHome(home, ctx);
const ui = mount(cast, sample, null);
let h = ui.html();
if (!h.includes("▲ +12") || !h.includes("▼ −15")) throw new Error("eğilim okları yok");
if (!h.includes("Tokluk")) throw new Error("tokluk etiketi yok");
if (!h.includes("Son 60 dakikadaki değişim")) throw new Error("trend notu yok");
if (!h.includes("bilgisayarda çalışıyor")) throw new Error("şimdi ayrıntısı yok");
if (!h.includes("Sena ile yazıştı çok uzun bir cümle olsun diye ekliyorum ve sonu gözükmeli")) throw new Error("az önce metni kesilmiş");
if (h.indexOf("Gezinme oturumu") > h.indexOf("Sena ile yazıştı")) throw new Error("az önce yeni üstte değil");
ui.tab("gunluk");
h = ui.html();
if (!h.includes("çalma listesi") || !h.includes("kısa mola")) throw new Error("gezinme adımları günlükte yok");
if (h.includes('class="j-extra j-surf"')) throw new Error("ayrı gezinme bloğu kalmış");
if (!h.includes("Gün başı")) throw new Error("günlük gün başı");
ui.tab("anilar");
h = ui.html();
if (!h.includes("damıtılmış")) throw new Error("anı açıklaması yok");
if (!h.includes("Dönüm noktaları") || !h.includes("Yeni işe başladı: Gece Nöbetçisi")) throw new Error("dönüm noktası yok");
if (h.includes("Yağmur listesi açtı") || h.includes("Sena ile yazıştı")) throw new Error("günlük olayları anılarda tekrarlanmış");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_ray_anilar_reflection_layer(self) -> None:
        """Faz 2: yansıma kaydı Anılar'da kendi katmanında (Dönüm noktalarından önce), Günlük'te yok."""
        out = self._run_node(API_NODE_PRELUDE + RAY_LOAD + RAY_NODE_HELPERS + r"""
const A = window.DESP_API;
const ctx = { todayIso: "2026-12-07", nowMin: 960, names: {} };
const home = {
  agent: { agent_id: "a", name: "Ada", alive: true },
  memory_timeline: [
    { kind: "reflection", day: "2026-12-06", text: "Kayıp beni sohbete yaklaştırdı." },
    { kind: "milestone", source_kind: "career", day: "2026-12-07", minute: 0, text: "Gece Nöbetçisi", ref: "career_hired" },
    { kind: "weekly", day: "2026-12-05", text: "Haftalık özet metni" },
  ],
};
const cast = [{ id: "a", name: "Ada", hue: 40, alive: true }];
const sample = A.mapHome(home, ctx);
if (!sample.memories.some((m) => m.kind === "reflection" && m.text === "Kayıp beni sohbete yaklaştırdı.")) throw new Error("yansıma eşlenmedi");
const ui = mount(cast, sample, null);
ui.tab("anilar");
const h = ui.html();
if (!h.includes('data-layer="yansima"') || !h.includes("Yansımalar")) throw new Error("yansıma katmanı yok");
if (h.indexOf("Yansımalar") > h.indexOf("Dönüm noktaları")) throw new Error("katman sırası yanlış");
if (!h.includes("Kayıp beni sohbete yaklaştırdı.")) throw new Error("yansıma metni yok");
if (h.includes("undefined") || h.includes("NaN")) throw new Error("undefined/NaN sızdı");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_concurrent_home_world_health(self) -> None:
        import concurrent.futures

        def hit(path: str) -> int:
            st, _ = self._get(path)
            return st

        paths = [
            "/api/health",
            "/api/world",
            "/api/home?agent=desp-cast-01",
            "/api/feed?limit=3",
            "/api/agents",
        ] * 8
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            codes = list(ex.map(hit, paths))
        self.assertTrue(all(c == 200 for c in codes), codes[:10])

    def test_mobile_clock_in_ray(self) -> None:
        ray = (HUB_DIR / "web" / "lab" / "sade-ray.js").read_text(encoding="utf-8")
        mobile = ray.split("mobile-top")[1].split("mobile-nav")[0]
        self.assertIn("gameClock", mobile)
        self.assertIn("lifeSatisfaction", ray)

    # —— Web istemci: boş dms, token, XSS, canlı poll ——

    def _run_node(self, script: str) -> str:
        node = shutil.which("node")
        if not node:
            self.skipTest("node yok")
        r = subprocess.run(
            [node, "-e", script],
            capture_output=True,
            text=True,
            timeout=20,
            cwd=str(HUB_DIR / "web"),
        )
        self.assertEqual(r.returncode, 0, r.stderr or r.stdout)
        return r.stdout

    def test_ray_empty_dms_no_crash_turkish_skeleton(self) -> None:
        out = self._run_node(RAY_NODE_PRELUDE + r"""
const modeFns = [];
const tabFns = [];
const root = makeRoot(function (sel) {
  if (sel === "[data-tab]") {
    return [{ dataset: { tab: "desp" }, addEventListener: (e, f) => tabFns.push(f) }];
  }
  if (sel === "[data-mode]") {
    return [{ dataset: { mode: "yazisma" }, addEventListener: (e, f) => modeFns.push(f) }];
  }
  return [];
});
for (const dms of [[], undefined, null]) {
  modeFns.length = 0;
  tabFns.length = 0;
  const sample = baseSample();
  sample.dms = dms;
  window.mountRay(root, { cast: [{ id: "x", name: "Mira", hue: 40, alive: true }], sample });
  tabFns[0]();
  modeFns[modeFns.length - 1]();
  if (!root.innerHTML.includes("Henüz yazışma yok")) throw new Error("boş iskelet yok");
  if (!root.innerHTML.includes("skel-block")) throw new Error("skeleton yok");
}
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_ray_escapes_user_and_llm_text(self) -> None:
        out = self._run_node(RAY_NODE_PRELUDE + r"""
const root = makeRoot(() => []);
const evil = '<img src=x onerror=alert(1)>';
const sample = baseSample();
sample.doing = evil;
sample.room = '"><script>alert(2)</script>';
sample.lifeLog = [{ t: evil, text: evil }];
sample.thoughts = [{ label: evil, delta: 1 }];
window.mountRay(root, { cast: [{ id: "x", name: "Mira", hue: 40, alive: true }], sample });
const html = root.innerHTML;
if (html.includes("<img src=x")) throw new Error("XSS: img");
if (html.includes("<script>alert")) throw new Error("XSS: script");
if (!html.includes("&lt;img src=x onerror=alert(1)&gt;")) throw new Error("kaçış yok");
if (window.escapeHtml("<&>\"'") !== "&lt;&amp;&gt;&quot;&#39;") throw new Error("escapeHtml");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_api_map_token_query_and_401_turkish(self) -> None:
        out = self._run_node(r"""
const fs = require("fs");
const vm = require("vm");
const calls = [];
let status = 200;
global.window = {
  location: { search: "?token=gizli" },
  sessionStorage: { _m: {}, getItem(k) { return this._m[k] || null; }, setItem(k, v) { this._m[k] = v; } },
};
global.fetch = async (url, init) => {
  calls.push([url, init]);
  return { ok: status === 200, status, json: async () => ({ ok: true }) };
};
vm.runInThisContext(fs.readFileSync("api-map.js", "utf8"));
(async () => {
  await window.DESP_API.fetchJson("/api/health");
  await window.DESP_API.fetchJson("/api/home?agent=a");
  if (calls[0][0] !== "/api/health?token=gizli") throw new Error(calls[0][0]);
  if (calls[1][0] !== "/api/home?agent=a&token=gizli") throw new Error(calls[1][0]);
  if (calls[0][1].headers.Authorization !== "Bearer gizli") throw new Error("Bearer yok");
  status = 401;
  let msg = "";
  try { await window.DESP_API.fetchJson("/api/health"); } catch (e) { msg = e.message; }
  if (!msg.includes("kişisel izleme") && !msg.includes("Kişisel")) throw new Error(msg);
  global.fetch = async () => { throw new TypeError("Failed to fetch"); };
  try { await window.DESP_API.fetchJson("/api/health"); msg = ""; } catch (e) { msg = e.message; }
  if (!msg.includes("sessiz")) throw new Error(msg);
  console.log("ok");
})().catch((e) => { console.error(e); process.exit(1); });
""")
        self.assertIn("ok", out)

    def test_api_token_query_accepted_by_server(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = srv_mod.create_server(
            self.sched, host="127.0.0.1", port=0, hub_token="secret"
        )
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        st, _ = self._get("/api/home?agent=desp-cast-01")
        self.assertEqual(st, 401)
        st, _ = self._get("/api/home?agent=desp-cast-01&token=secret")
        self.assertEqual(st, 200)

    # —— Ürün-tam UI: TR sözlükler, gerçek alanlar, kabuklar ——

    def test_api_map_turkish_dicts_and_real_fields(self) -> None:
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const ag = (over) => Object.assign({
  agent_id: "a", name: "Mira", alive: true, current_room: "Living", money: 100, debt: 0,
  invested: 0, rent_due_in_days: 5, rent_amount: 50, health: 80, mood: 70, depression: 0,
  depression_stage: "none", vitality: 60, illness: 0, age: 34, life_stage: "yetişkin",
  retired: false, life_satisfaction: 60, device_online: true,
}, over || {});
const ctx = { todayIso: "2026-12-07", nowMin: 600, names: {} };
const home = (over) => Object.assign({
  agent: ag(), archetype: "night_owl", blurb: "x",
  descriptors: ["çok gece kuşu", "biraz tutumlu", "biraz tutumlu"],
  now_doing: { intent: "work_desk", ai: "none", atoms: ["ders"] },
  needs: { hunger: 80, energy: 70, hygiene: 60, fun: 50, social: 40 },
  traits: { sociability: 0.8 }, thoughts: [], orders: [], life_log: [], economy_log: [],
}, over || {});

/* archetype / life_stage / intent / kanal */
let m = A.mapHome(home(), ctx);
if (m.archetype !== "Gece kuşu") throw new Error("archetype " + m.archetype);
if (m.lifeStage !== "Yetişkin") throw new Error("lifeStage " + m.lifeStage);
if (m.doing !== "Masa başında çalışıyor") throw new Error("doing " + m.doing);
if (m.channelNow !== null) throw new Error("ai none tire/değer olmamalı: " + m.channelNow);
if (/work_desk|night_owl/.test(JSON.stringify([m.doing, m.archetype]))) throw new Error("İngilizce sızdı");
if (m.descriptors.length !== 2 || m.descriptors[0] !== "çok gece kuşu") throw new Error("descriptors");
if (!m.punchLine || !/gece kuşu/i.test(m.punchLine)) throw new Error("punchLine " + m.punchLine);
m = A.mapHome(home({ career: {
  status: "employed", title: "Editör", employer: "X", field: "medya", shift: "gündüz",
  tier: 1, xp: 0, tier_names: ["A","B","C","D","E"], fit_reason: "Sosyal olduğu için.",
}}), ctx);
if (!m.career || m.career.fitReason !== "Sosyal olduğu için.") throw new Error("fitReason");
for (const [k, v] of [["socialite", "Sosyal"], ["desk_bee", "Çalışkan"], ["risk_taker", "Risk sever"], ["planner", "Planlı"], ["balanced", "Dengeli"]]) {
  if (A.archetypeTr(k) !== v) throw new Error("arketip " + k);
}
if (A.lifeStageTr("orta_yaş") !== "Orta yaş" || A.lifeStageTr("genç_yetişkin") !== "Genç yetişkin") throw new Error("evre");
if (A.lifeStageTr("elder") !== "Yaşlı") throw new Error("evre en");
m = A.mapHome(home({ now_doing: { intent: "social_pm", ai: "chat", atoms: ["tel_chat"] } }), ctx);
if (m.doing !== "Öğleden sonra sosyalleşiyor" || m.channelNow !== "telefonda") throw new Error(m.doing + "|" + m.channelNow);
m = A.mapHome(home({ now_doing: { intent: "surf", ai: "surf", atoms: [] } }), ctx);
if (m.channelNow !== "bilgisayarda") throw new Error("surf kanal");
m = A.mapHome(home({ now_doing: { intent: "bilinmeyen_blok", ai: "none", atoms: ["kahve", "mail"] } }), ctx);
if (m.doing !== "Kahve içiyor") throw new Error("atom yedek: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "hobi", ai: "none", atoms: ["ders"] } }), ctx);
if (m.doing !== "Ders çalışıyor") throw new Error("hobi ders gizlendi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "hobi", ai: "none", atoms: ["foto_arsiv"] } }), ctx);
if (m.doing !== "Fotoğraflarını düzenliyor") throw new Error("hobi arsiv gizlendi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "hobi", ai: "none", atoms: ["cizim"] } }), ctx);
if (m.doing !== "Çizim yapıyor") throw new Error("hobi cizim gizlendi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "hobi", ai: "none", atoms: ["pencere"] } }), ctx);
if (m.doing !== "Pencereden bakıyor") throw new Error("hobi pencere gizlendi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "hobi", ai: "none", atoms: ["muzik"] } }), ctx);
if (m.doing !== "Müzik dinliyor") throw new Error("hobi muzik gizlendi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "hobi", ai: "none", atoms: ["dans"] } }), ctx);
if (m.doing !== "Dans ediyor") throw new Error("hobi dans gizlendi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "dinlen", ai: "none", atoms: ["dinlen"] } }), ctx);
if (m.doing !== "Dinleniyor") throw new Error("dinlen etiketi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "hobi", ai: "none", atoms: [] } }), ctx);
if (m.doing !== "Hobisiyle uğraşıyor") throw new Error("atomsuz hobi: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "work", ai: "none", atoms: ["pc_surf"] } }), ctx);
if (m.doing !== "Çalışıyor") throw new Error("iş etiketi değişti: " + m.doing);
m = A.mapHome(home({ now_doing: { intent: "Bahçede yürüyüş", ai: "none", atoms: [] } }), ctx);
if (m.doing !== "Bahçede yürüyüş") throw new Error("serbest TR metin korunmalı");
m = A.mapHome(home({ now_doing: null }), ctx);
if (m.doing !== "Bekliyor" || m.channelNow !== null) throw new Error("now_doing yok");

/* savings_goal: item / target_price / saved */
m = A.mapHome(home({ savings_goal: { shop: "Sanal Çarşı", item: "Kışlık mont", target_price: 2800, saved: 700, reason: "soğuk" } }), ctx);
const sg = m.savingsGoal;
if (!sg || sg.item !== "Kışlık mont" || sg.target !== 2800 || sg.saved !== 700 || sg.progress !== 25) throw new Error(JSON.stringify(sg));
if (A.mapHome(home({ savings_goal: null }), ctx).savingsGoal !== null) throw new Error("null hedef");

/* pet hunger / affection */
m = A.mapHome(home({ pet: { name: "Pati", species: "kedi", stage: "yavru", hunger: 80, affection: 40, alive: true } }), ctx);
if (!m.pet || m.pet.hunger !== 80 || m.pet.affection !== 40 || m.pet.care !== 60 || m.pet.mood !== "mutlu") throw new Error(JSON.stringify(m.pet));
m = A.mapHome(home({ pet: { name: "Pati", species: "kedi", stage: "yaşlı", hunger: 20, affection: 90 } }), ctx);
if (m.pet.mood !== "aç") throw new Error("aç ruh hali");

/* orders: yalnız yolda; teslim/kullanıldı/satıldı envanter */
m = A.mapHome(home({ orders: [
  { status: "yolda", item: "Lamba", day: "2026-12-06", delivery_spot: "HolDis", price: 300 },
  { status: "teslim", item: "Kupa", day: "2026-12-05", delivered_day: "2026-12-06", placement: "oda" },
  { status: "kullanıldı", item: "Kitap", day: "2026-12-01", placement: "dolap" },
  { status: "satıldı", item: "Saat", day: "2026-11-30", sold_day: "2026-12-04" },
  { id: "food-2026-12-07-a-1", kind: "food", status: "teslim", item: "Kahvaltı tabağı", day: "2026-12-07", delivered_day: "2026-12-07" },
] }), ctx);
if (m.orders.length !== 1 || m.orders[0].item !== "Lamba" || m.orders[0].status !== "yolda") throw new Error("orders " + JSON.stringify(m.orders));
if (m.orders[0].place !== "Kapı önü") throw new Error("teslim noktası TR: " + m.orders[0].place);
if (m.inventory.length !== 3) throw new Error("envanter " + m.inventory.length);
if (m.inventory.some((it) => it.item === "Kahvaltı tabağı")) throw new Error("yemek eşyada");
if (m.inventory[0].place !== "Oda") throw new Error("yerleşim");
m = A.mapHome(home({ orders: [
  { status: "kapida", item: "Kitaplık", day: "2026-12-07", delivery_spot: "HolDis", price: 900 },
] }), ctx);
if (m.orders.length !== 1 || m.orders[0].status !== "kapıda bekliyor") throw new Error("kapıdaki sipariş " + JSON.stringify(m.orders));
const dm = A.mapThreads([{
  pair: ["a", "b"],
  messages: [
    { author: "a", to: "b", text: "dün", day: "2026-12-06", minute: 21 * 60 + 10 },
    { author: "b", to: "a", text: "bugün", day: "2026-12-07", minute: 14 * 60 + 5 },
  ],
}], "a", { a: "Ada", b: "Bora" }, "2026-12-07")[0];
if (dm.thread[0].day !== "6 Aralık 2026" || dm.thread[1].day !== "Bugün") throw new Error("dm gün " + JSON.stringify(dm.thread));
if (dm.thread[0].dayKey !== "2026-12-06") throw new Error("dm gün anahtarı");

/* career unemployed / retired / employed */
const tn = ["Çırak", "Uzman", "Usta", "Baş", "Zirve"];
m = A.mapHome(home({ career: { status: "unemployed", title: "Editör", employer: "Kurum", tier: 2, tier_names: tn, unemployed_days: 1 } }), ctx);
if (!m.career || m.career.status !== "unemployed" || m.career.title !== "İşsiz" || m.career.former !== "Uzman") throw new Error(JSON.stringify(m.career));
m = A.mapHome(home({ agent: ag({ age: 66, retired: true, life_stage: "yaşlı" }), career: { status: "retired", title: "Editör", tier: 3, tier_names: tn } }), ctx);
if (!m.career || m.career.status !== "retired" || m.career.title !== "Emekli" || m.lifeStage !== "Emekli" || !m.retired) throw new Error(JSON.stringify([m.career, m.lifeStage]));
m = A.mapHome(home({ agent: ag({ retired: true }), career: null }), ctx);
if (!m.career || m.career.status !== "retired") throw new Error("retired bayrağı, kariyer null");
m = A.mapHome(home({ career: { status: "employed", title: "Editör", employer: "Kurum", shift: "gece", tier: 2, tier_names: tn, xp: 90 } }), ctx);
if (m.career.status !== "employed" || m.career.title !== "Uzman" || m.career.next !== 180 || m.career.xp !== 90) throw new Error(JSON.stringify(m.career));
if (m.career.roleTitle !== "Editör") throw new Error("iş adı " + m.career.roleTitle);
m = A.mapHome(home({
  career: { status: "employed", title: "Editör", employer: "Kurum", shift: "gece", tier: 2, tier_names: tn, xp: 90 },
  last_work: { day: "2026-12-07", hours: 6.5, perf_pct: 88, earned_net: 420, tier_title: "Uzman" },
}), ctx);
if (!m.career.lastWork || m.career.lastWork.hours !== 6.5 || m.career.lastWork.pay !== 420) throw new Error("son iş " + JSON.stringify(m.career.lastWork));
if (A.mapHome(home({ career: { status: "pending", title: "", pending_reason: "llm" } }), ctx).career !== null) throw new Error("pending kariyer");

/* thought id → TR sözlük */
const th = A.mapThoughts([
  { id: "rent_paid", label: "kirayı zamanında ödedi", delta: 5, days_left: 1 },
  { id: "world_bull", label: "", delta: 4 },
  { id: "pet_vet_skip", label: "pet_vet_skip", delta: -4 },
  { id: "mourning_desp-x", label: "", delta: -10 },
  "sleep_collapse",
  { id: "yok_boyle_id", label: "yok_boyle_id" },
]);
const L = th.map((t) => t.label);
if (L[0] !== "kirayı zamanında ödedi") throw new Error("sunucu etiketi korunmalı: " + L[0]);
if (L[1] !== "Piyasalar yükselişte") throw new Error(L[1]);
if (L[2] !== "Veteriner ertelendi") throw new Error(L[2]);
if (L[3] !== "Yakınını kaybetti") throw new Error(L[3]);
if (L[4] !== "Bayıldı; zorunlu dinlenme") throw new Error(L[4]);
if (/_/.test(L[5])) throw new Error("alt çizgi sızdı: " + L[5]);
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_api_map_structured_episode_wall_memory_economy(self) -> None:
        """Host olayları ref + LLM yükü; etiket UI sözlüğünde, İngilizce kod ekrana çıkmaz."""
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const ctx = { todayIso: "2026-12-07", nowMin: 600, names: {} };
const eps = [
  { day: "2026-12-07", minute: 10, kind: "career", text: "Gece Nöbetçisi", ref: "career_hired" },
  { day: "2026-12-07", minute: 20, kind: "career", text: "", ref: "career_stay" },
  { day: "2026-12-07", minute: 30, kind: "mourning", text: "Mira", ref: "mourning:close" },
  { day: "2026-12-07", minute: 40, kind: "goal", text: "Plak", ref: "savings_goal_set:2800" },
  { day: "2026-12-07", minute: 50, kind: "world", text: "", ref: "life_stage:orta_yaş" },
  { day: "2026-12-07", minute: 55, kind: "world", text: "", ref: "rent_overdue" },
  { day: "2026-12-07", minute: 60, kind: "dm", text: "Kaan: selam" },
];
const m = A.mapHome({
  agent: { agent_id: "a", name: "Ada", alive: true },
  life_log: eps.slice().reverse(),
  memory_timeline: [
    { kind: "yearly", day: "2026-12-07", age: 31, title: "Sessiz yıl", text: "Bölüm", label: "x" },
    { kind: "weekly", day: "2026-12-06", label: "Haftalık özet · 2026-12-06", text: "Hafta" },
    { kind: "milestone", source_kind: "career", day: "2026-12-07", minute: 10, text: "Gece Nöbetçisi", ref: "career_hired" },
    { kind: "digest", day: "2026-12-07", text: "Gün özeti anı değildir" },
  ],
  wall_posts: [{ day: "2026-12-07", kind: "career_hired", text: "Gece Nöbetçisi" },
               { day: "2026-12-07", kind: "yearly", text: "Sessiz yıl" }],
  economy_log: [{ day: "2026-12-07", kind: "rent_late_fee", amount: -200, note: "kira gecikme borcu" },
                { day: "2026-12-07", kind: "pension", amount: 300, note: "emekli maaşı" },
                { day: "2026-12-07", kind: "food_cheap", amount: -90, note: "ucuz öğün" }],
}, ctx);
const T = m.lifeLog.map((e) => e.text);
/* Yeni → eski: en yeni (dakika 60) üstte, gün başı kararı (eklenme sırası ne olursa olsun) altta */
const want = ["Kaan: selam", "Kira gecikti", "Yaşam evresi değişti: Orta yaş",
  "Birikim hedefi koydu (2.800 ₺): Plak", "Yakın arkadaşını kaybetti: Mira",
  "Mesleğinde devam etmeye karar verdi", "Yeni işe başladı: Gece Nöbetçisi"];
if (JSON.stringify(T) !== JSON.stringify(want)) throw new Error("lifeLog " + JSON.stringify(T));
if (m.journal[5].title !== want[5]) throw new Error("journal " + JSON.stringify(m.journal[5]));
if (m.journal[6].title !== want[6] || m.journal[6].kind !== "is") throw new Error("journal hired " + JSON.stringify(m.journal[6]));
if (m.journal[0].kind !== "sosyal") throw new Error("journal kind dm");
const mem = m.memories;
if (mem.length !== 3) throw new Error("anı sayısı " + mem.length + " " + JSON.stringify(mem));
if (mem[0].day !== "Bugün · 31. yaş" || mem[0].title !== "Sessiz yıl" || mem[0].text !== "Bölüm") throw new Error("yıl " + JSON.stringify(mem[0]));
if (/2026-12-06/.test(mem[1].day)) throw new Error("ham ISO tarih: " + mem[1].day);
if (mem[2].kind !== "milestone" || mem[2].text !== "Yeni işe başladı: Gece Nöbetçisi") throw new Error("dönüm noktası " + JSON.stringify(mem[2]));
if (m.wall[0].text !== "Yeni iş: Gece Nöbetçisi" || m.wall[1].text !== "Yıllık bölüm: Sessiz yıl") throw new Error("duvar " + JSON.stringify(m.wall));
const kinds = m.economy.map((e) => e.kind);
if (JSON.stringify(kinds) !== JSON.stringify(["yemek", "is", "kira"])) throw new Error("ekonomi " + JSON.stringify(kinds));
if (/[a-z]+_[a-z]+/.test(JSON.stringify([T, mem, m.wall]))) throw new Error("makine kodu sızdı");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_shells_take_shared_feed_world_calendar(self) -> None:
        out = self._run_node(API_NODE_PRELUDE + r"""
const shared = {
  feed: [{ who: "Sena", caption: "Merhaba", ago: "5 dk", likes: 1, comments: 0, hue: 30 }],
  worldEvents: [{ kind: "hava", text: "Açık · 8°C" }],
  weeklyEvent: { tier: "weekly", headline: "Haftalık olay", body: "Şehir hareketli.", pending: false, chips: ["Sosyal hava"] },
  dailyBulletin: { tier: "daily", headline: "Bir haber", body: "Mahallede gündem.", pending: false, chips: [] },
  recentNews: [{ kind: "haber", text: "Bir haber — Mahallede gündem." }],
  calendar: { season: "Kış", weekend: true, holiday: null },
  market: { regime: "yükseliş", inflation: "1.00%" },
  todayIso: "2026-12-07", nowMin: 615,
};
const cast = { id: "c1", name: "Aras", hue: 280, alive: false,
  memorial: { cause: "old_age", room: "Yatak", date: "2026-12-01", text: "" } };
const dead = window.DESP_deadShell(cast, shared);
const pend = window.DESP_pendingShell({ id: "c2", name: "Lara", alive: true }, shared);
for (const s of [dead, pend]) {
  if (s.feed.length !== 1 || s.feed[0].who !== "Sena") throw new Error("feed paylaşılmadı");
  if (s.world.length !== 1) throw new Error("world paylaşılmadı");
  if (s.calendar.season !== "Kış" || s.calendar.weekend !== true) throw new Error("takvim");
  if (s.market.regime !== "yükseliş") throw new Error("piyasa");
  if (s.gameClock !== "10:15") throw new Error("saat " + s.gameClock);
  if (!Array.isArray(s.stories) || s.stories[0].who !== "Sena") throw new Error("hikâye");
  if (typeof s.punchLine !== "string" && s.punchLine != null) throw new Error("punchLine tip");
  for (const k of ["dms", "wall", "bonds", "orders", "inventory", "economy", "memories", "traits", "pastPets", "completedGoals", "thoughts", "journal", "lifeLog", "alerts", "descriptors", "surf"]) {
    if (!Array.isArray(s[k])) throw new Error("dizi yok: " + k);
  }
  if (typeof s.needs !== "object" || s.needs === null) throw new Error("needs");
}
if (dead.alive !== false || dead.memorial.cause !== "old_age") throw new Error("ölü kabuk");
if (!pend.pending || pend.alive !== true) throw new Error("bekleyen kabuk");
/* shared yok / bozuk → çökme yok, tanımlı değerler */
for (const bad of [undefined, null, {}, { feed: null, worldEvents: "x", calendar: 5, market: null }]) {
  for (const s of [window.DESP_deadShell(cast, bad), window.DESP_pendingShell(cast, bad)]) {
    if (!Array.isArray(s.feed) || !Array.isArray(s.world)) throw new Error("dizi");
    if (!s.calendar || typeof s.calendar !== "object" || !s.market) throw new Error("takvim/piyasa undefined");
  }
}
window.DESP_deadShell(undefined, shared);
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_ray_shells_and_pages_render_without_undefined(self) -> None:
        out = self._run_node(API_NODE_PRELUDE + RAY_LOAD + RAY_NODE_HELPERS + r"""
const shared = {
  feed: [{ who: "Sena", caption: "Merhaba", ago: "5 dk", likes: 1, comments: 0, hue: 30 }],
  worldEvents: [{ kind: "hava", text: "Açık · 8°C" }],
  weeklyEvent: { tier: "weekly", headline: "Haftalık olay", body: "Şehir hareketli.", pending: false, chips: ["Sosyal hava"] },
  dailyBulletin: { tier: "daily", headline: "Bir haber", body: "Mahallede gündem.", pending: false, chips: [] },
  recentNews: [{ kind: "haber", text: "Bir haber — Mahallede gündem." }],
  calendar: { season: "Kış", weekend: false, holiday: null },
  market: { regime: "durağan", inflation: "" },
  todayIso: "2026-12-07", nowMin: 600,
};
const cast = [
  { id: "x", name: "Mira", hue: 40, alive: true },
  { id: "d", name: "Aras", hue: 280, alive: false, memorial: { cause: "old_age", room: "Yatak", date: "1 Aralık 2026", text: "" } },
  { id: "p", name: "Lara", hue: 320, alive: true },
];
const sample = baseSample();
const ui = mount(cast, sample, shared);
for (const id of ["d", "p"]) {
  ui.pick(id);
  for (const t of ["ana", "gunluk", "desp", "ekonomi", "kariyer", "iliski", "anilar", "dunya"]) {
    ui.tab(t);
    if (/undefined|NaN|\[object/.test(ui.html())) throw new Error(id + "/" + t + " undefined sızdı");
  }
  ui.tab("dunya");
  if (!ui.html().includes("Kış")) throw new Error(id + ": takvim yok");
  if (!ui.html().includes("Bugünün gazetesi")) throw new Error(id + ": gazete yok");
  if (!ui.html().includes("Bir haber")) throw new Error(id + ": dünya yok");
  if (!ui.html().includes("Bu haftanın olayı")) throw new Error(id + ": haftalık yok");
  ui.tab("desp");
  if (!ui.html().includes("Merhaba")) throw new Error(id + ": feed yok");
}
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_ray_ana_hides_none_channel_and_profile_descriptors(self) -> None:
        out = self._run_node(API_NODE_PRELUDE + RAY_LOAD + RAY_NODE_HELPERS + r"""
const cast = [{ id: "x", name: "Mira", hue: 40, alive: true }];
const sample = baseSample();
sample.channelNow = null;
sample.room = "Salon";
sample.doing = "Masa başında çalışıyor";
sample.archetype = "Gece kuşu";
sample.descriptors = ["çok gece kuşu", "biraz tutumlu"];
sample.punchLine = "Gece kuşu; geç saatlerde daha canlıdır.";
sample.identityParagraphs = [
  "Gece kuşu; geç saatlerde daha canlıdır.",
  "İnsanlarla seçici; az ve derin bağ ister, kalabalık yorar.",
];
sample.identitySpectrum = [
  { key: "chronotype", label: "Uyku saati", low: "erken kalkan", high: "gece kuşu", v: 0.85, lean: "high", phrase: "Gece kuşu", strong: true },
];
sample.passions = ["müzik"];
sample.career = { status: "employed", title: "Gece denetçisi", roleTitle: "Gece denetçisi", shift: "gece", employer: "X", level: 1, xp: 0, next: 60 };
sample.age = 34; sample.lifeStage = "Yetişkin";
sample.thoughts = [{ id: "world_bull", label: "", delta: 4 }];
const ui = mount(cast, sample, null);
let h = ui.html();
if (!h.includes('<div class="room">Salon</div>')) throw new Error("kanal none → yalnız oda");
if (!h.includes("Piyasalar yükselişte")) throw new Error("thought id sözlüğü ray'de yok");
if (!h.includes("çok gece kuşu") || !h.includes("Gece denetçisi")) throw new Error("Ana kimlik şeridi yok");
sample.channelNow = "telefonda";
const ui2 = mount(cast, sample, null);
if (!ui2.html().includes("Salon · telefonda")) throw new Error("kanal etiketi");
ui2.profil();
h = ui2.html();
if (!h.includes("Kişilik özeti")) throw new Error("descriptors profilde yok");
if (!h.includes("çok gece kuşu") || !h.includes("biraz tutumlu")) throw new Error("descriptor metni");
if (!h.includes("Gece kuşu; geç saatlerde daha canlıdır.")) throw new Error("kimlik paragrafı yok");
if (!h.includes("Kişilik kutupları") || !h.includes("Uyku saati")) throw new Error("spektrum yok");
if (h.includes("profil-arch")) throw new Error("arketip hero kalmamalı");
if (!h.includes("34 yaş · Yetişkin")) throw new Error("yaş · evre");
ui2.tab("kariyer");
h = ui2.html();
if (!h.includes("Kimlik") || !h.includes("çok gece kuşu")) throw new Error("Kariyer kimlik yok");
if (!h.includes("id-spectrum") || !h.includes("id-para")) throw new Error("Kariyer portre/spektrum yok");
if (h.includes("kar-trait-grid") || h.includes("kar-traits")) throw new Error("8 metre grid kalmamalı");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_ray_economy_savings_pet_orders_and_career_states(self) -> None:
        out = self._run_node(API_NODE_PRELUDE + RAY_LOAD + RAY_NODE_HELPERS + r"""
const cast = [{ id: "x", name: "Mira", hue: 40, alive: true }];
const A = window.DESP_API;
const sample = baseSample();
sample.savingsGoal = A.mapSavingsGoal({ shop: "S", item: "Kışlık mont", target_price: 2800, saved: 700 });
sample.pet = A.mapPet({ name: "Pati", species: "kedi", stage: "yavru", hunger: 80, affection: 40 });
sample.orders = [{ item: "Lamba", status: "yolda", place: "Kapı önü", when: "6 Aralık 2026", price: 300 },
                 { item: "Eski", status: "teslim", place: "Oda", when: "" }];
sample.inventory = [{ item: "Kupa", place: "Oda", since: "5 Aralık 2026", status: "teslim" }];
let ui = mount(cast, sample, null);
ui.tab("ekonomi");
let h = ui.html();
if (!h.includes("Kışlık mont")) throw new Error("birikim item");
if (!h.includes("Biriken 700") || !h.includes("Kalan 2.100")) throw new Error("saved/kalan yanlış: " + h.match(/Biriken[^<]*/));
if (!h.includes("width:25%")) throw new Error("birikim yüzdesi");
if (!h.includes("Tokluk") || !h.includes("Sevgi")) throw new Error("pet bar");
if (!h.includes("Lamba") || h.includes("Eski")) throw new Error("siparişler yalnız yolda olmalı");
if (!h.includes("Kupa")) throw new Error("envanter");
/* kariyer: işsiz / emekli */
for (const [status, title, needle] of [["unemployed", "İşsiz", "Önceki: Uzman"], ["retired", "Emekli", "Emekli maaşı"]]) {
  const s2 = baseSample();
  s2.career = { status, title, former: "Uzman", employer: "Kurum", shift: "", level: 2, xp: 0, next: 0, days: 1 };
  const u = mount(cast, s2, null);
  u.tab("kariyer");
  const hh = u.html();
  if (!hh.includes(">" + title + "<")) throw new Error(status + " başlık");
  if (status === "unemployed" && !hh.includes(needle)) throw new Error("önceki iş");
  if (status === "retired" && !hh.includes(needle)) throw new Error("emekli notu");
  if (hh.includes("Deneyim")) throw new Error(status + ": XP çubuğu olmamalı");
}
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_born_identity_card_hides_empty_poles_and_archetype(self) -> None:
        canli = (HUB_DIR / "web" / "lab" / "canli.js").read_text(encoding="utf-8")
        kimlik = canli.split('if (id === "kimlik")', 1)[1].split("if (id ===", 1)[0]
        self.assertNotIn("S.archetype", kimlik)
        self.assertNotRegex(kimlik, r"Kişilik kutupları[\s\S]*Bekliyor")
        app = (HUB_DIR / "web" / "app.html").read_text(encoding="utf-8")
        self.assertIn("pending_identity", app)

    def test_app_html_live_poll_and_hub_down_not_pending(self) -> None:
        app = (HUB_DIR / "web" / "app.html").read_text(encoding="utf-8")
        self.assertIn("const POLL_MS = 5000;", app)
        self.assertIn("visibilitychange", app)
        self.assertIn("document.hidden", app)
        self.assertIn("setHubError", app)
        self.assertIn("getCastId", app)
        ray = (HUB_DIR / "web" / "lab" / "sade-ray.js").read_text(encoding="utf-8")
        self.assertIn("hubErrorShell", ray)
        self.assertIn("Sessiz", ray)
        self.assertIn("son görünen yaşam", ray)
        self.assertIn("function escapeHtml", ray)
        amap = (HUB_DIR / "web" / "api-map.js").read_text(encoding="utf-8")
        self.assertIn("MSG_QUIET", amap)
        self.assertIn("token=", amap)
        self.assertIn("401", amap)

    def test_continuity_doing_label(self) -> None:
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const ag = {
  agent_id: "a", name: "Mira", alive: true, current_room: "Yatak", money: 100, debt: 0,
  invested: 0, rent_due_in_days: 5, rent_amount: 50, health: 80, mood: 70, depression: 0,
  depression_stage: "none", vitality: 60, illness: 0, age: 34, life_stage: "yetişkin",
  retired: false, life_satisfaction: 60, device_online: true,
};
const ctx = { todayIso: "2026-12-07", nowMin: 390, names: {} };
const home = {
  agent: ag, archetype: "night_owl", blurb: "x",
  descriptors: ["çok gece kuşu"],
  now_doing: { intent: "sleep", ai: "none", atoms: ["uyu"], room: "Yatak" },
  needs: { hunger: 80, energy: 70, hygiene: 60, fun: 50, social: 40 },
  traits: { sociability: 0.8 }, thoughts: [], orders: [], life_log: [], economy_log: [],
};
const m = A.mapHome(home, ctx);
if (m.doing !== "Uyuyor") throw new Error("sleep " + m.doing);
if (String(m.doing).includes("planı bekleniyor")) throw new Error("wait copy " + m.doing);
const awake = A.mapHome(Object.assign({}, home, {
  agent: Object.assign({}, ag, { current_room: "Salon" }),
  now_doing: { intent: "idle", ai: "none", atoms: [], room: "Salon" },
}), ctx);
if (awake.doing !== "Boşta") throw new Error("home " + awake.doing);
if (String(awake.doing).toLowerCase().includes("dinlen")) throw new Error("planless rest copy " + awake.doing);
if (String(awake.doing).toLowerCase().includes("bekleniyor")) throw new Error("wait home " + awake.doing);
const canli = fs.readFileSync("lab/canli.js", "utf8");
if (canli.includes("Bugünün planı bekleniyor")) throw new Error("canli wait copy remains");
if (canli.includes('S.doing === "Bugünün planı bekleniyor"')) {
  throw new Error("wait copy rewritten");
}
if (canli.includes("orders ? `<div class=\"card\"><div class=\"lab\">Siparişleri</div>")) {
  throw new Error("boş sipariş kartı gizleniyor");
}
if (!canli.includes("Yolda sipariş yok")) throw new Error("boş sipariş metni yok");
if (!canli.includes("Evde eşya yok")) throw new Error("boş eşya metni yok");
if (canli.includes("Bir sonraki basamağa yüzde")) throw new Error("iş ilerlemesi hâlâ yüzde");
if (!canli.includes("Deneyim")) throw new Error("deneyim sayısı yok");
if (!canli.includes("lines.slice(0, isGez ? 3 : 3)")) throw new Error("gezinme adımları kapalı önizlemede tek satır");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_ev_shows_health_and_contextual_illness(self) -> None:
        """Ev/Durum sağlık ve ruh halini gösterir; hastalık yalnız yükselince."""
        canli = (HUB_DIR / "web" / "lab" / "canli.js").read_text(encoding="utf-8")
        desk = canli.split("function deskBodyHtml()", 1)[1].split("function renderStatusBody", 1)[0]
        sheet = canli.split("function statusBodyHtml()", 1)[1].split("function deskBodyHtml()", 1)[0]
        for block, name in ((desk, "desk"), (sheet, "sheet")):
            self.assertIn("bodyStatsHtml()", block, name)
        stats = canli.split("function bodyStatsHtml()", 1)
        self.assertEqual(len(stats), 2, "bodyStatsHtml yok")
        body = stats[1].split("function ", 1)[0]
        self.assertIn("Sağlık", body)
        self.assertIn("Ruh hali", body)
        self.assertIn("Canlılık", body)
        self.assertIn("Hastalık", body)
        self.assertRegex(body, r"illness[^\n]{0,40}>=\s*20|>=\s*20[^\n]{0,40}illness")
        self.assertIn('illness >= 50 ? "kotu" : "warn"', body)
        self.assertNotIn("Health", body)
        self.assertNotIn("Illness", body)
        self.assertNotIn("Mood", body)
        sig = canli.split("const sig = JSON.stringify(", 1)[1].split(");", 1)[0]
        self.assertIn("data.health", sig)
        self.assertIn("data.illness", sig)

    def test_needs_panel_keeps_identity_out_of_need_tiles(self) -> None:
        """İhtiyaçlar başlığının altında kimlik yığını ve sayılı uyarı durmasın."""
        canli = (HUB_DIR / "web" / "lab" / "canli.js").read_text(encoding="utf-8")
        desk = canli.split("function deskBodyHtml()", 1)[1].split("function renderStatusBody", 1)[0]
        sheet = canli.split("function statusBodyHtml()", 1)[1].split("function deskBodyHtml()", 1)[0]
        self.assertNotIn("desk-id", desk)
        self.assertNotIn("identityChipsHtml", desk)
        self.assertLess(desk.find("İhtiyaçlar"), desk.find("needsTilesHtml()"))
        self.assertLess(desk.find("needsTilesHtml()"), desk.find("bodyStatsHtml()"))
        self.assertLess(desk.find("bodyStatsHtml()"), desk.find('class="thought"'))
        self.assertLess(sheet.find("İhtiyaçlar"), sheet.find("needsTilesHtml()"))
        self.assertLess(sheet.find("status-who"), sheet.find("İhtiyaçlar"))
        self.assertIn("isBarAlert", canli)
        self.assertIn('return kritik ? "Aç"', canli)
        self.assertNotIn("kritik (", canli)

    def test_world_archive_skips_current_slots(self) -> None:
        """Bugünün gazetesi ve bu haftanın olayı Son günler'de ikinci kez durmasın."""
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const world = {
  weather: { label: "Kar · -1°C" },
  weekly_event: {
    tier: "weekly", day: "2026-12-21",
    headline: "Simitçi krizinde şok: Tezgâhlar tamamen boş kaldı",
    body: "Grev sürüyor.",
  },
  daily_bulletin: {
    tier: "daily", day: "2026-12-25",
    headline: "Kar altında simit kuyruğu: Fırınlar açılır açılmaz tükendi",
    body: "Kuyruklar oluştu.",
  },
  news: [
    { day: "2026-12-21", tier: "weekly", headline: "Simitçi krizinde şok: Tezgâhlar tamamen boş kaldı", body: "Grev sürüyor." },
    { day: "2026-12-24", tier: "daily", headline: "Simit kokusu sokaklara döndü", body: "Fırınlar açıldı." },
    { day: "2026-12-25", tier: "daily", headline: "Kar altında simit kuyruğu: Fırınlar açılır açılmaz tükendi", body: "Kuyruklar oluştu." },
  ],
};
const m = A.mapWorld(world);
const texts = (m.recentNews || []).map((n) => n.text || "");
if (texts.some((t) => t.includes("Kar altında simit kuyruğu"))) throw new Error("bugünün gazetesi arşivde " + JSON.stringify(texts));
if (texts.some((t) => t.includes("Simitçi krizinde şok"))) throw new Error("haftalık olay arşivde " + JSON.stringify(texts));
if (!texts.some((t) => t.includes("Simit kokusu sokaklara döndü"))) throw new Error("dün haberi kayboldu " + JSON.stringify(texts));
if (!m.dailyBulletin || m.dailyBulletin.headline.indexOf("Kar altında") < 0) throw new Error("gazete kartı yok");
if (!m.weeklyEvent || m.weeklyEvent.headline.indexOf("Simitçi") < 0) throw new Error("haftalık kart yok");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_world_pending_archive_and_live_chips(self) -> None:
        """Yayımlanmayan gün Bekliyor kalır; bitmiş fiyat şoku kartta durmaz."""
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const world = {
  weather: { label: "Bulutlu · 1°C" },
  inflation_shock: 0,
  outage: false,
  weekly_event: {
    tier: "weekly", day: "2026-12-21",
    headline: "Limanda vinç değişimi",
    body: "Vinç rıhtıma kuruldu.",
    chips: ["Sosyal hava", "Fiyatlar sert", "Piyasa yükseliş"],
    effects: { social_bias: 0.05, inflation_shock: 0.022, market_force: "bull" },
  },
  daily_bulletin: {
    tier: "daily", day: "2026-12-27",
    news_pending: true, headline: "", body: "",
  },
  news: [
    { day: "2026-12-20", tier: "daily", headline: "", body: "", news_pending: true, chips: [] },
    { day: "2026-12-21", tier: "weekly", headline: "Limanda vinç değişimi", body: "Vinç rıhtıma kuruldu." },
    { day: "2026-12-26", tier: "daily", headline: "Kütüphane gece açık", body: "Öğrenciler çalıştı." },
  ],
};
const m = A.mapWorld(world);
const texts = (m.recentNews || []).map((n) => n.text || "");
if (!texts.some((t) => t === "Bekliyor")) throw new Error("bekleyen gün kayboldu " + JSON.stringify(texts));
if (!texts.some((t) => t.includes("Kütüphane gece açık"))) throw new Error("dün haberi kayboldu " + JSON.stringify(texts));
if ((m.weeklyEvent.chips || []).includes("Fiyatlar sert")) throw new Error("bitmiş şok kartta " + JSON.stringify(m.weeklyEvent.chips));
if (!(m.weeklyEvent.chips || []).includes("Piyasa yükseliş")) throw new Error("canlı piyasa etiketi yok");
if (!m.dailyBulletin || !m.dailyBulletin.pending) throw new Error("bugünün gazetesi bekliyor olmalı");
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_pet_care_journal_kind_is_bakim(self) -> None:
        """Evcil bakımı günlükte Diğer değil Bakım görünür."""
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const ctx = { todayIso: "2026-12-14", nowMin: 960, names: {} };
const home = {
  agent: { agent_id: "a", name: "Ada", alive: true },
  now_doing: { intent: "leisure", ai: "none", atoms: [], room: "Salon" },
  needs: { hunger: 70, energy: 70, hygiene: 70, fun: 50, social: 40 },
  life_log: [
    { day: "2026-12-14", minute: 430, kind: "pet", text: "Mırnav ile ilgilendi", lines: ["Yem −25 ₺ · yavru"], ref: "pet_care:2026-12-14" },
  ],
  surf_packs: [],
  memory_timeline: [],
};
const m = A.mapHome(home, ctx);
const row = m.journal.find((j) => /Mırnav/.test(j.title));
if (!row || row.kind !== "bakim") throw new Error("evcil tür " + JSON.stringify(row));
console.log("ok");
""")
        self.assertIn("ok", out)

    def test_diary_and_tidy_journal_kinds(self) -> None:
        """Eski eğlence satırı bile günlük yazmayı düşünce, sehpa silmeyi bakım gösterir."""
        out = self._run_node(API_NODE_PRELUDE + r"""
const A = window.DESP_API;
const ctx = { todayIso: "2026-12-07", nowMin: 960, names: {} };
const home = {
  agent: { agent_id: "a", name: "Ada", alive: true },
  now_doing: { intent: "leisure", ai: "none", atoms: [], room: "Yatak" },
  needs: { hunger: 70, energy: 70, hygiene: 70, fun: 50, social: 40 },
  life_log: [
    { day: "2026-12-07", minute: 1100, kind: "fun", text: "Günün hislerini ve düşüncelerini günlüğüne not ediyor", ref: "" },
    { day: "2026-12-07", minute: 900, kind: "fun", text: "Ekrandan başını kaldırıp gözlerini dinlendiriyor ve sehpayı siliyor", ref: "" },
    { day: "2026-12-07", minute: 800, kind: "fun", text: "Kulaklığını takıp müzik dinliyor", ref: "" },
  ],
  surf_packs: [],
  memory_timeline: [],
};
const m = A.mapHome(home, ctx);
const diary = m.journal.find((j) => /günlüğüne/.test(j.title));
const tidy = m.journal.find((j) => /sehpayı/.test(j.title));
const music = m.journal.find((j) => /müzik/.test(j.title));
if (!diary || diary.kind !== "dusunce") throw new Error("günlük " + JSON.stringify(diary));
if (!tidy || tidy.kind !== "bakim") throw new Error("sehpa " + JSON.stringify(tidy));
if (!music || music.kind !== "eglence") throw new Error("müzik " + JSON.stringify(music));
console.log("ok");
""")
        self.assertIn("ok", out)


RAY_NODE_PRELUDE = r"""
global.window = {};
const fs = require("fs");
const vm = require("vm");
vm.runInThisContext(fs.readFileSync("lab/sade-ray.js", "utf8"));
function makeRoot(qsa) {
  return {
    innerHTML: "",
    querySelectorAll: qsa,
    querySelector: () => null,
    setAttribute() {},
    removeAttribute() {},
  };
}
function baseSample() {
  return {
    id: "x", name: "Mira", alive: true, pending: false, money: 100, debt: 0, invested: 0,
    rentDue: 3, rentAmount: 10, rentOverdue: 0, room: "Salon", doing: "Okuyor",
    channelNow: "—", health: 80, mood: 70, vitality: 60, depression: 0,
    depressionStage: "yok", illness: 0, gameClock: "09:00", deviceOnline: true,
    needs: {}, alerts: [], thoughts: [], lifeLog: [], journal: [], surf: [],
    stories: [], feed: [], wall: [], bonds: [], world: [], calendar: {}, market: {},
    orders: [], inventory: [], economy: [], traits: [], memories: [],
  };
}
"""


API_NODE_PRELUDE = r"""
global.window = {};
const fs = require("fs");
const vm = require("vm");
vm.runInThisContext(fs.readFileSync("api-map.js", "utf8"));
"""

RAY_LOAD = r"""
vm.runInThisContext(fs.readFileSync("lab/sade-ray.js", "utf8"));
"""

RAY_NODE_HELPERS = r"""
const NAV_IDS = ["ana", "gunluk", "desp", "ekonomi", "kariyer", "iliski", "anilar", "dunya"];
function baseSample() {
  return {
    id: "x", name: "Mira", alive: true, pending: false, money: 100, debt: 0, invested: 0,
    rentDue: 3, rentAmount: 10, rentOverdue: 0, room: "Salon", doing: "Okuyor",
    channelNow: null, health: 80, mood: 70, vitality: 60, depression: 0,
    depressionStage: "yok", illness: 0, gameClock: "09:00", deviceOnline: true,
    needs: {}, alerts: [], thoughts: [], lifeLog: [], journal: [], surf: [],
    stories: [], feed: [], wall: [], bonds: [], world: [], calendar: {}, market: {},
    orders: [], inventory: [], economy: [], traits: [], memories: [],
  };
}
function mount(cast, sample, shared) {
  const h = {};
  const bind = (key, ds) => [{ dataset: ds || {}, addEventListener: (e, f) => { h[key] = f; } }];
  const root = {
    innerHTML: "",
    querySelectorAll(sel) {
      if (sel === "[data-tab]") {
        return NAV_IDS.map((id) => ({ dataset: { tab: id }, addEventListener: (e, f) => { h["tab:" + id] = f; } }));
      }
      if (sel === "[data-cast]") {
        return cast.map((c) => ({ dataset: { cast: c.id }, addEventListener: (e, f) => { h["cast:" + c.id] = f; } }));
      }
      if (sel === "[data-open-profil]") return bind("profil");
      return [];
    },
    querySelector: () => null,
    setAttribute() {},
    removeAttribute() {},
  };
  window.mountRay(root, { cast, sample, shared });
  return {
    html: () => root.innerHTML,
    pick: (id) => h["cast:" + id](),
    tab: (t) => h["tab:" + t](),
    profil: () => h.profil(),
  };
}
"""


if __name__ == "__main__":
    unittest.main()
