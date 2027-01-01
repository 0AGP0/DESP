/** DESP canlı bakış — lab mock + prod mountRay. */
(function () {
  window.escapeHtml =
    window.escapeHtml ||
    function (v) {
      return String(v == null ? "" : v).replace(/[&<>"']/g, (ch) =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
      );
    };

  window.mountRay = function mountRay(root, opts) {
    opts = opts || {};
    const live = !!opts.live;
    const lab = !!opts.lab || !live;
    let CAST = opts.cast || window.DESP_CAST || [];
    let shared = opts.shared || null;
    let S = opts.sample || window.DESP_SAMPLE;
    if (!root || !S) return null;

    let castId = S.id || (CAST[0] && CAST[0].id) || "";
    let hubNote = null;
    let lastSig = "";

    document.documentElement.classList.add(live ? "canli-live" : "canli-lab");
    root.className = "canli-root";
    root.setAttribute("data-live", live ? "1" : "0");

  const SHELL = `
  <div class="sky" id="sky" data-period="ogle" aria-hidden="true">
    <div class="sky-shot" data-show="sabah"></div>
    <div class="sky-shot" data-show="ogle"></div>
    <div class="sky-shot" data-show="aksam"></div>
    <div class="sky-shot" data-show="gece"></div>
    <div class="sky-veil"></div>
  </div>
  ${lab ? `<div class="lab-bar">
    <a href="/web/lab/index.html">← lab</a>
    <strong>canlı bakış</strong>
    <div class="lab-periods" id="lab-periods" aria-label="Saat dilimi önizleme">
      <button type="button" data-period="sabah">sabah</button>
      <button type="button" data-period="ogle">öğle</button>
      <button type="button" data-period="aksam">akşam</button>
      <button type="button" data-period="gece">gece</button>
    </div>
    <span class="hint">lab önizleme</span>
  </div>` : ""}
  <div class="shell" id="canli-shell">
    <div class="app" id="app-phone">
      <header class="top" id="top"></header>
      <main class="pane" id="pane" tabindex="-1"></main>
      <nav class="nav" id="nav" aria-label="Bölümler"></nav>
    </div>
    <aside class="desk-status" id="desk-status" aria-label="Durum"></aside>
  </div>
  <div class="scrim" id="scrim" hidden></div>
  <aside class="sheet" id="sheet" aria-hidden="true" role="dialog" aria-label="Durum">
    <div class="sheet-handle" aria-hidden="true"></div>
    <div class="sheet-head">
      <h2>Durum</h2>
      <button type="button" class="sheet-x" id="sheet-close" aria-label="Kapat">×</button>
    </div>
    <div class="sheet-body" id="sheet-body"></div>
  </aside>`;

    root.innerHTML = SHELL;

    const q = (id) => root.querySelector("#" + id);
    const shellEl = q("canli-shell");

  const NAV = [
    ["bugun", "Bugün"],
    ["sosyal", "Paylaşım"],
    ["daha", "Daha fazla"],
  ];
  const MORE = [
    ["kimlik", "Kimliği", "Nasıl biri"],
    ["para", "Parası", "Para, sipariş, eşya ve evcil"],
    ["is", "İşi", "Mesleği ve işte ilerlemesi"],
    ["yakin", "Yakınları", "Kimlerle ne kadar yakın"],
    ["anilar", "Anıları", "Aklında kalanlar"],
    ["dunya", "Dışarıdaki dünya", "Haber, hava ve mahalle"],
  ];
  const ORDER_ST = {
    yolda: "Yolda",
    siparis: "Yolda",
    "sipariş": "Yolda",
    kapida: "Kapıda",
    "kapıda bekliyor": "Kapıda",
    teslim: "Evde",
    "kullanıldı": "Kullanıyor",
    kullanildi: "Kullanıyor",
    "satıldı": "Satıldı",
    satildi: "Satıldı",
  };
  const DEATH_CAUSE = {
    physical_neglect: "Bakımsızlık",
    crisis_decision: "Kriz kararı",
    old_age: "Yaşlılık",
  };
  const JOURNAL_FILTERS = [
    ["tumu", "Tümü"],
    ["is", "İş"],
    ["sosyal", "Sosyal"],
    ["bakim", "Bakım"],
    ["gezinme", "Gezinme"],
    ["eglence", "Eğlence"],
    ["diger", "Diğer"],
  ];
  const MEM_LAYER = {
    yansima: "Aklında kalanlar",
    hafta: "Haftalık özetler",
    yil: "Geçen yıllar",
    donum: "Dönüm noktaları",
  };

  const KIND_LAB = {
    uyku: "Uyku",
    yemek: "Yemek",
    bakim: "Bakım",
    sosyal: "Sosyal",
    is: "İş",
    eglence: "Eğlence",
    gezinme: "Gezinme",
    alisveris: "Alışveriş",
    dusunce: "Düşünce",
    disari: "Dışarı",
    diger: "Diğer",
  };

  const NEED_ORDER = ["hunger", "energy", "hygiene", "bladder", "fun", "social"];
  const NEED_HUMAN = {
    hunger: { lab: "Tokluk", good: "Tok", mid: "Biraz aç", bad: "Aç" },
    energy: { lab: "Enerji", good: "Dinç", mid: "Yorgun", bad: "Bitkin" },
    hygiene: { lab: "Temizlik", good: "Bakımlı", mid: "Orta", bad: "İhmal" },
    bladder: { lab: "Mesane", good: "Rahat", mid: "Sıkışıyor", bad: "Acil" },
    fun: { lab: "Eğlence", good: "Keyifli", mid: "Sıkılıyor", bad: "Sıkılmış" },
    social: { lab: "Sosyal", good: "Bağlı", mid: "Biraz yalnız", bad: "Yalnız" },
  };

  let tab = "bugun";
  let moreSub = null;
  let sosMode = "akis";
  let dmPeer = null;
  let sheetOpen = false;
  let gunlukFilter = "tumu";
  let soldOpen = false;
  let expandKey = null;
  let bankFilter = "all";
  let bankAll = false;
  let txOpen = null;
  const memOpen = new Set();

  const esc = (v) =>
    String(v == null ? "" : v).replace(/[&<>"']/g, (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
    );

  function hueOf(idOrName, own) {
    const c = CAST.find((x) => x.id === idOrName || x.name === idOrName);
    if (c && c.hue != null) return c.hue;
    const api = window.DESP_API;
    if (own && api && typeof api.hueOf === "function") return api.hueOf(idOrName);
    if (api && typeof api.hueOf === "function") return api.hueOf(idOrName, 45);
    return 45;
  }
  function face(h, dead) {
    const hue = Number(h) || 45;
    if (dead) return `background:hsl(${hue} 8% 62%)`;
    return `background:hsl(${hue} 48% 58%)`;
  }
  /* watch SSOT: hub need_watch; yedek bad=35, warn=50 (yüksek = iyi) */
  function tone(n) {
    const v = Number(n) || 0;
    const w = (S && S.needWatch) || {};
    const bad = Number(w.bad);
    const warn = Number(w.warn);
    const badTh = Number.isFinite(bad) ? bad : 35;
    const warnTh = Number.isFinite(warn) ? warn : 50;
    if (v < badTh) return "kotu";
    if (v < warnTh) return "warn";
    return "iyi";
  }
  function moodPip() {
    const m = Number(S.mood) || 50;
    const d = Number(S.depression) || 0;
    if (d >= 50 || m < 30) return "bad";
    if (d >= 30 || m < 50) return "warn";
    return "";
  }
  function channelLab(ch) {
    if (ch === "telefon") return "Telefondan";
    if (ch === "bilgisayar") return "Bilgisayardan";
    return null;
  }
  function money(n) {
    if (n == null || Number.isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("tr-TR") + " ₺";
  }
  function needIcon(key) {
    const s = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"';
    if (key === "hunger")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M4 10h16l-1.5 9H5.5L4 10z"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>`;
    if (key === "energy")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M13 3 6 14h6l-1 7 7-11h-6l1-7z"/></svg>`;
    if (key === "hygiene")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M7 11c0-4 2.5-7 5-7s5 3 5 7c0 4-5 9-5 9s-5-5-5-9z"/></svg>`;
    if (key === "bladder")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M12 3c-2.5 3-4 5.5-4 8a4 4 0 0 0 8 0c0-2.5-1.5-5-4-8z"/><path d="M10 19h4"/></svg>`;
    if (key === "fun")
      return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="8"/><path d="M8.5 14s1.5 2.5 3.5 2.5 3.5-2.5 3.5-2.5M9 10h.01M15 10h.01"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${s}><circle cx="9" cy="9" r="3"/><circle cx="16" cy="10" r="2.5"/><path d="M4 19c1-3 3-4.5 5.5-4.5S14 16 15 19"/></svg>`;
  }
  function humanAlert(text) {
    const raw = String(text || "").trim();
    const t = raw.toLowerCase();
    const kritik = t.includes("kritik") || t.includes("ağır") || t.includes("acil");
    if (t.includes("tokluk") || t.includes("açlık") || t === "aç") return kritik ? "Aç" : "Biraz aç";
    if (t.includes("enerji")) return kritik ? "Bitkin" : "Yorgun";
    if (t.includes("temizlik")) return kritik ? "İhmal" : "Orta";
    if (t.includes("mesane")) return kritik ? "Acil" : "Sıkışıyor";
    if (t.includes("eğlence")) return kritik ? "Sıkılmış" : "Sıkılıyor";
    if (t.includes("sosyal")) return kritik ? "Yalnız" : "Biraz yalnız";
    if (t.includes("sağlık")) return kritik ? "Sağlık zayıf" : "Sağlık orta";
    if (t.includes("hastalık") || t.includes("hasta")) return kritik ? "Hastalık ağır" : "Hasta";
    if (t.includes("kira")) return "Kira yaklaşıyor";
    if (t.includes("borç")) return "Borç var";
    if (t.includes("ruh hali")) return "Ruh hali ağır";
    return raw.replace(/\s*\([^)]*\)\s*/g, "").trim() || raw;
  }
  function isBarAlert(text) {
    const t = String(text || "").toLowerCase();
    return [
      "tokluk",
      "açlık",
      "enerji",
      "temizlik",
      "mesane",
      "eğlence",
      "sosyal",
      "sağlık",
      "hastalık",
      "hasta",
      "ruh hali",
    ].some((k) => t.includes(k));
  }
  function isDesktop() {
    return window.matchMedia("(min-width: 900px)").matches;
  }

  function setSheet(open) {
    if (isDesktop()) {
      sheetOpen = false;
      return;
    }
    sheetOpen = open;
    const sheet = q("sheet");
    const scrim = q("scrim");
    sheet.classList.toggle("on", open);
    sheet.setAttribute("aria-hidden", open ? "false" : "true");
    scrim.hidden = !open;
    scrim.classList.toggle("on", open);
    if (open) renderStatusBody();
  }

  function renderTop() {
    const online = S.deviceOnline !== false;
    const pip = moodPip();
    q("top").innerHTML = `
      <button type="button" class="top-av" style="${face(hueOf(S.id))}" data-open-sheet aria-label="Durumu aç">
        <span class="mood-pip ${pip}"></span>
      </button>
      <button type="button" class="top-mid" data-open-sheet style="text-align:left">
        <div class="top-name">
          <i class="live ${online ? "" : "off"}" aria-hidden="true"></i>
          ${esc(S.name)}
        </div>
        <p class="top-doing">${esc(S.pending || S.doing === "Bekliyor" ? "Henüz güncellenmedi" : S.doing)}</p>
      </button>
      <div class="top-right">
        <span class="clock">${esc(S.gameClock || "")}</span>
        <button type="button" class="durum-btn" data-open-sheet>Durumu</button>
      </div>`;
  }

  function needTrendHtml(key) {
    const trend = S.needsTrend;
    if (!trend || !trend.delta || trend.delta[key] == null) return "";
    const d = Math.round(Number(trend.delta[key]) || 0);
    if (Math.abs(d) < 1)
      return `<span class="need-trend flat" title="Son ${esc(trend.windowMin || "")} dakika">→</span>`;
    const up = d > 0;
    return `<span class="need-trend ${up ? "up" : "down"}" title="Son ${esc(
      trend.windowMin || ""
    )} dakika">${up ? "▲" : "▼"} ${Math.abs(d)}</span>`;
  }

  function needScore(pct, phrase) {
    return `<div class="need-score"><b>${Math.round(pct)}</b><span>/100</span><em class="need-phrase">${esc(phrase)}</em></div>`;
  }

  function trendSpan() {
    const m = Number(S.needsTrend.windowMin) || 60;
    return m % 60 ? `son ${m} dakika` : `son ${m / 60} saat`;
  }

  function needsNote() {
    const w = S.needWatch || {};
    const bad = Number.isFinite(Number(w.bad)) ? Number(w.bad) : 35;
    const warn = Number.isFinite(Number(w.warn)) ? Number(w.warn) : 50;
    return `<ul class="need-key"><li class="t-iyi">${warn} ve üstü iyi</li><li class="t-warn">${bad}–${warn - 1} düşük</li><li class="t-kotu">0–${bad - 1} kötü</li>${
      S.needsTrend && S.needsTrend.delta ? `<li>▲▼ ${trendSpan()}</li>` : ""
    }</ul>`;
  }

  function needsTilesHtml() {
    return NEED_ORDER.map((k) => {
      const val = Number((S.needs || {})[k]) || 0;
      const meta = NEED_HUMAN[k];
      const t = tone(val);
      const phrase = t === "iyi" ? meta.good : t === "warn" ? meta.mid : meta.bad;
      const pct = Math.max(0, Math.min(100, val));
      const tr = needTrendHtml(k);
      return `<div class="need-tile" data-t="${t}">
        <div class="need-tile-top">
          <span class="need-tile-ico">${needIcon(k)}</span>
          <span class="need-lab">${esc(meta.lab)}</span>
          ${tr}
        </div>
        ${needScore(pct, phrase)}
        <div class="need-bar"><i style="width:${pct}%"></i></div>
      </div>`;
    }).join("");
  }

  function bodyStatTile(lab, val, phrase, t, icon) {
    const pct = Math.max(0, Math.min(100, Number(val) || 0));
    return `<div class="need-tile" data-t="${t}">
        <div class="need-tile-top">
          <span class="need-tile-ico">${icon}</span>
          <span class="need-lab">${esc(lab)}</span>
        </div>
        ${needScore(pct, phrase)}
        <div class="need-bar"><i style="width:${pct}%"></i></div>
      </div>`;
  }

  function bodyStatIcon(kind) {
    const s = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"';
    if (kind === "health")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2 4 4 0 0 1 7 2c0 5.6-7 10-7 10z"/></svg>`;
    if (kind === "mood")
      return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="8"/><path d="M8.5 14s1.5 2.5 3.5 2.5 3.5-2.5 3.5-2.5M9 10h.01M15 10h.01"/></svg>`;
    if (kind === "vitality")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M13 3 6 14h6l-1 7 7-11h-6l1-7z"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${s}><path d="M12 8v5"/><path d="M12 16h.01"/><circle cx="12" cy="12" r="8"/></svg>`;
  }

  function bodyStatsHtml() {
    const health = Number(S.health) || 0;
    const mood = Number(S.mood) || 0;
    const vitality = Number(S.vitality) || 0;
    const illness = Number(S.illness) || 0;
    const tiles = [
      bodyStatTile(
        "Sağlık",
        health,
        tone(health) === "iyi" ? "İyi" : tone(health) === "warn" ? "Orta" : "Zayıf",
        tone(health),
        bodyStatIcon("health")
      ),
      bodyStatTile(
        "Ruh hali",
        mood,
        tone(mood) === "iyi" ? "Dengeli" : tone(mood) === "warn" ? "Düşük" : "Kötü",
        tone(mood),
        bodyStatIcon("mood")
      ),
      bodyStatTile(
        "Canlılık",
        vitality,
        tone(vitality) === "iyi" ? "Canlı" : tone(vitality) === "warn" ? "Yorgun" : "Bitkin",
        tone(vitality),
        bodyStatIcon("vitality")
      ),
    ];
    if (illness >= 20) {
      tiles.push(
        bodyStatTile(
          "Hastalık",
          illness,
          illness >= 50 ? "Ağır" : "Hasta",
          illness >= 50 ? "kotu" : "warn",
          bodyStatIcon("illness")
        )
      );
    }
    return `<div class="needs body-stats" aria-label="Beden">${tiles.join("")}</div>`;
  }

  function moodletsHtml() {
    const moodlets = [];
    const dep = Number(S.depression) || 0;
    if (dep >= 30) {
      moodlets.push({
        bad: dep >= 50,
        text: dep >= 50 ? "İç sıkıntısı ağır" : "İç sıkıntısı var",
      });
    }
    (S.alerts || []).forEach((a) => {
      if (a.level === "info") return;
      if (isBarAlert(a.text)) return;
      moodlets.push({ bad: a.level === "kotu" || a.level === "bad", text: humanAlert(a.text) });
    });
    if (!moodlets.length) return "";
    return `<div class="moodlets">${moodlets
      .slice(0, 4)
      .map((m) => `<span class="moodlet ${m.bad ? "bad" : ""}">${esc(m.text)}</span>`)
      .join("")}</div>`;
  }

  function punchLineOf() {
    const p = String(S.punchLine || "").trim();
    if (p) return p;
    const d = (S.descriptors || []).map((x) => String(x || "").trim()).filter(Boolean);
    return d[0] || "";
  }

  function identityChipsHtml(maxN) {
    const chips = traitRows().slice(0, maxN).map((r) => r.pick);
    if (!chips.length) return "";
    return `<div class="id-chips">${chips
      .map((d) => `<span class="id-chip">${esc(d)}</span>`)
      .join("")}</div>`;
  }

  function digestSummaryHtml() {
    if (!S.digest) return "";
    return `<section class="card status-sum" aria-label="Gün özeti">
      <div class="lab">Gün özeti${S.digestDay ? " · " + esc(S.digestDay) : ""}</div>
      <p class="j-digest-text">${esc(S.digest)}</p>
    </section>`;
  }

  function sleepSummaryHtml() {
    if (!S.sleep || S.sleep.efficiency == null) return "";
    const pct = Math.max(0, Math.min(100, Math.round(Number(S.sleep.efficiency) * 100)));
    return `<section class="card status-sum" aria-label="Uyku özeti">
      <div class="lab">Uyku özeti</div>
      <div class="status-sum-metric"><span>Verim</span><strong>${esc(pct)}<small class="of100">/100</small></strong></div>
      <div class="bar" aria-hidden="true"><i style="width:${esc(pct)}%"></i></div>
    </section>`;
  }

  function daySummariesHtml() {
    return digestSummaryHtml() + sleepSummaryHtml();
  }

  /** Mobil sheet: kimlik + his (üst çubuk sheet’te yok). */
  function statusBodyHtml() {
    const ch = channelLab(S.channelNow);
    const place = [S.room, ch].filter(Boolean).join(" · ");
    const thought = S.thoughts && S.thoughts[0] ? S.thoughts[0].label : null;
    const online = S.deviceOnline !== false;
    const whoDoing =
      S.pending || S.doing === "Bekliyor"
        ? "Henüz güncellenmedi"
        : S.doing || "—";
    const punch = punchLineOf();

    return `
      <div class="status-who">
        <div class="status-who-name">
          <i class="live ${online ? "" : "off"}" aria-hidden="true"></i>
          ${esc(S.name)}
        </div>
        <p class="status-who-doing">${esc(whoDoing)}</p>
        <p class="place-line">${esc(place || "Yeri bilinmiyor")}</p>
        ${punch && !traitRows().length ? `<p class="status-punch">${esc(punch)}</p>` : ""}
        ${identityChipsHtml(3)}
      </div>
      <div class="desk-panel-head needs-head">
        <h2>İhtiyaçlar</h2>
        ${needsNote()}
      </div>
      <div class="needs" aria-label="Nasıl hissediyor">${needsTilesHtml()}</div>
      ${bodyStatsHtml()}
      ${moodletsHtml()}
      ${thought ? `<div class="thought"><b>Aklından geçen</b>${esc(thought)}</div>` : ""}
      ${daySummariesHtml()}`;
  }

  /** Masaüstü sağ: ihtiyaç çubukları önce; kimlik Kimliği'nde. */
  function deskBodyHtml() {
    const thought = S.thoughts && S.thoughts[0] ? S.thoughts[0].label : null;
    return `
      <div class="desk-panel-head">
        <h2>İhtiyaçlar</h2>
        ${needsNote()}
      </div>
      <div class="needs" aria-label="İhtiyaçlar">${needsTilesHtml()}</div>
      ${bodyStatsHtml()}
      ${moodletsHtml()}
      ${thought ? `<div class="thought"><b>Aklından geçen</b>${esc(thought)}</div>` : ""}
      ${daySummariesHtml()}`;
  }

  function renderStatusBody(opts) {
    const keep = opts && opts.keepScroll;
    const sheet = q("sheet-body");
    const desk = q("desk-status");
    const sheetY = keep && sheet ? sheet.scrollTop : 0;
    const deskY = keep && desk ? desk.scrollTop : 0;
    if (sheet) sheet.innerHTML = statusBodyHtml();
    if (desk) desk.innerHTML = deskBodyHtml();
    if (keep && sheet) sheet.scrollTop = sheetY;
    if (keep && desk) desk.scrollTop = deskY;
    const sheetTitle = document.querySelector("#sheet .sheet-head h2");
    if (sheetTitle) sheetTitle.textContent = S.name || "Durum";
  }

  function renderNav() {
    q("nav").innerHTML = NAV.map(([id, lab]) => {
      const on = tab === id ? "on" : "";
      return `<button type="button" class="${on}" data-tab="${id}"${on ? ' aria-current="page"' : ""}>${esc(lab)}</button>`;
    }).join("");
  }

  function pageSosyal() {
    if (dmPeer) {
      const dm = (S.dms || []).find((d) => d.peer === dmPeer);
      if (!dm) {
        dmPeer = null;
        return pageSosyal();
      }
      const ch = channelLab(dm.channel);
      let lastDay = "";
      const bubbles = (dm.thread || [])
        .map((m) => {
          const self = m.who === S.name;
          const rawImg = String(m.image_url || "").trim();
          const imgOk = /^(https?:\/\/|\/(?!\/))/i.test(rawImg);
          const img = imgOk
            ? `<img class="msg-img" src="${esc(rawImg)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`
            : "";
          const dayKey = String(m.dayKey || m.day || "");
          let sep = "";
          if (dayKey && dayKey !== lastDay) {
            lastDay = dayKey;
            sep = `<div class="chat-day">${esc(m.day || dayKey)}</div>`;
          }
          const stamp = m.t || "";
          return `${sep}<div class="msg ${self ? "self" : ""}"><div class="who">${esc(m.who)}${stamp ? " · " + esc(stamp) : ""}</div>${img}${esc(m.text)}</div>`;
        })
        .join("");
      return `
        <button type="button" class="back" data-dm-back>← Yazışmalar</button>
        <h2 style="margin-top:0">${esc(dmPeer)}</h2>
        ${ch ? `<p class="note">${esc(ch)}</p>` : ""}
        ${bubbles || '<p class="empty">Bu konuşmada henüz mesaj yok.</p>'}`;
    }

    const tabs = `<div class="tabs-mini">
      <button type="button" data-sos="akis" class="${sosMode === "akis" ? "on" : ""}">Paylaşımlar</button>
      <button type="button" data-sos="yazi" class="${sosMode === "yazi" ? "on" : ""}">Yazışmalar</button>
    </div>`;

    if (sosMode === "yazi") {
      const list = (S.dms || [])
        .map((d) => {
          const last = (d.thread || [])[(d.thread || []).length - 1];
          const ch = channelLab(d.channel);
          const preview = last
            ? last.text
            : "Henüz mesaj yok";
          const whenBits = [ch, d.when].filter(Boolean).join(" · ");
          return `<li class="${d.unread ? "unread" : ""}" data-dm="${esc(d.peer)}">
            <div class="av" style="${face(hueOf(d.peer))}"></div>
            <div><div class="name">${esc(d.peer)}</div><div class="preview">${esc(preview)}</div></div>
            <span class="when">${esc(whenBits)}</span>
          </li>`;
        })
        .join("");
      return `${tabs}
        <ul class="inbox">${list || '<li class="empty">Henüz yazışma yok</li>'}</ul>`;
    }

    const stories = (S.stories || [])
      .map(
        (st) => `<div class="story ${st.seen ? "seen" : ""}">
        <div class="ring"><div class="av" style="${face(st.hue)}"></div></div>
        ${esc(st.who)}
      </div>`
      )
      .join("");

    const posts = (S.feed || [])
      .map((p) => {
        const likesLabel =
          p.likes_label ||
          (window.DESP_API && typeof window.DESP_API.formatLikesLabel === "function"
            ? window.DESP_API.formatLikesLabel(p.liked_by, p.likes)
            : "");
        const preview = Array.isArray(p.comment_preview) ? p.comment_preview : [];
        const commentN = Number(p.comments) || preview.length;
        const likesHtml = likesLabel
          ? `<p class="post-likes">${esc(likesLabel)}</p>`
          : "";
        const commentsHtml = preview.length
          ? `<ul class="post-comments" aria-label="Yorumlar">
              ${preview
                .map(
                  (c) =>
                    `<li><strong>${esc(c.who)}</strong> ${esc(c.text || "")}</li>`
                )
                .join("")}
              ${
                commentN > preview.length
                  ? `<li class="post-comments-more">${esc(
                      commentN - preview.length
                    )} yorum daha</li>`
                  : ""
              }
            </ul>`
          : "";
        return `<article class="post">
        <div class="post-h">
          <div class="av" style="${face(p.hue)}"></div>
          <span>${esc(p.who)}</span>
          <span class="ago">${esc(p.ago || "")}</span>
        </div>
        ${p.image_url ? `<img src="${esc(p.image_url)}" alt="" loading="lazy">` : ""}
        <div class="post-body">
          ${likesHtml}
          <p class="cap"><strong>${esc(p.who)}</strong> ${esc(p.caption || "")}</p>
          ${commentsHtml}
        </div>
      </article>`;
      })
      .join("");

    return `${tabs}
      ${stories ? `<p class="stories-lab">Kısa anlar</p><div class="stories">${stories}</div>` : ""}
      ${posts || '<p class="empty">Henüz paylaşım yok — bekleniyor.</p>'}`;
  }

  function journalMatch(e, filter) {
    const kind = e.kind;
    if (filter === "tumu") return true;
    /* İş başında yapılan gezinme hem İş hem Gezinme altında görünür */
    if (filter === "gezinme" && e.browsing) return true;
    if (filter === "bakim") return kind === "yemek" || kind === "uyku" || kind === "bakim";
    if (filter === "diger")
      return kind === "diger" || kind === "alisveris" || kind === "dusunce" || kind === "disari";
    return kind === filter;
  }

  function pageAnit() {
    const m = S.memorial || {};
    const cause = DEATH_CAUSE[m.cause] || m.cause || "—";
    return `
      <h2>Anıt</h2>
      <div class="card">
        <div class="lab">${esc(S.name || "Desp")}</div>
        <div style="font-weight:700;font-size:1.15rem;margin-top:0.25rem">${esc(cause)}</div>
        <div style="margin-top:0.45rem;color:var(--mute);font-size:0.9rem">${esc([m.room, m.date].filter(Boolean).join(" · ") || "—")}</div>
        ${m.text ? `<p style="margin:0.85rem 0 0;line-height:1.45">${esc(m.text)}</p>` : ""}
      </div>`;
  }

  function pageBugun() {
    const raw =
      S.journal && S.journal.length
        ? S.journal
        : (S.lifeLog || []).map((e) => ({
            day: "Bugün",
            dayKey: "bugun",
            t: e.t,
            title: e.text,
            kind: e.kind,
            detail: null,
            lines: e.lines,
            place: e.place,
            channel: e.channel,
            chat: e.chat,
          }));
    const filtered = raw.filter((e) => journalMatch(e, gunlukFilter));
    const counts = {};
    JOURNAL_FILTERS.forEach(([k]) => {
      counts[k] =
        k === "tumu" ? raw.length : raw.filter((e) => journalMatch(e, k)).length;
    });
    const filters = JOURNAL_FILTERS.map(([id, lab]) => {
      const n = counts[id] || 0;
      if (id !== "tumu" && n === 0) return "";
      return `<button type="button" class="j-filter ${gunlukFilter === id ? "on" : ""}" data-jfilter="${id}">${esc(lab)}</button>`;
    }).join("");

    const groups = [];
    let cur = null;
    filtered.forEach((e) => {
      const dayKey = e.dayKey || e.day || "Bugün";
      const day = e.day || "Bugün";
      if (!cur || cur.key !== dayKey) {
        cur = { key: dayKey, day, items: [] };
        groups.push(cur);
      }
      cur.items.push(e);
    });
    const body = groups.length
      ? groups
          .map((g) => {
            const rows = g.items
              .map((e, i) => {
                const title = e.title || e.text || "";
                const lines = Array.isArray(e.lines) ? e.lines.filter(Boolean) : [];
                const chat = Array.isArray(e.chat) ? e.chat : [];
                const key = `${g.day}|${e.t || ""}|${title}|${i}`;
                const isGez = e.kind === "gezinme" || !!e.browsing || lines.length > 2 || chat.length > 0;
                const preview = [];
                if (e.detail) preview.push(e.detail);
                lines.slice(0, isGez ? 3 : 3).forEach((ln) => {
                  if (ln && ln !== title && !preview.includes(ln)) preview.push(ln);
                });
                const open = expandKey === key;
                const extra =
                  open && isGez
                    ? `<div class="tl-extra">${lines
                        .slice(lines.filter((ln) => preview.includes(ln)).length)
                        .map((d) => `<div class="tl-detail">${esc(d)}</div>`)
                        .join("")}${chat
                        .map(
                          (c) =>
                            `<div class="tl-detail"><b>${esc(c.who || "")}</b> ${esc(c.text || "")}</div>`
                        )
                        .join("")}</div>`
                    : "";
                const detail = preview
                  .map((d) => `<div class="tl-detail">${esc(d)}</div>`)
                  .join("");
                const meta = [KIND_LAB[e.kind], e.place, channelLab(e.channel)]
                  .filter(Boolean)
                  .join(" · ");
                const place = meta
                  ? `<div class="tl-detail">${esc(meta)}</div>`
                  : "";
                const toggle =
                  isGez && (lines.length > 1 || chat.length)
                    ? `<button type="button" class="tl-more" data-expand="${esc(key)}">${open ? "Daralt" : "Ayrıntı"}</button>`
                    : "";
                return `<li><time>${esc(e.t || "")}</time><div><div class="tl-title">${esc(title)}</div>${detail}${extra}${place}${toggle}</div></li>`;
              })
              .join("");
            return `<h3 class="day-h">${esc(g.day)}</h3><ul class="timeline">${rows}</ul>`;
          })
          .join("")
      : '<p class="empty">Bu filtrede kayıt yok</p>';
    return `
      <h2>Bugün neler oldu</h2>
      <div class="j-filters">${filters}</div>
      ${body}`;
  }

  /* ---------- Daha fazla: ortak parçalar ---------- */
  const ICONS = {
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4.5 4-6.5 8-6.5s7 2 8 6.5"/>',
    wallet: '<rect x="3" y="6" width="18" height="14" rx="3"/><path d="M3 10h18M16 15h2M6 6l9-3 1 3"/>',
    work: '<rect x="3" y="7" width="18" height="13" rx="2.5"/><path d="M9 7V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5v2M3 12.5h18"/>',
    people: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.8 3.3-5.5 6.5-5.5s5.7 1.7 6.5 5.5M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14.8c2 .7 3.1 2.4 3.5 5.2"/>',
    book: '<path d="M12 6.5C10 5 7 4.5 3.5 5v13.5c3.5-.5 6.5 0 8.5 1.5 2-1.5 5-2 8.5-1.5V5C17 4.5 14 5 12 6.5zM12 6.5V20"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    food: '<path d="M3 12h18a9 8 0 0 1-18 0zM8 8c0-1.5 1-2 1-3.5M12 8c0-1.5 1-2 1-3.5M16 8c0-1.5 1-2 1-3.5"/>',
    home: '<path d="M3.5 11 12 4l8.5 7M5.5 9.5V20h13V9.5M10 20v-5.5h4V20"/>',
    box: '<path d="M3.5 7.5 12 3l8.5 4.5v9L12 21l-8.5-4.5zM3.5 7.5 12 12l8.5-4.5M12 12v9"/>',
    bag: '<path d="M5 8h14l-1 12.5H6zM9 10V7a3 3 0 0 1 6 0v3"/>',
    bus: '<rect x="5" y="3.5" width="14" height="14" rx="3"/><path d="M5 11h14M8 17.5V20M16 17.5V20M8.5 14.2h.01M15.5 14.2h.01"/>',
    paw: '<circle cx="7" cy="10" r="1.8"/><circle cx="11" cy="6.5" r="1.8"/><circle cx="15.5" cy="7.5" r="1.8"/><circle cx="18.5" cy="12" r="1.6"/><path d="M8 18c0-3 2.5-5.5 4.5-5.5S17 15 17 17.5 14.5 20 12.5 19.3 8 20.5 8 18z"/>',
    fish: '<path d="M3 12c3-5 9-6.5 14-1.5L21 8v8l-4-2.5C12 18.5 6 17 3 12zM8 11.5h.01"/>',
    cat: '<path d="M5 4l4 3.5h6L19 4v9a7 7 0 0 1-14 0zM9.5 12h.01M14.5 12h.01M11 15.5h2"/>',
    repeat: '<path d="M4 11V9.5A3.5 3.5 0 0 1 7.5 6H20M17 3l3 3-3 3M20 13v1.5a3.5 3.5 0 0 1-3.5 3.5H4M7 21l-3-3 3-3"/>',
    spark: '<path d="M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2z"/>',
    chart: '<path d="M3 20h18M5 16l5-5 3.5 3L20 7M15 7h5v5"/>',
    down: '<path d="M3 20h18M5 7l5 5 3.5-3L20 16M15 16h5v-5"/>',
    cross: '<path d="M9.5 4h5v5.5H20v5h-5.5V20h-5v-5.5H4v-5h5.5z"/>',
    dice: '<rect x="4" y="4" width="16" height="16" rx="3.5"/><path d="M8.5 8.5h.01M15.5 15.5h.01M12 12h.01M15.5 8.5h.01M8.5 15.5h.01"/>',
    receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2zM9.5 8h5M9.5 12h5"/>',
    coin: '<circle cx="12" cy="12" r="8.5"/><path d="M10.5 7.5V16c3 0 4.5-1.5 5-3.5M8 11.5l6-2"/>',
    target: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r=".8"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    trophy: '<path d="M7.5 4h9v5a4.5 4.5 0 0 1-9 0zM7.5 6H4c0 3 1.5 4.5 3.8 4.8M16.5 6H20c0 3-1.5 4.5-3.8 4.8M12 13.5V17M8 20.5h8M9.5 20.5 10 17h4l.5 3.5"/>',
    shield: '<path d="M12 3l7.5 3v5.5c0 4.5-3 8-7.5 9.5-4.5-1.5-7.5-5-7.5-9.5V6z"/>',
    up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
    arrowdown: '<path d="M12 5v14M6 13l6 6 6-6"/>',
    flag: '<path d="M5.5 21V4M5.5 4.5c4-2 7 2 13 0v9c-6 2-9-2-13 0"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2"/>',
    heart: '<path d="M12 20s-8-4.8-8-10.5A4.5 4.5 0 0 1 12 7a4.5 4.5 0 0 1 8 2.5C20 15.2 12 20 12 20z"/>',
    chat: '<path d="M4 5.5h16v11H10l-4.5 3.5v-3.5H4z"/>',
    music: '<path d="M9 18V5.5l11-2V16"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    run: '<path d="M6.5 7v10M3.5 9.5v5M17.5 7v10M20.5 9.5v5M6.5 12h11"/>',
    tv: '<rect x="3" y="6" width="18" height="13" rx="2.5"/><path d="M8.5 2.5 12 6l3.5-3.5"/>',
    pen: '<path d="M4 20l1-4.5L16 4.5l3.5 3.5-11 11zM13.5 7l3.5 3.5"/>',
    camera: '<path d="M3.5 8h4l1.5-2.5h6L16.5 8h4v11h-17z"/><circle cx="12" cy="13.5" r="3.5"/>',
    leaf: '<path d="M5 19C5 9 10 5 20 4c0 10-5 15-13 15M5 20c3-5 6-8 10-10"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z"/>',
    cloud: '<path d="M7 18.5a4.5 4.5 0 0 1-.5-9A6 6 0 0 1 18 10.5a4 4 0 0 1-.5 8z"/>',
    rain: '<path d="M7 14.5a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 7.5a3.5 3.5 0 0 1 .5 7zM8 17.5l-1 3M12.5 17.5l-1 3M17 17.5l-1 3"/>',
    snow: '<path d="M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9.5 4.5 12 7l2.5-2.5M9.5 19.5 12 17l2.5 2.5"/>',
    wind: '<path d="M3 9h11a3 3 0 1 0-3-3M3 13.5h15a3 3 0 1 1-3 3M3 18h6"/>',
    news: '<path d="M4 5h13v13a2 2 0 0 0 2 2H6a2 2 0 0 1-2-2zM17 9h3v9a1.5 1.5 0 0 1-3 0M7.5 9h6M7.5 12.5h6M7.5 16h4"/>',
    bolt: '<path d="M13 3 6 14h6l-1 7 7-11h-6z"/>',
    chev: '<path d="M9 5l7 7-7 7"/>',
    back: '<path d="M15 5l-7 7 7 7"/>',
    cake: '<path d="M4 20h16v-7a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2zM4 15.5c2.7 2 5.3 2 8 0s5.3-2 8 0M12 11V7.5M12 3.5v1"/>',
    jar: '<path d="M8 3.5h8v3H8zM8.5 6.5C6.5 8 6 9.5 6 11.5v7a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-7c0-2-.5-3.5-2.5-5M6 14h12"/>',
  };
  function ico(name) {
    return `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.spark}</svg>`;
  }
  const clampPct = (n) => Math.max(0, Math.min(100, Math.round(Number(n) || 0)));
  const cap = (s) => {
    const t = String(s == null ? "" : s).trim();
    return t ? t.charAt(0).toLocaleUpperCase("tr-TR") + t.slice(1) : "";
  };
  const known = (s) => (s && s !== "—" ? String(s) : "");
  const initials = (name) =>
    String(name || "?").trim().split(/\s+/).slice(0, 2).map((w) => w.charAt(0).toLocaleUpperCase("tr-TR")).join("");
  const avatar = (name, cls) =>
    `<span class="face ${cls || ""}" style="--h:${Number(hueOf(name, true)) || 0}" aria-hidden="true">${esc(initials(name))}</span>`;
  const meter = (v, cls) => `<span class="meter ${cls || ""}" aria-hidden="true"><i style="width:${clampPct(v)}%"></i></span>`;
  const secHead = (title, side) =>
    `<div class="sec-h"><h3>${esc(title)}</h3>${side ? `<span>${esc(side)}</span>` : ""}</div>`;
  const emptyRow = (icon, text) => `<div class="void">${ico(icon)}<span>${esc(text)}</span></div>`;
  function ring(v, inner, cls) {
    const p = clampPct(v);
    return `<span class="gauge ${cls || ""}"><svg viewBox="0 0 44 44" aria-hidden="true"><circle cx="22" cy="22" r="19"/><circle class="g-on" cx="22" cy="22" r="19" pathLength="100" stroke-dasharray="${p} 100"/></svg><b>${inner}</b></span>`;
  }
  const signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "") + money(Math.abs(n));

  /* ---------- Kimlik ---------- */
  /* [konu, düşük uç, yüksek uç, düşük açıklama, yüksek açıklama] */
  const TRAITS = {
    chronotype: ["Gün düzeni", "Erkenci", "Gececi", "Sabah erken kalkar, en verimli saatleri sabahlarıdır.", "Geç yatar, en verimli saatleri akşam ve gecedir."],
    anxiety: ["Endişe", "Sakin", "Endişeli", "Kolay kolay endişelenmez, sakin kalır.", "Belirsiz durumlarda hemen kaygılanmaya başlar."],
    anger: ["Sabır", "Sabırlı", "Çabuk sinirlenir", "Sinirlenmesi zordur, kolay kolay parlamaz.", "Küçük şeyler bile onu hemen sinirlendirebilir."],
    depression: ["Hayata bakış", "İyimser", "Karamsar", "Olayların iyi tarafını görür, umudunu korur.", "Kötü düşüncelere kolay kapılır, keyfi çabuk kaçar."],
    self_consciousness: ["Toplum içinde", "Rahat", "Utangaç", "Başkalarının ne düşündüğünü pek dert etmez.", "İlgi odağı olunca utanır ve gerilir."],
    immoderation: ["Kendini tutma", "Ölçülü", "Kendini tutamaz", "Canı bir şey çekse de bekleyebilir.", "Canı bir şey çekince kendini zor tutar."],
    vulnerability: ["Stres altında", "Dayanıklı", "Hassas", "Zor bir şey yaşayınca çabuk toparlanır.", "Stres onu hemen etkiler, toparlanması uzun sürer."],
    friendliness: ["İnsanlara yaklaşım", "Mesafeli", "Sıcakkanlı", "Yeni tanıştığı insanlara hemen açılmaz.", "Yeni insanlarla hemen kaynaşır."],
    gregariousness: ["Sosyal hayat", "İçe dönük", "Dışa dönük", "Az ama yakın arkadaş ister, kalabalık onu yorar.", "İnsanlarla vakit geçirdikçe enerjisi artar."],
    assertiveness: ["Grup içinde", "Geri planda", "Lider", "Sözü başkalarına bırakır, öne çıkmayı sevmez.", "Fikrini açıkça söyler ve yön vermeyi sever."],
    activity_level: ["Tempo", "Ağırdan alır", "Hareketli", "Acele etmez, işlerini yavaş yavaş yapar.", "Hep bir şeyle uğraşır, boş durunca sıkılır."],
    excitement_seeking: ["Risk", "Garantici", "Risk sever", "Bildiği, güvenli yolu seçer.", "Heyecan arar, kaybetmeyi göze alır."],
    cheerfulness: ["Neşe", "Ciddi", "Neşeli", "Ağırbaşlıdır, pek şaka yapmaz.", "Sık güler, neşesini çevresine de geçirir."],
    imagination: ["Düşünme biçimi", "Gerçekçi", "Hayalperest", "Ayağı yere basar, somut şeylerle ilgilenir.", "Sık sık hayallere dalar, kafasında hikâyeler kurar."],
    artistic_interests: ["Sanat", "İlgisiz", "Tutkun", "Sanat pek ilgisini çekmez.", "Müzik, resim ve güzel şeyler ona iyi gelir."],
    emotionality: ["Duygular", "İçine atar", "Duygusal", "Ne hissettiğini pek belli etmez.", "Her duyguyu yoğun yaşar."],
    adventurousness: ["Yenilik", "Alışkanlığına bağlı", "Maceracı", "Alıştığı düzeni sever, sürprizlerden hoşlanmaz.", "Yeni yerler ve yeni deneyimler arar."],
    intellect: ["Merak", "Pratik", "Meraklı", "Uzun tartışmalar yerine işe yarayanla ilgilenir.", "Yeni şeyler öğrenmeyi ve fikir tartışmayı sever."],
    liberalism: ["Değerler", "Gelenekçi", "Yenilikçi", "Alışılmış değerlere bağlı kalır.", "Farklı fikirlere ve yaşam biçimlerine açıktır."],
    trust: ["Güven", "Şüpheci", "Çabuk güvenir", "İnsanlara güvenmeden önce uzun süre gözler.", "İnsanlara çabuk güvenir, iyi niyetli olduklarını düşünür."],
    morality: ["Konuşma tarzı", "Hesaplı", "Açık sözlü", "Her şeyi söylemez, sözünü hesabına göre seçer.", "Düşündüğünü olduğu gibi, dürüstçe söyler."],
    altruism: ["Yardım", "Önce kendisi", "Yardımsever", "Önce kendi işini halleder.", "Başkalarına yardım etmekten hoşlanır."],
    cooperation: ["Tartışmada", "İnatçı", "Uyumlu", "Tartışmada geri adım atmaz.", "Kavgadan kaçınır, orta yolu bulur."],
    modesty: ["Kendini anlatma", "Övünmeyi sever", "Mütevazı", "Başarılarını anlatmaktan çekinmez.", "Kendini övmekten hoşlanmaz."],
    sympathy: ["Merhamet", "Katı", "Şefkatli", "Başkalarının derdinden pek etkilenmez.", "Başkasının derdini kendi derdi gibi hisseder."],
    self_efficacy: ["Özgüven", "Kendinden emin değil", "Kendine güvenir", "Bir işi başarabileceğinden sık sık şüphe eder.", "Başladığı işin üstesinden geleceğine inanır."],
    orderliness: ["Düzen", "Dağınık", "Düzenli", "Plansız yaşar, sıkı kurallar onu bunaltır.", "Her şeyin yerli yerinde ve planlı olmasını ister."],
    dutifulness: ["Sorumluluk", "Esnek", "Sorumluluk sahibi", "Gerekirse kuralları esnetir.", "Verdiği sözü tutar, görevini aksatmaz."],
    achievement_striving: ["Hırs", "Hırssız", "Hırslı", "Yarışa girmez, kendi temposunda ilerler.", "Hep daha iyisini ister, başarmak ona güç verir."],
    self_discipline: ["Disiplin", "Erteleyici", "Disiplinli", "İşe başlamakta zorlanır, sık sık erteler.", "Başladığı işi yarım bırakmaz."],
    cautiousness: ["Karar verirken", "Hızlı", "Temkinli", "Uzun uzun düşünmeden karar verir.", "Karar vermeden önce iyice düşünür."],
    sociability: ["Sosyal hayat", "İçe dönük", "Dışa dönük", "Yalnız kalmayı sever, kalabalık onu yorar.", "İnsanlarla vakit geçirdikçe enerjisi artar."],
    impulsivity: ["Karar verirken", "Düşünerek karar verir", "Anlık karar verir", "Harekete geçmeden önce düşünür.", "Aklına eseni hemen yapar."],
    risk_tolerance: ["Risk", "Garantici", "Risk sever", "Bildiği, güvenli yolu seçer.", "Kaybetmeyi göze alıp şansını dener."],
    spending_drive: ["Para", "Tutumlu", "Eli açık", "Parasını harcamadan önce iki kez düşünür.", "Kendine para harcamayı sever."],
    work_drive: ["Çalışma", "Dinlenmeyi sever", "Çalışkan", "Çalışmaktan çok dinlenmeye önem verir.", "Çalışmayı sever, işine çok vakit ayırır."],
    resilience: ["Stres altında", "Hassas", "Dayanıklı", "Stres onu hemen etkiler, toparlanması uzun sürer.", "Zor bir şey yaşayınca çabuk toparlanır."],
  };

  function traitRows() {
    let rows = (Array.isArray(S.identitySpectrum) ? S.identitySpectrum : []).filter((r) => r && r.v != null);
    if (!rows.length && S.axes) {
      rows = Object.entries(S.axes)
        .filter(([k, v]) => TRAITS[k] && Math.abs(Number(v) - 0.5) >= 0.1)
        .sort((a, b) => Math.abs(b[1] - 0.5) - Math.abs(a[1] - 0.5))
        .slice(0, 6)
        .map(([key, v]) => ({ key, v }));
    }
    return rows.map((r) => {
      const v = Math.max(0, Math.min(1, Number(r.v) || 0));
      const hi = v >= 0.5;
      const d = TRAITS[r.key];
      const low = d ? d[1] : cap(r.low);
      const high = d ? d[2] : cap(r.high);
      const off = Math.abs(v - 0.5);
      return {
        topic: d ? d[0] : cap(r.label),
        low, high, hi,
        pick: hi ? high : low,
        text: d ? d[hi ? 4 : 3] : r.phrase || "",
        pct: Math.round(v * 100),
        level: off >= 0.32 ? "Çok belirgin" : off >= 0.15 ? "Belirgin" : "Hafif",
      };
    });
  }

  function passionIcon(p) {
    const t = String(p).toLocaleLowerCase("tr-TR");
    const map = [
      [/müzik|muzik|plak|şarkı|gitar|piyano|keman|enstrüman|radyo/, "music"],
      [/spor|koşu|egzersiz|futbol|yüzme|bisiklet/, "run"],
      [/kitap|roman|oku|öykü|şiir/, "book"],
      [/dizi|film|sinema/, "tv"],
      [/çizim|resim|yaz|günlük|hikâye|hikaye/, "pen"],
      [/foto/, "camera"],
      [/oyun|turnuva|satranç/, "dice"],
      [/sohbet/, "chat"],
      [/yürü|doğa|bahçe|bitki|gez|yoga/, "leaf"],
      [/yemek|kahve|çay|mutfak/, "food"],
    ];
    const hit = map.find(([re]) => re.test(t));
    return hit ? hit[1] : "heart";
  }

  function goalHtml(compact) {
    const g = S.lifeGoal;
    const done = (S.completedGoals || []).slice().reverse();
    const doneHtml = !compact && done.length
      ? `<section class="sec">${secHead("Ulaştığı amaçlar", String(done.length))}<ul class="trophies">${done
          .map((d) => `<li>${ico("trophy")}<div><b>${esc(d.title)}</b><span>${esc(known(d.day))}</span></div></li>`)
          .join("")}</ul></section>`
      : "";
    if (S.goalRest && (!g || !g.view || g.view.status !== "active")) {
      if (compact) return "";
      return `<section class="sec">${secHead("Hayat amacı")}${emptyRow("leaf", "Şu sıralar kendine bir amaç koymadı")}${
        S.goalRest.why ? `<blockquote class="goal-why">${esc(S.goalRest.why)}</blockquote>` : ""}</section>${doneHtml}`;
    }
    if (!g || (g.view && (g.view.status === "lost" || g.view.status === "abandoned"))) {
      if (compact) return "";
      return `<section class="sec">${secHead("Hayat amacı")}${emptyRow("target", "Yeni bir amaç belirlemesi bekleniyor")}</section>${doneHtml}`;
    }
    const v = g.view || {};
    const p = clampPct(g.progress);
    const head = `<div class="goal-top">${ring(p, `%${p}`, "g-goal")}
      <div><span class="goal-area">${esc(v.area ? "Hayat amacı · " + v.area : "Hayat amacı")}</span><h3>${esc(g.label)}</h3></div></div>`;
    if (compact) {
      return `<section class="sec"><button type="button" class="goal goal-mini" data-more="kimlik">${head}${
        v.target ? `<p class="goal-target">${esc(v.target)}</p>` : ""
      }</button></section>`;
    }
    const steps = g.milestones || [];
    const marks = g.milestoneDone || [];
    const nextI = steps.findIndex((_, i) => !marks[i]);
    const fin = v.status === "completed";
    return `<section class="sec"><div class="goal">${head}
      ${v.target ? `<p class="goal-target">${ico("flag")}<span>${esc(v.target)}</span></p>` : ""}
      ${v.now ? `<div class="goal-span"><div><span>Şu an</span><b>${esc(v.now)}</b></div><i aria-hidden="true"></i><div><span>Hedef</span><b>${esc(v.goal)}</b></div></div>` : ""}
      ${g.why ? `<blockquote class="goal-why">${esc(g.why)}</blockquote>` : ""}
      ${steps.length ? `<ol class="steps">${steps
        .map((s, i) => `<li class="${marks[i] || fin ? "ok" : i === nextI ? "now" : ""}"><span class="dot">${marks[i] || fin ? ico("check") : i + 1}</span><span>${esc(cap(s))}</span></li>`)
        .join("")}</ol>` : ""}
      ${v.days ? `<p class="goal-meta">${ico("clock")}${v.days} gündür uğraşıyor${v.stalled >= 7 ? ` · ${v.stalled} gündür ilerleme yok` : ""}</p>` : ""}
      ${v.measure && !fin ? `<div class="perks"><h4>Bu amaç ona ne kazandırır?</h4><ul>
        <li>${ico("shield")}<span><b>Sürerken</b>Bunalıma daha zor girer</span></li>
        <li>${ico("up")}<span><b>Her adımda</b>5 gün boyunca morali yükselir</span></li>
        <li>${ico("trophy")}<span><b>Ulaşınca</b>${v.prize ? esc(v.prize) + ", b" : "B"}ir hafta çok mutlu olur</span></li>
        <li>${ico("repeat")}<span><b>Sonra</b>İsterse yeni bir amaç seçer</span></li>
      </ul></div>` : ""}
    </div></section>${doneHtml}`;
  }

  function pageKimlik() {
    const c = S.career || {};
    const job = c.status === "unemployed" || c.status === "retired" ? c.title : c.roleTitle || c.title || "";
    const traits = traitRows();
    const loves = (S.passionLabels || S.passions || []).filter(Boolean).map(cap);
    const values = (S.values || []).filter(Boolean);
    const story = S.portrait || (!traits.length ? (S.identityParagraphs || []).join(" ") || punchLineOf() : "");
    const m = S.media || {};
    const sat = S.lifeSatisfaction;
    const now = [];
    if (m.book) now.push(["book", "Okuduğu kitap", m.book.title, m.book.author, m.book.totalPages ? [m.book.page, m.book.totalPages, "sayfa"] : null]);
    if (m.series) now.push(["tv", "İzlediği dizi", m.series.title, m.series.genre, m.series.totalEpisodes ? [m.series.episode, m.series.totalEpisodes, "bölüm"] : null]);
    if (m.music) now.push(["music", "Dinlediği şarkı", m.music.title, m.music.artist, null]);
    return `
      <header class="idcard" style="--h:${Number(hueOf(S.name, true)) || 0}">
        <div class="idcard-top">${avatar(S.name, "face-xl")}
          <div class="idcard-age">${S.age != null ? `<b>${esc(S.age)}</b><span>yaşında</span>` : ""}</div></div>
        <h2>${esc(S.name)}</h2>
        ${S.lifeStage ? `<p class="idcard-stage">${esc(S.lifeStage)}</p>` : ""}
        ${traits.length ? `<p class="idcard-tags">${traits.slice(0, 3).map((t) => `<span>${esc(t.pick)}</span>`).join("")}</p>` : ""}
        ${job ? `<button type="button" class="idcard-job" data-more="is">${ico("work")}<span><b>${esc(job)}</b>${known(c.employer) && c.status !== "unemployed" ? `<small>${esc(c.employer)}</small>` : ""}</span>${ico("chev")}</button>` : ""}
      </header>
      ${story ? `<section class="sec">${secHead("Nasıl biri?")}<p class="story-text">${esc(story)}</p></section>` : ""}
      ${!story && !traits.length ? emptyRow("user", "Bekliyor") : ""}
      ${traits.length ? `<section class="sec">${secHead("Karakteri")}<ul class="traits">${traits
        .map((t) => `<li>
          <div class="trait-h"><span>${esc(t.topic)}</span><small>${esc(t.level)}</small></div>
          <b class="trait-pick">${esc(t.pick)}</b>
          ${t.text ? `<p>${esc(t.text)}</p>` : ""}
          <div class="scale" aria-hidden="true"><i style="${t.hi ? `left:50%;width:${t.pct - 50}%` : `left:${t.pct}%;width:${50 - t.pct}%`}"></i><em style="left:${t.pct}%"></em></div>
          <div class="scale-l"><span class="${t.hi ? "" : "on"}">${esc(t.low)}</span><span class="${t.hi ? "on" : ""}">${esc(t.high)}</span></div>
        </li>`)
        .join("")}</ul></section>` : ""}
      ${goalHtml(false)}
      ${loves.length ? `<section class="sec">${secHead("Sevdiği şeyler")}<ul class="loves">${loves
        .map((l) => `<li>${ico(passionIcon(l))}<span>${esc(l)}</span></li>`)
        .join("")}</ul></section>` : ""}
      ${values.length ? `<section class="sec">${secHead("Önem verdiği şeyler")}<ul class="values">${values
        .map((l) => `<li>${ico("check")}<span>${esc(l)}</span></li>`)
        .join("")}</ul></section>` : ""}
      ${sat != null ? `<section class="sec"><div class="sat"><div><h3>Hayatından memnuniyeti</h3><p>Son bir ayın ortalaması</p></div><b>${clampPct(sat)}<small>/100</small></b>${meter(sat, "t-" + tone(sat))}</div></section>` : ""}
      ${now.length ? `<section class="sec">${secHead("Bu aralar")}<ul class="shelf">${now
        .map(([i, k, t, s, pr]) => `<li data-k="${i}"><span class="cover">${ico(i)}</span><div><small>${k}</small><b>${esc(t)}</b>${s ? `<span>${esc(cap(s))}</span>` : ""}${
          pr ? `${meter((pr[0] / pr[1]) * 100)}<small>${pr[0]} / ${pr[1]} ${pr[2]}</small>` : ""
        }</div></li>`)
        .join("")}</ul></section>` : ""}`;
  }

  /* ---------- Para ---------- */
  const BANK_CAT = {
    is: ["work", "Maaş"], yemek: ["food", "Yemek"], kira: ["home", "Kira"], alisveris: ["bag", "Alışveriş"],
    yol: ["bus", "Yol"], evcil: ["paw", "Evcil hayvan"], abonelik: ["repeat", "Abonelik"],
    keyif: ["spark", "Kişisel"], yatirim: ["chart", "Yatırım"], saglik: ["cross", "Sağlık"],
    kumar: ["dice", "Kumar"], vergi: ["receipt", "Vergi"], borc: ["coin", "Borç"], diger: ["coin", "Diğer"],
  };
  const LAB_CAT = { siparis: "alisveris", market: "alisveris", kahve: "yemek" };
  function bankRows() {
    if (Array.isArray(S.bank)) return S.bank;
    return (S.economy || []).map((e) => ({
      day: e.day, date: e.date || e.day, time: e.time, amount: Number(e.amount) || 0,
      name: e.title, sub: e.detail || "", cat: LAB_CAT[e.kind] || e.kind || "diger",
    }));
  }

  function bankHtml() {
    const all = bankRows();
    if (!all.length) return `<section class="sec">${secHead("Hesap hareketleri")}${emptyRow("receipt", "Henüz hesap hareketi yok")}</section>`;
    const live = all.filter((r) => !r.off);
    const inc = live.reduce((s, r) => s + (r.amount > 0 ? r.amount : 0), 0);
    const out = live.reduce((s, r) => s + (r.amount < 0 ? -r.amount : 0), 0);
    const byCat = {};
    live.forEach((r) => { if (r.amount < 0) byCat[r.cat] = (byCat[r.cat] || 0) - r.amount; });
    const cats = Object.entries(byCat).sort((a, b) => b[1] - a[1]);
    const top = cats.slice(0, 4);
    const restSum = cats.slice(4).reduce((s, c) => s + c[1], 0);
    if (restSum) {
      const o = top.find((c) => c[0] === "diger");
      if (o) o[1] += restSum; else top.push(["diger", restSum]);
    }
    const rows = all.filter((r) => bankFilter === "all" || (bankFilter === "in" ? r.amount > 0 : r.amount < 0));
    const shown = bankAll ? rows : rows.slice(0, 6);
    const groups = [];
    shown.forEach((r, i) => {
      const key = r.date || r.day;
      let g = groups[groups.length - 1];
      if (!g || g.key !== key) groups.push((g = { key, day: r.day, rows: [] }));
      g.rows.push([r, i]);
    });
    const dayNet = (key) => rows.filter((r) => (r.date || r.day) === key && !r.off).reduce((s, r) => s + r.amount, 0);
    return `<section class="sec">${secHead("Hesap hareketleri", `Son ${all.length} işlem`)}
      <div class="flow">
        <div class="flow-in"><span>${ico("arrowdown")}Gelen</span><b>${esc(money(inc))}</b></div>
        <div class="flow-out"><span>${ico("up")}Giden</span><b>${esc(money(out))}</b></div>
        ${out ? `<div class="split" aria-hidden="true">${top.map(([c, v]) => `<i data-c="${esc(c)}" style="flex:${v}"></i>`).join("")}</div>
        <ul class="legend">${top.map(([c, v]) => `<li data-c="${esc(c)}"><i></i>${esc((BANK_CAT[c] || BANK_CAT.diger)[1])}<b>${esc(money(v))}</b></li>`).join("")}</ul>` : ""}
      </div>
      <div class="seg" role="group" aria-label="Hareketleri süz">${[["all", "Tümü"], ["in", "Gelen"], ["out", "Giden"]]
        .map(([k, l]) => `<button type="button" data-bank="${k}" aria-pressed="${bankFilter === k}">${l}</button>`).join("")}</div>
      ${groups.map((g) => {
        const net = dayNet(g.key);
        return `<div class="tx-day"><h4><span>${esc(g.day)}</span><span>${esc(signed(net))}</span></h4><ul class="txs">${g.rows
          .map(([r, i]) => {
            const key = `${g.key}|${r.time}|${r.name}|${i}`;
            const many = r.items && r.items.length > 1;
            const open = many && txOpen === key;
            const inner = `<span class="tx-i" data-c="${esc(r.cat)}">${ico((BANK_CAT[r.cat] || BANK_CAT.diger)[0])}</span>
              <span class="tx-m"><b>${esc(r.name)}</b><small>${esc([r.time, r.sub].filter(Boolean).join(" · "))}</small></span>
              <span class="tx-a ${r.amount > 0 ? "in" : ""} ${r.off ? "off" : ""}">${esc(signed(r.amount))}</span>`;
            return `<li>${many ? `<button type="button" class="tx" data-tx="${esc(key)}" aria-expanded="${open}">${inner}</button>` : `<div class="tx">${inner}</div>`}${
              open ? `<ul class="tx-sub">${r.items.map((it) => `<li><span>${esc(it.name)}${it.sub ? " <em>Abonelik</em>" : ""}</span><b>${esc(money(it.amount))}</b></li>`).join("")}</ul>` : ""
            }</li>`;
          }).join("")}</ul></div>`;
      }).join("") || emptyRow("receipt", "Bu türde hareket yok")}
      ${rows.length > 6 ? `<button type="button" class="wide-btn" data-bank-all>${bankAll ? "Daha az göster" : `Tümünü göster (${rows.length})`}</button>` : ""}
    </section>`;
  }

  function petIcon(sp) {
    const t = String(sp || "").toLocaleLowerCase("tr-TR");
    return /balı|bali/.test(t) ? "fish" : /kedi/.test(t) ? "cat" : "paw";
  }

  function pagePara() {
    const cash = Number(S.money) || 0;
    const rent = Number(S.rentAmount) || 0;
    const due = Number(S.rentDue) || 0;
    const late = Number(S.rentOverdue) || 0;
    const inv = Number(S.invested) || 0;
    const debt = Number(S.debt) || 0;
    const g = S.gambling || {};
    const left = cash - rent;
    const dueText = late ? `${late} gün gecikti` : due <= 0 ? "Bugün ödenecek" : due === 1 ? "Yarın ödenecek" : `${due} gün sonra`;
    const rentTone = late || (left < 0 && due <= 2) ? "bad" : left < 0 ? "warn" : "ok";
    const sg = S.savingsGoal;
    const saved = sg ? (sg.saved != null ? Number(sg.saved) : Math.round(((Number(sg.target) || 0) * clampPct(sg.progress)) / 100)) : 0;
    const subs = S.subscriptions || [];
    const orders = S.orders || [];
    const kitchen = (S.foodStock || []).filter((e) => e && Number(e.portions) > 0);
    const isSold = (it) => it.status === "satıldı" || it.status === "satildi";
    const owned = (S.inventory || []).filter((it) => !isSold(it) && it.kind !== "food" && !String(it.id || "").startsWith("food-"));
    const sold = (S.inventory || []).filter(isSold);
    const pet = S.pet;
    const past = (S.pastPets || []).slice(-3).reverse();
    const petMeters = pet
      ? [["Tokluk", pet.hunger], ["İlgi", pet.affection]].filter((x) => x[1] != null)
      : [];
    if (pet && !petMeters.length && pet.care != null) petMeters.push(["Bakım", pet.care]);

    return `
      <div class="bankcard">
        <div class="bankcard-h"><span>Kullanılabilir bakiye</span><i class="chip" aria-hidden="true"></i></div>
        <div class="bankcard-n">${esc(money(S.money))}</div>
        <div class="bankcard-f"><span>${esc(S.name)}</span>${inv || debt ? `<span>Toplam varlık <b>${esc(money(cash + inv - debt))}</b></span>` : ""}</div>
      </div>
      ${inv || debt || Number(g.sessions) > 0 ? `<div class="accts">
        ${inv ? `<div class="acct a-inv">${ico("chart")}<span>Yatırım</span><b>${esc(money(inv))}</b></div>` : ""}
        ${debt ? `<div class="acct a-debt">${ico("coin")}<span>Borç</span><b>${esc(money(debt))}</b></div>` : ""}
        ${Number(g.sessions) > 0 ? `<div class="acct ${Number(g.net) < 0 ? "a-debt" : "a-inv"}">${ico("dice")}<span>Kumar · ${esc(g.sessions)} kez</span><b>${esc(signed(Number(g.net) || 0))}</b></div>` : ""}
      </div>` : ""}
      ${rent ? `<div class="bill" data-s="${rentTone}">
        <div class="bill-cal"><b>${late ? "!" : due}</b><span>${late ? "gecikti" : "gün"}</span></div>
        <div class="bill-m"><span>Haftalık kira</span><b>${esc(money(rent))}</b><small>${esc(dueText)}</small></div>
        <div class="bill-f">${meter((cash / rent) * 100)}<span>${left >= 0 ? `Ödeyince ${esc(money(left))} kalır` : `Ödemek için ${esc(money(-left))} eksik`}</span></div>
      </div>` : ""}
      ${bankHtml()}
      ${sg ? `<section class="sec">${secHead("Biriktirdiği")}<div class="jar">${ring(sg.progress, `%${clampPct(sg.progress)}`, "g-save")}
        <div><b>${esc(cap(sg.label))}</b><span>${esc(money(saved))} / ${esc(money(sg.target))}</span>${sg.reason ? `<p>${esc(sg.reason)}</p>` : ""}</div></div></section>` : ""}
      ${subs.length ? `<section class="sec">${secHead("Abonelikleri", "Haftalık")}<ul class="subs">${subs
        .map((s) => `<li><span class="tx-i" data-c="abonelik">${ico("repeat")}</span><span class="tx-m"><b>${esc(s.name)}</b><small>Son ödeme: ${esc(s.paid)}</small></span><b class="tx-a">${esc(money(s.price))}</b></li>`)
        .join("")}</ul></section>` : ""}
      <section class="sec">${secHead("Siparişleri", orders.length ? String(orders.length) : "")}${orders.length ? orders
        .map((o) => {
          const atDoor = (ORDER_ST[o.status] || "") === "Kapıda";
          const sub = [o.shop, o.price ? money(o.price) : "", o.when].filter(Boolean).join(" · ");
          return `<div class="parcel"><div class="parcel-h">${ico(o.food ? "food" : "box")}<div><b>${esc(cap(o.item))}</b><small>${esc(sub)}</small></div></div>
            <ol class="track"><li class="ok">Verildi</li><li class="${atDoor ? "ok" : "now"}">Yolda</li><li class="${atDoor ? "now" : ""}">Kapıda</li></ol></div>`;
        }).join("") : emptyRow("box", "Yolda sipariş yok")}</section>
      ${kitchen.length ? `<section class="sec">${secHead("Mutfakta")}<ul class="menu">${kitchen
        .map((e) => `<li><span class="plate">${ico("food")}</span><div><b>${esc(cap(e.item || "Yemek"))}</b>${e.restaurant ? `<small>${esc(e.restaurant)}</small>` : ""}</div><span class="portion"><b>${Number(e.portions)}</b>porsiyon</span></li>`)
        .join("")}</ul></section>` : ""}
      <section class="sec">${secHead("Eşyaları", owned.length ? `${owned.length} eşya` : "")}${owned.length ? `<ul class="stuff">${owned
        .map((it) => `<li>${ico("box")}<b>${esc(cap(it.item))}</b><small>${esc([ORDER_ST[it.status], known(it.place)].filter(Boolean).join(" · "))}</small>${it.price ? `<em>${esc(money(it.price))}</em>` : ""}</li>`)
        .join("")}</ul>` : emptyRow("home", "Evde eşya yok")}
        ${sold.length ? `<button type="button" class="wide-btn" data-sold-toggle>${soldOpen ? "Satılanları gizle" : `Satılanlar (${sold.length})`}</button>${
          soldOpen ? `<ul class="faded">${sold.map((it) => `<li><b>${esc(cap(it.item))}</b><span>${esc(it.since || "Satıldı")}</span></li>`).join("")}</ul>` : ""
        }` : ""}</section>
      ${pet ? `<section class="sec">${secHead("Evcil hayvanı")}<div class="petcard" data-p="${petIcon(pet.species)}">
        <div class="pet-h"><span class="pet-face">${ico(petIcon(pet.species))}</span><div><b>${esc(pet.name)}</b><span>${esc([cap(known(pet.species)), known(pet.stage)].filter(Boolean).join(" · "))}</span></div>${known(pet.mood) ? `<em class="t-${tone(pet.care)}">${esc(cap(pet.mood))}</em>` : ""}</div>
        ${petMeters.map(([l, v]) => `<div class="pet-m"><span>${l}</span>${meter(v, "t-" + tone(v))}<b>${clampPct(v)}</b></div>`).join("")}
      </div></section>` : ""}
      ${past.length ? `<section class="sec">${secHead("Kaybettiği hayvanlar")}<ul class="faded">${past
        .map((p) => `<li><b>${esc(p.name)}</b><span>${esc([cap(known(p.species)), known(p.deathDay)].filter(Boolean).join(" · "))}</span></li>`)
        .join("")}</ul></section>` : ""}`;
  }

  /* ---------- İş ---------- */
  function pageIs() {
    const c = S.career;
    if (!c) return emptyRow("work", "Mesleği henüz belli değil") + goalHtml(true);
    const job = c.employment;
    const history = job?.history?.length ? `<section class="sec">${secHead("İş geçmişi")}
      ${job.history.slice().reverse().map(row => `<p class="story-text">${esc(row.day)} · ${esc(row.title)}</p>`).join("")}</section>` : "";
    if (c.status === "unemployed" || c.status === "retired") {
      const ret = c.status === "retired";
      return `<header class="badge" data-s="${esc(c.status)}"><div class="badge-slot"></div>
        <span class="badge-org">${ret ? "Çalışma hayatı bitti" : job?.life === "student" ? "Öğrenci" : job?.life === "paused" ? "Ara verdi" : "İş arıyor"}</span>
        <h3>${esc(c.title)}</h3>
        ${!ret && c.days ? `<p class="badge-rank">${esc(c.days)} gündür işsiz</p>` : ""}
        ${c.former ? `<dl class="badge-f"><div><dt>Önceki işi</dt><dd>${esc(c.former)}</dd></div>${known(c.employer) ? `<div><dt>Önceki işyeri</dt><dd>${esc(c.employer)}</dd></div>` : ""}</dl>` : ""}
      </header>${history}${goalHtml(true)}`;
    }
    const lvl = Number(c.level) || 1;
    const xp = Number(c.xp) || 0;
    const next = Number(c.next) || 0;
    const ladder = c.ladder || (c.tiers || []).map((name) => ({ name }));
    const cur = ladder[lvl - 1] || {};
    const nxt = ladder[lvl];
    const top = ladder.length > 0 && !nxt;
    const base = Number(cur.xp) || 0;
    const pct = top ? 100 : clampPct(((xp - base) / Math.max(1, next - base)) * 100);
    const shift = c.shift === "gunduz" ? "gündüz" : c.shift;
    const lw = c.lastWork;
    const segs = 20;
    return `
      <header class="badge"><div class="badge-slot"></div>
        <span class="badge-org">${esc(known(c.employer) || "Çalışıyor")}</span>
        <h3>${esc(c.roleTitle || c.title)}</h3>
        ${c.title && c.title !== c.roleTitle ? `<p class="badge-rank">${esc(c.title)}</p>` : ""}
        <dl class="badge-f">
          ${shift ? `<div><dt>Mesai</dt><dd>${ico(shift === "gece" ? "moon" : shift === "esnek" ? "clock" : "sun")}${esc(cap(shift))}</dd></div>` : ""}
          ${job ? `<div><dt>Çalışma yeri</dt><dd>${esc(job.place)}</dd></div>` : ""}
          ${job?.pending ? `<div><dt>Bekleyen brüt ücret</dt><dd>${esc(money(job.pending))} · ${esc(job.due)}</dd></div>` : ""}
          ${job && !cur.pay ? `<div><dt>Gelir</dt><dd>${esc(job.basis)}</dd></div>` : ""}
          ${cur.pay ? `<div><dt>${esc(job?.basis || "Saatlik ücret")}</dt><dd>${esc(money(cur.pay))}</dd></div>` : ""}
        </dl>
      </header>
      ${job?.task ? `<section class="sec">${secHead("Üzerinde çalıştığı iş")}
        <p class="story-text">${esc(job.task.title)}</p>
        <p class="story-text">${esc(job.task.completed)} iş tamamladı. Bu işe ${esc(job.task.progress)} dakika ayırdı.</p>
        ${job.task.result ? `<p class="story-text">${esc(job.task.result)}</p>` : ""}</section>` : ""}
      ${c.lowDays >= 3 ? `<p class="risk">${ico("bolt")}<span>${esc(c.lowDays)} iş günüdür verimi düşük. 14 güne ulaşırsa işten çıkarılır.</span></p>` : ""}
      ${c.description || c.fitReason || c.skill ? `<section class="sec">${secHead("Ne iş yapar?")}
        ${c.description ? `<p class="story-text">${esc(cap(c.description))}</p>` : ""}
        ${c.skill ? `<p class="skill">${ico("spark")}<span>Uzmanlığı: <b>${esc(cap(c.skill))}</b></span></p>` : ""}
        ${c.fitReason ? `<blockquote class="fit"><b>Neden bu iş?</b>${esc(c.fitReason)}</blockquote>` : ""}</section>` : ""}
      <section class="sec">${secHead("Deneyim", top ? "En üst kademe" : "")}
        <div class="xp"><div class="xp-n"><b>${xp}</b>${top ? "" : `<span>/ ${next}</span>`}</div>
          <div class="xp-bar" aria-hidden="true">${Array.from({ length: segs }, (_, i) => `<i class="${(i + 0.5) / segs * 100 <= pct ? "on" : ""}"></i>`).join("")}</div>
          ${nxt ? `<p><b>${esc(nxt.name)}</b> olmak için ${job ? esc(job.remaining?.length ? job.remaining.join(", ") + " gerekiyor." : "değerlendirme bekliyor.") : `${Math.max(0, next - xp)} deneyim kaldı. Her çalışma saati yaklaşık 1 deneyim kazandırır.`}</p>` : ""}</div>
        ${ladder.length ? `<ol class="ladder">${ladder.map((t, i) => ({ ...t, n: i + 1 })).reverse()
          .map((t) => `<li class="${t.n < lvl ? "ok" : t.n === lvl ? "now" : ""}"><span class="dot">${t.n < lvl ? ico("check") : t.n}</span><b>${esc(t.name)}${t.n === lvl ? "<small>Şu an burada</small>" : ""}</b>${t.pay ? `<span>${esc(money(t.pay))}<small>${esc(job?.basis || "saatlik")}</small></span>` : ""}</li>`)
          .join("")}</ol>` : ""}</section>
      ${lw ? `<section class="sec">${secHead("Son iş günü", lw.dayLabel || "")}<div class="slip">
        <div class="slip-pay"><span>Kazandığı</span><b>${esc(signed(Number(lw.pay) || 0))}</b></div>
        <dl><div><dt>Çalıştığı süre</dt><dd>${esc(lw.duration || lw.hours + " saat")}</dd></div>
        <div><dt>Verim</dt><dd>%${esc(lw.perf)}</dd></div></dl>
        ${meter(lw.perf, Number(lw.perf) < 65 ? "t-kotu" : Number(lw.perf) < 85 ? "t-warn" : "t-iyi")}
      </div></section>` : ""}
      ${history}
      ${goalHtml(true)}`;
  }

  /* ---------- Yakınlar ---------- */
  /* Renk ve çubuk yakınlıktan gelir. Adlar yalnız karakter kendi tarifini yazmadıysa kullanılır. */
  const BOND_STEPS = [[-10, "Arası bozuk"], [10, "Yabancı"], [40, "Tanıdık"], [65, "Arkadaş"], [90, "Yakın arkadaş"], [101, "Çok yakın"]];
  function bondStep(v) {
    if (v < -10) return 0;
    return Math.max(1, BOND_STEPS.findIndex(([lim]) => v < lim) < 0 ? 5 : BOND_STEPS.findIndex(([lim]) => v < lim));
  }
  function pageYakin() {
    const bonds = (S.bonds || []).slice().sort((a, b) => (Number(b.bond) || 0) - (Number(a.bond) || 0));
    if (!bonds.length) return emptyRow("people", "Henüz kimseyle tanışmadı");
    const close = bonds.filter((b) => b.bond >= 40).length;
    const met = (b) => !!(b.title || b.note || b.lastContact || Number(b.bond) || (S.dms || []).some((d) => d.peer === b.peer));
    const metN = bonds.filter(met).length;
    const orbit = bonds.slice(0, 8);
    return `<div class="orbit" aria-hidden="true"><i></i><i></i><i></i>${avatar(S.name, "o-me")}${orbit
      .map((b, i) => {
        const a = (i / orbit.length) * Math.PI * 2 - Math.PI / 2 + 0.5;
        const r = 44 - (clampPct(b.bond) / 100) * 22;
        return `<span class="o-p" style="left:${(50 + Math.cos(a) * r).toFixed(1)}%;top:${(50 + Math.sin(a) * r).toFixed(1)}%">${avatar(b.peer)}<small>${esc(String(b.peer).split(" ")[0])}</small></span>`;
      }).join("")}</div>
      <p class="orbit-cap"><b>${close}</b> yakın · <b>${metN}</b> kişi tanıyor</p>
      ${bonds.map((b, i) => {
        const v = Math.round(Number(b.bond) || 0);
        const st = bondStep(v);
        const own = b.title ? cap(b.title) : st === 1 && met(b) ? "Yeni tanıştı" : BOND_STEPS[st][1];
        const topics = (b.topics || []).map((t) => (t && typeof t === "object" ? t.topic : t)).filter(Boolean);
        const dm = (S.dms || []).find((d) => d.peer === b.peer);
        return `<article class="rel ${i === 0 && v >= 40 ? "rel-top" : ""}" data-b="${st}">
          <div class="rel-h">${avatar(b.peer)}<div><h3>${esc(b.peer)}</h3><span>${esc(own)}</span></div><b class="rel-n">${v < 0 ? "−" + -v : v}<small>/100</small></b></div>
          <div class="rel-bar" aria-hidden="true">${[1, 2, 3, 4, 5].map((n) => `<i class="${n <= st ? "on" : ""}"></i>`).join("")}</div>
          ${b.conflict ? `<p class="risk">${ico("bolt")}<span>Aralarında gerginlik var</span></p>` : ""}
          ${b.note ? `<p class="rel-note">${esc(cap(b.note))}</p>` : ""}
          ${topics.length ? `<div class="rel-topics"><h4>Konuşmak istedikleri</h4>${topics.map((t) => `<p>${esc(cap(t))}</p>`).join("")}</div>` : ""}
          ${b.lastContact || dm ? `<div class="rel-f"><span>${b.lastContact ? "Son görüşme: " + esc(b.lastContact) : ""}</span>${dm ? `<button type="button" data-dm="${esc(b.peer)}">${ico("chat")}Yazışmaları</button>` : ""}</div>` : ""}
        </article>`;
      }).join("")}`;
  }

  /* ---------- Anılar ---------- */
  const MEM_ICON = { career: "work", birthday: "cake", life_goal: "target", goal: "jar", mourning: "heart", rebirth: "spark", crisis: "bolt",
    social: "chat", love: "heart", pet: "paw", health: "shield", home: "home", world: "spark" };
  function pageAnilar() {
    const of = (k) => (S.memories || []).filter((m) => m.kind === k);
    const refl = of("reflection"), week = of("weekly"), year = of("yearly"), turn = of("milestone");
    const cut = (list, key, n) => (memOpen.has(key) ? list : list.slice(0, n));
    const more = (list, key, n) => (list.length > n
      ? `<button type="button" class="wide-btn" data-mem="${key}">${memOpen.has(key) ? "Daha az göster" : `Tümünü göster (${list.length})`}</button>` : "");
    if (!refl.length && !week.length && !year.length && !turn.length)
      return `<div class="void-big">${ico("book")}<b>Henüz birikmiş anı yok</b><span>Önemli olaylar yaşadıkça ve haftalar geçtikçe burada birikir.</span></div>`;
    const clamp = (m, key) => {
      const long = String(m.text || "").length > 260;
      const open = memOpen.has(key);
      return `<p class="${long && !open ? "clamp" : ""}">${esc(m.text || "")}</p>${long ? `<button type="button" class="link-btn" data-mem="${key}">${open ? "Kısalt" : "Devamını oku"}</button>` : ""}`;
    };
    return `
      ${refl.length ? `<section class="sec" data-layer="yansima">${secHead(MEM_LAYER.yansima)}${cut(refl, "R", 2)
        .map((m) => `<figure class="quote"><blockquote>${esc(m.text)}</blockquote><figcaption>${esc(known(m.day))}</figcaption></figure>`).join("")}${more(refl, "R", 2)}</section>` : ""}
      ${turn.length ? `<section class="sec" data-layer="donum">${secHead(MEM_LAYER.donum)}<ol class="turns">${cut(turn, "T", 6)
        .map((m) => {
          const [a, ...rest] = String(m.text || "").split(": ");
          return `<li data-s="${esc(m.source || "")}"><span class="turn-i">${ico(MEM_ICON[m.source] || "flag")}</span><div><small>${esc(known(m.day))}</small><b>${esc(a)}</b>${rest.length ? `<span>${esc(rest.join(": "))}</span>` : ""}</div></li>`;
        }).join("")}</ol>${more(turn, "T", 6)}</section>` : ""}
      ${week.length ? `<section class="sec" data-layer="hafta">${secHead(MEM_LAYER.hafta)}${week
        .map((m, i) => `<article class="week"><small>${esc(known(m.day))}</small>${clamp(m, "w" + i)}</article>`).join("")}</section>` : ""}
      ${year.length ? `<section class="sec" data-layer="yil">${secHead(MEM_LAYER.yil)}${year
        .map((m, i) => `<article class="chapter"><small>${esc(known(m.day))}</small>${m.title ? `<h4>${esc(m.title)}</h4>` : ""}${clamp(m, "y" + i)}</article>`).join("")}</section>` : ""}`;
  }

  /* ---------- Dünya ---------- */
  const FX = {
    "Moral +": ["up", "Morali yükseltiyor", "iyi"], "Moral −": ["arrowdown", "Morali düşürüyor", "kotu"],
    "Sosyal hava": ["people", "İnsanlar daha çok görüşüyor", "iyi"], "Evde kalma": ["home", "İnsanlar evde kalıyor", ""],
    "Harcama isteği": ["bag", "Harcamalar artıyor", ""], "İş yavaş": ["work", "İşler yavaşladı", "kotu"],
    "İş temposu": ["work", "İşler hızlandı", "iyi"], "Fiyatlar sert": ["coin", "Fiyatlar arttı", "kotu"],
    "Piyasa yükseliş": ["chart", "Piyasa yükseliyor", "iyi"], "Piyasa düşüş": ["down", "Piyasa düşüyor", "kotu"],
    "Bağlantı zor": ["bolt", "İnternet kesiliyor", "kotu"],
  };
  const WX = { "açık": ["sun", "Açık", "sun"], "sıcak": ["sun", "Sıcak", "hot"], bulutlu: ["cloud", "Bulutlu", "cloud"],
    "yağmur": ["rain", "Yağmurlu", "rain"], kar: ["snow", "Karlı", "snow"], "rüzgarlı": ["wind", "Rüzgârlı", "cloud"] };
  function pageDunya() {
    const cal = S.calendar || {};
    const mkt = S.market || {};
    const w = (S.world || []).find((x) => x.kind === "hava");
    let cond = w && w.condition, temp = w && w.temp;
    if (w && !cond) {
      const mm = String(w.text || "").match(/^(.+?)\s*·\s*(-?\d+)/);
      if (mm) { cond = mm[1].toLocaleLowerCase("tr-TR"); temp = Number(mm[2]); }
    }
    const wx = WX[cond] || ["cloud", cap(cond || (w && w.text)), "cloud"];
    const fx = (chips) => (chips || []).length
      ? `<ul class="fx">${chips.map((c) => { const f = FX[c] || ["spark", c, ""]; return `<li data-t="${f[2]}">${ico(f[0])}${esc(f[1])}</li>`; }).join("")}</ul>` : "";
    const slot = (cls, label, icon, s, none) => !s || s.pending
      ? `<section class="sec">${secHead(label)}${emptyRow(icon, s ? "Bekliyor" : none)}</section>`
      : `<section class="sec"><article class="${cls}"><span class="kicker">${ico(icon)}${esc(label)}</span><h3>${esc(s.headline)}</h3><p>${esc(s.body)}</p>${fx(s.chips)}</article></section>`;
    const others = (S.world || []).filter((x) => x.kind !== "hava" && x.text);
    const recent = (S.recentNews || []).filter((n) => n.text && n.text !== "Bekliyor");
    const regime = known(mkt.regime);
    const dir = regime === "yükseliş" ? "up" : regime === "düşüş" ? "down" : "flat";
    const ch = mkt.change;
    const n1 = (n) => Math.abs(n).toLocaleString("tr-TR", { maximumFractionDigits: 2 });
    return `
      ${w ? `<header class="wx" data-w="${wx[2]}">${ico(wx[0])}<div>${temp != null ? `<b>${esc(temp)}°</b>` : ""}<span>${esc(wx[1])}</span></div>
        <p>${[cap(known(cal.season)), cal.holiday || (cal.weekend ? "Hafta sonu" : "Hafta içi")].filter(Boolean).map((x) => `<span>${esc(x)}</span>`).join("")}</p></header>` : ""}
      ${regime ? `<div class="mkt" data-d="${dir}">${ico(dir === "down" ? "down" : "chart")}<div><span>Piyasa</span><b>${dir === "up" ? "Yükselişte" : dir === "down" ? "Düşüşte" : esc(cap(regime))}</b></div>${
        ch != null ? `<em>${ch > 0 ? "+" : ch < 0 ? "−" : ""}%${n1(ch)}<small>bugün</small></em>` : mkt.inflation ? `<em>${esc(mkt.inflation)}</em>` : ""
      }</div>` : ""}
      ${mkt.priceRise ? `<p class="risk">${ico("coin")}<span>Fiyatlar geçici olarak %${n1(mkt.priceRise)} arttı</span></p>` : ""}
      ${others.map((o) => `<p class="risk">${ico(o.text === "Şebeke kesintisi" ? "bolt" : "news")}<span>${esc(o.text === "Şebeke kesintisi" ? "İnternet kesintisi var" : o.text)}</span></p>`).join("")}
      ${slot("lead", "Günün haberi", "news", S.dailyBulletin, "Bekliyor")}
      ${slot("event", "Haftanın olayı", "flag", S.weeklyEvent, "Bu hafta özel bir olay yok")}
      ${recent.length ? `<section class="sec">${secHead("Geçmiş haberler")}<ul class="archive">${recent
        .map((n) => {
          const [h, ...b] = n.headline ? [n.headline, n.body] : String(n.text).split(" — ");
          return `<li><small>${esc([n.dayLabel, n.kind === "haftalik" ? "Haftanın olayı" : ""].filter(Boolean).join(" · "))}</small><b>${esc(h)}</b>${b.join("") ? `<p>${esc(b.join(" — "))}</p>` : ""}</li>`;
        }).join("")}</ul></section>` : ""}`;
  }

  const MORE_ICON = { kimlik: "user", para: "wallet", is: "work", yakin: "people", anilar: "book", dunya: "globe" };
  function moreHint(id, fallback) {
    const c = S.career;
    if (id === "kimlik") return traitRows().slice(0, 2).map((t) => t.pick).join(", ") || fallback;
    if (id === "para") return S.money != null ? money(S.money) : fallback;
    if (id === "is") return c ? c.roleTitle || c.title : fallback;
    if (id === "yakin") {
      const b = (S.bonds || []).slice().sort((x, y) => y.bond - x.bond)[0];
      return b && b.bond >= 10 ? `En yakını ${b.peer}` : fallback;
    }
    if (id === "anilar") return (S.memories || []).length ? `${S.memories.length} anı` : fallback;
    if (id === "dunya") {
      const w = (S.world || []).find((x) => x.kind === "hava");
      return w && WX[w.condition] ? `${WX[w.condition][1]}, ${w.temp}°` : fallback;
    }
    return fallback;
  }

  function pageDaha() {
    if (moreSub) return pageMoreSub(moreSub);
    const items = MORE.map(
      ([id, t, h]) => `<li data-k="${id}">
        <button type="button" data-more="${id}">
          <span class="hub-i">${ico(MORE_ICON[id])}</span>
          <span class="hub-t"><b>${esc(t)}</b><small>${esc(moreHint(id, h))}</small></span>
        </button>
      </li>`
    ).join("");
    return `
      <h2 class="pg-h">Hayatının diğer yanları</h2>
      <ul class="hub">${items}</ul>`;
  }

  function pageMoreSub(id) {
    const meta = MORE.find((x) => x[0] === id);
    const title = meta ? meta[1] : id;
    const back = (hide) => `<div class="pg-top"><button type="button" class="pg-back" data-more-back aria-label="Daha fazla sayfasına dön">${ico("back")}</button>${hide ? `<span>${esc(title)}</span>` : `<h2>${esc(title)}</h2>`}</div>`;
    const wrap = (html, hide) => `<div class="pg" data-k="${esc(id)}">${back(hide)}${html}</div>`;
    if (id === "kimlik") return wrap(pageKimlik(), true);
    if (id === "para") return wrap(pagePara());
    if (id === "is") return wrap(pageIs());
    if (id === "yakin") return wrap(pageYakin());
    if (id === "anilar") return wrap(pageAnilar());
    if (id === "dunya") return wrap(pageDunya());
    return wrap('<p class="empty">Bu bölüm henüz hazır değil.</p>');
  }

  function scrollPaneDmEnd(el) {
    if (!el || !dmPeer) return;
    const go = () => {
      el.scrollTop = el.scrollHeight;
    };
    go();
    requestAnimationFrame(go);
    el.querySelectorAll(".msg-img").forEach((img) => {
      if (!img.complete) img.addEventListener("load", go, { once: true });
    });
  }

  function renderPane(opts) {
    const el = q("pane");
    const keep = opts && opts.keepScroll;
    const nearEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    const y = keep ? el.scrollTop : 0;
    let html = "";
    if (S.alive === false) html = pageAnit();
    else if (tab === "sosyal") html = pageSosyal();
    else if (tab === "bugun") html = pageBugun();
    else html = pageDaha();
    el.innerHTML = `<div class="${keep ? "pane-keep" : "pane-anim"}">${html}</div>`;
    if (dmPeer && (!keep || nearEnd)) {
      scrollPaneDmEnd(el);
    } else {
      el.scrollTop = keep ? y : 0;
    }
  }

  function render(opts) {
    const keepScroll = !(opts && opts.resetScroll);
    renderTop();
    renderNav();
    renderPane({ keepScroll });
    renderStatusBody({ keepScroll });
  }

  q("top").addEventListener("click", (e) => {
    if (e.target.closest("[data-open-sheet]")) setSheet(true);
  });
  q("sheet-close").addEventListener("click", () => setSheet(false));
  q("scrim").addEventListener("click", () => setSheet(false));

  q("nav").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tab]");
    if (!btn) return;
    tab = btn.getAttribute("data-tab");
    moreSub = null;
    dmPeer = null;
    setSheet(false);
    renderNav();
    renderPane();
  });

  q("pane").addEventListener("click", (e) => {
    const jf = e.target.closest("[data-jfilter]");
    if (jf) {
      gunlukFilter = jf.getAttribute("data-jfilter");
      expandKey = null;
      renderPane();
      return;
    }
    const ex = e.target.closest("[data-expand]");
    if (ex) {
      const k = ex.getAttribute("data-expand");
      expandKey = expandKey === k ? null : k;
      renderPane({ keepScroll: true });
      return;
    }
    if (e.target.closest("[data-sold-toggle]")) {
      soldOpen = !soldOpen;
      renderPane({ keepScroll: true });
      return;
    }
    const sos = e.target.closest("[data-sos]");
    if (sos) {
      sosMode = sos.getAttribute("data-sos");
      dmPeer = null;
      renderPane();
      return;
    }
    const bk = e.target.closest("[data-bank]");
    if (bk) {
      bankFilter = bk.getAttribute("data-bank");
      txOpen = null;
      renderPane({ keepScroll: true });
      return;
    }
    if (e.target.closest("[data-bank-all]")) {
      bankAll = !bankAll;
      renderPane({ keepScroll: true });
      return;
    }
    const tx = e.target.closest("[data-tx]");
    if (tx) {
      const k = tx.getAttribute("data-tx");
      txOpen = txOpen === k ? null : k;
      renderPane({ keepScroll: true });
      return;
    }
    const mm = e.target.closest("[data-mem]");
    if (mm) {
      const k = mm.getAttribute("data-mem");
      if (!memOpen.delete(k)) memOpen.add(k);
      renderPane({ keepScroll: true });
      return;
    }
    const dm = e.target.closest("[data-dm]");
    if (dm) {
      dmPeer = dm.getAttribute("data-dm");
      if (tab !== "sosyal") {
        tab = "sosyal";
        sosMode = "yazi";
        moreSub = null;
        renderNav();
      }
      renderPane();
      return;
    }
    if (e.target.closest("[data-dm-back]")) {
      dmPeer = null;
      renderPane();
      return;
    }
    const more = e.target.closest("[data-more]");
    if (more) {
      moreSub = more.getAttribute("data-more");
      soldOpen = false;
      bankFilter = "all";
      bankAll = false;
      txOpen = null;
      memOpen.clear();
      renderPane();
      return;
    }
    if (e.target.closest("[data-more-back]")) {
      moreSub = null;
      soldOpen = false;
      renderPane();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && sheetOpen) setSheet(false);
  });

  /** Sim saati → dilim. */
  function periodFromClock(clock) {
    const m = String(clock || "").match(/(\d{1,2})\s*:\s*(\d{2})/);
    if (!m) return "ogle";
    const h = Number(m[1]);
    if (h >= 5 && h < 11) return "sabah";
    if (h >= 11 && h < 17) return "ogle";
    if (h >= 17 && h < 21) return "aksam";
    return "gece";
  }

  let periodOverride = null;

  function applySky(period) {
    const sky = q("sky");
    if (!sky) return;
    const p = period || periodFromClock(S.gameClock);
    sky.setAttribute("data-period", p);
    root.querySelectorAll("#lab-periods [data-period]").forEach((btn) => {
      btn.classList.toggle("on", btn.getAttribute("data-period") === p);
    });
  }

  const labPeriods = q("lab-periods");
  if (labPeriods) {
    labPeriods.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-period]");
      if (!btn) return;
      periodOverride = btn.getAttribute("data-period");
      applySky(periodOverride);
    });
  }


  function update(bundle) {
    if (!live || !bundle) return Promise.resolve();
    shared = bundle;
    CAST = bundle.cast || CAST;
    if (!CAST.some((c) => c.id === castId)) {
      castId = bundle.primaryId || (CAST[0] && CAST[0].id) || castId;
    }
    const wantedId = castId;
    const row = CAST.find((c) => c.id === wantedId);
    let next;
    if (wantedId === bundle.primaryId && bundle.primary) {
      next = Promise.resolve(bundle.primary);
    } else if (row && row.alive === false && typeof window.DESP_deadShell === "function") {
      next = Promise.resolve(window.DESP_deadShell(row, bundle));
    } else if (typeof opts.reloadAgent === "function") {
      next = Promise.resolve(opts.reloadAgent(wantedId, bundle));
    } else {
      next = Promise.resolve(S);
    }
    return next.then(
      (data) => {
        if (castId !== wantedId || !data) return;
        const sig = JSON.stringify([data.id, data.gameClock, data.doing, data.needs, data.health, data.mood, data.vitality, data.illness, data.depression, data.journal && data.journal[0], data.money]);
        if (sig === lastSig && !hubNote) return;
        lastSig = sig;
        hubNote = null;
        const peer = dmPeer;
        S = data;
        castId = S.id || castId;
        if (peer && !(S.dms || []).some((d) => d.peer === peer)) dmPeer = null;
        if (!periodOverride) applySky(null);
        render({ keepScroll: true });
      },
      (err) => setHubError(err)
    );
  }

  function setHubError(err) {
    if (err) console.warn("DESP quiet poll", err);
    hubNote = "Şu an sessiz — son görünen yaşam duruyor.";
    render();
  }

  // hubNote göstergesi: top doing altına küçük not — renderTop içinde
  const _renderTop = renderTop;
  renderTop = function () {
    _renderTop();
    if (!hubNote) return;
    const mid = q("top") && q("top").querySelector(".top-doing");
    if (mid) {
      const n = document.createElement("p");
      n.className = "note";
      n.style.margin = "0.15rem 0 0";
      n.textContent = hubNote;
      mid.insertAdjacentElement("afterend", n);
    }
  };

  applySky(periodOverride);
  render();
  return {
    update,
    setHubError,
    getCastId: () => castId || S.id,
    getTab: () => tab,
  };
  };

  /* Lab: sample.js ile otomatik mount */
  if (document.body && document.body.dataset.canliLab === "1") {
    window.mountRay(document.body, {
      live: false,
      lab: true,
      cast: window.DESP_CAST || [],
      sample: window.DESP_SAMPLE,
    });
  }
})();
