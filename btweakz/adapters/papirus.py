"""Papirus folder-icon adapter — folders join the theme switch.

Drives the papirus_tint engine (btweakz/papirus_tint.py, folded in 2026-12-14)
to bake a folder-color variant for the active palette and point papirus-folders
at it. Icons land in /usr/share/icons/Papirus as `btz-<slug>` (mono) and
`btz-<slug>-yaru` (two-tone) — the btz- prefix is the icon-land marker
convention: generated variants are always distinguishable from hand-curated
sets (everforest-*), and cleanup is one
`sudo find /usr/share/icons/Papirus -name '*btz-*' -delete`.

Color roles (theme TOML `[overrides.papirus]` accepts a base16 slot name or a
raw "#rrggbb" for each):
  accent      folder color. Default: wallhaven.representative_slot — the
              accent that best characterizes the theme family.
  flavor      "yaru" (default) or "mono" — which variant papirus-folders
              activates. Both are always baked.
  body_front  yaru body neutrals. Defaults derived from the palette:
  body_back   back = mix(base01, base02), front = base02 lightened +0.03 —
              formula reverse-engineered from Brent's hand-picked Everforest
              body (#4f585e/#3d484d), which it reproduces within ~1 L%.

Undo: `sudo papirus-folders -t <theme> -D` restores stock blue; the baked
variants are purely additive (new filenames, nothing stock is touched).
Papirus package upgrades may clobber installed variants — re-apply after.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .. import admin
from ..admin import q
from ..palette import Palette, hex_to_rgb
from ..sources.wallhaven import representative_slot

NAME = "papirus"

ICON_ROOT = Path("/usr/share/icons/Papirus")
STAGE = Path.home() / ".cache" / "btweakz" / "papirus-stage"

DEFAULT_FLAVOR = "yaru"


def targets(palette_name: str | None = None) -> list[Path]:
    # Purely additive: baked variants use new filenames, papirus-folders'
    # relink is reversible with -D. Nothing user-owned to snapshot.
    return []


# ---- color derivation -------------------------------------------------------

def _resolve_hex(palette: Palette, role: str, default_hex: str) -> str:
    """Role override may be a base16 slot name or a raw #rrggbb."""
    value = palette.overrides.get(NAME, {}).get(role)
    if value is None:
        return default_hex
    if re.fullmatch(r"#[0-9a-fA-F]{6}", value):   # a raw colour; anything else falls back
        return value.lower()
    if value in palette.colors:
        return palette.colors[value]
    return default_hex


def _mix(hex_a: str, hex_b: str, t: float = 0.5) -> str:
    a, b = hex_to_rgb(hex_a), hex_to_rgb(hex_b)
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _lighten(hex_c: str, dl: float) -> str:
    from .. import papirus_tint as pt
    h, l, s = pt.hex2hls(hex_c)
    return pt.hls2hex(h, l + dl, s)


def derive_colors(palette: Palette) -> dict:
    """All folder colors for this palette: accent, flavor, yaru body pair."""
    override = palette.overrides.get(NAME, {}).get("accent")
    accent_slot = override if override else representative_slot(palette)
    accent = _resolve_hex(palette, "accent", palette.colors[representative_slot(palette)])
    flavor = palette.overrides.get(NAME, {}).get("flavor", DEFAULT_FLAVOR)
    if flavor not in ("mono", "yaru"):
        flavor = DEFAULT_FLAVOR
    body_back = _resolve_hex(
        palette, "body_back",
        _mix(palette.colors["base01"], palette.colors["base02"]))
    body_front = _resolve_hex(
        palette, "body_front",
        _lighten(palette.colors["base02"], 0.03))
    return {
        "accent": accent,
        "accent_slot": accent_slot,
        "flavor": flavor,
        "body_front": body_front,
        "body_back": body_back,
    }


# ---- system integration -----------------------------------------------------

def _icon_theme() -> str:
    """Current icon theme if it's a Papirus flavor, else Papirus-Dark."""
    try:
        out = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip().strip("'\"")
        if out.startswith("Papirus"):
            return out
    except Exception:
        pass
    return "Papirus-Dark"


def _active_icon_theme() -> str:
    try:
        return subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"],
            capture_output=True, text=True, timeout=10,
        ).stdout.strip().strip("'\"")
    except Exception:
        return ""


def unseen(palette: Palette) -> str | None:
    """The coloured folders only show in a Papirus icon theme, and nothing switches to one
    (Ubuntu starts on Yaru; GNOME Settings has no icon-theme choice). If the folders can be
    coloured but the desktop isn't showing Papirus, the Papirus to switch to for this theme
    (Papirus-Dark for a dark one); else None. Never switched for the person (issue #2):
    the app offers it, `btweakz report` lists it, apply says so."""
    if not ICON_ROOT.is_dir() or not shutil.which("papirus-folders") or not shutil.which("gsettings"):
        return None
    now = _active_icon_theme()
    if not now or now.startswith("Papirus"):
        return None
    from ..palette import hex_to_rgb as rgb
    r, g, b = rgb(palette.colors["base00"])
    return "Papirus-Dark" if (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 < 0.5 else "Papirus"


def use(theme: str) -> None:
    """Switch the desktop's icons to a Papirus flavour: the person's own setting, no password."""
    subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "icon-theme", theme],
                   check=True, timeout=10)


def _swatch(hex_color: str, width: int = 5) -> str:
    r, g, b = hex_to_rgb(hex_color)
    return f"\x1b[48;2;{r};{g};{b}m{' ' * width}\x1b[0m"


def _preview(colors: dict) -> str:
    from .. import papirus_tint as pt
    mono = pt.mono_shades(colors["accent"])
    m = [mono[pt.MONO_TPL[k]] for k in ("front", "back", "deep")]
    y = [colors["body_front"], colors["body_back"], colors["accent"]]
    lines = [
        f"accent {colors['accent']} (from {colors['accent_slot']})"
        f"   active flavor: {colors['flavor']}",
        "mono  " + " ".join(f"{_swatch(h)} {h}" for h in m),
        "yaru  " + " ".join(f"{_swatch(h)} {h}" for h in y) + "   (body/body/tab)",
    ]
    return "\n".join(lines)


def apply(palette: Palette, dry_run: bool = False) -> dict:
    from .. import papirus_tint as pt
    if not ICON_ROOT.is_dir():
        return {"note": f"skipped — {ICON_ROOT} not found (Papirus not installed?)"}
    folders = shutil.which("papirus-folders")
    if not folders:
        return {"note": "skipped — papirus-folders not found (Papirus's folder-colour tool; "
                        "it isn't always packaged with the icon theme)"}

    colors = derive_colors(palette)
    variant = f"btz-{palette.slug}"
    active = variant if colors["flavor"] == "mono" else f"{variant}-yaru"
    theme = _icon_theme()

    if dry_run:
        return {
            "would_bake": f"{variant} + {variant}-yaru -> {ICON_ROOT}",
            "would_run": f"(as admin) papirus-folders -t {theme} -u -C {active}",
            "preview": _preview(colors),
        }

    # Bake both flavors fresh every time (idempotent, ~1s) so palette edits
    # and override changes always land.
    if STAGE.is_dir():
        shutil.rmtree(STAGE)
    counts = pt.bake_pair(variant, colors["accent"],
                          colors["body_front"], colors["body_back"], str(STAGE))

    admin.run(f"cp -r {q(STAGE)}/. {q(ICON_ROOT)}\n"
              f"USER_HOME={q(Path.home())} {q(folders)} -t {q(theme)} -u -C {q(active)}\n",
              "Colouring the folders", timeout=300)
    # Repaint open Files windows (GNOME restarts nautilus on demand).
    # A courtesy: it can hang with no desktop session (ssh, a tty), which mustn't fail the folders.
    if shutil.which("nautilus"):
        try:
            subprocess.run(["nautilus", "-q"], capture_output=True, timeout=10)
        except subprocess.TimeoutExpired:
            pass

    n = sum(f + l for f, l in counts.values())
    hidden = unseen(palette)
    result = {
        "config_set": f"folders -> {active} on {theme}",
        "wrote": [f"{ICON_ROOT}/*/places/*{variant}* ({n} icons, both flavors)"],
        "note": f"accent {colors['accent']} from {colors['accent_slot']}"
                + ("" if colors["flavor"] == DEFAULT_FLAVOR
                   else f", flavor override: {colors['flavor']}")
                + ("" if not hidden else
                   f". You won't see them: your icons are {_active_icon_theme()}, not Papirus. "
                   f"Switch with the app's Use Papirus button, or: "
                   f"gsettings set org.gnome.desktop.interface icon-theme {hidden}"),
    }
    return result
