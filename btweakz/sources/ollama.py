"""Generate a base16 palette from a natural-language prompt via local Ollama.

Talks to the Ollama HTTP API (localhost:11434 by default), asks for a JSON
response containing the 16 base16 slots + a short name and description, and
runs the result through the same contrast guard the wallpaper extractor uses
so generated palettes are guaranteed readable.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

from ..palette import BASE16_KEYS, Palette
from .wallpaper import _enforce_contrast  # reuse contrast guard

DEFAULT_HOST = "http://localhost:11434"
DEFAULT_MODEL = "qwen3.5:latest-32k"

SYSTEM_PROMPT = """\
You are a careful, tasteful colour designer who builds base16 palettes for terminal themes.

A base16 palette has exactly 16 hex colours, named base00..base0F:

  base00  background (darkest, the main bg)
  base01  bg+   (slightly lifted bg — for status bars, gutters)
  base02  bg++  (selection background, line highlights)
  base03  dim   (comments, disabled text)
  base04  fg-   (slightly dim foreground)
  base05  fg    (main foreground / readable text)
  base06  fg+   (brighter foreground)
  base07  alt   (lightest accent — often near-white)
  base08  red
  base09  orange
  base0A  yellow
  base0B  green
  base0C  cyan
  base0D  blue
  base0E  purple
  base0F  brown / secondary red

Important rules:
- All 16 fields are required.
- All values must be lowercase 7-character hex strings: "#rrggbb".
- base00..base07 must form a coherent dark→light ramp.
- base08..base0F must be 8 visually distinct accent colours fitting the mood.
- Default to a DARK palette unless the user explicitly asks for a light theme.
- Aim for readable contrast: base05 should be clearly lighter than base00.

Respond with strict JSON only, matching exactly this schema (no prose, no markdown fences):

{
  "name": "Short Display Name",
  "description": "One-sentence description of the mood",
  "colors": {
    "base00": "#rrggbb",
    "base01": "#rrggbb",
    "base02": "#rrggbb",
    "base03": "#rrggbb",
    "base04": "#rrggbb",
    "base05": "#rrggbb",
    "base06": "#rrggbb",
    "base07": "#rrggbb",
    "base08": "#rrggbb",
    "base09": "#rrggbb",
    "base0A": "#rrggbb",
    "base0B": "#rrggbb",
    "base0C": "#rrggbb",
    "base0D": "#rrggbb",
    "base0E": "#rrggbb",
    "base0F": "#rrggbb"
  }
}
"""


class OllamaError(RuntimeError):
    pass


def _slug_from_name(name: str) -> str:
    out = []
    prev_sep = False
    for ch in name.lower():
        if ch.isalnum():
            out.append(ch)
            prev_sep = False
        elif not prev_sep:
            out.append("-")
            prev_sep = True
    return "".join(out).strip("-") or "ollama-palette"


def _normalize_hex(h: str) -> str:
    h = h.strip().lower()
    if not h.startswith("#"):
        h = "#" + h
    if len(h) != 7:
        raise OllamaError(f"invalid hex: {h!r}")
    int(h[1:], 16)  # raises ValueError on garbage
    return h


def _canon_slot(k: str) -> str:
    s = k.strip()
    if len(s) == 6 and s[:4].lower() == "base":
        return "base" + s[4:].upper()
    return s


def _call_ollama(host: str, model: str, prompt: str, timeout: int = 60) -> str:
    url = host.rstrip("/") + "/api/generate"
    payload = {
        "model": model,
        "system": SYSTEM_PROMPT,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        # Disable thinking-mode reasoning for models that support it (Qwen3.5
        # etc.) so the JSON lands in `response`. Harmless on non-thinking models.
        "think": False,
        "options": {"temperature": 0.7},
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.URLError as e:
        raise OllamaError(f"could not reach Ollama at {url}: {e}") from e
    body_json = json.loads(body)
    # Prefer `response`; fall back to `thinking` for reasoning models that
    # didn't honor `think: false`.
    text = body_json.get("response", "") or body_json.get("thinking", "")
    if not text:
        raise OllamaError(f"empty response from model (done_reason={body_json.get('done_reason')!r})")
    return text


def _parse_response(raw: str) -> tuple[str, str, dict[str, str]]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise OllamaError(f"model did not return valid JSON: {e}\n{raw[:200]}") from e
    if not isinstance(data, dict):
        raise OllamaError(f"model returned non-object JSON: {type(data).__name__}")

    name = str(data.get("name") or "").strip() or "Ollama Palette"
    description = str(data.get("description") or "").strip()

    raw_colors = data.get("colors") or {}
    if not isinstance(raw_colors, dict):
        raise OllamaError("'colors' must be an object")
    colors: dict[str, str] = {}
    for k, v in raw_colors.items():
        slot = _canon_slot(str(k))
        if not isinstance(v, str):
            continue
        try:
            colors[slot] = _normalize_hex(v)
        except OllamaError:
            continue
    missing = [k for k in BASE16_KEYS if k not in colors]
    if missing:
        raise OllamaError(f"missing slots: {', '.join(missing)}")
    # Drop any extra keys the model invented.
    colors = {k: colors[k] for k in BASE16_KEYS}
    return name, description, colors


def generate_palette(
    prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    host: str = DEFAULT_HOST,
    name: str | None = None,
    slug: str | None = None,
    timeout: int = 60,
    enforce_contrast: bool = True,
) -> Palette:
    raw = _call_ollama(host, model, prompt, timeout=timeout)
    model_name, description, colors = _parse_response(raw)
    if enforce_contrast:
        colors = _enforce_contrast(colors)
    final_name = name or model_name
    final_slug = slug or _slug_from_name(final_name)
    final_desc = description or f"Generated from prompt: {prompt[:80]}"
    return Palette(
        name=final_name,
        slug=final_slug,
        description=final_desc,
        colors=colors,
    )


def save_palette(palette: Palette, themes_dir: Path) -> Path:
    themes_dir.mkdir(parents=True, exist_ok=True)
    from .. import library
    library.free_slug(palette, themes_dir)   # never over an existing theme
    out = themes_dir / f"{palette.slug}.toml"
    palette.to_toml(out)
    return out
