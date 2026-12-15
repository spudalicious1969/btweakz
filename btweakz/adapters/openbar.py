from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from ..exporters.dash import pick_accent
from ..palette import Palette, hex_to_rgb

NAME = "openbar"

# Open Bar (GNOME extension openbar@neuromorph) styles the top bar, dock and
# shell menus. It keeps everything in dconf, not a file, so like mattermost
# this adapter has nothing on disk to write.
#
# Three things learned by hand-theming it three times (zero7, Gruvbox Material,
# Catppuccin Frappé) before it got an adapter:
#
# 1. Setting keys changes nothing on screen. Open Bar rebuilds its stylesheet
#    only when `trigger-reload` flips. (`reloadstyle` is a different toggle
#    that just re-reads the old CSS.)
# 2. It has its own wallpaper auto-theme, and `autotheme-refresh` re-runs it on
#    every wallpaper change. That painted crimson islands off a cassette label
#    and cold greys off a near-monochrome photo. btweakz owns the colours now,
#    so the auto-pick and the auto fg/highlight are switched off here, every
#    apply, so nothing can quietly turn them back on. Brent's call, 2026-11-13.
# 3. Every colour has a plain key and a `dark-` twin, and the dark one is what
#    shows in dark mode. Write both. The `light-` set is left alone.
#
# Roles, overridable per theme with [overrides.openbar]:
#   island  bar islands + dock          default base01
#   accent  borders, highlights, focus  default: the shared pick_accent
#
# Box-specific in practice; anywhere without the extension it skips.
BASE = "/org/gnome/shell/extensions/openbar/"
EXT_DIRS = [
    Path.home() / ".local/share/gnome-shell/extensions/openbar@neuromorph",
    Path("/usr/share/gnome-shell/extensions/openbar@neuromorph"),
]

OFF = ["autotheme-refresh", "autofg-bar", "autofg-menu", "autohg-bar", "autohg-menu"]


def targets(palette_name: str | None = None) -> list[Path]:
    return []  # dconf keys; nothing user-owned to snapshot


def _rgb(hexv: str) -> str:
    """Open Bar's colour format: a GVariant string array of 0..1 floats."""
    r, g, b = hex_to_rgb(hexv)
    return "[" + ", ".join(f"'{c / 255:.3f}'" for c in (r, g, b)) + "]"


def colours(p: Palette) -> dict[str, str]:
    """Open Bar colour key → hex, for one palette."""
    o = p.overrides.get(NAME) or {}
    island = p.hex(p.role_slot(NAME, "island", "base01"))
    accent = p.hex(o["accent"]) if "accent" in o and o["accent"] in p.colors else pick_accent(p)
    fg = p.hex("base05")
    return {
        # the bar and its islands
        "bgcolor": island,
        "boxcolor": island,
        "iscolor": island,
        "bgcolor2": p.hex("base02"),     # gradient end, if a gradient is ever on
        "bgcolor-wmax": p.hex("base00"),  # bar behind a maximised window
        "fgcolor": fg,
        "bcolor": accent,
        "hcolor": accent,
        "accent-color": accent,
        # dock
        "dbgcolor": island,
        # shell menus
        "mbgcolor": p.hex("base01"),
        "smbgcolor": p.hex("base02"),
        "mfgcolor": fg,
        "mbcolor": accent,
        "mhcolor": accent,
        "mscolor": accent,
        # GTK window colours; inert while apply-gtk is off, kept in step anyway
        "hscd-color": p.hex("base01"),
        "vw-color": p.hex("base00"),
        "winbcolor": accent,
    }


def _installed() -> bool:
    return any(d.is_dir() for d in EXT_DIRS) and shutil.which("dconf") is not None


def _write(key: str, value: str) -> None:
    subprocess.run(["dconf", "write", BASE + key, value], check=True, timeout=10)


def apply(palette: Palette, dry_run: bool = False) -> dict:
    if not _installed():
        return {"name": NAME, "skipped": "Open Bar extension not installed"}
    cols = colours(palette)
    if dry_run:
        preview = "\n".join(f"{k:<14} {v}" for k, v in cols.items())
        return {"name": NAME, "would_set": f"{len(cols)} colours (+dark- twins), auto-theme off",
                "preview": preview}

    for key, hexv in cols.items():
        _write(key, _rgb(hexv))
        _write("dark-" + key, _rgb(hexv))
    for key in OFF:
        _write(key, "false")
    # The flip is what makes Open Bar regenerate its CSS; the value itself means nothing.
    r = subprocess.run(["dconf", "read", BASE + "trigger-reload"],
                       capture_output=True, text=True, timeout=10)
    _write("trigger-reload", "false" if r.stdout.strip() == "true" else "true")
    return {"name": NAME, "config_set": f"bar, dock and menus ({len(cols)} colours), auto-theme off"}
