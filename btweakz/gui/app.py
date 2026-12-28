"""The GTK face of btweakz: a gallery of every scheme, browse and apply.

Runs on the system python, where PyGObject comes from apt; `btweakz gui` launches
it. Applying shells out to bin/btweakz, so the venv-only engines and the backup
step work the same as from the terminal.
"""
from __future__ import annotations

import getpass
import json
import math
import sys
import threading
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango, PangoCairo

from .. import backup, library, match, online
from ..adapters import background, papirus, tmux
from ..exporters.dash import pick_accent
from ..palette import (ACTIVE_FILE, IMAGE_EXTS, NAME_MAX, Palette, hex_to_rgb, one_line, write_meta,
                       write_overrides, write_wallpaper)

APP_ID = "us.spudalicio.btweakz"
ROOT = Path(__file__).resolve().parents[2]
BTWEAKZ = ROOT / "bin" / "btweakz"
GUI_STATE = ACTIVE_FILE.parent / "gui.json"   # small things the window remembers (keep it dark)
SHORTLIST = 18

CARD_ROWS = [
    [("~/work", "base0D"), (" ❯ ", "base0B"), ("git status", "base05")],
    [("M ", "base0A"), ("src/main.rs", "base05")],
    [("def ", "base0E"), ("spin", "base0D"), ("(", "base05"), ("disc", "base08"), ("):", "base05")],
    [("  # side one", "base03")],
    [("  play(", "base05"), ('"track"', "base0B"), (", ", "base05"), ("33", "base09"), (")", "base05")],
]
PREVIEW_ROWS = CARD_ROWS + [
    [],
    [("~/work", "base0D"), (" ❯ ", "base0B"), ("echo ", "base05"), ('"hello, $USER"', "base0E")],
    [(f"hello, {getpass.getuser()}", "base05")],
    [],
    [("error", "base08"), (": cannot find type ", "base05"), ("Foo", "base0A")],
    [("  --> src/main.rs:42:13", "base0C")],
    [("42 |", "base03"), ("  let x: Foo = ", "base09"), ("bar();", "base05")],
]
ACCENTS = ["base08", "base09", "base0A", "base0B", "base0C", "base0D", "base0E"]
TMUX_PICKS = {"session_pill": "Session", "active_window_pill": "Active window", "hostname_pill": "Now playing",
              "border_active": "Active border", "message_bg": "Messages"}
DOT = 26
HIDDEN_ADAPTERS = {"active"}  # btweakz's own bookkeeping, not something it does to an app
MANUAL_STEPS = {"chrome": "re-run Load unpacked to pick up the new theme",
                "firefox": "close it and open it again", "high-tide": "close it and open it again",
                "btop": "restart it", "weechat": "restart it"}

STATIC_CSS = """
gridview { background: none; }
gridview > child { padding: 6px; border-radius: 14px; }
gridview > child:selected { background: var(--accent-bg-color); }
.theme-title { font-size: 1.5em; font-weight: 700; }
.wallpaper-frame { border-radius: 12px; }
.match-strip { padding: 10px 16px; border-bottom: 1px solid alpha(currentColor, 0.12); }
.match-thumb { border-radius: 8px; }
"""


def luminance(hex_color: str) -> float:
    r, g, b = hex_to_rgb(hex_color)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255


def is_dark(p: Palette) -> bool:
    return luminance(p.colors["base00"]) < 0.5


def set_source(cr, hex_color: str, alpha: float = 1.0) -> None:
    r, g, b = hex_to_rgb(hex_color)
    cr.set_source_rgba(r / 255, g / 255, b / 255, alpha)


def rounded(cr, x: float, y: float, w: float, h: float, r: float) -> None:
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def draw_text(cr, text: str, font: Pango.FontDescription, x: float, y: float, width: float = -1) -> int:
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(font)
    layout.set_text(text, -1)
    if width > 0:
        layout.set_width(int(width * Pango.SCALE))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
    cr.move_to(x, y)
    PangoCairo.show_layout(cr, layout)
    return layout.get_pixel_size()[0]


def draw_scheme(cr, w: int, h: int, p: Palette, rows: list, size: float, strip: int, title: str | None = None,
                tags: str = "", active: bool = False, carried: list | None = None) -> None:
    """A terminal in the scheme's real colours, with its accents along the bottom."""
    rounded(cr, 0, 0, w, h, 11)
    cr.save()
    cr.clip_preserve()
    set_source(cr, p.colors["base00"])
    cr.fill()
    pad = round(size * 1.2)
    y = pad - 2
    if title:
        font = Pango.FontDescription.from_string(f"Sans Bold {size + 1.5}")
        set_source(cr, p.colors["base05"])
        room = w - pad * 2 - (len(carried) * 13 + 6 if carried else 0)   # leave the dots their corner
        draw_text(cr, title, font, pad, y, room)
        y += round(size * 2.4)
    mono = Pango.FontDescription.from_string(f"Monospace {size}")
    line = round(size * 1.7)
    for row in rows:
        x = pad
        for text, slot in row:
            set_source(cr, p.colors[slot])
            x += draw_text(cr, text, mono, x, y)
        y += line
    band = w / len(ACCENTS)
    for i, slot in enumerate(ACCENTS):
        set_source(cr, p.colors[slot])
        cr.rectangle(i * band, h - strip, band + 1, strip)
        cr.fill()
    if tags:
        font = Pango.FontDescription.from_string("Sans 7.5")
        set_source(cr, p.colors["base04"])
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(font)
        layout.set_text(tags, -1)
        tag_w, tag_h = layout.get_pixel_size()
        cr.move_to(w - tag_w - pad, h - strip - tag_h - 5)
        PangoCairo.show_layout(cr, layout)
    if carried:
        # The picture's colours, top right: solid where this theme has it, a ring where it doesn't.
        r = 5
        x = w - pad - r
        for swatch, _slot, d in reversed(carried):
            cr.new_sub_path()
            cr.arc(x, pad + r, r, 0, 2 * math.pi)
            set_source(cr, swatch.hex)
            if d < match.HIT:
                cr.fill()
            else:
                cr.set_line_width(1.6)
                cr.stroke()
            x -= r * 2 + 3
    cr.restore()
    if active:
        rounded(cr, 1.5, 1.5, w - 3, h - 3, 10)
        set_source(cr, p.colors["base05"])
        cr.set_line_width(3)
        cr.stroke()


def thumbnail(path: str, w: int, h: int):
    """A picture cut to exactly w×h, through Pillow (which reads what GdkPixbuf may not, AVIF
    included): Gtk.Picture sizes itself to its image and ignores a size request."""
    import io

    from PIL import ImageOps
    scale = 2   # sharp on a HiDPI screen; the widget is sized to w×h below
    im = ImageOps.fit(match.open_rgb(Path(path)), (w * scale, h * scale))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(buf.getvalue()))
    return _Sized(texture, w, h)


class _Sized(GObject.Object, Gdk.Paintable):
    """A texture that reports a fixed size, so the picture widget lays out at w×h."""
    def __init__(self, texture, w: int, h: int) -> None:
        super().__init__()
        self.texture, self.w, self.h = texture, w, h

    def do_get_intrinsic_width(self) -> int:
        return self.w

    def do_get_intrinsic_height(self) -> int:
        return self.h

    def do_snapshot(self, snapshot, width: float, height: float) -> None:
        self.texture.snapshot(snapshot, width, height)


def draw_tmux_bar(cr, w: int, h: int, p: Palette) -> None:
    """The real bar's shape: rounded pills on base01, text in the bar colour."""
    bar = p.colors["base01"]
    rounded(cr, 0, 0, w, h, 8)
    cr.save()
    cr.clip()
    set_source(cr, p.colors["base00"])
    cr.paint()
    top = 10  # a slice of terminal above the bar, so it reads against the panel
    set_source(cr, bar)
    cr.rectangle(0, top, w, h - top)
    cr.fill()
    cr.restore()
    font = Pango.FontDescription.from_string("Monospace Bold 9")

    def role(name: str) -> str:
        return p.role_hex(tmux.NAME, name, tmux.ROLES[name])

    def width(text: str) -> int:
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(font)
        layout.set_text(text, -1)
        return layout.get_pixel_size()[0]

    def pill(x: float, text: str, colour: str) -> float:
        pill_w = width(text) + 18
        rounded(cr, x, top + 6, pill_w, h - top - 12, (h - top - 12) / 2)
        set_source(cr, colour)
        cr.fill()
        set_source(cr, bar)
        draw_text(cr, text, font, x + 9, top + (h - top - 16) / 2)
        return x + pill_w

    x = pill(8, "main", role("session_pill")) + 8
    set_source(cr, role("inactive_window_fg"))
    x += draw_text(cr, "0:zsh", font, x, top + (h - top - 16) / 2) + 8
    pill(x, "1:vim", role("active_window_pill"))
    track = "♪ Ratboys"
    pill(w - width(track) - 26, track, role("hostname_pill"))


class ThemeItem(GObject.Object):
    def __init__(self, palette: Palette) -> None:
        super().__init__()
        self.palette = palette
        self.search = f"{palette.name} {palette.slug} {palette.description}".lower()


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app, title="btweakz", default_width=1400, default_height=900)
        self.provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        static = Gtk.CssProvider()
        static.load_from_string(STATIC_CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), static, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.colors = {"base05": "#888888"}
        self.active = ACTIVE_FILE.read_text().strip() if ACTIVE_FILE.exists() else None
        self.current: ThemeItem | None = None
        self.cards: set[Gtk.DrawingArea] = set()
        self.unsaved: dict[str, dict] = {}  # slug -> the saved tmux roles, while edits are pending
        self.picture: str | None = None      # matching against this picture, when set
        self.picture_read: match.Picture | None = None
        self.ranked: dict[str, tuple[int, match.Match]] = {}   # slug -> (rank, match)
        self.state = self.load_state()

        header = self.build_header()
        self.store = Gio.ListStore(item_type=ThemeItem)
        for f in library.files():
            try:
                self.store.append(ThemeItem(Palette.from_toml(f)))
            except Exception as e:
                print(f"skipping {f.name}: {e}", file=sys.stderr)
        self.store.sort(lambda a, b: (a.palette.name.lower() > b.palette.name.lower())
                        - (a.palette.name.lower() < b.palette.name.lower()))

        self.filter = Gtk.CustomFilter.new(self.matches)
        self.filtered = Gtk.FilterListModel(model=self.store, filter=self.filter)
        self.filtered.connect("items-changed", lambda *_: self.update_count())
        # In match mode the shortlist shows best first; otherwise the store's own name order stands.
        self.sorter = Gtk.CustomSorter.new(self.by_rank)
        self.view = Gtk.SortListModel(model=self.filtered, sorter=self.sorter)
        self.selection = Gtk.SingleSelection(model=self.view, autoselect=False, can_unselect=True)
        self.selection.connect("notify::selected-item", lambda *_: self.on_selected())

        self.toasts = Adw.ToastOverlay()
        self.set_content(self.toasts)
        toolbar = Adw.ToolbarView()
        self.toasts.set_child(toolbar)
        toolbar.add_top_bar(header)

        split = Adw.OverlaySplitView(sidebar_position=Gtk.PackType.END, max_sidebar_width=460,
                                     min_sidebar_width=380, sidebar_width_fraction=0.32)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(self.build_filters())
        content.append(self.build_match_strip())
        content.append(self.build_gallery())
        split.set_content(content)
        split.set_sidebar(self.build_detail())
        toolbar.set_content(split)

        self.search.set_key_capture_widget(self)
        self.update_count()
        self.wear(self.find(self.active))
        self.select(self.active)

    # ---- layout

    def build_header(self) -> Adw.HeaderBar:
        header = Adw.HeaderBar()
        self.heading = Adw.WindowTitle(title="btweakz")
        header.set_title_widget(self.heading)

        # The filters are made here (the search filters too, and refilter() reads them all) but shown
        # above the grid, in build_filters().
        self.shade = Adw.ToggleGroup()
        for name, label in (("all", "All"), ("dark", "Dark"), ("light", "Light")):
            self.shade.add(Adw.Toggle(name=name, label=label))
        self.shade.set_active_name("all")
        self.shade.connect("notify::active-name", lambda *_: self.refilter())
        self.only_walls = Gtk.ToggleButton(label="With wallpaper")
        self.only_walls.connect("toggled", lambda *_: self.refilter())

        self.search = Gtk.SearchEntry(placeholder_text="Type to find a scheme", width_request=260)
        self.search.connect("search-changed", lambda *_: self.refilter())
        header.pack_start(self.search)

        self.match_button = Gtk.Button(label="Match a picture…",
                                       tooltip_text="Find the themes you have that match a picture. "
                                                    "You can also drop a picture on the gallery.")
        self.match_button.connect("clicked", lambda *_: self.choose_picture())
        header.pack_start(self.match_button)

        # The menu: everything that isn't a filter or one of the two doors (Brent, 2026-12-16: the bar was
        # crowded on a laptop). Known good keeps its own little section, as it had in its popover.
        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6, margin_bottom=6,
                       margin_start=6, margin_end=6, width_request=280)

        def item(label: str, tip: str, then) -> Gtk.Button:
            b = Gtk.Button(css_classes=["flat"], tooltip_text=tip,
                           child=Gtk.Label(label=label, xalign=0))
            b.connect("clicked", lambda *_: (self.good_menu.popdown(), then()))
            return b

        menu.append(item("Apps…", "The apps Btweakz can theme: which you have, and getting the rest",
                         self.open_apps))
        menu.append(item("Import a theme file…", "Add a .btweakz someone gave you: on a USB stick, by email…",
                         self.import_file))
        menu.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        self.good_label = Gtk.Label(xalign=0, wrap=True, margin_start=10, margin_end=10, margin_bottom=4,
                                    css_classes=["dim-label"])
        menu.append(self.good_label)
        menu.append(item("Save known good", "Remember this desktop as it is now, to come back to", self.save_known_good))
        self.good_restore = item("Restore known good…", "Put the desktop back the way it was saved",
                                 self.confirm_restore)
        menu.append(self.good_restore)
        menu.append(Gtk.Separator(margin_top=4, margin_bottom=4))
        menu.append(item("Something wrong?…", "A report to send to whoever helps you", self.show_report))
        from .. import __version__
        menu.append(Gtk.Label(label=f"Btweakz {__version__}", xalign=0, margin_start=10, margin_top=6,
                              selectable=True, css_classes=["dim-label", "caption"]))
        self.good_menu = Gtk.MenuButton(icon_name="open-menu-symbolic", tooltip_text="Menu",
                                        popover=Gtk.Popover(child=menu))
        self.good_menu.get_popover().connect("show", lambda *_: self.show_known_good())
        header.pack_end(self.good_menu)

        browse = Gtk.Button(label="Browse online…",
                            tooltip_text="Themes other people have shared, from the Btweakz gallery")
        browse.connect("clicked", lambda *_: self.open_browse())
        header.pack_end(browse)
        return header

    def build_filters(self) -> Gtk.Widget:
        """What the grid shows, right above it (they lived in the header until 2026-12-16)."""
        bar = Gtk.Box(spacing=10, margin_start=10, margin_end=10, margin_top=8)
        bar.append(self.shade)
        bar.append(self.only_walls)
        return bar

    def build_gallery(self) -> Gtk.Widget:
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self.card_setup)
        factory.connect("bind", self.card_bind)
        factory.connect("unbind", self.card_unbind)
        self.grid = Gtk.GridView(model=self.selection, factory=factory, min_columns=2, max_columns=8,
                                 single_click_activate=False)
        self.grid.set_margin_start(10)
        self.grid.set_margin_end(10)
        self.grid.set_margin_top(6)
        self.grid.connect("activate", lambda *_: self.apply_current())
        scroller = Gtk.ScrolledWindow(child=self.grid, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        drop = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop.connect("drop", self.on_gallery_drop)
        scroller.add_controller(drop)
        return scroller

    def build_match_strip(self) -> Gtk.Widget:
        bar = Gtk.Box(spacing=14, css_classes=["match-strip"])
        self.match_thumb = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=False, valign=Gtk.Align.CENTER,
                                       css_classes=["match-thumb"], overflow=Gtk.Overflow.HIDDEN)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER, hexpand=True)
        self.match_title = Gtk.Label(xalign=0, css_classes=["heading"], ellipsize=Pango.EllipsizeMode.MIDDLE)
        self.match_colours = Gtk.DrawingArea(content_height=18, content_width=240, halign=Gtk.Align.START)
        self.match_colours.set_draw_func(self.draw_picture_colours)
        words.append(self.match_title)
        words.append(self.match_colours)
        dark = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER,
                       tooltip_text="A dark desktop even for a light picture: its light colours become the text.")
        dark.append(Gtk.Label(label="Keep it dark"))
        self.keep_dark = Gtk.Switch(active=self.state.get("keep_dark", False), valign=Gtk.Align.CENTER)
        self.keep_dark.connect("notify::active", lambda *_: self.keep_dark_changed())
        dark.append(self.keep_dark)
        make = Gtk.Button(label="Build one from it…", valign=Gtk.Align.CENTER,
                          tooltip_text="Make a new theme from this picture's own colours")
        make.connect("clicked", lambda *_: self.open_picker())
        again = Gtk.Button(label="Another picture…", valign=Gtk.Align.CENTER)
        again.connect("clicked", lambda *_: self.choose_picture())
        done = Gtk.Button(label="Done", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        done.connect("clicked", lambda *_: self.end_match())
        for w in (self.match_thumb, words, dark, make, again, done):
            bar.append(w)
        self.match_strip = Gtk.Revealer(child=bar, reveal_child=False)
        return self.match_strip

    def build_detail(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=18, margin_bottom=18,
                      margin_start=18, margin_end=18)
        self.title_label = Gtk.Label(xalign=0, wrap=True, hexpand=True, css_classes=["theme-title"])
        # Rename (Brent 2026-12-18: there was no way to). Only the name a person sees: the slug is the
        # file's name and what an applied desktop points at, so it stays. A shipped theme gets a copy
        # of its own, and "Back to the original…" undoes the rename like any other change.
        self.rename_entry = Gtk.Entry(width_chars=28, max_length=NAME_MAX)
        self.rename_entry.connect("activate", lambda *_: self.finish_rename())
        rename_go = Gtk.Button(label="Rename", css_classes=["suggested-action"])
        rename_box = Gtk.Box(spacing=6, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        rename_box.append(self.rename_entry)
        rename_box.append(rename_go)
        self.rename_pop = Gtk.Popover(child=rename_box)
        self.rename_pop.connect("show", lambda *_: self.start_rename())
        rename_go.connect("clicked", lambda *_: self.finish_rename())
        rename = Gtk.MenuButton(icon_name="document-edit-symbolic", tooltip_text="Rename this theme",
                                valign=Gtk.Align.CENTER, css_classes=["flat", "circular"], popover=self.rename_pop)
        title_row = Gtk.Box(spacing=6)
        title_row.append(self.title_label)
        title_row.append(rename)
        self.desc_label = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        self.preview = Gtk.DrawingArea(content_height=262)
        self.preview.set_draw_func(self.draw_preview)

        row = Gtk.Box(spacing=10)
        self.apply_button = Gtk.Button(label="Apply", hexpand=True, css_classes=["suggested-action", "pill"])
        self.apply_button.connect("clicked", lambda *_: self.apply_current())
        self.spinner = Adw.Spinner(visible=False)
        row.append(self.apply_button)
        row.append(self.spinner)

        self.wall_label = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        self.wall_picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, height_request=200, can_shrink=True,
                                        visible=False, css_classes=["wallpaper-frame"], overflow=Gtk.Overflow.HIDDEN)
        walls = Gtk.Box(spacing=8)
        choose = Gtk.Button(label="Choose wallpaper", hexpand=True)
        choose.connect("clicked", lambda *_: self.choose_wallpaper())
        self.clear_button = Gtk.Button(label="Remove")
        self.wall_original = None
        self.clear_button.connect("clicked", lambda *_: self.set_wallpaper(self.wall_original))
        walls.append(choose)
        walls.append(self.clear_button)
        fit_row = self.build_fit()

        self.why = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, visible=False)
        self.why_label = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        self.why_area = Gtk.DrawingArea(content_height=58)
        self.why_area.set_draw_func(self.draw_why)
        use = Gtk.Box(spacing=10)
        self.use_picture_label = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        self.use_picture = Gtk.Switch(active=True, valign=Gtk.Align.CENTER)
        self.use_picture.connect("notify::active", lambda *_: self.show_apply_label())
        use.append(self.use_picture_label)
        use.append(self.use_picture)
        for w in (self.why_label, self.why_area, use):
            self.why.append(w)

        self.changes_label = Gtk.Label(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, margin_top=6)
        self.changes = Gtk.Expander(label="What this changes", child=self.changes_label)
        self.changes.connect("notify::expanded", lambda *_: self.show_changes())

        # Only on a theme this person made: those are the ones that are theirs to share.
        self.share_button = Gtk.Button(label="Share this theme…", visible=False, halign=Gtk.Align.START,
                                       css_classes=["flat"])
        self.share_button.connect("clicked", lambda *_: self.ask_share())
        # Any theme can go out as a .btweakz, picture and all: to email to a friend.
        save_file = Gtk.Button(label="Export…", halign=Gtk.Align.START, css_classes=["flat"],
                               tooltip_text="Save this theme and its picture as a .btweakz file to give someone")
        save_file.connect("clicked", lambda *_: self.save_as_file())
        # Any theme is a starting point: the edit is always saved as a NEW theme (nothing overwritten).
        edit = Gtk.Button(label="Edit colours…", halign=Gtk.Align.START, css_classes=["flat"],
                          tooltip_text="Change some of its colours and save them as a new theme of your own")
        edit.connect("clicked", lambda *_: self.open_editor())
        # Only on a theme in the person's own folder (Brent 2026-12-16: there was no way to get rid of
        # one). To the Trash, never deleted, and asked first. A changed copy of a shipped theme goes
        # back to the original instead of disappearing.
        self.remove_button = Gtk.Button(label="Move to Trash…", visible=False, halign=Gtk.Align.START,
                                        css_classes=["flat"])
        self.remove_button.connect("clicked", lambda *_: self.ask_remove())
        give = Gtk.Box(spacing=6)
        give.append(edit)
        give.append(self.share_button)
        give.append(save_file)

        for w in (title_row, self.desc_label, self.preview, self.why, row, give, self.remove_button,
                  self.changes,
                  self.build_tmux(),
                  self.wall_label,
                  self.wall_picture, walls, fit_row):
            box.append(w)

        drop = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop.connect("drop", self.on_drop)
        box.add_controller(drop)
        return Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER)

    def build_tmux(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.tmux_bar = Gtk.DrawingArea(content_height=46)
        self.tmux_bar.set_draw_func(lambda _a, cr, w, h: self.current and draw_tmux_bar(cr, w, h, self.current.palette))
        box.append(self.tmux_bar)

        buttons = Gtk.Box(spacing=8, homogeneous=True)
        self.tmux_buttons = {}
        for name, label, action in (("shuffle", "Shuffle", self.tmux_shuffle), ("defaults", "Defaults", self.tmux_defaults),
                                    ("save", "Save", self.tmux_save), ("undo", "Undo", self.tmux_undo)):
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _b, act=action: act())
            buttons.append(button)
            self.tmux_buttons[name] = button
        box.append(buttons)

        rows = Gtk.Grid(column_spacing=12, row_spacing=4, margin_top=6)
        self.tmux_rows = []
        for i, (role, label) in enumerate(TMUX_PICKS.items()):
            rows.attach(Gtk.Label(label=label, xalign=0, hexpand=True), 0, i, 1, 1)
            dots = Gtk.DrawingArea(content_width=DOT * len(ACCENTS), content_height=DOT)
            dots.set_draw_func(self.draw_dots, role)
            click = Gtk.GestureClick()
            click.connect("released", self.dot_clicked, role)
            dots.add_controller(click)
            rows.attach(dots, 1, i, 1, 1)
            self.tmux_rows.append(dots)
        self.tmux_expander = Gtk.Expander(label="Choose each tmux colour", child=rows)
        box.append(self.tmux_expander)

        # Over SSH the bar normally wears the theme of the computer tmux runs on. This makes it
        # ask for the terminal's numbered colours instead (adapters/tmux.py, "follow the terminal").
        follow = Gtk.Box(spacing=12, margin_top=6)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        words.append(Gtk.Label(label="Over SSH, wear the theme you're looking from", xalign=0, wrap=True))
        words.append(Gtk.Label(label="For tmux on this computer, seen from another. Needs Ghostty or Nexterm "
                                     "themed by Btweakz there; other terminals show parts of the bar in blue.",
                               xalign=0, wrap=True, css_classes=["dim-label", "caption"]))
        follow.append(words)
        self.tmux_follow = Gtk.Switch(valign=Gtk.Align.CENTER, active=tmux.follows_terminal(),
                                      tooltip_text="Adds `set -g @btweakz_colours terminal` to ~/.tmux.conf")
        self.tmux_follow.connect("notify::active", lambda sw, _p: self.tmux_set_follow(sw.get_active()))
        follow.append(self.tmux_follow)
        box.append(follow)
        return box

    def tmux_set_follow(self, on: bool) -> None:
        if on == tmux.follows_terminal():
            return
        try:
            tmux.set_follows_terminal(on)
        except OSError as e:
            self.stuck("Couldn't change ~/.tmux.conf", str(e))
            return
        self.toasts.add_toast(Adw.Toast(title="tmux now follows the terminal you're looking from" if on
                                        else "tmux shows this computer's theme everywhere"))

    # ---- tmux

    def draw_dots(self, _area, cr, _w: int, h: int, role: str) -> None:
        if self.current is None:
            return
        p = self.current.palette
        chosen = p.role_slot(tmux.NAME, role, tmux.ROLES[role])
        for i, slot in enumerate(ACCENTS):
            cx = i * DOT + DOT / 2
            cr.arc(cx, h / 2, 8, 0, 2 * math.pi)
            set_source(cr, p.colors[slot])
            cr.fill()
            if slot == chosen:
                cr.arc(cx, h / 2, 11, 0, 2 * math.pi)
                set_source(cr, self.colors["base05"])
                cr.set_line_width(2)
                cr.stroke()

    def dot_clicked(self, _gesture, _n, x: float, _y, role: str) -> None:
        index = int(x // DOT)
        if self.current is not None and 0 <= index < len(ACCENTS):
            roles = dict(self.current.palette.overrides.get(tmux.NAME, {}))
            roles[role] = ACCENTS[index]
            self.tmux_edit(roles)

    def tmux_edit(self, roles: dict) -> None:
        p = self.current.palette
        self.unsaved.setdefault(p.slug, dict(p.overrides.get(tmux.NAME, {})))
        p.overrides[tmux.NAME] = roles
        self.show_tmux()

    def tmux_shuffle(self) -> None:
        self.tmux_edit(tmux.shuffle_roles(self.current.palette))

    def tmux_defaults(self) -> None:
        self.tmux_edit({})

    def tmux_undo(self) -> None:
        p = self.current.palette
        p.overrides[tmux.NAME] = self.unsaved.pop(p.slug)
        self.show_tmux()

    def tmux_store(self, p: Palette) -> None:
        write_overrides(library.editable(p.slug), tmux.NAME, p.overrides.get(tmux.NAME, {}))
        self.unsaved.pop(p.slug, None)

    def tmux_save(self) -> None:
        p = self.current.palette
        self.tmux_store(p)
        self.show_tmux()
        if p.slug != self.active:
            self.toasts.add_toast(Adw.Toast(title="Saved. It takes effect when you apply this theme."))
            return

        def done(ok: bool, out: str) -> None:
            if ok:
                self.toasts.add_toast(Adw.Toast(title="Saved and sent to tmux."))
            else:
                self.stuck("Saved, but tmux wasn't updated", out)

        self.run_cli(["apply", p.slug, "--only", "tmux"], done)

    def show_tmux(self) -> None:
        p = self.current.palette
        self.tmux_bar.queue_draw()
        for dots in self.tmux_rows:
            dots.queue_draw()
        dirty = p.slug in self.unsaved
        self.tmux_buttons["save"].set_sensitive(dirty)
        self.tmux_buttons["undo"].set_sensitive(dirty)
        self.tmux_buttons["defaults"].set_sensitive(bool(p.overrides.get(tmux.NAME)))

    # ---- gallery

    def card_setup(self, _factory, item: Gtk.ListItem) -> None:
        area = Gtk.DrawingArea(content_width=250, content_height=146)
        area.theme = None
        area.set_draw_func(self.draw_card)
        item.set_child(area)

    def card_bind(self, _factory, item: Gtk.ListItem) -> None:
        area = item.get_child()
        area.theme = item.get_item()
        self.cards.add(area)
        area.queue_draw()

    def card_unbind(self, _factory, item: Gtk.ListItem) -> None:
        area = item.get_child()
        area.theme = None
        self.cards.discard(area)

    def draw_card(self, area: Gtk.DrawingArea, cr, w: int, h: int) -> None:
        if area.theme is None:
            return
        p = area.theme.palette
        found = self.ranked.get(p.slug)
        if found:
            m = found[1]
            draw_scheme(cr, w, h, p, CARD_ROWS, 8.5, 13, title=p.name, tags=f"{m.hits} of {m.of} colours",
                        active=p.slug == self.active, carried=m.carried)
            return
        draw_scheme(cr, w, h, p, CARD_ROWS, 8.5, 13, title=p.name, tags="wallpaper" if p.wallpaper_path() else "",
                    active=p.slug == self.active)

    def draw_preview(self, _area, cr, w: int, h: int) -> None:
        if self.current is not None:
            draw_scheme(cr, w, h, self.current.palette, PREVIEW_ROWS, 10, 20)

    def matches(self, item: ThemeItem) -> bool:
        needle = self.search.get_text().strip().lower()
        if any(word not in item.search for word in needle.split()):
            return False
        if self.picture is not None:
            return item.palette.slug in self.ranked   # the shortlist replaces the other filters
        if self.only_walls.get_active() and not item.palette.wallpaper_path():
            return False
        shade = self.shade.get_active_name()
        return shade == "all" or (shade == "dark") == is_dark(item.palette)

    def refilter(self) -> None:
        self.filter.changed(Gtk.FilterChange.DIFFERENT)

    def by_rank(self, a: ThemeItem, b: ThemeItem, _data=None) -> int:
        if self.picture is None:
            return 0
        ra = self.ranked.get(a.palette.slug, (1 << 30,))[0]
        rb = self.ranked.get(b.palette.slug, (1 << 30,))[0]
        return (ra > rb) - (ra < rb)

    def update_count(self) -> None:
        if self.picture is not None:
            self.heading.set_subtitle(f"The best {self.filtered.get_n_items()} for this picture")
            return
        shown, total = self.filtered.get_n_items(), self.store.get_n_items()
        self.heading.set_subtitle(f"{total} schemes" if shown == total else f"{shown} of {total} schemes")

    def find(self, slug: str | None) -> Palette | None:
        for item in self.store:
            if item.palette.slug == slug:
                return item.palette
        return None

    def select(self, slug: str | None) -> None:
        for i, item in enumerate(self.view):
            if item.palette.slug == slug:
                self.selection.set_selected(i)
                # The grid can't scroll until it has a size.
                GLib.idle_add(self.grid.scroll_to, i, Gtk.ListScrollFlags.FOCUS, None)
                return
        if self.view.get_n_items():
            self.selection.set_selected(0)
            GLib.idle_add(self.grid.scroll_to, 0, Gtk.ListScrollFlags.FOCUS, None)

    def on_selected(self) -> None:
        item = self.selection.get_selected_item()
        if item is None:
            return
        self.current = item
        p = item.palette
        self.title_label.set_label(p.name)
        self.desc_label.set_label(p.description)
        self.desc_label.set_visible(bool(p.description))
        self.preview.queue_draw()
        self.show_tmux()
        self.show_wallpaper()
        self.show_changes()
        self.show_why()
        self.show_apply_label()
        self.share_button.set_visible(online.can_share(p.slug))
        own = library.is_own(p.slug)
        self.remove_button.set_visible(own)
        if own:
            self.remove_button.set_label("Back to the original…" if library.shipped(p.slug) else "Move to Trash…")

    def show_apply_label(self) -> None:
        p = self.current.palette
        if self.with_picture():
            self.apply_button.set_label(f"Apply {p.name} with this picture")
        else:
            self.apply_button.set_label("Applied" if p.slug == self.active else f"Apply {p.name}")

    def with_picture(self) -> bool:
        return self.picture is not None and self.use_picture.get_active()

    # ---- wallpaper

    # The thumbnail draws the picture the way the desktop will.
    _FIT_LOOK = {"zoom": Gtk.ContentFit.COVER, "scaled": Gtk.ContentFit.CONTAIN,
                 "stretched": Gtk.ContentFit.FILL, "centered": Gtk.ContentFit.SCALE_DOWN}

    def build_fit(self) -> Gtk.Widget:
        """How the desktop fits the picture: GNOME's own setting, for every theme at once.
        Written only when the person picks one here; applying a theme never touches it."""
        row = Gtk.Box(spacing=10)
        source = Gio.SettingsSchemaSource.get_default()
        schema = background.GSETTINGS_SCHEMA
        if source is None or source.lookup(schema, True) is None:
            row.set_visible(False)   # not GNOME: nothing to set
            return row
        self.bg_settings = Gio.Settings.new(schema)
        row.append(Gtk.Label(label="Fit to screen", xalign=0, hexpand=True,
                             tooltip_text="How the desktop fits any wallpaper to your screen. "
                                          "It's yours, not the theme's: applying a theme leaves it as it is."))
        self.fit_values = [v for _, v in background.FITS]
        # One extra line, only while the desktop holds a fit the list doesn't offer ("spanned",
        # set in GNOME Tweaks, say): a dropdown can't show nothing, so it says what's there.
        self.fit_names = Gtk.StringList.new([label for label, _ in background.FITS])
        self.fit_drop = Gtk.DropDown(model=self.fit_names)
        self.fit_drop.set_valign(Gtk.Align.CENTER)
        row.append(self.fit_drop)
        self.show_fit()
        self.fit_drop.connect("notify::selected", lambda *_: self.choose_fit())
        # Changed somewhere else (GNOME Tweaks, gsettings): follow it.
        self.bg_settings.connect("changed::picture-options", lambda *_: self.show_fit())
        return row

    def show_fit(self) -> None:
        now = self.bg_settings.get_string("picture-options")
        n = len(self.fit_values)
        if now in self.fit_values:
            at = self.fit_values.index(now)
        else:
            if self.fit_names.get_n_items() > n:
                self.fit_names.splice(n, 1, [f"Set elsewhere: {now}"])
            else:
                self.fit_names.append(f"Set elsewhere: {now}")
            at = n
        if self.fit_drop.get_selected() != at:
            self.fit_drop.set_selected(at)
        if at < n and self.fit_names.get_n_items() > n:
            self.fit_names.remove(n)
        self.wall_picture.set_content_fit(self._FIT_LOOK.get(now, Gtk.ContentFit.COVER))

    def choose_fit(self) -> None:
        at = self.fit_drop.get_selected()
        if at >= len(self.fit_values):
            return
        want = self.fit_values[at]
        if self.bg_settings.get_string("picture-options") != want:
            self.bg_settings.set_string("picture-options", want)

    def show_wallpaper(self) -> None:
        p = self.current.palette
        path = p.wallpaper_path()   # its own line, else a picture under its name (yours, then shipped)
        found = path is not None
        if found:
            self.wall_label.set_label(path.name)
        elif p.wallpaper:
            self.wall_label.set_label("Wallpaper is missing, so applying leaves your desktop as it is: "
                                      f"{Path(p.wallpaper).expanduser()}")
        else:
            self.wall_label.set_label("No wallpaper of its own. Applying puts a quiet gradient of its colours "
                                      "on the desktop, unless the picture there is one you chose yourself.")
        self.wall_picture.set_visible(found)
        self.wall_picture.set_filename(str(path) if found else None)
        # Removed the picture a theme came with? The same button puts it back, right where it went.
        self.wall_original = self.shipped_wallpaper(p) if not found else None
        self.clear_button.set_label("Put back" if self.wall_original else "Remove")
        self.clear_button.set_tooltip_text(f"Put back the picture {p.name} came with" if self.wall_original else None)
        self.clear_button.set_sensitive(bool(p.wallpaper) or bool(self.wall_original))

    @staticmethod
    def shipped_wallpaper(p) -> str | None:
        """The `wallpaper` line of the shipped theme this one is a copy of, if it has a picture."""
        if not library.shipped(p.slug):
            return None
        try:
            orig = Palette.from_toml(library.SHIPPED_DIR / f"{p.slug}.toml")
        except Exception:  # noqa: BLE001
            return None
        return orig.wallpaper if orig.wallpaper and orig.wallpaper_path() is not None else None

    def set_wallpaper(self, image: str | None) -> None:
        p = self.current.palette
        write_wallpaper(library.editable(p.slug), image)
        p.wallpaper = image
        self.show_wallpaper()
        self.show_changes()
        self.redraw_cards()

    def choose_wallpaper(self) -> None:
        images = Gtk.FileFilter(name="Images")
        for ext in IMAGE_EXTS:
            images.add_suffix(ext.lstrip("."))
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(images)
        dialog = Gtk.FileDialog(title="Choose a wallpaper", filters=filters)
        pictures = Path.home() / "Pictures"
        if pictures.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(pictures)))

        def done(_dialog, result) -> None:
            try:
                chosen = dialog.open_finish(result)
            except GLib.Error:
                return  # cancelled
            self.set_wallpaper(chosen.get_path())

        dialog.open(self, None, done)

    def on_drop(self, _target, value: Gio.File, _x, _y) -> bool:
        path = value.get_path()
        if path is None or Path(path).suffix.lower() not in IMAGE_EXTS or self.current is None:
            return False
        self.set_wallpaper(path)
        return True

    # ---- match a picture

    def load_state(self) -> dict:
        try:
            return json.loads(GUI_STATE.read_text())
        except (OSError, ValueError):
            return {}

    def save_state(self) -> None:
        try:
            GUI_STATE.parent.mkdir(parents=True, exist_ok=True)
            GUI_STATE.write_text(json.dumps(self.state) + "\n")
        except OSError:
            pass

    def choose_picture(self) -> None:
        images = Gtk.FileFilter(name="Images")
        for ext in IMAGE_EXTS:
            images.add_suffix(ext.lstrip("."))
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(images)
        dialog = Gtk.FileDialog(title="Match a picture", filters=filters)
        start = Path(self.picture).parent if self.picture else Path.home() / "Pictures"
        if start.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(start)))

        def done(_dialog, result) -> None:
            try:
                chosen = dialog.open_finish(result)
            except GLib.Error:
                return  # cancelled
            self.start_match(chosen.get_path())

        dialog.open(self, None, done)

    def on_gallery_drop(self, _target, value: Gio.File, _x, _y) -> bool:
        path = value.get_path()
        if path is None or Path(path).suffix.lower() not in IMAGE_EXTS:
            return False
        self.start_match(path)
        return True

    def keep_dark_changed(self) -> None:
        self.state["keep_dark"] = self.keep_dark.get_active()
        self.save_state()
        if self.picture is not None:
            self.start_match(self.picture)

    def start_match(self, path: str) -> None:
        """Read the picture and rank every theme, off the main thread (about half a second)."""
        keep_dark = self.keep_dark.get_active()
        themes = [item.palette for item in self.store]
        self.match_button.set_sensitive(False)

        def work() -> None:
            try:
                pic = match.read_picture(path, keep_dark=keep_dark)
                rows = match.rank(pic, themes)[:SHORTLIST]
                GLib.idle_add(self.match_ready, path, pic, rows, None)
            except Exception as e:  # an unreadable file, mostly
                GLib.idle_add(self.match_ready, path, None, [], e)

        threading.Thread(target=work, daemon=True).start()

    def match_ready(self, path: str, pic, rows: list, error) -> bool:
        self.match_button.set_sensitive(True)
        if error is not None:
            self.toasts.add_toast(Adw.Toast(title=f"Couldn't read {GLib.markup_escape_text(Path(path).name)}",
                                            priority=Adw.ToastPriority.HIGH))
            return False
        self.picture, self.picture_read = path, pic
        self.ranked = {m.slug: (i, m) for i, m in enumerate(rows)}
        self.match_thumb.set_paintable(thumbnail(path, 120, 72))
        self.match_title.set_label(f"Themes you have that match {Path(path).name}")
        self.match_colours.set_content_width(len(pic.colours) * 22)
        self.match_colours.queue_draw()
        self.match_strip.set_reveal_child(True)
        self.shade.set_sensitive(False)
        self.only_walls.set_sensitive(False)
        self.use_picture.set_active(True)
        self.refilter()
        self.sorter.changed(Gtk.SorterChange.DIFFERENT)
        self.redraw_cards()
        if not rows:
            self.heading.set_subtitle("Nothing matches. Try Keep it dark.")
        self.selection.set_selected(Gtk.INVALID_LIST_POSITION)
        self.select(rows[0].slug if rows else None)
        self.on_selected()
        return False

    def open_picker(self) -> None:
        if self.picture is None:
            return
        from .picker import Picker
        Picker(self, self.picture, keep_dark=self.keep_dark.get_active() or not self.picture_read.light) \
            .present(self)

    def theme_built(self, slug: str, apply: bool) -> None:
        """A theme just saved by the dot picker: into the gallery, selected, applied if asked."""
        try:
            p = Palette.from_toml(library.find(slug))
        except Exception as e:
            self.stuck("Couldn't read the new theme", str(e))
            return
        self.store.append(ThemeItem(p))
        self.store.sort(lambda a, b: (a.palette.name.lower() > b.palette.name.lower())
                        - (a.palette.name.lower() < b.palette.name.lower()))
        self.end_match()
        self.select(slug)
        self.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(p.name)} saved"))
        if apply:
            self.apply_current()

    def open_editor(self) -> None:
        if self.current is None:
            return
        from .edit import Editor
        Editor(self, self.current.palette, self.picture if self.with_picture() else None).present(self)

    def open_browse(self) -> None:
        from .browse import Browse
        Browse(self).present(self)

    def import_file(self) -> None:
        """The way in from the window, for a .btweakz that came without the internet (Brent, 2026-12-16).
        The same offer as a double-click in Files: it shows the theme and asks before adding it."""
        filters = Gio.ListStore.new(Gtk.FileFilter)
        ff = Gtk.FileFilter(name="Btweakz themes")
        ff.add_pattern("*.btweakz")
        ff.add_mime_type("application/x-btweakz")
        filters.append(ff)
        dialog = Gtk.FileDialog(title="Import a theme file", filters=filters)

        def chosen(_d, result) -> None:
            try:
                f = dialog.open_finish(result)
            except GLib.Error:
                return   # cancelled
            if f is None or f.get_path() is None:
                return
            from .offer import offer
            offer(self, f.get_path())

        dialog.open(self, None, chosen)

    def save_as_file(self) -> None:
        if self.current is None:
            return
        p = self.current.palette
        dialog = Gtk.FileDialog(title=f"Export {p.name}", initial_name=f"{p.slug}.btweakz")

        def chosen(_d, result) -> None:
            try:
                f = dialog.save_finish(result)
            except GLib.Error:
                return   # cancelled
            if f is None or f.get_path() is None:
                return

            def done(ok: bool, out: str) -> None:
                if not ok:
                    self.stuck("Couldn't save the file", out)
                    return
                self.toasts.add_toast(Adw.Toast(
                    title=f"Saved {GLib.markup_escape_text(Path(f.get_path()).name)}: "
                          "anyone with Btweakz can open it to add the theme"))

            self.run_cli(["pack", p.slug, "-o", f.get_path()], done)

        dialog.save(self, None, chosen)

    # ---- removing one of your own

    def ask_remove(self) -> None:
        if self.current is None or not library.is_own(self.current.palette.slug):
            return
        p = self.current.palette
        name = GLib.markup_escape_text(p.name)
        if library.shipped(p.slug):
            heading, verb = f"Put {name} back to the original?", "Back to the original"
            body = ("Your changes to it (its picture, its tmux colours) go to the Trash, and the version "
                    "that came with Btweakz takes its place.")
        else:
            heading, verb = f"Move {name} to the Trash?", "Move to Trash"
            body = "It leaves this list. You can get it back from the Trash."
        # Brent 2026-12-16: the gallery stays his to add to or take from; this never touches it.
        body += " Only on this computer: the online gallery isn't touched."
        if p.slug == self.active:
            body += " It's the theme you have on now: your desktop keeps its colours until you apply another."
        good = backup.known_good()
        if good and good.get("slug") == p.slug and not library.shipped(p.slug):
            body += " Your known good uses it, so restoring that would no longer work."
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("remove", verb)
        dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, answer: answer == "remove" and self.remove_theme(p))
        dialog.present(self)

    def start_rename(self) -> None:
        self.rename_entry.set_text(self.current.palette.name)
        self.rename_entry.grab_focus()
        self.rename_entry.select_region(0, -1)

    def finish_rename(self) -> None:
        self.rename_pop.popdown()
        p = self.current.palette
        name = one_line(self.rename_entry.get_text(), NAME_MAX)
        if not name or name == p.name:
            return
        try:
            write_meta(library.editable(p.slug), "name", name)
        except OSError as e:
            self.stuck(f"Couldn't rename {p.name}", str(e))
            return
        library.changed()
        q = Palette.from_toml(library.find(p.slug))
        for i, item in enumerate(self.store):
            if item.palette.slug == p.slug:
                self.store.splice(i, 1, [ThemeItem(q)])
                break
        self.store.sort(lambda a, b: (a.palette.name.lower() > b.palette.name.lower())
                        - (a.palette.name.lower() < b.palette.name.lower()))
        self.select(q.slug)
        self.on_selected()                   # the same row stays selected, so nothing else redraws the title
        self.toasts.add_toast(Adw.Toast(title=f"Renamed to {GLib.markup_escape_text(q.name)}"))

    def remove_theme(self, p: Palette) -> None:
        try:
            Gio.File.new_for_path(str(library.own_path(p.slug))).trash(None)
        except GLib.Error as e:
            self.stuck(f"Couldn't move {p.name} to the Trash", e.message)
            return
        library.changed()
        for i, item in enumerate(self.store):
            if item.palette.slug == p.slug:
                self.store.remove(i)
                break
        back = library.find(p.slug)          # the shipped one, if this was a changed copy
        if back is not None:
            q = Palette.from_toml(back)
            self.store.append(ThemeItem(q))
            self.store.sort(lambda a, b: (a.palette.name.lower() > b.palette.name.lower())
                            - (a.palette.name.lower() < b.palette.name.lower()))
            self.select(q.slug)
            self.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(q.name)} is back to the original"))
        else:
            self.select(self.active)
            self.toasts.add_toast(Adw.Toast(title=f"{GLib.markup_escape_text(p.name)} moved to the Trash"))

    def open_apps(self) -> None:
        from .apps import Apps
        Apps(self).present(self)

    def theme_got(self, slug: str) -> None:
        """A theme just fetched from the online gallery: into the list and selected."""
        try:
            p = Palette.from_toml(library.find(slug))
        except Exception as e:
            self.stuck("Couldn't read the theme", str(e))
            return
        for i, item in enumerate(self.store):
            if item.palette.slug == slug:    # one already here, mended (its picture given back)
                self.store.splice(i, 1, [ThemeItem(p)])
                break
        else:
            self.store.append(ThemeItem(p))
        self.store.sort(lambda a, b: (a.palette.name.lower() > b.palette.name.lower())
                        - (a.palette.name.lower() < b.palette.name.lower()))
        self.select(slug)
        self.on_selected()                   # the same row may stay selected; show what changed

    def end_match(self) -> None:
        self.picture = self.picture_read = None
        self.ranked = {}
        self.match_strip.set_reveal_child(False)
        self.shade.set_sensitive(True)
        self.only_walls.set_sensitive(True)
        self.refilter()
        self.sorter.changed(Gtk.SorterChange.DIFFERENT)
        self.redraw_cards()
        self.select(self.current.palette.slug if self.current else self.active)
        self.on_selected()

    def draw_picture_colours(self, _area, cr, _w: int, h: int) -> None:
        if self.picture_read is None:
            return
        for i, s in enumerate(self.picture_read.colours):
            rounded(cr, i * 22, 0, 18, h, 4)
            set_source(cr, s.hex)
            cr.fill()

    def show_why(self) -> None:
        found = self.ranked.get(self.current.palette.slug) if self.current else None
        self.why.set_visible(found is not None)
        if not found:
            return
        m = found[1]
        self.why_label.set_label(f"Has {m.hits} of the picture's {m.of} colours. "
                                 "Top: the picture. Below: this theme's nearest.")
        p = self.current.palette
        name = Path(self.picture).name
        if p.wallpaper and Path(p.wallpaper).expanduser() != Path(self.picture):
            self.use_picture_label.set_label(f"Use {name} as its wallpaper (replaces {Path(p.wallpaper).name})")
        else:
            self.use_picture_label.set_label(f"Use {name} as its wallpaper")
        self.why_area.queue_draw()

    def draw_why(self, _area, cr, w: int, h: int) -> None:
        found = self.ranked.get(self.current.palette.slug) if self.current else None
        if not found:
            return
        carried = found[1].carried
        p = self.current.palette
        cell = min(34, (w - 4) / max(1, len(carried)))
        half = (h - 6) / 2
        for i, (swatch, slot, d) in enumerate(carried):
            x = i * cell
            rounded(cr, x, 0, cell - 4, half, 4)
            set_source(cr, swatch.hex)
            cr.fill()
            rounded(cr, x, half + 6, cell - 4, half, 4)
            set_source(cr, p.colors[slot])
            if d < match.HIT:
                cr.fill()
            else:
                # Not close enough to count: shown faint, so the gap is visible.
                cr.save()
                cr.clip()
                set_source(cr, p.colors[slot], 0.35)
                cr.paint()
                cr.restore()

    # ---- apply

    def run_cli(self, args: list[str], done) -> bool:
        """Run bin/btweakz with one job at a time; done(ok, output) gets the result."""
        if self.spinner.get_visible():
            return False
        self.apply_button.set_sensitive(False)
        self.spinner.set_visible(True)

        def finished(proc, result) -> None:
            _, out, _ = proc.communicate_utf8_finish(result)
            self.spinner.set_visible(False)
            self.apply_button.set_sensitive(True)
            ok = proc.get_successful()
            if not ok:
                print(out, file=sys.stderr)
            done(ok, out)

        proc = Gio.Subprocess.new([str(BTWEAKZ), *args],
                                  Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
        proc.communicate_utf8_async(None, None, finished)
        return True

    def stuck(self, what: str, out: str, report: bool = False) -> None:
        last = out.strip().splitlines()[-1] if out.strip() else "no output"
        toast = Adw.Toast(title=f"{what}: {GLib.markup_escape_text(last)}", timeout=0,
                          priority=Adw.ToastPriority.HIGH)
        if report:
            toast.set_button_label("What's wrong?")
            toast.connect("button-clicked", lambda *_: self.show_report())
        self.toasts.add_toast(toast)

    def show_report(self) -> None:
        """`btweakz report` in a dialog, with a Copy button: the thing to paste to a helper."""
        text = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.NONE,
                            top_margin=10, bottom_margin=10, left_margin=12, right_margin=12)
        text.get_buffer().set_text("Looking…")
        copy = Gtk.Button(label="Copy", sensitive=False)
        github = Gtk.Button(label="Report on GitHub…", sensitive=False, css_classes=["suggested-action"],
                            tooltip_text="Opens a new issue in your browser with this filled in. "
                                         "You look it over and send it yourself.")
        header = Adw.HeaderBar()
        header.pack_start(copy)
        header.pack_start(github)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=text, vexpand=True))
        view.add_top_bar(header)
        intro = Gtk.Label(wrap=True, xalign=0, margin_start=12, margin_end=12, margin_top=6, margin_bottom=6,
                          label="Report on GitHub opens a new issue in your browser with this filled in: "
                                "add what you were doing, look it over (it can show your folder names), "
                                "and send it. Or Copy it for whoever helps you. Nothing is sent from here.")
        view.add_top_bar(intro)
        dialog = Adw.Dialog(title="What's wrong", child=view, content_width=1000, content_height=680)

        def copied(*_):
            buf = text.get_buffer()
            self.get_clipboard().set(buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False))
            copy.set_label("Copied")

        def to_github(*_):
            from ..report import issue_link
            buf = text.get_buffer()
            report = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
            link, whole = issue_link(report)
            if not whole:          # too long for the address: it goes on the clipboard instead
                self.get_clipboard().set(report)
            Gtk.UriLauncher(uri=link).launch(self, None, None)
            github.set_label("Opened in your browser" if whole else "Opened: paste the report there")

        def finished(proc, result) -> None:
            _, out, _ = proc.communicate_utf8_finish(result)
            text.get_buffer().set_text(out or "The report came back empty.")
            copy.set_sensitive(bool(out))
            github.set_sensitive(bool(out))

        copy.connect("clicked", copied)
        github.connect("clicked", to_github)
        proc = Gio.Subprocess.new([str(BTWEAKZ), "report"],
                                  Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
        proc.communicate_utf8_async(None, None, finished)
        dialog.present(self)

    def apply_current(self) -> None:
        if self.current is None or self.spinner.get_visible():
            return
        p = self.current.palette
        if p.slug in self.unsaved:
            self.tmux_store(p)  # apply reads the file, and should deliver what's on screen
            self.show_tmux()
        if self.with_picture() and p.wallpaper != self.picture:
            self.set_wallpaper(self.picture)

        def done(ok: bool, out: str) -> None:
            if not ok:
                # A failed part no longer stops the rest; if the theme still went on, say that.
                on = ACTIVE_FILE.exists() and ACTIVE_FILE.read_text().strip() == p.slug
                if on:
                    self.became_active(p)
                failed = next((l for l in out.splitlines() if l.startswith("Done, but")), None)
                if on and failed:   # "Done, but 2 part(s) failed: gdm, papirus. `btweakz report`…"
                    parts = failed.split("failed: ", 1)[1].split(".", 1)[0]
                    self.stuck(f"{p.name} is on, except", parts, report=True)
                else:
                    self.stuck("Apply stopped partway", out, report=True)
                return
            self.became_active(p)
            self.toasts.add_toast(self.on_toast(p))

        self.run_cli(["apply", p.slug], done)

    def on_toast(self, p: Palette) -> Adw.Toast:
        """'X is on', or, when its folders were coloured but the icons aren't Papirus (so they
        don't show), that plus a button to switch. Asked on each apply, never done for them."""
        name = GLib.markup_escape_text(p.name)
        flavour = papirus.unseen(p)
        if not flavour:
            return Adw.Toast(title=f"{name} is on")
        toast = Adw.Toast(title=f"{name} is on. Its folder colours need Papirus icons to show",
                          button_label="Use Papirus", timeout=10)

        def switch(*_):
            try:
                papirus.use(flavour)
            except Exception as e:
                self.toasts.add_toast(Adw.Toast(title=f"Couldn't switch icons: {GLib.markup_escape_text(str(e))}"))
                return
            self.toasts.add_toast(Adw.Toast(title=f"Icons are now {flavour}"))
        toast.connect("button-clicked", switch)
        return toast

    def became_active(self, p: Palette) -> None:
        self.active = p.slug
        self.wear(p)
        self.redraw_cards()
        self.on_selected()

    # ---- known good

    def show_known_good(self) -> None:
        saved = backup.known_good()
        if saved is None:
            self.good_label.set_label("Nothing saved yet.")
        else:
            when = datetime.fromisoformat(saved["saved"]).strftime("%B %-d, %Y")
            self.good_label.set_label(f"Known good: {when}, {saved['name']}")
        self.good_restore.set_sensitive(saved is not None)

    def save_known_good(self) -> None:
        def done(ok: bool, out: str) -> None:
            if not ok:
                self.stuck("Couldn't save", out)
                return
            self.show_known_good()
            self.toasts.add_toast(Adw.Toast(title="Known good saved"))

        self.good_menu.popdown()
        self.run_cli(["save"], done)

    # ---- share to the online gallery

    def ask_share(self) -> None:
        p = self.current.palette
        pic = p.wallpaper_path()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        if pic is not None:
            frame = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, height_request=170, can_shrink=True,
                                css_classes=["wallpaper-frame"], overflow=Gtk.Overflow.HIDDEN)
            frame.set_filename(str(pic))
            box.append(frame)
        group = Adw.PreferencesGroup()
        maker = Adw.EntryRow(title="Your name, as it will show", text=self.state.get("share_maker", ""))
        group.add(maker)
        credit = Adw.EntryRow(title="Who made the picture (if not you)", visible=pic is not None)
        group.add(credit)
        send_pic = Adw.SwitchRow(title="Send the picture", active=True, visible=pic is not None)
        send_pic.connect("notify::active", lambda *_: credit.set_visible(send_pic.get_active()))
        group.add(send_pic)
        box.append(group)

        dialog = Adw.AlertDialog(
            heading=f"Share {p.name}",
            body="It goes to the Btweakz gallery for everyone to browse, with your name on it. "
                 "Someone looks at it first, so it shows up there after a little while.",
            extra_child=box)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("share", "Share")
        dialog.set_response_appearance("share", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("share")
        dialog.set_close_response("cancel")
        ready = lambda *_: dialog.set_response_enabled("share", bool(maker.get_text().strip()))  # noqa: E731
        maker.connect("changed", ready)
        ready()

        def answered(_d, answer: str) -> None:
            if answer != "share":
                return
            name = maker.get_text().strip()
            self.state["share_maker"] = name
            self.save_state()
            args = ["share", p.slug, "--maker", name]
            if pic is not None and send_pic.get_active():
                if credit.get_text().strip():
                    args += ["--credit", credit.get_text().strip()]
            else:
                args.append("--no-picture")
            self.share_send(p, args)

        dialog.connect("response", answered)
        dialog.present(self)

    def share_send(self, p: Palette, args: list[str]) -> None:
        def done(ok: bool, out: str) -> None:
            if not ok:
                self.stuck(f"{GLib.markup_escape_text(p.name)} wasn't shared", out)
                return
            last = out.strip().splitlines()[-1] if out.strip() else "Sent."
            self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(last), timeout=8,
                                            priority=Adw.ToastPriority.HIGH))

        # No "Sending…" toast: the spinner says it, and a queued toast would hide the answer.
        if not self.run_cli(args, done):
            self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

    def confirm_restore(self) -> None:
        saved = backup.known_good()
        self.good_menu.popdown()
        if saved is None:
            return
        dialog = Adw.AlertDialog(heading="Restore known good?",
                                 body=f"This puts back the configs saved with {saved['name']}, re-applies that "
                                      "theme, and replaces your current setup.")
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("restore", "Restore")
        dialog.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, answer: answer == "restore" and self.restore_known_good())
        dialog.present(self)

    def restore_known_good(self) -> None:
        def done(ok: bool, out: str) -> None:
            if not ok:
                self.stuck("Restore stopped partway", out)
                return
            p = self.find(backup.known_good()["slug"])
            self.select(p.slug)
            self.became_active(p)
            self.toasts.add_toast(Adw.Toast(title=f"Back to {GLib.markup_escape_text(p.name)}"))

        self.run_cli(["restore"], done)

    # ---- what apply touches

    def show_changes(self) -> None:
        if self.current is None or not self.changes.get_expanded():
            return
        slug = self.current.palette.slug
        proc = Gio.Subprocess.new([str(BTWEAKZ), "apply", slug, "--dry-run", "--json"],
                                  Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        proc.communicate_utf8_async(None, None, self.changes_ready, slug)

    def changes_ready(self, proc: Gio.Subprocess, result, slug: str) -> None:
        _, out, _ = proc.communicate_utf8_finish(result)
        if self.current is None or self.current.palette.slug != slug:
            return  # moved on while this was running
        try:
            rows = [r for r in json.loads(out) if r["name"] not in HIDDEN_ADAPTERS]
        except ValueError:
            self.changes_label.set_label("Couldn't work out what this theme would change.")
            return
        changing = [r["name"] for r in rows if r["status"] == "change"]
        parts = []
        if changing:
            parts.append("<b>Will change</b>\n" + GLib.markup_escape_text(", ".join(changing)))
        steps = [f"{name}: {MANUAL_STEPS[name]}" for name in changing if name in MANUAL_STEPS]
        if steps:
            parts.append("<b>Needs a step from you</b>\n" + GLib.markup_escape_text("\n".join(steps)))
        for title, status in (("Stays as it is", "skipped"), ("Problem", "problem")):
            lines = [f"{r['name']}: {r['detail']}" for r in rows if r["status"] == status]
            if lines:
                parts.append(f"<b>{title}</b>\n" + GLib.markup_escape_text("\n".join(lines)))
        self.changes_label.set_markup("\n\n".join(parts))

    def redraw_cards(self) -> None:
        for area in self.cards:
            area.queue_draw()

    def wear(self, p: Palette | None) -> None:
        """Dress the window in a scheme, using the same shape as the Mattermost adapter:
        base00 ground, base01 raised, text on a fill is whichever end reads better."""
        if p is None:
            return
        c = self.colors = p.colors
        accent = pick_accent(p)
        accent = c.get(accent, accent)
        on_accent = c["base00"] if abs(luminance(accent) - luminance(c["base00"])) > 0.35 else c["base07"]
        pairs = {"window": ("base00", "base05"), "view": ("base00", "base05"), "headerbar": ("base01", "base05"),
                 "sidebar": ("base01", "base05"), "secondary-sidebar": ("base01", "base05"),
                 "card": ("base01", "base05"), "popover": ("base01", "base05"), "dialog": ("base01", "base05")}
        lines = []
        for name, (bg, fg) in pairs.items():
            lines += [f"--{name}-bg-color: {c[bg]};", f"--{name}-fg-color: {c[fg]};"]
        lines += [f"--headerbar-backdrop-color: {c['base01']};", f"--sidebar-backdrop-color: {c['base01']};",
                  f"--accent-bg-color: {accent};", f"--accent-fg-color: {on_accent};", f"--accent-color: {accent};"]
        self.provider.load_from_string(":root { " + " ".join(lines) + " }")
        Adw.StyleManager.get_default().set_color_scheme(
            Adw.ColorScheme.FORCE_DARK if is_dark(p) else Adw.ColorScheme.FORCE_LIGHT)


def main() -> None:
    # HANDLES_OPEN: a .btweakz file or a btweakz:// link opens here (or in the window already open).
    app = Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
    app.connect("activate", lambda a: (a.get_active_window() or Window(a)).present())

    def opened(a, files, _n, _hint) -> None:
        w = a.get_active_window() or Window(a)
        w.present()
        from .offer import offer
        for f in files:
            uri = f.get_uri()
            offer(w, uri if uri.startswith("btweakz:") else (f.get_path() or uri))

    app.connect("open", opened)
    sys.exit(app.run(sys.argv[:1] + sys.argv[1:]))
