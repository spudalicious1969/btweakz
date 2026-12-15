"""Remember which theme was applied last, and publish its palette.

`active` holds the slug; the GUI reads it to wear the theme. `palette.toml` holds the
whole palette in the themes/*.toml format, for any program that wants to follow the
theme without Btweakz knowing it exists (a TUI reads `[colors]` at startup).
"""
from __future__ import annotations

from pathlib import Path

from ..palette import ACTIVE_FILE, PALETTE_FILE, Palette

NAME = "active"


def targets(palette_slug: str | None = None) -> list[Path]:
    return [ACTIVE_FILE, PALETTE_FILE]


def apply(palette: Palette, dry_run: bool = False) -> dict:
    if dry_run:
        return {"name": NAME, "would_write": [str(ACTIVE_FILE), str(PALETTE_FILE)],
                "would_set": f"{ACTIVE_FILE}: {palette.slug}"}
    ACTIVE_FILE.parent.mkdir(parents=True, exist_ok=True)
    palette.to_toml(PALETTE_FILE)
    ACTIVE_FILE.write_text(palette.slug + "\n")
    return {"name": NAME, "wrote": [str(PALETTE_FILE)], "config_set": f"active = {palette.slug}"}
