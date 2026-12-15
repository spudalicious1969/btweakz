"""The Apps page: what Btweakz can theme, which of them this computer has, and getting the rest.

One row per app. Install uses the system's own software through `bin/btweakz apps install` (GNOME's
password prompt), then puts the current theme on the new app. Apps the system doesn't carry get
a "Get it" link to their own page. Reading the list happens in a thread; changes go through the
CLI, like everything else the window does.
"""
from __future__ import annotations

import threading

from gi.repository import Adw, GLib, Gtk

from .. import apps


class Apps(Adw.Dialog):
    def __init__(self, window) -> None:
        super().__init__(title="Apps Btweakz can theme", content_width=760, content_height=820)
        self.window = window
        self.rows: dict[str, Adw.ActionRow] = {}
        self.suffixes: dict[str, Gtk.Widget] = {}
        self.busy: str | None = None

        self.page = Adw.PreferencesPage()
        intro = Adw.PreferencesGroup(
            description="Btweakz themes these whenever they're on your computer, and skips the ones "
                        "that aren't. <b>Install</b> uses your system's own software and asks for your "
                        "password; the new app gets your current theme straight away. The rest link to "
                        "their own pages.")
        self.page.add(intro)
        self.groups = {}
        for name in apps.GROUPS:
            g = Adw.PreferencesGroup(title=name)
            self.page.add(g)
            self.groups[name] = g
        for a in apps.APPS:
            row = Adw.ActionRow(title=a.name, subtitle=a.what, subtitle_lines=3)
            self.groups[a.group].add(row)
            self.rows[a.id] = row

        self.toasts = Adw.ToastOverlay(child=self.page)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.load()

    # ---- reading

    def load(self) -> None:
        for a in apps.APPS:
            if not self.busy == a.id:
                self.set_suffix(a.id, Adw.Spinner(width_request=16, height_request=16, valign=Gtk.Align.CENTER))

        def work() -> None:
            rows = apps.survey()
            GLib.idle_add(self.surveyed, rows)

        threading.Thread(target=work, daemon=True).start()

    def surveyed(self, rows: list[dict]) -> bool:
        for r in rows:
            self.show(r)
        return False

    def set_suffix(self, app_id: str, widget: Gtk.Widget) -> None:
        old = self.suffixes.pop(app_id, None)
        if old is not None:
            self.rows[app_id].remove(old)
        self.rows[app_id].add_suffix(widget)
        self.suffixes[app_id] = widget

    def show(self, r: dict) -> None:
        app_id, state = r["id"], r["state"]
        if state == "here":
            box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER, css_classes=["dim-label"])
            box.append(Gtk.Image(icon_name="object-select-symbolic"))
            box.append(Gtk.Label(label="Installed"))
            self.set_suffix(app_id, box)
        elif state == "next-login":
            self.set_suffix(app_id, Gtk.Label(label="On at your next login", valign=Gtk.Align.CENTER,
                                              css_classes=["dim-label"]))
        elif state == "off":
            b = Gtk.Button(label="Turn on", valign=Gtk.Align.CENTER,
                           tooltip_text="Installed but switched off. Turn it on in GNOME.")
            b.connect("clicked", lambda *_: self.run(app_id, "on"))
            self.set_suffix(app_id, b)
        elif r["how"] == "install":
            b = Gtk.Button(label="Install", valign=Gtk.Align.CENTER, css_classes=["suggested-action"],
                           tooltip_text=f"Installs {r['package']} from your system's software")
            b.connect("clicked", lambda *_: self.run(app_id, "install"))
            self.set_suffix(app_id, b)
        elif r["how"] == "link":
            b = Gtk.Button(valign=Gtk.Align.CENTER, tooltip_text=r["link"])
            inner = Gtk.Box(spacing=6)
            inner.append(Gtk.Label(label="Get it"))
            inner.append(Gtk.Image(icon_name="adw-external-link-symbolic"))
            b.set_child(inner)
            b.connect("clicked", lambda *_: Gtk.UriLauncher(uri=r["link"]).launch(self.window, None, None))
            self.set_suffix(app_id, b)
        else:
            self.set_suffix(app_id, Gtk.Label(label="Not here", valign=Gtk.Align.CENTER,
                                              css_classes=["dim-label"]))

    # ---- changes

    def run(self, app_id: str, action: str) -> None:
        app = apps.find(app_id)

        def done(ok: bool, out: str) -> None:
            self.busy = None
            if not ok:
                last = out.strip().splitlines()[-1] if out.strip() else "it didn't work"
                self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(last), timeout=0,
                                                priority=Adw.ToastPriority.HIGH))
            else:
                said = [l for l in out.splitlines() if l.startswith(app.name)]
                title = said[-1] if said else f"{app.name} is ready"
                wearing = [l for l in out.splitlines() if l.startswith("Applying '")]
                if wearing and action == "install":
                    theme = wearing[-1].split("'")[1]
                    title = f"{app.name} is installed, wearing {theme}"
                    if app.extension and "next login" in out:
                        title += ". It turns on at your next login"
                if "Installed, but theming it failed" in out:
                    title = f"{app.name} is installed, but theming it failed. The ? button has the details."
                self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(title), timeout=6,
                                                priority=Adw.ToastPriority.HIGH))
            self.load()

        if not self.window.run_cli(["apps", action, app_id], done):
            self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))
            return
        self.busy = app_id
        box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        box.append(Adw.Spinner(width_request=16, height_request=16))
        box.append(Gtk.Label(label="Installing…" if action == "install" else "Turning on…",
                             css_classes=["dim-label"]))
        self.set_suffix(app_id, box)
