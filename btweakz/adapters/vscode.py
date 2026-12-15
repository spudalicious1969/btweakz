"""VS Code on THIS box: install the btweakz .vsix theme and select it.

The same installable theme `btweakz export-vscode` / the gallery offer for machines
Btweakz can't reach (work keeps that route, plus the paste block). Here, wherever the
`code` CLI exists, every apply builds the .vsix and runs
`code --install-extension <vsix> --force`. Added 2026-12-07 for makkymac;
boxxybox's Claude pointed at the .vsix route (1369789 made it the main
download) over a settings.json merge, so both boxes run one route.

- Both ids are stable (see exporters/vscode.py), so each install is an UPDATE
  of `spudalicious.btweakz-theme` and the selected theme id stays `btweakz`.
- settings.json is touched only to point `workbench.colorTheme` at "btweakz",
  and only when it doesn't already. The edit is textual (one value, or one line
  inserted after the opening brace), so his JSONC comments survive, the same
  approach the fastfetch adapter takes with its config.
- Skips where there's no `code` CLI.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from ..exporters import vscode as exporter
from ..palette import Palette

NAME = "vscode"

SETTINGS = Path.home() / ".config" / "Code" / "User" / "settings.json"
# The current theme as a file, kept on every apply (VS Code here or not), to install by hand on
# another computer: Extensions → ⋯ → Install from VSIX…
VSIX_FILE = Path.home() / ".config" / "btweakz" / "vscode" / "btweakz-theme.vsix"
THEME_ID = exporter.VSIX_THEME_ID
_KEY = re.compile(r'("workbench\.colorTheme"\s*:\s*)"((?:[^"\\]|\\.)*)"')


def targets(palette_name: str | None = None) -> list[Path]:
    return [SETTINGS]


def _code() -> str | None:
    return os.environ.get("BTWEAKZ_CODE") or shutil.which("code")


def _select_theme() -> str:
    """Point workbench.colorTheme at the btweakz theme. Returns what changed."""
    text = SETTINGS.read_text() if SETTINGS.exists() else ""
    m = _KEY.search(text)
    if m:
        if m.group(2) == THEME_ID:
            return "already selected"
        new = text[:m.start()] + f'{m.group(1)}"{THEME_ID}"' + text[m.end():]
        SETTINGS.write_text(new)
        return f"colorTheme {m.group(2)!r} -> {THEME_ID!r}"
    line = f'    "workbench.colorTheme": "{THEME_ID}"'
    brace = text.find("{")
    if brace < 0:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text("{\n" + line + "\n}\n")
    else:
        rest = text[brace + 1:]
        sep = "," if rest.strip() and not rest.strip().startswith("}") else ""
        SETTINGS.write_text(text[:brace + 1] + "\n" + line + sep + rest)
    return f"colorTheme set to {THEME_ID!r}"


def apply(palette: Palette, dry_run: bool = False) -> dict:
    code = _code()
    if dry_run:
        out = {"name": NAME, "would_write": [str(VSIX_FILE)]}
        if code:
            out["would_install"] = f"btweakz theme ({palette.name}) via {code}"
            out["would_set"] = f"{SETTINGS}: workbench.colorTheme = {THEME_ID}"
        return out
    VSIX_FILE.parent.mkdir(parents=True, exist_ok=True)
    VSIX_FILE.write_bytes(exporter.vsix(palette))
    if not code:
        return {"name": NAME, "wrote": [str(VSIX_FILE)],
                "note": "no VS Code here; the theme file is kept for another computer"}
    r = subprocess.run([code, "--install-extension", str(VSIX_FILE), "--force"],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return {"name": NAME, "wrote": [str(VSIX_FILE)],
                "skipped": f"code --install-extension failed: {(r.stderr or r.stdout).strip()[:200]}"}
    return {"name": NAME, "wrote": [str(VSIX_FILE)], "installed": f"btweakz theme ({palette.name})",
            "config_set": _select_theme()}
