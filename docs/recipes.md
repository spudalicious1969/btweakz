# Recipes: theming an app Btweakz doesn't know

A **recipe** teaches Btweakz a new app without writing any code. It is one small TOML file with the
app's colour settings written out as text, with **blanks** where the colours go. On every apply,
Btweakz fills the blanks from the theme and writes the result where the app reads it.

This page is written so that anyone, or any AI assistant, can write a working recipe from it alone.
If you are an AI writing one for someone: read this whole page, write the file, then run
`btweakz recipe check <file>` and fix whatever it says until it prints `OK`.

## A complete example

This is the cmus recipe that ships with Btweakz (`btweakz/recipes/cmus.toml`), shortened:

```toml
recipe = 1
id = "cmus"
name = "cmus"
what = "A music player in the terminal, for a library of your own files."
kind = "terminal"
by = "Btweakz"
commands = ["cmus"]
packages = { apt = "cmus", dnf = "cmus" }
link = "https://cmus.github.io/#download"

path = "~/.config/cmus/btweakz.theme"
hook = { file = "~/.config/cmus/rc", line = "colorscheme btweakz" }
reload = "cmus"

template = """
# cmus in {{name}}. Written by Btweakz on every apply; edits here are lost.
set color_win_fg=default
set color_win_cur={{accent|ansi}}
set color_win_sel_bg={{base02|ansi}}
set color_statusline_bg={{base01|ansi}}
"""
```

## The keys

| key | needed | what it is |
|---|---|---|
| `recipe` | yes | Always `1`, the first line. |
| `id` | yes | Short and unique: lowercase letters, digits, dashes (`cmus`, `ncspot`). It can't be the name of a part Btweakz already has (`btweakz targets` lists them). |
| `name` | yes | The app's name as people know it. |
| `what` | yes | One plain sentence saying what the app is, for someone who has never heard of it. |
| `kind` | yes | `terminal` (a file on this computer), `copy` (text for an app somewhere else) or `web` (CSS for websites); see below. |
| `template` | yes | The app's colour settings, with blanks. Use a `"""` multi-line string. |
| `by` | no | Who made it. Shown when someone adds it. |
| `commands` | no | Program names; if any is installed, the app counts as "here". Leave it out and the recipe always applies. |
| `packages` | no | `{ apt = "...", dnf = "..." }`: the package that installs the app, so the Apps page can offer **Install**. Name only packages that really exist in that distro's own archive, or in an add-on repository listed in `ADDON_REPOS` in `btweakz/apps.py` (cmus on Fedora lives in RPM Fusion): the page then says so, and Btweakz never turns a repository on for anyone. The page shows the command Install runs (`sudo dnf install cmus`), with a copy button. |
| `link` | no | The app's own install page, offered where there's no package. |
| `path` | terminal | Where the filled-in text is written, starting `~/`. |
| `hook` | no, terminal | `{ file = "~/...", line = "..." }`: one line Btweakz adds to the app's own config, once, if it isn't there, so the app loads the file at `path`. It may only load that file (see the rules below). Never changed or removed afterwards. In a `.toml` config a key may appear only once, so a `key = value` line there **replaces** a top-level line setting the same key (leaf's `theme = "ocean"` becomes `theme = "btweakz"`; the apply says what it was), or goes in above the first `[table]`. |
| `reload` | no, terminal | A name from Btweakz's reload list (below) that tells a running app to pick up the new colours. |
| `filename` | copy | The name the text is downloaded as. |
| `sites` | no, web | Where a web recipe applies: up to 8 addresses, like `["*.reddit.com", "example.com"]` (a leading `*.` covers every subdomain). Leave it out for a web app people run at their own address (a Jellyfin, a Nextcloud): each person says where theirs lives in **Apps… → Web apps**. |

Nothing else is allowed; an unknown key is an error, so typos are caught.

## The blanks

| blank | becomes |
|---|---|
| `{{base0D}}` | `#7aa2f7`: any of `base00` … `base0F` |
| `{{accent}}` | the theme's accent colour (the one it leads with), as `#rrggbb` |
| `{{base0D\|bare}}` | `7aa2f7`, no `#` |
| `{{base0D\|rgb}}` | `122,162,247` |
| `{{base0D\|ansi}}` | `4`: the terminal's own colour number (below) |
| `{{base0D\|mix(base00, 0.3)}}` | 30% of the way from base0D to base00, as `#rrggbb` |
| `{{name}}` | the theme's name (good in a comment) |

What the slots mean (the base16 convention): `base00` the background, `base01` raised panels and
status bars, `base02` selection, `base03` comments and dim text, `base04` secondary text,
`base05` normal text, `base06`/`base07` brighter text; `base08` red, `base09` orange, `base0A`
yellow, `base0B` green, `base0C` cyan, `base0D` blue, `base0E` purple, `base0F` brown. Real
themes don't always keep those hues (a theme's "red" may be pink), so choose by **role**: text on
base05, quiet things on base03/04, the one thing that matters most on `accent`.

### `|ansi`, for apps that only know numbered colours

Many terminal apps (cmus among them) can't take `#rrggbb`, only the terminal's colour numbers 0–255.
Btweakz paints numbers 0–15 with the theme in the terminals it themes, so `|ansi` gives the theme's
**own** number where the colour is one of them: base00 0, base08 1, base0B 2, base0A 3, base0D 4,
base0E 5, base0C 6, base05 7, base03 8, base07 15. The other six (base01, base02, base04, base06,
base09, base0F) have no number of their own and get the **nearest** of the terminal's fixed 256,
which is close but loses some tint. If the app takes hex at all, use hex.

## Kinds

- **terminal**: Btweakz writes `path` on every apply, as part of applying a theme, like any of its
  built-in parts. It joins the Apps page as an ordinary row.
- **copy**: for an app that lives somewhere else (on another computer, or set by pasting). Nothing
  is written here; the text is offered to copy or download (`btweakz recipe show <id>`).
- **web**: CSS for some websites, or for a web app at the person's own address. Btweakz wraps it
  in a site script for Tampermonkey, beside its own (**Apps… → Web apps → Add to browser**). The
  blanks become CSS variables the script fills from this computer's current colours, so a theme
  change shows on the next page load with nothing to reinstall. Only `hex` (the default), `rgb`
  (for `rgba({{base02|rgb}}, 0.6)`) and `mix(...)` work here; `{{name}}`, `|ansi` and `|bare`
  don't. The CSS is added after the site's own, but a site that styles things inline or adds
  its styles late wins anyway: use `!important` where the site fights back.

A small web recipe, whole:

```toml
recipe = 1
id = "example-site"
name = "Example Domain"
what = "The example.com page, in your theme."
kind = "web"
sites = ["example.com"]

template = """
html, body { background: {{base00}} !important; color: {{base05}} !important; }
a { color: {{accent}} !important; }
pre { background: rgba({{base02|rgb}}, 0.6); border: 1px solid {{base0D|mix(base00, 0.5)}}; }
"""
```

Find the site's own colour settings first (many sites keep them in CSS variables: set those, and
the whole site follows), and look at it in one dark and one light theme.

### What a web recipe may not do

CSS can reach out of the page: `url()` loads something from anywhere, and an attribute selector
like `input[value^="a"]` with a background picture can send a page's contents away a letter at a
time. So a web recipe can only **paint**. Btweakz refuses one with `url(`, `@import`,
`@font-face`, `image(`/`image-set(`, `src(`, a backslash (CSS escapes could spell those words
past the check), `<`, or an attribute **value** in a selector (`[hidden]` alone is fine). Since
that's checked mechanically, a shared web recipe only needs a quick look.

## The rules (and why)

A recipe is text, but the app it's written for may **run** that text: a cmus theme is a list of cmus
commands, and cmus can run shell commands. So Btweakz is strict about where a recipe writes:

- `path` and `hook.file` must be under `~/.config/` or `~/.local/share/`.
- Never into places where things run on their own (`~/.config/autostart`, `systemd`, `fish`,
  `environment.d`, `~/.local/share/applications`, …) or Btweakz's own folders; and `path` can't
  be a program file (`.sh`, `.py`, `.desktop`, `.lua`, `.vim`, …).
- Btweakz never overwrites a file it didn't write. If something is already at `path`, the
  recipe is skipped with a note saying so.
- `hook.line` may only **load your own file**: one load word (`source`, `source-file`, `include`,
  `import`, `@import`, `%include`, `colorscheme`, `theme`, `config-file`, `include-file`; written
  `word name` or `word = name`, tmux's `-q` allowed), then the file at `path`, given as that
  path, its file name, or its bare name (`colorscheme btweakz` for `btweakz.theme`), optionally
  in quotes. Nothing else on the line: no `$`, backticks, `;`, `|` or second command (`@import
  "…";` may end in `;`). The hook goes into the app's own config, and many of those run what they
  read (tmux `run-shell`, vim `!`, sway `exec`). A load word your app needs that isn't on the list
  means a change to Btweakz itself (`LOAD_WORDS` in `btweakz/recipes.py`).
- `reload` is a name, never a command. The list today: `cmus`. A new one means a change to
  Btweakz itself (`RELOADS` in `btweakz/recipes.py`).
- **Write your OWN file**, then use `hook` to make the app load it. Don't point `path` at the
  app's main config.
- Adding a recipe someone gave you shows exactly what it will write, and asks first.

Shared recipes are read by a person before anyone else gets them. The mechanical rules catch the
obvious; a person catches the rest.

## Commands

```
btweakz recipe check my-app.toml   # is it right? shows what it writes, filled in
btweakz recipe add my-app.toml     # shows the same, asks, then adds it and applies it
btweakz recipe list                # shipped and added
btweakz recipe show cmus           # the text it writes, in the active theme (--theme to pick)
btweakz recipe remove my-app       # takes away an added recipe and the file it wrote
btweakz recipe share my-app --maker "Your name"   # to the online gallery, read by a person first
btweakz apply <theme> --only cmus  # apply just that one
```

Added recipes live in `~/.local/share/btweakz/recipes/`. Shipped ones are in `btweakz/recipes/`.

On the gallery ([btweakz.spudalicio.us](https://btweakz.spudalicio.us)) every recipe has a page showing everything it writes, and a
**Get in Btweakz** button: a `btweakz://recipe/<id>` link, which opens Btweakz, shows the same in
your colours, and asks before adding it (`btweakz recipe add btweakz://recipe/<id>` does it from the
command line). Each theme's page also has every recipe filled in with that theme, to copy onto a
computer without Btweakz.

## Sharing one

`btweakz recipe share <id or file> --maker "Your name"` sends a recipe you made to the gallery (the
window has a **Share** button on your own recipe's row in **Apps…**). Someone reads it first; once
it's up, it's on the Recipes shelf with your name on it, and nobody gets it unless they choose
**Get in Btweakz**. What the gallery keeps is your recipe written again from what Btweakz read:
the template word for word, comments outside it dropped. Recipes that ship with Btweakz, and ones
you got from the gallery, aren't yours to share.

- **A hidden character is refused** (right-to-left overrides, zero-width marks, other control
  characters besides tab and newline), here and on the gallery: they make text read differently
  than it is, and these get read by a person.
- **A better version of a recipe that ships:** give it the same `id` (and `path`). On a computer
  that gets yours, it stands in for the shipped one; removing it brings that one back. A recipe
  with a different id that writes the same file is refused, since the two would overwrite each
  other on every apply.
- A shared recipe can later be made part of Btweakz itself, so every computer has it without
  asking, like cmus. That's the maintainer's call, one recipe at a time.

## Writing one well

1. Find the app's colour settings: its man page, its docs, or an example theme it ships (cmus keeps
   them in `/usr/share/cmus/`). Use **every** colour setting it has, not just a few, or the
   leftovers keep their old look.
2. Check whether the app takes hex or only numbers (`|ansi`).
3. Find out how the app loads a colour file and when. Many apps remember colours somewhere of
   their own (cmus's autosave), so the `hook` line has to be one the app runs at every start.
4. Map by role: background left as `default` where the app allows it (the terminal is already
   the theme's base00), text base05, dim base03/04, selection base02, panels base01, the
   current or most important thing `accent`, warnings and errors base08.
5. Run `btweakz recipe check`, then apply and **look at the app** in two very different themes,
   one dark and one light.
