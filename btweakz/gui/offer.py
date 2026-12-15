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
