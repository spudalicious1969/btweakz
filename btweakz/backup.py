"""One on-demand save point: the "known good" state of everything btweakz touches."""
from __future__ import annotations

import json
import zipfile
from datetime import datetime
from pathlib import Path

from .adapters import background

KNOWN_GOOD = Path.home() / ".config" / "btweakz" / "known-good.zip"
META_ENTRY = ".btweakz-known-good.json"


def save(files: list[Path], slug: str, name: str) -> Path:
    """Replace the save point. Files outside home are left out: they're generated, and
    the re-apply in restore rewrites them."""
    home = Path.home()
    meta = {"slug": slug, "name": name, "saved": datetime.now().isoformat(timespec="seconds"),
            "wallpaper": background.current()}
    KNOWN_GOOD.parent.mkdir(parents=True, exist_ok=True)
    partial = KNOWN_GOOD.with_suffix(".partial")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            resolved = f.resolve()
            if resolved.is_file() and resolved.is_relative_to(home):
                zf.write(resolved, str(resolved.relative_to(home)))
        zf.writestr(META_ENTRY, json.dumps(meta))
    partial.replace(KNOWN_GOOD)  # a failed save must not cost the old one
    return KNOWN_GOOD


def known_good() -> dict | None:
    if not KNOWN_GOOD.exists():
        return None
    try:
        with zipfile.ZipFile(KNOWN_GOOD) as zf:
            return json.loads(zf.read(META_ENTRY))
    except (zipfile.BadZipFile, KeyError, ValueError):
        return None


def restore() -> str:
    """Put the saved files and wallpaper back; returns the slug the caller must re-apply."""
    with zipfile.ZipFile(KNOWN_GOOD) as zf:
        meta = json.loads(zf.read(META_ENTRY))
        zf.extractall(Path.home(), [n for n in zf.namelist() if n != META_ENTRY])
    background.set_uris(meta["wallpaper"])
    return meta["slug"]
