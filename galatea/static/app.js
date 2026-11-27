// The office: one desk per agent, drawn on a canvas and animated by what the agent is doing.
// Values from the server are only ever shown with textContent / fillText.
"use strict";

const $ = (id) => document.getElementById(id);
const TR = (navigator.language || "").toLowerCase().startsWith("tr");
const T = TR ? {
  tag: "ajanların çalışırken", busy: (n) => `${n} çalışıyor`, waiting: (n) => `${n} seni bekliyor`, idle: (n) => `${n} boşta`,
  agents: "Ajanlar", empty: "Ofis boş. Bir Claude Code oturumu başlayınca ya da bir zamanlayıcı çalışınca burada görünecek.",
  log: (n) => `${n}: son olaylar`, ago: (s) => (s < 60 ? `${s} sn` : s < 3600 ? `${Math.floor(s / 60)} dk` : `${Math.floor(s / 3600)} sa`),
  tools: (n) => `${n} araç çağrısı`,
  states: { arriving: "geliyor", thinking: "düşünüyor", reading: "okuyor", searching: "arıyor", writing: "yazıyor",
    running: "çalıştırıyor", browsing: "web'de", delegating: "yardımcıya verdi", planning: "planlıyor", working: "çalışıyor",
    waiting: "seni bekliyor", stuck: "takıldı", done: "bitti", idle: "boşta", asleep: "uyuyor", resting: "dinleniyor",
    tidying: "toparlanıyor", leaving: "çıkıyor" },
} : {
  tag: "your agents at work", busy: (n) => `${n} working`, waiting: (n) => `${n} waiting for you`, idle: (n) => `${n} idle`,
  agents: "Agents", empty: "The office is empty. A Claude Code session or a running timer shows up here.",
  log: (n) => `${n}: latest events`, ago: (s) => (s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h`),
  tools: (n) => `${n} tool calls`,
  states: { arriving: "arriving", thinking: "thinking", reading: "reading", searching: "searching", writing: "writing",
    running: "running", browsing: "on the web", delegating: "delegated", planning: "planning", working: "working",
    waiting: "waiting for you", stuck: "stuck", done: "done", idle: "idle", asleep: "asleep", resting: "resting",
    tidying: "tidying up", leaving: "leaving" },
};

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const SKIN = ["#F1C9A5", "#E0AC88", "#C68863", "#9C6644", "#6F4A32"];
const HAIR = ["#2B2522", "#5A3B28", "#8A5A2B", "#C98B3A", "#D9D3C7", "#3B3F55"];
const SHIRT = ["#8CC0A8", "#94B6DB", "#D9A7C7", "#E8B86D", "#B7A6E0", "#9FCFC9", "#E59A8E"];
const BUSY = new Set(["thinking", "reading", "searching", "writing", "running", "browsing", "delegating", "planning", "working"]);

function hash(text) {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return h >>> 0;
}
const look = (a) => { const h = hash(a.id); return { skin: SKIN[h % 5], hair: HAIR[(h >>> 3) % 6], shirt: SHIRT[(h >>> 7) % 7], style: (h >>> 11) % 3 }; };

let data = { agents: [] };
let selected = null;
let layout = [];          // [{agent, x, y, w, h}]
const canvas = $("office");
const ctx = canvas.getContext("2d");

function rr(x, y, w, h, r, fill) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
  ctx.fillStyle = fill;
  ctx.fill();
}

function bubble(x, y, text, color, t) {
  const pad = 8;
  ctx.font = "600 13px system-ui, sans-serif";
  const w = Math.max(28, ctx.measureText(text).width + pad * 2);
  const bob = Math.sin(t / 400) * 2;
  rr(x - w / 2, y - 26 + bob, w, 24, 12, css("--raised"));
  ctx.strokeStyle = color; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.roundRect(x - w / 2, y - 26 + bob, w, 24, 12); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(x - 5, y - 2 + bob); ctx.lineTo(x, y + 5 + bob); ctx.lineTo(x + 5, y - 2 + bob); ctx.fillStyle = css("--raised"); ctx.fill();
  ctx.fillStyle = color; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(text, x, y - 14 + bob);
}

function screen(x, y, w, h, a, t) {
  const glow = { waiting: css("--now"), stuck: css("--bad"), done: css("--accent") }[a.state];
  rr(x, y, w, h, 5, "#0E1014");
  ctx.save(); ctx.beginPath(); ctx.roundRect(x + 3, y + 3, w - 6, h - 6, 3); ctx.clip();
  const ink = glow || "#7FA7C9";
  ctx.fillStyle = ink; ctx.globalAlpha = 0.85;
  const s = a.state;
  if (s === "writing" || s === "planning") {
    const n = 1 + Math.floor((t / 260) % 6);
    for (let i = 0; i < n; i++) ctx.fillRect(x + 7, y + 7 + i * 6, (w - 18) * (0.45 + ((i * 37) % 50) / 100), 3);
  } else if (s === "running") {
    const p = (t / 1200) % 1;
    ctx.fillRect(x + 7, y + h / 2 - 3, (w - 14) * p, 6);
    ctx.globalAlpha = 0.35; ctx.fillRect(x + 7, y + h / 2 - 3, w - 14, 6);
  } else if (s === "reading" || s === "searching") {
    for (let i = 0; i < 5; i++) ctx.fillRect(x + 7, y + 7 + i * 6, w - 16, 2);
    if (s === "searching") { ctx.globalAlpha = 1; ctx.strokeStyle = css("--now"); ctx.lineWidth = 2;
      const cx = x + w / 2 + Math.sin(t / 500) * (w / 4); ctx.beginPath(); ctx.arc(cx, y + h / 2, 7, 0, 7); ctx.stroke(); }
    else { ctx.globalAlpha = 0.5; ctx.fillRect(x + 7, y + 7 + ((t / 200) % 30), w - 16, 3); }
  } else if (s === "browsing") {
    ctx.strokeStyle = ink; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x + w / 2, y + h / 2, h / 3, 0, 7); ctx.stroke();
    ctx.beginPath(); ctx.ellipse(x + w / 2, y + h / 2, h / 7, h / 3, 0, 0, 7); ctx.stroke();
  } else if (s === "waiting") {
    ctx.globalAlpha = 0.5 + 0.5 * Math.abs(Math.sin(t / 500)); ctx.fillRect(x + 3, y + 3, w - 6, h - 6);
  } else if (s === "done") {
    ctx.strokeStyle = ink; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(x + w / 2 - 9, y + h / 2); ctx.lineTo(x + w / 2 - 2, y + h / 2 + 7); ctx.lineTo(x + w / 2 + 10, y + h / 2 - 7); ctx.stroke();
  } else if (s === "thinking" || s === "delegating" || s === "working" || s === "tidying" || s === "arriving") {
    for (let i = 0; i < 3; i++) { ctx.globalAlpha = 0.3 + 0.7 * ((Math.floor(t / 300) % 3) === i); ctx.beginPath(); ctx.arc(x + w / 2 - 10 + i * 10, y + h / 2, 3, 0, 7); ctx.fill(); }
  }
  ctx.restore();
}

function person(x, y, a, t) {
  // x, y: where the chair is; the person faces right toward the monitor.
  const L = look(a);
  const s = a.state;
  const sleepy = s === "asleep" || s === "resting" || s === "idle";
  const bob = BUSY.has(s) ? Math.sin(t / 300) * 1.5 : sleepy ? Math.sin(t / 900) * 1 : 0;
  const robot = a.kind === "timer";
  // chair
  rr(x - 20, y - 6, 34, 10, 4, css("--line"));
  rr(x - 24, y - 46, 8, 46, 4, css("--line"));
  // body
  rr(x - 16, y - 44 + bob, 28, 40, 10, robot ? "#8E99A8" : L.shirt);
  // arm toward the keyboard
  const typing = s === "writing" || s === "planning" || s === "running";
  const lift = typing ? Math.abs(Math.sin(t / 90)) * 4 : 0;
  ctx.strokeStyle = robot ? "#7B8594" : L.shirt; ctx.lineWidth = 8; ctx.lineCap = "round";
  ctx.beginPath(); ctx.moveTo(x + 4, y - 34 + bob);
  if (s === "done") { ctx.lineTo(x + 6, y - 74 + bob); }                      // a stretch
  else if (s === "waiting") { ctx.lineTo(x + 18, y - 62 + Math.sin(t / 200) * 6); } // a wave
  else ctx.lineTo(x + 30, y - 22 - lift + bob);
  ctx.stroke();
  // head
  const hx = x + 0, hy = y - 58 + bob + (sleepy ? 3 : 0);
  if (robot) {
    rr(hx - 13, hy - 13, 26, 24, 6, "#A7B1BE");
    ctx.strokeStyle = "#A7B1BE"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(hx, hy - 13); ctx.lineTo(hx, hy - 21); ctx.stroke();
    ctx.fillStyle = s === "running" ? css("--now") : s === "stuck" ? css("--bad") : "#5B6573";
    ctx.beginPath(); ctx.arc(hx, hy - 23, 3, 0, 7); ctx.fill();
    ctx.fillStyle = "#2A2F38"; ctx.fillRect(hx + 2, hy - 4, 7, sleepy ? 1.5 : 4);
  } else {
    ctx.fillStyle = L.skin; ctx.beginPath(); ctx.arc(hx, hy, 13, 0, 7); ctx.fill();
    ctx.fillStyle = L.hair; ctx.beginPath();
    if (L.style === 0) { ctx.arc(hx - 2, hy - 4, 13, Math.PI, 2 * Math.PI); }
    else if (L.style === 1) { ctx.arc(hx - 3, hy - 3, 14, Math.PI * 0.85, Math.PI * 1.95); }
    else { ctx.ellipse(hx - 4, hy - 2, 15, 13, -0.3, Math.PI * 0.9, Math.PI * 1.9); ctx.rect(hx - 17, hy - 4, 6, 18); }
    ctx.fill();
    // eye: a line when asleep, else a dot (blinks now and then)
    const blink = (Math.floor(t / 150) + hash(a.id)) % 40 === 0;
    ctx.fillStyle = "#2A2522";
    if (sleepy || blink) ctx.fillRect(hx + 5, hy - 1, 5, 1.6);
    else { ctx.beginPath(); ctx.arc(hx + 7, hy - 1, 1.8, 0, 7); ctx.fill(); }
  }
  // helpers (subagents) as small figures next to the chair
  for (let i = 0; i < Math.min(a.helpers, 3); i++) {
    const sx = x - 40 - i * 16, sy = y - 6 + Math.sin(t / 250 + i) * 2;
    rr(sx - 5, sy - 14, 10, 12, 4, L.shirt);
    ctx.fillStyle = L.skin; ctx.beginPath(); ctx.arc(sx, sy - 19, 5, 0, 7); ctx.fill();
  }
  if (sleepy && s !== "idle") {
    ctx.fillStyle = css("--muted"); ctx.font = "600 12px system-ui"; ctx.textAlign = "left";
    const k = (t / 1500) % 1;
    ctx.globalAlpha = 1 - k; ctx.fillText("z", hx + 14 + k * 10, hy - 16 - k * 16); ctx.globalAlpha = 1;
  }
}

function desk(a, x, y, w, h, t) {
  const sel = selected === a.id;
  rr(x + 6, y + 6, w - 12, h - 12, 16, sel ? css("--raised") : css("--floor"));
  if (sel) { ctx.strokeStyle = css("--accent"); ctx.lineWidth = 1.5; ctx.beginPath(); ctx.roundRect(x + 6, y + 6, w - 12, h - 12, 16); ctx.stroke(); }
  const baseY = y + h - 62;
  const cx = x + w / 2 - 24;
  // desk top and legs
  rr(cx + 22, baseY - 26, 82, 8, 3, "#8A7560");
  ctx.fillStyle = "#6E5D4C"; ctx.fillRect(cx + 28, baseY - 18, 5, 26); ctx.fillRect(cx + 94, baseY - 18, 5, 26);
  // monitor (seen from the side, screen shown slightly turned toward us)
  ctx.fillStyle = "#3A3F4A"; ctx.fillRect(cx + 70, baseY - 34, 4, 8);
  screen(cx + 46, baseY - 74, 54, 40, a, t);
  // keyboard
  rr(cx + 30, baseY - 30, 26, 4, 2, "#4A505C");
  person(cx, baseY + 4, a, t);
  // speech bubble
  const s = a.state;
  const label = s === "waiting" ? "!" : s === "stuck" ? "?" : s === "done" ? "✓" :
    a.detail ? a.detail : a.tool || "";
  if (label && s !== "asleep" && s !== "resting" && s !== "idle") {
    const color = s === "waiting" ? css("--now") : s === "stuck" ? css("--bad") : s === "done" ? css("--accent") : css("--muted");
    bubble(cx + 6, baseY - 82, label.length > 22 ? label.slice(0, 21) + "…" : label, color, t + hash(a.id));
  }
  // name and state
  ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
  ctx.fillStyle = css("--text"); ctx.font = "600 14px system-ui, sans-serif";
  const name = a.name.length > 22 ? a.name.slice(0, 21) + "…" : a.name;
  ctx.fillText(name, x + w / 2, y + h - 30);
  const st = T.states[s] || s;
  ctx.fillStyle = s === "waiting" ? css("--now") : s === "stuck" ? css("--bad") : css("--muted");
  ctx.font = "13px system-ui, sans-serif";
  ctx.fillText(`${st} · ${T.ago(a.for)}`, x + w / 2, y + h - 13);
}

function draw(t) {
  const dpr = window.devicePixelRatio || 1;
  const W = canvas.clientWidth;
  const agents = data.agents;
  const cols = Math.max(1, Math.floor(W / 230));
  const cw = W / cols, ch = 200;
  const rows = Math.max(1, Math.ceil(agents.length / cols));
  const H = Math.max(420, rows * ch + 20);
  if (canvas.height !== Math.round(H * dpr) || canvas.width !== Math.round(W * dpr)) {
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); canvas.style.height = `${H}px`;
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = css("--wall"); ctx.fillRect(0, 0, W, H);
  layout = [];
  agents.forEach((a, i) => {
    const x = (i % cols) * cw, y = 10 + Math.floor(i / cols) * ch;
    layout.push({ id: a.id, x, y, w: cw, h: ch });
    desk(a, x, y, cw, ch, t);
  });
  requestAnimationFrame(draw);
}

function renderSide() {
  const agents = data.agents;
  const c = data.counts || {};
  const idle = (c.idle || 0) + (c.asleep || 0) + (c.resting || 0) + (c.done || 0);
  const pills = [[T.busy(data.busy || 0), ""], [T.waiting(data.waiting || 0), data.waiting ? "wait" : ""], [T.idle(idle), ""]];
  $("summary").replaceChildren(...pills.map(([text, cls]) => { const s = document.createElement("span"); s.className = `pill ${cls}`; s.textContent = text; return s; }));
  $("empty").hidden = agents.length > 0;
  $("list-title").textContent = T.agents;
  $("list").replaceChildren(...agents.map((a) => {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.setAttribute("aria-current", String(selected === a.id));
    const dot = document.createElement("span"); dot.className = "dot";
    dot.style.background = a.kind === "timer" ? "#8E99A8" : look(a).shirt;
    const name = document.createElement("span"); name.className = "name"; name.textContent = a.name;
    const st = document.createElement("span"); st.className = "state"; st.textContent = T.states[a.state] || a.state;
    if (a.state === "waiting") st.style.color = css("--now");
    b.append(dot, name, st);
    b.addEventListener("click", () => { selected = a.id; renderSide(); });
    li.append(b);
    return li;
  }));
  const a = agents.find((x) => x.id === selected);
  $("detail").hidden = !a;
  if (a) {
    $("detail-title").textContent = `${T.log(a.name)} · ${T.tools(a.tools)}`;
    $("log").replaceChildren(...[...a.log].reverse().map((e) => {
      const li = document.createElement("li");
      const tm = document.createElement("time");
      tm.textContent = new Date(e.t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      const tx = document.createElement("span");
      tx.textContent = e.d ? `${e.e} · ${e.d}` : e.e;
      li.append(tm, tx);
      return li;
    }));
  }
}

async function poll() {
  try {
    const r = await fetch("/api/office");
    if (r.ok) { data = await r.json(); renderSide(); }
  } catch { /* the next poll tries again */ }
}

canvas.addEventListener("click", (ev) => {
  const r = canvas.getBoundingClientRect();
  const x = ev.clientX - r.left, y = ev.clientY - r.top;
  const hit = layout.find((d) => x >= d.x && x < d.x + d.w && y >= d.y && y < d.y + d.h);
  selected = hit ? hit.id : null;
  renderSide();
});
canvas.addEventListener("mousemove", (ev) => {
  const r = canvas.getBoundingClientRect();
  const x = ev.clientX - r.left, y = ev.clientY - r.top;
  const hit = layout.find((d) => x >= d.x && x < d.x + d.w && y >= d.y && y < d.y + d.h);
  const a = hit && data.agents.find((g) => g.id === hit.id);
  const tip = $("tip");
  if (!a) { tip.hidden = true; return; }
  tip.textContent = `${a.name} · ${T.states[a.state] || a.state}${a.tool ? ` · ${a.tool}` : ""}${a.detail ? ` ${a.detail}` : ""}`;
  tip.hidden = false; tip.style.left = `${ev.clientX + 12}px`; tip.style.top = `${ev.clientY + 12}px`;
});
canvas.addEventListener("mouseleave", () => { $("tip").hidden = true; });

$("tag").textContent = T.tag;
$("to-assistant").textContent = TR ? "Asistan ›" : "Assistant ›";
$("empty").textContent = T.empty;
poll();
setInterval(poll, 1000);
requestAnimationFrame(draw);
