"""Edit colours: a theme as the starting point for a new one.

Opened from a theme's **Edit colours…**. The sixteen colours sit on the right, named for their job
(Ground, Text, the accents); pick one and set it by typing, by GNOME's colour chooser, or with the
eyedropper: click anywhere on the theme's picture (the median of a small patch, as the dot picker
samples), or on one of the picture's own main colours in the strip under it. The preview follows.

Nothing is ever overwritten (Brent, 2026-12-15): saving always makes a NEW theme, with its own name,
in the person's folder, noted "Based on <the original>". It keeps the original's picture and tmux
roles. Contrast is reported as you go, never forced.

The picture view (zoom, pan, pinch) is the dot picker's; only the clicks mean something else.
"""
from __future__ import annotations

import math
import threading
from pathlib import Path

from gi.repository import Adw, Gdk, GLib, Gtk, Pango

from .. import build, library, match
from ..palette import BASE16_KEYS, SHIPPED_WALLPAPERS_DIR, WALLPAPERS_DIR, Palette, hex_to_rgb
from . import livecolour
from .picker import WORK_SIDE, Picker, _surface

ROLES = {"base00": "Ground", "base01": "Panels", "base02": "Selection", "base03": "Comments",
         "base04": "Dim text", "base05": "Text", "base06": "Bright text", "base07": "Brightest",
         "base08": "Red", "base09": "Orange", "base0A": "Yellow", "base0B": "Green",
         "base0C": "Cyan", "base0D": "Blue", "base0E": "Purple", "base0F": "Brown"}
ROW = 22
STRIP = 30


def _hex(text: str) -> str | None:
    h = text.strip().lower()
    h = h if h.startswith("#") else "#" + h
    if len(h) == 4:
        h = "#" + "".join(ch * 2 for ch in h[1:])
    return h if len(h) == 7 and all(ch in "0123456789abcdef" for ch in h[1:]) else None


def kept_wallpaper(p: Palette) -> str | None:
    """The original's picture, said so that the new theme (another slug) still finds it."""
    path = p.wallpaper_path()
    if path is None:
        return p.wallpaper
    if path.parent in (WALLPAPERS_DIR, SHIPPED_WALLPAPERS_DIR):
        return path.name                 # a bare name: looked up in both folders
    return str(path)


class Editor(Picker):
    """Not a Picker: it borrows the picture view (zoom, pan, pinch) and nothing else."""

    def __init__(self, window, original: Palette, picture: str | None = None) -> None:
        Adw.Dialog.__init__(self, title=f"Edit {original.name}")
        from . import app as gui
        self.gui = gui
        self.window = window
        self.original = original
        self.colors = dict(original.colors)
        self.selected = "base05"
        # Opened while matching a picture (with "use it as its wallpaper" on): THAT picture is the
        # one to sample, and the new theme's wallpaper (Brent 2026-12-16: matched Vulcan, which has
        # no picture, and the editor gave him nothing to eyedrop from).
        self.matched = picture
        self.picture_path = Path(picture) if picture else original.wallpaper_path()
        self.picture_colours: list = []
        self.picked: tuple[float, float] | None = None
        self.view = (0.0, 0.0, 1.0)
        self.zoom = 1.0
        self.center = (0.5, 0.5)
        self.pointer = (0.0, 0.0)
        self.panning = False
        self.pan_from = (0.5, 0.5)
        self.drag_from = (0.0, 0.0)
        self.surface = self.work = None
        self.dots = []
        has_pic = self.picture_path is not None
        self.set_content_width(1360 if has_pic else 760)
        self.set_content_height(860)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title=f"Edit {original.name}",
                                                subtitle=(f"With {Path(picture).name} · saves as a new theme"
                                                          if picture else
                                                          "Saves as a new theme; this one stays as it is")))
        toolbar.add_top_bar(header)
        body = Gtk.Box(spacing=16, margin_start=16, margin_end=16, margin_top=8, margin_bottom=8)

        if has_pic:
            left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True)
            self.canvas = Gtk.DrawingArea(hexpand=True, vexpand=True)
            self.canvas.set_draw_func(self.draw_canvas)
            self.canvas.set_cursor_from_name("crosshair")
            drag = Gtk.GestureDrag(button=1)
            drag.connect("drag-begin", self.drag_begin)
            drag.connect("drag-update", self.drag_update)
            drag.connect("drag-end", self.drag_end)
            self.canvas.add_controller(drag)
            scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
            scroll.connect("scroll", self.on_scroll)
            self.canvas.add_controller(scroll)
            motion = Gtk.EventControllerMotion()
            motion.connect("motion", lambda _c, x, y: setattr(self, "pointer", (x, y)))
            self.canvas.add_controller(motion)
            pinch = Gtk.GestureZoom()
            pinch.connect("begin", self.pinch_begin)
            pinch.connect("scale-changed", self.pinch_changed)
            self.canvas.add_controller(pinch)
            self.hint = Gtk.Label(xalign=0, wrap=True, hexpand=True, css_classes=["dim-label"],
                                  label="Eyedropper: click the picture to set the colour you picked on the "
                                        "right. Pinch or Ctrl+scroll to zoom; when zoomed, drag to move around.")
            zoom_row = Gtk.Box(spacing=6)
            zoom_row.append(self.hint)
            for label, tip, act in (("−", "Zoom out", lambda: self.zoom_at(1 / 1.5)),
                                    ("+", "Zoom in", lambda: self.zoom_at(1.5)),
                                    ("Fit", "The whole picture", lambda: self.zoom_to(1.0))):
                b = Gtk.Button(label=label, tooltip_text=tip, valign=Gtk.Align.CENTER)
                b.connect("clicked", lambda _b, a=act: a())
                zoom_row.append(b)
            self.zoom_label = Gtk.Label(label="100%", width_chars=5, css_classes=["dim-label", "numeric"])
            zoom_row.append(self.zoom_label)
            self.strip = Gtk.DrawingArea(content_height=STRIP)
            self.strip.set_draw_func(self.draw_strip)
            self.strip.set_cursor_from_name("pointer")
            tap = Gtk.GestureClick()
            tap.connect("pressed", self.strip_pressed)
            self.strip.add_controller(tap)
            strip_motion = Gtk.EventControllerMotion()
            strip_motion.connect("motion", self.strip_hover)
            self.strip.add_controller(strip_motion)
            left.append(self.canvas)
            left.append(Gtk.Label(label="The picture's main colours", xalign=0, css_classes=["caption-heading"]))
            left.append(self.strip)
            left.append(zoom_row)
            body.append(left)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, width_request=400,
                        hexpand=not has_pic)
        self.preview = Gtk.DrawingArea(content_height=250)
        self.preview.set_draw_func(self.draw_preview)
        self.slots = Gtk.DrawingArea(content_height=16 * ROW + 4)
        self.slots.set_draw_func(self.draw_slots)
        self.slots.set_cursor_from_name("pointer")
        self.slots.set_tooltip_text("Pick the colour to change")
        pick = Gtk.GestureClick()
        pick.connect("pressed", self.slot_pressed)
        self.slots.add_controller(pick)

        # The colour being changed: typed, chosen, or set from the picture.
        panel = Gtk.Box(spacing=6)
        self.sel_label = Gtk.Label(xalign=0, hexpand=True, css_classes=["heading"])
        self.entry = Gtk.Entry(width_chars=9, max_length=7)
        self.entry.connect("activate", lambda *_: self.commit_entry())
        set_b = Gtk.Button(label="Set")
        set_b.connect("clicked", lambda *_: self.commit_entry())
        choose = Gtk.Button(icon_name="color-select-symbolic", tooltip_text="Choose a colour…")
        choose.connect("clicked", lambda b: self.open_chooser(b))
        self.back = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Back to the original colour")
        self.back.connect("clicked", lambda *_: self.set_colour(self.selected, self.original.colors[self.selected]))
        for w in (self.sel_label, self.entry, set_b, choose, self.back):
            panel.append(w)
        self.reading = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        for w in (self.preview, self.slots, panel, self.reading):
            right.append(w)
        body.append(right)

        bottom = Gtk.Box(spacing=10, margin_start=16, margin_end=16, margin_top=4, margin_bottom=14)
        bottom.append(Gtk.Label(label="New name"))
        self.name = Gtk.Entry(text=self.free_name(f"{original.name} 2"), hexpand=True)
        self.name.connect("changed", lambda *_: self.check_name())
        bottom.append(self.name)
        self.reset = Gtk.Button(label="Undo all", tooltip_text=f"Every colour back to {original.name}'s")
        self.reset.connect("clicked", lambda *_: self.undo_all())
        self.save = Gtk.Button(label="Save as new theme")
        self.save.connect("clicked", lambda *_: self.save_theme(apply=False))
        self.save_apply = Gtk.Button(label="Save and apply", css_classes=["suggested-action"])
        self.save_apply.connect("clicked", lambda *_: self.save_theme(apply=True))
        for w in (self.reset, self.save, self.save_apply):
            bottom.append(w)

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        page.append(body)
        page.append(bottom)
        toolbar.set_content(page)
        self.set_child(toolbar)
        self.refresh()
        if has_pic:
            threading.Thread(target=self.load, daemon=True).start()

    # ---- the picture

    def load(self) -> None:
        try:
            im = match.open_rgb(self.picture_path)
            work = im.copy()
            work.thumbnail((WORK_SIDE, WORK_SIDE))
            colours = match.eyedropper_colours(self.picture_path)
            GLib.idle_add(self.loaded, work, colours)
        except Exception as e:  # noqa: BLE001 — the editor works without the picture
            GLib.idle_add(lambda: (self.hint.set_label(f"Couldn't read the picture: {e}"), False)[-1])

    def loaded(self, work, colours) -> bool:
        self.work, self.surface = work, _surface(work)
        self.picture_colours = colours
        self.canvas.queue_draw()
        self.strip.queue_draw()
        return False

    def draw_canvas(self, _area, cr, w: int, h: int) -> None:
        if self.surface is None:
            return
        import cairo
        sw, sh = self.surface.get_width(), self.surface.get_height()
        ox, oy, scale = self.compute_view()
        cr.save()
        cr.rectangle(0, 0, w, h)
        cr.clip()
        self.gui.rounded(cr, ox, oy, sw * scale, sh * scale, 10)
        cr.clip()
        cr.translate(ox, oy)
        cr.scale(scale, scale)
        cr.set_source_surface(self.surface, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_NEAREST if scale > 2 else cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()
        if self.picked:
            x, y = self.to_canvas(*self.picked)
            for r, rgb in ((11, (0, 0, 0)), (9, (1, 1, 1))):
                cr.new_sub_path()
                cr.arc(x, y, r, 0, 2 * math.pi)
                cr.set_source_rgb(*rgb)
                cr.set_line_width(2)
                cr.stroke()

    def drag_begin(self, _g, x: float, y: float) -> None:
        self.drag_from = (x, y)
        self.panning = False
        self.pan_from = self.center

    def drag_update(self, _g, dx: float, dy: float) -> None:
        if self.surface is None or self.zoom <= 1 or not (self.panning or math.hypot(dx, dy) >= 4):
            return
        self.panning = True
        _ox, _oy, s = self.view
        self.center = (self.pan_from[0] - dx / (self.surface.get_width() * s),
                       self.pan_from[1] - dy / (self.surface.get_height() * s))
        self.compute_view()
        self.canvas.queue_draw()

    def drag_end(self, _g, dx: float, dy: float) -> None:
        if self.panning or math.hypot(dx, dy) >= 4 or self.work is None:
            return
        spot = self.to_picture(*self.drag_from)
        if spot:
            self.picked = spot
            self.set_colour(self.selected, "#%02x%02x%02x" % build.sample(self.work, *spot, self.reach()))

    def strip_at(self, x: float) -> int | None:
        n = len(self.picture_colours)
        if not n:
            return None
        i = int(x // (self.strip.get_width() / n))
        return i if 0 <= i < n else None

    def strip_pressed(self, _g, _n, x: float, _y: float) -> None:
        i = self.strip_at(x)
        if i is not None:
            self.picked = None
            self.set_colour(self.selected, self.picture_colours[i].hex)

    def strip_hover(self, _c, x: float, _y: float) -> None:
        i = self.strip_at(x)
        if i is not None:
            s = self.picture_colours[i]
            self.strip.set_tooltip_text(f"{s.hex} · {s.share * 100:.0f}% of the picture. "
                                        f"Click to use it for {ROLES[self.selected]}.")

    def draw_strip(self, _area, cr, w: int, h: int) -> None:
        n = len(self.picture_colours)
        if not n:
            return
        cw = w / n
        for i, s in enumerate(self.picture_colours):
            self.gui.rounded(cr, i * cw + 2, 2, cw - 4, h - 4, 6)
            self.gui.set_source(cr, s.hex)
            cr.fill()

    # ---- the colours

    def palette(self) -> Palette:
        o = self.original
        return Palette(name=self.name.get_text().strip() or "Untitled", slug=self.slug(),
                       description=f"Based on {o.name}.", colors=dict(self.colors),
                       wallpaper=self.matched or kept_wallpaper(o), overrides={k: dict(v) for k, v in o.overrides.items()})

    def changed(self) -> bool:
        # A new picture alone is a new theme, even before a colour moves.
        return self.colors != self.original.colors or (
            self.matched is not None and self.original.wallpaper_path() != Path(self.matched))

    def set_colour(self, k: str, hexv: str) -> None:
        self.colors[k] = hexv
        self.refresh()

    def undo_all(self) -> None:
        self.colors = dict(self.original.colors)
        self.picked = None
        self.refresh()

    def commit_entry(self) -> None:
        h = _hex(self.entry.get_text())
        if h is None:
            self.entry.add_css_class("error")
            return
        self.set_colour(self.selected, h)

    def open_chooser(self, button: Gtk.Widget) -> None:
        """The colour chooser with the theme following the drag (`livecolour`); Cancel puts
        the colour back."""
        k = self.selected
        before = self.colors[k]

        def preview(hx: str) -> None:
            self.colors[k] = hx
            self.refresh()

        def measure(hx: str) -> str:
            other = "base05" if k == "base00" else "base00"
            r = build.contrast(hex_to_rgb(hx), hex_to_rgb(self.colors[other]))
            return f"{r:.1f}:1 on the {'text' if k == 'base00' else 'ground'}"

        livecolour.choose_live(button, f"A colour for {ROLES[k]}", before, preview,
                               lambda hx: self.set_colour(k, hx if hx is not None else before),
                               measure)

    def ratio(self, k: str) -> float:
        return build.contrast(hex_to_rgb(self.colors[k]), hex_to_rgb(self.colors["base00"]))

    def refresh(self) -> None:
        k = self.selected
        self.sel_label.set_label(f"{ROLES[k]}  ({k})")
        self.entry.set_text(self.colors[k])
        self.entry.remove_css_class("error")
        self.back.set_sensitive(self.colors[k] != self.original.colors[k])
        text = self.ratio("base05")
        warn = "  ⚠ below 4.5, the usual floor for reading" if text < 4.5 else ""
        n = sum(1 for s in BASE16_KEYS if self.colors[s] != self.original.colors[s])
        self.reading.set_label(f"Text on ground: {text:.1f}:1{warn}\n"
                               + (f"{n} of 16 colours changed." if n else
                                  "A new picture; no colours changed yet." if self.changed() else
                                  "Nothing changed yet."))
        self.reset.set_sensitive(n > 0)
        self.check_name()
        for area in (self.preview, self.slots) + ((self.canvas,) if self.picture_path else ()):
            area.queue_draw()

    def slot_pressed(self, gesture, _n, _x: float, y: float) -> None:
        row = int((y - 2) // ROW)
        if 0 <= row < len(BASE16_KEYS):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.selected = BASE16_KEYS[row]
            self.refresh()
            self.entry.grab_focus()

    def draw_preview(self, _area, cr, w: int, h: int) -> None:
        self.gui.draw_scheme(cr, w, h, self.palette(), self.gui.PREVIEW_ROWS[:9], 9.5, 18,
                             title=self.name.get_text().strip() or "Untitled")

    def draw_slots(self, _area, cr, w: int, _h: int) -> None:
        mono = Pango.FontDescription.from_string("Monospace 9")
        sans = Pango.FontDescription.from_string("Sans 9")
        bold = Pango.FontDescription.from_string("Sans Bold 9")
        fg = self.window.colors.get("base05", "#888888")
        for i, k in enumerate(BASE16_KEYS):
            y = 2 + i * ROW
            if k == self.selected:
                self.gui.rounded(cr, 0, y - 2, w, ROW, 6)
                self.gui.set_source(cr, fg, 0.14)
                cr.fill()
            self.gui.rounded(cr, 6, y + 1, 28, 16, 4)
            self.gui.set_source(cr, self.colors[k])
            cr.fill()
            if self.colors[k] != self.original.colors[k]:      # the original, as a small corner
                self.gui.rounded(cr, 26, y + 9, 8, 8, 2)
                self.gui.set_source(cr, self.original.colors[k])
                cr.fill()
            self.gui.set_source(cr, fg)
            changed = self.colors[k] != self.original.colors[k]
            self.gui.draw_text(cr, ("✎ " if changed else "") + ROLES[k], bold if k == self.selected else sans, 44, y)
            self.gui.draw_text(cr, self.colors[k], mono, 160, y)
            if k not in ("base00", "base01", "base02"):
                self.gui.set_source(cr, fg, 0.7)
                self.gui.draw_text(cr, f"{self.ratio(k):.1f}:1", mono, 240, y)

    # ---- saving: always a new theme

    def check_name(self) -> None:
        taken = library.exists(self.slug())
        ok = self.changed() and not taken and bool(self.name.get_text().strip())
        self.save.set_sensitive(ok)
        self.save_apply.set_sensitive(ok)
        tip = ("There's already a theme with this name" if taken else
               None if self.changed() else "Change a colour first")
        self.name.set_tooltip_text(tip if taken else None)
        self.save.set_tooltip_text(tip)
        self.save_apply.set_tooltip_text(tip)
        (self.name.add_css_class if taken else self.name.remove_css_class)("error")
        self.preview.queue_draw()

    def save_theme(self, apply: bool) -> None:
        if not (self.changed() and self.name.get_text().strip()) or library.exists(self.slug()):
            self.check_name()
            return
        p = self.palette()
        p.to_toml(library.new_path(p.slug))
        library.changed()
        self.close()
        self.window.theme_built(p.slug, apply)
