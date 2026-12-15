"""Search Wallhaven for wallpapers matching a palette.

Wallhaven's color search (`colors=` query param) accepts one of 25
predefined colors from their fixed palette. We map a representative slot
of our base16 palette to the closest predefined color and query their
public search API (no key required for SFW results).

Reference: https://wallhaven.cc/help/api
"""

from __future__ import annotations

import colorsys
import json
import urllib.error
import urllib.parse
import urllib.request

from ..palette import BASE16_KEYS, Palette, hex_to_rgb

WALLHAVEN_API = "https://wallhaven.cc/api/v1/search"
WALLHAVEN_BROWSE = "https://wallhaven.cc/search"

# Wallhaven's 25 predefined search colors. Names are mine, for printable
# reporting. Hex values are what their API accepts via colors=<hex>.
WALLHAVEN_COLORS: list[tuple[str, str]] = [
    ("dark red",      "660000"),
    ("red",           "990000"),
    ("bright red",    "cc0000"),
    ("salmon",        "cc3333"),
    ("pink",          "ea4c88"),
    ("magenta",       "993399"),
    ("purple",        "663399"),
    ("indigo",        "333399"),
    ("blue",          "0066cc"),
    ("light blue",    "0099cc"),
    ("teal",          "66cccc"),
    ("light green",   "77cc33"),
    ("green",         "669900"),
    ("dark green",    "336600"),
    ("olive",         "666600"),
    ("dark yellow",   "999900"),
    ("yellow",        "cccc33"),
    ("orange",        "cc9933"),
    ("brown",         "996633"),
    ("dark brown",    "663300"),
    ("black",         "000000"),
    ("dark gray",     "424153"),
    ("gray",          "999999"),
    ("light gray",    "cccccc"),
    ("white",         "ffffff"),
]


def _rgb_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b))


def nearest_wallhaven_color(hex_color: str) -> tuple[str, str]:
    """Return the (name, hex) of the nearest predefined wallhaven color.

    Uses HSV-weighted distance with hue dominant, so a pale-but-blue input
    maps to wallhaven blue rather than to whichever neutral happens to be
    closest in raw RGB. If the input itself is essentially gray
    (saturation < 0.15), we fall back to RGB distance across the neutrals.
    """
    target = hex_to_rgb(hex_color)
    t_h, t_s, t_v = colorsys.rgb_to_hsv(target[0] / 255, target[1] / 255, target[2] / 255)

    # Gray-ish input → rank among neutrals by raw distance.
    if t_s < 0.15:
        neutrals = []
        for name, hx in WALLHAVEN_COLORS:
            rgb = hex_to_rgb("#" + hx)
            _, w_sat, _ = colorsys.rgb_to_hsv(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
            if w_sat < 0.10:
                neutrals.append((name, hx))
        candidates = neutrals or list(WALLHAVEN_COLORS)
        best = candidates[0]
        best_d = float("inf")
        for name, hx in candidates:
            d = _rgb_distance(target, hex_to_rgb("#" + hx))
            if d < best_d:
                best_d = d
                best = (name, hx)
        return best

    # Colorful input → HSV-weighted distance, hue dominant. Skip neutrals.
    best = WALLHAVEN_COLORS[0]
    best_d = float("inf")
    for name, hx in WALLHAVEN_COLORS:
        rgb = hex_to_rgb("#" + hx)
        w_h, w_s, w_v = colorsys.rgb_to_hsv(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
        if w_s < 0.10:
            continue  # skip neutrals for colorful inputs
        # Hue distance normalized to 0..0.5 → multiplied by a strong weight
        hd = min(abs(t_h - w_h), 1 - abs(t_h - w_h))
        sd = abs(t_s - w_s)
        vd = abs(t_v - w_v)
        d = hd * 4.0 + sd * 0.5 + vd * 0.5
        if d < best_d:
            best_d = d
            best = (name, hx)
    return best


def _hue_distance(a: float, b: float) -> float:
    d = abs(a - b)
    return min(d, 360 - d)


def representative_slot(palette: Palette) -> str:
    """Pick the slot that best characterizes the theme's family.

    1. If the bg (base00) has meaningful hue (saturation > 0.18), pick the
       accent (base08..base0E) whose hue is closest to bg's hue — that's
       the dominant family of the palette (nord → blue, catppuccin → mauve,
       dracula → indigo, etc.). Skip base0F as it's usually a secondary red.
    2. Otherwise (gray bg like gruvbox), pick the most vivid accent — the
       one with the highest saturation × value.
    """
    r, g, b = hex_to_rgb(palette.colors["base00"])
    bg_h, bg_s, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)

    candidates = BASE16_KEYS[8:15]  # base08..base0E (skip base0F)

    if bg_s > 0.18:
        # bg has a hue — pick the accent in the same family
        bg_h_deg = bg_h * 360
        best_slot = candidates[0]
        best_d = 360.0
        for slot in candidates:
            ar, ag, ab = hex_to_rgb(palette.colors[slot])
            h, _, _ = colorsys.rgb_to_hsv(ar / 255, ag / 255, ab / 255)
            d = _hue_distance(h * 360, bg_h_deg)
            if d < best_d:
                best_d = d
                best_slot = slot
        return best_slot

    # No bg hue — pick the most vivid accent
    best_slot = candidates[0]
    best_score = -1.0
    for slot in candidates:
        ar, ag, ab = hex_to_rgb(palette.colors[slot])
        _, s, v = colorsys.rgb_to_hsv(ar / 255, ag / 255, ab / 255)
        score = s * v
        if score > best_score:
            best_score = score
            best_slot = slot
    return best_slot


def search(
    color_hex: str,
    *,
    page: int = 1,
    sorting: str = "favorites",
    categories: str = "111",  # general+anime+people
    purity: str = "100",      # sfw only (no api key required)
    timeout: int = 15,
) -> dict:
    """Call the wallhaven search API. Returns the parsed JSON dict."""
    params = {
        "colors": color_hex.lstrip("#").lower(),
        "page": str(page),
        "sorting": sorting,
        "categories": categories,
        "purity": purity,
    }
    url = WALLHAVEN_API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "btweakz/0.1 (palette-to-wallpaper search)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.URLError as e:
        raise RuntimeError(f"could not reach Wallhaven at {url}: {e}") from e


def browse_url(color_hex: str) -> str:
    """A user-facing URL to browse the same color search in a browser."""
    return WALLHAVEN_BROWSE + "?" + urllib.parse.urlencode({
        "colors": color_hex.lstrip("#").lower(),
        "sorting": "favorites",
    })
