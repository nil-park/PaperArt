"""Data-driven SquishySkin loaded from JSON preset or bundle manifest.json."""

from __future__ import annotations

import json
import math
import mimetypes
from pathlib import Path
from typing import Any, cast

from ...assets import image_data_uri, resolve_asset_path, shaded_wall, svg_data_uri, validate_hex_color
from ...presets import ThemeStyle, merge_dicts, validate_safe_name
from ...svg import fmt
from .base import BaseSquishySkin, SquishyBandCtx, SquishyExtraCfg, SquishyPartCtx

_SUPPORTED_FILL_TYPES = frozenset({"solid", "radial", "shaded", "image", "icon"})
_SUPPORTED_FIT_MODES = frozenset({"cover", "contain", "stretch"})


def _finite_float(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{label} must be a number, got {value!r}.")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"{label} must be finite, got {value!r}.")
    return num


def _radial_gradient_def(part_id: str, cfg: dict[str, Any]) -> str:
    inner = validate_hex_color(cfg["inner_color"], f"{part_id}.inner_color")
    outer = validate_hex_color(cfg["outer_color"], f"{part_id}.outer_color")
    stop_pct = _finite_float(cfg.get("inner_stop", 0.0), f"{part_id}.inner_stop") * 100.0
    return (
        f'<radialGradient id="sq-grad-{part_id}" cx="50%" cy="50%" r="50%">'
        f'<stop offset="{fmt(stop_pct)}%" stop-color="{inner}"/>'
        f'<stop offset="100%" stop-color="{outer}"/>'
        "</radialGradient>"
    )


def _as_dict(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{label} must be an object.")
    return cast(dict[str, Any], value)


def _normalize_cap(raw: dict[str, Any], label: str) -> tuple[dict[str, Any], bool]:
    if "type" in raw:
        return {"center": raw}, True
    center = raw.get("center")
    if not isinstance(center, dict):
        raise TypeError(f"{label} must define 'center' (or be a fill object with 'type').")
    out: dict[str, Any] = {"center": cast(dict[str, Any], center)}
    if "rim" in raw and raw["rim"] is not None:
        out["rim"] = _as_dict(raw["rim"], f"{label}.rim")
    return out, False


def _validate_fill(cfg: dict[str, Any], label: str, source_dir: Path | None) -> None:
    kind = cfg.get("type")
    if kind not in _SUPPORTED_FILL_TYPES:
        raise ValueError(
            f"Unsupported fill type '{kind}' at {label} (expected solid, radial, shaded, image, or icon)."
        )
    if kind == "solid":
        validate_hex_color(cfg.get("color"), f"{label}.color")
    elif kind == "radial":
        validate_hex_color(cfg.get("inner_color"), f"{label}.inner_color")
        validate_hex_color(cfg.get("outer_color"), f"{label}.outer_color")
        stop = _finite_float(cfg.get("inner_stop", 0.0), f"{label}.inner_stop")
        if not 0.0 <= stop < 1.0:
            raise ValueError(f"{label}.inner_stop must be in [0, 1), got {stop}.")
    elif kind == "shaded":
        validate_hex_color(cfg.get("top_color"), f"{label}.top_color")
        validate_hex_color(cfg.get("bottom_color"), f"{label}.bottom_color")
    elif kind in ("image", "icon"):
        if kind == "icon" and cfg.get("bg_color") is not None:
            validate_hex_color(cfg["bg_color"], f"{label}.bg_color")
        raw_path = cfg.get("path")
        if not raw_path:
            raise ValueError(f"{label}.path is required for fill type '{kind}'.")
        asset_path = resolve_asset_path(str(raw_path), source_dir)
        if not asset_path.exists():
            raise FileNotFoundError(f"Asset file not found for {label}: {asset_path}")
        scale = _finite_float(cfg.get("scale", 1.0), f"{label}.scale")
        if scale <= 0.0:
            raise ValueError(f"{label}.scale must be > 0, got {scale}.")
        _finite_float(cfg.get("offset_x_mm", 0.0), f"{label}.offset_x_mm")
        _finite_float(cfg.get("offset_y_mm", 0.0), f"{label}.offset_y_mm")
        _finite_float(cfg.get("rotate_deg", 0.0), f"{label}.rotate_deg")
        fit = str(cfg.get("fit", "cover" if kind == "image" else "contain"))
        if fit not in _SUPPORTED_FIT_MODES:
            raise ValueError(f"Unsupported fit mode '{fit}' at {label}.")
        if asset_path.suffix.lower() != ".svg":
            mime, _ = mimetypes.guess_type(asset_path.name)
            if not mime:
                raise ValueError(f"Unsupported asset format at {label}: {asset_path.name}")
        else:
            tokens_raw = cfg.get("tokens")
            if tokens_raw is not None and not isinstance(tokens_raw, dict):
                raise TypeError(f"{label}.tokens must be an object.")


class SquishyPresetSkin(BaseSquishySkin):
    """Declarative JSON skin supporting dome (`shell`/`cap`) and cylinder (`top`/`bottom`/`side`) shapes."""

    def __init__(self, data: dict[str, Any], source_dir: Path | None = None, output_slug: str | None = None) -> None:
        if "name" not in data:
            raise ValueError("Squishy preset JSON must define 'name'.")
        self.name = validate_safe_name(str(data["name"]), "preset name")
        self.output_slug = validate_safe_name(output_slug, "output slug") if output_slug else self.name
        self.title = str(data.get("title", self.name))
        self._source_dir = source_dir
        style_raw = data.get("style", {})
        if not isinstance(style_raw, dict):
            raise TypeError("Squishy preset 'style' must be an object.")
        self._style = ThemeStyle(**cast(dict[str, Any], style_raw))

        hole_raw = data.get("hole_diameter_mm")
        self._hole_override: float | None = None if hole_raw is None else _finite_float(hole_raw, "hole_diameter_mm")
        if self._hole_override is not None and self._hole_override < 0.0:
            raise ValueError(f"hole_diameter_mm must be >= 0, got {self._hole_override}.")

        shared_shell = _as_dict(data["shell"], "shell") if "shell" in data else None
        shared_side = _as_dict(data["side"], "side") if "side" in data else None
        shared_cap_pair = _normalize_cap(_as_dict(data["cap"], "cap"), "cap") if "cap" in data else None

        self._shells: dict[str, dict[str, Any]] = {}
        self._caps: dict[str, dict[str, Any]] = {}
        for half in ("top", "bottom"):
            s_key = f"shell_{half}"
            if s_key in data:
                self._shells[half] = _as_dict(data[s_key], s_key)
                shell_label = s_key
            elif shared_shell is not None:
                self._shells[half] = shared_shell
                shell_label = "shell"
            elif shared_side is not None:
                self._shells[half] = shared_side
                shell_label = "side"
            else:
                raise ValueError(f"Squishy preset must define '{s_key}', shared 'shell', or shared 'side'.")

            c_key = f"cap_{half}"
            if half in data and c_key in data:
                raise ValueError(f"Conflicting keys '{half}' and '{c_key}' in squishy preset; define only one.")
            if half in data:
                self._caps[half], cap_is_direct = _normalize_cap(_as_dict(data[half], half), half)
                cap_label = half
            elif c_key in data:
                self._caps[half], cap_is_direct = _normalize_cap(_as_dict(data[c_key], c_key), c_key)
                cap_label = c_key
            elif shared_cap_pair is not None:
                self._caps[half], cap_is_direct = shared_cap_pair
                cap_label = "cap"
            else:
                raise ValueError(f"Squishy preset must define '{half}', '{c_key}', or shared 'cap'.")

            _validate_fill(self._shells[half], shell_label, source_dir)
            cap_fill_label = cap_label if cap_is_direct else f"{cap_label}.center"
            _validate_fill(self._caps[half]["center"], cap_fill_label, source_dir)
            rim = self._caps[half].get("rim")
            if rim is not None:
                validate_hex_color(rim.get("color"), f"{cap_label}.rim.color")
                width = _finite_float(rim.get("width_mm", 0.0), f"{cap_label}.rim.width_mm")
                if width < 0.0:
                    raise ValueError(f"{cap_label}.rim.width_mm must be >= 0, got {width}.")

        self._side_outer: dict[str, Any] = shared_side if shared_side is not None else self._shells["top"]
        if shared_side is not None:
            _validate_fill(self._side_outer, "side", source_dir)
        self._side_inner: dict[str, Any] = (
            _as_dict(data["side_inner"], "side_inner") if "side_inner" in data else self._side_outer
        )
        if "side_inner" in data:
            _validate_fill(self._side_inner, "side_inner", source_dir)

        self._extras: dict[str, Any] | None = _as_dict(data["extras"], "extras") if "extras" in data else None
        if self._extras is not None:
            raw_ep = self._extras.get("path")
            if not raw_ep:
                raise ValueError("extras.path is required.")
            ep = resolve_asset_path(str(raw_ep), source_dir)
            if not ep.exists():
                raise FileNotFoundError(f"Asset file not found for extras: {ep}")
            if "width_mm" not in self._extras:
                raise ValueError("extras.width_mm is required.")
            if "height_mm" not in self._extras:
                raise ValueError("extras.height_mm is required.")
            ew = _finite_float(self._extras["width_mm"], "extras.width_mm")
            eh = _finite_float(self._extras["height_mm"], "extras.height_mm")
            if ew <= 0.0 or eh <= 0.0:
                raise ValueError(f"extras width_mm and height_mm must be > 0, got {ew}x{eh}.")
            if ep.suffix.lower() != ".svg":
                mime, _ = mimetypes.guess_type(ep.name)
                if not mime:
                    raise ValueError(f"Unsupported asset format at extras: {ep.name}")
            else:
                tokens_raw = self._extras.get("tokens")
                if tokens_raw is not None and not isinstance(tokens_raw, dict):
                    raise TypeError("extras.tokens must be an object.")

    def style(self) -> ThemeStyle:
        return self._style

    def hole_diameter_override(self) -> float | None:
        return self._hole_override

    def extra_cutout(self) -> SquishyExtraCfg | None:
        if self._extras is None:
            return None
        ew = float(self._extras["width_mm"])
        eh = float(self._extras["height_mm"])
        href = self._asset_data_uri(self._extras, "extras")
        markup = (
            f'<image x="0" y="0" width="{fmt(ew)}" height="{fmt(eh)}" '
            f'preserveAspectRatio="xMidYMid meet" href="{href}"/>'
        )
        return SquishyExtraCfg(svg_markup=markup, width_mm=ew, height_mm=eh)

    def _fill_for(self, ctx: SquishyPartCtx) -> dict[str, Any]:
        if ctx.part_id.startswith("shell_"):
            return self._shells[ctx.half]
        return self._caps[ctx.half]["center"]

    def svg_defs(self, part_ctx_list: tuple[SquishyPartCtx, ...]) -> tuple[str, ...]:
        defs: list[str] = []
        for ctx in part_ctx_list:
            cfg = self._fill_for(ctx)
            if cfg.get("type") == "radial":
                defs.append(_radial_gradient_def(ctx.part_id, cfg))
            if ctx.part_id.startswith("cap_") and self._caps[ctx.half].get("rim") is not None:
                rim_w = float(self._caps[ctx.half]["rim"].get("width_mm", 0.0))
                if rim_w > 0.0:
                    inner_r = ctx.radius_mm - rim_w
                    if inner_r <= 0.0:
                        raise ValueError(
                            f"{ctx.part_id}.rim.width_mm ({rim_w:g}) must be smaller than cap radius ({ctx.radius_mm:g})."
                        )
                    defs.append(
                        f'<clipPath id="sq-cap-inner-{ctx.half}"><circle cx="0" cy="0" r="{fmt(inner_r)}"/></clipPath>'
                    )
        return tuple(defs)

    def band_svg_defs(self, band_ctx_list: tuple[SquishyBandCtx, ...]) -> tuple[str, ...]:
        defs: list[str] = []
        for ctx in band_ctx_list:
            cfg = self._side_inner if ctx.role == "inner" else self._side_outer
            if cfg.get("type") == "radial":
                defs.append(_radial_gradient_def(ctx.part_id, cfg))
        return tuple(defs)

    def _asset_data_uri(self, cfg: dict[str, Any], label: str) -> str:
        asset_path = resolve_asset_path(str(cfg["path"]), self._source_dir)
        if asset_path.suffix.lower() == ".svg":
            tokens_raw = cfg.get("tokens")
            if tokens_raw is not None and not isinstance(tokens_raw, dict):
                raise TypeError(f"{label}.tokens must be an object.")
            tokens = (
                {
                    str(k): validate_hex_color(v, f"{label}.tokens.{k}") if str(v).startswith("#") else str(v)
                    for k, v in cast(dict[str, Any], tokens_raw).items()
                }
                if isinstance(tokens_raw, dict)
                else {}
            )
            return svg_data_uri(asset_path, tokens)
        return image_data_uri(asset_path)

    def _render_centered_fill(self, cfg: dict[str, Any], radius_mm: float, part_id: str) -> str:
        kind = str(cfg["type"])
        if kind == "solid":
            col = validate_hex_color(cfg["color"], f"{part_id}.color")
            return f'<circle cx="0" cy="0" r="{fmt(radius_mm)}" fill="{col}" stroke="none"/>'
        if kind == "radial":
            return f'<circle cx="0" cy="0" r="{fmt(radius_mm)}" fill="url(#sq-grad-{part_id})" stroke="none"/>'
        if kind == "shaded":
            return (
                f'<g transform="translate({fmt(-radius_mm)} {fmt(-radius_mm)})">'
                f"{shaded_wall(2.0 * radius_mm, 2.0 * radius_mm, cfg['top_color'], cfg['bottom_color'], bands=int(cfg.get('bands', 16)))}"
                "</g>"
            )

        parts: list[str] = []
        if kind == "icon" and cfg.get("bg_color") is not None:
            bg = validate_hex_color(cfg["bg_color"], f"{part_id}.bg_color")
            parts.append(f'<circle cx="0" cy="0" r="{fmt(radius_mm)}" fill="{bg}" stroke="none"/>')

        href = self._asset_data_uri(cfg, part_id)
        scale = float(cfg.get("scale", 1.0))
        ox = float(cfg.get("offset_x_mm", 0.0))
        oy = float(cfg.get("offset_y_mm", 0.0))
        rot = float(cfg.get("rotate_deg", 0.0))
        fit = str(cfg.get("fit", "cover" if kind == "image" else "contain"))
        par = {"cover": "xMidYMid slice", "contain": "xMidYMid meet", "stretch": "none"}[fit]
        pixelated = ' style="image-rendering:pixelated"' if bool(cfg.get("pixelated", False)) else ""
        size = 2.0 * radius_mm * scale

        img_tag = (
            f'<image x="{fmt(-size / 2.0)}" y="{fmt(-size / 2.0)}" '
            f'width="{fmt(size)}" height="{fmt(size)}" '
            f'preserveAspectRatio="{par}"{pixelated} href="{href}"/>'
        )
        tf_parts: list[str] = []
        if ox != 0.0 or oy != 0.0:
            tf_parts.append(f"translate({fmt(ox)} {fmt(oy)})")
        if rot != 0.0:
            tf_parts.append(f"rotate({fmt(rot)})")
        if tf_parts:
            parts.append(f'<g transform="{" ".join(tf_parts)}">{img_tag}</g>')
        else:
            parts.append(img_tag)
        return "\n".join(parts)

    def paint_shell(self, ctx: SquishyPartCtx) -> str:
        return self._render_centered_fill(self._shells[ctx.half], ctx.radius_mm + ctx.bleed_mm, ctx.part_id)

    def paint_cap(self, ctx: SquishyPartCtx) -> str:
        cap_cfg = self._caps[ctx.half]
        rim = cap_cfg.get("rim")
        outer_r = ctx.radius_mm + ctx.bleed_mm
        if rim is None or float(rim.get("width_mm", 0.0)) <= 0.0:
            return self._render_centered_fill(cap_cfg["center"], outer_r, ctx.part_id)
        rim_col = validate_hex_color(rim["color"], f"{ctx.part_id}.rim.color")
        rim_w = float(rim["width_mm"])
        inner_r = ctx.radius_mm - rim_w
        inner_svg = self._render_centered_fill(cap_cfg["center"], inner_r, ctx.part_id)
        return "\n".join(
            [
                f'<circle cx="0" cy="0" r="{fmt(outer_r)}" fill="{rim_col}" stroke="none"/>',
                f'<g clip-path="url(#sq-cap-inner-{ctx.half})">\n{inner_svg}\n</g>',
            ]
        )

    def paint_band(self, ctx: SquishyBandCtx) -> str:
        cfg = self._side_inner if ctx.role == "inner" else self._side_outer
        kind = str(cfg["type"])
        b = ctx.bleed_mm
        sb = b + ctx.side_pad_mm
        w, h = ctx.width_mm, ctx.height_mm

        def band_rect(fill: str) -> str:
            return (
                f'<rect x="{fmt(-sb)}" y="{fmt(-b)}" '
                f'width="{fmt(w + 2.0 * sb)}" height="{fmt(h + 2.0 * b)}" '
                f'fill="{fill}" stroke="none"/>'
            )

        if kind == "solid":
            return band_rect(validate_hex_color(cfg["color"], f"{ctx.part_id}.color"))
        if kind == "radial":
            return band_rect(f"url(#sq-grad-{ctx.part_id})")
        if kind == "shaded":
            shaded = shaded_wall(
                w + 2.0 * ctx.side_pad_mm,
                h,
                cfg["top_color"],
                cfg["bottom_color"],
                bleed=b,
                bands=int(cfg.get("bands", 16)),
            )
            if ctx.side_pad_mm > 0.0:
                return f'<g transform="translate({fmt(-ctx.side_pad_mm)} 0)">{shaded}</g>'
            return shaded

        parts: list[str] = []
        if kind == "icon" and cfg.get("bg_color") is not None:
            parts.append(band_rect(validate_hex_color(cfg["bg_color"], f"{ctx.part_id}.bg_color")))

        href = self._asset_data_uri(cfg, ctx.part_id)
        scale = float(cfg.get("scale", 1.0))
        ox = float(cfg.get("offset_x_mm", 0.0))
        oy = float(cfg.get("offset_y_mm", 0.0))
        rot = float(cfg.get("rotate_deg", 0.0))
        fit = str(cfg.get("fit", "cover" if kind == "image" else "contain"))
        par = {"cover": "xMidYMid slice", "contain": "xMidYMid meet", "stretch": "none"}[fit]
        pixelated = ' style="image-rendering:pixelated"' if bool(cfg.get("pixelated", False)) else ""
        # Map panoramic band assets continuously across split outer strips.
        span_w = (ctx.full_length_mm + 2.0 * b) * scale
        span_h = (h + 2.0 * b) * scale
        cx = ctx.full_length_mm / 2.0 - ctx.band_index * w + ox
        cy = h / 2.0 + oy
        if rot == 0.0:
            x0 = cx - span_w / 2.0
            y0 = cy - span_h / 2.0
            # Mirror the edge slice outward only when the image reaches the band edge without covering the full side pad.
            primary = (
                f'<image x="{fmt(x0)}" y="{fmt(y0)}" '
                f'width="{fmt(span_w)}" height="{fmt(span_h)}" '
                f'preserveAspectRatio="{par}"{pixelated} href="{href}"/>'
            )
            if ctx.side_pad_mm > 0.0 and ctx.band_index == 0 and -sb < x0 <= 0.0:
                parts.append(f'<g transform="translate({fmt(2.0 * x0)} 0) scale(-1 1)">{primary}</g>')
            if ctx.side_pad_mm > 0.0 and ctx.band_index == ctx.band_count - 1 and w <= x0 + span_w < w + sb:
                parts.append(f'<g transform="translate({fmt(2.0 * (x0 + span_w))} 0) scale(-1 1)">{primary}</g>')
            parts.append(primary)
        else:
            img_tag = (
                f'<image x="{fmt(-span_w / 2.0)}" y="{fmt(-span_h / 2.0)}" '
                f'width="{fmt(span_w)}" height="{fmt(span_h)}" '
                f'preserveAspectRatio="{par}"{pixelated} href="{href}"/>'
            )
            parts.append(f'<g transform="translate({fmt(cx)} {fmt(cy)}) rotate({fmt(rot)})">{img_tag}</g>')
        return "\n".join(parts)


def load_preset_json(path: str | Path) -> SquishyPresetSkin:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError(f"Squishy preset root must be a JSON object: {p}")
    skin = SquishyPresetSkin(cast(dict[str, Any], data), source_dir=p.parent)
    if skin.name != p.stem:
        raise ValueError(f"Preset 'name' ({skin.name}) must match filename stem ({p.stem}).")
    return skin


def load_bundle_variant(manifest_path: str | Path, variant_name: str) -> SquishyPresetSkin:
    mp = Path(manifest_path).resolve()
    manifest_raw = json.loads(mp.read_text(encoding="utf-8"))
    if not isinstance(manifest_raw, dict):
        raise TypeError(f"Bundle manifest root must be a JSON object: {mp}")
    manifest = cast(dict[str, Any], manifest_raw)
    bundle_name = validate_safe_name(str(manifest.get("bundle", mp.parent.name)), "bundle name")
    variants_raw: Any = manifest.get("variants")
    if not isinstance(variants_raw, dict) or variant_name not in variants_raw:
        raise ValueError(f"Variant '{variant_name}' not found in bundle '{bundle_name}'.")
    validate_safe_name(variant_name, "variant name")
    variants = cast(dict[str, Any], variants_raw)
    defaults = manifest.get("defaults", {})
    if not isinstance(defaults, dict):
        raise TypeError(f"Bundle 'defaults' must be an object in '{bundle_name}'.")
    merged = merge_dicts(cast(dict[str, Any], defaults), _as_dict(variants[variant_name], f"variants.{variant_name}"))
    merged.setdefault("name", f"{bundle_name}_{variant_name}")
    merged["name"] = validate_safe_name(str(merged["name"]), "variant preset name")
    return SquishyPresetSkin(merged, source_dir=mp.parent, output_slug=f"{bundle_name}_{variant_name}")
