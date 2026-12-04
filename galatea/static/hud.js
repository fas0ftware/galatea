// Galatea as a holographic core (0.11): rings of light around a glowing heart, a circle of sound
// bars that move with her voice, a scanning sweep while she thinks. Original design in the spirit
// of film holograms; everything is drawn here from lines and rings (no image or model files).
// The same controls as her other bodies: update(dt, t), mouth(0..1), look(x, y),
// mood("idle"|"thinking"|"happy"|"alert"), gesture("nod"|"shake"|"tilt"|"greet").
import * as THREE from "./vendor/three/three.module.js";
import { makeGestures } from "./gestures.js";

const MOODS = {
  idle: 0x55d6ff,      // cyan
  thinking: 0x7aa8ff,  // cooler blue, faster
  happy: 0x6dffc8,     // teal green
  alert: 0xffb03a,     // amber
};
const BARS = 72;

function glowTexture(size = 128) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, "rgba(255,255,255,1)");
  grad.addColorStop(0.2, "rgba(255,255,255,0.6)");
  grad.addColorStop(0.5, "rgba(255,255,255,0.15)");
  grad.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

const add = (opacity) => ({ transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });

function circle(r, opacity, segments = 128) {
  const pts = [];
  for (let i = 0; i <= segments; i++) {
    const a = (i / segments) * Math.PI * 2;
    pts.push(new THREE.Vector3(Math.cos(a) * r, Math.sin(a) * r, 0));
  }
  return new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: MOODS.idle, ...add(opacity) }));
}

// thick arcs: [start, length] in turns
function arcs(inner, outer, parts, opacity) {
  const g = new THREE.Group();
  for (const [start, len] of parts) {
    const m = new THREE.Mesh(new THREE.RingGeometry(inner, outer, 64, 1, start * Math.PI * 2, len * Math.PI * 2),
      new THREE.MeshBasicMaterial({ color: MOODS.idle, ...add(opacity) }));
    g.add(m);
  }
  return g;
}

function ticks(r, n, long, short, opacity) {
  const pos = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2, l = i % 6 === 0 ? long : short;
    pos.push(Math.cos(a) * r, Math.sin(a) * r, 0, Math.cos(a) * (r + l), Math.sin(a) * (r + l), 0);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: MOODS.idle, ...add(opacity) }));
}

export function makeHud() {
  const group = new THREE.Group();
  const root = new THREE.Group();          // tilts toward the pointer, moves with gestures
  root.position.set(0, -0.6, 0);
  group.add(root);
  const tex = glowTexture();
  const tinted = [];                        // every material that takes the mood colour
  const keep = (o) => { o.traverse((x) => { if (x.material) tinted.push(x.material); }); return o; };

  // the heart
  const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, color: MOODS.idle, ...add(0.55) }));
  halo.scale.setScalar(2.4);
  const core = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, color: 0xffffff, ...add(0.9) }));
  core.scale.setScalar(0.55);
  root.add(keep(halo), core);
  const coreRing = keep(circle(0.42, 0.9));
  root.add(coreRing);
  const coreArcs = keep(arcs(0.5, 0.56, [[0, 0.2], [0.33, 0.2], [0.66, 0.2]], 0.75));
  root.add(coreArcs);

  // the sound: bars around the heart, longer when she speaks
  const barPos = new Float32Array(BARS * 6);
  const barGeo = new THREE.BufferGeometry();
  barGeo.setAttribute("position", new THREE.BufferAttribute(barPos, 3));
  const bars = keep(new THREE.LineSegments(barGeo, new THREE.LineBasicMaterial({ color: MOODS.idle, ...add(0.9) })));
  root.add(bars);
  const barLen = new Float32Array(BARS);

  // the rings, each turning at its own speed
  const layers = [
    { o: keep(circle(1.05, 0.35)), speed: 0 },
    { o: keep(arcs(1.18, 1.26, [[0.02, 0.18], [0.27, 0.06], [0.4, 0.22], [0.7, 0.12], [0.86, 0.1]], 0.55)), speed: 0.22 },
    { o: keep(ticks(1.42, 120, 0.12, 0.05, 0.5)), speed: -0.08 },
    { o: keep(arcs(1.68, 1.7, [[0, 0.46], [0.5, 0.46]], 0.45)), speed: 0.05 },
    { o: keep(arcs(1.78, 1.86, Array.from({ length: 24 }, (_, i) => [i / 24, 0.022]), 0.5)), speed: -0.15 },
    { o: keep(circle(2.12, 0.22)), speed: 0 },
    { o: keep(arcs(2.18, 2.26, [[0.1, 0.05], [0.35, 0.05], [0.6, 0.05], [0.85, 0.05]], 0.7)), speed: 0.03 },
  ];
  for (const l of layers) root.add(l.o);

  // the sweep: a pale wedge that circles while she thinks
  const sweep = new THREE.Mesh(new THREE.RingGeometry(0.6, 2.1, 48, 1, 0, Math.PI * 0.35),
    new THREE.MeshBasicMaterial({ color: MOODS.idle, ...add(0) }));
  tinted.push(sweep.material);
  root.add(sweep);

  // dust of light drifting around
  const N = 140, dust = new Float32Array(N * 3), seeds = [];
  for (let i = 0; i < N; i++) {
    const a = Math.random() * Math.PI * 2, r = 1.0 + Math.random() * 1.6;
    seeds.push({ a, r, z: (Math.random() - 0.5) * 0.8, w: (Math.random() - 0.5) * 0.3 });
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.BufferAttribute(dust, 3));
  const dustPts = keep(new THREE.Points(dustGeo, new THREE.PointsMaterial({ color: MOODS.idle, size: 0.035, ...add(0.6) })));
  root.add(dustPts);

  const moves = makeGestures();
  const color = new THREE.Color(MOODS.idle), want = new THREE.Color();
  let mood = "idle", voice = 0, voiceIn = 0, think = 0, flare = 0;
  const look = new THREE.Vector2(), lookWant = new THREE.Vector2();

  return {
    object: group,
    kind: "hud",
    width: 5.2,
    look(x, y) { lookWant.set(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y))); },
    mouth(v) { voiceIn = Math.max(0, Math.min(1, v)); },
    mood(m) { mood = MOODS[m] ? m : "idle"; },
    gesture(name) { if (name === "greet") flare = 1; return moves.play(name); },
    update(dt, t) {
      const g = moves.update(dt);
      voice += (voiceIn - voice) * Math.min(1, dt * 16);
      think += ((mood === "thinking" ? 1 : 0) - think) * Math.min(1, dt * 3);
      flare = Math.max(0, flare - dt * 0.8);
      want.set(MOODS[mood]);
      color.lerp(want, Math.min(1, dt * 3));
      for (const m of tinted) if (m !== core.material) m.color.copy(color);

      // a hologram plate: a little tilt toward the pointer, and the gestures
      look.lerp(lookWant, Math.min(1, dt * 2.5));
      root.rotation.set(-look.y * 0.25 + g.x * 2.2, look.x * 0.35 + g.y * 2.2, g.z * 1.5);
      root.position.y = -0.6 + Math.sin(t * 0.8) * 0.04;
      root.scale.setScalar(1 + voice * 0.03 + flare * 0.08 + Math.sin(t * 1.2) * 0.008);

      const fast = 1 + think * 3 + voice * 1.5;
      layers.forEach((l, i) => { l.o.rotation.z += dt * l.speed * fast; l.o.position.z = (i - 3) * 0.04 * (1 + voice); });
      coreArcs.rotation.z -= dt * (0.8 + think * 3);
      halo.material.opacity = 0.42 + voice * 0.5 + think * 0.15 + Math.sin(t * 2) * 0.05;
      halo.scale.setScalar(2.2 + voice * 0.9 + flare * 0.6);
      core.scale.setScalar(0.5 + voice * 0.35 + Math.sin(t * 3) * 0.02);
      sweep.rotation.z -= dt * (1.2 + think * 1.5);
      sweep.material.opacity = 0.03 + think * 0.12;

      // the sound bars: a steady murmur, and real length with her voice
      for (let i = 0; i < BARS; i++) {
        const a = (i / BARS) * Math.PI * 2;
        const wave = 0.5 + 0.5 * Math.sin(t * 7 + i * 0.9) * Math.sin(t * 3.1 + i * 0.37);
        const target = 0.03 + think * 0.06 * (0.5 + 0.5 * Math.sin(t * 5 + i * 0.5)) + voice * (0.15 + 0.45 * wave);
        barLen[i] += (target - barLen[i]) * Math.min(1, dt * 18);
        const r0 = 0.66, r1 = r0 + barLen[i];
        barPos.set([Math.cos(a) * r0, Math.sin(a) * r0, 0, Math.cos(a) * r1, Math.sin(a) * r1, 0], i * 6);
      }
      barGeo.attributes.position.needsUpdate = true;

      for (let i = 0; i < N; i++) {
        const s = seeds[i];
        const a = s.a + t * s.w * (1 + think);
        dust[i * 3] = Math.cos(a) * s.r;
        dust[i * 3 + 1] = Math.sin(a) * s.r;
        dust[i * 3 + 2] = s.z + Math.sin(t + i) * 0.05;
      }
      dustGeo.attributes.position.needsUpdate = true;
    },
  };
}
