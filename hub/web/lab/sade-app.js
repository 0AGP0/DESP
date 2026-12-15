/** Sade takip — ortak mantık; layout seçenekleri farklı DOM üretir. */
(function () {
  const NEED = {
    hunger: "Açlık",
    energy: "Enerji",
    hygiene: "Temizlik",
    fun: "Eğlence",
    social: "Sosyal",
  };

  function para(n) {
    return new Intl.NumberFormat("tr-TR").format(Number(n) || 0) + " ₺";
  }
  function tone(n) {
    n = Number(n) || 0;
    return n < 35 ? "kotu" : n < 50 ? "uyari" : "iyi";
  }
  function bar(n) {
    return `<div class="bar" data-t="${tone(n)}"><i style="width:${n}%"></i></div>`;
  }
  function ring(n, label) {
    const t = tone(n);
    const deg = Math.round((Math.max(0, Math.min(100, n)) / 100) * 360);
    return `<div class="ring" data-t="${t}" style="--deg:${deg}deg" title="${label}">
      <b>${n}</b><span>${label}</span>
    </div>`;
  }

  window.mountSade = function mountSade(root, opts = {}) {
    const S = window.DESP_SAMPLE;
    const layout = opts.layout || "kagit";
    if (!root || !S) return;

    let tab = "ana";
    let menuPage = null;
    let dm = 0;

    function needsBars() {
      return Object.entries(S.needs)
        .map(
          ([k, v]) => `
        <div class="need">
          <span><span>${NEED[k]}</span><span>${v}</span></span>
          ${bar(v)}
        </div>`
        )
        .join("");
    }
    function needsRings() {
      return `<div class="rings">${Object.entries(S.needs)
        .map(([k, v]) => ring(v, NEED[k]))
        .join("")}</div>`;
    }
    function needsPills() {
      return `<div class="pills">${Object.entries(S.needs)
        .map(
          ([k, v]) =>
            `<div class="pill" data-t="${tone(v)}"><span>${NEED[k]}</span><b>${v}</b></div>`
        )
        .join("")}</div>`;
    }
    function alerts() {
      const a = (S.alerts || []).slice(0, 2).map((x) => x.text).join(" · ");
      return a ? `<div class="alert">${a}</div>` : "";
    }
    function events(limit = 5) {
      return S.lifeLog
        .slice(0, limit)
        .map(
          (e) =>
            `<div class="event"><time>${e.t}</time><div>${e.text}</div></div>`
        )
        .join("");
    }

    /** Kağıt: klasik yığın — şimdi kartı üstte, az önce altta */
    function anaKagit() {
      return `
        <section class="now">
          <div class="eyebrow"><i class="live"></i> Şimdi</div>
          <div class="room">${S.room}</div>
          <div class="doing">${S.doing}</div>
          <div class="needs">${needsBars()}</div>
          ${alerts()}
        </section>
        <div class="block-title">Az önce</div>
        <div class="events">${events()}</div>`;
    }

    /** Gece: hero aktivite + halka ihtiyaçlar + yan zaman çizgisi (masaüstünde) */
    function anaGece() {
      return `
        <div class="ana-gece">
          <section class="hero">
            <div class="eyebrow"><i class="live"></i> Şimdi</div>
            <div class="doing">${S.doing}</div>
            <div class="room">${S.room} · ${S.channelNow}</div>
            ${alerts()}
          </section>
          <section class="needs-panel">
            <div class="block-title">İhtiyaçlar</div>
            ${needsRings()}
          </section>
          <section class="rail-events">
            <div class="block-title">Az önce</div>
            <div class="events">${events(6)}</div>
          </section>
        </div>`;
    }

    /** Yağmur: üst şerit durum, ihtiyaç hapları, olaylar ızgara kart */
    function anaYagmur() {
      return `
        <section class="band">
          <div class="band-l">
            <div class="eyebrow"><i class="live"></i> Şimdi</div>
            <div class="doing">${S.doing}</div>
          </div>
          <div class="band-r">
            <div class="room">${S.room}</div>
            ${alerts()}
          </div>
        </section>
        ${needsPills()}
        <div class="block-title">Az önce</div>
        <div class="event-cards">${S.lifeLog
          .slice(0, 6)
          .map(
            (e) =>
              `<article class="event-card"><time>${e.t}</time><p>${e.text}</p></article>`
          )
          .join("")}</div>`;
    }

    /** Bahçe: bento — büyük şimdi, ihtiyaç kutusu, olay listesi */
    function anaBahce() {
      return `
        <div class="bento">
          <section class="tile tile-now">
            <div class="eyebrow"><i class="live"></i> Şimdi</div>
            <div class="doing">${S.doing}</div>
            <div class="room">${S.room}</div>
            ${alerts()}
          </section>
          <section class="tile tile-needs">
            <div class="block-title">İhtiyaçlar</div>
            ${needsBars()}
          </section>
          <section class="tile tile-events">
            <div class="block-title">Az önce</div>
            <div class="events">${events(5)}</div>
          </section>
        </div>`;
    }

    function ana() {
      if (layout === "gece") return anaGece();
      if (layout === "yagmur") return anaYagmur();
      if (layout === "bahce") return anaBahce();
      return anaKagit();
    }

    function yazisma() {
      const m = S.dms[dm];
      const list = S.dms
        .map(
          (x, i) => `
          <button type="button" class="dm ${i === dm ? "on" : ""} ${x.unread ? "yeni" : ""}" data-i="${i}">
            <strong>${x.peer}</strong>
            <span>${x.thread[x.thread.length - 1].text}</span>
          </button>`
        )
        .join("");
      const thread = m.thread
        .map(
          (msg) => `
          <div class="bubble ${msg.who === S.name ? "me" : ""}">
            <div class="who">${msg.who} · ${msg.t}</div>
            ${msg.text}
          </div>`
        )
        .join("");
      return `<div class="yazisma-layout"><div class="dm-list">${list}</div><div class="thread">${thread}</div></div>`;
    }

    function sosyal() {
      return `<div class="feed">${S.feed
        .map(
          (f) => `
        <article class="post">
          <div class="post-img" style="--h:${f.hue}" role="img" aria-label="Paylaşım görseli"></div>
          <div class="post-b">
            <div class="post-h"><span class="who">${f.who}</span><span class="ago">${f.ago}</span></div>
            <p>${f.caption}</p>
          </div>
        </article>`
        )
        .join("")}</div>`;
    }

    function menu() {
      if (menuPage === "ekonomi") {
        return `
          <button type="button" class="back" data-back>← Menü</button>
          <div class="detail">
            <h2>Ekonomi</h2>
            <div class="row"><div class="lab">Nakit</div>${para(S.money)}</div>
            <div class="row"><div class="lab">Kira</div>${S.rentDue} gün · ${para(S.rentAmount)}</div>
            <div class="row"><div class="lab">Yatırım</div>${para(S.invested)}</div>
            <div class="row"><div class="lab">Birikim</div>${S.savingsGoal.label}
              <div class="bar" data-t="iyi" style="margin-top:0.35rem"><i style="width:${S.savingsGoal.progress}%"></i></div>
            </div>
            ${S.orders.map((o) => `<div class="row"><div class="lab">${o.status}</div>${o.item}</div>`).join("")}
            <div class="row"><div class="lab">Evcil</div>${S.pet.name} · ${S.pet.mood}</div>
          </div>`;
      }
      if (menuPage === "kariyer") {
        const xp = Math.round((100 * S.career.xp) / S.career.next);
        return `
          <button type="button" class="back" data-back>← Menü</button>
          <div class="detail">
            <h2>Kariyer</h2>
            <div class="row"><div class="lab">İş</div>${S.career.title} · ${S.career.employer}</div>
            <div class="row"><div class="lab">Kademe ${S.career.level}</div>
              <div class="bar" data-t="iyi"><i style="width:${xp}%"></i></div>
            </div>
            <div class="row"><div class="lab">Amaç</div>${S.lifeGoal.label}
              <div class="bar" data-t="iyi" style="margin-top:0.35rem"><i style="width:${S.lifeGoal.progress}%"></i></div>
            </div>
          </div>`;
      }
      if (menuPage === "iliski") {
        return `
          <button type="button" class="back" data-back>← Menü</button>
          <div class="detail">
            <h2>İlişkiler</h2>
            ${S.bonds
              .map((b) => {
                const v = Math.max(0, Math.min(100, (b.bond + 100) / 2));
                return `<div class="row"><div class="lab">${b.peer} · ${b.stage}${b.conflict ? " · çatışma" : ""}</div>
                  <div class="bar" data-t="iyi"><i style="width:${v}%"></i></div></div>`;
              })
              .join("")}
          </div>`;
      }
      if (menuPage === "anilar") {
        return `
          <button type="button" class="back" data-back>← Menü</button>
          <div class="detail">
            <h2>Anılar</h2>
            ${S.memories.map((m) => `<div class="row"><div class="lab">${m.day}</div>${m.text}</div>`).join("")}
          </div>`;
      }
      if (menuPage === "dunya") {
        return `
          <button type="button" class="back" data-back>← Menü</button>
          <div class="detail">
            <h2>Dünya</h2>
            <div class="row"><div class="lab">Mevsim</div>${S.calendar.season}</div>
            <div class="row"><div class="lab">Piyasa</div>${S.market.regime}</div>
            ${S.world.map((w) => `<div class="row"><div class="lab">${w.kind}</div>${w.text}</div>`).join("")}
          </div>`;
      }
      return `
        <div class="menu">
          <a href="#" data-m="ekonomi">Ekonomi <span>para, eşya, evcil</span></a>
          <a href="#" data-m="kariyer">Kariyer <span>iş, amaç</span></a>
          <a href="#" data-m="iliski">İlişkiler <span>bağlar</span></a>
          <a href="#" data-m="anilar">Anılar <span>geçmiş</span></a>
          <a href="#" data-m="dunya">Dünya <span>haber, piyasa</span></a>
        </div>`;
    }

    function bodyHtml() {
      if (tab === "ana") return ana();
      if (tab === "yazisma") return yazisma();
      if (tab === "sosyal") return sosyal();
      return menu();
    }

    function navHtml(placement) {
      return `
        <nav class="nav nav-${placement}" aria-label="Ana gezinti">
          <button type="button" data-tab="ana" class="${tab === "ana" ? "on" : ""}">Ana</button>
          <button type="button" data-tab="yazisma" class="${tab === "yazisma" ? "on" : ""}">Yazışma</button>
          <button type="button" data-tab="sosyal" class="${tab === "sosyal" ? "on" : ""}">Sosyal</button>
          <button type="button" data-tab="menu" class="${tab === "menu" ? "on" : ""}">Menü</button>
        </nav>`;
    }

    function shellHtml() {
      // Gece: masaüstünde sol ray; Yağmur: üst nav; diğerleri alt nav (CSS yerleştirir)
      if (layout === "gece") {
        return `
          <aside class="side">
            <div class="side-brand">
              <div class="name">${S.name}</div>
              <div class="meta"><b>${para(S.money)}</b>${S.gameClock}</div>
            </div>
            ${navHtml("side")}
          </aside>
          <div class="main-col">
            <header class="top top-mobile">
              <div class="name">${S.name}</div>
              <div class="meta"><b>${para(S.money)}</b>${S.gameClock}</div>
            </header>
            <main class="view" data-tab="${tab}">${bodyHtml()}</main>
            ${navHtml("bottom")}
          </div>`;
      }
      if (layout === "yagmur") {
        return `
          <header class="top top-bar">
            <div class="name">${S.name}</div>
            ${navHtml("top")}
            <div class="meta"><b>${para(S.money)}</b>${S.gameClock}</div>
          </header>
          <main class="view" data-tab="${tab}">${bodyHtml()}</main>
          ${navHtml("bottom")}`;
      }
      return `
        <header class="top">
          <div class="name">${S.name}</div>
          <div class="meta"><b>${para(S.money)}</b>${S.gameClock}</div>
        </header>
        <main class="view" data-tab="${tab}">${bodyHtml()}</main>
        ${navHtml("bottom")}`;
    }

    function bind() {
      root.querySelectorAll("button[data-tab]").forEach((b) => {
        b.addEventListener("click", () => {
          tab = b.dataset.tab;
          if (tab !== "menu") menuPage = null;
          render();
        });
      });
      root.querySelectorAll("[data-i]").forEach((b) => {
        b.addEventListener("click", () => {
          dm = Number(b.dataset.i);
          render();
        });
      });
      root.querySelectorAll("[data-m]").forEach((a) => {
        a.addEventListener("click", (e) => {
          e.preventDefault();
          menuPage = a.dataset.m;
          render();
        });
      });
      const back = root.querySelector("[data-back]");
      if (back)
        back.addEventListener("click", () => {
          menuPage = null;
          render();
        });
    }

    function render() {
      root.dataset.layout = layout;
      root.innerHTML = shellHtml();
      bind();
    }

    render();
  };
})();
