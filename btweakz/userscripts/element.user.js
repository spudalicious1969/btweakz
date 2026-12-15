// ==UserScript==
// @name         Btweakz: Element
// @namespace    btweakz
// @version      0
// @description  Element (Matrix chat) in this computer's theme, fonts and wallpaper: your own, or app.element.io.
// @match        __BTWEAKZ_MATCH__
// @require      file://__BTWEAKZ_PALETTE_JS__
// @require      file://__BTWEAKZ_WALLPAPER_JS__
// @run-at       document-start
// @grant        none
// @sandbox      raw
// ==/UserScript==

// A web app template: `btweakz apply` writes it to ~/.config/btweakz/websites/ for the
// address(es) you give it (Apps page, or `btweakz webapps set element <address>`; app.element.io
// works too), with the two local paths filled in.
//
// Element takes a theme from its config: this wraps window.fetch and rewrites config.json (or
// config.<host>.json) on its way in, adding this computer's theme as a custom theme named
// `btweakz` and making it the default, so Element applies it with its own machinery (is_dark
// picks the dark or light base, colours go on <body>, fonts too). Hence `@sandbox raw`: the
// wrapper must be the page's own fetch. It only sets DEFAULTS: a theme someone picked in
// Settings › Appearance on that device still wins (pick "btweakz" there to come back).
//
// Also:
// - the login's wallpaper is the theme's own (wallpaper.js); with none, the server's stays;
// - fonts are this desktop's, by name (installed here, so nothing is downloaded);
// - Compound tokens the theme keys can't reach go in a <style>.
// Structure comes from the foreground, never base02 (it vanishes on some schemes).

(function () {
  'use strict';
  if (typeof BTWEAKZ_PALETTE === 'undefined') return;
  const P = BTWEAKZ_PALETTE, C = P.colors;
  const WALL = typeof BTWEAKZ_WALLPAPER === 'string' ? BTWEAKZ_WALLPAPER : null;
  const THEME = 'btweakz';

  // ---- colour helpers (the adapter's, in JS) ------------------------------
  const rgbOf = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const hex = a => '#' + a.map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  const mix = (a, b, t) => { const x = rgbOf(a), y = rgbOf(b); return hex(x.map((v, i) => v * (1 - t) + y[i] * t)); };
  const lum = h => {
    const [r, g, b] = rgbOf(h).map(c => (c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };

  const bg = C.base00, surface = C.base01, strong = C.base07, accent = P.accent;
  // ⚠ base05 isn't always the text colour (Everforest's is a muted grey at 3.7:1): the first of
  // base05..07 that reads, else the best. Not simply base07: on light schemes it's near the ground.
  const fg = (() => {
    const slots = [C.base05, C.base06, C.base07];
    return slots.find(c => contrast(c, bg) >= 6) || slots.reduce((a, b) => (contrast(b, bg) > contrast(a, bg) ? b : a));
  })();
  const mid = mix(bg, fg, 0.68);
  const onAccent = contrast(bg, accent) >= contrast(fg, accent) ? bg : fg;
  const isDark = lum(bg) < lum(fg);
  const hues = ['8', '9', 'A', 'B', 'C', 'D', 'E', 'F'].map(c => C['base0' + c]);

  const theme = {
    name: THEME,
    is_dark: isDark,
    colors: {
      'accent-color': accent,
      'primary-color': accent,
      'warning-color': C.base08,
      'sidebar-color': surface,
      'roomlist-background-color': surface,
      'roomlist-text-color': fg,
      'roomlist-text-secondary-color': mid,
      'roomlist-highlights-color': mix(surface, fg, 0.10),
      'roomlist-separator-color': mix(surface, fg, 0.18),
      'timeline-background-color': bg,
      'timeline-text-color': fg,
      'timeline-text-secondary-color': mid,
      'timeline-highlights-color': mix(bg, fg, 0.07),
      'username-colors': hues.map(h => (contrast(h, bg) >= 3 ? h : fg)),
      'avatar-background-colors': hues,
    },
  };
  const F = P.fonts || {};
  if (F.ui || F.mono) {
    theme.fonts = {};
    if (F.ui) theme.fonts.general = `"${F.ui}", sans-serif`;
    if (F.mono) theme.fonts.monospace = `"${F.mono}", monospace`;
  }

  // ---- hand Element this computer's theme, inside its own config -----------
  const isConfig = url => /\/config(\.[^/]*)?\.json$/.test(new URL(url, location.href).pathname);
  const realFetch = window.fetch;
  window.fetch = async function (input, init) {
    const res = await realFetch.apply(this, arguments);
    // Element passes a URL object; a Request has .url; anything else stringifies.
    const url = input instanceof Request ? input.url : String(input);
    if (!url || !res.ok || !isConfig(url)) return res;
    try {
      const cfg = await res.clone().json();
      const sd = cfg.setting_defaults = cfg.setting_defaults || {};
      sd.custom_themes = (sd.custom_themes || []).filter(t => t.name !== THEME).concat([theme]);
      // Default to it, and don't follow the system's light/dark instead (Element's own default).
      cfg.default_theme = 'custom-' + THEME;
      sd.use_system_theme = false;
      if (WALL) (cfg.branding = cfg.branding || {}).welcome_background_url = WALL;
      return new Response(JSON.stringify(cfg), { status: res.status, statusText: res.statusText, headers: res.headers });
    } catch (e) {
      return res; // not JSON after all: leave it be
    }
  };

  // ---- Compound tokens the theme keys can't reach ---------------------------
  const pairs = ['8', '9', 'B', 'C', 'D', 'E'].map((c, i) => {
    const h = C['base0' + c];
    return `  --cpd-color-text-decorative-${i + 1}: ${contrast(bg, h) >= contrast(fg, h) ? bg : fg};\n` +
           `  --cpd-color-bg-decorative-${i + 1}: ${h};`;
  }).join('\n');
  const line = mix(bg, fg, 0.18), hover = mix(bg, fg, 0.07);
  const css = `/* Btweakz → Element: ${P.name} */
:root, .cpd-theme-dark, .cpd-theme-light, .cpd-theme-dark-hc, .cpd-theme-light-hc {
  --cpd-color-bg-canvas-default: ${bg};
  --cpd-color-bg-canvas-disabled: ${surface};
  --cpd-color-bg-subtle-primary: ${mix(bg, fg, 0.14)};
  --cpd-color-bg-subtle-secondary: ${surface};
  --cpd-color-bg-action-primary-rest: ${accent};
  --cpd-color-bg-action-primary-hovered: ${mix(accent, fg, 0.15)};
  --cpd-color-bg-action-primary-pressed: ${mix(accent, fg, 0.25)};
  --cpd-color-bg-action-secondary-hovered: ${hover};
  --cpd-color-bg-action-secondary-pressed: ${mix(bg, fg, 0.12)};
  --cpd-color-bg-accent-rest: ${accent};
  --cpd-color-text-primary: ${fg};
  --cpd-color-text-secondary: ${mid};
  --cpd-color-text-action-primary: ${fg};
  --cpd-color-text-action-accent: ${accent};
  --cpd-color-text-on-solid-primary: ${onAccent};
  --cpd-color-text-accent-primary: ${accent};
  --cpd-color-icon-primary: ${fg};
  --cpd-color-icon-secondary: ${mid};
  --cpd-color-icon-tertiary: ${mid};
  --cpd-color-icon-accent-primary: ${accent};
  --cpd-color-icon-on-solid-primary: ${onAccent};
  --cpd-color-border-interactive-primary: ${mix(bg, fg, 0.45)};
  --cpd-color-border-interactive-secondary: ${line};
  --cpd-color-border-focused: ${accent};
  --cpd-color-border-accent: ${accent};
  --cpd-color-gray-300: ${mix(bg, fg, 0.10)};
  --cpd-color-gray-400: ${mix(bg, fg, 0.16)};
  --cpd-color-gray-1400: ${fg};
${pairs}
}
.mx_Heading_h1, .mx_Heading_h2, .mx_Heading_h3 { color: ${strong}; }
.mx_AuthHeader { background: ${surface}; }
.mx_AuthBody h1, .mx_AuthBody h2, .mx_AuthBody h3 { color: ${strong}; }
.mx_AuthBody, .mx_AuthBody label, .mx_ServerPicker { color: ${fg}; }
.mx_HomePage_default h1, .mx_HomePage_default h2, .mx_HomePage_default h3,
.mx_HomePage_default h4 { color: ${fg}; }
.mx_HomePage_default_buttons .mx_AccessibleButton { color: ${onAccent}; }
.mx_HomePage_default_buttons .mx_AccessibleButton::before { background-color: ${onAccent}; }
`;
  // Same selectors a server-side theme would use, so the later one wins: in at once, then
  // moved to the very end once the page is parsed.
  const el = document.createElement('style');
  el.id = 'btweakz-element';
  el.textContent = css;
  const put = () => (document.body || document.documentElement).appendChild(el);
  if (document.documentElement) document.documentElement.appendChild(el);
  else new MutationObserver((_, obs) => {
    if (document.documentElement) { obs.disconnect(); document.documentElement.appendChild(el); }
  }).observe(document, { childList: true });
  document.addEventListener('DOMContentLoaded', put);
})();
