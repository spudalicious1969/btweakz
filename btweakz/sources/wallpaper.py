"""Extract a base16 palette from an image (wallpaper).

Strategy:
- Downscale the image for speed.
- Split pixels into a bg-fg ramp (sorted by value/lightness, sampled at
  percentiles 4..97 to skip pure extremes) and accent candidates (saturated
  pixels only).
- For each of the 8 base16 accent slots (base08..base0F), find the cluster of
  saturated pixels whose hue is closest to the slot's canonical center, and
  use their saturation-weighted average.
- If no saturated pixels exist for a hue (e.g., a sunset has no greens),
  synthesize a fallback by rotating the foreground color into that hue.
"""

from __future__ import annotations

import colorsys
from pathlib import Path


from ..palette import BASE16_KEYS, Palette

# Hue centers for the 8 accent slots (degrees, 0-360).
ACCENT_HUE_CENTERS: list[tuple[str, float]] = [
    ("base08", 0),     # red
    ("base09", 30),    # orange
    ("base0A", 55),    # yellow
    ("base0B", 120),   # green
    ("base0C", 180),   # cyan
    ("base0D", 220),   # blue
    ("base0E", 285),   # purple
    ("base0F", 15),    # secondary red / brown range
]

# Percentile cuts for base00..base07 along the value axis.
BG_FG_PERCENTILES = [0.04, 0.10, 0.18, 0.30, 0.50, 0.72, 0.88, 0.97]


def _hue_distance(a: float, b: float) -> float:
    d = abs(a - b)
    return min(d, 360 - d)


def _hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def _slug_from_name(name: str) -> str:
    out = []
    prev_sep = False
    for ch in name.lower():
        if ch.isalnum():
            out.append(ch)
            prev_sep = False
        elif not prev_sep:
            out.append("-")
            prev_sep = True
    return "".join(out).strip("-") or "wallpaper"


HUE_MATCH_THRESHOLD = 45.0  # degrees; pixels farther than this don't count for a slot
MIN_FG_VALUE = 0.72         # base05 must be at least this bright (after lifting)
MIN_BG_FG_CONTRAST = 0.55   # base05.v − base00.v should be at least this

# WCAG-style minimum contrast ratios for each slot, measured against base00.
# base05 (main fg) targets AA for normal text (4.5). Dim/comments get 3.0
# (AA Large). Accents get 4.0 so they're readable as text and as UI elements.
TARGET_CONTRASTS = {
    "base01": 1.30,
    "base02": 1.70,
    "base03": 3.00,
    "base04": 4.00,
    "base05": 4.50,
    "base06": 6.50,
    "base07": 7.50,
    "base08": 4.00,
    "base09": 4.00,
    "base0A": 4.00,
    "base0B": 4.00,
    "base0C": 4.00,
    "base0D": 4.00,
    "base0E": 4.00,
    "base0F": 3.50,
}


def _channel_to_linear(c: int) -> float:
    cf = c / 255
    return cf / 12.92 if cf <= 0.03928 else ((cf + 0.055) / 1.055) ** 2.4


def _relative_luminance(r: int, g: int, b: int) -> float:
    return (
        0.2126 * _channel_to_linear(r)
        + 0.7152 * _channel_to_linear(g)
        + 0.0722 * _channel_to_linear(b)
    )


def _contrast_ratio(fg: tuple[int, int, int], bg: tuple[int, int, int]) -> float:
    L1 = _relative_luminance(*fg)
    L2 = _relative_luminance(*bg)
    hi, lo = max(L1, L2), min(L1, L2)
    return (hi + 0.05) / (lo + 0.05)


def _lift_for_contrast(
    fg: tuple[int, int, int],
    bg: tuple[int, int, int],
    target: float,
) -> tuple[int, int, int]:
    """Adjust fg's value AWAY from bg until the WCAG contrast ratio meets the
    target. On dark themes (bg luminance < 0.5) this brightens; on light
    themes it darkens. Saturation softens as fg nears whichever extreme."""
    if _contrast_ratio(fg, bg) >= target:
        return fg
    bg_lum = _relative_luminance(*bg)
    brighten = bg_lum < 0.5

    r, g, b = fg
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    last = fg
    for _ in range(60):
        if brighten:
            v = min(1.0, v + 0.02)
            s_eff = max(0.0, s * (1 - max(0.0, v - 0.5) * 0.4))
        else:
            v = max(0.0, v - 0.02)
            # On light themes, slightly desaturate as v drops to keep accents
            # from going muddy near black.
            s_eff = max(0.0, s * (1 - max(0.0, 0.5 - v) * 0.4))
        fr, fg_, fb = colorsys.hsv_to_rgb(h, s_eff, v)
        candidate = (int(round(fr * 255)), int(round(fg_ * 255)), int(round(fb * 255)))
        last = candidate
        if _contrast_ratio(candidate, bg) >= target:
            return candidate
        if brighten and v >= 1.0:
            break
        if not brighten and v <= 0.0:
            break
    return last


def _enforce_contrast(colors: dict[str, str]) -> dict[str, str]:
    """Post-pass: lift any slot whose contrast vs base00 is below its target."""
    bg_hex = colors["base00"].lstrip("#")
    bg = (int(bg_hex[0:2], 16), int(bg_hex[2:4], 16), int(bg_hex[4:6], 16))
    out = dict(colors)
    for slot, target in TARGET_CONTRASTS.items():
        if slot not in out:
            continue
        h = out[slot].lstrip("#")
        fg = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        lifted = _lift_for_contrast(fg, bg, target)
        out[slot] = _hex(*lifted)
    return out


def _lift_value(r: int, g: int, b: int, min_v: float) -> tuple[int, int, int]:
    """Raise a color's HSV value to at least min_v while keeping hue + softening sat."""
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if v >= min_v:
        return r, g, b
    new_s = s * (v / min_v) ** 0.5  # desaturate proportionally as we brighten
    fr, fg_, fb = colorsys.hsv_to_rgb(h, new_s, min_v)
    return int(round(fr * 255)), int(round(fg_ * 255)), int(round(fb * 255))


def _synthesize_accent(center_deg: float, ref_s: float, ref_v: float) -> tuple[int, int, int]:
    """Build an accent color at the given hue when no image pixel matches."""
    s = max(ref_s, 0.55)
    v = max(ref_v, 0.70)
    fr, fg_, fb = colorsys.hsv_to_rgb(center_deg / 360, s, v)
    return int(round(fr * 255)), int(round(fg_ * 255)), int(round(fb * 255))


def extract_palette(
    image_path: Path,
    name: str | None = None,
    slug: str | None = None,
) -> Palette:
    from ..pictures import open_picture
    with open_picture(image_path) as im:
        img = im.convert("RGB")
    img.thumbnail((200, 200))
    pixels = list(img.getdata())

    hsv: list[tuple[float, float, float, int, int, int]] = []
    for r, g, b in pixels:
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        hsv.append((h * 360, s, v, r, g, b))

    n = len(hsv)
    colors: dict[str, str] = {}

    # Bg→fg ramp from value percentiles.
    sorted_by_v = sorted(hsv, key=lambda p: p[2])
    ramp: list[tuple[int, int, int]] = []
    for pct in BG_FG_PERCENTILES:
        idx = min(n - 1, int(pct * n))
        _, _, _, r, g, b = sorted_by_v[idx]
        ramp.append((r, g, b))

    # If the image is too dark to give us a usable fg, lift the lighter half.
    bg_v = colorsys.rgb_to_hsv(*[c / 255 for c in ramp[0]])[2]
    fg_v_actual = colorsys.rgb_to_hsv(*[c / 255 for c in ramp[5]])[2]
    if fg_v_actual - bg_v < MIN_BG_FG_CONTRAST or fg_v_actual < MIN_FG_VALUE:
        # Lift base04..base07 toward usable foreground brightnesses.
        target_vs = [0.55, MIN_FG_VALUE, 0.82, 0.92]
        for i, tv in enumerate(target_vs):
            ramp[4 + i] = _lift_value(*ramp[4 + i], min_v=tv)

    for i, rgb in enumerate(ramp):
        colors[BASE16_KEYS[i]] = _hex(*rgb)

    # Accent reference (used when a hue has no nearby image pixels).
    ref_h, ref_s, ref_v = colorsys.rgb_to_hsv(*[c / 255 for c in ramp[5]])

    saturated = [p for p in hsv if p[1] >= 0.35 and 0.30 <= p[2] <= 0.95]

    # Compute image-wide median saturation+value of saturated pixels for fallback.
    if saturated:
        sats = sorted(p[1] for p in saturated)
        vals = sorted(p[2] for p in saturated)
        img_s = sats[len(sats) // 2]
        img_v = vals[len(vals) // 2]
    else:
        img_s = max(ref_s, 0.55)
        img_v = max(ref_v, 0.70)

    for slot, center in ACCENT_HUE_CENTERS:
        # Find image pixels within HUE_MATCH_THRESHOLD of this target hue.
        close = [p for p in saturated if _hue_distance(p[0], center) <= HUE_MATCH_THRESHOLD]
        if close:
            # Use the target hue (guaranteed slot diversity), but image-derived
            # saturation+value (preserves the image's mood).
            wts = [(p[1] * p[2]) or 0.01 for p in close]
            total = sum(wts)
            avg_s = sum(p[1] * w for p, w in zip(close, wts)) / total
            avg_v = sum(p[2] * w for p, w in zip(close, wts)) / total
            # Ensure accents are bright enough to read against a dark bg.
            avg_v = max(avg_v, 0.55)
            avg_s = max(avg_s, 0.45)
            fr, fg_, fb = colorsys.hsv_to_rgb(center / 360, avg_s, avg_v)
            r = int(round(fr * 255))
            g = int(round(fg_ * 255))
            b = int(round(fb * 255))
        else:
            r, g, b = _synthesize_accent(center, img_s, img_v)
        colors[slot] = _hex(r, g, b)

    # Final pass: enforce readable contrast against base00 across all slots.
    colors = _enforce_contrast(colors)

    final_name = name or image_path.stem
    final_slug = slug or _slug_from_name(final_name)
    return Palette(
        name=final_name,
        slug=final_slug,
        description=f"Extracted from {image_path.name}",
        colors=colors,
        wallpaper=str(image_path.resolve()),
    )


def save_palette(palette: Palette, themes_dir: Path) -> Path:
    """Write the palette to <themes_dir>/<slug>.toml in our standard format."""
    themes_dir.mkdir(parents=True, exist_ok=True)
    from .. import library
    library.free_slug(palette, themes_dir)   # never over an existing theme
    out = themes_dir / f"{palette.slug}.toml"
    palette.to_toml(out)
    return out
