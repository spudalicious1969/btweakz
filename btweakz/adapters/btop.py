"""btop: a theme file, the color_theme line in btop.conf, and a running btop told to reload.

btop writes btop.conf from memory when it quits, if anything in it is new to it. On its first run ever
that's everything, so a theme applied before then was lost: the file is started here if it isn't there
(btop fills in the rest), and an open btop reads it again at once.
"""
from __future__ import annotations

import os
import signal
from pathlib import Path

from ..palette import Palette

NAME = "btop"

CONFIG_DIR = Path.home() / ".config" / "btop"
CONFIG_FILE = CONFIG_DIR / "btop.conf"
USER_THEMES_DIR = CONFIG_DIR / "themes"


def _theme_path(name: str) -> Path:
    return USER_THEMES_DIR / f"{name}.theme"


def targets(palette_name: str | None = None) -> list[Path]:
    out = [CONFIG_FILE]
    if palette_name:
        out.append(_theme_path(palette_name))
    return out


# (theme[key], base16 slot or "" for transparent)
SLOT_MAP = [
    ("main_bg", ""),
    ("main_fg", "base05"),
    ("title", "base05"),
    ("hi_fg", "base08"),
    ("selected_bg", "base02"),
    ("selected_fg", "base05"),
    ("inactive_fg", "base03"),
    ("graph_text", "base04"),
    ("meter_bg", "base01"),
    ("proc_misc", "base0B"),
    ("cpu_box", "base03"),
    ("mem_box", "base03"),
    ("net_box", "base03"),
    ("proc_box", "base03"),
    ("div_line", "base03"),
    # gradients: start, mid, end
    ("temp_start", "base0D"), ("temp_mid", "base0A"), ("temp_end", "base08"),
    ("cpu_start", "base0B"), ("cpu_mid", "base0A"), ("cpu_end", "base08"),
    ("free_start", "base03"), ("free_mid", "base0B"), ("free_end", "base0C"),
    ("cached_start", "base03"), ("cached_mid", "base0C"), ("cached_end", "base0D"),
    ("available_start", "base03"), ("available_mid", "base09"), ("available_end", "base0A"),
    ("used_start", "base03"), ("used_mid", "base08"), ("used_end", "base0E"),
    ("download_start", "base01"), ("download_mid", "base0D"), ("download_end", "base0C"),
    ("upload_start", "base01"), ("upload_mid", "base0E"), ("upload_end", "base0A"),
    ("process_start", "base0B"), ("process_mid", "base0A"), ("process_end", "base08"),
]


def _render_theme(palette: Palette) -> str:
    lines = [f"# btop theme: {palette.name}"]
    if palette.description:
        lines.append(f"# {palette.description}")
    lines.append("")
    for key, slot in SLOT_MAP:
        value = "" if slot == "" else palette.hex(slot)
        lines.append(f'theme[{key}]="{value}"')
    return "\n".join(lines) + "\n"


def _set_color_theme(theme_file: Path) -> tuple[bool, str]:
    target = str(theme_file)
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(f'color_theme = "{target}"\n')
        return True, ""
    lines = CONFIG_FILE.read_text().splitlines(keepends=True)
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            continue
        if stripped.startswith("color_theme"):
            # btop uses: color_theme = "..."   (bashtop used color_theme="...")
            _, _, rhs = stripped.partition("=")
            prior = rhs.strip().strip('"')
            if prior == target:
                return False, prior
            lines[i] = f'color_theme = "{target}"\n'
            CONFIG_FILE.write_text("".join(lines))
            return True, prior
    return False, ""


def _reload() -> bool:
    """Have every open btop of this person's read its settings again. False if one is too old to."""
    ok = True
    for d in Path("/proc").glob("[0-9]*"):
        try:
            if d.stat().st_uid != os.getuid() or (d / "comm").read_text().strip() != "btop":
                continue
            caught = next(l for l in (d / "status").read_text().splitlines() if l.startswith("SigCgt:"))
            # An older btop doesn't listen for SIGUSR2, and it would end it.
            if int(caught.split()[1], 16) >> (signal.SIGUSR2 - 1) & 1:
                os.kill(int(d.name), signal.SIGUSR2)
            else:
                ok = False
        except (OSError, StopIteration, ValueError):
            continue
    return ok


def apply(palette: Palette, dry_run: bool = False) -> dict:
    theme_path = _theme_path(palette.slug)
    theme_text = _render_theme(palette)
    if dry_run:
        return {
            "name": NAME,
            "would_write": [str(theme_path)],
            "would_set": f'{CONFIG_FILE}: color_theme = "{theme_path}"',
            "preview": theme_text,
        }
    USER_THEMES_DIR.mkdir(parents=True, exist_ok=True)
    theme_path.write_text(theme_text)
    changed, prior = _set_color_theme(theme_path)
    result = {
        "name": NAME,
        "wrote": [str(theme_path)],
        "config_set": f'color_theme = "{theme_path}"',
        "prior": prior,
        "changed": changed,
    }
    if not _reload():
        result["note"] = "btop: close it and open it again to see the theme"
    return result
