# Site userscripts

Userscripts for sites that don't know about Btweakz, each with a hand-written translation.
They are **templates**: on every apply the `websites` adapter writes each one to
`~/.config/btweakz/websites/btweakz-<name>`, with the line
`// @require      file://__BTWEAKZ_PALETTE_JS__` pointing at this user's `palette.js`. Your own
go in `~/.config/btweakz/userscripts/*.user.js` the same way (a same-named one replaces a shipped
one). Install the written copy by opening it as a `file://` URL in a browser with Tampermonkey;
Btweakz prints the path whenever a script changed and needs reinstalling. Browser setup (file
access, Allow User Scripts) is in `docs/websites.md`.

**Web apps** (apps people run at their own address: `element.user.js`, `nexterm.user.js`, `cypht.user.js`,
`mattermost.user.js`) have a
blank instead of a site: `// @match        __BTWEAKZ_MATCH__`. Such a script is written only once
the user gives it an address (`~/.config/btweakz/web-apps.toml`, through the Apps page or
`btweakz webapps set <id> <address>`), with one `@match` per address, and removed again if the
address is. Any template with the blank is a web app, a user's own included; `btweakz/webapps.py`
knows no app by name.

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

# spotify.user.js

Puts this computer's Btweakz theme on the Spotify web player (open.spotify.com).

## How it works

- **Spotify's stylesheets can't be read in place** (they're on open.spotifycdn.com), but
  the CDN sends `Access-Control-Allow-Origin: *`, so the script fetches each `<link>`ed
  sheet, has the browser parse it (`new CSSStyleSheet().replaceSync`), and keeps only the
  declarations that carry a colour, translated, inside their original wrappers (`@media`,
  `@layer`, nesting). The translation goes in a `<style>` **right after its `<link>`**:
  same selectors, later in the cascade, so it wins exactly where the original would have.
  No `!important` is added, so specificity behaves as Spotify wrote it.
- **One pass covers both kinds of colour.** Encore's ~20 colour tokens
  (`--background-base`, `--text-subdued`, `--essential-bright-accent`…), re-declared on
  ~16 nested `encore-*-set` classes per theme, are ordinary declarations, so they're
  translated with everything else. So are the ~900 colours typed straight onto scrambled
  class names (Spotify greens, `#121212`/`#282828` greys). Matching is by **value**, never
  by class name, so a deploy that reshuffles class names changes nothing.
- **The maths is Reddit's (OKLab).** Greys go through pins: Spotify `#000` frame → base00,
  `#121212` panel → halfway base00→base01, `#2a2a2a` → base01, `#7c7c7c` → base03,
  `#b3b3b3` → base04, `#fff` → base05. Spotify's greens (±~30° of `#1ed760`) are a SHADE SCALE onto `accent`: `#1ed760` lands on it exactly, lighter/darker greens land that much lighter/darker (flattening them put the Miniplayer card's text on its own colour);
  other vivid colours → the nearest hue slot that has a hue; tints keep the ramp's
  lightness and borrow the slot's hue. Alpha is kept.
- **Cached per sheet, per theme** (`GM_setValue('sheets')`): Spotify's file names are
  content-hashed, so a translation never goes stale. The next visit places it the instant
  the `<link>` appears: no flash of Spotify grey. Entries unseen for 21 days are dropped;
  bump `REV` when the translation changes.
- **Inline colours.** Spotify writes some colour from script into `style="…"`, where no
  stylesheet reaches: promo cards ("Try the Miniplayer") and the colours it pulls from cover
  art (the wash atop a page, the lyrics box). A MutationObserver translates them. Inline
  **backgrounds** (any property naming background/bg, custom properties too) become theme
  surfaces: the ramp at their own lightness, **capped at base01**. Everything else (lyric
  text colours are inline too) is translated normally, so text stays light. Brent's call
  2026-12-15: the art stays the art, its copies wear the theme.
- **The title bar.** Spotify sets no `<meta name="theme-color">`, so an installed app window
  gets Chrome's default bar. The script reads what the page really paints at its top edge
  (`elementFromPoint` near the top, up to the first opaque background, rasterised through a
  1-px canvas, Headliner's lesson) and sets theme-color to that, so bar and page are one surface.
- **Left alone on purpose:** cover art itself, images in inline styles, and inline `<style>`
  tags (the cookie banner, toasts).

## Gotchas

- Testing headless is logged out only (`GM_*` stubbed, palette.js fed in; see Reddit's
  note). The library, queue and now-playing views need a real logged-in check.

# nexterm.user.js

Your own Nexterm (the web terminal) in this computer's theme.

- **The interface**: Nexterm paints from CSS variables (`--background`, `--text`,
  `--accent-color`…, in `client/src/common/styles/_colors.sass`). The script sets them with
  `:root:root:root` specificity, over Nexterm's own themes and an account's custom theme; the
  accent needs `!important` because Nexterm sets it inline from the account. Works on stock
  Nexterm.
- **The terminal**: xterm.js takes a theme object, not CSS. A Nexterm whose client fetches
  `/terminal-themes.json` into its theme picker (a small patch, not in Nexterm 1.2) gets a
  "This computer" entry: the script wraps that one fetch and adds `btweakz` from palette.js's
  `terminal`. Pick it once; the account remembers the choice and each computer fills in its own
  colours. On stock Nexterm this part does nothing.
- **Colours 16–21** (for [tmux over SSH](../../README.md#tmux-over-ssh-the-theme-youre-looking-from)):
  the terminal entry carries `extendedAnsi`, the six theme colours the standard 16 leave out.
  xterm.js takes them, but Nexterm builds its terminal theme from the 16 named colours only,
  so the patch also passes `extendedAnsi: terminalTheme.extendedAnsi` where it builds the
  theme (three places in Nexterm 1.2: `XtermRenderer.jsx`, `ScriptRenderer.jsx`,
  `useTerminal.js`). Without it, a tmux bar set to follow the terminal shows stock blues.

# cypht.user.js

Your own Cypht (webmail) in this computer's theme.

- Cypht's themes are thin layers over Bootstrap 5.3 custom properties, so most of the page
  follows `--bs-*`; a second block covers surfaces `site.css` paints with literal colours.
- Lines come from the foreground at low strength, never base02.
- The style goes in at document-start (no flash) and moves to the end of the page once parsed,
  so it wins over a server-side theme with the same selectors.

# mattermost.user.js

Your own Mattermost in this computer's theme, while the account's theme stays as it is on every
other device (Mattermost keeps the theme on the account; Brent 2026-12-16: "a path to override",
nothing taken away).

- Mattermost turns its theme into ~110 CSS variables set inline on `<html>`. The script sets the
  same variables with `!important`, worked out Mattermost's way: the base colours come from
  palette.js's `mattermost` (the same mapping as `btweakz export-mattermost`), the rest are its
  `-rgb` triples, alpha steps (`--center-channel-color-64`…) and three blends (rounded DOWN, as
  Mattermost does). Checked against Mattermost 11.11: every derived value matches its own.
- The variable list was read from 11.11's web app. A variable a later Mattermost adds shows the
  account's colour until the list learns it; nothing breaks.
- **Title bar:** an installed Chrome web app takes its title bar from `<meta theme-color>`, which
  Mattermost doesn't set. The script reads the colour actually painted behind the header (the
  header is see-through, so that's the sidebar colour), skipping see-through layers such as a
  dialog's dim backdrop, and reads at the header rather than the top edge so a notice bar above
  it doesn't tint the title bar.
- Code blocks keep the account's code theme (Mattermost loads it as a stylesheet by name).
- Turn the script off in Tampermonkey and that computer follows the account again.

# element.user.js

Element (Matrix chat) in this computer's theme, fonts and wallpaper: your own Element, or
app.element.io.

- **Element themes itself from its config**, so the script wraps the page's `fetch` (hence
  `@sandbox raw`) and rewrites `config.json` / `config.<host>.json` on the way in: a custom theme
  named `btweakz` built from the palette, `default_theme: custom-btweakz`, and
  `use_system_theme: false` (Element otherwise follows the system's light/dark and ignores the
  default). Only defaults: a theme picked in Settings › Appearance on that device still wins.
- The login page's background is the theme's wallpaper (`wallpaper.js`, ~200 KB), or the
  server's own when the theme has none. The gallery's copies carry no picture.
- Compound (`--cpd-*`) tokens the custom theme can't reach go in a `<style>`; the body text is
  the first of base05–07 that reads at 6:1 (Everforest's base05 is 3.7:1).
- Proven 2026-12-15 on a stock app.element.io, logged out, with Cabin Glow: the ground, accent,
  wallpaper and desktop font all took.
