// Galatea as a living cloud (0.10): soft puffs around a glowing heart, no face.
// The same controls as her other bodies (avatar.js): update(dt, t), mouth(0..1), look(x, y),
// mood("idle"|"thinking"|"happy"|"alert"), gesture("nod"|"shake"|"tilt"|"greet").
//   - she breathes: the puffs swell and settle, and drift on their own slow currents;
//   - she speaks: the heart glows and the cloud billows out with the sound;
//   - she thinks: the puffs swirl faster and sparks circle her;
//   - her mood is her colour: calm blue, thinking violet, happy peach, alert amber;
//   - gestures move the whole cloud: a bob for a nod, a sway for a shake, a lean, a swell for hello.
// Textures are drawn on a canvas here: no image files, nothing loaded from anywhere.
import * as THREE from "./vendor/three/three.module.js";
import { makeGestures } from "./gestures.js";

const MOODS = {
  idle: { puff: 0xeef4ff, glow: 0x7fc4ff },
  thinking: { puff: 0xe9e2ff, glow: 0xa58bff },
  happy: { puff: 0xfff2e8, glow: 0xffb98a },
  alert: { puff: 0xfff0d6, glow: 0xffa940 },
};

// A soft round puff: opaque in the middle, fading to nothing, with a little uneven edge.
function puffTexture(size = 128, seed = 1) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d");
  const r = size / 2;
  let s = seed;
  const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  for (let i = 0; i < 6; i++) {          // a few overlapping blobs make the edge cloud-like, not a disc
    // offset + radius stay inside the canvas: a gradient cut by the edge would show as a straight line
    const x = r + (rnd() - 0.5) * r * 0.36, y = r + (rnd() - 0.5) * r * 0.36, rr = r * (0.5 + rnd() * 0.3);
    const grad = g.createRadialGradient(x, y, 0, x, y, rr);
    grad.addColorStop(0, "rgba(255,255,255,0.75)");
    grad.addColorStop(0.55, "rgba(255,255,255,0.45)");
    grad.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, size, size);
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function glowTexture(size = 128) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, "rgba(255,255,255,1)");
  grad.addColorStop(0.25, "rgba(255,255,255,0.45)");
  grad.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, size, size);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export function makeCloud(count = 64) {
  const root = new THREE.Group();          // follows the pointer and the gestures
  root.position.set(0, -0.55, 0);
  const swirl = new THREE.Group();         // turns slowly: faster when she thinks
  root.add(swirl);

  let seed = 7;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const textures = [1, 2, 3, 4].map((s) => puffTexture(128, s * 977));
  const glowTex = glowTexture();

  // The heart: a glow inside the cloud that brightens with her voice.
  const heartMat = new THREE.SpriteMaterial({ map: glowTex, color: MOODS.idle.glow, transparent: true, opacity: 0.5,
    depthWrite: false, blending: THREE.AdditiveBlending });
  const heart = new THREE.Sprite(heartMat);
  heart.scale.setScalar(2.2);
  heart.renderOrder = 2;
  swirl.add(heart);

  // The puffs: on a flattened ball with a flatter bottom, like a cumulus cloud.
  const puffs = [];
  for (let i = 0; i < count; i++) {
    const a = rnd() * Math.PI * 2, u = rnd() * 2 - 1, k = Math.cbrt(0.25 + rnd() * 0.75);
    const ring = Math.sqrt(1 - u * u);
    let y = u * 1.05 * k;
    if (y < -0.45) y = -0.45 - (y + 0.45) * 0.25;          // the flat underside
    const base = new THREE.Vector3(Math.cos(a) * ring * 1.8 * k, y, Math.sin(a) * ring * 0.95 * k);
    const mat = new THREE.SpriteMaterial({ map: textures[i % textures.length], color: MOODS.idle.puff, transparent: true,
      opacity: 0.8, depthWrite: false });
    const s = new THREE.Sprite(mat);
    s.material.rotation = rnd() * Math.PI * 2;
    const size = 1.0 + rnd() * 0.9 - Math.max(0, Math.abs(base.x) - 1.2) * 0.35;   // smaller at the ends
    s.userData = { base, size, phase: rnd() * 10, speed: 0.4 + rnd() * 0.6, spin: (rnd() - 0.5) * 0.25,
      shade: 0.8 + 0.2 * Math.min(1, Math.max(0, (y + 0.6) / 1.4)) };   // the underside a little darker
    swirl.add(s);
    puffs.push(s);
  }

  // Sparks: tiny lights that circle her while she thinks or speaks.
  const sparks = [];
  for (let i = 0; i < 18; i++) {
    const m = new THREE.SpriteMaterial({ map: glowTex, color: MOODS.idle.glow, transparent: true, opacity: 0,
      depthWrite: false, blending: THREE.AdditiveBlending });
    const s = new THREE.Sprite(m);
    s.scale.setScalar(0.14 + rnd() * 0.12);
    s.userData = { r: 2.0 + rnd() * 0.6, h: (rnd() - 0.5) * 1.4, w: 0.5 + rnd() * 0.9, phase: rnd() * Math.PI * 2 };
    root.add(s);
    sparks.push(s);
  }

  // A soft shadow under her, so she floats.
  const shadow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: 0x000000, transparent: true, opacity: 0.16,
    depthWrite: false }));
  shadow.scale.set(4.2, 0.6, 1);
  shadow.position.set(0, -2.05, -0.5);

  const group = new THREE.Group();
  group.add(root, shadow);

  const moves = makeGestures();
  const puffColor = new THREE.Color(MOODS.idle.puff), glowColor = new THREE.Color(MOODS.idle.glow);
  const wantPuff = new THREE.Color(), wantGlow = new THREE.Color(), tmp = new THREE.Color();
  let mood = "idle", voice = 0, voiceIn = 0, think = 0, look = new THREE.Vector2(), lookWant = new THREE.Vector2();
  let spinAngle = 0;

  return {
    object: group,
    kind: "cloud",
    width: 6.0,               // the camera backs off so this much always fits across a narrow stage
    look(x, y) { lookWant.set(Math.max(-1, Math.min(1, x)), Math.max(-1, Math.min(1, y))); },
    mouth(v) { voiceIn = Math.max(0, Math.min(1, v)); },
    mood(m) { mood = MOODS[m] ? m : "idle"; },
    gesture(name) { return moves.play(name); },
    update(dt, t) {
      const g = moves.update(dt);
      const f = Math.min(1, dt * 3);
      voice += (voiceIn - voice) * Math.min(1, dt * 14);
      think += ((mood === "thinking" ? 1 : 0) - think) * f;
      // colour follows the mood, slowly
      wantPuff.set(MOODS[mood].puff);
      wantGlow.set(MOODS[mood].glow);
      puffColor.lerp(wantPuff, Math.min(1, dt * 2));
      glowColor.lerp(wantGlow, Math.min(1, dt * 2));
      // she leans a little toward the pointer and floats
      look.lerp(lookWant, Math.min(1, dt * 2));
      const breath = Math.sin(t * 1.1);
      root.position.x = look.x * 0.35 + g.y * 2.2;
      root.position.y = -0.55 + Math.sin(t * 0.7) * 0.08 + look.y * 0.12 - g.x * 1.6;
      root.rotation.set(-look.y * 0.12 + g.x * 0.6, look.x * 0.25, g.z * 1.4 + Math.sin(t * 0.33) * 0.03);
      const greet = moves.active ? Math.max(0, g.x) * 0.6 : 0;
      root.scale.setScalar(1 + breath * 0.025 + voice * 0.035 + greet);
      spinAngle += dt * (0.06 + think * 0.5);
      swirl.rotation.y = spinAngle;
      // each puff drifts around its place and billows out with the voice
      for (const p of puffs) {
        const d = p.userData;
        const w = t * d.speed + d.phase;
        const out = 1 + voice * 0.1 * (0.6 + 0.4 * Math.sin(w * 3)) + breath * 0.02;
        p.position.set(d.base.x * out + Math.sin(w) * 0.07, d.base.y * out + Math.cos(w * 0.8) * 0.06,
          d.base.z * out + Math.sin(w * 0.6) * 0.05);
        p.scale.setScalar(d.size * (1 + Math.sin(w * 0.9) * 0.05 + voice * 0.08));
        p.material.rotation += d.spin * dt;
        tmp.copy(puffColor).multiplyScalar(d.shade).lerp(glowColor, 0.1 + voice * 0.15);
        p.material.color.copy(tmp);
      }
      // the heart
      heart.material.color.copy(glowColor);
      heart.material.opacity = 0.38 + voice * 0.55 + think * 0.12 + Math.sin(t * 2.2) * 0.04;
      heart.scale.setScalar(2.0 + voice * 1.0 + think * 0.3 + breath * 0.08);
      // sparks: out while thinking or speaking
      const spark = Math.max(think, voice * 0.8);
      for (const s of sparks) {
        const d = s.userData;
        const a = d.phase + t * d.w * (0.6 + think);
        s.position.set(Math.cos(a) * d.r, d.h + Math.sin(a * 1.7) * 0.2, Math.sin(a) * d.r * 0.5);
        s.material.color.copy(glowColor);
        s.material.opacity = spark * (0.55 + 0.45 * Math.sin(t * 4 + d.phase));
      }
      shadow.material.opacity = 0.13 - Math.sin(t * 0.7) * 0.025;
      shadow.scale.x = 4.2 * root.scale.x;
    },
  };
}
