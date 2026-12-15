"""Browse online: the gallery's themes in a dialog, each with a Get button.

Shows everything shared by friends, then any starter this computer doesn't have yet. Listing and
pictures are read in a thread (read-only, the gallery's own address); getting a theme runs
`bin/btweakz get`, like every other change the window makes.
"""
from __future__ import annotations

import threading
from pathlib import Path

from gi.repository import Adw, Gio, GLib, Gtk, Pango

from .. import online
from ..palette import BASE16_KEYS, hex_to_rgb

CACHE = Path(GLib.get_user_cache_dir()) / "btweakz" / "gallery"


class Browse(Adw.Dialog):
    def __init__(self, window) -> None:
        super().__init__(title="Browse online", content_width=1000, content_height=720)
        self.window = window
        self.buttons: dict[str, Gtk.Button] = {}
        self.states: dict[str, str] = {}

        header = Adw.HeaderBar()
        site = Gtk.Button(label="Open the gallery", tooltip_text=online.GALLERY)
        site.connect("clicked", lambda *_: Gtk.UriLauncher(uri=online.GALLERY).launch(window, None, None))
        header.pack_start(site)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        loading = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER)
        loading.append(Adw.Spinner(width_request=32, height_request=32))
        loading.append(Gtk.Label(label="Looking at the gallery…", css_classes=["dim-label"]))
        self.stack.add_named(loading, "loading")

        self.error = Adw.StatusPage(icon_name="network-offline-symbolic", title="Couldn't reach the gallery")
        retry = Gtk.Button(label="Try again", halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
        retry.connect("clicked", lambda *_: self.load())
        self.error.set_child(retry)
        self.stack.add_named(self.error, "error")

        empty = Adw.StatusPage(
            icon_name="folder-pictures-symbolic", title="Nothing new to get",
            description="Nobody has shared a theme yet, and you have every starter.\n"
                        "Be the first: select a theme you made and click <b>Share this theme…</b>")
        self.stack.add_named(empty, "empty")

        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, max_children_per_line=3,
                                min_children_per_line=3, column_spacing=14, row_spacing=14,
                                margin_top=16, margin_bottom=16, margin_start=16, margin_end=16,
                                valign=Gtk.Align.START)
        self.stack.add_named(Gtk.ScrolledWindow(child=self.flow, hscrollbar_policy=Gtk.PolicyType.NEVER), "list")

        self.toasts = Adw.ToastOverlay(child=self.stack)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(header)
        self.set_child(view)
        self.load()

    # ---- the list

    def load(self) -> None:
        self.stack.set_visible_child_name("loading")

        def work() -> None:
            try:
                themes, err = online.to_browse(online.listing()), None
            except online.ShareError as e:
                themes, err = [], str(e)
            GLib.idle_add(self.listed, themes, err)

        threading.Thread(target=work, daemon=True).start()

    def listed(self, themes: list[dict], err: str | None) -> bool:
        if err:
            self.error.set_description(err)
            self.stack.set_visible_child_name("error")
            return False
        while (child := self.flow.get_first_child()) is not None:
            self.flow.remove(child)
        self.buttons.clear()
        pictures = []
        for t in themes:
            card, picture = self.card(t)
            self.flow.append(card)
            pictures.append((t, picture))
        self.stack.set_visible_child_name("list" if themes else "empty")

        def fetch() -> None:
            for t, picture in pictures:
                f = online.thumb(t, CACHE)
                if f is not None:
                    GLib.idle_add(picture.set_filename, str(f))

        threading.Thread(target=fetch, daemon=True).start()
        return False

    def card(self, t: dict) -> tuple[Gtk.Widget, Gtk.Picture]:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card"], overflow=Gtk.Overflow.HIDDEN)
        picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, height_request=140, can_shrink=True)
        box.append(picture)
        strip = Gtk.DrawingArea(content_height=10)
        colours = [t.get("colors", {}).get(k, "#000000") for k in BASE16_KEYS]
        strip.set_draw_func(self.draw_strip, colours)
        box.append(strip)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=10, margin_start=12,
                       margin_end=12)
        text.append(Gtk.Label(label=t.get("name", t["slug"]), xalign=0, ellipsize=Pango.EllipsizeMode.END,
                              css_classes=["heading"]))
        by = f"by {t['by']}" if t.get("by") else "Starter"
        text.append(Gtk.Label(label=f"{by} · {t.get('mode', '')}", xalign=0, ellipsize=Pango.EllipsizeMode.END,
                              css_classes=["dim-label", "caption"]))
        box.append(text)

        button = Gtk.Button(margin_top=10, margin_bottom=12, margin_start=12, margin_end=12)
        self.buttons[t["slug"]] = button
        self.show_state(t["slug"], "have" if t["have"] else "get")
        button.connect("clicked", lambda *_: self.clicked(t))
        box.append(button)
        return box, picture

    @staticmethod
    def draw_strip(_area, cr, w: int, h: int, colours: list[str]) -> None:
        step = w / len(colours)
        for i, c in enumerate(colours):
            r, g, b = hex_to_rgb(c)
            cr.set_source_rgb(r / 255, g / 255, b / 255)
            cr.rectangle(i * step, 0, step + 1, h)
            cr.fill()

    def show_state(self, slug: str, state: str) -> None:
        b = self.buttons[slug]
        label, classes, sensitive = {
            "get": ("Get", ["suggested-action"], True),
            "getting": ("Getting…", [], False),
            "have": ("Show it", [], True),
        }[state]
        b.set_label(label)
        b.set_css_classes(classes)
        b.set_sensitive(sensitive)
        self.states[slug] = state

    # ---- get

    def clicked(self, t: dict) -> None:
        slug = t["slug"]
        if self.states[slug] == "have":
            self.close()
            self.window.select(slug)
            return

        def done(ok: bool, out: str) -> None:
            if not ok:
                self.show_state(slug, "get")
                last = out.strip().splitlines()[-1] if out.strip() else "it didn't work"
                self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(last), timeout=0,
                                                priority=Adw.ToastPriority.HIGH))
                return
            self.show_state(slug, "have")
            self.window.theme_got(slug)
            self.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(t.get('name', slug))} is yours",
                                            priority=Adw.ToastPriority.HIGH))

        if self.window.run_cli(["get", slug], done):
            self.show_state(slug, "getting")
        else:
            self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))
