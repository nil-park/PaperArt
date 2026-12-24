"""Typed specification model loaded from JSON (single source of truth)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PageSpec:
    width_mm: float
    height_mm: float
    safe_margin_mm: float


@dataclass(frozen=True)
class PaperSpec:
    gsm: int
    thickness_mm: float


@dataclass(frozen=True)
class KeycapSpec:
    width_mm: float
    height_mm: float
    tab_depth_mm: float
    tab_taper_mm: float

    @property
    def net_span_mm(self) -> float:
        """Outer bounding square width/height of one pinwheel keycap net."""
        return self.width_mm + 2.0 * self.height_mm


@dataclass(frozen=True)
class BaseSpec:
    count: int
    hole_mm: float
    hole_gap_mm: float
    margin_left_mm: float
    margin_right_mm: float
    margin_top_mm: float
    margin_bottom_mm: float
    height_mm: float
    bottom_tab_depth_mm: float
    bottom_tab_taper_mm: float
    corner_tab_depth_mm: float
    corner_tab_taper_mm: float

    @property
    def width_mm(self) -> float:
        return (
            self.margin_left_mm
            + self.count * self.hole_mm
            + (self.count - 1) * self.hole_gap_mm
            + self.margin_right_mm
        )

    @property
    def depth_mm(self) -> float:
        return self.margin_top_mm + self.hole_mm + self.margin_bottom_mm

    @property
    def net_width_mm(self) -> float:
        return self.width_mm + 2.0 * self.height_mm + 2.0 * self.bottom_tab_depth_mm

    @property
    def net_height_mm(self) -> float:
        return 2.0 * self.depth_mm + 2.0 * self.height_mm + self.bottom_tab_depth_mm


@dataclass(frozen=True)
class SpringSpec:
    width_mm: float
    cells: int
    target_rest_min_mm: float
    target_rest_max_mm: float

    @property
    def length_mm(self) -> float:
        return self.width_mm * self.cells

    @property
    def fold_layers(self) -> int:
        """Paper layers in a fully compressed L-interlock stack (both strips)."""
        return 2 * self.cells


@dataclass(frozen=True)
class PrintSpec:
    bleed_mm: float
    ruler_mm: float
    cut_stroke_mm: float
    fold_stroke_mm: float
    guide_stroke_mm: float


@dataclass(frozen=True)
class ClickerSpec:
    name: str
    description: str
    page: PageSpec
    paper: PaperSpec
    keycap: KeycapSpec
    base: BaseSpec
    spring: SpringSpec
    print: PrintSpec

    @property
    def clearance_per_side_mm(self) -> float:
        return (self.base.hole_mm - self.keycap.width_mm) / 2.0


def load_spec(path: str | Path) -> ClickerSpec:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return ClickerSpec(
        name=data["name"],
        description=data.get("description", ""),
        page=PageSpec(**data["page"]),
        paper=PaperSpec(**data["paper"]),
        keycap=KeycapSpec(**data["keycap"]),
        base=BaseSpec(**data["base"]),
        spring=SpringSpec(**data["spring"]),
        print=PrintSpec(**data["print"]),
    )
