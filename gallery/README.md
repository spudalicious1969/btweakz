# The Btweakz gallery

The site at [btweakz.spudalicio.us](https://btweakz.spudalicio.us): the starter themes, one page
each, with downloads for computers Btweakz can't theme (VS Code, Chrome, Windows Terminal, Ghostty
on a Mac, Mattermost, and userscripts with the colours baked in).

    .venv/bin/python gallery/build.py OUT [--sites 'https://*.example.com/*' ...]

writes a static site into OUT (emptying it first). Not part of the packages.

- **Starters** = shipped themes whose `wallpaper` names a shipped picture. A theme's optional
  `picture_credit` in `[meta]` is shown under its picture.
- **Every download comes from Btweakz's own exporters**, so the gallery can't drift from `apply`.
- **Each theme page wears its own theme.** Colours come from `page_colours()`: all from the theme,
  but small text takes the first of the theme's light colours that reaches 4.5:1 on its ground,
  and an accent that can't carry a solid button becomes an outline. Measured on every page
  (2026-12-14): 1,209 text elements, none below WCAG AA.
- **No inline script**: the copy buttons are `static/copy.js`, so a strict
  Content-Security-Policy (`script-src 'self'`) works. Fonts are served from the site itself.
- **Userscripts share one `@name` per site across themes**, so installing another theme's script
  replaces the last one instead of adding a second.
