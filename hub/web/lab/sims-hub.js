/** DESP lab — Sims iskeleti hub mock. sample.js gerekir. */
(function () {
  const SAMPLE = window.DESP_SAMPLE;
  const CAST = window.DESP_CAST || [];

  if (!SAMPLE) {
    document.getElementById("main").innerHTML =
      '<p class="empty">Örnek veri yok (sample.js).</p>';
    return;
  }

  const TABS = [
    ["ozet", "Özet"],
    ["sosyal", "Sosyal"],
    ["iliski", "İlişkiler"],
    ["gunluk", "Günlük"],
    ["para", "Para"],
    ["is", "İş"],
    ["dunya", "Dünya"],
  ];

  const NEED_ORDER = ["hunger", "energy", "hygiene", "fun", "social"];
  const NEED_HUMAN = {
    hunger: { lab: "Tokluk", good: "Tok", mid: "Biraz aç", bad: "Aç" },
    energy: { lab: "Enerji", good: "Dinç", mid: "Yorgun", bad: "Bitkin" },
    hygiene: { lab: "Temizlik", good: "Bakımlı", mid: "Orta", bad: "İhmal" },
    fun: { lab: "Eğlence", good: "Keyifli", mid: "Sıkılıyor", bad: "Sıkılmış" },
    social: { lab: "Sosyal", good: "Bağlı", mid: "Biraz yalnız", bad: "Yalnız" },
  };

  const WORLD_KIND = {
    haber: "Haber",
    piyasa: "Piyasa",
    takvim: "Takvim",
    hava: "Hava",
  };

  let selectedId = SAMPLE.id || "mira";
  let tab = "ozet";
  let sosMode = "akis"; // akis | yazi
  let dmPeer = null;

  function escapeHtml(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
    );
  }
  const esc = escapeHtml;

  function selectedCast() {
    return CAST.find((c) => c.id === selectedId) || CAST[0] || { id: "mira", name: SAMPLE.name, hue: 45, alive: true };
  }

  function isMiraData() {
    return selectedId === (SAMPLE.id || "mira");
  }

  function faceStyle(hue, dead) {
    const h = Number(hue) || 200;
    if (dead) {
      return `background:linear-gradient(145deg,hsl(${h} 8% 28%),hsl(${h} 6% 18%))`;
    }
    return `background:linear-gradient(145deg,hsl(${h} 55% 58%),hsl(${h} 40% 32%))`;
  }

  function tone(n) {
    const v = Number(n) || 0;
    if (v < 30) return "kotu";
    if (v < 50) return "warn";
    return "iyi";
  }

  function humanNeed(key, val) {
    const meta = NEED_HUMAN[key] || { lab: key, good: "İyi", mid: "Orta", bad: "Düşük" };
    const t = tone(val);
    const phrase = t === "iyi" ? meta.good : t === "warn" ? meta.mid : meta.bad;
    return { lab: meta.lab, phrase, t, pct: Math.max(0, Math.min(100, Number(val) || 0)) };
  }

  function plumbobClass() {
    const m = Number(SAMPLE.mood) || 50;
    const d = Number(SAMPLE.depression) || 0;
    if (d >= 50 || m < 30) return "bad";
    if (d >= 30 || m < 50) return "warn";
    return "";
  }

  function channelLab(ch) {
    if (ch === "telefon") return "Telefondan";
    if (ch === "bilgisayar") return "Bilgisayardan";
    return ch && ch !== "—" ? String(ch) : null;
  }

  function moneyFmt(n) {
    if (n == null || Number.isNaN(Number(n))) return "—";
    return Number(n).toLocaleString("tr-TR") + " ₺";
  }

  function strokeAttrs() {
    return 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
  }

  function needIcon(key) {
    const s = strokeAttrs();
    if (key === "hunger")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M4 10h16l-1.5 9H5.5L4 10z"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>`;
    if (key === "energy")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M13 3 6 14h6l-1 7 7-11h-6l1-7z"/></svg>`;
    if (key === "hygiene")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M7 11c0-4 2.5-7 5-7s5 3 5 7c0 4-5 9-5 9s-5-5-5-9z"/></svg>`;
    if (key === "fun")
      return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="8"/><path d="M8.5 14s1.5 2.5 3.5 2.5 3.5-2.5 3.5-2.5M9 10h.01M15 10h.01"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${s}><circle cx="9" cy="9" r="3"/><circle cx="16" cy="10" r="2.5"/><path d="M4 19c1-3 3-4.5 5.5-4.5S14 16 15 19"/></svg>`;
  }

  function moodletIcon(kind) {
    const s = strokeAttrs();
    if (kind === "fun")
      return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="8"/><path d="M8.5 14.5s1.2-1.5 3.5-1.5 3.5 1.5 3.5 1.5M9 10h.01M15 10h.01"/></svg>`;
    if (kind === "hunger")
      return `<svg viewBox="0 0 24 24" ${s}><path d="M4 10h16l-1.5 9H5.5L4 10z"/></svg>`;
    if (kind === "rent")
      return `<svg viewBox="0 0 24 24" ${s}><rect x="4" y="10" width="16" height="10" rx="1"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>`;
    if (kind === "mood")
      return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="8"/><path d="M9 10h.01M15 10h.01M8.5 15s1.5 2 3.5 2 3.5-2 3.5-2"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="8"/><path d="M12 8v5M12 16h.01"/></svg>`;
  }

  function guessMoodletKind(text) {
    const t = (text || "").toLowerCase();
    if (t.includes("eğlence") || t.includes("sıkıl")) return "fun";
    if (t.includes("aç") || t.includes("tokluk") || t.includes("yemek")) return "hunger";
    if (t.includes("kira")) return "rent";
    if (t.includes("sıkıntı") || t.includes("bunal")) return "mood";
    return "warn";
  }

  function eventIcon(text, kind) {
    const t = ((kind || "") + " " + (text || "")).toLowerCase();
    const s = strokeAttrs();
    if (t.includes("sosyal") || t.includes("yaz") || t.includes("mesaj") || t.includes("sohbet"))
      return `<svg viewBox="0 0 24 24" ${s}><path d="M5 6h14v10H9l-4 3V6z"/></svg>`;
    if (t.includes("yemek") || t.includes("kahve") || t.includes("öğle") || t.includes("yedi"))
      return `<svg viewBox="0 0 24 24" ${s}><path d="M4 10h16l-1.5 9H5.5L4 10z"/></svg>`;
    if (t.includes("uyku") || t.includes("uyandı") || t.includes("yattı"))
      return `<svg viewBox="0 0 24 24" ${s}><path d="M4 14a7 7 0 0 0 12.5 4A7 7 0 1 1 4 14z"/></svg>`;
    if (t.includes("is") || t.includes("iş") || t.includes("başlık") || t.includes("taslak") || t.includes("düzen"))
      return `<svg viewBox="0 0 24 24" ${s}><path d="M7 4h10v16H7z"/><path d="M10 8h4M10 12h4M10 16h2"/></svg>`;
    if (t.includes("eglence") || t.includes("eğlence") || t.includes("film") || t.includes("müzik"))
      return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="8"/><path d="M8.5 14s1.5 2.5 3.5 2.5 3.5-2.5 3.5-2.5M9 10h.01M15 10h.01"/></svg>`;
    if (t.includes("gezin") || t.includes("forum"))
      return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.8 3.8 5.8 3.8 9S14.5 18.2 12 21c-2.5-2.8-3.8-5.8-3.8-9S9.5 5.8 12 3z"/></svg>`;
    if (t.includes("alisveris") || t.includes("sipariş"))
      return `<svg viewBox="0 0 24 24" ${s}><path d="M6 7h12l-1 12H7L6 7z"/><path d="M9 7V5a3 3 0 0 1 6 0v2"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="3"/><path d="M12 5v2M12 17v2M5 12h2M17 12h2"/></svg>`;
  }

  function roomIcon() {
    return `<svg viewBox="0 0 24 24" ${strokeAttrs()}><path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1v-9.5z"/></svg>`;
  }
  function phoneIcon() {
    return `<svg viewBox="0 0 24 24" ${strokeAttrs()}><rect x="8" y="3" width="8" height="18" rx="2"/><path d="M11 17h2"/></svg>`;
  }
  function pcIcon() {
    return `<svg viewBox="0 0 24 24" ${strokeAttrs()}><rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/></svg>`;
  }

  /* —— cast —— */
  function renderCast() {
    const el = document.getElementById("cast");
    el.innerHTML = CAST.map((c) => {
      const on = c.id === selectedId;
      const dead = c.alive === false;
      return `<button type="button" class="cast-chip${on ? " on" : ""}${dead ? " dead" : ""}" role="option" aria-selected="${on}" data-cast="${esc(c.id)}">
        <span class="cast-ring"><span class="cast-face" style="${faceStyle(c.hue, dead)}"></span></span>
        <span class="nm">${esc(c.name)}</span>
      </button>`;
    }).join("");
  }

  /* —— portrait / stage / needs —— */
  function renderPortrait() {
    const cast = selectedCast();
    const dead = cast.alive === false;
    const name = cast.name || SAMPLE.name;
    const cash = isMiraData() && !dead ? moneyFmt(SAMPLE.money) : "—";
    const online = isMiraData() && !dead ? !!SAMPLE.deviceOnline : false;
    const pb = isMiraData() && !dead ? plumbobClass() : dead ? "bad" : "warn";

    document.getElementById("portrait").innerHTML = `
      <div class="plumbob-wrap">
        <div class="plumbob ${pb}" aria-hidden="true"></div>
        <div class="big-face" style="${faceStyle(cast.hue, dead)}" role="img" aria-label="${esc(name)}"></div>
      </div>
      <h2 class="p-name">${esc(name)}</h2>
      <div class="p-cash">${esc(cash)}</div>
      <div class="p-device">
        <span class="dot ${online ? "on" : "off"}" aria-hidden="true"></span>
        ${online ? "Cihaz açık" : dead ? "Anı" : "Cihaz kapalı"}
      </div>`;
  }

  function renderStage() {
    const cast = selectedCast();
    const el = document.getElementById("stage");

    if (cast.alive === false && cast.memorial) {
      const m = cast.memorial;
      el.innerHTML = `
        <p class="kicker">Anı</p>
        <h1 class="doing">${esc(cast.name)} · vefat etti</h1>
        <div class="chips">
          <span class="chip">${roomIcon()}${esc(m.room || "—")}</span>
          <span class="chip">${esc(m.date || "")}</span>
        </div>
        <div class="thought">${esc(m.text || "")}</div>`;
      return;
    }

    if (!isMiraData()) {
      el.innerHTML = `
        <p class="kicker">Şimdi</p>
        <h1 class="doing">${esc(cast.name)}</h1>
        <div class="lab-note">Bu lab’da örnek veri yalnız Mira.</div>`;
      return;
    }

    const thought = (SAMPLE.thoughts && SAMPLE.thoughts[0]) || null;
    const ch = channelLab(SAMPLE.channelNow);
    const chips = [];
    if (SAMPLE.room) chips.push(`<span class="chip">${roomIcon()}${esc(SAMPLE.room)}</span>`);
    if (ch) {
      const ic = SAMPLE.channelNow === "bilgisayar" ? pcIcon() : phoneIcon();
      chips.push(`<span class="chip">${ic}${esc(ch)}</span>`);
    }
    if (SAMPLE.pending) chips.push(`<span class="chip"><span class="badge">Bekliyor</span></span>`);

    const moodlets = (SAMPLE.alerts || []).map((a) => {
      const kind = guessMoodletKind(a.text);
      const level = a.level === "kotu" ? "kotu" : a.level === "iyi" ? "iyi" : "uyarı";
      return `<span class="moodlet" data-l="${level}"><span class="mi">${moodletIcon(kind)}</span>${esc(a.text)}</span>`;
    });

    el.innerHTML = `
      <p class="kicker">Şimdi</p>
      <h1 class="doing">${esc(SAMPLE.doing || "—")}</h1>
      <div class="chips">${chips.join("")}</div>
      ${
        thought
          ? `<div class="thought">${esc(thought.label)}${
              thought.daysLeft != null
                ? `<span class="hint">${esc(String(thought.daysLeft))} gün kaldı</span>`
                : ""
            }</div>`
          : ""
      }
      ${moodlets.length ? `<div class="moodlets" aria-label="Durumlar">${moodlets.join("")}</div>` : ""}`;
  }

  function renderNeeds() {
    const el = document.getElementById("needs");
    if (!isMiraData() || selectedCast().alive === false) {
      el.innerHTML = `<div class="empty">İhtiyaçlar bu lab’da yalnız Mira için dolu.</div>`;
      return;
    }
    const n = SAMPLE.needs || {};
    el.innerHTML = NEED_ORDER.map((k) => {
      const h = humanNeed(k, n[k]);
      const fillCls = h.t === "iyi" ? "" : h.t;
      return `<div class="need-row">
        <span class="need-ico" aria-hidden="true">${needIcon(k)}</span>
        <span class="need-lab">${esc(h.lab)}</span>
        <span class="need-track" role="meter" aria-valuenow="${h.pct}" aria-valuemin="0" aria-valuemax="100" aria-label="${esc(h.lab)}">
          <span class="need-fill ${fillCls}" style="width:${h.pct}%"></span>
        </span>
        <span class="need-phrase">${esc(h.phrase)}</span>
      </div>`;
    }).join("");
  }

  /* —— panels —— */
  function renderTabs() {
    document.getElementById("tabs").innerHTML = TABS.map(([id, lab]) => {
      const on = tab === id;
      return `<button type="button" role="tab" aria-selected="${on}" class="${on ? "on" : ""}" data-tab="${id}">${esc(lab)}</button>`;
    }).join("");
  }

  function panelOzet() {
    if (!isMiraData()) return labOnlyNote();
    const log = SAMPLE.lifeLog || [];
    if (!log.length) return `<p class="empty">Henüz olay yok.</p>`;
    return `<div class="tl" aria-label="Az önce">${log
      .map(
        (e) => `<div class="tl-item">
        <span class="tl-ico" aria-hidden="true">${eventIcon(e.text)}</span>
        <span class="tl-text">${esc(e.text)}</span>
        <span class="tl-time">${esc(e.t)}</span>
      </div>`
      )
      .join("")}</div>`;
  }

  function labOnlyNote() {
    return `<p class="lab-note">Bu lab’da örnek veri yalnız Mira.</p>`;
  }

  function panelSosyal() {
    if (!isMiraData()) return labOnlyNote();

    const sub = `<div class="subtabs" role="tablist" aria-label="Sosyal kip">
      <button type="button" class="${sosMode === "akis" ? "on" : ""}" data-sos="akis">Akış</button>
      <button type="button" class="${sosMode === "yazi" ? "on" : ""}" data-sos="yazi">Yazışma</button>
    </div>`;

    if (sosMode === "yazi") {
      if (dmPeer) return sub + renderThread(dmPeer);
      return sub + renderDmList();
    }

    const stories = SAMPLE.stories || [];
    const feed = SAMPLE.feed || [];
    const storyHtml = stories.length
      ? `<div class="stories" aria-label="Hikâyeler">${stories
          .map((s) => {
            const seen = s.seen ? " seen" : "";
            return `<div class="story${seen}">
              <div class="story-ring"><div class="story-face" style="${faceStyle(s.hue)}"></div></div>
              <div class="nm">${esc(s.who)}</div>
            </div>`;
          })
          .join("")}</div>`
      : "";

    const feedHtml = feed.length
      ? `<div class="feed">${feed
          .map((p) => {
            const likes = p.likes != null ? `${p.likes} beğeni` : "";
            const comments = p.comments != null ? ` · ${p.comments} yorum` : "";
            return `<article class="post">
              <div class="post-head">
                <span class="post-av" style="${faceStyle(p.hue)}"></span>
                <span class="post-who">${esc(p.who)}</span>
                <span class="post-ago">${esc(p.ago || "")}</span>
              </div>
              ${p.image_url ? `<img class="post-img" src="${esc(p.image_url)}" alt="" loading="lazy">` : ""}
              <div class="post-cap">${esc(p.caption || "")}</div>
              <div class="post-meta">${esc(likes + comments)}</div>
            </article>`;
          })
          .join("")}</div>`
      : `<p class="empty">Akış boş.</p>`;

    return sub + storyHtml + feedHtml;
  }

  function renderDmList() {
    const dms = SAMPLE.dms || [];
    if (!dms.length) return `<p class="empty">Yazışma yok.</p>`;
    return `<div class="list dm-list">${dms
      .map((d) => {
        const last = (d.thread && d.thread[d.thread.length - 1]) || null;
        const preview = last ? last.text : "";
        const ch = channelLab(d.channel) || "";
        return `<button type="button" class="row${d.unread ? " unread" : ""}" data-peer="${esc(d.peer)}">
          <span class="av" style="${faceStyle(hueFor(d.peer))}"></span>
          <span class="body">
            <div class="title">${esc(d.peer)}${d.unread ? ' <span class="badge">yeni</span>' : ""}</div>
            <div class="sub">${esc(preview)}</div>
          </span>
          <span class="side">${esc(d.when || "")}<br>${esc(ch)}</span>
        </button>`;
      })
      .join("")}</div>`;
  }

  function renderThread(peer) {
    const d = (SAMPLE.dms || []).find((x) => x.peer === peer);
    if (!d) return `<p class="empty">Konuşma bulunamadı.</p>`;
    const ch = channelLab(d.channel);
    const bubbles = (d.thread || [])
      .map((m) => {
        const me = m.who === SAMPLE.name;
        return `<div class="bubble-row${me ? " me" : ""}">
          <div class="bubble">${esc(m.text)}<span class="t">${esc(m.t || "")}</span></div>
        </div>`;
      })
      .join("");
    return `<button type="button" class="thread-back" data-back-dm>← Yazışmalar</button>
      <div class="row" style="margin-bottom:0.65rem">
        <span class="av" style="${faceStyle(hueFor(peer))}"></span>
        <span class="body">
          <div class="title">${esc(peer)}</div>
          <div class="sub">${esc(ch || "")}</div>
        </span>
      </div>
      <div class="thread">${bubbles}</div>`;
  }

  function hueFor(name) {
    const c = CAST.find((x) => x.name === name);
    if (c) return c.hue;
    const s = (SAMPLE.stories || []).find((x) => x.who === name);
    if (s) return s.hue;
    let h = 0;
    for (let i = 0; i < (name || "").length; i++) h = (h + name.charCodeAt(i) * 17) % 360;
    return h;
  }

  function panelIliski() {
    if (!isMiraData()) return labOnlyNote();
    const bonds = SAMPLE.bonds || [];
    if (!bonds.length) return `<p class="empty">İlişki yok.</p>`;
    return `<div class="list">${bonds
      .map((b) => {
        const title = b.title || b.stage || "";
        const note = b.note || (b.topics && b.topics[0]) || "";
        return `<div class="row">
          <span class="av" style="${faceStyle(hueFor(b.peer))}"></span>
          <span class="body">
            <div class="title">${esc(b.peer)}${b.conflict ? ' <span class="badge conflict">gerilim</span>' : ""}</div>
            <div class="sub">${esc(title)}${note ? " · " + esc(note) : ""}</div>
            <div class="bond-bar" aria-hidden="true"><div class="bond-fill" style="width:${Math.max(0, Math.min(100, Number(b.bond) || 0))}%"></div></div>
          </span>
          <span class="side">${esc(String(b.bond ?? "—"))}</span>
        </div>`;
      })
      .join("")}</div>`;
  }

  function panelGunluk() {
    if (!isMiraData()) return labOnlyNote();
    const journal = SAMPLE.journal || [];
    if (!journal.length) return `<p class="empty">Günlük boş.</p>`;
    let lastDay = null;
    const parts = [];
    journal.forEach((e) => {
      if (e.day !== lastDay) {
        lastDay = e.day;
        parts.push(`<div class="day-head">${esc(e.day)}</div>`);
      }
      const place = e.place ? ` · ${e.place}` : "";
      const ch = e.channel ? ` · ${channelLab(e.channel) || e.channel}` : "";
      parts.push(`<div class="tl-item" style="margin-bottom:0.4rem">
        <span class="tl-ico" aria-hidden="true">${eventIcon(e.title, e.kind)}</span>
        <span class="tl-text"><strong>${esc(e.title)}</strong><br><span style="color:var(--muted);font-size:0.78rem">${esc(e.detail || "")}${esc(place)}${esc(ch)}</span></span>
        <span class="tl-time">${esc(e.t)}</span>
      </div>`);
    });
    return `<div class="tl">${parts.join("")}</div>`;
  }

  function panelPara() {
    if (!isMiraData()) return labOnlyNote();
    const eco = SAMPLE.economy || [];
    const head = `<div class="money-head" style="margin-bottom:0.65rem">
      <div class="big">${esc(moneyFmt(SAMPLE.money))}</div>
      <p>Kira ${esc(moneyFmt(SAMPLE.rentAmount))} · ${esc(String(SAMPLE.rentDue))} gün içinde</p>
      <p>Birikim hedefi: ${esc((SAMPLE.savingsGoal && SAMPLE.savingsGoal.label) || "—")} · %${esc(String((SAMPLE.savingsGoal && SAMPLE.savingsGoal.progress) || 0))}</p>
    </div>`;
    if (!eco.length) return head + `<p class="empty">Hareket yok.</p>`;
    let lastDay = null;
    const rows = [];
    eco.forEach((e) => {
      if (e.day !== lastDay) {
        lastDay = e.day;
        rows.push(`<div class="day-head">${esc(e.day)}</div>`);
      }
      const amt = Number(e.amount) || 0;
      const cls = amt >= 0 ? "amt-pos" : "amt-neg";
      const sign = amt > 0 ? "+" : "";
      rows.push(`<div class="row">
        <span class="body">
          <div class="title">${esc(e.title)}</div>
          <div class="sub">${esc(e.time || "")}${e.kind ? " · " + esc(e.kind) : ""}</div>
        </span>
        <span class="side ${cls}">${sign}${esc(moneyFmt(amt))}</span>
      </div>`);
    });
    return head + `<div class="list">${rows.join("")}</div>`;
  }

  function panelIs() {
    if (!isMiraData()) return labOnlyNote();
    const c = SAMPLE.career;
    if (!c) return `<p class="empty">İş bilgisi yok.</p>`;
    const xp = Number(c.xp) || 0;
    const next = Number(c.next) || 1;
    const pct = Math.max(0, Math.min(100, Math.round((xp / next) * 100)));
    const goal = SAMPLE.lifeGoal;
    return `<div class="job-card">
      <h3>${esc(c.roleTitle || c.title || "—")}</h3>
      <p>${esc(c.employer || "")} · seviye ${esc(String(c.level ?? "—"))}</p>
      <p>${esc(c.description || "")}</p>
      <p>Vardiya: ${esc(c.shift || "—")} · alan: ${esc(c.field || "—")}</p>
      <div class="prog" aria-label="İlerleme"><i style="width:${pct}%"></i></div>
      <p style="margin-top:0.35rem">İlerleme ${esc(String(xp))} / ${esc(String(next))}</p>
    </div>
    ${
      goal
        ? `<div class="job-card" style="margin-top:0.55rem">
      <h3>Yaşam amacı</h3>
      <p>${esc(goal.label)}</p>
      <div class="prog"><i style="width:${Math.max(0, Math.min(100, Number(goal.progress) || 0))}%"></i></div>
    </div>`
        : ""
    }`;
  }

  function panelDunya() {
    // Ortak dünya — Mira seçili olmasa da sample world gösterilebilir; lab notu ile
    const world = SAMPLE.world || [];
    const cal = SAMPLE.calendar || {};
    const market = SAMPLE.market || {};
    const note = !isMiraData()
      ? `<p class="lab-note" style="margin-bottom:0.65rem">Kişisel veri yok; ortak dünya Mira örneklerinden.</p>`
      : "";
    const meta = `<div class="world-item">
      <div class="kind">Ortam</div>
      <div class="txt">${esc(cal.season || "—")}${cal.weekend ? " · hafta sonu" : ""}${cal.holiday ? " · " + esc(cal.holiday) : ""}</div>
    </div>
    <div class="world-item">
      <div class="kind">Piyasa</div>
      <div class="txt">${esc(market.regime || "—")} · enflasyon: ${esc(market.inflation || "—")}</div>
    </div>`;
    const items = world
      .map(
        (w) => `<div class="world-item">
        <div class="kind">${esc(WORLD_KIND[w.kind] || w.kind || "Not")}</div>
        <div class="txt">${esc(w.text)}</div>
      </div>`
      )
      .join("");
    const orders = isMiraData() && (SAMPLE.orders || []).length
      ? `<div class="day-head">Siparişler</div>` +
        (SAMPLE.orders || [])
          .map((o) => {
            const st = o.status === "pending" ? "Bekliyor" : o.status;
            return `<div class="row">
              <span class="body">
                <div class="title">${esc(o.item)}</div>
                <div class="sub">${esc(o.place || "")} · ${esc(o.when || "")}</div>
              </span>
              <span class="side"><span class="badge">${esc(st)}</span></span>
            </div>`;
          })
          .join("")
      : "";
    return note + meta + items + (orders ? `<div class="list" style="margin-top:0.55rem">${orders}</div>` : "");
  }

  function renderPanel() {
    const el = document.getElementById("panel");
    let html = "";
    if (tab === "ozet") html = panelOzet();
    else if (tab === "sosyal") html = panelSosyal();
    else if (tab === "iliski") html = panelIliski();
    else if (tab === "gunluk") html = panelGunluk();
    else if (tab === "para") html = panelPara();
    else if (tab === "is") html = panelIs();
    else if (tab === "dunya") html = panelDunya();
    else html = `<p class="empty">Sekme yok.</p>`;
    el.innerHTML = html;
  }

  function renderClock() {
    const el = document.getElementById("clock");
    if (!el) return;
    el.textContent = [SAMPLE.day, SAMPLE.gameClock].filter(Boolean).join(" · ");
  }

  function render() {
    renderClock();
    renderCast();
    renderPortrait();
    renderStage();
    renderNeeds();
    renderTabs();
    renderPanel();
  }

  document.getElementById("cast").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-cast]");
    if (!btn) return;
    selectedId = btn.getAttribute("data-cast");
    dmPeer = null;
    sosMode = "akis";
    render();
  });

  document.getElementById("tabs").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tab]");
    if (!btn) return;
    tab = btn.getAttribute("data-tab");
    if (tab !== "sosyal") {
      dmPeer = null;
      sosMode = "akis";
    }
    renderTabs();
    renderPanel();
  });

  document.getElementById("panel").addEventListener("click", (e) => {
    const sos = e.target.closest("[data-sos]");
    if (sos) {
      sosMode = sos.getAttribute("data-sos");
      dmPeer = null;
      renderPanel();
      return;
    }
    const back = e.target.closest("[data-back-dm]");
    if (back) {
      dmPeer = null;
      renderPanel();
      return;
    }
    const peer = e.target.closest("[data-peer]");
    if (peer) {
      dmPeer = peer.getAttribute("data-peer");
      renderPanel();
    }
  });

  render();
})();
