"""A Mattermost theme for a palette: the JSON its Custom Theme box takes.

Mattermost keeps each user's theme on the server, so Btweakz doesn't apply it: you paste
this once per theme (Settings → Display → Theme → Custom Theme → Import Theme Colors), or a
post-apply hook sets it for you with `mmctl` if you run the server.
To theme ONE computer instead (the account keeps its own), the Mattermost web app script
(userscripts/mattermost.user.js) paints this same theme, read from palette.js's `mattermost`.
`btweakz export-mattermost <scheme>` prints it. (Was an adapter driving mmctl until 2026-12-14.)

Code blocks: Mattermost offers only four code themes; `codeTheme` picks monokai on dark
grounds and github on light ones. An unknown value is silently ignored by the import.
"""
from __future__ import annotations

import json

from ..exporters.dash import contrast, pick_accent
from ..palette import Palette, hex_to_rgb

NAME = "mattermost"


def _text_on(bg: str, p: Palette) -> str:
    """Whichever end of the ramp reads better on a filled accent."""
    dark, light = p.hex("base00"), p.hex("base07")
    return dark if contrast(dark, bg) >= contrast(light, bg) else light


def _is_dark(hexv: str) -> bool:
    r, g, b = hex_to_rgb(hexv)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 128


def theme(p: Palette) -> dict:
    """The Mattermost theme JSON for a palette.

    Shape tuned by eye on Gruvbox Material Dark Medium, 2026-10-08: the
    message pane sits on the terminal's own ground (base00) and the sidebar
    one step up (base01) — the reverse of what most community MM themes do,
    and what made them look off against the desktop. Hover is base02 as a
    FILL, which is fine; it's never used as a line (base16-in-ui rule 3).
    """
    o = p.overrides.get(NAME) or {}

    def slot(role: str, default: str) -> str:
        return p.hex(o.get(role, default))

    accent = p.hex(o["accent"]) if "accent" in o else pick_accent(p)
    hot = slot("hot", "base09")      # unread badge, separator, active border
    flag = slot("flag", "base0A")    # @mention highlight, away
    bg, side = p.hex("base00"), p.hex("base01")
    fg = p.hex("base05")
    # base07 is "brightest" by convention only — Kanagawa's is a dim grey. Take
    # whichever of the light end actually stands out most on the sidebar.
    bright = max((p.hex(s) for s in ("base05", "base06", "base07")),
                 key=lambda c: contrast(c, side))
    return {
        "awayIndicator": flag,
        "buttonBg": accent,
        "buttonColor": _text_on(accent, p),
        "centerChannelBg": bg,
        "centerChannelColor": fg,
        "codeTheme": "monokai" if _is_dark(bg) else "github",
        "dndIndicator": p.hex("base08"),
        "errorTextColor": p.hex("base08"),
        "linkColor": accent,
        # Mattermost's own built-in themes carry both spellings; mentionBj is a
        # legacy alias it still reads. Write both so neither can go stale.
        "mentionBg": hot,
        "mentionBj": hot,
        "mentionColor": _text_on(hot, p),
        "mentionHighlightBg": flag,
        "mentionHighlightLink": _text_on(flag, p),
        "newMessageSeparator": hot,
        "onlineIndicator": p.hex("base0B"),
        "sidebarBg": side,
        "sidebarHeaderBg": side,
        "sidebarHeaderTextColor": fg,
        "sidebarTeamBarBg": bg,
        "sidebarText": fg,
        "sidebarTextActiveBorder": hot,
        "sidebarTextActiveColor": bright,
        "sidebarTextHoverBg": p.hex("base02"),
        "sidebarUnreadText": bright,
        "type": "custom",
    }


def block(p: Palette) -> str:
    """The one-line JSON Mattermost's import box takes."""
    return json.dumps(theme(p), separators=(",", ":"))
