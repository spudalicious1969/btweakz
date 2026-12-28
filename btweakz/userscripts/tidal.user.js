// ==UserScript==
// @name         Btweakz: Tidal
// @namespace    btweakz
// @version      0
// @description  Wear this computer's Btweakz theme on the Tidal web player (tidal.com).
// @match        https://tidal.com/*
// @match        https://listen.tidal.com/*
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        GM_addStyle
// ==/UserScript==

// TIDAL Hi-Fi is this same page in a window, so both wear one theme: adapters/tidal.py writes the
// stylesheet and palette.js carries it here. How it works is explained there.
//
// tidal.com holds the player and Tidal's ordinary pages (prices, help). Only the player has
// [data-market-theme], so the theme is on while that's in the page and off otherwise.

(function () {
  'use strict';

  if (typeof BTWEAKZ_PALETTE === 'undefined') return; // palette.js didn't load: leave Tidal be
  const css = (BTWEAKZ_PALETTE.sites || {}).tidal;
  if (!css) return;                                   // a palette.js from an older Btweakz
  const PLAYER = '[data-market-theme]';
  let style = null;

  function check() {
    const on = !!document.querySelector(PLAYER);
    if (on && !(style && style.isConnected)) style = GM_addStyle(css);
    else if (!on && style) { style.remove(); style = null; }
  }

  // A page that's busy changes many times a frame; one look per frame is plenty.
  let waiting = false;
  new MutationObserver(() => {
    if (waiting) return;
    waiting = true;
    requestAnimationFrame(() => { waiting = false; check(); });
  }).observe(document, { childList: true, subtree: true });
  check();
})();
