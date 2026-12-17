"""Build an exact-match theme from a picture: dots in, theme out.

The machinery behind the GUI's dot picker (STANDALONE-PLAN.md section 4). A person points at
the colours that matter; this does what Claude did by hand for zero7, dc, dear-moon, winter-fox
and cabin-glow:

  * Every colour is a SAMPLE of the picture: the median of a small patch around the dot, so
    grain and JPEG noise don't move it. Nothing is synthesised except base02-04.
  * base02-04 are an Oklab blend from the ground toward the text (t = .12 / .38 / .62).
  * Accents go into base08-0F by hue. Two dots wanting one slot: the closer hue keeps it, the
    other takes the nearest free slot. A slot nobody filled doubles up a neighbour, and the
    file says so ("no green in the picture").
  * Contrast is REPORTED in the file, never forced. A colour too dim for text (cabin-glow's
    logs at 2.1:1) is still true to the picture; the person decides.
  * One accent can be pinned: the colour bars, folders and buttons use.

`auto_dots` places a first draft of the dots; the person moves them. Its draft is measured
against the hand-made themes (`~/mine/misc/scheme-match/build_benchmark.py`).

Pillow only, no model: an LLM never touches raw colour. Runs on the system python.
"""

from __future__ import annotations

import colorsys
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from . import match
from .palette import Palette, hex_to_rgb, rgb_to_hex

# Where each accent slot sits on the HSV hue wheel (degrees). base0F has no hue of its own in
# base16; by custom it's a brown, so it takes dark warm colours first.
SLOT_HUES = {"base08": 0, "base09": 30, "base0A": 55, "base0B": 120,
             "base0C": 180, "base0D": 220, "base0E": 290}
SLOT_NAMES = {"base08": "red", "base09": "orange", "base0A": "yellow", "base0B": "green",
              "base0C": "cyan", "base0D": "blue", "base0E": "magenta", "base0F": "brown"}
ACCENT_SLOTS = list(SLOT_HUES) + ["base0F"]
BLEND = {"base02": 0.12, "base03": 0.38, "base04": 0.62}

# Patch around a dot, as a fraction of the picture's shorter side.
PATCH = 0.008


# ── colour helpers ───────────────────────────────────────────────────────────

def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb) -> float:
    r, g, b = (_lin(float(c)) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def oklab_to_rgb(lab) -> tuple[int, int, int]:
    L, a, b = lab
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    rgb = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)

    def enc(c: float) -> int:
        c = max(0.0, min(1.0, c))
        c = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        return round(c * 255)

    return tuple(enc(c) for c in rgb)


def blend(a, b, t: float) -> tuple[int, int, int]:
    la, lb = match.oklab(a), match.oklab(b)
    return oklab_to_rgb(tuple(x + (y - x) * t for x, y in zip(la, lb)))


def hue(rgb) -> float:
    return colorsys.rgb_to_hsv(*(c / 255 for c in rgb))[0] * 360


def hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


# ── dots ─────────────────────────────────────────────────────────────────────

@dataclass
class Dot:
    """A point on the picture, x and y as fractions (0..1) so any size of preview works."""
    role: str            # "ground", "panel", "text", "light", or "accent"
    x: float
    y: float
    pinned: bool = False  # the accent bars and folders use (accents only)
    # How far (in the picture's pixels) its sample may reach: what the dot covered at the zoom it was
    # put down at. None: the usual patch. (Brent 2026-12-16: zoomed onto a 3-pixel light, the patch
    # took in the sky around it and the dot came out dark blue.)
    reach: int | None = field(default=None, compare=False)
    rgb: tuple[int, int, int] | None = field(default=None, compare=False)

    @property
    def hex(self) -> str:
        return rgb_to_hex(*self.rgb)


ROLES = ("ground", "panel", "text", "light", "accent")


def sample(im, x: float, y: float, reach: int | None = None) -> tuple[int, int, int]:
    """The median of a small patch: the colour the eye reads there, not one noisy pixel.

    `reach` caps the patch at what a dot actually covers when zoomed in: down to the one pixel."""
    w, h = im.size
    r = max(1, round(min(w, h) * PATCH))
    if reach is not None:
        r = max(0, min(r, reach))
    cx, cy = round(x * (w - 1)), round(y * (h - 1))
    box = (max(0, cx - r), max(0, cy - r), min(w, cx + r + 1), min(h, cy + r + 1))
    px = list(im.crop(box).getdata())
    return tuple(round(statistics.median(p[i] for p in px)) for i in range(3))


# ── the build ────────────────────────────────────────────────────────────────

@dataclass
class Built:
    palette: Palette
    notes: dict[str, str]         # slot -> what it is ("the picture", "doubles base09: no red")
    contrast: dict[str, float]    # slot -> contrast on base00
    warnings: list[str]
    dot_slots: list[str | None] = field(default_factory=list)   # per dot: where it landed


def _assign(accents: list[Dot], slots: list[str] = ACCENT_SLOTS) -> tuple[dict[str, Dot], list[Dot]]:
    """Slots by hue. Every (dot, slot) pair, cheapest first; each dot and slot used once."""
    def cost(d: Dot, slot: str) -> float:
        lab = match.oklab(d.rgb)
        grey = match.chroma(lab) < 0.03
        if slot == "base0F":
            # The brown: dark warm colours belong here; anything else only as a last resort.
            warm = hue_gap(hue(d.rgb), 25) < 35
            return (0 if warm and lab[0] < 0.55 else 60) + (40 if grey else 0)
        return hue_gap(hue(d.rgb), SLOT_HUES[slot]) + (90 if grey else 0)

    pairs = sorted((cost(d, s), i, s) for i, d in enumerate(accents) for s in slots)
    taken: dict[str, Dot] = {}
    used: set[int] = set()
    for _, i, s in pairs:
        if i not in used and s not in taken:
            taken[s] = accents[i]
            used.add(i)
    return taken, [d for i, d in enumerate(accents) if i not in used]


def build(image: Path | str, dots: list[Dot], name: str, slug: str | None = None,
          wallpaper: str | None = None, im=None, typed: dict[str, str] | None = None,
          invented: dict[str, tuple[str, str]] | None = None) -> Built:
    """`im`: the picture already open (the dot picker keeps it, so a drag resamples at once).

    `typed`: slot -> "#rrggbb", colours the person typed in (a picture with three colours has
    nothing to sample for the rest). A typed colour wins over any dot. A typed ground or text
    is what base02-04 blend from; a typed accent takes its slot, dots fill the others, and an
    empty slot may double it.

    `invented`: slot -> ("#rrggbb", note), laid OVER the finished build (the picker's "Invent
    the missing colours"): the dots keep their slots, the colour and the file's note change.
    """
    typed = {k: hex_to_rgb(v) for k, v in (typed or {}).items()}
    path = Path(image).expanduser()
    im = im if im is not None else match.open_rgb(path)
    for d in dots:
        if d.role not in ROLES:
            raise ValueError(f"unknown role {d.role!r}; use one of {', '.join(ROLES)}")
        d.rgb = sample(im, d.x, d.y, d.reach)

    def one(role: str) -> Dot | None:
        return next((d for d in dots if d.role == role), None)

    ground, text = one("ground"), one("text")
    g_rgb = typed.get("base00") or (ground.rgb if ground else None)
    t_rgb = typed.get("base05") or (text.rgb if text else None)
    if g_rgb is None or t_rgb is None:
        raise ValueError("a theme needs a ground and a text: a dot on each, or a colour typed in")
    panel, light = one("panel"), one("light")
    accents = [d for d in dots if d.role == "accent"]

    c: dict[str, tuple] = {}
    notes: dict[str, str] = {}
    c["base00"], notes["base00"] = g_rgb, "the ground"
    if panel:
        c["base01"], notes["base01"] = panel.rgb, "panels"
    else:
        c["base01"], notes["base01"] = blend(g_rgb, t_rgb, 0.06), "panels (a step from the ground)"
    for slot, t in BLEND.items():
        c[slot] = blend(g_rgb, t_rgb, t)
    c["base05"], notes["base05"] = t_rgb, "the text"
    if light:
        c["base06"] = c["base07"] = light.rgb
        notes["base06"] = notes["base07"] = "the lightest light"
    else:
        c["base06"] = c["base07"] = t_rgb
        notes["base06"] = notes["base07"] = "the text again"

    # Typed colours win, and the accent slots they fill are not offered to the dots.
    for slot, rgb in typed.items():
        c[slot] = rgb
        notes[slot] = "typed in"
    free = [s for s in ACCENT_SLOTS if s not in typed]
    taken, extra = _assign(accents, free)
    for slot, d in taken.items():
        c[slot] = d.rgb
        notes[slot] = "from the picture"
    warnings = []
    if extra:
        warnings.append(f"{len(extra)} accent dot(s) left over: base16 has eight accent slots")
    filled = {s: c[s] for s in ACCENT_SLOTS if s in c}
    for slot in ACCENT_SLOTS:
        if slot in c:
            continue
        if not filled:
            c[slot] = t_rgb
            notes[slot] = "the text (no accent colours)"
            continue
        # Double up the nearest filled slot on the hue wheel.
        here = SLOT_HUES.get(slot, 25)
        # The brown is a structure colour (dc's, cabin-glow's logs): never the stand-in for a hue.
        donors = [t for t in filled if t != "base0F"] or list(filled)
        twin = min(donors, key=lambda s: hue_gap(hue(filled[s]), here))
        c[slot] = c[twin]
        notes[slot] = f"{twin} again (no {SLOT_NAMES[slot]} in the picture)"

    for slot, (hx, note) in (invented or {}).items():
        c[slot], notes[slot] = hex_to_rgb(hx), note
    colors = {k: rgb_to_hex(*v) for k, v in c.items()}
    ratios = {k: contrast(c[k], c["base00"]) for k in c if k not in ("base00", "base01", "base02")}
    if ratios["base05"] < 4.5:
        warnings.append(f"the text measures {ratios['base05']:.1f}:1 on the ground, hard to read "
                        "(4.5 is the usual floor)")
    pin = next((d for d in accents if d.pinned), None)
    overrides = {}
    if pin is not None:
        slot = next(s for s, d in taken.items() if d is pin) if pin in taken.values() else None
        if slot:
            overrides = {"dash": {"accent": slot}, "openbar": {"accent": slot},
                         "papirus": {"accent": slot}, "tmux": {"hostname_pill": slot}}

    slug = slug or _slugify(name)
    p = Palette(name=name, slug=slug, colors={k: colors[k] for k in sorted(colors)},
                wallpaper=wallpaper if wallpaper is not None else str(path.resolve()),
                overrides=overrides)
    p.description = f"from {path.name}, built with btweakz's dot picker"
    fixed = {"ground": "base00", "panel": "base01", "text": "base05", "light": "base07"}
    where = {id(d): s for s, d in taken.items()}
    dot_slots = [fixed.get(d.role) if d.role != "accent" else where.get(id(d)) for d in dots]
    # Only the first dot of a single-slot role counts; say so on the others.
    seen = set()
    for i, d in enumerate(dots):
        if d.role != "accent":
            if d.role in seen:
                dot_slots[i] = None
            seen.add(d.role)
    return Built(p, notes, ratios, warnings, dot_slots)


def _slugify(name: str) -> str:
    out, sep = [], False
    for ch in name.lower():
        if ch.isalnum():
            out.append(ch)
            sep = False
        elif not sep:
            out.append("-")
            sep = True
    return "".join(out).strip("-") or "picture"


def to_toml(b: Built) -> str:
    """The theme file, written the way the hand-made ones are: every slot says what it is."""
    p = b.palette

    def q(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = ["[meta]", f"name = {q(p.name)}"]
    if p.wallpaper:
        lines.append(f"wallpaper = {q(p.wallpaper)}")
    lines += [f"description = {q(p.description)}", "",
              "# Every colour is sampled off the picture (the median of a small patch around each",
              "# dot) except base02-04, an Oklab blend from the ground to the text (t = .12 / .38 / .62).",
              "#"]
    made = [k for k in sorted(b.notes) if b.notes[k].startswith(("invented", "adjusted"))]
    if made:
        lines += ["# Not from the picture: " + ", ".join(made) + ". Made by \"Invent the missing",
                  "# colours\" in the voice of the picture's own colours (btweakz/infer.py).", "#"]
    lines += [
              "# Contrast on the ground: " + ", ".join(
                  f"{k} {v:.1f}" for k, v in sorted(b.contrast.items(), key=lambda kv: -kv[1])) + ".",
              "[colors]"]
    for k in sorted(p.colors):
        note = b.notes.get(k)
        lines.append(f'{k} = "{p.colors[k]}"' + (f"  # {note}" if note else ""))
    for adapter, roles in p.overrides.items():
        lines += ["", f"[overrides.{adapter}]"]
        lines += [f'{role} = "{slot}"' for role, slot in roles.items()]
    return "\n".join(lines) + "\n"


# ── the first draft ──────────────────────────────────────────────────────────

def auto_dots(image: Path | str, keep_dark: bool = True, most: int = 8, im=None) -> list[Dot]:
    """Place a first draft: ground, text and accents, each on a FLAT spot of its colour.

    keep_dark (the default, like every hand-made theme so far) puts the ground on the darkest
    colour that carries weight; off, a light picture keeps its light ground.
    """
    im = im if im is not None else match.open_rgb(Path(image).expanduser())
    small = im.copy()
    small.thumbnail((240, 240))
    w, h = small.size
    px = small.load()
    labs = {(x, y): match.oklab(px[x, y]) for y in range(h) for x in range(w)}
    cache: dict = {}

    def labs_of(p):
        if p not in cache:
            cache[p] = match.oklab(p)
        return cache[p]

    def flatness(x: int, y: int) -> float:
        here = labs[(x, y)]
        return max((math.dist(here, labs[(x + i, y + j)])
                    for i in (-2, 0, 2) for j in (-2, 0, 2)
                    if 0 <= x + i < w and 0 <= y + j < h), default=1.0)

    # A finer count than the matcher's: hand-picked accents are often tiny (zero7's small
    # shapes, cabin-glow's bulbs), so small vivid colours are kept down to 0.08% of the picture.
    allpx = [px[x, y] for y in range(h) for x in range(w)]
    total = len(allpx)
    neutral = [p for p in allpx if match.chroma(labs_of(p)) <= 0.04]
    vivid = [p for p in allpx if match.chroma(labs_of(p)) > 0.04]
    found: list[match.Swatch] = []
    if neutral:
        found += [match.Swatch(c, n / total) for n, c, _ in match._clusters(neutral, 16, 0.06)
                  if n / total > 0.003]
    if vivid:
        # Grouped by hue and lightness first, the way they were picked by hand ("the most
        # saturated pixels in each lightness band"); median-cut spends its buckets on the
        # dominant colours and a small red shape never gets one.
        bins: dict[tuple, list] = {}
        for p in vivid:
            lab = labs_of(p)
            key = (int(hue(p) // 20), int(lab[0] / 0.15))
            bins.setdefault(key, []).append(p)
        for group in bins.values():
            if len(group) / total < 0.0005:
                continue
            # The more colourful half: the eye names a colour by its strongest pixels.
            group.sort(key=lambda p: -match.chroma(labs_of(p)))
            top = group[: max(1, len(group) // 2)]
            rgb = tuple(round(statistics.median(q[i] for q in top)) for i in range(3))
            sw = match.Swatch(rgb, len(group) / total)
            twin = next((f for f in found if math.dist(f.lab, sw.lab) < 0.05), None)
            if twin is not None:
                twin.share += sw.share
            else:
                found.append(sw)

    # Ground: the darkest colour with real presence (or, kept light, the lightest).
    weighty = [s for s in found if s.share > 0.005] or found
    light_picture = max(found, key=lambda s: s.share).lab[0] >= 0.6
    dark = keep_dark or not light_picture
    ground = (min if dark else max)(weighty, key=lambda s: s.lab[0])
    # Text: of the colours that read well on it (7:1), the one with the most presence: the
    # map's cream, not its white frame. The extreme goes to the "light" dot.
    readable = [s for s in found if contrast(s.rgb, ground.rgb) >= 7]
    calm = [s for s in readable if match.chroma(s.lab) <= 0.05]   # text is usually a cream or grey
    # Every hand-made text so far is a light, calm cream: lean on lightness and calm, not just area.
    text = (max(calm or readable,
                key=lambda s: s.share ** 0.5 * s.lab[0] ** 3 / (1 + 20 * match.chroma(s.lab)))
            if readable
            else max(found, key=lambda s: contrast(s.rgb, ground.rgb)))
    lightest = max(found, key=lambda s: contrast(s.rgb, ground.rgb))

    placed: list[tuple[int, int]] = []
    room = max(6, round(min(w, h) * 0.065))   # dots keep this far apart, so labels don't pile up
    edge = max(2, round(min(w, h) * 0.04))    # and stay off the very edge, where a corner looks flat
    inside = [xy for xy in labs if edge <= xy[0] < w - edge and edge <= xy[1] < h - edge] or list(labs)

    def place(target, role: str) -> Dot:
        # The flattest pixel among those nearest the colour: a dot on a solid patch, not an edge.
        near = sorted(inside, key=lambda xy: math.dist(labs[xy], target.lab))[:300]
        free = [xy for xy in near if all(math.dist(xy, q) >= room for q in placed)] or near
        x, y = min(free[:60], key=lambda xy: (flatness(*xy), math.dist(labs[xy], target.lab)))
        placed.append((x, y))
        return Dot(role, x / max(1, w - 1), y / max(1, h - 1))

    dots = [place(ground, "ground"), place(text, "text")]
    if lightest is not text and math.dist(lightest.lab, text.lab) > 0.04:
        dots.append(place(lightest, "light"))
    # Accents: the colourful ones first, most weight first, each distinct from those chosen;
    # then, while slots are left, the muted ones (winter-fox's sage and tan, cabin-glow's logs).
    def pool(lo: float, hi: float) -> list:
        return sorted((s for s in found if lo < match.chroma(s.lab) <= hi
                       and math.dist(s.lab, ground.lab) > 0.1
                       and math.dist(s.lab, text.lab) > 0.05),
                      key=lambda s: -match.WEIGHT(s))
    chosen: list[match.Swatch] = []
    for s in pool(0.04, 9) + pool(0.015, 0.04):
        if len(chosen) == most:
            break
        if all(math.dist(s.lab, c.lab) > 0.08 for c in chosen):
            chosen.append(s)
    for s in chosen:
        dots.append(place(s, "accent"))
    return dots
