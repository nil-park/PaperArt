"""Shared preset metadata, validation, dictionary merging, and bundle discovery."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

_SAFE_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")


@dataclass(frozen=True)
class ThemeStyle:
    cut_color: str = "#111111"
    fold_color: str = "#444444"
    guide_color: str = "#888888"
    hatch_color: str = "#c8c8c8"
    text_color: str = "#222222"
    muted_text_color: str = "#666666"
    show_guides_on_art: bool = True
    bleed_mm: float | None = None


def validate_safe_name(name: str, label: str = "preset name") -> str:
    if not _SAFE_NAME_RE.match(name):
        raise ValueError(f"Invalid {label} '{name}': use only ASCII letters, digits, '_' and '-'.")
    return name


def merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge_dicts(out[k], cast(dict[str, Any], v))
        else:
            out[k] = v
    return out


def discover_preset_entries(
    builtins: Mapping[str, object],
    presets_dir: Path,
    local_presets_dir: Path,
) -> dict[str, tuple[str, Path, str | None]]:
    """Return mapping: design_id -> (kind, path, variant_name)."""
    entries: dict[str, tuple[str, Path, str | None]] = {name: ("builtin", Path(), None) for name in builtins}
    slugs: dict[str, str] = {name: name for name in builtins}

    def register(key: str, slug: str, item: tuple[str, Path, str | None]) -> None:
        if key in entries:
            raise ValueError(f"Duplicate design name '{key}' (conflict between {entries[key][1]} and {item[1]}).")
        if slug in slugs:
            raise ValueError(f"Output directory slug collision '{slug}' between '{slugs[slug]}' and '{key}'.")
        entries[key] = item
        slugs[slug] = key

    for directory in (presets_dir, local_presets_dir):
        if not directory.is_dir():
            continue
        for p in sorted(directory.glob("*.json")):
            register(p.stem, p.stem, ("preset", p, None))
        for mp in sorted(directory.glob("*/manifest.json")):
            bundle_id = mp.parent.name
            manifest = json.loads(mp.read_text(encoding="utf-8"))
            variants_raw: Any = manifest.get("variants", {})
            if isinstance(variants_raw, dict):
                variants = cast(dict[str, Any], variants_raw)
                for vname in sorted(variants):
                    register(f"{bundle_id}/{vname}", f"{bundle_id}_{vname}", ("bundle", mp, vname))
    return entries
