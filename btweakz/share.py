"""Share a theme you made to the online gallery.

The gallery (https://btweakz.spudalicio.us) takes the theme file and its picture, and someone looks
at it before it appears there with your name on it. No account: you just say what name to show.

Only themes you made (or changed) can be shared: they're the ones in your own theme folder.
BTWEAKZ_GALLERY points somewhere else, for testing.
"""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.error
import urllib.request

from . import __version__, library
from .palette import Palette

GALLERY = os.environ.get("BTWEAKZ_GALLERY", "https://btweakz.spudalicio.us").rstrip("/")
PICTURE_LIMIT = 10 * 1024 * 1024     # the gallery takes up to 11 MB; bigger pictures are shrunk first
PICTURE_FORMATS = {".jpg", ".jpeg", ".png", ".webp"}


class ShareError(Exception):
    """Something to tell the person, in words they can act on."""


def picture_bytes(p: Palette) -> tuple[bytes | None, str]:
    """The theme's picture ready to send, and a note about it for the person."""
    path = p.wallpaper_path()
    if path is None:
        return None, "no picture (the gallery will show its colours instead)"
    raw = path.read_bytes()
    if len(raw) <= PICTURE_LIMIT and path.suffix.lower() in PICTURE_FORMATS:
        return raw, path.name
    try:
        from PIL import Image
    except ImportError:
        raise ShareError(f"{path.name} is too big or not a JPEG/PNG/WebP, and Pillow isn't here to convert it") from None
    with Image.open(path) as im:
        im = im.convert("RGB")
        if im.width > 3840:
            im = im.resize((3840, round(im.height * 3840 / im.width)))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=90)
    return out.getvalue(), f"{path.name} (as a JPEG)"


def share(slug: str, maker: str, credit: str = "", with_picture: bool = True) -> dict:
    """Send one of your themes. Returns the gallery's answer ({message, slug, name})."""
    if not library.is_own(slug):
        raise ShareError("Only themes you made can be shared. Make one from a picture, or change one "
                         "(its wallpaper, say) and it becomes yours.")
    if not maker.strip():
        raise ShareError("Say what name to show with it.")
    path = library.find(slug)
    p = Palette.from_toml(path)
    pic, _ = picture_bytes(p) if with_picture else (None, "")
    body = {"maker": maker, "credit": credit, "theme": path.read_text(),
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
