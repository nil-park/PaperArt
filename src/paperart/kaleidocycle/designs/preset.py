"""Data-driven KaleidocycleSkin loaded from JSON preset or bundle manifest.json."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Any, cast

from ...assets import image_data_uri, resolve_asset_path, svg_data_uri, validate_hex_color
from ...presets import ThemeStyle, merge_dicts, validate_safe_name
from ...svg import fmt
from .base import BandArtworkCtx, BaseKaleidocycleSkin


class KaleidocyclePresetSkin(BaseKaleidocycleSkin):
    """Declarative JSON skin mapping 4 bands onto the hexagonal face frames."""

    def __init__(self, data: dict[str, Any], source_dir: Path | None = None, output_slug: str | None = None) -> None:
        bands_raw: Any = data.get("bands")
        if "name" not in data or not isinstance(bands_raw, list):
            raise ValueError("Kaleidocycle preset JSON must define 'name' and exactly 4 'bands'.")
        bands_list = cast(list[Any], bands_raw)
        if len(bands_list) != 4:
            raise ValueError("Kaleidocycle preset JSON must define 'name' and exactly 4 'bands'.")
        self.name = validate_safe_name(str(data["name"]), "preset name")
        self.output_slug = validate_safe_name(output_slug, "output slug") if output_slug else self.name
        self.title = str(data.get("title", self.name))
        self._source_dir = source_dir
        self._style = ThemeStyle(**data.get("style", {}))
        self._bands: list[dict[str, Any]] = []
        for idx, b in enumerate(bands_list):
            if not isinstance(b, dict):
                raise TypeError(f"Band {idx + 1} must be an object.")
            band_dict = cast(dict[str, Any], b)
            validate_hex_color(band_dict.get("bg_color", "#ffffff"), f"bands[{idx}].bg_color")
            self._bands.append(band_dict)

    def style(self) -> ThemeStyle:
        return self._style

    def band_bg_color(self, band: int) -> str:
        return validate_hex_color(self._bands[band].get("bg_color", "#ffffff"), f"bands[{band}].bg_color")

    def _band_data_uri(self, band: int) -> str | None:
        cfg = self._bands[band]
        raw_path = cfg.get("path")
        if not raw_path:
            return None
        asset_path = resolve_asset_path(str(raw_path), self._source_dir)
        if not asset_path.exists():
            raise FileNotFoundError(f"Band image not found: {asset_path}")
        if asset_path.suffix.lower() == ".svg":
            tokens_raw = cfg.get("tokens")
            tokens = (
                {
                    str(k): validate_hex_color(v, f"bands[{band}].tokens.{k}") if str(v).startswith("#") else str(v)
                    for k, v in cast(dict[str, Any], tokens_raw).items()
                }
                if isinstance(tokens_raw, dict)
                else {}
            )
            return svg_data_uri(asset_path, tokens)
        mime, _ = mimetypes.guess_type(asset_path.name)
        if not mime:
            raise ValueError(f"Unsupported band image format: {asset_path.name}")
        return image_data_uri(asset_path)

    def paint_band_artwork(self, ctx: BandArtworkCtx) -> str:
        cfg = self._bands[ctx.band]
        r = ctx.radius_mm
        bg = self.band_bg_color(ctx.band)
        parts = [
            (
                f'<rect x="{fmt(-r - 4.0)}" y="{fmt(-r - 4.0)}" '
                f'width="{fmt(2.0 * r + 8.0)}" height="{fmt(2.0 * r + 8.0)}" fill="{bg}" stroke="none"/>'
            )
        ]
        href = self._band_data_uri(ctx.band)
        if href is not None:
            scale = float(cfg.get("scale", 1.0))
            ox = float(cfg.get("offset_x_mm", 0.0))
            oy = float(cfg.get("offset_y_mm", 0.0))
            rot = float(cfg.get("rotate_deg", 0.0))
            fit = str(cfg.get("fit", "cover"))
            if fit not in ("cover", "contain", "stretch"):
                raise ValueError(f"Unsupported fit mode: '{fit}'")
            par = {"cover": "xMidYMid slice", "contain": "xMidYMid meet", "stretch": "none"}[fit]
            size = 2.0 * r * scale
            tf_parts: list[str] = []
            if ox != 0.0 or oy != 0.0:
                tf_parts.append(f"translate({fmt(ox)} {fmt(oy)})")
            if rot != 0.0:
                tf_parts.append(f"rotate({fmt(rot)})")
            img_tag = (
                f'<image x="{fmt(-size / 2.0)}" y="{fmt(-size / 2.0)}" '
                f'width="{fmt(size)}" height="{fmt(size)}" '
                f'preserveAspectRatio="{par}" href="{href}"/>'
            )
            if tf_parts:
                parts.append(f'<g transform="{" ".join(tf_parts)}">{img_tag}</g>')
            else:
                parts.append(img_tag)
        return "\n".join(parts)

    def band_preview_spec(self, ctx: BandArtworkCtx) -> dict[str, object]:
        cfg = self._bands[ctx.band]
        return {
            "bg": self.band_bg_color(ctx.band),
            "label": str(cfg.get("label", f"{ctx.band + 1}단")),
            "href": self._band_data_uri(ctx.band),
            "scale": float(cfg.get("scale", 1.0)),
            "offsetX": float(cfg.get("offset_x_mm", 0.0)),
            "offsetY": float(cfg.get("offset_y_mm", 0.0)),
            "rotateDeg": float(cfg.get("rotate_deg", 0.0)),
            "fit": str(cfg.get("fit", "cover")),
        }


def load_preset_json(path: str | Path) -> KaleidocyclePresetSkin:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    skin = KaleidocyclePresetSkin(data, source_dir=p.parent)
    if skin.name != p.stem:
        raise ValueError(f"Preset 'name' ({skin.name}) must match filename stem ({p.stem}).")
    return skin


def load_bundle_variant(manifest_path: str | Path, variant_name: str) -> KaleidocyclePresetSkin:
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
    return KaleidocyclePresetSkin(merged, source_dir=mp.parent, output_slug=f"{bundle_name}_{variant_name}")
