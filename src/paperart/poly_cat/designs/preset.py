"""Strict typed JSON preset and bundle loader for the 26-face low-poly cat."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, cast

from ...presets import ThemeStyle, merge_dicts, validate_safe_name
from ..geometry import BAND_FACE_NAMES
from .base import CatFaceConfig, CatPresetData, CatSpotConfig

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_VALID_SPOT_FACES: frozenset[str] = frozenset(
    {*(f"band_{name}" for name in BAND_FACE_NAMES), "cap_r_side", "cap_l_side"}
)


def _require_hex(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _HEX_RE.match(value):
        raise ValueError(f"{label} must be a 6-digit hex color (#rrggbb), got {value!r}.")
    return value


def _require_finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be a finite number, got {value!r}.")
    return float(value)


def _require_pos_finite(value: Any, label: str) -> float:
    num = _require_finite(value, label)
    if num <= 0.0:
        raise ValueError(f"{label} must be positive, got {num}.")
    return num


def _parse_face(raw: Any) -> CatFaceConfig | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise TypeError("Preset 'face' must be an object.")
    face_map = cast(dict[str, Any], raw)
    draw_paws = face_map.get("draw_front_paws", False)
    if not isinstance(draw_paws, bool):
        raise TypeError(f"face.draw_front_paws must be a boolean, got {draw_paws!r}.")
    return CatFaceConfig(
        eye_color=_require_hex(face_map.get("eye_color", "#3d312d"), "face.eye_color"),
        blush_color=_require_hex(face_map.get("blush_color", "#f8bcc8"), "face.blush_color"),
        nose_color=_require_hex(face_map.get("nose_color", "#e596a6"), "face.nose_color"),
        eye_u=_require_finite(face_map.get("eye_u", 0.56), "face.eye_u"),
        eye_v=_require_finite(face_map.get("eye_v", 0.12), "face.eye_v"),
        eye_rx_mm=_require_pos_finite(face_map.get("eye_rx_mm", 2.15), "face.eye_rx_mm"),
        eye_ry_mm=_require_pos_finite(face_map.get("eye_ry_mm", 2.40), "face.eye_ry_mm"),
        draw_front_paws=draw_paws,
    )


def _parse_spots(raw: Any) -> tuple[CatSpotConfig, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise TypeError("Preset 'spots' must be a list.")
    spots: list[CatSpotConfig] = []
    raw_list = cast(list[Any], raw)
    for idx, entry in enumerate(raw_list):
        if not isinstance(entry, dict):
            raise TypeError(f"spots[{idx}] must be an object.")
        smap = cast(dict[str, Any], entry)
        face = smap.get("face")
        if not isinstance(face, str) or face not in _VALID_SPOT_FACES:
            raise ValueError(f"spots[{idx}].face '{face}' is invalid. Allowed: {sorted(_VALID_SPOT_FACES)}.")
        color = _require_hex(smap.get("color"), f"spots[{idx}].color")
        rx_mm = _require_pos_finite(smap.get("rx_mm"), f"spots[{idx}].rx_mm")
        ry_mm = _require_pos_finite(smap.get("ry_mm"), f"spots[{idx}].ry_mm")
        spots.append(
            CatSpotConfig(
                face=face,
                color=color,
                rx_mm=rx_mm,
                ry_mm=ry_mm,
                u=_require_finite(smap.get("u", 0.0), f"spots[{idx}].u"),
                v=_require_finite(smap.get("v", 0.0), f"spots[{idx}].v"),
                y=_require_finite(smap.get("y", 0.0), f"spots[{idx}].y"),
                z=_require_finite(smap.get("z", 0.0), f"spots[{idx}].z"),
            )
        )
    return tuple(spots)


def parse_preset_data(data: dict[str, Any]) -> CatPresetData:
    colors_raw = data.get("colors", {})
    if not isinstance(colors_raw, dict):
        raise TypeError("Preset 'colors' must be an object.")
    colors: dict[str, str] = {}
    for k, v in cast(dict[str, Any], colors_raw).items():
        colors[str(k)] = _require_hex(v, f"colors.{k}")
    colors.setdefault("default", "#ffffff")
    return CatPresetData(
        colors=colors,
        face=_parse_face(data.get("face")),
        spots=_parse_spots(data.get("spots")),
    )


class PolyCatPresetSkin:
    """Declarative JSON skin for the 26-face low-poly cat."""

    def __init__(self, data: dict[str, Any], output_slug: str | None = None) -> None:
        if "name" not in data:
            raise ValueError("Poly cat preset JSON must define 'name'.")
        self.name = validate_safe_name(str(data["name"]), "preset name")
        self.output_slug = validate_safe_name(output_slug, "output slug") if output_slug else self.name
        self.title = str(data.get("title", self.name))
        style_raw = data.get("style", {})
        if not isinstance(style_raw, dict):
            raise TypeError("Preset 'style' must be an object.")
        self._style = ThemeStyle(**cast(dict[str, Any], style_raw))
        self._data = parse_preset_data(data)

    def style(self) -> ThemeStyle:
        return self._style

    def preset_data(self) -> CatPresetData:
        return self._data

    def face_color(self, role: str) -> str:
        return self._data.colors.get(role, self._data.colors["default"])


def load_preset_json(path: str | Path) -> PolyCatPresetSkin:
    p = Path(path).resolve()
    raw = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError(f"Preset JSON must be an object: {p}")
    skin = PolyCatPresetSkin(cast(dict[str, Any], raw))
    if skin.name != p.stem:
        raise ValueError(f"Preset 'name' ({skin.name}) must match filename stem ({p.stem}).")
    return skin


def load_bundle_variant(manifest_path: str | Path, variant_name: str) -> PolyCatPresetSkin:
    mp = Path(manifest_path).resolve()
    raw_manifest = json.loads(mp.read_text(encoding="utf-8"))
    if not isinstance(raw_manifest, dict):
        raise TypeError(f"Manifest JSON must be an object: {mp}")
    manifest = cast(dict[str, Any], raw_manifest)
    bundle_name = validate_safe_name(str(manifest.get("bundle", mp.parent.name)), "bundle name")
    variants_raw: Any = manifest.get("variants")
    if not isinstance(variants_raw, dict) or variant_name not in variants_raw:
        raise ValueError(f"Variant '{variant_name}' not found in bundle '{bundle_name}'.")
    validate_safe_name(variant_name, "variant name")
    variants = cast(dict[str, Any], variants_raw)
    defaults = cast(dict[str, Any], manifest.get("defaults", {}))
    merged = merge_dicts(defaults, cast(dict[str, Any], variants[variant_name]))
    merged.setdefault("name", f"{bundle_name}_{variant_name}")
    merged["name"] = validate_safe_name(str(merged["name"]), "variant preset name")
    return PolyCatPresetSkin(merged, output_slug=f"{bundle_name}_{variant_name}")
