"""Dash to Panel (dash-to-panel@jderose9.github.com): the one bar.

Brent's plan 2026-12-11: Dash to Panel replaces Dash to Dock + Open Bar, one
bar at the bottom with intellihide. This adapter only does COLOUR; position
and hiding are his settings, made once, not per theme.

Unlike Open Bar, Dash to Panel reads its dconf keys live, so a write shows
at once with no reload toggle.

Roles, overridable per theme with [overrides.dash-to-panel]:
  bar     the panel background          default base01 (Open Bar's island)
  accent  running-app dots              default: Open Bar's pin, else pick_accent
  opacity panel background opacity      default 0.85 — only the BACKGROUND
          goes see-through; icons and text stay solid (his rule: "backgrounds
          can be transparent and solid things look solid").

Skips without the extension installed.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from ..exporters.dash import pick_accent
from ..palette import Palette

NAME = "dash-to-panel"
BASE = "/org/gnome/shell/extensions/dash-to-panel/"
UUID = "dash-to-panel@jderose9.github.com"
EXT_DIRS = [
    Path.home() / ".local/share/gnome-shell/extensions" / UUID,
    Path("/usr/share/gnome-shell/extensions") / UUID,
]
DEFAULT_OPACITY = 0.85


def targets(palette_name: str | None = None) -> list[Path]:
    return []  # dconf keys; nothing on disk


def _accent(p: Palette) -> str:
    for name in (NAME, "openbar"):
        o = p.overrides.get(name) or {}
        if "accent" in o and o["accent"] in p.colors:
            return p.hex(o["accent"])
    return pick_accent(p)


def settings(p: Palette) -> dict[str, str]:
    """dconf key → GVariant text, for one palette."""
    o = p.overrides.get(NAME) or {}
    bar = p.hex(p.role_slot(NAME, "bar", "base01"))
    acc = _accent(p)
    try:
        opacity = float(o.get("opacity", DEFAULT_OPACITY))
    except (TypeError, ValueError):
        opacity = DEFAULT_OPACITY
    out = {
        "trans-use-custom-bg": "true",
        "trans-bg-color": f"'{bar}'",
        "trans-use-custom-opacity": "true",
        "trans-panel-opacity": f"{max(0.0, min(1.0, opacity)):.2f}",
        "trans-use-custom-gradient": "false",
        "dot-color-dominant": "false",
        "dot-color-override": "true",
        "dot-color-unfocused-different": "false",
    }
    for i in range(1, 5):
        out[f"dot-color-{i}"] = f"'{acc}'"
    return out


def _installed() -> bool:
    return any(d.is_dir() for d in EXT_DIRS) and shutil.which("dconf") is not None


def apply(palette: Palette, dry_run: bool = False) -> dict:
    if not _installed():
        return {"name": NAME, "skipped": "Dash to Panel not installed"}
    s = settings(palette)
    if dry_run:
        return {"name": NAME, "would_set": f"bar {s['trans-bg-color']} at {s['trans-panel-opacity']}, dots {s['dot-color-1']}",
                "preview": "\n".join(f"{k:<30} {v}" for k, v in s.items())}
    for k, v in s.items():
        subprocess.run(["dconf", "write", BASE + k, v], check=True, timeout=10)
    return {"name": NAME, "config_set": f"bar {s['trans-bg-color']} at {s['trans-panel-opacity']}, dots {s['dot-color-1']}"}
