"""Typed dimension specification loader for dome, cylindrical/donut, and clamshell 3D paper squishies."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from ..page import PageSpec

SquishyMode = Literal["dome", "cylinder", "clamshell"]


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
class SquishyCylinderSpec:
    diameter_mm: float
    height_mm: float
    hole_diameter_mm: float = 0.0
    optional_hole_diameter_mm: float = 0.0

    @property
    def radius_mm(self) -> float:
        return self.diameter_mm / 2.0

    @property
    def outer_circumference_mm(self) -> float:
        return math.pi * self.diameter_mm


@dataclass(frozen=True)
class SquishyPrintSpec:
    bleed_mm: float
    ruler_mm: float
    cut_stroke_mm: float
    fold_stroke_mm: float
    guide_stroke_mm: float


@dataclass(frozen=True)
class SquishyClamshellSpec:
    diameter_mm: float
    height_mm: float
    side_count: int = 8
    flap_depth_mm: float = 17.5
    flap_taper_deg: float = 3.0
    flap_bulge_mm: float = 0.0

    @property
    def radius_mm(self) -> float:
        return self.diameter_mm / 2.0

    @property
    def apothem_mm(self) -> float:
        return self.radius_mm * math.cos(math.pi / self.side_count)

    @property
    def chord_mm(self) -> float:
        return self.diameter_mm * math.sin(math.pi / self.side_count)

    @property
    def overlap_mm(self) -> float:
        return 2.0 * self.flap_depth_mm - self.height_mm


@dataclass(frozen=True)
class SquishySpec:
    name: str
    description: str
    page: PageSpec
    paper: SquishyPaperSpec
    shape: SquishyShapeSpec
    print: SquishyPrintSpec
    mode: SquishyMode = "dome"
    cylinder: SquishyCylinderSpec | None = None
    clamshell: SquishyClamshellSpec | None = None


def _require_mapping(data: dict[str, Any], key: str) -> dict[str, Any]:
    val = data.get(key)
    if not isinstance(val, dict):
        raise TypeError(f"Squishy spec missing object field '{key}'.")
    return cast(dict[str, Any], val)


def _require_int(data: dict[str, Any], key: str, label: str) -> int:
    val = data[key]
    if isinstance(val, bool) or not isinstance(val, int):
        raise TypeError(f"{label} must be an integer, got {val!r}.")
    return val


def _placeholder_shape(count: int, diameter_mm: float) -> SquishyShapeSpec:
    # Keep dome placeholder fields valid so shared callers see non-degenerate defaults.
    return SquishyShapeSpec(
        petal_count=count,
        cap_diameter_mm=diameter_mm,
        flat_diameter_mm=max(1.0, diameter_mm * 0.7),
        skirt_mm=0.0,
        rim_guide_mm=0.0,
    )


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

    mode_raw = shape_raw.get("mode", "dome")
    if not isinstance(mode_raw, str) or mode_raw not in ("dome", "cylinder", "clamshell"):
        raise ValueError(f"Unsupported squishy shape.mode '{mode_raw}' (expected 'dome', 'cylinder', or 'clamshell').")

    gsm = _require_int(paper_raw, "gsm", "paper.gsm")
    page = PageSpec(
        width_mm=float(page_raw["width_mm"]),
        height_mm=float(page_raw["height_mm"]),
        safe_margin_mm=float(page_raw["safe_margin_mm"]),
    )
    paper = SquishyPaperSpec(gsm=gsm, thickness_mm=float(paper_raw["thickness_mm"]))
    pr = SquishyPrintSpec(
        bleed_mm=float(print_raw["bleed_mm"]),
        ruler_mm=float(print_raw["ruler_mm"]),
        cut_stroke_mm=float(print_raw["cut_stroke_mm"]),
        fold_stroke_mm=float(print_raw["fold_stroke_mm"]),
        guide_stroke_mm=float(print_raw["guide_stroke_mm"]),
    )

    if mode_raw == "clamshell":
        side_count = _require_int(shape_raw, "side_count", "shape.side_count") if "side_count" in shape_raw else 8
        cs = SquishyClamshellSpec(
            diameter_mm=float(shape_raw["diameter_mm"]),
            height_mm=float(shape_raw["height_mm"]),
            side_count=side_count,
            flap_depth_mm=float(shape_raw.get("flap_depth_mm", 17.5)),
            flap_taper_deg=float(shape_raw.get("flap_taper_deg", 3.0)),
            flap_bulge_mm=float(shape_raw.get("flap_bulge_mm", 0.0)),
        )
        return SquishySpec(
            name=str(raw["name"]),
            description=str(raw.get("description", "")),
            page=page,
            paper=paper,
            shape=_placeholder_shape(side_count, cs.diameter_mm),
            print=pr,
            mode="clamshell",
            cylinder=None,
            clamshell=cs,
        )

    if mode_raw == "cylinder":
        cyl = SquishyCylinderSpec(
            diameter_mm=float(shape_raw["diameter_mm"]),
            height_mm=float(shape_raw["height_mm"]),
            hole_diameter_mm=float(shape_raw.get("hole_diameter_mm", 0.0)),
            optional_hole_diameter_mm=float(shape_raw.get("optional_hole_diameter_mm", 0.0)),
        )
        return SquishySpec(
            name=str(raw["name"]),
            description=str(raw.get("description", "")),
            page=page,
            paper=paper,
            shape=_placeholder_shape(8, cyl.diameter_mm),
            print=pr,
            mode="cylinder",
            cylinder=cyl,
        )

    petal_count = _require_int(shape_raw, "petal_count", "shape.petal_count")
    shape = SquishyShapeSpec(
        petal_count=petal_count,
        cap_diameter_mm=float(shape_raw["cap_diameter_mm"]),
        flat_diameter_mm=float(shape_raw["flat_diameter_mm"]),
        skirt_mm=float(shape_raw["skirt_mm"]),
        rim_guide_mm=float(shape_raw["rim_guide_mm"]),
    )
    return SquishySpec(
        name=str(raw["name"]),
        description=str(raw.get("description", "")),
        page=page,
        paper=paper,
        shape=shape,
        print=pr,
        mode="dome",
        cylinder=None,
    )
