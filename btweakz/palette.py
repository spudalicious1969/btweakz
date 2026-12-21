from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

BASE16_KEYS = ["base00", "base01", "base02", "base03",
               "base04", "base05", "base06", "base07",
               "base08", "base09", "base0A", "base0B",
               "base0C", "base0D", "base0E", "base0F"]

# What each slot is, in words a person would use (the window shows these, not the keys).
ROLES = {"base00": "Ground", "base01": "Panels", "base02": "Selection", "base03": "Comments",
         "base04": "Dim text", "base05": "Text", "base06": "Bright text", "base07": "Brightest",
         "base08": "Red", "base09": "Orange", "base0A": "Yellow", "base0B": "Green",
         "base0C": "Cyan", "base0D": "Blue", "base0E": "Purple", "base0F": "Brown"}

# Standard base16 → ANSI 0..15 mapping (terminal palette indices).
ANSI_FROM_BASE16 = [
    "base00",  # 0  black
    "base08",  # 1  red
    "base0B",  # 2  green
    "base0A",  # 3  yellow
    "base0D",  # 4  blue
    "base0E",  # 5  magenta
    "base0C",  # 6  cyan
    "base05",  # 7  white
    "base03",  # 8  bright black
    "base08",  # 9  bright red
    "base0B",  # 10 bright green
    "base0A",  # 11 bright yellow
    "base0D",  # 12 bright blue
    "base0E",  # 13 bright magenta
    "base0C",  # 14 bright cyan
    "base07",  # 15 bright white
]

# The six base16 colours the 16 above leave out, in slots 16..21: the layout base16-shell uses.
# A terminal that's told these (Ghostty via Btweakz, Nexterm via its userscript) can paint
# EVERY theme colour by number, so a tmux bar running on another computer, sent as numbers
# ("colour18") rather than #hex, wears the theme of the terminal you're looking from.
# Slots 16..21 are normally the darkest blues of the 256-colour cube; few programs use them.
EXTRA_FROM_BASE16 = ["base09", "base0F", "base01", "base02", "base04", "base06"]


def terminal_colour(slot: str) -> str:
    """A base16 slot as the terminal's own numbered colour (tmux's spelling, `colourN`)."""
    if slot in EXTRA_FROM_BASE16:
        return f"colour{16 + EXTRA_FROM_BASE16.index(slot)}"
    return f"colour{ANSI_FROM_BASE16.index(slot)}"


ACTIVE_FILE = Path.home() / ".config" / "btweakz" / "active"
# The whole current palette, for any program that wants to follow the theme (a TUI,
# a status bar, a script). Same TOML as themes/*.toml. Written by the `active` adapter.
PALETTE_FILE = Path.home() / ".config" / "btweakz" / "palette.toml"
# Optional, the user's own: an executable run after every apply. See hooks.py.
POST_APPLY_FILE = Path.home() / ".config" / "btweakz" / "post-apply"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif"}
# A theme's picture can also simply sit here as <slug>.<ext>: for a theme whose `wallpaper`
# path only exists on another computer, or one with no `wallpaper` line at all.
WALLPAPERS_DIR = Path.home() / ".local" / "share" / "btweakz" / "wallpapers"
# Pictures that ship with Btweakz for its starter themes, also as <slug>.<ext>. Looked at last.
SHIPPED_WALLPAPERS_DIR = Path(__file__).resolve().parent.parent / "wallpapers"


def write_wallpaper(path: Path, image: str | None) -> None:
    """Set or clear `wallpaper` in a theme's [meta], editing only that line.

    Textual on purpose: to_toml() rebuilds the file and would eat the comments
    hand-tuned themes carry (see comfyglow.toml).
    """
    write_meta(path, "wallpaper", image)


def write_meta(path: Path, key: str, value: str | None) -> None:
    """Set or clear one plain-text `key` in a theme's [meta], editing only that line (see
    write_wallpaper for why it's textual). A new key goes after the last one already there."""
    lines = path.read_text().splitlines()
    start = lines.index("[meta]") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("[")), len(lines))
    entry = f"{key} = {json.dumps(value, ensure_ascii=False)}" if value else None
    for i in range(start, end):
        if re.match(rf"\s*{re.escape(key)}\s*=", lines[i]):
            lines[i:i + 1] = [entry] if entry else []
            break
    else:
        if entry:
            keys = [i for i in range(start, end) if re.match(r"\s*[\w-]+\s*=", lines[i])]
            lines.insert(keys[-1] + 1 if keys else start, entry)
    path.write_text("\n".join(lines) + "\n")


def write_overrides(path: Path, adapter: str, roles: dict) -> None:
    """Replace one [overrides.<adapter>] table, or drop it if roles is empty.

    Textual for the same reason as write_wallpaper, and scoped to one adapter so
    a tmux reset can't take the hand-pinned papirus accents with it.
    """
    lines = path.read_text().rstrip("\n").splitlines()
    header = f"[overrides.{adapter}]"
    block = [header] + [f'{k} = "{roles[k]}"' for k in sorted(roles)] if roles else []
    if header in lines:
        start = lines.index(header)
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("[")), len(lines))
        if not block:
            while start > 0 and not lines[start - 1].strip():
                start -= 1
            lines[start:end] = [""] if end < len(lines) else []
        else:
            lines[start:end] = block + ([""] if end < len(lines) else [])
    elif block:
        lines += [""] + block
    path.write_text("\n".join(lines) + "\n")


@dataclass
class Palette:
    name: str
    slug: str
    description: str = ""
    colors: dict = field(default_factory=dict)
    wallpaper: str | None = None  # a path, or a bare file name in wallpapers/; None = leave the desktop alone
    # Per-adapter role overrides, e.g. {"tmux": {"session_pill": "base08"}}.
    # Adapters consult these first; missing entries fall back to defaults.
    overrides: dict = field(default_factory=dict)

    @classmethod
    def from_toml(cls, path: Path) -> "Palette":
        with open(path, "rb") as f:
            data = tomllib.load(f)
        meta = data.get("meta", {})
        raw = data.get("colors", {})
        colors = {_canon_key(k): _normalize_hex(v) for k, v in raw.items()}
        missing = [k for k in BASE16_KEYS if k not in colors]
        if missing:
            raise ValueError(
                f"palette '{path.name}' missing slots: {', '.join(missing)}"
            )
        overrides_raw = data.get("overrides", {})
        # Normalize to {adapter_name: {role: slot}} — slot strings only.
        overrides: dict = {}
        if isinstance(overrides_raw, dict):
            for adapter_name, roles in overrides_raw.items():
                if isinstance(roles, dict):
                    overrides[adapter_name] = {
                        str(k): str(v) for k, v in roles.items()
                    }
        return cls(
            name=one_line(meta.get("name"), NAME_MAX) or path.stem,
            slug=path.stem.lower(),
            description=one_line(meta.get("description"), DESCRIPTION_MAX),
            colors={k: colors[k] for k in BASE16_KEYS},
            wallpaper=meta.get("wallpaper"),
            overrides=overrides,
        )

    def role_slot(self, adapter: str, role: str, default: str) -> str:
        """Resolve a role for an adapter: override (if any) → default slot."""
        slot = self.overrides.get(adapter, {}).get(role, default)
        # Defensive: if override points to a slot we don't have, fall back.
        return slot if slot in self.colors else default

    def role_hex(self, adapter: str, role: str, default_slot: str) -> str:
        return self.colors[self.role_slot(adapter, role, default_slot)]

    def to_toml(self, path: Path) -> None:
        """Write this palette to <path> in our standard TOML format."""
        lines = [
            "[meta]",
            f"name = {_toml_str(self.name)}",
            f"description = {_toml_str(self.description)}",
        ]
        if self.wallpaper:
            lines.append(f"wallpaper = {_toml_str(self.wallpaper)}")
        lines.extend(["", "[colors]"])
        for k in BASE16_KEYS:
            lines.append(f'{k} = "{self.colors[k]}"')
        # Overrides: one [overrides.<adapter>] table per adapter that has any. Names, roles and
        # values come from a theme file anyone can write, so each is quoted when it needs to be:
        # this file is published to other programs and must always parse.
        for adapter_name in sorted(self.overrides):
            roles = self.overrides[adapter_name]
            if not roles:
                continue
            lines.extend(["", f"[overrides.{_toml_key(adapter_name)}]"])
            for role in sorted(roles):
                lines.append(f"{_toml_key(role)} = {_toml_str(roles[role])}")
        path.write_text("\n".join(lines) + "\n")

    def wallpaper_path(self) -> Path | None:
        """This theme's picture on this computer: its `wallpaper` path if that exists, else
        WALLPAPERS_DIR/<slug>.<ext>, else the shipped wallpapers/<slug>.<ext>, else None (and
        then apply leaves the desktop alone)."""
        if self.wallpaper:
            if "/" in self.wallpaper:   # a path on this computer
                own = Path(self.wallpaper).expanduser()
                if own.is_file():
                    return own
            else:                       # a bare file name: the user's pictures, then the shipped ones
                for d in (WALLPAPERS_DIR, SHIPPED_WALLPAPERS_DIR):
                    if (d / self.wallpaper).is_file():
                        return d / self.wallpaper
        for d in (WALLPAPERS_DIR, SHIPPED_WALLPAPERS_DIR):
            if d.is_dir():
                for f in sorted(d.glob(f"{self.slug}.*")):
                    if f.suffix.lower() in IMAGE_EXTS:
                        return f
        return None

    def hex(self, slot: str) -> str:
        return self.colors[slot]

    def rgb(self, slot: str) -> tuple[int, int, int]:
        return hex_to_rgb(self.colors[slot])

    def ansi(self) -> list[str]:
        return [self.colors[k] for k in ANSI_FROM_BASE16]

    def ansi_extra(self) -> list[str]:
        """Colours 16..21 (see EXTRA_FROM_BASE16)."""
        return [self.colors[k] for k in EXTRA_FROM_BASE16]


NAME_MAX = 80
DESCRIPTION_MAX = 400
_HEX = re.compile(r"#[0-9a-f]{6}")


def _toml_str(s) -> str:
    """A TOML basic string. JSON's escaping is TOML's, except that TOML also forbids a raw DEL."""
    return json.dumps(str(s), ensure_ascii=False).replace("\x7f", "\\u007f")


_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def _toml_key(s) -> str:
    """A TOML key: bare when it can be, quoted when it can't."""
    s = str(s)
    return s if _BARE_KEY.fullmatch(s) else _toml_str(s)


def one_line(value, limit: int) -> str:
    """A theme's name or description as it may be written anywhere: one line of plain text.
    Control characters (line breaks above all), invisible formatting and line/paragraph
    separators become spaces, runs of space collapse, and it's cut to `limit`.

    Security (private report R4, 2026-12-15): the name lands in config files as comments,
    `# tmux theme: <name>`, and a line break in it became a NEW LINE of tmux config (run-shell
    ran commands). A theme arrives in a .btweakz from anyone, so nothing in it may reach a file
    as more than one line. Done here, where every theme is read, so no writer has to remember."""
    import unicodedata
    if value is None:
        return ""
    s = "".join(" " if unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs", "Zl", "Zp") else ch
                for ch in str(value))
    return re.sub(r"\s+", " ", s).strip()[:limit].strip()


def css_comment(text: str) -> str:
    """Text safe inside a /* … */ comment: a */ in a theme's name would end it early."""
    return text.replace("*/", "* /").replace("/*", "/ *")


def _canon_key(k: str) -> str:
    s = k.strip()
    if len(s) == 6 and s[:4].lower() == "base":
        return "base" + s[4:].upper()
    return s


def _normalize_hex(h) -> str:
    if not isinstance(h, str):
        raise ValueError(f"expected hex string, got {type(h).__name__}")
    s = h.strip().lower()
    if not s.startswith("#"):
        s = "#" + s
    if not _HEX.fullmatch(s):   # not int(…, 16): that takes "0x", "_" and "-"
        raise ValueError(f"expected #rrggbb, got {h!r}")
    return s


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    s = h.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{r:02x}{g:02x}{b:02x}"


# xterm 256-color palette built lazily.
_XTERM = None


def _xterm_palette() -> list[tuple[int, int, int]]:
    global _XTERM
    if _XTERM is not None:
        return _XTERM
    base = [
        (0, 0, 0), (128, 0, 0), (0, 128, 0), (128, 128, 0),
        (0, 0, 128), (128, 0, 128), (0, 128, 128), (192, 192, 192),
        (128, 128, 128), (255, 0, 0), (0, 255, 0), (255, 255, 0),
        (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255),
    ]
    levels = [0, 95, 135, 175, 215, 255]
    for r in levels:
        for g in levels:
            for b in levels:
                base.append((r, g, b))
    for i in range(24):
        v = 8 + i * 10
        base.append((v, v, v))
    _XTERM = base
    return _XTERM


def nearest_xterm256(hex_color: str) -> int:
    r, g, b = hex_to_rgb(hex_color)
    best = 0
    best_d = 10**9
    for i, (xr, xg, xb) in enumerate(_xterm_palette()):
        d = (r - xr) ** 2 + (g - xg) ** 2 + (b - xb) ** 2
        if d < best_d:
            best_d = d
            best = i
    return best
