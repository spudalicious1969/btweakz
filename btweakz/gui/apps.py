"""The Apps page: what Btweakz can theme, which of them this computer has, and getting the rest.

The last group, Web apps, is the site scripts (webapps.py): the browser (a choice when there's both a
Chrome and a Firefox), the extension that runs them, then one row per script,
with an address box for a web app people run themselves and Add to browser.

One row per app. Install uses the system's own software through `bin/btweakz apps install` (GNOME's
password prompt), then puts the current theme on the new app. Apps the system doesn't carry get
a "Get it" link to their own page. Reading the list happens in a thread; changes go through the
CLI, like everything else the window does.
"""
from __future__ import annotations

import threading

from gi.repository import Adw, GLib, Gtk

from .. import apps, homepages, recipes, webapps
from ..adapters import firefox, spotify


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

        # Your new tab: Dash or a homepage (docs/homepages.md). Changes go through the CLI.
        self.newtab = Adw.PreferencesGroup(
            title="Your new tab",
            description="What Chrome shows in a new tab, once the start page is loaded (see Dash under "
                        "Other apps), and Firefox too if you switch it on here. <b>Dash</b>, or a <b>homepage</b>: a whole page someone made in HTML "
                        "and CSS, wearing your theme. Nothing in a homepage can run.")
        self.page.add(self.newtab)
        self.tab_ids: list[str] = []
        self.tab_quiet = False
        self.tab_row = Adw.ComboRow(title="Start page")
        self.tab_row.connect("notify::selected", lambda *_: self.choose_tab())
        self.tab_remove = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                                     css_classes=["flat"], tooltip_text="Remove this homepage from this computer")
        self.tab_remove.connect("clicked", lambda *_: self.remove_tab())
        self.tab_share = Gtk.Button(icon_name="emblem-shared-symbolic", valign=Gtk.Align.CENTER,
                                    css_classes=["flat"], tooltip_text="Share this homepage on the gallery")
        self.tab_share.connect("clicked", lambda *_: self.share_tab())
        self.tab_row.add_suffix(self.tab_share)
        self.tab_row.add_suffix(self.tab_remove)
        self.newtab.add(self.tab_row)
        add = Adw.ActionRow(title="Add a homepage…", subtitle="A folder with its index.html in it",
                            activatable=True)
        add.add_suffix(Gtk.Image(icon_name="folder-open-symbolic"))
        add.connect("activated", lambda *_: self.add_tab())
        self.newtab.add(add)
        self.ff_quiet = False
        self.ff_row = Adw.SwitchRow(title="Use it in Firefox", active=firefox.tab_on(),
                                    subtitle="Its new tab and home page. Asks for your password the first time; "
                                             "shows once Firefox is closed and opened again.")
        self.ff_row.connect("notify::active", lambda *_: self.firefox_tab())
        self.ff_row.set_visible(bool(firefox.profiles()))
        self.newtab.add(self.ff_row)
        self.fill_tabs()

        self.groups = {}
        for name in apps.GROUPS:
            g = Adw.PreferencesGroup(title=name)
            self.page.add(g)
            self.groups[name] = g
        for a in apps.all_apps():
            row = Adw.ActionRow(title=a.name, subtitle=GLib.markup_escape_text(a.what), subtitle_lines=4)
            self.groups[a.group].add(row)
            self.rows[a.id] = row
            r = recipes.find(a.id)
            if r is not None and recipes.can_share(r):      # a recipe you made: yours to share
                share = Gtk.Button(icon_name="emblem-shared-symbolic", valign=Gtk.Align.CENTER,
                                   css_classes=["flat"], tooltip_text=f"Share your {a.name} recipe on the gallery")
                share.connect("clicked", lambda _b, r=r: self.ask_share(r))
                row.add_suffix(share)

        # Web apps: site scripts, run in the browser by an extension. Built when the survey's in,
        # since the list includes the person's own scripts.
        self.web = Adw.PreferencesGroup(
            title="Web apps")
        self.page.add(self.web)
        self.web_rows: list[Gtk.Widget] = []
        self.browser: str | None = None     # "chrome" or "firefox", once known; the person's pick stays

        self.toasts = Adw.ToastOverlay(child=self.page)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)
        self.load()

    # ---- reading

    def load(self) -> None:
        for a in apps.all_apps():
            if not self.busy == a.id:
                self.set_suffix(a.id, Adw.Spinner(width_request=16, height_request=16, valign=Gtk.Align.CENTER))

        def work() -> None:
            rows = apps.survey()
            web = (webapps.tampermonkey(), webapps.firefox_extension(), webapps.default_is_firefox(),
                   webapps.survey())
            GLib.idle_add(self.surveyed, rows, web)

        threading.Thread(target=work, daemon=True).start()

    def surveyed(self, rows: list[dict], web: tuple) -> bool:
        for r in rows:
            self.show(r)
        self.show_web(*web)
        return False

    # ---- your new tab

    def fill_tabs(self) -> None:
        pages = homepages.installed()
        self.tab_ids = ["dash"] + [h.id for h in pages]
        cur = homepages.current()
        self.tab_quiet = True
        self.tab_row.set_model(Gtk.StringList.new(["Dash"] + [h.name for h in pages]))
        self.tab_row.set_selected(self.tab_ids.index(cur) if cur in self.tab_ids else 0)
        self.tab_quiet = False
        self.tab_remove.set_visible(cur != "dash")
        self.tab_share.set_visible(cur != "dash")

    def tab_said(self, ok: bool, out: str) -> None:
        lines = [l for l in out.strip().splitlines() if l.strip()]
        if ok:
            self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(lines[-1] if lines else "Done")))
        else:
            self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(lines[-1] if lines else "It didn't work"),
                                            timeout=0, priority=Adw.ToastPriority.HIGH))
        self.fill_tabs()

    def choose_tab(self) -> None:
        if self.tab_quiet:
            return
        i = self.tab_row.get_selected()
        if i >= len(self.tab_ids) or self.tab_ids[i] == homepages.current():
            return
        if not self.window.run_cli(["homepage", "use", self.tab_ids[i]], self.tab_said):
            self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))
            self.fill_tabs()

    def firefox_tab(self) -> None:
        if self.ff_quiet:
            return
        on = self.ff_row.get_active()

        def settle() -> None:                      # the switch shows what's true, whatever happened
            self.ff_quiet = True
            self.ff_row.set_active(firefox.tab_on())
            self.ff_quiet = False

        def done(ok: bool, out: str) -> None:
            self.tab_said(ok, out)
            settle()

        if not self.window.run_cli(["firefox-tab", "on" if on else "off"], done):
            self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))
            settle()

    def share_tab(self) -> None:
        hid = homepages.current()
        if hid == "dash":
            return
        win = self.window
        name = self.tab_row.get_selected_item().get_string()
        group = Adw.PreferencesGroup()
        maker = Adw.EntryRow(title="Your name, as it will show", text=win.state.get("share_maker", ""))
        group.add(maker)
        d = Adw.AlertDialog(
            heading=f"Share the {name} homepage",
            body="It goes to the Btweakz gallery with your name on it. Someone reads every line of it "
                 "first, so it shows up there after a while, and nobody gets it unless they choose to.",
            extra_child=group)
        d.add_response("cancel", "Cancel")
        d.add_response("share", "Share")
        d.set_response_appearance("share", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("share")
        d.set_close_response("cancel")
        ready = lambda *_: d.set_response_enabled("share", bool(maker.get_text().strip()))  # noqa: E731
        maker.connect("changed", ready)
        ready()

        def answered(_d, answer: str) -> None:
            if answer != "share":
                return
            who = maker.get_text().strip()
            win.state["share_maker"] = who
            win.save_state()

            def done(ok: bool, out: str) -> None:
                last = out.strip().splitlines()[-1] if out.strip() else ("Sent." if ok else "It didn't go")
                self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(last), timeout=0 if not ok else 8,
                                                priority=Adw.ToastPriority.HIGH))

            if not win.run_cli(["homepage", "share", hid, "--maker", who], done):
                self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

        d.connect("response", answered)
        d.present(self)

    def remove_tab(self) -> None:
        hid = homepages.current()
        if hid == "dash":
            return
        name = self.tab_row.get_selected_item().get_string()
        d = Adw.AlertDialog(heading=f"Remove {name}?",
                            body="It comes off this computer, and your new tab goes back to Dash.")
        d.add_response("cancel", "Cancel")
        d.add_response("remove", "Remove")
        d.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_close_response("cancel")
        d.connect("response", lambda _d, a: a == "remove" and self.window.run_cli(
            ["homepage", "remove", hid], self.tab_said))
        d.present(self)

    def add_tab(self) -> None:
        def chosen(dialog, result) -> None:
            try:
                f = dialog.select_folder_finish(result)
            except GLib.Error:
                return                                           # cancelled
            folder = f.get_path()

            def added(ok: bool, out: str) -> None:
                if not ok:
                    problems = [l.strip() for l in out.splitlines()[1:] if l.strip()] or [out.strip()]
                    d = Adw.AlertDialog(heading="That folder isn't a homepage",
                                        body="\n".join(problems[:12]) + ("\n…" if len(problems) > 12 else ""))
                    d.add_response("ok", "OK")
                    d.present(self)
                    return
                hid = next((l.rsplit(" as ", 1)[1].split(".")[0] for l in out.splitlines()
                            if l.startswith("Added ") and " as " in l), None)
                if hid:
                    self.window.run_cli(["homepage", "use", hid], self.tab_said)
                else:
                    self.tab_said(True, out)

            if not self.window.run_cli(["homepage", "add", folder], added):
                self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

        Gtk.FileDialog(title="Choose a homepage's folder").select_folder(self.window, None, chosen)

    # ---- web apps

    CHROME_HOW = ("Websites in your theme, through the Tampermonkey extension. Once, in "
                  "<tt>chrome://extensions</tt> → Tampermonkey → <b>Details</b>, switch on <b>Allow User "
                  "Scripts</b> and <b>Allow access to file URLs</b>. For an app you run yourself, type "
                  "its address; then <b>Add to browser</b> and press Install there.")
    FIREFOX_HOW = ("Websites in your theme, through the Violentmonkey extension. For an app you run "
                   "yourself, type its address; then <b>Add to browser</b> and press Install there. "
                   "Firefox's scripts carry their colours, so after you change theme, press "
                   "<b>Update</b> here for each one you use.")

    def pick_browser(self, row: Adw.ComboRow, web: tuple) -> bool:
        self.browser = "firefox" if row.get_selected() == 1 else "chrome"
        self.show_web(*web)
        return False

    def show_web(self, tm: bool | None, ff: str | None, ff_default: bool, scripts: list[dict]) -> None:
        both = tm is not None and ff is not None
        if not both:
            self.browser = "firefox" if ff is not None else "chrome"
        elif self.browser is None:
            self.browser = "firefox" if ff_default else "chrome"
        firefox = self.browser == "firefox"
        self.web.set_description(self.FIREFOX_HOW if firefox else self.CHROME_HOW)
        for w in self.web_rows:
            self.web.remove(w)
        self.web_rows = []

        if both:
            pick = Adw.ComboRow(title="Browser", subtitle="Where to add these",
                                model=Gtk.StringList.new(["Chrome or Chromium", "Firefox"]),
                                selected=1 if firefox else 0)
            # Rebuilding the rows from inside this row's own signal would pull it out from under itself.
            pick.connect("notify::selected", lambda r, _p: GLib.idle_add(
                self.pick_browser, r, (tm, ff, ff_default, scripts)))
            self.add_web(pick)

        row = Adw.ActionRow(title=(ff or "Violentmonkey") if firefox else "Tampermonkey",
                            subtitle="The browser extension that runs these.", subtitle_lines=2)
        if ff if firefox else tm:
            box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER, css_classes=["dim-label"])
            box.append(Gtk.Image(icon_name="object-select-symbolic"))
            box.append(Gtk.Label(label="Installed"))
            row.add_suffix(box)
        else:
            row.add_suffix(self.link_button(webapps.VIOLENTMONKEY_LINK if firefox else webapps.TAMPERMONKEY_LINK))
        self.add_web(row)

        for r in scripts:
            row = Adw.ActionRow(title=r["name"] + (" (yours)" if r["own"] and not r.get("recipe") else ""), subtitle=r["what"],
                                subtitle_lines=3)
            entry = None
            if r["addressed"]:
                entry = Gtk.Entry(text=", ".join(a.removeprefix("https://") for a in r["addresses"]),
                                  placeholder_text="its address", width_chars=22,
                                  valign=Gtk.Align.CENTER,
                                  tooltip_text=f"Where your {r['name']} lives, e.g. mail.example.com. "
                                               "Several? Separate them with commas.")
                row.add_suffix(entry)
            rec = recipes.find(r["recipe"]) if r.get("recipe") else None
            if rec is not None and recipes.can_share(rec):      # a web recipe you made: yours to share
                share = Gtk.Button(icon_name="emblem-shared-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                                   tooltip_text=f"Share your {rec.name} recipe on the gallery")
                share.connect("clicked", lambda _b, rec=rec: self.ask_share(rec))
                row.add_suffix(share)
            behind = firefox and r["firefox"] == "behind"
            b = Gtk.Button(label="Update" if behind else "Add to browser", valign=Gtk.Align.CENTER,
                           tooltip_text="Firefox has this with older colours or another address. Opens it "
                                        "with what you have now: press Install there." if behind else
                                        "Opens the script in your browser, where the extension offers "
                                        "Install. Again after changing the address.")
            b.connect("clicked", lambda _b, r=r, e=entry: self.add_to_browser(r, e))
            if entry is not None:
                entry.connect("activate", lambda _e, b=b: b.emit("clicked"))
            row.add_suffix(b)
            self.add_web(row)

    def add_web(self, row: Gtk.Widget) -> None:
        self.web.add(row)
        self.web_rows.append(row)

    def link_button(self, link: str) -> Gtk.Button:
        b = Gtk.Button(valign=Gtk.Align.CENTER, tooltip_text=link)
        inner = Gtk.Box(spacing=6)
        inner.append(Gtk.Label(label="Get it"))
        inner.append(Gtk.Image(icon_name="adw-external-link-symbolic"))
        b.set_child(inner)
        b.connect("clicked", lambda *_: Gtk.UriLauncher(uri=link).launch(self.window, None, None))
        return b

    def add_to_browser(self, r: dict, entry: Gtk.Entry | None) -> None:
        browser = self.browser or "chrome"
        args = ["webapps", "open", r["id"], "--browser", browser]
        if entry is not None:
            typed = [a for a in entry.get_text().replace(",", " ").split() if a]
            if not typed:
                self.toasts.add_toast(Adw.Toast(title=f"Type where your {r['name']} lives first"))
                entry.grab_focus()
                return
            args += typed

        def done(ok: bool, out: str) -> None:
            lines = [l for l in out.strip().splitlines() if l.strip()]
            if ok:
                title = (f"Opened {r['name']} in your browser: press Install there. Plain text instead? "
                         + ("Get Violentmonkey first." if browser == "firefox"
                            else "Tampermonkey needs Allow access to file URLs."))
                self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(title), timeout=10,
                                                priority=Adw.ToastPriority.HIGH))
                self.load()
            else:
                last = lines[-1] if lines else "it didn't work"
                self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(last), timeout=0,
                                                priority=Adw.ToastPriority.HIGH))

        if not self.window.run_cli(args, done):
            self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

    def set_suffix(self, app_id: str, widget: Gtk.Widget) -> None:
        old = self.suffixes.pop(app_id, None)
        if old is not None:
            self.rows[app_id].remove(old)
        self.rows[app_id].add_suffix(widget)
        self.suffixes[app_id] = widget

    def copy_button(self, text: str) -> Gtk.Button:
        b = Gtk.Button(icon_name="edit-copy-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat"],
                       tooltip_text=f"Copy {text}")

        def copy(*_):
            b.get_clipboard().set(text)
            self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(f"Copied {text}"), timeout=3))
        b.connect("clicked", copy)
        return b

    def show(self, r: dict) -> None:
        app_id, state = r["id"], r["state"]
        sub = GLib.markup_escape_text(r["what"])
        if state == "missing" and r["how"] == "install" and r.get("command"):
            sub += f"\n<tt>{GLib.markup_escape_text(r['command'])}</tt>"
            if r.get("needs"):
                name, page = r["needs"]
                sub += (f" · needs <a href=\"{GLib.markup_escape_text(page)}\">"
                        f"{GLib.markup_escape_text(name)}</a>")
        self.rows[app_id].set_subtitle(sub)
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
                           tooltip_text="Has Spicetify put your theme on Spotify. It changes Spotify's own files."
                           if app_id == "spotify" else "Installed but switched off. Turn it on in GNOME.")
            b.connect("clicked", lambda *_: self.turn_on(app_id))
            self.set_suffix(app_id, b)
        elif r["how"] == "install":
            b = Gtk.Button(label="Install", valign=Gtk.Align.CENTER, css_classes=["suggested-action"],
                           tooltip_text=f"Installs {r['package']} from your system's software")
            b.connect("clicked", lambda *_: self.run(app_id, "install"))
            box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
            box.append(self.copy_button(r["command"]))
            box.append(b)
            self.set_suffix(app_id, box)
        elif r["how"] == "link":
            self.set_suffix(app_id, self.link_button(r["link"]))
        else:
            self.set_suffix(app_id, Gtk.Label(label="Not here", valign=Gtk.Align.CENTER,
                                              css_classes=["dim-label"]))

    # ---- sharing a recipe you made

    def ask_share(self, r) -> None:
        win = self.window
        group = Adw.PreferencesGroup()
        maker = Adw.EntryRow(title="Your name, as it will show", text=win.state.get("share_maker", ""))
        group.add(maker)
        d = Adw.AlertDialog(
            heading=f"Share your {r.name} recipe",
            body="It goes to the Btweakz gallery with your name on it. Someone reads it first, so it shows "
                 "up there after a while, and nobody gets it unless they choose to.",
            extra_child=group)
        d.add_response("cancel", "Cancel")
        d.add_response("share", "Share")
        d.set_response_appearance("share", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("share")
        d.set_close_response("cancel")
        ready = lambda *_: d.set_response_enabled("share", bool(maker.get_text().strip()))  # noqa: E731
        maker.connect("changed", ready)
        ready()

        def answered(_d, answer: str) -> None:
            if answer != "share":
                return
            name = maker.get_text().strip()
            win.state["share_maker"] = name
            win.save_state()

            def done(ok: bool, out: str) -> None:
                last = out.strip().splitlines()[-1] if out.strip() else ("Sent." if ok else "It didn't go")
                self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(last), timeout=0 if not ok else 8,
                                                priority=Adw.ToastPriority.HIGH))

            if not win.run_cli(["recipe", "share", r.id, "--maker", name], done):
                self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))

        d.connect("response", answered)
        d.present(self)

    # ---- changes

    def turn_on(self, app_id: str) -> None:
        self.rows[app_id].grab_focus()      # the button is about to go; losing focus with it scrolls the page to the top
        folder = spotify.locked() if app_id == "spotify" else None
        if not folder:
            self.run(app_id, "on")
            return
        # GNOME's password prompt can't say what it's for, so this does, first.
        d = Adw.AlertDialog(
            heading="Unlock Spotify's files?",
            body=f"Spotify's files are locked, so Spicetify can't change them. Unlocking makes your account the "
                 f"owner of {folder} and the Apps folder in it. Nobody else on this computer gets access.\n\n"
                 "Your password is asked for next.")
        d.add_response("cancel", "Cancel")
        d.add_response("unlock", "Unlock and turn on")
        d.set_response_appearance("unlock", Adw.ResponseAppearance.SUGGESTED)
        d.set_close_response("cancel")
        d.connect("response", lambda _d, a: a == "unlock" and self.run(app_id, "on", "--unlock"))
        d.present(self)

    def spotify_stuck(self, why: str, link: str) -> None:
        d = Adw.AlertDialog(heading="Spotify isn't wearing it yet", body=why)
        d.add_response("close", "Close")
        d.add_response("page", "Open Spicetify's page")
        d.set_response_appearance("page", Adw.ResponseAppearance.SUGGESTED)
        d.set_close_response("close")
        d.connect("response", lambda _d, a: a == "page" and Gtk.UriLauncher(uri=link).launch(self.window, None, None))
        d.present(self)

    def run(self, app_id: str, action: str, *extra: str) -> None:
        app = apps.find(app_id)

        def done(ok: bool, out: str) -> None:
            self.busy = None
            if not ok:
                last = out.strip().splitlines()[-1] if out.strip() else "it didn't work"
                if app_id == "spotify":             # what to do about it is longer than a toast shows
                    self.spotify_stuck(last, app.link)
                else:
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

        if not self.window.run_cli(["apps", action, app_id, *extra], done):
            self.toasts.add_toast(Adw.Toast(title="One thing at a time: try again in a moment."))
            return
        self.busy = app_id
        box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        box.append(Adw.Spinner(width_request=16, height_request=16))
        box.append(Gtk.Label(label="Installing…" if action == "install" else "Turning on…",
                             css_classes=["dim-label"]))
        self.set_suffix(app_id, box)
