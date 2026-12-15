"""Which of the themes you already have match a picture?

Promoted 2026-12-14 from `~/mine/misc/scheme-match/` (two prototype scripts that found
kanagawa for the *...Little Broken Hearts* sleeve and pnevma for a pastel hallway, both kept).

One scorer, no modes to choose. The prototypes had two, and on the dc map both failed: the
single-colour one dropped the darks, the many-colour one dropped the lights. Here every colour
that carries weight in the picture gets a vote — the ground, the darks, the lights and the
vivid ones — and a theme scores by how many of them it actually HAS.

Rules carried over, both load-bearing:

  * Pillow does the colour; no model ever touches a hex value.
  * Distance is Oklab, never RGB. RGB judges by voltage, not by eye.

"Keep it dark" (`keep_dark=True`) is a choice of taste, not a fact about the picture: a light
picture under a dark desktop. It ignores the picture's ground, keeps only dark themes, and
scores only the picture's lit colours.

This makes a shortlist. The eye decides.

Runs on the system python (the GUI imports it): Pillow from apt, nothing from the venv.
"""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .palette import BASE16_KEYS, Palette, hex_to_rgb, rgb_to_hex

ACCENTS = ["base08", "base09", "base0A", "base0B", "base0C", "base0D", "base0E", "base0F"]

# A picture colour counts as carried when the theme has something this close (Oklab).
HIT = 0.08

# Past this Oklab chroma a pixel is a colour, not a grey.
VIVID = 0.06


def WEIGHT(s: "Swatch") -> float:
    """A colour's vote. Area counts gently (square root), so a small vivid colour still
    counts; chroma counts up to about double, because a picture's greys are what every
    warm-grey theme has, and its colours are what the eye takes from it. Swept on the
    benchmark in the workshop notes; 8 is the gentlest that put pnevma first."""
    return s.share ** 0.5 * (1 + 8 * chroma(s.lab))


# ── colour ───────────────────────────────────────────────────────────────────

def oklab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    def lin(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(float(c)) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = l ** (1 / 3), m ** (1 / 3), s ** (1 / 3)
    return (
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )


def lightness(lab) -> float:
    return lab[0]


def chroma(lab) -> float:
    return math.hypot(lab[1], lab[2])


# ── the picture ──────────────────────────────────────────────────────────────

@dataclass
class Swatch:
    """One colour that carries weight in the picture."""
    rgb: tuple[int, int, int]
    share: float                     # fraction of the picture
    lab: tuple[float, float, float] = field(init=False)

    def __post_init__(self):
        self.lab = oklab(self.rgb)

    @property
    def hex(self) -> str:
        return rgb_to_hex(*self.rgb)


def open_rgb(path: Path):
    """Anything Pillow reads; for what it can't (AVIF on Ubuntu's Pillow), ImageMagick."""
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(path) as im:
            im.seek(0)
            return im.convert("RGB")
    except UnidentifiedImageError:
        magick = shutil.which("magick") or shutil.which("convert")
        if not magick:
            raise
        with tempfile.TemporaryDirectory() as d:
            png = Path(d) / "x.png"
            subprocess.run([magick, f"{path}[0]", str(png)], check=True, capture_output=True)
            with Image.open(png) as im:
                return im.convert("RGB")


def _clusters(pixels: list, k: int, merge: float) -> list[list]:
    """Quantize, then fold together clusters the eye wouldn't tell apart."""
    from PIL import Image

    im = Image.new("RGB", (len(pixels), 1))
    im.putdata(pixels)
    q = im.quantize(colors=k, method=Image.Quantize.MEDIANCUT).convert("RGB")
    out: list[list] = []          # [count, rgb, lab]
    for n, c in sorted(q.getcolors(1 << 16), reverse=True):
        lab = oklab(c)
        for cl in out:
            if math.dist(cl[2], lab) < merge:
                cl[0] += n
                break
        else:
            out.append([n, c, lab])
    return out


@dataclass
class Picture:
    ground: Swatch
    colours: list[Swatch]            # everything that votes, ground included
    keep_dark: bool = False

    @property
    def light(self) -> bool:
        return lightness(self.ground.lab) >= 0.6

    @property
    def dark(self) -> bool:
        return self.keep_dark or not self.light


def read_picture(path: Path | str, keep_dark: bool = False) -> Picture:
    im = open_rgb(Path(path).expanduser())
    im.thumbnail((300, 300))
    px = list(im.getdata())
    total = len(px)

    # Neutral and vivid pixels are counted apart. Counted together, a small red is averaged
    # with the cream around it: the sleeve's red came out salmon and kanagawa fell to 158th.
    # Counted apart, a big ground can't swallow small bright shapes either (the neon fish
    # lost its orange, yellow and green that way).
    neutral, vivid = [], []
    for p in px:
        (vivid if chroma(oklab(p)) > VIVID else neutral).append(p)
    colours = []
    if neutral:
        colours += [Swatch(c, n / total) for n, c, _ in _clusters(neutral, 12, 0.07)
                    if n / total > 0.03]
    if vivid:
        colours += [Swatch(c, n / total) for n, c, _ in _clusters(vivid, 16, 0.07)
                    if n / total > 0.004]
    ground = max(colours, key=lambda s: s.share)
    return Picture(ground, colours, keep_dark=keep_dark)


def eyedropper_colours(path: Path | str, most: int = 16) -> list[Swatch]:
    """The picture's colours for the editor's eyedropper strip: read_picture's way (neutral and
    vivid counted apart), but finer, since here every shade the eye can pick out is useful, not
    just the ones that vote. Dark to light."""
    im = open_rgb(Path(path).expanduser())
    im.thumbnail((300, 300))
    px = list(im.getdata())
    total = len(px)
    neutral, vivid = [], []
    for p in px:
        (vivid if chroma(oklab(p)) > VIVID else neutral).append(p)
    found = []
    if neutral:
        found += [Swatch(c, n / total) for n, c, _ in _clusters(neutral, 24, 0.035) if n / total > 0.004]
    if vivid:
        found += [Swatch(c, n / total) for n, c, _ in _clusters(vivid, 24, 0.04) if n / total > 0.001]
    found = sorted(found, key=lambda s: -s.share)[:most]
    return sorted(found, key=lambda s: lightness(s.lab))


# ── the themes ───────────────────────────────────────────────────────────────

@dataclass
class Match:
    palette: Palette
    hits: int
    of: int
    closeness: float                 # 0..1, area-weighted; this ranks

    carried: list[tuple[Swatch, str, float]]   # picture colour, its nearest slot, distance

    @property
    def slug(self) -> str:
        return self.palette.slug


def _lab_cache(p: Palette) -> dict[str, tuple]:
    return {k: oklab(hex_to_rgb(p.colors[k])) for k in BASE16_KEYS}


def score(pic: Picture, p: Palette, labs: dict | None = None) -> Match | None:
    """How many of the picture's colours this theme has. None = the wrong kind of theme."""
    labs = labs or _lab_cache(p)
    if (lightness(labs["base00"]) < 0.45) != pic.dark:
        return None
    # A light picture under a dark desktop: its ground can't be the theme's ground, so it
    # votes like any other colour (it usually lands on the text, the cream of the sleeve).
    # And a mid-tone ground (cabin-glow's dusk slate) is usually not where a theme's background
    # comes from either: the hand-made theme took the picture's darks. Pin only a real dark or light.
    gl = lightness(pic.ground.lab)
    pinned = pic.ground if (gl < 0.40 or gl > 0.80) and not (pic.keep_dark and pic.light) else None

    carried, total, weight = [], 0.0, 0.0
    for s in pic.colours:
        if s is pinned:
            # The ground has to BE the ground, or near it: base00 or base01.
            slots = ["base00", "base01"]
        else:
            slots = BASE16_KEYS
        slot = min(slots, key=lambda k: math.dist(labs[k], s.lab))
        d = math.dist(labs[slot], s.lab)
        # A theme whose nearest colour is much flatter than a vivid one in the picture
        # doesn't have it, however close the numbers.
        d += max(0.0, chroma(s.lab) - chroma(labs[slot])) * 0.5
        carried.append((s, slot, d))
        # Votes are weighted gently by area: a big colour counts for more, a small vivid
        # one still counts.
        w = WEIGHT(s)
        total += max(0.0, 1 - d / (2 * HIT)) * w
        weight += w
    hits = sum(1 for _, _, d in carried if d < HIT)
    return Match(p, hits, len(carried), total / max(weight, 1e-9), carried)


def load_themes(paths) -> list[Palette]:
    """Palettes from theme files (library.files()), or every *.toml in a folder."""
    if isinstance(paths, Path):
        paths = sorted(paths.glob("*.toml"))
    out = []
    for path in paths:
        try:
            out.append(Palette.from_toml(path))
        except Exception:
            continue
    return out


def rank(pic: Picture, themes: list[Palette]) -> list[Match]:
    rows = [m for p in themes if (m := score(pic, p)) is not None]
    rows.sort(key=lambda m: -m.closeness)
    return rows
