# The Btweakz gallery

The site at [btweakz.spudalicio.us](https://btweakz.spudalicio.us): the starter themes, one page
each, with downloads for computers Btweakz can't theme (VS Code, Chrome, Windows Terminal, Ghostty
on a Mac, Mattermost, and userscripts with the colours baked in).

    .venv/bin/python gallery/build.py OUT [--shared DIR] [--shared-recipes DIR] [--promoted DIR]

writes a static site into OUT (emptying it first). Not part of the packages.

- **Starters** = shipped themes whose `wallpaper` names a shipped picture. A theme's optional
  `picture_credit` in `[meta]` is shown under its picture.
- **Promoted pictures** (`--promoted DIR`): one folder per shipped theme, named for its slug, with
  `picture.jpg` and `meta.json` (`maker`, `credit`). It's a picture someone shared for a shipped
  theme (exactly its 16 colours) that the maintainer gave to that theme. The shipped theme wears
  it on the gallery at once (a picture-less one joins the starters); the theme file it shows has
  `wallpaper = "<slug>.jpg"` and `picture_credit` ("<credit> · shared by <maker>"), which is how it
  will read once the next release copies the picture into `wallpapers/`. Only the picture moves;
  the 16 colours ARE the theme, so a change to them is a new theme.
- **Shared themes** (`--shared DIR`): one folder per approved theme with `theme.toml` (its
  `[meta] shared_by` is the maker's name), `meta.json` (its `slug`) and an optional `picture.jpg`.
  They fill the "Shared by friends" shelf, newest first. A theme without a picture gets a stand-in
  drawn from its colours. Whatever takes the shares in writes those folders; this only reads them.
- **`themes.json`** lists every theme on both shelves (slug, name, maker, colours, and where its
  theme file and picture are) for Browse online (`btweakz browse` / `get`, `btweakz/online.py`).
- **Every download comes from Btweakz's own exporters**, so the gallery can't drift from `apply`.
- **Dash** (the start page, `btweakz/startpage/`): each theme page offers `btweakz-<slug>-dash.zip`,
  the start-page part's files with that theme's palette.js baked in (`baked: true`, so Dash's top
  palette row says "The theme it came in" instead of "Follow this computer") and a themes.json of
  every theme on the gallery for its drawer. For computers without Btweakz: unzip, Load unpacked.
  With `--site https://…` the build also writes `dash-themes.json` at the top and bakes its address
  into each zip (`themes_url`): the downloaded Dash asks for it whenever its palette opens (at most
  once a minute), keeps the last good list in its storage, and falls back to that, then to its own.
  So a theme approved later shows up without a new download. The server must send
  `Access-Control-Allow-Origin: *` for that one file (an extension page is another origin).
- **Each theme page wears its own theme.** Colours come from `page_colours()`: all from the theme,
  but small text takes the first of the theme's light colours that reaches 4.5:1 on its ground,
  and an accent that can't carry a solid button becomes an outline. Measured on every page
  (2026-12-14): 1,209 text elements, none below WCAG AA.
- **No inline script**: the copy buttons are `static/copy.js`, the Web apps card `static/webapp.js`, so a strict
  Content-Security-Policy (`script-src 'self'`) works. Fonts are served from the site itself.
- **Web apps card**: each shipped web app script (a `@match` of `__BTWEAKZ_MATCH__`, see
  `btweakz/webapps.py`) is baked per theme as `t/<slug>/webapp-<id>.txt` with the blank kept
  (`.txt`, so Tampermonkey doesn't offer the unfilled one). `static/webapp.js` fetches it, fills in
  the reader's address in their browser (the same rules as `webapps.normalise()`), and gives it
  as a download or on the clipboard; those never send the address anywhere. **Install** links
  to the gallery server instead (`/api/webapp/<slug>/<app>/<addresses, base64url>/<name>.user.js`,
  Brent's `gallery-server/share.py`), which fills it in so Tampermonkey's own Install page opens;
  it keeps nothing, and the vhost leaves that path out of the access log. Measured 2026-12-15 on all 17
  pages: the card's text ≥ 4.8:1, the field's border ≥ 4.4:1 (a dimmed placeholder fell to 3.4,
  so it's full colour, italic).
- **Recipes** (`btweakz/recipes/`, the shipped ones, never the builder's own added recipes; plus, with
  `--shared-recipes DIR`, approved shared ones, marked "Shared by <name>", their page named for
  the folder so a friend's `cmus` is `r/cmus-jo/` while its id stays `cmus`) get a
  shelf on the front page and a page each at `r/<id>/`, showing what the recipe does and its whole
  template, with **Get in Btweakz** (`btweakz://recipe/<id>`: the window fetches `r/<id>/<id>.toml`,
  shows everything it writes in the person's colours, and asks) and the `.toml` to download. Every
  theme page has one **Recipes** card: a picker, each recipe filled in with that theme
  (`t/<slug>/recipe-<id>.txt`), Copy or Download (`static/recipe.js` only switches which is shown).
- **Userscripts share one `@name` per site across themes**, so installing another theme's script
  replaces the last one instead of adding a second.
