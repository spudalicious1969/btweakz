from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

from ..palette import SHIPPED_WALLPAPERS_DIR, WALLPAPERS_DIR, Palette, hex_to_rgb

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

# A theme with no picture still changes the desktop (issue #3): a quiet gradient from its own
# colours, made here. Kept apart from WALLPAPERS_DIR, where a picture named after a theme
# would become that theme's wallpaper.
GRADIENTS_DIR = WALLPAPERS_DIR.parent / "gradients"
# The last picture Btweakz put on the desktop. While that's still what's showing, the desktop
# is Btweakz's to change; once the person sets their own, a picture-less theme leaves it be.
LAST_SET = WALLPAPERS_DIR.parent / "wallpaper-set"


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


def _ours(uri: str) -> bool:
    """Is the picture on the desktop one Btweakz put there (and not since replaced)?"""
    if not uri:
        return False
    try:
        if LAST_SET.read_text().strip() == uri:
            return True
    except OSError:
        pass
    # Set before LAST_SET existed: anything from Btweakz's own picture folders.
    path = uri.removeprefix("file://")
    return any(path.startswith(str(d.resolve()) + "/")
               for d in (WALLPAPERS_DIR, SHIPPED_WALLPAPERS_DIR, GRADIENTS_DIR) if d.exists())


def gradient(palette: Palette, w: int = 2560, h: int = 1440) -> Path:
    """The theme's own quiet wallpaper: its ground colour, lifting toward base01 at the top
    left, with a faint glow of its accent low on the right. Dithered so it doesn't band."""
    from PIL import Image, ImageChops
    from ..exporters.dash import pick_accent

    def mix(a, b, t):
        return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))

    c = palette.colors
    accent = pick_accent(palette)
    # Named for its colours: made once, and made again only when the theme's colours change.
    key = hashlib.sha1(f"{c['base00']}{c['base01']}{accent}{w}x{h}".encode()).hexdigest()[:8]
    out = GRADIENTS_DIR / f"{palette.slug}-{key}.png"
    if out.is_file():
        return out
    ground, lift, acc = hex_to_rgb(c["base00"]), hex_to_rgb(c["base01"]), hex_to_rgb(accent)
    sw, sh = 320, 180   # drawn small, smoothed up
    small = Image.new("RGB", (sw, sh))
    px = small.load()
    for y in range(sh):
        for x in range(sw):
            u, v = x / (sw - 1), y / (sh - 1)
            col = mix(ground, lift, (u * 0.35 + (1 - v) * 0.65) ** 1.4 * 0.9)
            d = ((u - 0.85) ** 2 + ((v - 1.05) * 0.6) ** 2) ** 0.5
            px[x, y] = tuple(round(k) for k in mix(col, acc, max(0.0, 1 - d / 0.75) ** 2 * 0.10))
    big = small.resize((w, h), Image.BILINEAR)
    big = ImageChops.add(big, Image.effect_noise((w, h), 1.6).convert("RGB"), 1, -128)
    GRADIENTS_DIR.mkdir(parents=True, exist_ok=True)
    for old in GRADIENTS_DIR.glob(f"{palette.slug}-????????.png"):
        old.unlink(missing_ok=True)   # this theme's, from before its colours changed
    big.save(out)
    return out


def apply(palette: Palette, dry_run: bool = False) -> dict:
    if not _gsettings_available():
        return {"name": NAME, "skipped": "gsettings not found in PATH"}
    src = palette.wallpaper_path()
    made = False
    if not src:
        if palette.wallpaper:
            return {"name": NAME, "skipped": f"wallpaper not found at {palette.wallpaper}"}
        if not _ours(_current_uri(KEYS[0])):
            return {"name": NAME, "skipped": "no wallpaper for this theme, and the desktop has a "
                                             "picture of your own: leaving it alone"}
        if dry_run:
            return {"name": NAME, "would_set": f"a gradient from {palette.slug}'s colours "
                                               f"(in {GRADIENTS_DIR}), replacing the "
                                               f"last theme's picture"}
        src, made = gradient(palette), True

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

    if not errors:
        LAST_SET.parent.mkdir(parents=True, exist_ok=True)
        LAST_SET.write_text(uri + "\n")
    result: dict = {
        "name": NAME,
        "config_set": f"GNOME background -> {'a gradient from its colours' if made else src.name}",
        "prior": " / ".join(prior),
    }
    if errors:
        result["errors"] = errors
    return result
