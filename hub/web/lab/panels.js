/** Yüzey içerikleri — Türkçe, canlılık illüzyonu (ajanda yok). */
window.DESP_PANELS = {
  /** Bakışta: yalnız şimdi */
  simdi(S, U) {
    return `
      <div class="g-sec g-now">
        <div class="g-now-label">Şimdi</div>
        <div class="g-where"><strong>${S.room}</strong></div>
        <div class="g-doing">${S.doing}</div>
        <div class="g-muted-line">${S.channelNow}</div>
        ${U.alerts(S.alerts)}
      </div>
      <div class="g-sec">${U.vitalsRings(S)}</div>
      <div class="g-sec"><h3>İhtiyaçlar</h3>${U.needsBlock(S.needs)}</div>
      <div class="g-sec">
        <h3>Bugün şimdiye kadar</h3>
        <p class="g-prose">${S.digest}</p>
      </div>
      ${S.pending ? `<div class="g-pending">Bekliyor</div>` : ""}
    `;
  },

  /** Yaşananlar: tek akış, gelecek yok */
  hikaye(S, U) {
    const items = [];
    S.lifeLog.forEach((e) => items.push({ t: e.t, kind: "olay", text: e.text }));
    S.thoughts.forEach((t, i) =>
      items.push({ t: i === 0 ? "şimdi" : "az önce", kind: "düşünce", text: t })
    );
    S.surf
      .filter((s) => !s.pending)
      .forEach((s) =>
        items.push({
          t: s.channel,
          kind: "gezinme",
          text: `<strong>${s.title}</strong> — ${s.note}`,
        })
      );
    const pendingSurf = S.surf.filter((s) => s.pending);
    return `
      <div class="g-sec"><h3>Yaşananlar</h3>
        ${items
          .map(
            (it) => `
          <div class="g-line g-live" data-kind="${it.kind}">
            <span class="g-kind">${it.kind}</span>
            <time>${it.t}</time>
            <div>${it.text}</div>
          </div>`
          )
          .join("")}
      </div>
      ${U.sleepBlock(S.sleep) ? `<div class="g-sec"><h3>Son uyku</h3>${U.sleepBlock(S.sleep)}</div>` : ""}
      ${pendingSurf
        .map(
          (s) =>
            `<div class="g-pending">Gezinme içeriği bekliyor · ${s.channel}</div>`
        )
        .join("")}
    `;
  },

  yazisma(S, U) {
    const first = S.dms[0];
    return `
      <div class="g-dm-list">
        ${S.dms
          .map(
            (m, i) => `
          <button type="button" class="g-dm-item ${i === 0 ? "on" : ""} ${m.unread ? "okunmamis" : ""}" data-dm="${i}">
            <strong>${m.peer}</strong>
            <span>${m.channel} · ${m.when}</span>
          </button>`
          )
          .join("")}
      </div>
      <div class="g-dm-thread" id="dm-thread">
        ${first.thread
          .map(
            (msg) => `
          <div class="g-msg ${msg.who === S.name ? "ben" : ""}">
            <div class="g-msg-m">${msg.who} · ${msg.t}</div>
            <div class="g-msg-t">${msg.text}</div>
          </div>`
          )
          .join("")}
      </div>
    `;
  },

  sosyal(S, U) {
    return `
      <div class="g-sec">
        ${S.feed.map((f) => U.feedCard(f)).join("")}
      </div>
      <div class="g-sec"><h3>Duvar</h3>
        ${S.wall
          .map(
            (w) =>
              `<div class="g-line"><strong>${w.who}</strong> · ${w.text} <span class="g-mute">${w.ago}</span></div>`
          )
          .join("")}
      </div>
      <div class="g-sec"><h3>Keşif</h3>
        <div class="g-line">${S.discovery.text}</div>
        <div class="g-muted-line">${S.discovery.status === "bekliyor" ? "Bekliyor" : S.discovery.status}</div>
      </div>
    `;
  },

  dunya(S, U) {
    return `
      <div class="g-sec g-econ-grid">
        <div><div class="g-mlab">Mevsim</div><div>${S.calendar.season}</div></div>
        <div><div class="g-mlab">Hafta sonu</div><div>${S.calendar.weekend ? "Evet" : "Hayır"}</div></div>
        <div><div class="g-mlab">Piyasa</div><div>${S.market.regime}</div></div>
        <div><div class="g-mlab">Enflasyon</div><div>${S.market.inflation}</div></div>
      </div>
      <div class="g-sec"><h3>Bülten</h3>
        ${S.world.map((w) => `<div class="g-line"><strong>${w.kind}</strong> — ${w.text}</div>`).join("")}
      </div>
    `;
  },

  ekonomi(S, U) {
    return `
      <div class="g-sec g-econ-grid">
        <div><div class="g-mlab">Nakit</div><div class="g-big">${U.para(S.money)}</div></div>
        <div><div class="g-mlab">Borç</div><div class="g-big">${U.para(S.debt)}</div></div>
        <div><div class="g-mlab">Yatırım</div><div class="g-big">${U.para(S.invested)}</div></div>
        <div><div class="g-mlab">Kira</div><div class="g-big">${S.rentDue} gün · ${U.para(S.rentAmount)}</div></div>
      </div>
      <div class="g-sec"><h3>Birikim</h3>
        <div class="g-muted-line">${S.savingsGoal.label} · ${U.para(S.savingsGoal.target)}</div>
        ${U.meterRow("Birikim", S.savingsGoal.progress)}
      </div>
      <div class="g-sec"><h3>Hareketler</h3>
        ${S.economy.map((e) => `<div class="g-line"><time>${e.t}</time>${e.text}</div>`).join("")}
      </div>
      <div class="g-sec"><h3>Eşyalar</h3>
        ${S.orders.map((o) => U.orderRow(o)).join("")}
      </div>
      <div class="g-sec"><h3>Evcil</h3>
        <div class="g-line"><strong>${S.pet.name}</strong> · ${S.pet.species} · ${S.pet.stage} · ${S.pet.mood}</div>
        ${U.meterRow("Bakım", S.pet.care)}
      </div>
    `;
  },

  kariyer(S, U) {
    return `
      <div class="g-sec">
        <h3>${S.career.title}</h3>
        <div class="g-muted-line">${S.career.employer} · ${S.career.shift} vardiya · Kademe ${S.career.level}</div>
        ${U.meterRow("Deneyim", Math.round((100 * S.career.xp) / S.career.next))}
      </div>
      <div class="g-sec"><h3>Yaşam amacı</h3>
        <div class="g-muted-line">${S.lifeGoal.label}</div>
        ${U.meterRow("İlerleme", S.lifeGoal.progress)}
      </div>
      <div class="g-sec"><h3>Kişilik</h3>${U.traitBars(S.traits)}</div>
      <div class="g-sec"><h3>Yaş</h3><div class="g-line">${S.age} · ${S.lifeStage}</div></div>
    `;
  },

  iliski(S, U) {
    return `<div class="g-sec">${S.bonds.map((b) => U.bondRow(b)).join("")}</div>`;
  },

  anilar(S, U) {
    const layerTr = { gün: "Gün", hafta: "Hafta", yıl: "Yıl" };
    return `
      <div class="g-timeline">
        ${S.memories
          .map(
            (m) => `
          <div class="g-tl-item" data-layer="${m.layer}">
            <div class="g-tl-l">${layerTr[m.layer] || m.layer}</div>
            <div class="g-tl-b"><strong>${m.day}</strong><p>${m.text}</p></div>
          </div>`
          )
          .join("")}
      </div>
    `;
  },
};

window.wireDm = function (S) {
  document.querySelectorAll("[data-dm]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-dm]").forEach((b) => b.classList.remove("on"));
      btn.classList.add("on");
      const m = S.dms[Number(btn.dataset.dm)];
      const box = document.getElementById("dm-thread");
      if (!box || !m) return;
      box.innerHTML = m.thread
        .map(
          (msg) => `
        <div class="g-msg ${msg.who === S.name ? "ben" : ""}">
          <div class="g-msg-m">${msg.who} · ${msg.t}</div>
          <div class="g-msg-t">${msg.text}</div>
        </div>`
        )
        .join("");
    });
  });
};
