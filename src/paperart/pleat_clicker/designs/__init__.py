"""Registry for built-in pleat clicker skins, JSON presets, and local bundles."""

from __future__ import annotations

from pathlib import Path

from ...presets import discover_preset_entries
from .base import PleatClickerSkin
from .poc_blank import PocBlankPleatSkin
from .preset import load_bundle_variant, load_preset_json

_BUILTINS: dict[str, type[PleatClickerSkin]] = {
    PocBlankPleatSkin.name: PocBlankPleatSkin,
}

REPO_ROOT = Path(__file__).resolve().parents[4]
PRESETS_DIR = REPO_ROOT / "presets" / "pleat_clicker"
LOCAL_PRESETS_DIR = REPO_ROOT / "presets" / "local" / "pleat_clicker"


def _discover_entries() -> dict[str, tuple[str, Path, str | None]]:
    return discover_preset_entries(_BUILTINS, PRESETS_DIR, LOCAL_PRESETS_DIR)


def list_designs() -> list[str]:
    return sorted(_discover_entries().keys())


def load_design(name_or_path: str) -> PleatClickerSkin:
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

    raise ValueError(
        f"Unknown pleat_clicker design '{name_or_path}'. Available: {', '.join(sorted(entries.keys()))}. "
        "Or pass a path to a .json preset file."
    )
