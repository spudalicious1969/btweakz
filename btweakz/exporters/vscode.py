"""Export one scheme as a VS Code `settings.json` block.

VS Code has no file btweakz can own: themes live in extensions, and his colours
have to be carried to machines this box cannot reach (the MacBook, work). So
this is an EXPORTER, not an adapter — it prints a block he pastes into each
machine's `settings.json`, the same hand-off shape as export-nexterm.

⚠ THE BLOCK IS SCOPED TO A BUILT-IN THEME, NEVER GLOBAL. Every customization
sits under `"[Light Modern]"` (or `"[Dark Modern]"` for a dark
scheme), so whatever theme he normally runs is untouched and switching between
the two is VS Code's own theme picker. A global `workbench.colorCustomizations`
would repaint every theme he owns.

⚠ Structure (borders, separators) is a tint of the foreground, never base02 —
reference_base16_in_ui rule 3: base02 sits on top of base00 in some schemes and
the grid vanishes. The accent comes from the dash's `pick_accent`, which already
refuses an illegible base0D. Syntax follows the base16 styling guidelines, so
the scheme's author decides what is red and what is blue.
"""

from __future__ import annotations

import json
import time
import zipfile
from io import BytesIO
from xml.sax.saxutils import escape

from ..palette import Palette, hex_to_rgb
from .dash import pick_accent


def _lum(h: str) -> float:
    def lin(c: int) -> float:
        x = c / 255
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in hex_to_rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# ⚠ The built-in themes' ids are "Dark Modern" / "Light Modern" (VS Code 1.142,
# both his machines). "Default Dark Modern" was wrong: the colorTheme line named
# no theme, and a scope key that matches no theme id is silently ignored — Brent
# fixed the colorTheme line by hand on the box and the colours still never showed.
def base_theme(p: Palette) -> str:
    return "Light Modern" if _lum(p.hex("base00")) > 0.4 else "Dark Modern"


def _a(h: str, alpha: float) -> str:
    """#rrggbb + alpha → #rrggbbaa, which VS Code accepts everywhere."""
    return h + f"{round(alpha * 255):02x}"


def workbench(p: Palette) -> dict:
    c = p.hex
    bg, surface, sel = c("base00"), c("base01"), c("base02")
    dim, mid, fg = c("base03"), c("base04"), c("base05")
    accent = pick_accent(p)
    line = _a(fg, 0.18)
    ansi = p.ansi()
    names = ["Black", "Red", "Green", "Yellow", "Blue", "Magenta", "Cyan", "White"]
    term = {}
    for i, n in enumerate(names):
        term[f"terminal.ansi{n}"] = ansi[i]
        term[f"terminal.ansiBright{n}"] = ansi[i + 8]
    return {
        "foreground": fg,
        "focusBorder": accent,
        "widget.border": line,
        "selection.background": _a(accent, 0.35),
        "editor.background": bg,
        "editor.foreground": fg,
        "editor.lineHighlightBackground": surface,
        "editor.lineHighlightBorder": surface,
        "editor.selectionBackground": sel,
        "editor.inactiveSelectionBackground": _a(sel, 0.6),
        "editor.wordHighlightBackground": _a(sel, 0.6),
        "editor.findMatchBackground": _a(c("base0A"), 0.45),
        "editor.findMatchHighlightBackground": _a(c("base0A"), 0.25),
        "editorCursor.foreground": fg,
        "editorLineNumber.foreground": dim,
        "editorLineNumber.activeForeground": mid,
        "editorIndentGuide.background1": line,
        "editorIndentGuide.activeBackground1": _a(fg, 0.35),
        "editorWhitespace.foreground": line,
        "editorRuler.foreground": line,
        "editorBracketMatch.background": _a(sel, 0.6),
        "editorBracketMatch.border": mid,
        "editorWidget.background": surface,
        "editorWidget.border": line,
        "editorSuggestWidget.background": surface,
        "editorSuggestWidget.selectedBackground": sel,
        "editorHoverWidget.background": surface,
        "editorGroupHeader.tabsBackground": surface,
        # The surfaces Dark/Light Modern paint under the paste block but a
        # standalone theme (the .vsix) would leave at VS Code's stock grey.
        "quickInput.background": surface,
        "quickInput.foreground": fg,
        "quickInputList.focusBackground": sel,
        "menu.background": surface,
        "menu.foreground": fg,
        "menu.selectionBackground": sel,
        "menu.separatorBackground": line,
        "notifications.background": surface,
        "notifications.foreground": fg,
        "notificationCenterHeader.background": surface,
        "breadcrumb.background": bg,
        "breadcrumb.foreground": mid,
        "editorGutter.background": bg,
        "sideBarTitle.foreground": fg,
        "peekViewEditor.background": surface,
        "peekViewResult.background": surface,
        "peekViewTitle.background": surface,
        "peekView.border": accent,
        "editorGroup.border": line,
        "tab.activeBackground": bg,
        "tab.activeForeground": fg,
        "tab.activeBorderTop": accent,
        "tab.inactiveBackground": surface,
        "tab.inactiveForeground": mid,
        "tab.border": line,
        "titleBar.activeBackground": surface,
        "titleBar.activeForeground": fg,
        "titleBar.inactiveBackground": surface,
        "titleBar.inactiveForeground": mid,
        "titleBar.border": line,
        "activityBar.background": surface,
        "activityBar.foreground": fg,
        "activityBar.inactiveForeground": dim,
        "activityBar.activeBorder": accent,
        "activityBar.border": line,
        "activityBarBadge.background": accent,
        "activityBarBadge.foreground": bg,
        "sideBar.background": surface,
        "sideBar.foreground": fg,
        "sideBar.border": line,
        "sideBarSectionHeader.background": surface,
        "sideBarSectionHeader.border": line,
        "list.activeSelectionBackground": sel,
        "list.activeSelectionForeground": fg,
        "list.inactiveSelectionBackground": _a(sel, 0.6),
        "list.hoverBackground": _a(sel, 0.5),
        "list.highlightForeground": accent,
        "statusBar.background": surface,
        "statusBar.foreground": mid,
        "statusBar.border": line,
        "statusBar.noFolderBackground": surface,
        "statusBar.debuggingBackground": c("base09"),
        "statusBar.debuggingForeground": bg,
        "panel.background": bg,
        "panel.border": line,
        "panelTitle.activeBorder": accent,
        "panelTitle.activeForeground": fg,
        "panelTitle.inactiveForeground": mid,
        "terminal.background": bg,
        "terminal.foreground": fg,
        "terminalCursor.foreground": fg,
        "input.background": bg,
        "input.foreground": fg,
        "input.border": line,
        "input.placeholderForeground": dim,
        "dropdown.background": bg,
        "dropdown.border": line,
        "button.background": accent,
        "button.foreground": bg,
        "badge.background": accent,
        "badge.foreground": bg,
        "textLink.foreground": accent,
        "progressBar.background": accent,
        "scrollbarSlider.background": _a(fg, 0.15),
        "scrollbarSlider.hoverBackground": _a(fg, 0.25),
        "scrollbarSlider.activeBackground": _a(fg, 0.35),
        "gitDecoration.modifiedResourceForeground": c("base0D"),
        "gitDecoration.untrackedResourceForeground": c("base0B"),
        "gitDecoration.deletedResourceForeground": c("base08"),
        "gitDecoration.ignoredResourceForeground": dim,
        "editorError.foreground": c("base08"),
        "editorWarning.foreground": c("base09"),
        "editorInfo.foreground": c("base0D"),
        **term,
    }


def token_rules(p: Palette) -> list[dict]:
    """The base16 styling guidelines, as TextMate scopes."""
    c = p.hex

    def rule(scope, slot, style=None):
        s = {"foreground": c(slot)}
        if style:
            s["fontStyle"] = style
        return {"scope": scope, "settings": s}

    return [
        rule(["comment", "punctuation.definition.comment"], "base03", "italic"),
        rule(["string", "punctuation.definition.string"], "base0B"),
        rule(["constant.character.escape", "string.regexp"], "base0C"),
        rule(["constant.numeric", "constant.language", "constant.other", "support.constant"], "base09"),
        rule(["keyword", "storage", "storage.type", "storage.modifier"], "base0E"),
        rule(["keyword.operator", "punctuation"], "base05"),
        rule(["entity.name.function", "support.function", "meta.function-call"], "base0D"),
        rule(["entity.name.type", "entity.name.class", "support.type", "support.class",
              "entity.other.inherited-class"], "base0A"),
        rule(["variable", "variable.other", "entity.name.tag", "markup.deleted"], "base08"),
        rule(["variable.parameter"], "base05"),
        rule(["entity.other.attribute-name"], "base09"),
        rule(["markup.heading", "markup.bold"], "base0D", "bold"),
        rule(["markup.italic"], "base0E", "italic"),
        rule(["markup.inserted"], "base0B"),
        rule(["invalid.deprecated"], "base0F"),
    ]


def settings_block(p: Palette) -> str:
    theme = base_theme(p)
    scope = f"[{theme}]"
    block = {
        "workbench.colorTheme": theme,
        "workbench.colorCustomizations": {scope: workbench(p)},
        "editor.tokenColorCustomizations": {scope: {"textMateRules": token_rules(p)}},
    }
    body = json.dumps(block, indent=2)
    # Strip the outer braces so the lines paste straight into an existing
    # settings.json object; the comment is legal there (VS Code reads JSONC).
    inner = body[1:-1].strip("\n")
    return (
        f"  // ── {p.name} — generated by `btweakz export-vscode {p.slug}`.\n"
        f"  // Paste inside the outer {{ }} of settings.json, replacing any earlier\n"
        f"  // btweakz block. Everything is scoped to \"{theme}\", so your other\n"
        f"  // themes are untouched; switch back with Preferences: Color Theme.\n"
        f"{inner},\n"
    )


# ── The installable theme ─────────────────────────────────────────────────
# A .vsix is a zip: a VSIX manifest, a content-types file, and the extension
# folder. Built with the stdlib so there's no vsce/node dependency. One stable
# extension id AND one stable theme id, so installing the next scheme's .vsix
# replaces the last one and `workbench.colorTheme` keeps pointing at it.
VSIX_PUBLISHER = "spudalicious"
VSIX_NAME = "btweakz-theme"
VSIX_THEME_ID = "btweakz"

_CONTENT_TYPES = """<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension=".json" ContentType="application/json"/><Default Extension=".vsixmanifest" ContentType="text/xml"/></Types>
"""


def color_theme(p: Palette) -> dict:
    dark = base_theme(p) == "Dark Modern"
    return {
        "name": f"btweakz — {p.name}",
        "type": "dark" if dark else "light",
        "semanticHighlighting": True,
        "colors": workbench(p),
        "tokenColors": token_rules(p),
    }


def vsix(p: Palette) -> bytes:
    # Each build gets a higher version than the last, so VS Code treats an
    # install as an update rather than a reinstall of the same thing.
    # int() because semver forbids a leading zero (a 09:05 build is 90500).
    version = f"1.{time.strftime('%Y%m%d')}.{int(time.strftime('%H%M%S'))}"
    ui = "vs-dark" if base_theme(p) == "Dark Modern" else "vs"
    package = {
        "name": VSIX_NAME,
        "displayName": "btweakz",
        "description": f"The box's btweakz scheme ({p.name}). Generated by btweakz.",
        "version": version,
        "publisher": VSIX_PUBLISHER,
        "engines": {"vscode": "^1.70.0"},
        "categories": ["Themes"],
        "contributes": {"themes": [{
            "id": VSIX_THEME_ID,
            "label": f"btweakz — {p.name}",
            "uiTheme": ui,
            "path": "./themes/btweakz-color-theme.json",
        }]},
    }
    manifest = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011" xmlns:d="http://schemas.microsoft.com/developer/vsx-schema-design/2011">
  <Metadata>
    <Identity Language="en-US" Id="{VSIX_NAME}" Version="{version}" Publisher="{VSIX_PUBLISHER}" />
    <DisplayName>btweakz</DisplayName>
    <Description xml:space="preserve">{escape(package["description"])}</Description>
    <Tags>theme,color-theme</Tags>
    <Categories>Themes</Categories>
    <GalleryFlags>Public</GalleryFlags>
    <Properties>
      <Property Id="Microsoft.VisualStudio.Code.Engine" Value="^1.70.0" />
      <Property Id="Microsoft.VisualStudio.Code.ExtensionKind" Value="ui,workspace" />
    </Properties>
  </Metadata>
  <Installation>
    <InstallationTarget Id="Microsoft.VisualStudio.Code" />
  </Installation>
  <Dependencies />
  <Assets>
    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true" />
  </Assets>
</PackageManifest>
"""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CONTENT_TYPES)
        z.writestr("extension.vsixmanifest", manifest)
        z.writestr("extension/package.json", json.dumps(package, indent=2) + "\n")
        z.writestr("extension/themes/btweakz-color-theme.json",
                   json.dumps(color_theme(p), indent=2) + "\n")
    return buf.getvalue()
