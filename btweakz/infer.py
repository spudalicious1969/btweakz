"""Invent the colours a thin picture doesn't have, in the voice of the ones it does.

The dot picker doubles up a slot the picture can't fill ("base09 again, no green in the
picture"). A picture with two or three real colours ends up with a theme of copies. This reads
the VOICE of the colours that are there (how light, how intense) and invents the missing ones
in it, a few ways, each labelled. The person chooses; nothing here is automatic.

  * A slot counts as missing if it can't do its job: a copy, a near-twin of a slot already
    kept, a grey in a hue's slot, under FLOOR:1 on the ground, or the wrong hue for its name
    (Open Door's "magenta" was a dark orange).
  * The voice is HEARD from each kept colour's strongest pixels in the picture (`glow`), not
    from the sample: a red face glowing #de253d sampled #7f0313, and a voice read there is mud.
    Glow only ever brightens.
  * Close kin also hears readable LIGHT in hues no kept colour covers (`lights`): Open Door is
    fire in a dusk; its invented cyan sits at the headphones' glow, not the fire's brightness.
  * Invented colours must read at FLOOR:1 on the ground (Brent's floor, 2.0: "i don't struggle
    with 2.1:1"). That is the ONE place btweakz forces contrast, and only on colours it made up:
    the picture's own and typed ones are never touched.

Worked out in a sandbox first, on ten pictures (2026-12-17); Brent's lean: "In its own voice"
and "Close kin" lead, Softer and Bolder are wanted "in some cases".

Plain colour maths in OKLCH, Pillow for the picture. No model: an LLM never touches raw colour.
Runs on the system python.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .palette import hex_to_rgb, rgb_to_hex

FLOOR = 2.0
# OKLCH chroma. At or under GREY is a grey: no voice in it. Between the two is a faint tint, heard
# only when the picture has nothing over VIVID (a slate at .027 and black ink, 2026-12-29); next to
# a real colour it would only muddy the voice.
GREY, VIVID = 0.025, 0.03
NAMES = {"base08": "red", "base09": "orange", "base0A": "yellow", "base0B": "green",
         "base0C": "cyan", "base0D": "blue", "base0E": "magenta", "base0F": "brown"}
ACCENTS = list(NAMES)
HUED = ACCENTS[:-1]


# ── OKLab / OKLCH ────────────────────────────────────────────────────────────

def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _enc(c: float) -> int:
    c = max(0.0, min(1.0, c))
    return round((12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055) * 255)


def oklab(rgb) -> tuple[float, float, float]:
    r, g, b = (_lin(float(x)) for x in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l, m, s = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _linear(lab):
    L, a, b = lab
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def _rgb(lab) -> tuple[int, int, int]:
    return tuple(_enc(c) for c in _linear(lab))


def lch(rgb) -> tuple[float, float, float]:
    L, a, b = oklab(rgb)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _from_lch(L, C, h):
    return (L, C * math.cos(math.radians(h)), C * math.sin(math.radians(h)))


def _max_chroma(L: float, h: float) -> float:
    lo, hi = 0.0, 0.37
    for _ in range(22):
        mid = (lo + hi) / 2
        ok = all(-1e-4 <= c <= 1 + 1e-4 for c in _linear(_from_lch(L, mid, h)))
        lo, hi = (mid, hi) if ok else (lo, mid)
    return lo


def _luminance(rgb) -> float:
    r, g, b = (_lin(float(c)) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    x, y = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def _toward(h: float, target: float, t: float) -> float:
    d = ((target - h + 180) % 360) - 180
    return (h + d * t) % 360


def _mix(a, b, t: float):
    la, lb = oklab(a), oklab(b)
    return _rgb(tuple(x + (y - x) * t for x, y in zip(la, lb)))


# Each slot's hue, measured in OKLCH off a plain example of the colour (not guessed).
_CANON = {"base08": "#e8322b", "base09": "#f08a1c", "base0A": "#f2d21b", "base0B": "#2fb34a",
          "base0C": "#1fbfc4", "base0D": "#2f6be0", "base0E": "#c63fc2"}
SLOT_H = {s: lch(hex_to_rgb(c))[2] for s, c in _CANON.items()}


def _cusp_L(h: float) -> float:
    return max(((L / 100, _max_chroma(L / 100, h)) for L in range(20, 98, 2)), key=lambda p: p[1])[0]


_CUSP: dict[int, float] = {}


def _natural(h: float) -> float:
    """How light a hue naturally sits (yellow is born light, blue born dark), DAMPED by half, so
    an invented yellow sits a little above the voice, not at white."""
    if not _CUSP:
        _CUSP.update({k: _cusp_L(k) for k in range(0, 360, 5)})
    mean = sum(_CUSP.values()) / len(_CUSP)
    return 0.5 * (_CUSP[int(round(h / 5) * 5) % 360] - mean)


# ── what's missing ───────────────────────────────────────────────────────────

def unusable(colors: dict[str, str], keep: set[str] = frozenset()) -> dict[str, str]:
    """slot -> why it can't do its job. `keep`: slots never counted missing (typed in)."""
    c = {k: hex_to_rgb(v) for k, v in colors.items()}
    ground = c["base00"]
    kept: dict[str, tuple] = {}
    why: dict[str, str] = {}
    for s in ACCENTS:
        if s in keep:
            kept[s] = c[s]
            continue
        L, C, h = lch(c[s])
        twin = next((k for k, v in kept.items() if math.dist(oklab(v), oklab(c[s])) < 0.04), None)
        if c[s] in (c["base05"], c["base07"]) or (twin and c[s] == kept[twin]):
            why[s] = "a copy"
        elif twin:
            why[s] = f"a twin of the {NAMES[twin]}"
        elif contrast(c[s], ground) < FLOOR:
            why[s] = f"too dim ({contrast(c[s], ground):.1f}:1)"
        elif s != "base0F" and C <= GREY:
            why[s] = "a grey"
        elif s != "base0F" and hue_gap(h, SLOT_H[s]) > 50:
            why[s] = f"not a {NAMES[s]}"
        else:
            kept[s] = c[s]
    return why


# ── hearing the picture ──────────────────────────────────────────────────────

def _counts(im):
    small = im.copy()
    small.thumbnail((400, 400))
    return small.getcolors(400 * 400), small.size[0] * small.size[1]


def glow(counts, given: dict[str, tuple], top: float = 0.02) -> dict[str, tuple]:
    """Each kept colour as the eye names it: the strongest pixels of its hue in the picture."""
    parts = [(rgb, lch(rgb), n) for n, rgb in counts]
    out = {}
    for s, c in given.items():
        L0, C0, h0 = lch(c)
        near = sorted(((C, rgb, n) for rgb, (L, C, h), n in parts if C > 0.04 and hue_gap(h, h0) < 20),
                      key=lambda t: -t[0])
        if not near:
            out[s] = c
            continue
        want, got, keep = sum(n for *_, n in near) * top, 0, []
        for _C, rgb, n in near:
            keep.append(rgb)
            got += n
            if got >= want:
                break
        mid = sorted(keep, key=lambda r: lch(r)[0])[len(keep) // 2]
        # Only ever brightens: a hue's strongest pixels can sit near the ground (waves, cabin-glow).
        out[s] = mid if lch(mid)[0] >= L0 - 0.02 and lch(mid)[1] >= C0 else c
    return out


def lights(counts, total: int, ground, kept: list, share: float = 0.0005, top: float = 0.10,
           tint: float = VIVID) -> list:
    """Readable light in hues no kept colour covers: per 30-degree band, pixels that clear FLOOR
    on the ground, the strongest 10% by chroma, their middle lightness. A band needs 0.05% of the
    picture, and the light it makes must really be coloured (C ≥ .06): Cabin Glow's snow glare
    was heard as a "yellow light" and whitened the invented yellow and green."""
    kept_h = [lch(c)[2] for c in kept if lch(c)[1] > tint]
    bands: dict[int, list] = {}
    for n, rgb in counts:
        L, C, h = lch(rgb)
        if C > 0.04 and contrast(rgb, ground) >= FLOOR and all(hue_gap(h, k) > 45 for k in kept_h):
            bands.setdefault(int(h // 30), []).append((C, rgb, n))
    out = []
    for _b, v in sorted(bands.items()):
        n = sum(t[2] for t in v)
        if n < total * share:
            continue
        v.sort(key=lambda t: -t[0])
        got, keep = 0, []
        for _C, rgb, c in v:
            keep.append(rgb)
            got += c
            if got >= n * top:
                break
        mid = sorted(keep, key=lambda r: lch(r)[0])[len(keep) // 2]
        if lch(mid)[1] >= 0.06:
            out.append(mid)
    return out


# ── the options ──────────────────────────────────────────────────────────────

@dataclass
class Option:
    key: str                       # "own-voice", "close-kin", "softer", "bolder"
    title: str
    blurb: str
    colors: dict[str, str]         # slot -> hex, only the slots this option sets
    origin: dict[str, str]         # slot -> "invented" or "adjusted"


def options(colors: dict[str, str], missing: dict[str, str], im=None) -> list[Option]:
    """The ways to fill `missing` (from `unusable`). `im`: the picture, to hear its glow and
    light; without it the voice is read from the samples."""
    c = {k: hex_to_rgb(v) for k, v in colors.items()}
    ground, text = c["base00"], c["base05"]
    given = {s: c[s] for s in ACCENTS if s not in missing}
    if not missing or not any(lch(v)[1] > GREY for v in given.values()):
        return []
    tint = VIVID if any(lch(v)[1] > VIVID for v in given.values()) else GREY
    up = lch(ground)[0] < 0.5

    def make(L: float, rel: float, h: float):
        """At lightness L, hue h, `rel` of the most chroma sRGB allows there; walked away from
        the ground until it reads at FLOOR."""
        L = max(0.05, min(0.97, L))
        rgb = _rgb(_from_lch(L, rel * _max_chroma(L, h), h))
        while contrast(rgb, ground) < FLOOR and 0.06 < L < 0.96:
            L += 0.02 if up else -0.02
            rgb = _rgb(_from_lch(L, rel * _max_chroma(L, h), h))
        return rgb

    def make_abs(L: float, C: float, h: float):
        L = max(0.05, min(0.97, L))
        return make(L, min(1.0, C / max(_max_chroma(L, h), 1e-6)), h)

    counts = total = None
    if im is not None:
        counts, total = _counts(im)
    heard = glow(counts, given) if counts else dict(given)
    light = lights(counts, total, ground, list(heard.values()), tint=tint) if counts else []

    parts = [lch(v) for v in heard.values()]
    vivid = [p for p in parts if p[1] > tint] or parts
    vL = sum(L - _natural(h) for L, _, h in vivid) / len(vivid)
    v_rel = max(0.05, min(1.0, sum(C / max(_max_chroma(L, h), 1e-6) for L, C, h in vivid) / len(vivid)))
    # Oklab chroma is comparable ACROSS hues; "97% of what deep blue can reach" is not.
    vC = sorted(C for _, C, _ in vivid)[len(vivid) // 2]
    given_h = [lch(v)[2] for v in given.values() if lch(v)[1] > tint]
    brown = make(max(0.38, vL - 0.2), min(0.55, v_rel * 0.6), 55)

    def invent(key, title, blurb, colour, h_of, restyle=None) -> Option:
        """colour(h): an invented colour at hue h. h_of(slot): the hue a missing slot gets.
        restyle(slot, hue): if given, the kept colours are moved into the same voice too."""
        out, origin = {}, {}
        for s in ACCENTS:
            if s in given:
                if restyle:
                    out[s], origin[s] = restyle(s, lch(given[s])[2]), "adjusted"
                continue
            if s == "base0F":
                out[s] = restyle(s, 55) if restyle else brown
            else:
                h = h_of(s)
                out[s] = colour(h)
            origin[s] = "invented"
        return Option(key, title, blurb, {s: rgb_to_hex(*v) for s, v in out.items()}, origin)

    def lean(s: str, toward: list) -> float:
        if not toward:
            return SLOT_H[s]
        near = min(toward, key=lambda g: hue_gap(g, SLOT_H[s]))
        gap = hue_gap(SLOT_H[s], near)
        return _toward(SLOT_H[s], near, min(0.4, 22 / gap) if gap else 0)

    out = [invent("own-voice", "In its own voice",
                  "Your colours stay. The missing hues are invented at their lightness and "
                  "intensity, each at its proper place on the wheel.",
                  lambda h: make_abs(vL + _natural(h), vC, h), lambda s: SLOT_H[s])]

    if light:
        # Every real light: the kept colours as heard, plus light in hues they don't cover. An
        # invented hue blends the nearest light on each side (green sits between Open Door's
        # yellow door and its cyan headphones). Brent, 2026-12-17: not a switch, not a card.
        lit = [lch(v) for v in heard.values() if lch(v)[1] > tint] + [lch(v) for v in light]

        def src(h: float) -> tuple[float, float]:
            def signed(p):
                return (p[2] - h + 180) % 360 - 180
            below = [p for p in lit if signed(p) <= 0]
            above = [p for p in lit if signed(p) > 0]
            a = max(below, key=signed) if below else None
            b = min(above, key=signed) if above else None
            if not a or not b or a is b:
                p = a or b
                return p[0] - _natural(p[2]), p[1]
            da, db = -signed(a), signed(b)
            t = da / (da + db) if da + db else 0
            return ((1 - t) * (a[0] - _natural(a[2])) + t * (b[0] - _natural(b[2])),
                    (1 - t) * a[1] + t * b[1])

        lit_h = given_h + [lch(v)[2] for v in light]
        out.append(invent("close-kin", "Close kin",
                          "Each invented hue leans toward its nearest real colour (at most 22 degrees) "
                          "and takes its brightness from the nearest light in the picture.",
                          lambda h: make_abs(src(h)[0] + _natural(h), src(h)[1] * 0.85, h),
                          lambda s: lean(s, lit_h)))
    else:
        out.append(invent("close-kin", "Close kin",
                          "Same voice, but each invented hue leans toward its nearest real colour "
                          "(at most 22 degrees): calmer, more of a family.",
                          lambda h: make_abs(vL + _natural(h), vC * 0.85, h), lambda s: lean(s, given_h)))

    soft_L = lambda h: max(vL, 0.82) + _natural(h) * 0.5
    soft_rel = min(v_rel, 0.42)
    out.append(invent("softer", "Softer",
                      "Everything moved into pastel, your colours too (they keep their hue).",
                      lambda h: make(soft_L(h), soft_rel, h), lambda s: SLOT_H[s],
                      restyle=lambda s, h: make(soft_L(h) - (0.18 if s == "base0F" else 0), soft_rel, h)))

    bold_L = lambda h: min(max(vL, 0.62), 0.72) + _natural(h)
    out.append(invent("bolder", "Bolder",
                      "Everything near full strength, poster colours, your colours too (they keep their hue).",
                      lambda h: make(bold_L(h), 0.95, h), lambda s: SLOT_H[s],
                      restyle=lambda s, h: make(bold_L(h) - (0.22 if s == "base0F" else 0),
                                                0.95 if s != "base0F" else 0.6, h)))

    # Drop Softer/Bolder when barely different from "its own voice" (already pastel / already bold).
    def full(o: Option) -> dict:
        return {s: hex_to_rgb(o.colors.get(s, colors[s])) for s in ACCENTS}
    base = full(out[0])

    def dist(o: Option) -> float:
        f = full(o)
        return sum(math.dist(oklab(f[s]), oklab(base[s])) for s in ACCENTS) / len(ACCENTS)
    return out[:2] + [o for o in out[2:] if dist(o) > 0.035]
