// Puts this computer's Btweakz palette on the page: the same --btz-* colours and data-btz-*
// names the "Sites built for Btweakz" userscript sets (docs/websites.md), so Dash's own
// "Follow this computer" works the same in the start page and on a website. palette.js (written
// by every `btweakz apply`) loads just before this; without it, nothing happens.
(function () {
  if (typeof BTWEAKZ_PALETTE === "undefined" || !BTWEAKZ_PALETTE) return;
  var P = BTWEAKZ_PALETTE, root = document.documentElement;
  for (var k in P.colors) root.style.setProperty("--btz-" + k, P.colors[k]);
  if (P.accent) root.style.setProperty("--btz-accent", P.accent);
  root.setAttribute("data-btz-scheme", P.slug);
  root.setAttribute("data-btz-name", P.name);
  root.setAttribute("data-btz-mode", P.mode);
  if (P.baked) root.setAttribute("data-btz-baked", "1");   // a gallery download: one theme, nothing to follow
  var f = P.fonts || {};
  if (f.ui) root.style.setProperty("--btz-font-ui", '"' + f.ui + '", system-ui, sans-serif');
  if (f.mono) root.style.setProperty("--btz-font-mono", '"' + f.mono + '", ui-monospace, monospace');
})();
