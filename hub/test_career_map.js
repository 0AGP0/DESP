const assert = require("node:assert/strict");
global.window = {};
require("./web/api-map.js");
const career = {
  status: "employed", title: "Dizgi", shift: "gece", tier_names: ["A", "B", "C", "D", "E"],
  tier: 1, xp: 59.99,
};
const opts = { todayIso: "2027-01-04", names: {} };
const legacy = window.DESP_API.mapHome({ career }, opts).career;
assert.equal(legacy.ladder[0].pay, 460);
const employment = { ladder: [{ name: "A", pay: 2400, xp: 0 }, { name: "B", pay: 3000, xp: 60 }] };
const next = window.DESP_API.mapHome({ career, employment }, opts).career;
assert.equal(next.title, "A");
assert.equal(next.xp, 59);
assert.equal(next.next, 60);
assert.equal(next.ladder[0].pay, 2400);
const passions = ["Salsa", "Uçurtma", "Piyano", "Dalış", "Cam işleme", "Harita"];
assert.deepEqual(window.DESP_API.mapHome({passions}, opts).passions, passions);
