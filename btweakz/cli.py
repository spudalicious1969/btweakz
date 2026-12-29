from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import adapters, backup, library
from .hooks import run_post_apply
from .palette import ACTIVE_FILE, BASE16_KEYS, IMAGE_EXTS, Palette, hex_to_rgb, write_wallpaper

# The shipped themes. Only `import` writes here; everything a person makes goes to
# library.USER_DIR, and readers go through library (see library.py).
THEMES_DIR = library.SHIPPED_DIR

# Nexterm library export (see btweakz/exporters/nexterm.py). The JSON is
# bind-mounted into the Nexterm container at /app/dist/terminal-themes.json;
# the manifest is the curation surface (one slug per line).
#
# The default points at this box's layout. Anyone whose Nexterm compose dir lives
# elsewhere sets BTWEAKZ_NEXTERM_DIR (or passes --out/--manifest per invocation).
# See integrations/nexterm/README.md.
NEXTERM_DIR = Path(
    os.environ.get("BTWEAKZ_NEXTERM_DIR", Path.home() / "mine" / "docker" / "nexterm")
).expanduser()
DEFAULT_NEXTERM_OUT = NEXTERM_DIR / "terminal-themes.json"
DEFAULT_NEXTERM_MANIFEST = NEXTERM_DIR / "nexterm-themes.txt"


def _swatch(hex_color: str, width: int = 4) -> str:
    r, g, b = hex_to_rgb(hex_color)
    return f"\x1b[48;2;{r};{g};{b}m{' ' * width}\x1b[0m"


def _load_palette(name: str) -> Palette:
    """Forgiving lookup. Accepts the slug as-is, the display name with
    spaces/casing, hyphens vs spaces, and matches against either the
    filename stem or the palette's display name."""
    direct = library.find(name)
    if direct is not None:
        return Palette.from_toml(direct)

    def norm(s: str) -> str:
        return "".join(c if c.isalnum() else "-" for c in s.lower()).strip("-").replace("--", "-")

    needle = norm(name)
    fallback_match: Path | None = None
    for f in library.files():
        if norm(f.stem) == needle:
            return Palette.from_toml(f)
        # Also accept matching the display name (from the [meta] block).
        if fallback_match is None:
            try:
                p = Palette.from_toml(f)
            except Exception:
                continue
            if norm(p.name) == needle:
                fallback_match = f
    if fallback_match is not None:
        return Palette.from_toml(fallback_match)
    raise SystemExit(
        f"theme '{name}' not found\n"
        f"  (try `./bin/btweakz list` to see all slugs)"
    )


def cmd_list(args):
    files = library.files()
    if not files:
        print(f"No themes in {THEMES_DIR} or {library.USER_DIR}.")
        return
    print(f"  {'Theme':<22} Preview                              Description")
    print("  " + "-" * 78)
    for f in files:
        try:
            p = Palette.from_toml(f)
        except Exception as e:
            print(f"  {f.stem:<22} (parse error: {e})")
            continue
        swatch = "".join(_swatch(p.hex(k), width=2) for k in BASE16_KEYS)
        desc = p.description or ""
        print(f"  {p.name:<22} {swatch}  {desc}")


def cmd_show(args):
    p = _load_palette(args.theme)
    print(f"Theme: {p.name}")
    if p.description:
        print(f"  {p.description}")
    print()
    for k in BASE16_KEYS:
        print(f"  {k}  {_swatch(p.hex(k), width=6)}  {p.hex(k)}")
    print()
    print("ANSI mapping:")
    for i, h in enumerate(p.ansi()):
        label = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white",
                 "br.black", "br.red", "br.green", "br.yellow", "br.blue", "br.magenta",
                 "br.cyan", "br.white"][i]
        print(f"  {i:>2}  {_swatch(h, width=4)}  {h}  {label}")


def cmd_targets(args):
    print("Available adapters:")
    for name in adapters.available():
        mod = adapters.get(name)
        files = mod.targets()
        print(f"  {name:<10} -> {', '.join(str(f) for f in files)}")


def _resolve_adapters(only: str | None) -> list:
    if only is None:
        return [adapters.get(n) for n in adapters.available()]
    requested = [s.strip() for s in only.split(",") if s.strip()]
    mods = []
    for r in requested:
        m = adapters.get(r)
        if m is None:
            raise SystemExit(
                f"unknown adapter '{r}'. Available: {', '.join(adapters.available())}"
            )
        mods.append(m)
    return mods


def _dry_status(mod, palette: Palette) -> dict:
    try:
        r = mod.apply(palette, dry_run=True)
    except Exception as e:
        return {"name": mod.NAME, "status": "problem", "detail": str(e)}
    note = str(r.get("note", ""))
    if r.get("skipped") or note.startswith("skipped"):
        return {"name": mod.NAME, "status": "skipped",
                "detail": str(r.get("skipped") or note.removeprefix("skipped").lstrip(" —-"))}
    return {"name": mod.NAME, "status": "change", "detail": ""}


def cmd_apply(args):
    p = _load_palette(args.theme)
    mods = _resolve_adapters(args.only)

    if args.dry_run and args.json:
        print(json.dumps([_dry_status(m, p) for m in mods]))
        return

    if args.dry_run:
        print(f"[dry-run] apply '{p.name}' to: {', '.join(m.NAME for m in mods)}\n")
        for m in mods:
            r = m.apply(p, dry_run=True)
            print(f"[{m.NAME}]")
            for k, v in r.items():
                if k == "preview":
                    print("  preview:")
                    for line in str(v).splitlines():
                        print(f"    {line}")
                else:
                    print(f"  {k}: {v}")
            print()
        return

    from . import report
    print(f"Applying '{p.name}' to: {', '.join(m.NAME for m in mods)}\n")
    log = []
    for m in mods:
        # One broken part must not cost the rest of the chain: record it and carry on.
        try:
            result = m.apply(p, dry_run=False)
        except Exception as e:
            log.append(report.failure(m.NAME, e))
            print(f"[{m.NAME}] FAILED: {log[-1]['detail']}")
            continue
        skipped = f"skipped: {result['skipped']}" if result.get("skipped") else "applied"
        note = str(result.get("note", ""))
        log.append({"name": m.NAME,
                    "status": "skipped" if result.get("skipped") or note.startswith("skipped") else "applied",
                    "detail": str(result.get("skipped") or note)})
        print(f"[{m.NAME}] {result.get('config_set', skipped)}")
        for k in ("wrote", "wctheme_out", "note"):
            if k in result and result[k]:
                v = result[k]
                if isinstance(v, list):
                    for item in v:
                        print(f"  wrote {item}")
                else:
                    print(f"  {k}: {v}")
        if result.get("wctheme_err"):
            print(f"  ! wctheme stderr: {result['wctheme_err']}")
    print()
    hook = run_post_apply(p, [m.NAME for m in mods] if args.only else None)
    if hook:
        print(f"[post-apply] {hook}\n")
    report.record_apply(p, log, hook, [m.NAME for m in mods] if args.only else None)
    failed = [r["name"] for r in log if r["status"] == "failed"]
    if failed:
        print(f"Done, but {len(failed)} part(s) failed: {', '.join(failed)}. "
              "`btweakz report` has the details.")
        sys.exit(1)
    print("Done. (restart apps to see changes)")


def cmd_report(args):
    from . import report
    print(report.build(), end="")


def cmd_save(args):
    if not ACTIVE_FILE.exists():
        print("No active theme yet. Apply one first.")
        sys.exit(1)
    p = _load_palette(ACTIVE_FILE.read_text().strip())
    files = [f for name in adapters.available() for f in adapters.get(name).targets(p.slug)]
    backup.save(files, p.slug, p.name)
    print(f"Known good saved: {p.name}")


def cmd_restore(args):
    if backup.known_good() is None:
        print("Nothing saved yet. `btweakz save` makes a known good.")
        sys.exit(1)
    slug = backup.restore()
    print(f"Restored known good files, re-applying {slug}\n")
    cmd_apply(argparse.Namespace(theme=slug, only=None, dry_run=False, json=False))


def cmd_tmux_follow(args):
    from .adapters import tmux
    if args.state:
        try:
            tmux.set_follows_terminal(args.state == "on")
        except OSError as err:   # read-only, or owned by a dotfile manager (#10): untouched
            print(f"Couldn't change {tmux.TMUX_CONF}: {err.strerror or err}", file=sys.stderr)
            sys.exit(1)
    if tmux.follows_terminal():
        print("On: tmux's bar uses the terminal's numbered colours, so over SSH it wears the theme\n"
              "of the computer you're looking from. That terminal needs colours 16-21: Ghostty or\n"
              "Nexterm themed by Btweakz have them; others show parts of the bar in blue.")
    else:
        print("Off: tmux's bar shows this computer's theme on every screen.")


def cmd_firefox_tab(args):
    from . import admin
    from .adapters import firefox
    if args.state == "on":
        try:
            shows = firefox.turn_on(_preview_palette(None))
        except (admin.AdminError, OSError) as err:
            print(err, file=sys.stderr)
            sys.exit(1)
        print(f"{shows} is Firefox's new tab and home page. Close Firefox and open it again to see it.")
    elif args.state == "off":
        firefox.turn_off()
        print("Firefox has its own new tab back, the next time it starts.")
    else:
        print("On: Firefox's new tab is Btweakz's start page." if firefox.tab_on()
              else "Off: Firefox has its own new tab. Turn it on with: btweakz firefox-tab on")


def cmd_wallpaper(args):
    p = _load_palette(args.theme)
    if args.clear:
        write_wallpaper(library.editable(p.slug), None)
        print(f"{p.name}: no wallpaper. Applying it will leave your desktop alone.")
    elif args.image:
        image = Path(args.image).expanduser().resolve()
        if not image.is_file():
            print(f"Image not found: {image}")
            sys.exit(1)
        if image.suffix.lower() not in IMAGE_EXTS:
            print(f"Not an image: {image.name} (expected {', '.join(sorted(IMAGE_EXTS))})")
            sys.exit(1)
        write_wallpaper(library.editable(p.slug), str(image))
        print(f"{p.name}: wallpaper is {image}\nApply with: btweakz apply {p.slug}")
    elif (pic := p.wallpaper_path()) is not None:
        print(f"{p.name}: {pic}")
    elif p.wallpaper:
        print(f"{p.name}: {p.wallpaper}  (file is missing)")
    else:
        print(f"{p.name}: no wallpaper")


def cmd_share(args):
    from . import online as share
    p = _load_palette(args.theme)
    if args.dry_run:
        data, pic = share.picture_bytes(p) if not args.no_picture else (None, "left out")
        print(f"Would share {p.name} as {args.maker!r} to {share.GALLERY}\n  picture: {pic}\n  theme, as sent:")
        text = share.theme_text(library.find(p.slug), p.slug, data is not None)
        print("".join(f"    {line}\n" for line in text.splitlines()), end="")
        return
    try:
        answer = share.share(p.slug, args.maker, args.credit or "", not args.no_picture)
    except share.ShareError as err:
        print(err, file=sys.stderr)
        sys.exit(1)
    print(answer.get("message") or "Sent.")


def cmd_browse(args):
    from . import online
    try:
        themes = online.listing()
    except online.ShareError as err:
        print(err, file=sys.stderr)
        sys.exit(1)
    if args.json:
        print(json.dumps(themes, indent=1))
        return
    for shelf, title in (("shared", "Shared by friends"), ("starter", "Starters")):
        rows = [t for t in themes if (t.get("shelf") == "shared") == (shelf == "shared")]
        print(f"{title}:")
        if not rows:
            print("  (nothing yet)")
        for t in rows:
            by = f"  by {t['by']}" if t.get("by") else ""
            strip = "".join(_swatch(t["colors"][k], 2) for k in BASE16_KEYS if k in t.get("colors", {}))
            print(f"  {strip}  {t['slug']:<28} {t['name']}{by}{'   (you have it)' if t['have'] else ''}")
    print(f"\nGet one with: btweakz get <theme>     Pages: {online.GALLERY}")


def cmd_get(args):
    from . import online
    try:
        p = online.get(args.theme)
    except online.ShareError as err:
        print(err, file=sys.stderr)
        sys.exit(1)
    pic = p.wallpaper_path()
    print(f"{p.name} is yours{', with its picture' if pic else ''}. Apply it with: btweakz apply {p.slug}")


def _preview_palette(theme: str | None) -> Palette:
    if theme:
        return _load_palette(theme)
    if ACTIVE_FILE.exists():
        return _load_palette(ACTIVE_FILE.read_text().strip())
    return Palette.from_toml(library.files()[0])


def cmd_homepage(args):
    """Homepages: a whole start page in HTML and CSS, the new tab instead of Dash (docs/homepages.md)."""
    from . import homepages
    from .adapters import startpage

    def show_new_tab():
        from .adapters import firefox
        in_firefox = firefox.refresh_tab(_preview_palette(None))
        if in_firefox and not (startpage.OUT_DIR / "manifest.json").is_file():
            print(f"Your new tab is now {in_firefox}. Open a new tab to see it.")
        elif (startpage.OUT_DIR / "manifest.json").is_file():
            shows = startpage.write_page()
            print(f"Your new tab is now {shows}. Open a new tab to see it.")
        else:
            print("Btweakz hasn't written the start page on this computer yet (it needs Chrome or "
                  "Chromium, or Firefox with `btweakz firefox-tab on`); the choice is kept for when it does.")

    if args.action == "list":
        cur = homepages.current()
        print(f"  {'*' if cur == 'dash' else ' '} dash{'':<22} Dash, the start page Btweakz ships")
        for h in homepages.installed():
            print(f"  {'*' if cur == h.id else ' '} {h.id:<26} {h.name}")
        print(f"\n* = your new tab. Homepages live in {homepages.HOME_DIR}; docs/homepages.md says how to make one.")
        return
    if not args.target:
        sys.exit(f"`btweakz homepage {args.action}` needs a {'folder' if args.action in ('check', 'add') else 'homepage id'}")
    if args.action in ("check", "add"):
        try:
            hp = (homepages.fetch_link(args.target) if homepages.is_link(args.target)
                  else homepages.check(Path(args.target).expanduser()))
        except homepages.HomepageError as e:
            print("Not a usable homepage:\n  " + "\n  ".join(e.problems), file=sys.stderr)
            sys.exit(1)
        if args.name:
            hp.id = homepages.slugify(args.name)
        if args.action == "check":
            pics = [n for n in hp.files if n.lower().endswith(homepages.PICTURES)]
            print(f"OK: {hp.name} (id {hp.id}): {len(hp.files)} files, {len(pics)} pictures. "
                  "HTML and CSS only; nothing in it can run.")
            return
        try:
            homepages.add(hp, replace=args.replace)
        except homepages.HomepageError as e:
            sys.exit(str(e))
        print(f"Added {hp.name} as {hp.id}. Make it your new tab with: btweakz homepage use {hp.id}")
        return
    if args.action == "use":
        try:
            homepages.use(args.target)
        except homepages.HomepageError as e:
            sys.exit(str(e))
        show_new_tab()
        return
    if args.action == "share":
        from . import online
        hp = homepages.find(args.target)
        if hp is None:
            sys.exit(f"no homepage called {args.target} (`btweakz homepage` lists them)")
        if not args.maker:
            sys.exit("Say what name to show with it: --maker \"Your Name\"")
        try:
            said = homepages.share(hp, args.maker)
        except online.ShareError as e:
            sys.exit(str(e))
        print(said.get("message") or "Sent.")
        return
    if args.action == "remove":
        if args.target == "dash":
            sys.exit("Dash ships with Btweakz; it can't be removed (pick another homepage with `use`)")
        was = homepages.current() == args.target
        try:
            homepages.remove(args.target)
        except homepages.HomepageError as e:
            sys.exit(str(e))
        print(f"Removed {args.target}.")
        if was:
            show_new_tab()


def cmd_recipe(args):
    from . import recipes
    if args.action == "list":
        for r in recipes.all_recipes():
            where = (r.path if r.kind == "terminal" else f"copy: {r.filename}" if r.kind == "copy"
                     else "web: " + (", ".join(x.removeprefix("https://") for x in r.sites) or "your own address"))
            print(f"  {r.id:<16} {('added' if r.own else 'ships'):<6} {r.kind:<9} {where}")
        print(f"\nAdded recipes live in {recipes.USER_DIR}. docs/recipes.md says how to write one.")
        return
    if not args.target:
        sys.exit(f"`btweakz recipe {args.action}` needs a {'file' if args.action in ('check', 'add') else 'recipe id'}")
    if args.action == "check":
        if recipes.is_link(args.target):
            try:
                args.target = str(recipes.fetch_link(args.target))
            except recipes.RecipeError as e:
                sys.exit(str(e))
        try:
            r = recipes.check(Path(args.target))
        except recipes.RecipeError as e:
            print(f"Not a usable recipe: {e}", file=sys.stderr)
            sys.exit(1)
        if recipes.builtin_clash(r.id):
            print(f"Readable, but Btweakz has a built-in `{r.id}`: give the recipe another id.", file=sys.stderr)
            sys.exit(1)
        print(f"OK: {r.name} ({r.kind}). Here is what it does with {(_preview_palette(args.theme)).name}:\n")
        print(recipes.preview(r, _preview_palette(args.theme)))
        return
    if args.action == "add":
        if recipes.is_link(args.target):
            try:
                args.target = str(recipes.fetch_link(args.target))
            except recipes.RecipeError as e:
                sys.exit(str(e))
        try:
            r = recipes.check(Path(args.target))
        except recipes.RecipeError as e:
            print(f"Not a usable recipe: {e}", file=sys.stderr)
            sys.exit(1)
        if recipes.same_as_here(r):
            print(f"You already have the {r.name} recipe, exactly this one.")
            return
        print(recipes.preview(r, _preview_palette(args.theme)))
        if not args.yes:
            if not sys.stdin.isatty():
                sys.exit("\nNot added: say --yes to add it without being asked.")
            if input("\nAdd it? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Not added.")
                return
        try:
            dest = recipes.add(Path(args.target))
        except recipes.RecipeError as e:
            sys.exit(str(e))
        print(f"Added: {dest}")
        if ACTIVE_FILE.exists() and r.kind == "terminal":
            args2 = argparse.Namespace(theme=ACTIVE_FILE.read_text().strip(), only=r.id, dry_run=False, json=False)
            cmd_apply(args2)
        if r.kind == "web":
            if ACTIVE_FILE.exists():
                cmd_apply(argparse.Namespace(theme=ACTIVE_FILE.read_text().strip(), only="websites",
                                             dry_run=False, json=False))
            if r.sites:
                print(f"Next: add it to your browser: btweakz webapps open {r.id}  (or Apps… → Web apps)")
            else:
                print(f"Next: say where yours lives: btweakz webapps open {r.id} <address>  (or Apps… → Web apps)")
        return
    if args.action == "show":
        r = recipes.find(args.target)
        if r is None:
            sys.exit(f"no recipe called '{args.target}' (see `btweakz recipe list`)")
        print(recipes.render(r, _preview_palette(args.theme)), end="")
        return
    if args.action == "share":
        from . import online
        r = recipes.find(args.target) if recipes.ID_RE.match(args.target) and not Path(args.target).exists() else None
        if r is None:
            try:
                r = recipes.check(Path(args.target))
            except recipes.RecipeError as e:
                sys.exit(f"Not a usable recipe: {e}")
        elif not r.own:
            sys.exit(f"The {r.name} recipe comes with Btweakz; it's on the gallery already.")
        elif not recipes.can_share(r):
            sys.exit(f"You got the {r.name} recipe from the gallery, so it's there already.")
        if not args.maker:
            sys.exit("Say what name to show with it: --maker NAME")
        if args.dry_run:
            print(f"Would share the {r.name} recipe ({r.kind}) as {args.maker!r} to {online.GALLERY}. "
                  "Someone reads it before it's on the gallery.")
            return
        try:
            answer = online.share_recipe(r.source.read_text(), args.maker)
        except online.ShareError as err:
            print(err, file=sys.stderr)
            sys.exit(1)
        print(answer.get("message") or "Sent.")
        return
    if args.action == "remove":
        try:
            for f in recipes.remove(args.target):
                print(f"removed {f}")
        except recipes.RecipeError as e:
            sys.exit(str(e))


def cmd_webapps(args):
    from . import webapps
    if args.action == "list":
        rows = webapps.survey()
        if args.json:
            print(json.dumps({"tampermonkey": webapps.tampermonkey(), "firefox": webapps.firefox_extension(),
                              "scripts": rows}, indent=1))
            return
        tm = webapps.tampermonkey()
        ff = webapps.firefox_extension()
        if tm is not None or ff is None:
            print("Chrome: " + ("Tampermonkey installed" if tm else f"no Tampermonkey; get it at {webapps.TAMPERMONKEY_LINK}"))
        if ff is not None:
            print("Firefox: " + (f"{ff} installed" if ff else f"no Violentmonkey; get it at {webapps.VIOLENTMONKEY_LINK}"))
        for r in rows:
            where = (", ".join(r["addresses"]) or "needs your address") if r["addressed"] else r["site"] or ""
            print(f"  {r['id']:<12} {r['name']:<16} {where}")
            if r["script"]:
                print(f"  {'':<12} {'':<16} file://{r['script']}")
            if r["firefox"] == "behind":
                print(f"  {'':<12} {'':<16} Firefox has older colours: btweakz webapps open {r['id']} --browser firefox")
        return

    script = webapps.find(args.script or "")
    if script is None:
        sys.exit(f"no site script called '{args.script}' (see `btweakz webapps`)")
    if args.action == "set" or (args.action == "open" and args.address):
        if not script.addressed:
            sys.exit(f"{script.name} always goes to {script.site}; it has no address to set")
        try:
            now = webapps.set_addresses(script.id, args.address)
        except webapps.AddressError as e:
            sys.exit(f"Not saved: {e}")
        print(f"{script.name}: " + (", ".join(now) if now else "address forgotten"))
    # Write it (or take it away) for the current theme now, rather than at the next apply.
    if ACTIVE_FILE.exists():
        cmd_apply(argparse.Namespace(theme=ACTIVE_FILE.read_text().strip(), only="websites",
                                     dry_run=False, json=False))
    if args.action == "open":
        if not script.out.exists():
            sys.exit(f"{script.name} isn't written yet: "
                     + (f"give it an address first (`btweakz webapps set {script.id} <address>`)"
                        if script.addressed else "apply a theme first"))
        firefox = args.browser == "firefox" or (args.browser is None and webapps.default_is_firefox())
        try:
            if firefox:
                browser = webapps.open_in_firefox(script, _load_palette(ACTIVE_FILE.read_text().strip()))
            else:
                browser = webapps.open_in_browser(script.out)
        except OSError as e:
            sys.exit(str(e))
        print(f"Opened {script.name} in {browser}: press Install there."
              + (" Its colours are this theme's: after changing theme, add it again." if firefox else ""))


def cmd_apps(args):
    from . import apps
    if args.action == "list":
        rows = apps.survey()
        if args.json:
            print(json.dumps(rows, indent=1))
            return
        label = {"here": "have it", "off": "installed, off", "next-login": "on at next login", "missing": "-"}
        for group in apps.GROUPS:
            print(f"{group}:")
            for r in (r for r in rows if r["group"] == group):
                get = ""
                if r["state"] == "missing":
                    get = (f"btweakz apps install {r['id']}  (or: {r['command']})" if r["how"] == "install"
                           else r["link"] or "")
                    if r["how"] == "install" and r["needs"]:
                        get += f"  needs {r['needs'][0]}: {r['needs'][1]}"
                elif r["state"] == "off":
                    get = f"btweakz apps on {r['id']}"
                print(f"  {r['name']:<20} {label[r['state']]:<17} {get}")
        return

    app = apps.find(args.app or "")
    if app is None:
        sys.exit(f"no app called '{args.app}' (see `btweakz apps`)")
    try:
        if args.action == "install":
            print(apps.install(app)[-2000:], end="")
            print(f"{app.name} is installed.")
    except apps.AppsError as err:
        print(err, file=sys.stderr)
        sys.exit(1)
    if app.id == "spotify":                 # its own Turn on: Spicetify is told to wear the theme
        from .adapters import spotify
        if not ACTIVE_FILE.exists():
            sys.exit("Apply a theme first, then turn on Spotify.")
        try:
            print(spotify.choose(_load_palette(ACTIVE_FILE.read_text().strip()), args.unlock))
        except spotify.SpotifyError as err:
            sys.exit(str(err))
        return
    if app.extension:
        try:
            now = apps.turn_on(app)
        except apps.AppsError as err:
            print(err, file=sys.stderr)
            sys.exit(1)
        # A just-installed extension is only seen by GNOME Shell after logging back in (Wayland).
        print(f"{app.name} is on." if now else f"{app.name} turns on at your next login.")
    # The new app wears the current theme now, rather than at the next apply.
    if app.adapter and ACTIVE_FILE.exists():
        active = ACTIVE_FILE.read_text().strip()
        print(f"Putting {active} on it:")
        try:
            cmd_apply(argparse.Namespace(theme=active, only=app.adapter, dry_run=False, json=False))
        except SystemExit as e:
            if e.code:
                print("Installed, but theming it failed; `btweakz report` has the details.")


def cmd_pack(args):
    from . import bundle
    p = _load_palette(args.theme)
    out = Path(args.out).expanduser() if args.out else Path.cwd() / f"{p.slug}{bundle.EXT}"
    if out.is_dir():
        out = out / f"{p.slug}{bundle.EXT}"
    out.write_bytes(bundle.pack(p, by=args.by or ""))
    print(f"Wrote {out}. Anyone with Btweakz can open it to add {p.name}.")


def cmd_add(args):
    from . import bundle
    try:
        b = bundle.load(args.file)
        same = bundle.have(b)
        repair = bundle.lost_picture(b, same)
        offer = not repair and bundle.missing_picture(b, same)
        slug = bundle.add(b, take_picture=args.with_picture)
    except bundle.BundleError as err:
        print(err, file=sys.stderr)
        sys.exit(1)
    p = Palette.from_toml(library.find(slug))
    if repair:
        print(f"You already have {p.name} ({slug}). It had lost its picture; it has it back.")
    elif offer and args.with_picture:
        print(f"You already have {p.name} ({slug}). It now has {_whose(b)} picture.")
    elif offer:
        print(f"You already have {p.name} ({slug}), without a picture. This file brings one "
              f"({_whose(b)}), not necessarily the theme's own.\n"
              f"To add it: btweakz add {args.file} --with-picture")
    elif same:
        print(f"You already have {p.name} ({slug}).")
    else:
        print(f"Added {p.name} ({slug}){', with its picture' if b.picture else ''}.")
    if args.apply:
        cmd_apply(argparse.Namespace(theme=slug, only=None, dry_run=False, json=False))
    elif not same:
        print(f"Apply it with: btweakz apply {slug}")


def _whose(b) -> str:
    return f"{b.by}'s" if b.by else "the sender's"


def cmd_gui(args):
    root = Path(__file__).resolve().parent.parent
    if args.install:
        if Path("/usr/share/applications/us.spudalicio.btweakz.desktop").exists():
            print("Btweakz is installed as a package, so it's already in your app grid.")
            return
        apps = Path.home() / ".local/share/applications"
        icons = Path.home() / ".local/share/icons/hicolor/scalable/apps"
        apps.mkdir(parents=True, exist_ok=True)
        icons.mkdir(parents=True, exist_ok=True)
        shutil.copy(root / "btweakz/gui/icon.svg", icons / "us.spudalicio.btweakz.svg")
        (apps / "us.spudalicio.btweakz.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=btweakz\nComment=Browse and apply colour schemes\n"
            f"Exec={root}/bin/btweakz gui %U\nIcon=us.spudalicio.btweakz\n"
            "MimeType=application/x-btweakz;x-scheme-handler/btweakz;\n"
            "Terminal=false\nCategories=Settings;DesktopSettings;\nStartupWMClass=us.spudalicio.btweakz\n")
        # .btweakz files and btweakz:// links open here, as the packages arrange system-wide.
        mime = Path.home() / ".local/share/mime"
        (mime / "packages").mkdir(parents=True, exist_ok=True)
        shutil.copy(root / "packaging/us.spudalicio.btweakz.mime.xml", mime / "packages/us.spudalicio.btweakz.xml")
        for cmd in (["update-mime-database", str(mime)], ["update-desktop-database", str(apps)]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, capture_output=True)
        if shutil.which("xdg-mime"):
            subprocess.run(["xdg-mime", "default", "us.spudalicio.btweakz.desktop", "x-scheme-handler/btweakz"],
                           capture_output=True)
        print("Installed btweakz in your app grid; .btweakz files and btweakz:// links open in it.")
        return
    # PyGObject comes from apt, so the GUI runs on the system python, not the venv.
    python = shutil.which("python3", path="/usr/bin:/bin")
    probe = "import gi; gi.require_version('Gtk', '4.0'); gi.require_version('Adw', '1')"
    if not python or subprocess.run([python, "-c", probe], capture_output=True).returncode:
        print("The GUI needs GTK4 and libadwaita for the system python:\n"
              "  sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1")
        sys.exit(1)
    os.execve(python, [python, "-P", "-m", "btweakz.gui", *args.open], {**os.environ, "PYTHONPATH": str(root)})


def _unreadable(image_path: Path, err: Exception):
    """A picture match/build/from-wallpaper can't use: one line on stderr, exit 1 (#12)."""
    from PIL import Image
    from .pictures import NotAPicture
    if isinstance(err, NotAPicture):
        why = str(err)
    elif isinstance(err, Image.DecompressionBombError):
        why = f"{image_path.name} is too big for Btweakz to open safely (far more pixels than any screen)"
    elif isinstance(err, subprocess.CalledProcessError):
        why = f"{image_path.name} looks like an AVIF, but ImageMagick couldn't read it"
    else:
        why = f"{image_path.name} couldn't be read: {err}"
    print(why, file=sys.stderr)
    sys.exit(1)


def _picture_errors():
    """What reading a broken picture can raise. OSError covers a truncated file (Pillow)."""
    from PIL import Image
    from .pictures import NotAPicture
    return (NotAPicture, Image.DecompressionBombError, subprocess.CalledProcessError, OSError)


def cmd_match(args):
    import json
    from . import match
    image_path = Path(args.image).expanduser().resolve()
    if not image_path.exists():
        print(f"Image not found: {image_path}")
        sys.exit(1)
    try:
        pic = match.read_picture(image_path, keep_dark=args.keep_dark)
    except _picture_errors() as err:
        _unreadable(image_path, err)
    rows = match.rank(pic, match.load_themes(library.files()))[: args.top]

    if args.json:
        print(json.dumps({
            "picture": [{"hex": s.hex, "share": round(s.share, 4)} for s in pic.colours],
            "ground": pic.ground.hex,
            "dark": pic.dark,
            "matches": [{
                "slug": m.slug, "name": m.palette.name, "hits": m.hits, "of": m.of,
                "closeness": round(m.closeness, 4),
                "carried": [{"picture": s.hex, "slot": slot, "theme": m.palette.colors[slot],
                             "distance": round(d, 4)} for s, slot, d in m.carried],
            } for m in rows],
        }, indent=2))
        return

    print(f"{image_path.name}{'  (kept dark)' if args.keep_dark else ''}")
    print("  its colours:  " + " ".join(_swatch(s.hex, 3) for s in pic.colours) + "\n")
    for m in rows:
        # Each picture colour above the theme's nearest one: you see what was carried.
        theirs = " ".join(_swatch(m.palette.colors[slot], 3) if d < match.HIT else "   "
                          for _, slot, d in m.carried)
        print(f"  {m.hits}/{m.of}  {theirs}  {m.palette.name}  ({m.slug})")
    if not rows:
        print("  No theme of the right kind (dark/light). Try --keep-dark.")


def cmd_build(args):
    from . import build
    image_path = Path(args.image).expanduser().resolve()
    if not image_path.exists():
        print(f"Image not found: {image_path}")
        sys.exit(1)
    if args.dot:
        dots = []
        for spec in args.dot:
            try:
                role, xy = spec.split(":", 1)
                pinned = xy.endswith("!")
                x, y = (float(v) for v in xy.rstrip("!").split(","))
            except ValueError:
                print(f"Can't read --dot {spec!r}; write it as role:x,y (e.g. accent:0.4,0.6, "
                      "with ! after it to pin that accent)")
                sys.exit(2)
            dots.append(build.Dot(role, x, y, pinned=pinned))
    else:
        try:
            dots = build.auto_dots(image_path, keep_dark=not args.keep_light)
        except _picture_errors() as err:
            _unreadable(image_path, err)
    name = args.name or image_path.stem.replace("-", " ").replace("_", " ").title()
    typed = {}
    for spec in args.set or []:
        slot, _, value = spec.partition("=")
        slot = slot.strip()
        value = value.strip() if value.strip().startswith("#") else "#" + value.strip()
        if slot not in BASE16_KEYS or len(value) != 7:
            print(f"Can't read --set {spec!r}; write it as base0B=#88aa55")
            sys.exit(2)
        typed[slot] = value.lower()
    try:
        b = build.build(image_path, dots, name=name, slug=args.slug, typed=typed)
    except _picture_errors() as err:   # before ValueError: NotAPicture is one
        _unreadable(image_path, err)
    except ValueError as e:
        print(e)
        sys.exit(2)
    p = b.palette

    print(f"{p.name}  ({p.slug})  from {image_path.name}\n")
    for k in BASE16_KEYS:
        note = b.notes.get(k, "")
        ratio = f"{b.contrast[k]:4.1f}:1" if k in b.contrast else "      "
        print(f"  {k}  {_swatch(p.colors[k], width=6)}  {p.colors[k]}  {ratio}  {note}")
    print("\n  dots: " + " ".join(f"{d.role}:{d.x:.3f},{d.y:.3f}{'!' if d.pinned else ''}" for d in dots))
    for w in b.warnings:
        print(f"  ⚠ {w}")

    if args.save:
        out = library.new_path(p.slug)
        if library.exists(p.slug) and not args.force:
            print(f"\nThere's already a theme called {p.slug}; pick another --name/--slug "
                  "(or --force to replace it, comments and all)")
            sys.exit(1)
        out.write_text(build.to_toml(b))
        library.changed()
        print(f"\nSaved to {out}\nApply with: btweakz apply {p.slug}")
    else:
        print("\n(preview only; pass --save to write it. Move a dot by passing every --dot by hand)")


def cmd_from_wallpaper(args):
    from .sources import wallpaper
    image_path = Path(args.image).expanduser().resolve()
    if not image_path.exists():
        print(f"Image not found: {image_path}")
        sys.exit(1)
    try:
        palette = wallpaper.extract_palette(image_path, name=args.name, slug=args.slug)
    except _picture_errors() as err:
        _unreadable(image_path, err)

    print(f"Extracted palette from {image_path.name}")
    print(f"  name: {palette.name}    slug: {palette.slug}\n")
    for k in BASE16_KEYS:
        hex_val = palette.colors[k]
        print(f"  {k}  {_swatch(hex_val, width=6)}  {hex_val}")

    if args.save:
        wanted = palette.slug
        out = wallpaper.save_palette(palette, library.USER_DIR)
        if palette.slug != wanted:
            print(f"\nThere's already a theme called {wanted}, so this one is {palette.slug}.")
        library.changed()
        print(f"\nSaved to {out}")
        print(f"Apply with: btweakz apply {palette.slug}")
    else:
        print(f"\n(preview only — pass --save to keep it as {palette.slug})")


def cmd_find_wallpaper(args):
    from .sources import wallhaven
    palette = _load_palette(args.theme)

    slot = wallhaven.representative_slot(palette)
    src_hex = palette.colors[slot]
    color_name, color_hex = wallhaven.nearest_wallhaven_color(src_hex)

    print(f"Theme: {palette.name}    slug: {palette.slug}")
    print(f"  representative slot: {slot} = {src_hex}")
    print(f"  nearest wallhaven color: {color_name} (#{color_hex})\n")

    # Categories bitmask: general / anime / people
    g = "0" if args.no_general else "1"
    a = "0" if args.no_anime else "1"
    p = "0" if args.no_people else "1"
    cats = g + a + p
    if cats == "000":
        print("All categories excluded — nothing to search for.")
        sys.exit(1)

    try:
        result = wallhaven.search(color_hex, categories=cats)
    except RuntimeError as e:
        print(f"Search failed: {e}")
        sys.exit(1)

    data = result.get("data", [])
    if not data:
        print("No results.")
        return

    n = min(args.n, len(data))
    print(f"Top {n} results (sorted by favorites):\n")
    for i, w in enumerate(data[:n], 1):
        wid = w.get("id", "")
        res = w.get("resolution", "")
        cat = w.get("category", "")
        url = w.get("url", "")
        thumb = w.get("thumbs", {}).get("large", "")
        print(f"  {i:2d}. {wid:10}  {res:11}  [{cat}]")
        print(f"      {url}")
        if thumb:
            print(f"      thumb: {thumb}")
        print()

    print(f"Browse all in a browser:\n  {wallhaven.browse_url(color_hex)}")

    if args.open and data:
        import webbrowser
        first_url = data[0].get("url", "")
        if first_url:
            webbrowser.open(first_url)
            print(f"\nOpened {first_url}")


def cmd_from_prompt(args):
    from .sources import ollama
    try:
        palette = ollama.generate_palette(
            args.prompt,
            model=args.model,
            host=args.host,
            name=args.name,
            slug=args.slug,
            timeout=args.timeout,
        )
    except ollama.OllamaError as e:
        print(f"Ollama error: {e}")
        sys.exit(1)

    print(f"Generated palette from prompt: {args.prompt!r}")
    print(f"  name: {palette.name}    slug: {palette.slug}")
    if palette.description:
        print(f"  description: {palette.description}")
    print()
    for k in BASE16_KEYS:
        hex_val = palette.colors[k]
        print(f"  {k}  {_swatch(hex_val, width=6)}  {hex_val}")

    if args.save:
        wanted = palette.slug
        out = ollama.save_palette(palette, library.USER_DIR)
        if palette.slug != wanted:
            print(f"\nThere's already a theme called {wanted}, so this one is {palette.slug}.")
        print(f"\nSaved to {out}")
        print(f"Apply with: btweakz apply {palette.slug}")
    else:
        print(f"\n(preview only — pass --save to keep it as {palette.slug})")


def cmd_import(args):
    from .sources import tinted
    if args.list:
        schemes = tinted.list_available()
        print(f"  {len(schemes)} schemes available in tinted-theming/schemes\n")
        print(f"  {'slug':<28} {'name':<32} {'variant':<8} author")
        print("  " + "-" * 90)
        for s in schemes:
            print(f"  {s['slug']:<28} {s['name']:<32} {s['variant']:<8} {s['author']}")
        return

    slugs: list[str] | None
    if args.all:
        slugs = None
    elif args.names:
        slugs = args.names
    else:
        print("Specify schemes to import: `btweakz import <name>...`, `--all`, or `--list`.")
        sys.exit(1)

    # An installed Btweakz (.deb/.rpm) can't write its own themes/: imports go to the user's.
    dest = THEMES_DIR if os.access(THEMES_DIR, os.W_OK) else library.USER_DIR
    dest.mkdir(parents=True, exist_ok=True)
    written, skipped = tinted.import_schemes(
        slugs=slugs,
        themes_dir=dest,
        refresh=args.refresh,
        force=args.force,
    )
    print(f"Imported {len(written)} scheme(s) into {dest}/.")
    if skipped:
        print(f"\nSkipped {len(skipped)}:")
        for slug, reason in skipped[:20]:
            print(f"  {slug:<28} {reason}")
        if len(skipped) > 20:
            print(f"  ... and {len(skipped) - 20} more")


def _read_manifest(manifest: Path) -> list[str]:
    """Slugs from a manifest file, ignoring blank lines and #-comments."""
    if not manifest.exists():
        return []
    return [ln.strip() for ln in manifest.read_text().splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


_MANIFEST_HEADER = (
    "# Nexterm terminal-colorscheme library — curation manifest.\n"
    "# One btweakz theme slug per line. Blank lines and #-comments ignored.\n"
    "# Edit this list (or use `btweakz export-nexterm --add/--remove`), then\n"
    "# run `btweakz export-nexterm` and hard-refresh Nexterm. No rebuild needed.\n\n"
)


def _manifest_add(manifest: Path, slugs: list[str]) -> tuple[list[str], list[tuple[str, str]]]:
    """Append slugs that exist and aren't already listed. Returns (added, skipped)."""
    manifest.parent.mkdir(parents=True, exist_ok=True)
    if not manifest.exists():
        manifest.write_text(_MANIFEST_HEADER)
    existing = set(_read_manifest(manifest))
    added, skipped, to_append = [], [], []
    for s in slugs:
        if not library.exists(s):
            skipped.append((s, "unknown slug — try `btweakz list`"))
        elif s in existing or s in to_append:
            skipped.append((s, "already listed"))
        else:
            to_append.append(s)
            added.append(s)
    if to_append:
        text = manifest.read_text()
        if text and not text.endswith("\n"):
            text += "\n"
        manifest.write_text(text + "\n".join(to_append) + "\n")
    return added, skipped


def _manifest_remove(manifest: Path, slugs: list[str]) -> list[str]:
    """Drop matching slug lines, preserving comments/blanks. Returns removed."""
    if not manifest.exists():
        return []
    drop = set(slugs)
    removed, kept = [], []
    for line in manifest.read_text().splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and stripped in drop:
            removed.append(stripped)
        else:
            kept.append(line)
    manifest.write_text("\n".join(kept) + "\n")
    return removed


def cmd_export_nexterm(args):
    from .exporters import nexterm as nexterm_exporter

    out_path = Path(args.out).expanduser() if args.out else DEFAULT_NEXTERM_OUT
    manifest = Path(args.manifest).expanduser() if args.manifest else DEFAULT_NEXTERM_MANIFEST

    # Resolve which schemes to export.
    #   --add/--remove: edit the manifest with the given slugs, then export it.
    #   bare slugs:     one-shot export of exactly those.
    #   --all:          every theme in themes/.
    #   (nothing):      export the manifest as-is.
    if args.add or args.remove:
        if not args.names:
            raise SystemExit("`--add`/`--remove` needs one or more slugs, e.g. "
                             "`btweakz export-nexterm --add rose-pine-dawn`")
        if args.add:
            added, skipped = _manifest_add(manifest, args.names)
            if added:
                print(f"Added to {manifest.name}: {', '.join(added)}")
            for s, why in skipped:
                print(f"  skipped {s}: {why}")
        if args.remove:
            removed = _manifest_remove(manifest, args.names)
            print(f"Removed from {manifest.name}: "
                  f"{', '.join(removed) if removed else '(none matched)'}")
        slugs = _read_manifest(manifest)
        source = f"manifest {manifest.name}"
    elif args.names:
        slugs = args.names
        source = "arguments"
    elif args.all:
        slugs = [f.stem for f in library.files()]
        source = f"--all ({len(slugs)} schemes)"
    else:
        if not manifest.exists():
            raise SystemExit(
                f"no manifest at {manifest}\n"
                f"  Create it (one slug per line), add with "
                f"`btweakz export-nexterm --add <slug>`,\n"
                f"  pass slugs directly, or use --all. `btweakz list` shows slugs."
            )
        slugs = _read_manifest(manifest)
        source = f"manifest {manifest.name}"

    palettes = []
    missing = []
    for s in slugs:
        path = library.find(s)
        if path is None:
            missing.append(s)
            continue
        palettes.append(Palette.from_toml(path))

    nexterm_exporter.write(out_path, palettes)
    print(f"Wrote {len(palettes)} terminal theme(s) from {source} -> {out_path}")
    if missing:
        print(f"Skipped {len(missing)} unknown slug(s): {', '.join(missing)}")
    if not args.no_gui:
        from .exporters import nexterm_gui
        try:
            r = nexterm_gui.sync(palettes, activate=args.activate)
            print(f"GUI themes: {r['added']} added, {r['updated']} updated, {r['removed']} removed"
                  + (f"; active GUI theme -> {r['activated']}" if r.get("activated") else ""))
        except Exception as e:  # the terminal library above is already written
            print(f"GUI themes NOT synced: {e}")
    print("Refresh Nexterm in the browser to see them (no rebuild needed).")


def cmd_export_mattermost(args):
    """One scheme as the JSON Mattermost's Custom Theme → Import Theme Colors box takes."""
    from .exporters import mattermost as mm_exporter

    print(mm_exporter.block(_load_palette(args.name)))


def cmd_export_vscode(args):
    """One scheme as a VS Code settings.json block, for pasting by hand.

    An exporter, not an adapter: his VS Code machines include ones this box
    cannot reach, so the block is written to a file he can carry (and printed).
    """
    from .exporters import vscode as vscode_exporter

    p = _load_palette(args.name)
    block = vscode_exporter.settings_block(p)
    out = Path(args.out).expanduser() if args.out else (
        Path.home() / ".config" / "btweakz" / "vscode" / f"{p.slug}.jsonc")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(block)
    if not args.quiet:
        print(block)
    print(f"wrote {out}  (scoped to \"{vscode_exporter.base_theme(p)}\")")


def cmd_export_dash(args):
    """Render the whole library to the dash's themes.json.

    Unlike export-nexterm there is no manifest: the dash's drawer is a searchable
    list, so carrying every scheme costs one 160KB file served from his own box
    and saves him curating a second list by hand. Contrast that with the page's
    old behaviour — fetching ~300 Gogh schemes from GitHub on EVERY NEW TAB.
    """
    from .exporters import dash as dash_exporter

    out_path = Path(args.out).expanduser()
    palettes = []
    broken = []
    for f in library.files():
        try:
            palettes.append(Palette.from_toml(f))
        except Exception as e:
            # One malformed theme must not cost him the other 687.
            broken.append(f"{f.stem}: {e}")

    if not palettes:
        raise SystemExit(f"no palettes found in {THEMES_DIR}")

    dash_exporter.write(out_path, palettes)
    print(f"Wrote {len(palettes)} palette(s) -> {out_path}")
    if broken:
        print(f"Skipped {len(broken)} unreadable theme(s):")
        for b in broken:
            print(f"  {b}")

    # The accent is measured, so report how many schemes could not be given a
    # legible one — that number is the honest health of this export.
    weak = [p_.name for p_ in palettes
            if dash_exporter.contrast(dash_exporter.pick_accent(p_), p_.hex("base00"))
            < dash_exporter.MIN_CONTRAST]
    if weak:
        print(f"{len(weak)} scheme(s) have no slot reaching "
              f"{dash_exporter.MIN_CONTRAST}:1 on their own ground; "
              f"used the best available.")
    print("Reload the dash in the browser to see them (no rebuild needed).")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="btweakz", description="GNOME desktop palette manager")
    from . import __version__
    p.add_argument("--version", action="version", version=f"btweakz {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("list", help="list available themes")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("show", help="show a palette's colors")
    sp.add_argument("theme")
    sp.set_defaults(func=cmd_show)

    sp = sub.add_parser("targets", help="list available adapters")
    sp.set_defaults(func=cmd_targets)

    sp = sub.add_parser("apply", help="apply a palette to target apps")
    sp.add_argument("theme")
    sp.add_argument("--only", help="comma-separated adapter names (default: all)")
    sp.add_argument("--dry-run", action="store_true", help="show what would change")
    sp.add_argument("--json", action="store_true", help="with --dry-run: one status per adapter, for the GUI")
    sp.set_defaults(func=cmd_apply)

    sp = sub.add_parser("report", help="what's wrong: a report to paste to whoever helps you")
    sp.set_defaults(func=cmd_report)

    sp = sub.add_parser("save", help="save your current setup as the known good")
    sp.set_defaults(func=cmd_save)

    sp = sub.add_parser("restore", help="go back to the known good and re-apply its theme")
    sp.set_defaults(func=cmd_restore)

    sp = sub.add_parser("wallpaper", help="show, set or clear the wallpaper a theme applies")
    sp.add_argument("theme")
    sp.add_argument("image", nargs="?", help="image to pair with the theme")
    sp.add_argument("--clear", action="store_true", help="remove the pairing; apply then leaves the desktop alone")
    sp.set_defaults(func=cmd_wallpaper)

    sp = sub.add_parser("tmux-follow", help="over SSH, colour tmux's bar with the theme of the computer you're "
                                            "looking from (on), or this computer's everywhere (off)")
    sp.add_argument("state", nargs="?", choices=["on", "off"], help="leave out to see which it is")
    sp.set_defaults(func=cmd_tmux_follow)

    sp = sub.add_parser("share", help="share a theme you made to the online gallery, with your name on it")
    sp.add_argument("theme")
    sp.add_argument("--maker", required=True, help="the name to show with it")
    sp.add_argument("--credit", help="who made the picture, if not you")
    sp.add_argument("--no-picture", action="store_true", help="send the colours only")
    sp.add_argument("--dry-run", action="store_true", help="say what would be sent, send nothing")
    sp.set_defaults(func=cmd_share)

    sp = sub.add_parser("browse", help="the themes on the online gallery")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_browse)

    sp = sub.add_parser("get", help="get a theme (and its picture) from the online gallery")
    sp.add_argument("theme")
    sp.set_defaults(func=cmd_get)

    sp = sub.add_parser("apps", help="the apps Btweakz can theme: which you have, and getting the rest")
    sp.add_argument("action", nargs="?", default="list", choices=["list", "install", "on"],
                    help="list (default), install an app, or turn on an installed GNOME extension or Spotify's theme")
    sp.add_argument("app", nargs="?", help="the app's id, as `btweakz apps` lists it")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--unlock", action="store_true",
                    help="with `on spotify`: give your account Spotify's folder first (asks for your password)")
    sp.set_defaults(func=cmd_apps)

    sp = sub.add_parser("webapps", help="site scripts for web apps at your own address (Nexterm, Cypht, Mattermost…)")
    sp.add_argument("action", nargs="?", default="list", choices=["list", "set", "open"],
                    help="list (default); set a web app's address(es), none to forget; "
                         "open a script in the browser to install it (an address given here is set first)")
    sp.add_argument("script", nargs="?", help="the script's id, as `btweakz webapps` lists it")
    sp.add_argument("address", nargs="*", help="for set: where yours lives, e.g. mail.example.com")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--browser", choices=["chrome", "firefox"],
                    help="open: which browser to add it to (default: the one web pages open in)")
    sp.set_defaults(func=cmd_webapps)

    sp = sub.add_parser("firefox-tab", help="make Dash (or the homepage you chose) Firefox's new tab and home "
                                            "page (on), or give Firefox its own back (off)")
    sp.add_argument("state", nargs="?", choices=("on", "off"), help="leave out to see which it is")
    sp.set_defaults(func=cmd_firefox_tab)

    sp = sub.add_parser("homepage", help="homepages: a whole start page in HTML and CSS, instead of Dash (docs/homepages.md)")
    sp.add_argument("action", nargs="?", default="list", choices=["list", "check", "add", "use", "remove", "share"],
                    help="list (default); check a homepage folder; add one; use one as your new tab "
                         "(`use dash` goes back); remove one you added; share one to the online gallery")
    sp.add_argument("target", nargs="?", help="a homepage folder or btweakz://homepage/ link (check, add), "
                                              "or an id (use, remove, share)")
    sp.add_argument("--maker", help="share: the name to show with it")
    sp.add_argument("--name", help="add: the id to keep it under (default: from its <title>)")
    sp.add_argument("--replace", action="store_true", help="add: replace one already there with that id")
    sp.set_defaults(func=cmd_homepage)

    sp = sub.add_parser("recipe", help="recipes: an app's colours as text with blanks (docs/recipes.md)")
    sp.add_argument("action", nargs="?", default="list", choices=["list", "check", "add", "show", "remove", "share"],
                    help="list (default); check a recipe file; add one (shows what it does, asks first); "
                         "show what one writes; remove one you added; share one you made to the online gallery")
    sp.add_argument("target", nargs="?", help="a recipe file or btweakz://recipe/ link (check, add), a recipe's id "
                                              "(show, remove), or either (share)")
    sp.add_argument("--maker", help="share: the name to show with it")
    sp.add_argument("--dry-run", action="store_true", help="share: say what would be sent, send nothing")
    sp.add_argument("--theme", help="fill the blanks from this theme (default: the active one)")
    sp.add_argument("--yes", action="store_true", help="add: don't ask")
    sp.set_defaults(func=cmd_recipe)

    sp = sub.add_parser("pack", help="save a theme as a .btweakz file (with its picture) to give someone")
    sp.add_argument("theme")
    sp.add_argument("-o", "--out", help="the file or folder to write (default: <theme>.btweakz here)")
    sp.add_argument("--by", help="the name to show as who shared it")
    sp.set_defaults(func=cmd_pack)

    sp = sub.add_parser("add", help="add a theme from a .btweakz file or a btweakz:// link")
    sp.add_argument("file", help="a .btweakz file, or a btweakz://get/<theme> link")
    sp.add_argument("--apply", action="store_true", help="apply it straight away")
    sp.add_argument("--with-picture", action="store_true",
                    help="you have this theme without a picture: take the one in the file")
    sp.set_defaults(func=cmd_add)

    sp = sub.add_parser("gui", help="open the GTK gallery of schemes")
    sp.add_argument("--install", action="store_true", help="add btweakz to the GNOME app grid")
    sp.add_argument("open", nargs="*", help="a .btweakz file or btweakz:// link to offer")
    sp.set_defaults(func=cmd_gui)

    sp = sub.add_parser("find-wallpaper", help="search Wallhaven for wallpapers matching a theme's dominant accent")
    sp.add_argument("theme", help="theme slug to match against")
    sp.add_argument("-n", "--n", type=int, default=10, help="how many results to list (default 10)")
    sp.add_argument("--open", action="store_true", help="open the top result in a browser")
    sp.add_argument("--no-anime", action="store_true", help="exclude the anime category")
    sp.add_argument("--no-people", action="store_true", help="exclude the people category")
    sp.add_argument("--no-general", action="store_true", help="exclude the general category")
    sp.set_defaults(func=cmd_find_wallpaper)

    sp = sub.add_parser("from-prompt", help="generate a palette from a natural-language prompt via local Ollama")
    sp.add_argument("prompt", help="describe the palette you want (e.g. \"dark and brown-ish\")")
    sp.add_argument("--name", help="display name (default: model picks one)")
    sp.add_argument("--slug", help="filename slug (default: derived from name)")
    sp.add_argument("--save", action="store_true", help="write to themes/<slug>.toml")
    sp.add_argument("--model", default="qwen3.5:latest-32k", help="Ollama model (default: qwen3.5:latest-32k)")
    sp.add_argument("--host", default="http://localhost:11434", help="Ollama host")
    sp.add_argument("--timeout", type=int, default=60, help="request timeout seconds")
    sp.set_defaults(func=cmd_from_prompt)

    sp = sub.add_parser("match", help="which of your themes match a picture")
    sp.add_argument("image", help="path to an image (anything Pillow reads; AVIF via ImageMagick)")
    sp.add_argument("--keep-dark", action="store_true",
                    help="a dark desktop even for a light picture")
    sp.add_argument("--top", type=int, default=12, help="how many to show (default 12)")
    sp.add_argument("--json", action="store_true", help="machine-readable output")
    sp.set_defaults(func=cmd_match)

    sp = sub.add_parser("build", help="an exact-match theme from a picture's own colours")
    sp.add_argument("image", help="path to an image")
    sp.add_argument("--dot", action="append", metavar="ROLE:X,Y[!]",
                    help="a dot: role (ground, panel, text, light, accent) and where, as fractions "
                         "of the picture. Repeat it. ! pins an accent. Without any, dots are placed "
                         "automatically")
    sp.add_argument("--set", action="append", metavar="SLOT=#RRGGBB",
                    help="type a colour in for a slot, e.g. base0B=#88aa55; wins over the dots. Repeat it")
    sp.add_argument("--keep-light", action="store_true",
                    help="automatic dots: a light theme from a light picture (default: dark)")
    sp.add_argument("--name", help="display name (default: from the file name)")
    sp.add_argument("--slug", help="file name (default: from the name)")
    sp.add_argument("--save", action="store_true", help="write themes/<slug>.toml")
    sp.add_argument("--force", action="store_true", help="with --save, replace an existing theme")
    sp.set_defaults(func=cmd_build)

    sp = sub.add_parser("from-wallpaper", help="extract a palette from an image")
    sp.add_argument("image", help="path to image file (jpg, png, etc.)")
    sp.add_argument("--name", help="display name (default: image filename stem)")
    sp.add_argument("--slug", help="filename slug (default: derived from name)")
    sp.add_argument("--save", action="store_true", help="write to themes/<slug>.toml")
    sp.set_defaults(func=cmd_from_wallpaper)

    sp = sub.add_parser("export-nexterm", help="export terminal colorschemes as a JSON library for the Nexterm web terminal")
    sp.add_argument("names", nargs="*", help="theme slugs (one-shot export, or the targets of --add/--remove)")
    sp.add_argument("--add", action="store_true", help="append the given slugs to the manifest, then export it")
    sp.add_argument("--remove", action="store_true", help="remove the given slugs from the manifest, then export it")
    sp.add_argument("--all", action="store_true", help="export every theme in themes/ (warning: hundreds of preview cards)")
    sp.add_argument("--manifest", help=f"manifest of slugs, one per line (default: {DEFAULT_NEXTERM_MANIFEST})")
    sp.add_argument("--out", help=f"output JSON path (default: {DEFAULT_NEXTERM_OUT})")
    sp.add_argument("--no-gui", action="store_true", help="skip the matching app-GUI themes (written into Nexterm's DB)")
    sp.add_argument("--activate", metavar="SLUG", help="also make SLUG's GUI theme the active one")
    sp.set_defaults(func=cmd_export_nexterm)

    sp = sub.add_parser("export-vscode", help="export one scheme as a VS Code settings.json block to paste")
    sp.add_argument("name", help="scheme slug or name")
    sp.add_argument("--out", help="output file (default ~/.config/btweakz/vscode/<slug>.jsonc)")
    sp.add_argument("-q", "--quiet", action="store_true", help="write the file without printing the block")
    sp.set_defaults(func=cmd_export_vscode)

    sp = sub.add_parser("export-mattermost", help="print one scheme as a Mattermost custom theme to paste")
    sp.add_argument("name", help="scheme slug or name")
    sp.set_defaults(func=cmd_export_mattermost)

    sp = sub.add_parser("export-dash", help="export the whole palette library as JSON for the browser dash")
    sp.add_argument("--out", required=True, help="where to write themes.json")
    sp.set_defaults(func=cmd_export_dash)

    sp = sub.add_parser("import", help="import schemes from the tinted-theming community library")
    sp.add_argument("names", nargs="*", help="scheme slugs to import")
    sp.add_argument("--all", action="store_true", help="import every scheme")
    sp.add_argument("--list", action="store_true", help="list available schemes (no import)")
    sp.add_argument("--refresh", action="store_true", help="force re-download of the cache")
    sp.add_argument("--force", action="store_true", help="overwrite existing local theme files")
    sp.set_defaults(func=cmd_import)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except BrokenPipeError:
        # `btweakz list | head`: the reader left; say nothing more.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)


if __name__ == "__main__":
    main()
