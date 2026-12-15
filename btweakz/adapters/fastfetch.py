"""Re-colour the fastfetch logo through the active palette.

Every other adapter translates the palette into a config file. This one
translates it into an *image* — the ANSI art fastfetch prints beside its
readout — which is why the mechanism looks different from its siblings.

The art is a grid of characters carrying colour escapes. Re-theming it means
walking those escapes and moving each colour to the nearest one the palette
actually has, in a perceptual space so "nearest" means what the eye means.
The characters are never touched: they carry the shape, the colour carries
the palette, and keeping those jobs separate is what stops a re-theme from
turning into a re-render.

Every theme is derived from the original art, never from the previous theme's
output — remapping a remap compounds the rounding and the art drifts muddier
with each apply. The original stays exactly where the user keeps it; the cache
holds only the generated logo and a note of where the original lives, so
clearing the cache costs nothing that can't be regenerated.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..palette import BASE16_KEYS, Palette, hex_to_rgb

NAME = "fastfetch"

CONFIG_DIR = Path.home() / ".config" / "fastfetch"
CONFIG_FILE = CONFIG_DIR / "config.jsonc"

CACHE_DIR = Path.home() / ".cache" / "btweakz" / "fastfetch"
THEMED = CACHE_DIR / "logo.txt"     # what the config points at from then on
ORIGIN = CACHE_DIR / "origin"       # where the un-themed original lives

SGR = re.compile(r"\x1b\[([0-9;]*)m")
# The "source" of the logo block. Deliberately textual: config.jsonc carries
# comments, and parsing then reserializing would eat them — the same trap the
# windows-terminal adapter documents.
LOGO_SOURCE = re.compile(r'("source"\s*:\s*")([^"]*)(")')
LOGO_BLOCK = re.compile(r'"logo"\s*:\s*\{')
LOGO_TYPE = re.compile(r'"type"\s*:\s*"([^"]*)"')
# Only these types are ANSI art we can re-colour. Anything else (command-raw
# running a kitty-graphics script, a builtin, an image) is the user's call,
# and the adapter keeps its hands off — including logo.source.
ART_TYPES = {None, "auto", "file", "file-raw"}


# ── perceptual distance ──────────────────────────────────────────────────────
# Oklab, because nearest-in-RGB judges by voltage rather than by eye: it will
# happily call a dark brown closer to a dark blue than to a mid brown, and the
# potato comes out blotchy. Local to this adapter for now; if the roadmap's
# nearest-scheme matcher lands, this is the piece it wants too.

def _oklab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    def linear(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(float(c)) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = l ** (1 / 3), m ** (1 / 3), s ** (1 / 3)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def _nearest(rgb: tuple[int, int, int],
             candidates: list[tuple[float, float, float]]) -> int:
    tl, ta, tb = _oklab(rgb)
    best, best_d = 0, float("inf")
    for i, (cl, ca, cb) in enumerate(candidates):
        d = (tl - cl) ** 2 + (ta - ca) ** 2 + (tb - cb) ** 2
        if d < best_d:
            best, best_d = i, d
    return best


# ── xterm-256 lookup ─────────────────────────────────────────────────────────
# palette.py has hex → index; the art needs index → rgb, the other direction.

_XTERM: list[tuple[int, int, int]] | None = None


def _xterm_rgb(n: int) -> tuple[int, int, int]:
    global _XTERM
    if _XTERM is None:
        table = [
            (0, 0, 0), (128, 0, 0), (0, 128, 0), (128, 128, 0),
            (0, 0, 128), (128, 0, 128), (0, 128, 128), (192, 192, 192),
            (128, 128, 128), (255, 0, 0), (0, 255, 0), (255, 255, 0),
            (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255),
        ]
        levels = [0, 95, 135, 175, 215, 255]
        table += [(r, g, b) for r in levels for g in levels for b in levels]
        table += [(v, v, v) for v in (8 + i * 10 for i in range(24))]
        _XTERM = table
    return _XTERM[n] if 0 <= n < len(_XTERM) else (0, 0, 0)


# ── the remap ────────────────────────────────────────────────────────────────

def _mode(palette: Palette) -> str:
    """'truecolor' (default) or 'ansi'.

    truecolor reaches all sixteen base16 slots — including base09 and base0F,
    the orange and brown that ANSI has no index for and that most art leans on
    hardest. ansi emits plain 0-15 instead, which is dimmer but survives being
    viewed under a terminal palette btweakz didn't set.
    """
    choice = str(palette.overrides.get(NAME, {}).get("mode", "truecolor")).lower()
    return choice if choice in ("truecolor", "ansi") else "truecolor"


def _targets(palette: Palette, mode: str) -> tuple[list[str], list[tuple[int, int, int]]]:
    """Candidate colours to snap onto, as (hex, rgb) parallel lists."""
    hexes = ([palette.hex(k) for k in BASE16_KEYS] if mode == "truecolor"
             else palette.ansi())
    return hexes, [hex_to_rgb(h) for h in hexes]


def _remap(art: str, palette: Palette, mode: str) -> str:
    hexes, rgbs = _targets(palette, mode)
    lab = [_oklab(c) for c in rgbs]
    cache: dict[tuple[int, int, int], list[str]] = {}

    def emit(role: str, rgb: tuple[int, int, int]) -> list[str]:
        key = (role == "48", *rgb)  # fg and bg resolve the same; role prefixes
        hit = cache.get(key)
        if hit is None:
            i = _nearest(rgb, lab)
            if mode == "ansi":
                hit = [role, "5", str(i)]
            else:
                r, g, b = hex_to_rgb(hexes[i])
                hit = [role, "2", str(r), str(g), str(b)]
            cache[key] = hit
        return hit

    def rewrite(match: re.Match) -> str:
        params = match.group(1).split(";")
        out: list[str] = []
        i = 0
        while i < len(params):
            p = params[i]
            # 38/48 = extended fg/bg; ";5;n" is indexed, ";2;r;g;b" is direct.
            if p in ("38", "48") and i + 1 < len(params):
                kind = params[i + 1]
                if kind == "5" and i + 2 < len(params):
                    out += emit(p, _xterm_rgb(int(params[i + 2] or 0)))
                    i += 3
                    continue
                if kind == "2" and i + 4 < len(params):
                    vals = tuple(int(v or 0) for v in params[i + 2:i + 5])
                    out += emit(p, vals)  # type: ignore[arg-type]
                    i += 5
                    continue
            # Everything else — resets, bold, inverse, and the plain 30-37 /
            # 90-97 colours, which already resolve through the palette — is
            # passed through untouched.
            out.append(p)
            i += 1
        return "\x1b[" + ";".join(out) + "m"

    return SGR.sub(rewrite, art)


# ── config plumbing ──────────────────────────────────────────────────────────

def _logo_source(config_text: str) -> str | None:
    m = LOGO_SOURCE.search(config_text)
    return m.group(2) if m else None


def _logo_type(config_text: str) -> str | None:
    """logo.type, read from inside the logo block only — modules carry their
    own "type" keys further down. Brace-counted, since padding nests one."""
    m = LOGO_BLOCK.search(config_text)
    if not m:
        return None
    depth, i = 1, m.end()
    while i < len(config_text) and depth:
        depth += {"{": 1, "}": -1}.get(config_text[i], 0)
        i += 1
    t = LOGO_TYPE.search(config_text[m.end():i])
    return t.group(1) if t else None


def _point_at_themed(config_text: str) -> tuple[str, bool]:
    """Repoint logo.source at the generated art. Idempotent by design — after
    the first apply this is a no-op, so re-theming never dirties the config."""
    current = _logo_source(config_text)
    if current == str(THEMED):
        return config_text, False
    return LOGO_SOURCE.sub(
        lambda m: f"{m.group(1)}{THEMED}{m.group(3)}", config_text, count=1
    ), True


def _origin(config_text: str) -> tuple[Path | None, str | None]:
    """Locate the un-themed original as (path, skip_reason).

    Remembered on first apply, because from the second apply onward the config
    points at generated output and can no longer answer the question itself.
    The config wins whenever it points anywhere else: that's the user choosing
    new art, and the remembered original must not be put back over it.
    """
    source = _logo_source(config_text)
    if source and source != str(THEMED):
        src = Path(source).expanduser()
        if not src.is_file():
            return None, f"logo.source not found: {src}"
        return src, None
    if ORIGIN.is_file():
        remembered = Path(ORIGIN.read_text(encoding="utf-8").strip())
        if remembered.is_file():
            return remembered, None
        return None, (f"original art recorded at {remembered} is gone — restore "
                      f"it, or point logo.source back at your art and re-apply")
    if not source:
        return None, "no logo.source in config.jsonc — nothing to theme"
    # Config points at our own output and we've forgotten where the original
    # was. Refuse: re-theming already-themed art would bake the drift in.
    return None, (f"{CONFIG_FILE.name} points at generated output and "
                  f"{ORIGIN} is missing — point logo.source back at your "
                  f"original art and re-apply")


# ── adapter interface ────────────────────────────────────────────────────────

def targets(palette_name: str | None = None) -> list[Path]:
    # Only the config is user-owned. The cache is ours and regenerates.
    return [CONFIG_FILE]


def apply(palette: Palette, dry_run: bool = False) -> dict:
    if not CONFIG_FILE.is_file():
        return {"note": f"skipped — {CONFIG_FILE} not found (fastfetch not set up?)"}

    config_text = CONFIG_FILE.read_text(encoding="utf-8")
    logo_type = _logo_type(config_text)
    if logo_type not in ART_TYPES:
        return {"note": f"skipped — logo.type is {logo_type!r}, not ANSI art; "
                        f"logo.source left alone"}
    origin, reason = _origin(config_text)
    if reason or origin is None:
        return {"note": f"skipped — {reason}"}

    mode = _mode(palette)
    art = _remap(origin.read_text(encoding="utf-8"), palette, mode)
    _, would_repoint = _point_at_themed(config_text)

    if dry_run:
        return {
            "name": NAME,
            "would_write": [str(THEMED)],
            "would_set": (f"{CONFIG_FILE}: logo.source = {THEMED}"
                          if would_repoint else "logo.source already correct"),
            "preview": art,
        }

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    THEMED.write_text(art, encoding="utf-8")
    ORIGIN.write_text(str(origin) + "\n", encoding="utf-8")
    if would_repoint:
        new_text, _ = _point_at_themed(config_text)
        CONFIG_FILE.write_text(new_text, encoding="utf-8")

    return {
        "name": NAME,
        "wrote": [str(THEMED)],
        "config_set": (f"logo.source = {THEMED}" if would_repoint
                       else "logo.source unchanged"),
        "changed": True,
        "note": f"logo re-coloured in {mode} mode from {origin}",
    }
