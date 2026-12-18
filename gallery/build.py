"""Build the Btweakz gallery: a static site of the starter themes, each with its downloads.

    .venv/bin/python gallery/build.py OUT [--shared DIR] [--shared-recipes DIR] [--promoted DIR]

OUT gets index.html, one page per theme under t/<slug>/, and the files each page offers:
the wallpaper, the theme file, a VS Code .vsix and settings block, a Chrome theme, the Windows
Terminal scheme, a Ghostty theme, the Mattermost block, and userscripts with the theme's colours
baked in (for computers without Btweakz, where nothing writes palette.js).

Starters = the shipped themes whose `wallpaper` names a shipped picture. Every download comes
from Btweakz's own exporters, so the gallery can't drift from what `btweakz apply` does.

--shared DIR adds the "Shared by friends" shelf: one folder per approved theme, each holding
theme.toml (its [meta] carries `shared_by`), meta.json (its `slug`) and, if one came, picture.jpg.
Those folders are written by whoever runs the share server; this only reads them.

--shared-recipes DIR adds approved recipes to the Recipes shelf beside the ones Btweakz ships:
one folder per recipe, named for its page (r/<folder>/), holding recipe.toml and meta.json (its
`maker`). A shared recipe keeps its own id, so one with a shipped recipe's id stands in for it on
the computer that gets it; a shared one whose folder name ships now (promoted) is left out.

--promoted DIR holds pictures promoted onto shipped themes (a shared theme with exactly a shipped
theme's 16 colours, which Brent chose to give that theme): <slug>/picture.jpg + meta.json (`maker`,
`credit`). The shipped theme wears it here at once; the release after copies it into wallpapers/.

OUT also gets themes.json, the list Btweakz's "Browse online" reads.


Each theme page wears its own theme. Text colours are the theme's own, but small print takes the
most readable of base04..07 that reaches 4.5:1 on its ground (a theme's colours are the theme;
which of them carries small text is the page's call).
"""
from __future__ import annotations

import argparse
import html
import io
import json
import re
import shutil
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from btweakz import bundle, homepages, recipes, webapps  # noqa: E402
from btweakz.pictures import open_picture  # noqa: E402
from btweakz.adapters import chrome, ghostty, startpage, websites  # noqa: E402
from btweakz.adapters import windows_terminal as wt  # noqa: E402
from btweakz.exporters import mattermost, vscode  # noqa: E402
from btweakz.exporters import dash as dash_exporter  # noqa: E402
from btweakz.exporters.dash import pick_accent  # noqa: E402
from btweakz.palette import BASE16_KEYS, Palette, write_meta  # noqa: E402

THEMES = ROOT / "themes"
WALLPAPERS = ROOT / "wallpapers"
STATIC = Path(__file__).resolve().parent / "static"
SHIPPED_USERSCRIPTS = ROOT / "btweakz" / "userscripts"
_SLOT_NOTE = re.compile(r'^\s*(base0[0-9A-Fa-f])\s*=\s*"[^"]*"\s*#\s*(.+?)\s*$', re.M)
STAMP = __import__("datetime").datetime.now().strftime("%Y.%m%d.%H%M")
_BUILT = re.compile(r"\s*[—-]+\s*built \d{4}-\d{2}-\d{2}.*$")
e = html.escape


# ---- colour ----------------------------------------------------------------------------------
def _lum(h: str) -> float:
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a: str, b: str) -> float:
    x, y = sorted((_lum(a), _lum(b)))
    return (y + 0.05) / (x + 0.05)


def readable(p: Palette, ground: str, slots=("base05", "base06", "base07", "base04"), floor=4.5) -> str:
    """The theme's own text colour for this ground: the first slot that reaches the floor, else the best."""
    hexes = [p.hex(s) for s in slots]
    for h in hexes:
        if contrast(h, ground) >= floor:
            return h
    return max(hexes, key=lambda h: contrast(h, ground))


def page_colours(p: Palette) -> dict:
    """Every colour a theme page paints with, all from the theme, each checked against its ground."""
    ground, panel = p.hex("base00"), p.hex("base01")
    text = readable(p, ground)
    accent = pick_accent(p)
    # The button: the accent with whichever of the theme's ends reads on it.
    on_accent = max((p.hex("base00"), p.hex("base07"), p.hex("base05")), key=lambda h: contrast(h, accent))
    solid_button = contrast(on_accent, accent) >= 4.5
    return {
        "ground": ground, "panel": panel, "text": text,
        "strong": readable(p, ground, ("base07", "base06", "base05")),
        "muted": readable(p, ground, ("base04", "base05", "base06", "base07")),
        "panel_text": readable(p, panel, ("base05", "base06", "base07", "base00")),
        "panel_strong": readable(p, panel, ("base07", "base06", "base05", "base00")),
        "accent_text": accent if contrast(accent, ground) >= 4.5 else text,
        "panel_accent": accent if contrast(accent, panel) >= 4.5 else readable(p, panel, ("base07", "base06", "base05", "base00")),
        "button_bg": accent if solid_button else "transparent",
        "button_fg": on_accent if solid_button else (accent if contrast(accent, ground) >= 4.5 else text),
        "button_border": accent,
        # The same button inside a panel: an outline one must read on the panel, not the page.
        "panel_button_fg": on_accent if solid_button else (
            accent if contrast(accent, panel) >= 4.5 else readable(p, panel, ("base07", "base06", "base05", "base00"))),
        "line": p.hex("base03"),
        "code_bg": ground,
        "code_text": readable(p, ground),
    }


# ---- themes ----------------------------------------------------------------------------------
def starters(promoted: Path | None = None) -> list[tuple[Palette, Path, str]]:
    """The shipped themes that wear a picture. A picture promoted onto a shipped theme
    (promoted/<slug>/picture.jpg + meta.json, written by the share server) wins over the shipped
    one and puts a picture-less theme on the shelf, so the gallery shows it before the release
    that ships it."""
    out = []
    for f in sorted(THEMES.glob("*.toml")):
        text = f.read_text()
        pro = promoted / f.stem if promoted else None
        if pro and (pro / "picture.jpg").is_file():
            text = promoted_text(f, pro)
            out.append((Palette.from_toml(f), pro / "picture.jpg", text))
            continue
        meta = tomllib.loads(text).get("meta", {})
        w = meta.get("wallpaper") or ""
        if not w or "/" in w or not (WALLPAPERS / w).is_file():
            continue
        out.append((Palette.from_toml(f), WALLPAPERS / w, text))
    return out


def promoted_text(theme: Path, pro: Path) -> str:
    """A shipped theme's file as it will read once its promoted picture ships: the wallpaper line
    names <slug>.jpg, and picture_credit says where the picture came from and who shared it."""
    try:
        meta = json.loads((pro / "meta.json").read_text())
    except (OSError, ValueError):
        meta = {}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / theme.name
        t.write_text(theme.read_text())
        write_meta(t, "wallpaper", f"{theme.stem}.jpg")
        write_meta(t, "picture_credit", picture_credit(meta.get("credit", ""), meta.get("maker", "")))
        return t.read_text()


def picture_credit(credit: str, maker: str) -> str:
    """'<where it's from> · shared by <maker>', either half alone if that's all there is."""
    return " · ".join(x for x in ((credit or "").strip(), f"shared by {maker.strip()}" if (maker or "").strip() else "") if x)


def shared(folder: Path | None) -> list[tuple[Palette, Path | None, str]]:
    """Approved themes, newest first. The slug is the server's (it never clashes with a shipped one)."""
    out = []
    if not folder or not folder.is_dir():
        return out
    for d in folder.iterdir():
        try:
            meta = json.loads((d / "meta.json").read_text())
            p = Palette.from_toml(d / "theme.toml")
        except (OSError, ValueError, KeyError, tomllib.TOMLDecodeError) as err:
            print(f"skipped shared/{d.name}: {err}", file=sys.stderr)
            continue
        p.slug = meta["slug"]
        pic = d / "picture.jpg"
        out.append((meta.get("approved", ""), p, pic if pic.is_file() else None, (d / "theme.toml").read_text()))
    return [(p, pic, t) for _, p, pic, t in sorted(out, key=lambda x: x[0], reverse=True)]


def maker(toml_text: str) -> str:
    return (tomllib.loads(toml_text).get("meta", {}).get("shared_by") or "").strip()


def stand_in(p: Palette, out: Path) -> None:
    """A picture for a theme that came without one: its ground, with its eight colours as bands."""
    w, h = 1600, 900
    im = Image.new("RGB", (w, h), p.hex("base00"))
    from PIL import ImageDraw
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, round(h * .62), w, h), fill=p.hex("base01"))
    band = w / 8
    for i, k in enumerate(BASE16_KEYS[8:]):
        x = round(i * band)
        dr.rectangle((x, round(h * .62), round(x + band), round(h * .62) + 46), fill=p.hex(k))
    for i, k in enumerate(("base03", "base04", "base05")):
        dr.rounded_rectangle((120, 150 + i * 90, 120 + (900 - i * 220), 190 + i * 90), 20, fill=p.hex(k))
    im.save(out, "JPEG", quality=90)


def blurb(p: Palette, has_credit: bool) -> str:
    """The theme's description as page HTML, minus the workshop notes (build dates, 'dark,'
    prefixes; a closing parenthetical when the picture credit already says it). Authors'
    links become links: 'Name (url)' links the name, a bare url links itself."""
    d = _BUILT.sub("", p.description or "").strip()
    d = re.sub(r"^(dark|light),?\s+", "", d)
    d = re.sub(r"(?i)\b(extracted )?from [\w.-]+\.(png|jpe?g|webp|avif)\b,?\s*", "", d).strip()
    if has_credit:
        d = re.sub(r"\s*\([^()]*\)\s*$", "", d)
    if not d:
        return ""
    d = d[:1].upper() + d[1:]
    out, pos = [], 0
    for m in re.finditer(r"([A-Z][^,()]*?)\s*\((https?://[^)\s]+)\)|(https?://\S+)", d):
        out.append(e(d[pos:m.start()]))
        if m.group(2):
            by, name = re.match(r"((?:[Bb]y\s+)?)(.*)", m.group(1)).groups()
            out.append(f'{e(by)}<a href="{e(m.group(2))}">{e(name)}</a>')
        else:
            url = m.group(3).rstrip(".,")
            out.append(f'<a href="{e(url)}">{e(re.sub(r"^https?://(www\.)?", "", url))}</a>')
            out.append(e(m.group(3)[len(url):]))
        pos = m.end()
    out.append(e(d[pos:]))
    return "".join(out)


def slot_notes(toml_text: str) -> dict:
    return {m.group(1)[:-1] + m.group(1)[-1].upper(): re.sub(r"\s*\(.*?\)\s*$", "", m.group(2))
            for m in _SLOT_NOTE.finditer(toml_text)}


# ---- the files a page offers -----------------------------------------------------------------
def baked_userscript(template: str, p: Palette) -> str:
    """A site userscript with the palette written into it, for a computer without Btweakz."""
    body = template.replace(f"// @require      file://{websites.PLACEHOLDER}\n", "")
    body = body.replace(f"// @require      file://{websites.WALLPAPER_PLACEHOLDER}\n", "")
    # Same @name for every theme, so installing another theme's script REPLACES this one
    # (Tampermonkey tells scripts apart by name + namespace); the build stamp makes it an update.
    body = re.sub(r"^// @description\s+.*$", f"// @description  {p.name}'s colours on this site, from the Btweakz gallery.", body, count=1, flags=re.M)
    # ⚠ "0." in front: a baked copy must always rank BELOW the live script Btweakz writes on a
    # computer that has it (same @name + namespace, stamped with the bare date). Dated the same
    # way, a gallery copy installed later looked NEWER and silently replaced the live one: Brent's
    # sites sat on Cabin Glow whatever he applied (2026-12-18). Now Tampermonkey calls that swap a
    # downgrade, which is the truth, and installing the live one over a baked one is an update.
    body = websites._VERSION_LINE.sub(f"// @version      0.{STAMP}", body, count=1)
    head_end = body.index("// ==/UserScript==") + len("// ==/UserScript==\n")
    palette = websites.palette_js(p).replace(
        "// Generated by btweakz. Rewritten on every apply; the userscript reads it.\n",
        f"// {p.name}'s colours, from the Btweakz gallery. On a computer with Btweakz, use the one it writes instead.\n")
    wall = "var BTWEAKZ_WALLPAPER = null;\n" if websites.WALLPAPER_PLACEHOLDER in template else ""
    return body[:head_end] + palette + wall + body[head_end:]


def chrome_zip(p: Palette) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"btweakz-{p.slug}/manifest.json", json.dumps(chrome.manifest(p), indent=1) + "\n")
    return buf.getvalue()


def dash_zip(p: Palette, themes_json: str, site: str = "") -> bytes:
    """Dash (btweakz/startpage/) dressed in this theme, for a computer without Btweakz: the same
    files the start-page part writes, with this theme's palette.js baked in, a themes.json of the
    gallery's themes for Dash's palette drawer, and the extension's manifest. Unzip, Load unpacked."""
    root = f"dash-{p.slug}"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(startpage.SOURCE.rglob("*")):
            if f.is_file() and f.name not in startpage.OWN and "__pycache__" not in f.parts:
                z.write(f, f"{root}/{f.relative_to(startpage.SOURCE)}")
        z.writestr(f"{root}/palette.js", websites.palette_js(p, {"ui": None, "mono": None})
                   + "BTWEAKZ_PALETTE.baked = true;   // from the gallery: nothing on this computer rewrites it\n"
                   + (f"BTWEAKZ_PALETTE.themes_url = {json.dumps(site + '/dash-themes.json')};"
                      "   // its drawer asks the gallery for the current list\n" if site else ""))
        z.writestr(f"{root}/themes.json", themes_json)
        z.writestr(f"{root}/manifest.json", json.dumps(startpage.manifest(), indent=1) + "\n")
        z.write(startpage.SOURCE / "dash.html", f"{root}/index.html")
    return buf.getvalue()


def picture(src: Path, out: Path, width: int, quality: int) -> None:
    with open_picture(src) as im:
        im = im.convert("RGB")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        im.save(out, "JPEG", quality=quality, optimize=True, progressive=True)


# ---- pages -----------------------------------------------------------------------------------
HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="icon" href="{up}favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}fonts.css">
<link rel="stylesheet" href="{up}gallery.css">
<script src="{up}copy.js" defer></script>
<script src="{up}webapp.js" defer></script>
<script src="{up}recipe.js" defer></script>
<script src="{up}homepage.js" defer></script>
<style>:root{{{vars}}}</style>
</head>
"""


def css_vars(d: dict) -> str:
    return ";".join(f"--{k.replace('_', '-')}:{v}" for k, v in d.items())


def swatch_strip(p: Palette) -> str:
    return '<div class="strip" aria-hidden="true">' + "".join(
        f'<span style="background:{p.hex(k)}"></span>' for k in BASE16_KEYS) + "</div>"


def card(p: Palette, by: str = "") -> str:
    c = page_colours(p)
    style = f"--card-ground:{c['ground']};--card-text:{c['strong']};--card-muted:{c['muted']};--card-edge:{c['panel']}"
    return (f'<a class="card" href="t/{p.slug}/" style="{style}">'
            f'<img src="t/{p.slug}/thumb.jpg" alt="" loading="lazy" width="720" height="450">'
            f'{swatch_strip(p)}'
            f'<span class="card-body"><span class="card-name">{e(p.name)}</span>'
            f'<span class="card-sub">{"by " + e(by) + " · " if by else ""}{websites.mode(p)}</span></span></a>')


NEUTRAL = {"ground": "#101112", "text": "#e6e4df", "muted": "#a7a49c", "panel": "#1a1b1d", "line": "#3a3b3f",
           "accent-text": "#e6e4df", "button-bg": "#e6e4df", "button-fg": "#101112", "button-border": "#e6e4df",
           "panel-text": "#e6e4df", "panel-strong": "#ffffff", "code-bg": "#0a0a0b", "code-text": "#e6e4df",
           "panel-button-fg": "#101112"}


class Shelved:
    """A recipe on the gallery: its page name (r/<key>/) and whether it ships or a friend shared it."""
    def __init__(self, key: str, r, maker: str = ""):
        self.key, self.r, self.maker = key, r, maker

    @property
    def who(self) -> str:
        return f"Shared by {self.maker}" if self.maker else "Comes with Btweakz"


def shelf_recipes(folder: Path | None) -> list[Shelved]:
    """Shipped recipes, then approved shared ones (a shared one whose page name ships now is left out)."""
    out = [Shelved(r.id, r) for r in recipes.shipped()]
    keys = {s.key for s in out}
    for d in sorted(folder.iterdir()) if folder and folder.is_dir() else []:
        if d.name in keys or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", d.name):
            continue
        try:
            meta = json.loads((d / "meta.json").read_text())
            r = recipes.parse((d / "recipe.toml").read_text(), d / "recipe.toml")
        except (OSError, ValueError, recipes.RecipeError) as err:
            print(f"skipped recipe {d.name}: {err}", file=sys.stderr)
            continue
        out.append(Shelved(d.name, r, str(meta.get("maker") or r.by)))
    return out


def recipe_card(s: Shelved) -> str:
    r = s.r
    return (f'<a class="rcard" href="r/{s.key}/"><span class="card-name">{e(r.name)}</span>'
            f'<span class="rcard-what">{e(r.what)}</span>'
            f'<span class="card-sub">{e(s.who)} · '
            f'{ {"terminal": "applied with every theme", "web": "in your browser"}.get(r.kind, "to copy and paste")}</span></a>')


# ---- homepages: whole new-tab pages, HTML and CSS (btweakz/homepages.py) ---------------------
HOMEPAGE_EXAMPLE = ROOT / "docs" / "homepage-example"


class Home:
    """A homepage on the gallery: h/<key>/, checked by Btweakz's own homepage check at build time."""
    def __init__(self, key: str, hp, maker: str = ""):
        self.key, self.hp, self.maker = key, hp, maker

    @property
    def who(self) -> str:
        return f"Shared by {self.maker}" if self.maker else "Comes with Btweakz"


def shelf_homepages(folder: Path | None) -> list[Home]:
    out = [Home("porch-light", homepages.check(HOMEPAGE_EXAMPLE))]
    keys = {h.key for h in out}
    for d in sorted(folder.iterdir()) if folder and folder.is_dir() else []:
        if d.name in keys or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,60}", d.name):
            continue
        try:
            meta = json.loads((d / "meta.json").read_text())
            hp = homepages.check(d / "files")
        except (OSError, ValueError, homepages.HomepageError) as err:
            print(f"skipped homepage {d.name}: {err}", file=sys.stderr)
            continue
        out.append(Home(d.name, hp, str(meta.get("maker") or "")))
    return out


def homepage_card(h: Home, theme: str) -> str:
    return (f'<a class="hcard" href="h/{h.key}/"><span class="hp-scale" aria-hidden="true">'
            f'<iframe src="h/{h.key}/in/{theme}.html" tabindex="-1" loading="lazy" scrolling="no" '
            f'sandbox="allow-same-origin" title=""></iframe></span>'
            f'<span class="card-name">{e(h.hp.name)}</span><span class="card-sub">{e(h.who)}</span></a>')


def homepage_page(h: Home, themes: list[Palette]) -> str:
    first = themes[0].slug
    opts = "".join(f'<option value="{e(p.slug)}">{e(p.name)}</option>' for p in themes)
    pics = sum(1 for n in h.hp.files if n.lower().endswith(homepages.PICTURES))
    return HEAD.format(title=f"{e(h.hp.name)} homepage · Btweakz", up="../../",
                       vars=";".join(f"--{k}:{v}" for k, v in NEUTRAL.items())) + f"""<body class="recipe">
<nav class="wrap back"><a href="../../"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>The gallery</a></nav>
<main>
<section class="wrap">
  <p class="kicker">Homepage · {e(h.who)}</p>
  <h1>{e(h.hp.name)}</h1>
  <p class="lede">A whole new-tab page, wearing whichever theme you apply. Instead of Dash, it's what every new tab in Chrome opens.</p>
  <div class="actions" style="margin-top:20px"><a class="button" href="btweakz://homepage/{h.key}">Get in Btweakz</a><a class="button ghost" href="{h.key}.zip" download>Download the files</a></div>
  <p class="small" style="margin-top:12px">{"Read line by line before it went up. " if h.maker else ""}<strong>Get in Btweakz</strong> opens Btweakz, which asks before adding it; then it's under <strong>Apps… › Your new tab</strong>. The first time, your browser asks to open Btweakz. HTML and CSS only: nothing in it can run, and it loads nothing from the internet{f" ({pics} pictures of its own)" if pics else ""}.</p>
</section>
<section class="wrap">
  <div class="hp-head"><h2>How it looks</h2><label>In <select class="field" data-hp-theme data-hp-key="{e(h.key)}">{opts}</select></label></div>
  <div class="hp-scale hp-big"><iframe src="in/{first}.html" data-hp-frame sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox" title="{e(h.hp.name)}, in a theme"></iframe></div>
</section>
</main>
<footer class="wrap foot">Btweakz gallery · <a href="https://github.com/spudalicious1969/btweakz/blob/main/docs/homepages.md">how to make a homepage</a></footer>
</body>
</html>
"""


def homepage_zip(h: Home) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(h.hp.files):
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), h.hp.files[name])
    return buf.getvalue()


def write_homepages(out: Path, homes: list[Home], themes: list[Palette]) -> None:
    hd = out / "h"
    (hd / "fonts").mkdir(parents=True)
    for f in (startpage.SOURCE / "fonts").iterdir():
        shutil.copy2(f, hd / "fonts" / f.name)
    shutil.copy2(startpage.SOURCE / "fonts.css", hd / "fonts.css")
    looks = [(p, websites.mode(p), dash_exporter.pick_accent(p)) for p in themes]
    for h in homes:
        d = hd / h.key
        (d / "files").mkdir(parents=True)
        (d / "in").mkdir()
        for name, data in h.hp.files.items():
            (d / "files" / name).write_bytes(data)
        for p, mode, accent in looks:
            (d / "in" / f"{p.slug}.html").write_text(
                homepages.as_preview(h.hp, p.colors, mode, "../files/", "/h/fonts.css", accent))
        (d / f"{h.key}.zip").write_bytes(homepage_zip(h))
        (d / "index.html").write_text(homepage_page(h, themes))


def index_page(themes: list[Palette], friends: list[tuple[Palette, str]], recs: list = (),
               homes: list = ()) -> str:
    base = NEUTRAL
    return HEAD.format(title="Btweakz gallery", up="", vars=";".join(f"--{k}:{v}" for k, v in base.items())) + f"""<body class="home">
<header class="wrap top">
  <div>
    <h1>Btweakz</h1>
    <p class="lede">Themes for your whole desktop. Pick one, and the downloads for your other computers are on its page.</p>
  </div>
  <a class="button" href="https://github.com/spudalicious1969/btweakz">Get Btweakz</a>
</header>
<main>
<section class="wrap">
  <div class="shelf-head"><h2>Starters</h2><p>These come with Btweakz. Each one is dressed in its own colours.</p></div>
  <div class="cards">
    {"".join(card(p) for p in themes)}
  </div>
</section>
<section class="wrap">
  <div class="shelf-head"><h2>Shared by friends</h2><p>Made in Btweakz and shared from it, with the maker's name on it.</p></div>
  <div class="cards">
    {"".join(card(p, by) for p, by in friends) or EMPTY_SHELF}
  </div>
</section>
<section class="wrap">
  <div class="shelf-head"><h2>Recipes</h2><p>Teach Btweakz an app it doesn't know: every theme then reaches it. Each page shows exactly what it writes.</p></div>
  <div class="rcards">
    {"".join(recipe_card(r) for r in recs)}
  </div>
</section>
<section class="wrap">
  <div class="shelf-head"><h2>Homepages</h2><p>A whole new tab instead of Dash: pages people made in HTML and CSS, wearing your theme. Nothing in them can run.</p></div>
  <div class="hcards">
    {"".join(homepage_card(h, themes[0].slug if themes else "") for h in homes)}
  </div>
</section>
</main>
<footer class="wrap foot">btweakz.spudalicio.us · made for family and friends</footer>
</body>
</html>
"""


EMPTY_SHELF = """<div class="empty">
      <h3>Nothing shared yet</h3>
      <p>Make a theme in Btweakz and choose <strong>Share this theme…</strong> It shows up here once it's been looked at, with your name on it.</p>
    </div>"""


def theme_page(p: Palette, toml_text: str, files: dict, wall_name: str | None, by: str = "") -> str:
    c = page_colours(p)
    notes = slot_notes(toml_text)
    swatches = []
    for k in BASE16_KEYS:
        h = p.hex(k)
        ink = max((p.hex("base00"), p.hex("base07"), "#000000", "#ffffff"), key=lambda x: contrast(x, h))
        swatches.append(f'<li style="background:{h};color:{ink}"><code>{h}</code><span>{e(notes.get(k, k))}</span></li>')
    credit = (tomllib.loads(toml_text).get("meta", {}).get("picture_credit") or "").strip()
    d = blurb(p, bool(credit))

    def copy_block(cid: str, text: str, show: bool) -> str:
        return f'<pre id="{cid}" class="code"{"" if show else " hidden"}>{e(text)}</pre>'

    def dl(href: str, label: str) -> str:
        return f'<a class="button" href="{href}" download>{e(label)}</a>'

    def cp(cid: str, label: str = "Copy") -> str:
        return f'<button type="button" class="button ghost" data-copy="{cid}">{e(label)}</button>'

    cards = [
        ("VS Code", "Install the theme file (Extensions › ⋯ › Install from VSIX…), or paste the settings block where you can't install.",
         copy_block("vscode", files["vscode_settings"], False), dl(files["vsix"], "Download .vsix") + cp("vscode", "Copy settings")),
        ("Chrome", "A browser theme. Unzip it, then Extensions › Developer mode › Load unpacked, and pick the folder.",
         "", dl(files["chrome"], "Download theme (.zip)")),
        ("Dash, a start page", "It becomes your new tab page: every new tab in Chrome opens Dash, in this theme, with big circles "
         "for your links, a clock and search. Unzip it, then Extensions › Developer mode › Load unpacked, and pick the "
         "folder. Make it yours from the cog in its corner; its palette (press t) has every theme on the gallery.",
         "", dl(files["dash"], "Download Dash (.zip)")),
        ("Windows Terminal", f"Paste into \"schemes\" in settings.json, then choose {p.name} for a profile.",
         copy_block("wt", files["wt"], True), cp("wt") + dl(files["wt_file"], "Download")),
        ("Ghostty on a Mac", f"Save it as ~/.config/ghostty/themes/{p.slug}, then add theme = {p.slug} to your config.",
         copy_block("ghostty", files["ghostty"], False), cp("ghostty") + dl(files["ghostty_file"], "Download")),
        ("Mattermost", "Settings › Display › Theme › Custom › Import theme colors, then paste.",
         copy_block("mm", files["mattermost"], True), cp("mm")),
    ]
    if files["userscripts"]:
        links = "".join(dl(href, label) for label, href in files["userscripts"])
        cards.append(("Websites", "Userscripts with these colours built in. Install Tampermonkey first, then open one.", "", links))
    if files.get("webapps"):
        opts = "".join(f'<option value="{e(s.id)}" data-src="{e(src)}">{e(s.name)}</option>'
                       for s, src in files["webapps"])
        form = (f'<div class="webapp" data-slug="{e(p.slug)}">'
                f'<label>App <select class="field" data-webapp-app>{opts}</select></label>'
                f'<label>Its address <input class="field" data-webapp-address type="text" inputmode="url" '
                f'autocomplete="off" spellcheck="false" placeholder="mail.example.com"></label>'
                f'<p class="webapp-msg" data-webapp-msg role="status"></p></div>')
        acts = ('<button type="button" class="button" data-webapp="install">Install</button>'
                '<button type="button" class="button ghost" data-webapp="download">Download</button>'
                '<button type="button" class="button ghost" data-webapp="copy">Copy</button>')
        cards.append(("Web apps", "For an app you run yourself (or sites built for Btweakz): pick it, type "
                      "its address, then Install in Tampermonkey, in these colours. Where that can't work: "
                      "Copy, then Tampermonkey › Create a new script, paste, Save.", form, acts))
    if files.get("recipes"):
        first = files["recipes"][0]
        label = lambda s: s.r.name + (f" (by {s.maker})" if s.maker else "")  # noqa: E731
        opts = "".join(f'<option value="{e(s.key)}" data-file="{e(f)}" data-name="{e(recipes.download_name(s.r))}" '
                       f'data-how="{e(recipes.how_elsewhere(s.r))}">{e(label(s))}</option>'
                       for s, f, _t in files["recipes"])
        pres = "".join(f'<pre id="recipe-{e(s.key)}" class="code" data-recipe="{e(s.key)}"{"" if i == 0 else " hidden"}>{e(t)}</pre>'
                       for i, (s, _f, t) in enumerate(files["recipes"]))
        block = (f'<div class="webapp"><label>App <select class="field" data-recipe-pick>{opts}</select></label>'
                 f'<p class="webapp-msg" data-recipe-how>{e(recipes.how_elsewhere(first[0].r))}</p></div>{pres}')
        acts = (f'<button type="button" class="button ghost" data-copy="recipe-{e(first[0].key)}" data-recipe-copy>Copy</button>'
                f'<a class="button ghost" href="{e(first[1])}" download="{e(recipes.download_name(first[0].r))}" data-recipe-dl>Download</a>'
                f'<a class="button ghost" href="../../r/{e(first[0].key)}/" data-recipe-page>What it does</a>')
        cards.append(("Recipes", "Apps people have taught Btweakz, filled in with these colours.", block, acts))
    cards_html = "".join(
        f'<div class="panel"><h3>{e(t)}</h3><p>{e(how)}</p>{block}<div class="actions">{acts}</div></div>'
        for t, how, block, acts in cards)

    return HEAD.format(title=f"{e(p.name)} · Btweakz", up="../../", vars=css_vars(c)) + f"""<body class="theme">
<nav class="wrap back"><a href="../../"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>All themes</a></nav>
<main>
<section class="wrap hero">
  <figure>
    <img src="wall.jpg" alt="{e(p.name) + "'s wallpaper" if wall_name else e(p.name) + "'s colours (it came without a picture)"}" width="1600" height="900">
    {f'<figcaption>Picture: {e(credit)}</figcaption>' if credit else ''}
  </figure>
  <div class="hero-text">
    <p class="kicker">{"Shared by " + e(by) if by else "Starter"} · {websites.mode(p)}</p>
    <h1>{e(p.name)}</h1>
    {f'<p class="lede">{d}</p>' if d else ''}
    <div class="actions">
      <a class="button" href="{bundle.SCHEME}://get/{p.slug}">{"Get in Btweakz" if by else "Open in Btweakz"}</a>
      <a class="button ghost" href="{p.slug}{bundle.EXT}" download>Download .btweakz</a>
      {f'<a class="button ghost" href="{wall_name}" download>Download wallpaper</a>' if wall_name else ""}
    </div>
    <p class="small">{"<strong>Get in Btweakz</strong> opens Btweakz on this computer and asks before adding it." if by else "Comes with Btweakz, so it's already in your themes: <strong>Open in Btweakz</strong> takes you to it."} The first time, your browser asks to open Btweakz. The <strong>.btweakz</strong> file is the same theme, picture and all, to keep or send to a friend: open it and Btweakz adds it.</p>
  </div>
</section>
<section class="wrap">
  <h2>The colours</h2>
  <ul class="swatches">{"".join(swatches)}</ul>
</section>
<section class="wrap">
  <h2>On your other computers</h2>
  <p class="small">For a Mac, Windows at work, or anywhere Btweakz isn't. The copy buttons are for machines that won't let you install things.</p>
  <div class="panels">{cards_html}</div>
</section>
</main>
<footer class="wrap foot">Btweakz gallery · <a href="../../">all themes</a></footer>
</body>
</html>
"""


def recipe_page(s: Shelved) -> str:
    r = s.r
    if r.kind == "terminal":
        does = [f"Writes <code>{e(r.path)}</code> each time you apply a theme, filled in with that theme's colours."]
        if r.hook_file:
            does.append(f"Adds one line to <code>{e(r.hook_file)}</code>, once, so {e(r.name)} loads it: "
                        f"<code>{e(r.hook_line)}</code>")
        if r.reload:
            does.append(f"Tells {e(r.name)} to pick the colours up straight away if it's running.")
        does.append("Never overwrites a file Btweakz didn't write.")
        if s.maker and r.id in {x.id for x in recipes.shipped()}:
            does.append(f"Stands in for the {e(r.name)} recipe that comes with Btweakz. Remove it in Btweakz "
                        f"and that one comes back.")
    elif r.kind == "web":
        where = (", ".join(f"<code>{e(x.removeprefix('https://'))}</code>" for x in r.sites)
                 or f"your own {e(r.name)}, at the address you give Btweakz")
        does = [f"In your browser, on {where}: adds the CSS below, in the colours of whichever theme you apply.",
                "Btweakz makes it a site script for Tampermonkey (Apps… → Web apps → Add to browser). "
                "A theme change shows on the next page load.",
                "Colours only: Btweakz refuses a web recipe that could load anything or read the page "
                "(no url(), @import or attribute values).",
                "Without Btweakz, every theme's page has it filled in, to paste into a user-CSS extension like Stylus."]
    else:
        does = ["Nothing on your computer: the text, filled in with a theme's colours, is on every theme's page to copy."]
    get = (f'<a class="button" href="btweakz://recipe/{s.key}">Get in Btweakz</a>'
           f'<a class="button ghost" href="{s.key}.toml" download>Download the recipe</a>')
    return HEAD.format(title=f"{e(r.name)} recipe · Btweakz", up="../../",
                       vars=";".join(f"--{k}:{v}" for k, v in NEUTRAL.items())) + f"""<body class="recipe">
<nav class="wrap back"><a href="../../"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>The gallery</a></nav>
<main>
<section class="wrap">
  <p class="kicker">Recipe · {e(s.who)}</p>
  <h1>{e(r.name)}</h1>
  <p class="lede">{e(r.what)}</p>
  <div class="actions" style="margin-top:20px">{get}</div>
  <p class="small" style="margin-top:12px">{"" if not s.maker else "Read before it went up, and nobody gets it until they choose to. "}<strong>Get in Btweakz</strong> opens Btweakz, shows you all of this in your own colours, and asks before adding it. The first time, your browser asks to open Btweakz. Every theme's page also has it filled in, under <strong>Recipes</strong>, for computers without Btweakz.</p>
</section>
<section class="wrap">
  <h2>What it does</h2>
  <ul class="does">{"".join(f"<li>{d}</li>" for d in does)}</ul>
</section>
<section class="wrap">
  <h2>What it writes</h2>
  <p class="small">The blanks in <code>{{{{ }}}}</code> are filled in from whichever theme you apply.</p>
  <pre class="code tall">{e(r.template)}</pre>
</section>
</main>
<footer class="wrap foot">Btweakz gallery · <a href="https://github.com/spudalicious1969/btweakz/blob/main/docs/recipes.md">how to write a recipe</a></footer>
</body>
</html>
"""


# ---- build -----------------------------------------------------------------------------------
def build(out: Path, shared_dir: Path | None = None, recipes_dir: Path | None = None,
          promoted_dir: Path | None = None, site: str = "", homepages_dir: Path | None = None) -> list[str]:
    if out.exists():
        for child in out.iterdir():  # keep the folder itself (a bind mount or docroot)
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    out.mkdir(parents=True, exist_ok=True)
    for f in STATIC.iterdir():
        (shutil.copytree if f.is_dir() else shutil.copy2)(f, out / f.name)

    shelf = shelf_recipes(recipes_dir)
    themes, friends, built, listing = [], [], [], []
    shelves = [(p, w, t, "") for p, w, t in starters(promoted_dir)] + [(p, w, t, maker(t)) for p, w, t in shared(shared_dir)]
    # Dash's palette drawer in each download: every theme on the gallery.
    dash_themes = json.dumps(dash_exporter.build([p for p, *_ in shelves]), indent=1) + "\n"
    (out / "dash-themes.json").write_text(dash_themes)   # what a downloaded Dash's drawer fetches
    for p, wall, toml_text, by in shelves:
        d = out / "t" / p.slug
        d.mkdir(parents=True)
        if wall is None:
            stand_in(p, d / "stand-in.jpg")
        src = wall or d / "stand-in.jpg"
        picture(src, d / "thumb.jpg", 720, 80)
        picture(src, d / "wall.jpg", 1600, 84)
        wall_name = None
        if wall is not None:
            wall_name = f"btweakz-{p.slug}-wallpaper{wall.suffix.lower()}"
            shutil.copy2(wall, d / wall_name)
        else:
            (d / "stand-in.jpg").unlink()
        (d / f"{p.slug}.toml").write_text(toml_text)   # what Browse online's Get reads
        (d / f"{p.slug}{bundle.EXT}").write_bytes(bundle.pack(p, toml_text, by=by, picture=wall))
        (d / f"btweakz-{p.slug}.vsix").write_bytes(vscode.vsix(p))
        (d / f"btweakz-{p.slug}-chrome.zip").write_bytes(chrome_zip(p))
        (d / f"btweakz-{p.slug}-dash.zip").write_bytes(dash_zip(p, dash_themes, site))
        wt_text = json.dumps({k: v for k, v in wt.scheme_entry(p).items() if not k.startswith("_")}, indent=2) + "\n"
        (d / "windows-terminal.json").write_text(wt_text)
        gh = ghostty._render_theme(p)
        (d / p.slug).write_text(gh)
        # Web apps keep their @match blank: the page's own script fills in the reader's address
        # in their browser (webapp.js), so no address is ever sent anywhere. Not .user.js, or
        # Tampermonkey would offer to install the unfilled one.
        web = []
        for s in webapps.shipped():
            if s.addressed:
                name = f"webapp-{s.id}.txt"
                (d / name).write_text(baked_userscript(s.path.read_text(), p))
                web.append((s, name))
        # Every shipped script for a fixed site (Reddit, Spotify…), baked with this theme.
        scripts = []
        for s in webapps.shipped():
            if s.addressed or not s.site:
                continue
            name = f"btweakz-{p.slug}-{s.id}.user.js"
            (d / name).write_text(baked_userscript(s.path.read_text(), p))
            scripts.append((s.name, name))
        recs = []
        for sh in shelf:
            text = recipes.render(sh.r, p)
            name = f"recipe-{sh.key}.txt"
            (d / name).write_text(text)
            recs.append((sh, name, text))
        files = {
            "recipes": recs,
            "vsix": f"btweakz-{p.slug}.vsix", "vscode_settings": vscode.settings_block(p),
            "chrome": f"btweakz-{p.slug}-chrome.zip", "dash": f"btweakz-{p.slug}-dash.zip",
            "wt": wt_text, "wt_file": "windows-terminal.json",
            "ghostty": gh, "ghostty_file": p.slug,
            "mattermost": mattermost.block(p),
            "userscripts": [(f"{label} userscript", href) for label, href in scripts],
            "webapps": web,
        }
        (d / "index.html").write_text(theme_page(p, toml_text, files, wall_name, by))
        (friends.append((p, by)) if by else themes.append(p))
        built.append(p.slug)
        listing.append({"slug": p.slug, "name": p.name, "mode": websites.mode(p), "shelf": "shared" if by else "starter",
                        "by": by, "colors": p.colors, "theme": f"t/{p.slug}/{p.slug}.toml",
                        "picture": f"t/{p.slug}/{wall_name}" if wall_name else None,
                        "thumb": f"t/{p.slug}/thumb.jpg", "page": f"t/{p.slug}/"})
    for sh in shelf:
        rd = out / "r" / sh.key
        rd.mkdir(parents=True)
        shutil.copy2(sh.r.source, rd / f"{sh.key}.toml")
        (rd / "index.html").write_text(recipe_page(sh))
    homes = shelf_homepages(homepages_dir)
    write_homepages(out, homes, themes + [p for p, _ in friends])
    (out / "index.html").write_text(index_page(themes, friends, shelf, homes))
    (out / "themes.json").write_text(json.dumps({"version": 1, "built": STAMP, "themes": listing}, indent=1) + "\n")
    return built


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--shared", type=Path, help="folder of approved shared themes")
    ap.add_argument("--shared-recipes", type=Path, help="folder of approved shared recipes")
    ap.add_argument("--promoted", type=Path, help="folder of pictures promoted onto shipped themes")
    ap.add_argument("--site", default="", help="the gallery's own address (https://…): a downloaded Dash "
                    "fetches <site>/dash-themes.json for its drawer; without it, its list stays as downloaded")
    ap.add_argument("--shared-homepages", type=Path, help="folder of approved shared homepages (<key>/files + meta.json)")
    a = ap.parse_args()
    built = build(a.out, a.shared, a.shared_recipes, a.promoted, a.site.rstrip("/"), a.shared_homepages)
    print(f"built {len(built)} themes into {a.out}: {', '.join(built)}")


if __name__ == "__main__":
    main()
