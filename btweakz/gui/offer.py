"""Opening a .btweakz file or a btweakz:// link: "Add Winter Fox?", with its picture and colours.

Reading happens in a thread (a link is fetched from the gallery first, into the cache); the
adding itself runs `bin/btweakz add`, like every other change the window makes. Nothing is added
without a click.
"""
from __future__ import annotations

import threading
from pathlib import Path

from gi.repository import Adw, GLib, Gtk, Gdk

from .. import bundle
from ..palette import BASE16_KEYS, hex_to_rgb

CACHE = Path(GLib.get_user_cache_dir()) / "btweakz" / "opened"


def offer(window, target: str) -> None:
    """Read `target` (a path, file:// URI or btweakz:// link), then ask."""
    from .. import homepages, recipes
    if recipes.is_link(target):
        offer_recipe(window, target)
        return
    if homepages.is_link(target):
        offer_homepage(window, target)
        return
    window.toasts.add_toast(Adw.Toast(title="Opening the theme…", timeout=2))

    def work() -> None:
        try:
            if target.startswith(f"{bundle.SCHEME}:"):
                data = bundle.fetch_link(target)
                CACHE.mkdir(parents=True, exist_ok=True)
                path = CACHE / f"{bundle.link_slug(target)}{bundle.EXT}"
                path.write_bytes(data)
            else:
                path = Path(_uri_path(target) if target.startswith("file://") else target).expanduser()
            b = bundle.load(str(path))
            GLib.idle_add(ask, window, b, str(path), bundle.have(b))
        except bundle.BundleError as err:
            GLib.idle_add(window.stuck, "Couldn't open that theme", str(err))

    threading.Thread(target=work, daemon=True).start()


def _uri_path(uri: str) -> str:
    from urllib.parse import unquote, urlparse
    return unquote(urlparse(uri).path)


def ask(window, b: bundle.Bundle, path: str, same: str | None) -> bool:
    by = f"Shared by {b.by} · " if b.by else ""
    mode = "light" if _is_light(b) else "dark"
    repair = bundle.lost_picture(b, same)
    # The theme never had a picture (most shipped ones): this one is whatever the sender chose,
    # so it's offered under their name, never as the theme's own (#11).
    gift = not repair and bundle.missing_picture(b, same)
    whose = f"{b.by}'s" if b.by else "this file's"
    if gift:
        heading = f"Add {whose} picture to {b.name}?"
        body = f"{by}{mode}. You have this theme, without a picture. This file brings one, " \
               "chosen by whoever shared it."
    elif repair:
        heading = f"{b.name} has lost its picture"
        body = f"{by}{mode}. You have this theme, but without its picture. This file has it: " \
               "put it back?"
    elif same:
        heading = f"You already have {b.name}"
        body = f"{by}{mode}. It's in your themes."
    else:
        heading = f"Add {b.name}?"
        body = f"{by}{mode}{', with its picture' if b.picture else ''}. It goes into your themes; " \
               "nothing changes until you apply it."
    d = Adw.AlertDialog(heading=heading, body=body)

    extra = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, overflow=Gtk.Overflow.HIDDEN,
                    css_classes=["card"], width_request=360)
    if b.picture:
        try:
            tex = Gdk.Texture.new_from_bytes(GLib.Bytes.new(b.picture))
            pic = Gtk.Picture(paintable=tex, content_fit=Gtk.ContentFit.COVER, height_request=190,
                              can_shrink=True)
            extra.append(pic)
        except GLib.Error:
            pass
    strip = Gtk.DrawingArea(content_height=22)
    colours = [b.palette.colors[k] for k in BASE16_KEYS]
    strip.set_draw_func(_draw_strip, colours)
    extra.append(strip)
    d.set_extra_child(extra)

    d.add_response("close", "Close" if same and not (repair or gift) else "Cancel")
    if gift:
        d.add_response("add", "Add the picture")
        d.add_response("apply", "Add it and apply")
    elif repair:
        d.add_response("add", "Put it back")
        d.add_response("apply", "Put it back and apply")
    elif same:
        d.add_response("show", "Show it")
        d.add_response("apply", "Apply it")
    else:
        d.add_response("add", "Add")
        d.add_response("apply", "Add and apply")
    d.set_response_appearance("apply", Adw.ResponseAppearance.SUGGESTED)
    d.set_default_response("apply")
    d.set_close_response("close")

    def chosen(_d, response: str) -> None:
        if response == "close":
            return
        if same and not (repair or gift) and response == "show":
            window.select(same)
            return
        if same and not (repair or gift) and response == "apply":
            window.select(same)
            window.apply_current()
            return

        def done(ok: bool, out: str) -> None:
            if not ok:
                window.stuck("Couldn't add the theme", out)
                return
            slug = _slug_from(out) or b.slug
            window.theme_got(slug)
            if response == "apply":
                window.apply_current()
            elif gift:
                window.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(b.name)} has the picture"))
            elif repair:
                window.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(b.name)} has its picture back"))
            else:
                window.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(b.name)} is in your themes"))

        if not window.run_cli(["add", path, *(["--with-picture"] if gift else [])], done):
            window.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

    d.connect("response", chosen)
    d.present(window)
    return False


def _slug_from(out: str) -> str | None:
    """`Added Polar (winter-fox-2), …` → winter-fox-2."""
    for line in out.splitlines():
        if line.startswith(("Added ", "You already have ")) and "(" in line:
            return line.rsplit("(", 1)[1].split(")", 1)[0]
    return None


def _is_light(b: bundle.Bundle) -> bool:
    r, g, bl = hex_to_rgb(b.palette.colors["base00"])
    return (0.2126 * r + 0.7152 * g + 0.0722 * bl) / 255 > 0.5


def _draw_strip(_area, cr, w: int, h: int, colours: list[str]) -> None:
    step = w / len(colours)
    for i, c in enumerate(colours):
        r, g, b = hex_to_rgb(c)
        cr.set_source_rgb(r / 255, g / 255, b / 255)
        cr.rectangle(i * step, 0, step + 1, h)
        cr.fill()


# ---- a recipe from the gallery: "Add the cmus recipe?", with exactly what it will write

def offer_recipe(window, link: str) -> None:
    from .. import recipes
    window.toasts.add_toast(Adw.Toast(title="Opening the recipe…", timeout=2))

    def work() -> None:
        try:
            path = recipes.fetch_link(link)
            r = recipes.check(path)
            if recipes.builtin_clash(r.id):
                raise recipes.RecipeError(f"Btweakz already themes {r.name} itself.")
            from .. import library
            from ..palette import ACTIVE_FILE, Palette
            slug = ACTIVE_FILE.read_text().strip() if ACTIVE_FILE.exists() else ""
            found = library.find(slug) if slug else None
            p = Palette.from_toml(found or library.files()[0])
            GLib.idle_add(ask_recipe, window, r, str(path), recipes.preview(r, p),
                          recipes.same_as_here(r), r.here())
        except recipes.RecipeError as err:
            GLib.idle_add(window.stuck, "Couldn't open that recipe", str(err))

    threading.Thread(target=work, daemon=True).start()


def ask_recipe(window, r, path: str, preview: str, same: bool, here: bool) -> bool:
    by = f" Made by {r.by}." if r.by else ""
    if same:
        d = Adw.AlertDialog(heading=f"You already have the {r.name} recipe",
                            body=f"Exactly this one.{by}")
        d.add_response("close", "Close")
        d.present(window)
        return False
    if r.kind == "terminal":
        when = ("It's written now, and again with every theme you apply."
                if here else f"{r.name} isn't on this computer yet; once it is, every theme you apply "
                             "reaches it too.")
    elif r.kind == "web":
        when = ("It becomes a site script for your browser; you add it there from Apps… → Web apps"
                + (", after saying where yours lives." if not r.sites else "."))
    else:
        when = "Nothing is written on this computer: it's text to copy for somewhere else."
    d = Adw.AlertDialog(heading=f"Add the {r.name} recipe?",
                        body=f"{r.what}{by} Below is everything it does, in your current theme's colours. {when}")
    text = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                        top_margin=8, bottom_margin=8, left_margin=10, right_margin=10)
    text.get_buffer().set_text(preview.split("\n", 1)[1] if "\n" in preview else preview)  # line 1 = the body's
    scroll = Gtk.ScrolledWindow(child=text, min_content_height=260, max_content_height=360,
                                min_content_width=520, propagate_natural_height=True, css_classes=["card"])
    d.set_extra_child(scroll)
    d.add_response("close", "Cancel")
    d.add_response("add", "Add")
    d.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
    d.set_default_response("close")
    d.set_close_response("close")

    def chosen(_d, response: str) -> None:
        if response != "add":
            return

        def done(ok: bool, out: str) -> None:
            if not ok:
                window.stuck("Couldn't add the recipe", out)
                return
            tail = ": add it to your browser from Apps… → Web apps" if r.kind == "web" else ""
            window.toasts.add_toast(Adw.Toast(title=f"The {GLib.markup_escape_text(r.name)} recipe is in{tail}",
                                              timeout=8 if tail else 5))

        if not window.run_cli(["recipe", "add", path, "--yes"], done):
            window.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

    d.connect("response", chosen)
    d.present(window)
    return False


# ---- a homepage from the gallery: "Add the Porch Light homepage?" --------------------------------

def offer_homepage(window, link: str) -> None:
    from .. import homepages
    window.toasts.add_toast(Adw.Toast(title="Opening the homepage…", timeout=2))

    def work() -> None:
        try:
            hp = homepages.fetch_link(link)
            GLib.idle_add(ask_homepage, window, hp, link, homepages.same_as_here(hp))
        except homepages.HomepageError as err:
            GLib.idle_add(window.stuck, "Couldn't open that homepage", str(err).splitlines()[0])

    threading.Thread(target=work, daemon=True).start()


def ask_homepage(window, hp, link: str, same: bool) -> bool:
    from .. import homepages
    if same:
        d = Adw.AlertDialog(heading=f"You already have {hp.name}",
                            body="Exactly this one. Choose it under Apps… → Your new tab.")
        d.add_response("close", "Close")
        d.present(window)
        return False
    pics = sum(1 for n in hp.files if n.lower().endswith(homepages.PICTURES))
    d = Adw.AlertDialog(
        heading=f"Add the {hp.name} homepage?",
        body="A whole new-tab page, in HTML and CSS, wearing your theme. Nothing in it can run, and it "
             f"loads nothing from the internet{f' ({pics} pictures of its own)' if pics else ''}. "
             "Use it now, or choose it later under Apps… → Your new tab.")
    d.add_response("close", "Cancel")
    d.add_response("add", "Just add it")
    d.add_response("use", "Add and use it")
    d.set_response_appearance("use", Adw.ResponseAppearance.SUGGESTED)
    d.set_default_response("use")
    d.set_close_response("close")

    def chosen(_d, response: str) -> None:
        if response == "close":
            return

        def used(ok: bool, out: str) -> None:
            if not ok:
                window.stuck("Couldn't make it your new tab", out)
                return
            window.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(out.strip().splitlines()[-1])))

        def added(ok: bool, out: str) -> None:
            if not ok:
                window.stuck("Couldn't add the homepage", out)
                return
            if response == "use":
                window.run_cli(["homepage", "use", hp.id], used)
            else:
                window.toasts.add_toast(Adw.Toast(
                    title=f"{GLib.markup_escape_text(hp.name)} is in: choose it under Apps… → Your new tab"))

        # One already here under that name (an older copy, or someone else's) is never replaced: this
        # one goes in beside it.
        hid, n = hp.id, 2
        while (homepages.HOME_DIR / hid).exists():
            hid, n = f"{hp.id}-{n}", n + 1
        hp.id = hid
        args = ["homepage", "add", link] + (["--name", hid] if hid != homepages.LINK_RE.match(link).group(1) else [])
        if not window.run_cli(args, added):
            window.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

    d.connect("response", chosen)
    d.present(window)
    return False
