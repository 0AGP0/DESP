// Kedi kasa: ekran takma animasyonu. Ölçüler mm, +Y ön, Z yukarı.
import * as THREE from "three";

const clamp = (v) => Math.min(1, Math.max(0, v));
const ease = (v) => { const t = clamp(v); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
const span = (t, a, b) => ease((t - a) / (b - a));
const mix = (a, b, t) => a + (b - a) * t;

const BACK = 34;   // ekranın başlangıçta geride durduğu mesafe
const OPEN = 40;   // kapatmadan önce kapağın önde durduğu mesafe

export const STEPS = [
  { name: "Hizala", dur: 5, cut: null,
    text: "Ön kapağın arkası açık. Ekranın camı kapağa baksın, pinleri alt kenarda ve arkaya dönük olsun.",
    cam: { az: 122, el: 20, r: 150, t: [0, -8, 27] } },
  { name: "İt", dur: 4.2, cut: null,
    text: "Ekranı kapağın arkasından düz it. İki yandaki duvarlar kartı yönlendirir.",
    cam: { az: 136, el: 22, r: 135, t: [0, -2, 26] } },
  { name: "Oturt", dur: 4.6, cut: "x",
    text: "Yandan kesit: kart sonuna kadar girince alttaki rafa oturur ve öndeki kenara dayanır.",
    cam: { az: 90, el: 0, r: 108, t: [0, 6, 25] } },
  { name: "İşlemci", dur: 4.6, cut: "z",
    text: "İşlemciyi arka kasanın tabanına koy ve geriye it. USB girişi arkadaki deliğe gelsin.",
    cam: { az: 55, el: 58, r: 130, t: [0, 8, 8] } },
  { name: "Kapat", dur: 5.6, cut: "z",
    text: "Kabloları ortaya topla, kapağı düz bastır. İki dayanak ekranı arkadan tutar, yandaki kilitler oturur.",
    cam: { az: 90, el: 89, r: 165, t: [0, 14, 14] } },
  { name: "Hazır", dur: 3.4, cut: null,
    text: "Ekran yerinde. Önden pencere, yanlardan duvarlar, arkadan dayanaklar tutuyor.",
    cam: { az: 24, el: 12, r: 150, t: [0, 0, 31] } },
];
export const TOTAL = STEPS.reduce((s, x) => s + x.dur, 0);
const START = STEPS.map((_, i) => STEPS.slice(0, i).reduce((s, x) => s + x.dur, 0));
export const stepStart = (i) => START[i];

function camPos(c, fit) {
  const az = THREE.MathUtils.degToRad(c.az), el = THREE.MathUtils.degToRad(c.el), r = c.r * fit;
  return new THREE.Vector3(
    c.t[0] + r * Math.cos(el) * Math.sin(az),
    c.t[1] + r * Math.cos(el) * Math.cos(az),
    c.t[2] + r * Math.sin(el));
}

function sectionMesh(geo, axis, at, base, cap) {
  const g = geo.index ? geo.toNonIndexed() : geo;
  const p = g.getAttribute("position");
  const k = axis === "x" ? 0 : 2;
  const col = new Float32Array(p.count * 3);
  const a = new THREE.Color(base), b = new THREE.Color(cap);
  for (let i = 0; i < p.count; i += 3) {
    const on = [0, 1, 2].every((j) => Math.abs(p.array[(i + j) * 3 + k] - at) < 0.01);
    const c = on ? b : a;
    for (let j = 0; j < 3; j++) c.toArray(col, (i + j) * 3);
  }
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  return new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.7, side: THREE.DoubleSide }));
}

function makeArrow() {
  const mat = new THREE.MeshBasicMaterial({ color: 0xffc23d, depthTest: false, transparent: true });
  const g = new THREE.Group();
  const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.9, 0.9, 9, 16), mat);
  const head = new THREE.Mesh(new THREE.ConeGeometry(2.6, 5, 20), mat);
  shaft.position.y = -2.5; head.position.y = 4.5;
  for (const m of [shaft, head]) { m.renderOrder = 10; g.add(m); }
  g.userData.mat = mat;
  return g;
}

function glow(w, d, h, x, y, z, color = 0xffc23d) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, d, h),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.9, depthTest: false, depthWrite: false, toneMapped: false }));
  m.position.set(x, y, z);
  m.renderOrder = 9;
  return m;
}

export function createAssembly({ scene, camera, controls, G, parts, meta, labelRoot }) {
  const sec = meta.section;
  const pcbY = meta.oled.pcb_y, seat = meta.oled.seat_z_design;
  const half = meta.oled.channel_w / 2;

  // Ek parçalar ayrı gruplarda; izleyicinin saydamlık ayarı bunlara dokunmaz.
  const X = { cover: new THREE.Group(), main: new THREE.Group(), oled: new THREE.Group() };
  Object.values(X).forEach((g) => scene.add(g));
  const cuts = {
    x: { cover: sectionMesh(parts.coverX, "x", sec.x, 0x8d8880, 0x3f7fd0), main: sectionMesh(parts.mainX, "x", sec.x, 0x8d8880, 0xd0603f) },
    z: { cover: sectionMesh(parts.coverZ, "z", sec.z, 0x8d8880, 0x3f7fd0), main: sectionMesh(parts.mainZ, "z", sec.z, 0x8d8880, 0xd0603f) },
  };
  for (const c of Object.values(cuts)) for (const k of ["cover", "main"]) X[k].add(c[k]);

  // Kesitte ekran dolu bir profil olarak çizilir.
  const flat = (w, d, h, x, y, z, color) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), new THREE.MeshBasicMaterial({ color, toneMapped: false }));
    m.position.set(x, y, z);
    return m;
  };
  const profX = new THREE.Group(), profZ = new THREE.Group();
  const px = sec.x + 0.3, w = 2 * sec.x;
  profX.add(
    flat(w, 1.2, 27.8, 0, pcbY, seat + 13.9, 0x7fd0ff),
    flat(w, 1.5, 19.26, 0, pcbY + 1.35, seat + 2.5 + 9.63, 0xe9f6ff),
    flat(21.6, 1.4, 15.2, 0, pcbY - 1.3, seat + 14.4, 0x4f9fd0),
    flat(17.8, 2.5, 2.5, 0, pcbY - 1.85, seat + 1.4, 0x555555),
    flat(16, 6, 0.64, 0, pcbY - 6.1, seat + 1.4, 0xe0b84a));
  const pz = sec.z + 0.3;
  profZ.add(
    flat(27.3, 1.2, 0.2, 0, pcbY, pz, 0x7fd0ff),
    flat(26.7, 1.5, 0.2, 0, pcbY + 1.35, pz, 0xe9f6ff),
    flat(21.6, 1.4, 0.2, 0, pcbY - 1.3, pz, 0x4f9fd0));
  X.oled.add(profX, profZ);

  const arrow = makeArrow();
  scene.add(arrow);

  const shelfW = half - sec.shelf_x, shelfX = (half + sec.shelf_x) / 2;
  const stopX = (sec.stop_x[0] + sec.stop_x[1]) / 2, stopW = sec.stop_x[1] - sec.stop_x[0];
  const marks = {
    shelf: glow(0.3, 7.6, 1.4, px + 0.3, pcbY - 3, seat - 0.7),
    front: glow(0.3, 1.0, 3.6, px + 0.3, pcbY + 2.7, seat + 20.2),
    front2: glow(0.3, 1.0, 3.0, px + 0.3, pcbY + 2.7, seat + 4.2),
    rails: [-1, 1].map((s) => glow(shelfW, 8, 0.4, s * shelfX, 9.6, seat + 0.25)),
    stops: [-1, 1].map((s) => glow(stopW + 0.6, 1.6, 0.4, s * stopX, sec.stop_y - 0.5, pz + 0.4)),
    locks: [-1, 1].map((s) => glow(2, 3.4, 0.4, s * 21.1, 2.3, pz + 0.4, 0x6fe0a8)),
  };
  marks.rails.forEach((m) => { m.material.depthTest = true; });
  X.cover.add(marks.shelf, marks.front, marks.front2, ...marks.rails);
  X.main.add(...marks.stops, ...marks.locks);
  const allMarks = [marks.shelf, marks.front, marks.front2, ...marks.rails, ...marks.stops, ...marks.locks];

  const pinMat = parts.pinMat;
  const pinBase = pinMat.color.clone(), pinGlow = new THREE.Color(0xffd24a);

  const labels = [];
  function label(text, parent, pos, cls = "") {
    const el = document.createElement("div");
    el.className = "tag " + cls;
    el.textContent = text;
    labelRoot.appendChild(el);
    const l = { el, parent, pos: new THREE.Vector3(...pos), on: false };
    labels.push(l);
    return l;
  }
  const L = {
    pins: label("Pinler altta", G.oled, [0, pcbY - 7, seat - 5], "hot"),
    glass: label("Cam kapağa bakar", G.oled, [0, pcbY + 2, seat + 33]),
    cover: label("Ön kapak", G.cover, [0, 8, 59]),
    shelf: label("Raf", G.cover, [sec.x, pcbY - 3, seat - 4.5], "hot"),
    front: label("Ön kenar", G.cover, [sec.x, pcbY + 14, seat + 20], "hot"),
    screen: label("Ekran", G.oled, [sec.x, pcbY - 7.5, seat + 14]),
    usb: label("USB bu uçta", G.esp, [0, -13, 13], "hot"),
    body: label("Arka kasa", G.main, [-29, -6, sec.z]),
    stop: label("Dayanak", G.main, [-stopX, -3, sec.z], "hot"),
    lock: label("Kilit", G.main, [27.5, 2, sec.z], "ok"),
    mid: label("Kablo boşluğu", G.main, [0, -8, sec.z]),
  };

  const state = { active: false, playing: false, t: 0, step: -1, free: false, fit: 1 };
  const v = new THREE.Vector3();

  function stepAt(t) {
    for (let i = STEPS.length - 1; i >= 0; i--) if (t >= START[i]) return i;
    return 0;
  }

  function setCut(cut) {
    parts.cover.visible = parts.main.visible = !cut;
    for (const k of ["x", "z"]) cuts[k].cover.visible = cuts[k].main.visible = cut === k;
    profX.visible = cut === "x";
    profZ.visible = cut === "z";
  }

  function setArrow(x, y, z, dir, a) {
    arrow.visible = a > 0.01;
    arrow.position.set(x, y, z);
    arrow.rotation.set(0, 0, dir > 0 ? 0 : Math.PI);
    arrow.userData.mat.opacity = a;
  }

  function show(m, a) { m.visible = a > 0.01; m.material.opacity = a; }

  function apply(t) {
    const i = stepAt(t), s = STEPS[i], u = clamp((t - START[i]) / s.dur);
    if (i !== state.step) { state.step = i; state.free = false; }
    setCut(s.cut);
    allMarks.forEach((m) => (m.visible = false));
    labels.forEach((l) => (l.on = false));
    arrow.visible = false;
    pinMat.color.copy(pinBase); pinMat.emissive.setRGB(0, 0, 0);
    const pulse = 0.9 + 0.1 * Math.sin(t * 7);
    const bob = Math.sin(t * 6) * 1.2;
    let coverY = 0, oledY = 0, espY = 0, espZ = 0;
    G.cover.visible = i !== 3;
    G.oled.visible = i !== 3 && !s.cut;
    G.main.visible = G.esp.visible = i >= 3;
    X.cover.visible = X.oled.visible = i !== 3;
    X.main.visible = i >= 3;

    if (i === 0) {
      oledY = -BACK;
      pinMat.color.copy(pinGlow); pinMat.emissive.setRGB(0.6 * pulse, 0.4 * pulse, 0);
      L.glass.on = L.cover.on = true; L.pins.on = t > 2.8;
    } else if (i === 1) {
      oledY = mix(-BACK, 0, span(u, 0.08, 0.82));
      marks.rails.forEach((m) => show(m, 0.8));
      setArrow(0, pcbY + oledY - 4 + bob, seat + 35, 1, 1 - span(u, 0.75, 0.9));
    } else if (i === 2) {
      oledY = mix(-16, 0, span(u, 0.15, 0.55));
      const a = span(u, 0.5, 0.62);
      show(marks.shelf, a * pulse); show(marks.front, a * pulse); show(marks.front2, a * pulse);
      L.shelf.on = L.front.on = a > 0.5;
      L.screen.on = true;
    } else if (i === 3) {
      espY = mix(32, 3, span(u, 0.08, 0.5)) - 3 * span(u, 0.74, 0.9);
      espZ = mix(8, 0, span(u, 0.52, 0.74));
      L.usb.on = L.body.on = true;
    } else if (i === 4) {
      coverY = oledY = mix(OPEN, 0, span(u, 0.15, 0.65));
      setArrow(-29, 10 + coverY - bob, sec.z, -1, 1 - span(u, 0.55, 0.68));
      const a = span(u, 0.62, 0.72);
      marks.stops.forEach((m) => show(m, a * pulse));
      marks.locks.forEach((m) => show(m, a * pulse));
      L.stop.on = L.lock.on = L.mid.on = a > 0.5;
    }
    G.cover.position.set(0, coverY, 0);
    G.oled.position.set(0, oledY, 0);
    G.main.position.set(0, 0, 0);
    G.esp.position.set(0, espY, espZ);
    for (const k in X) X[k].position.copy(G[k].position);

    if (!state.free) {
      const closeCam = (o) => ({ ...STEPS[4].cam, t: [0, o / 2, 14], r: 118 + o * 0.8 });
      const to = i === 4 ? closeCam(coverY) : s.cam;
      // İlk adımda önce ekranın önü görünür, sonra kamera arkaya döner.
      // Kesite girip çıkarken kamera doğrudan geçer.
      const from = i === 0 ? { ...to, az: 66, el: 16 } : STEPS[i - 1].cut !== s.cut ? to : STEPS[i - 1].cam;
      const k = i === 0 ? span(t, 1.3, 3.4) : span((t - START[i]), 0, 1.1);
      const c = { az: mix(from.az, to.az, k), el: mix(from.el, to.el, k), r: mix(from.r, to.r, k), t: to.t.map((q, j) => mix(from.t[j], q, k)) };
      camera.up.set(0, 0, 1);
      camera.position.copy(camPos(c, state.fit));
      controls.target.set(...c.t);
      camera.lookAt(controls.target);
    }
    return i;
  }

  function placeLabels(w, h) {
    scene.updateMatrixWorld();
    camera.updateMatrixWorld();
    for (const l of labels) {
      l.el.style.display = state.active && l.on ? "block" : "none";
      if (!state.active || !l.on) continue;
      l.parent.localToWorld(v.copy(l.pos)).project(camera);
      const x = Math.min(w - 60, Math.max(60, (v.x * 0.5 + 0.5) * w));
      l.el.style.transform = `translate(${x}px, ${(-v.y * 0.5 + 0.5) * h}px) translate(-50%, -50%)`;
    }
  }

  controls.addEventListener("start", () => { if (state.active) state.free = true; });

  setCut(null);
  allMarks.forEach((m) => (m.visible = false));
  arrow.visible = false;

  return {
    state,
    start() { state.active = true; state.playing = true; state.t = 0; state.step = -1; state.free = false; return apply(0); },
    stop() {
      state.active = state.playing = false;
      setCut(null);
      allMarks.forEach((m) => (m.visible = false));
      arrow.visible = false;
      pinMat.color.copy(pinBase); pinMat.emissive.setRGB(0, 0, 0);
      Object.values(X).forEach((g) => (g.visible = false));
      labels.forEach((l) => (l.el.style.display = "none"));
    },
    seek(t) { state.t = Math.min(TOTAL, Math.max(0, t)); return apply(state.t); },
    tick(dt) {
      if (state.playing) {
        state.t += dt;
        if (state.t >= TOTAL + 1.2) state.t = 0;
      }
      return apply(Math.min(state.t, TOTAL));
    },
    placeLabels,
  };
}
