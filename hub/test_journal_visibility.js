const assert = require("node:assert/strict");
global.window = {};
require("./web/api-map.js");
const note = "Ritim rutinime göre saat 23.21'de yatağa girmem gerekiyor, bu yüzden uykuma başlıyorum.";
const song = "Şarkının ritmi hoşuma gitti.";
const state = window.DESP_API.mapHome({
  life_log: [
    { minute: 1401, text: "Uykuya daldı", place: "bed", lines: [note, "Gözlerim kapanıyor."] },
    { minute: 1401, kind: "thought", text: note },
    { minute: 1300, kind: "thought", text: song },
  ],
  thoughts: [note, { label: "Enerji puanım düşük." }, song],
  now_doing: { note },
}, { todayIso: "2027-01-01", names: {} });
assert.equal(state.journal.length, 2);
assert.equal(state.journal[0].title, "Uykuya daldı");
assert.equal(state.journal[0].t, "23:21");
assert.deepEqual(state.journal[0].lines, ["Gözlerim kapanıyor."]);
assert.equal(state.journal[1].title, song);
assert.deepEqual(state.thoughts.map(t => t.label), [song]);
assert.ok(!JSON.stringify(state).includes(note));
