"""Registry for built-in skins, standalone JSON presets, and manifest+icon bundles."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from ...presets import discover_preset_entries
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
    return discover_preset_entries(_BUILTINS, PRESETS_DIR, LOCAL_PRESETS_DIR)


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
