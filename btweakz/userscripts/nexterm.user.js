// ==UserScript==
// @name         Btweakz: Nexterm
// @namespace    btweakz
// @version      0
// @description  Your own Nexterm (a web terminal) in this computer's theme.
// @match        __BTWEAKZ_MATCH__
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        none
// ==/UserScript==

// A web app template: `btweakz apply` writes it to ~/.config/btweakz/websites/ for the
// address(es) you give it (Apps page, or `btweakz webapps set nexterm <address>`), with the
// palette.js path filled in.
//
// Two surfaces:
// - The interface. Nexterm paints everything from CSS variables (client/src/common/styles/
//   _colors.sass: --background, --text, --accent-color…). These are set over Nexterm's own and
//   over an account's custom theme, so each computer wears its own. Works on stock Nexterm.
// - The terminal. Its colours aren't CSS: xterm.js gets a theme object. A Nexterm whose client
//   fetches /terminal-themes.json and merges it into the theme picker (a small patch, offered
//   upstream; stock Nexterm 1.2 doesn't) gets a "This computer" entry from palette.js's
//   `terminal` block. Pick it once (Settings → Terminal); the choice is saved to the account,
//   and every computer fills it with its own colours. Without the patch this part is idle.

(function () {
  'use strict';
  if (typeof BTWEAKZ_PALETTE === 'undefined') return;
  const P = BTWEAKZ_PALETTE, C = P.colors;

  // ---- the terminal: "This computer" in the theme picker
  if (P.terminal) {
    const entry = Object.assign({ name: `This computer (${P.name})` }, P.terminal);
    const realFetch = window.fetch;
    window.fetch = function (input, init) {
      let path = null;
      try { path = new URL(typeof input === 'string' ? input : input.url, location.href).pathname; } catch (e) { /* not a URL */ }
      if (path !== '/terminal-themes.json') return realFetch.apply(this, arguments);
      return realFetch.apply(this, arguments)
        .then(r => (r.ok ? r.json() : {}))
        .catch(() => ({}))
        .then(data => new Response(JSON.stringify(Object.assign({}, data, { btweakz: entry })),
                                   { status: 200, headers: { 'Content-Type': 'application/json' } }));
    };
  }

  // ---- the interface
  const rgbOf = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const a = (h, alpha) => `rgba(${rgbOf(h).join(', ')}, ${alpha})`;
  const lum = h => {
    const [r, g, b] = rgbOf(h).map(c => (c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const bg = C.base00, fg = C.base05;
  const dark = lum(bg) < lum(fg);
  const mix = (c, pct) => `color-mix(in srgb, ${c} ${pct}%, transparent)`;

  // Higher specificity than Nexterm's :root[data-theme="…"] and the account's :root theme.
  const css = `:root:root:root, :root:root:root[data-theme] {
  color-scheme: ${dark ? 'dark' : 'light'};
  --accent-color: ${P.accent} !important;  /* Nexterm sets it inline from the account */
  --primary: ${P.accent} !important;
  --primary-opacity: ${mix(P.accent, dark ? 25 : 15)};
  --background: ${bg};
  --terminal: ${bg};
  --lighter-background: ${C.base01};
  --dialog-background: ${a(bg, dark ? 0.5 : 0.31)};
  --gray-full: ${C.base02};
  --darker-gray: ${a(C.base01, 0.85)};
  --dark-gray: ${a(fg, 0.05)};
  --gray: ${a(fg, 0.1)};
  --light-gray: ${C.base06};
  --white: ${C.base07};
  --text: ${fg};
  --subtext: ${C.base04};
  --error: ${C.base08};
  --error-opacity: ${mix(C.base08, 25)};
  --success: ${C.base0B};
  --success-opacity: ${mix(C.base0B, 25)};
  --warning: ${C.base09};
  --warning-opacity: ${mix(C.base09, 25)};
}`;
  // Specificity, not order, makes it win, so it can sit anywhere: placed once, never watched
  // (a terminal page changes constantly). At document-start <html> can still be missing.
  const put = () => {
    const el = document.createElement('style');
    el.id = 'btweakz-nexterm';
    el.textContent = css;
    document.documentElement.appendChild(el);
  };
  if (document.documentElement) put();
  else {
    const wait = new MutationObserver(() => {
      if (document.documentElement) { wait.disconnect(); put(); }
    });
    wait.observe(document, { childList: true });
  }
})();
