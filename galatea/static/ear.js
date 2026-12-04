// Recording for speech recognition on this computer (Galatea 0.6).
// While the button is held the microphone is recorded at the sound card's own rate; on release
// it becomes 16 kHz 16-bit mono (what Vosk wants) and goes to Galatea's own server, nowhere else.

export const RATE = 16000;
export const MAX_SECONDS = 30;

// Float chunks (-1..1) at `fromRate` -> Int16Array at 16 kHz: linear resampling, clipped, capped.
export function toPCM16(chunks, fromRate) {
  const total = chunks.reduce((n, c) => n + c.length, 0);
  const all = new Float32Array(total);
  let at = 0;
  for (const c of chunks) { all.set(c, at); at += c.length; }
  const step = fromRate / RATE;
  const n = Math.min(Math.floor(total / step), RATE * MAX_SECONDS);
  const out = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const pos = i * step, j = Math.floor(pos), f = pos - j;
    const v = (all[j] ?? 0) * (1 - f) + (all[j + 1] ?? all[j] ?? 0) * f;
    const c = Math.max(-1, Math.min(1, v));
    out[i] = c < 0 ? Math.round(c * 0x8000) : Math.round(c * 0x7fff);
  }
  return out;
}

// Starts recording; resolves to { stop() -> Promise<ArrayBuffer> }. Throws if the microphone is refused.
export async function record() {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  const ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(stream);
  // ScriptProcessor is old but needs no extra module file (the page's CSP allows only its own scripts).
  const proc = ctx.createScriptProcessor(4096, 1, 1);
  const chunks = [];
  let samples = 0;
  proc.onaudioprocess = (ev) => {
    if (samples > ctx.sampleRate * MAX_SECONDS) return;
    const c = new Float32Array(ev.inputBuffer.getChannelData(0));
    chunks.push(c);
    samples += c.length;
  };
  src.connect(proc);
  proc.connect(ctx.destination);   // Chrome only runs the processor when it is connected
  return {
    async stop() {
      src.disconnect();
      proc.disconnect();
      for (const t of stream.getTracks()) t.stop();
      const rate = ctx.sampleRate;
      await ctx.close();
      return toPCM16(chunks, rate).buffer;
    },
  };
}

// The words in the recording, from Galatea's server ("" if nothing was heard).
export async function transcribe(buffer) {
  if (!buffer.byteLength) return "";
  const r = await fetch("/api/hear", { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: buffer });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return String((await r.json()).text || "").trim();
}
