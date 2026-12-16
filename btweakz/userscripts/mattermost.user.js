// ==UserScript==
// @name         Btweakz: Mattermost
// @namespace    btweakz
// @version      0
// @description  Your own Mattermost in this computer's theme, whatever theme your account has.
// @match        __BTWEAKZ_MATCH__
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        none
// ==/UserScript==

// A web app template: `btweakz apply` writes it to ~/.config/btweakz/websites/ for the
// address(es) you give it (Apps page, or `btweakz webapps set mattermost <address>`).
//
// Mattermost keeps a theme on the ACCOUNT, so every device shows the same one. This paints one
// computer differently and leaves the account alone: the theme in Settings, the desktop app and
// the phone are untouched. Turn the script off and this computer follows the account again.
//
// How: Mattermost turns its theme into CSS variables on <html> (inline, without !important).
// This sets the same variables, worked out the same way, with !important, so they win however
// often Mattermost re-applies its own. The theme fields come from palette.js (BTWEAKZ_PALETTE
// .mattermost, built by exporters/mattermost.py, the same mapping as its Custom Theme import).
// The variable list was read from Mattermost 11.11's web app (where it calls applyTheme): if a
// later Mattermost adds a variable, that one shows the account's colour until this list learns it.

(function () {
  'use strict';
  if (typeof BTWEAKZ_PALETTE === 'undefined' || !BTWEAKZ_PALETTE.mattermost) return;
  const T = BTWEAKZ_PALETTE.mattermost;

  const PLAIN = {'sidebar-bg': 'sidebarBg', 'sidebar-text': 'sidebarText', 'sidebar-unread-text': 'sidebarUnreadText', 'sidebar-text-hover-bg': 'sidebarTextHoverBg', 'sidebar-text-active-border': 'sidebarTextActiveBorder', 'sidebar-text-active-color': 'sidebarTextActiveColor', 'sidebar-header-bg': 'sidebarHeaderBg', 'sidebar-teambar-bg': 'sidebarTeamBarBg', 'sidebar-header-text-color': 'sidebarHeaderTextColor', 'online-indicator': 'onlineIndicator', 'away-indicator': 'awayIndicator', 'dnd-indicator': 'dndIndicator', 'mention-bg': 'mentionBg', 'mention-color': 'mentionColor', 'center-channel-bg': 'centerChannelBg', 'center-channel-color': 'centerChannelColor', 'new-message-separator': 'newMessageSeparator', 'link-color': 'linkColor', 'button-bg': 'buttonBg', 'button-color': 'buttonColor', 'error-text': 'errorTextColor', 'mention-highlight-bg': 'mentionHighlightBg', 'mention-highlight-link': 'mentionHighlightLink'};
  const RGB = {'away-indicator-rgb': 'awayIndicator', 'button-bg-rgb': 'buttonBg', 'button-color-rgb': 'buttonColor', 'center-channel-bg-rgb': 'centerChannelBg', 'center-channel-color-rgb': 'centerChannelColor', 'dnd-indicator-rgb': 'dndIndicator', 'error-text-color-rgb': 'errorTextColor', 'link-color-rgb': 'linkColor', 'mention-bg-rgb': 'mentionBg', 'mention-color-rgb': 'mentionColor', 'mention-highlight-bg-rgb': 'mentionHighlightBg', 'mention-highlight-link-rgb': 'mentionHighlightLink', 'new-message-separator-rgb': 'newMessageSeparator', 'online-indicator-rgb': 'onlineIndicator', 'sidebar-bg-rgb': 'sidebarBg', 'sidebar-header-bg-rgb': 'sidebarHeaderBg', 'sidebar-teambar-bg-rgb': 'sidebarTeamBarBg', 'sidebar-header-text-color-rgb': 'sidebarHeaderTextColor', 'sidebar-text-rgb': 'sidebarText', 'sidebar-text-active-border-rgb': 'sidebarTextActiveBorder', 'sidebar-text-active-color-rgb': 'sidebarTextActiveColor', 'sidebar-text-hover-bg-rgb': 'sidebarTextHoverBg', 'sidebar-unread-text-rgb': 'sidebarUnreadText'};
  const ALPHA = [['sidebar-text-08', 'sidebarText', .08], ['sidebar-text-16', 'sidebarText', .16], ['sidebar-text-30', 'sidebarText', .3], ['sidebar-text-40', 'sidebarText', .4], ['sidebar-text-50', 'sidebarText', .5], ['sidebar-text-60', 'sidebarText', .6], ['sidebar-text-72', 'sidebarText', .72], ['sidebar-text-80', 'sidebarText', .8], ['sidebar-header-text-color-80', 'sidebarHeaderTextColor', .8], ['center-channel-bg-88', 'centerChannelBg', .88], ['center-channel-color-88', 'centerChannelColor', .88], ['center-channel-bg-80', 'centerChannelBg', .8], ['center-channel-color-80', 'centerChannelColor', .8], ['center-channel-color-72', 'centerChannelColor', .72], ['center-channel-bg-64', 'centerChannelBg', .64], ['center-channel-color-64', 'centerChannelColor', .64], ['center-channel-bg-56', 'centerChannelBg', .56], ['center-channel-color-56', 'centerChannelColor', .56], ['center-channel-color-48', 'centerChannelColor', .48], ['center-channel-bg-40', 'centerChannelBg', .4], ['center-channel-color-40', 'centerChannelColor', .4], ['center-channel-bg-30', 'centerChannelBg', .3], ['center-channel-color-32', 'centerChannelColor', .32], ['center-channel-bg-20', 'centerChannelBg', .2], ['center-channel-color-20', 'centerChannelColor', .2], ['center-channel-bg-16', 'centerChannelBg', .16], ['center-channel-color-24', 'centerChannelColor', .24], ['center-channel-color-16', 'centerChannelColor', .16], ['center-channel-bg-08', 'centerChannelBg', .08], ['center-channel-color-08', 'centerChannelColor', .08], ['center-channel-color-04', 'centerChannelColor', .04], ['link-color-08', 'linkColor', .08], ['button-bg-88', 'buttonBg', .88], ['button-color-88', 'buttonColor', .88], ['button-bg-80', 'buttonBg', .8], ['button-color-80', 'buttonColor', .8], ['button-bg-72', 'buttonBg', .72], ['button-color-72', 'buttonColor', .72], ['button-bg-64', 'buttonBg', .64], ['button-color-64', 'buttonColor', .64], ['button-bg-56', 'buttonBg', .56], ['button-color-56', 'buttonColor', .56], ['button-bg-48', 'buttonBg', .48], ['button-color-48', 'buttonColor', .48], ['button-bg-40', 'buttonBg', .4], ['button-color-40', 'buttonColor', .4], ['button-bg-30', 'buttonBg', .32], ['button-color-32', 'buttonColor', .32], ['button-bg-24', 'buttonBg', .24], ['button-color-24', 'buttonColor', .24], ['button-bg-16', 'buttonBg', .16], ['button-color-16', 'buttonColor', .16], ['button-bg-08', 'buttonBg', .08], ['button-color-08', 'buttonColor', .08], ['button-bg-04', 'buttonBg', .04], ['button-color-04', 'buttonColor', .04], ['error-text-08', 'errorTextColor', .08], ['error-text-12', 'errorTextColor', .12]];
  const MIX = [['mention-highlight-bg-mixed-rgb', 'centerChannelBg', 'mentionHighlightBg', .5], ['pinned-highlight-bg-mixed-rgb', 'centerChannelBg', 'mentionHighlightBg', .24], ['own-highlight-bg-rgb', 'mentionHighlightBg', 'centerChannelColor', .05]];

  const rgbOf = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const vars = {};
  for (const [n, k] of Object.entries(PLAIN)) vars[n] = T[k];
  for (const [n, k] of Object.entries(RGB)) vars[n] = rgbOf(T[k]).join(', ');
  for (const [n, k, a] of ALPHA) vars[n] = 'rgba(' + rgbOf(T[k]).join(', ') + ', ' + a + ')';
  for (const [n, bg, fg, r] of MIX) {   // fg laid over bg at r, rounded down, as Mattermost's blendColors
    const b = rgbOf(T[bg]), f = rgbOf(T[fg]);
    vars[n] = b.map((c, i) => Math.floor(c * (1 - r) + f[i] * r)).join(', ');
  }
  const dark = rgbOf(T.centerChannelBg).reduce((s, c, i) => s + c * [0.2126, 0.7152, 0.0722][i], 0) < 128;

  const css = '/* Btweakz → Mattermost: ' + BTWEAKZ_PALETTE.name + ' */\n:root {\n  color-scheme: ' +
    (dark ? 'dark' : 'light') + ' !important;\n' +
    Object.entries(vars).map(([n, v]) => '  --' + n + ': ' + v + ' !important;').join('\n') + '\n}\n';

  const el = document.createElement('style');
  el.id = 'btweakz-mattermost';
  el.textContent = css;
  const put = () => { if (el.parentNode !== document.head && document.head) document.head.appendChild(el); };
  if (document.documentElement) document.documentElement.appendChild(el);
  else new MutationObserver((_, obs) => {
    if (document.documentElement) { obs.disconnect(); document.documentElement.appendChild(el); }
  }).observe(document, { childList: true });
  document.addEventListener('DOMContentLoaded', put);

  // ---- the title bar ---------------------------------------------------------
  // An installed (Chrome web app) window takes its title bar from <meta theme-color>, which
  // Mattermost doesn't set. Give it the colour the page REALLY paints along its top edge (read
  // off the screen, as the Spotify script does), so bar and header read as one surface. In the app
  // that's the page behind the see-through header: the sidebar colour. Re-read
  // after the page changes (sign-in → channels, a theme apply), at most every half second.
  let soon = 0;
  function frame() {
    clearTimeout(soon);
    soon = setTimeout(() => {
      // read at the header, not the very top: a notice bar can sit above it for a while
      const gh = document.getElementById('global-header');
      const y = gh ? gh.getBoundingClientRect().top + gh.offsetHeight / 2 : 2;
      let node = document.elementFromPoint(innerWidth / 2, y), bg = '';
      while (node) {
        bg = getComputedStyle(node).backgroundColor;
        // see-through doesn't count: the header itself, and a dimming backdrop over a dialog
        if (bg && !/^rgba\(.*,\s*(0|0?\.\d+)\)$|transparent/.test(bg)) break;
        node = node.parentElement; bg = '';
      }
      if (!bg) bg = T.sidebarTeamBarBg;
      const cv = document.createElement('canvas'); cv.width = cv.height = 1;   // resolve any syntax
      const ctx = cv.getContext('2d'); ctx.fillStyle = bg; ctx.fillRect(0, 0, 1, 1);
      const hex = '#' + [...ctx.getImageData(0, 0, 1, 1).data.slice(0, 3)]
        .map(c => c.toString(16).padStart(2, '0')).join('');
      let meta = document.querySelector('meta[name="theme-color"]');
      if (!meta) { meta = document.createElement('meta'); meta.name = 'theme-color'; document.head.appendChild(meta); }
      if (meta.content !== hex) meta.content = hex;
    }, 500);
  }
  document.addEventListener('DOMContentLoaded', () => {
    frame();
    new MutationObserver(frame).observe(document.body, { childList: true, subtree: true });
  });
})();
