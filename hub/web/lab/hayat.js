/** DESP lab — hayat takibi mock (4 yüzey). sample.js gerekir. */
(function () {
  const S = window.DESP_SAMPLE;
  if (!S) {
    document.getElementById("main").innerHTML =
      '<p class="empty">Örnek veri yok (sample.js).</p>';
    return;
  }

  const NAV = [
    ["bugun", "Bugün", iconHome],
    ["sosyal", "Sosyal", iconSocial],
    ["hayat", "Hayat", iconLife],
    ["dunya", "Dünya", iconWorld],
  ];

  const HAYAT_SUB = [
    ["gunluk", "Günlük", "Yaşananlar, gün gün"],
    ["para", "Para", "Nakit, kira, hareketler"],
    ["is", "İş", "Meslek ve ilerleme"],
    ["iliski", "İlişkiler", "Bağlar ve yakınlar"],
    ["anilar", "Anılar", "Zamanla birikenler"],
  ];

  const NEED_ORDER = ["hunger", "energy", "hygiene", "fun", "social"];
  const NEED_HUMAN = {
    hunger: { lab: "Tokluk", good: "Tok", mid: "Biraz aç", bad: "Aç" },
    energy: { lab: "Enerji", good: "Dinç", mid: "Yorgun", bad: "Bitkin" },
    hygiene: { lab: "Temizlik", good: "Bakımlı", mid: "Orta", bad: "İhmal" },
    fun: { lab: "Eğlence", good: "Keyifli", mid: "Sıkılıyor", bad: "Sıkılmış" },
    social: { lab: "Sosyal", good: "Bağlı", mid: "Biraz yalnız", bad: "Yalnız" },
  };

  let view = "bugun";
  let hayatSub = null;
  let sosTab = "akis";
  let dmPeer = null;

  const esc = (v) =>
    String(v == null ? "" : v).replace(/[&<>"']/g, (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
    );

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

  function allNeeds() {
    const n = S.needs || {};
    return NEED_ORDER.map((k) => ({ k, v: Number(n[k]) || 0, ...humanNeed(k, vOf(n, k)) }));
  }
  function vOf(obj, k) {
    return Number(obj[k]) || 0;
  }

  function channelLab(ch) {
    if (ch === "telefon") return "Telefondan";
    if (ch === "bilgisayar") return "Bilgisayardan";
    return null;
  }

  function moodColor() {
    const m = Number(S.mood) || 50;
    const d = Number(S.depression) || 0;
    if (d >= 50 || m < 30) return "var(--bad)";
    if (d >= 30 || m < 50) return "var(--warn)";
    if (m >= 70) return "var(--good)";
    return "#7dd3fc";
  }

  function needIcon(key) {
    const stroke = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"';
    if (key === "hunger")
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M4 10h16l-1.5 9H5.5L4 10z"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>`;
    if (key === "energy")
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M13 3 6 14h6l-1 7 7-11h-6l1-7z"/></svg>`;
    if (key === "hygiene")
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M7 11c0-4 2.5-7 5-7s5 3 5 7c0 4-5 9-5 9s-5-5-5-9z"/></svg>`;
    if (key === "fun")
      return `<svg viewBox="0 0 24 24" ${stroke}><circle cx="12" cy="12" r="8"/><path d="M8.5 14s1.5 2.5 3.5 2.5 3.5-2.5 3.5-2.5M9 10h.01M15 10h.01"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${stroke}><circle cx="9" cy="9" r="3"/><circle cx="16" cy="10" r="2.5"/><path d="M4 19c1-3 3-4.5 5.5-4.5S14 16 15 19"/></svg>`;
  }

  function moodletIcon(kind) {
    const stroke = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"';
    if (kind === "fun")
      return `<svg viewBox="0 0 24 24" ${stroke}><circle cx="12" cy="12" r="8"/><path d="M8.5 14.5s1.2-1.5 3.5-1.5 3.5 1.5 3.5 1.5M9 10h.01M15 10h.01"/></svg>`;
    if (kind === "hunger")
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M4 10h16l-1.5 9H5.5L4 10z"/></svg>`;
    if (kind === "rent")
      return `<svg viewBox="0 0 24 24" ${stroke}><rect x="4" y="10" width="16" height="10" rx="1"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>`;
    if (kind === "mood")
      return `<svg viewBox="0 0 24 24" ${stroke}><circle cx="12" cy="12" r="8"/><path d="M9 10h.01M15 10h.01M8.5 15s1.5 2 3.5 2 3.5-2 3.5-2"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${stroke}><circle cx="12" cy="12" r="8"/><path d="M12 8v5M12 16h.01"/></svg>`;
  }

  function guessMoodletKind(text) {
    const t = (text || "").toLowerCase();
    if (t.includes("eğlence") || t.includes("sıkıl")) return "fun";
    if (t.includes("aç") || t.includes("tokluk") || t.includes("yemek")) return "hunger";
    if (t.includes("kira")) return "rent";
    if (t.includes("sıkıntı") || t.includes("bunal")) return "mood";
    return "warn";
  }

  function eventIcon(text) {
    const t = (text || "").toLowerCase();
    const stroke = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"';
    if (t.includes("yaz") || t.includes("mesaj") || t.includes("sohbet"))
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M5 6h14v10H9l-4 3V6z"/></svg>`;
    if (t.includes("yemek") || t.includes("kahve") || t.includes("öğle") || t.includes("yedi"))
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M4 10h16l-1.5 9H5.5L4 10z"/></svg>`;
    if (t.includes("uyandı") || t.includes("yattı") || t.includes("uyku"))
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M4 14a7 7 0 0 0 12.5 4A7 7 0 1 1 4 14z"/></svg>`;
    if (t.includes("düzen") || t.includes("iş") || t.includes("başlık") || t.includes("taslak") || t.includes("not"))
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M7 4h10v16H7z"/><path d="M10 8h4M10 12h4M10 16h2"/></svg>`;
    return `<svg viewBox="0 0 24 24" ${stroke}><circle cx="12" cy="12" r="3"/><path d="M12 5v2M12 17v2M5 12h2M17 12h2"/></svg>`;
  }

  function roomIcon() {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1v-9.5z"/></svg>`;
  }
  function phoneIcon() {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="8" y="3" width="8" height="18" rx="2"/><path d="M11 17h2"/></svg>`;
  }
  function pcIcon() {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/></svg>`;
  }

  /* —— icons (inline SVG) —— */
  function iconHome() {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1v-9.5z"/></svg>`;
  }
  function iconSocial() {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="9" cy="8" r="3"/><circle cx="16" cy="9" r="2.5"/><path d="M3.5 19c.8-3 2.8-4.5 5.5-4.5s4.7 1.5 5.5 4.5"/><path d="M14 19c.4-1.8 1.6-3 3.5-3 1.4 0 2.5.7 3 2"/></svg>`;
  }
  function iconLife() {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 21s-7-4.4-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 11c0 5.6-7 10-7 10z"/></svg>`;
  }
  function iconWorld() {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.8 3.8 5.8 3.8 9S14.5 18.2 12 21c-2.5-2.8-3.8-5.8-3.8-9S9.5 5.8 12 3z"/></svg>`;
  }

  function renderNav() {
    document.getElementById("nav").innerHTML = NAV.map(([id, lab, ic]) => {
      const on = view === id || (id === "hayat" && view === "hayat-sub");
      return `<button type="button" data-nav="${id}" class="${on ? "on" : ""}" aria-current="${on ? "page" : "false"}">${ic()}<span>${esc(lab)}</span></button>`;
    }).join("");
  }

  function renderTop() {
    const online = S.deviceOnline !== false;
    document.getElementById("top").innerHTML = `
      <span class="who">${esc(S.name)}</span>
      <div class="meta">
        <span>${esc(S.gameClock || "")}</span>
        <span title="${online ? "Cihaz bağlı" : "Cihaz bağlı değil"}" style="display:inline-flex;align-items:center;gap:0.35rem">
          <i class="dot ${online ? "on" : ""}" aria-hidden="true"></i>
          ${online ? "Evde" : "Bağlı değil"}
        </span>
      </div>`;
  }

  /* —— Bugün —— */
  function pageBugun() {
    if (S.alive === false) {
      return `<div class="page"><p class="empty">Anıt — bu lab’da profil overlay yok.</p></div>`;
    }
    if (S.pending) {
      return `<div class="page"><div class="now"><div class="now-kicker"><i class="live" style="background:var(--dim)"></i> Şimdi</div><h1>Bekliyor</h1><p class="place">${esc(S.name)}</p></div></div>`;
    }

    const mood = moodColor();
    const hueVal = (window.DESP_CAST || []).find((c) => c.id === S.id)?.hue ?? 45;
    const initial = (S.name || "?").slice(0, 1);

    const needsHtml = allNeeds()
      .map(
        (n) => `
      <div class="need-cell" data-t="${n.t}" title="${esc(n.lab)}: ${esc(n.phrase)}">
        <div class="need-ico" aria-hidden="true">${needIcon(n.k)}</div>
        <div class="need-meter" aria-hidden="true"><i style="height:${n.pct}%"></i></div>
        <span class="need-name">${esc(n.lab)}</span>
        <span class="need-phrase">${esc(n.phrase)}</span>
      </div>`
      )
      .join("");

    const moodlets = [];
    const dep = Number(S.depression) || 0;
    if (dep >= 30) {
      moodlets.push({
        level: dep >= 50 ? "kotu" : "uyarı",
        text: dep >= 50 ? "İç sıkıntısı ağır" : "İç sıkıntısı var",
        kind: "mood",
      });
    }
    (S.alerts || []).forEach((a) => {
      if (a.level === "info") return;
      moodlets.push({
        level: a.level === "kotu" ? "kotu" : "uyarı",
        text: a.text,
        kind: guessMoodletKind(a.text),
      });
    });
    const moodletHtml = moodlets.length
      ? `<div class="moodlets" aria-label="Durumlar">${moodlets
          .slice(0, 4)
          .map(
            (p) =>
              `<span class="moodlet" data-l="${p.level === "kotu" ? "kotu" : "uyarı"}"><span class="mi">${moodletIcon(p.kind)}</span>${esc(p.text)}</span>`
          )
          .join("")}</div>`
      : "";

    const thought = (S.thoughts && S.thoughts[0] && S.thoughts[0].label) || null;
    const ch = channelLab(S.channelNow);
    const chIcon =
      S.channelNow === "telefon" ? phoneIcon() : S.channelNow === "bilgisayar" ? pcIcon() : "";

    const log = S.lifeLog || [];
    const rows = log.length
      ? log
          .map(
            (e) =>
              `<li>
                <span class="ev-ico" aria-hidden="true">${eventIcon(e.text)}</span>
                <time>${esc(e.t)}</time>
                <span class="txt">${esc(e.text)}</span>
              </li>`
          )
          .join("")
      : `<li><span class="txt" style="grid-column:1/-1;color:var(--dim)">Henüz olay yok</span></li>`;

    return `
      <div class="page page-bugun" style="--mood:${mood};--hue:${hueVal}">
        <section class="now" aria-label="Şimdi">
          <div class="presence">
            <div class="portrait" aria-hidden="true">
              <div class="halo"></div>
              <div class="plumb" title="Ruh hali"></div>
              <div class="face">${esc(initial)}</div>
            </div>
            <div class="now-copy">
              <div class="now-kicker"><i class="live" aria-hidden="true"></i> Şimdi</div>
              <h1>${esc(S.doing)}</h1>
              <div class="place">
                <span class="place-chip">${roomIcon()}${esc(S.room || "")}</span>
                ${ch ? `<span class="place-chip">${chIcon}${esc(ch)}</span>` : ""}
              </div>
            </div>
          </div>
          ${
            thought
              ? `<div class="thought-bubble"><span class="lab">Aklından geçen</span>${esc(thought)}</div>`
              : ""
          }
          ${moodletHtml}
        </section>
        <section class="block" aria-label="İhtiyaçlar">
          <h2 class="block-title">İhtiyaçlar</h2>
          <div class="needs-strip">${needsHtml}</div>
        </section>
        <section class="block" aria-label="Az önce">
          <h2 class="block-title">Az önce <span class="block-sub">bugün</span></h2>
          <ul class="timeline">${rows}</ul>
        </section>
        <p class="k9-note">Sen yönlendirmezsin — Mira kendi hayatını yaşıyor; sen izliyorsun.</p>
      </div>`;
  }

  /* —— Sosyal —— */
  function pageSosyal() {
    if (dmPeer) return pageThread(dmPeer);

    const tabs = `
      <div class="sos-tabs" role="tablist">
        <button type="button" data-sostab="akis" class="${sosTab === "akis" ? "on" : ""}" role="tab">Akış</button>
        <button type="button" data-sostab="yazisma" class="${sosTab === "yazisma" ? "on" : ""}" role="tab">Yazışmalar</button>
      </div>`;

    if (sosTab === "yazisma") {
      const dms = S.dms || [];
      const list = dms.length
        ? dms
            .map((d) => {
              const last = (d.thread || [])[(d.thread || []).length - 1];
              const preview = last ? last.text : "";
              return `
              <li class="${d.unread ? "unread" : ""}" data-dm="${esc(d.peer)}">
                <div class="av" style="background:hsl(${hue(d.peer)} 35% 28%)"></div>
                <div>
                  <div class="name">${esc(d.peer)}</div>
                  <div class="preview">${esc(preview)}</div>
                </div>
                <span class="when">${esc(d.when || "")}</span>
              </li>`;
            })
            .join("")
        : `<li><span class="preview">Henüz yazışma yok</span></li>`;
      return `<div class="page">${tabs}<ul class="inbox">${list}</ul>
        <p class="k9-note">Yazışmalar salt okunur — cevap yazamazsın.</p></div>`;
    }

    const stories = (S.stories || [])
      .map(
        (st) => `
      <div class="story ${st.seen ? "seen" : ""}">
        <div class="ring"><div class="av" style="background:hsl(${st.hue || 40} 40% 30%)"></div></div>
        ${esc(st.who)}
      </div>`
      )
      .join("");

    const posts = (S.feed || [])
      .map(
        (p) => `
      <article class="post">
        <div class="post-head">
          <div class="av" style="background:hsl(${p.hue || 40} 35% 28%)"></div>
          <span>${esc(p.who)}</span>
          <span class="ago">${esc(p.ago || "")}</span>
        </div>
        ${p.image_url ? `<img src="${esc(p.image_url)}" alt="" loading="lazy">` : ""}
        <p class="cap">${esc(p.caption || "")}</p>
        <div class="meta">${esc(p.likes || 0)} beğeni${p.comments ? ` · ${esc(p.comments)} yorum` : ""}</div>
      </article>`
      )
      .join("");

    return `<div class="page">${tabs}
      <div class="stories" aria-label="Hikâyeler">${stories}</div>
      ${posts || '<p class="empty">Akış bekliyor</p>'}
      <p class="k9-note">Beğeni ve yorumlar gösterge — sen etkileşemezsin.</p>
    </div>`;
  }

  function pageThread(peer) {
    const dm = (S.dms || []).find((d) => d.peer === peer);
    if (!dm) {
      dmPeer = null;
      return pageSosyal();
    }
    const bubbles = (dm.thread || [])
      .map((m) => {
        const self = m.who === S.name;
        return `<div class="bubble ${self ? "self" : ""}">
          <div class="who">${esc(m.who)} · ${esc(m.t || "")}</div>
          ${esc(m.text)}
        </div>`;
      })
      .join("");
    return `<div class="page">
      <button type="button" class="thread-back" data-dm-back>← Yazışmalar</button>
      <h2 class="block-title" style="margin-top:0">${esc(peer)}</h2>
      <div>${bubbles}</div>
      <p class="k9-note">Salt okunur — mesaj gönderemezsin.</p>
    </div>`;
  }

  function hue(name) {
    const map = { Sena: 30, Kaan: 190, Lara: 320, Ege: 210, Nila: 150, Aras: 280, Mira: 45 };
    return map[name] != null ? map[name] : 40;
  }

  /* —— Hayat —— */
  function pageHayat() {
    if (hayatSub) return pageHayatSub(hayatSub);
    const items = HAYAT_SUB.map(
      ([id, title, hint]) => `
      <li>
        <button type="button" data-hayat="${id}">
          <span>
            <div class="title">${esc(title)}</div>
            <div class="hint">${esc(hint)}</div>
          </span>
          <span class="chev" aria-hidden="true">›</span>
        </button>
      </li>`
    ).join("");
    return `<div class="page">
      <h2 class="block-title" style="margin-top:0.25rem">Hayatı</h2>
      <p style="margin:0 0 1rem;color:var(--mute);font-size:0.9rem">Para, iş, ilişkiler ve anılar burada.</p>
      <ul class="hayat-list">${items}</ul>
    </div>`;
  }

  function pageHayatSub(id) {
    const meta = HAYAT_SUB.find((x) => x[0] === id);
    const title = meta ? meta[1] : id;
    const back = `<div class="sub-head">
      <button type="button" class="thread-back" data-hayat-back>← Hayat</button>
      <h2>${esc(title)}</h2>
    </div>`;

    if (id === "gunluk") {
      const all = S.journal || [];
      const byDay = [];
      all.forEach((e) => {
        const last = byDay[byDay.length - 1];
        if (!last || last.day !== e.day) byDay.push({ day: e.day, items: [e] });
        else last.items.push(e);
      });
      const body = byDay
        .map((g) => {
          const rows = g.items
            .map(
              (e) =>
                `<li><time>${esc(e.t)}</time><span class="txt"><strong>${esc(e.title)}</strong>${e.detail ? ` — ${esc(e.detail)}` : ""}</span></li>`
            )
            .join("");
          return `<section class="block"><h2 class="block-title">${esc(g.day)}</h2><ul class="timeline">${rows}</ul></section>`;
        })
        .join("");
      return `<div class="page">${back}${body || '<p class="empty">Bekliyor</p>'}</div>`;
    }

    if (id === "para") {
      const rows = (S.economy || [])
        .slice(0, 12)
        .map((e) => {
          const neg = Number(e.amount) < 0;
          return `<div class="row-line">
            <span>${esc(e.time || "")} · ${esc(e.title)}</span>
            <span class="${neg ? "amt-neg" : "amt-pos"}">${neg ? "" : "+"}${esc(e.amount)} ₺</span>
          </div>`;
        })
        .join("");
      return `<div class="page">${back}
        <div class="soft-card">
          <div class="lab">Cebindeki para</div>
          <div class="money-big">${esc(S.money)} ₺</div>
          <div style="margin-top:0.65rem;font-size:0.85rem;color:var(--mute)">
            Kira ${esc(S.rentAmount)} ₺ · ${esc(S.rentDue)} gün içinde
          </div>
        </div>
        ${S.savingsGoal ? `<div class="soft-card"><div class="lab">Birikim · ${esc(S.savingsGoal.label)}</div>
          <div class="xp-bar"><i style="width:${esc(S.savingsGoal.progress)}%"></i></div>
          <div style="margin-top:0.35rem;font-size:0.85rem;color:var(--mute)">%${esc(S.savingsGoal.progress)} · hedef ${esc(S.savingsGoal.target)} ₺</div>
        </div>` : ""}
        <h2 class="block-title">Son hareketler</h2>
        ${rows || '<p class="empty">Hareket yok</p>'}
        ${(S.orders || []).length ? `<h2 class="block-title" style="margin-top:1.5rem">Siparişler</h2>
          ${(S.orders || []).map((o) => `<div class="row-line"><span>${esc(o.item)}</span><span style="color:var(--mute)">${esc(o.status)}</span></div>`).join("")}` : ""}
      </div>`;
    }

    if (id === "is") {
      const c = S.career || {};
      const xp = Number(c.xp) || 0;
      const next = Number(c.next) || 1;
      const pct = Math.round((xp / next) * 100);
      return `<div class="page">${back}
        <div class="soft-card">
          <div class="lab">Meslek</div>
          <div style="font-weight:700;font-size:1.2rem;letter-spacing:-0.03em">${esc(c.title || "Bekliyor")}</div>
          <div style="margin-top:0.35rem;color:var(--mute);font-size:0.9rem">${esc(c.employer || "")} · ${esc(c.shift || "")} vardiya</div>
          ${c.fitReason ? `<p style="margin:0.75rem 0 0;font-size:0.9rem;color:var(--mute)">${esc(c.fitReason)}</p>` : ""}
        </div>
        <div class="soft-card">
          <div class="lab">İşte ilerleme · kademe ${esc(c.level || "—")}</div>
          <div class="xp-bar"><i style="width:${pct}%"></i></div>
          <div style="margin-top:0.35rem;font-size:0.85rem;color:var(--mute)">Deneyim ${esc(xp)} / ${esc(next)}</div>
        </div>
        ${S.lifeGoal ? `<div class="soft-card"><div class="lab">Yaşam amacı</div>
          <div style="font-weight:600">${esc(S.lifeGoal.label)}</div>
          <div class="xp-bar"><i style="width:${esc(S.lifeGoal.progress)}%"></i></div>
        </div>` : ""}
      </div>`;
    }

    if (id === "iliski") {
      const bonds = (S.bonds || [])
        .map((b) => {
          const hearts = Math.round((Number(b.bond) || 0) / 20);
          const heartRow = Array.from({ length: 5 }, (_, i) =>
            i < hearts
              ? `<span class="heart on" aria-hidden="true">♥</span>`
              : `<span class="heart" aria-hidden="true">♥</span>`
          ).join("");
          return `
        <div class="bond">
          <div class="bond-top">
            <span style="display:flex;align-items:center;gap:0.55rem">
              <span class="av" style="width:2rem;height:2rem;border-radius:50%;display:inline-block;background:hsl(${hue(b.peer)} 35% 28%)"></span>
              ${esc(b.peer)}
            </span>
            <span class="bond-stage">${esc(b.title || b.stage || "")}</span>
          </div>
          <div class="hearts" aria-label="Bağ gücü">${heartRow}</div>
          <div class="bond-bar"><i style="width:${esc(b.bond)}%"></i></div>
          ${b.conflict && b.note ? `<div class="bond-note">${esc(b.note)}</div>` : ""}
          ${(b.topics || []).length ? `<div style="margin-top:0.35rem;font-size:0.82rem;color:var(--mute)">${esc(b.topics[0])}</div>` : ""}
        </div>`;
        })
        .join("");
      return `<div class="page">${back}${bonds || '<p class="empty">Bağ yok</p>'}</div>`;
    }

    if (id === "anilar") {
      /* Anılar: journal’dan sosyal/düşünce ağırlıklı seçki + wall */
      const mem = (S.journal || []).filter((e) =>
        ["sosyal", "dusunce", "eglence"].includes(e.kind)
      );
      const rows = mem
        .slice(0, 14)
        .map(
          (e) =>
            `<li><time>${esc(e.day)}</time><span class="txt"><strong>${esc(e.title)}</strong>${e.detail ? ` — ${esc(e.detail)}` : ""}</span></li>`
        )
        .join("");
      const wall = (S.wall || [])
        .map(
          (w) =>
            `<div class="soft-card"><div class="lab">${esc(w.who)} · ${esc(w.ago)}</div>${esc(w.text)}</div>`
        )
        .join("");
      return `<div class="page">${back}
        ${wall ? `<h2 class="block-title">Duvar</h2>${wall}` : ""}
        <h2 class="block-title">Seçilen anlar</h2>
        <ul class="timeline">${rows || '<li><span class="txt">Bekliyor</span></li>'}</ul>
      </div>`;
    }

    return `<div class="page">${back}<p class="empty">Bekliyor</p></div>`;
  }

  /* —— Dünya —— */
  function pageDunya() {
    const kindLab = {
      haber: "Haber",
      piyasa: "Piyasa",
      takvim: "Takvim",
      hava: "Hava",
    };
    const items = (S.world || [])
      .map(
        (w) => `
      <div class="world-item">
        <div class="world-kind">${esc(kindLab[w.kind] || w.kind)}</div>
        <div>${esc(w.text)}</div>
      </div>`
      )
      .join("");
    const cal = S.calendar || {};
    const mkt = S.market || {};
    return `<div class="page">
      <h2 class="block-title" style="margin-top:0.25rem">Dünya</h2>
      <div class="soft-card">
        <div class="lab">Ortam</div>
        <div>${esc(cal.season || "—")}${cal.weekend ? " · hafta sonu" : ""}</div>
        <div style="margin-top:0.35rem;font-size:0.85rem;color:var(--mute)">Piyasa: ${esc(mkt.regime || "—")} · enflasyon ${esc(mkt.inflation || "—")}</div>
      </div>
      ${items || '<p class="empty">Bekliyor</p>'}
    </div>`;
  }

  function renderMain() {
    const el = document.getElementById("main");
    let html = "";
    if (view === "bugun") html = pageBugun();
    else if (view === "sosyal") html = pageSosyal();
    else if (view === "hayat" || view === "hayat-sub") html = pageHayat();
    else if (view === "dunya") html = pageDunya();
    el.innerHTML = html;
    el.scrollTop = 0;
  }

  function go(nav) {
    view = nav;
    if (nav !== "hayat") hayatSub = null;
    if (nav !== "sosyal") {
      dmPeer = null;
    }
    if (nav === "hayat") view = "hayat";
    render();
  }

  function render() {
    renderNav();
    renderTop();
    renderMain();
  }

  document.getElementById("nav").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-nav]");
    if (!btn) return;
    go(btn.getAttribute("data-nav"));
  });

  document.getElementById("main").addEventListener("click", (e) => {
    const tab = e.target.closest("[data-sostab]");
    if (tab) {
      sosTab = tab.getAttribute("data-sostab");
      dmPeer = null;
      renderMain();
      return;
    }
    const dm = e.target.closest("[data-dm]");
    if (dm) {
      dmPeer = dm.getAttribute("data-dm");
      renderMain();
      return;
    }
    if (e.target.closest("[data-dm-back]")) {
      dmPeer = null;
      renderMain();
      return;
    }
    const hs = e.target.closest("[data-hayat]");
    if (hs) {
      hayatSub = hs.getAttribute("data-hayat");
      view = "hayat-sub";
      render();
      return;
    }
    if (e.target.closest("[data-hayat-back]")) {
      hayatSub = null;
      view = "hayat";
      render();
    }
  });

  render();
})();
