"""The online gallery (https://btweakz.spudalicio.us): share your themes, browse and get others'.

Share: the gallery takes the theme file and its picture, and someone looks at it before it appears
there with your name on it. No account: you just say what name to show. Only themes you made (or
changed) can be shared: they're the ones in your own theme folder.

Browse / get: the gallery's themes.json lists every theme on it. `get` puts a theme in your own
folder and its picture in your wallpapers folder, and never overwrites a theme you already have.

BTWEAKZ_GALLERY points somewhere else, for testing.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__, library
from .palette import IMAGE_EXTS, WALLPAPERS_DIR, Palette, write_wallpaper
from .pictures import picture_format, too_big

GALLERY = os.environ.get("BTWEAKZ_GALLERY", "https://btweakz.spudalicio.us").rstrip("/")
PICTURE_LIMIT = 10 * 1024 * 1024     # the gallery takes up to 11 MB; bigger pictures are shrunk first
PICTURE_FORMATS = {".jpg", ".jpeg", ".png", ".webp"}


class ShareError(Exception):
    """Something to tell the person, in words they can act on."""


def picture_bytes(p: Palette) -> tuple[bytes | None, str]:
    """The theme's picture ready to send, and a note about it for the person.

    Always redrawn, never sent as it sits on disk: a photo carries hidden details
    (EXIF: where it was taken, the camera, when) that the gallery has no business
    getting (#6). Only the pixels go, turned upright first since the turn is EXIF too.
    A PNG stays a PNG (lossless) when it fits; anything else goes as a JPEG.
    """
    path = p.wallpaper_path()
    if path is None:
        return None, "no picture (the gallery will show its colours instead)"
    from PIL import ImageOps
    from .pictures import open_picture
    with open_picture(path) as im:
        icc = im.info.get("icc_profile")  # how its colours are meant: not about anyone
        im = ImageOps.exif_transpose(im)
        if im.width > 3840:
            im = im.resize((3840, round(im.height * 3840 / im.width)))
        if path.suffix.lower() == ".png":
            out = io.BytesIO()
            im.save(out, "PNG", icc_profile=icc)
            if out.tell() <= PICTURE_LIMIT:
                return out.getvalue(), f"{path.name} (hidden photo details removed)"
        out = io.BytesIO()
        im.convert("RGB").save(out, "JPEG", quality=95, icc_profile=icc)
    return out.getvalue(), f"{path.name} (as a JPEG, hidden photo details removed)"


def theme_text(path: Path, slug: str, has_picture: bool) -> str:
    """The theme file as it goes to the gallery: the wallpaper line names only the picture
    (`<slug>.jpg`), never where it sits on this computer (#6). As pack() does."""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "theme.toml"
        t.write_text(path.read_text())
        write_wallpaper(t, f"{slug}.jpg" if has_picture else None)
        return t.read_text()


def shared_by(slug: str) -> str:
    """Who shared this theme, if it came from the gallery ('' if not)."""
    import tomllib
    path = library.find(slug)
    try:
        return str(tomllib.loads(path.read_text()).get("meta", {}).get("shared_by") or "") if path else ""
    except (OSError, tomllib.TOMLDecodeError):
        return ""


def can_share(slug: str) -> bool:
    """Yours to share: made or changed here, and not something you got from the gallery."""
    return library.is_own(slug) and not shared_by(slug)


def share(slug: str, maker: str, credit: str = "", with_picture: bool = True) -> dict:
    """Send one of your themes. Returns the gallery's answer ({message, slug, name})."""
    if by := shared_by(slug):
        raise ShareError(f"This one came from the gallery, shared by {by}, so it's already there.")
    if not library.is_own(slug):
        raise ShareError("Only themes you made can be shared. Make one from a picture, or change one "
                         "(its wallpaper, say) and it becomes yours.")
    if not maker.strip():
        raise ShareError("Say what name to show with it.")
    path = library.find(slug)
    p = Palette.from_toml(path)
    pic, _ = picture_bytes(p) if with_picture else (None, "")
    body = {"maker": maker, "credit": credit, "theme": theme_text(path, slug, pic is not None),
            "picture": base64.b64encode(pic).decode() if pic else None}
    req = urllib.request.Request(f"{GALLERY}/api/share", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": f"btweakz/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        try:
            msg = json.loads(err.read()).get("error")
        except (ValueError, AttributeError):
            msg = None
        raise ShareError(msg or f"The gallery said no ({err.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        reason = getattr(err, "reason", err)
        raise ShareError(f"Couldn't reach the gallery: {reason}") from None


def _post(path: str, body: dict) -> dict:
    req = urllib.request.Request(f"{GALLERY}{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": f"btweakz/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as err:
        try:
            msg = json.loads(err.read()).get("error")
        except (ValueError, AttributeError):
            msg = None
        raise ShareError(msg or f"The gallery said no ({err.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise ShareError(f"Couldn't reach the gallery: {getattr(err, 'reason', err)}") from None


def share_recipe(text: str, maker: str) -> dict:
    """Send a recipe (its TOML) to the gallery. Someone reads it before it's there with your name on it."""
    if not maker.strip():
        raise ShareError("Say what name to show with it.")
    return _post("/api/share-recipe", {"maker": maker, "recipe": text})


# ---- browse and get ------------------------------------------------------------------------------
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")


def _fetch(path: str, limit: int, timeout: int = 60) -> bytes:
    """A file from the gallery, by its path there. Only ever the gallery's own address."""
    if path.startswith(("/", "\\")) or ".." in path or "://" in path:
        raise ShareError(f"The gallery listed a file it shouldn't: {path!r}")
    req = urllib.request.Request(f"{GALLERY}/{urllib.parse.quote(path)}",
                                 headers={"User-Agent": f"btweakz/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(limit + 1)
    except urllib.error.HTTPError as err:
        raise ShareError(f"The gallery doesn't have {path} ({err.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise ShareError(f"Couldn't reach the gallery: {getattr(err, 'reason', err)}") from None
    if len(data) > limit:
        raise ShareError(f"{path} is bigger than a theme's files should be.")
    return data


def listing() -> list[dict]:
    """Every theme on the gallery, each with `have`: True if this computer already has its slug."""
    try:
        data = json.loads(_fetch("themes.json", 4 * 1024 * 1024, timeout=20))
    except ValueError:
        raise ShareError("The gallery's list couldn't be read.") from None
    out = []
    for t in data.get("themes", []):
        if not isinstance(t, dict) or not _SLUG.match(str(t.get("slug", ""))):
            continue
        t["have"] = library.exists(t["slug"])
        t["_built"] = re.sub(r"[^0-9.]", "", str(data.get("built", "")))  # so a rebuilt gallery's pictures refresh
        out.append(t)
    return out


def to_browse(themes: list[dict]) -> list[dict]:
    """What Browse shows: everything shared by friends, then any starter this computer lacks."""
    return [t for t in themes if t.get("shelf") == "shared"] + \
           [t for t in themes if t.get("shelf") != "shared" and not t["have"]]


def get(slug: str) -> Palette:
    """Put one gallery theme (and its picture) on this computer. Returns it."""
    if not _SLUG.match(slug):
        raise ShareError(f"'{slug}' isn't a theme name the gallery uses.")
    entry = next((t for t in listing() if t["slug"] == slug), None)
    if entry is None:
        raise ShareError(f"The gallery has no theme '{slug}'.")
    if library.exists(slug):
        raise ShareError(f"You already have a theme called '{slug}', so it was left as it is.")
    text = _fetch(entry["theme"], 64 * 1024).decode()
    # Checked by the same reader every theme goes through, before it's saved anywhere.
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / f"{slug}.toml"
        probe.write_text(text)
        try:
            p = Palette.from_toml(probe)
        except Exception as err:  # noqa: BLE001 — anything unreadable is simply not taken
            raise ShareError(f"The gallery's copy of {slug} couldn't be read: {err}") from None
    wall = p.wallpaper or ""
    keep = None  # the wallpaper line survives only as the picture the gallery handed over
    if entry.get("picture") and wall and "/" not in wall and "\\" not in wall and wall not in (".", "..") \
            and Path(wall).suffix.lower() in IMAGE_EXTS:
        target = WALLPAPERS_DIR / wall
        if not target.exists():
            pic = _fetch(entry["picture"], 40 * 1024 * 1024, timeout=180)
            if picture_format(pic) is None:  # GHSA-7mmm-r487-qqxv: the bytes, not the name
                raise ShareError(f"The gallery's picture for {slug} isn't a real picture, so the theme wasn't taken.")
            if too_big(pic):  # GHSA-4wq9-7823-7q8f
                raise ShareError(f"The gallery's picture for {slug} has far more pixels than any screen, "
                                 "so the theme wasn't taken.")
            WALLPAPERS_DIR.mkdir(parents=True, exist_ok=True)
            target.write_bytes(pic)
        keep = wall
    path = library.new_path(slug)
    path.write_text(text)
    # A path (/…, ~/…) or a name with no picture behind it would point at a file
    # already on this computer, which Share could then send on (#5).
    if wall != (keep or ""):
        write_wallpaper(path, keep)
    library.changed()
    return Palette.from_toml(library.find(slug))


def thumb(entry: dict, cache: Path) -> Path | None:
    """The theme's small picture, cached; None if it can't be had."""
    if not _SLUG.match(entry.get("slug", "")) or not entry.get("thumb"):
        return None
    f = cache / f"{entry['slug']}-{entry.get('_built', '')}.jpg"
    if not f.is_file():
        try:
            data = _fetch(entry["thumb"], 2 * 1024 * 1024, timeout=30)
        except ShareError:
            return None
        cache.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
    return f
