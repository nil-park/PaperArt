"""Data-driven DesignSkin loaded from single preset JSON or bundle manifest.json."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, cast

from ...assets import render_fill
from .base import BaseSkin, BaseTopCtx, PanelCtx, SpringCtx, ThemeStyle

_SAFE_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")


def validate_safe_name(name: str, label: str = "preset name") -> str:
    if not _SAFE_NAME_RE.match(name):
        raise ValueError(f"Invalid {label} '{name}': use only ASCII letters, digits, '_' and '-'.")
    return name


def _merge_dicts(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge_dicts(out[k], cast(dict[str, Any], v))
        else:
            out[k] = v
    return out


class PresetSkin(BaseSkin):
    """Generic skin backed purely by declarative JSON + SVG/PNG icons (no per-variation Python)."""

    def __init__(self, data: dict[str, Any], source_dir: Path | None = None, output_slug: str | None = None) -> None:
        if "name" not in data or "keycaps" not in data:
            raise ValueError("Preset JSON must define 'name' and 'keycaps'.")
        self.name = validate_safe_name(str(data["name"]), "preset name")
        self.output_slug = validate_safe_name(output_slug, "output slug") if output_slug else self.name
        self.title = str(data.get("title", self.name))
        self._source_dir = source_dir
        self._style = ThemeStyle(**data.get("style", {}))
        self._base: dict[str, Any] = data.get("base", {})
        self._spring: dict[str, Any] = data.get("spring", {})
        self._keycaps: list[dict[str, Any]] = data["keycaps"]

    def _keycap_cfg(self, index: int | None) -> dict[str, Any]:
        if not self._keycaps:
            return {}
        return self._keycaps[(index or 0) % len(self._keycaps)]

    def style(self) -> ThemeStyle:
        return self._style

    def paint_keycap_top(self, ctx: PanelCtx) -> str:
        cfg = self._keycap_cfg(ctx.index).get("top")
        return render_fill(cfg, ctx.width, ctx.height, bleed=ctx.bleed, preset_dir=self._source_dir) if cfg else ""

    def paint_keycap_wall(self, ctx: PanelCtx) -> str:
        cfg = self._keycap_cfg(ctx.index).get("wall")
        return (
            render_fill(cfg, ctx.width, ctx.height, bleed=ctx.bleed, side=ctx.side, preset_dir=self._source_dir)
            if cfg
            else ""
        )

    def paint_base_top(self, ctx: BaseTopCtx) -> str:
        cfg = self._base.get("top")
        return render_fill(cfg, ctx.width, ctx.height, bleed=ctx.bleed, preset_dir=self._source_dir) if cfg else ""

    def paint_base_wall(self, ctx: PanelCtx) -> str:
        cfg = self._base.get("wall")
        return (
            render_fill(cfg, ctx.width, ctx.height, bleed=ctx.bleed, side=ctx.side, preset_dir=self._source_dir)
            if cfg
            else ""
        )

    def paint_base_bottom(self, ctx: PanelCtx) -> str:
        cfg = self._base.get("bottom")
        return render_fill(cfg, ctx.width, ctx.height, bleed=ctx.bleed, preset_dir=self._source_dir) if cfg else ""

    def paint_spring_strip(self, ctx: SpringCtx) -> str:
        cfg = self._spring.get(ctx.pair) or self._spring.get("default")
        return render_fill(cfg, ctx.length, ctx.width, bleed=0.0, preset_dir=self._source_dir) if cfg else ""


def load_preset_json(path: str | Path) -> PresetSkin:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    skin = PresetSkin(data, source_dir=p.parent)
    if skin.name != p.stem:
        raise ValueError(f"Preset 'name' ({skin.name}) must match filename stem ({p.stem}).")
    return skin


def load_bundle_variant(manifest_path: str | Path, variant_name: str) -> PresetSkin:
    mp = Path(manifest_path).resolve()
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    bundle_name = validate_safe_name(str(manifest.get("bundle", mp.parent.name)), "bundle name")
    variants_raw: Any = manifest.get("variants")
    if not isinstance(variants_raw, dict) or variant_name not in variants_raw:
        raise ValueError(f"Variant '{variant_name}' not found in bundle '{bundle_name}'.")
    validate_safe_name(variant_name, "variant name")
    variants = cast(dict[str, Any], variants_raw)
    defaults = manifest.get("defaults", {})
    merged = _merge_dicts(defaults, cast(dict[str, Any], variants[variant_name]))
    merged.setdefault("name", f"{bundle_name}_{variant_name}")
    merged["name"] = validate_safe_name(str(merged["name"]), "variant preset name")
    return PresetSkin(merged, source_dir=mp.parent, output_slug=f"{bundle_name}_{variant_name}")
