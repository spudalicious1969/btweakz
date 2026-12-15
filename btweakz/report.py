"""`btweakz report`: what's wrong, as text to paste to whoever helps you.

Problems first, then everything a helper would otherwise have to ask for: the version, the
system, the pieces Btweakz leans on, the themes, what each part of the chain would do right
now, and how the last apply went (every real apply records itself here, failures included).
The home folder prints as `~`. Nothing is sent anywhere; it only prints.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

from . import adapters, library
from .palette import ACTIVE_FILE, PALETTE_FILE, POST_APPLY_FILE, Palette

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "btweakz"
LAST_APPLY = STATE_DIR / "last-apply.json"
HOME = str(Path.home())


ISSUES = "https://github.com/spudalicious1969/btweakz/issues/new"
URL_ROOM = 7000          # GitHub drops a prefilled body much past ~8 KB of address


def issue_link(report: str) -> tuple[str, bool]:
    """A link to a new GitHub issue with the report filled in, for the person to look over and
    send themselves (nothing is sent from here). Returns (link, whole): when the report is too
    long for an address, the body asks them to paste it from the clipboard instead."""
    from urllib.parse import quote
    first = next((l.strip(" -") for l in report.splitlines()[3:12]
                  if l.startswith("  ") and l.strip()), "")
    title = ("Problem: " + first[:80]) if "== Problems (" in report and first else "Btweakz report"
    intro = "What I was doing, and what happened:\n\n\n\nThe report from Btweakz's ? button:\n\n"
    whole = f"{ISSUES}?title={quote(title)}&body={quote(intro + '```\n' + report.rstrip() + '\n```')}"
    if len(whole) <= URL_ROOM:
        return whole, True
    body = intro + "(It was too long to fill in by itself: it's on your clipboard. Paste it here with Ctrl+V.)"
    return f"{ISSUES}?title={quote(title)}&body={quote(body)}", False


# ---- the apply log -------------------------------------------------------------------------

def failure(name: str, e: BaseException) -> dict:
    """One adapter's crash, as the apply log keeps it."""
    detail = f"{type(e).__name__}: {e}"
    said = getattr(e, "stderr", None) or getattr(e, "output", None)
    if isinstance(said, bytes):
        said = said.decode(errors="replace")
    if said and str(said).strip():
        # What the program said is the useful line; the command that failed comes second.
        lines = str(said).strip().splitlines()
        detail = lines[-1][:300] + "\n  " + "\n  ".join(lines[-8:-1] + [f"from {detail}"])
    return {"name": name, "status": "failed", "detail": detail, "traceback": traceback.format_exc()}


def record_apply(palette: Palette, results: list[dict], hook: str | None, only) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        LAST_APPLY.write_text(json.dumps({
            "when": time.strftime("%Y-%m-%d %H:%M:%S"), "theme": palette.slug, "only": only,
            "results": results, "post_apply": hook}, indent=1))
    except OSError:
        pass  # a log that can't be written must never fail the apply it describes


# ---- small probes --------------------------------------------------------------------------

def _run(cmd: list[str], timeout: float = 5) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        # Success: only what it printed (GTK probes chatter about drivers on stderr).
        return r.returncode, (r.stdout if r.returncode == 0 else r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e)


def _home(s: str) -> str:
    return s.replace(HOME, "~")


def _version() -> str:
    from . import __version__
    v = __version__
    if (ROOT / ".git").exists():
        code, out = _run(["git", "-C", str(ROOT), "describe", "--always", "--dirty"])
        if code == 0:
            v += f" (git {out})"
    return v


def _os_name() -> str:
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip('"')
    except OSError:
        pass
    return platform.platform()


SYSTEM_PYTHON = shutil.which("python3", path="/usr/bin:/bin") or "python3"
GUI_PROBE = ("import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1');"
             "from gi.repository import Gtk, Adw;"
             "print(f'GTK {Gtk.get_major_version()}.{Gtk.get_minor_version()}, "
             "libadwaita {Adw.get_major_version()}.{Adw.get_minor_version()}')")
PIL_PROBE = "import PIL; print('Pillow', PIL.__version__)"


def pieces() -> list[tuple[str, bool, str, str]]:
    """(what, ok, found, what it's for). Missing pieces are problems only if marked needed."""
    out = []
    code, said = _run([SYSTEM_PYTHON, "-c", GUI_PROBE])
    out.append(("GTK 4 + libadwaita", code == 0, said if code == 0 else "missing", "the window (btweakz gui)"))
    code, said = _run([SYSTEM_PYTHON, "-c", PIL_PROBE])
    out.append(("Pillow", code == 0, said if code == 0 else "missing", "matching pictures, wallpapers, the dot picker"))
    for tool, why in (("playerctl", "now playing in tmux"),
                      ("magick", "AVIF pictures (optional)"),
                      ("gsettings", "GNOME settings: accent, wallpaper")):
        path = shutil.which(tool)
        out.append((tool, path is not None, _home(path) if path else "missing", why))
    from . import admin
    how = admin.route()
    said = {"root": "running as root", "sudo-free": "sudo, no password",
            "pkexec": "GNOME's password prompt", "sudo": "sudo in this terminal",
            "none": "no way to ask"}[how]
    out.append(("admin rights", how != "none", said,
                "the login screen and folder colours (they write system folders)"))
    return out


# ---- the report ----------------------------------------------------------------------------

def _dry(mod, p: Palette) -> tuple[str, str]:
    try:
        r = mod.apply(p, dry_run=True)
    except Exception as e:
        return "problem", f"{type(e).__name__}: {e}"
    note = str(r.get("note", ""))
    if r.get("skipped") or note.startswith("skipped"):
        return "skipped", str(r.get("skipped") or note.removeprefix("skipped").lstrip(" —-"))
    return "ready", ""


def build() -> str:
    problems: list[str] = []
    body: list[str] = []
    add = body.append

    add("== This computer")
    add(f"  Btweakz      {_version()}  ({'git checkout' if (ROOT / '.git').exists() else 'installed'} at {_home(str(ROOT))})")
    add(f"  System       {_os_name()}, {platform.machine()}")
    desktop = os.environ.get("XDG_CURRENT_DESKTOP") or "unknown (not run from the desktop)"
    session = os.environ.get("XDG_SESSION_TYPE") or "?"
    code, shell = _run(["gnome-shell", "--version"])
    add(f"  Desktop      {desktop} on {session}" + (f", {shell}" if code == 0 else ""))
    add(f"  Python       {platform.python_version()} ({_home(sys.executable)})")
    if os.environ.get("XDG_CURRENT_DESKTOP") and "GNOME" not in desktop.upper():
        problems.append(f"The desktop is {desktop}, not GNOME: much of Btweakz only works on GNOME.")

    add("")
    add("== Pieces Btweakz uses")
    for what, ok, found, why in pieces():
        add(f"  {'ok' if ok else '--':<3} {what:<26} {found:<28} {why}")
        if not ok and what in ("GTK 4 + libadwaita", "Pillow"):
            problems.append(f"{what} is missing, needed for {why}.")
        if not ok and what == "admin rights":
            problems.append("There's no way to ask for admin rights here (no desktop, no terminal, "
                            "no pkexec), so the login screen and folder colours will fail.")

    add("")
    add("== Themes")
    files = library.files()
    own = [f for f in files if f.parent == library.USER_DIR]
    shadowed = [f.stem for f in own if (library.SHIPPED_DIR / f.name).exists()]
    add(f"  {len(files) - len(own)} that came with Btweakz, {len(own)} of your own"
        f" ({_home(str(library.USER_DIR))})")
    if own:
        add("  yours: " + ", ".join(f.stem + (" (your copy of a shipped one)" if f.stem in shadowed else "")
                                    for f in own))
    broken = []
    for f in files:
        try:
            Palette.from_toml(f)
        except Exception as e:
            broken.append(f"{f.name}: {e}")
    for b in broken:
        add(f"  unreadable: {_home(b)}")
        problems.append(f"A theme file can't be read: {_home(b)}")

    add("")
    add("== The theme in use")
    active = ACTIVE_FILE.read_text().strip() if ACTIVE_FILE.exists() else None
    p = None
    if not active:
        add("  none yet (nothing has been applied on this computer)")
    else:
        path = library.find(active)
        try:
            p = Palette.from_toml(path) if path else None
        except Exception:
            p = None
        add(f"  {active}" + ("" if p else "  (its theme file is gone or unreadable)"))
        if not p:
            problems.append(f"The theme in use ({active}) can't be found or read.")
        if p:
            from .adapters import papirus
            if (flavour := papirus.unseen(p)):
                problems.append(f"The folders are coloured in Papirus, but the icon theme is "
                                f"{papirus._active_icon_theme()}, so they don't show. Fix: the app's "
                                f"Use Papirus button, or `gsettings set org.gnome.desktop.interface "
                                f"icon-theme {flavour}`.")
        if p and p.wallpaper:
            pic = p.wallpaper_path()
            add(f"  wallpaper: {_home(str(pic)) if pic else 'missing (' + _home(p.wallpaper) + ')'}")
    add(f"  palette.toml: {'there' if PALETTE_FILE.exists() else 'not written yet'}")
    if POST_APPLY_FILE.exists():
        add(f"  post-apply hook: {_home(str(POST_APPLY_FILE))}"
            + ("" if os.access(POST_APPLY_FILE, os.X_OK) else " (NOT executable)"))

    if p:
        add("")
        add(f"== What applying {p.slug} would do now")
        for name in adapters.available():
            status, detail = _dry(adapters.get(name), p)
            add(f"  {status:<8} {name:<17} {_home(detail)}".rstrip())
            if status == "problem":
                problems.append(f"{name} can't even get ready: {_home(detail)}")

    add("")
    add("== The last apply")
    try:
        last = json.loads(LAST_APPLY.read_text())
    except (OSError, ValueError):
        last = None
    if not last:
        add("  no record (none since this version)")
    else:
        only = f", only {', '.join(last['only'])}" if last.get("only") else ""
        add(f"  {last['theme']} at {last['when']}{only}")
        for r in last["results"]:
            add(f"  {r['status']:<8} {r['name']:<17} {_home(r.get('detail') or '').splitlines()[0] if r.get('detail') else ''}".rstrip())
        if last.get("post_apply"):
            add(f"  post-apply: {_home(last['post_apply'])}")
        failed = [r for r in last["results"] if r["status"] == "failed"]
        for r in failed:
            problems.append(f"The last apply failed at {r['name']}: {_home(r['detail'].splitlines()[0])}")
        for r in failed:
            add("")
            add(f"-- {r['name']} failed:")
            add("  " + _home(r["detail"]).replace("\n", "\n  "))
            tb = _home(r.get("traceback", "")).strip().splitlines()[-12:]
            add("  " + "\n  ".join(tb))

    head = ["Btweakz report: paste all of this to whoever helps you with Btweakz.",
            f"Made {time.strftime('%Y-%m-%d %H:%M')}.", ""]
    if problems:
        head.append(f"== Problems ({len(problems)})")
        head += [f"  * {x}" for x in problems]
    else:
        head.append("== Problems: none found")
    return "\n".join(head + [""] + body) + "\n"
