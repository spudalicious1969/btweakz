"""Homepages: a whole start page someone made, in HTML and CSS, wearing your theme.

Dash is the start page Btweakz ships (btweakz/startpage/). A homepage is the other kind: a page
someone built by hand, shared through the gallery, chosen in Btweakz as the new tab instead of
Dash. Brent's rules (2026-12-15): HTML and CSS ONLY, no JavaScript; PNG/JPG pictures; links fixed
in the page; read by Brent before the gallery serves it, like a recipe.

A homepage is a flat folder (or the same files from the gallery):
    index.html        required; its <title> is the homepage's name
    *.css             optional, linked from index.html
    *.png, *.jpg      optional pictures, used by <img src> or CSS url()

The theme arrives as CSS variables Btweakz puts on the page (docs/homepages.md): --btz-base00 …
--btz-base0F, --btz-accent, --btz-font-ui, --btz-font-mono, data-btz-mode="dark|light". Dash's
fonts (Bricolage Grotesque, Righteous, JetBrains Mono) are there too.

check() refuses anything that isn't plainly a page: script in any form, frames, plugins, forms
that post, links that run code, CSS that loads from anywhere but the folder. Installing adds a
Content-Security-Policy that allows scripts only from Btweakz itself and no network at all, so a
mistake here would still not run anything (MV3 also refuses inline script on extension pages).
"""
from __future__ import annotations

import html as html_mod
import io
import os
import re
import shutil
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

HOME_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "btweakz" / "homepages"
CHOICE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "btweakz" / "start-page.txt"

MAX_FILES = 40
MAX_TOTAL = 6 * 1024 * 1024
MAX_PICTURE = 4 * 1024 * 1024
MAX_TEXT = 256 * 1024
PICTURES = (".png", ".jpg", ".jpeg")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

# Tags a page may use. Anything else is refused by name (an allowlist: a new tag is never a gap).
TAGS = {
    "html", "head", "body", "title", "meta", "link", "style",
    "main", "header", "footer", "nav", "section", "article", "aside", "div", "span", "p", "a",
    "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd", "img", "figure",
    "figcaption", "strong", "em", "b", "i", "u", "s", "small", "mark", "br", "hr", "wbr",
    "blockquote", "q", "cite", "code", "pre", "kbd", "samp", "var", "time", "abbr", "sub", "sup",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption", "colgroup", "col",
    "form", "input", "button", "label", "fieldset", "legend", "details", "summary", "address",
}
GLOBAL_ATTRS = {"class", "id", "title", "lang", "dir", "hidden", "role", "style", "tabindex"}
TAG_ATTRS = {
    "a": {"href", "target", "rel"},
    "img": {"src", "alt", "width", "height", "loading", "decoding"},
    "meta": {"charset", "name", "content"},
    "link": {"rel", "href"},
    "form": {"action", "method", "target"},
    "input": {"type", "name", "placeholder", "value", "autofocus", "autocomplete", "aria-label",
              "required", "size", "maxlength"},
    "button": {"type"},
    "label": {"for"},
    "th": {"colspan", "rowspan", "scope"}, "td": {"colspan", "rowspan"},
    "col": {"span"}, "colgroup": {"span"},
    "time": {"datetime"}, "ol": {"start", "reversed", "type"},
    "details": {"open"}, "html": {"lang"}, "q": {"cite"}, "blockquote": {"cite"},
}
INPUT_TYPES = {"text", "search", "submit", "hidden"}
META_NAMES = {"description", "viewport", "color-scheme", "author"}

# CSS that would load or run something. url() is allowed only for the folder's own pictures,
# checked separately. A backslash is refused because CSS escapes could spell any of these.
_CSS_BANNED = [
    (re.compile(r"\\"), "a backslash (CSS escapes could spell things past this check)"),
    (re.compile(r"@import", re.I), "@import (a homepage loads nothing from elsewhere)"),
    (re.compile(r"@font-face", re.I), "@font-face (use Dash's fonts or the computer's own)"),
    (re.compile(r"@namespace", re.I), "@namespace"),
    (re.compile(r"\b(?:-webkit-)?image(?:-set)?\s*\(", re.I), "image( / image-set("),
    (re.compile(r"\bsrc\s*\(", re.I), "src("),
    (re.compile(r"expression\s*\(|-moz-binding|behavior\s*:|javascript\s*:", re.I),
     "an old browser's way to run code"),
    (re.compile(r"<"), "a < (CSS has no use for it)"),
]
_URL = re.compile(r"url\s*\(\s*([\"']?)([^\"')]*)\1\s*\)", re.I)


class HomepageError(ValueError):
    """The page can't be a homepage. str() lists every reason, one per line."""
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


@dataclass
class Homepage:
    id: str
    name: str
    files: dict = field(repr=False)      # file name -> bytes, exactly as checked
    folder: Path | None = None


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", s)).strip("-")[:40].strip("-") or "homepage"


def _clean_url(v: str) -> str:
    """What a browser would act on: control characters and whitespace removed, entities decoded
    (the parser already did that), lower case for the scheme check."""
    return re.sub(r"[\x00-\x20\x7f]", "", v or "")


def css_problems(css: str, pictures: set[str], where: str) -> list[str]:
    out = []
    for rx, why in _CSS_BANNED:
        m = rx.search(css)
        if m:
            out.append(f"{where}, line {css.count(chr(10), 0, m.start()) + 1}: {why}")
    for m in re.finditer(r"url\s*\(", css, re.I):
        u = _URL.match(css, m.start())
        name = u.group(2).strip() if u else ""
        if not u or name not in pictures:
            line = css.count("\n", 0, m.start()) + 1
            out.append(f"{where}, line {line}: url() may only name one of the page's own pictures "
                       f"({', '.join(sorted(pictures)) or 'it has none'})")
    return out


class _Checker(HTMLParser):
    def __init__(self, pictures: set[str], sheets: set[str]):
        super().__init__(convert_charrefs=True)
        self.pictures, self.sheets = pictures, sheets
        self.problems: list[str] = []
        self.stack: list[str] = []
        self.title = ""
        self.linked: set[str] = set()

    def bad(self, why: str) -> None:
        line, _ = self.getpos()
        msg = f"index.html, line {line}: {why}"
        if msg not in self.problems:
            self.problems.append(msg)

    def handle_starttag(self, tag, attrs):
        self._tag(tag, attrs)
        if tag not in ("br", "hr", "wbr", "img", "input", "meta", "link", "col"):
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self._tag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass

    def handle_data(self, data):
        if self.stack and self.stack[-1] == "style":
            self.problems += css_problems(data, self.pictures, f"index.html <style> (from line {self.getpos()[0]})")
        elif self.stack and self.stack[-1] == "title":
            self.title += data

    def handle_pi(self, data):
        self.bad("a processing instruction (<?…>)")

    def unknown_decl(self, data):
        self.bad("an unknown declaration (<![…]>)")

    def _tag(self, tag, attrs):
        if tag not in TAGS:
            self.bad(f"<{tag}> isn't allowed in a homepage (HTML and CSS only: no script, frames or plugins)")
            return
        raw = self.get_starttag_text() or ""
        if "<" in raw[1:] or ">" in raw[:-1]:
            # Python and a browser must agree where a tag ends (GHSA-7qch-gq94-gfp8)
            self.bad(f"<{tag}> has a < or > inside it; in an attribute, write &lt; or &gt; instead")
        allowed = GLOBAL_ATTRS | TAG_ATTRS.get(tag, set())
        a = {}
        for k, v in attrs:
            k = k.lower()
            if k.startswith("on"):
                self.bad(f"<{tag} {k}=…>: event handlers are JavaScript")
            elif k.startswith("aria-") or k.startswith("data-"):
                pass
            elif k not in allowed:
                self.bad(f"<{tag}> can't have {k}=")
            a[k] = v or ""
            if "javascript:" in _clean_url(v).lower() or "vbscript:" in _clean_url(v).lower():
                self.bad(f"<{tag} {k}=…> contains a javascript: address")
        if "style" in a:
            self.problems += css_problems(a["style"], self.pictures, f"index.html, line {self.getpos()[0]}, style=")
        if tag == "a" and "href" in a:
            href = _clean_url(a["href"]).lower()
            if not (href.startswith(("https://", "http://", "mailto:")) or href.startswith("#")):
                self.bad(f"a link to {a['href']!r}: links go to http(s):// or mailto: addresses (or #a-place-on-the-page)")
        if tag == "img":
            if a.get("src", "") not in self.pictures:
                self.bad(f"<img src={a.get('src', '')!r}>: a picture must be one of the page's own PNG/JPG files")
        if tag == "link":
            if a.get("rel", "").lower() != "stylesheet" or a.get("href", "") not in self.sheets:
                self.bad("<link> may only be rel=\"stylesheet\" to one of the page's own .css files")
            else:
                self.linked.add(a["href"])
        if tag == "meta":
            if "name" in a and a["name"].lower() not in META_NAMES:
                self.bad(f"<meta name={a['name']!r}> isn't one a homepage needs")
        if tag == "form":
            if a.get("method", "get").lower() != "get":
                self.bad("a <form> may only search (method=\"get\")")
            if not _clean_url(a.get("action", "")).lower().startswith("https://"):
                self.bad("a <form> must send its search to an https:// address")
        if tag == "input" and a.get("type", "text").lower() not in INPUT_TYPES:
            self.bad(f"<input type={a.get('type')!r}>: only text, search, submit and hidden")
        if tag in ("a", "form") and a.get("target", "_self").lower() not in ("_self", "_top", "_blank"):
            self.bad(f"<{tag} target=…> may be _self, _top or _blank")


def check_files(files: dict) -> Homepage:
    """Check a homepage given as {file name: bytes}. Raises HomepageError with every reason."""
    problems = []
    if "index.html" not in files:
        raise HomepageError(["there's no index.html"])
    if len(files) > MAX_FILES:
        problems.append(f"{len(files)} files; a homepage may have {MAX_FILES}")
    if sum(len(b) for b in files.values()) > MAX_TOTAL:
        problems.append(f"it's more than {MAX_TOTAL // 1024 // 1024} MB")
    pictures, sheets = set(), set()
    for name, data in files.items():
        ext = Path(name).suffix.lower()
        if not _NAME.match(name) or ".." in name:
            problems.append(f"{name!r}: file names are letters, numbers, dots, dashes and underscores, no folders")
        elif ext in PICTURES:
            if len(data) > MAX_PICTURE:
                problems.append(f"{name}: a picture may be {MAX_PICTURE // 1024 // 1024} MB")
            elif not _picture_ok(data, ext):
                problems.append(f"{name}: isn't a PNG or JPEG picture that opens")
            else:
                pictures.add(name)
        elif ext == ".css":
            sheets.add(name)
        elif name != "index.html":
            problems.append(f"{name}: a homepage holds only index.html, .css files and PNG/JPG pictures")
    texts = {}
    for name in ["index.html", *sorted(sheets)]:
        data = files[name]
        if len(data) > MAX_TEXT:
            problems.append(f"{name} is over {MAX_TEXT // 1024} KB")
            continue
        try:
            texts[name] = data.decode("utf-8")
        except UnicodeDecodeError:
            problems.append(f"{name} isn't UTF-8 text")
            continue
        if re.search(r"[‪-‮⁦-⁩​-‏﻿]", texts[name].lstrip("﻿")):
            problems.append(f"{name} has hidden direction or zero-width characters (they can make text "
                            "read differently from what it does)")
    for name in sorted(sheets):
        if name in texts:
            problems += css_problems(texts[name], pictures, name)
    name = "Homepage"
    if "index.html" in texts:
        problems += _raw_problems(texts["index.html"])
        c = _Checker(pictures, sheets)
        c.feed(texts["index.html"])
        c.close()
        problems += c.problems
        name = re.sub(r"\s+", " ", c.title).strip()[:60] or "Homepage"
        unused = sheets - c.linked
        if unused:
            problems.append(f"{', '.join(sorted(unused))}: not linked from index.html")
    if problems:
        raise HomepageError(problems)
    return Homepage(slugify(name), name, dict(files))


# The raw text, read without a parser. Python's HTMLParser and a browser disagree at the edges
# (`<!--><script>…-->` is one comment to Python and an empty comment then a script to Chrome), so
# these hold whatever any parser thinks: a homepage never contains these words as tags, anywhere,
# comments included, and its comments are plain.
_RAW_BANNED = re.compile(r"<\s*/?\s*(script|iframe|frame|frameset|object|embed|applet|svg|math|base|"
                         r"template|noscript|portal|xmp|plaintext|textarea|select|option)\b", re.I)


def _raw_problems(text: str) -> list[str]:
    out = []
    for m in _RAW_BANNED.finditer(text):
        out.append(f"index.html, line {text.count(chr(10), 0, m.start()) + 1}: <{m.group(1).lower()}> "
                   "isn't allowed in a homepage, not even inside a comment")
    for m in re.finditer(r"<!--", text):
        end = text.find("-->", m.end())
        body = text[m.end():end] if end >= 0 else text[m.end():]
        line = text.count("\n", 0, m.start()) + 1
        if end < 0 or body.startswith((">", "->")) or "--!>" in body or "<" in body or ">" in body:
            out.append(f"index.html, line {line}: comments must be plain <!-- words --> "
                       "(no < or > inside, and not <!--> or <!--->)")
    return out


def _picture_ok(data: bytes, ext: str) -> bool:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as im:
            fmt = im.format
            im.verify()
        return fmt == ("PNG" if ext == ".png" else "JPEG")
    except Exception:  # noqa: BLE001 — anything Pillow won't open is not a picture
        return False


def read_folder(folder: Path) -> dict:
    folder = Path(folder)
    if folder.is_file():
        raise HomepageError([f"{folder.name} is a file: give the folder it's in"])
    if not folder.is_dir():
        raise HomepageError([f"{folder}: no such folder"])
    files = {}
    for f in sorted(Path(folder).iterdir()):
        if f.name.startswith("."):
            continue                       # a .DS_Store or an editor's backup is not part of the page
        if f.is_dir():
            raise HomepageError([f"{f.name}/: a homepage is one flat folder (no folders inside)"])
        files[f.name] = f.read_bytes()
    return files


def check(folder: Path) -> Homepage:
    hp = check_files(read_folder(folder))
    hp.folder = Path(folder)
    return hp


# ---- the gallery ---------------------------------------------------------------------------------

LINK_RE = re.compile(r"^btweakz://homepage/([a-z0-9][a-z0-9-]{0,60})/?$")


def is_link(target: str) -> bool:
    return target.strip().startswith("btweakz://homepage/")


def from_zip(data: bytes) -> Homepage:
    """A homepage from the gallery's zip (flat, every member checked before anything is kept)."""
    import zipfile
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise HomepageError(["the gallery's file isn't a zip"]) from None
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_TOTAL:
        raise HomepageError(["the gallery's file is bigger than a homepage may be"])
    files = {}
    for i in infos:
        files[i.filename] = z.read(i)      # a name with a folder in it is refused by check_files
    return check_files(files)


def fetch_link(link: str) -> Homepage:
    m = LINK_RE.match(link.strip())
    if not m:
        raise HomepageError(["That Btweakz homepage link isn't one this version understands."])
    key = m.group(1)
    from . import online
    try:
        data = online._fetch(f"h/{key}/{key}.zip", MAX_TOTAL + 64 * 1024, timeout=60)
    except online.ShareError as err:
        if "(404)" in str(err):
            raise HomepageError([f"The gallery has no homepage called '{key}' any more."]) from None
        raise HomepageError([str(err)]) from None
    hp = from_zip(data)
    hp.id = key
    return hp


def same_as_here(hp: Homepage) -> bool:
    here = find(hp.id)
    return here is not None and here.files == hp.files


def share(hp: Homepage, maker: str) -> dict:
    """Send a homepage to the gallery. Someone reads it before it's there with your name on it."""
    import base64
    from . import online
    if not maker.strip():
        raise online.ShareError("Say what name to show with it.")
    return online._post("/api/share-homepage", {
        "maker": maker, "files": {n: base64.b64encode(b).decode() for n, b in hp.files.items()}})


# ---- on this computer ---------------------------------------------------------------------------

def installed() -> list[Homepage]:
    out = []
    for d in sorted(HOME_DIR.iterdir()) if HOME_DIR.is_dir() else []:
        try:
            hp = check(d)
        except (HomepageError, OSError):
            continue                       # one that no longer passes is simply not offered
        hp.id = d.name
        out.append(hp)
    return out


def find(hid: str) -> Homepage | None:
    return next((h for h in installed() if h.id == hid), None)


def add(hp: Homepage, replace: bool = False) -> Path:
    """Save a checked homepage under its id. Refuses an id already there unless replace."""
    d = HOME_DIR / hp.id
    if d.exists() and not replace:
        raise HomepageError([f"there's already a homepage called {hp.id} (remove it first, or replace it)"])
    tmp = HOME_DIR / f".{hp.id}.new"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for name, data in hp.files.items():
        (tmp / name).write_bytes(data)
    if d.exists():
        shutil.rmtree(d)
    tmp.rename(d)
    return d


def remove(hid: str) -> None:
    d = HOME_DIR / hid
    if not d.is_dir():
        raise HomepageError([f"no homepage called {hid}"])
    shutil.rmtree(d)
    if current() == hid:
        use("dash")


def current() -> str:
    """'dash', or the id of the homepage this computer's new tab shows."""
    try:
        v = CHOICE.read_text().strip()
    except OSError:
        return "dash"
    return v if v == "dash" or (HOME_DIR / v / "index.html").is_file() else "dash"


def use(hid: str) -> None:
    if hid != "dash" and not (HOME_DIR / hid / "index.html").is_file():
        raise HomepageError([f"no homepage called {hid}"])
    CHOICE.parent.mkdir(parents=True, exist_ok=True)
    CHOICE.write_text(hid + "\n")


# ---- as the new tab ---------------------------------------------------------------------------

CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self'; "
       "font-src 'self'; base-uri 'self'; form-action https:; connect-src 'none'; object-src 'none'")
# As a file there's no 'self' for a <base>; the page's own files and what it may name are checked above.
FILE_CSP = CSP.replace("font-src 'self'", "font-src 'self' data:").replace("base-uri 'self'", "base-uri file:")


def as_new_tab(hp: Homepage, base: str) -> str:
    """The homepage's index.html as the start page's index.html: Btweakz's own head first (the
    policy, a <base> so its files resolve in `base`, Dash's fonts, the palette and the script
    that paints it), then the page exactly as checked."""
    head = ('<meta charset="utf-8">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'
            f'<base href="{html_mod.escape(base)}">\n'
            '<link rel="stylesheet" href="/fonts.css">\n'
            '<script src="/palette.js"></script>\n<script src="/btz.js"></script>\n')
    return _lead(head) + hp.files["index.html"].decode("utf-8")


def as_file_tab(hp: Homepage, base: str) -> str:
    """as_new_tab for Firefox, which opens the page as a file (adapters/firefox.py): there is no
    site root, so Btweakz's own files are named relative to `base`, and the fonts are inside
    fonts.css as data."""
    up = "../" * base.count("/")
    head = ('<meta charset="utf-8">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{FILE_CSP}">\n'
            f'<base href="{html_mod.escape(base)}">\n'
            f'<link rel="stylesheet" href="{up}fonts.css">\n'
            f'<script src="{up}palette.js"></script>\n<script src="{up}btz.js"></script>\n')
    return _lead(head) + hp.files["index.html"].decode("utf-8")


def _lead(head: str, html_attrs: str = "") -> str:
    """Btweakz's head goes in FRONT of the page, never spliced into it. Finding the page's <head>
    by text search (as this once did) can land inside an attribute value, e.g.
    <html lang='en<head>…'>, which put the policy in that attribute where the browser dropped it,
    and turned the rest of the value into real tags the checker had read as text (GHSA-7qch-gq94-gfp8,
    reproduced 2026-12-16). Leading with our own <html><head>, the browser builds the head from
    ours first; the page's own <!doctype>, <html> (its attributes are added to ours) and <head>
    that follow are merged or ignored by every browser's parser, the standard way."""
    return f"<!doctype html>\n<html{html_attrs}>\n<head>\n{head}"


def as_preview(hp: Homepage, colours: dict, mode: str, base: str, fonts_css: str, accent: str = "") -> str:
    """The page as the gallery shows it: no scripts at all, the theme as a <style> block, links
    opening in a new tab (a preview sits in a frame). `base` is where its own files are."""
    vars_ = ";".join(f"--btz-{k}:{v}" for k, v in colours.items())
    if accent:
        vars_ += f";--btz-accent:{accent}"
    csp = ("default-src 'none'; script-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self'; "
           "font-src 'self'; base-uri 'self'; form-action https:; object-src 'none'")
    head = ('<meta charset="utf-8">\n'
            f'<meta http-equiv="Content-Security-Policy" content="{csp}">\n'
            f'<base href="{html_mod.escape(base)}" target="_blank">\n'
            f'<link rel="stylesheet" href="{html_mod.escape(fonts_css)}">\n'
            f'<style>:root{{{vars_}}}</style>\n')
    mode_attr = f' data-btz-mode="{"light" if mode == "light" else "dark"}"'
    return _lead(head, mode_attr) + hp.files["index.html"].decode("utf-8")
