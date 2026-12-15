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
    from .. import recipes
    if recipes.is_link(target):
        offer_recipe(window, target)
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
    if same:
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

    d.add_response("close", "Close" if same else "Cancel")
    if same:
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
        if same and response == "show":
            window.select(same)
            return
        if same and response == "apply":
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
            else:
                window.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(b.name)} is in your themes"))

        if not window.run_cli(["add", path], done):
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
