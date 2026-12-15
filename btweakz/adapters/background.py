from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from ..palette import Palette

NAME = "background"

GSETTINGS_SCHEMA = "org.gnome.desktop.background"
KEYS = ["picture-uri", "picture-uri-dark"]

# How GNOME fits the picture to the screen. A desktop setting, not a theme's: apply never
# writes it, so whatever the person picks stays through every theme (issue #1). The app
# offers the ones that make sense for a single picture; label first, gsettings value second.
FITS = [("Fill (crops the edges)", "zoom"),
        ("Whole picture (may add bars)", "scaled"),
        ("Stretch (fills, distorts)", "stretched"),
        ("Centred (actual size)", "centered")]


def _gsettings_available() -> bool:
    return shutil.which("gsettings") is not None


def targets(palette_slug: str | None = None) -> list[Path]:
    # gsettings state lives in dconf, not files; backup.py snapshots it separately.
    return []


def _current_uri(key: str) -> str:
    try:
        proc = subprocess.run(
            ["gsettings", "get", GSETTINGS_SCHEMA, key],
            capture_output=True, text=True, check=False,
        )
        return proc.stdout.strip().strip("'\"")
    except Exception:
        return ""


def current() -> dict:
    """The live desktop wallpaper, {key: uri}; backup.py stores this so restore can undo it."""
    if not _gsettings_available():
        return {}
    return {k: uri for k in KEYS if (uri := _current_uri(k))}


def set_uris(uris: dict) -> None:
    for key, uri in uris.items():
        subprocess.run(["gsettings", "set", GSETTINGS_SCHEMA, key, uri], check=False)


def apply(palette: Palette, dry_run: bool = False) -> dict:
    src = palette.wallpaper_path()
    if not src:
        if palette.wallpaper:
            return {"name": NAME, "skipped": f"wallpaper not found at {palette.wallpaper}"}
        return {"name": NAME, "skipped": "no wallpaper for this theme, leaving the desktop alone"}
    if not _gsettings_available():
        return {"name": NAME, "skipped": "gsettings not found in PATH"}

    uri = src.resolve().as_uri()
    if dry_run:
        return {
            "name": NAME,
            "would_set": "; ".join(f"{GSETTINGS_SCHEMA} {k} = {uri}" for k in KEYS),
            "prior": " / ".join(_current_uri(k) for k in KEYS),
        }

    prior = [_current_uri(k) for k in KEYS]
    errors = []
    for key in KEYS:
        proc = subprocess.run(
            ["gsettings", "set", GSETTINGS_SCHEMA, key, uri],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            errors.append(f"{key}: {proc.stderr.strip()}")

    result: dict = {
        "name": NAME,
        "config_set": f"GNOME background -> {src.name}",
        "prior": " / ".join(prior),
    }
    if errors:
        result["errors"] = errors
    return result
