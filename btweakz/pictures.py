"""The one way Btweakz opens a picture (GHSA-7mmm-r487-qqxv).

A theme's picture comes from anyone: a .btweakz file someone sent, the online gallery.
Its name says .png, but Pillow and ImageMagick both go by what the bytes are, and some
formats hand the file to an outside program (EPS/PS/PDF start Ghostscript). So every
picture is opened here, with Pillow told which decoders it may use, and ImageMagick only
ever sees a file whose header says AVIF, with the format named so it can't guess another.
"""
from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import warnings
from pathlib import Path

# Plain pixel formats, decoded inside Pillow. Nothing here calls out to another program.
FORMATS = ("PNG", "JPEG", "WEBP", "GIF", "BMP", "AVIF")


class NotAPicture(ValueError):
    """The bytes aren't one of the picture formats Btweakz takes."""


def _is_avif(head: bytes) -> bool:
    # ISO-BMFF: size, 'ftyp', then the major brand.
    return len(head) >= 12 and head[4:8] == b"ftyp" and head[8:12] in (b"avif", b"avis")


def open_picture(src):
    """Image.open, limited to FORMATS. src: a path or a file object. Use it as a context manager."""
    from PIL import Image, UnidentifiedImageError
    try:
        with warnings.catch_warnings():   # Ubuntu's Pillow warns it has no AVIF: open_rgb handles that
            warnings.simplefilter("ignore", UserWarning)
            return Image.open(src, formats=FORMATS)
    except UnidentifiedImageError:
        name = Path(src).name if isinstance(src, (str, Path)) else "That file"
        raise NotAPicture(f"{name} isn't a picture Btweakz can use ({', '.join(FORMATS)})") from None


def picture_format(data: bytes) -> str | None:
    """Which of FORMATS these bytes are, or None. Reads the header only (decodes nothing)."""
    if _is_avif(data[:16]):
        return "AVIF"
    try:
        with open_picture(io.BytesIO(data)) as im:
            return im.format
    except Exception:  # noqa: BLE001 — anything Pillow won't take is not a picture
        return None


def open_rgb(path: Path):
    """A picture as RGB (first frame). AVIF goes through ImageMagick where Pillow lacks it."""
    path = Path(path)
    try:
        with open_picture(path) as im:
            im.seek(0)
            return im.convert("RGB")
    except NotAPicture:
        with open(path, "rb") as f:
            if not _is_avif(f.read(16)):
                raise
        magick = shutil.which("magick") or shutil.which("convert")
        if not magick:
            raise
        with tempfile.TemporaryDirectory() as d:
            png = Path(d) / "x.png"
            # "avif:" names the coder: ImageMagick won't sniff the content and pick another.
            subprocess.run([magick, f"avif:{path}[0]", f"png:{png}"], check=True, capture_output=True)
            with open_picture(png) as im:
                return im.convert("RGB")
