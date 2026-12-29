// ==UserScript==
// @name         Btweakz: Google Meet
// @namespace    btweakz
// @version      0
// @description  Wear this computer's Btweakz theme on Google Meet, title bar included.
// @match        https://meet.google.com/*
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        GM_addStyle
// ==/UserScript==

// Meet draws itself from Material's colour variables (--gm3-sys-color-*), set in full twice: light on
// <body>, dark on the in-call screen, plus a few partial sets. The class names are scrambled and
// change, so this reads Meet's own stylesheets, finds every rule that sets one of those variables to
// a plain colour, and sets the same variable on the same selector from the theme.
//
// Some of Meet's light pages also have greys written straight in, and dark grey on a dark theme can't be
// read. Under a dark theme those are swapped too, everywhere but the in-call screen (`greys` below).
//
// Colours only, on purpose; this runs during people's calls:
// - the error colours (hang up, muted) are never touched, so red stays red;
// - video tiles get Meet's own dark colours back;
// - under a light theme the in-call screen stays Meet's dark, as it has white text written in.

(function () {
  'use strict';
  if (typeof BTWEAKZ_PALETTE === 'undefined') return; // palette.js didn't load: leave Meet be
  const C = BTWEAKZ_PALETTE.colors, LIGHT = BTWEAKZ_PALETTE.mode === 'light';

  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const mix = (a, b, t) => { const x = rgb(a), y = rgb(b);
    return '#' + x.map((c, i) => Math.round(c + (y[i] - c) * t).toString(16).padStart(2, '0')).join(''); };
  const lum = h => { const [r, g, b] = rgb(h).map(c => (c /= 255) <= .03928 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4);
    return .2126 * r + .7152 * g + .0722 * b; };
  const contrast = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  // the colour, moved toward black or white only as far as it takes to read on `bg`
  const reads = (c, bg, want = 4.5) => {
    const end = contrast('#ffffff', bg) > contrast('#000000', bg) ? '#ffffff' : '#000000';
    for (let t = 0; t < 1; t += .05) if (contrast(mix(c, end, t), bg) >= want) return mix(c, end, t);
    return end;
  };

  const bg = C.base00, high = C.base02, top = mix(C.base02, C.base03, .4);
  const fg = reads(C.base05, top), soft = reads(C.base04, high);
  const V = {
    'background': bg, 'surface': bg, 'surface-dim': bg, 'surface-container-lowest': bg,
    'surface-container-low': C.base01, 'surface-container': C.base01, 'surface-container-high': high,
    'surface-container-highest': top, 'surface-bright': top, 'surface-variant': top,
    'on-background': fg, 'on-surface': fg, 'on-surface-variant': soft,
    'outline': reads(C.base04, bg, 3), 'outline-variant': C.base03,
    'inverse-surface': fg, 'inverse-on-surface': reads(bg, fg),
  };
  for (const [name, hue] of [['primary', BTWEAKZ_PALETTE.accent], ['secondary', BTWEAKZ_PALETTE.accent], ['tertiary', C.base0B]]) {
    const c = reads(hue, high), box = mix(bg, hue, name === 'secondary' ? .22 : .3);
    V[name] = c; V['on-' + name] = reads(bg, c);
    V[name + '-container'] = box; V['on-' + name + '-container'] = reads(fg, box);
  }
  V['surface-tint'] = V.primary; V['inverse-primary'] = reads(V.primary, fg);

  const PRE = '--gm3-sys-color-';
  const TILE = ':is([data-requested-participant-id], [data-participant-id]:has(video)):not(#btz)';
  const full = h => h.length === 4 ? '#' + [...h.slice(1)].map(c => c + c).join('') : h;
  let style = null, wrote = '';

  // A written-in grey, turned for a dark theme: dark text to the theme's text, light paper to its surface.
  // Anything with a hue (or see-through) comes back null: left as it is.
  function grey(value, paper) {
    const m = /^rgb\((\d+), (\d+), (\d+)\)$/.exec(value);
    if (!m) return null;
    const c = m.slice(1).map(Number), l = lum('#' + c.map(x => x.toString(16).padStart(2, '0')).join(''));
    if (Math.max(...c) - Math.min(...c) > 16) return null;
    if (paper) return l > .95 ? bg : l > .7 ? C.base01 : null;
    return l < .08 ? fg : l < .25 ? soft : null;
  }

  // Every text and background colour outside the in-call screen, in Meet's own order and strength, with
  // only the greys changed. The unchanged ones are repeated so that whichever rule won before still wins.
  function greys(list, outside) {
    let out = '';
    for (const r of list) {
      if (r.selectorText && r.style) {
        const d = [], add = (p, v) => d.push(p + ':' + v + (r.style.getPropertyPriority(p) ? '!important' : ''));
        const ink = r.style.getPropertyValue('color'), paper = r.style.getPropertyValue('background-color');
        if (ink) add('color', grey(ink, false) || ink);
        if (paper) add('background-color', grey(paper, true) || paper);
        else if (r.style.getPropertyValue('background')) add('background', r.style.getPropertyValue('background'));
        // nothing can follow a pseudo-element in a selector, so those are left alone
        if (d.length && !/::|:(before|after)\b/.test(r.selectorText)) {
          for (const s of r.selectorText.split(/,(?![^(]*\))/)) out += s.trim() + outside + '{' + d.join(';') + '}\n';
        }
      } else if (r.cssRules && r.conditionText !== undefined) {
        const inner = greys(r.cssRules, outside);
        if (inner) out += (r instanceof CSSMediaRule ? '@media ' : '@supports ') + r.conditionText + '{' + inner + '}\n';
      }
    }
    return out;
  }

  function paint() {
    const rules = [], own = {}, call = new Set(), sheets = [];
    const walk = list => { for (const r of list) {
      if (r.selectorText && r.style) {
        const set = {};
        for (const p of r.style) if (p.startsWith(PRE)) {
          const v = r.style.getPropertyValue(p).trim().toLowerCase();
          if (/^#([0-9a-f]{3}|[0-9a-f]{6})$/.test(v)) set[p.slice(PRE.length)] = full(v);
        }
        const names = Object.keys(set).filter(n => V[n]);
        if (!names.length) continue;
        const dark = names.some(n => n.startsWith('on-surface') ? lum(set[n]) > .4 : /^(surface|background)/.test(n) && lum(set[n]) < .2);
        if (dark) for (const n of names) own[n] ??= set[n];
        if (dark && names.length > 20) call.add(r.selectorText);   // a full dark set: the in-call screen
        if (dark && LIGHT) continue;
        rules.push(r.selectorText + '{' + names.map(n => PRE + n + ':' + V[n] + '!important').join(';') + '}');
      } else if (r.cssRules) walk(r.cssRules);
    } };
    for (const s of document.styleSheets) {
      if (s.ownerNode === style) continue;
      try { walk(s.cssRules); sheets.push(s.cssRules); } catch (e) { /* another site's sheet: can't be read */ }
    }
    if (!rules.length) return;
    const tile = Object.entries(own).map(([n, v]) => PRE + n + ':' + v + '!important').join(';');
    let plain = '';
    if (!LIGHT && call.size) {
      const inCall = [...call].join(',').split(',').map(s => s.trim());
      const outside = ':where(:not(' + inCall.flatMap(s => [s, s + ' *']).join(',') + '))';
      plain = sheets.map(s => greys(s, outside)).join('');
    }
    const css = plain + ':root{color-scheme:' + (LIGHT ? 'light' : 'dark') + '}\nbody{background-color:' + bg + '}\n' +
      rules.join('\n') + (tile ? '\n' + TILE + ',' + TILE + ' *{' + tile + '}' : '');
    if (css === wrote && style && style.isConnected) return;
    if (style) style.remove();
    style = GM_addStyle(css); wrote = css;
  }

  // An installed Meet window takes its title bar from <meta theme-color>; Meet's is bright blue.
  function bar() {
    if (!document.head) return;
    const metas = document.querySelectorAll('meta[name="theme-color"]');
    if (!metas.length) {
      const m = document.createElement('meta'); m.name = 'theme-color'; m.content = bg; document.head.appendChild(m);
    }
    for (const m of metas) if (m.content !== bg) m.content = bg;
  }

  // Only the <head> is watched, where Meet adds its stylesheets: a call changes the page constantly,
  // and none of that matters here.
  let soon = 0;
  const later = () => { clearTimeout(soon); soon = setTimeout(paint, 50); };
  function start() {
    bar(); paint();
    new MutationObserver(muts => {
      bar();
      if (muts.some(m => [...m.addedNodes].some(n => n !== style && /^(STYLE|LINK)$/.test(n.nodeName)))) later();
    }).observe(document.head, { childList: true, subtree: true, attributes: true, attributeFilter: ['content'] });
    document.addEventListener('DOMContentLoaded', paint);
    addEventListener('load', () => { bar(); paint(); });
  }
  if (document.head) start();
  else new MutationObserver((_, obs) => { if (document.head) { obs.disconnect(); start(); } })
    .observe(document, { childList: true, subtree: true });
})();
