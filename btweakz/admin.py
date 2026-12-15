"""Admin rights, asked for once per job.

The login screen (gdm) and the folder colours (papirus) write into system folders. Each one
gathers its commands into ONE shell script and hands it here, so a person sees at most one
password prompt per part, and from the window that prompt is GNOME's own (pkexec), not a
terminal they don't have.

Order: already root → `sudo -n` (a box with passwordless sudo never sees a prompt) → pkexec
when there's a desktop session (GNOME shows its password dialog) → plain sudo when there's a
terminal to type into → otherwise a clear error. `BTWEAKZ_ADMIN=pkexec|sudo` forces a route
(to see the prompt on a box with passwordless sudo).
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys


class AdminError(RuntimeError):
    pass


def q(x) -> str:
    """Quote one word for the script."""
    return shlex.quote(str(x))


def _sudo_free() -> bool:
    if not shutil.which("sudo"):
        return False
    try:
        return subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def route() -> str:
    """How admin rights would be got right now: root, sudo-free, pkexec, sudo, or none."""
    forced = os.environ.get("BTWEAKZ_ADMIN")   # for testing a route, e.g. pkexec on a sudo-free box
    if forced in ("pkexec", "sudo"):
        return forced
    if os.geteuid() == 0:
        return "root"
    if _sudo_free():
        return "sudo-free"
    desktop = os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")
    if desktop and shutil.which("pkexec"):
        return "pkexec"
    if sys.stdin.isatty() and shutil.which("sudo"):
        return "sudo"
    return "none"


def run(script: str, why: str, timeout: int = 300) -> str:
    """Run `script` (sh, `set -e` added) as root. Returns its output; raises AdminError."""
    script = "set -e\n" + script
    how = route()
    if how == "root":
        cmd = ["sh", "-c", script]
    elif how == "sudo-free":
        cmd = ["sudo", "-n", "sh", "-c", script]
    elif how == "pkexec":
        cmd = ["pkexec", "sh", "-c", script]
    elif how == "sudo":
        cmd = ["sudo", "sh", "-c", script]
    else:
        raise AdminError(f"{why} needs admin rights, and there's no way to ask for them here "
                         "(no desktop for a password prompt, no terminal). Apply from the "
                         "Btweakz window or a terminal.")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           stdin=None if how == "sudo" else subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise AdminError(f"{why}: the admin step took over {timeout}s (a password prompt left open?)")
    if how == "pkexec" and r.returncode in (126, 127):
        raise AdminError(f"{why}: the password prompt was cancelled or refused, so nothing changed.")
    if r.returncode != 0:
        said = (r.stderr or r.stdout).strip().splitlines()[-3:]
        raise AdminError(f"{why} failed (exit {r.returncode}): " + " / ".join(said))
    return r.stdout
