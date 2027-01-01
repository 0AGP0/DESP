/* DESP Yerleşik Yönetim Paneli */
(function () {
  const TOKEN_KEY = "desp_hub_token";
  const POLL_MS = 5000;

  const NEED_TR = {
    hunger: "Tokluk",
    energy: "Enerji",
    hygiene: "Temizlik",
    bladder: "Mesane",
    fun: "Eğlence",
    social: "Sosyallik",
  };

  const ROOM_TR = {
    Bedroom: "Yatak odası",
    Living: "Salon",
    Bath: "Banyo",
    Hall: "Hol",
    Yatak: "Yatak odası",
    Salon: "Salon",
    Banyo: "Banyo",
    Hol: "Hol",
    Mutfak: "Mutfak",
  };

  const ORDER_STATE_TR = {
    yolda: "Yolda",
    kapida: "Kapıda",
    teslim: "Teslim edildi",
    yendi: "Yendi",
    arsiv: "Arşivlendi",
    kullanildi: "Kullanıldı",
    satildi: "Satıldı",
    ordered: "Sipariş verildi",
    pending: "Hazırlanıyor",
    in_transit: "Yolda",
    delivered: "Teslim edildi",
    used: "Kullanıldı",
    sold: "Satıldı",
    consumed: "Tüketildi",
  };

  const STATUS_META = {
    active: { label: "Yaşıyor", cls: "is-teal" },
    pending_setup: { label: "Kurulum bekliyor", cls: "is-amber" },
    empty: { label: "Boş slot", cls: "is-slate" },
    dead: { label: "Vefat", cls: "is-coral" },
    reborn: { label: "Yeniden doğdu", cls: "is-slate" },
  };

  const INTENT_TR = {
    uyu: "Uyuyor",
    sleep: "Uyuyor",
    nap: "Kestiriyor",
    kestir: "Kestiriyor",
    uyanma: "Uyanıyor",
    dinlen: "Dinleniyor",
    idle: "Boşta",
    mola: "Mola veriyor",
    ev_huzur: "Evde dinleniyor",
    ye: "Yemek yiyor",
    eat: "Yemek yiyor",
    meal: "Yemek yiyor",
    kahvalti: "Kahvaltı yapıyor",
    oglen_yemegi: "Öğle yemeği yiyor",
    aksam_yemegi: "Akşam yemeği yiyor",
    kahve: "Kahve içiyor",
    calis: "Çalışıyor",
    calisma: "Çalışıyor",
    is: "Çalışıyor",
    work: "Çalışıyor",
    pc_surf: "Bilgisayarda geziniyor",
    surf: "Bilgisayarda geziniyor",
    sosyal: "Sohbet ediyor",
    social: "Sohbet ediyor",
    chat: "Mesajlaşıyor",
    mesajlasma: "Mesajlaşıyor",
    dus: "Temizleniyor",
    bath: "Temizleniyor",
    banyo: "Temizleniyor",
    hijyen: "Temizleniyor",
    hygiene: "Temizleniyor",
    giyinme: "Giyiniyor",
    eglence: "Eğleniyor",
    fun: "Eğleniyor",
    hobi: "Hobiyle ilgileniyor",
    kitap: "Kitap okuyor",
    zihin: "Kafa dinliyor",
    muzik: "Müzik dinliyor",
    tv: "Televizyon izliyor",
    oyun: "Oyun oynuyor",
    disari: "Dışarıda",
    out: "Dışarıda",
    evcil: "Evcil hayvanla ilgileniyor",
    pet: "Evcil hayvanla ilgileniyor",
    bakim: "Ev işleriyle ilgileniyor",
    toparlanma: "Evi topluyor",
    tidy: "Evi topluyor",
    gunluk: "Günlük yazıyor",
  };

  function formatNowDoing(nd) {
    if (!nd) return "—";
    if (typeof nd === "string") return nd;
    if (window.DESP_API && typeof window.DESP_API.intentTr === "function") {
      return window.DESP_API.intentTr(nd.intent, nd.atoms, nd.place);
    }
    const key = String(nd.intent || "").toLowerCase();
    return INTENT_TR[key] || (nd.intent ? String(nd.intent) : "Boşta");
  }

  const state = {
    token: "",
    overview: null,
    filter: "all",
    search: "",
    revealedPins: new Set(),
    drawerId: null,
    drawerTab: "summary",
    detailCache: null,
    timer: null,
    toastTimer: null,
  };

  const el = {
    gate: document.getElementById("admin-gate"),
    app: document.getElementById("admin-app"),
    loginForm: document.getElementById("admin-login-form"),
    tokenInput: document.getElementById("admin-token-input"),
    remember: document.getElementById("admin-remember"),
    loginErr: document.getElementById("admin-login-err"),
    loginBtn: document.getElementById("admin-login-btn"),
    clock: document.getElementById("adm-clock"),
    btnRefresh: document.getElementById("btn-refresh"),
    btnNewSlot: document.getElementById("btn-new-slot"),
    btnLogout: document.getElementById("btn-logout"),
    valHealth: document.getElementById("val-health"),
    subHealth: document.getElementById("sub-health"),
    valBudget: document.getElementById("val-budget"),
    barBudget: document.getElementById("bar-budget"),
    subBudget: document.getElementById("sub-budget"),
    valChars: document.getElementById("val-chars"),
    subChars: document.getElementById("sub-chars"),
    valDevices: document.getElementById("val-devices"),
    subDevices: document.getElementById("sub-devices"),
    search: document.getElementById("adm-search"),
    tbody: document.getElementById("adm-tbody"),
    mobileList: document.getElementById("adm-mobile-list"),
    empty: document.getElementById("adm-empty"),
    drawerBackdrop: document.getElementById("drawer-backdrop"),
    drawer: document.getElementById("adm-drawer"),
    drawerTitle: document.getElementById("drawer-title"),
    drawerSub: document.getElementById("drawer-sub"),
    drawerClose: document.getElementById("drawer-close"),
    drawerBody: document.getElementById("drawer-body"),
    modalBackdrop: document.getElementById("modal-backdrop"),
    modal: document.getElementById("new-slot-modal"),
    modalClose: document.getElementById("modal-close"),
    modalCancel: document.getElementById("modal-cancel"),
    newSlotForm: document.getElementById("new-slot-form"),
    newSlotUser: document.getElementById("new-slot-user"),
    newSlotPin: document.getElementById("new-slot-pin"),
    newSlotErr: document.getElementById("new-slot-err"),
    newSlotSubmit: document.getElementById("new-slot-submit"),
    toast: document.getElementById("adm-toast"),
  };

  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function showToast(msg) {
    if (state.toastTimer) clearTimeout(state.toastTimer);
    el.toast.textContent = msg;
    el.toast.hidden = false;
    state.toastTimer = setTimeout(function () {
      el.toast.hidden = true;
    }, 3200);
  }

  function fmtMinute(m) {
    if (m == null || isNaN(m)) return "--:--";
    const hh = String(Math.floor(Number(m) / 60) % 24).padStart(2, "0");
    const mm = String(Math.floor(Number(m) % 60)).padStart(2, "0");
    return hh + ":" + mm;
  }

  function fmtMoney(n) {
    return Number(n || 0).toLocaleString("tr-TR") + " ₺";
  }

  function fmtAgo(iso) {
    if (!iso) return "Hiç bağlanmadı";
    const ts = Date.parse(iso);
    if (isNaN(ts)) return iso;
    const sec = Math.max(0, Math.round((Date.now() - ts) / 1000));
    if (sec < 60) return sec + " sn önce";
    const min = Math.round(sec / 60);
    if (min < 60) return min + " dk önce";
    const hr = Math.round(min / 60);
    if (hr < 48) return hr + " sa önce";
    return Math.round(hr / 24) + " gün önce";
  }

  function barTone(val) {
    const n = Number(val || 0);
    if (n < 35) return "is-bad";
    if (n < 55) return "is-warn";
    return "";
  }

  function getSavedToken() {
    try {
      return (
        window.sessionStorage.getItem(TOKEN_KEY) ||
        window.localStorage.getItem(TOKEN_KEY) ||
        ""
      ).trim();
    } catch (_) {
      return "";
    }
  }

  function saveToken(token, remember) {
    state.token = token;
    try {
      window.sessionStorage.setItem(TOKEN_KEY, token);
      if (remember) window.localStorage.setItem(TOKEN_KEY, token);
      else window.localStorage.removeItem(TOKEN_KEY);
    } catch (_) {}
  }

  function clearToken() {
    state.token = "";
    try {
      window.sessionStorage.removeItem(TOKEN_KEY);
      window.localStorage.removeItem(TOKEN_KEY);
    } catch (_) {}
  }

  async function api(path, opts) {
    const headers = Object.assign(
      { Authorization: "Bearer " + state.token },
      (opts && opts.headers) || {}
    );
    const res = await fetch(path, Object.assign({}, opts || {}, { headers: headers }));
    const body = await res.json().catch(function () { return {}; });
    if (res.status === 401) {
      const err = new Error(body.message || "Yönetici yetkisi geçersiz.");
      err.status = 401;
      throw err;
    }
    if (!res.ok) {
      const err = new Error(body.message || body.error || "İşlem tamamlanamadı.");
      err.status = res.status;
      err.body = body;
      throw err;
    }
    return body;
  }

  function buildShareMessage(slot) {
    const host = (state.overview && state.overview.public_host) || location.host;
    const base = /^https?:\/\//.test(host) ? host : "https://" + host;
    if (slot.status === "active" && slot.name) {
      return (
        "DESP giriş bilgilerin:\n" +
        "Adres: " + base + "\n" +
        "Desp adı: " + slot.name + "\n" +
        "4 haneli şifre: " + (slot.portal_pin || "—")
      );
    }
    if (slot.setup_code) {
      return (
        "DESP kurulum bilgilerin:\n" +
        "Adres: " + base + "\n" +
        "Kurulum kodu: " + slot.setup_code + "\n" +
        "\"Yeni DESP cihazı kur\" düğmesine basıp bu kodu gir."
      );
    }
    return (
      "DESP giriş bilgilerin:\n" +
      "Adres: " + base + "\n" +
      "Kullanıcı adı: " + (slot.portal_user || "—") + "\n" +
      "4 haneli şifre: " + (slot.portal_pin || "—")
    );
  }

  async function copyText(text, okMsg) {
    try {
      await navigator.clipboard.writeText(text);
      showToast(okMsg || "Panoya kopyalandı.");
    } catch (_) {
      window.prompt("Kopyalamak için seç:", text);
    }
  }

  function filteredSlots() {
    const slots = (state.overview && state.overview.slots) || [];
    const q = state.search.trim().toLocaleLowerCase("tr-TR");
    return slots.filter(function (s) {
      if (state.filter === "living" && s.status !== "active") return false;
      if (state.filter === "pending" && s.status !== "pending_setup") return false;
      if (state.filter === "empty" && s.status !== "empty") return false;
      if (state.filter === "offline" && !(s.device_id && !s.device_online)) return false;
      if (!q) return true;
      const hay = [
        s.name,
        s.agent_id,
        s.portal_user,
        s.device_id,
        s.pending_device_id,
        s.setup_code,
        s.career_title,
      ]
        .filter(Boolean)
        .join(" ")
        .toLocaleLowerCase("tr-TR");
      return hay.indexOf(q) >= 0;
    });
  }

  const inviteList = document.getElementById("invites");
  const inviteForm = document.getElementById("invite-form");

  function renderInvites(items) {
    const html = items.map((item, index) => {
      const pending = item.status === "pending";
      const used = item.status === "used";
      const title = item.label || "Davet " + (items.length - index);
      const status = pending ? "Bekliyor" : used ? "Kullanıldı · " + item.name : "İptal edildi";
      return '<div class="invite-row"><div><strong>' + esc(title) + '</strong>' +
        '<div class="adm-card-sub">' + esc(status) + '</div></div>' +
        (pending ? '<button class="adm-btn adm-btn-sm" data-invite-copy="' + esc(item.id) + '">Kopyala</button>' +
          '<button class="adm-btn adm-btn-sm adm-btn-danger" data-invite-cancel="' + esc(item.id) + '">İptal et</button>'
          : used ? '<button class="adm-btn adm-btn-sm" data-inspect="' + esc(item.agent_id) +
            '">Karakteri görüntüle</button>' : "") + '</div>';
    }).join("");
    if (inviteList.innerHTML !== html) inviteList.innerHTML = html;
  }

  async function changeInvite(payload, button) {
    button.disabled = true;
    try {
      await api("/api/admin/invites", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
      });
      if (payload.action === "create") inviteForm.reset();
      showToast(payload.action === "create" ? "Davet hazır. Bağlantıyı listeden kopyalayabilirsin." : "Davet iptal edildi.");
      await refreshOverview(true);
    } catch (err) {
      showToast(err.message);
    } finally {
      button.disabled = false;
    }
  }

  inviteForm.addEventListener("submit", function (ev) {
    ev.preventDefault();
    changeInvite({ action: "create", label: inviteForm.elements.label.value.trim() }, inviteForm.querySelector("button"));
  });
  inviteList.addEventListener("click", function (ev) {
    const { inviteCopy, inviteCancel } = ev.target.dataset;
    if (inviteCopy) {
      const item = state.overview.invites.find(i => i.id === inviteCopy);
      if (!item || !item.token) return;
      const host = state.overview.public_host || location.host;
      const base = /^https?:/.test(host) ? host : "https://" + host;
      copyText(new URL("/#invite=" + encodeURIComponent(item.token), base).href, "Davet bağlantısı kopyalandı.");
    } else if (inviteCancel && window.confirm("Bu davet bağlantısı geçersiz olacak. İptal edilsin mi?")) {
      changeInvite({ action: "cancel", id: inviteCancel }, ev.target);
    }
  });

  function renderSummary() {
    const ov = state.overview;
    if (!ov) return;
    renderInvites(ov.invites || []);
    const h = ov.health || {};
    const b = ov.budget || {};
    const sum = ov.summary || {};

    el.clock.textContent =
      (h.game_day || "—") + " · " + fmtMinute(h.game_minute) +
      (h.offline ? " (Çevrimdışı test)" : "");

    const hasErr = !!h.last_tick_error;
    el.valHealth.textContent = hasErr ? "Uyarı var" : "Çalışıyor";
    el.valHealth.style.color = hasErr ? "var(--adm-coral)" : "var(--adm-teal)";
    el.subHealth.textContent = hasErr
      ? "Son hata: " + String(h.last_tick_error).slice(0, 80)
      : "Son güncelleme: " + fmtAgo(h.last_tick_iso);

    const used = Number(b.requests != null ? b.requests : (b.used || 0));
    const limit = Math.max(1, Number(b.limit || 1));
    const pct = Math.min(100, Math.round((used / limit) * 100));
    el.valBudget.textContent = used + " / " + limit;
    el.barBudget.style.width = pct + "%";
    el.barBudget.className =
      "adm-bar-fill" + (pct >= 90 ? " is-bad" : pct >= 70 ? " is-warn" : "");
    el.subBudget.textContent = "Kalan: " + Math.max(0, limit - used) + " çağrı (" + (b.pacific_day || b.day || "bugün") + ")";

    const aliveCount = Number(sum.alive_count || 0);
    const pendingCount = Number(sum.pending_count || 0);
    const emptyCount = Number(sum.empty_count || 0);
    const deadCount = Number(sum.dead_count || 0);
    const onlineDev = Number(sum.online_devices || 0);
    const boundDev = Number(sum.bound_devices || 0);
    const offlineDev = Math.max(0, boundDev - onlineDev);

    el.valChars.textContent = aliveCount + " yaşıyor";
    el.subChars.textContent =
      pendingCount + " kurulum bekliyor · " +
      emptyCount + " boş · " + deadCount + " vefat";

    el.valDevices.textContent = onlineDev + " / " + boundDev;
    el.subDevices.textContent =
      offlineDev > 0
        ? offlineDev + " cihaz çevrimdışı"
        : (boundDev > 0 ? "Bağlı tüm cihazlar çevrimiçi" : "Henüz bağlı cihaz yok");
    if (ov.firmware && boundDev) {
      const version = ov.firmware.fw;
      const confirmed = ov.slots.filter(s => s.device_id && s.device_fw === version).length;
      el.subDevices.textContent += " · " + version + " bildiren " + confirmed + "/" + boundDev;
    }

    document.getElementById("cnt-all").textContent = String((ov.slots || []).length);
    document.getElementById("cnt-living").textContent = String(aliveCount);
    document.getElementById("cnt-pending").textContent = String(pendingCount);
    document.getElementById("cnt-empty").textContent = String(emptyCount);
    document.getElementById("cnt-offline").textContent = String(offlineDev);
  }

  function renderMiniBar(label, val) {
    const n = Math.max(0, Math.min(100, Math.round(Number(val || 0))));
    return (
      '<div class="adm-mini-row">' +
      "<span>" + esc(label) + "</span>" +
      '<div class="adm-bar"><div class="adm-bar-fill ' + barTone(n) + '" style="width:' + n + '%"></div></div>' +
      "<span>" + n + "</span>" +
      "</div>"
    );
  }

  function renderStatusBadge(status) {
    const m = STATUS_META[status] || { label: status, cls: "is-slate" };
    return '<span class="adm-badge ' + m.cls + '">' + esc(m.label) + "</span>";
  }

  function renderDeviceCell(s) {
    const parts = [];
    if (s.device_id) {
      parts.push(
        '<span class="adm-badge ' + (s.device_online ? "is-teal" : "is-coral") + '">' +
        (s.device_online ? "Çevrimiçi" : "Çevrimdışı") + "</span>"
      );
      parts.push('<div class="adm-sub">' + esc(s.device_id) + " · " + esc(fmtAgo(s.device_last_seen)) + "</div>");
      parts.push('<div class="adm-sub">Yazılım: ' + esc(s.device_fw || "Bilinmiyor") + "</div>");
    } else if (s.pending_device_id) {
      parts.push('<span class="adm-badge is-amber">Aktarım bekliyor</span>');
      parts.push('<div class="adm-sub">' + esc(s.pending_device_id) + "</div>");
      parts.push('<div class="adm-sub">Yazılım: ' + esc(s.device_fw || "Bilinmiyor") + "</div>");
    } else {
      parts.push('<span class="adm-badge is-slate">Cihaz yok</span>');
    }
    if (!s.device_id && !s.pending_device_id) {
      parts.push('<div class="adm-sub">Yazılım: ' + esc(s.device_fw || "Bilinmiyor") + "</div>");
    }
    if (s.setup_code && s.status !== "active") {
      parts.push('<div class="adm-code-chip">Kod: ' + esc(s.setup_code) + "</div>");
    }
    return parts.join("");
  }

  function renderMetricsCell(s) {
    if (s.status !== "active") {
      return '<span class="adm-sub">' + (s.status === "dead" ? esc(s.death_cause || "Hayat sona erdi") : "Henüz başlamadı") + "</span>";
    }
    const crits = (s.critical_needs || []).slice(0, 3).map(function (c) {
      return '<span class="adm-badge ' + (c.level === "bad" ? "is-coral" : "is-amber") + '">' + esc(c.label) + "</span>";
    }).join("");
    return (
      '<div class="adm-bars-mini">' +
      renderMiniBar("Sağlık", s.health) +
      renderMiniBar("Ruh hali", s.mood) +
      renderMiniBar("Canlılık", s.vitality) +
      "</div>" +
      (crits ? '<div class="adm-crit-list">' + crits + "</div>" : "")
    );
  }

  function renderCredCell(s) {
    const shown = state.revealedPins.has(s.agent_id);
    const loginName = s.status === "active" && s.name ? s.name : (s.portal_user || "—");
    const pinTxt = shown ? (s.portal_pin || "—") : "••••";
    return (
      '<div class="adm-cred-row"><strong>' + esc(loginName) + "</strong></div>" +
      '<div class="adm-cred-row adm-sub"><span>Şifre: ' + esc(pinTxt) + "</span>" +
      '<button type="button" class="adm-pin-reveal" data-reveal-pin="' + esc(s.agent_id) + '">' +
      (shown ? "Gizle" : "Göster") + "</button></div>"
    );
  }

  function renderList() {
    const rows = filteredSlots();
    el.empty.hidden = rows.length > 0;
    if (!rows.length) {
      el.tbody.innerHTML = "";
      el.mobileList.innerHTML = "";
      return;
    }

    el.tbody.innerHTML = rows.map(function (s) {
      const title = s.name || s.portal_user || s.agent_id;
      const meta = s.status === "active"
        ? [s.age != null ? s.age + " yaş" : "", s.career_title || ""].filter(Boolean).join(" · ")
        : s.agent_id + (s.reserved ? " · Ayrılmış" : "");
      const nowRoom = ROOM_TR[s.current_room] || s.current_room || "—";
      const nowTxt = s.status === "active"
        ? "<strong>" + esc(s.presence === "away" && s.away_place ? s.away_place : nowRoom) + "</strong>" +
          '<div class="adm-sub">' + esc(formatNowDoing(s.now_doing)) + "</div>"
        : '<span class="adm-sub">—</span>';
      const ecoTxt = s.status === "active"
        ? '<div class="adm-money">' + esc(fmtMoney(s.money)) + "</div>" +
          '<div class="adm-sub">' +
          (s.debt ? "Borç " + esc(fmtMoney(s.debt)) + " · " : "") +
          (s.rent_due_in_days != null ? "Kira " + s.rent_due_in_days + " gün" : "") + "</div>"
        : '<span class="adm-sub">—</span>';
      const liveBtn = s.status === "active"
        ? '<a class="adm-btn adm-btn-sm" href="/web/app.html?agent=' + encodeURIComponent(s.agent_id) + '" target="_blank">Canlı ekran</a>'
        : "";
      return (
        "<tr>" +
        '<td><div class="adm-name-row"><span class="adm-name">' + esc(title) + "</span>" + renderStatusBadge(s.status) + "</div>" +
        '<div class="adm-sub">' + esc(meta) + "</div></td>" +
        "<td>" + renderDeviceCell(s) + "</td>" +
        "<td>" + nowTxt + "</td>" +
        "<td>" + renderMetricsCell(s) + "</td>" +
        "<td>" + ecoTxt + "</td>" +
        "<td>" + renderCredCell(s) + "</td>" +
        '<td><div class="adm-row-actions">' +
        '<button type="button" class="adm-btn adm-btn-sm" data-inspect="' + esc(s.agent_id) + '">İncele</button>' +
        liveBtn +
        '<button type="button" class="adm-btn adm-btn-sm adm-btn-ghost" data-copy-slot="' + esc(s.agent_id) + '">Kopyala</button>' +
        "</div></td>" +
        "</tr>"
      );
    }).join("");

    el.mobileList.innerHTML = rows.map(function (s) {
      const title = s.name || s.portal_user || s.agent_id;
      const liveBtn = s.status === "active"
        ? '<a class="adm-btn adm-btn-sm" href="/web/app.html?agent=' + encodeURIComponent(s.agent_id) + '" target="_blank">Canlı ekran</a>'
        : "";
      return (
        '<article class="adm-mcard">' +
        '<div class="adm-mcard-head">' +
        '<div><div class="adm-name-row"><span class="adm-name">' + esc(title) + "</span>" + renderStatusBadge(s.status) + "</div>" +
        '<div class="adm-sub">' + esc(s.status === "active" ? formatNowDoing(s.now_doing) : s.agent_id) + "</div></div>" +
        (s.status === "active" ? '<div class="adm-money">' + esc(fmtMoney(s.money)) + "</div>" : "") +
        "</div>" +
        '<div class="adm-mcard-grid">' +
        "<div>" + renderDeviceCell(s) + "</div>" +
        "<div>" + renderCredCell(s) + "</div>" +
        "</div>" +
        (s.status === "active" ? renderMetricsCell(s) : "") +
        '<div class="adm-mcard-actions">' +
        '<button type="button" class="adm-btn adm-btn-sm" data-inspect="' + esc(s.agent_id) + '">İncele</button>' +
        liveBtn +
        '<button type="button" class="adm-btn adm-btn-sm adm-btn-ghost" data-copy-slot="' + esc(s.agent_id) + '">Bilgiyi kopyala</button>' +
        "</div></article>"
      );
    }).join("");
  }

  function findSlot(aid) {
    return ((state.overview && state.overview.slots) || []).find(function (s) {
      return s.agent_id === aid;
    }) || null;
  }

  async function openDrawer(aid, tab) {
    const slot = findSlot(aid);
    if (!slot) return;
    state.drawerId = aid;
    state.drawerTab = tab || "summary";
    state.detailCache = null;

    el.drawerTitle.textContent = slot.name || slot.portal_user || slot.agent_id;
    el.drawerSub.textContent = slot.agent_id + (slot.device_id ? " · " + slot.device_id : "");
    updateDrawerTabs();
    el.drawerBackdrop.hidden = false;
    el.drawer.hidden = false;
    renderDrawer();

    if (slot.status === "active") {
      try {
        const [home, threads] = await Promise.all([
          api("/api/home?agent=" + encodeURIComponent(aid)),
          api("/api/threads?agent=" + encodeURIComponent(aid)).catch(function () { return { threads: [] }; }),
        ]);
        if (state.drawerId === aid) {
          state.detailCache = { home: home, threads: (threads && threads.threads) || [] };
          if (state.drawerTab === "summary") renderDrawer();
        }
      } catch (err) {
        if (state.drawerId === aid && state.drawerTab === "summary") {
          el.drawerBody.innerHTML = '<div class="adm-sec"><p class="adm-sub">' + esc(err.message) + "</p></div>";
        }
      }
    }
  }

  function closeDrawer() {
    state.drawerId = null;
    state.detailCache = null;
    el.drawerBackdrop.hidden = true;
    el.drawer.hidden = true;
  }

  function updateDrawerTabs() {
    document.querySelectorAll(".adm-dtab").forEach(function (btn) {
      btn.classList.toggle("is-active", btn.getAttribute("data-dtab") === state.drawerTab);
    });
  }

  function renderDrawerSummary(slot) {
    if (slot.status !== "active") {
      return (
        '<section class="adm-sec"><h3>Slot durumu</h3>' +
        '<dl class="adm-kv">' +
        "<dt>Durum</dt><dd>" + renderStatusBadge(slot.status) + "</dd>" +
        "<dt>Kurulum kodu</dt><dd>" + esc(slot.setup_code || "Cihaz bağlandığında üretilir") + "</dd>" +
        "<dt>Bağlı cihaz</dt><dd>" + esc(slot.device_id || "Henüz bağlı değil") + "</dd>" +
        "<dt>Yazılım</dt><dd>" + esc(slot.device_fw || "Bilinmiyor") + "</dd>" +
        "<dt>Kullanıcı adı</dt><dd>" + esc(slot.portal_user || "—") + "</dd>" +
        "<dt>4 haneli şifre</dt><dd>" + esc(slot.portal_pin || "—") + "</dd>" +
        "</dl></section>"
      );
    }
    if (!state.detailCache) {
      return '<section class="adm-sec"><p class="adm-sub">Karakter ayrıntıları yükleniyor…</p></section>';
    }
    const home = state.detailCache.home || {};
    const ag = home.agent || {};
    const needs = home.needs || {};
    const alerts = home.alerts || [];
    const thoughts = home.thoughts || [];
    const orders = home.orders || [];
    const bonds = (home.bonds || []).slice(0, 6);
    const episodes = Array.isArray(home.life_log)
      ? home.life_log.slice(0, 10)
      : (home.episodes || []).slice(-10).reverse();
    const threads = (state.detailCache.threads || []).slice(0, 6);
    const pet = home.pet;
    const sleep = home.sleep;
    const nameById = {};
    ((state.overview && state.overview.slots) || []).forEach(function (s) {
      if (s && s.agent_id) nameById[s.agent_id] = s.name || s.portal_user || s.agent_id;
    });
    (home.bonds || []).forEach(function (b) {
      if (b && b.peer && b.peer_name) nameById[b.peer] = b.peer_name;
    });

    const needsHtml = Object.keys(NEED_TR).map(function (k) {
      return renderMiniBar(NEED_TR[k], needs[k] != null ? needs[k] : 0);
    }).join("");

    const alertsHtml = alerts.length
      ? '<div class="adm-crit-list">' + alerts.map(function (a) {
          const txt = typeof a === "string" ? a : (a.label || a.text || a.title || "");
          return '<span class="adm-badge is-coral">' + esc(txt) + "</span>";
        }).join("") + "</div>"
      : '<p class="adm-sub">Aktif uyarı yok.</p>';

    const thoughtsHtml = thoughts.length
      ? '<ul class="adm-list-simple">' + thoughts.slice(0, 4).map(function (t) {
          const txt = typeof t === "string" ? t : (t.label || t.text || t.line || "");
          return "<li>" + esc(txt) + "</li>";
        }).join("") + "</ul>"
      : '<p class="adm-sub">Henüz düşünce kaydı yok.</p>';

    const ordersHtml = orders.length
      ? '<ul class="adm-list-simple">' + orders.slice(-5).reverse().map(function (o) {
          const stKey = o.status || o.state || "";
          const st = ORDER_STATE_TR[stKey] || stKey;
          return "<li><strong>" + esc(o.item_label || o.item || "Sipariş") + "</strong> · " + esc(st) + "</li>";
        }).join("") + "</ul>"
      : '<p class="adm-sub">Sipariş yok.</p>';

    const bondsHtml = bonds.length
      ? '<ul class="adm-list-simple">' + bonds.map(function (b) {
          return "<li><strong>" + esc(b.peer_name || b.peer) + "</strong> · Bağ gücü: " + esc(b.bond) +
            (b.relationship_title ? " (" + esc(b.relationship_title) + ")" : "") + "</li>";
        }).join("") + "</ul>"
      : '<p class="adm-sub">Henüz ilişki kaydı yok.</p>';

    const episodesHtml = episodes.length
      ? '<ul class="adm-list-simple">' + episodes.map(function (ep) {
          const txt = ep.summary || ep.text || ep.line || ep.title || ep.intent || "";
          return "<li><span class=\"adm-sub\">" + esc((ep.day || "") + " " + fmtMinute(ep.minute)) + "</span> · " + esc(txt) + "</li>";
        }).join("") + "</ul>"
      : '<p class="adm-sub">Henüz günlük olayı yok.</p>';

    const threadsHtml = threads.length
      ? '<ul class="adm-list-simple">' + threads.map(function (th) {
          const msgs = th.messages || [];
          const last = msgs.length ? msgs[msgs.length - 1] : null;
          const pair = Array.isArray(th.pair) ? th.pair : [];
          const peerId = pair.find(function (id) { return id && id !== slot.agent_id; }) || th.peer || "";
          const peerName = th.peer_name || nameById[peerId] || peerId || "Yazışma";
          return "<li><strong>" + esc(peerName) + "</strong>: " +
            esc(last ? (last.text || last.body || "") : "Henüz mesaj yok") + "</li>";
        }).join("") + "</ul>"
      : '<p class="adm-sub">Mesaj kaydı yok.</p>';

    return (
      '<section class="adm-sec">' +
      '<div class="adm-inline-actions">' +
      '<a class="adm-btn adm-btn-primary" href="/web/app.html?agent=' + encodeURIComponent(slot.agent_id) + '" target="_blank">Tam canlı ekranda aç</a>' +
      '<button type="button" class="adm-btn" data-copy-slot="' + esc(slot.agent_id) + '">Giriş bilgisini kopyala</button>' +
      "</div>" +
      '<dl class="adm-kv">' +
      "<dt>Konum</dt><dd>" + esc(ROOM_TR[ag.current_room] || ag.current_room || "—") + (ag.presence === "away" && ag.away_place ? " (" + esc(ag.away_place) + ")" : "") + "</dd>" +
      "<dt>Yazılım</dt><dd>" + esc(slot.device_fw || "Bilinmiyor") + "</dd>" +
      "<dt>Şimdi</dt><dd>" + esc(formatNowDoing(slot.now_doing)) + "</dd>" +
      "<dt>Para ve borç</dt><dd>" + esc(fmtMoney(ag.money)) + (ag.debt ? " · Borç " + esc(fmtMoney(ag.debt)) : "") + "</dd>" +
      "<dt>Yaş ve kariyer</dt><dd>" + esc((ag.age != null ? ag.age + " yaş" : "—") + (home.career && home.career.title ? " · " + home.career.title : "")) + "</dd>" +
      "<dt>Uyku</dt><dd>" + esc(sleep && sleep.asleep != null ? sleep.asleep + " dk uyudu (borç " + (sleep.debt || 0) + " dk)" : "Uyku özeti bekleniyor") + "</dd>" +
      "<dt>Evcil hayvan</dt><dd>" + esc(pet && pet.name ? pet.name + " (" + (pet.species || "evcil") + ")" : "Yok") + "</dd>" +
      "</dl></section>" +
      '<section class="adm-sec"><h3>İhtiyaçlar</h3><div class="adm-needs-grid">' + needsHtml + "</div></section>" +
      '<section class="adm-sec"><h3>Uyarılar</h3>' + alertsHtml + "</section>" +
      '<section class="adm-sec"><h3>Son düşünceler</h3>' + thoughtsHtml + "</section>" +
      '<section class="adm-sec"><h3>Siparişler</h3>' + ordersHtml + "</section>" +
      '<section class="adm-sec"><h3>İlişkiler</h3>' + bondsHtml + "</section>" +
      '<section class="adm-sec"><h3>Son günlük olayları</h3>' + episodesHtml + "</section>" +
      '<section class="adm-sec"><h3>Son mesajlar</h3>' + threadsHtml + "</section>"
    );
  }

  function renderDrawerManage(slot) {
    const shareMsg = buildShareMessage(slot);
    const pendingDevices = ((state.overview && state.overview.slots) || []).filter(function (s) {
      return s.agent_id !== slot.agent_id && !s.life_started && s.device_id;
    });
    const deviceOpts = ['<option value="">Bekleyen cihaz seç veya aşağıya yaz…</option>']
      .concat(pendingDevices.map(function (p) {
        return '<option value="' + esc(p.device_id) + '">' + esc(p.device_id) +
          (p.setup_code ? " (Kod: " + esc(p.setup_code) + ")" : "") + "</option>";
      }))
      .join("");

    const canDelete = !slot.life_started && !slot.reborn_as;
    return (
      '<section class="adm-sec"><h3>Giriş bilgileri</h3>' +
      '<form id="mgr-cred-form" class="auth-form" novalidate>' +
      '<label class="auth-field"><span>Kullanıcı adı</span>' +
      '<input id="mgr-user" class="adm-input" type="text" value="' + esc(slot.portal_user || "") + '"></label>' +
      '<label class="auth-field"><span>4 haneli şifre</span>' +
      '<input id="mgr-pin" class="adm-input auth-pin" type="text" inputmode="numeric" maxlength="4" value="' + esc(slot.portal_pin || "") + '"></label>' +
      '<div class="adm-inline-actions">' +
      '<button type="submit" class="adm-btn adm-btn-primary">Bilgileri kaydet</button>' +
      '<button type="button" id="mgr-regen-pin" class="adm-btn">Yeni şifre üret</button>' +
      "</div></form></section>" +

      '<section class="adm-sec"><h3>Hazır paylaşım mesajı</h3>' +
      '<textarea id="mgr-share-text" class="adm-msg-box" readonly>' + esc(shareMsg) + "</textarea>" +
      '<div class="adm-inline-actions">' +
      '<button type="button" id="mgr-copy-share" class="adm-btn">Mesajı kopyala</button>' +
      "</div></section>" +

      '<section class="adm-sec"><h3>Cihaz yönetimi</h3>' +
      '<dl class="adm-kv">' +
      "<dt>Bağlı cihaz</dt><dd>" + esc(slot.device_id || "Yok") + "</dd>" +
      "<dt>Yazılım</dt><dd>" + esc(slot.device_fw || "Bilinmiyor") + "</dd>" +
      "<dt>Bekleyen aktarım</dt><dd>" + esc(slot.pending_device_id || "Yok") + "</dd>" +
      "</dl>" +
      '<form id="mgr-assign-form" class="auth-form" novalidate>' +
      '<select id="mgr-device-pick" class="adm-select">' + deviceOpts + "</select>" +
      '<input id="mgr-device-id" class="adm-input" type="text" placeholder="Cihaz kimliği (ör. esp-48f6ee13d318)">' +
      '<div class="adm-inline-actions">' +
      '<button type="submit" class="adm-btn adm-btn-primary">Cihaz bağla / aktar</button>' +
      (slot.device_id || slot.pending_device_id
        ? '<button type="button" id="mgr-unbind" class="adm-btn adm-btn-danger">Cihaz bağlantısını kaldır</button>'
        : "") +
      "</div></form></section>" +

      '<section class="adm-sec"><h3>Güvenlik ve temizlik</h3>' +
      '<div class="adm-inline-actions">' +
      '<button type="button" id="mgr-rotate-viewer" class="adm-btn">İzleme bağlantısını yenile</button>' +
      (canDelete ? '<button type="button" id="mgr-delete-slot" class="adm-btn adm-btn-danger">Slotu sil</button>' : "") +
      "</div></section>"
    );
  }

  function bindManageHandlers(slot) {
    const credForm = document.getElementById("mgr-cred-form");
    const pinInput = document.getElementById("mgr-pin");
    if (pinInput) {
      pinInput.addEventListener("input", function () {
        this.value = this.value.replace(/[^0-9]/g, "").slice(0, 4);
      });
    }
    if (credForm) {
      credForm.addEventListener("submit", async function (ev) {
        ev.preventDefault();
        try {
          await api("/api/admin/slots/" + encodeURIComponent(slot.agent_id) + "/credentials", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              portal_user: document.getElementById("mgr-user").value.trim(),
              portal_pin: pinInput.value.trim(),
            }),
          });
          showToast("Giriş bilgileri güncellendi.");
          await refreshOverview(true);
        } catch (err) {
          showToast(err.message);
        }
      });
    }
    const regenBtn = document.getElementById("mgr-regen-pin");
    if (regenBtn) {
      regenBtn.addEventListener("click", async function () {
        try {
          const out = await api("/api/admin/slots/" + encodeURIComponent(slot.agent_id) + "/credentials", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ regenerate_pin: true }),
          });
          showToast("Yeni şifre üretildi: " + out.portal_pin);
          await refreshOverview(true);
        } catch (err) {
          showToast(err.message);
        }
      });
    }
    const copyShare = document.getElementById("mgr-copy-share");
    if (copyShare) {
      copyShare.addEventListener("click", function () {
        copyText(document.getElementById("mgr-share-text").value, "Giriş mesajı kopyalandı.");
      });
    }
    const pick = document.getElementById("mgr-device-pick");
    const devIn = document.getElementById("mgr-device-id");
    if (pick && devIn) {
      pick.addEventListener("change", function () {
        if (pick.value) devIn.value = pick.value;
      });
    }
    const assignForm = document.getElementById("mgr-assign-form");
    if (assignForm) {
      assignForm.addEventListener("submit", async function (ev) {
        ev.preventDefault();
        const dev = devIn.value.trim();
        if (!dev) {
          showToast("Cihaz kimliği gir.");
          return;
        }
        try {
          await api("/api/admin/slots/" + encodeURIComponent(slot.agent_id) + "/assign-device", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ device_id: dev }),
          });
          showToast("Cihaz bu karaktere atandı.");
          await refreshOverview(true);
        } catch (err) {
          showToast(err.message);
        }
      });
    }
    const unbindBtn = document.getElementById("mgr-unbind");
    if (unbindBtn) {
      unbindBtn.addEventListener("click", async function () {
        if (!window.confirm("Bu karakterin cihaz bağlantısı kaldırılsın mı?")) return;
        try {
          await api("/api/admin/slots/" + encodeURIComponent(slot.agent_id) + "/unbind-device", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: "{}",
          });
          showToast("Cihaz bağlantısı kaldırıldı.");
          await refreshOverview(true);
        } catch (err) {
          showToast(err.message);
        }
      });
    }
    const rotateBtn = document.getElementById("mgr-rotate-viewer");
    if (rotateBtn) {
      rotateBtn.addEventListener("click", async function () {
        if (!window.confirm("İzleme bağlantısı yenilensin mi? Eski oturumlar çıkış yapar.")) return;
        try {
          await api("/api/admin/slots/" + encodeURIComponent(slot.agent_id) + "/rotate-viewer", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: "{}",
          });
          showToast("İzleme bağlantısı yenilendi.");
          await refreshOverview(true);
        } catch (err) {
          showToast(err.message);
        }
      });
    }
    const delBtn = document.getElementById("mgr-delete-slot");
    if (delBtn) {
      delBtn.addEventListener("click", async function () {
        if (!window.confirm("Bu boş/bekleyen slot kalıcı olarak silinsin mi?")) return;
        try {
          await api("/api/admin/slots/" + encodeURIComponent(slot.agent_id) + "/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: "{}",
          });
          closeDrawer();
          showToast("Slot silindi.");
          await refreshOverview(false);
        } catch (err) {
          showToast(err.message);
        }
      });
    }
  }

  function renderDrawer() {
    if (!state.drawerId) return;
    const slot = findSlot(state.drawerId);
    if (!slot) {
      closeDrawer();
      return;
    }
    el.drawerTitle.textContent = slot.name || slot.portal_user || slot.agent_id;
    el.drawerSub.textContent = slot.agent_id + (slot.device_id ? " · " + slot.device_id : "");
    if (state.drawerTab === "summary") {
      el.drawerBody.innerHTML = renderDrawerSummary(slot);
    } else {
      el.drawerBody.innerHTML = renderDrawerManage(slot);
      bindManageHandlers(slot);
    }
  }

  async function refreshOverview(keepDrawer) {
    try {
      const ov = await api("/api/admin/overview");
      state.overview = ov;
      el.gate.hidden = true;
      el.app.hidden = false;
      renderSummary();
      renderList();
      if (keepDrawer && state.drawerId) renderDrawer();
    } catch (err) {
      if (err.status === 401) {
        stopPoll();
        clearToken();
        el.app.hidden = true;
        el.gate.hidden = false;
        el.loginErr.textContent = "Oturum geçersiz; yönetici anahtarını tekrar gir.";
      } else {
        showToast(err.message || "Veriler alınamadı.");
      }
    }
  }

  function startPoll() {
    if (state.timer == null) {
      state.timer = setInterval(function () {
        if (!document.hidden && state.token) refreshOverview(true);
      }, POLL_MS);
    }
  }

  function stopPoll() {
    if (state.timer != null) {
      clearInterval(state.timer);
      state.timer = null;
    }
  }

  function openNewSlotModal() {
    el.newSlotUser.value = "";
    el.newSlotPin.value = "";
    el.newSlotErr.textContent = "";
    el.modalBackdrop.hidden = false;
    el.modal.hidden = false;
    el.newSlotUser.focus();
  }

  function closeNewSlotModal() {
    el.modalBackdrop.hidden = true;
    el.modal.hidden = true;
  }

  el.loginForm.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    const token = el.tokenInput.value.trim();
    if (!token) {
      el.loginErr.textContent = "Yönetici anahtarını gir.";
      return;
    }
    el.loginBtn.disabled = true;
    el.loginErr.textContent = "";
    saveToken(token, el.remember.checked);
    try {
      await api("/api/admin/overview").then(function (ov) {
        state.overview = ov;
        el.gate.hidden = true;
        el.app.hidden = false;
        renderSummary();
        renderList();
        startPoll();
      });
    } catch (err) {
      clearToken();
      el.loginErr.textContent = err.status === 401
        ? "Yönetici anahtarı hatalı."
        : (err.message || "Bağlantı kurulamadı.");
    } finally {
      el.loginBtn.disabled = false;
    }
  });

  el.btnRefresh.addEventListener("click", function () {
    refreshOverview(true);
    showToast("Yenilendi.");
  });

  el.btnNewSlot.addEventListener("click", openNewSlotModal);
  el.modalClose.addEventListener("click", closeNewSlotModal);
  el.modalCancel.addEventListener("click", closeNewSlotModal);
  el.modalBackdrop.addEventListener("click", closeNewSlotModal);

  el.newSlotPin.addEventListener("input", function () {
    this.value = this.value.replace(/[^0-9]/g, "").slice(0, 4);
  });

  el.newSlotForm.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    el.newSlotErr.textContent = "";
    el.newSlotSubmit.disabled = true;
    const payload = {};
    const u = el.newSlotUser.value.trim();
    const p = el.newSlotPin.value.trim();
    if (u) payload.portal_user = u;
    if (p) payload.portal_pin = p;
    try {
      const created = await api("/api/admin/slots", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      closeNewSlotModal();
      showToast("Yeni kullanıcı eklendi: " + (created.portal_user || created.agent_id));
      await refreshOverview(false);
    } catch (err) {
      el.newSlotErr.textContent = err.message || "Slot oluşturulamadı.";
    } finally {
      el.newSlotSubmit.disabled = false;
    }
  });

  el.btnLogout.addEventListener("click", function () {
    stopPoll();
    closeDrawer();
    clearToken();
    el.tokenInput.value = "";
    el.app.hidden = true;
    el.gate.hidden = false;
  });

  document.querySelectorAll(".adm-filter").forEach(function (btn) {
    btn.addEventListener("click", function () {
      state.filter = btn.getAttribute("data-filter") || "all";
      document.querySelectorAll(".adm-filter").forEach(function (b) {
        b.classList.toggle("is-active", b === btn);
      });
      renderList();
    });
  });

  el.search.addEventListener("input", function () {
    state.search = el.search.value;
    renderList();
  });

  document.addEventListener("click", function (ev) {
    const reveal = ev.target.closest("[data-reveal-pin]");
    if (reveal) {
      const aid = reveal.getAttribute("data-reveal-pin");
      if (state.revealedPins.has(aid)) state.revealedPins.delete(aid);
      else state.revealedPins.add(aid);
      renderList();
      return;
    }
    const inspect = ev.target.closest("[data-inspect]");
    if (inspect) {
      openDrawer(inspect.getAttribute("data-inspect"), "summary");
      return;
    }
    const copyBtn = ev.target.closest("[data-copy-slot]");
    if (copyBtn) {
      const slot = findSlot(copyBtn.getAttribute("data-copy-slot"));
      if (slot) copyText(buildShareMessage(slot), "Giriş bilgisi kopyalandı.");
    }
  });

  document.querySelectorAll(".adm-dtab").forEach(function (btn) {
    btn.addEventListener("click", function () {
      state.drawerTab = btn.getAttribute("data-dtab") || "summary";
      updateDrawerTabs();
      renderDrawer();
    });
  });

  el.drawerClose.addEventListener("click", closeDrawer);
  el.drawerBackdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      if (!el.modal.hidden) closeNewSlotModal();
      else if (!el.drawer.hidden) closeDrawer();
    }
  });

  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && state.token) refreshOverview(true);
  });

  const saved = getSavedToken();
  if (saved) {
    state.token = saved;
    refreshOverview(false).then(function () {
      if (state.token) startPoll();
    });
  } else {
    el.tokenInput.focus();
  }
})();
