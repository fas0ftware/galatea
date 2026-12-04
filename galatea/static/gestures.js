// Small head gestures (Galatea 0.5): a nod, a shake, a curious tilt, a greeting.
// Pure math, no three.js, so the same code moves her own body and a VRM neck, and node can test it.
// Each gesture gives head rotation offsets in radians over its progress p in 0..1:
//   x: down (+) / up (-), y: turn, z: tilt. Every one starts and ends at 0, so nothing jumps.

const bell = (p) => Math.sin(Math.PI * p);                          // 0 -> 1 -> 0
const plateau = (p, edge) => Math.min(1, p / edge, (1 - p) / edge);  // up, hold, down

export const GESTURES = {
  // two dips: "yes", "done"
  nod: { dur: 0.9, at: (p) => ({ x: 0.13 * (1 - Math.cos(4 * Math.PI * p)) / 2, y: 0, z: 0 }) },
  // side to side, fading in and out: "no", "that failed"
  shake: { dur: 1.1, at: (p) => ({ x: 0, y: 0.17 * Math.sin(5 * Math.PI * p) * bell(p), z: 0 }) },
  // the head leans and stays a moment: listening, a question
  tilt: { dur: 2.2, at: (p) => ({ x: -0.03 * plateau(p, 0.2), y: 0.05 * plateau(p, 0.2), z: 0.14 * plateau(p, 0.2) }) },
  // a slow small bow with a lean: hello
  greet: { dur: 1.3, at: (p) => ({ x: 0.11 * bell(p), y: 0, z: 0.06 * bell(p) }) },
};

const ZERO = Object.freeze({ x: 0, y: 0, z: 0 });

// One gesture at a time; a new one takes over from where the head is, fading the old one out.
export function makeGestures() {
  let cur = null, t = 0, from = ZERO, fade = 0;
  return {
    play(name) {
      const g = GESTURES[name];
      if (!g) return false;
      from = cur ? this.offset() : ZERO;
      fade = cur ? 0.25 : 0;
      cur = g;
      t = 0;
      return true;
    },
    get active() { return cur !== null || fade > 0; },
    update(dt) {
      if (!cur && fade <= 0) return ZERO;
      t += Math.max(0, dt);
      fade = Math.max(0, fade - dt);
      return this.offset();
    },
    offset() {
      const o = cur ? cur.at(Math.min(1, t / cur.dur)) : ZERO;
      if (cur && t >= cur.dur) cur = null;
      const k = fade / 0.25;   // the old gesture's share, 1 -> 0
      return { x: o.x + from.x * k, y: o.y + from.y * k, z: o.z + from.z * k };
    },
  };
}

// Which gesture fits a sentence she is about to say (Turkish and English).
export function gestureFor(text) {
  const s = String(text || "").toLocaleLowerCase("tr");
  if (/^(merhaba|selam|günaydın|iyi akşamlar|hello|hi\b|good (morning|evening))/.test(s)) return "greet";
  if (/takıldı|başarısız|hata verdi|çalışmıyor|olmadı|stuck|failed|not running|didn't work/.test(s)) return "shake";
  if (/bitirdi|tamamlandı|hazır|tamam\b|finished|done\b|ready/.test(s)) return "nod";
  if (/\?\s*$/.test(s)) return "tilt";
  return null;
}
