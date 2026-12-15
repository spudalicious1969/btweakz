"""MarkText (0.24+): the palette goes into its Custom CSS preference.

MarkText's themes are a single `:root { --themeColor …; --editorBgColor … }`
block of variables plus a few rules. Since 0.24 it also has a `customCss`
preference, which the renderer injects as `<style id="custom-styles">` after
the theme. So the adapter writes the full variable set into `customCss` and
leaves MarkText's own theme files alone. Added 2026-12-07, after both boxes
moved to MarkText 0.24.0 (boxxybox from 0.17.1, makkymac fresh from the
aarch64 rpm).

- The base theme is "dark" or "light", picked by base00's luminance, the same
  split the VS Code exporter uses. The base still supplies what the variables
  don't reach, mostly code-block syntax colours. All three theme keys are set
  (`theme`, `darkModeTheme`, `lightModeTheme`), so "follow system appearance"
  can't swap in a non-btweakz theme. His `followSystemTheme` choice is left as
  it is.
- Structure (borders, dividers, hr) is a tint of the foreground, never base02
  (reference_base16_in_ui rule 3). The accent comes from `pick_accent`, which
  refuses an illegible base0D.
- preferences.json is plain JSON (tab-indented, written by MarkText), so it's
  loaded, three or four keys are changed, and it's written back. Other keys
  are kept.
- Skips when ~/.config/marktext doesn't exist (MarkText never run).
- ⚠ A running MarkText holds its preferences in memory. If he changes a
  setting in its window before restarting, it may write its old customCss
  back. Re-apply, or restart MarkText, to be sure.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from ..exporters.dash import pick_accent
from ..palette import Palette, hex_to_rgb, css_comment

NAME = "marktext"

CONFIG_DIR = Path(os.environ.get("BTWEAKZ_MARKTEXT_DIR", Path.home() / ".config" / "marktext"))
PREFS = CONFIG_DIR / "preferences.json"
MARK = "/* btweakz:"


def targets(palette_name: str | None = None) -> list[Path]:
    return [PREFS]


def _lum(h: str) -> float:
    def lin(c: int) -> float:
        x = c / 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in hex_to_rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def base_theme(p: Palette) -> str:
    return "light" if _lum(p.hex("base00")) > 0.4 else "dark"


def _rgba(h: str, a: float) -> str:
    r, g, b = hex_to_rgb(h)
    return f"rgba({r}, {g}, {b}, {a})"


def css(p: Palette) -> str:
    c = lambda slot: p.role_hex(NAME, slot, slot)  # noqa: E731  (overrides: [overrides.marktext] base0X = "base0Y")
    bg, surface, sel = c("base00"), c("base01"), c("base02")
    dim, mid, fg, bright = c("base03"), c("base04"), c("base05"), c("base06")
    accent = pick_accent(p)
    light = base_theme(p) == "light"
    shadow = "rgba(0, 0, 0, 0.12)" if light else "rgba(0, 0, 0, 0.3)"

    v = {
        **{f"themeColor{n}": _rgba(accent, n / 100) for n in (90, 80, 70, 60, 50, 40, 30, 20, 10)},
        "themeColor": accent,
        "highlightColor": _rgba(c("base0A"), 0.45),
        "selectionColor": _rgba(accent, 0.28),
        "editorColor": fg,
        **{f"editorColor{n:02d}": _rgba(fg, n / 100) for n in (80, 60, 50, 40, 30, 10, 4)},
        "editorBgColor": bg,
        "deleteColor": c("base08"),
        "iconColor": _rgba(fg, 0.56),
        "codeBgColor": surface,
        "codeBlockBgColor": surface,
        "codeBlockColor": fg,
        "footnoteBgColor": _rgba(fg, 0.06),
        "inputBgColor": surface,
        "buttonFontColor": _rgba(fg, 0.75),
        "buttonBgColor": sel,
        "buttonBgColorHover": dim,
        "buttonBgColorActive": surface,
        "buttonPrimaryFontColor": bg,
        "buttonPrimaryBgColor": accent,
        "buttonPrimaryBgColorHover": _rgba(accent, 0.85),
        "buttonPrimaryBgColorActive": _rgba(accent, 0.7),
        "tableBorderColor": _rgba(fg, 0.18),
        "headingColor": bright,
        "h1Color": c("base0D"),
        "h2Color": c("base0E"),
        "h3Color": c("base0C"),
        "h4Color": c("base0B"),
        "h5Color": c("base0A"),
        "h6Color": c("base09"),
        "blockquoteTextColor": _rgba(fg, 0.65),
        "blockquoteBorderColor": c("base0E"),
        "hrColor": _rgba(fg, 0.18),
        "linkColor": accent,
        "strongColor": bright,
        "emColor": c("base0A"),
        "listMarkerColor": accent,
        "sideBarColor": _rgba(fg, 0.7),
        "sideBarTitleColor": _rgba(fg, 0.85),
        "sideBarTextColor": _rgba(fg, 0.55),
        "sideBarBgColor": surface,
        "sideBarItemHoverBgColor": _rgba(fg, 0.05),
        "itemBgColor": sel,
        "floatFontColor": _rgba(fg, 0.8),
        "floatBgColor": surface,
        "floatHoverColor": _rgba(fg, 0.06),
        "floatBorderColor": _rgba(fg, 0.12),
        "floatShadow": shadow,
    }
    root = "\n".join(f"  --{k}: {val};" for k, val in v.items())
    line = _rgba(fg, 0.12)
    return f"""{MARK} {css_comment(p.name)} ({p.slug}), written by `btweakz apply`. Re-applied on every apply. */
:root {{
{root}
}}
::-webkit-scrollbar {{ background: var(--editorBgColor); }}
.side-bar {{ border-right: 1px solid {line} !important; }}
.editor-tabs {{ box-shadow: none !important; }}
.tabs-container > li, .tabs-container > li.active {{ background: var(--editorBgColor) !important; }}
.tabs-container > li.active {{ color: {bright} !important; box-shadow: inset 0 -2px 0 {accent}; }}
.title-bar .frameless-titlebar-button > span > svg {{ fill: {fg}; }}
.mu-front-menu, .mu-float-wrapper {{ box-shadow: 0 4px 8px 0 var(--floatShadow) !important; }}
:not(pre) > code[class*='language-'], pre:not(.CodeMirror-line), pre[class*='language-'], pre.mu-code-block {{
  background: var(--codeBlockBgColor) !important; border: none !important;
}}
:not(pre) > code {{ color: {c("base0C")}; }}
.mu-thematic-break:not(.mu-active)::before {{ border-top: 2px dashed var(--hrColor) !important; background: none !important; }}
::selection {{ background: var(--selectionColor); }}
"""


def apply(palette: Palette, dry_run: bool = False) -> dict:
    if not CONFIG_DIR.is_dir():
        return {"name": NAME, "skipped": f"no {CONFIG_DIR} (MarkText not run yet)"}
    base = base_theme(palette)
    if dry_run:
        return {"name": NAME, "would_write": f"{PREFS}: customCss ({palette.name}), theme = {base}"}
    try:
        prefs = json.loads(PREFS.read_text()) if PREFS.exists() else {}
    except json.JSONDecodeError as e:
        return {"name": NAME, "skipped": f"{PREFS} isn't valid JSON ({e}); left alone"}
    prefs.update(theme=base, darkModeTheme=base, lightModeTheme=base, customCss=css(palette))
    tmp = PREFS.with_suffix(".json.btweakz-tmp")
    tmp.write_text(json.dumps(prefs, indent="\t", ensure_ascii=False) + "\n")
    tmp.replace(PREFS)
    return {"name": NAME, "written": f"{PREFS} (customCss: {palette.name}, theme: {base})"}
