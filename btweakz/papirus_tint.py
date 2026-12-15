"""papirus_tint: library for tinting Papirus folder icons to any hex.

Folded into Btweakz 2026-12-14 from the papirus-tint repo (stdlib only), so the papirus
adapter works from a .deb/.rpm with nothing extra to install.

Extracted from gen.py (2026-07-22) so external drivers — btweakz's papirus
adapter — can bake variants for any palette. gen.py remains the CLI for the
hand-curated Everforest set and is now a thin caller of this module.

Two flavors per accent:
  <name>       MONO  — whole folder tinted the accent (Papirus-style).
                       template = Papirus 'green' family, 3 shades derived.
  <name>-yaru  YARU  — neutral folder body + accent-colored tab pop
                       (Ubuntu-style). template = 'yaru' family.

papirus-folders auto-discovers each variant (it scans for
folder-<name>-documents.svg), so installing the staged files is the whole
registration:  sudo cp -r <stage>/* /usr/share/icons/Papirus/

Key facts (measured, don't re-derive):
- Papirus folder icons are flat-fill SVGs; every color family is identical
  geometry differing only in fills.
- Papirus / Papirus-Dark / Papirus-Light share their places/ dirs via
  symlink, so one write into /usr/share/icons/Papirus covers all three.
- Re-run after any papirus-icon-theme package upgrade.
"""
import colorsys
import os
import re

SRC = "/usr/share/icons/Papirus"

# Template hexes to replace (measured from the shipped Papirus SVGs).
MONO_TPL = {"front": "#87b158", "back": "#60924b", "deep": "#2f3e1f"}
YARU_TPL = {"front": "#676767", "back": "#973552", "tab": "#ff7446"}


def hex2hls(h):
    r, g, b = (int(h[i:i+2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)


def hls2hex(h, l, s):
    l = max(0.0, min(1.0, l))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return "#%02x%02x%02x" % (round(r*255), round(g*255), round(b*255))


# Lightness deltas of the mono template (front -> back -> deep shadow).
def _L(h):
    return hex2hls(h)[1]

DL_BACK = _L(MONO_TPL["front"]) - _L(MONO_TPL["back"])   # ~0.086
DL_DEEP = _L(MONO_TPL["front"]) - _L(MONO_TPL["deep"])   # ~0.337


def mono_shades(accent):
    """front stays the true accent; back & deep darken by the template's deltas."""
    h, l, s = hex2hls(accent)
    return {
        MONO_TPL["front"]: accent,
        MONO_TPL["back"]:  hls2hex(h, l - DL_BACK, s),
        MONO_TPL["deep"]:  hls2hex(h, l - DL_DEEP, s),
    }


def yaru_shades(accent, body_front, body_back):
    """Neutral body pair + accent tab. Everforest's hand-picked body was
    #4f585e / #3d484d (muted green-grey)."""
    return {
        YARU_TPL["front"]: body_front,
        YARU_TPL["back"]:  body_back,
        YARU_TPL["tab"]:   accent,
    }


def rename_token(name, tpl, new):
    """folder-green-github.svg -> folder-<new>-github.svg (only the color token)."""
    return re.sub(rf"^((?:folder|user)-){re.escape(tpl)}(?=[-.]|$)",
                  lambda m: m.group(1) + new, name)


def sub_hex(text, mapping):
    for old, new in mapping.items():
        text = re.sub(re.escape(old), new, text, flags=re.IGNORECASE)
    return text


def real_size_dirs(src=SRC):
    """Yield real (non-symlink) '<size>/places' dirs under src."""
    for entry in sorted(os.listdir(src)):
        p = os.path.join(src, entry, "places")
        if os.path.isdir(p) and not os.path.islink(os.path.join(src, entry)) \
                and not os.path.islink(p):
            yield entry, p


def make_variant(tpl_color, new_name, hexmap, stage, src=SRC):
    """Bake one variant (all sizes) into <stage>/<size>/places/.
    Returns (n_files, n_links)."""
    n_files = n_links = 0
    for size, places in real_size_dirs(src):
        out = os.path.join(stage, size, "places")
        os.makedirs(out, exist_ok=True)
        for fn in os.listdir(places):
            if not re.match(rf"^(folder|user)-{re.escape(tpl_color)}(?=[-.])", fn):
                continue
            src_f = os.path.join(places, fn)
            dst = os.path.join(out, rename_token(fn, tpl_color, new_name))
            if os.path.islink(src_f):
                tgt = rename_token(os.readlink(src_f), tpl_color, new_name)
                if os.path.lexists(dst):
                    os.remove(dst)
                os.symlink(tgt, dst)
                n_links += 1
            else:
                with open(src_f, "r") as f:
                    data = f.read()
                with open(dst, "w") as f:
                    f.write(sub_hex(data, hexmap))
                n_files += 1
    return n_files, n_links


def bake_pair(name, accent, body_front, body_back, stage, src=SRC):
    """Bake both flavors for one accent: <name> (mono) + <name>-yaru.
    Returns {"mono": (files, links), "yaru": (files, links)}."""
    return {
        "mono": make_variant("green", name, mono_shades(accent), stage, src),
        "yaru": make_variant("yaru", f"{name}-yaru",
                             yaru_shades(accent, body_front, body_back),
                             stage, src),
    }


def variant_installed(name, src=SRC):
    """True if papirus-folders would discover <name> (any real size dir)."""
    for _size, places in real_size_dirs(src):
        return os.path.exists(os.path.join(places, f"folder-{name}-documents.svg"))
    return False
