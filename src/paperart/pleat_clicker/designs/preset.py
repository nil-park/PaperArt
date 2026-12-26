"""Data-driven PleatClickerSkin loaded from JSON preset or bundle manifest.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from ...assets import render_fill
from ...presets import ThemeStyle, merge_dicts, validate_safe_name
from .base import BasePleatSkin, HousingTopCtx, PanelCtx


class PleatPresetSkin(BasePleatSkin):
    """Declarative JSON skin for the 1-key pleated cotton clicker."""

    def __init__(self, data: dict[str, Any], source_dir: Path | None = None, output_slug: str | None = None) -> None:
        if "name" not in data or "keycap" not in data:
            raise ValueError("Pleat clicker preset JSON must define 'name' and 'keycap'.")
        self.name = validate_safe_name(str(data["name"]), "preset name")
        self.output_slug = validate_safe_name(output_slug, "output slug") if output_slug else self.name
        self.title = str(data.get("title", self.name))
        self._source_dir = source_dir
        self._style = ThemeStyle(**data.get("style", {}))
        self._keycap: dict[str, Any] = data.get("keycap", {})
        self._housing: dict[str, Any] = data.get("housing", {})
        self._spring: dict[str, Any] = data.get("spring", {})

    def style(self) -> ThemeStyle:
        return self._style

    def _paint(self, cfg: Any, w: float, h: float, bleed: float, side: Any = None) -> str:
        if not isinstance(cfg, dict):
            return ""
        return render_fill(cast(dict[str, Any], cfg), w, h, bleed=bleed, side=side, preset_dir=self._source_dir)

    def paint_keycap_top(self, ctx: PanelCtx) -> str:
        return self._paint(self._keycap.get("top"), ctx.width, ctx.height, ctx.bleed)

    def paint_keycap_wall(self, ctx: PanelCtx) -> str:
        return self._paint(self._keycap.get("wall"), ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_pleat_upper(self, ctx: PanelCtx) -> str:
        cfg = self._keycap.get("pleat_upper") or self._keycap.get("wall")
        return self._paint(cfg, ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_pleat_lower(self, ctx: PanelCtx) -> str:
        cfg = self._keycap.get("pleat_lower") or self._keycap.get("pleat_upper") or self._keycap.get("wall")
        return self._paint(cfg, ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_housing_top(self, ctx: HousingTopCtx) -> str:
        return self._paint(self._housing.get("top"), ctx.width, ctx.height, ctx.bleed)

    def paint_housing_wall(self, ctx: PanelCtx) -> str:
        return self._paint(self._housing.get("wall"), ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_housing_bottom(self, ctx: PanelCtx) -> str:
        return self._paint(self._housing.get("bottom"), ctx.width, ctx.height, ctx.bleed)

    def paint_housing_tab(self, ctx: PanelCtx) -> str:
        cfg = self._housing.get("tab") or self._housing.get("wall")
        return self._paint(cfg, ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_spring_strip(self, ctx: PanelCtx) -> str:
        cfg = self._spring.get("default")
        return self._paint(cfg, ctx.width, ctx.height, 0.0)


def load_preset_json(path: str | Path) -> PleatPresetSkin:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    skin = PleatPresetSkin(data, source_dir=p.parent)
    if skin.name != p.stem:
        raise ValueError(f"Preset 'name' ({skin.name}) must match filename stem ({p.stem}).")
    return skin


def load_bundle_variant(manifest_path: str | Path, variant_name: str) -> PleatPresetSkin:
    mp = Path(manifest_path).resolve()
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    bundle_name = validate_safe_name(str(manifest.get("bundle", mp.parent.name)), "bundle name")
    variants_raw: Any = manifest.get("variants")
    if not isinstance(variants_raw, dict) or variant_name not in variants_raw:
        raise ValueError(f"Variant '{variant_name}' not found in bundle '{bundle_name}'.")
    validate_safe_name(variant_name, "variant name")
    variants = cast(dict[str, Any], variants_raw)
    defaults = manifest.get("defaults", {})
    merged = merge_dicts(defaults, cast(dict[str, Any], variants[variant_name]))
    merged.setdefault("name", f"{bundle_name}_{variant_name}")
    merged["name"] = validate_safe_name(str(merged["name"]), "variant preset name")
    return PleatPresetSkin(merged, source_dir=mp.parent, output_slug=f"{bundle_name}_{variant_name}")
