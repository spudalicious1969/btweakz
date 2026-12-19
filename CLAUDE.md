# Btweakz — notes for an AI helper working on this repo

Btweakz themes a whole GNOME desktop from one base16 palette (Ubuntu and Fedora). People use the
GTK window; the CLI and the Textual app are there for those who like them. The
[README](README.md) is for users, [docs/DEVELOPING.md](docs/DEVELOPING.md) for developers: read
that first, it has the architecture. These are the rules and traps that matter when changing it.

## Rules

- **Never let an AI pick raw colour.** Pillow extracts colour exactly and for free; models
  invent hex. Any model involvement is optional garnish, never in the pipeline.
- **The palette is the currency.** A new app = a new adapter with `NAME`, `targets(slug)`,
  `apply(palette, dry_run)`, registered in `adapters/__init__.py`. Nothing missing is an error:
  return a skip note. An adapter that crashes doesn't stop the apply (it's recorded for
  `btweakz report`), but don't rely on that.
- **The generated marker protects hand-made files.** Never overwrite a file without it.
- **Comments in config files survive.** JSONC and hand-tuned theme files are edited textually
  (`write_wallpaper`, `write_overrides` touch one line or one table). A hand-made theme's
  comments are its reasoning: `to_toml()` would eat them.
- **Shipped themes are read-only once installed.** Anything a person makes or edits goes to
  `~/.local/share/btweakz/themes/` through `library.new_path()` / `library.editable()`.
- **Admin rights only through `admin.run()`**, one script per part, so there's at most one
  password prompt each (pkexec from the window). `BTWEAKZ_ADMIN=pkexec` forces the prompt for
  testing on a box with passwordless sudo.
- **Contrast is reported, never forced.** A theme's colours are the theme. One exception: colours
  `infer.py` INVENTS must read at 2.0:1 on the ground (they're made up, so there's no truth to
  keep); the picture's own and typed ones are never touched.

## Traps

- **The window runs on the system python**, not the venv (PyGObject comes from the distro).
  Nothing in `btweakz/gui/` may import Textual. It changes the desktop only by running
  `bin/btweakz`.
- **Ubuntu 26.04 ships Textual 2.x**; the venv has a newer one. Keep the TUI to old, stable API,
  and test it headless on 2.x (`App.run_test()`).
- **Packaging packs only what git tracks.** `git add` new files before `packaging/build.sh`.
- **Never add a dependency that resolves to a local path**: `uv sync` would fail for everyone
  else. Everything must also exist as a distro package (see the control file and the spec).
- **Test like a stranger**: clean `ubuntu:26.04` / `fedora:45` containers, a non-root user, the
  built package. Screenshots of the window: Xvfb, `GDK_BACKEND=x11 GSK_RENDERER=cairo
  GDK_DEBUG=no-portals`, under `dbus-run-session`, with `HOME`/`XDG_*` pointed at a sandbox.
  Take the capture in a later moment than the change, or GTK hasn't repainted.
- **Look at the pixels.** A toast can hide behind another while every state check passes.
- **GNOME extensions outrank the shell theme**, `!important` included; `shell_theme.py` copies
  the accent rules of enabled extensions into a small companion extension for that reason.
- **yazi renames theme keys between releases and ignores the old ones silently.** After a yazi
  update, diff the flavour's keys against yazi's preset theme.
- **tmux `#()` only runs with a client attached**, and a `#hex` argument must be single-quoted
  or the shell reads it as a comment.
- **Chrome has no reload for a theme**: Load unpacked again, or restart Chrome.
- **"tmux follows the terminal"** (`@btweakz_colours terminal`, `btweakz tmux-follow`, the GUI
  switch): the generated tmux theme holds BOTH colour sets in a `%if`, exact `#hex` and
  numbered `colourN` (`palette.terminal_colour`). The option must sit ABOVE the theme's
  `source-file` line, which `set_follows_terminal` sees to. Numbered colours lean on slots
  16–21 = `EXTRA_FROM_BASE16` (base09, 0F, 01, 02, 04, 06, base16-shell's layout), written by
  the Ghostty adapter and Nexterm's `extendedAnsi` on every apply, switch or no switch: the
  terminal you look FROM needs them, and it may be a computer where tmux never runs.
- **Testing anything that calls `tmux` reaches the live server**, whatever `HOME` says: the
  client follows `$TMUX` (or the default socket). Run such tests with `env -u TMUX
  TMUX_TMPDIR=<scratch>`. (A test with only `HOME` faked once sourced a scratch `.tmux.conf`
  into a working session.)

## Taste

The matcher makes a shortlist; the person's eye decides. Try existing themes before making one.
Theme the thing they love, not what's behind it. A narrow, quiet palette can be exactly right.
