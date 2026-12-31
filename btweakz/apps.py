"""The apps Btweakz can theme: what each one is, whether it's here, and how to get it.

The window's Apps page and `btweakz apps` both read this. Installing goes through the system's own
package manager via admin.run() (one password prompt per install); an app the distro doesn't
carry gets a link to its own install page instead. None of these is a dependency: Btweakz themes
what it finds and skips the rest. After an install, the current theme goes onto the new app.
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import admin

EXT_ROOTS = [Path.home() / ".local/share/gnome-shell/extensions", Path("/usr/share/gnome-shell/extensions")]
ICON_ROOTS = [Path.home() / ".local/share/icons", Path.home() / ".icons", Path("/usr/share/icons")]


@dataclass(frozen=True)
class App:
    id: str
    name: str
    what: str
    group: str
    adapter: str | None = None            # the part that themes it, applied right after an install
    commands: tuple[str, ...] = ()        # any of these on PATH means it's here
    extension: str | None = None          # a GNOME Shell extension's uuid
    packages: dict = field(default_factory=dict)   # "apt" / "dnf" -> package name
    link: str | None = None               # its own install page, where there's no package


GROUPS = ("The desktop", "The terminal", "Other apps")

# Packages that a distro carries only in an add-on repository it doesn't turn on by itself. Btweakz
# never adds a repository to someone's computer: it says where the package lives, and if the install
# can't find it, says how to turn that repository on. Keyed by (package manager, package).
ADDON_REPOS = {
    ("dnf", "cmus"): ("RPM Fusion", "https://rpmfusion.org/Configuration"),
}

APPS = [
    App("user-themes", "User Themes", "Lets Btweakz colour the top bar's menus, quick settings and "
        "notifications.", "The desktop", "shell-theme",
        extension="user-theme@gnome-shell-extensions.gcampax.github.com",
        packages={"apt": "gnome-shell-extension-user-theme", "dnf": "gnome-shell-extension-user-theme"}),
    App("dash-to-panel", "Dash to Panel", "One bar for your apps, windows and clock, coloured to match.",
        "The desktop", "dash-to-panel", extension="dash-to-panel@jderose9.github.com",
        packages={"dnf": "gnome-shell-extension-dash-to-panel"},
        link="https://extensions.gnome.org/extension/1160/dash-to-panel/"),
    App("openbar", "Open Bar", "Colours the top bar and the dock.", "The desktop", "openbar",
        extension="openbar@neuromorph", link="https://extensions.gnome.org/extension/6580/open-bar/"),
    App("papirus", "Papirus icons", "An icon set whose folders can take your theme's colour.",
        "The desktop", "papirus",
        packages={"apt": "papirus-icon-theme", "dnf": "papirus-icon-theme"},
        link="https://github.com/PapirusDevelopmentTeam/papirus-icon-theme#installation"),
    App("papirus-folders", "papirus-folders", "The small tool that recolours Papirus's folders. "
        "Needs Papirus icons too.", "The desktop", "papirus", commands=("papirus-folders",),
        link="https://github.com/PapirusDevelopmentTeam/papirus-folders#installation"),

    App("ghostty", "Ghostty", "A fast terminal. Everything below looks its best in it.", "The terminal",
        "ghostty", commands=("ghostty",), packages={"apt": "ghostty"},
        link="https://ghostty.org/docs/install/binary"),
    App("nerd-font", "A Nerd Font", "Gives tmux its rounded tabs and yazi its file icons. "
        "Ghostty has one built in; other terminals need one.", "The terminal",
        link="https://www.nerdfonts.com/font-downloads"),
    App("tmux", "tmux", "Tabs and split panes inside the terminal.", "The terminal", "tmux",
        commands=("tmux",), packages={"apt": "tmux", "dnf": "tmux"}),
    App("btop", "btop", "What your computer is busy with, as live graphs.", "The terminal", "btop",
        commands=("btop",), packages={"apt": "btop", "dnf": "btop"}),
    App("yazi", "yazi", "A file manager in the terminal, with previews.", "The terminal", "yazi",
        commands=("yazi",), link="https://yazi-rs.github.io/docs/installation"),
    App("weechat", "WeeChat", "Chat (IRC) in the terminal.", "The terminal", "weechat",
        commands=("weechat",), packages={"apt": "weechat", "dnf": "weechat"}),
    App("aerc", "aerc", "Email in the terminal.", "The terminal", "aerc",
        commands=("aerc",), packages={"apt": "aerc", "dnf": "aerc"}),
    App("fastfetch", "fastfetch", "Your computer's logo and details, in your colours.", "The terminal",
        "fastfetch", commands=("fastfetch",), packages={"apt": "fastfetch", "dnf": "fastfetch"}),

    App("chrome", "Chrome or Chromium", "Gets a browser theme, and runs the website userscripts.",
        "Other apps", "chrome",
        commands=("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"),
        packages={"dnf": "chromium"}, link="https://www.google.com/chrome/"),
    App("start-page", "Dash, the start page", "Your new tab in Chrome or Chromium: circles for your "
        "links, a clock and search, in your theme, or a homepage you chose (Your new tab, above). "
        "Load ~/.config/btweakz/start-page once (see README).",
        "Other apps", "start-page",
        commands=("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"),
        packages={"dnf": "chromium"}, link="https://www.google.com/chrome/"),
    App("firefox", "Firefox", "Your theme on the whole window. For Dash in its new tab, use the switch under "
        "Your new tab, above.", "Other apps", "firefox", commands=("firefox",),
        packages={"dnf": "firefox"}, link="https://www.firefox.com/"),
    App("vscode", "VS Code", "A code editor; Btweakz installs a theme called Btweakz into it.",
        "Other apps", "vscode", commands=("code",), link="https://code.visualstudio.com/download"),
    App("marktext", "MarkText", "A writing app for Markdown.", "Other apps", "marktext",
        commands=("marktext",), link="https://github.com/marktext/marktext/releases/latest"),
    App("tidal", "TIDAL Hi-Fi", "A desktop app for Tidal. Pick btweakz once in its settings, under Theming.",
        "Other apps", "tidal",
        commands=("tidal-hifi", "/var/lib/flatpak/exports/bin/com.mastermindzh.tidal-hifi",
                  str(Path.home() / ".local/share/flatpak/exports/bin/com.mastermindzh.tidal-hifi")),
        link="https://flathub.org/apps/com.mastermindzh.tidal-hifi"),
    App("high-tide", "High Tide", "A GNOME app for Tidal that can play on Chromecast and DLNA speakers. After a "
        "theme change, close it and open it again.", "Other apps", "high-tide",
        commands=("/var/lib/flatpak/exports/bin/io.github.nokse22.high-tide",
                  str(Path.home() / ".local/share/flatpak/exports/bin/io.github.nokse22.high-tide")),
        link="https://flathub.org/apps/io.github.nokse22.high-tide"),
    App("android-messages", "Android Messages", "Google Messages in a window of its own, for texting from an Android phone. "
        "In the app, switch on Settings, Custom Stylesheet, Enable Custom Stylesheet, once.", "Other apps", "android-messages",
        commands=("/var/lib/flatpak/exports/bin/io.github.OrangeDrangon.android-messages-desktop",
                  str(Path.home() / ".local/share/flatpak/exports/bin/io.github.OrangeDrangon.android-messages-desktop")),
        link="https://flathub.org/apps/io.github.OrangeDrangon.android-messages-desktop"),
    App("spotify", "Spotify", "The desktop app, through a separate tool called Spicetify. Spicetify changes "
        "Spotify's own files, which Spotify doesn't support, so getting it is up to you. Then Turn on, here.",
        "Other apps", "spotify", link="https://spicetify.app/docs/getting-started"),
]


def all_apps() -> list[App]:
    """The built-in list, then each terminal recipe as an ordinary row (Brent, 2026-12-15: nobody
    needs to know which is which)."""
    from . import recipes
    known = {a.id for a in APPS}
    extra = [App(r.id, r.name, r.what, "The terminal", r.id, commands=r.commands,
                 packages=dict(r.packages), link=r.link)
             for r in recipes.all_recipes() if r.kind == "terminal" and r.id not in known]
    return APPS + extra


def find(app_id: str) -> App | None:
    return next((a for a in all_apps() if a.id == app_id), None)


# ---- this computer

def system() -> str | None:
    """Which package manager installs things here: "apt", "dnf" or None."""
    forced = os.environ.get("BTWEAKZ_PACKAGES")          # for testing the other distro's page
    if forced in ("apt", "dnf", "none"):
        return None if forced == "none" else forced
    if shutil.which("apt-get"):
        return "apt"
    if shutil.which("dnf"):
        return "dnf"
    return None


def enabled_extensions() -> list[str]:
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = out.removeprefix("@as ")
    try:
        return list(ast.literal_eval(out)) if out else []
    except (ValueError, SyntaxError):
        return []


def _shell_knows(uuid: str) -> bool | None:
    """Has the running GNOME Shell loaded this extension? None when there's no shell to ask."""
    if not shutil.which("gnome-extensions"):
        return None
    try:
        r = subprocess.run(["gnome-extensions", "info", uuid], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode == 0:
        return True
    said = (r.stderr + r.stdout).lower()
    return False if "doesn't exist" in said or "does not exist" in said else None


def _has_papirus() -> bool:
    return any((root / "Papirus").is_dir() for root in ICON_ROOTS)


def _has_nerd_font() -> bool:
    if not shutil.which("fc-list"):
        return False
    try:
        out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return "nerd font" in out.lower()


def state(app: App, enabled: list[str] | None = None) -> str:
    """here | off (installed but not on: an extension, or Spotify's theme) | next-login | missing."""
    if app.extension:
        if not any((root / app.extension).is_dir() for root in EXT_ROOTS):
            return "missing"
        on = app.extension in (enabled if enabled is not None else enabled_extensions())
        if not on:
            return "off"
        return "next-login" if _shell_knows(app.extension) is False else "here"
    if app.id == "spotify":
        from .adapters import spotify
        return spotify.state()
    if app.id == "papirus":
        return "here" if _has_papirus() else "missing"
    if app.id == "nerd-font":
        return "here" if _has_nerd_font() else "missing"
    return "here" if any(shutil.which(c) for c in app.commands) else "missing"


def how(app: App, pm: str | None = None) -> str:
    """install (a package here) | link (its own page) | none."""
    pm = system() if pm is None else pm
    if pm and pm in app.packages:
        return "install"
    return "link" if app.link else "none"


def command(app: App, pm: str | None = None) -> str | None:
    """What Install runs, as someone would type it in a terminal."""
    pm = system() if pm is None else pm
    pkg = app.packages.get(pm or "")
    return f"sudo {pm} install {pkg}" if pkg else None


def needs_repo(app: App, pm: str | None = None) -> tuple[str, str] | None:
    """(name, how-to-turn-it-on page) when this computer's package lives in an add-on repository."""
    pm = system() if pm is None else pm
    return ADDON_REPOS.get((pm or "", app.packages.get(pm or "", "")))


_NOT_FOUND = ("No match for argument", "Unable to locate package", "has no installation candidate",
              "No package ", "No packages to install")


def survey() -> list[dict]:
    """Every app with its state on this computer, for the window and `btweakz apps`."""
    pm = system()
    enabled = enabled_extensions()
    return [{"id": a.id, "name": a.name, "what": a.what, "group": a.group, "state": state(a, enabled),
             "how": how(a, pm), "link": a.link, "package": a.packages.get(pm or ""), "command": command(a, pm),
             "needs": needs_repo(a, pm)} for a in all_apps()]


# ---- changes

class AppsError(RuntimeError):
    pass


def turn_on(app: App) -> bool:
    """Add an extension to GNOME's enabled list. True if the running shell switched it on now."""
    enabled = enabled_extensions()
    if app.extension not in enabled:
        enabled.append(app.extension)
        r = subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(enabled)],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            raise AppsError(f"Couldn't turn on {app.name}: {r.stderr.strip() or 'gsettings failed'}")
    if shutil.which("gnome-extensions"):
        r = subprocess.run(["gnome-extensions", "enable", app.extension], capture_output=True, timeout=10)
        return r.returncode == 0 and _shell_knows(app.extension) is True
    return False


def install(app: App) -> str:
    """Install one app with the system's package manager (one password prompt). Returns its output."""
    pm = system()
    pkg = app.packages.get(pm or "")
    if not pkg:
        where = f" Get it from {app.link}" if app.link else ""
        raise AppsError(f"{app.name} isn't in this system's software.{where}")
    if pm == "apt":
        script = ("export DEBIAN_FRONTEND=noninteractive\n"
                  "apt-get update -qq\n"
                  f"apt-get install -y -q {admin.q(pkg)}\n")
    else:
        script = f"dnf install -y {admin.q(pkg)}\n"
    try:
        return admin.run(script, f"Installing {app.name}", timeout=900)
    except admin.AdminError as e:
        if any(m in str(e) for m in _NOT_FOUND):
            repo = needs_repo(app, pm)
            if repo:
                raise AppsError(f"{app.name} lives in {repo[0]}, which isn't turned on here. "
                                f"Turn it on ({repo[1]}), then Install again.") from None
            where = f" Get it from {app.link}" if app.link else ""
            raise AppsError(f"{pkg} isn't in this computer's software sources.{where}") from None
        raise AppsError(str(e)) from None
