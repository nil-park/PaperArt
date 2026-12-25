"""Data-driven PianoSkin loaded from JSON preset or bundle manifest.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from ...assets import render_fill
from ...presets import ThemeStyle, merge_dicts, validate_safe_name
from .base import BasePianoSkin, PianoBoxCtx, PianoKeyCtx, PianoSpringCtx, PianoTrayCtx


class PianoPresetSkin(BasePianoSkin):
    """Declarative JSON skin for the 1-octave paper mini piano (zero per-variation Python)."""

    def __init__(self, data: dict[str, Any], source_dir: Path | None = None, output_slug: str | None = None) -> None:
        if "name" not in data:
            raise ValueError("Piano preset JSON must define 'name'.")
        self.name = validate_safe_name(str(data["name"]), "preset name")
        self.output_slug = validate_safe_name(output_slug, "output slug") if output_slug else self.name
        self.title = str(data.get("title", self.name))
        self._source_dir = source_dir
        self._style = ThemeStyle(**data.get("style", {}))
        self._white_key: dict[str, Any] = data.get("white_key", {})
        self._black_key: dict[str, Any] = data.get("black_key", {})
        self._tray: dict[str, Any] = data.get("tray", {})
        self._boxes: dict[str, Any] = data.get("boxes", {})
        self._spring: dict[str, Any] = data.get("spring", {})

    def style(self) -> ThemeStyle:
        return self._style

    def _paint(self, cfg: Any, ctx_w: float, ctx_h: float, bleed: float, side: Any = None) -> str:
        if not isinstance(cfg, dict):
            return ""
        return render_fill(
            cast(dict[str, Any], cfg), ctx_w, ctx_h, bleed=bleed, side=side, preset_dir=self._source_dir
        )

    def paint_white_key(self, ctx: PianoKeyCtx) -> str:
        role = "top" if ctx.part == "white_top" else "front" if ctx.part == "white_front" else "wall"
        cfg = self._white_key.get(role) or self._white_key.get("default")
        return self._paint(cfg, ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_black_key(self, ctx: PianoKeyCtx) -> str:
        role = (
            "top"
            if ctx.part == "black_top"
            else "rear_drop"
            if ctx.part == "black_rear_drop"
            else "front"
            if ctx.part == "black_front"
            else "wall"
        )
        cfg = self._black_key.get(role) or self._black_key.get("default")
        return self._paint(cfg, ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_tray(self, ctx: PianoTrayCtx) -> str:
        role = "floor" if ctx.part == "tray_floor" else "wall"
        cfg = self._tray.get(role) or self._tray.get("default")
        return self._paint(cfg, ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_box(self, ctx: PianoBoxCtx) -> str:
        box_cfg = self._boxes.get(ctx.box, {})
        if not isinstance(box_cfg, dict):
            return ""
        typed_box_cfg = cast(dict[str, Any], box_cfg)
        suffix = ctx.part.removeprefix(f"{ctx.box}_")
        cfg = typed_box_cfg.get(suffix) or typed_box_cfg.get("default")
        return self._paint(cfg, ctx.width, ctx.height, ctx.bleed, side=ctx.side)

    def paint_spring_strip(self, ctx: PianoSpringCtx) -> str:
        cfg = self._spring.get(ctx.group) or self._spring.get("default")
        return self._paint(cfg, ctx.width, ctx.length, 0.0)


def load_preset_json(path: str | Path) -> PianoPresetSkin:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    skin = PianoPresetSkin(data, source_dir=p.parent)
    if skin.name != p.stem:
        raise ValueError(f"Preset 'name' ({skin.name}) must match filename stem ({p.stem}).")
    return skin


def load_bundle_variant(manifest_path: str | Path, variant_name: str) -> PianoPresetSkin:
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
    return PianoPresetSkin(merged, source_dir=mp.parent, output_slug=f"{bundle_name}_{variant_name}")
