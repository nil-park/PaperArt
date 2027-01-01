"""Typed dimension specification loader for two-half round 3D paper squishies."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from ..page import PageSpec


@dataclass(frozen=True)
class SquishyPaperSpec:
    gsm: int
    thickness_mm: float


@dataclass(frozen=True)
class SquishyShapeSpec:
    petal_count: int
    cap_diameter_mm: float
    flat_diameter_mm: float
    skirt_mm: float
    rim_guide_mm: float

    @property
    def cap_radius_mm(self) -> float:
        return self.cap_diameter_mm / 2.0

    @property
    def flat_radius_mm(self) -> float:
        return self.flat_diameter_mm / 2.0

    @property
    def fillet_radius_mm(self) -> float:
        return self.cap_radius_mm - self.flat_radius_mm

    @property
    def shoulder_end_mm(self) -> float:
        return self.flat_radius_mm + 0.5 * math.pi * self.fillet_radius_mm

    @property
    def outer_radius_mm(self) -> float:
        return self.shoulder_end_mm + self.skirt_mm

    @property
    def dome_height_mm(self) -> float:
        return self.fillet_radius_mm + self.skirt_mm

    @property
    def cap_circumference_mm(self) -> float:
        return 2.0 * math.pi * self.cap_radius_mm


@dataclass(frozen=True)
class SquishyPrintSpec:
    bleed_mm: float
    ruler_mm: float
    cut_stroke_mm: float
    fold_stroke_mm: float
    guide_stroke_mm: float


@dataclass(frozen=True)
class SquishySpec:
    name: str
    description: str
    page: PageSpec
    paper: SquishyPaperSpec
    shape: SquishyShapeSpec
    print: SquishyPrintSpec


def _require_mapping(data: dict[str, Any], key: str) -> dict[str, Any]:
    val = data.get(key)
    if not isinstance(val, dict):
        raise TypeError(f"Squishy spec missing object field '{key}'.")
    return cast(dict[str, Any], val)


def load_spec(path: str | Path) -> SquishySpec:
    spec_path = Path(path).resolve()
    raw_obj = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(raw_obj, dict):
        raise TypeError(f"Squishy spec root must be a JSON object: {spec_path}")
    raw = cast(dict[str, Any], raw_obj)

    page_raw = _require_mapping(raw, "page")
    paper_raw = _require_mapping(raw, "paper")
    shape_raw = _require_mapping(raw, "shape")
    print_raw = _require_mapping(raw, "print")

    petal_raw = shape_raw["petal_count"]
    if isinstance(petal_raw, bool) or not isinstance(petal_raw, int):
        raise TypeError(f"shape.petal_count must be an integer, got {petal_raw!r}.")
    gsm_raw = paper_raw["gsm"]
    if isinstance(gsm_raw, bool) or not isinstance(gsm_raw, int):
        raise TypeError(f"paper.gsm must be an integer, got {gsm_raw!r}.")

    return SquishySpec(
        name=str(raw["name"]),
        description=str(raw.get("description", "")),
        page=PageSpec(
            width_mm=float(page_raw["width_mm"]),
            height_mm=float(page_raw["height_mm"]),
            safe_margin_mm=float(page_raw["safe_margin_mm"]),
        ),
        paper=SquishyPaperSpec(
            gsm=gsm_raw,
            thickness_mm=float(paper_raw["thickness_mm"]),
        ),
        shape=SquishyShapeSpec(
            petal_count=petal_raw,
            cap_diameter_mm=float(shape_raw["cap_diameter_mm"]),
            flat_diameter_mm=float(shape_raw["flat_diameter_mm"]),
            skirt_mm=float(shape_raw["skirt_mm"]),
            rim_guide_mm=float(shape_raw["rim_guide_mm"]),
        ),
        print=SquishyPrintSpec(
            bleed_mm=float(print_raw["bleed_mm"]),
            ruler_mm=float(print_raw["ruler_mm"]),
            cut_stroke_mm=float(print_raw["cut_stroke_mm"]),
            fold_stroke_mm=float(print_raw["fold_stroke_mm"]),
            guide_stroke_mm=float(print_raw["guide_stroke_mm"]),
        ),
    )
