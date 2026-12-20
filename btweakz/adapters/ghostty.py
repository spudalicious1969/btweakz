from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
from pathlib import Path

from ..palette import Palette

NAME = "ghostty"

CONFIG_DIR = Path.home() / ".config" / "ghostty"
# Ghostty 1.2+ also reads `config.ghostty`; makkymac (2026-12-06) uses that name.
# Edit whichever one exists, so the adapter never starts a second file beside it.
CONFIG_FILE = next((f for f in (CONFIG_DIR / "config.ghostty", CONFIG_DIR / "config") if f.exists()),
                   CONFIG_DIR / "config")
THEMES_DIR = CONFIG_DIR / "themes"


def _theme_path(name: str) -> Path:
    return THEMES_DIR / name


def targets(palette_name: str | None = None) -> list[Path]:
    out = [CONFIG_FILE]
    if palette_name:
        out.append(_theme_path(palette_name))
    return out


def _render_theme(palette: Palette) -> str:
    lines = []
    for i, h in enumerate(palette.ansi()):
        lines.append(f"palette = {i}={h}")
    # 16..21: the six colours the 16 leave out, so a tmux on another computer can ask for
    # any theme colour by number and get this theme's (see palette.EXTRA_FROM_BASE16).
    for i, h in enumerate(palette.ansi_extra(), start=16):
        lines.append(f"palette = {i}={h}")
    lines.append(f"background = {palette.hex('base00')}")
    lines.append(f"foreground = {palette.hex('base05')}")
    lines.append(f"cursor-color = {palette.hex('base05')}")
    lines.append(f"cursor-text = {palette.hex('base00')}")
    lines.append(f"selection-background = {palette.hex('base02')}")
    lines.append(f"selection-foreground = {palette.hex('base05')}")
    return "\n".join(lines) + "\n"


def _set_config_theme(name: str) -> tuple[bool, str]:
    if not CONFIG_FILE.exists():
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(f"theme = {name}\n")
        return True, ""
    lines = CONFIG_FILE.read_text().splitlines(keepends=True)
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        if key.strip() == "theme":
            prior = value.strip()
            if prior == name:
                return False, prior
            lines[i] = f"theme = {name}\n"
            CONFIG_FILE.write_text("".join(lines))
            return True, prior
    text = "".join(lines)
    if text and not text.endswith("\n"):
        text += "\n"
    text += f"theme = {name}\n"
    CONFIG_FILE.write_text(text)
    return True, ""


def _reload_running() -> str:
    """Tell a running Ghostty to re-read its config. Ghostty keeps one process for every
    window, so without this a new window still wears the theme it started with (2026-12-19:
    tmux asked for colour 18 and got the stock blue). SIGUSR2 reloads from 1.2 on; before
    that it KILLS the process, so the version is checked first."""
    exe = shutil.which("ghostty")
    if not exe:
        return ""
    try:
        out = subprocess.run([exe, "+version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return "couldn't read Ghostty's version; reload it yourself (Ctrl+Shift+,)"
    m = re.search(r"Ghostty (\d+)\.(\d+)", out)
    if not m or (int(m[1]), int(m[2])) < (1, 2):
        return "Ghostty older than 1.2; reload it yourself (Ctrl+Shift+,)"
    # Not `pkill -x ghostty`: Ghostty's own actions (`ghostty +list-themes`, `+boo`, ...) are
    # processes named ghostty too, and SIGUSR2 kills them (#13). Only the GUI is signalled.
    r = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "ghostty"],
                       capture_output=True, text=True)
    sent = False
    for pid in r.stdout.split():
        try:
            argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if len(argv) > 1 and argv[1].startswith(b"+"):
            continue
        try:
            os.kill(int(pid), signal.SIGUSR2)
            sent = True
        except (OSError, ValueError):
            pass
    return "reloaded the running Ghostty" if sent else ""


def apply(palette: Palette, dry_run: bool = False) -> dict:
    theme_path = _theme_path(palette.slug)
    theme_text = _render_theme(palette)
    if dry_run:
        return {
            "name": NAME,
            "would_write": [str(theme_path)],
            "would_set": f"{CONFIG_FILE}: theme = {palette.slug}",
            "preview": theme_text,
        }
    THEMES_DIR.mkdir(parents=True, exist_ok=True)
    theme_path.write_text(theme_text)
    changed, prior = _set_config_theme(palette.slug)
    return {
        "name": NAME,
        "wrote": [str(theme_path)],
        "config_set": f"theme = {palette.slug}",
        "prior": prior,
        "changed": changed,
        "note": _reload_running(),
    }
