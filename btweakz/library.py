"""Where themes live: the ones Btweakz ships, and the ones this person made.

Shipped themes sit beside the code (`themes/`), which a .deb or .rpm puts in a system
folder nobody can write to. So everything a person makes or changes goes to their own
folder, and every reader sees both, theirs winning when two share a slug.

Changing a shipped theme (its wallpaper, its tmux roles) copies it into the user's folder
first and edits the copy: the shipped file stays as it came, and an update can't undo it.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

SHIPPED_DIR = Path(__file__).resolve().parent.parent / "themes"
USER_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "btweakz" / "themes"


def changed() -> None:
    """A theme was added, or its colours changed: refresh what lists the library (the start
    page's palette drawer), so it shows without waiting for the next apply. Never fails the save."""
    try:
        from .adapters import startpage
        startpage.refresh()
    except Exception:  # noqa: BLE001 — the theme is saved; a stale list only waits for the next apply
        pass


def files() -> list[Path]:
    """Every theme file, one per slug (the user's copy over a shipped one), by slug."""
    found = {p.stem: p for p in SHIPPED_DIR.glob("*.toml")}
    found.update({p.stem: p for p in USER_DIR.glob("*.toml")})
    return [found[s] for s in sorted(found)]


def find(slug: str) -> Path | None:
    for d in (USER_DIR, SHIPPED_DIR):
        p = d / f"{slug}.toml"
        if p.is_file():
            return p
    return None


def exists(slug: str) -> bool:
    return find(slug) is not None


def is_own(slug: str) -> bool:
    """Made (or changed) by this person, so it's theirs to share."""
    return (USER_DIR / f"{slug}.toml").is_file()


def own_path(slug: str) -> Path:
    """This person's file for the theme (it may not exist)."""
    return USER_DIR / f"{slug}.toml"


def shipped(slug: str) -> bool:
    """One that came with Btweakz (the person's own file, if any, is a changed copy of it)."""
    return (SHIPPED_DIR / f"{slug}.toml").is_file()


def free_slug(palette, themes_dir: Path = USER_DIR) -> bool:
    """Give a newly made theme a slug no theme has yet, the way adding a shared theme does:
    <slug>-2, -3…, and "… (2)" on its name when the name is taken too. Never overwrites a theme
    someone may have tuned by hand. Changes `palette` in place; True when it had to move."""
    def taken(s: str) -> bool:
        return (themes_dir / f"{s}.toml").is_file() or exists(s)
    base, n = palette.slug, 1
    while taken(palette.slug):
        n += 1
        palette.slug = f"{base}-{n}"
    if n > 1:
        from .palette import Palette
        names = set()
        for f in [*files(), *themes_dir.glob("*.toml")]:
            try:
                names.add(Palette.from_toml(f).name.casefold())
            except Exception:  # noqa: BLE001
                pass
        if palette.name.casefold() in names:
            palette.name = f"{palette.name} ({n})"
    return n > 1


def new_path(slug: str) -> Path:
    """Where a newly made theme is written."""
    USER_DIR.mkdir(parents=True, exist_ok=True)
    return USER_DIR / f"{slug}.toml"


def editable(slug: str) -> Path:
    """The file to change for this theme: the user's own, copied from the shipped one if need be."""
    own = USER_DIR / f"{slug}.toml"
    if not own.is_file():
        shipped = SHIPPED_DIR / f"{slug}.toml"
        if not shipped.is_file():
            raise FileNotFoundError(f"no theme '{slug}'")
        USER_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copy2(shipped, own)
    return own
