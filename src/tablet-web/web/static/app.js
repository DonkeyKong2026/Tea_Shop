/* Boba Tea House — tablet display.
 *
 * One continuous dusk night-market scene on a Canvas 2D, redrawn every animation frame.
 * The Pi decides WHICH screen to show (state.screen, from gui/screens.choose_screen);
 * this page only draws it and sends taps back (POST /touch, /order, /reset).
 *
 * Layout works in "stage units": the shorter fit of 1280x800, so a 2560x1600 tablet
 * (CSS 1280x800) is exactly 1 unit = 1 CSS px. Wider or taller screens get extra room.
 */
'use strict';
(() => {
  // ---- constants ------------------------------------------------------------------
  const PARAMS = new URLSearchParams(location.search);
  const DEBUG = PARAMS.get('debug') === '1';
  const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  let RM = motionQuery.matches;
  motionQuery.addEventListener?.('change', (e) => { RM = e.matches; });

  const C = {
    duskTop: '#1B2A44', duskBottom: '#46406A',
    lit: '#E8473F', unlit: '#7A2B2A',
    paper: '#F3E9DA', gold: '#E9B949', brew: '#C73E3A',
    ink: '#24110D',
  };
  const SERIF = '"Noto Serif JP","Noto Serif CJK JP","Hiragino Mincho ProN","Yu Mincho","Source Han Serif JP",serif';
  const SANS = '"Noto Sans JP","Noto Sans CJK JP","Hiragino Sans","Yu Gothic","Meiryo",system-ui,sans-serif';

  const STAGE_W = 1280, STAGE_H = 800;
  const IDLE_SLOT_S = 3;          // each lantern is lit ~3 s in the attract loop
  const PROGRESS_DOTS = 7;        // steps before "Serving"
  const PEARLS = 14;
  const STEP_TEXT = {
    'Turning': ['Turning the table', '回しています'],
    'Pouring tea': ['Pouring tea', '注いでいます'],
    'Adding boba and sugar': ['Adding boba and sugar', 'タピオカと砂糖'],
    'Stirring': ['Stirring', '混ぜています'],
    'Serving': ['Serving', 'お出しします'],
  };
  const STARTING_TEXT = ['Starting your drink', '準備しています'];

  // ---- shared state ---------------------------------------------------------------
  let state = { screen: 'sleep', steps: [], step_index: 0, drink: null, temp_f: null };
  let menu = [];                  // from /menu.json (menu.py on the Pi)
  const assets = {};              // optional PNGs from static/assets/
  let selected = null;            // menu: selected lantern index
  let brewPending = false;
  let brewPendingAt = 0;
  let notice = null;              // {text, until}
  let screenSince = 0;            // time the current screen started
  let lastTouchPost = 0;

  // ---- tiny helpers ----------------------------------------------------------------
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const easeInOut = (t) => t * t * (3 - 2 * t);
  const easeOutBack = (t) => { const c = 1.6; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
  const hexRgb = (hex) => { const n = parseInt(hex.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
  const rgba = (hex, a) => { const [r, g, b] = hexRgb(hex); return `rgba(${r},${g},${b},${a})`; };
  const mixHex = (h1, h2, t) => {
    const a = hexRgb(h1), b = hexRgb(h2);
    return `rgb(${a.map((v, i) => Math.round(lerp(v, b[i], t))).join(',')})`;
  };
  function seeded(seed) {   // small deterministic RNG so the backdrop is the same every load
    let s = seed >>> 0;
    return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
  }
  const tea = (i) => menu[i] || { kanji: '', name: '', tea: '#9A6B45', glow: C.gold, blurb: '' };

  // ---- canvas + layout -------------------------------------------------------------
  const canvas = document.getElementById('scene');
  const ctx = canvas.getContext('2d');
  let dpr = 1, unit = 1, W = STAGE_W, H = STAGE_H;
  const L = {};                   // layout positions in stage units
  let backdrop = null;            // cached static layer (device pixels)

  function resize() {
    const cssW = window.innerWidth, cssH = window.innerHeight;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    unit = Math.min(cssW / STAGE_W, cssH / STAGE_H);
    W = cssW / unit;
    H = cssH / unit;
    layout();
    backdrop = null;              // rebuilt on the next frame
  }

  function layout() {
    L.cx = W / 2;
    L.counterTop = H - 200;                     // top surface of the stall counter
    L.wireY = 54;
    const spacing = Math.min(300, (W - 200) / 4);
    L.lanterns = [0, 1, 2, 3].map((i) => ({ x: L.cx + (i - 1.5) * spacing, y: L.wireY + 22 + Math.abs(i - 1.5) * -6 + 6 }));
    L.lanternRx = 70;
    L.lanternRy = 90;
    L.captionY = L.counterTop - 118;
    L.frontY = L.counterTop + 18;               // top of the counter's front panel
    // where things stand on the counter (the art's tabletop sits a little higher)
    L.surfaceY = assets['counter.png'] ? L.counterTop - 6 : L.counterTop + 4;
    L.cup = { x: L.cx, bottom: L.surfaceY, h: 300, topW: 196, botW: 150 };
    if (assets['cup.png']) {
      // inner shape measured from cup.png (248x440): inside top y100 x42..205, floor y372 x69..178
      const s = 0.95;
      L.cup = { x: L.cx, img: s, bottom: L.surfaceY - 13 * s, h: 272 * s, topW: 163 * s, botW: 109 * s };
    }
    L.lanternScale = 0.8;                       // lantern.png (357x360) on screen
    L.lanternBottom = assets['lantern.png'] ? 352 * L.lanternScale : 2 * L.lanternRy + 80;
    L.brazier = { x: L.cx, y: L.surfaceY };
    L.cat = { x: W - 120, y: L.surfaceY + 4, w: 130 };
  }

  // ---- glow sprites (pre-rendered, no per-frame blur) --------------------------------
  const glowCache = {};
  function glowSprite(color) {
    if (glowCache[color]) return glowCache[color];
    const s = 256, c = document.createElement('canvas');
    c.width = c.height = s;
    const g = c.getContext('2d');
    const grad = g.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
    grad.addColorStop(0, rgba(color, 0.9));
    grad.addColorStop(0.25, rgba(color, 0.45));
    grad.addColorStop(0.6, rgba(color, 0.12));
    grad.addColorStop(1, rgba(color, 0));
    g.fillStyle = grad;
    g.fillRect(0, 0, s, s);
    glowCache[color] = c;
    return c;
  }
  function glow(color, x, y, r, alpha) {
    if (alpha <= 0.003) return;
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.globalAlpha = clamp(alpha, 0, 1);
    ctx.drawImage(glowSprite(color), x - r, y - r, r * 2, r * 2);
    ctx.restore();
  }

  // ---- text helpers ----------------------------------------------------------------------
  function text(str, x, y, o = {}) {
    ctx.save();
    ctx.font = `${o.weight || 400} ${o.size || 24}px ${o.family || SANS}`;
    ctx.textAlign = o.align || 'center';
    ctx.textBaseline = o.baseline || 'alphabetic';
    ctx.globalAlpha = o.alpha == null ? 1 : clamp(o.alpha, 0, 1);
    if (o.spacing && 'letterSpacing' in ctx) ctx.letterSpacing = `${o.spacing}px`;
    if (o.shadow) { ctx.shadowColor = o.shadow; ctx.shadowBlur = o.shadowBlur || 12; }
    ctx.fillStyle = o.color || C.paper;
    ctx.fillText(str, x, y);
    ctx.restore();
  }
  function measure(str, size, family = SANS, weight = 400) {
    ctx.save();
    ctx.font = `${weight} ${size}px ${family}`;
    const w = ctx.measureText(str).width;
    ctx.restore();
    return w;
  }
  function wrapLines(str, size, maxW, family = SANS, weight = 400) {
    const words = String(str).split(/\s+/);
    const lines = [];
    let line = '';
    for (const w of words) {
      const t = line ? `${line} ${w}` : w;
      if (measure(t, size, family, weight) > maxW && line) { lines.push(line); line = w; } else line = t;
    }
    if (line) lines.push(line);
    return lines;
  }
  function roundRect(x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  // soft dark oval behind text that sits over busy art
  function scrim(x, y, w, h, alpha) {
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(w / 2, h / 2);
    const g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
    g.addColorStop(0, `rgba(8,8,22,${alpha})`);
    g.addColorStop(0.6, `rgba(8,8,22,${alpha * 0.7})`);
    g.addColorStop(1, 'rgba(8,8,22,0)');
    ctx.fillStyle = g;
    ctx.fillRect(-1, -1, 2, 2);
    ctx.restore();
  }

  // ---- hit regions (rebuilt every frame) -------------------------------------------------
  let hits = [];
  const addHit = (x, y, w, h, fn) => hits.push({ x, y, w, h, fn });

  // ---- static backdrop (sky, market, wire, posts, counter) --------------------------------
  function buildBackdrop() {
    const c = document.createElement('canvas');
    c.width = canvas.width;
    c.height = canvas.height;
    const g = c.getContext('2d');
    g.setTransform(dpr * unit, 0, 0, dpr * unit, 0, 0);
    const rnd = seeded(351);
    const horizon = L.counterTop - 40;

    if (assets['backdrop.png']) {
      // Cover the width; put the stall row's base (y 815 of 1080) just above the counter.
      const img = assets['backdrop.png'];
      const base = L.counterTop - 24;
      const s = Math.max(W / img.width, base / 815);
      const y0 = Math.min(0, base - 815 * s);
      g.fillStyle = '#14142e';
      g.fillRect(0, 0, W, H);
      g.drawImage(img, (W - img.width * s) / 2, y0, img.width * s, img.height * s);
    } else {
      // Sky
      const sky = g.createLinearGradient(0, 0, 0, horizon);
      sky.addColorStop(0, '#141f36');
      sky.addColorStop(0.35, C.duskTop);
      sky.addColorStop(0.78, C.duskBottom);
      sky.addColorStop(1, '#6a4d6e');
      g.fillStyle = sky;
      g.fillRect(0, 0, W, H);
      // Warm last light on the horizon
      const warm = g.createRadialGradient(W * 0.5, horizon + 40, 10, W * 0.5, horizon + 40, W * 0.6);
      warm.addColorStop(0, 'rgba(232,140,96,0.45)');
      warm.addColorStop(0.4, 'rgba(190,100,110,0.18)');
      warm.addColorStop(1, 'rgba(190,100,110,0)');
      g.fillStyle = warm;
      g.fillRect(0, 0, W, H);
      // Stars
      for (let i = 0; i < 110; i++) {
        const x = rnd() * W, y = rnd() * horizon * 0.55, r = rnd() * 1.3 + 0.3;
        g.fillStyle = `rgba(243,233,218,${0.15 + rnd() * 0.5})`;
        g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
      }
      // Moon (thin crescent, top right)
      const mx = W - 92, my = 120;
      const moon = document.createElement('canvas');   // cut the crescent on its own layer
      moon.width = moon.height = 64;
      const m = moon.getContext('2d');
      m.fillStyle = 'rgba(255,240,214,0.92)';
      m.beginPath(); m.arc(32, 32, 26, 0, Math.PI * 2); m.fill();
      m.globalCompositeOperation = 'destination-out';
      m.beginPath(); m.arc(21, 26, 24, 0, Math.PI * 2); m.fill();
      const mg = g.createRadialGradient(mx, my, 10, mx, my, 70);
      mg.addColorStop(0, 'rgba(255,240,214,0.12)'); mg.addColorStop(1, 'rgba(255,240,214,0)');
      g.fillStyle = mg; g.fillRect(mx - 70, my - 70, 140, 140);
      g.drawImage(moon, mx - 32, my - 32);
      // Far mountains
      g.fillStyle = 'rgba(40,40,78,0.75)';
      g.beginPath(); g.moveTo(0, horizon);
      for (let x = 0; x <= W + 40; x += 40) g.lineTo(x, horizon - 70 - 50 * Math.sin(x / 210) - 30 * Math.sin(x / 77 + 1));
      g.lineTo(W, horizon); g.closePath(); g.fill();
      // Pagoda silhouette
      drawPagoda(g, W * 0.1, horizon - 10, 1.0);
      drawPagoda(g, W * 0.86, horizon - 10, 0.7);
      // Distant string of lanterns across the market
      const sy = horizon - 120;
      g.strokeStyle = 'rgba(10,10,20,0.5)'; g.lineWidth = 1.5;
      g.beginPath();
      for (let x = 0; x <= W; x += 8) { const y = sy + 26 * Math.sin((x / W) * Math.PI * 3) ** 2; x ? g.lineTo(x, y) : g.moveTo(x, y); }
      g.stroke();
      for (let x = 30; x < W; x += 46) {
        const y = sy + 26 * Math.sin((x / W) * Math.PI * 3) ** 2 + 8;
        const col = rnd() < 0.75 ? '#ff8a52' : '#ffd27a';
        const gr = g.createRadialGradient(x, y, 0, x, y, 16);
        gr.addColorStop(0, rgba(col, 0.55)); gr.addColorStop(1, rgba(col, 0));
        g.fillStyle = gr; g.fillRect(x - 16, y - 16, 32, 32);
        g.fillStyle = col; g.beginPath(); g.ellipse(x, y, 4, 5.5, 0, 0, Math.PI * 2); g.fill();
      }
      // Market stalls (two rows, back darker)
      drawStalls(g, horizon, rnd, '#262a4c', 0.8, 26);
      drawStalls(g, horizon + 20, rnd, '#1a1c36', 1.15, 60);
    }

    // Wire and posts belong to the stall we stand at
    g.fillStyle = '#20140e';
    g.fillRect(10, 0, 28, L.counterTop); g.fillRect(W - 38, 0, 28, L.counterTop);
    g.fillStyle = 'rgba(255,200,150,0.08)';
    g.fillRect(34, 0, 4, L.counterTop); g.fillRect(W - 38, 0, 4, L.counterTop);
    g.strokeStyle = '#0d0907'; g.lineWidth = 2.5;
    g.beginPath(); g.moveTo(36, L.wireY - 18);
    g.quadraticCurveTo(L.cx, L.wireY + 34, W - 36, L.wireY - 18);
    g.stroke();

    if (assets['counter.png']) {
      // counter.png content is x42..1878, y227..694 of 1920x945: stretch it across the full
      // width, tabletop just above counterTop, and crop the lower rail if it doesn't fit.
      const img = assets['counter.png'];
      const sx = W / 1836;
      const top = L.counterTop - 34;
      const srcH = Math.min(467, (H - top) / sx);
      g.fillStyle = '#1d120c';
      g.fillRect(0, top + 40, W, H - top - 40);
      g.drawImage(img, 42, 227, 1836, srcH, 0, top, W, srcH * sx);
      return c;
    }

    // Counter: top plank and front panel
    const top = g.createLinearGradient(0, L.counterTop - 14, 0, L.frontY);
    top.addColorStop(0, '#a87449'); top.addColorStop(1, '#6b4128');
    g.fillStyle = top;
    g.fillRect(0, L.counterTop - 14, W, L.frontY - L.counterTop + 14);
    g.fillStyle = 'rgba(255,220,180,0.25)';
    g.fillRect(0, L.counterTop - 14, W, 2);
    const front = g.createLinearGradient(0, L.frontY, 0, H);
    front.addColorStop(0, '#3d2418'); front.addColorStop(1, '#22140d');
    g.fillStyle = front;
    g.fillRect(0, L.frontY, W, H - L.frontY);
    g.fillStyle = 'rgba(0,0,0,0.35)';
    g.fillRect(0, L.frontY, W, 8);
    g.strokeStyle = 'rgba(0,0,0,0.28)'; g.lineWidth = 2;
    for (let x = 40; x < W; x += 80) { g.beginPath(); g.moveTo(x, L.frontY + 8); g.lineTo(x, H); g.stroke(); }
    g.strokeStyle = 'rgba(255,210,170,0.05)';
    for (let x = 42; x < W; x += 80) { g.beginPath(); g.moveTo(x, L.frontY + 8); g.lineTo(x, H); g.stroke(); }
    return c;
  }

  function drawPagoda(g, x, base, s) {
    g.save(); g.translate(x, base); g.scale(s, s);
    g.fillStyle = 'rgba(26,28,56,0.95)';
    let w = 120, y = 0;
    for (let i = 0; i < 5; i++) {
      const h = 34 - i * 2;
      g.fillRect(-w * 0.32, y - h, w * 0.64, h);
      g.beginPath();
      g.moveTo(-w / 2 - 12, y - h + 4); g.quadraticCurveTo(0, y - h - 26, w / 2 + 12, y - h + 4);
      g.lineTo(w / 2 - 6, y - h + 10); g.lineTo(-w / 2 + 6, y - h + 10); g.closePath(); g.fill();
      y -= h + 8; w *= 0.84;
    }
    g.fillRect(-2, y - 50, 4, 52);
    g.restore();
  }

  function drawStalls(g, base, rnd, color, s, windowAlpha) {
    let x = -20;
    while (x < W + 20) {
      const w = (90 + rnd() * 80) * s, h = (50 + rnd() * 40) * s;
      g.fillStyle = color;
      g.fillRect(x, base - h, w, h + 60);
      g.beginPath();   // curved roof
      g.moveTo(x - 10 * s, base - h + 6);
      g.quadraticCurveTo(x + w / 2, base - h - 30 * s, x + w + 10 * s, base - h + 6);
      g.lineTo(x + w + 10 * s, base - h + 12); g.lineTo(x - 10 * s, base - h + 12); g.closePath(); g.fill();
      // warm stall opening
      if (rnd() < 0.85) {
        const ow = w * 0.6, oh = h * 0.45, ox = x + (w - ow) / 2, oy = base - h * 0.62;
        const gr = g.createLinearGradient(0, oy, 0, oy + oh);
        gr.addColorStop(0, `rgba(255,170,90,${windowAlpha / 100})`);
        gr.addColorStop(1, `rgba(255,120,70,${windowAlpha / 260})`);
        g.fillStyle = gr; g.fillRect(ox, oy, ow, oh);
        // noren strips
        g.fillStyle = color;
        for (let k = 1; k < 4; k++) g.fillRect(ox + (ow / 4) * k - 1.5, oy, 3, oh * 0.45);
      }
      x += w + (6 + rnd() * 18) * s;
    }
  }

  // ---- lanterns ------------------------------------------------------------------------------
  const lanternState = [0, 1, 2, 3].map((i) => ({
    glow: 0, phase: i * 1.7 + 0.4, freq: 0.9 + i * 0.07, kick: 0, kickT: 0,
  }));
  let swayAmp = 1;

  function idleLit(t) {         // which lantern is lit in the attract loop, and how brightly
    const slot = Math.floor(t / IDLE_SLOT_S);
    const p = (t % IDLE_SLOT_S) / IDLE_SLOT_S;
    const env = p < 0.22 ? easeInOut(p / 0.22) : p > 0.8 ? easeInOut((1 - p) / 0.2) : 1;
    return { index: slot % 4, env };
  }

  function lanternTargets(t) {
    const s = state.screen;
    if (s === 'sleep') {
      const { index, env } = idleLit(t);
      return [0, 1, 2, 3].map((i) => (i === index ? env : 0.06));
    }
    if (s === 'menu') {
      return [0, 1, 2, 3].map((i) => (selected == null ? 0.5 : i === selected ? 1 : 0.16));
    }
    if (s === 'making' || s === 'ready') return [0, 1, 2, 3].map((i) => (i === state.drink ? 1 : 0.05));
    return [0, 0, 0, 0];   // wait, error
  }

  function drawLantern(i, t) {
    const ls = lanternState[i];
    const pos = L.lanterns[i];
    const rx = L.lanternRx, ry = L.lanternRy;
    const kickAge = t - ls.kickT;
    const kick = ls.kick * Math.exp(-kickAge / 0.7) * Math.sin(kickAge * 7);
    const angle = RM ? 0 : swayAmp * 0.045 * Math.sin(t * ls.freq * 1.4 + ls.phase) + kick;
    const g = ls.glow;
    const cordLen = 26;
    const bodyY = cordLen + 16 + ry;   // body centre below the hook

    ctx.save();
    ctx.translate(pos.x, pos.y);
    ctx.rotate(angle);

    const art = assets['lantern.png'];
    if (art) {
      // lantern.png: hook ring at (178, ~12), body centre y ~148, body x 101..255
      const s = L.lanternScale, by = 140 * s;
      glow('#ff8a4a', 0, by, 250, g * 0.55);
      glow('#ffcf7a', 0, by, 130, g * 0.3);
      const x0 = -178 * s, y0 = -8 * s, w = art.naturalWidth * s, h = art.naturalHeight * s;
      ctx.drawImage(assets.lanternDim, x0, y0, w, h);
      if (g > 0.01) {
        ctx.globalAlpha = clamp(g, 0, 1);
        ctx.drawImage(art, x0, y0, w, h);
        ctx.globalAlpha = 1;
      }
      const k = tea(i).kanji;
      if (k) {
        text(k, 0, by + 4, {
          family: SERIF, weight: 700, size: 62, baseline: 'middle', color: C.ink, alpha: 0.5 + 0.42 * g,
        });
      }
      ctx.restore();
      return { x: pos.x - 80, y: pos.y, w: 160, h: L.lanternBottom + 50 };
    }

    // glow behind (warm light) — big halo plus the tea's colour tint
    const wx = 0, wy = bodyY;
    glow('#ff8a4a', wx, wy, 250, g * 0.55);
    glow('#ffcf7a', wx, wy, 140, g * 0.35);

    // cord + top cap
    ctx.strokeStyle = '#0d0907'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, cordLen); ctx.stroke();
    ctx.fillStyle = '#1b1210';
    roundRect(-36, cordLen, 72, 20, 5); ctx.fill();

    // body
    {
      ctx.save();
      ctx.beginPath(); ctx.ellipse(0, bodyY, rx, ry, 0, 0, Math.PI * 2); ctx.clip();
      ctx.fillStyle = C.unlit;
      ctx.fillRect(-rx, bodyY - ry, rx * 2, ry * 2);
      if (g > 0.01) {
        const lg = ctx.createRadialGradient(0, bodyY - 8, 6, 0, bodyY, ry * 1.05);
        lg.addColorStop(0, '#FFE09A');
        lg.addColorStop(0.32, '#FF8C4E');
        lg.addColorStop(0.7, C.lit);
        lg.addColorStop(1, '#9E2B27');
        ctx.globalAlpha = g;
        ctx.fillStyle = lg;
        ctx.fillRect(-rx, bodyY - ry, rx * 2, ry * 2);
        ctx.globalAlpha = 1;
      }
      // side shading for roundness
      const sh = ctx.createLinearGradient(-rx, 0, rx, 0);
      sh.addColorStop(0, 'rgba(0,0,0,0.38)'); sh.addColorStop(0.3, 'rgba(0,0,0,0)');
      sh.addColorStop(0.7, 'rgba(0,0,0,0)'); sh.addColorStop(1, 'rgba(0,0,0,0.42)');
      ctx.fillStyle = sh; ctx.fillRect(-rx, bodyY - ry, rx * 2, ry * 2);
      // ribs
      ctx.strokeStyle = `rgba(30,10,8,${0.22 + 0.1 * (1 - g)})`; ctx.lineWidth = 1.6;
      for (let k = -4; k <= 4; k++) {
        const y = bodyY + (k / 5) * ry;
        const half = rx * Math.sqrt(1 - (k / 5) ** 2);
        ctx.beginPath(); ctx.moveTo(-half, y); ctx.quadraticCurveTo(0, y + 6, half, y); ctx.stroke();
      }
      ctx.restore();
      ctx.strokeStyle = `rgba(243,233,218,${0.1 + 0.1 * g})`; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.ellipse(0, bodyY, rx, ry, 0, 0, Math.PI * 2); ctx.stroke();
    }

    // kanji in ink
    const k = tea(i).kanji;
    if (k) {
      text(k, 0, bodyY + 4, {
        family: SERIF, weight: 700, size: 66, baseline: 'middle',
        color: C.ink, alpha: 0.55 + 0.4 * g,
      });
    }

    // bottom cap + tassel
    ctx.fillStyle = '#1b1210';
    roundRect(-32, bodyY + ry - 8, 64, 18, 5); ctx.fill();
    const tassel = RM ? 0 : swayAmp * 0.06 * Math.sin(t * ls.freq * 1.4 + ls.phase - 0.9) - angle * 0.4;
    ctx.save();
    ctx.translate(0, bodyY + ry + 10);
    ctx.rotate(tassel);
    ctx.strokeStyle = C.gold; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, 12); ctx.stroke();
    ctx.fillStyle = '#B8322D';
    ctx.beginPath(); ctx.moveTo(-6, 12); ctx.lineTo(6, 12); ctx.lineTo(9, 40); ctx.lineTo(-9, 40); ctx.closePath(); ctx.fill();
    ctx.fillStyle = C.gold; ctx.fillRect(-7, 12, 14, 4);
    ctx.restore();
    ctx.restore();

    return { x: pos.x - rx - 10, y: pos.y, w: rx * 2 + 20, h: bodyY + ry + 60 };
  }

  // ---- ambient embers / fireflies --------------------------------------------------------------
  const embers = [];
  function initEmbers() {
    embers.length = 0;
    const rnd = seeded(7);
    for (let i = 0; i < 26; i++) {
      embers.push({
        x: rnd() * W, y: rnd() * L.counterTop, vy: -(6 + rnd() * 14), ph: rnd() * 6.3,
        r: 1.4 + rnd() * 2.2, fire: rnd() < 0.35,
      });
    }
  }
  function drawEmbers(dt, t, alpha) {
    if (RM || alpha <= 0) return;
    for (const e of embers) {
      e.y += e.vy * dt;
      e.x += Math.sin(t * 0.6 + e.ph) * 8 * dt;
      if (e.y < -10) { e.y = L.counterTop - 10; e.x = Math.random() * W; }
      const f = 0.45 + 0.55 * Math.max(0, Math.sin(t * (e.fire ? 1.1 : 2.3) + e.ph));
      const col = e.fire ? '#E9F28A' : '#FFB35A';
      glow(col, e.x, e.y, e.r * 7, alpha * f * 0.7);
      ctx.globalAlpha = alpha * f;
      ctx.fillStyle = col;
      ctx.beginPath(); ctx.arc(e.x, e.y, e.r * 0.6, 0, Math.PI * 2); ctx.fill();
      ctx.globalAlpha = 1;
    }
  }

  // ---- cup (follows the real step names; never goes backwards) -----------------------------
  const cup = {
    slideT: 0, fillT: 0, pearlsT: 0, swirl: false, lidT: 0, stirred: false, sugarUntil: 0,
    slide: 0, fill: 0, lid: 0, straw: 0, swirlPhase: 0, spawnClock: 0, pearls: [], sugar: [],
    reset() {
      Object.assign(this, { slideT: 0, fillT: 0, pearlsT: 0, swirl: false, lidT: 0, stirred: false,
        sugarUntil: 0, slide: 0, fill: 0, lid: 0, straw: 0, swirlPhase: 0, spawnClock: 0 });
      this.pearls = []; this.sugar = [];
    },
    onStep(name, now, instant) {
      if (name === 'Turning') {
        if (this.slideT < 1) this.slideT = 1;
        else if (this.stirred) { this.swirl = false; this.lidT = 1; }
      } else if (name === 'Pouring tea') {
        this.slideT = 1; this.fillT = 1;
      } else if (name === 'Adding boba and sugar') {
        this.slideT = 1; this.fillT = 1; this.pearlsT = PEARLS; this.sugarUntil = now + 2.2;
      } else if (name === 'Stirring') {
        this.slideT = 1; this.fillT = 1; this.pearlsT = PEARLS; this.swirl = true; this.stirred = true;
      } else if (name === 'Serving') {
        this.complete();
      }
      if (instant || RM) this.snap();
    },
    complete() {
      this.slideT = 1; this.fillT = 1; this.pearlsT = PEARLS; this.swirl = false; this.lidT = 1;
    },
    snap() {   // jump straight to the targets (page reload mid-drink, reduced motion)
      this.slide = this.slideT; this.fill = this.fillT; this.lid = this.lidT; this.straw = this.lidT;
      while (this.pearls.length < this.pearlsT) this.addPearl(true);
      this.sugarUntil = 0;
    },
    addPearl(settled) {
      const n = this.pearls.length;
      const perRow = Math.max(3, Math.min(5, Math.floor((L.cup.botW - 14) / 23)));
      const row = Math.floor(n / perRow), col = n % perRow;
      const slotX = (col - (perRow - 1) / 2) * 23 + (row % 2 ? 6 : -6) + (Math.random() - 0.5) * 3;
      const slotY = -12 - row * 19;   // relative to the cup floor
      this.pearls.push({ slotX, slotY, y: settled ? slotY : -L.cup.h - 40, vy: 0, done: settled,
        a: Math.atan2(slotY, slotX) + n, rad: Math.abs(slotX) + 8 });
    },
    update(dt, now) {
      const step = (v, target, rate) => Math.min(target, v + rate * dt);
      this.slide = step(this.slide, this.slideT, 1 / 0.9);
      this.fill = step(this.fill, this.fillT, 1 / 2.5);
      this.lid = step(this.lid, this.lidT, 1 / 0.7);
      if (this.lid >= 0.6) this.straw = step(this.straw, 1, 1 / 0.6);
      if (this.pearls.length < this.pearlsT) {
        this.spawnClock -= dt;
        if (this.spawnClock <= 0) { this.addPearl(false); this.spawnClock = 2.0 / PEARLS; }
      }
      for (const p of this.pearls) {
        if (p.done) continue;
        p.vy += 2200 * dt;
        p.y += p.vy * dt;
        if (p.y >= p.slotY) {
          p.y = p.slotY;
          if (Math.abs(p.vy) < 160) { p.done = true; p.vy = 0; } else p.vy = -p.vy * 0.32;
        }
      }
      if (this.swirl && !RM) this.swirlPhase += dt * 2.4;
      if (now < this.sugarUntil && !RM && Math.random() < dt * 30) {
        this.sugar.push({ x: (Math.random() - 0.5) * 120, y: -L.cup.h - 30, vy: 120 + Math.random() * 80, life: 1 });
      }
      for (const s of this.sugar) { s.y += s.vy * dt; s.life -= dt * 0.9; }
      this.sugar = this.sugar.filter((s) => s.life > 0);
    },
  };

  function drawCup(t, colorHex, glowHex) {
    const c = L.cup;
    const slide = easeInOut(cup.slide);
    const x = lerp(-c.topW, c.x, slide);
    if (slide <= 0.001) return;
    const b = c.bottom, top = b - c.h;
    const tw = c.topW / 2, bw = c.botW / 2;
    const halfAt = (y) => lerp(bw, tw, (b - y) / c.h);   // inner half-width at height y

    ctx.save();
    ctx.translate(x - c.x, 0);
    // shadow + soft light pool on the counter
    ctx.fillStyle = 'rgba(0,0,0,0.35)';
    ctx.beginPath(); ctx.ellipse(c.x, b + 2, bw + 22, 10, 0, 0, Math.PI * 2); ctx.fill();
    glow(glowHex, c.x, b - c.h * 0.4, 230, 0.18 + 0.12 * cup.fill);

    const cupPath = () => {
      ctx.beginPath();
      ctx.moveTo(c.x - tw, top);
      ctx.lineTo(c.x - bw, b - 14);
      ctx.quadraticCurveTo(c.x - bw + 2, b, c.x - bw + 16, b);
      ctx.lineTo(c.x + bw - 16, b);
      ctx.quadraticCurveTo(c.x + bw - 2, b, c.x + bw, b - 14);
      ctx.lineTo(c.x + tw, top);
      ctx.closePath();
    };
    // glass body (back)
    cupPath();
    ctx.fillStyle = 'rgba(220,235,255,0.04)';
    ctx.fill();

    ctx.save();
    cupPath(); ctx.clip();
    // liquid
    const level = easeInOut(cup.fill) * 0.75 * c.h;
    if (level > 0.5) {
      const ly = b - level;
      const wob = cup.swirl && !RM ? Math.sin(cup.swirlPhase * 1.3) * 5 : 0;
      const lg = ctx.createLinearGradient(0, ly, 0, b);
      lg.addColorStop(0, mixHex(colorHex, '#FFE6C4', 0.1));   // warm, saturated milk tea
      lg.addColorStop(0.45, colorHex);
      lg.addColorStop(1, mixHex(colorHex, '#1A0E08', 0.28));
      ctx.fillStyle = lg;
      ctx.beginPath();
      ctx.moveTo(c.x - tw - 10, ly + wob);
      ctx.quadraticCurveTo(c.x, ly - wob * 0.6, c.x + tw + 10, ly - wob);
      ctx.lineTo(c.x + tw + 10, b + 4); ctx.lineTo(c.x - tw - 10, b + 4); ctx.closePath();
      ctx.fill();
      // surface ellipse
      const hw = halfAt(ly);
      ctx.fillStyle = rgba('#FFFFFF', 0.16);
      ctx.beginPath(); ctx.ellipse(c.x, ly + 2, hw, 9, 0, 0, Math.PI * 2); ctx.fill();
      // pour stream while filling
      if (cup.fill < cup.fillT && cup.fill > 0 && !RM) {
        const sx = c.x - 30 + Math.sin(t * 17) * 1.2;
        ctx.save();
        ctx.globalAlpha = 0.75;
        ctx.strokeStyle = mixHex(colorHex, '#F3E9DA', 0.2);
        ctx.lineWidth = 7; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(sx, top - 10); ctx.quadraticCurveTo(sx + 3, (top + ly) / 2, sx, ly); ctx.stroke();
        ctx.globalAlpha = 0.35;                       // ripples where it lands
        ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 2;
        for (let k = 0; k < 2; k++) {
          const r = ((t * 1.6 + k * 0.5) % 1);
          ctx.beginPath(); ctx.ellipse(sx, ly + 2, 10 + r * 40, 3 + r * 6, 0, 0, Math.PI * 2); ctx.stroke();
        }
        ctx.restore();
      }
      // swirl streaks
      if (cup.swirl && !RM) {
        ctx.strokeStyle = rgba('#FFFFFF', 0.18); ctx.lineWidth = 4;
        for (let k = 0; k < 3; k++) {
          const ph = cup.swirlPhase + k * 2.1;
          ctx.beginPath();
          for (let s = 0; s <= 24; s++) {
            const a = ph + s * 0.18;
            const yy = ly + 24 + s * ((level - 40) / 24);
            const px = c.x + Math.cos(a) * halfAt(yy) * 0.75;
            s ? ctx.lineTo(px, yy) : ctx.moveTo(px, yy);
          }
          ctx.stroke();
        }
      }
    }
    // straw (inside part, seen through the glass)
    if (cup.straw > 0) drawStraw(c, glowHex, b, top);
    // pearls
    const sorted = cup.pearls.map((p) => {
      let px = c.x + p.slotX, py = b + p.y, depth = 0;
      if (p.done && cup.swirlPhase > 0) {   // circling while stirring; stays put afterwards
        const a = p.a + cup.swirlPhase;
        px = c.x + Math.cos(a) * Math.min(p.rad, halfAt(py) - 14);
        depth = Math.sin(a);
        py += depth * 5;
      }
      return { px, py, depth };
    }).sort((a, z) => a.depth - z.depth);
    const pearlImg = assets['pearl.png'];
    for (const p of sorted) {
      if (pearlImg) {   // pearl.png content ~25 px wide at (22, 17) of 48x44
        ctx.globalAlpha = 0.8 + 0.2 * (p.depth + 1) / 2;
        ctx.drawImage(pearlImg, p.px - 22.5, p.py - 17.5, 48, 44);
        ctx.globalAlpha = 1;
        continue;
      }
      const shade = 0.75 + 0.25 * (p.depth + 1) / 2;
      ctx.fillStyle = `rgb(${Math.round(46 * shade)},${Math.round(26 * shade)},${Math.round(20 * shade)})`;
      ctx.beginPath(); ctx.arc(p.px, p.py, 11, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = 'rgba(255,230,200,0.35)';
      ctx.beginPath(); ctx.arc(p.px - 3.5, p.py - 4, 3.2, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();

    // sugar sparkle (above and into the cup)
    for (const s of cup.sugar) {
      const sx = c.x + s.x, sy = b + s.y;
      ctx.save();
      ctx.globalAlpha = clamp(s.life, 0, 1);
      ctx.fillStyle = '#FFFFFF';
      ctx.translate(sx, sy); ctx.rotate(t * 3 + s.x);
      ctx.fillRect(-4, -0.8, 8, 1.6); ctx.fillRect(-0.8, -4, 1.6, 8);
      ctx.restore();
      glow('#FFF6DA', sx, sy, 10, s.life * 0.5);
    }

    // glass front: optional image, else drawn outline + highlights
    if (assets['cup.png'] && c.img) {   // clear glass drawn over the tea
      const s = c.img, img = assets['cup.png'];
      ctx.drawImage(img, c.x - 124 * s, b - 372 * s, img.naturalWidth * s, img.naturalHeight * s);
    } else {
      cupPath();
      ctx.strokeStyle = 'rgba(235,245,255,0.6)'; ctx.lineWidth = 3; ctx.stroke();
      const hl = ctx.createLinearGradient(c.x - tw, 0, c.x + tw, 0);
      hl.addColorStop(0.08, 'rgba(255,255,255,0)');
      hl.addColorStop(0.16, 'rgba(255,255,255,0.28)');
      hl.addColorStop(0.24, 'rgba(255,255,255,0)');
      hl.addColorStop(0.82, 'rgba(255,255,255,0)');
      hl.addColorStop(0.88, 'rgba(255,255,255,0.12)');
      hl.addColorStop(0.93, 'rgba(255,255,255,0)');
      cupPath(); ctx.fillStyle = hl; ctx.fill();
      ctx.strokeStyle = 'rgba(235,245,255,0.55)'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.ellipse(c.x, top, tw, 10, 0, 0, Math.PI * 2); ctx.stroke();
    }

    // lid (domed, drops in) — straw above the lid is drawn on top
    if (cup.lid > 0) {
      const p = easeOutBack(clamp(cup.lid, 0, 1));
      const ly = lerp(top - 220, top, p);
      ctx.save();
      ctx.globalAlpha = clamp(cup.lid * 2, 0, 1);
      ctx.fillStyle = 'rgba(230,240,255,0.22)';
      ctx.strokeStyle = 'rgba(240,248,255,0.75)'; ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(c.x - tw - 6, ly);
      ctx.bezierCurveTo(c.x - tw + 10, ly - 70, c.x + tw - 10, ly - 70, c.x + tw + 6, ly);
      ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = 'rgba(240,248,255,0.8)';
      roundRect(c.x - tw - 10, ly - 6, tw * 2 + 20, 12, 6); ctx.fill();
      ctx.restore();
    }
    if (cup.straw > 0) drawStrawTop(c, glowHex, top);
    ctx.restore();
  }

  function strawGeom(c, top) {
    const p = easeInOut(clamp(cup.straw, 0, 1));
    const drop = lerp(-260, 0, p);
    return { x1: c.x + 28, y1: top - 120 + drop, x2: c.x + 6, y2: c.bottom - 18 + drop };
  }
  function drawStraw(c, glowHex, b, top) {
    const s = strawGeom(c, top);
    ctx.save();
    ctx.globalAlpha = 0.55;
    ctx.strokeStyle = glowHex; ctx.lineWidth = 18; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(s.x1, s.y1); ctx.lineTo(s.x2, s.y2); ctx.stroke();
    ctx.restore();
  }
  function drawStrawTop(c, glowHex, top) {
    const s = strawGeom(c, top);
    const cut = top - 46;                 // above the lid dome
    if (s.y1 >= cut) return;
    const tcut = (cut - s.y1) / (s.y2 - s.y1);
    ctx.save();
    ctx.strokeStyle = glowHex; ctx.lineWidth = 18; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(s.x1, s.y1); ctx.lineTo(lerp(s.x1, s.x2, tcut), cut); ctx.stroke();
    ctx.strokeStyle = 'rgba(255,255,255,0.35)'; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(s.x1 - 4, s.y1 + 4); ctx.lineTo(lerp(s.x1, s.x2, tcut) - 4, cut); ctx.stroke();
    ctx.restore();
  }

  // ---- brazier + kettle (WAIT) ----------------------------------------------------------------
  const steam = [];
  function heatProgress() {
    if (state.temp_f == null) return 0;
    return clamp((state.temp_f - 50) / 40, 0, 1);
  }
  function drawBrazier(dt, t) {
    const x = L.brazier.x, base = L.brazier.y;
    const p = heatProgress();
    const pulse = RM ? 0.8 : 0.7 + 0.3 * Math.sin(t * 2.2) * Math.sin(t * 1.3 + 1);

    // progress gauge (open at the bottom so it doesn't cross the counter)
    const art = assets['brazier_sheet.png'] || assets['brazier.png'];
    const gx = x, gy = base - (art ? 128 : 104), gr = art ? 160 : 152;
    const a0 = Math.PI * 0.75, a1 = Math.PI * 2.25;
    ctx.lineCap = 'round';
    ctx.strokeStyle = 'rgba(243,233,218,0.14)'; ctx.lineWidth = 8;
    ctx.beginPath(); ctx.arc(gx, gy, gr, a0, a1); ctx.stroke();
    if (p > 0) {
      const ae = lerp(a0, a1, p);
      ctx.strokeStyle = C.gold; ctx.lineWidth = 8;
      ctx.beginPath(); ctx.arc(gx, gy, gr, a0, ae); ctx.stroke();
      glow(C.gold, gx + Math.cos(ae) * gr, gy + Math.sin(ae) * gr, 26, 0.8);
    }
    ctx.lineCap = 'butt';

    // ember glow under the kettle
    glow('#ff6a2a', x, base - 70, 190, 0.35 * pulse + 0.1);

    let sx, sy, by, bw;
    const sheet = assets['brazier_sheet.png'], still = assets['brazier.png'];
    if (sheet || still) {
      // Art: sheet frames are 204x320 (centre x 102, feet y 319, spout tip ~(192,100));
      // the still is 410x420 (centre x 216, feet y 398, spout tip ~(336,118)).
      const g = sheet ? { cx: 102, feet: 319, spx: 192, spy: 100 } : { cx: 216, feet: 398, spx: 336, spy: 118 };
      const s = 250 / (sheet ? 320 : 393);
      const x0 = x - g.cx * s, y0 = base + 4 - g.feet * s;
      if (sheet) {
        const info = assets['brazier_sheet.json'];
        const f = RM ? 0 : Math.floor(t * info.fps) % info.frames;
        const fw = info.frame_width, fh = info.frame_height;
        ctx.drawImage(sheet, f * fw, 0, fw, fh, x0, y0, fw * s, fh * s);
      } else {
        ctx.drawImage(still, x0, y0, still.naturalWidth * s, still.naturalHeight * s);
      }
      sx = x0 + g.spx * s; sy = y0 + g.spy * s; by = y0 + (g.feet - 130) * s; bw = 0;
    } else {
      // hibachi (round brazier)
      bw = 120; const bh = 78; by = base - bh;
      const body = ctx.createLinearGradient(x - bw, 0, x + bw, 0);
      body.addColorStop(0, '#1a1614'); body.addColorStop(0.45, '#3b322c'); body.addColorStop(1, '#151110');
      ctx.fillStyle = body;
      ctx.beginPath();
      ctx.moveTo(x - bw, by); ctx.quadraticCurveTo(x - bw - 6, base, x - bw + 26, base);
      ctx.lineTo(x + bw - 26, base); ctx.quadraticCurveTo(x + bw + 6, base, x + bw, by); ctx.closePath();
      ctx.fill();
      // coals on top
      const coal = ctx.createRadialGradient(x, by, 4, x, by, bw);
      coal.addColorStop(0, `rgba(255,190,90,${0.9 * pulse})`);
      coal.addColorStop(0.5, `rgba(230,80,30,${0.85 * pulse})`);
      coal.addColorStop(1, 'rgba(60,20,10,1)');
      ctx.fillStyle = coal;
      ctx.beginPath(); ctx.ellipse(x, by, bw, 16, 0, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = '#4a3e36'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.ellipse(x, by, bw, 16, 0, 0, Math.PI * 2); ctx.stroke();
      ctx.strokeStyle = 'rgba(255,200,150,0.15)'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x - bw + 16, by + 30); ctx.lineTo(x + bw - 16, by + 30); ctx.stroke();

      // tetsubin kettle
      const kx = x, ky = by - 62, kr = 66;
      ctx.strokeStyle = '#1b1715'; ctx.lineWidth = 7;           // handle
      ctx.beginPath(); ctx.arc(kx, ky - 22, 58, Math.PI * 1.08, Math.PI * 1.92); ctx.stroke();
      ctx.fillStyle = '#2a2628';                                 // spout
      ctx.beginPath(); ctx.moveTo(kx + 50, ky + 4); ctx.lineTo(kx + 104, ky - 34); ctx.lineTo(kx + 110, ky - 26);
      ctx.lineTo(kx + 58, ky + 26); ctx.closePath(); ctx.fill();
      const kb = ctx.createRadialGradient(kx - 22, ky - 20, 6, kx, ky, kr);
      kb.addColorStop(0, '#5a5258'); kb.addColorStop(0.6, '#2c282b'); kb.addColorStop(1, '#161314');
      ctx.fillStyle = kb;
      ctx.beginPath(); ctx.ellipse(kx, ky, kr, kr * 0.86, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = 'rgba(255,255,255,0.05)';                  // arare dots
      for (let r = 0; r < 4; r++) for (let k = 0; k < 9; k++) {
        ctx.beginPath(); ctx.arc(kx - 48 + k * 12 + (r % 2) * 6, ky - 22 + r * 13, 2.4, 0, Math.PI * 2); ctx.fill();
      }
      ctx.fillStyle = '#1e1a1c';
      ctx.beginPath(); ctx.ellipse(kx, ky - kr * 0.8, 30, 9, 0, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.arc(kx, ky - kr * 0.8 - 8, 7, 0, Math.PI * 2); ctx.fill();
      // ember-lit rim on the kettle's underside
      ctx.strokeStyle = `rgba(255,120,60,${0.35 * pulse})`; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.ellipse(kx, ky, kr - 2, kr * 0.86 - 2, 0, Math.PI * 0.15, Math.PI * 0.85); ctx.stroke();

      sx = kx + 108; sy = ky - 32;
    }

    // steam from the spout: stronger as the tea nears 90 F
    if (!RM) {
      const rate = 3 + 22 * p;
      if (Math.random() < rate * dt) steam.push({ x: sx, y: sy, vx: 10 + Math.random() * 14, vy: -(26 + Math.random() * 20 + 22 * p), r: 5, life: 1 });
      for (const s of steam) { s.x += s.vx * dt + Math.sin(t * 2 + s.y * 0.05) * 10 * dt; s.y += s.vy * dt; s.r += 12 * dt; s.life -= dt * 0.6; }
      for (let i = steam.length - 1; i >= 0; i--) if (steam[i].life <= 0) steam.splice(i, 1);
      for (const s of steam) {
        ctx.fillStyle = `rgba(243,240,235,${s.life * s.life * (0.06 + 0.14 * p)})`;
        ctx.beginPath(); ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2); ctx.fill();
      }
    }
    // little sparks rising off the coals (the art version has its own flicker)
    if (!RM && bw > 0) {
      for (let k = 0; k < 6; k++) {
        const ph = (t * 0.5 + k * 0.37) % 1;
        const ex = x + Math.sin(k * 12.9 + Math.floor(t * 0.5 + k * 0.37) * 3.1) * (bw - 20);
        glow('#ffb35a', ex, by - ph * 90, 8, (1 - ph) * 0.9);
      }
    }
  }

  // ---- sleeping cat on the counter (art only; idle, menu, wait) ------------------------------
  function drawCat(t) {
    const sheet = assets['cat_sheet.png'], still = assets['cat.png'];
    if (!sheet && !still) return;
    const c = L.cat;
    if (sheet) {   // frames 246x200, cat's base at y ~197
      const info = assets['cat_sheet.json'];
      const f = RM ? 0 : Math.floor(t * info.fps) % info.frames;
      const fw = info.frame_width, fh = info.frame_height, s = c.w / fw;
      ctx.drawImage(sheet, f * fw, 0, fw, fh, c.x - c.w / 2, c.y - 197 * s, c.w, fh * s);
    } else {       // 260x248, base at y ~243
      const s = c.w / 260;
      ctx.drawImage(still, c.x - c.w / 2, c.y - 243 * s, c.w, still.naturalHeight * s);
    }
  }

  // ---- fireworks (READY) --------------------------------------------------------------------
  const sparks = [];
  let nextBurst = 0;
  function burst(color) {
    const x = lerp(W * 0.18, W * 0.82, Math.random());
    const y = lerp(H * 0.12, H * 0.38, Math.random());
    const n = 90;
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + Math.random() * 0.08;
      const v = (i % 2 ? 300 : 210) + Math.random() * 60;   // two rings, like a peony
      const col = i % 6 === 0 ? C.gold : i % 9 === 0 ? '#FFFFFF' : color;
      sparks.push({ x, y, px: x, py: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: 1, col, head: i % 3 === 0 });
    }
    flash = { x, y, life: 1, color };
  }
  let flash = null;
  function drawFireworks(dt, t, color) {
    if (state.screen === 'ready' && t > nextBurst && !RM) {
      burst(color);
      nextBurst = t + 0.75 + Math.random() * 0.5;
    }
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';
    for (const s of sparks) {
      s.px = s.x; s.py = s.y;
      s.vx *= Math.pow(0.18, dt); s.vy = s.vy * Math.pow(0.18, dt) + 90 * dt;
      s.x += s.vx * dt; s.y += s.vy * dt;
      s.life -= dt / 1.7;
      const a = clamp(s.life * 1.3, 0, 1);
      ctx.globalAlpha = a;
      ctx.strokeStyle = s.col; ctx.lineWidth = 3.5;
      ctx.beginPath(); ctx.moveTo(s.px - s.vx * 0.06, s.py - s.vy * 0.06); ctx.lineTo(s.x, s.y); ctx.stroke();
      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath(); ctx.arc(s.x, s.y, 1.8, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
    for (const s of sparks) if (s.head) glow(s.col, s.x, s.y, 16, s.life * 0.7);
    if (flash) {
      glow(flash.color, flash.x, flash.y, 260, flash.life * 0.5);
      flash.life -= dt * 2.2;
      if (flash.life <= 0) flash = null;
    }
    for (let i = sparks.length - 1; i >= 0; i--) if (sparks[i].life <= 0) sparks.splice(i, 1);
    if (RM && state.screen === 'ready') glow(color, W / 2, H * 0.28, 320, 0.35 + 0.1 * Math.sin(t * 1.5));
  }

  // ---- screens: counter + captions -----------------------------------------------------------
  function drawSign(alpha) {
    text('ボバ茶屋', L.cx, L.frontY + 92, { family: SERIF, weight: 700, size: 56, color: C.paper, alpha: alpha * 0.9, spacing: 8 });
    text('BOBA  TEA  HOUSE', L.cx, L.frontY + 136, { size: 20, color: C.gold, alpha: alpha * 0.85, spacing: 6, weight: 500 });
  }

  function drawIdle(t) {
    const { index, env } = idleLit(t);
    const tt = tea(index);
    if (tt.name) {
      const kw = measure(tt.kanji, 92, SERIF, 700), nw = measure(tt.name, 54, SERIF, 600);
      const gap = 34, total = kw + gap + nw;
      const x0 = L.cx - total / 2, y = L.frontY + 112;
      glow(tt.glow, x0 + kw / 2, y - 30, 90, env * 0.45);
      text(tt.kanji, x0 + kw / 2, y, { family: SERIF, weight: 700, size: 92, color: tt.glow, alpha: env });
      text(tt.name, x0 + kw + gap, y - 12, { family: SERIF, weight: 600, size: 54, color: C.paper, alpha: env, align: 'left' });
    }
    const breathe = RM ? 1 : 0.55 + 0.45 * (0.5 + 0.5 * Math.sin(t * (Math.PI * 2 / 4)));
    scrim(L.cx, L.captionY + 6, 860, 150, 0.55);
    text('Come closer to pick your tea', L.cx, L.captionY, { family: SERIF, weight: 600, size: 44, alpha: breathe, shadow: 'rgba(0,0,0,0.6)', shadowBlur: 16 });
    text('近くへどうぞ  ·  tap anywhere', L.cx, L.captionY + 44, { size: 24, color: C.gold, alpha: 0.5 + breathe * 0.5, spacing: 2, shadow: 'rgba(0,0,0,0.95)', shadowBlur: 8 });
  }

  function drawMenu(t) {
    // labels under the lanterns (part of each touch target)
    for (let i = 0; i < 4; i++) {
      const pos = L.lanterns[i];
      const on = selected == null || selected === i;
      text(tea(i).name, pos.x, pos.y + L.lanternBottom + 32, {
        size: 22, weight: selected === i ? 700 : 500, color: selected === i ? tea(i).glow : C.paper,
        alpha: on ? 1 : 0.7, shadow: 'rgba(0,0,0,0.9)', shadowBlur: 6,
      });
    }
    scrim(L.cx, L.captionY + 14, 860, 150, 0.55);
    text('Tap a lantern to choose your tea', L.cx, L.captionY + 6, { family: SERIF, weight: 600, size: 40, shadow: 'rgba(0,0,0,0.6)', shadowBlur: 16 });
    text('お好きな提灯をどうぞ', L.cx, L.captionY + 46, { size: 24, color: C.gold, spacing: 2, shadow: 'rgba(0,0,0,0.95)', shadowBlur: 8 });

    if (selected == null) { drawSign(1); return; }
    const tt = tea(selected);
    const cy = L.frontY + 92;
    const ringX = L.cx - 410;
    // kanji in a ring of the tea's glow colour
    glow(tt.glow, ringX, cy, 110, 0.35);
    ctx.strokeStyle = tt.glow; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.arc(ringX, cy, 60, 0, Math.PI * 2); ctx.stroke();
    text(tt.kanji, ringX, cy + 3, { family: SERIF, weight: 700, size: 70, color: tt.glow, baseline: 'middle' });
    text(tt.name, ringX + 90, cy - 6, { family: SERIF, weight: 700, size: 46, align: 'left' });
    text(tt.blurb, ringX + 92, cy + 38, { size: 25, color: 'rgba(243,233,218,0.8)', align: 'left' });

    // BREW button
    const bw = 300, bh = 124, bx = L.cx + 520 - bw, by = cy - bh / 2;
    const pressable = !brewPending;
    ctx.save();
    ctx.shadowColor = 'rgba(0,0,0,0.5)'; ctx.shadowBlur = 18; ctx.shadowOffsetY = 6;
    const bg = ctx.createLinearGradient(0, by, 0, by + bh);
    bg.addColorStop(0, pressable ? '#D9504A' : '#7d5a57');
    bg.addColorStop(1, pressable ? '#A9302C' : '#5f4644');
    ctx.fillStyle = bg;
    roundRect(bx, by, bw, bh, 22); ctx.fill();
    ctx.restore();
    ctx.strokeStyle = 'rgba(255,220,200,0.35)'; ctx.lineWidth = 2;
    roundRect(bx + 1, by + 1, bw - 2, bh - 2, 21); ctx.stroke();
    if (pressable) glow(C.brew, bx + bw / 2, by + bh / 2, 200, 0.18 + 0.08 * Math.sin(t * 3));
    text(pressable ? '作る  BREW' : 'Sending…', bx + bw / 2, by + bh / 2 + 2, {
      weight: 800, size: pressable ? 46 : 34, baseline: 'middle', color: '#FFF8EE', spacing: pressable ? 3 : 1,
    });
    if (pressable) addHit(bx - 10, by - 10, bw + 20, bh + 20, brew);
  }

  function drawWait(dt, t) {
    drawBrazier(dt, t);
    const y = L.frontY + 70;
    text('Warming the tea', L.cx, y, { family: SERIF, weight: 700, size: 44 });
    text('お茶を温めています', L.cx, y + 38, { size: 22, color: C.gold, spacing: 3 });
    let line;
    if (state.temp_f == null) line = 'Checking temperature…';
    else if (state.minutes_left != null) line = `Ready in about ${state.minutes_left} min`;
    else line = 'Almost ready…';
    const temp = state.temp_f == null ? '' : `${state.temp_f.toFixed(1)} °F`;
    const lw = measure(line, 28), tw = temp ? measure(temp, 20) + 28 : 0;
    const x0 = L.cx - (lw + tw) / 2;
    text(line, x0, y + 86, { size: 28, color: C.paper, alpha: 0.92, align: 'left' });
    if (temp) text(temp, x0 + lw + 28, y + 86, { size: 20, color: 'rgba(243,233,218,0.6)', align: 'left' });
  }

  function makingLabel() {
    if (state.screen === 'ready') return null;
    const name = state.step;
    if (!name || (name === 'Turning' && state.step_index <= 1)) return STARTING_TEXT;
    return STEP_TEXT[name] || [name, ''];
  }

  function drawMaking(dt, t) {
    const tt = tea(state.drink);
    cup.update(dt, t);
    drawCup(t, tt.tea, tt.glow);

    // what's being made (left, above the counter)
    const lx = Math.max(72, L.cx - 570), ly = L.captionY - 6;
    scrim(lx + 150, ly + 18, 420, 130, 0.45);
    const tag = state.screen === 'ready' ? 'Made for you  ·  どうぞ' : 'Now making  ·  作っています';
    text(tag, lx, ly, { size: 20, color: C.gold, align: 'left', spacing: 1, shadow: 'rgba(0,0,0,0.8)', shadowBlur: 8 });
    text(tt.name, lx, ly + 44, { family: SERIF, weight: 700, size: 36, align: 'left', shadow: 'rgba(0,0,0,0.6)' });

    const label = makingLabel();
    if (state.screen === 'ready') {
      text('Your drink is ready!', L.cx, L.frontY + 80, { family: SERIF, weight: 700, size: 54, shadow: rgba(tt.glow, 0.6), shadowBlur: 20 });
      text('お待たせしました', L.cx, L.frontY + 124, { size: 28, color: tt.glow, spacing: 4, weight: 500 });
    } else {
      text(label[0], L.cx, L.frontY + 74, { family: SERIF, weight: 700, size: 42 });
      if (label[1]) text(label[1], L.cx, L.frontY + 110, { size: 22, color: C.gold, spacing: 3 });
    }
    // progress dots
    const done = state.screen === 'ready' ? PROGRESS_DOTS : Math.max(0, Math.min(state.step_index - 1, PROGRESS_DOTS));
    const current = state.screen === 'ready' ? -1 : Math.min(state.step_index - 1, PROGRESS_DOTS - 1);
    const gap = 38, x0 = L.cx - ((PROGRESS_DOTS - 1) * gap) / 2, dy = L.frontY + 152;
    for (let i = 0; i < PROGRESS_DOTS; i++) {
      const x = x0 + i * gap;
      if (i === current) {
        const pulse = RM ? 1 : 0.6 + 0.4 * Math.sin(t * 5);
        glow(tt.glow, x, dy, 26, 0.6 * pulse);
        ctx.fillStyle = tt.glow;
        ctx.beginPath(); ctx.arc(x, dy, 10, 0, Math.PI * 2); ctx.fill();
      } else if (i < done) {
        ctx.fillStyle = rgba(tt.glow, 0.85);
        ctx.beginPath(); ctx.arc(x, dy, 8, 0, Math.PI * 2); ctx.fill();
      } else {
        ctx.strokeStyle = 'rgba(243,233,218,0.4)'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, dy, 7, 0, Math.PI * 2); ctx.stroke();
      }
    }
  }

  function drawError() {
    ctx.fillStyle = 'rgba(6,8,16,0.62)';
    ctx.fillRect(0, 0, W, H);
    const pw = Math.min(820, W - 80), ph = 420, px = L.cx - pw / 2, py = (H - ph) / 2;
    ctx.fillStyle = 'rgba(22,20,30,0.94)';
    roundRect(px, py, pw, ph, 24); ctx.fill();
    ctx.strokeStyle = 'rgba(243,233,218,0.18)'; ctx.lineWidth = 2;
    roundRect(px, py, pw, ph, 24); ctx.stroke();
    text('Machine stopped  ·  停止しました', L.cx, py + 58, { size: 22, color: C.gold, spacing: 2, weight: 500 });
    const lines = wrapLines(state.error || 'Something went wrong', 34, pw - 60, SANS, 700).slice(0, 2);
    lines.forEach((ln, i) => text(ln, L.cx, py + 120 + i * 48, { size: 34, weight: 700 }));
    const instr = wrapLines('Staff: turn the turntable back to the start, then press Reset.', 24, pw - 100);
    instr.forEach((ln, i) => text(ln, L.cx, py + 120 + lines.length * 48 + 18 + i * 32, { size: 24, color: 'rgba(243,233,218,0.8)' }));
    const bw = 360, bh = 100, bx = L.cx - bw / 2, by = py + ph - bh - 36;
    ctx.fillStyle = C.brew;
    roundRect(bx, by, bw, bh, 20); ctx.fill();
    text('Reset  ·  リセット', L.cx, by + bh / 2 + 2, { size: 34, weight: 800, baseline: 'middle', color: '#FFF8EE' });
    addHit(bx - 10, by - 10, bw + 20, bh + 20, resetMachine);
  }

  function drawNotice(t) {
    if (!notice || t > notice.until) { notice = null; return; }
    const a = clamp((notice.until - t) / 0.4, 0, 1);
    const w = measure(notice.text, 24) + 48, x = L.cx - w / 2, y = L.counterTop - 60;
    ctx.globalAlpha = a;
    ctx.fillStyle = 'rgba(12,14,26,0.85)';
    roundRect(x, y, w, 48, 24); ctx.fill();
    ctx.globalAlpha = 1;
    text(notice.text, L.cx, y + 25, { size: 24, baseline: 'middle', alpha: a });
  }

  // ---- frame ------------------------------------------------------------------------------------
  let lastT = performance.now() / 1000;
  let fps = 60;

  function frame(nowMs) {
    const t = nowMs / 1000;
    const dt = clamp(t - lastT, 0, 0.05);
    lastT = t;
    fps = lerp(fps, dt > 0 ? 1 / dt : 60, 0.05);
    if (!backdrop) { backdrop = buildBackdrop(); initEmbers(); }
    hits = [];
    const s = state.screen;
    if (brewPending && t - brewPendingAt > 8) brewPending = false;   // never stuck disabled

    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(backdrop, 0, 0);
    ctx.setTransform(dpr * unit, 0, 0, dpr * unit, 0, 0);

    // twinkling stars (a few, cheap)
    if (!RM && s !== 'error') {
      for (let i = 0; i < 6; i++) {
        const x = ((i * 977) % 1000) / 1000 * W, y = 30 + ((i * 431) % 1000) / 1000 * 160;
        glow('#F3E9DA', x, y, 8, 0.35 + 0.35 * Math.sin(t * (1.3 + i * 0.4) + i));
      }
    }

    const tt = tea(state.drink);
    if (s === 'ready' || sparks.length) drawFireworks(dt, t, tt.glow);

    // lanterns
    swayAmp = lerp(swayAmp, s === 'error' ? 0 : 1, 1 - Math.exp(-dt * 2));
    const targets = lanternTargets(t);
    for (let i = 0; i < 4; i++) {
      const ls = lanternState[i];
      const rate = s === 'sleep' ? 12 : 5;
      ls.glow = lerp(ls.glow, targets[i], 1 - Math.exp(-dt * rate));
      const box = drawLantern(i, t);
      if (s === 'menu') addHit(box.x, box.y, box.w, box.h, () => selectLantern(i, t));
    }

    drawEmbers(dt, t, s === 'sleep' || s === 'menu' ? 1 : s === 'wait' ? 0.6 : s === 'making' ? 0.35 : 0);

    if (s === 'sleep' || s === 'menu' || s === 'wait') drawCat(t);
    if (s === 'sleep') drawIdle(t);
    else if (s === 'menu') drawMenu(t);
    else if (s === 'wait') drawWait(dt, t);
    else if (s === 'making' || s === 'ready') drawMaking(dt, t);
    else if (s === 'error') drawError();
    drawNotice(t);

    if (DEBUG) {
      text(`${s}  ${Math.round(fps)} fps`, 60, H - 14, { size: 14, align: 'left', color: 'rgba(243,233,218,0.6)' });
    }
    requestAnimationFrame(frame);
  }

  // ---- input --------------------------------------------------------------------------------------
  function toStage(e) {
    const r = canvas.getBoundingClientRect();
    return { x: (e.clientX - r.left) / unit, y: (e.clientY - r.top) / unit };
  }
  function selectLantern(i, t) {
    if (selected !== i) {
      selected = i;
      lanternState[i].kick = RM ? 0 : 0.12;
      lanternState[i].kickT = t;
    }
  }
  canvas.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    goFullscreen();
    const p = toStage(e);
    const now = performance.now();
    if (now - lastTouchPost > 2000 || state.screen === 'sleep') {   // tap-to-wake / keep awake
      lastTouchPost = now;
      post('/touch');
    }
    for (let i = hits.length - 1; i >= 0; i--) {
      const h = hits[i];
      if (p.x >= h.x && p.x <= h.x + h.w && p.y >= h.y && p.y <= h.y + h.h) { h.fn(); return; }
    }
  });
  document.addEventListener('contextmenu', (e) => e.preventDefault());
  document.addEventListener('gesturestart', (e) => e.preventDefault());

  let triedFullscreen = false;
  function goFullscreen() {
    if (triedFullscreen || DEBUG) return;
    triedFullscreen = true;
    const el = document.documentElement;
    if (!document.fullscreenElement && el.requestFullscreen) el.requestFullscreen({ navigationUI: 'hide' }).catch(() => {});
  }

  async function post(path, body) {
    try {
      const r = await fetch(path, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
      });
      return await r.json();
    } catch (err) {
      return null;
    }
  }

  async function brew() {
    if (selected == null || brewPending) return;
    brewPending = true;
    brewPendingAt = performance.now() / 1000;
    const r = await post('/order', { index: selected });
    if (!r || !r.accepted) {
      brewPending = false;
      notice = { text: 'Couldn’t start that drink. Please try again.', until: performance.now() / 1000 + 3 };
    }
    // accepted: stays disabled until the Pi switches to the making screen
  }

  function resetMachine() { post('/reset'); }

  // ---- state from the Pi --------------------------------------------------------------------------
  function enterScreen(next, prev) {
    const t = performance.now() / 1000;
    screenSince = t;
    if (prev === 'menu' || next === 'menu') { selected = null; brewPending = false; }
    if (next === 'making' && prev !== 'making') { cup.reset(); steam.length = 0; }
    if (next === 'ready') { cup.complete(); nextBurst = t; }
    if (next === 'wait') steam.length = 0;
  }

  function apply(msg) {
    const prev = state.screen;
    state = msg.state;
    if (msg.event === 'snapshot') {
      // a (re)connected tablet catches up: rebuild the cup from the steps so far
      if (state.screen !== prev) enterScreen(state.screen, prev);
      if (state.screen === 'making' || state.screen === 'ready') {
        cup.reset();
        for (const name of state.steps) cup.onStep(name, 0, true);
        if (state.screen === 'ready') { cup.complete(); cup.snap(); }
      }
    } else {
      if (state.screen !== prev) enterScreen(state.screen, prev);
      if (msg.event === 'step_started') cup.onStep(msg.args.name, performance.now() / 1000, false);
    }
    if (DEBUG) showDebug();
  }

  const badge = document.getElementById('badge');
  let badgeTimer = null;
  let source = null;
  function connect() {
    source = new EventSource('/events');
    source.onopen = () => { clearTimeout(badgeTimer); badgeTimer = null; badge.hidden = true; };
    source.onmessage = (e) => { try { apply(JSON.parse(e.data)); } catch (err) { /* ignore bad message */ } };
    source.onerror = () => {
      if (!badgeTimer) badgeTimer = setTimeout(() => { badge.hidden = false; }, 1200);
      if (source.readyState === EventSource.CLOSED) {   // browser gave up: retry ourselves
        source.close();
        setTimeout(connect, 2500);
      }
    };
  }

  async function loadMenu() {
    try {
      const r = await fetch('/menu.json', { cache: 'no-store' });
      menu = await r.json();
    } catch (err) {
      setTimeout(loadMenu, 2000);
    }
  }
  // Optional art: everything loads first, then switches on at once (the code-drawn scene
  // shows meanwhile). A file that's missing or fails to load just keeps its code fallback.
  async function loadAssets() {
    let names = [];
    try {
      names = await (await fetch('/assets.json', { cache: 'no-store' })).json();
    } catch (err) { return; }
    const loaded = {};
    await Promise.all(names.map(async (n) => {
      try {
        if (n.endsWith('.json')) {
          loaded[n] = await (await fetch(`/static/assets/${n}`)).json();
          return;
        }
        const img = new Image();
        img.src = `/static/assets/${n}`;
        await img.decode();
        loaded[n] = img;
      } catch (err) { /* keep the fallback */ }
    }));
    // a sheet needs both its image and its frame info
    for (const s of ['brazier_sheet', 'cat_sheet']) {
      if (!loaded[`${s}.png`] || !loaded[`${s}.json`]) { delete loaded[`${s}.png`]; delete loaded[`${s}.json`]; }
    }
    if (loaded['lantern.png']) loaded.lanternDim = tinted(loaded['lantern.png'], 'rgba(14,6,18,0.8)');
    Object.assign(assets, loaded);
    layout();
    backdrop = null;
  }

  function tinted(img, color) {   // darkened copy for unlit lanterns
    const c = document.createElement('canvas');
    c.width = img.naturalWidth; c.height = img.naturalHeight;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    g.globalCompositeOperation = 'source-atop';
    g.fillStyle = color;
    g.fillRect(0, 0, c.width, c.height);
    return c;
  }

  // ---- debug overlay (?debug=1) ----------------------------------------------------------------------
  const dbg = document.getElementById('debug');
  function showDebug() {
    const s = state;
    document.getElementById('dbg-state').textContent =
      `screen   ${s.screen}\nawake    ${s.awake} (sensor ${s.sensor_awake})\n` +
      `temp     ${s.temp_f == null ? '—' : s.temp_f + ' °F'} ${s.band || ''}  ${s.minutes_left == null ? '' : s.minutes_left + ' min'}\n` +
      `busy     ${s.busy}  ready ${s.ready}\nstep     ${s.step || '—'} (${s.step_index})\n` +
      `drink    ${s.drink == null ? '—' : tea(s.drink).name}\nerror    ${s.error || '—'}\nsim      ${s.sim}`;
  }
  if (DEBUG) {
    dbg.hidden = false;
    dbg.querySelectorAll('button[data-close]').forEach((b) => {
      b.addEventListener('click', () => post('/sim/presence', { close: b.dataset.close === 'true' }));
    });
    document.getElementById('dbg-touch').addEventListener('click', () => post('/touch'));
  }

  // keep the screen on where the browser allows it (needs HTTPS on most browsers; harmless otherwise)
  async function wakeLock() {
    try { if (navigator.wakeLock) await navigator.wakeLock.request('screen'); } catch (err) { /* not allowed */ }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) wakeLock(); });

  // ---- start --------------------------------------------------------------------------------------
  window.addEventListener('resize', resize);
  resize();
  loadMenu();
  loadAssets();
  connect();
  wakeLock();
  requestAnimationFrame(frame);
  window.__boba = { get state() { return state; }, get selected() { return selected; }, L };   // for tests
})();
