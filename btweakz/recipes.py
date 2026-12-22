"""Recipes: an app's colours as text with blanks, plus where that text goes.

A recipe is a small TOML file (docs/recipes.md is the full description, written for whoever, or
whichever AI, is making one). Btweakz fills the blanks from the theme and writes the result:

    {{base0D}}          #7aa2f7     (any of base00..base0F, or `accent`)
    {{base0D|bare}}     7aa2f7
    {{base0D|rgb}}      122,162,247
    {{base0D|ansi}}     4           (the terminal's own colour number: see ansi() below)
    {{base0D|mix(base00, 0.3)}}     30% of the way from base0D to base00, as #rrggbb
    {{name}}            the theme's name, on one line

Kinds: `terminal` (a file on this computer), `copy` (text to copy or download, for an app
somewhere else) and `web` (CSS for some websites, or for a web app at the person's own address:
Btweakz wraps it in a userscript, see userscript() below).

A web recipe is CSS, and CSS can still reach out: `url()` loads things (and an attribute
selector like `input[value^="a"]` plus a background url can read a page out letter by letter).
So a web recipe may load nothing and may select on no attribute VALUE: no url(), @import,
@font-face, image-set(), no backslash escapes (they'd spell those words around the check), no
`[attr=…]`. What's left can only paint.

It's data, but where it lands is not always inert: a cmus theme is a list of cmus commands, and
cmus has `shell`. So a terminal recipe may only write its OWN file under ~/.config or
~/.local/share, never one Btweakz didn't write, never somewhere that runs things on login; it may
add ONE line to the app's own config so the app loads that file; and it reloads only through a
name on Btweakz's own list (RELOADS), never a command of its own.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .palette import Palette, nearest_xterm256, hex_to_rgb, rgb_to_hex

SHIPPED_DIR = Path(__file__).resolve().parent / "recipes"
USER_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "btweakz" / "recipes"
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "btweakz" / "recipes.json"
GOTTEN = STATE.parent / "recipes-gotten.json"     # ids added from the gallery: theirs, not ours to share

FORMAT = 1
KINDS = ("terminal", "copy", "web")
WEB_FILTERS = ("hex", "rgb")            # plus mix(); a browser has no use for ansi or bare
SLOTS = tuple(f"base0{c}" for c in "0123456789ABCDEF")
NAMES = SLOTS + ("accent", "name")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
BLANK_RE = re.compile(r"\{\{(.*?)\}\}")
MIX_RE = re.compile(r"^mix\(\s*(\w+)\s*,\s*([0-9]*\.?[0-9]+)\s*\)$")

# Where a terminal recipe may write: inside these, and nowhere under the ones after.
ALLOWED_ROOTS = (".config", ".local/share")
FORBIDDEN = (".config/autostart", ".config/systemd", ".config/environment.d", ".config/btweakz",
             ".config/fish", ".config/plasma-workspace", ".config/gtk-3.0", ".config/gtk-4.0",
             ".local/share/applications", ".local/share/btweakz", ".local/share/gnome-shell",
             ".local/share/dbus-1", ".local/share/nautilus", ".local/share/systemd",
             ".local/share/kservices5", ".local/share/flatpak")
FORBIDDEN_SUFFIXES = (".desktop", ".service", ".timer", ".sh", ".bash", ".zsh", ".fish", ".py",
                      ".so", ".js", ".lua", ".vim", ".el", ".conf.d")


# ---- reloads: names a recipe may ask for, and what Btweakz does for each

def _reload_cmus(path: Path) -> str:
    if not shutil.which("cmus-remote"):
        return ""
    r = subprocess.run(["cmus-remote", "-C", f"colorscheme {path.stem}"],
                       capture_output=True, text=True, timeout=5)
    return "cmus reloaded" if r.returncode == 0 else ""     # not running: it loads at next start


RELOADS = {"cmus": _reload_cmus}


class RecipeError(ValueError):
    pass


@dataclass
class Recipe:
    id: str
    name: str
    what: str
    kind: str
    template: str
    source: Path
    own: bool = False                 # in the person's own folder (added), not shipped
    by: str = ""
    commands: tuple[str, ...] = ()
    packages: dict = field(default_factory=dict)
    link: str | None = None
    path: str | None = None           # terminal: where the text goes ("~/...")
    hook_file: str | None = None      # terminal: the app's own config ...
    hook_line: str | None = None      # ... and the one line that makes it load our file
    reload: str | None = None         # a name from RELOADS
    filename: str | None = None       # copy: the download's name
    sites: tuple[str, ...] = ()       # web: where it applies; none = at the person's own address

    # ---- as an adapter: the apply chain treats a terminal recipe like any built-in part
    @property
    def NAME(self) -> str:
        return self.id

    def target(self) -> Path:
        return Path(os.path.expanduser(self.path))

    def targets(self, palette_name: str | None = None) -> list[Path]:
        return [self.target()] if self.kind == "terminal" else []

    def here(self) -> bool:
        return not self.commands or any(shutil.which(c) for c in self.commands)

    def apply(self, palette: Palette, dry_run: bool = False) -> dict:
        if self.kind == "web":
            return {"name": self.id, "skipped": "a web recipe: the websites part writes its script"}
        if self.kind != "terminal":
            return {"name": self.id, "skipped": "a copy recipe: nothing goes on this computer"}
        if not self.here():
            return {"name": self.id, "skipped": f"{self.name} isn't installed"}
        text = render(self, palette)
        dest = self.target()
        hook = Path(os.path.expanduser(self.hook_file)) if self.hook_file else None
        if dry_run:
            out = {"name": self.id, "would_write": [str(dest)], "preview": text}
            if hook:
                new, prior = _hooked(hook, self.hook_line)
                if new is not None:
                    out["would_add"] = f"{hook}: {self.hook_line}" + (f" (in place of {prior})" if prior else "")
            return out
        owned = _owned()
        if dest.exists() and str(dest) not in owned and dest.read_text(errors="replace") != text:
            return {"name": self.id, "skipped": f"{dest} is already there and Btweakz didn't write it; "
                                                "move it aside to let Btweakz theme " + self.name}
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
        owned[str(dest)] = self.id
        result = {"name": self.id, "wrote": [str(dest)]}
        if hook:
            new, prior = _hooked(hook, self.hook_line)
            if new is not None:
                hook.parent.mkdir(parents=True, exist_ok=True)
                hook.write_text(new)
                result["config_set"] = f"{hook}: {self.hook_line}" + (f" (was {prior})" if prior else "")
        _save_owned(owned)
        if self.reload:
            said = RELOADS[self.reload](dest)
            if said:
                result["note"] = said
        return result


# ---- reading

def _str(d: dict, key: str, required: bool = True) -> str | None:
    v = d.get(key)
    if v is None:
        if required:
            raise RecipeError(f"missing `{key}`")
        return None
    if not isinstance(v, str):
        raise RecipeError(f"`{key}` must be text")
    return v


def hidden(text: str) -> str | None:
    """The first character that would make the text read differently than it is: controls other
    than tab and newline, and invisible formatting (right-to-left overrides, zero-width marks)."""
    import unicodedata
    for i, ch in enumerate(text):
        if ch in "\n\t":
            continue
        if unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs", "Zl", "Zp"):
            line = text.count("\n", 0, i) + 1
            return f"U+{ord(ch):04X} on line {line}"
    return None


def parse(text: str, source: Path, own: bool = False) -> Recipe:
    """A recipe from its TOML, or RecipeError saying plainly what's wrong."""
    text = text.replace("\r\n", "\n")
    if h := hidden(text):
        raise RecipeError(f"it holds a hidden character ({h}); a recipe is plain text you can read")
    try:
        d = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise RecipeError(f"not valid TOML: {e}") from None
    if d.get("recipe") != FORMAT:
        raise RecipeError(f"the first line must be `recipe = {FORMAT}`")
    rid = _str(d, "id")
    if not ID_RE.match(rid):
        raise RecipeError("`id` must be lowercase letters, digits and dashes (like `cmus`)")
    kind = _str(d, "kind")
    if kind not in KINDS:
        raise RecipeError(f"`kind` must be one of: {', '.join(KINDS)}")
    known = {"recipe", "id", "name", "what", "kind", "by", "template", "commands", "packages", "link",
             "path", "hook", "reload", "filename", "sites"}
    extra = sorted(set(d) - known)
    if extra:
        raise RecipeError(f"unknown key(s): {', '.join(extra)}")
    commands = d.get("commands", [])
    if not (isinstance(commands, list) and all(isinstance(c, str) for c in commands)):
        raise RecipeError("`commands` must be a list of program names, like [\"cmus\"]")
    packages = d.get("packages", {})
    if not (isinstance(packages, dict) and set(packages) <= {"apt", "dnf"}
            and all(isinstance(v, str) and re.match(r"^[a-z0-9][a-z0-9+.-]*$", v) for v in packages.values())):
        raise RecipeError("`packages` may name an `apt` and/or `dnf` package, nothing else")
    r = Recipe(id=rid, name=_str(d, "name"), what=_str(d, "what"), kind=kind, template=_str(d, "template"),
               source=source, own=own, by=_str(d, "by", False) or "", commands=tuple(commands),
               packages=packages, link=_str(d, "link", False))
    for key in ("name", "what"):
        if "\n" in getattr(r, key) or not getattr(r, key).strip():
            raise RecipeError(f"`{key}` must be one line")
    for b in BLANK_RE.findall(r.template):
        _blank_ok(b)
        if kind == "web":
            _web_blank_ok(b)
    if kind != "web" and "sites" in d:
        raise RecipeError("`sites` is for web recipes")
    if kind == "web":
        for k in ("path", "hook", "reload", "filename", "commands", "packages"):
            if k in d:
                raise RecipeError(f"`{k}` isn't for web recipes")
        sites = d.get("sites", [])
        if not (isinstance(sites, list) and all(isinstance(x, str) for x in sites)) or len(sites) > 8:
            raise RecipeError("`sites` must be a list of up to 8 addresses, like [\"*.reddit.com\"]")
        from . import webapps
        try:
            r.sites = tuple(dict.fromkeys(webapps.normalise(x) for x in sites))
        except webapps.AddressError as e:
            raise RecipeError(f"in `sites`: {e}") from None
        if problem := css_problem(r.template):
            raise RecipeError(problem)
    elif kind == "terminal":
        r.path = _str(d, "path")
        _path_ok(r.path, "path")
        hook = d.get("hook")
        if hook is not None:
            if not (isinstance(hook, dict) and set(hook) == {"file", "line"}):
                raise RecipeError("`hook` must be { file = \"~/...\", line = \"...\" }")
            r.hook_file, r.hook_line = _str(hook, "file"), _str(hook, "line")
            _path_ok(r.hook_file, "hook.file", own_file=False)
            if "\n" in r.hook_line or "\r" in r.hook_line or not r.hook_line.strip():
                raise RecipeError("`hook.line` must be one line")
            _hook_line_ok(r.hook_line, r.path)
        r.reload = _str(d, "reload", False)
        if r.reload is not None and r.reload not in RELOADS:
            raise RecipeError(f"`reload` must be one of: {', '.join(RELOADS)} (or left out)")
        for k in ("filename",):
            if k in d:
                raise RecipeError(f"`{k}` is for copy recipes")
    else:
        r.filename = _str(d, "filename")
        if "/" in r.filename or r.filename.startswith("."):
            raise RecipeError("`filename` is a plain file name, like `btweakz.theme`")
        for k in ("path", "hook", "reload"):
            if k in d:
                raise RecipeError(f"`{k}` is for terminal recipes")
    return r


LITERAL = "'" * 3


def to_toml(r: Recipe) -> str:
    """The recipe written again from its checked values (the gallery keeps this, never what was sent).
    The template stays word for word: a multi-line literal string where it can be, so it reads as
    itself in the file; escaped otherwise."""
    q = lambda v: json.dumps(v, ensure_ascii=False)  # noqa: E731 — a valid TOML basic string
    lines = [f"recipe = {FORMAT}", f"id = {q(r.id)}", f"name = {q(r.name)}", f"what = {q(r.what)}",
             f"kind = {q(r.kind)}"]
    if r.by:
        lines.append(f"by = {q(r.by)}")
    if r.commands:
        lines.append(f"commands = [{', '.join(q(c) for c in r.commands)}]")
    if r.packages:
        lines.append("packages = { " + ", ".join(f"{k} = {q(v)}" for k, v in sorted(r.packages.items())) + " }")
    if r.link:
        lines.append(f"link = {q(r.link)}")
    if r.kind == "terminal":
        lines.append(f"path = {q(r.path)}")
        if r.hook_file:
            lines.append(f"hook = {{ file = {q(r.hook_file)}, line = {q(r.hook_line)} }}")
        if r.reload:
            lines.append(f"reload = {q(r.reload)}")
    elif r.kind == "web":
        if r.sites:
            lines.append(f"sites = [{', '.join(q(x) for x in r.sites)}]")
    else:
        lines.append(f"filename = {q(r.filename)}")
    head = "\n".join(lines) + "\n\n"
    t = r.template
    if LITERAL not in t and not t.endswith("'"):
        out = head + f"template = {LITERAL}\n{t}{LITERAL}\n"     # the newline after ''' isn't part of it
        try:
            if parse(out, r.source).template == t:
                return out
        except RecipeError:
            pass
    return head + f"template = {q(t)}\n"                       # never serve something that reads differently


def _blank_ok(blank: str) -> None:
    name, _, flt = (s.strip() for s in blank.partition("|"))
    if name not in NAMES:
        raise RecipeError(f"unknown blank {{{{{blank}}}}}: use base00..base0F, accent or name")
    if not flt:
        return
    if name == "name":
        raise RecipeError("{{name}} takes no filter")
    m = MIX_RE.match(flt)
    if m:
        if m.group(1) not in SLOTS + ("accent",) or not 0 <= float(m.group(2)) <= 1:
            raise RecipeError(f"in {{{{{blank}}}}}: mix(<base00..base0F or accent>, <0 to 1>)")
    elif flt not in ("hex", "bare", "rgb", "ansi"):
        raise RecipeError(f"unknown filter in {{{{{blank}}}}}: hex, bare, rgb, ansi or mix(slot, 0.3)")


def _web_blank_ok(blank: str) -> None:
    name, _, flt = (x.strip() for x in blank.partition("|"))
    if name == "name":
        raise RecipeError("{{name}} isn't for web recipes (it's CSS: colours only)")
    if flt and flt not in WEB_FILTERS and not MIX_RE.match(flt):
        raise RecipeError(f"in {{{{{blank}}}}}: a web recipe takes hex, rgb or mix(slot, 0.3)")


_CSS_BANNED = [
    (re.compile(r"\\"), "a backslash (CSS escapes could spell url( past this check)"),
    (re.compile(r"url\s*\(", re.I), "url( (a web recipe may load nothing)"),
    (re.compile(r"@import", re.I), "@import (a web recipe may load nothing)"),
    (re.compile(r"@font-face", re.I), "@font-face (a web recipe may load nothing)"),
    (re.compile(r"@namespace", re.I), "@namespace"),
    (re.compile(r"\b(?:-webkit-)?image(?:-set)?\s*\(", re.I), "image( / image-set( (they load pictures)"),
    (re.compile(r"\bsrc\s*\(", re.I), "src( (it loads things)"),
    (re.compile(r"expression\s*\(|-moz-binding|behavior\s*:", re.I), "an old browser's way to run code"),
    (re.compile(r"\[[^\]]*[~|^$*]?=", re.S), "an attribute value in a selector, like [value^=\"a\"] "
                                             "(with a picture, that reads the page); [hidden] alone is fine"),
    (re.compile(r"<"), "a < (CSS has no use for it)"),
]


def css_problem(css: str) -> str | None:
    """Why this CSS can't be a web recipe, or None. It must only paint: load nothing, read nothing."""
    for rx, why in _CSS_BANNED:
        m = rx.search(css)
        if m:
            line = css.count("\n", 0, m.start()) + 1
            return f"line {line} of the template has {why}"
    return None


# The words an app's config uses to load another file. A hook line is one of these and the
# recipe's own file, nothing else (see _hook_line_ok).
LOAD_WORDS = ("source", "source-file", "include", "import", "@import", "%include",
              "colorscheme", "theme", "config-file", "include-file")
_HOOK = re.compile(r"(?P<word>[@%]?[A-Za-z][A-Za-z_-]*)(?:\s+-q)?\s*(?:=\s*|\s+)"
                   r"(?P<q>[\"']?)(?P<arg>[A-Za-z0-9._/~+-]+)(?P=q)(?P<semi>;?)")


def _hook_line_ok(line: str, own_path: str) -> None:
    """A hook line may only make the app LOAD the recipe's own file.

    Security (private report R3, 2026-12-15): the hook file is the app's own config, and many
    of those run what they read (tmux `run-shell`, vim `!`, sway/i3/hyprland `exec`). "One line"
    alone let a recipe add `run-shell "…"` to tmux.conf. So the line is: a load word from
    LOAD_WORDS, then the recipe's own file (its path, its file name, or its bare name, as in
    cmus's `colorscheme btweakz`), optionally quoted. No other words, no $ ` ; | & ( ! or spaces
    inside the name. `@import` may end with `;` (CSS)."""
    m = _HOOK.fullmatch(line.strip())
    bad = ("`hook.line` may only load the recipe's own file, like `source-file " + own_path
           + "` or `colorscheme " + Path(own_path).stem + "`")
    if not m or m.group("word").lower() not in LOAD_WORDS:
        raise RecipeError(bad)
    if m.group("semi") and m.group("word").lower() != "@import":
        raise RecipeError(bad)
    own = Path(own_path)
    if m.group("arg") not in (own_path, os.path.expanduser(own_path), own.name, own.stem):
        raise RecipeError(bad + f" (it names {m.group('arg')}, not {own_path})")


def _path_ok(p: str, key: str, own_file: bool = True) -> None:
    if not p.startswith("~/") or ".." in Path(p).parts or "\\" in p:
        raise RecipeError(f"`{key}` must start with ~/ (and contain no ..)")
    rel = p[2:]
    if not any(rel.startswith(root + "/") for root in ALLOWED_ROOTS):
        raise RecipeError(f"`{key}` must be under ~/.config/ or ~/.local/share/")
    if any(rel == f or rel.startswith(f + "/") for f in FORBIDDEN):
        raise RecipeError(f"`{key}`: Btweakz won't write there (things in it run, or it's Btweakz's own)")
    if own_file and Path(rel).suffix.lower() in FORBIDDEN_SUFFIXES:
        raise RecipeError(f"`{key}`: a {Path(rel).suffix} file is a program, not colours")


def _load(path: Path, own: bool) -> Recipe | None:
    try:
        return parse(path.read_text(), path, own)
    except (OSError, RecipeError):
        return None        # `btweakz recipe check` says why; the chain just leaves it out


def all_recipes() -> list[Recipe]:
    """Shipped and added, the person's winning on a shared id."""
    found = {}
    for d, own in ((SHIPPED_DIR, False), (USER_DIR, True)):
        for p in sorted(d.glob("*.toml")):
            r = _load(p, own)
            if r:
                found[r.id] = r
    return [found[k] for k in sorted(found)]


def shipped() -> list[Recipe]:
    """Only the ones that come with Btweakz (the gallery's shelf: never this computer's own)."""
    return [r for r in (_load(p, False) for p in sorted(SHIPPED_DIR.glob("*.toml"))) if r]


def how_elsewhere(r: Recipe) -> str:
    """One line for someone using a recipe's text on a computer without Btweakz."""
    if r.kind == "copy":
        return r.what
    if r.kind == "web":
        where = ", ".join(x.removeprefix("https://") for x in r.sites) or f"your own {r.name}"
        return f"Paste it into a user-CSS extension such as Stylus, for {where}."
    out = f"Save it as {r.path}"
    if r.hook_file:
        out += f", then add the line {r.hook_line} to {r.hook_file}"
    return out + "."


def download_name(r: Recipe) -> str:
    if r.kind == "web":
        return f"btweakz-{r.id}.css"
    return r.filename if r.kind == "copy" else Path(r.path).name


def find(rid: str) -> Recipe | None:
    return next((r for r in all_recipes() if r.id == rid), None)


# ---- filling the blanks

def ansi(p: Palette, hex_color: str) -> int:
    """The terminal's own number for a colour: 0..15 where the theme painted it there (Btweakz
    sets those in Ghostty), else the nearest of the terminal's fixed 256."""
    h = hex_color.lower()
    for i, c in enumerate(p.ansi()):
        if c.lower() == h:
            return i
    return nearest_xterm256(h)


def _colour(p: Palette, name: str) -> str:
    if name == "accent":
        from .exporters.dash import pick_accent
        return pick_accent(p)
    return p.hex(name)


def _fill(p: Palette, blank: str) -> str:
    name, _, flt = (s.strip() for s in blank.partition("|"))
    if name == "name":
        return re.sub(r"[\x00-\x1f\x7f]", " ", p.name).strip()   # one line, always
    h = _colour(p, name)
    m = MIX_RE.match(flt)
    if m:
        a, b, t = hex_to_rgb(h), hex_to_rgb(_colour(p, m.group(1))), float(m.group(2))
        return rgb_to_hex(*(round(x + (y - x) * t) for x, y in zip(a, b)))
    if flt == "bare":
        return h.lstrip("#")
    if flt == "rgb":
        return ",".join(str(v) for v in hex_to_rgb(h))
    if flt == "ansi":
        return str(ansi(p, h))
    return h


def render(r: Recipe, p: Palette) -> str:
    text = BLANK_RE.sub(lambda m: _fill(p, m.group(1)), r.template)
    return text if text.endswith("\n") else text + "\n"


# ---- what Btweakz wrote, so it never overwrites anything it didn't

def _owned() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _save_owned(d: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(d, indent=1, sort_keys=True))


_TOML_TABLE = re.compile(r"\s*\[")
_TOML_KEY = re.compile(r"\s*([A-Za-z0-9_-]+)\s*=")


def _hooked(path: Path, line: str) -> tuple[str | None, str | None]:
    """The hook file's text with the hook line in it, and the line it replaced; (None, None)
    when the line is already there.

    Most configs take the line added at the end. A TOML config can't: a key may appear only
    once (leaf ignores its WHOLE config over a second `theme =`, with no error), and a line
    after a `[table]` header belongs to that table. So in a .toml file the line replaces a
    top-level line setting the same key, or goes in above the first table."""
    try:
        before = path.read_text(errors="replace")
    except OSError:
        before = ""
    lines = before.splitlines()
    if any(l.strip() == line.strip() for l in lines):
        return None, None
    key = _TOML_KEY.match(line)
    if path.suffix.lower() == ".toml" and key:
        for i, l in enumerate(lines):
            if _TOML_TABLE.match(l):
                lines.insert(i, line)
                return "\n".join(lines) + "\n", None
            m = _TOML_KEY.match(l)
            if m and m.group(1) == key.group(1):
                lines[i] = line
                return "\n".join(lines) + "\n", l.strip()
    sep = "" if not before or before.endswith("\n") else "\n"
    return before + sep + line + "\n", None


# ---- adding and removing the person's own

def check(path: Path) -> Recipe:
    """Parse a recipe file, or raise RecipeError saying what's wrong."""
    try:
        text = path.read_text()
    except OSError as e:
        raise RecipeError(f"can't read it: {e}") from None
    return parse(text, path)


def builtin_clash(rid: str) -> bool:
    from . import adapters, webapps
    return rid in adapters.REGISTRY or any(s.id == rid for s in webapps.shipped())


def preview(r: Recipe, p: Palette) -> str:
    """What adding this recipe does, in words, for the ask before it's added."""
    lines = [f"{r.name}: {r.what}" + (f"  (by {r.by})" if r.by else "")]
    if r.kind == "terminal":
        lines.append(f"Writes {r.path} on every apply:")
    elif r.kind == "web":
        where = ", ".join(x.removeprefix("https://") for x in r.sites) or "your own address (you give it in Apps…)"
        lines.append(f"Adds a site script for {where}. In your browser it adds this CSS (colours only; "
                     "it can't load anything or read the page):")
    else:
        lines.append(f"Offers {r.filename} to copy or download:")
    lines += ["    " + l for l in render(r, p).splitlines()]
    if r.hook_file:
        lines.append(f"Adds this one line to {r.hook_file}, once:")
        lines.append(f"    {r.hook_line}")
    if r.reload:
        lines.append(f"Then reloads {r.reload} if it's running.")
    return "\n".join(lines)


def same_file(r: Recipe) -> Recipe | None:
    """Another recipe here that writes the same file (two would overwrite each other on every apply)."""
    if r.kind != "terminal":
        return None
    return next((o for o in all_recipes() if o.id != r.id and o.kind == "terminal"
                 and o.target() == r.target()), None)


def add(path: Path, from_gallery: bool | None = None) -> Path:
    """Copy a recipe into the person's folder. From the gallery (fetched into CACHE by fetch_link)
    it's remembered as gotten, so it isn't offered back to the gallery as theirs."""
    if from_gallery is None:
        from_gallery = Path(path).resolve().parent == CACHE.resolve()
    r = check(path)
    if builtin_clash(r.id):
        raise RecipeError(f"Btweakz already has a built-in `{r.id}`; give the recipe another id")
    if other := same_file(r):
        if other.own:
            raise RecipeError(f"the {other.name} recipe (`{other.id}`) already writes {r.path}; "
                              f"remove that one first (btweakz recipe remove {other.id})")
        raise RecipeError(f"the {other.name} recipe that comes with Btweakz already writes {r.path}; "
                          f"give this one the id `{other.id}` and it stands in for that one")
    USER_DIR.mkdir(parents=True, exist_ok=True)
    dest = USER_DIR / f"{r.id}.toml"
    shutil.copyfile(path, dest)
    gotten = _gotten()
    gotten.discard(r.id) if not from_gallery else gotten.add(r.id)
    _save_gotten(gotten)
    return dest


def _gotten() -> set[str]:
    try:
        return set(json.loads(GOTTEN.read_text()))
    except (OSError, ValueError, TypeError):
        return set()


def _save_gotten(ids: set[str]) -> None:
    GOTTEN.parent.mkdir(parents=True, exist_ok=True)
    GOTTEN.write_text(json.dumps(sorted(ids)))


def can_share(r: Recipe) -> bool:
    """Yours to share: added here by you (not one that ships, not one you got from the gallery)."""
    return r.own and r.id not in _gotten()


def remove(rid: str) -> list[str]:
    """Take away an added recipe and the file it wrote (never the hook line: that file is the app's)."""
    r = find(rid)
    if r is None or not r.own:
        raise RecipeError(f"no added recipe called `{rid}`" + (" (that one ships with Btweakz)" if r else ""))
    gone = [str(r.source)]
    r.source.unlink()
    gotten = _gotten()
    if rid in gotten:
        gotten.discard(rid)
        _save_gotten(gotten)
    owned = _owned()
    for f, who in list(owned.items()):
        if who == rid:
            Path(f).unlink(missing_ok=True)
            del owned[f]
            gone.append(f)
    _save_owned(owned)
    return gone


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


# ---- from the gallery: btweakz://recipe/<id> fetches r/<id>/<id>.toml, and nothing else

LINK_RE = re.compile(r"^btweakz://recipe/([a-z0-9][a-z0-9-]{0,40})/?$")
MAX_RECIPE = 64 * 1024
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "btweakz" / "opened"


def is_link(target: str) -> bool:
    return target.strip().startswith("btweakz://recipe/")


def fetch_link(link: str) -> Path:
    """Fetch a gallery recipe into the cache and return its path (to check, preview, then add)."""
    m = LINK_RE.match(link.strip())
    if not m:
        raise RecipeError("That Btweakz recipe link isn't one this version understands.")
    rid = m.group(1)
    from . import online
    try:
        data = online._fetch(f"r/{rid}/{rid}.toml", MAX_RECIPE, timeout=60)
    except online.ShareError as err:
        if "(404)" in str(err):
            raise RecipeError(f"The gallery has no recipe called '{rid}' any more.") from None
        raise RecipeError(str(err)) from None
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{rid}.recipe.toml"
    path.write_bytes(data)
    return path


def same_as_here(r: Recipe) -> bool:
    """This computer already has a recipe with that id and exactly that text."""
    here = find(r.id)
    try:
        return here is not None and here.source.read_text() == r.source.read_text()
    except OSError:
        return False


# ---- web recipes become site scripts

USERSCRIPT_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "btweakz" / "recipe-scripts"


def css_vars(template: str) -> str:
    """The template with each blank as a CSS variable the script sets from palette.js, so the
    script never changes per theme (a theme change shows on the next page load)."""
    def one(m) -> str:
        name, _, flt = (x.strip() for x in m.group(1).partition("|"))
        mx = MIX_RE.match(flt)
        if mx:
            pct = round(float(mx.group(2)) * 100, 2)
            return f"color-mix(in srgb, var(--btz-{name}) {100 - pct:g}%, var(--btz-{mx.group(1)}))"
        if flt == "rgb":
            return f"var(--btz-{name}-rgb)"
        return f"var(--btz-{name})"
    return BLANK_RE.sub(one, template)


def userscript(r: Recipe) -> str:
    """A web recipe as a site-script template, for webapps.py and the websites part to treat like
    any other: its own sites in @match, or the blank when it's for the person's own address."""
    from . import webapps
    match = [f"// @match        {webapps.match_pattern(x)}" for x in r.sites] or \
            [f"// @match        {webapps.MATCH_PLACEHOLDER}"]
    head = [
        "// ==UserScript==",
        f"// @name         Btweakz: {r.name}",
        "// @namespace    btweakz",
        "// @version      0",
        f"// @description  {r.what}",
        *match,
        "// @require      file://__BTWEAKZ_PALETTE_JS__",
        "// @run-at       document-start",
        "// @grant        none",
        "// ==/UserScript==",
    ]
    body = f"""
// Made by Btweakz from the {r.id} recipe{" by " + r.by if r.by else ""}. It adds CSS that paints
// with this computer's colours (palette.js above, rewritten on every apply), and nothing else.
(function () {{
  if (typeof BTWEAKZ_PALETTE === "undefined") return;
  var P = BTWEAKZ_PALETTE, css = {json.dumps(css_vars(r.template))};
  function hexrgb(h) {{ return [1, 3, 5].map(function (i) {{ return parseInt(h.substr(i, 2), 16); }}).join(", "); }}
  function paint(root) {{
    var c = Object.assign({{}}, P.colors, {{ accent: P.accent }});
    for (var k in c) {{
      root.style.setProperty("--btz-" + k, c[k]);
      root.style.setProperty("--btz-" + k + "-rgb", hexrgb(c[k]));
    }}
    var style = document.createElement("style");
    style.setAttribute("data-btz-recipe", {json.dumps(r.id)});
    style.textContent = css;
    (document.head || root).appendChild(style);
    // Added this early, the site's own stylesheets would come after it and win a tie. So once
    // they're in, it moves to the end (and again at load, for sites that add theirs late).
    function last() {{ (document.head || root).appendChild(style); }}
    document.addEventListener("DOMContentLoaded", last);
    window.addEventListener("load", last);
  }}
  if (document.documentElement) return paint(document.documentElement);
  new MutationObserver(function (_, obs) {{
    if (document.documentElement) {{ obs.disconnect(); paint(document.documentElement); }}
  }}).observe(document, {{ childList: true }});
}})();
"""
    return "\n".join(head) + "\n" + body


def write_userscripts() -> list[Path]:
    """Every web recipe's template, written where webapps.scripts() picks them up. Stale ones go."""
    USERSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
    keep = []
    for r in all_recipes():
        if r.kind != "web":
            continue
        f = USERSCRIPT_DIR / f"{r.id}.user.js"
        text = userscript(r)
        if not f.is_file() or f.read_text() != text:
            f.write_text(text)
        keep.append(f)
    for f in USERSCRIPT_DIR.glob("*.user.js"):
        if f not in keep:
            f.unlink()
    return keep
