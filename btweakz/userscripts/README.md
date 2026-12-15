# Site userscripts

Userscripts for sites that don't know about Btweakz, each with a hand-written translation.
They are **templates**: on every apply the `websites` adapter writes each one to
`~/.config/btweakz/websites/btweakz-<name>`, with the line
`// @require      file://__BTWEAKZ_PALETTE_JS__` pointing at this user's `palette.js`. Your own
go in `~/.config/btweakz/userscripts/*.user.js` the same way (a same-named one replaces a shipped
one). Install the written copy by opening it as a `file://` URL in a browser with Tampermonkey;
Btweakz prints the path whenever a script changed and needs reinstalling. Browser setup (file
access, Allow User Scripts) is in `docs/websites.md`.

The colours are not in the scripts: `palette.js` is re-read on every page load, so a theme
change shows on the next reload. What a template can use:

- `BTWEAKZ_PALETTE` (from `@require file://__BTWEAKZ_PALETTE_JS__`): `slug`, `name`, `mode`
  (`dark`/`light`), `accent` (a legible hue the scheme leads with), `colors` (`base00`…`base0F`),
  `fonts` (`ui`, `mono`: the desktop's font names, or null off GNOME), and `terminal`: a web
  terminal's colours in xterm.js's names (`background`, `foreground`, `cursor`, `black`…`brightWhite`),
  mapped from base16 exactly as the Ghostty theme is, for a site whose terminal takes a theme object.
- `BTWEAKZ_WALLPAPER` (from `@require file://__BTWEAKZ_WALLPAPER_JS__`): the theme's wallpaper as
  a JPEG data URL, or null when the theme has none. Only require it if you use it: it's ~200 KB.

# reddit.user.js

Puts this computer's Btweakz theme on www.reddit.com (new Reddit).

## How it works

- **The palette comes from `palette.js`**: base00–06 are the grey ramp, base08–0F
  the hues, and `accent` (the legible accent `pick_accent` chooses) stands in for
  Reddit's blue "interactive" colour. Each computer's own apply writes it, so each
  computer wears its own theme.
- **It translates Reddit's own colours, it doesn't list them.** Reddit paints
  from ~390 `--color-*` variables. The script reads their current values and
  maps each one: greys by where they sit between Reddit's background and its
  strongest text, through the palette's bg→soft ramp; vivid colours to the
  nearest hue slot (blue → the accent); dark/pale tints keep the ramp's
  lightness and take the slot's hue. Alpha is kept. A renamed or new variable
  is handled without an edit.
- **It works from Reddit in dark or light mode**, and onto dark or light
  schemes: the mapping is relative, so a light Reddit onto a dark scheme flips.
- Last visit's CSS is painted at document-start from the cache (when it was made
  for the same theme), so there's no flash of Reddit grey.

## Gotchas

- ⚠ **Reddit re-declares the whole colour set on nested wrappers.** In 2026-10
  `.theme-rpl` (partway down the page) put every card back to Reddit black. The
  selector is `:root, [class*="theme-"]` for that reason; don't narrow it to a
  list.
- ⚠ **Logged in, a further stylesheet re-declares it on plain containers**
  (`.grid-container.grid`, `.sidebar-grid`, the post page's credit bar — Reddit's
  untouched `#0B1416` showed through there in 2026-10). The script reads every
  readable stylesheet for rules declaring `--color-*` and adds their selectors to
  the override, and repaints when a new `<style>`/`<link>` arrives. The headless
  test can't see this sheet (logged out), so it was tested by injecting a copy.
- A scheme with a non-monotone ramp (zero7's `surface` is darker than its `bg`)
  makes raised surfaces barely distinct. That's the scheme, not the script.
- Testing: run it headless (e.g. Playwright) with Tampermonkey's `GM_*` functions
  stubbed and a palette.js fed in, then screenshot. Logged out only, so surfaces
  that need an account aren't covered.
