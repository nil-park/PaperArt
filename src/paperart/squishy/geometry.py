"""Developable radial-petal dome gore geometry for round two-half paper squishies."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..svg import Point
from .spec import SquishyShapeSpec

SHOULDER_SAMPLES = 12
SKIRT_SAMPLES = 2
RIM_SAMPLES = 8
CIRCLE_SAMPLES = 96


@dataclass(frozen=True)
class PetalContour:
    index: int
    center_angle_rad: float
    left_edge: tuple[Point, ...]
    rim_edge: tuple[Point, ...]
    right_edge: tuple[Point, ...]
    label_pos: Point


@dataclass(frozen=True)
class ShellGeometry:
    center: Point
    outer_contour: tuple[Point, ...]
    bleed_contour: tuple[Point, ...]
    petals: tuple[PetalContour, ...]
    flat_radius_mm: float
    outer_radius_mm: float


def _polar(center: Point, radius: float, angle_rad: float) -> Point:
    return (center[0] + radius * math.cos(angle_rad), center[1] + radius * math.sin(angle_rad))


def profile_point(shape: SquishyShapeSpec, s_mm: float) -> tuple[float, float]:
    """Return 3D cylindrical (rho, z) coordinates at meridian arc length s_mm from dome center."""
    r_flat = shape.flat_radius_mm
    r_fillet = shape.fillet_radius_mm
    s_shoulder = shape.shoulder_end_mm
    s_rim = shape.outer_radius_mm

    if s_mm <= r_flat:
        return s_mm, shape.dome_height_mm
    if s_mm <= s_shoulder:
        alpha = (s_mm - r_flat) / r_fillet
        return r_flat + r_fillet * math.sin(alpha), shape.skirt_mm + r_fillet * math.cos(alpha)
    return shape.cap_radius_mm, max(0.0, s_rim - s_mm)


def petal_half_angle_rad(shape: SquishyShapeSpec, r_mm: float) -> float:
    """Return exact petal half-angle so solid circumference at radius r equals 2*pi*rho(r)."""
    if r_mm <= 0.0:
        return math.pi / shape.petal_count
    rho, _ = profile_point(shape, r_mm)
    return (math.pi * rho) / (shape.petal_count * r_mm)


def radial_samples(shape: SquishyShapeSpec) -> tuple[float, ...]:
    """Sample meridian radii from flat fold circle through rounded shoulder and vertical skirt."""
    r_flat = shape.flat_radius_mm
    s_shoulder = shape.shoulder_end_mm
    s_rim = shape.outer_radius_mm

    radii = [r_flat + (s_shoulder - r_flat) * i / SHOULDER_SAMPLES for i in range(SHOULDER_SAMPLES + 1)]
    if shape.skirt_mm > 1e-6:
        radii.extend(s_shoulder + shape.skirt_mm * i / SKIRT_SAMPLES for i in range(1, SKIRT_SAMPLES + 1))
    else:
        radii[-1] = s_rim
    return tuple(radii)


def polyline_length(pts: tuple[Point, ...]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def build_shell_geometry(shape: SquishyShapeSpec, center: Point, bleed_mm: float = 0.0) -> ShellGeometry:
    """Construct exact cut contour, bleed-expanded artwork clip contour, and per-petal metadata."""
    n = shape.petal_count
    sector = 2.0 * math.pi / n
    half_sector = 0.5 * sector
    radii = radial_samples(shape)
    s_rim = shape.outer_radius_mm
    bleed = max(0.0, bleed_mm)
    outer_pts: list[Point] = []
    bleed_pts: list[Point] = []
    petals: list[PetalContour] = []

    label_r = shape.shoulder_end_mm + 0.5 * shape.skirt_mm if shape.skirt_mm >= 4.0 else shape.outer_radius_mm - 3.5

    for idx in range(n):
        center_ang = -0.5 * math.pi + idx * sector

        left_edge = tuple(_polar(center, r, center_ang - petal_half_angle_rad(shape, r)) for r in radii)
        rim_beta = petal_half_angle_rad(shape, s_rim)
        rim_edge = tuple(
            _polar(center, s_rim, center_ang - rim_beta + 2.0 * rim_beta * j / RIM_SAMPLES)
            for j in range(RIM_SAMPLES + 1)
        )
        right_edge = tuple(_polar(center, r, center_ang + petal_half_angle_rad(shape, r)) for r in reversed(radii))

        # Omit duplicated trailing vertex so the closed contour never repeats seam points.
        outer_pts.extend(left_edge[:-1])
        outer_pts.extend(rim_edge[:-1])
        outer_pts.extend(right_edge[:-1])

        def _bleed_half_angle(r_val: float) -> float:
            base = petal_half_angle_rad(shape, r_val)
            gap = max(0.0, half_sector - base)
            pad_ang = bleed / r_val if r_val > 1e-6 else 0.0
            # Keep bleed strictly within 45% of each wedge gap so neighbor bleed clips stay disjoint.
            return base + min(pad_ang, gap * 0.45)

        b_left = [_polar(center, r, center_ang - _bleed_half_angle(r)) for r in radii]
        b_tip_r = s_rim + bleed
        b_tip_ang = _bleed_half_angle(s_rim)
        b_rim = [
            _polar(center, b_tip_r, center_ang - b_tip_ang + 2.0 * b_tip_ang * j / RIM_SAMPLES)
            for j in range(RIM_SAMPLES + 1)
        ]
        b_right = [_polar(center, r, center_ang + _bleed_half_angle(r)) for r in reversed(radii)]
        bleed_pts.extend(b_left[:-1])
        bleed_pts.extend(b_rim[:-1])
        bleed_pts.extend(b_right[:-1])

        petals.append(
            PetalContour(
                index=idx,
                center_angle_rad=center_ang,
                left_edge=left_edge,
                rim_edge=rim_edge,
                right_edge=right_edge,
                label_pos=_polar(center, label_r, center_ang),
            )
        )

    return ShellGeometry(
        center=center,
        outer_contour=tuple(outer_pts),
        bleed_contour=tuple(bleed_pts),
        petals=tuple(petals),
        flat_radius_mm=shape.flat_radius_mm,
        outer_radius_mm=s_rim,
    )


def build_circle_points(center: Point, radius_mm: float, samples: int = CIRCLE_SAMPLES) -> tuple[Point, ...]:
    return tuple(_polar(center, radius_mm, 2.0 * math.pi * i / samples) for i in range(samples))


def total_petal_rim_length_mm(shell: ShellGeometry) -> float:
    return sum(polyline_length(p.rim_edge) for p in shell.petals)
