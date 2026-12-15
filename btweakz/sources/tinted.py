"""Import base16 schemes from the tinted-theming/schemes community library.

The library lives at https://github.com/tinted-theming/schemes and ships
hundreds of schemes as YAML files under base16/. We download a tarball once,
cache it, and convert each scheme into our base16 TOML format.
"""

from __future__ import annotations

import tarfile
import time
import urllib.request
from io import BytesIO
from pathlib import Path

import yaml

REPO_TARBALL = "https://github.com/tinted-theming/schemes/archive/refs/heads/spec-0.11.tar.gz"
CACHE_DIR = Path.home() / ".cache" / "btweakz" / "tinted"
TARBALL_PATH = CACHE_DIR / "schemes.tar.gz"
CACHE_TTL_SECONDS = 7 * 24 * 3600  # 7 days


def _cache_fresh() -> bool:
    if not TARBALL_PATH.exists():
        return False
    age = time.time() - TARBALL_PATH.stat().st_mtime
    return age < CACHE_TTL_SECONDS


def _download_tarball() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(REPO_TARBALL, timeout=30) as resp:
        data = resp.read()
    TARBALL_PATH.write_bytes(data)


def ensure_cache(refresh: bool = False) -> None:
    if refresh or not _cache_fresh():
        _download_tarball()


def _yaml_members(tar: tarfile.TarFile):
    for m in tar.getmembers():
        if not m.isfile():
            continue
        # Expect paths like "schemes-<branch>/base16/<slug>.yaml"
        parts = m.name.split("/")
        if len(parts) >= 3 and parts[1] == "base16" and parts[-1].endswith(".yaml"):
            yield m


def list_available() -> list[dict]:
    """Return one dict per available scheme: {slug, name, author, variant}."""
    ensure_cache()
    out = []
    with tarfile.open(TARBALL_PATH, "r:gz") as tar:
        for member in _yaml_members(tar):
            slug = Path(member.name).stem
            try:
                f = tar.extractfile(member)
                if f is None:
                    continue
                data = yaml.safe_load(f.read())
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            out.append({
                "slug": slug,
                "name": data.get("name", slug),
                "author": data.get("author", ""),
                "variant": data.get("variant", ""),
            })
    out.sort(key=lambda d: d["slug"])
    return out


def _parse_scheme(raw: dict, slug: str) -> dict:
    """Return a dict ready to write as our TOML, or raise ValueError."""
    palette = raw.get("palette") or {}
    if not isinstance(palette, dict):
        raise ValueError(f"{slug}: 'palette' missing or malformed")
    colors = {}
    for k in ("base00", "base01", "base02", "base03",
              "base04", "base05", "base06", "base07",
              "base08", "base09", "base0A", "base0B",
              "base0C", "base0D", "base0E", "base0F"):
        v = palette.get(k)
        if not isinstance(v, str):
            raise ValueError(f"{slug}: missing {k}")
        h = v.strip().lower().lstrip("#")
        if len(h) != 6:
            raise ValueError(f"{slug}: {k} is not a valid hex: {v!r}")
        int(h, 16)
        colors[k] = f"#{h}"
    description = raw.get("description") or ""
    if not description:
        author = raw.get("author", "")
        variant = raw.get("variant", "")
        bits = []
        if variant:
            bits.append(variant)
        if author:
            bits.append(f"by {author}")
        description = " ".join(bits)
    return {
        "name": raw.get("name", slug),
        "description": description,
        "colors": colors,
    }


def _toml_for(scheme: dict) -> str:
    name = scheme["name"].replace('"', '\\"')
    description = scheme["description"].replace('"', '\\"')
    lines = [
        "[meta]",
        f'name = "{name}"',
        f'description = "{description}"',
        "",
        "[colors]",
    ]
    for k, v in scheme["colors"].items():
        lines.append(f'{k} = "{v}"')
    return "\n".join(lines) + "\n"


def import_schemes(
    slugs: list[str] | None,
    themes_dir: Path,
    refresh: bool = False,
    force: bool = False,
) -> tuple[list[str], list[tuple[str, str]]]:
    """Import the named slugs (or all if None) into themes_dir.

    Returns (written_slugs, skipped_with_reason).
    """
    ensure_cache(refresh=refresh)
    themes_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    skipped: list[tuple[str, str]] = []
    wanted = set(slugs) if slugs is not None else None

    with tarfile.open(TARBALL_PATH, "r:gz") as tar:
        for member in _yaml_members(tar):
            slug = Path(member.name).stem
            if wanted is not None and slug not in wanted:
                continue
            out_path = themes_dir / f"{slug}.toml"
            if out_path.exists() and not force:
                skipped.append((slug, "already exists (use --force to overwrite)"))
                continue
            try:
                f = tar.extractfile(member)
                if f is None:
                    skipped.append((slug, "unreadable in archive"))
                    continue
                raw = yaml.safe_load(f.read())
                scheme = _parse_scheme(raw, slug)
            except Exception as e:
                skipped.append((slug, str(e)))
                continue
            out_path.write_text(_toml_for(scheme))
            written.append(slug)

    if wanted is not None:
        found = set(written) | {s for s, _ in skipped}
        for slug in wanted - found:
            skipped.append((slug, "not found in tinted-theming/schemes"))

    return written, skipped
