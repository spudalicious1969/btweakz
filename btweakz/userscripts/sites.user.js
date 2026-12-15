// ==UserScript==
// @name         Btweakz: Sites built for Btweakz
// @namespace    btweakz
// @version      0
// @description  Sites made to follow Btweakz (they read its --btz-* colours): yours, or a friend's. A wildcard covers many: *.example.com
// @match        __BTWEAKZ_MATCH__
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        none
// ==/UserScript==

// A web app template: `btweakz apply` writes it to ~/.config/btweakz/websites/ for the
// address(es) you give it (Apps page, or `btweakz webapps set sites '*.example.com'`).
// The colours are NOT in this file: they come from palette.js above, which every apply rewrites,
// so a theme change shows on the next page reload. It sets the contract below on <html>; a site
// that uses it falls back to its own colours wherever the script isn't installed. Guide for
// site owners: docs/websites.md.
//
//   --btz-base00 … --btz-base0F, --btz-accent, --btz-font-ui, --btz-font-mono,
//   data-btz-scheme="<slug>", data-btz-name="<display name>", data-btz-mode="dark|light".

(function () {
  if (typeof BTWEAKZ_PALETTE === "undefined") return;
  var P = BTWEAKZ_PALETTE;
  function paint(root) {
    for (var k in P.colors) root.style.setProperty("--btz-" + k, P.colors[k]);
    if (P.accent) root.style.setProperty("--btz-accent", P.accent);
    root.setAttribute("data-btz-scheme", P.slug);
    root.setAttribute("data-btz-name", P.name);
    root.setAttribute("data-btz-mode", P.mode);
    var f = P.fonts || {};
    if (f.ui) root.style.setProperty("--btz-font-ui", '"' + f.ui + '", system-ui, sans-serif');
    if (f.mono) root.style.setProperty("--btz-font-mono", '"' + f.mono + '", ui-monospace, monospace');
  }
  // At document-start <html> may not exist yet; paint the moment it does.
  if (document.documentElement) return paint(document.documentElement);
  new MutationObserver(function (_, obs) {
    if (document.documentElement) { obs.disconnect(); paint(document.documentElement); }
  }).observe(document, { childList: true });
})();
