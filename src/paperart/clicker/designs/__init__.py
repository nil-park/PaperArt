"""Registry for built-in skins, standalone JSON presets, and manifest+icon bundles."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any, cast

from .base import DesignSkin
from .poc_blank import PocBlankSkin
from .preset import load_bundle_variant, load_preset_json

_BUILTINS: dict[str, type[DesignSkin]] = {
    PocBlankSkin.name: PocBlankSkin,
}

REPO_ROOT = Path(__file__).resolve().parents[4]
PRESETS_DIR = REPO_ROOT / "presets" / "clicker"
LOCAL_PRESETS_DIR = REPO_ROOT / "presets" / "local" / "clicker"


def _discover_entries() -> dict[str, tuple[str, Path, str | None]]:
    """Return mapping: design_id -> (kind, path, variant_name)."""
    entries: dict[str, tuple[str, Path, str | None]] = {name: ("builtin", Path(), None) for name in _BUILTINS}
    slugs: dict[str, str] = {name: name for name in _BUILTINS}

    def register(key: str, slug: str, item: tuple[str, Path, str | None]) -> None:
        if key in entries:
            raise ValueError(f"Duplicate design name '{key}' (conflict between {entries[key][1]} and {item[1]}).")
        if slug in slugs:
            raise ValueError(f"Output directory slug collision '{slug}' between '{slugs[slug]}' and '{key}'.")
        entries[key] = item
        slugs[slug] = key

    for directory in (PRESETS_DIR, LOCAL_PRESETS_DIR):
        if not directory.is_dir():
            continue
        # Standalone presets: <dir>/<name>.json
        for p in sorted(directory.glob("*.json")):
            register(p.stem, p.stem, ("preset", p, None))
        # Icon bundles: <dir>/<bundle>/manifest.json -> exposed as "<bundle>/<variant>"
        for mp in sorted(directory.glob("*/manifest.json")):
            bundle_id = mp.parent.name
            manifest = json.loads(mp.read_text(encoding="utf-8"))
            variants_raw: Any = manifest.get("variants", {})
            if isinstance(variants_raw, dict):
                variants = cast(dict[str, Any], variants_raw)
                for vname in sorted(variants):
                    register(f"{bundle_id}/{vname}", f"{bundle_id}_{vname}", ("bundle", mp, vname))
    return entries


def list_designs() -> list[str]:
    return sorted(_discover_entries().keys())


def load_design(name_or_path: str) -> DesignSkin:
    """Load a built-in skin, a preset JSON, a bundle variant '<bundle>/<variant>', or an explicit file path."""
    entries = _discover_entries()
    if name_or_path in entries:
        kind, path, variant = entries[name_or_path]
        if kind == "builtin":
            return _BUILTINS[name_or_path]()
        if kind == "preset":
            return load_preset_json(path)
        if kind == "bundle" and variant is not None:
            return load_bundle_variant(path, variant)

    candidate = Path(name_or_path)
    if candidate.suffix == ".json" and candidate.exists():
        return load_preset_json(candidate)

    if candidate.suffix == ".py" and candidate.exists():
        spec = importlib.util.spec_from_file_location(f"paperart_custom_{candidate.stem}", candidate)
        if spec is None or spec.loader is None:
            raise ValueError(f"Cannot load design module: {candidate}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if hasattr(mod, "create_skin"):
            return mod.create_skin()
        if hasattr(mod, "SKIN"):
            return mod.SKIN
        raise ValueError(f"Custom design {candidate} must define create_skin() or SKIN")

    raise ValueError(
        f"Unknown design '{name_or_path}'. Available: {', '.join(sorted(entries.keys()))}. "
        "Or pass a path to a .json preset or .py skin file."
    )
