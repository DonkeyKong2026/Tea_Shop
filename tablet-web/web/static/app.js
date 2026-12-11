/* Tea Shop tablet page: the same Hội An street scene as gui/scene.py, drawn on a canvas.
 *
 * The Pi decides which screen to show (web/web_bridge.py, with gui/screens.choose_screen)
 * and streams the state here over Server-Sent Events. This page only draws `state.screen`
 * and sends taps back. The art (backdrop, lanterns, halos, badge icons) is drawn by the
 * Qt code itself (web/make_art.py) into /static/art/, so both GUIs look the same; the
 * numbers below are copied from gui/ (lanterns.py, scene.py, cup.py, effects.py).
 */
"use strict";

// ---- geometry and look (from gui/look.py, gui/lanterns.py, gui/scene.py) -------------
const W = 480, H = 320;
const PAPER = "#FFF6E6", GOLD = "#F4B942", BREW = "#C8372D", NIGHT = "#0B0912";
const FONT = '"Be Vietnam Pro", "DejaVu Sans", system-ui, sans-serif';

const CORD = 10, CAP_H = 6, BODY_H = 70, TASSEL = 18;
const BODY_CY = CORD + CAP_H + BODY_H / 2;
const HANG_H = CORD + CAP_H + BODY_H + CAP_H + TASSEL;
const LANTERN_W = 58 + 10, LANTERN_H = HANG_H + 2;
const HALO_R = 72;
const HIT_TOP = 8, HIT_BOTTOM = 168;
const IDLE_PERIOD = 3.0, IDLE_FADE = 0.8;

const BREW_RECT = [338, 244, 126, 52];
const CANCEL_RECT = [338, 244, 126, 52];
const CONTINUE_RECT = [170, 270, 140, 42];
const RESET_RECT = [180, 204, 120, 46];
const TAP_MARGIN = 6;
const COUNTER_TOP = 214;
const CAT_W = 55.5, CAT_H = 45, CAT_X = 472 - 55.5;
const FIREWORK_TIMES = [0.0, 0.7, 1.5, 2.3, 3.1, 3.9];
const FIREWORK_SPOTS = [[240, 72], [120, 88], [360, 80], [240, 96], [120, 64], [360, 100]];
const CAPTION_Y = 170, LINE_Y = 230, DOT_GAP = 18;

// cup (gui/cup.py)
const TEA_FILL = 0.5, FILL = 0.75;
const TARGETS = [[0, 0, 0], [1, 0, 0], [1, TEA_FILL, 0], [1, FILL, 0], [1, FILL, 1]];
const STEP_STAGE = { pour: 3 };   // the cup slides in, then the drink pours to full
const SLIDE_S = 0.9, POUR_S = 2.5, LID_S = 1.2, BOBA_S = 1.4;
const PEARLS = [[-11, 3.5], [-3.7, 3.5], [3.7, 3.5], [11, 3.5],
                [-7.4, 9.6], [0, 9.6], [7.4, 9.6], [-3.7, 15.7], [3.7, 15.7]];
const PEARL_R = 3.2, PEARL = "#2A160C";
const CUP_BOTTOM = 217, CENTRE_X = 240, START_X = 560;
const CUP_ART_BOX = [14, 34, 84, 140];
const CUP_ART_INSIDE = [[48, 18, 93], [60, 20, 91], [80, 22, 89], [100, 24, 87],
                        [120, 26, 85], [140, 28, 83], [160, 30, 81], [166, 32, 80]];
const CUP_ART_RIM = [40, 14, 97];
const CUP_ART_HEIGHT = 102, GLASS_INSET = 2.5;

// ---- small helpers ---------------------------------------------------------------
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const easeOut = x => 1 - Math.pow(1 - x, 3);
const rad = d => d * Math.PI / 180;

function hexRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function rgba(hex, a = 1) {
  const [r, g, b] = Array.isArray(hex) ? hex : hexRgb(hex);
  return `rgba(${r},${g},${b},${clamp(a, 0, 1)})`;
}
function rgbToHsv([r, g, b]) {
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
  let h = 0;
  if (d) {
    if (mx === r) h = ((g - b) / d) % 6; else if (mx === g) h = (b - r) / d + 2; else h = (r - g) / d + 4;
    h *= 60; if (h < 0) h += 360;
  }
  return [h, mx ? d / mx * 255 : 0, mx];
}
function hsvToRgb([h, s, v]) {
  s /= 255; v /= 255;
  const c = v * s, x = c * (1 - Math.abs((h / 60) % 2 - 1)), m = v - c;
  const [r, g, b] = h < 60 ? [c, x, 0] : h < 120 ? [x, c, 0] : h < 180 ? [0, c, x]
    : h < 240 ? [0, x, c] : h < 300 ? [x, 0, c] : [c, 0, x];
  return [(r + m) * 255, (g + m) * 255, (b + m) * 255].map(Math.round);
}
// QColor.lighter / darker
function lighter(hex, f) {
  let [h, s, v] = rgbToHsv(hexRgb(hex));
  v = v * f / 100;
  if (v > 255) { s = Math.max(0, s - (v - 255)); v = 255; }
  return hsvToRgb([h, s, v]);
}
function darker(hex, f) {
  const [h, s, v] = rgbToHsv(hexRgb(hex));
  return hsvToRgb([h, s, v * 100 / f]);
}
function mulberry32(a) {
  return () => {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
function inRect(x, y, r, m = TAP_MARGIN) {
  return x >= r[0] - m && x <= r[0] + r[2] + m && y >= r[1] - m && y <= r[1] + r[3] + m;
}
function font(kind, px, bold = false) {
  const weight = kind === "display" ? (bold ? 800 : 600) : (bold ? 700 : 400);
  return `${weight} ${px}px ${FONT}`;
}

// ---- lantern logic (gui/lanterns.py) -----------------------------------------------
const columnWidth = n => W / n;
const columnCentre = (i, n) => columnWidth(n) / 2 + columnWidth(n) * i;
function wireY(x) { const u = (x - W / 2) / (W / 2); return 16 + 18 * (1 - u * u); }
const labelY = (i, n) => wireY(columnCentre(i, n)) + HANG_H + 3;
function lanternAt(x, y, n) {
  if (y < HIT_TOP || y > HIT_BOTTOM || x < 0 || x >= W) return null;
  return Math.min(n - 1, Math.floor(x / columnWidth(n)));
}
const idleLit = (t, n) => Math.floor(t / IDLE_PERIOD) % n;
function idleGlow(t) {
  const s = t % IDLE_PERIOD;
  let x;
  if (s < IDLE_FADE) x = s / IDLE_FADE;
  else if (s > IDLE_PERIOD - IDLE_FADE) x = (IDLE_PERIOD - s) / IDLE_FADE;
  else return 1;
  return x * x * (3 - 2 * x);
}
function swayAngle(i, t) {
  const slow = 2.6 * Math.sin(2 * Math.PI * t / (3.6 + 0.5 * i) + 1.7 * i);
  const quick = 0.9 * Math.sin(2 * Math.PI * t / (1.9 + 0.23 * i) + 0.6 * i);
  return slow + quick;
}
function selectKick(dt) {
  if (dt == null || dt < 0 || dt > 3) return 0;
  return 9 * Math.exp(-dt / 0.6) * Math.sin(2 * Math.PI * dt / 1.0);
}

// ---- cup (gui/cup.py) -----------------------------------------------------------------
class CupAnimation {
  constructor() { this.reset(); }
  reset() {
    this.stage = 0; this.stepsDone = 0; this.totalSteps = 0; this.label = "";
    this.slide = 0; this.fill = 0; this.lid = 0;
    this.bobaAdded = false; this.boba = 0;
  }
  onStep(ev) {
    if (!ev || ev.number === 0) return;
    this.stepsDone = ev.number;
    this.totalSteps = ev.total;
    this.stage = Math.max(this.stage, STEP_STAGE[ev.kind] ?? this.stage);
    this.bobaAdded = this.bobaAdded || ev.kind === "add_boba";
    this.label = ev.label;
  }
  advance(dt) {
    const [slide, fill, lid] = TARGETS[this.stage];
    if (slide > this.slide) this.slide = Math.min(slide, this.slide + dt / SLIDE_S);
    if (this.slide >= 1 && fill > this.fill) this.fill = Math.min(fill, this.fill + dt * FILL / POUR_S);
    if (lid > this.lid) this.lid = Math.min(lid, this.lid + dt / LID_S);
    if (this.bobaAdded) this.boba = Math.min(1, this.boba + dt / BOBA_S);
  }
  finish() {
    this.stage = TARGETS.length - 1; this.slide = 1; this.fill = FILL; this.lid = 1;
    this.bobaAdded = true; this.boba = 1;
  }
}

const CUP_SHAPE = (() => {
  const k = CUP_ART_HEIGHT / CUP_ART_BOX[3];
  const top = CUP_BOTTOM - CUP_ART_HEIGHT;
  const toY = row => top + (row - CUP_ART_BOX[1]) * k;
  const inside = CUP_ART_INSIDE.map(([row, l, r]) => [toY(row), ((r - l) / 2 - GLASS_INSET) * k]);
  const [rimRow, rimL, rimR] = CUP_ART_RIM;
  return { inside, rimY: toY(rimRow), rimHw: (rimR - rimL) / 2 * k, top,
           width: CUP_ART_BOX[2] * k, height: CUP_ART_HEIGHT,
           inTop: inside[0][0], inBottom: inside[inside.length - 1][0] };
})();
function cupHalfWidth(y) {
  const pts = CUP_SHAPE.inside;
  if (y <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    const [y0, w0] = pts[i - 1], [y1, w1] = pts[i];
    if (y <= y1) return w0 + (w1 - w0) * (y - y0) / (y1 - y0);
  }
  return pts[pts.length - 1][1];
}
function cupInsidePath(ctx, cx) {
  const pts = CUP_SHAPE.inside;
  ctx.beginPath();
  pts.forEach(([y, w], i) => (i ? ctx.lineTo(cx - w, y) : ctx.moveTo(cx - w, y)));
  for (let i = pts.length - 1; i >= 0; i--) ctx.lineTo(cx + pts[i][1], pts[i][0]);
  ctx.closePath();
}

// ---- particles (gui/effects.py) ---------------------------------------------------------
class Fireflies {
  constructor(count = 18) {
    const rnd = mulberry32(7), u = (a, b) => a + (b - a) * rnd();
    this.area = [10, 40, 470, 200];   // left, top, right, bottom
    const [l, t, r, b] = this.area;
    this.motes = Array.from({ length: count }, () => [u(l, r), u(t, b), u(-6, 6), u(-5, -1), u(0, 6.28)]);
  }
  update(dt, t) {
    const [l, top, r, b] = this.area;
    for (const m of this.motes) {
      m[0] += (m[2] + 4 * Math.sin(t * 0.7 + m[4])) * dt;
      m[1] += m[3] * dt;
      if (m[1] < top) m[1] = b;
      if (m[0] < l) m[0] = r; else if (m[0] > r) m[0] = l;
    }
  }
  draw(ctx, t, strength = 1) {
    const dot = art.firefly;
    for (const [x, y, , , phase] of this.motes) {
      ctx.globalAlpha = strength * (0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 1.9 + phase)));
      if (dot) ctx.drawImage(dot, x - 5, y - 5, 10, 10);
      else { ctx.fillStyle = GOLD; ctx.beginPath(); ctx.arc(x, y, 1.5, 0, 7); ctx.fill(); }
    }
    ctx.globalAlpha = 1;
  }
}

class Fireworks {
  constructor() { this.sparks = []; }
  clear() { this.sparks = []; }
  burst(x, y, colour, count = 36) {
    count = Math.min(count, 120 - this.sparks.length);
    for (let k = 0; k < count; k++) {
      const a = 2 * Math.PI * k / Math.max(1, count) + (Math.random() - 0.5) * 0.16;
      const v = 55 + 30 * Math.random();
      this.sparks.push([x, y, v * Math.cos(a), v * Math.sin(a), 0, Math.random() > 0.25 ? colour : GOLD]);
    }
  }
  update(dt) {
    const drag = Math.exp(-1.6 * dt);
    for (const s of this.sparks) {
      s[0] += s[2] * dt; s[1] += s[3] * dt;
      s[2] *= drag; s[3] = s[3] * drag + 28 * dt; s[4] += dt;
    }
    this.sparks = this.sparks.filter(s => s[4] < 1.7);
  }
  draw(ctx) {
    ctx.lineCap = "round";
    for (const [x, y, vx, vy, age, c] of this.sparks) {
      const fade = 1 - age / 1.7;
      ctx.strokeStyle = rgba(c, fade * 0.55); ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - vx * 0.09, y - vy * 0.09); ctx.stroke();
      ctx.fillStyle = rgba(lighter(c, 130), fade);
      ctx.beginPath(); ctx.arc(x, y, 1.2, 0, 7); ctx.fill();
    }
  }
}

// ---- assets ----------------------------------------------------------------------------
const art = {};
function loadImage(key, url) {
  return new Promise(resolve => {
    const img = new Image();
    img.onload = () => { art[key] = img; resolve(); };
    img.onerror = () => resolve();   // missing art: drawn with simple shapes instead
    img.src = url;
  });
}
async function loadAssets() {
  const jobs = [
    loadImage("backdrop", "/static/art/backdrop.png"),
    loadImage("firefly", "/static/art/firefly.png"),
    loadImage("cup", "/gui/cup.png"),
    loadImage("cat", "/gui/cat_sheet.png"),
    fetch("/gui/cat_sheet.json").then(r => r.ok ? r.json() : null).then(j => { art.catMeta = j; }).catch(() => {}),
  ];
  menu.forEach((tea, i) => {
    jobs.push(loadImage(`lit${i}`, `/static/art/lantern${i}_lit.png`));
    jobs.push(loadImage(`unlit${i}`, `/static/art/lantern${i}_unlit.png`));
    jobs.push(loadImage(`halo${i}`, `/static/art/halo${i}.png`));
  });
  for (const icon of new Set(menu.map(t => t.icon))) jobs.push(loadImage(`icon_${icon}`, `/static/art/icon_${icon}.png`));
  try { await document.fonts.load(font("display", 20, true)); await document.fonts.load(font("sans", 12)); } catch (e) { /* fallback font */ }
  await Promise.all(jobs);
}

// ---- state ----------------------------------------------------------------------------
let menu = [];
let state = null;
let screen = "sleep";
let screenSince = 0;
let selected = null, selectTime = null;
let chosen = 0;
let glow = [];
let lastStepKey = null;
let nextBurst = 0;
const cup = new CupAnimation();
const fireflies = new Fireflies();
const fireworks = new Fireworks();
const t0 = performance.now();
const now = () => (performance.now() - t0) / 1000;

function applyState(msg) {
  const prev = state;
  state = msg.state;
  if (msg.event === "order_accepted") cup.reset();
  if (state.drink != null) chosen = state.drink;
  const step = state.step;
  const key = step ? `${msg.seq}:${step.kind}:${step.number}` : null;
  if (step && (msg.event === "step_started" || msg.event === "snapshot") && key !== lastStepKey) {
    if (msg.event === "snapshot" && (!prev || prev.drink !== state.drink)) cup.reset();
    cup.onStep(step);
    lastStepKey = key;
  }
  setScreen(state.screen);
  const dbg = document.getElementById("dbg-state");
  if (dbg) dbg.textContent = JSON.stringify(state, null, 1);
}

function setScreen(s) {
  if (s === screen) return;
  screen = s;
  screenSince = now();
  if (s !== "menu") selected = null;
  if (s === "ready") { fireworks.clear(); nextBurst = 0; cup.finish(); }
}

function glowTargets(t) {
  const n = menu.length;
  const all = v => Array(n).fill(v);
  switch (screen) {
    case "sleep": { const lit = idleLit(t, n); return all(0).map((_, i) => (i === lit ? idleGlow(t) : 0)); }
    case "welcome": return all(0.55);
    case "pay": return all(0).map((_, i) => (i === chosen ? 1 : 0.15));
    case "menu": return selected == null ? all(0.55) : all(0).map((_, i) => (i === selected ? 1 : 0.22));
    case "making": return all(0).map((_, i) => (i === chosen ? 1 : 0));
    case "ready": return all(0).map((_, i) => (i === chosen ? 1 : 0.3));
    default: return all(0);
  }
}

// ---- network ------------------------------------------------------------------------
function post(path, body = {}) {
  return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    .then(r => r.json()).catch(() => ({}));
}
function connect() {
  const badge = document.getElementById("badge");
  const es = new EventSource("/events");
  es.onopen = () => { badge.hidden = true; };
  es.onmessage = e => { try { applyState(JSON.parse(e.data)); } catch (err) { console.error(err); } };
  es.onerror = () => { badge.hidden = false; };   // EventSource reconnects by itself
}

// ---- input ----------------------------------------------------------------------------
const canvas = document.getElementById("scene");
const ctx = canvas.getContext("2d");
let view = { s: 1, ox: 0, oy: 0, dpr: 1 };

canvas.addEventListener("pointerdown", e => {
  e.preventDefault();
  const x = (e.clientX - view.ox) / view.s, y = (e.clientY - view.oy) / view.s;
  post("/touch");   // any tap keeps the screen awake; on the idle screen that's all it does
  if (screen === "welcome" && inRect(x, y, CONTINUE_RECT)) {
    post("/continue");
  } else if (screen === "pay" && inRect(x, y, CANCEL_RECT)) {
    post("/cancel");
  } else if (screen === "menu") {
    const i = lanternAt(x, y, menu.length);
    if (i != null) { selected = i; selectTime = now(); }
    else if (selected != null && inRect(x, y, BREW_RECT)) {
      const index = selected;
      post("/order", { index }).then(r => { if (r.accepted) { chosen = index; cup.reset(); } });
    }
  } else if (screen === "error" && inRect(x, y, RESET_RECT)) {
    post("/reset");
  }
});

function resize() {
  const dpr = window.devicePixelRatio || 1;
  const cw = window.innerWidth, ch = window.innerHeight;
  canvas.width = Math.round(cw * dpr);
  canvas.height = Math.round(ch * dpr);
  const s = Math.min(cw / W, ch / H);
  view = { s, ox: (cw - W * s) / 2, oy: (ch - H * s) / 2, dpr };
}
window.addEventListener("resize", resize);

// ---- drawing pieces -------------------------------------------------------------------
function text(x, y, w, h, str, f, colour, align = "center", wrap = false) {
  ctx.font = f;
  ctx.fillStyle = colour;
  ctx.textAlign = align === "left" ? "left" : "center";
  ctx.textBaseline = "alphabetic";
  const m = ctx.measureText("Hg");
  const asc = m.fontBoundingBoxAscent ?? m.actualBoundingBoxAscent;
  const desc = m.fontBoundingBoxDescent ?? m.actualBoundingBoxDescent;
  const lineH = asc + desc;
  let lines = [str];
  if (wrap) {
    lines = [];
    let line = "";
    for (const word of str.split(" ")) {
      const test = line ? line + " " + word : word;
      if (line && ctx.measureText(test).width > w) { lines.push(line); line = word; } else line = test;
    }
    lines.push(line);
  }
  const tx = align === "left" ? x : x + w / 2;
  const top = y + (h - lineH * lines.length) / 2;
  lines.forEach((ln, i) => ctx.fillText(ln, tx, top + i * lineH + asc));
}

function roundRect(x, y, w, h, r) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
}

function drawBackdrop() {
  if (art.backdrop) { ctx.drawImage(art.backdrop, 0, 0, W, H); return; }
  const g = ctx.createLinearGradient(0, 0, 0, COUNTER_TOP);
  g.addColorStop(0, "#1B2142"); g.addColorStop(0.6, "#43305E"); g.addColorStop(1, "#D9774A");
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, COUNTER_TOP);
  ctx.fillStyle = "#5A3622"; ctx.fillRect(0, COUNTER_TOP, W, H - COUNTER_TOP);
}

function drawCat(t) {
  const img = art.cat, meta = art.catMeta;
  if (!img || !meta) return;
  const frame = Math.floor(t * (meta.fps || 8)) % meta.frames;
  ctx.drawImage(img, frame * meta.frame_width, 0, meta.frame_width, meta.frame_height,
                CAT_X, COUNTER_TOP + 3 - CAT_H, CAT_W, CAT_H);
}

function drawLanterns(t, kicks, showLabels) {
  const n = menu.length;
  menu.forEach((tea, i) => {
    const cx = columnCentre(i, n), g = glow[i] || 0, angle = swayAngle(i, t) + kicks[i], hang = wireY(cx);
    if (g > 0.02 && art[`halo${i}`]) {
      const r = rad(angle);
      ctx.globalAlpha = g * 0.9;
      ctx.drawImage(art[`halo${i}`], cx - BODY_CY * Math.sin(r) - HALO_R, hang + BODY_CY * Math.cos(r) - HALO_R,
                    2 * HALO_R, 2 * HALO_R);
    }
    ctx.save();
    ctx.translate(cx, hang);
    ctx.rotate(rad(angle));
    const lit = art[`lit${i}`], unlit = art[`unlit${i}`];
    if (lit && unlit) {
      if (g < 0.98) { ctx.globalAlpha = 1; ctx.drawImage(unlit, -LANTERN_W / 2, 0, LANTERN_W, LANTERN_H); }
      if (g > 0.02) { ctx.globalAlpha = g < 0.98 ? g : 1; ctx.drawImage(lit, -LANTERN_W / 2, 0, LANTERN_W, LANTERN_H); }
    } else {   // no art: a plain lantern shape
      ctx.globalAlpha = 1;
      ctx.strokeStyle = "#141014"; ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, CORD + 2); ctx.stroke();
      ctx.fillStyle = rgba(g > 0.5 ? lighter(tea.silk, 130) : darker(tea.silk, 220));
      ctx.beginPath(); ctx.ellipse(0, BODY_CY, 34, BODY_H / 2, 0, 0, 7); ctx.fill();
    }
    ctx.restore();
    ctx.globalAlpha = 1;
    if (showLabels) {
      const f = font("sans", 12, g > 0.9);
      ctx.font = f;
      const tw = ctx.measureText(tea.name).width;
      const px = cx - tw / 2 - 8, py = labelY(i, n) - 1;
      ctx.fillStyle = "rgba(16,10,24,0.686)";
      roundRect(px, py, tw + 16, 19, 9.5); ctx.fill();
      text(px, py, tw + 16, 19, tea.name, f, rgba(PAPER, 0.75 + 0.25 * g));
    }
  });
  ctx.globalAlpha = 1;
}

function caption(str, alpha) {
  const f = font("sans", 15, true);
  ctx.font = f;
  const w = ctx.measureText(str).width + 32;
  ctx.fillStyle = "rgba(16,10,24,0.667)";
  roundRect((W - w) / 2, CAPTION_Y, w, 30, 15); ctx.fill();
  text(0, CAPTION_Y, W, 30, str, f, rgba(PAPER, alpha));
}

function teaCard(tea, centred, alpha) {
  if (alpha <= 0.02) return;
  const nameF = font("display", 20, true), localF = font("sans", 12), blurbF = font("sans", 12);
  ctx.font = nameF; const nw = ctx.measureText(tea.name).width;
  ctx.font = localF; const lw = ctx.measureText(tea.local).width;
  const tw = Math.max(nw, lw);
  const x0 = centred ? (W - (56 + 14 + tw)) / 2 : 22;
  const ringY = 270, nameY = centred ? 244 : 234;
  ctx.globalAlpha = alpha;
  const cx = x0 + 28;
  ctx.strokeStyle = tea.silk; ctx.lineWidth = 2.4;
  ctx.fillStyle = "rgba(255,246,230,0.157)";
  ctx.beginPath(); ctx.arc(cx, ringY, 27, 0, 7); ctx.fill(); ctx.stroke();
  const icon = art[`icon_${tea.icon}`];
  if (icon) ctx.drawImage(icon, cx - 17, ringY - 17, 34, 34);
  const tx = x0 + 70;
  text(tx, nameY, 300, 28, tea.name, nameF, PAPER, "left");
  text(tx, nameY + 27, 300, 18, tea.local, localF, tea.glow, "left");
  if (!centred) text(tx, nameY + 46, 236, 20, tea.blurb, blurbF, rgba(PAPER, 0.85), "left");
  ctx.globalAlpha = 1;
}

function button(r, label) {
  const [x, y, w, h] = r;
  ctx.fillStyle = "rgba(0,0,0,0.353)";
  roundRect(x, y + 3, w, h, 10); ctx.fill();
  const g = ctx.createLinearGradient(0, y, 0, y + h);
  g.addColorStop(0, rgba(lighter(BREW, 115))); g.addColorStop(1, rgba(darker(BREW, 110)));
  ctx.fillStyle = g;
  ctx.strokeStyle = rgba(GOLD, 0.8); ctx.lineWidth = 1.2;
  roundRect(x, y, w, h, 10); ctx.fill(); ctx.stroke();
  text(x, y, w, h, label, font("display", 18, true), PAPER);
}

function dots(y, done, total, colour) {
  const x0 = W / 2 - DOT_GAP * (total - 1) / 2;
  for (let i = 0; i < total; i++) {
    const cx = x0 + i * DOT_GAP;
    ctx.beginPath();
    if (i < done - 1) { ctx.fillStyle = GOLD; ctx.arc(cx, y, 4, 0, 7); ctx.fill(); }
    else if (i === done - 1) { ctx.fillStyle = colour; ctx.arc(cx, y, 5.5, 0, 7); ctx.fill(); }
    else { ctx.strokeStyle = rgba(PAPER, 0.5); ctx.lineWidth = 1.2; ctx.arc(cx, y, 4, 0, 7); ctx.stroke(); }
  }
}

function drawCup(tea) {
  const S = CUP_SHAPE;
  const cx = START_X + (CENTRE_X - START_X) * easeOut(cup.slide);
  ctx.fillStyle = "rgba(0,0,0,0.314)";
  ctx.beginPath(); ctx.ellipse(cx, CUP_BOTTOM, S.width / 2, 4, 0, 0, 7); ctx.fill();
  if (!art.cup) { ctx.fillStyle = "rgba(255,255,255,0.086)"; cupInsidePath(ctx, cx); ctx.fill(); }

  if (cup.fill > 0.001) {
    ctx.save();
    cupInsidePath(ctx, cx); ctx.clip();
    const level = S.inBottom - cup.fill * (S.inBottom - S.inTop);
    const g = ctx.createLinearGradient(0, level, 0, S.inBottom);
    g.addColorStop(0, rgba(lighter(tea.tea, 122))); g.addColorStop(0.55, tea.tea); g.addColorStop(1, rgba(darker(tea.tea, 135)));
    ctx.fillStyle = g;
    ctx.fillRect(cx - S.rimHw, level, 2 * S.rimHw, S.inBottom - level + 2);
    const hw = cupHalfWidth(level);
    ctx.fillStyle = rgba("#FFF6E8", 0.35);
    ctx.beginPath(); ctx.ellipse(cx, level, hw, 2, 0, 0, 7); ctx.fill();
    ctx.restore();
  }
  if (cup.boba > 0) {   // pearls drop in one after another
    ctx.save();
    cupInsidePath(ctx, cx); ctx.clip();
    PEARLS.forEach(([dx, up], i) => {
      const drop = clamp((cup.boba - i / PEARLS.length * 0.6) / 0.4, 0, 1);
      if (drop <= 0) return;
      const y = S.inBottom - up - (1 - easeOut(drop)) * 60;
      ctx.fillStyle = PEARL;
      ctx.beginPath(); ctx.arc(cx + dx, y, PEARL_R, 0, 7); ctx.fill();
      ctx.fillStyle = "rgba(255,255,255,0.353)";
      ctx.beginPath(); ctx.arc(cx + dx - 1.1, y - 1.1, 0.9, 0, 7); ctx.fill();
    });
    ctx.restore();
  }

  const strawP = clamp((cup.lid - 0.4) / 0.6, 0, 1);
  if (strawP > 0) {
    const top = 84, bottom = S.inBottom - 4, drop = (1 - easeOut(strawP)) * -90;
    ctx.save();
    ctx.globalAlpha = Math.min(1, strawP * 2);
    ctx.translate(cx + 6, top + drop); ctx.rotate(rad(7));
    ctx.fillStyle = tea.glow; roundRect(-3.5, 0, 7, bottom - top, 2); ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.353)"; ctx.fillRect(-1.8, 0, 1.6, bottom - top);
    ctx.restore();
  }

  if (art.cup) {
    const [bx, by, bw, bh] = CUP_ART_BOX;
    ctx.drawImage(art.cup, bx, by, bw, bh, cx - S.width / 2, S.top, S.width, S.height);
  } else {
    ctx.strokeStyle = rgba(PAPER, 0.8); ctx.lineWidth = 1.6; cupInsidePath(ctx, cx); ctx.stroke();
  }

  const lidP = clamp(cup.lid / 0.5, 0, 1);
  if (lidP > 0) {
    const hw = S.rimHw, y = S.rimY - 30 * (1 - easeOut(lidP));
    ctx.globalAlpha = lidP;
    ctx.strokeStyle = rgba(PAPER, 0.9); ctx.lineWidth = 1.4; ctx.fillStyle = "rgba(255,255,255,0.196)";
    ctx.beginPath(); ctx.moveTo(cx - hw - 1, y);
    ctx.bezierCurveTo(cx - hw + 6, y - 18, cx + hw - 6, y - 18, cx + hw + 1, y); ctx.closePath();
    ctx.fill(); ctx.stroke();
    ctx.fillStyle = rgba(PAPER, 0.85);
    roundRect(cx - hw - 2, y - 2, 2 * hw + 4, 5, 2); ctx.fill(); ctx.stroke();
    ctx.globalAlpha = 1;
  }
}

// Tea temperature pill, top left (from the temperature loop: sensor + heater + light)
const BAND_COLOUR = { red: "#E5484D", yellow: "#F4B942", green: "#46C46E" };
function temperaturePill() {
  const tp = state && state.temperature;
  if (!tp) return;
  let label = `${Math.round(tp.temp_f)}°F`;
  if (tp.band !== "green") label += tp.minutes_left != null ? `  ·  ready in ~${tp.minutes_left} min` : "  ·  heating";
  const f = font("sans", 10, true);
  ctx.font = f;
  const w = ctx.measureText(label).width + 24;
  ctx.fillStyle = "rgba(16,10,24,0.72)";
  roundRect(6, 4, w, 17, 8.5); ctx.fill();
  ctx.fillStyle = BAND_COLOUR[tp.band] || GOLD;
  ctx.beginPath(); ctx.arc(15, 12.5, 3.5, 0, 7); ctx.fill();
  text(22, 4, w - 22, 17, label, f, PAPER, "left");
}

// ---- screens (gui/scene.py _paint_*) ----------------------------------------------------
const screens = {
  sleep(t, kicks) {
    drawCat(t);
    fireflies.draw(ctx, t);
    drawLanterns(t, kicks, true);
    const breathe = 0.5 + 0.5 * Math.sin(2 * Math.PI * t / 4);
    caption("Come closer to order a drink", 0.45 + 0.55 * breathe);
    const lit = idleLit(t, menu.length);
    teaCard(menu[lit], true, glow[lit]);
  },
  welcome(t, kicks) {
    drawCat(t);
    fireflies.draw(ctx, t, 0.8);
    drawLanterns(t, kicks, true);
    text(0, 226, W, 28, "Welcome!", font("display", 24, true), PAPER);
    text(0, 252, W, 16, "Vietnamese coffee and milk tea, made fresh", font("sans", 12), GOLD);
    button(CONTINUE_RECT, "Continue");
  },
  menu(t, kicks) {
    drawCat(t);
    fireflies.draw(ctx, t, 0.6);
    drawLanterns(t, kicks, true);
    caption("Tap a lantern to choose your drink", 1);
    if (selected == null) {
      text(0, 236, W, 32, "Tea Shop", font("display", 26, true), PAPER);
      text(0, 270, W, 18, "Vietnamese coffee  ·  milk tea", font("sans", 12), GOLD);
    } else {
      teaCard(menu[selected], false, 1);
      button(BREW_RECT, "Order");
    }
  },
  pay(t, kicks) {
    drawLanterns(t, kicks, false);
    const breathe = 0.5 + 0.5 * Math.sin(2 * Math.PI * t / 2);
    caption("Tap your card on the sensor", 0.55 + 0.45 * breathe);
    teaCard(menu[chosen], false, 1);
    button(CANCEL_RECT, "Cancel");
  },
  making(t, kicks) {
    const tea = menu[chosen];
    drawLanterns(t, kicks, false);
    drawCup(tea);
    text(0, LINE_Y, W, 24, cup.label || "Starting your drink", font("sans", 16, true), PAPER);
    dots(268, cup.stepsDone, cup.totalSteps, tea.glow);
    text(0, 284, W, 20, `Making ${tea.name}  ·  ${tea.local}`, font("sans", 12), rgba(PAPER, 0.7));
  },
  ready(t, kicks) {
    const tea = menu[chosen];
    drawLanterns(t, kicks, false);
    fireworks.draw(ctx);
    drawCup(tea);
    text(0, LINE_Y, W, 30, "Your drink is ready!", font("display", 22, true), PAPER);
    text(0, 260, W, 22, "Enjoy!", font("display", 16, true), GOLD);
    text(0, 286, W, 18, `Please take your ${tea.name} from the stand`, font("sans", 12), rgba(PAPER, 0.75));
  },
  error(t, kicks) {
    drawLanterns(0, kicks, false);
    ctx.fillStyle = "rgba(6,4,10,0.686)"; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = BREW; ctx.lineWidth = 2; ctx.fillStyle = "rgba(29,22,32,0.94)";
    roundRect(36, 52, 408, 214, 10); ctx.fill(); ctx.stroke();
    text(36, 64, 408, 18, "Machine stopped", font("sans", 12), GOLD);
    text(56, 86, 368, 60, (state && state.error) || "Something went wrong", font("sans", 18, true), PAPER, "center", true);
    text(56, 148, 368, 50, "Staff: turn the turntable back to the start, then press Reset.",
         font("sans", 13), rgba(PAPER, 0.85), "center", true);
    button(RESET_RECT, "Reset");
  },
};

// ---- frame loop -------------------------------------------------------------------------
let last = 0;
function frame() {
  const t = now();
  const dt = clamp(t - last, 0, 0.25);
  last = t;

  // animation (gui/scene.py tick)
  const blend = 1 - Math.exp(-5 * dt);
  glowTargets(t).forEach((target, i) => {
    const g = (glow[i] || 0) + (target - (glow[i] || 0)) * blend;
    glow[i] = Math.abs(target - g) < 0.002 ? target : g;
  });
  if (["sleep", "welcome", "menu"].includes(screen)) fireflies.update(dt, t);
  if (screen === "making" || screen === "ready") cup.advance(dt);
  if (screen === "ready") {
    const age = t - screenSince;
    while (nextBurst < FIREWORK_TIMES.length && age >= FIREWORK_TIMES[nextBurst]) {
      const [x, y] = FIREWORK_SPOTS[nextBurst % FIREWORK_SPOTS.length];
      fireworks.burst(x, y, menu[chosen].glow);
      nextBurst++;
    }
    fireworks.update(dt);
  }

  // paint
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = NIGHT;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.setTransform(view.dpr * view.s, 0, 0, view.dpr * view.s, view.dpr * view.ox, view.dpr * view.oy);
  ctx.save();
  ctx.beginPath(); ctx.rect(0, 0, W, H); ctx.clip();
  drawBackdrop();
  ctx.imageSmoothingQuality = "high";
  const kicks = menu.map((_, i) => (i === selected && selectTime != null ? selectKick(t - selectTime) : 0));
  (screens[screen] || screens.sleep)(t, kicks);
  if (screen !== "error") temperaturePill();
  ctx.restore();
  requestAnimationFrame(frame);
}

// ---- start ---------------------------------------------------------------------------------
async function start() {
  resize();
  menu = await fetch("/menu.json").then(r => r.json());
  glow = menu.map(() => 0);
  await loadAssets();
  if (new URLSearchParams(location.search).has("debug")) {
    const dbg = document.getElementById("debug");
    dbg.hidden = false;
    dbg.querySelectorAll("[data-close]").forEach(b =>
      b.addEventListener("click", () => post("/sim/presence", { close: b.dataset.close === "true" })));
    document.getElementById("dbg-tap").addEventListener("click", () => post("/sim/tap"));
  }
  connect();
  requestAnimationFrame(frame);
}
start();
