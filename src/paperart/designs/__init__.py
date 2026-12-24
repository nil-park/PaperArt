"""Registry for built-in and custom design skins."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from .base import DesignSkin
from .poc_blank import PocBlankSkin

_BUILTINS: dict[str, type[DesignSkin]] = {
    PocBlankSkin.name: PocBlankSkin,
}


def list_designs() -> list[str]:
    return sorted(_BUILTINS.keys())


def load_design(name_or_path: str) -> DesignSkin:
    """Load a built-in skin by name, or an external skin .py file defining `create_skin()` or `SKIN`."""
    if name_or_path in _BUILTINS:
        return _BUILTINS[name_or_path]()

    candidate = Path(name_or_path)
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
        f"Unknown design '{name_or_path}'. Built-ins: {', '.join(list_designs())}. "
        "Or pass a path to a .py skin file."
    )
