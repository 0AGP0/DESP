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
    yansima: "Yansımalar",
    hafta: "Haftalık özetler",
    yil: "Yıllık bölümler",
    donum: "Dönüm noktaları",
  };
  const MEM_ORDER = ["yansima", "hafta", "yil", "donum"];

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

  const esc = (v) =>
    String(v == null ? "" : v).replace(/[&<>"']/g, (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
    );

  function hueOf(idOrName) {
    const c = CAST.find((x) => x.id === idOrName || x.name === idOrName);
    if (c && c.hue != null) return c.hue;
    const api = window.DESP_API;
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
      return `<span class="need-trend flat" title="Son ${esc(trend.windowMin || "")} dk">→</span>`;
    const up = d > 0;
    return `<span class="need-trend ${up ? "up" : "down"}" title="Son ${esc(
      trend.windowMin || ""
    )} dk">${up ? "▲" : "▼"} ${Math.abs(d)}</span>`;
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
        <div class="need-bar"><i style="width:${pct}%"></i></div>
        <div class="need-tile-foot">
          <span class="need-phrase">${esc(phrase)}</span>
        </div>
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
        <div class="need-bar"><i style="width:${pct}%"></i></div>
        <div class="need-tile-foot">
          <span class="need-phrase">${esc(phrase)}</span>
        </div>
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
    const n = maxN != null ? maxN : 4;
    const chips = (S.descriptors || [])
      .map((d) => String(d == null ? "" : d).trim())
      .filter(Boolean)
      .slice(0, n);
    if (!chips.length) return "";
    return `<div class="id-chips">${chips
      .map((d) => `<span class="id-chip">${esc(d)}</span>`)
      .join("")}</div>`;
  }

  function identityParagraphsHtml() {
    const paras = Array.isArray(S.identityParagraphs) ? S.identityParagraphs : [];
    const lines = paras.map((p) => String(p || "").trim()).filter(Boolean);
    if (!lines.length) {
      const punch = punchLineOf();
      return punch ? `<p class="id-para">${esc(punch)}</p>` : "";
    }
    return lines.map((p) => `<p class="id-para">${esc(p)}</p>`).join("");
  }

  function identitySpectrumHtml() {
    const rows = Array.isArray(S.identitySpectrum) ? S.identitySpectrum : [];
    if (!rows.length) return "";
    return `<div class="id-spectrum" aria-label="Kişilik kutupları">${rows
      .map((r) => {
        const pct = Math.round(Math.max(0, Math.min(1, Number(r.v) || 0.5)) * 100);
        const strong = r.strong ? " strong" : "";
        return `<div class="id-spec-row${strong}" title="${esc(r.phrase || "")}">
          <span class="id-spec-lab">${esc(r.label || "")}</span>
          <div class="id-spec-track">
            <span class="id-spec-low">${esc(r.low || "")}</span>
            <i class="id-spec-mark" style="left:${pct}%"></i>
            <span class="id-spec-high">${esc(r.high || "")}</span>
          </div>
        </div>`;
      })
      .join("")}</div>`;
  }

  function identityPassionsHtml() {
    const p = (S.passions || []).map((x) => String(x || "").trim()).filter(Boolean);
    if (!p.length) return "";
    return `<p class="id-passions"><span class="lab">Sevdikleri</span> ${esc(p.join(" · "))}</p>`;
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
      <div class="status-sum-metric"><span>Verim</span><strong>${esc(pct)}</strong></div>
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
        ${punch ? `<p class="status-punch">${esc(punch)}</p>` : ""}
        ${identityChipsHtml(3)}
      </div>
      <div class="desk-panel-head needs-head">
        <h2>İhtiyaçlar</h2>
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

  function journalMatch(kind, filter) {
    if (filter === "tumu") return true;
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
    const filtered = raw.filter((e) => journalMatch(e.kind, gunlukFilter));
    const counts = {};
    JOURNAL_FILTERS.forEach(([k]) => {
      counts[k] =
        k === "tumu" ? raw.length : raw.filter((e) => journalMatch(e.kind, k)).length;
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
                const isGez = e.kind === "gezinme" || lines.length > 2 || chat.length > 0;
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

  function pageDaha() {
    if (moreSub) return pageMoreSub(moreSub);
    const items = MORE.map(
      ([id, t, h]) => `<li>
        <button type="button" data-more="${id}">
          <span><div class="t">${esc(t)}</div><div class="h">${esc(h)}</div></span>
          <span class="chev" aria-hidden="true">›</span>
        </button>
      </li>`
    ).join("");
    return `
      <h2>Hayatının diğer yanları</h2>
      <ul class="more-list">${items}</ul>`;
  }

  function pageMoreSub(id) {
    const meta = MORE.find((x) => x[0] === id);
    const title = meta ? meta[1] : id;
    const back = `<button type="button" class="back" data-more-back>← Daha fazla</button>
      <h2 style="margin-top:0">${esc(title)}</h2>`;

    if (id === "kimlik") {
      const ageLine =
        S.age != null
          ? `${esc(S.age)} yaş${S.lifeStage ? " · " + esc(S.lifeStage) : ""}`
          : S.lifeStage
            ? esc(S.lifeStage)
            : "";
      const job =
        S.career && (S.career.roleTitle || S.career.title)
          ? [S.career.roleTitle || S.career.title, S.career.employer].filter(Boolean).join(" · ")
          : "";
      const spectrum = identitySpectrumHtml();
      return `${back}
        <div class="card id-hero">
          <div class="lab">Kimlik</div>
          <div class="id-name">${esc(S.name)}</div>
          ${ageLine ? `<div class="id-meta">${ageLine}</div>` : ""}
          ${job ? `<div class="id-meta">${esc(job)}</div>` : ""}
          <div class="id-paras">${identityParagraphsHtml() || '<p class="empty">Bekliyor</p>'}</div>
          ${identityChipsHtml(6)}
          ${identityPassionsHtml()}
        </div>
        ${
          spectrum
            ? `<div class="card">
          <div class="lab">Kişilik kutupları</div>
          ${spectrum}
        </div>`
            : ""
        }
        ${
          S.lifeGoal
            ? `<div class="card"><div class="lab">Hayatta peşinde olduğu</div>
                <div style="font-weight:600">${esc(S.lifeGoal.label)}</div>
                ${S.lifeGoal.why ? `<p class="id-why">${esc(S.lifeGoal.why)}</p>` : ""}
                <div class="bar"><i style="width:${esc(S.lifeGoal.progress)}%"></i></div></div>`
            : ""
        }`;
    }

    if (id === "para") {
      const rows = (S.economy || [])
        .slice(0, 10)
        .map((e) => {
          const neg = Number(e.amount) < 0;
          const when = [e.day, e.time].filter(Boolean).join(" · ");
          return `<div class="row"><span>${esc(when)} · ${esc(e.title)}</span>
            <span class="${neg ? "neg" : "pos"}">${neg ? "" : "+"}${esc(e.amount)} ₺</span></div>`;
        })
        .join("");
      const orders = (S.orders || [])
        .map((o) => {
          const st = ORDER_ST[o.status] || o.status || "Yolda";
          const sub = [o.when, o.place && o.place !== "—" ? o.place : null]
            .filter(Boolean)
            .join(" · ");
          return `<div class="order-row">
            <div><strong>${esc(o.item)}</strong>${sub ? `<div class="inv-sub">${esc(sub)}</div>` : ""}</div>
            <span class="order-st">${esc(st)}</span>
          </div>`;
        })
        .join("");
      const owned = (S.inventory || []).filter(
        (it) =>
          it.status !== "satıldı" &&
          it.status !== "satildi" &&
          it.kind !== "food" &&
          !String(it.id || "").startsWith("food-")
      );
      const sold = (S.inventory || []).filter(
        (it) => it.status === "satıldı" || it.status === "satildi"
      );
      const invRows = owned
        .map((it) => {
          const st = ORDER_ST[it.status] || "";
          const sub = [it.place, it.since, st].filter(Boolean).join(" · ");
          return `<div class="inv-row"><strong>${esc(it.item)}</strong>${
            sub ? `<div class="inv-sub">${esc(sub)}</div>` : ""
          }</div>`;
        })
        .join("");
      const soldRows = sold
        .map(
          (it) =>
            `<div class="inv-row sold"><strong>${esc(it.item)}</strong><div class="inv-sub">Satıldı${it.since ? " · " + esc(it.since) : ""}</div></div>`
        )
        .join("");
      const extras = [];
      if (Number(S.debt) > 0)
        extras.push(`<div class="mini-stat"><span>Borç</span><b class="neg">${esc(money(S.debt))}</b></div>`);
      if (Number(S.invested) > 0)
        extras.push(`<div class="mini-stat"><span>Yatırım</span><b>${esc(money(S.invested))}</b></div>`);
      const g = S.gambling || {};
      if (Number(g.sessions) > 0 || Number(g.net) !== 0)
        extras.push(
          `<div class="mini-stat"><span>Kumar</span><b class="${Number(g.net) < 0 ? "neg" : "pos"}">${Number(g.net) > 0 ? "+" : ""}${esc(g.net)} ₺ · ${esc(g.sessions || 0)} el</b></div>`
        );
      const pet = S.pet
        ? `<div class="card"><div class="lab">Evcil</div>
            <div style="font-weight:700;font-size:1.05rem">${esc(S.pet.name)}</div>
            <div style="margin-top:0.3rem;color:var(--mute);font-size:0.88rem">${esc(
              [S.pet.species, S.pet.stage, S.pet.mood].filter(Boolean).join(" · ")
            )}</div>
            ${
              S.pet.care != null
                ? `<div class="bar" style="margin-top:0.55rem"><i style="width:${esc(
                    Math.max(0, Math.min(100, Number(S.pet.care) || 0))
                  )}%"></i></div>`
                : ""
            }
          </div>`
        : "";
      const past =
        !S.pet && (S.pastPets || []).length
          ? `<div class="card"><div class="lab">Geçmiş evcil</div>${(S.pastPets || [])
              .slice(0, 3)
              .map(
                (p) =>
                  `<div class="inv-row sold"><strong>${esc(p.name)}</strong><div class="inv-sub">${esc(
                    [p.species, p.deathDay || p.cause].filter(Boolean).join(" · ")
                  )}</div></div>`
              )
              .join("")}</div>`
          : "";
      return `${back}
        <div class="card"><div class="lab">Cebindeki para</div><div class="money">${esc(money(S.money))}</div>
          <div style="margin-top:0.5rem;font-size:0.88rem;color:var(--mute)">Kira ${esc(money(S.rentAmount))} · ${esc(S.rentDue)} gün içinde ödenecek</div>
        </div>
        ${extras.length ? `<div class="mini-stats">${extras.join("")}</div>` : ""}
        ${S.savingsGoal ? `<div class="card"><div class="lab">Biriktirdiği · ${esc(S.savingsGoal.label)}</div>
          <div class="bar"><i style="width:${esc(S.savingsGoal.progress)}%"></i></div>
          <div style="margin-top:0.4rem;font-size:0.85rem;color:var(--mute)">Hedef ${esc(money(S.savingsGoal.target))}</div></div>` : ""}
        <div class="card"><div class="lab">Siparişleri</div>${orders || '<div class="inv-sub">Yolda sipariş yok</div>'}</div>
        ${(() => {
          const kitchen = (S.foodStock || []).filter((e) => e && Number(e.portions) > 0);
          if (!kitchen.length) return "";
          const rows = kitchen
            .map((e) => {
              const n = Number(e.portions) || 0;
              return `<div class="inv-row"><strong>${esc(e.item || "Yemek")}</strong><div class="inv-sub">${esc(
                n === 1 ? "1 porsiyon" : n + " porsiyon"
              )}</div></div>`;
            })
            .join("");
          return `<div class="card"><div class="lab">Mutfakta</div>${rows}</div>`;
        })()}
        <div class="card"><div class="lab">Eşyaları</div>${invRows || '<div class="inv-sub">Evde eşya yok</div>'}
            ${
              sold.length
                ? `<button type="button" class="tl-more" data-sold-toggle">${soldOpen ? "Satılanları gizle" : `Satılanlar (${sold.length})`}</button>
                   ${soldOpen ? soldRows : ""}`
                : ""
            }</div>
        ${pet}${past}
        <h2>Son harcamalar ve gelirler</h2>${rows || '<p class="empty">Henüz hareket yok</p>'}`;
    }

    if (id === "is") {
      const c = S.career || {};
      const pct = Math.round(((Number(c.xp) || 0) / (Number(c.next) || 1)) * 100);
      const shiftLab =
        c.shift === "gunduz" || c.shift === "gündüz"
          ? "gündüz vardiyası"
          : c.shift
            ? `${c.shift} vardiyası`
            : "";
      const tiers = Array.isArray(c.tiers) ? c.tiers : [];
      const nextTitle = c.level != null && tiers[c.level] ? tiers[c.level] : "";
      const tierLine = tiers.length
        ? `<div style="margin-top:0.55rem;color:var(--mute);font-size:0.85rem">${tiers
            .map((tn, idx) => (idx + 1 === Number(c.level) ? `<strong>${esc(tn)}</strong>` : esc(tn)))
            .join(" · ")}</div>`
        : "";
      const lw = c.lastWork;
      const workLine = lw
        ? `<div class="card"><div class="lab">Son iş günü</div>
            <div>${esc(lw.hours)} saat · verim yüzde ${esc(lw.perf)}</div>
            <div style="margin-top:0.3rem;color:var(--mute)">${esc(money(lw.pay))} kazandı</div>
          </div>`
        : "";
      if (c.status === "unemployed" || c.status === "retired") {
        return `${back}
          <div class="card"><div class="lab">Mesleği</div>
            <div style="font-weight:700;font-size:1.2rem">${esc(c.title || "İşsiz")}</div>
            <div style="margin-top:0.35rem;color:var(--mute)">${esc(c.former ? "Önceki: " + c.former : "")}</div>
          </div>
          ${S.lifeGoal ? `<div class="card"><div class="lab">Hayatta peşinde olduğu</div><div style="font-weight:600">${esc(S.lifeGoal.label)}</div>
            <div class="bar"><i style="width:${esc(S.lifeGoal.progress)}%"></i></div></div>` : ""}`;
      }
      return `${back}
        <div class="card"><div class="lab">İşi</div>
          <div style="font-weight:700;font-size:1.2rem;letter-spacing:-0.02em">${esc(c.roleTitle || c.title || "Henüz belli değil")}</div>
          <div style="margin-top:0.35rem;color:var(--mute)">${esc([c.title && c.title !== c.roleTitle ? c.title : "", c.employer, shiftLab].filter(Boolean).join(" · "))}</div>
          ${c.description ? `<p style="margin:0.65rem 0 0;color:var(--mute)">${esc(c.description)}</p>` : ""}
          ${c.fitReason ? `<p style="margin:0.45rem 0 0;color:var(--mute)">${esc(c.fitReason)}</p>` : ""}
          ${tierLine}
        </div>
        <div class="card"><div class="lab">Deneyim</div>
          <div class="bar"><i style="width:${Math.max(0, Math.min(100, pct))}%"></i></div>
          <div style="margin-top:0.4rem;font-size:0.85rem;color:var(--mute)">${esc(c.xp || 0)} / ${esc(c.next || 0)}${nextTitle ? " · sonraki unvan: " + esc(nextTitle) : ""}</div>
        </div>
        ${workLine}
        ${S.lifeGoal ? `<div class="card"><div class="lab">Hayatta peşinde olduğu</div><div style="font-weight:600">${esc(S.lifeGoal.label)}</div>
          <div class="bar"><i style="width:${esc(S.lifeGoal.progress)}%"></i></div></div>` : ""}`;
    }

    if (id === "yakin") {
      const bonds = (S.bonds || [])
        .map((b) => {
          const n = Math.round((Number(b.bond) || 0) / 20);
          const hearts = Array.from({ length: 5 }, (_, i) =>
            `<span class="heart ${i < n ? "on" : ""}">♥</span>`
          ).join("");
          const topics = (b.topics || []).filter(Boolean);
          return `<div class="bond">
            <div class="bond-top"><span>${esc(b.peer)}</span><span class="bond-stage">${esc(b.title || b.stage || "")}</span></div>
            <div class="hearts" aria-label="Yakınlık">${hearts}</div>
            ${b.conflict && b.note ? `<div style="margin-top:0.35rem;font-size:0.85rem;color:var(--warn)">Gerginlik: ${esc(b.note)}</div>` : ""}
            ${topics.length ? `<div class="bond-topics">Açık konular: ${esc(topics.join(" · "))}</div>` : ""}
          </div>`;
        })
        .join("");
      return `${back}
        ${bonds || '<p class="empty">Henüz kayıtlı yakın yok</p>'}`;
    }

    if (id === "anilar") {
      const mems = S.memories || [];
      const by = {};
      mems.forEach((m) => {
        const k =
          m.kind === "milestone"
            ? "donum"
            : m.kind === "weekly"
              ? "hafta"
              : m.kind === "reflection"
                ? "yansima"
                : m.kind === "yearly"
                  ? "yil"
                  : null;
        if (!k) return;
        if (!by[k]) by[k] = [];
        by[k].push(m);
      });
      const blocks = MEM_ORDER.filter((k) => by[k] && by[k].length)
        .map((k) => {
          const items = by[k]
            .map((m) => {
              const title = m.title
                ? `<div class="mem-title">${esc(m.title)}</div>`
                : "";
              return `<div class="mem-item" data-kind="${esc(m.kind || "")}">
                <span class="mem-when">${esc(m.day || "")}</span>
                ${title}
                <p class="mem-text">${esc(m.text || "")}</p>
              </div>`;
            })
            .join("");
          return `<div class="mem-block" data-layer="${esc(k)}"><h3>${esc(MEM_LAYER[k])}</h3>${items}</div>`;
        })
        .join("");
      return `${back}
        <p class="memo-intro">Yaşananların damıtılmış hâli. Gün içi döküm için Bugün sekmesine bak.</p>
        ${blocks || '<p class="empty">Henüz damıtılmış anı yok — haftalar geçtikçe birikir.</p>'}`;
    }

    if (id === "dunya") {
      const cal = S.calendar || {};
      const mkt = S.market || {};
      const weather = (S.world || []).find((w) => w.kind === "hava");
      const marketLine = [mkt.regime, mkt.inflation].filter(Boolean).join(" · ");
      const atmo = [
        cal.season ? `Mevsim: ${cal.season}` : null,
        weather && weather.text ? weather.text : null,
        cal.weekend ? "Hafta sonu" : null,
        cal.holiday || null,
        marketLine ? `Piyasa: ${marketLine}` : null,
      ]
        .filter(Boolean)
        .join(" · ");

      const slotHtml = (label, slot, emptyLab) => {
        if (!slot) {
          return `<div class="card world-slot is-empty"><div class="lab">${esc(label)}</div><p class="empty">${esc(emptyLab)}</p></div>`;
        }
        if (slot.pending) {
          return `<div class="card world-slot is-pending"><div class="lab">${esc(label)}</div><p class="empty">Bekliyor</p></div>`;
        }
        const chips = (slot.chips || [])
          .map((c) => `<span class="world-pip">${esc(c)}</span>`)
          .join("");
        return `<div class="card world-slot">
          <div class="lab">${esc(label)}</div>
          <h3 class="world-slot-title">${esc(slot.headline || "")}</h3>
          <p class="world-slot-body">${esc(slot.body || "")}</p>
          ${chips ? `<div class="world-chips">${chips}</div>` : ""}
        </div>`;
      };

      const recent = S.recentNews || [];
      const recentHtml = recent.length
        ? recent
            .map(
              (w) =>
                `<div class="world-item">
                  <div class="world-kind">${esc(w.kind === "haftalik" ? "Haftalık" : "Haber")}</div>
                  ${esc(w.text || "")}
                </div>`
            )
            .join("")
        : '<p class="empty">Henüz arşiv yok</p>';

      return `${back}
        <div class="card"><div class="lab">Bugünün ortamı</div>${esc(atmo || "Henüz bilgi yok")}</div>
        ${slotHtml("Bu haftanın olayı", S.weeklyEvent, "Haftalık olay henüz yok")}
        ${slotHtml("Bugünün gazetesi", S.dailyBulletin, "Bekliyor")}
        <div class="card world-archive">
          <div class="lab">Son günler</div>
          ${recentHtml}
        </div>`;
    }

    return `${back}<p class="empty">Bu bölüm henüz hazır değil.</p>`;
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
    const dm = e.target.closest("[data-dm]");
    if (dm) {
      dmPeer = dm.getAttribute("data-dm");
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
