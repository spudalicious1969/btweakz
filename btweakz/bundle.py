"""`.btweakz` files: one theme, with its picture, to hand to someone.

A zip, the way an .epub is: the first entry is an uncompressed `mimetype` (so the system can tell
the file by its first bytes), then `btweakz.json` (format, slug, name, who shared it), `theme.toml`
and, if it has one, `picture.<ext>`. Only colours and a picture: nothing in it runs.

The packages register the file type and the `btweakz://` link, so opening either one opens the
window, which asks before adding anything. `btweakz://get/<slug>` only ever fetches
`t/<slug>/<slug>.btweakz` from the gallery.
"""
from __future__ import annotations

import io
import json
import re
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from . import library
from .palette import BASE16_KEYS, IMAGE_EXTS, WALLPAPERS_DIR, Palette, write_wallpaper
from .pictures import picture_format, too_big

MIME = "application/x-btweakz"
EXT = ".btweakz"
SCHEME = "btweakz"
FORMAT = 1
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
MAX_FILE = 60 * 1024 * 1024          # what a .btweakz may weigh, picture and all
MAX_PICTURE = 50 * 1024 * 1024
MAX_THEME = 64 * 1024


class BundleError(Exception):
    """Something to tell the person, in words they can act on."""


@dataclass
class Bundle:
    slug: str
    name: str
    by: str
    toml_text: str
    palette: Palette
    picture: bytes | None
    picture_ext: str | None


# ---- making one

_OWN = object()


def pack(p: Palette, toml_text: str | None = None, by: str = "", picture=_OWN) -> bytes:
    """The .btweakz bytes for a theme on this computer (its picture included, if it has one).
    `picture` overrides where the picture comes from (the gallery's shared themes keep theirs
    beside the theme); None packs the colours only."""
    if toml_text is None:
        toml_text = Path(library.find(p.slug)).read_text()
    pic = p.wallpaper_path() if picture is _OWN else (Path(picture) if picture else None)
    if pic is not None and pic.suffix.lower() not in IMAGE_EXTS:
        pic = None
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "theme.toml"
        t.write_text(toml_text)
        # Inside the file the picture is always picture.<ext>; the theme names it that way.
        write_wallpaper(t, f"{p.slug}{pic.suffix.lower()}" if pic else None)
        toml_text = t.read_text()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), MIME, compress_type=zipfile.ZIP_STORED)
        meta = {"format": FORMAT, "slug": p.slug, "name": p.name, "by": by}
        z.writestr("btweakz.json", json.dumps(meta, ensure_ascii=False, indent=1) + "\n",
                   compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("theme.toml", toml_text, compress_type=zipfile.ZIP_DEFLATED)
        if pic is not None:
            z.write(pic, f"picture{pic.suffix.lower()}", compress_type=zipfile.ZIP_STORED)
    return buf.getvalue()


# ---- reading one

def read(data: bytes) -> Bundle:
    """Check and read a .btweakz. Raises BundleError for anything that isn't one."""
    if len(data) > MAX_FILE:
        raise BundleError("That file is too big to be a Btweakz theme.")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise BundleError("That isn't a Btweakz theme file (it isn't a zip).") from None
    with z:
        names = {i.filename: i for i in z.infolist()}
        if "theme.toml" not in names or "btweakz.json" not in names:
            raise BundleError("That isn't a Btweakz theme file (no theme inside).")
        pics = [n for n in names if n.startswith("picture.") and Path(n).suffix.lower() in IMAGE_EXTS]
        if names["theme.toml"].file_size > MAX_THEME or names["btweakz.json"].file_size > MAX_THEME:
            raise BundleError("That theme file is damaged (its theme is far too big).")
        if pics and names[pics[0]].file_size > MAX_PICTURE:
            raise BundleError("That theme's picture is too big.")
        try:
            meta = json.loads(z.read("btweakz.json"))
            toml_text = z.read("theme.toml").decode()
            picture = z.read(pics[0]) if pics else None
        except (ValueError, UnicodeDecodeError, zipfile.BadZipFile, KeyError) as err:
            raise BundleError(f"That theme file is damaged: {err}") from None
    # Its name says picture.png; what matters is what the bytes are (GHSA-7mmm-r487-qqxv).
    if picture is not None and picture_format(picture) is None:
        raise BundleError("That theme's picture isn't a real picture, so the theme wasn't taken.")
    if picture is not None and too_big(picture):   # GHSA-4wq9-7823-7q8f: pixels, not bytes
        raise BundleError("That theme's picture has far more pixels than any screen, so the theme "
                          "wasn't taken.")
    if not isinstance(meta, dict) or meta.get("format", 0) > FORMAT:
        raise BundleError("That theme was made by a newer Btweakz. Update Btweakz, then open it again.")
    slug = str(meta.get("slug", ""))
    if not SLUG.match(slug):
        raise BundleError("That theme file is damaged (its name isn't one Btweakz uses).")
    # The same reader every theme goes through, before anything is saved.
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / f"{slug}.toml"
        probe.write_text(toml_text)
        try:
            p = Palette.from_toml(probe)
        except Exception as err:  # noqa: BLE001 — anything unreadable is simply not taken
            raise BundleError(f"The theme inside couldn't be read: {err}") from None
    return Bundle(slug=slug, name=p.name, by=str(meta.get("by") or "")[:60], toml_text=toml_text,
                  palette=p, picture=picture, picture_ext=Path(pics[0]).suffix.lower() if pics else None)


def load(target: str) -> Bundle:
    """A .btweakz from a file path, a file:// URI or a btweakz://get/<slug> link."""
    if target.startswith(f"{SCHEME}:"):
        return read(fetch_link(target))
    if target.startswith("file://"):
        from urllib.parse import unquote, urlparse
        target = unquote(urlparse(target).path)
    path = Path(target).expanduser()
    if not path.is_file():
        raise BundleError(f"There's no file at {target}.")
    if path.stat().st_size > MAX_FILE:
        raise BundleError("That file is too big to be a Btweakz theme.")
    return read(path.read_bytes())


def link_slug(link: str) -> str:
    """btweakz://get/<slug> → <slug>, or BundleError."""
    m = re.fullmatch(rf"{SCHEME}://get/([a-z0-9][a-z0-9-]{{0,60}})/?", link.strip())
    if not m:
        raise BundleError("That Btweakz link isn't one this version understands.")
    return m.group(1)


def fetch_link(link: str) -> bytes:
    from . import online
    slug = link_slug(link)
    try:
        return online._fetch(f"t/{slug}/{slug}{EXT}", MAX_FILE, timeout=180)
    except online.ShareError as err:
        if "(404)" in str(err):
            raise BundleError(f"The gallery has no theme called '{slug}' any more.") from None
        raise BundleError(str(err)) from None


# ---- adding one

def have(b: Bundle) -> str | None:
    """The slug of a theme here with exactly these colours (the same theme), else None."""
    for slug in [b.slug] + [f"{b.slug}-{n}" for n in range(2, 10)]:
        f = library.find(slug)
        if f is None:
            continue
        try:
            mine = Palette.from_toml(f)
        except Exception:  # noqa: BLE001
            continue
        if all(mine.colors[k].lower() == b.palette.colors[k].lower() for k in BASE16_KEYS):
            return slug
    return None


def missing_picture(b: Bundle, same: str | None) -> bool:
    """The same theme is here without a picture, and this file has one. Whether that picture is
    the theme's own, nobody can tell from here: see lost_picture()."""
    if not same or b.picture is None:
        return False
    try:
        return Palette.from_toml(library.find(same)).wallpaper_path() is None
    except Exception:  # noqa: BLE001
        return False


def lost_picture(b: Bundle, same: str | None) -> bool:
    """missing_picture(), and the theme really HAD one to lose (#11): its own `wallpaper` line
    names a file that's gone, or the shipped original names one. Most shipped themes never had a
    picture, so for them the file's picture is whatever the sender chose: an offer, not a repair."""
    if not missing_picture(b, same):
        return False
    try:
        if Palette.from_toml(library.find(same)).wallpaper:
            return True
        original = library.SHIPPED_DIR / f"{same}.toml"
        return original.is_file() and bool(Palette.from_toml(original).wallpaper)
    except Exception:  # noqa: BLE001
        return False


def add(b: Bundle, take_picture: bool = False) -> str:
    """Put the theme (and its picture) on this computer. Returns its slug here.

    Never overwrites: a different theme that already has the slug gets this one beside it as
    <slug>-2 (and "… (2)" if its name is taken too); the same theme already here is left alone,
    except for its picture: put back when it was lost, given when `take_picture` says so.
    """
    same = have(b)
    if same:
        # The same colours are here, but if that theme has lost its picture (Remove, or a copy
        # made without one), the picture in this file gives it back. Opening a theme's file
        # again is how a person tries to repair it.
        if lost_picture(b, same) or (take_picture and missing_picture(b, same)):
            _give_picture(library.editable(same), same, b)
            library.changed()
        return same
    slug, n = b.slug, 1
    while library.exists(slug):
        n += 1
        slug = f"{b.slug}-{n}"
    text = b.toml_text
    # The file's id clashed; only say "(2)" when the name you'd see clashes too.
    taken = set()
    for f in library.files():
        try:
            taken.add(Palette.from_toml(f).name.casefold())
        except Exception:  # noqa: BLE001
            pass
    if n > 1 and b.name.casefold() in taken:
        text = re.sub(r'(?m)^(name\s*=\s*)"(.*)"\s*$', lambda m: f'{m.group(1)}"{m.group(2)} ({n})"', text, count=1)
    path = library.new_path(slug)
    path.write_text(text)
    library.changed()
    if b.picture is not None:
        _give_picture(path, slug, b)
    else:
        write_wallpaper(path, None)
    return slug


def _give_picture(path: Path, slug: str, b: Bundle) -> None:
    """Save the bundle's picture among this person's wallpapers and point the theme at it."""
    WALLPAPERS_DIR.mkdir(parents=True, exist_ok=True)
    pic = WALLPAPERS_DIR / f"{slug}{b.picture_ext}"
    if pic.exists() and pic.read_bytes() != b.picture:
        k = 2
        while (WALLPAPERS_DIR / f"{slug}-{k}{b.picture_ext}").exists():
            k += 1
        pic = WALLPAPERS_DIR / f"{slug}-{k}{b.picture_ext}"
    pic.write_bytes(b.picture)
    write_wallpaper(path, pic.name)
