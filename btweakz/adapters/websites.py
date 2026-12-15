"""Theme websites in this computer's browser, through a userscript.

Each apply writes into `~/.config/btweakz/websites/`:

- `palette.js`: the current palette as `var BTWEAKZ_PALETTE = {...}`. Rewritten every apply.
  Every script below `@require`s it by its `file://` path, and Tampermonkey re-reads a local
  @require on every page load, so a theme change shows on the next reload with no script update
  (proven 2026-12-14 on Chromium).
- `wallpaper.js`: the theme's own wallpaper (if it has one) as `var BTWEAKZ_WALLPAPER =
  "data:image/jpeg;base64,..."`, shrunk to 1920 wide; `null` when the theme has none. Only a
  site script that wants a picture `@require`s it (a page can't read the disk; a @require can).
  Rewritten only when the picture changes.
- `btweakz-websites.user.js`, only if `~/.config/btweakz/websites.txt` lists sites (one
  Tampermonkey match pattern per line, `https://*.example.com/*`, `#` for comments): sets the
  `--btz-*` contract below on those sites, for sites built to read it.
- One script per site-specific userscript: the ones shipped in `btweakz/userscripts/` (Reddit,
  and web apps people run at their own address: Nexterm, Cypht) and any the user keeps in
  `~/.config/btweakz/userscripts/`. A web app's is written only once it has an address
  (`webapps.py`: its `@match` is a blank). Those are templates: the line
  `// @require      file://__BTWEAKZ_PALETTE_JS__` becomes this user's palette.js path, which is
  why they're written per user and not installed straight from the repo.

A script's @version goes up only when its text changes, so a reinstall replaces it, and Btweakz
says when one needs reinstalling.

On a matching page the script sets, on <html>:

- the 16 custom properties `--btz-base00` … `--btz-base0F`,
- `--btz-font-ui` and `--btz-font-mono`: the desktop's fonts, by name (GNOME only),
- `data-btz-scheme="<slug>"`, `data-btz-name="<display name>"`, `data-btz-mode="dark|light"`.

That is the whole contract; `docs/websites.md` is the guide for site owners. A site that uses
them falls back to its own colours wherever the script isn't installed (a phone, a friend's
computer), so nothing about this is server-side.

One-time browser setup: Tampermonkey → Details → Allow access to file URLs (without it the
@require can't load), then open the .user.js as a file:// URL and press Install. Chrome 138+
also needs Allow User Scripts on that page.
"""
from __future__ import annotations

import base64
import io
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from ..exporters.dash import pick_accent
from ..palette import BASE16_KEYS, Palette, hex_to_rgb

NAME = "websites"

CONFIG_DIR = Path.home() / ".config" / "btweakz"
SITES_FILE = CONFIG_DIR / "websites.txt"
OUT_DIR = CONFIG_DIR / "websites"
PALETTE_JS = OUT_DIR / "palette.js"
WALLPAPER_JS = OUT_DIR / "wallpaper.js"
WALLPAPER_WIDTH = 1920
USERSCRIPT = OUT_DIR / "btweakz-websites.user.js"
SHIPPED_SCRIPTS = Path(__file__).resolve().parent.parent / "userscripts"
USER_SCRIPTS = CONFIG_DIR / "userscripts"
PLACEHOLDER = "__BTWEAKZ_PALETTE_JS__"
WALLPAPER_PLACEHOLDER = "__BTWEAKZ_WALLPAPER_JS__"

_VERSION_LINE = re.compile(r"^// @version .*$", re.MULTILINE)


def sites(path: Path = SITES_FILE) -> list[str]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def templates() -> dict[str, Path]:
    """Site-specific userscript templates by output name; the user's own win over shipped ones."""
    from .. import webapps
    return {s.out.name: s.path for s in webapps.scripts()}


def targets(palette_slug: str | None = None) -> list[Path]:
    return [PALETTE_JS, WALLPAPER_JS, USERSCRIPT] + [OUT_DIR / n for n in templates()]


def mode(p: Palette) -> str:
    r, g, b = hex_to_rgb(p.hex("base00"))
    return "light" if (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 > 0.5 else "dark"


def _gsetting(key: str) -> str | None:
    """A GNOME interface font as a bare family name ('Ubuntu Sans 11' -> 'Ubuntu Sans')."""
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", key],
                             capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    name = re.sub(r"\s+\d+(\.\d+)?$", "", out.strip("'\""))
    return name or None


def fonts() -> dict:
    """This desktop's UI and monospace fonts, by name: the browser has them installed too."""
    return {"ui": _gsetting("font-name"), "mono": _gsetting("monospace-font-name")}


def terminal_colors(p: Palette) -> dict:
    from ..exporters.nexterm import theme_entry
    return {k: v for k, v in theme_entry(p).items() if k != "name"}


def palette_js(p: Palette, font_names: dict | None = None) -> str:
    # `accent` is the legible hue the scheme leads with (base0D unless that's too faint, or the
    # theme pins one); site scripts that need ONE accent use it rather than guess.
    data = {"slug": p.slug, "name": p.name, "mode": mode(p), "accent": pick_accent(p),
            "colors": {k: p.hex(k) for k in BASE16_KEYS},
            # A web terminal's colours (xterm.js names): background, foreground, cursor and the
            # 16 ANSI slots, mapped from base16 exactly as the Ghostty adapter maps them.
            "terminal": terminal_colors(p),
            "fonts": font_names if font_names is not None else {"ui": None, "mono": None}}
    return ("// Generated by btweakz. Rewritten on every apply; the userscript reads it.\n"
            "var BTWEAKZ_PALETTE = " + json.dumps(data, indent=1) + ";\n")


def wallpaper_js(p: Palette) -> tuple[str, str]:
    """(stamp, text). The stamp names the source picture, so an unchanged one isn't re-encoded."""
    src = p.wallpaper_path()
    if not src:
        return "none", "// Generated by btweakz. This theme has no wallpaper.\nvar BTWEAKZ_WALLPAPER = null;\n"
    stamp = f"{src}:{src.stat().st_mtime_ns}"
    if WALLPAPER_JS.exists() and WALLPAPER_JS.read_text().startswith(f"// {stamp}\n"):
        return stamp, WALLPAPER_JS.read_text()
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > WALLPAPER_WIDTH:
            im = im.resize((WALLPAPER_WIDTH, round(im.height * WALLPAPER_WIDTH / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80, optimize=True)
    data = base64.b64encode(buf.getvalue()).decode()
    return stamp, (f"// {stamp}\n// Generated by btweakz: {p.name}'s wallpaper, for site userscripts.\n"
                   f"var BTWEAKZ_WALLPAPER = \"data:image/jpeg;base64,{data}\";\n")


def userscript(match: list[str], version: str = "0") -> str:
    matches = "\n".join(f"// @match        {m}" for m in match)
    return f"""// ==UserScript==
// @name         Btweakz: theme these websites
// @namespace    btweakz
// @version      {version}
// @description  Puts this computer's Btweakz theme on the sites in ~/.config/btweakz/websites.txt
{matches}
// @require      file://{PALETTE_JS}
// @run-at       document-start
// @grant        none
// ==/UserScript==
// Generated by btweakz. The colours are NOT in this file: they come from palette.js above,
// which every `btweakz apply` rewrites, so a theme change shows on the next page reload.
// This file only changes when the site list does. Guide for site owners: docs/websites.md.
(function () {{
  if (typeof BTWEAKZ_PALETTE === "undefined") return;
  var P = BTWEAKZ_PALETTE;
  function paint(root) {{
    for (var k in P.colors) root.style.setProperty("--btz-" + k, P.colors[k]);
    root.setAttribute("data-btz-scheme", P.slug);
    root.setAttribute("data-btz-name", P.name);
    root.setAttribute("data-btz-mode", P.mode);
    var f = P.fonts || {{}};
    if (f.ui) root.style.setProperty("--btz-font-ui", '"' + f.ui + '", system-ui, sans-serif');
    if (f.mono) root.style.setProperty("--btz-font-mono", '"' + f.mono + '", ui-monospace, monospace');
  }}
  // At document-start <html> may not exist yet; paint the moment it does.
  if (document.documentElement) return paint(document.documentElement);
  new MutationObserver(function (_, obs) {{
    if (document.documentElement) {{ obs.disconnect(); paint(document.documentElement); }}
  }}).observe(document, {{ childList: true }});
}})();
"""


def _without_version(text: str) -> str:
    return _VERSION_LINE.sub("", text)


def _write_if_changed(path: Path, text: str, dry_run: bool) -> bool:
    """Write a userscript only when its text (ignoring @version) changed, stamping a new version."""
    old = path.read_text() if path.exists() else ""
    if _without_version(old) == _without_version(text):
        return False
    if not dry_run:
        stamp = datetime.now().strftime("%Y.%m%d.%H%M%S")
        path.write_text(_VERSION_LINE.sub(f"// @version      {stamp}", text, count=1))
    return True


def apply(palette: Palette, dry_run: bool = False) -> dict:
    match = sites()
    from .. import webapps
    where = webapps.addresses()
    scripts = {}
    for s in webapps.scripts():
        text = webapps.render(s, s.path.read_text(), where.get(s.id, []))
        if text is None:            # a web app with no address yet: nothing to write
            continue
        scripts[s.out.name] = text.replace(PLACEHOLDER, str(PALETTE_JS)).replace(WALLPAPER_PLACEHOLDER, str(WALLPAPER_JS))
    if match:
        scripts[USERSCRIPT.name] = userscript(match)
    if not dry_run:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        PALETTE_JS.write_text(palette_js(palette, fonts()))
        try:
            _, wall = wallpaper_js(palette)
            if not WALLPAPER_JS.exists() or WALLPAPER_JS.read_text() != wall:
                WALLPAPER_JS.write_text(wall)
        except Exception as e:  # a bad picture must not cost the colours
            WALLPAPER_JS.write_text(f"// wallpaper failed: {e}\nvar BTWEAKZ_WALLPAPER = null;\n")
    changed = [OUT_DIR / n for n, text in scripts.items() if _write_if_changed(OUT_DIR / n, text, dry_run)]
    # A script Btweakz wrote that has nothing to be any more (its address taken away, its template
    # deleted, the site list emptied) goes too.
    if not dry_run:
        for f in OUT_DIR.glob("btweakz-*.user.js"):
            if f.name not in scripts and f.read_text().startswith("// ==UserScript=="):
                f.unlink()
    wrote = [str(PALETTE_JS), str(WALLPAPER_JS)] + [str(c) for c in changed]
    what = f"{len(scripts)} userscript(s) wear {palette.slug}"
    if dry_run:
        return {"name": NAME, "would_write": wrote, "would_set": what}
    result = {"name": NAME, "config_set": what, "wrote": wrote}
    if changed:
        result["note"] = "(re)install in Tampermonkey: " + ", ".join(f"file://{c}" for c in changed)
    return result
