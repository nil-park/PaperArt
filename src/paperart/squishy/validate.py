"""Geometric closure and A4 layout invariant checks for round two-half paper squishies."""

from __future__ import annotations

import math

from ..net import (
    BBox,
    ValidationReport,
    bbox,
    check_bbox_in_page,
    check_outer_simple,
    rects_overlap,
)
from ..svg import Point
from .geometry import polyline_length, total_petal_rim_length_mm
from .layout import SquishySheetBundle
from .spec import SquishySpec

MIN_PART_GAP_MM = 2.0


def _circle_bbox(center: Point, radius: float) -> BBox:
    cx, cy = center
    return (cx - radius, cy - radius, cx + radius, cy + radius)


def validate_spec(spec: SquishySpec) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    sh = spec.shape

    if spec.paper.gsm <= 0 or not math.isfinite(spec.paper.thickness_mm) or spec.paper.thickness_mm <= 0.0:
        errors.append("Paper gsm and thickness_mm must be finite and > 0.")
    if sh.petal_count < 4:
        errors.append(f"shape.petal_count ({sh.petal_count}) must be >= 4.")
    if (
        not math.isfinite(sh.cap_diameter_mm)
        or not math.isfinite(sh.flat_diameter_mm)
        or sh.cap_diameter_mm <= 0.0
        or sh.flat_diameter_mm <= 0.0
    ):
        errors.append("cap_diameter_mm and flat_diameter_mm must be finite and > 0.")
    elif sh.flat_diameter_mm >= sh.cap_diameter_mm:
        errors.append(
            f"flat_diameter_mm ({sh.flat_diameter_mm:g}) must be smaller than cap_diameter_mm ({sh.cap_diameter_mm:g})."
        )
    if not math.isfinite(sh.skirt_mm) or sh.skirt_mm < 0.0:
        errors.append(f"skirt_mm ({sh.skirt_mm:g}) must be finite and >= 0.")
    if not math.isfinite(sh.rim_guide_mm) or sh.rim_guide_mm < 0.0 or sh.rim_guide_mm >= sh.cap_radius_mm:
        errors.append(f"rim_guide_mm ({sh.rim_guide_mm:g}) must be in [0, {sh.cap_radius_mm:g}).")
    if not math.isfinite(spec.print.bleed_mm) or spec.print.bleed_mm < 0.0:
        errors.append(f"print.bleed_mm ({spec.print.bleed_mm:g}) must be finite and >= 0.")
    if not errors and sh.outer_radius_mm * 2.0 > spec.page.height_mm - 2.0 * spec.page.safe_margin_mm:
        errors.append(
            f"Shell outer diameter ({sh.outer_radius_mm * 2.0:.1f} mm) exceeds usable page height "
            f"({spec.page.height_mm - 2.0 * spec.page.safe_margin_mm:.1f} mm)."
        )

    return ValidationReport(errors=errors, warnings=warnings)


def circle_intersects_bbox(center: Point, radius: float, box: BBox) -> bool:
    cx, cy = center
    closest_x = max(box[0], min(cx, box[2]))
    closest_y = max(box[1], min(cy, box[3]))
    return math.hypot(cx - closest_x, cy - closest_y) < radius


def validate_layout(bundle: SquishySheetBundle) -> ValidationReport:
    report = validate_spec(bundle.spec)
    errors = list(report.errors)
    warnings = list(report.warnings)
    if errors:
        return ValidationReport(errors=errors, warnings=warnings)

    if bundle.bleed_mm < 0.0:
        errors.append(f"Effective bleed ({bundle.bleed_mm:.2f} mm) must be >= 0.")
        return ValidationReport(errors=errors, warnings=warnings)

    sh = bundle.spec.shape
    pad = bundle.bleed_mm
    parts: list[tuple[str, Point, float]] = [
        ("shell_top", bundle.shell_top.center, bundle.shell_top.outer_radius_mm + pad),
        ("shell_bottom", bundle.shell_bottom.center, bundle.shell_bottom.outer_radius_mm + pad),
        ("cap_top", bundle.cap_top.center, bundle.cap_top.radius_mm + pad),
        ("cap_bottom", bundle.cap_bottom.center, bundle.cap_bottom.radius_mm + pad),
    ]

    for name, shell in (("shell_top", bundle.shell_top), ("shell_bottom", bundle.shell_bottom)):
        check_outer_simple(name, shell.outer_contour, errors)
        check_outer_simple(f"{name}_bleed", shell.bleed_contour, errors)
        check_bbox_in_page(name, bbox(shell.bleed_contour), bundle.spec.page, errors)

        rim_total = total_petal_rim_length_mm(shell)
        cap_circ = sh.cap_circumference_mm
        if abs(rim_total - cap_circ) > 0.15:
            errors.append(
                f"{name}: petal rim total ({rim_total:.3f} mm) diverges from cap circumference ({cap_circ:.3f} mm)."
            )
        petals = shell.petals
        for idx, petal in enumerate(petals):
            next_petal = petals[(idx + 1) % len(petals)]
            len_right = polyline_length(petal.right_edge)
            len_left = polyline_length(next_petal.left_edge)
            if abs(len_right - len_left) > 1e-4:
                errors.append(
                    f"{name}: seam mismatch between petal {idx + 1} right ({len_right:.4f}) "
                    f"and petal {(idx + 1) % len(petals) + 1} left ({len_left:.4f})."
                )

    for cap in (bundle.cap_top, bundle.cap_bottom):
        check_bbox_in_page(cap.part_id, _circle_bbox(cap.center, cap.radius_mm + pad), bundle.spec.page, errors)

    for i in range(len(parts)):
        na, ca, ra = parts[i]
        for j in range(i + 1, len(parts)):
            nb, cb, rb = parts[j]
            dist = math.hypot(ca[0] - cb[0], ca[1] - cb[1])
            gap = dist - (ra + rb)
            if gap < MIN_PART_GAP_MM:
                errors.append(f"Layout overlap/too close between '{na}' and '{nb}' (clearance {gap:.2f} mm).")

    for rname, rbox in bundle.reserved:
        check_bbox_in_page(rname, rbox, bundle.spec.page, errors)
        for pname, pcenter, pradius in parts:
            if circle_intersects_bbox(pcenter, pradius + 1.0, rbox):
                errors.append(f"Layout overlap/too close between '{pname}' and '{rname}'.")

    for i in range(len(bundle.reserved)):
        for j in range(i + 1, len(bundle.reserved)):
            na, ba = bundle.reserved[i]
            nb, bb = bundle.reserved[j]
            if rects_overlap(ba, bb):
                errors.append(f"Layout overlap between '{na}' and '{nb}'.")

    return ValidationReport(errors=errors, warnings=warnings)
