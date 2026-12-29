// ==UserScript==
// @name         Btweakz: Reddit
// @namespace    btweakz
// @version      0
// @description  Wear this computer's Btweakz theme on www.reddit.com.
// @match        https://www.reddit.com/*
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        GM_getValue
// @grant        GM_setValue
// ==/UserScript==

// Reddit paints itself from ~390 `--color-*` custom properties. Rather than
// hand-map them (and break the day Reddit renames one), this reads Reddit's
// OWN values on every page and translates each into the palette:
//
//   - greys go through the palette's ramp by how far they sit between
//     Reddit's background and its strongest text, so a hover shade between
//     two greys lands between two of ours;
//   - vivid colours snap to the hue slot nearest in hue (blue → the accent);
//   - dark or pale tints keep the ramp's lightness and borrow the slot's hue,
//     so a dark red "danger" panel stays a dark panel, not a red slab.
//
// Alpha is always kept: Reddit's borders are white at 20%, and that survives
// as our foreground at 20% — structure from the fg, never base02.
//
// The palette comes from palette.js (the @require above), which every
// `btweakz apply` rewrites on this computer, so a theme change shows on the
// next page load. Btweakz writes this script per user, filling in that path.
// (In Firefox, and from the gallery, the palette is in the script instead.)

(function () {
  'use strict';

  const STYLE_ID = 'btweakz-reddit';
  // Reddit re-declares its whole colour set on nested theme wrappers
  // (`.theme-rpl` partway down the page, as of 2026-10), so match any
  // `theme-` class rather than a list that goes stale. Logged in, a further
  // stylesheet re-declares it on plain containers too (`.grid-container.grid`,
  // the post's credit bar) — those selectors are read off the page, below.
  const SELECTOR = ':root, [class*="theme-"]';

  // ---- colour maths (OKLab: perceptual, so "between" means between) -------

  const lin = c => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const gam = c => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

  function toLab([r, g, b]) {
    [r, g, b] = [r, g, b].map(v => lin(v / 255));
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    return [
      0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
      1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
      0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    ];
  }

  function fromLab([L, A, B]) {
    const l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3;
    const m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3;
    const s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
    return [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ].map(v => Math.round(Math.min(1, Math.max(0, gam(v))) * 255));
  }

  const chroma = ([, a, b]) => Math.hypot(a, b);
  const hue = ([, a, b]) => Math.atan2(b, a);
  const mix = (p, q, t) => p.map((v, i) => v + (q[i] - v) * t);

  function parseHex(h) {
    h = h.replace('#', '');
    if (h.length === 3 || h.length === 4) h = [...h].map(c => c + c).join('');
    const n = [0, 2, 4, 6].map(i => parseInt(h.slice(i, i + 2), 16));
    return { rgb: n.slice(0, 3), a: h.length === 8 ? n[3] / 255 : 1 };
  }

  function fmt(rgb, a) {
    const hex = '#' + rgb.map(v => v.toString(16).padStart(2, '0')).join('');
    return a >= 1 ? hex : hex + Math.round(a * 255).toString(16).padStart(2, '0');
  }

  // ---- the translation ---------------------------------------------------

  // Where each ramp step sits between Reddit's background (0) and its
  // strongest text (1), measured off Reddit's own dark theme: #181C1F is its
  // raised surface, #333D42 its button grey, #8BA2AD weak text, #B7CAD4 body.
  const RAMP_AT = [0, 0.075, 0.275, 0.575, 0.7, 0.84, 1];

  function translator(theme, source) {
    const ramp = ['bg', 'surface', 'line', 'dim', 'mid', 'fg', 'soft'].map(k => toLab(parseHex(theme[k]).rgb));
    // base08..base0E; base0F (brown/"deprecated") isn't a hue anyone means.
    const slots = theme.hues.slice(0, 7).map(h => toLab(parseHex(h).rgb));
    slots[5] = toLab(parseHex(theme.accent).rgb); // blue is Reddit's "interactive"
    const slotHue = slots.map(hue);

    const bgL = toLab(parseHex(source.bg).rgb)[0];
    const fgL = toLab(parseHex(source.fg).rgb)[0];

    function rampAt(t) {
      t = Math.min(1, Math.max(0, t));
      for (let i = 1; i < RAMP_AT.length; i++) {
        if (t <= RAMP_AT[i]) {
          return mix(ramp[i - 1], ramp[i], (t - RAMP_AT[i - 1]) / (RAMP_AT[i] - RAMP_AT[i - 1]));
        }
      }
      return ramp[ramp.length - 1];
    }

    function nearestSlot(lab) {
      const h = hue(lab);
      let best = 0, bestD = Infinity;
      slotHue.forEach((sh, i) => {
        const d = Math.abs(Math.atan2(Math.sin(h - sh), Math.cos(h - sh)));
        if (d < bestD) [best, bestD] = [i, d];
      });
      return slots[best];
    }

    return function colour({ rgb, a }) {
      const lab = toLab(rgb);
      const t = (lab[0] - bgL) / (fgL - bgL);
      const c = chroma(lab);
      if (c < 0.035) return fmt(fromLab(rampAt(t)), a);
      const slot = nearestSlot(lab);
      if (c >= 0.09 && lab[0] > 0.45 && lab[0] < 0.92) return fmt(fromLab(slot), a);
      // A tint: the ramp's lightness, the slot's hue, no louder than either.
      const base = rampAt(t);
      const k = Math.min(c, chroma(slot)) / (chroma(slot) || 1);
      return fmt(fromLab([base[0], slot[1] * k, slot[2] * k]), a);
    };
  }

  const HEX = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b/gi;
  const RGB = /rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)(?:[\s,/]+([\d.]+%?))?\s*\)/gi;

  function rewrite(value, colour) {
    return value
      .replace(HEX, m => colour(parseHex(m)))
      .replace(RGB, (_, r, g, b, a) => colour({
        rgb: [+r, +g, +b],
        a: a === undefined ? 1 : a.endsWith('%') ? parseFloat(a) / 100 : +a,
      }));
  }

  // ---- reading Reddit and writing the override ---------------------------

  function styleEl() {
    let el = document.getElementById(STYLE_ID);
    if (!el) {
      el = document.createElement('style');
      el.id = STYLE_ID;
      (document.head || document.documentElement).appendChild(el);
    }
    return el;
  }

  // Reddit's values, read with our override switched off for the instant it
  // takes — synchronous, so nothing paints in between.
  function redditVars() {
    const el = document.getElementById(STYLE_ID);
    if (el) el.disabled = true;
    const cs = getComputedStyle(document.documentElement);
    const vars = {};
    for (const name of cs) {
      if (name.startsWith('--color')) vars[name] = cs.getPropertyValue(name).trim();
    }
    if (el) el.disabled = false;
    return vars;
  }

  // Every selector on the page that declares a `--color-*` of its own, so the
  // override lands wherever Reddit's does. Cross-origin sheets can't be read;
  // Reddit's main one is, but it only scopes by `theme-` classes, which
  // SELECTOR already covers.
  function redditSelectors() {
    const found = new Set();
    const walk = rules => {
      for (const r of rules) {
        if (r.selectorText && r.style && [...r.style].some(n => n.startsWith('--color')) && !r.selectorText.includes('&')) {
          found.add(r.selectorText);
        }
        if (r.cssRules) walk(r.cssRules);
      }
    };
    for (const sheet of document.styleSheets) {
      if (sheet.ownerNode && sheet.ownerNode.id === STYLE_ID) continue;
      try { walk(sheet.cssRules); } catch { /* cross-origin */ }
    }
    return [SELECTOR, ...found].join(',\n');
  }

  function build(theme) {
    const vars = redditVars();
    const bg = vars['--color-neutral-background'];
    const fg = vars['--color-neutral-content-strong'];
    if (!bg || !fg || !bg.startsWith('#') || !fg.startsWith('#')) return null; // not loaded yet
    const colour = translator(theme, { bg, fg });
    const lines = Object.entries(vars).map(([k, v]) => `  ${k}: ${rewrite(v, colour)} !important;`);
    return `/* btweakz → Reddit: ${theme.name} */\n${redditSelectors()} {\n${lines.join('\n')}\n}\n` +
      `html, body { background: ${theme.bg} !important; }\n` +
      `::selection { background: ${theme.accent}; color: ${theme.bg}; }\n`;
  }

  if (typeof BTWEAKZ_PALETTE === 'undefined') return; // palette.js didn't load: leave Reddit be
  const P = BTWEAKZ_PALETTE, C = P.colors;
  const theme = {
    slug: P.slug, name: P.name, accent: P.accent,
    bg: C.base00, surface: C.base01, line: C.base02, dim: C.base03,
    mid: C.base04, fg: C.base05, soft: C.base06,
    hues: ['base08', 'base09', 'base0A', 'base0B', 'base0C', 'base0D', 'base0E', 'base0F'].map(k => C[k]),
  };

  function paint() {
    const css = build(theme);
    if (!css) return;
    const el = styleEl();
    if (el.textContent !== css) el.textContent = css;
    GM_setValue('css', { slug: theme.slug, css });
  }

  // At document-start <html> may not exist yet; start the moment it does.
  function start() {
    // Paint last visit's result at once, so there is no flash of Reddit grey
    // (only if it was made for the theme this computer is wearing now).
    const cached = GM_getValue('css', null);
    if (cached && cached.slug === theme.slug) styleEl().textContent = cached.css;
    // Reddit swaps `theme-dark`/`theme-light` on <html> when its own toggle is used.
    new MutationObserver(paint).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    // Stylesheets that arrive after load can bring new selectors; repaint once
    // they've had a moment to land.
    let soon = 0;
    new MutationObserver(muts => {
      if (!muts.some(m => [...m.addedNodes].some(n => n.nodeName === 'STYLE' || n.nodeName === 'LINK'))) return;
      clearTimeout(soon);
      soon = setTimeout(paint, 300);
    }).observe(document.documentElement, { childList: true, subtree: true });
  }
  if (document.documentElement) start();
  else new MutationObserver((_, obs) => {
    if (document.documentElement) { obs.disconnect(); start(); }
  }).observe(document, { childList: true });

  document.addEventListener('DOMContentLoaded', paint);
  window.addEventListener('load', paint);
  // Firefox can start a script after the page has loaded; neither of those comes then.
  if (document.readyState !== 'loading') paint();
})();
