// The assistant page: Galatea in 3D, telling you what your agents did.
// Everything shown comes from this computer; texts are inserted with textContent.
import * as THREE from "./vendor/three/three.module.js";
import { loadVRM, makeCharacter } from "./avatar.js";
import { makeCloud } from "./cloud.js";
import { makeHud } from "./hud.js";
import { gestureFor } from "./gestures.js";
import { record, transcribe } from "./ear.js";

const $ = (id) => document.getElementById(id);
const TR = (navigator.language || "").toLowerCase().startsWith("tr");
const T = TR ? {
  tag: "asistanın", office: "Ofis", unmute: "Sesi aç", today: "Bugünün işleri", now: "Ofiste şimdi",
  nothing: "Açık iş yok.", empty: "Ofis sessiz.", sayLabel: "Bir şey söylet", say: "Söyle",
  askLabel: "Galatea'ya sor", ask: "Sor", chatTitle: "Sohbet", thinking: "düşünüyor…", reset: "Yeni sohbet",
  chatNote: "\"Firefox'u aç\", \"sesi kıs\", \"ekranı kilitle\", \"görev ekle …\" gibi komutları bilgisayarda kendisi yapar. Diğer sorular, ofisin özeti (ajan adları, ne yaptıkları, iş başlıkları) ve Olympos'un bulguları cevap için Claude'a gider.",
  placeholder: "Firefox'u aç · Ofiste neler oluyor?",
  mic: "🎤", micLabel: "Basılı tut ve konuş", listening: "dinliyorum…",
  micNote: "Mikrofon tarayıcının ses tanımasını kullanır: Chrome'da sesin metne çevrilmek için Google'a gider. Kabul ediyorsan düğmeye tekrar bas.",
  micDenied: "Mikrofon izni verilmedi.", micNothing: "Seni duyamadım, bir daha dener misin?",
  micLocal: "Sesin bu bilgisayarda yazıya çevriliyor; ses kaydı hiçbir yere gitmiyor.",
  micBroken: "Ses tanıma çalışmadı; yazarak sorabilirsin.",
  hello: (n, first) => (n ? `Merhaba! Bugün ${n} açık iş var. İlki: ${first}.` : "Merhaba! Bugün açık iş yok, ofisi izliyorum."),
  done: (n) => `${n} işini bitirdi.`, waiting: (n) => `${n} seni bekliyor.`, stuck: (n) => `${n} takıldı, bir bakmak isteyebilirsin.`,
  states: { thinking: "düşünüyor", reading: "okuyor", searching: "arıyor", writing: "yazıyor", running: "çalıştırıyor",
    browsing: "web'de", delegating: "yardımcıda", planning: "planlıyor", working: "çalışıyor", waiting: "seni bekliyor", stuck: "takıldı" },
  lang: "tr-TR",
  jobTitle: "Görev · Claude", jobGo: "Ver", jobCont: "Devam et (aynı oturum)", jobStop: "Durdur",
  jobPlaceholder: "Bilgisayarda yapılacak iş… (ya da \"Claude, …\" diye söyle)",
  jobNote: "Görevi bu bilgisayarda Claude Code yapar, senin hesabınla. Kendi izin denetimi açık: riskli ya da geri alınamaz adımları kendisi durdurur. İstediğin an Durdur'a bas.",
  jobStates: { idle: "hazır", running: "çalışıyor", done: "bitti", failed: "olmadı", stopped: "durduruldu" },
  jobHud: (s) => `CLAUDE: ${s.toLocaleUpperCase("tr-TR")}`,
} : {
  tag: "your assistant", office: "Office", unmute: "Turn sound on", today: "Today's tasks", now: "In the office now",
  nothing: "Nothing open.", empty: "The office is quiet.", sayLabel: "Make her say something", say: "Say",
  askLabel: "Ask Galatea", ask: "Ask", chatTitle: "Conversation", thinking: "thinking…", reset: "New conversation",
  chatNote: "Commands like \"open Firefox\", \"volume down\", \"lock the screen\", \"add task …\" are done on this computer. Other questions, a summary of the office (agent names, what they do, task titles) and Olympos' findings go to Claude for the answer.",
  placeholder: "Open Firefox · What is happening in the office?",
  mic: "🎤", micLabel: "Hold and speak", listening: "listening…",
  micNote: "The microphone uses the browser's speech recognition: in Chrome your voice goes to Google to become text. If that is fine, press the button again.",
  micDenied: "Microphone permission was not given.", micNothing: "I could not hear you; could you try again?",
  micLocal: "Your voice becomes text on this computer; the recording goes nowhere.",
  micBroken: "Speech recognition did not work; you can type instead.",
  hello: (n, first) => (n ? `Hello! You have ${n} open tasks today. The first: ${first}.` : "Hello! Nothing open today; I am watching the office."),
  done: (n) => `${n} has finished.`, waiting: (n) => `${n} is waiting for you.`, stuck: (n) => `${n} is stuck; you may want to look.`,
  states: { thinking: "thinking", reading: "reading", searching: "searching", writing: "writing", running: "running",
    browsing: "on the web", delegating: "with a helper", planning: "planning", working: "working", waiting: "waiting for you", stuck: "stuck" },
  lang: "en-US",
  jobTitle: "Job · Claude", jobGo: "Go", jobCont: "Continue (same session)", jobStop: "Stop",
  jobPlaceholder: "Something to do on this computer… (or say \"Claude, …\")",
  jobNote: "Claude Code does the job on this computer, with your account. Its own permission check stays on: it stops risky or irreversible steps itself. Press Stop at any time.",
  jobStates: { idle: "ready", running: "working", done: "done", failed: "failed", stopped: "stopped" },
  jobHud: (s) => `CLAUDE: ${s.toUpperCase()}`,
};
const BUSY = new Set(["thinking", "reading", "searching", "writing", "running", "browsing", "delegating", "planning", "working"]);

// --- the stage ------------------------------------------------------------------------------
const canvas = $("stage");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
camera.position.set(0, -0.55, 9.4);
camera.lookAt(0, -0.75, 0);
scene.add(new THREE.HemisphereLight(0xfff4e6, 0x3a3f4a, 1.6));
const key = new THREE.DirectionalLight(0xfff1dd, 2.2);
key.position.set(-2.5, 3, 4);
scene.add(key);
const rim = new THREE.DirectionalLight(0x9fd3c0, 1.2);
rim.position.set(3, 1, -2);
scene.add(rim);

// 0.11: a holographic core; the cloud (0.10) and the drawn character are still there as
// /assistant#cloud and /assistant#character.
const BODIES = { "#cloud": makeCloud, "#character": makeCharacter };
let body = (BODIES[location.hash] || makeHud)();
if (body.kind === "hud") document.querySelector(".stage").classList.add("hud");
scene.add(body.object);

function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * renderer.getPixelRatio()) || canvas.height !== Math.round(h * renderer.getPixelRatio())) {
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  // a tall, narrow stage (a long conversation beside it): step back so the whole body fits across
  const fit = body.width ? body.width / 2 / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) / camera.aspect : 0;
  const z = Math.max(9.4, fit);
  if (Math.abs(camera.position.z - z) > 0.01) {
    camera.position.z = z;
    camera.lookAt(0, -0.75, 0);
  }
}

window.addEventListener("pointermove", (ev) => {
  const r = canvas.getBoundingClientRect();
  body.look(((ev.clientX - r.left) / r.width) * 2 - 1, -(((ev.clientY - r.top) / r.height) * 2 - 1) + 0.2);
});

// --- speech ------------------------------------------------------------------------------------
let audioCtx = null, analyser = null, level = 0, speaking = false;
const queue = [];

function moodFor(text) {
  return /bekliyor|waiting|takıldı|stuck/.test(text) ? "alert" : /bitirdi|finished|Merhaba|Hello/.test(text) ? "happy" : "idle";
}

async function speak(text) {
  queue.push(text);
  if (!speaking) next();
}

async function next() {
  const text = queue.shift();
  if (!text) { speaking = false; body.mood("idle"); return; }
  speaking = true;
  $("caption").textContent = text;
  body.mood(moodFor(text));
  const move = gestureFor(text);
  if (move) body.gesture?.(move);
  const done = () => { level = 0; setTimeout(() => { if (!queue.length) $("caption").textContent = ""; next(); }, 900); };
  if (!audioCtx) { setTimeout(done, 1800 + text.length * 45); fakeMouth(1800 + text.length * 45); return; }  // muted: captions only
  try {
    const r = await fetch(`/api/say?text=${encodeURIComponent(text)}`);
    if (r.status === 200) {
      const buf = await audioCtx.decodeAudioData(await r.arrayBuffer());
      const src = audioCtx.createBufferSource();
      src.buffer = buf;
      src.connect(analyser);
      analyser.connect(audioCtx.destination);
      src.onended = done;
      src.start();
      return;
    }
  } catch { /* fall back to the browser's voice */ }
  if ("speechSynthesis" in window) {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = T.lang;
    u.rate = 1.02;
    const ms = 1200 + text.length * 60;
    fakeMouth(ms);
    u.onend = done;
    u.onerror = done;
    speechSynthesis.speak(u);
  } else {
    fakeMouth(1800 + text.length * 45);
    setTimeout(done, 1800 + text.length * 45);
  }
}

let fakeUntil = 0;
function fakeMouth(ms) { fakeUntil = performance.now() + ms; }

const samples = new Uint8Array(512);
function mouthLevel(now) {
  if (analyser && speaking) {
    analyser.getByteTimeDomainData(samples);
    let sum = 0;
    for (const v of samples) sum += ((v - 128) / 128) ** 2;
    const rms = Math.sqrt(sum / samples.length);
    level += (Math.min(1, rms * 5) - level) * 0.5;
    if (level > 0.02) return level;
  }
  if (now < fakeUntil) return 0.25 + 0.35 * Math.abs(Math.sin(now / 95)) * (0.6 + 0.4 * Math.sin(now / 310));
  return 0;
}

$("unmute").addEventListener("click", async () => {
  audioCtx = new AudioContext();
  analyser = audioCtx.createAnalyser();
  analyser.fftSize = 1024;
  $("unmute").hidden = true;
  greet();
});

// --- what to say -------------------------------------------------------------------------------
let tasks = [];
let greeted = false;
function greet() {
  if (greeted) return;
  greeted = true;
  speak(T.hello(tasks.length, tasks[0]?.title || ""));
}

const last = new Map();   // agent id -> state, to notice changes
let first = true;
function notice(agents) {
  for (const a of agents) {
    const before = last.get(a.id);
    last.set(a.id, a.state);
    if (first || before === a.state) continue;
    if (a.state === "waiting") speak(T.waiting(a.name));
    else if (a.state === "done" && BUSY.has(before)) speak(T.done(a.name));
    else if (a.state === "stuck" && before && before !== "stuck") speak(T.stuck(a.name));
  }
  first = false;
}

function li(cls, ...parts) {
  const el = document.createElement("li");
  if (cls) el.className = cls;
  for (const [c, text] of parts) { const s = document.createElement("span"); s.className = c; s.textContent = text; el.append(s); }
  return el;
}

// the readouts in the corners of the holographic stage
function hudInfo(agents) {
  const busy = agents.filter((a) => BUSY.has(a.state)).length;
  const wait = agents.filter((a) => a.state === "waiting" || a.state === "stuck").length;
  $("hud-agents").textContent = TR ? `AJAN ${busy} ÇALIŞIYOR${wait ? ` · ${wait} BEKLİYOR` : ""}` : `AGENTS ${busy} ACTIVE${wait ? ` · ${wait} WAITING` : ""}`;
  $("hud-tasks").textContent = TR ? `GÖREV ${tasks.length}` : `TASKS ${tasks.length}`;
}
function hudClock() {
  const d = new Date();
  $("hud-clock").textContent = d.toLocaleTimeString(TR ? "tr-TR" : "en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  $("hud-date").textContent = d.toLocaleDateString(TR ? "tr-TR" : "en-GB", { weekday: "long", day: "numeric", month: "long" }).toLocaleUpperCase(TR ? "tr-TR" : "en-GB");
}
hudClock();
setInterval(hudClock, 1000);

async function poll() {
  try {
    const r = await fetch("/api/office");
    if (!r.ok) return;
    const data = await r.json();
    notice(data.agents);
    hudInfo(data.agents);
    const active = data.agents.filter((a) => BUSY.has(a.state) || a.state === "waiting" || a.state === "stuck");
    $("office-now").replaceChildren(...(active.length
      ? active.map((a) => li(a.state === "waiting" ? "wait" : "", ["who", a.name], ["what", T.states[a.state] || a.state]))
      : [li("muted", ["", T.empty])]));
  } catch { /* try again */ }
}

async function loadAssistant() {
  try {
    const info = await (await fetch("/api/assistant")).json();
    tasks = info.tasks || [];
    localEar = info.hearing === "local" && Boolean(navigator.mediaDevices?.getUserMedia);
    chatMode(Boolean(info.chat || info.commands));
    if (info.agent) { $("job").hidden = false; jobPoll(); }
    $("today").replaceChildren(...(tasks.length
      ? tasks.slice(0, 8).map((t) => li(t.priority === "high" || t.priority === "urgent" ? "urgent" : "", ["", t.title]))
      : [li("muted", ["", T.nothing])]));
    if (info.vrm) {
      try {
        const vrm = await loadVRM("/avatar.vrm");
        scene.remove(body.object);
        body = vrm;
        scene.add(body.object);
      } catch (e) { console.warn("avatar.vrm could not be loaded; keeping Galatea's own body", e); }
    }
  } catch { /* the stage still works */ }
}

// --- talking (Galatea 0.3): the answer streams in; each finished sentence is spoken right away --
let canChat = false;
function bubble(cls, text) {
  const el = document.createElement("li");
  el.className = cls;
  el.textContent = text;
  $("chat").append(el);
  $("chat").scrollTop = $("chat").scrollHeight;
  return el;
}

async function ask(question) {
  $("chat-title").hidden = false;
  $("chat-reset").hidden = false;
  bubble("me", question);
  const her = bubble("her thinking", T.thinking);
  $("say-btn").disabled = true;
  if (!speaking) body.mood("thinking");
  let all = "", pending = "";
  const flush = (force) => {
    // speak whole sentences as soon as they are complete
    const re = /^[\s\S]*?[.!?…](?=\s|$)/;
    let m;
    while ((m = pending.match(re)) && (force || m[0].length < pending.length)) {
      const sentence = m[0].trim();
      pending = pending.slice(m[0].length);
      if (sentence) speak(sentence);
    }
    if (force && pending.trim()) { speak(pending.trim()); pending = ""; }
  };
  try {
    const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: question }) });
    if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const piece = dec.decode(value, { stream: true });
      all += piece;
      pending += piece;
      her.classList.remove("thinking");
      her.textContent = all;
      $("chat").scrollTop = $("chat").scrollHeight;
      flush(false);
    }
    flush(true);
    if (!all.trim()) her.remove();
  } catch {
    her.classList.remove("thinking");
    her.textContent = TR ? "Galatea'ya ulaşılamadı." : "Could not reach Galatea.";
  } finally {
    $("say-btn").disabled = false;
    if (!speaking) body.mood("idle");
  }
}

$("say-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const text = $("say").value.trim();
  $("say").value = "";
  if (!text) return;
  if (canChat) ask(text); else speak(text);
});

$("chat-reset").addEventListener("click", async () => {
  try { await fetch("/api/chat/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); } catch { /* ignore */ }
  $("chat").replaceChildren();
  $("chat-title").hidden = true;
  $("chat-reset").hidden = true;
});

// --- push to talk (Galatea 0.4): hold the button, speak, let go; the words go in as a question ----
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null, heard = "", micAgreed = false;
try { micAgreed = localStorage.getItem("galatea-mic") === "yes"; } catch { /* private mode */ }

function hush() {
  // pressing the button interrupts her, like it would a person
  queue.length = 0;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}

// Galatea 0.6: with a [hearing] model the microphone is recorded here and recognized by her server.
let localEar = false, recording = null, stopWanted = false;

async function listenLocal() {
  if (recording) return;
  hush();
  stopWanted = false;
  recording = "starting";
  try {
    const r = await record();
    recording = r;
  } catch {
    recording = null;
    $("chat-note").textContent = T.micDenied;
    return;
  }
  $("mic").classList.add("on");
  $("say").value = "";
  $("say").placeholder = T.listening;
  $("chat-note").textContent = T.micLocal;
  body.mood("thinking");
  body.gesture?.("tilt");
  if (stopWanted) stopLocal();   // released before the microphone was ready
}

async function stopLocal() {
  if (recording === "starting") { stopWanted = true; return; }
  if (!recording) return;
  const r = recording;
  recording = null;
  $("mic").classList.remove("on");
  $("say").placeholder = T.placeholder;
  let text = "";
  try {
    text = await transcribe(await r.stop());
  } catch {
    $("chat-note").textContent = T.micBroken;
  }
  if (text) ask(text.slice(0, 300));
  else {
    if ($("chat-note").textContent !== T.micBroken) $("chat-note").textContent = T.micNothing;
    if (!speaking) body.mood("idle");
  }
}

function listen() {
  if (localEar) { if (canChat) listenLocal(); return; }
  if (rec || !canChat) return;
  if (!micAgreed) {
    micAgreed = true;   // the second press means yes
    try { localStorage.setItem("galatea-mic", "yes"); } catch { /* fine */ }
    $("chat-note").textContent = T.micNote;
    return;
  }
  hush();
  $("chat-note").textContent = T.chatNote;
  heard = "";
  rec = new Recognition();
  rec.lang = T.lang;
  rec.interimResults = true;
  rec.continuous = true;
  rec.onresult = (ev) => {
    heard = Array.from(ev.results, (r) => r[0].transcript).join(" ").replace(/\s+/g, " ").trim();
    $("say").value = heard;
  };
  rec.onerror = (ev) => {
    if (ev.error === "not-allowed" || ev.error === "service-not-allowed") $("chat-note").textContent = T.micDenied;
    else if (ev.error === "no-speech") $("chat-note").textContent = T.micNothing;
  };
  rec.onend = () => {
    $("mic").classList.remove("on");
    $("say").placeholder = T.placeholder;
    rec = null;
    const text = heard.trim();
    heard = "";
    $("say").value = "";
    if (text) ask(text.slice(0, 300));
    else if (!speaking) body.mood("idle");
  };
  $("mic").classList.add("on");
  $("say").value = "";
  $("say").placeholder = T.listening;
  body.mood("thinking");
  body.gesture?.("tilt");   // she leans in to listen
  try { rec.start(); } catch { rec = null; $("mic").classList.remove("on"); }
}

function stopListening() {
  if (localEar) return void stopLocal();
  if (rec) rec.stop();   // onend sends what was heard
}

$("mic").addEventListener("pointerdown", (ev) => { ev.preventDefault(); $("mic").setPointerCapture?.(ev.pointerId); listen(); });
$("mic").addEventListener("pointerup", stopListening);
$("mic").addEventListener("pointercancel", stopListening);
$("mic").addEventListener("keydown", (ev) => {
  if ((ev.key === " " || ev.key === "Enter") && !ev.repeat) { ev.preventDefault(); listen(); }
});
$("mic").addEventListener("keyup", (ev) => { if (ev.key === " " || ev.key === "Enter") stopListening(); });

function chatMode(on) {
  canChat = on;
  $("mic").hidden = !(on && (Recognition || localEar));
  $("mic").textContent = T.mic;
  $("mic").title = T.micLabel;
  $("mic").setAttribute("aria-label", T.micLabel);
  $("say-label").textContent = on ? T.askLabel : T.sayLabel;
  $("say-btn").textContent = on ? T.ask : T.say;
  $("say").placeholder = on ? T.placeholder : "";
  $("chat-note").textContent = on ? T.chatNote : "";
  $("chat-title").textContent = T.chatTitle;
  $("chat-reset").textContent = T.reset;
}

// --- jobs for Claude Code (Galatea 0.12) -------------------------------------------------------
let jobSeen = 0, jobWas = "idle", jobTimer = null;
const STEP_NAMES = { task: "▶ görev", say: "claude", end: "■ son" };
function jobLabel(st) {
  if (st.kind === "tool") return st.tool;
  return TR ? STEP_NAMES[st.kind] || st.kind : { task: "▶ job", say: "claude", end: "■ end" }[st.kind] || st.kind;
}
async function jobPoll() {
  clearTimeout(jobTimer);
  let st = null;
  try {
    const r = await fetch(`/api/agent?since=${jobSeen}`);
    if (r.ok) st = await r.json();
  } catch { /* try again */ }
  if (st) {
    for (const step of st.steps) {
      jobSeen = Math.max(jobSeen, step.n);
      if (step.kind === "task") $("job-steps").replaceChildren();   // a new job starts a new list
      const el = document.createElement("li");
      el.className = step.kind;
      const k = document.createElement("span"); k.className = "k"; k.textContent = jobLabel(step);
      const d = document.createElement("span"); d.className = "d"; d.textContent = step.detail || "";
      el.append(k, d);
      $("job-steps").append(el);
    }
    $("job-steps").scrollTop = $("job-steps").scrollHeight;
    $("job-state").textContent = T.jobStates[st.state] || st.state;
    $("job-state").className = `job-state ${st.state}`;
    $("hud-job").textContent = st.state === "running" ? T.jobHud(T.jobStates.running) : "";
    $("job-stop").hidden = st.state !== "running";
    $("job-cont").hidden = !st.can_continue;
    $("job-go").disabled = st.state === "running";
    if (st.state === "running" && !speaking) body.mood("thinking");
    if (jobWas === "running" && st.state !== "running") {
      $("job-result").textContent = st.result;
      body.mood(st.state === "done" ? "happy" : "alert");
      body.gesture?.(st.state === "done" ? "nod" : "shake");
      if (st.result) speak(st.result.length > 400 ? st.result.slice(0, 400) + "…" : st.result);
    }
    if (st.state === "running") $("job-result").textContent = "";
    jobWas = st.state;
  }
  jobTimer = setTimeout(jobPoll, jobWas === "running" ? 900 : 4000);
}
async function jobStart(task, keepGoing) {
  if (!task.trim()) return;
  try {
    const r = await fetch("/api/agent", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ task, continue: keepGoing }) });
    const st = await r.json();
    if (!r.ok) { $("job-result").textContent = st.error || `HTTP ${r.status}`; return; }
    jobWas = "running";
  } catch { $("job-result").textContent = TR ? "Galatea'ya ulaşılamadı." : "Could not reach Galatea."; }
  jobPoll();
}
let jobContinue = false;
$("job-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const task = $("job-in").value.trim();
  $("job-in").value = "";
  jobStart(task, jobContinue);
  jobContinue = false;
  $("job-cont").classList.remove("on");
});
$("job-cont").addEventListener("click", () => {
  jobContinue = !jobContinue;
  $("job-cont").classList.toggle("on", jobContinue);
  $("job-in").focus();
});
$("job-stop").addEventListener("click", async () => {
  try { await fetch("/api/agent/stop", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); } catch { /* ignore */ }
  jobPoll();
});

// --- go ---------------------------------------------------------------------------------------
$("tag").textContent = T.tag;
$("job-title").textContent = T.jobTitle;
$("job-go").textContent = T.jobGo;
$("job-cont").textContent = T.jobCont;
$("job-stop").textContent = T.jobStop;
$("job-in").placeholder = T.jobPlaceholder;
$("job-note").textContent = T.jobNote;
$("to-office").textContent = `${T.office} ›`;
$("unmute").textContent = T.unmute;
$("today-title").textContent = T.today;
$("office-title").textContent = T.now;
$("say-label").textContent = T.sayLabel;
$("say-btn").textContent = T.say;

let prev = performance.now();
const start = prev;
function frame(now) {
  resize();
  const dt = Math.min(0.05, (now - prev) / 1000);
  prev = now;
  body.mouth(mouthLevel(now));
  body.update(dt, (now - start) / 1000);
  renderer.render(scene, camera);
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
loadAssistant();
poll();
setInterval(poll, 1500);
