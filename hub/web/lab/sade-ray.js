/** Sol ray (ikon) + DESP paneli. Şerit/slider yok — fazla içerik sayfa sayfa. */
(function () {
  const ICO = {
    ana: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1v-9.5z"/></svg>`,
    gunluk: `<svg viewBox="0 0 24 24" data-outline aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 8v5l3 2"/></svg>`,
    desp: `<svg viewBox="0 0 24 24" data-outline aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="3.2"/><circle cx="17.5" cy="6.5" r="1.1" fill="currentColor" stroke="none"/></svg>`,
    ekonomi: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v18M8 8.5c0-1.5 1.8-2.5 4-2.5s4 1 4 2.5-1.8 2.5-4 2.5-4 1-4 2.5 1.8 2.5 4 2.5 4-1 4-2.5"/></svg>`,
    kariyer: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 7V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v1"/><rect x="3" y="7" width="18" height="13" rx="2"/><path d="M3 12h18"/></svg>`,
    iliski: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M16.5 4.5a3.5 3.5 0 0 1 0 7c-1.2 0-2.2-.5-3-1.4A3.5 3.5 0 1 1 7.5 4.5"/><path d="M3.5 19.5c.8-3.2 3.4-5 6.5-5 .8 0 1.5.1 2.2.3"/><path d="M14 14.8c.8-.2 1.6-.3 2.5-.3 3.1 0 5.7 1.8 6.5 5"/></svg>`,
    anilar: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14v12H5z"/><path d="M8 7V5.5A1.5 1.5 0 0 1 9.5 4h5A1.5 1.5 0 0 1 16 5.5V7"/><path d="M9 12h6M9 15h4"/></svg>`,
    dunya: `<svg viewBox="0 0 24 24" data-outline aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.8 2.5 15.2 0 18M12 3c-2.5 2.8-2.5 15.2 0 18"/></svg>`,
    feed: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/><path d="M8 14h5"/></svg>`,
    msg: `<svg viewBox="0 0 24 24" data-outline aria-hidden="true"><path d="M21 12a7.5 7.5 0 0 1-7.5 7.5H7l-4 3V12A7.5 7.5 0 0 1 21 12z"/></svg>`,
    heart: `<svg viewBox="0 0 24 24"><path d="M12 20s-7-4.4-7-9.2A3.8 3.8 0 0 1 12 7.5a3.8 3.8 0 0 1 7 3.3C19 15.6 12 20 12 20z"/></svg>`,
    comment: `<svg viewBox="0 0 24 24" data-outline><path d="M20 12a7 7 0 0 1-7 7H7l-3 2.5V12a7 7 0 1 1 16 0z"/></svg>`,
    hunger: `<svg viewBox="0 0 24 24"><path d="M8 3v8a2 2 0 0 0 2 2v8"/><path d="M16 3v18"/><path d="M14 3c0 3 2 4 2 7"/></svg>`,
    energy: `<svg viewBox="0 0 24 24"><path d="M13 2 6 13h5l-1 9 8-12h-5l0-8z"/></svg>`,
    hygiene: `<svg viewBox="0 0 24 24"><path d="M8 10c0-4 2-7 4-7s4 3 4 7-4 11-4 11-4-7-4-11z"/><path d="M9 11h6"/></svg>`,
    fun: `<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><path d="M9 10h.01M15 10h.01M9.5 14.5c1 1.2 4 1.2 5 0"/></svg>`,
    social: `<svg viewBox="0 0 24 24"><circle cx="9" cy="9" r="3"/><circle cx="16" cy="10" r="2.5"/><path d="M3.5 19c.7-3 2.8-4.5 5.5-4.5S14 16 14.5 19"/><path d="M14 15.2c1-.5 2.1-.7 3.3-.7 2.2 0 4 1 4.7 3.5"/></svg>`,
  };

  const NEED_ICO = {
    hunger: "hunger",
    energy: "energy",
    hygiene: "hygiene",
    fun: "fun",
    social: "social",
    bladder: "hygiene",
  };
  const NEED_LAB = {
    hunger: "Tokluk",
    energy: "Enerji",
    hygiene: "Temizlik",
    fun: "Eğlence",
    social: "Sosyal ihtiyaç",
    bladder: "Mesane",
  };

  const DEP_LAB = {
    yok: null,
    hafif: "Hafif",
    orta: "Orta",
    agır: "Ağır",
    ağır: "Ağır",
    siddetli: "Şiddetli",
    şiddetli: "Şiddetli",
  };

  const NAV = [
    ["ana", "Ana", "ana"],
    ["gunluk", "Günlük", "gunluk"],
    ["desp", "DESP", "desp"],
    ["ekonomi", "Ekonomi", "ekonomi"],
    ["kariyer", "Kariyer", "kariyer"],
    ["iliski", "İlişkiler", "iliski"],
    ["dunya", "Dünya", "dunya"],
  ];

  const HUE = {
    Sena: 30,
    Kaan: 190,
    Lara: 320,
    Ege: 210,
    Nila: 150,
    Aras: 280,
    Mira: 45,
  };

  /* XSS: kullanıcı / LLM metni HTML'e girmeden önce kaçışlanır */
  function escapeHtml(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, (ch) => {
      switch (ch) {
        case "&": return "&amp;";
        case "<": return "&lt;";
        case ">": return "&gt;";
        case '"': return "&quot;";
        default: return "&#39;";
      }
    });
  }
  const esc = escapeHtml;
  window.escapeHtml = escapeHtml;
  /* Görsel adresi: yalnız http(s) veya sunucu içi yol */
  function safeUrl(u) {
    const v = String(u == null ? "" : u).trim();
    return /^(https?:\/\/|\/(?!\/))/i.test(v) ? v : "";
  }

  function para(n) {
    return new Intl.NumberFormat("tr-TR").format(Number(n) || 0) + " ₺";
  }
  function tone(n) {
    n = Number(n) || 0;
    return n < 35 ? "kotu" : n < 50 ? "uyari" : "iyi";
  }
  function hueOf(name, fallback) {
    return HUE[name] != null ? HUE[name] : fallback || 200;
  }
  /* Thought id → Türkçe: api-map sözlüğü varsa (hub), yoksa etiket olduğu gibi */
  function thoughtTr(id, label) {
    const api = window.DESP_API;
    if (api && typeof api.thoughtTr === "function") return api.thoughtTr(id, label);
    return label || "";
  }
  function archetypeTr(a) {
    const api = window.DESP_API;
    if (api && typeof api.archetypeTr === "function") return api.archetypeTr(a);
    return a ? String(a) : null;
  }
  function punchLineOf(S) {
    if (S && S.punchLine) return String(S.punchLine);
    const api = window.DESP_API;
    if (api && typeof api.mapPunchLine === "function") {
      return api.mapPunchLine(null, (S && S.descriptors) || []);
    }
    const d = ((S && S.descriptors) || []).map((x) => String(x || "").trim()).filter(Boolean);
    if (!d.length) return "Dengeli ve orta halli.";
    if (d.length === 1) {
      const s = d[0];
      return s.charAt(0).toLocaleUpperCase("tr-TR") + s.slice(1) + (s.endsWith(".") ? "" : ".");
    }
    return (
      d[0].charAt(0).toLocaleUpperCase("tr-TR") +
      d[0].slice(1) +
      " ve " +
      d[1] +
      (String(d[1]).endsWith(".") ? "" : ".")
    );
  }
  function identityChipsHtml(descs, maxN) {
    const n = maxN != null ? maxN : 3;
    const chips = (descs || [])
      .map((d) => String(d == null ? "" : d).trim())
      .filter(Boolean)
      .slice(0, n);
    if (!chips.length) return "";
    return chips.map((d) => `<span class="bond-chip title">${esc(d)}</span>`).join("");
  }
  function identityParagraphsHtml(S) {
    const paras = Array.isArray(S.identityParagraphs) ? S.identityParagraphs : [];
    const lines = paras.map((p) => String(p || "").trim()).filter(Boolean);
    if (!lines.length) {
      const punch = punchLineOf(S);
      return punch ? `<p class="id-para">${esc(punch)}</p>` : "";
    }
    return lines.map((p) => `<p class="id-para">${esc(p)}</p>`).join("");
  }
  function identitySpectrumHtml(S) {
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
  function identityPassionsHtml(S) {
    const p = (S.passions || []).map((x) => String(x || "").trim()).filter(Boolean);
    if (!p.length) return "";
    return `<p class="id-passions"><span class="eco-lab">Sevdikleri</span> ${esc(p.join(" · "))}</p>`;
  }
  function careerShortLine(S) {
    const C = S && S.career;
    if (!C) return "Meslek bekliyor";
    if (C.status === "unemployed") return "İşsiz";
    if (C.status === "retired") return "Emekli";
    const t = C.roleTitle || C.title || "";
    if (!t) return "Meslek bekliyor";
    return C.shift ? `${t} · ${C.shift} vardiya` : t;
  }
  function thoughtLabel(t) {
    if (!t) return "";
    if (typeof t === "string") return thoughtTr(null, t);
    return thoughtTr(t.id, t.label || t.text || "");
  }
  function thoughtDelta(t) {
    if (!t || typeof t === "string") return 0;
    return Number(t.delta) || 0;
  }
  function thoughtsHtml(list, limit) {
    const items = (list || [])
      .map((t) => ({ label: thoughtLabel(t), delta: thoughtDelta(t) }))
      .filter((t) => t.label)
      .slice(0, limit != null ? limit : 4);
    if (!items.length) return "";
    /* Stitch: tek slab kutu (liste değil) */
    const body = items
      .map((t) => {
        const dStr = t.delta > 0 ? ` +${t.delta}` : t.delta < 0 ? ` −${Math.abs(t.delta)}` : "";
        return esc(t.label) + (dStr ? esc(dStr) : "");
      })
      .join(" · ");
    return `
      <div class="thought-slab">
        <span class="thought-cap">Aklından geçenler</span>
        <p class="thought-slab-body">${body}</p>
      </div>`;
  }
  function meterClass(n) {
    const t = tone(n);
    return t === "iyi" ? "" : t === "uyari" ? "warn" : "bad";
  }

  /* İhtiyaçlar: hepsi yüksek = iyi. Durum kelimesi + çubuk + son dakikalardaki değişim (▲/▼). */
  function needState(n) {
    n = Number(n) || 0;
    return n >= 70 ? "İyi" : n >= 40 ? "Orta" : n >= 20 ? "Düşük" : "Kritik";
  }
  function trendHtml(key, trend) {
    if (!trend || !trend.delta || trend.delta[key] == null) return "";
    const d = Math.round(Number(trend.delta[key]) || 0);
    const win = trend.windowMin ? ` · son ${trend.windowMin} dk` : "";
    if (Math.abs(d) < 1) {
      return `<span class="need-trend" data-dir="flat">→ değişmedi${esc(win)}</span>`;
    }
    const up = d > 0;
    return `<span class="need-trend" data-dir="${up ? "up" : "down"}">${up ? "▲ +" : "▼ −"}${Math.abs(d)}${esc(win)}</span>`;
  }
  function needRow(key, n, trend) {
    const v = Math.max(0, Math.min(100, Math.round(Number(n) || 0)));
    const t = tone(v);
    const lab = NEED_LAB[key] || key;
    const st = needState(v);
    const tr = trendHtml(key, trend);
    /* Stitch: etiket + %değer · durum; çubuk altta; eğilim */
    return `<div class="need-row" data-tone="${t}">
      <div class="need-head">
        <span class="need-lab">${esc(lab)}</span>
        <span class="need-val">%${v} · ${esc(st)}</span>
      </div>
      <div class="need-bar" role="img" aria-label="${esc(lab)}: ${v} üzerinden 100, ${esc(st)}"><i style="width:${v}%"></i></div>
      ${tr}
    </div>`;
  }

  function navBtn(id, label, icoKey, on, hasNew) {
    return `<button type="button" data-tab="${id}" class="${on ? "on" : ""} ${hasNew ? "has-new" : ""}" aria-label="${label}" title="${label}">
      ${ICO[icoKey]}<span class="rail-lab">${label}</span><i class="dot"></i>
    </button>`;
  }

  window.mountRay = function mountRay(root, opts) {
    opts = opts || {};
    const live = !!opts.live;
    let CAST = opts.cast || window.DESP_CAST || [];
    let SAMPLE = opts.sample || window.DESP_SAMPLE;
    let shared = opts.shared || null;
    if (!root || !SAMPLE) return null;

    let S = SAMPLE;
    let castId = SAMPLE.id || (CAST[0] && CAST[0].id) || "mira";
    let tab = "ana";
    let despMode = "akis";
    let dm = 0;
    let gunlukFilter = "tumu";
    let gunlukMode = "akis";
    function dmUnreadSig() {
      return (Array.isArray(S.dms) ? S.dms : [])
        .filter((d) => d && d.unread)
        .map((d) => `${d.peer || ""}:${(d.thread || []).length}:${d.when || ""}`)
        .join("|");
    }
    function markDmsSeen() {
      try {
        const sig = dmUnreadSig();
        if (sig) localStorage.setItem("desp_dm_seen_" + String(S.id || ""), sig);
      } catch (_) {}
    }
    function hasUnseenDm() {
      const sig = dmUnreadSig();
      if (!sig) return false;
      try {
        return localStorage.getItem("desp_dm_seen_" + String(S.id || "")) !== sig;
      } catch (_) {
        return true;
      }
    }
    let ecoFilter = "hafta";
    let storyIdx = null; /* açık hikâye; null = kapalı (K9 salt okuma) */
    let castOpen = false;
    let dmThreadOpen = false; /* mobil yazışma: inbox | thread */
    let overlay = null; /* null | "profil" | "anit" */
    let hubNote = null; /* canlı poll başarısız: son bilinen veri + uyarı */
    let lastSig = "";

    const CHANNEL_LAB = {
      telefon: "Telefondan",
      bilgisayar: "Bilgisayardan",
      phone: "Telefondan",
      pc: "Bilgisayardan",
    };
    const TRAIT_LAB = {
      düzen: "Düzen",
      sosyallik: "Sosyallik",
      dürtüsellik: "Dürtüsellik",
      risk: "Risk",
      harcama: "Harcama",
      "iş drive": "Çalışma isteği",
      "çalışma isteği": "Çalışma isteği",
      dayanıklılık: "Dayanıklılık",
      kronotip: "Kronotip",
    };
    const DEATH_CAUSE = {
      physical_neglect: "Bakımsızlık",
      crisis_decision: "Kriz kararı",
      old_age: "Yaşlılık",
    };
    const SHARED_TABS = new Set(["desp", "dunya"]);

    function channelLab(ch) {
      return CHANNEL_LAB[ch] || null;
    }
    function traitLab(k) {
      return TRAIT_LAB[k] || k;
    }
    function castOf(id) {
      return CAST.find((c) => c.id === id) || CAST[0];
    }
    function loadCast(id) {
      const c = castOf(id);
      if (!c) return;
      castId = c.id;
      castOpen = false;
      storyIdx = null;
      dm = 0;
      overlay = null;
      if (live && typeof opts.reloadAgent === "function") {
        root.setAttribute("aria-busy", "true");
        Promise.resolve(opts.reloadAgent(id, shared))
          .then((data) => {
            S = data;
            lastSig = "";
            if (!data.alive) {
              overlay = "anit";
              tab = "ana";
            }
            render();
          })
          .catch((err) => {
            if (!c.alive) {
              S = window.DESP_deadShell(c, shared);
              overlay = "anit";
            } else {
              /* Hub kesintisi: arıza dili yok — sessiz an (son veri yoksa) */
              S = hubErrorShell(c, err);
            }
            render();
          })
          .finally(() => root.removeAttribute("aria-busy"));
        return;
      }
      if (c.id === SAMPLE.id) {
        S = SAMPLE;
      } else if (!c.alive) {
        S = window.DESP_deadShell(c, shared);
        overlay = "anit";
        tab = "ana";
      } else {
        S = window.DESP_pendingShell(c, shared);
        tab = "ana";
      }
    }
    function hubErrorShell(c, err) {
      if (err) console.warn("DESP quiet", err);
      return Object.assign({}, window.DESP_pendingShell(c, shared), {
        pending: false,
        hubError: true,
        doing: "Sessiz",
      });
    }
    function moneyLabel() {
      if (S.hubError) return "—";
      if (S.money == null) return "Bekliyor";
      return para(S.money);
    }
    function effectiveTab() {
      if (S.hubError) return "hubHata";
      if (overlay === "profil" || overlay === "anit") return overlay;
      if (S.alive === false && !SHARED_TABS.has(tab)) return "anit";
      return tab;
    }

    /* Filtreler sade: bakim = yemek+uyku; diger = alışveriş+düşünce+diğer */
    const JOURNAL_FILTERS = [
      ["tumu", "Tümü"],
      ["is", "İş"],
      ["sosyal", "Sosyal"],
      ["bakim", "Bakım"],
      ["gezinme", "Gezinme"],
      ["eglence", "Eğlence"],
      ["disari", "Dışarı"],
      ["diger", "Diğer"],
    ];
    const KIND_LAB = {
      is: "İş",
      sosyal: "Sosyal",
      yemek: "Yemek",
      uyku: "Uyku",
      bakim: "Bakım",
      gezinme: "Gezinme",
      eglence: "Eğlence",
      alisveris: "Alışveriş",
      dusunce: "Düşünce",
      disari: "Dışarı",
      diger: "Diğer",
    };
    function journalMatch(kind, filter) {
      if (filter === "tumu") return true;
      if (filter === "bakim") return kind === "yemek" || kind === "uyku" || kind === "bakim";
      if (filter === "diger")
        return kind === "diger" || kind === "alisveris" || kind === "dusunce";
      return kind === filter;
    }

    function hubHata() {
      return `
        <div class="page-ana page-pending page-hub-error">
          <div class="hero">
            <div class="hero-main">
              <div class="live-row"><i class="live dim"></i> Şimdi</div>
              <h1 class="doing">Sessiz</h1>
              <div class="room">${esc(S.name)}</div>
            </div>
          </div>
          <div class="pending-skel">
            <p class="pending-lab">Bu an sessiz geçiyor.</p>
            <button type="button" class="cast-action" data-retry>Yeniden dene</button>
          </div>
        </div>`;
    }

    /* Oda · kanal: boş / "—" / "none" parçaları gizlenir */
    function roomLine() {
      return [S.room, S.channelNow]
        .filter((v) => v && v !== "—" && v !== "none")
        .join(" · ") || "—";
    }

    /* Şimdi: ne yapıyor + ne zamandan beri (canlılık illüzyonu: bitiş saati gösterilmez) */
    function doingLineHtml() {
      const parts = [
        S.doingDetail || null,
        S.doingSince ? S.doingSince + "'den beri" : null,
      ].filter(Boolean);
      return parts.length ? `<p class="doing-detail">${esc(parts.join(" · "))}</p>` : "";
    }
    /* Olay ayrıntısı: gezinme adımları ve sohbet satırları eksiksiz (kesme yok) */
    function detailHtml(e) {
      if (!e) return "";
      if (e.pending) return `<p class="ev-note">Bekliyor</p>`;
      const lines = Array.isArray(e.lines) ? e.lines : [];
      const chat = Array.isArray(e.chat) ? e.chat : [];
      if (!lines.length && !chat.length) return "";
      const steps = lines.length
        ? `<ol class="ev-steps">${lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ol>`
        : "";
      const msgs = chat.length
        ? `<div class="ev-chat" aria-label="Sohbet">${chat
            .map(
              (t) =>
                `<p class="ev-msg" data-role="${t.role === "self" ? "self" : "other"}"><b>${esc(t.who || "")}</b> ${esc(t.text || "")}</p>`
            )
            .join("")}</div>`
        : "";
      return `<div class="ev-detail">${steps}${msgs}</div>`;
    }

    function ana() {
      /* Tek sütun: Şimdi → İhtiyaçlar → Az önce (kalan yükseklik, iç scroll). */
      if (S.alive === false) return anit();
      if (S.pending) {
        return `
          <div class="page-ana page-pending">
            <div class="hero">
              <div class="hero-main">
                <div class="live-row"><i class="live dim"></i> Şimdi</div>
                <h1 class="doing">Bekliyor</h1>
                <div class="room">${esc(S.name)}</div>
              </div>
            </div>
            <div class="pending-skel" aria-busy="true">
              <div class="skel-block"></div>
              <div class="skel-block short"></div>
              <div class="skel-block"></div>
              <p class="pending-lab">Bekliyor</p>
            </div>
          </div>`;
      }
      const pips = [];
      const depN = Number(S.depression) || 0;
      const depStage = DEP_LAB[S.depressionStage] || null;
      const illN = Number(S.illness) || 0;
      /* Hafif bunalım yalnız durum kartında; orta+ ayrıca pip */
      if (depStage && depN >= 30) {
        pips.push({
          level: depN >= 50 ? "kotu" : "uyarı",
          text: `Bunalım · ${depStage}`,
        });
      }
      if (illN >= 20) {
        pips.push({
          level: illN >= 50 ? "kotu" : "uyarı",
          text: "Hastalık",
        });
      }
      (S.alerts || []).forEach((a) => {
        if (a.level === "info") return;
        if (pips.some((p) => p.text === a.text)) return;
        pips.push({ level: a.level === "kotu" ? "kotu" : "uyarı", text: a.text });
      });
      pips.sort((a, b) => (a.level === "kotu" ? 0 : 1) - (b.level === "kotu" ? 0 : 1));
      const alertHtml = pips.length
        ? `<div class="warn-pips">${pips
            .slice(0, 4)
            .map(
              (a) =>
                `<span class="pip" data-l="${a.level === "kotu" ? "kotu" : "uyarı"}">${esc(a.text)}</span>`
            )
            .join("")}</div>`
        : "";

      const needOrder = { kotu: 0, uyari: 1, iyi: 2 };
      const needs = Object.entries(S.needs || {})
        .map(([k, v]) => [k, v, tone(v)])
        .sort((a, b) => needOrder[a[2]] - needOrder[b[2]] || Number(a[1]) - Number(b[1]))
        .map(([k, v]) => needRow(k, v, S.needsTrend))
        .join("");
      const trendNote = S.needsTrend
        ? `Son ${S.needsTrend.windowMin} dakikadaki değişim`
        : "Değişim için birkaç dakika veri birikiyor";

      const moodTone = meterClass(S.mood);
      const healthTone = meterClass(S.health);
      const vitTone = meterClass(S.vitality);
      const depTone =
        depN >= 50 ? "bad" : depN >= 30 || (depStage && depN >= 15) ? "warn" : "";
      const statBar = (lab, val, toneCls) => {
        const pct = Math.max(0, Math.min(100, Number(val) || 0));
        const fill =
          toneCls === "bad" ? "var(--bad)" : toneCls === "warn" ? "var(--warn)" : "var(--good)";
        return `<div class="hstat">
          <span class="t-lab">${esc(lab)}</span>
          <div class="meter ${toneCls}" style="margin:4px 0;height:6px"><i style="width:${pct}%;background:${fill}"></i></div>
          <span class="t-val ${toneCls}">%${esc(val)}</span>
        </div>`;
      };
      const stats = [
        statBar("Sağlık", S.health, healthTone),
        statBar("Ruh hali", S.mood, moodTone),
        statBar("Canlılık", S.vitality, vitTone || "good"),
      ];
      if (depStage && depN > 0) {
        stats.push(
          `<div class="hstat"><span class="t-lab">Bunalım</span><span class="t-val ${depTone}">${depStage}</span></div>`
        );
      } else if (illN >= 20) {
        stats.push(
          `<div class="hstat"><span class="t-lab">Hastalık</span><span class="t-val ${illN >= 50 ? "bad" : "warn"}">${illN}</span></div>`
        );
      }

      const log = S.lifeLog || [];
      const rows = log.length
        ? log
            .map(
              (e) => `
            <div class="act-row">
              <time datetime="">${esc(e.t)}</time>
              <div class="act-main"><span class="act-text">${esc(e.text)}</span>${detailHtml(e)}</div>
            </div>`
            )
            .join("")
        : `<div class="act-empty">Henüz olay yok</div>`;
      const since = S.doingSince ? `${esc(S.doingSince)}'ten beri` : "";
      return `
        <div class="page-ana">
          <div class="hero area-simdi">
            <div class="hero-main">
              <div class="simdi-head">
                <div class="live-row"><i class="live"></i> Şimdi</div>
                ${since ? `<span class="simdi-since">${since}</span>` : ""}
              </div>
              <h1 class="doing">${esc(S.doing)}</h1>
              <div class="room">${esc(roomLine())}</div>
              ${doingLineHtml()}
              ${thoughtsHtml(S.thoughts, 2)}
              ${alertHtml}
            </div>
            <div class="hero-stats" aria-label="Durum">${stats.join("")}</div>
          </div>
          ${(() => {
            const chips = identityChipsHtml(S.descriptors, 3);
            const job = careerShortLine(S);
            if (!chips && job === "Meslek bekliyor" && !(S.descriptors || []).length) {
              return `<div class="ana-id" data-open-profil role="button" tabindex="0" aria-label="Kimlik">
                <span class="ana-id-job">${esc(job)}</span>
              </div>`;
            }
            return `<div class="ana-id" data-open-profil role="button" tabindex="0" aria-label="Kimlik">
              ${chips ? `<div class="ana-id-chips">${chips}</div>` : ""}
              <span class="ana-id-job">${esc(job)}</span>
            </div>`;
          })()}
          <div class="block-needs area-ihtiyac">
            <section class="need-panel">
              <header class="need-top">
                <div class="section-label">İhtiyaçlar</div>
                <span class="need-sub">${esc(trendNote)}</span>
              </header>
              <div class="need-list">${needs}</div>
            </section>
          </div>
          <div class="block-act area-azonce">
            <section class="act-panel" aria-label="Az önce">
              <header class="act-head">
                <div class="section-label">Az önce</div>
                <span class="act-sub">Son kayıtlar</span>
              </header>
              <div class="act-scroll" tabindex="0" role="list">${rows}</div>
            </section>
          </div>
        </div>`;
    }

    function gunluk() {
      if (S.alive === false) return anit();
      if (S.pending) {
        return `<div class="page-gunluk"><div class="pending-skel"><p class="pending-lab">Bekliyor</p></div></div>`;
      }
      /* UI Bible / Linear kalıbı: gün bölümleri + kompakt satır
         (başlık + saat; ayrıntı tek satır; tür = ray noktası, rozet yok) */
      const all = S.journal || [];
      const filtered = all.filter((e) => journalMatch(e.kind, gunlukFilter));
      const counts = {};
      JOURNAL_FILTERS.forEach(([k]) => {
        counts[k] =
          k === "tumu"
            ? all.length
            : all.filter((e) => journalMatch(e.kind, k)).length;
      });

      const byDay = [];
      filtered.forEach((e) => {
        const last = byDay[byDay.length - 1];
        if (!last || last.day !== e.day) byDay.push({ day: e.day, items: [e] });
        else last.items.push(e);
      });

      const filters = JOURNAL_FILTERS.map(([id, lab]) => {
        const n = counts[id] || 0;
        if (id !== "tumu" && n === 0) return "";
        return `<button type="button" class="j-filter ${gunlukFilter === id ? "on" : ""}" data-jfilter="${id}">
          ${esc(lab)}
        </button>`;
      }).join("");

      const body = byDay.length
        ? byDay
            .map((g) => {
              const rows = g.items
                .map((e) => {
                  const sub = [KIND_LAB[e.kind], e.place, e.channel, e.pending ? "Bekliyor" : null]
                    .filter(Boolean)
                    .join(" · ");
                  return `
                  <li class="j-item" data-kind="${esc(e.kind)}">
                    <div class="j-mark" aria-hidden="true"><i></i></div>
                    <div class="j-main">
                      <div class="j-line1">
                        <span class="j-title">${esc(e.title)}</span>
                        <time>${esc(e.t)}</time>
                      </div>
                      <div class="j-line2">${esc(sub)}</div>
                      ${detailHtml(e)}
                    </div>
                  </li>`;
                })
                .join("");
              return `
                <section class="j-day" aria-labelledby="day-${esc(String(g.day).replace(/\s+/g, "-"))}">
                  <h2 class="j-day-h" id="day-${esc(String(g.day).replace(/\s+/g, "-"))}">
                    <span class="j-day-lab">${esc(g.day)}</span>
                    <span class="j-day-n">${g.items.length}</span>
                  </h2>
                  <ol class="j-rail">${rows}</ol>
                </section>`;
            })
            .join("")
        : `<div class="act-empty">Bu filtrede kayıt yok</div>`;

      const digestHtml =
        S.digest && (gunlukFilter === "tumu" || gunlukFilter === "diger")
          ? `<section class="j-extra j-digest" aria-label="Gün özeti">
              <div class="section-label">Gün özeti</div>
              <p class="j-digest-text">${esc(S.digest)}</p>
            </section>`
          : "";

      /* Uyku: yalnız sonuç özeti (plan değil) */
      const sleepHtml =
        S.sleep && (gunlukFilter === "tumu" || gunlukFilter === "bakim")
          ? `<section class="j-extra j-sleep" aria-label="Uyku özeti">
              <div class="section-label">Uyku özeti</div>
              <div class="j-extra-row">
                ${
                  S.sleep.efficiency != null
                    ? `<span>Verim <strong>${Math.round(S.sleep.efficiency * 100)}</strong></span>`
                    : ""
                }
                <span>Uyku borcu <strong>${esc(S.sleep.debt ?? 0)}</strong> dk</span>
                ${
                  S.sleep.collapse
                    ? `<span class="pip" data-l="kotu">Çöküş</span>`
                    : ""
                }
              </div>
            </section>`
          : "";

      const modeBar = `<div class="j-filters" role="tablist" aria-label="Günlük görünümü" style="margin-bottom:6px">
        <button type="button" class="j-filter ${gunlukMode === "akis" ? "on" : ""}" data-jmode="akis">Gün içi akış</button>
        <button type="button" class="j-filter ${gunlukMode === "anilar" ? "on" : ""}" data-jmode="anilar">Damıtılmış anılar (${(S.memories || []).length})</button>
      </div>`;
      if (gunlukMode === "anilar") {
        return `
          <div class="page-gunluk">
            <header class="j-top">
              <h1 class="j-heading">Günlük</h1>
              <p class="j-sub">Yıllık bölümler, haftalık özetler, yansımalar ve dönüm noktaları</p>
            </header>
            ${modeBar}
            <div class="j-panel"><div class="j-scroll" tabindex="0">${anilar()}</div></div>
          </div>`;
      }

      return `
        <div class="page-gunluk">
          <header class="j-top">
            <h1 class="j-heading">Günlük</h1>
            <p class="j-sub">${filtered.length} / ${all.length} olay · ${all.length >= 300 ? "son 300 olay" : "yaşam başından beri"}</p>
          </header>
          ${modeBar}
          <div class="j-filters" role="toolbar" aria-label="Günlük filtreleri">${filters}</div>
          <div class="j-panel">
            <div class="j-scroll" tabindex="0">${digestHtml}${sleepHtml}${body}</div>
          </div>
        </div>`;
    }

    function desp() {
      /* Instagram: hikâye halkaları + dikey akış; yazışma = gelen kutusu + thread */
      const dms = Array.isArray(S.dms) ? S.dms : [];
      const unread = dms.some((d) => d && d.unread);
      const stories = S.stories || [];

      const storyStrip = stories.length
        ? `<div class="stories" role="list" aria-label="Hikâyeler">
            ${stories
              .map((st, i) => {
                const h = st.hue != null ? st.hue : hueOf(st.who);
                const lab = st.self ? "Senin hikâyen" : st.who;
                return `
                <button type="button" class="story ${st.seen ? "seen" : ""} ${st.self ? "self" : ""}" data-story="${i}" role="listitem" aria-label="${esc(lab)}">
                  <span class="story-ring" style="--h:${esc(h)}"><span class="story-av"></span></span>
                  <span class="story-lab">${esc(st.self ? "Senin" : st.who)}</span>
                </button>`;
              })
              .join("")}
          </div>`
        : "";

      const posts = (S.feed || [])
        .map((f) => {
          const h = f.hue || hueOf(f.who);
          const comments = f.comments || 0;
          const preview = f.comment_preview || [];
          const likesLabel =
            f.likes_label ||
            (window.DESP_API && typeof window.DESP_API.formatLikesLabel === "function"
              ? window.DESP_API.formatLikesLabel(f.liked_by, f.likes)
              : f.likes
                ? `${f.likes} kişi beğendi`
                : "");
          const media = safeUrl(f.image_url)
            ? `<img class="post-img" src="${esc(safeUrl(f.image_url))}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`
            : "";
          const commentBlock = preview.length
            ? `<div class="post-comment-list" aria-label="Yorumlar">
                ${preview
                  .map(
                    (c) =>
                      `<p class="post-cmt"><strong>${esc(c.who)}</strong> ${esc(c.text)}</p>`
                  )
                  .join("")}
                ${
                  comments > preview.length
                    ? `<div class="post-comments">${esc(comments - preview.length)} yorum daha</div>`
                    : ""
                }
              </div>`
            : "";
          return `
          <article class="post">
            <header class="post-h">
              <div class="post-av-wrap" style="--h:${esc(h)}"><div class="post-av"></div></div>
              <div class="post-meta">
                <span class="post-who">${esc(f.who)}</span>
                <span class="post-dot" aria-hidden="true">·</span>
                <time class="post-ago">${esc(f.ago || "")}</time>
              </div>
            </header>
            ${media ? `<div class="post-media" style="--h:${esc(h)}">${media}</div>` : ""}
            <div class="post-foot">
              <div class="post-actions" aria-hidden="true">
                <span class="liked">${ICO.heart}</span>
                <span>${ICO.comment}</span>
              </div>
              ${likesLabel ? `<div class="post-likes">${esc(likesLabel)}</div>` : ""}
              <p class="post-cap"><strong>${esc(f.who)}</strong> ${esc(f.caption || "")}</p>
              ${commentBlock}
            </div>
          </article>`;
        })
        .join("");

      const dmIdx = dms.length ? Math.min(Math.max(0, dm), dms.length - 1) : 0;
      const inbox = dms
        .map((x, i) => {
          const ph = hueOf(x.peer, 200 + i * 40);
          const last = (x.thread || [])[(x.thread || []).length - 1];
          const ch = channelLab(x.channel);
          return `
          <button type="button" class="dm-row ${i === dmIdx ? "on" : ""} ${x.unread ? "yeni" : ""}" data-i="${i}">
            <div class="av" style="--h:${esc(ph)}"></div>
            <div class="dm-row-body">
              <div class="dm-row-top">
                <strong>${esc(x.peer)}</strong>
                <time>${esc(x.when || last?.t || "")}</time>
              </div>
              <span class="dm-prev">${esc(last ? last.text : "")}</span>
              ${ch ? `<span class="dm-ch">${esc(ch)}</span>` : ""}
            </div>
          </button>`;
        })
        .join("");

      const m = dms[dmIdx] || null;
      const mh = m ? hueOf(m.peer) : 200;
      const mCh = m ? channelLab(m.channel) : null;
      const thread = ((m && m.thread) || [])
        .map((msg) => {
          const img = safeUrl(msg.image_url)
            ? `<img class="bubble-img" src="${esc(safeUrl(msg.image_url))}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`
            : "";
          const ch = channelLab(msg.channel || (m && m.channel));
          const meta = [msg.t, ch].filter(Boolean).join(" · ");
          return `
          <div class="bubble ${msg.who === S.name ? "me" : ""}">
            <div class="bubble-body">${img}${esc(msg.text)}</div>
            ${meta ? `<span class="t">${esc(meta)}</span>` : ""}
          </div>`;
        })
        .join("");

      let storyOverlay = "";
      if (storyIdx != null && stories[storyIdx]) {
        const st = stories[storyIdx];
        const h = st.hue != null ? st.hue : hueOf(st.who);
        const img = safeUrl(st.image_url)
          ? `<img class="story-view-img" src="${esc(safeUrl(st.image_url))}" alt="" onerror="this.remove()">`
          : "";
        storyOverlay = `
          <div class="story-view" role="dialog" aria-modal="true" aria-label="${esc(st.who)} hikâyesi">
            <button type="button" class="story-view-close" data-story-close aria-label="Kapat">Kapat</button>
            <div class="story-view-media" style="--h:${esc(h)}">${img}</div>
            <div class="story-view-meta">
              <strong>${esc(st.self ? S.name : st.who)}</strong>
              ${st.text ? `<p>${esc(st.text)}</p>` : ""}
            </div>
          </div>`;
      }

      return `
        <div class="page-desp ${despMode === "yazisma" ? "is-dm" : "is-feed"}">
          <div class="desp-main">
            <header class="desp-top desp-top--mobile">
              <div class="desp-word">DESP</div>
              <div class="desp-modes" role="tablist">
                <button type="button" data-mode="akis" class="${despMode === "akis" ? "on" : ""}" aria-label="Akış" title="Akış">${ICO.feed} <span class="desp-mode-lab">Akış</span></button>
                <button type="button" data-mode="yazisma" class="${despMode === "yazisma" ? "on" : ""} ${unread ? "has-new" : ""}" aria-label="Yazışmalar" title="Yazışmalar">${ICO.msg} <span class="desp-mode-lab">Mesajlar</span></button>
              </div>
            </header>
            ${
              despMode === "akis"
                ? `<div class="desp-scroll">
                     ${storyStrip}
                     <div class="feed">${posts}</div>
                   </div>`
                : dms.length
                  ? `<div class="dm-layout ${dmThreadOpen ? "is-thread" : "is-inbox"}">
                    <section class="dm-inbox dm-pane">
                      <header class="dm-inbox-h"><h2>Yazışmalar</h2><span>${dms.length} kişi</span></header>
                      <div class="dm-inbox-list">${inbox}</div>
                    </section>
                    <section class="dm-thread dm-pane dm-pane--thread">
                      <div class="dm-thread-h">
                        <button type="button" class="dm-back" data-dm-back aria-label="Gelen kutusuna dön">Geri</button>
                        <div class="av" style="--h:${esc(mh)}"></div>
                        <div class="dm-thread-who">
                          <span>${esc(m.peer)}</span>
                          ${mCh ? `<small>${esc(mCh)}</small>` : ""}
                        </div>
                      </div>
                      <div class="dm-msgs">${
                        thread || `<div class="act-empty">Bu yazışmada henüz mesaj yok</div>`
                      }</div>
                      <footer class="dm-readonly">Salt okunur yazışma geçmişi</footer>
                    </section>
                  </div>`
                  : `<div class="dm-layout is-inbox dm-empty">
                    <div class="dm-inbox">
                      <div class="pending-skel" aria-busy="true">
                        <div class="skel-block"></div>
                        <div class="skel-block short"></div>
                        <div class="skel-block"></div>
                      </div>
                      <p class="pending-lab">Henüz yazışma yok</p>
                    </div>
                  </div>`
            }
            ${storyOverlay}
          </div>
        </div>`;
    }

    function orderStatus(st) {
      const map = {
        yolda: ["yolda", "Yolda"],
        kapida: ["kapida", "Kapıda"],
        "kapıda bekliyor": ["kapida", "Kapıda"],
        siparis: ["siparis", "Sipariş"],
        sipariş: ["siparis", "Sipariş"],
        teslim: ["teslim", "Teslim"],
        kullanildi: ["kullanildi", "Kullanıldı"],
        kullanıldı: ["kullanildi", "Kullanıldı"],
        satildi: ["satildi", "Satıldı"],
        satıldı: ["satildi", "Satıldı"],
      };
      return map[st] || ["siparis", st];
    }

    function parseLedAmt(row) {
      if (row.amount != null) return Number(row.amount) || 0;
      const m = String(row.text || "").match(/([+\−\-]?\d+)/);
      return m ? Number(String(m[1]).replace("−", "-")) : 0;
    }

    function txTitle(row) {
      if (row.title) return row.title;
      if (row.amount != null) return row.text || "Hareket";
      return String(row.text || "")
        .replace(/^[+\−\-]?\d+\s*[·•]\s*/, "")
        .trim() || "Hareket";
    }

    function txDay(row) {
      return row.day || row.t || "Diğer";
    }

    function txKind(row) {
      return row.kind || (parseLedAmt(row) >= 0 ? "is" : "diger");
    }

    const TX_KIND = {
      is: { lab: "İş" },
      yemek: { lab: "Yemek" },
      market: { lab: "Market" },
      kahve: { lab: "Kahve" },
      siparis: { lab: "Sipariş" },
      kira: { lab: "Kira" },
      diger: { lab: "Diğer" },
    };

    function fmtSigned(n) {
      const amt = Number(n) || 0;
      const sign = amt > 0 ? "+" : amt < 0 ? "−" : "";
      return `${sign}${para(Math.abs(amt)).replace(" ₺", "")} ₺`;
    }

    const ECO_FILTERS = [
      ["bugun", "Bugün"],
      ["hafta", "Bu hafta"],
      ["ay", "Bu ay"],
      ["tumu", "Tümü"],
    ];

    function ecoAnchorDate() {
      if (S.todayIso) return S.todayIso;
      const dated = (S.economy || [])
        .map((r) => r.date)
        .filter(Boolean)
        .sort();
      return dated[dated.length - 1] || "2026-12-06";
    }

    function parseISODate(s) {
      const m = String(s || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
      if (!m) return null;
      return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    }

    function ecoMatch(row, filter, anchorStr) {
      if (filter === "tumu") return true;
      const d = parseISODate(row.date);
      const a = parseISODate(anchorStr);
      if (!d || !a) return filter === "tumu";
      if (filter === "bugun") return row.date === anchorStr;
      if (filter === "ay") {
        return d.getFullYear() === a.getFullYear() && d.getMonth() === a.getMonth();
      }
      if (filter === "hafta") {
        const ms = 6 * 24 * 60 * 60 * 1000;
        const start = new Date(a.getTime() - ms);
        return d >= start && d <= a;
      }
      return true;
    }

    function ekonomi() {
      if (S.alive === false) return anit();
      if (S.pending || S.money == null) {
        return `<div class="page-ekonomi"><div class="pending-skel"><p class="pending-lab">Bekliyor</p></div></div>`;
      }
      const rentTone =
        S.rentOverdue > 0 ? "kotu" : S.rentDue <= 5 ? "uyari" : "iyi";
      const debtTone = S.debt > 0 ? "kotu" : "mute";
      const rentCap = 30;
      const rentFill = Math.max(
        0,
        Math.min(100, Math.round((100 * Math.max(0, S.rentDue)) / rentCap))
      );
      const anchor = ecoAnchorDate();
      const allRows = S.economy || [];
      const rows = allRows.filter((r) => ecoMatch(r, ecoFilter, anchor));
      const periodIn = rows.filter((r) => parseLedAmt(r) > 0).reduce((s, r) => s + parseLedAmt(r), 0);
      const periodOut = rows.filter((r) => parseLedAmt(r) < 0).reduce((s, r) => s + parseLedAmt(r), 0);
      const groups = [];
      const map = new Map();
      rows.forEach((row) => {
        const day = txDay(row);
        if (!map.has(day)) {
          const g = { day, items: [] };
          map.set(day, g);
          groups.push(g);
        }
        map.get(day).items.push(row);
      });
      groups.forEach((g) => {
        g.items.sort((a, b) => String(b.time || "").localeCompare(String(a.time || "")));
      });
      const stmt = groups
        .map((g) => {
          const net = g.items.reduce((s, r) => s + parseLedAmt(r), 0);
          const netCls = net >= 0 ? "in" : "out";
          const items = g.items
            .map((row) => {
              const amt = parseLedAmt(row);
              const kind = txKind(row);
              const meta = TX_KIND[kind] || TX_KIND.diger;
              const time = row.time ? row.time : "";
              return `<article class="eco-tx" data-kind="${esc(kind)}">
                <span class="eco-tx-pip" aria-hidden="true"></span>
                <div class="eco-tx-body">
                  <span class="eco-tx-title">${esc(txTitle(row))}</span>
                  <span class="eco-tx-meta">${esc(time ? time + " · " : "")}${esc(meta.lab)}${row.detail ? " · " + esc(row.detail) : ""}</span>
                </div>
                <span class="eco-tx-amt ${amt > 0 ? "in" : amt < 0 ? "out" : ""}">${fmtSigned(amt)}</span>
              </article>`;
            })
            .join("");
          return `<section class="eco-day">
            <h3 class="eco-day-h">
              <strong>${esc(g.day)}</strong>
              <span class="eco-day-net ${netCls}">${fmtSigned(net)}</span>
            </h3>
            ${items}
          </section>`;
        })
        .join("");
      const filters = ECO_FILTERS.map(
        ([id, lab]) =>
          `<button type="button" class="eco-filter ${ecoFilter === id ? "on" : ""}" data-ecofilter="${id}">${esc(lab)}</button>`
      ).join("");
      const orders = (S.orders || [])
        .filter((o) => !o.status || o.status === "yolda" || o.status === "siparis" || o.status === "sipariş" || o.status === "kapida" || o.status === "kapıda bekliyor")
        .map((o) => {
          const [stKey, stLab] = orderStatus(o.status);
          const place = o.place && o.place !== "—" ? ` · ${o.place}` : "";
          return `<div class="eco-order">
            <span class="status-chip" data-st="${esc(stKey)}">${esc(stLab)}</span>
            <div class="eco-order-body">
              <strong>${esc(o.item)}</strong>
              <span>${esc(o.when || "")}${esc(place)}${o.price ? esc(" · " + para(o.price)) : ""}</span>
            </div>
          </div>`;
        })
        .join("");
      const owned = (S.inventory || []).filter((it) => it.status !== "satıldı");
      const sold = (S.inventory || []).filter((it) => it.status === "satıldı");
      const invRows = owned
        .map(
          (it) => `<div class="eco-inv-row">
            <div class="eco-inv-body">
              <strong>${esc(it.item)}</strong>
              <span>${esc(it.place || "—")}${esc(it.since ? " · " + it.since : "")}</span>
            </div>
          </div>`
        )
        .join("");
      const soldRows = sold
        .map(
          (it) => `<div class="eco-inv-row sold">
            <div class="eco-inv-body">
              <strong>${esc(it.item)}</strong>
              <span>Satıldı${esc(it.since ? " · " + it.since : "")}</span>
            </div>
          </div>`
        )
        .join("");
      const sg = S.savingsGoal || null;
      const saveTarget = sg ? Number(sg.target_price != null ? sg.target_price : sg.target) || 0 : 0;
      const saveGoal = sg && saveTarget > 0 ? sg : null;
      const saveItem = saveGoal ? saveGoal.item || saveGoal.label || "Birikim" : "";
      const saved = saveGoal
        ? Math.max(
            0,
            Math.min(
              saveTarget,
              Number.isFinite(Number(saveGoal.saved))
                ? Number(saveGoal.saved)
                : Math.round((saveTarget * (Number(saveGoal.progress) || 0)) / 100)
            )
          )
        : 0;
      const remain = saveGoal ? Math.max(0, saveTarget - saved) : 0;
      const savePct = saveGoal ? Math.max(0, Math.min(100, Math.round((100 * saved) / saveTarget))) : 0;
      const saveBlock = saveGoal
        ? `<div class="eco-block eco-save">
              <div class="section-label">Birikim hedefi</div>
              <div class="eco-save-top">
                <strong>${esc(saveItem)}</strong>
                <span>${para(saveTarget)}</span>
              </div>
              <div class="eco-save-meta">
                <span>Biriken ${para(saved)}</span>
                <span>Kalan ${para(remain)}</span>
              </div>
              <div class="meter money"><i style="width:${esc(savePct)}%"></i></div>
            </div>`
        : `<div class="eco-block eco-save">
              <div class="section-label">Birikim hedefi</div>
              <div class="act-empty">Yok</div>
            </div>`;
      const pastPetRows = (S.pastPets || [])
        .map(
          (p) => `<div class="eco-past-pet">
            <strong>${esc(p.name)}</strong>
            <span>${esc(p.species)}${esc(p.cause ? " · " + p.cause : "")}${
              esc(p.deathDay ? " · " + p.deathDay : "")
            }</span>
          </div>`
        )
        .join("");
      function petBars(p) {
        const rows = [];
        if (p.hunger != null) rows.push(["Tokluk", p.hunger]);
        if (p.affection != null) rows.push(["Sevgi", p.affection]);
        if (!rows.length) {
          return `<div class="meter ${meterClass(p.care)}"><i style="width:${esc(p.care)}%"></i></div>`;
        }
        return `<div class="eco-pet-bars">${rows
          .map(
            ([lab, v]) => `<div class="eco-pet-bar">
              <span>${esc(lab)}</span>
              <div class="meter ${meterClass(v)}"><i style="width:${esc(v)}%"></i></div>
              <b>${esc(v)}</b>
            </div>`
          )
          .join("")}</div>`;
      }
      const pet = S.pet
        ? `<div class="eco-block eco-pet-wrap">
            <div class="section-label">Evcil</div>
            <div class="eco-pet">
              <div class="eco-pet-av" aria-hidden="true"></div>
              <div>
                <div class="eco-pet-top">
                  <strong>${esc(S.pet.name)}</strong>
                  <span class="eco-pet-mood">${esc(S.pet.mood)}</span>
                </div>
                <div class="eco-pet-meta">${esc(S.pet.species)} · ${esc(S.pet.stage)}</div>
                ${petBars(S.pet)}
              </div>
            </div>
            ${
              pastPetRows
                ? `<div class="eco-past-pets"><div class="eco-past-lab">Geçmiş</div>${pastPetRows}</div>`
                : ""
            }
          </div>`
        : `<div class="eco-block eco-pet-wrap">
            <div class="section-label">Evcil</div>
            ${
              pastPetRows
                ? `<div class="act-empty">Yok</div><div class="eco-past-pets"><div class="eco-past-lab">Geçmiş</div>${pastPetRows}</div>`
                : `<div class="act-empty">Yok</div>`
            }
          </div>`;
      const wealthHint =
        S.debt > 0
          ? `Borç düşülünce ${para(S.money - S.debt)}`
          : `Yatırım dahil ${para(S.money + S.invested)}`;
      const g = S.gambling || { sessions: 0, net: 0 };
      const gamTone = g.net < 0 ? "kotu" : g.net > 0 ? "iyi" : "mute";
      const gamBlock = `<div class="eco-block eco-gam" data-tone="${gamTone}">
            <div class="section-label">Kumar özeti</div>
            <div class="eco-gam-row">
              <span>${g.sessions || 0} oturum</span>
              <strong class="${g.net < 0 ? "out" : g.net > 0 ? "in" : ""}">${
                g.sessions ? fmtSigned(g.net) : "yok"
              }</strong>
            </div>
          </div>`;
      return `
        <div class="page-ekonomi">
          <div class="eco-head">
            <div class="eco-balance">
              <span class="eco-lab">Nakit</span>
              <div class="eco-amt">${para(S.money)}</div>
              <div class="eco-hint">${wealthHint}</div>
            </div>
            <div class="eco-debt" data-tone="${debtTone}">
              <span class="eco-lab">Borç</span>
              <div class="eco-amt">${S.debt > 0 ? para(S.debt) : "0 ₺"}</div>
              <div class="eco-hint">Yatırım ${para(S.invested)}</div>
            </div>
            <div class="eco-rent" data-tone="${rentTone}">
              <span class="eco-lab">Kira ödemesi</span>
              <div class="eco-rent-amt">${para(S.rentAmount)}</div>
              <div class="eco-rent-due">${esc(S.rentDue)} gün kaldı</div>
              <div class="meter ${rentTone === "iyi" ? "money" : rentTone === "uyari" ? "warn" : "bad"}"><i style="width:${esc(rentFill)}%"></i></div>
            </div>
          </div>
          <div class="eco-stmt">
            <div class="eco-stmt-head">
              <div>
                <div class="section-label">Para hareketleri</div>
                <div class="eco-stmt-sum">
                  <span class="in">Giren ${fmtSigned(periodIn)}</span>
                  <span class="out">Çıkan ${fmtSigned(periodOut)}</span>
                </div>
              </div>
              <div class="eco-filters" role="toolbar" aria-label="Zaman filtresi">${filters}</div>
            </div>
            <div class="eco-ledger">${stmt || `<div class="act-empty">Bu aralıkta hareket yok</div>`}</div>
          </div>
          <div class="eco-side">
            ${saveBlock}
            ${gamBlock}
            <div class="eco-block eco-inv-wrap">
              <div class="section-label">Envanter</div>
              <div class="panel-scroll eco-inv">
                ${invRows || `<div class="act-empty">Envanter boş</div>`}
                ${soldRows ? `<div class="eco-inv-sold-lab">Satılanlar</div>${soldRows}` : ""}
              </div>
            </div>
            <div class="eco-block eco-orders-wrap">
              <div class="section-label">Yoldaki siparişler</div>
              <div class="panel-scroll eco-orders">${orders || `<div class="act-empty">Yolda sipariş yok</div>`}</div>
            </div>
            <div class="eco-block eco-food-wrap">
              <div class="section-label">Yemek stoğu</div>
              <div class="panel-scroll eco-inv">
                ${
                  (S.foodStock || []).length
                    ? (S.foodStock || [])
                        .map(
                          (f) =>
                            `<div class="eco-inv-row"><div class="eco-inv-body"><strong>${esc(f.item || "Paket yemek")}</strong><span>${esc(f.restaurant || "Mahalle Lokantası")} · ${esc(f.portions || 0)} porsiyon</span></div></div>`
                        )
                        .join("")
                    : `<div class="act-empty">Stokta yemek yok (öğünde dışardan söylenir)</div>`
                }
              </div>
            </div>
            ${pet}
          </div>
        </div>`;
    }

    function kariyer() {
      if (S.alive === false) return anit();
      if (S.pending) {
        return `<div class="page-kariyer"><div class="pending-skel"><p class="pending-lab">Bekliyor</p></div></div>`;
      }
      const chips = identityChipsHtml(S.descriptors, 5);
      const fit =
        S.career && S.career.fitReason
          ? `<p class="kar-fit">${esc(S.career.fitReason)}</p>`
          : "";
      const identityBlock = `<div class="kar-identity">
        <div class="section-label">Kimlik</div>
        <div class="id-paras">${identityParagraphsHtml(S)}</div>
        ${chips ? `<div class="kar-chips">${chips}</div>` : ""}
        ${identityPassionsHtml(S)}
        ${identitySpectrumHtml(S)}
        ${fit}
      </div>`;
      const ageLine =
        S.age != null
          ? `<p class="kar-meta">${esc(S.age)} yaş${S.lifeStage ? " · " + esc(S.lifeStage) : ""}</p>`
          : "";
      const sat =
        S.lifeSatisfaction != null && Number.isFinite(Number(S.lifeSatisfaction))
          ? `<div class="kar-sat">
              <span class="eco-lab">Yaşam memnuniyeti</span>
              <div class="meter ${meterClass(S.lifeSatisfaction)}"><i style="width:${Math.max(0, Math.min(100, S.lifeSatisfaction))}%"></i></div>
              <span class="t-n">${Math.round(S.lifeSatisfaction)}</span>
            </div>`
          : "";
      const C = S.career;
      const careerBlock = C
        ? (() => {
            if (C.status === "unemployed" || C.status === "retired") {
              const retired = C.status === "retired";
              const former = [C.former, C.employer].filter(Boolean).join(" · ");
              const note = retired
                ? "Emekli maaşı alıyor"
                : C.days
                  ? `${C.days}. gün · yeni iş arayışı`
                  : "Yeni iş arayışında";
              return `<div class="kar-id" data-career="${esc(C.status)}">
            <h1 class="kar-title">${esc(C.title)}</h1>
            <p class="kar-meta">${esc(former ? "Önceki: " + former : note)}</p>
            ${former ? `<p class="kar-meta">${esc(note)}</p>` : ""}
            ${ageLine}
            ${sat}
          </div>`;
            }
            const xp = Math.round(
              (100 * C.xp) / Math.max(1, C.next)
            );
            const tierLine = Array.isArray(C.tiers) && C.tiers.length
              ? `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">${C.tiers
                  .map(
                    (tn, idx) =>
                      `<span class="bond-chip ${idx + 1 === C.level ? "title" : ""}" style="${idx + 1 > C.level ? "opacity:.5" : ""}">${idx + 1}. ${esc(tn)}</span>`
                  )
                  .join("")}</div>`
              : "";
            return `<div class="kar-id" data-career="employed">
            <h1 class="kar-title">${esc(C.roleTitle || C.title)}</h1>
            <p class="kar-meta">${esc(C.employer)}${C.field ? " · " + esc(C.field) : ""} · ${esc(C.shift)} vardiya</p>
            ${C.description ? `<p class="kar-meta" style="margin-top:6px;opacity:.9">${esc(C.description)}</p>` : ""}
            ${tierLine}
            ${ageLine}
            ${sat}
            <div class="kar-prog">
              <div class="kar-badge">
                <span class="eco-lab">Kademe</span>
                <span class="kar-lv">${esc(C.level)}</span>
              </div>
              <div>
                <div class="kar-xp-lab">
                  <span>Deneyim</span>
                  <strong>${esc(C.xp)} / ${esc(C.next)}</strong>
                </div>
                <div class="meter"><i style="width:${esc(Math.min(100, xp))}%"></i></div>
              </div>
            </div>
          </div>`;
          })()
        : `<div class="kar-id">${ageLine}${sat}<div class="pending-skel"><p class="pending-lab">Bekliyor</p></div></div>`;
      const done = (S.completedGoals || [])
        .map(
          (g) => `<div class="kar-done-row">
            <strong>${esc(g.title)}</strong>
            <span>${esc(g.day || "")}${esc(g.why ? " · " + g.why : "")}</span>
          </div>`
        )
        .join("");
      const M = S.media || null;
      const mediaItems = [];
      if (M && M.book) {
        const pct = M.book.totalPages
          ? Math.min(100, Math.round((100 * M.book.page) / M.book.totalPages))
          : 0;
        mediaItems.push(`<div class="kar-done-row">
          <strong>Kitap · ${esc(M.book.title)}</strong>
          <span>${esc(M.book.author)}${M.book.totalPages ? ` · ${esc(M.book.page)} / ${esc(M.book.totalPages)} sayfa` : ""}</span>
          ${M.book.totalPages ? `<div class="meter" style="margin-top:4px"><i style="width:${esc(pct)}%"></i></div>` : ""}
        </div>`);
      }
      if (M && M.series) {
        const pct = M.series.totalEpisodes
          ? Math.min(100, Math.round((100 * M.series.episode) / M.series.totalEpisodes))
          : 0;
        mediaItems.push(`<div class="kar-done-row">
          <strong>Dizi · ${esc(M.series.title)}</strong>
          <span>${M.series.genre ? esc(M.series.genre) + " · " : ""}${M.series.totalEpisodes ? `${esc(M.series.episode)} / ${esc(M.series.totalEpisodes)} bölüm` : ""}</span>
          ${M.series.totalEpisodes ? `<div class="meter" style="margin-top:4px"><i style="width:${esc(pct)}%"></i></div>` : ""}
        </div>`);
      }
      if (M && M.music) {
        mediaItems.push(`<div class="kar-done-row">
          <strong>Müzik · ${esc([M.music.artist, M.music.title].filter(Boolean).join(" — "))}</strong>
          <span>${esc([M.music.genre, M.music.day].filter(Boolean).join(" · "))}</span>
        </div>`);
      }
      for (const fb of (M && M.finishedBooks) || []) {
        mediaItems.push(`<div class="kar-done-row">
          <strong>Biten kitap · ${esc(fb.title)}</strong>
          <span>${esc([fb.author, fb.day].filter(Boolean).join(" · "))}</span>
        </div>`);
      }
      for (const fs of (M && M.finishedSeries) || []) {
        mediaItems.push(`<div class="kar-done-row">
          <strong>Biten dizi · ${esc(fs.title)}</strong>
          <span>${esc(fs.day || "")}</span>
        </div>`);
      }
      const mediaBlock = `<div class="kar-media">
        <div class="section-label">Kültür ve hobi</div>
        <div class="panel-scroll">${mediaItems.join("") || `<div class="act-empty">Henüz aktif kitap, dizi veya müzik yok</div>`}</div>
      </div>`;
      return `
        <div class="page-kariyer">
          ${identityBlock}
          ${careerBlock}
          <div class="kar-goal">
            <div class="section-label">Yaşam amacı</div>
            <div class="kar-goal-label">${esc(S.lifeGoal ? S.lifeGoal.label : "Bekliyor")}</div>
            ${S.lifeGoal && S.lifeGoal.why ? `<p class="kar-meta" style="margin:6px 0 8px;opacity:.9">${esc(S.lifeGoal.why)}</p>` : ""}
            ${
              S.lifeGoal
                ? `<div class="meter money"><i style="width:${esc(S.lifeGoal.progress)}%"></i></div>`
                : ""
            }
            ${
              S.lifeGoal && Array.isArray(S.lifeGoal.milestones) && S.lifeGoal.milestones.length
                ? `<ol class="ev-steps" style="margin-top:8px">${S.lifeGoal.milestones
                    .map((ms, idx) => {
                      const ok = !!(S.lifeGoal.milestoneDone && S.lifeGoal.milestoneDone[idx]);
                      return `<li style="${ok ? "color:var(--good)" : "opacity:.82"}">${ok ? "Tamamlandı: " : ""}${esc(ms)}</li>`;
                    })
                    .join("")}</ol>`
                : ""
            }
            ${
              done
                ? `<div class="kar-done"><div class="eco-past-lab">Tamamlananlar</div>${done}</div>`
                : ""
            }
          </div>
          ${mediaBlock}
        </div>`;
    }

    function profil() {
      if (S.alive === false) return anit();
      if (S.pending) {
        return `
          <div class="page-profil">
            <header class="overlay-top">
              <button type="button" data-overlay-close class="overlay-back">Geri</button>
              <h1>Profil</h1>
            </header>
            <div class="pending-skel"><p class="pending-lab">Bekliyor</p></div>
          </div>`;
      }
      const h = hueOf(S.name);
      const descs = (Array.isArray(S.descriptors) ? S.descriptors : [])
        .map((d) => String(d == null ? "" : d).trim())
        .filter(Boolean);
      const descHtml = descs.length
        ? `<ul class="profil-desc" aria-label="Kişilik özeti">${descs
            .map((d) => `<li class="bond-chip title">${esc(d)}</li>`)
            .join("")}</ul>`
        : "";
      const jobLine = careerShortLine(S);
      const wall = (S.wall || [])
        .map(
          (w) =>
            `<article class="profil-wall-item"><strong>${esc(w.who)}</strong><p>${esc(w.text)}</p><time>${esc(w.ago)}</time></article>`
        )
        .join("");
      const posts = (S.feed || [])
        .filter((f) => f.who === S.name)
        .map(
          (f) =>
            `<article class="profil-post"><span class="post-ago">${esc(f.ago || "")}</span><p>${esc(f.caption || "")}</p></article>`
        )
        .join("");
      return `
        <div class="page-profil">
          <header class="overlay-top">
            <button type="button" data-overlay-close class="overlay-back">Geri</button>
            <h1>Profil</h1>
          </header>
          <div class="profil-scroll">
            <div class="profil-hero">
              <div class="profil-av" style="--h:${esc(h)}"></div>
              <div>
                <h2 class="profil-name">${esc(S.name)}</h2>
                <p class="profil-age">${S.age != null ? `${esc(S.age)} yaş${S.lifeStage ? " · " + esc(S.lifeStage) : ""}` : ""}</p>
                <p class="profil-job">${esc(jobLine)}</p>
              </div>
            </div>
            <div class="id-paras profil-paras">${identityParagraphsHtml(S)}</div>
            ${descHtml}
            ${identityPassionsHtml(S)}
            <section class="profil-sec">
              <div class="section-label">Kişilik kutupları</div>
              ${identitySpectrumHtml(S) || `<div class="act-empty">Bekliyor</div>`}
            </section>
            <section class="profil-sec">
              <div class="section-label">Yaşam amacı</div>
              <div class="profil-goal">${esc(S.lifeGoal ? S.lifeGoal.label : "Bekliyor")}</div>
              ${S.lifeGoal && S.lifeGoal.why ? `<p class="kar-meta" style="margin:4px 0 6px;opacity:.9">${esc(S.lifeGoal.why)}</p>` : ""}
              ${
                S.lifeGoal
                  ? `<div class="meter money"><i style="width:${esc(S.lifeGoal.progress)}%"></i></div>`
                  : ""
              }
            </section>
            <section class="profil-sec">
              <div class="section-label">Duvar</div>
              <div class="profil-wall">${wall || `<div class="act-empty">Duvar boş</div>`}</div>
            </section>
            <section class="profil-sec">
              <div class="section-label">Paylaşımlar</div>
              <div class="profil-posts">${posts || `<div class="act-empty">Henüz paylaşım yok</div>`}</div>
            </section>
          </div>
        </div>`;
    }

    function anit() {
      const m = S.memorial;
      if (!m) {
        return `
          <div class="page-anit">
            <header class="overlay-top">
              <button type="button" data-overlay-close class="overlay-back">Geri</button>
              <h1>Anıt</h1>
            </header>
            <div class="pending-skel"><p class="pending-lab">Bekliyor</p></div>
          </div>`;
      }
      const cause = DEATH_CAUSE[m.cause] || m.cause;
      const back =
        overlay === "anit" || castOf(castId)?.alive === false
          ? ""
          : `<button type="button" data-overlay-close class="overlay-back">Geri</button>`;
      return `
        <div class="page-anit">
          <header class="overlay-top">
            ${back}
            <h1>Anıt</h1>
          </header>
          <div class="anit-body">
            <div class="anit-mark" aria-hidden="true"></div>
            <h2 class="anit-name">${esc(S.name)}</h2>
            <p class="anit-meta">${esc(m.date)} · ${esc(m.room)}</p>
            <div class="anit-cause">${esc(cause)}</div>
            <p class="anit-text ${m.text ? "" : "is-pending"}">${esc(m.text || "Bekliyor")}</p>
            <p class="anit-note">OLED’de ölüm odası sahnesi vardır; web yalnız anıtı gösterir.</p>
          </div>
        </div>`;
    }

    function iliski() {
      if (S.alive === false) return anit();
      if (S.pending) {
        return `<div class="page-iliski"><div class="pending-skel"><p class="pending-lab">Bekliyor</p></div></div>`;
      }
      const dmsByPeer = {};
      (S.dms || []).forEach((d) => {
        if (d && d.peer) dmsByPeer[d.peer] = d;
      });
      const bonds = [...(S.bonds || [])].sort((a, b) => b.bond - a.bond);
      const rows = bonds
        .map((b, i) => {
          const v = Math.max(0, Math.min(100, (b.bond + 100) / 2));
          const dm = dmsByPeer[b.peer] || null;
          const msgs = dm && Array.isArray(dm.thread) ? dm.thread : [];
          const lastMsg = msgs.length ? msgs[msgs.length - 1] : null;
          const bondSign = b.bond > 0 ? `+${b.bond}` : `${b.bond}`;
          const title = b.title
            ? `<span class="bond-chip title">${esc(b.title)}</span>`
            : "";
          const conflict = b.conflict
            ? `<span class="bond-chip conflict">Çatışma</span>`
            : "";
          const note = b.note
            ? `<p class="bond-note">${esc(b.note)}</p>`
            : "";
          const dmSummary = lastMsg
            ? `<p class="bond-note" style="opacity:.85">Son mesaj (${esc(lastMsg.t || dm.when || "")} · ${msgs.length} mesaj): “${esc(String(lastMsg.text || "").slice(0, 120))}”</p>`
            : `<p class="bond-note" style="opacity:.6">Henüz doğrudan mesaj yok</p>`;
          const topics = (b.topics || [])
            .slice(0, 3)
            .map((t) => `<li>${esc(t)}</li>`)
            .join("");
          const topicsHtml = topics
            ? `<ul class="bond-topics" aria-label="Açık konular">${topics}</ul>`
            : "";
          return `<div class="bond-card ${b.conflict ? "conflict" : ""}">
            <div class="av" style="--h:${hueOf(b.peer, 40 + i * 50)}"></div>
            <div>
              <div class="bond-card-top">
                <strong>${esc(b.peer)}</strong>
                <span class="bond-chip">${esc(b.stage)}</span>
                <span class="bond-chip">Bağ ${esc(bondSign)}</span>
                ${title}
                ${conflict}
              </div>
              ${note}
              ${dmSummary}
              ${topicsHtml}
              <div class="meter ${b.conflict ? "bad" : ""}"><i style="width:${esc(v)}%"></i></div>
            </div>
          </div>`;
        })
        .join("");
      return `
        <div class="page-iliski">
          <div class="section-label">Bağlar</div>
          <div class="bond-panel panel-scroll">${rows || `<div class="act-empty">Bağ yok</div>`}</div>
        </div>`;
    }

    function anilar() {
      if (S.alive === false) return anit();
      if (S.pending) {
        return `<div class="page-anilar"><div class="pending-skel"><p class="pending-lab">Bekliyor</p></div></div>`;
      }
      const order = ["yıl", "hafta", "yansıma", "dönüm"];
      const labs = { yıl: "Yıllık bölümler", hafta: "Haftalık özetler", yansıma: "Yansımalar", dönüm: "Dönüm noktaları" };
      const layerData = { yıl: "yil", hafta: "hafta", yansıma: "yansima", dönüm: "donum" };
      const mem = S.memories || [];
      const head = `<header class="memo-top">
          <div class="section-label">Anılar</div>
          <p class="memo-intro">Anılar, yaşananların damıtılmış hâli: yıllık bölümler, haftalık özetler, önemli olaylardan çıkarılan yansımalar ve hayatı değiştiren dönüm noktaları. Gün içi tam döküm için Gün içi akış sekmesine bakın.</p>
        </header>`;
      if (!mem.length) {
        return `
          <div class="page-anilar">
            ${head}
            <div class="memo-pending">Henüz damıtılmış anı yok. Haftalar geçtikçe özetler ve dönüm noktaları burada birikir.</div>
          </div>`;
      }
      const by = {};
      mem.forEach((m) => {
        const k = m.kind === "milestone" ? "dönüm" : m.kind === "weekly" ? "hafta" : m.kind === "reflection" ? "yansıma" : "yıl";
        (by[k] || (by[k] = [])).push(m);
      });
      const layers = order
        .filter((k) => by[k] && by[k].length)
        .map((k) => {
          const items = by[k]
            .map(
              (m) =>
                `<article class="memo-item"><time>${esc(m.day)}</time>${
                  m.title ? `<h3 class="memo-title">${esc(m.title)}</h3>` : ""
                }<p>${esc(m.text)}</p></article>`
            )
            .join("");
          return `<section class="memo-col" data-layer="${layerData[k]}">
            <h2 class="memo-layer-h">${esc(labs[k])}</h2>
            <div class="memo-rail">${items}</div>
          </section>`;
        })
        .join("");
      return `
        <div class="page-anilar">
          ${head}
          <div class="memo-stack panel-scroll">${layers}</div>
        </div>`;
    }

    function dunya() {
      const weather = (S.world || []).find((w) => w.kind === "hava");
      const calendar = S.calendar || {};
      const weekend = calendar.weekend
        ? `<span class="world-pip">Hafta sonu</span>`
        : "";
      const holiday = calendar.holiday
        ? `<span class="world-pip">${esc(calendar.holiday)}</span>`
        : "";
      const weatherHtml = weather
        ? `<span class="weather">${esc(weather.text)}</span>`
        : `<span class="weather is-pending">Bekliyor</span>`;

      const weekly = S.weeklyEvent || null;
      const daily = S.dailyBulletin || null;
      const chips = (list) =>
        (list || [])
          .map((c) => `<span class="world-pip">${esc(c)}</span>`)
          .join("");

      let weeklyHtml;
      if (!weekly) {
        weeklyHtml = `<div class="world-hero is-empty"><div class="section-label">Bu haftanın olayı</div><div class="memo-pending">Haftalık olay henüz yok</div></div>`;
      } else if (weekly.pending) {
        weeklyHtml = `<div class="world-hero is-pending"><div class="section-label">Bu haftanın olayı</div><div class="memo-pending">Bekliyor</div></div>`;
      } else {
        weeklyHtml = `<div class="world-hero">
            <div class="section-label">Bu haftanın olayı</div>
            <h3 class="world-hero-title">${esc(weekly.headline)}</h3>
            <p class="world-hero-body">${esc(weekly.body)}</p>
            <div class="world-chips">${chips(weekly.chips)}</div>
          </div>`;
      }

      let dailyHtml;
      if (!daily) {
        dailyHtml = `<div class="world-daily is-empty"><div class="section-label">Bugünün gazetesi</div><div class="memo-pending">Bekliyor</div></div>`;
      } else if (daily.pending) {
        dailyHtml = `<div class="world-daily is-pending"><div class="section-label">Bugünün gazetesi</div><div class="memo-pending">Bekliyor</div></div>`;
      } else {
        dailyHtml = `<div class="world-daily">
            <div class="section-label">Bugünün gazetesi</div>
            <h3 class="world-daily-title">${esc(daily.headline)}</h3>
            <p class="world-daily-body">${esc(daily.body)}</p>
            <div class="world-chips">${chips(daily.chips)}</div>
          </div>`;
      }

      const recent = S.recentNews || [];
      const recentHtml = recent.length
        ? recent
            .map(
              (w) =>
                `<div class="world-ev" data-kind="${esc(w.kind || "haber")}">
                  <span class="tag">${esc(w.kind === "haftalik" ? "Haftalık" : "Haber")}</span>
                  <span class="body">${esc(w.text)}</span>
                </div>`
            )
            .join("")
        : `<div class="memo-pending">Henüz arşiv yok</div>`;

      return `
        <div class="page-dunya">
          <div class="world-atmo">
            <span class="season">${esc(calendar.season)}</span>
            ${weatherHtml}
            ${weekend}
            ${holiday}
          </div>
          ${weeklyHtml}
          ${dailyHtml}
          <div class="world-events-wrap">
            <div class="section-label">Son günler</div>
            <div class="panel-scroll"><div class="world-events">${recentHtml}</div></div>
          </div>
        </div>`;
    }

    const pages = {
      ana,
      gunluk,
      desp,
      ekonomi,
      kariyer,
      iliski,
      anilar,
      dunya,
      profil,
      anit,
      hubHata,
    };

    function castPanel() {
      if (!castOpen) return "";
      const rows = CAST.map((c) => {
        const on = c.id === castId ? "on" : "";
        const dead = c.alive ? "" : "dead";
        const status = c.alive ? "" : `<span class="cast-dead">Vefat</span>`;
        return `
          <button type="button" class="cast-row ${on} ${dead}" data-cast="${esc(c.id)}">
            <span class="cast-av" style="--h:${esc(c.hue)}"></span>
            <span class="cast-name">${esc(c.name)}</span>
            ${status}
          </button>`;
      }).join("");
      const profileBtn = S.alive
        ? `<button type="button" class="cast-action" data-open-profil>Profili aç</button>`
        : `<button type="button" class="cast-action" data-open-anit>Anıtı aç</button>`;
      return `
        <button type="button" class="cast-backdrop" data-cast-close aria-label="Kapat"></button>
        <div class="cast-panel" role="dialog" aria-modal="true" aria-label="Desp seçimi">
          <div class="cast-panel-h">
            <span>Desp seç</span>
            <button type="button" data-cast-close aria-label="Kapat">Kapat</button>
          </div>
          <div class="cast-list">${rows}</div>
          <div class="cast-actions">${profileBtn}</div>
          <p class="cast-hint">Yalnız bağlam — müdahale yok</p>
        </div>`;
    }

    const SCROLL_SEL =
      ".act-scroll,.j-scroll,.desp-scroll,.dm-inbox,.dm-msgs,.panel-scroll,.profil-scroll,.eco-ledger,.view";
    function captureScroll() {
      const out = [];
      root.querySelectorAll(SCROLL_SEL).forEach((el, i) => {
        if (el.scrollTop > 0)
          out.push([el.className + "#" + i, el.scrollTop]);
      });
      return out;
    }
    function restoreScroll(saved) {
      if (!saved || !saved.length) return;
      const map = new Map(saved);
      root.querySelectorAll(SCROLL_SEL).forEach((el, i) => {
        const v = map.get(el.className + "#" + i);
        if (v != null) el.scrollTop = v;
      });
    }

    function render(keepScroll) {
      const scrollSaved = keepScroll === true ? captureScroll() : null;
      if (tab === "desp") markDmsSeen();
      const hasDm = hasUnseenDm();
      const deviceOn = S.deviceOnline ? "1" : "0";
      const deviceLab = S.deviceOnline ? "Cihaz açık" : "Cihaz kapalı";
      const viewKey = effectiveTab();
      const viewFn = pages[viewKey] || ana;
      const brandHue = castOf(castId)?.hue ?? hueOf(S.name);
      root.innerHTML = `
        <aside class="rail">
          <button type="button" class="rail-brand" data-cast-toggle title="${esc(S.name)} · Desp seç" style="--h:${brandHue}" aria-expanded="${castOpen ? "true" : "false"}">${esc(S.name.slice(0, 2).toUpperCase())}</button>
          <div class="rail-sep" aria-hidden="true"></div>
          <div class="rail-meta">
            <div class="money">${moneyLabel()}</div>
            <div class="clock">${esc(S.gameClock)}</div>
            <div class="device" data-on="${deviceOn}">${deviceLab}</div>
          </div>
          <nav class="rail-nav" aria-label="Sayfalar">
            ${NAV.map(([id, lab, ico]) =>
              navBtn(id, lab, ico, tab === id && !overlay, id === "desp" && hasDm)
            ).join("")}
          </nav>
        </aside>
        <div class="stage">
          <header class="desk-top">
            <div class="desk-top-l">
              <span class="desk-brand">DESP</span>
              <span class="desk-sep" aria-hidden="true">|</span>
              <button type="button" class="desk-name" data-cast-toggle>${esc(S.name)} <span class="desk-chev" aria-hidden="true">▾</span></button>
            </div>
            <div class="desk-top-r">
              ${
                tab === "desp" && !overlay
                  ? `<div class="desk-seg" role="tablist" aria-label="DESP modu">
                      <button type="button" data-mode="akis" class="desk-seg-btn ${despMode === "akis" ? "on" : ""}">Akış</button>
                      <button type="button" data-mode="yazisma" class="desk-seg-btn ${despMode === "yazisma" ? "on" : ""} ${hasDm ? "has-new" : ""}">Mesajlar</button>
                    </div>`
                  : ""
              }
              <span class="money">${moneyLabel()}</span>
              <span class="clock">${esc(S.gameClock)}</span>
              <span class="device" data-on="${deviceOn}">${deviceLab}</span>
            </div>
          </header>
          <header class="mobile-top">
            <button type="button" class="name name-btn" data-cast-toggle>${esc(S.name)}</button>
            <div class="meta">
              <div class="money">${moneyLabel()}</div>
              <div class="clock">${esc(S.gameClock)}</div>
              <div class="device" data-on="${deviceOn}">${deviceLab}</div>
            </div>
          </header>
          ${
            hubNote
              ? `<div class="hub-banner" role="alert">${esc(hubNote)}</div>`
              : ""
          }
          <main class="view">${viewFn()}</main>
          <nav class="mobile-nav" aria-label="Sayfalar">
            ${NAV.map(([id, lab, ico]) =>
              navBtn(id, lab, ico, tab === id && !overlay, id === "desp" && hasDm)
            ).join("")}
          </nav>
          ${castPanel()}
        </div>`;

      root.querySelectorAll("[data-tab]").forEach((b) => {
        b.addEventListener("click", () => {
          tab = b.dataset.tab;
          overlay = null;
          castOpen = false;
          if (tab !== "desp") storyIdx = null;
          if (S.alive === false && !SHARED_TABS.has(tab)) overlay = "anit";
          render();
        });
      });
      root.querySelectorAll("[data-cast-toggle]").forEach((b) => {
        b.addEventListener("click", () => {
          castOpen = !castOpen;
          render();
        });
      });
      root.querySelectorAll("[data-cast-close]").forEach((b) => {
        b.addEventListener("click", () => {
          castOpen = false;
          render();
        });
      });
      root.querySelectorAll("[data-cast]").forEach((b) => {
        b.addEventListener("click", () => {
          loadCast(b.dataset.cast);
          render();
        });
      });
      root.querySelectorAll("[data-open-profil]").forEach((b) => {
        b.addEventListener("click", () => {
          castOpen = false;
          overlay = "profil";
          render();
        });
      });
      root.querySelectorAll("[data-open-anit]").forEach((b) => {
        b.addEventListener("click", () => {
          castOpen = false;
          overlay = "anit";
          render();
        });
      });
      root.querySelectorAll("[data-overlay-close]").forEach((b) => {
        b.addEventListener("click", () => {
          overlay = null;
          render();
        });
      });
      root.querySelectorAll("[data-mode]").forEach((b) => {
        b.addEventListener("click", () => {
          despMode = b.dataset.mode;
          storyIdx = null;
          if (despMode !== "yazisma") dmThreadOpen = false;
          render();
        });
      });
      root.querySelectorAll("[data-i]").forEach((b) => {
        b.addEventListener("click", () => {
          dm = Number(b.dataset.i);
          dmThreadOpen = true;
          render();
        });
      });
      root.querySelectorAll("[data-dm-back]").forEach((b) => {
        b.addEventListener("click", () => {
          dmThreadOpen = false;
          render();
        });
      });
      root.querySelectorAll("[data-story]").forEach((b) => {
        b.addEventListener("click", () => {
          const i = Number(b.dataset.story);
          storyIdx = i;
          if (S.stories && S.stories[i]) S.stories[i].seen = true;
          render();
        });
      });
      root.querySelectorAll("[data-story-close]").forEach((b) => {
        b.addEventListener("click", () => {
          storyIdx = null;
          render();
        });
      });
      const storyView = root.querySelector(".story-view");
      if (storyView) {
        storyView.addEventListener("click", (e) => {
          if (e.target === storyView) {
            storyIdx = null;
            render();
          }
        });
      }
      root.querySelectorAll("[data-jmode]").forEach((b) => {
        b.addEventListener("click", () => {
          gunlukMode = b.dataset.jmode;
          render();
        });
      });
      root.querySelectorAll("[data-jfilter]").forEach((b) => {
        b.addEventListener("click", () => {
          gunlukFilter = b.dataset.jfilter;
          render();
        });
      });
      root.querySelectorAll("[data-ecofilter]").forEach((b) => {
        b.addEventListener("click", () => {
          ecoFilter = b.dataset.ecofilter;
          render();
        });
      });
      root.querySelectorAll("[data-retry]").forEach((b) => {
        b.addEventListener("click", () => loadCast(castId));
      });
      restoreScroll(scrollSaved);
    }

    function carrySeen(prev, next) {
      const seen = new Set(
        (prev || [])
          .filter((x) => x && x.seen)
          .map((x) => [x.who, x.text, x.image_url].join("|"))
      );
      (next || []).forEach((x) => {
        if (x && seen.has([x.who, x.text, x.image_url].join("|"))) x.seen = true;
      });
    }

    /* Canlı poll: yeni paket gelir; seçili desp / sekme / kip korunur. */
    function update(bundle) {
      if (!live || !bundle) return Promise.resolve();
      shared = bundle;
      CAST = bundle.cast || CAST;
      if (!CAST.some((c) => c.id === castId)) {
        castId = bundle.primaryId || (CAST[0] && CAST[0].id) || castId;
      }
      const wantedId = castId;
      const row = castOf(wantedId);
      let next;
      if (wantedId === bundle.primaryId && bundle.primary) {
        next = Promise.resolve(bundle.primary);
      } else if (row && row.alive === false) {
        next = Promise.resolve(window.DESP_deadShell(row, bundle));
      } else if (typeof opts.reloadAgent === "function") {
        next = Promise.resolve(opts.reloadAgent(wantedId, bundle));
      } else {
        next = Promise.resolve(S);
      }
      return next.then(
        (data) => {
          if (castId !== wantedId || !data) return;
          const sig = JSON.stringify([data, CAST]);
          const wasDown = !!(S && S.hubError);
          if (sig === lastSig && !hubNote && !wasDown) return;
          lastSig = sig;
          hubNote = null;
          const curPeer = S.dms && S.dms[dm] ? S.dms[dm].peer : null;
          carrySeen(S.stories, data.stories);
          const wasAlive = S.alive !== false;
          S = data;
          if (curPeer && Array.isArray(S.dms)) {
            const k = S.dms.findIndex((d) => d.peer === curPeer);
            if (k >= 0) dm = k;
          }
          if (Array.isArray(S.dms) && dm >= S.dms.length) dm = 0;
          if (storyIdx != null && !(S.stories && S.stories[storyIdx])) {
            storyIdx = null;
          }
          if (S.alive === false && wasAlive && !SHARED_TABS.has(tab)) {
            overlay = "anit";
            tab = "ana";
          }
          render(true);
        },
        (err) => setHubError(err)
      );
    }

    function setHubError(err) {
      if (err) console.warn("DESP quiet poll", err);
      /* Son bilinen yaşam kalsın; kullanıcıya altyapı değil, sessizlik */
      hubNote = "Şu an sessiz — son görünen yaşam duruyor.";
      render(true);
    }

    render();
    return {
      update,
      setHubError,
      getCastId: () => castId,
      getTab: () => tab,
    };
  };
})();
