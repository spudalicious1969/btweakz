"""The dot picker: make an exact-match theme from a picture by pointing at its colours.

Opened from the match strip ("Build one from it…"). The picture fills the left; dots sit on it,
each filled with the colour it samples and labelled with its job. Drag to move, click empty
picture to add an accent, right-click a dot to change its job, pin it or remove it. The preview
and the sixteen colours on the right follow every move. `btweakz/build.py` does the work; this
only places dots and shows the result.

Same rule as everywhere in btweakz: every colour is a sample of the picture, no model involved.
"""
from __future__ import annotations

import math
import re
import threading
from pathlib import Path

import cairo
from gi.repository import Adw, Gdk, GLib, Gtk, Pango, PangoCairo

from .. import build, infer, library, match
from . import livecolour
from ..palette import BASE16_KEYS, ROLES


def named(note: str) -> str:
    """A build note in the window's words: "base0D again" reads "Blue again"."""
    return re.sub(r"\bbase0[0-9A-F]\b", lambda m: ROLES[m.group()], note)


DOT_R = 11
HIT_R = 18
WORK_SIDE = 1600   # dots sample a copy this size: a drag resamples every dot, and must keep up
ROLE_LABELS = {"ground": "Ground", "panel": "Panels", "text": "Text", "light": "Lightest"}
MENU_ROLES = [("ground", "Ground (the background)"), ("panel", "Panels (bars, sidebars)"),
              ("text", "Text"), ("light", "Lightest (bright text)"), ("accent", "An accent colour")]


def _surface(im) -> cairo.ImageSurface:
    """A Pillow picture as a cairo surface (premultiplied BGRA; an opaque picture needs no maths)."""
    data = bytearray(im.convert("RGBA").tobytes("raw", "BGRA"))
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, im.width, im.height,
                                              im.width * 4)


class Picker(Adw.Dialog):
    def __init__(self, window, path: str, keep_dark: bool) -> None:
        super().__init__(title="Build a theme", content_width=1360, content_height=860)
        from . import app as gui   # the card drawing lives there; imported late to avoid a cycle
        self.gui = gui
        self.window = window
        self.path = path
        self.keep_dark = keep_dark
        self.dots: list[build.Dot] = []
        self.built: build.Built | None = None
        self.dragging: int | None = None
        self.drag_from = (0.0, 0.0)
        self.adding = False
        self.view = (0.0, 0.0, 1.0)     # picture offset x, y and scale on the canvas
        self.zoom = 1.0                  # 1 = the whole picture fits
        self.center = (0.5, 0.5)         # the picture point (fractions) at the canvas centre
        self.pointer = (0.0, 0.0)
        self.panning = False
        self.pan_from = (0.5, 0.5)
        self.typed: dict[str, str] = {}  # slot -> "#rrggbb" the person typed in
        # Invent the missing colours: the option chosen (it follows the dots live), what it put
        # in (slot -> (hex, the file's note), laid over the build), and the slots the person sent
        # back to the picture's (never invented again until "Remove invented colours").
        self.invent_key: str | None = None
        self.invented: dict[str, tuple[str, str]] = {}
        self.declined: set[str] = set()
        self.missing: dict[str, str] = {}
        self.base_colors: dict[str, str] = {}
        self.im = self.work = self.surface = None

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title="Build a theme", subtitle=Path(path).name))
        toolbar.add_top_bar(header)

        body = Gtk.Box(spacing=16, margin_start=16, margin_end=16, margin_top=8, margin_bottom=8)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True)
        self.canvas = Gtk.DrawingArea(hexpand=True, vexpand=True)
        self.canvas.set_draw_func(self.draw_canvas)
        drag = Gtk.GestureDrag(button=1)
        drag.connect("drag-begin", self.drag_begin)
        drag.connect("drag-update", self.drag_update)
        drag.connect("drag-end", self.drag_end)
        self.canvas.add_controller(drag)
        menu = Gtk.GestureClick(button=3)
        menu.connect("pressed", self.menu_pressed)
        self.canvas.add_controller(menu)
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
                              label="Drag a dot onto the colour you mean. Click the picture to add an "
                                    "accent colour. Right-click a dot to change its job, pin it as the "
                                    "accent, or remove it. Pinch or Ctrl+scroll to zoom; when zoomed, "
                                    "drag the picture to move around.")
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
        left.append(self.canvas)
        left.append(zoom_row)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, width_request=380)
        self.preview = Gtk.DrawingArea(content_height=250)
        self.preview.set_draw_func(self.draw_preview)
        self.slots = Gtk.DrawingArea(content_height=16 * 20 + 4)
        self.slots.set_draw_func(self.draw_slots)
        self.slots.set_cursor_from_name("pointer")
        self.slots.set_tooltip_text("Click a colour to type one in")
        pick = Gtk.GestureClick()
        pick.connect("pressed", self.slot_pressed)
        self.slots.add_controller(pick)
        self.warn = Gtk.Label(xalign=0, wrap=True, visible=False, css_classes=["warning"])
        typed_hint = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label", "caption"],
                               label="Click any colour to type one in (✎), for what the picture doesn't have.")
        self.invent_btn = Gtk.MenuButton(label="Invent the missing colours…", halign=Gtk.Align.START)
        self.invent_btn.set_create_popup_func(lambda b: b.set_popover(self.invent_popover()))
        for w in (self.preview, self.slots, typed_hint, self.invent_btn, self.warn):
            right.append(w)
        body.append(left)
        body.append(right)

        bottom = Gtk.Box(spacing=10, margin_start=16, margin_end=16, margin_top=4, margin_bottom=14)
        bottom.append(Gtk.Label(label="Name"))
        self.name = Gtk.Entry(text=self.free_name(Path(path).stem.replace("-", " ").replace("_", " ").title()),
                              hexpand=True)
        self.name.connect("changed", lambda *_: self.check_name())
        bottom.append(self.name)
        self.over = Gtk.Button(label="Start over", tooltip_text="A fresh first draft of the dots")
        self.over.connect("clicked", lambda *_: self.start_over())
        self.save = Gtk.Button(label="Save")
        self.save.connect("clicked", lambda *_: self.save_theme(apply=False))
        self.save_apply = Gtk.Button(label="Save and apply", css_classes=["suggested-action"])
        self.save_apply.connect("clicked", lambda *_: self.save_theme(apply=True))
        for w in (self.over, self.save, self.save_apply):
            bottom.append(w)

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        page.append(body)
        page.append(bottom)
        toolbar.set_content(page)
        self.set_child(toolbar)
        self.set_busy(True)
        threading.Thread(target=self.load, daemon=True).start()

    # ---- loading

    def load(self) -> None:
        try:
            im = match.open_rgb(Path(self.path))
            work = im.copy()
            work.thumbnail((WORK_SIDE, WORK_SIDE))
            self.small = work.copy()
            self.small.thumbnail((400, 400))   # what infer hears the picture's light from
            shown = work   # what you see is what the dots sample: zoomed in, that's the pixel
            dots = build.auto_dots(self.path, keep_dark=self.keep_dark, im=work)
            GLib.idle_add(self.loaded, im, work, shown, dots)
        except Exception as e:
            GLib.idle_add(self.failed, e)

    def loaded(self, im, work, shown, dots) -> bool:
        self.im, self.work, self.surface = im, work, _surface(shown)
        self.dots = dots
        self.set_busy(False)
        self.rebuild()
        return False

    def failed(self, e) -> bool:
        self.hint.set_label(f"Couldn't read the picture: {e}")
        return False

    def set_busy(self, busy: bool) -> None:
        for w in (self.over, self.save, self.save_apply):
            w.set_sensitive(not busy)

    def start_over(self) -> None:
        self.set_busy(True)

        def work() -> None:
            dots = build.auto_dots(self.path, keep_dark=self.keep_dark, im=self.work)
            GLib.idle_add(lambda: (setattr(self, "dots", dots), self.set_busy(False), self.rebuild(), False)[-1])

        threading.Thread(target=work, daemon=True).start()

    # ---- the theme

    def rebuild(self) -> None:
        if self.work is None:
            return
        try:
            name = self.name.get_text().strip() or "Untitled"
            base = build.build(self.path, self.dots, name=name, im=self.work, typed=self.typed)
            self.base_colors = base.palette.colors
            self.missing = infer.unusable(self.base_colors, set(self.typed) | self.declined)
            if self.invent_key:
                opts = infer.options(self.base_colors, self.missing, self.small)
                self.set_invented(next((o for o in opts if o.key == self.invent_key), None))
            self.built = (build.build(self.path, self.dots, name=name, im=self.work, typed=self.typed,
                                      invented=self.invented) if self.invented else base)
            problems = list(self.built.warnings)
        except ValueError as e:
            # Missing a ground or text dot: keep showing the last good theme, say what's needed.
            problems = [str(e).capitalize() + "."]
        self.update_invent_button()
        self.warn.set_label("\n".join(f"⚠ {w}" for w in problems))
        self.warn.set_visible(bool(problems))
        self.check_name()
        for area in (self.canvas, self.preview, self.slots):
            area.queue_draw()

    def free_name(self, base: str) -> str:
        """The picture's name, or "<name> 2", "3"… when a theme already has it (dear-moon.png)."""
        name, n = base, 1
        while library.exists(build._slugify(name)):
            n += 1
            name = f"{base} {n}"
        return name

    def slug(self) -> str:
        return build._slugify(self.name.get_text().strip() or "untitled")

    def check_name(self) -> None:
        taken = library.exists(self.slug())
        ok = self.built is not None and not taken and self.work is not None and self.complete()
        self.save.set_sensitive(ok)
        self.save_apply.set_sensitive(ok)
        self.name.set_tooltip_text("There's already a theme with this name" if taken else None)
        if taken:
            self.name.add_css_class("error")
        else:
            self.name.remove_css_class("error")

    def complete(self) -> bool:
        roles = {d.role for d in self.dots}
        return (("ground" in roles or "base00" in self.typed)
                and ("text" in roles or "base05" in self.typed))

    def save_theme(self, apply: bool) -> None:
        name = self.name.get_text().strip()
        if not name or self.built is None or not self.complete():
            return
        # Rebuild with the final name and slug, so the file and its [meta] agree.
        b = build.build(self.path, self.dots, name=name, slug=self.slug(), im=self.work, typed=self.typed,
                        invented=self.invented)
        if library.exists(b.palette.slug):
            self.check_name()
            return
        library.new_path(b.palette.slug).write_text(build.to_toml(b))
        library.changed()
        self.close()
        self.window.theme_built(b.palette.slug, apply)

    # ---- drawing

    def draw_canvas(self, _area, cr, w: int, h: int) -> None:
        if self.surface is None:
            return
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
        # Zoomed in, show pixels as crisp squares: you can see exactly which colour a dot is on.
        cr.get_source().set_filter(cairo.FILTER_NEAREST if scale > 2 else cairo.FILTER_GOOD)
        cr.paint()
        cr.restore()

        slots = self.built.dot_slots if self.built else []
        font = Pango.FontDescription.from_string("Sans Bold 8.5")
        spots = [self.to_canvas(d.x, d.y) for d in self.dots]
        for d, (x, y) in zip(self.dots, spots):
            # The dot: filled with what it samples, ringed in white and black so it shows on anything.
            cr.new_sub_path()
            cr.arc(x, y, DOT_R + 2, 0, 2 * math.pi)
            cr.set_source_rgba(0, 0, 0, 0.75)
            cr.fill()
            cr.new_sub_path()
            cr.arc(x, y, DOT_R, 0, 2 * math.pi)
            cr.set_source_rgb(1, 1, 1)
            cr.fill()
            cr.new_sub_path()
            cr.arc(x, y, DOT_R - 2.5, 0, 2 * math.pi)
            if d.rgb:
                self.gui.set_source(cr, d.hex)
            cr.fill()

        # Labels after every dot, each in the first clear spot: right, left, above, below.
        taken = [(x - DOT_R - 2, y - DOT_R - 2, 2 * DOT_R + 4, 2 * DOT_R + 4) for x, y in spots]

        def clear(r) -> bool:
            return 0 <= r[0] and r[0] + r[2] <= w and 0 <= r[1] and r[1] + r[3] <= h and not any(
                r[0] < t[0] + t[2] and t[0] < r[0] + r[2] and r[1] < t[1] + t[3] and t[1] < r[1] + r[3]
                for t in taken)

        for i, (d, (x, y)) in enumerate(zip(self.dots, spots)):
            slot = slots[i] if i < len(slots) else None
            if d.role == "accent":
                label = ("★ " if d.pinned else "") + (build.SLOT_NAMES[slot] if slot else "not used")
                if slot in self.invented:
                    label += ", replaced"   # its colour couldn't do the job; an invented one stands in
            else:
                label = ROLE_LABELS[d.role] if slot else ROLE_LABELS[d.role] + " (spare)"
            layout = PangoCairo.create_layout(cr)
            layout.set_font_description(font)
            layout.set_text(label, -1)
            tw, th = layout.get_pixel_size()
            bw, bh = tw + 10, th + 4
            options = [(x + DOT_R + 5, y - bh / 2), (x - DOT_R - 5 - bw, y - bh / 2),
                       (x - bw / 2, y - DOT_R - 5 - bh), (x - bw / 2, y + DOT_R + 5)]
            lx, ly = next(((ox, oy) for ox, oy in options if clear((ox, oy, bw, bh))), options[0])
            taken.append((lx, ly, bw, bh))
            self.gui.rounded(cr, lx, ly, bw, bh, bh / 2)
            cr.set_source_rgba(0, 0, 0, 0.72)
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.move_to(lx + 5, ly + 2)
            PangoCairo.show_layout(cr, layout)

    def draw_preview(self, _area, cr, w: int, h: int) -> None:
        if self.built:
            p = self.built.palette
            self.gui.draw_scheme(cr, w, h, p, self.gui.PREVIEW_ROWS[:9], 9.5, 18,
                                 title=self.name.get_text().strip() or "Untitled")

    def draw_slots(self, _area, cr, w: int, _h: int) -> None:
        if not self.built:
            return
        b = self.built
        mono = Pango.FontDescription.from_string("Monospace 8.5")
        sans = Pango.FontDescription.from_string("Sans 8.5")
        fg = self.window.colors.get("base05", "#888888")
        for i, k in enumerate(BASE16_KEYS):
            y = 2 + i * 20
            self.gui.rounded(cr, 0, y, 26, 16, 4)
            self.gui.set_source(cr, b.palette.colors[k])
            cr.fill()
            self.gui.set_source(cr, fg)
            ratio = f"{b.contrast[k]:.1f}:1" if k in b.contrast else ""
            self.gui.draw_text(cr, ROLES[k], sans, 34, y)
            self.gui.draw_text(cr, f"{b.palette.colors[k]}  {ratio:>6}", mono, 108, y)
            self.gui.set_source(cr, fg, 0.7)
            note = named(b.notes.get(k, ""))
            mark = "✦ " if k in self.invented else "✎ " if k in self.typed else ""
            self.gui.draw_text(cr, mark + note, sans, 240, y, w - 240)

    # ---- zoom

    def compute_view(self) -> tuple[float, float, float]:
        """Offset and scale for the current zoom and centre, clamped so the picture covers the view."""
        w, h = self.canvas.get_width(), self.canvas.get_height()
        sw, sh = self.surface.get_width(), self.surface.get_height()
        s = min(w / sw, h / sh) * self.zoom
        cx, cy = self.center
        pw, ph = sw * s, sh * s
        cx = 0.5 if pw <= w else min(max(cx, w / 2 / pw), 1 - w / 2 / pw)
        cy = 0.5 if ph <= h else min(max(cy, h / 2 / ph), 1 - h / 2 / ph)
        self.center = (cx, cy)
        self.view = (w / 2 - cx * pw, h / 2 - cy * ph, s)
        return self.view

    def zoom_to(self, z: float, x: float | None = None, y: float | None = None) -> None:
        """Zoom, keeping the picture point under (x, y) where it is (the canvas centre by default)."""
        if self.surface is None:
            return
        w, h = self.canvas.get_width(), self.canvas.get_height()
        x = w / 2 if x is None else x
        y = h / 2 if y is None else y
        ox, oy, s = self.compute_view()
        sw, sh = self.surface.get_width(), self.surface.get_height()
        fx, fy = (x - ox) / (sw * s), (y - oy) / (sh * s)
        self.zoom = min(32.0, max(1.0, z))
        s2 = min(w / sw, h / sh) * self.zoom
        self.center = (fx - (x - w / 2) / (sw * s2), fy - (y - h / 2) / (sh * s2))
        self.compute_view()
        self.zoom_label.set_label(f"{round(self.zoom * 100)}%")
        self.canvas.queue_draw()

    def zoom_at(self, factor: float, x: float | None = None, y: float | None = None) -> None:
        self.zoom_to(self.zoom * factor, x, y)

    def on_scroll(self, ctl, dx: float, dy: float) -> bool:
        if self.surface is None:
            return False
        wheel = ctl.get_unit() == Gdk.ScrollUnit.WHEEL
        if ctl.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK:
            self.zoom_at(1.15 ** (-dy if wheel else -dy / 10), *self.pointer)
            return True
        if self.zoom > 1:
            # Plain scroll (two fingers on a touchpad) moves around the zoomed picture.
            step = 40 if wheel else 1
            ox, oy, s = self.view
            cx, cy = self.center
            self.center = (cx + dx * step / (self.surface.get_width() * s),
                           cy + dy * step / (self.surface.get_height() * s))
            self.compute_view()
            self.canvas.queue_draw()
            return True
        return False

    def pinch_begin(self, gesture, _seq) -> None:
        self.pinch_zoom = self.zoom
        ok, x, y = gesture.get_bounding_box_center()
        self.pinch_at = (x, y) if ok else self.pointer

    def pinch_changed(self, _gesture, scale: float) -> None:
        self.zoom_to(self.pinch_zoom * scale, *self.pinch_at)

    # ---- typing a colour in

    def slot_pressed(self, gesture, _n, x: float, y: float) -> None:
        row = int((y - 2) // 20)
        if not (0 <= row < len(BASE16_KEYS)) or self.built is None:
            return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        k = BASE16_KEYS[row]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=8, margin_bottom=8,
                      margin_start=8, margin_end=8)
        pop = Gtk.Popover(child=box)
        pop.set_parent(self.slots)
        pop.set_pointing_to(Gdk.Rectangle(0, 2 + row * 20, 26, 16))
        pop.set_position(Gtk.PositionType.LEFT)
        box.append(Gtk.Label(label=f"{ROLES[k]}: {named(self.built.notes.get(k, ''))}", xalign=0, css_classes=["heading"]))
        row_box = Gtk.Box(spacing=6)
        entry = Gtk.Entry(text=self.built.palette.colors[k], width_chars=9, max_length=7)
        set_b = Gtk.Button(label="Set", css_classes=["suggested-action"])
        row_box.append(entry)
        row_box.append(set_b)
        box.append(row_box)
        choose = Gtk.Button(label="Choose a colour…")
        box.append(choose)
        if k in self.typed or k in self.invented:
            back = Gtk.Button(label="Back to the picture's")
            back.connect("clicked", lambda *_: (pop.popdown(), self.untype(k)))
            box.append(back)

        def commit(*_):
            if self.type_in(k, entry.get_text()):
                pop.popdown()
            else:
                entry.add_css_class("error")

        entry.connect("activate", commit)
        set_b.connect("clicked", commit)

        def open_chooser(*_):
            pop.popdown()
            self.choose_live(k, row)

        choose.connect("clicked", open_chooser)
        pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
        pop.popup()
        entry.grab_focus()

    def choose_live(self, k: str, row: int) -> None:
        """The colour chooser, with the theme following the drag (`livecolour`). Each move is
        previewed as a typed colour; Cancel puts typed/invented/declined back exactly as they
        were, so a look at a colour never costs the one that was there."""
        saved = (dict(self.typed), dict(self.invented), set(self.declined))

        def preview(hx: str) -> None:
            self.typed[k] = hx
            self.invented.pop(k, None)
            self.rebuild()

        def done(hx: str | None) -> None:
            if hx is not None:
                self.type_in(k, hx)
                return
            self.typed, self.invented, self.declined = dict(saved[0]), dict(saved[1]), set(saved[2])
            self.rebuild()

        def measure(hx: str) -> str:
            ground = self.built.palette.colors["base05" if k == "base00" else "base00"]
            r = build.contrast(build.hex_to_rgb(hx), build.hex_to_rgb(ground))
            return f"{r:.1f}:1 on the {'text' if k == 'base00' else 'ground'}"

        livecolour.choose_live(self.slots, f"A colour for {k}", self.built.palette.colors[k],
                               preview, done, measure, Gdk.Rectangle(0, 2 + row * 20, 26, 16))

    def type_in(self, k: str, text: str) -> bool:
        h = text.strip().lower()
        h = h if h.startswith("#") else "#" + h
        if len(h) == 4:   # #abc → #aabbcc
            h = "#" + "".join(ch * 2 for ch in h[1:])
        if len(h) != 7 or any(ch not in "0123456789abcdef" for ch in h[1:]):
            return False
        self.typed[k] = h
        self.invented.pop(k, None)   # typed by hand now: the person's, never re-invented
        self.rebuild()
        return True

    def untype(self, k: str) -> None:
        self.typed.pop(k, None)
        if self.invented.pop(k, None) is not None:
            self.declined.add(k)
        self.rebuild()

    # ---- inventing the missing colours

    def set_invented(self, o) -> None:
        """Put option `o`'s colours in (None: take them all out). Never over a typed colour."""
        self.invented = {}
        self.invent_key = o.key if o else None
        if o is None:
            return
        for s, hx in o.colors.items():
            if s in self.typed or s in self.declined:
                continue
            self.invented[s] = (hx, f"{o.origin[s]} ({o.title.lower()})")

    def choose_invented(self, o) -> None:
        if o is None:
            self.declined.clear()
        self.set_invented(o)
        self.rebuild()

    def update_invent_button(self) -> None:
        b = self.invent_btn
        n = len(self.missing)
        why = "\n".join(f"{infer.NAMES[s]}: {w}" for s, w in self.missing.items())
        b.set_sensitive(bool(n or self.invent_key))
        # Glows when the picture looks thin, until an option is chosen. Never automatic.
        if n >= 3 and not self.invent_key:
            b.add_css_class("suggested-action")
        else:
            b.remove_css_class("suggested-action")
        if self.invent_key:
            b.set_label(f"Invented: {self.invented_title()}")
        else:
            b.set_label("Invent the missing colours…")
        b.set_tooltip_text(f"{n} colour{'s' if n != 1 else ''} can't do {'their' if n != 1 else 'its'} "
                           f"job:\n{why}" if n else "Every colour can do its job")

    def invented_title(self) -> str:
        return next((n.split("(", 1)[1].rstrip(")").capitalize() for _h, n in self.invented.values()), "")

    def invent_popover(self) -> Gtk.Popover:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=8, margin_bottom=8,
                      margin_start=8, margin_end=8, width_request=420)
        pop = Gtk.Popover(child=box)
        n = len(self.missing)
        box.append(Gtk.Label(label=f"{n} colour{'s' if n != 1 else ''} can't do "
                                   f"{'their' if n != 1 else 'its'} job", xalign=0, css_classes=["heading"]))
        box.append(Gtk.Label(label=" · ".join(f"{infer.NAMES[s]} {w}" for s, w in self.missing.items()),
                             xalign=0, wrap=True, max_width_chars=60, css_classes=["dim-label", "caption"]))
        opts = infer.options(self.base_colors, self.missing, self.small) if self.base_colors else []
        if not opts:
            box.append(Gtk.Label(label="Nothing colourful here to hear a voice from. Put a dot on a colour, "
                                       "or click one on the right and type it in.",
                                 xalign=0, wrap=True, max_width_chars=60, margin_top=6))
        for o in opts:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            row.append(Gtk.Label(label=("✓ " if o.key == self.invent_key else "") + o.title, xalign=0,
                                 css_classes=["heading"]))
            row.append(Gtk.Label(label=o.blurb, xalign=0, wrap=True, max_width_chars=60,
                                 css_classes=["dim-label", "caption"]))
            strip = Gtk.DrawingArea(content_height=24, hexpand=True)
            strip.set_draw_func(self.draw_option, o)
            row.append(strip)
            b = Gtk.Button(child=row, css_classes=["flat"])
            b.connect("clicked", lambda _b, o=o: (pop.popdown(), self.choose_invented(o)))
            box.append(b)
        if self.invent_key:
            box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
            back = Gtk.Button(label="Remove invented colours", css_classes=["flat"])
            back.connect("clicked", lambda *_: (pop.popdown(), self.choose_invented(None)))
            box.append(back)
        return pop

    def draw_option(self, _area, cr, w: int, h: int, o) -> None:
        """The eight accents on the ground; a ring marks the invented ones, a dot the adjusted."""
        self.gui.rounded(cr, 0, 0, w, h, 5)
        self.gui.set_source(cr, self.base_colors["base00"])
        cr.fill()
        cell = (w - 6) / 8
        hand = set(self.typed)
        for i, s in enumerate(infer.ACCENTS):
            # What choosing it would really give: typed and sent-back slots are never touched.
            takes = s in o.colors and s not in hand and s not in self.declined
            hx = o.colors[s] if takes else self.base_colors[s]
            x = 3 + i * cell
            self.gui.rounded(cr, x + 1, 3, cell - 2, h - 6, 3)
            self.gui.set_source(cr, hx)
            cr.fill()
            if takes:
                r, g, bb = (int(hx[j:j + 2], 16) for j in (1, 3, 5))
                ink = (0, 0, 0) if 0.2126 * r + 0.7152 * g + 0.0722 * bb > 140 else (1, 1, 1)
                cr.set_source_rgba(*ink, 0.85)
                cr.new_sub_path()
                cr.arc(x + cell - 8, 9, 3, 0, 2 * math.pi)
                if o.origin[s] == "invented":
                    cr.set_line_width(1.4)
                    cr.stroke()
                else:
                    cr.fill()

    # ---- pointing

    def to_canvas(self, fx: float, fy: float) -> tuple[float, float]:
        ox, oy, s = self.view
        return ox + fx * self.surface.get_width() * s, oy + fy * self.surface.get_height() * s

    def to_picture(self, x: float, y: float) -> tuple[float, float] | None:
        if self.surface is None:
            return None
        ox, oy, s = self.view
        fx = (x - ox) / (self.surface.get_width() * s)
        fy = (y - oy) / (self.surface.get_height() * s)
        if not (0 <= fx <= 1 and 0 <= fy <= 1):
            return None
        return fx, fy

    def reach(self) -> int:
        """The picture pixels a dot's fill covers at this zoom: its sample stays inside the circle."""
        return max(0, int((DOT_R - 2.5) / max(self.view[2], 1e-6)))

    def hit(self, x: float, y: float) -> int | None:
        best, best_d = None, HIT_R
        for i, d in enumerate(self.dots):
            cx, cy = self.to_canvas(d.x, d.y)
            dist = math.hypot(cx - x, cy - y)
            if dist <= best_d:
                best, best_d = i, dist
        return best

    def drag_begin(self, _g, x: float, y: float) -> None:
        if self.surface is None:
            return
        self.drag_from = (x, y)
        self.dragging = self.hit(x, y)
        self.adding = self.dragging is None
        self.panning = False
        self.pan_from = self.center

    def drag_update(self, _g, dx: float, dy: float) -> None:
        if self.dragging is None:
            if self.adding and self.zoom > 1 and (self.panning or math.hypot(dx, dy) >= 4):
                # Dragging empty picture while zoomed moves around it (a click still adds a dot).
                self.panning = True
                _ox, _oy, s = self.view
                self.center = (self.pan_from[0] - dx / (self.surface.get_width() * s),
                               self.pan_from[1] - dy / (self.surface.get_height() * s))
                self.compute_view()
                self.canvas.queue_draw()
            return
        x, y = self.drag_from[0] + dx, self.drag_from[1] + dy
        ox, oy, s = self.view
        d = self.dots[self.dragging]
        d.x = min(1.0, max(0.0, (x - ox) / (self.surface.get_width() * s)))
        d.y = min(1.0, max(0.0, (y - oy) / (self.surface.get_height() * s)))
        d.reach = self.reach()
        self.rebuild()

    def drag_end(self, _g, dx: float, dy: float) -> None:
        if self.adding and not self.panning and math.hypot(dx, dy) < 4:
            spot = self.to_picture(*self.drag_from)
            if spot:
                self.dots.append(build.Dot("accent", *spot, reach=self.reach()))
                self.rebuild()
        self.dragging = None
        self.adding = False

    def menu_pressed(self, gesture, _n, x: float, y: float) -> None:
        i = self.hit(x, y)
        if i is None:
            return
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        d = self.dots[i]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6, margin_bottom=6,
                      margin_start=6, margin_end=6)
        pop = Gtk.Popover(child=box, has_arrow=True)
        pop.set_parent(self.canvas)
        pop.set_pointing_to(Gdk.Rectangle(int(x), int(y), 1, 1))

        def item(label: str, act, current: bool = False) -> None:
            b = Gtk.Button(label=("✓ " if current else "   ") + label, css_classes=["flat"])
            b.get_child().set_xalign(0)
            b.connect("clicked", lambda *_: (pop.popdown(), act()))
            box.append(b)

        for role, label in MENU_ROLES:
            item(label, lambda r=role: self.set_role(i, r), current=d.role == role)
        box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        if d.role == "accent":
            item("Unpin" if d.pinned else "Pin as the accent (bars, folders, buttons)",
                 lambda: self.pin(i, not d.pinned))
        item("Remove this dot", lambda: self.remove(i))
        pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
        pop.popup()

    def set_role(self, i: int, role: str) -> None:
        d = self.dots[i]
        if role in ROLE_LABELS:
            # One dot per job: whoever had it becomes an accent, so no colour is lost.
            for other in self.dots:
                if other is not d and other.role == role:
                    other.role = "accent"
            d.pinned = False
        d.role = role
        self.rebuild()

    def pin(self, i: int, on: bool) -> None:
        for d in self.dots:
            d.pinned = False
        self.dots[i].pinned = on
        self.rebuild()

    def remove(self, i: int) -> None:
        del self.dots[i]
        self.rebuild()
