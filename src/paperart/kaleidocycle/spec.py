"""Typed specification model for the 6-tetrahedron hexa-kaleidocycle."""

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
class RingSpec:
    edge_mm: float
    width_ratio: float
    theta0_deg: float = -90.0

    @property
    def col_width_mm(self) -> float:
        return self.edge_mm * self.width_ratio

    @property
    def lateral_edge_mm(self) -> float:
        return math.hypot(self.col_width_mm, self.edge_mm / 2.0)

    @property
    def midpoint_dist_mm(self) -> float:
        w = self.col_width_mm
        half_a = self.edge_mm / 2.0
        if w <= half_a:
            return 0.0
        return math.sqrt(w * w - half_a * half_a)

    @property
    def inner_radius_mm(self) -> float:
        return self.midpoint_dist_mm / math.sqrt(3.0) - self.edge_mm / 2.0

    @property
    def outer_radius_mm(self) -> float:
        return self.inner_radius_mm + self.edge_mm

    @property
    def side_radius_mm(self) -> float:
        return 2.0 * self.midpoint_dist_mm / math.sqrt(3.0)

    @property
    def image_radius_mm(self) -> float:
        return max(self.outer_radius_mm, self.side_radius_mm)

    @property
    def net_width_mm(self) -> float:
        return 6.0 * self.col_width_mm

    @property
    def net_height_mm(self) -> float:
        return 2.5 * self.edge_mm


@dataclass(frozen=True)
class TabSpec:
    tube_hinge_gap_mm: float
    end_tab_depth_mm: float
    end_tab_taper_mm: float


@dataclass(frozen=True)
class PrintSpec:
    bleed_mm: float
    ruler_mm: float
    cut_stroke_mm: float
    fold_stroke_mm: float
    guide_stroke_mm: float


@dataclass(frozen=True)
class KaleidocycleSpec:
    name: str
    description: str
    page: PageSpec
    paper: PaperSpec
    ring: RingSpec
    tabs: TabSpec
    print: PrintSpec


def load_spec(path: str | Path) -> KaleidocycleSpec:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return KaleidocycleSpec(
        name=data["name"],
        description=data.get("description", ""),
        page=PageSpec(**data["page"]),
        paper=PaperSpec(**data["paper"]),
        ring=RingSpec(**data["ring"]),
        tabs=TabSpec(**data["tabs"]),
        print=PrintSpec(**data["print"]),
    )
