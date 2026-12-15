"""The post-apply hook: the one place a user's own extras hang off an apply.

If `~/.config/btweakz/post-apply` exists and is executable, it runs after every real
apply (never a dry run), with:

  BTWEAKZ_THEME    the applied scheme's slug (also its first argument)
  BTWEAKZ_PALETTE  the path of palette.toml, the whole palette
  BTWEAKZ_ONLY     the adapters named with --only, comma-separated; empty for a full apply

Btweakz knows nothing about what the hook does. A failing hook is reported and never
undoes or fails the apply.
"""
from __future__ import annotations

import os
import subprocess

from .palette import PALETTE_FILE, POST_APPLY_FILE, Palette

TIMEOUT = 300


def run_post_apply(palette: Palette, only: list[str] | None = None) -> str | None:
    """Run the hook if there is one. Returns a one-line report, or None if there's no hook."""
    hook = POST_APPLY_FILE
    if not hook.exists():
        return None
    if not os.access(hook, os.X_OK):
        return f"{hook} exists but isn't executable (chmod +x it)"
    env = dict(os.environ, BTWEAKZ_THEME=palette.slug, BTWEAKZ_PALETTE=str(PALETTE_FILE),
               BTWEAKZ_ONLY=",".join(only or []))
    try:
        r = subprocess.run([str(hook), palette.slug], env=env, capture_output=True,
                           text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return f"post-apply gave up after {TIMEOUT}s"
    except OSError as e:
        return f"post-apply could not start: {e}"
    out = (r.stdout + r.stderr).strip()
    if r.returncode:
        return f"post-apply exited {r.returncode}" + (f":\n{out}" if out else "")
    return out or "post-apply ran"
