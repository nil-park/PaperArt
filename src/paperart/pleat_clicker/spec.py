"""Typed specification model for the 1-key pleated cotton clicker."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from ..page import PageSpec


@dataclass(frozen=True)
class PaperSpec:
    gsm: int
    thickness_mm: float


@dataclass(frozen=True)
class PleatKeycapSpec:
    width_mm: float
    upper_wall_mm: float
    rest_shoulder_height_mm: float
    travel_mm: float
    pleat_segment_mm: float
    floor_tab_depth_mm: float
    floor_tab_taper_mm: float
    upper_corner_tab_depth_mm: float
    upper_corner_tab_taper_mm: float

    @property
    def rest_top_height_mm(self) -> float:
        return self.rest_shoulder_height_mm + self.upper_wall_mm

    @property
    def max_shoulder_height_mm(self) -> float:
        return 2.0 * self.pleat_segment_mm

    @property
    def arm_length_mm(self) -> float:
        return self.upper_wall_mm + 2.0 * self.pleat_segment_mm + self.floor_tab_depth_mm

    @property
    def net_span_mm(self) -> float:
        return self.width_mm + 2.0 * self.arm_length_mm

    def knee_protrusion_mm(self, shoulder_height_mm: float) -> float:
        half_h = shoulder_height_mm / 2.0
        if half_h >= self.pleat_segment_mm:
            return 0.0
        return math.sqrt(self.pleat_segment_mm**2 - half_h**2)


@dataclass(frozen=True)
class PleatHousingSpec:
    hole_mm: float
    rim_mm: float
    height_mm: float
    tab_depth_mm: float
    tab_taper_mm: float
    lid_front_tab_inset_mm: float
    lid_side_tab_inset_mm: float

    @property
    def width_mm(self) -> float:
        return self.hole_mm + 2.0 * self.rim_mm

    @property
    def net_width_mm(self) -> float:
        return self.tab_depth_mm + self.width_mm + self.height_mm + self.width_mm + self.height_mm

    @property
    def net_height_mm(self) -> float:
        return self.width_mm + 2.0 * self.height_mm


@dataclass(frozen=True)
class StiffenerSpec:
    size_mm: float
    count: int


@dataclass(frozen=True)
class PleatSpringSpec:
    width_mm: float
    cell_pitch_mm: float
    cells: int
    count: int

    @property
    def length_mm(self) -> float:
        return self.cells * self.cell_pitch_mm

    @property
    def active_cells(self) -> int:
        return self.cells - 2


@dataclass(frozen=True)
class PrintSpec:
    bleed_mm: float
    ruler_mm: float
    cut_stroke_mm: float
    fold_stroke_mm: float
    guide_stroke_mm: float


@dataclass(frozen=True)
class WallWingSpec:
    anchor_height_mm: float
    bottom_hole_mm: float


@dataclass(frozen=True)
class PleatClickerSpec:
    name: str
    description: str
    page: PageSpec
    paper: PaperSpec
    keycap: PleatKeycapSpec
    housing: PleatHousingSpec
    print: PrintSpec
    stiffener: StiffenerSpec | None = None
    spring: PleatSpringSpec | None = None
    wall_wing: WallWingSpec | None = None

    @property
    def clearance_per_side_mm(self) -> float:
        return (self.housing.hole_mm - self.keycap.width_mm) / 2.0

    @property
    def rest_protrusion_mm(self) -> float:
        return self.keycap.rest_top_height_mm - self.housing.height_mm

    @property
    def pocket_width_mm(self) -> float:
        return (self.housing.width_mm - self.keycap.width_mm) / 2.0

    @property
    def pressed_shoulder_height_mm(self) -> float:
        return self.keycap.rest_shoulder_height_mm - self.keycap.travel_mm

    @property
    def wall_wing_natural_stop_mm(self) -> float | None:
        if self.wall_wing is None:
            return None
        wing_len = self.keycap.max_shoulder_height_mm
        pocket = self.pocket_width_mm
        if wing_len <= pocket:
            return None
        return self.wall_wing.anchor_height_mm + math.sqrt(wing_len**2 - pocket**2)

    def wall_wing_knee_pos_mm(self, shoulder_height_mm: float) -> tuple[float, float] | None:
        if self.wall_wing is None:
            return None
        seg = self.keycap.pleat_segment_mm
        pocket = self.pocket_width_mm
        dy = shoulder_height_mm - self.wall_wing.anchor_height_mm
        dist = math.hypot(pocket, dy)
        half = dist / 2.0
        if dist == 0.0 or half >= seg:
            return None
        h = math.sqrt(seg**2 - half**2)
        hw = self.housing.width_mm / 2.0
        kw = self.keycap.width_mm / 2.0
        kx = (hw + kw) / 2.0 + h * (dy / dist)
        ky = (self.wall_wing.anchor_height_mm + shoulder_height_mm) / 2.0 + h * (pocket / dist)
        return (kx, ky)


def load_spec(path: str | Path) -> PleatClickerSpec:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    stiffener_raw = data.get("stiffener")
    spring_raw = data.get("spring")
    wall_wing_raw = data.get("wall_wing")
    return PleatClickerSpec(
        name=data["name"],
        description=data.get("description", ""),
        page=PageSpec(**data["page"]),
        paper=PaperSpec(**data["paper"]),
        keycap=PleatKeycapSpec(**data["keycap"]),
        housing=PleatHousingSpec(**data["housing"]),
        print=PrintSpec(**data["print"]),
        stiffener=StiffenerSpec(**stiffener_raw) if stiffener_raw is not None else None,
        spring=PleatSpringSpec(**spring_raw) if spring_raw is not None else None,
        wall_wing=WallWingSpec(**wall_wing_raw) if wall_wing_raw is not None else None,
    )
