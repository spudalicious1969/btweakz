from . import (active, aerc, android_messages, background, btop, chrome, dash_to_panel, discord, fastfetch, firefox, gdm, ghostty, gnome_accent, high_tide,
               marktext, openbar, papirus, shell_theme, spotify, tidal, tmux, weechat,
               startpage, vscode, websites, windows_terminal, yazi)

REGISTRY = {
    "ghostty": ghostty,
    # No-ops with a skip note on a box without Windows Terminal, same as papirus
    # without the icon theme installed — so it's safe to leave registered.
    "windows-terminal": windows_terminal,
    "btop": btop,
    "yazi": yazi,
    "weechat": weechat,
    "tmux": tmux,
    "aerc": aerc,
    "background": background,
    # An unpacked theme Chrome loads once; each apply rewrites it, Chrome reloads it.
    "chrome": chrome,
    # A stylesheet in each Firefox profile (read when Firefox starts), and Dash as its new tab once
    # `btweakz firefox-tab on` has been run. Skips without a Firefox profile.
    "firefox": firefox,
    # GNOME top bar, dock and menus via dconf; also switches off Open Bar's own
    # wallpaper auto-theme so the two can't fight. Skips without the extension.
    "openbar": openbar,
    # GNOME's accent-color preset (nearest by hue) + the exact accent for GTK4 apps via
    # ~/.config/gtk-4.0/gtk.css. Leaves a hand-written gtk.css alone. Skips off GNOME.
    "gnome-accent": gnome_accent,
    # The one bottom bar that replaced Dash to Dock + Open Bar (2026-12-11): colour only,
    # live dconf. Skips without the extension.
    "dash-to-panel": dash_to_panel,
    # Menus, quick settings, notifications, dialogs: the stock shell theme with its greys mapped
    # onto the palette, loaded by User Themes from ~/.local/share/themes/btweakz. No sudo. Skips
    # without User Themes.
    "shell-theme": shell_theme,
    # A theme file for Vesktop, Vencord and the like, where one is already here. Never installs one.
    "discord": discord,
    # A theme file for TIDAL Hi-Fi, which takes themes by design. Skips where it has never run.
    "tidal": tidal,
    # A gtk.css only High Tide reads (read at its start). Skips without the Flatpak.
    "high-tide": high_tide,
    # The stylesheet Android Messages (Google Messages in a window) reads. Skips where it has never run.
    "android-messages": android_messages,
    # A Spicetify theme, for a Spotify somebody already patches with it. Never installs Spicetify.
    "spotify": spotify,
    # Installs the btweakz .vsix and selects it.
    # Skips without the `code` CLI.
    "vscode": vscode,
    # Writes the palette into MarkText's customCss preference (0.24+). Skips if MarkText never ran.
    "marktext": marktext,
    # The GDM login screen: Yaru's greeter rebuilt in the palette with the theme's wallpaper,
    # installed through Ubuntu's gdm-theme.gresource alternative (sudo). Shows at the next
    # login screen. Skips off GDM.
    "gdm": gdm,
    "papirus": papirus,
    "fastfetch": fastfetch,
    # palette.js + site userscripts (btweakz/userscripts/, ~/.config/btweakz/userscripts/; web
    # apps get their addresses from webapps.py). The browser does the theming, per computer.
    "websites": websites,
    # Dash as Chrome's new-tab page, in this palette (an unpacked extension, loaded once).
    # Skips without Chrome or Chromium.
    "start-page": startpage,
    # Last on purpose: only a theme that got through the chain counts as active.
    "active": active,
}


def _recipes() -> dict:
    """Terminal recipes (btweakz/recipes.py) join the chain as parts of their own, before
    `active`. A built-in of the same name wins."""
    from .. import recipes
    return {r.id: r for r in recipes.all_recipes() if r.kind == "terminal" and r.id not in REGISTRY}


def available():
    names = [n for n in REGISTRY if n != "active"]
    return names + list(_recipes()) + ["active"]


def get(name):
    return REGISTRY.get(name) or _recipes().get(name)
