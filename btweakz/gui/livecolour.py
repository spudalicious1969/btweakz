"""A colour chooser that shows its colour IN THE THEME while you drag.

GTK's own `Gtk.ColorDialog` answers once, on Select: the theme preview can't follow the drag,
and its custom editor hid its own swatch below a scroll (Brent, 2026-12-18: "as i move the
selector around, there is no preview of the color"). This one lives in a popover pointing LEFT
from the sixteen colours, so it covers the picture and never the preview, and every move is
handed to `on_change` (coalesced: one call in flight, always the latest colour).

Select keeps it; Cancel, Escape or a click outside puts the starting colour back. Nothing is
kept that wasn't chosen.

⚠ `Gtk.ColorChooserWidget` is deprecated since GTK 4.10 and it is still the only stock widget
whose colour can be read DURING a drag. If GTK 5 drops it, this is the file to rewrite.
"""
from __future__ import annotations

import warnings
from typing import Callable

from gi.repository import Gdk, GLib, Gtk


def _hex(rgba: Gdk.RGBA) -> str:
    return "#%02x%02x%02x" % tuple(round(c * 255) for c in (rgba.red, rgba.green, rgba.blue))


def choose_live(parent: Gtk.Widget, title: str, start: str, on_change: Callable[[str], None],
                on_done: Callable[[str | None], None], measure: Callable[[str], str],
                pointing_to: Gdk.Rectangle | None = None) -> Gtk.Popover:
    """Open the chooser on `parent`. `on_change(hex)` per move; `on_done(hex)` on Select,
    `on_done(None)` on anything else (the caller puts `start` back). `measure(hex)` is the
    line under the swatch, e.g. its contrast on the ground."""
    rgba = Gdk.RGBA()
    rgba.parse(start)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        chooser = Gtk.ColorChooserWidget(use_alpha=False, show_editor=True)
    chooser.set_rgba(rgba)

    swatch = Gtk.DrawingArea(content_width=56, content_height=40)
    code = Gtk.Label(xalign=0, selectable=True, css_classes=["heading", "monospace"])
    reading = Gtk.Label(xalign=0, css_classes=["dim-label", "numeric"])
    current = {"hex": start, "pending": False, "done": False}

    def draw(_a, cr, w, h) -> None:
        c = Gdk.RGBA()
        c.parse(current["hex"])
        cr.set_source_rgb(c.red, c.green, c.blue)
        cr.rectangle(0, 0, w, h)
        cr.fill()

    swatch.set_draw_func(draw)

    def show(hx: str) -> None:
        code.set_label(hx)
        reading.set_label(measure(hx))
        swatch.queue_draw()

    def flush() -> bool:
        current["pending"] = False
        if not current["done"]:
            on_change(current["hex"])
            show(current["hex"])
        return GLib.SOURCE_REMOVE

    def moved(*_) -> None:
        current["hex"] = _hex(chooser.get_rgba())
        if not current["pending"]:   # coalesce: a slow rebuild must never queue up a backlog
            current["pending"] = True
            GLib.idle_add(flush)

    chooser.connect("notify::rgba", moved)
    chooser.connect("color-activated", lambda *_: select())   # double-click / Enter

    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=10, margin_bottom=10,
                  margin_start=10, margin_end=10)
    box.append(Gtk.Label(label=title, xalign=0, css_classes=["heading"]))
    box.append(chooser)
    row = Gtk.Box(spacing=10)
    row.append(swatch)
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
    words.append(code)
    words.append(reading)
    row.append(words)
    cancel = Gtk.Button(label="Cancel", valign=Gtk.Align.CENTER)
    ok = Gtk.Button(label="Select", css_classes=["suggested-action"], valign=Gtk.Align.CENTER)
    row.append(cancel)
    row.append(ok)
    box.append(row)
    show(start)

    pop = Gtk.Popover(child=box)
    pop.set_parent(parent)
    if pointing_to is not None:
        pop.set_pointing_to(pointing_to)
    pop.set_position(Gtk.PositionType.LEFT)

    def finish(result: str | None) -> None:
        if current["done"]:
            return
        current["done"] = True
        on_done(result)

    def select() -> None:
        current["hex"] = _hex(chooser.get_rgba())
        finish(current["hex"])
        pop.popdown()

    ok.connect("clicked", lambda *_: select())
    cancel.connect("clicked", lambda *_: pop.popdown())
    # Escape, a click outside, Cancel: all the same, the colour goes back.
    pop.connect("closed", lambda p: (finish(None), GLib.idle_add(p.unparent)))
    pop.popup()
    return pop
