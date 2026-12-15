"""Web apps: site scripts for apps people run at their OWN address (Nexterm, Cypht…).

A site script is a template in `btweakz/userscripts/` (shipped) or `~/.config/btweakz/userscripts/`
(the user's own; a same-named one replaces a shipped one). Most name their site in `@match`
(Reddit). A web app's template has a blank there instead:

    // @match        __BTWEAKZ_MATCH__

and the user says where theirs lives. Addresses are kept in `~/.config/btweakz/web-apps.toml`,
one list per script:

    nexterm = ["https://nerd.example.com"]

The `websites` adapter writes a web app's script only once it has an address, with one `@match`
line per address. The script's own text never changes per theme (the colours come from
palette.js), so a script is installed in the browser once per address change, not per apply.

Nothing here knows any particular app: a friend's template with the blank is a web app too.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

CONFIG_DIR = Path.home() / ".config" / "btweakz"
ADDRESSES = CONFIG_DIR / "web-apps.toml"
SHIPPED = Path(__file__).resolve().parent / "userscripts"
USER = CONFIG_DIR / "userscripts"
OUT_DIR = CONFIG_DIR / "websites"
MATCH_PLACEHOLDER = "__BTWEAKZ_MATCH__"

# Tampermonkey in the Chrome Web Store (and its beta), as a folder name in a profile's Extensions.
TAMPERMONKEY_IDS = ("dhdgffkkebhmkfjojejmpbldmpobfkfo", "gcalenpjmijncebpfijmoaglllgpjagf")
TAMPERMONKEY_LINK = ("https://chromewebstore.google.com/detail/tampermonkey/"
                     "dhdgffkkebhmkfjojejmpbldmpobfkfo")
BROWSER_DIRS = ("google-chrome", "google-chrome-beta", "chromium", "BraveSoftware/Brave-Browser",
                "microsoft-edge", "vivaldi")

_HEADER = re.compile(r"^//\s*@(\w+)\s+(.*?)\s*$", re.MULTILINE)
_MATCH_LINE = re.compile(r"^//\s*@match\s+" + MATCH_PLACEHOLDER + r"\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Script:
    id: str                 # file stem: nexterm.user.js -> nexterm
    path: Path              # the template
    name: str               # @name, less a leading "Btweakz: "
    what: str               # @description
    addressed: bool         # has the @match blank: needs the user's address
    site: str | None        # for a fixed-site script, the site it names (www.reddit.com)
    own: bool               # from the user's folder (or a recipe the person added)
    recipe: str | None = None   # made from a web recipe (recipes.py), by its id

    @property
    def out(self) -> Path:
        return OUT_DIR / f"btweakz-{self.path.name}"


def _read(path: Path, own: bool, recipe: str | None = None) -> Script:
    text = path.read_text()
    head = text.split("==/UserScript==", 1)[0]
    meta: dict[str, list[str]] = {}
    for k, v in _HEADER.findall(head):
        meta.setdefault(k, []).append(v)
    name = (meta.get("name") or [path.name])[0].removeprefix("Btweakz: ")
    matches = [m for m in meta.get("match", []) if m != MATCH_PLACEHOLDER]
    site = urlsplit(matches[0].replace("*.", "")).hostname if matches else None
    return Script(id=path.name.removesuffix(".user.js"), path=path, name=name,
                  what=(meta.get("description") or [""])[0], addressed=bool(_MATCH_LINE.search(head)),
                  site=site, own=own, recipe=recipe)


def scripts() -> list[Script]:
    """Every site script: shipped, then web recipes (recipes.py writes each as a template), then
    the user's own; a later one wins on a clash."""
    found: dict[str, Script] = {}
    if SHIPPED.is_dir():
        for f in sorted(SHIPPED.glob("*.user.js")):
            s = _read(f, False)
            found[s.id] = s
    from . import recipes
    try:
        made = recipes.write_userscripts()
    except OSError:
        made = []
    for f in made:
        r = recipes.find(f.name.removesuffix(".user.js"))
        if r is not None:
            s = _read(f, r.own, recipe=r.id)
            found[s.id] = s
    if USER.is_dir():
        for f in sorted(USER.glob("*.user.js")):
            s = _read(f, True)
            found[s.id] = s
    return list(found.values())


def shipped() -> list[Script]:
    """Only the scripts Btweakz ships (the gallery's: it must not see the builder's own)."""
    return [_read(f, False) for f in sorted(SHIPPED.glob("*.user.js"))] if SHIPPED.is_dir() else []


def find(script_id: str) -> Script | None:
    return next((s for s in scripts() if s.id == script_id), None)


def survey() -> list[dict]:
    """Every site script with its addresses, for the window and `btweakz webapps`."""
    where = addresses()
    return [{"id": s.id, "name": s.name, "what": s.what, "addressed": s.addressed, "site": s.site,
             "own": s.own, "recipe": s.recipe, "addresses": where.get(s.id, []),
             "script": str(s.out) if s.out.exists() else None} for s in scripts()]


# ---- addresses

def addresses(path: Path = ADDRESSES) -> dict[str, list[str]]:
    if not path.exists():
        return {}
    import tomllib
    try:
        data = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    out = {}
    for k, v in data.items():
        vals = [v] if isinstance(v, str) else v if isinstance(v, list) else []
        out[k] = [str(x) for x in vals if str(x).strip()]
    return out


class AddressError(ValueError):
    pass


def normalise(address: str) -> str:
    """'nerd.example.com' -> 'https://nerd.example.com'; keeps http://, a port and a path."""
    a = address.strip()
    if not a:
        raise AddressError("an empty address")
    if "://" not in a:
        a = "https://" + a
    # Checked as typed: a stray "*" or an escape in the host is a typo (and lands in a script).
    rest = a.split("://", 1)[1]
    rest = rest[2:] if rest.startswith("*.") else rest
    if re.search(r"""[*%\s"'<>\\]""", rest.split("/", 1)[0]):
        raise AddressError(f"'{address}' doesn't look like a web address")
    parts = urlsplit(a)
    try:
        port = parts.port
    except ValueError:
        raise AddressError(f"'{address}' has a port that isn't a number") from None
    host = parts.hostname or ""
    # `*.example.com` covers every subdomain (Tampermonkey's own wildcard); nothing wider.
    if host.startswith("*."):
        host = host[2:]
        if "*" in host or "." not in host:
            raise AddressError(f"'{address}': a wildcard goes first, before a real domain (*.example.com)")
    # A bare word is a typo, not a site; a LAN name with a port (boxxybox:6989) is fine.
    if (parts.scheme not in ("http", "https") or not host or " " in a or "*" in host
            or not ("." in host or ":" in host or port or host == "localhost")):
        raise AddressError(f"'{address}' doesn't look like a web address")
    path = parts.path.rstrip("/")
    return f"{parts.scheme}://{parts.netloc}{path}"


def match_pattern(address: str) -> str:
    return normalise(address) + "/*"


def set_addresses(script_id: str, new: list[str], path: Path = ADDRESSES) -> list[str]:
    """Replace one script's addresses (none = forget them). Returns them, tidied."""
    tidy = []
    for a in new:
        for piece in re.split(r"[\s,]+", a):
            if piece and normalise(piece) not in tidy:
                tidy.append(normalise(piece))
    data = addresses(path)
    if tidy:
        data[script_id] = tidy
    else:
        data.pop(script_id, None)
    lines = ["# Where your own copy of each web app lives. Btweakz writes that app's site script",
             "# for these addresses. Edit here, or in the window's Apps page; then apply a theme.",
             ""]
    for k in sorted(data):
        quoted = ", ".join('"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' for v in data[k])
        lines.append(f'{k} = [{quoted}]')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return tidy


def render(script: Script, text: str, where: list[str]) -> str | None:
    """A web app's template with its @match lines filled in; None when it has no address yet.
    Fixed-site templates pass through."""
    if not script.addressed:
        return text
    if not where:
        return None
    lines = "\n".join(f"// @match        {match_pattern(a)}" for a in where)
    return _MATCH_LINE.sub(lambda _: lines, text, count=1)


# ---- the browser

def tampermonkey() -> bool | None:
    """Is Tampermonkey in a Chromium-family browser here? None when there's no such browser."""
    roots = [Path.home() / ".config" / d for d in BROWSER_DIRS]
    roots = [r for r in roots if r.is_dir()]
    if not roots:
        return None
    for r in roots:
        for profile in r.iterdir():
            ext = profile / "Extensions"
            if ext.is_dir() and any((ext / i).is_dir() for i in TAMPERMONKEY_IDS):
                return True
    return False


def open_in_browser(path: Path) -> str:
    """Open a written script in the default web browser, where Tampermonkey offers Install.
    Returns the browser's name. Not xdg-open: that hands a .js file to a text editor."""
    uri = path.as_uri()
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        app = Gio.AppInfo.get_default_for_uri_scheme("https")
        if app is not None and app.launch_uris([uri], None):
            return app.get_display_name()
    except Exception:  # no PyGObject, or the launch failed: try a browser by name
        pass
    for cmd in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if shutil.which(cmd):
            subprocess.Popen([cmd, uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return cmd
    raise OSError(f"no web browser found; open {uri} in yours")
