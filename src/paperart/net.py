"""Shared net geometry primitives and polygon validation helpers (mm)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .assets import Side
from .page import PageSpec
from .svg import Point, fmt

Segment = tuple[Point, Point]
BBox = tuple[float, float, float, float]


@dataclass(frozen=True)
class TabPoly:
    code: str
    kind: str
    points: tuple[Point, ...]
    label_pos: Point
    label: str


@dataclass(frozen=True)
class PanelPlacement:
    part: str
    index: int | None
    side: Side | None
    width: float
    height: float
    transform: str
    clip_x: float
    clip_y: float
    clip_w: float
    clip_h: float


@dataclass(frozen=True)
class ValidationReport:
    errors: list[str]
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors


def wall_transform(
    top_x: float,
    top_y: float,
    top_w: float,
    top_h: float,
    side: Side,
) -> tuple[str, float]:
    """Return (SVG transform, upright local width) for a wall panel.

    In the transformed local coordinate frame:
      - x runs left-to-right when viewing the folded wall from outside (top face up)
      - y=0 lies on the hinge touching the top face
      - y=wall_height lies on the bottom outer edge
    """
    if side == "N":
        return f"translate({fmt(top_x + top_w)} {fmt(top_y)}) rotate(180)", top_w
    if side == "S":
        return f"translate({fmt(top_x)} {fmt(top_y + top_h)})", top_w
    if side == "E":
        return f"translate({fmt(top_x + top_w)} {fmt(top_y + top_h)}) rotate(-90)", top_h
    if side == "W":
        return f"translate({fmt(top_x)} {fmt(top_y)}) rotate(90)", top_h
    raise ValueError(f"Unknown side: {side}")


def bbox(points: tuple[Point, ...] | list[Point]) -> BBox:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def rects_overlap(a: BBox, b: BBox, eps: float = 1e-6) -> bool:
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def on_segment(a: Point, b: Point, p: Point, eps: float = 1e-6) -> bool:
    return (
        min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps
        and min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps
    )


def proper_intersect(a1: Point, a2: Point, b1: Point, b2: Point, eps: float = 1e-6) -> bool:
    """Return True if two segments strictly cross each other (not touching at shared vertex)."""
    o1 = orient(a1, a2, b1)
    o2 = orient(a1, a2, b2)
    o3 = orient(b1, b2, a1)
    o4 = orient(b1, b2, a2)
    return (o1 * o2 < -eps) and (o3 * o4 < -eps)


def point_in_poly_strict(pt: Point, poly: tuple[Point, ...], eps: float = 1e-6) -> bool:
    """Ray-casting check excluding boundary points."""
    x, y = pt
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        if abs(orient(a, b, pt)) < eps and on_segment(a, b, pt, eps):
            return False
    inside = False
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            x_int = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_int:
                inside = not inside
    return inside


def centroid(poly: tuple[Point, ...]) -> Point:
    return (
        sum(p[0] for p in poly) / len(poly),
        sum(p[1] for p in poly) / len(poly),
    )


def check_outer_simple(name: str, outer: tuple[Point, ...], errors: list[str]) -> None:
    """Verify an outer cut contour has no self-intersections."""
    n = len(outer)
    for i in range(n):
        a1, a2 = outer[i], outer[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1, b2 = outer[j], outer[(j + 1) % n]
            if proper_intersect(a1, a2, b1, b2):
                errors.append(f"{name}: outer contour self-intersects between edges {i} and {j}")


def check_tabs_disjoint(name: str, tabs: Sequence[TabPoly], errors: list[str]) -> None:
    for i in range(len(tabs)):
        for j in range(i + 1, len(tabs)):
            pa, pb = tabs[i].points, tabs[j].points
            for k in range(len(pa)):
                for m in range(len(pb)):
                    if proper_intersect(pa[k], pa[(k + 1) % len(pa)], pb[m], pb[(m + 1) % len(pb)]):
                        errors.append(f"{name}: tabs {tabs[i].code} and {tabs[j].code} intersect")
            if point_in_poly_strict(centroid(pa), pb) or point_in_poly_strict(centroid(pb), pa):
                errors.append(f"{name}: tabs {tabs[i].code} and {tabs[j].code} overlap")


def check_bbox_in_page(name: str, box: BBox, page: PageSpec, errors: list[str]) -> None:
    min_x, min_y, max_x, max_y = box
    m = page.safe_margin_mm
    if min_x < m - 1e-6:
        errors.append(f"{name}: left edge {min_x:.2f} mm violates safe margin {m:.2f} mm")
    if min_y < m - 1e-6:
        errors.append(f"{name}: top edge {min_y:.2f} mm violates safe margin {m:.2f} mm")
    if max_x > page.width_mm - m + 1e-6:
        errors.append(f"{name}: right edge {max_x:.2f} mm exceeds {page.width_mm - m:.2f} mm")
    if max_y > page.height_mm - m + 1e-6:
        errors.append(f"{name}: bottom edge {max_y:.2f} mm exceeds {page.height_mm - m:.2f} mm")
