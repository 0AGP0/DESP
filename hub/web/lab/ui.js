/** Ortak görsel bileşenler — etiketler Türkçe, kısaltma yok. */
(function () {
  const NEED = {
    hunger: "Açlık",
    energy: "Enerji",
    hygiene: "Temizlik",
    fun: "Eğlence",
    social: "Sosyal ihtiyaç",
  };

  const TRAIT = {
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

  const ORDER = {
    yolda: "Yolda",
    sipariş: "Sipariş",
    teslim: "Teslim",
    kullanıldı: "Kullanıldı",
    satıldı: "Satıldı",
  };

  function tone(n) {
    n = Math.max(0, Math.min(100, Number(n) || 0));
    if (n < 35) return "kotu";
    if (n < 50) return "uyari";
    return "iyi";
  }

  function para(n) {
    return new Intl.NumberFormat("tr-TR").format(Number(n) || 0) + " ₺";
  }

  function meter(n, opts = {}) {
    const v = Math.max(0, Math.min(100, Number(n) || 0));
    const t = opts.tone || tone(v);
    const show = opts.hideValue ? "" : `<b>${v}</b>`;
    return `<div class="g-meter" data-t="${t}"><i style="width:${v}%"></i>${show}</div>`;
  }

  function meterRow(label, n) {
    return `<div class="g-mrow"><span class="g-mlab">${label}</span>${meter(n)}</div>`;
  }

  function ring(n, label) {
    const v = Math.max(0, Math.min(100, Number(n) || 0));
    const t = tone(v);
    const deg = Math.round((v / 100) * 360);
    return `<div class="g-ring" data-t="${t}" style="--deg:${deg}deg">
      <span class="g-ring-v">${v}</span>
      <span class="g-ring-l">${label}</span>
    </div>`;
  }

  function chip(status) {
    const label = ORDER[status] || status;
    return `<span class="g-chip" data-s="${status}">${label}</span>`;
  }

  function alerts(list) {
    if (!list || !list.length) return "";
    return `<div class="g-alerts">${list
      .map((a) => `<span class="g-alert" data-l="${a.level}">${a.text}</span>`)
      .join("")}</div>`;
  }

  function bondRow(b) {
    const v = Math.max(0, Math.min(100, (Number(b.bond) + 100) / 2));
    const conflict = b.conflict ? `<span class="g-chip" data-s="satıldı">Çatışma</span>` : "";
    return `<div class="g-bond">
      <div class="g-bond-h"><strong>${b.peer}</strong><span>${b.stage}${b.title ? " · " + b.title : ""}</span>${conflict}</div>
      ${meter(v, { hideValue: true })}
    </div>`;
  }

  function feedCard(f) {
    const hue = f.hue ?? 200;
    return `<article class="g-feed">
      <div class="g-feed-img" style="--h:${hue}" role="img" aria-label="Paylaşım görseli"></div>
      <div class="g-feed-b">
        <div class="g-feed-h"><strong>${f.who}</strong><time>${f.ago}</time></div>
        <p>${f.caption}</p>
        <div class="g-feed-m"><span>${f.likes} beğeni</span><span>${f.comments} yorum</span></div>
      </div>
    </article>`;
  }

  function traitBars(traits) {
    return `<div class="g-traits">${(traits || [])
      .map((t) => {
        const lab = TRAIT[t.k] || t.k;
        const v = Math.round((Number(t.v) || 0) * 100);
        return meterRow(lab, v);
      })
      .join("")}</div>`;
  }

  function sleepBlock(sleep) {
    if (!sleep) return "";
    const eff = Math.round((sleep.efficiency || 0) * 100);
    return `<div class="g-sleep">
      ${meterRow("Uyku verimi", eff)}
      ${meterRow("Uyku borcu", sleep.debt)}
      ${sleep.collapse ? `<span class="g-alert" data-l="kotu">Çöküş</span>` : ""}
    </div>`;
  }

  function orderRow(o) {
    return `<div class="g-order">
      <div class="g-order-h"><strong>${o.item}</strong>${chip(o.status)}</div>
      <div class="g-order-m">${o.place} · ${o.when}</div>
    </div>`;
  }

  function chrome(S) {
    const device = S.deviceOnline ? "Cihaz açık" : "Cihaz kapalı";
    return `<header class="g-chrome">
      <div class="g-chrome-name">${S.name}</div>
      <div class="g-chrome-money">${para(S.money)}</div>
      <div class="g-chrome-clock">${S.gameClock}</div>
      <div class="g-chrome-day">${S.day}</div>
      <div class="g-chrome-dev" data-on="${S.deviceOnline}">${device}</div>
    </header>`;
  }

  function needsBlock(needs) {
    return `<div class="g-needs">${Object.entries(needs || {})
      .map(([k, v]) => meterRow(NEED[k] || k, v))
      .join("")}</div>`;
  }

  function vitalsRings(S) {
    return `<div class="g-rings">
      ${ring(S.health, "Sağlık")}
      ${ring(S.mood, "Ruh hali")}
      ${ring(S.vitality, "Canlılık")}
    </div>`;
  }

  window.DESP_UI = {
    NEED,
    tone,
    para,
    meter,
    meterRow,
    ring,
    chip,
    alerts,
    bondRow,
    feedCard,
    traitBars,
    sleepBlock,
    orderRow,
    chrome,
    needsBlock,
    vitalsRings,
  };
})();
