"""Geometric, kinematic, seam-continuity, and layout invariant checks for the hexa-kaleidocycle."""

from __future__ import annotations

import math

from ..net import (
    BBox,
    ValidationReport,
    bbox,
    check_bbox_in_page,
    check_outer_simple,
    check_tabs_disjoint,
    rects_overlap,
)
from ..svg import Point
from .geometry import KaleidocycleNet, apply_affine, compute_min_inner_radius
from .spec import KaleidocycleSpec


def _expand(box: BBox, pad: float) -> BBox:
    if pad <= 0.0:
        return box
    return (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)


def _signed_area(pts: tuple[Point, Point, Point]) -> float:
    (x0, y0), (x1, y1), (x2, y2) = pts
    return 0.5 * ((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0))


def _point_in_or_on_tri(pt: Point, tri: tuple[Point, Point, Point], eps: float = 1e-4) -> bool:
    (px, py) = pt
    (x0, y0), (x1, y1), (x2, y2) = tri
    d0 = (px - x1) * (y0 - y1) - (x0 - x1) * (py - y1)
    d1 = (px - x2) * (y1 - y2) - (x1 - x2) * (py - y2)
    d2 = (px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)
    has_neg = (d0 < -eps) or (d1 < -eps) or (d2 < -eps)
    has_pos = (d0 > eps) or (d1 > eps) or (d2 > eps)
    if not (has_neg and has_pos):
        return True
    for i in range(3):
        a = tri[i]
        b = tri[(i + 1) % 3]
        abx, aby = b[0] - a[0], b[1] - a[1]
        ab2 = abx * abx + aby * aby
        if ab2 == 0.0:
            continue
        t = max(0.0, min(1.0, ((px - a[0]) * abx + (py - a[1]) * aby) / ab2))
        if math.hypot(px - (a[0] + t * abx), py - (a[1] + t * aby)) <= eps:
            return True
    return False


def validate_spec(spec: KaleidocycleSpec) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    r = spec.ring
    t = spec.tabs

    if r.edge_mm <= 0.0 or r.width_ratio <= 0.0:
        errors.append("Ring edge_mm and width_ratio must be > 0.")
        return ValidationReport(errors=errors, warnings=warnings)
    if r.col_width_mm <= r.edge_mm / 2.0:
        errors.append(
            f"Column width ({r.col_width_mm:.2f} mm) must exceed edge_mm/2 ({r.edge_mm / 2.0:.2f} mm) "
            "to form a non-degenerate disphenoid."
        )
        return ValidationReport(errors=errors, warnings=warnings)

    min_r = compute_min_inner_radius(spec, steps=360)
    if min_r < -1e-6:
        errors.append(
            f"Ring self-intersects at the center during rotation (min inner radius {min_r:.2f} mm < 0; "
            "use width_ratio >= 1.0)."
        )
    elif min_r < 0.5:
        warnings.append(
            f"Center clearance is tight (min inner radius {min_r:.2f} mm); consider width_ratio ~1.05 for paper thickness."
        )

    w = r.col_width_mm
    a = r.edge_mm
    if t.tube_hinge_gap_mm < 0.0 or t.tube_hinge_gap_mm >= 0.25 * w:
        errors.append(f"tube_hinge_gap_mm ({t.tube_hinge_gap_mm:g}) must be in [0, {0.25 * w:.2f}).")
    min_end_taper = t.end_tab_depth_mm * (0.5 * a) / w
    if t.end_tab_depth_mm <= 0.0 or t.end_tab_depth_mm >= w:
        errors.append(f"end_tab_depth_mm ({t.end_tab_depth_mm:g}) must be in (0, col_width={w:.2f}).")
    if t.end_tab_taper_mm < min_end_taper:
        errors.append(
            f"end_tab_taper_mm ({t.end_tab_taper_mm:g}) must be >= {min_end_taper:.2f} mm to fit inside target triangle."
        )
    if 2.0 * t.end_tab_taper_mm >= a:
        errors.append(f"end_tab_taper_mm (2×{t.end_tab_taper_mm:g}) eliminates end tab tip ({a:g}).")

    usable_w = spec.page.width_mm - 2.0 * spec.page.safe_margin_mm
    usable_h = spec.page.height_mm - 2.0 * spec.page.safe_margin_mm
    if r.net_width_mm + t.end_tab_depth_mm > usable_w:
        errors.append(
            f"Net width + end tab ({r.net_width_mm + t.end_tab_depth_mm:.1f} mm) exceeds usable A4 width ({usable_w:.1f} mm)."
        )
    if r.net_height_mm > usable_h:
        errors.append(f"Net height ({r.net_height_mm:.1f} mm) exceeds usable A4 height ({usable_h:.1f} mm).")

    return ValidationReport(errors=errors, warnings=warnings)


def validate_layout(
    spec: KaleidocycleSpec,
    net: KaleidocycleNet,
    *,
    reserved: tuple[tuple[str, BBox], ...] = (),
    bleed: float | None = None,
) -> ValidationReport:
    report = validate_spec(spec)
    errors = list(report.errors)
    warnings = list(report.warnings)

    eff_bleed = spec.print.bleed_mm if bleed is None else bleed
    if eff_bleed < 0.0:
        errors.append(f"Bleed ({eff_bleed:.2f} mm) must be non-negative.")
    pad = max(0.0, eff_bleed)

    check_outer_simple("kaleidocycle", net.outer_contour, errors)
    check_tabs_disjoint("kaleidocycle", net.tabs, errors)
    net_bx = _expand(bbox(net.outer_contour), pad)
    check_bbox_in_page("kaleidocycle", net_bx, spec.page, errors)

    for rname, rbox in reserved:
        if "ruler" in rname:
            check_bbox_in_page(rname, rbox, spec.page, errors)
        if rects_overlap(net_bx, rbox):
            errors.append(f"kaleidocycle overlaps {rname}.")
    for i in range(len(reserved)):
        for j in range(i + 1, len(reserved)):
            if rects_overlap(reserved[i][1], reserved[j][1]):
                errors.append(f"{reserved[i][0]} overlaps {reserved[j][0]}.")

    if len(net.triangles) != 24:
        errors.append(f"Expected 24 net triangles, got {len(net.triangles)}.")
    if len(net.mountain_diagonals) != 8:
        errors.append(f"Expected 8 diagonal mountain creases, got {len(net.mountain_diagonals)}.")
    if len(net.hinge_verticals) != 6:
        errors.append(f"Expected 6 vertical hinge creases (5 internal + 1 end seam), got {len(net.hinge_verticals)}.")
    if len(net.tabs) != 8:
        errors.append(f"Expected 8 glue tabs (6 tube + 2 end), got {len(net.tabs)}.")

    seen_by_band: list[dict[tuple[int, int], Point]] = [{}, {}, {}, {}]
    for tri in net.triangles:
        if abs(_signed_area(tri.points_2d)) < 1e-6:
            errors.append(f"Zero-area triangle at band={tri.band} axis={tri.axis_col} side={tri.side}.")
        for src_pt, dst_pt in zip(tri.image_pts, tri.points_2d, strict=True):
            mapped = apply_affine(tri.image_to_sheet, src_pt)
            if math.hypot(mapped[0] - dst_pt[0], mapped[1] - dst_pt[1]) > 1e-5:
                errors.append(
                    f"Affine inverse projection mismatch at band={tri.band} axis={tri.axis_col} side={tri.side}."
                )
        r_top = math.hypot(*tri.image_pts[0])
        r_bot = math.hypot(*tri.image_pts[1])
        if abs(r_top - spec.ring.inner_radius_mm) > 1e-4 or abs(r_bot - spec.ring.outer_radius_mm) > 1e-4:
            errors.append(f"Band {tri.band} axis={tri.axis_col} side={tri.side} radii do not match ring spec.")
        shared_key = tri.mesh_ids[2]
        prev = seen_by_band[tri.band].get(shared_key)
        if prev is not None and math.hypot(prev[0] - tri.image_pts[2][0], prev[1] - tri.image_pts[2][1]) > 1e-4:
            errors.append(f"Seam discontinuity at band={tri.band} vertex={shared_key}.")
        seen_by_band[tri.band][shared_key] = tri.image_pts[2]

    for check in net.folded_checks:
        for pt in check.folded_pts:
            if not _point_in_or_on_tri(pt, check.target_tri):
                errors.append(
                    f"Folded tab {check.label} vertex ({pt[0]:.2f}, {pt[1]:.2f}) falls outside {check.target_name}."
                )

    return ValidationReport(errors=errors, warnings=warnings)
