# Mattermost — Everforest Dark (soft)

An Everforest Dark **soft** custom theme for Mattermost, built from the real
palette: soft `#333c43` background, warm `#d3c6aa` foreground, green accent,
blue links, and the red/yellow/green status trio where Everforest puts them.

## Apply it

Settings → Display → Theme → **Custom Theme** → **Import Theme Colors**, then
paste the contents of `everforest-dark-soft.json`. Save.

## Gotchas learned the hard way

- **Code blocks only have four themes on this build**: Solarized Dark,
  Solarized Light, GitHub, Monokai. There is no One Dark / Everforest option.
  The JSON sets `solarized_dark` — the only calm *dark* choice. Monokai is
  neon against the fog; the two light themes punch a white slab into a dark app.
- **The import silently drops an unknown `codeTheme`.** If you ever hand-edit
  this to a value the dropdown doesn't list, Mattermost keeps whatever code
  theme was already selected instead of erroring. Set the code theme from the
  **Code Theme** dropdown to be sure it took.
- Syntax highlighting on **already-posted** code blocks doesn't repaint until
  the client re-renders — reload (Ctrl+R) and post a *fresh* snippet to judge
  a code-theme change.

## Sits well with

A foggy grey-green wallpaper — Everforest's own palette family — makes the app
read as part of the desktop rather than a window on top of it.
