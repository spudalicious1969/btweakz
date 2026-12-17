"""GDM login screen: the palette and the theme's wallpaper on the greeter.

Brent's ask, 2026-12-08: the login screen follows EVERY theme switch, like the
rest of the box. Two routes, picked by what the box has:

- **Ubuntu** (boxxybox): Yaru's greeter bundle behind update-alternatives, below.
- **Fedora / upstream GNOME** (makkymac, 2026-12-10): further below.

How Ubuntu lets us in without patching a package file
-----------------------------------------------------
The greeter's look is one compiled bundle, and Ubuntu routes it through
update-alternatives: `/usr/share/gnome-shell/gdm-theme.gresource` points at
Yaru's bundle (priority 15). We build our own bundle from a FRESH copy of
Yaru's every apply, register it at a higher priority and select it. A
gnome-shell or Yaru update rewrites Yaru's file, never ours, and leaves the
choice alone, so update day does not undo the theme. The next apply rebuilds
from the updated Yaru, so their fixes come through too.

  Undo, one line:  sudo update-alternatives --auto gdm-theme.gresource
                   after  sudo update-alternatives --remove gdm-theme.gresource <BUNDLE>

What changes in Yaru's gdm.css
------------------------------
- `-st-accent-color` / `-st-accent-fg-color` are replaced by the palette's accent
  (the shared `pick_accent`, `[overrides.gdm] accent = "baseXX"` to pin) and
  base00. Every focus ring, default button and selection follows from that.
- An override block at the end: the wallpaper (or base00) behind everything,
  text in base05, the password box on base01/base02.
- The wallpaper is scaled to fit 2560 px and pulled 25% toward base00, so it
  sits under the theme rather than fighting the text over it.

How Fedora lets us in (no alternatives there)
---------------------------------------------
The greeter and the desktop load the SAME bundle,
/usr/share/gnome-shell/gnome-shell-theme.gresource, and `gdm` is a built-in
session mode a modes/*.json can't override. But the greeter's shell runs as
its own systemd user unit, `org.gnome.Shell@gdm.service` (the desktop's is
`@wayland`), and GLib honours G_RESOURCE_OVERLAYS: a folder whose files stand
in for the bundle's, anything missing falling through to the original. So:

  /usr/local/share/btweakz/gdm-overlay/        gnome-shell-{dark,light}.css
                                               (Fedora's, recoloured as above)
                                               + the baked wallpaper
  /etc/systemd/user/org.gnome.Shell@gdm.service.d/btweakz.conf
                                               Environment=G_RESOURCE_OVERLAYS=...

Only the greeter instance gets the drop-in; the desktop's shell never sees it.
The CSS is read out with the SYSTEM python's Gio (the venv has no gi, and
glib 2.90's `gresource` CLI prints nothing on Fedora) and checked with the
shell's own St parser before it's installed: a stylesheet the greeter can't
load would be a login screen with no theme at all, so a failed check installs
nothing and leaves the last good overlay in place.
⚠ The overlay is a snapshot of Fedora's CSS. A gnome-shell update keeps the old
copy until the next apply (any theme change, or `btweakz apply <slug> --only gdm`).

  Undo:  sudo rm -r /etc/systemd/user/org.gnome.Shell@gdm.service.d/btweakz.conf \
                    /usr/local/share/btweakz/gdm-overlay

Nothing on screen changes until GDM next starts: log out, or reboot.
"""
from __future__ import annotations

import filecmp
import hashlib
import shutil
import subprocess
from pathlib import Path

from .. import admin
from ..admin import q
from ..exporters.dash import pick_accent
from ..palette import Palette

NAME = "gdm"

LINK = Path("/usr/share/gnome-shell/gdm-theme.gresource")
ALT = "gdm-theme.gresource"
# Always rebuilt from Yaru's own file, never from our bundle.
YARU = Path("/usr/share/gnome-shell/theme/Yaru/gnome-shell-theme.gresource")
BUNDLE = Path("/usr/local/share/btweakz/gdm/btweakz-gdm.gresource")
PRIORITY = "50"  # above Yaru's 15, so even auto mode keeps ours
PREFIX = "/org/gnome/shell/theme"
STAGE = Path.home() / ".cache" / "btweakz" / "gdm-stage"

# Fedora route
SHELL_THEME = Path("/usr/share/gnome-shell/gnome-shell-theme.gresource")
SHELL_UNIT = Path("/usr/lib/systemd/user/org.gnome.Shell@.service")
OVERLAY = Path("/usr/local/share/btweakz/gdm-overlay")
DROPIN = Path("/etc/systemd/user/org.gnome.Shell@gdm.service.d/btweakz.conf")
VARIANTS = ["gnome-shell-dark.css", "gnome-shell-light.css"]
SYS_PY = "/usr/bin/python3"

BG_NAME = "btweakz-gdm-bg.jpg"
BG_MAX = 2560
BG_DIM = 0.25  # toward base00
# Blurred like GNOME's own lock screen, so the password box reads on any picture (Brent's cold
# test, 2026-12-14: on Polaroid the box sat on the camera's detail). Radius as a share of width.
BG_BLUR = 0.012


def targets(palette_name: str | None = None) -> list[Path]:
    # Root-owned and regenerated every apply; nothing of his to snapshot.
    return []


def _backend() -> tuple[str | None, str | None]:
    """("ubuntu" | "fedora", None), or (None, why it skips)."""
    if not shutil.which("systemctl"):
        return None, "no systemctl (not a normal desktop install)"
    dm = subprocess.run(["systemctl", "show", "-p", "Id", "--value", "display-manager.service"],
                        capture_output=True, text=True).stdout.strip()
    if dm != "gdm.service":
        return None, f"display manager is {dm or 'unknown'}, not GDM"
    if YARU.exists():
        if not LINK.is_symlink():
            return None, f"{LINK} isn't an alternatives link"
        if not shutil.which("glib-compile-resources"):
            return None, "glib-compile-resources missing (apt install libgio-2.0-dev-bin)"
        return "ubuntu", None
    if SHELL_THEME.exists() and SHELL_UNIT.exists():
        if not Path(SYS_PY).exists():
            return None, f"{SYS_PY} missing (needed for its Gio)"
        return "fedora", None
    return None, "neither Ubuntu's Yaru greeter nor a per-mode org.gnome.Shell@ unit"


def colours(p: Palette) -> dict[str, str]:
    o = p.overrides.get(NAME, {})
    accent = p.hex(o["accent"]) if o.get("accent") in p.colors else pick_accent(p)
    return {
        "accent": accent,
        "on_accent": p.hex("base00"),
        "bg": p.hex("base00"),
        "surface": p.hex("base01"),
        "raised": p.hex("base02"),
        "fg": p.hex("base05"),
        # Yaru's own hint is its text at 70%; base04 on base01 measured 2.6:1.
        "hint": "rgba(%d, %d, %d, 0.7)" % tuple(int(p.hex("base05")[i:i + 2], 16) for i in (1, 3, 5)),
    }


def _wallpaper(p: Palette) -> Path | None:
    return p.wallpaper_path()


def _bake_wallpaper(src: Path, bg_hex: str, out: Path) -> None:
    from PIL import Image, ImageFilter

    from ..pictures import open_picture
    with open_picture(src) as im:
        img = im.convert("RGB")
    img.thumbnail((BG_MAX, BG_MAX))
    img = img.filter(ImageFilter.GaussianBlur(max(img.size) * BG_BLUR))
    tint = Image.new("RGB", img.size, bg_hex)
    Image.blend(img, tint, BG_DIM).save(out, "JPEG", quality=90)


def _overrides(c: dict, has_bg: bool) -> str:
    ground = (f'{c["bg"]} url("{BG_NAME}")' if has_bg else c["bg"])
    return f"""

/* ── Generated by btweakz (gdm adapter) ───────────────────────────────── */
#lockDialogGroup {{
  background: {ground};
  background-size: cover;
  background-position: center; }}

.login-dialog, .unlock-dialog,
.login-dialog .caps-lock-warning-label, .login-dialog .login-dialog-message-warning,
.login-dialog .user-widget .user-widget-label, .login-dialog-not-listed-label,
.unlock-dialog-clock {{
  color: {c["fg"]}; }}

.login-dialog .login-dialog-prompt-entry, .unlock-dialog .login-dialog-prompt-entry {{
  background-color: {c["surface"]};
  color: {c["fg"]};
  selected-color: {c["on_accent"]}; }}
.login-dialog .login-dialog-prompt-entry:hover, .unlock-dialog .login-dialog-prompt-entry:hover {{
  background-color: {c["raised"]};
  color: {c["fg"]}; }}
.login-dialog .login-dialog-prompt-entry:focus, .unlock-dialog .login-dialog-prompt-entry:focus {{
  background-color: {c["surface"]};
  color: {c["fg"]}; }}
.login-dialog .login-dialog-prompt-entry StLabel.hint-text {{
  color: {c["hint"]}; }}

.login-dialog-button.a11y-button, .login-dialog-button.cancel-button,
.login-dialog-button.switch-user-button, .login-dialog-button.login-dialog-session-list-button,
.login-dialog-button.login-dialog-auth-menu-button {{
  background-color: {c["surface"]};
  color: {c["fg"]}; }}
.login-dialog-button.a11y-button:hover, .login-dialog-button.cancel-button:hover,
.login-dialog-button.switch-user-button:hover, .login-dialog-button.login-dialog-session-list-button:hover,
.login-dialog-button.login-dialog-auth-menu-button:hover {{
  background-color: {c["raised"]}; }}
"""


def _build(p: Palette, c: dict) -> Path:
    if STAGE.is_dir():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    names = subprocess.run(["gresource", "list", str(YARU)], capture_output=True,
                           text=True, check=True).stdout.split()
    files = []
    for name in names:
        rel = name.removeprefix(PREFIX + "/")
        dest = STAGE / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = subprocess.run(["gresource", "extract", str(YARU), name],
                              capture_output=True, check=True).stdout
        dest.write_bytes(data)
        files.append(rel)

    css = STAGE / "gdm.css"
    text = css.read_text()
    if "-st-accent-color" not in text:
        # Yaru stopped using the accent variable: rather than ship a half theme
        # silently, refuse and keep whatever is installed.
        raise RuntimeError("Yaru's gdm.css no longer uses -st-accent-color; adapter needs a look")
    text = (text.replace("-st-accent-fg-color", c["on_accent"])
                .replace("-st-accent-color", c["accent"]))

    wall = _wallpaper(p)
    if wall:
        try:
            _bake_wallpaper(wall, c["bg"], STAGE / BG_NAME)
            files.append(BG_NAME)
        except ImportError:
            wall = None  # the no-venv fallback has no Pillow: solid ground instead
    css.write_text(text + _overrides(c, bool(wall)))

    xml = STAGE / "btweakz-gdm.gresource.xml"
    entries = "\n".join(f"    <file>{f}</file>" for f in sorted(files))
    xml.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<gresources>\n'
                   f'  <gresource prefix="{PREFIX}">\n{entries}\n  </gresource>\n</gresources>\n')
    out = STAGE / "btweakz-gdm.gresource"
    subprocess.run(["glib-compile-resources", f"--sourcedir={STAGE}", f"--target={out}", str(xml)],
                   check=True, capture_output=True)
    return out


_EXTRACT = """
import sys, gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio
r = Gio.Resource.load(sys.argv[1])
for name in sys.argv[3:]:
    data = r.lookup_data("/org/gnome/shell/theme/" + name, 0).get_data()
    open(sys.argv[2] + "/" + name, "wb").write(data)
"""

_ST_CHECK = """
import sys, gi
gi.require_version("St", sys.argv[1])
from gi.repository import St, Gio
none = Gio.File.new_for_path("/nonexistent")
theme = St.Theme.new(none, none, none)
for path in sys.argv[2:]:
    theme.load_stylesheet(Gio.File.new_for_path(path))
"""


def _st_check(paths: list[Path]) -> str | None:
    """Parse each stylesheet with the shell's own St. None = all good, else why not."""
    st = sorted(Path("/usr/lib64/gnome-shell").glob("St-*.typelib"))
    mutter = sorted(Path("/usr/lib64").glob("mutter-*"))
    if not st or not mutter:
        return "can't find St/mutter typelibs to check the CSS with"
    ver = st[-1].stem.removeprefix("St-")
    libs = f"/usr/lib64/gnome-shell:{mutter[-1]}"
    proc = subprocess.run([SYS_PY, "-I", "-c", _ST_CHECK, ver, *map(str, paths)],
                          capture_output=True, text=True, timeout=60,
                          env={"PATH": "/usr/bin:/bin", "GI_TYPELIB_PATH": libs, "LD_LIBRARY_PATH": libs})
    if proc.returncode != 0:
        return (proc.stderr.strip().splitlines() or ["St check failed"])[-1]
    return None


def _build_overlay(p: Palette, c: dict) -> Path:
    if STAGE.is_dir():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    subprocess.run([SYS_PY, "-I", "-c", _EXTRACT, str(SHELL_THEME), str(STAGE), *VARIANTS],
                   check=True, capture_output=True, timeout=60)
    wall = _wallpaper(p)
    if wall:
        try:
            _bake_wallpaper(wall, c["bg"], STAGE / BG_NAME)
        except ImportError:
            wall = None
    for name in VARIANTS:
        css = STAGE / name
        text = css.read_text()
        if "-st-accent-color" not in text:
            raise RuntimeError(f"{name} no longer uses -st-accent-color; adapter needs a look")
        text = (text.replace("-st-accent-fg-color", c["on_accent"])
                    .replace("-st-accent-color", c["accent"]))
        css.write_text(text + _overrides(c, bool(wall)))
    bad = _st_check([STAGE / n for n in VARIANTS])
    if bad:
        raise RuntimeError(f"generated CSS failed the St check, nothing installed: {bad}")
    return STAGE


def _same_dir(a: Path, b: Path) -> bool:
    if not b.is_dir():
        return False
    names = sorted(x.name for x in a.iterdir())
    if names != sorted(x.name for x in b.iterdir()):
        return False
    return all(filecmp.cmp(a / n, b / n, shallow=False) for n in names)


def _dropin_text() -> str:
    return ("# btweakz gdm adapter: the GREETER's shell only (the desktop is @wayland).\n"
            "[Service]\n"
            f"Environment=G_RESOURCE_OVERLAYS={PREFIX}={OVERLAY}\n")


def _apply_fedora(palette: Palette, c: dict) -> dict:
    stage = _build_overlay(palette, c)
    same = _same_dir(stage, OVERLAY)
    want = _dropin_text()
    dropin_same = DROPIN.exists() and DROPIN.read_text() == want
    script = ""
    if not same:
        new = OVERLAY.with_name(OVERLAY.name + ".new")
        script += (f"mkdir -p {q(OVERLAY.parent)}\nrm -rf {q(new)}\ncp -r {q(stage)} {q(new)}\n"
                   f"chmod -R u=rwX,go=rX {q(new)}\nrm -rf {q(OVERLAY)}\nmv {q(new)} {q(OVERLAY)}\n")
    if not dropin_same:
        staged = STAGE.parent / "gdm-dropin.conf"
        staged.write_text(want)
        script += f"install -D -m 644 {q(staged)} {q(DROPIN)}\n"
    if script:
        admin.run(script, "Theming the login screen")
    wall = (OVERLAY / BG_NAME).exists()
    return {
        "name": NAME,
        "config_set": f"login screen -> {OVERLAY} (overlay for org.gnome.Shell@gdm)"
                      + (" unchanged" if same and dropin_same else ""),
        "note": f"accent {c['accent']}, " + ("wallpaper" if wall else f"solid {c['bg']}")
                + "; CSS passed the St check; shows at the next login screen (log out or reboot)",
    }


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def apply(palette: Palette, dry_run: bool = False) -> dict:
    backend, reason = _backend()
    if reason:
        return {"name": NAME, "skipped": reason}
    c = colours(palette)
    wall = _wallpaper(palette)
    if dry_run:
        where = f"{ALT} -> {BUNDLE}" if backend == "ubuntu" else f"overlay {OVERLAY} + {DROPIN.name}"
        return {
            "name": NAME,
            "would_set": f"{where} (accent {c['accent']}, "
                         f"{'wallpaper ' + wall.name if wall else 'solid ' + c['bg']})",
        }
    if backend == "fedora":
        return _apply_fedora(palette, c)

    built = _build(palette, c)
    same = BUNDLE.exists() and filecmp.cmp(built, BUNDLE, shallow=False)
    current = LINK.resolve()
    script = ""
    if not same:
        script += f"install -D -m 644 {q(built)} {q(BUNDLE)}\n"
    if current != BUNDLE:
        script += (f"update-alternatives --quiet --install {q(LINK)} {q(ALT)} {q(BUNDLE)} {q(PRIORITY)}\n"
                   f"update-alternatives --quiet --set {q(ALT)} {q(BUNDLE)}\n")
    if script:
        admin.run(script, "Theming the login screen")

    return {
        "name": NAME,
        "config_set": f"login screen -> {BUNDLE.name} ({_sha(BUNDLE)})"
                      + (" unchanged" if same and current == BUNDLE else ""),
        "note": f"accent {c['accent']}, "
                + (f"wallpaper {wall.name}" if wall else f"solid {c['bg']}")
                + "; shows at the next login screen (log out or reboot)",
    }
