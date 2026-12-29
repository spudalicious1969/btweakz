// ==UserScript==
// @name         Btweakz: Spotify
// @namespace    btweakz
// @version      2026.1215.000000
// @description  Wear this computer's Btweakz theme on the Spotify web player (open.spotify.com).
// @match        https://open.spotify.com/*
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        GM_getValue
// @grant        GM_setValue
// ==/UserScript==

// Spotify's stylesheets live on another host (open.spotifycdn.com), so the page
// can't read them in place. The CDN allows any origin to fetch them, though, so
// this fetches each one, lets the browser parse it, and translates EVERY colour
// in it, then puts the translation directly after the original <link>:
//
//   - Encore's ~20 colour tokens (--background-base, --text-subdued, …),
//     re-declared on ~16 nested "sets" per theme: they're plain declarations,
//     so they're translated like everything else;
//   - the ~900 colours Spotify typed in directly on scrambled class names
//     (its greens, its #121212/#282828 greys): matched by VALUE, never by
//     class, so a Spotify deploy that reshuffles class names changes nothing.
//
// Sitting right after its source, each translated rule has the same selector
// and comes later, so it wins exactly where the original would have. No
// !important (except where Spotify used one), so specificity behaves.
//
// The maths is Reddit's (OKLab): greys go through the palette's ramp by where
// they sit between Spotify's black frame and its white text; Spotify green
// becomes the theme's accent; other vivid colours snap to the nearest hue slot;
// dark tints keep the ramp's lightness and borrow the slot's hue. Alpha is kept.
//
// Cover art is left alone: the art is the point. The colours Spotify pulls
// FROM it (written inline by script) wear the theme: see "inline colours".

(function () {
  'use strict';

  const REV = 2;                     // bump when the translation changes: drops the cache
  const MARK = 'data-btweakz';       // on our <style>s
  const KEEP_DAYS = 21;              // forget translations of sheets not seen in this long

  if (typeof BTWEAKZ_PALETTE === 'undefined') return; // palette.js didn't load: leave Spotify be
  const P = BTWEAKZ_PALETTE, C = P.colors;

  // ---- colour maths (OKLab) ----------------------------------------------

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
  const angle = (x, y) => Math.abs(Math.atan2(Math.sin(x - y), Math.cos(x - y)));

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

  const lab = h => toLab(parseHex(h).rgb);

  // ---- the translation ---------------------------------------------------

  // Spotify's dark greys, each pinned to a step of ours. Between two pins a
  // colour lands between the two steps, so hover and press shades stay apart.
  //   #000 the app frame · #121212 a panel · #2a2a2a a raised highlight ·
  //   #7c7c7c dim/disabled · #b3b3b3 subdued text · #fff body text
  const PINS = [
    ['#000000', lab(C.base00)],
    ['#121212', mix(lab(C.base00), lab(C.base01), 0.5)],
    ['#2a2a2a', lab(C.base01)],
    ['#7c7c7c', lab(C.base03)],
    ['#b3b3b3', lab(C.base04)],
    ['#ffffff', lab(C.base05)],
  ].map(([src, to]) => [lab(src)[0], to]);

  function ramp(L) {
    if (L <= PINS[0][0]) return PINS[0][1];
    for (let i = 1; i < PINS.length; i++) {
      if (L <= PINS[i][0]) return mix(PINS[i - 1][1], PINS[i][1], (L - PINS[i - 1][0]) / (PINS[i][0] - PINS[i - 1][0]));
    }
    return PINS[PINS.length - 1][1];
  }

  const ACCENT = lab(P.accent);
  const GREEN = lab('#1ed760');
  const SPOTIFY_GREEN = hue(GREEN);
  // Spotify's greens are a shade scale around #1ed760 (hover lighter, pressed
  // darker, light-green text on a darker-green card). Keep the scale: #1ed760
  // lands exactly on the accent, anything lighter or darker lands that much
  // lighter or darker in the accent's hue. Flattening them all to one accent
  // put the Miniplayer card's text on its own colour (2026-12-15).
  function greenShade(l) {
    const k = Math.min(1, chroma(l) / chroma(GREEN));
    const L = Math.min(0.98, Math.max(0.02, l[0] + ACCENT[0] - GREEN[0]));
    return [L, ACCENT[1] * k, ACCENT[2] * k];
  }
  // Hue slots worth snapping to: a slot that's nearly grey has no hue to speak of.
  const SLOTS = ['base08', 'base09', 'base0A', 'base0C', 'base0D', 'base0E']
    .map(k => lab(C[k])).filter(s => chroma(s) >= 0.03);

  function slotFor(l) {
    const h = hue(l);
    if (angle(h, SPOTIFY_GREEN) < 0.5) return ACCENT;  // ±~30°: Spotify's brand greens
    let best = ACCENT, bestD = Infinity;
    for (const s of SLOTS) { const d = angle(h, hue(s)); if (d < bestD) [best, bestD] = [s, d]; }
    return best;
  }

  const memo = new Map();
  function colour({ rgb, a }) {
    const key = rgb.join(',');
    let out = memo.get(key);
    if (!out) {
      const l = toLab(rgb), c = chroma(l);
      if (c < 0.035) out = fromLab(ramp(l[0]));
      else if (angle(hue(l), SPOTIFY_GREEN) < 0.5) out = fromLab(greenShade(l));
      else {
        const slot = slotFor(l);
        if (c >= 0.09 && l[0] > 0.45 && l[0] < 0.95) out = fromLab(slot);
        else {           // a tint: the ramp's lightness, the slot's hue, no louder than either
          const base = ramp(l[0]);
          const k = Math.min(c, chroma(slot)) / (chroma(slot) || 1);
          out = fromLab([base[0], slot[1] * k, slot[2] * k]);
        }
      }
      memo.set(key, out);
    }
    return fmt(out, a);
  }

  const HEX = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b/gi;
  const RGB = /rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)(?:[\s,/]+([\d.]+%?))?\s*\)/gi;
  const HAS = /#[0-9a-f]{3,8}\b|rgba?\(\s*\d/i;

  function rewrite(value) {
    return value
      .replace(HEX, m => colour(parseHex(m)))
      .replace(RGB, (_, r, g, b, a) => colour({
        rgb: [+r, +g, +b],
        a: a === undefined ? 1 : a.endsWith('%') ? parseFloat(a) / 100 : +a,
      }));
  }

  // ---- a stylesheet, translated -------------------------------------------

  function decls(style) {
    const out = [];
    for (let i = 0; i < style.length; i++) {
      const p = style[i], v = style.getPropertyValue(p);
      if (!HAS.test(v) || v.includes('url(')) continue;
      out.push(`${p}:${rewrite(v)}${style.getPropertyPriority(p) ? ' !important' : ''}`);
    }
    return out.join(';');
  }

  // Keeps only what carries colour, with its wrappers (@media, @layer, nesting)
  // so it applies exactly where the original did.
  function walk(rules) {
    let out = '';
    for (const r of rules) {
      if (r instanceof CSSKeyframesRule) {
        // A same-named @keyframes later replaces the whole animation, so the
        // translation carries every frame, colour or not.
        if (HAS.test(r.cssText)) out += rewrite(r.cssText);
      } else if (r.style && r.selectorText !== undefined) {           // a style rule
        const d = decls(r.style), inner = r.cssRules ? walk(r.cssRules) : '';
        if (d || inner) out += `${r.selectorText}{${d}${d && inner ? ';' : ''}${inner}}`;
      } else if (r.style) {                                           // nested bare declarations
        const d = decls(r.style); if (d) out += d + ';';
      } else if (r.cssRules) {                                        // @media, @supports, @layer, @container
        const inner = walk(r.cssRules);
        if (inner) out += r.cssText.slice(0, r.cssText.indexOf('{')) + `{${inner}}`;
      }
    }
    return out;
  }

  function translate(text) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(text.replace(/@import[^;]+;/g, ''));
    return walk(sheet.cssRules);
  }

  // ---- the cache: one translation per stylesheet, per theme ---------------

  const now = Date.now();
  let cache = GM_getValue('sheets', null);
  if (!cache || cache.slug !== P.slug || cache.rev !== REV) cache = { slug: P.slug, rev: REV, map: {} };
  let saveSoon = 0;
  function save() {
    clearTimeout(saveSoon);
    saveSoon = setTimeout(() => {
      for (const [h, e] of Object.entries(cache.map)) if (now - e.seen > KEEP_DAYS * 864e5) delete cache.map[h];
      GM_setValue('sheets', cache);
    }, 1000);
  }

  // ---- placing translations after their sources ---------------------------

  const ours = href => `style[${MARK}="${CSS.escape(href)}"]`;

  function place(link, css) {
    const href = link.href;
    let el = link.nextElementSibling;
    if (!(el && el.matches && el.matches(ours(href)))) {
      el = document.createElement('style');
      el.setAttribute(MARK, href);
      link.after(el);
    }
    if (el.textContent !== css) el.textContent = css;
  }

  const pending = new Set();
  function handle(link) {
    const href = link.href;
    if (!/^https:\/\/[^/]*spotifycdn\.com\/.*\.css(\?|$)/.test(href || '')) return;  // Spotify's own CDN only
    const hit = cache.map[href];
    if (hit) {                                   // instant: no flash of Spotify grey
      place(link, hit.css);
      if (hit.seen < now - 864e5) { hit.seen = now; save(); }
      return;
    }
    if (pending.has(href)) return;
    pending.add(href);
    fetch(href).then(r => (r.ok ? r.text() : Promise.reject(r.status))).then(text => {
      const css = `/* btweakz → Spotify: ${P.name} */\n` + translate(text);
      cache.map[href] = { css, seen: now };
      save();
      for (const l of document.querySelectorAll('link[rel~="stylesheet"]')) if (l.href === href) place(l, css);
      frame();
    }).catch(e => console.warn('btweakz: could not translate', href, e))
      .finally(() => pending.delete(href));
  }

  function scan() {
    for (const l of document.querySelectorAll('link[rel~="stylesheet"]')) handle(l);
  }

  function extras() {
    if (document.getElementById('btweakz-spotify')) return;
    const el = document.createElement('style');
    el.id = 'btweakz-spotify';
    el.textContent = `::selection{background:${P.accent};color:${C.base00}}html,body{background:${C.base00}}`;
    (document.head || document.documentElement).appendChild(el);
  }

  // ---- inline colours ------------------------------------------------------
  // Spotify writes some colour from script into style="…", where no stylesheet
  // reaches: promo cards ("Try the Miniplayer") and the colours it pulls from
  // the cover art (the wash atop a page, the lyrics box). Brent's call,
  // 2026-12-15: the art stays the art, but those copies of it wear the theme.
  //   - backgrounds (any property naming background/bg, custom ones too) become
  //     theme SURFACES: the ramp at their own lightness, capped at base01, so a
  //     wash or a lyrics box is a raised panel, never a loud slab;
  //   - everything else (lyric text sets its colours inline too) is translated
  //     like a stylesheet colour, so white text stays light. Capping text as
  //     well would have put teal words on a teal box.

  const SURFACE_MAX = PINS[2][0];   // Spotify's #2a2a2a, pinned to base01
  const written = new WeakMap();
  function inlineColour(rgb, a, surface) {
    const l = toLab(rgb);
    if (!surface || angle(hue(l), SPOTIFY_GREEN) < 0.5 && chroma(l) >= 0.05) return colour({ rgb, a });
    return fmt(fromLab(ramp(Math.min(l[0], SURFACE_MAX))), a);
  }
  function fixInline(el) {
    const before = el.getAttribute('style');
    if (!before || written.get(el) === before || !HAS.test(before)) return;
    const st = el.style;
    for (let i = 0; i < st.length; i++) {
      const p = st[i], v = st.getPropertyValue(p);
      if (!HAS.test(v) || v.includes('url(')) continue;
      const surface = /background|bg/i.test(p);
      const nv = v
        .replace(HEX, m => { const c = parseHex(m); return inlineColour(c.rgb, c.a, surface); })
        .replace(RGB, (_, r, g, b, a) => inlineColour([+r, +g, +b],
          a === undefined ? 1 : a.endsWith('%') ? parseFloat(a) / 100 : +a, surface));
      if (nv !== v) st.setProperty(p, nv, st.getPropertyPriority(p));
    }
    written.set(el, el.getAttribute('style'));
  }

  // ---- the title bar ---------------------------------------------------------
  // An installed Spotify app window takes its title bar from <meta theme-color>,
  // which Spotify doesn't set. Give it the colour the page REALLY paints along its
  // top edge (read off the screen, not assumed), so bar and page are one surface.

  let frameSoon = 0;
  function frame() {
    clearTimeout(frameSoon);
    frameSoon = setTimeout(() => {
      let el = document.elementFromPoint(innerWidth - 20, 2), bg = '';
      while (el) {
        bg = getComputedStyle(el).backgroundColor;
        if (bg && !/^rgba\(.*,\s*0\)$|transparent/.test(bg)) break;
        el = el.parentElement; bg = '';
      }
      if (!bg) bg = C.base00;
      // rasterise one pixel: whatever syntax the browser reported, a canvas must resolve it
      const cv = document.createElement('canvas'); cv.width = cv.height = 1;
      const ctx = cv.getContext('2d'); ctx.fillStyle = bg; ctx.fillRect(0, 0, 1, 1);
      const hex = fmt([...ctx.getImageData(0, 0, 1, 1).data.slice(0, 3)], 1);
      let meta = document.querySelector('meta[name="theme-color"]');
      if (!meta) { meta = document.createElement('meta'); meta.name = 'theme-color'; document.head.appendChild(meta); }
      if (meta.content !== hex) meta.content = hex;
    }, 250);
  }

  function start() {
    scan();
    new MutationObserver(muts => {
      for (const m of muts) {
        if (m.type === 'attributes') { fixInline(m.target); continue; }
        for (const n of m.addedNodes) {
          if (n.nodeName === 'LINK') handle(n);
          else if (n.nodeName === 'HEAD') { scan(); extras(); }
          if (n.nodeType === 1) {
            if (n.hasAttribute('style')) fixInline(n);
            for (const e of n.querySelectorAll('[style]')) fixInline(e);
          }
        }
      }
    }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['style'] });
  }
  addEventListener('load', frame);
  addEventListener('resize', frame);
  setTimeout(frame, 3000);   // after Spotify's late sheets have landed
  if (document.documentElement) start();
  else new MutationObserver((_, obs) => {
    if (document.documentElement) { obs.disconnect(); start(); }
  }).observe(document, { childList: true });
  document.addEventListener('DOMContentLoaded', () => { scan(); extras(); });
  // Firefox can start a script after the page has loaded; that doesn't come then.
  if (document.readyState !== 'loading') { scan(); extras(); }
})();
