// ==UserScript==
// @name         Btweakz: Cypht
// @namespace    btweakz
// @version      0
// @description  Your own Cypht (webmail) in this computer's theme.
// @match        __BTWEAKZ_MATCH__
// @require      file://__BTWEAKZ_PALETTE_JS__
// @run-at       document-start
// @grant        none
// ==/UserScript==

// A web app template: `btweakz apply` writes it to ~/.config/btweakz/websites/ for the
// address(es) you give it (Apps page, or `btweakz webapps set cypht <address>`), with the
// palette.js path filled in.
//
// Cypht's themes are thin layers over Bootstrap 5.3 custom properties, so most of the page
// follows the --bs-* variables; the second block is surfaces site.css paints with literal
// colours (found by rendering the logged-in pages of Cypht 2.x). Structure (lines) comes from
// the foreground, never base02. Whatever theme the server sets underneath, this wins: it goes in
// at document-start and moves to the end of the page once parsed.

(function () {
  'use strict';
  if (typeof BTWEAKZ_PALETTE === 'undefined') return;
  const P = BTWEAKZ_PALETTE, C = P.colors;

  const rgbOf = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const rgb = h => rgbOf(h).join(', ');
  const lum = h => {
    const [r, g, b] = rgbOf(h).map(c => (c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };

  const bg = C.base00, surface = C.base01, fg = C.base05;
  const dim = C.base03, mid = C.base04, strong = C.base07;
  const accent = P.accent;
  const danger = C.base08, success = C.base0B, warning = C.base0A;
  const scheme = lum(bg) < lum(fg) ? 'dark' : 'light';
  const onAccent = contrast(bg, accent) >= contrast(fg, accent) ? bg : fg;
  const line = `color-mix(in srgb, ${fg} 18%, transparent)`;
  const hover = `color-mix(in srgb, ${fg} 7%, ${bg})`;

  const css = `/* Btweakz → Cypht: ${P.name} */
:root, :root[data-bs-theme] {
  color-scheme: ${scheme};
  --bs-body-bg: ${bg}; --bs-body-bg-rgb: ${rgb(bg)};
  --bs-body-color: ${fg}; --bs-body-color-rgb: ${rgb(fg)};
  --bs-emphasis-color: ${strong}; --bs-emphasis-color-rgb: ${rgb(strong)};
  --bs-heading-color: ${strong};
  --bs-secondary-color: ${mid}; --bs-secondary-color-rgb: ${rgb(mid)};
  --bs-tertiary-color: ${dim};
  --bs-secondary-bg: ${surface}; --bs-secondary-bg-rgb: ${rgb(surface)};
  --bs-tertiary-bg: ${hover};
  --bs-border-color: ${line}; --bs-border-color-translucent: ${line};
  --bs-primary: ${accent}; --bs-primary-rgb: ${rgb(accent)};
  --bs-link-color: ${accent}; --bs-link-color-rgb: ${rgb(accent)};
  --bs-link-hover-color: ${fg}; --bs-link-hover-color-rgb: ${rgb(fg)};
  --bs-danger: ${danger}; --bs-danger-rgb: ${rgb(danger)};
  --bs-success: ${success}; --bs-success-rgb: ${rgb(success)};
  --bs-warning: ${warning}; --bs-warning-rgb: ${rgb(warning)};
  --bs-form-bg: ${bg};
  --bs-input-placeholder-color: ${dim};
  --bs-highlight-bg: color-mix(in srgb, ${accent} 30%, ${bg});
}
body { background: ${bg}; color: ${fg}; }

.btn-primary {
  --bs-btn-color: ${onAccent}; --bs-btn-bg: ${accent}; --bs-btn-border-color: ${accent};
  --bs-btn-hover-color: ${onAccent}; --bs-btn-hover-bg: color-mix(in srgb, ${accent} 85%, ${fg});
  --bs-btn-hover-border-color: color-mix(in srgb, ${accent} 85%, ${fg});
  --bs-btn-active-color: ${onAccent}; --bs-btn-active-bg: color-mix(in srgb, ${accent} 75%, ${fg});
  --bs-btn-disabled-color: ${onAccent}; --bs-btn-disabled-bg: ${accent};
  --bs-btn-disabled-border-color: ${accent};
}
.btn-outline-primary, .btn-outline-secondary, .btn-light, .btn-secondary {
  --bs-btn-color: ${fg}; --bs-btn-bg: transparent; --bs-btn-border-color: ${line};
  --bs-btn-hover-color: ${strong}; --bs-btn-hover-bg: ${hover}; --bs-btn-hover-border-color: ${line};
  --bs-btn-active-color: ${strong}; --bs-btn-active-bg: ${hover};
}
.text-bg-primary { color: ${onAccent} !important; background-color: ${accent} !important; }
.text-secondary, .text-muted { color: ${mid} !important; }
.form-control, .form-select, .form-check-input { background-color: ${bg}; color: ${fg}; border-color: ${line}; }
.form-control:focus, .form-select:focus {
  background-color: ${bg}; color: ${fg}; border-color: ${accent};
  box-shadow: 0 0 0 .2rem color-mix(in srgb, ${accent} 30%, transparent);
}
.form-check-input:checked { background-color: ${accent}; border-color: ${accent}; }
.bg-white, .bg-light, .bg-body, .bg-body-tertiary { background-color: ${bg} !important; }
.table { --bs-table-bg: transparent; --bs-table-color: ${fg}; --bs-table-border-color: ${line};
  --bs-table-hover-bg: ${hover}; --bs-table-hover-color: ${strong}; }
.dropdown-menu, .modal-content, .card, .popover, .toast {
  --bs-dropdown-bg: ${surface}; --bs-dropdown-color: ${fg}; --bs-dropdown-link-color: ${fg};
  --bs-dropdown-link-hover-bg: ${hover}; --bs-modal-bg: ${surface}; --bs-card-bg: ${surface};
  --bs-popover-bg: ${surface}; --bs-toast-bg: ${surface};
  color: ${fg};
}

/* surfaces site.css paints with literal colours (found by rendering the logged-in pages) */
li.selected_menu { background-color: color-mix(in srgb, ${accent} 22%, ${bg}) !important; }
li.selected_menu:not(.menu_search) a, li.selected_menu:not(.menu_search) a:hover,
li.selected_menu:not(.menu_search) a i.bi { color: ${strong} !important; }
.message_table td, .message_table th { border-color: ${line} !important; }
label.checkbox_label { background-color: ${bg} !important; border-color: ${line} !important; }
input.compose_attach_file { background-color: ${bg} !important; color: ${fg}; border-color: ${line} !important; }
.CodeMirror, .editor-toolbar { border-color: ${line} !important; background: ${bg}; color: ${fg}; }
.toast, .toast .flex-grow-1, .alert { color: ${fg} !important; }

/* a wordmark a server stylesheet may draw after the home link: one colour, the bright text */
a.menu_home::after { color: ${strong}; }
`;

  // Same selectors a server-side theme would use, so whichever comes LAST wins. The style goes in
  // at once (no flash of the server's colours) and moves to the very end once the page is parsed.
  const el = document.createElement('style');
  el.id = 'btweakz-cypht';
  el.textContent = css;
  const last = () => (document.body || document.documentElement).appendChild(el);
  if (document.documentElement) document.documentElement.appendChild(el);
  else new MutationObserver((_, obs) => {
    if (document.documentElement) { obs.disconnect(); document.documentElement.appendChild(el); }
  }).observe(document, { childList: true });
  document.addEventListener('DOMContentLoaded', last);
})();
