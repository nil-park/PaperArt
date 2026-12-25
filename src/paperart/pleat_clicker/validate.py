"""Geometric and kinematic invariant checks for the 1-key pleated cotton clicker."""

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
from .geometry import PleatHousingNet, PleatKeycapNet
from .spec import PleatClickerSpec

_KNEE_MARGIN_MM = 1.0


def _expand(box: BBox, pad: float) -> BBox:
    if pad <= 0:
        return box
    return (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)


def validate_spec(spec: PleatClickerSpec) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []

    k = spec.keycap
    h = spec.housing

    if k.width_mm <= 0 or k.upper_wall_mm <= 0 or k.pleat_segment_mm <= 0:
        errors.append("Keycap width, upper_wall, and pleat_segment must all be > 0.")
        return ValidationReport(errors=errors, warnings=warnings)
    if h.hole_mm <= 0 or h.rim_mm <= 0 or h.height_mm <= 0:
        errors.append("Housing hole, rim, and height must all be > 0.")
        return ValidationReport(errors=errors, warnings=warnings)

    # Vertical travel & pleat leg geometry
    if not (0.0 < k.travel_mm < k.rest_shoulder_height_mm < k.max_shoulder_height_mm):
        errors.append(
            f"Expected 0 < travel ({k.travel_mm:g}) < rest_shoulder_height ({k.rest_shoulder_height_mm:g}) "
            f"< 2*pleat_segment ({k.max_shoulder_height_mm:g})."
        )
    if k.max_shoulder_height_mm > h.height_mm + 1e-6:
        errors.append(
            f"Fully extended pleat height 2*pleat_segment ({k.max_shoulder_height_mm:g} mm) "
            f"exceeds housing height ({h.height_mm:g} mm); shoulder can rise above lid."
        )
    if k.rest_top_height_mm - k.travel_mm <= h.height_mm:
        errors.append(
            f"Pressed keycap top ({k.rest_top_height_mm - k.travel_mm:g} mm) does not stay proud of housing "
            f"({h.height_mm:g} mm)."
        )

    # Hole clearance
    clr = spec.clearance_per_side_mm
    if clr < 1.5 - 1e-6:
        errors.append(f"Hole clearance ({clr:.2f} mm/side) must be >= 1.5 mm.")

    # Side pocket clearance for flattened pleat leg (housing tabs wrap outside so interior is flush)
    pocket = spec.pocket_width_mm
    required_pocket = k.pleat_segment_mm + _KNEE_MARGIN_MM
    if required_pocket > pocket + 1e-6:
        errors.append(
            f"Flattened pleat leg ({k.pleat_segment_mm:g} mm + margin {_KNEE_MARGIN_MM:g}) "
            f"exceeds pocket width ({pocket:g} mm)."
        )

    # Lid swing clearance when closing over the resting keycap
    cap_protrusion = spec.rest_protrusion_mm
    swing_radius = h.rim_mm + h.hole_mm
    if cap_protrusion >= swing_radius:
        errors.append(
            f"Resting keycap protrusion ({cap_protrusion:g} mm) blocks lid swing radius ({swing_radius:g} mm)."
        )
    elif cap_protrusion > 0:
        horiz_reach = math.sqrt(swing_radius**2 - cap_protrusion**2)
        cap_far_edge = h.rim_mm + (h.hole_mm + k.width_mm) / 2.0
        if horiz_reach <= cap_far_edge:
            errors.append(
                f"Lid far hole edge ({horiz_reach:.2f} mm) clips resting keycap ({cap_far_edge:.2f} mm) when closing."
            )
        elif horiz_reach - cap_far_edge < 1.0:
            warnings.append(
                f"Lid swing clearance at rest is tight ({horiz_reach - cap_far_edge:.2f} mm); press keycap down when closing lid."
            )

    # Keycap floor & corner tab invariants
    if k.floor_tab_depth_mm <= 0 or k.floor_tab_taper_mm < k.floor_tab_depth_mm:
        errors.append(
            f"floor_tab_taper ({k.floor_tab_taper_mm:g}) must be >= floor_tab_depth ({k.floor_tab_depth_mm:g}) "
            "to prevent adjacent inward tabs from overlapping."
        )
    if 2.0 * k.floor_tab_taper_mm >= k.width_mm:
        errors.append(
            f"floor_tab_taper (2×{k.floor_tab_taper_mm:g}) eliminates keycap floor tab tip ({k.width_mm:g})."
        )
    if k.upper_corner_tab_depth_mm <= 0 or k.upper_corner_tab_depth_mm > k.upper_wall_mm:
        errors.append(
            f"upper_corner_tab_depth ({k.upper_corner_tab_depth_mm:g}) must be in (0, upper_wall={k.upper_wall_mm:g}]."
        )
    if 2.0 * k.upper_corner_tab_taper_mm >= k.upper_wall_mm:
        errors.append(
            f"upper_corner_tab_taper (2×{k.upper_corner_tab_taper_mm:g}) eliminates corner tab tip ({k.upper_wall_mm:g})."
        )

    # Housing tab clearances (all housing tabs wrap OUTSIDE walls so interior stays flush)
    if h.tab_depth_mm <= 0 or h.tab_taper_mm < 0:
        errors.append("Housing tab depth must be > 0 and taper >= 0.")
    if 2.0 * h.tab_taper_mm >= h.height_mm:
        errors.append(f"Housing corner tab taper (2×{h.tab_taper_mm:g}) eliminates tip ({h.height_mm:g}).")
    front_taper = min(h.tab_taper_mm, 2.0)
    if h.lid_front_tab_inset_mm < 0.0 or 2.0 * (h.lid_front_tab_inset_mm + front_taper) >= h.width_mm:
        errors.append("lid_front_tab_inset leaves no lid front tab tip.")
    if h.lid_side_tab_inset_mm < 0.0 or 2.0 * (h.lid_side_tab_inset_mm + h.tab_taper_mm) >= h.width_mm:
        errors.append("lid_side_tab_inset/tab_taper leaves no lid side tab tip.")

    # Rough page fit sanity
    usable_w = spec.page.width_mm - 2.0 * spec.page.safe_margin_mm
    usable_h = spec.page.height_mm - 2.0 * spec.page.safe_margin_mm
    if k.net_span_mm > usable_h or h.net_height_mm > usable_h:
        errors.append("Keycap or housing net height exceeds printable A4 height.")
    if k.net_span_mm + h.net_width_mm > usable_w:
        errors.append("Combined keycap and housing widths exceed printable A4 width.")

    return ValidationReport(errors=errors, warnings=warnings)


def validate_layout(
    spec: PleatClickerSpec,
    keycap: PleatKeycapNet,
    housing: PleatHousingNet,
    *,
    reserved: tuple[tuple[str, BBox], ...] = (),
    bleed: float | None = None,
) -> ValidationReport:
    report = validate_spec(spec)
    errors = list(report.errors)
    warnings = list(report.warnings)

    eff_bleed = spec.print.bleed_mm if bleed is None else bleed
    if eff_bleed < 0:
        errors.append(f"Bleed ({eff_bleed:.2f} mm) must be non-negative.")
    pad = max(0.0, eff_bleed)

    check_outer_simple("keycap", keycap.outer_contour, errors)
    check_tabs_disjoint("keycap", keycap.tabs, errors)
    kc_bx = _expand(bbox(keycap.outer_contour), pad)
    check_bbox_in_page("keycap", kc_bx, spec.page, errors)

    check_outer_simple("housing", housing.outer_contour, errors)
    check_tabs_disjoint("housing", housing.tabs, errors)
    hs_bx = _expand(bbox(housing.outer_contour), pad)
    check_bbox_in_page("housing", hs_bx, spec.page, errors)

    if rects_overlap(kc_bx, hs_bx):
        errors.append("keycap overlaps housing net.")
    for rname, rbox in reserved:
        if "ruler" in rname:
            check_bbox_in_page(rname, rbox, spec.page, errors)
        if rects_overlap(kc_bx, rbox):
            errors.append(f"keycap overlaps {rname}.")
        if rects_overlap(hs_bx, rbox):
            errors.append(f"housing overlaps {rname}.")
    for i in range(len(reserved)):
        for j in range(i + 1, len(reserved)):
            if rects_overlap(reserved[i][1], reserved[j][1]):
                errors.append(f"{reserved[i][0]} overlaps {reserved[j][0]}.")

    if (
        housing.hole_x <= housing.top_x
        or housing.hole_y <= housing.top_y
        or housing.hole_x + housing.hole_size >= housing.top_x + housing.size
        or housing.hole_y + housing.hole_size >= housing.top_y + housing.size
    ):
        errors.append("Housing hole crosses top panel boundary.")

    if len(keycap.valley_segments) != 4:
        errors.append(f"Expected 4 shoulder valley fold lines on keycap, got {len(keycap.valley_segments)}.")
    if len(keycap.tabs) != 8:
        errors.append(f"Expected 8 tabs on keycap (4 floor + 4 corner), got {len(keycap.tabs)}.")
    if len(housing.tabs) != 7:
        errors.append(f"Expected 7 tabs on housing (3 lid + 4 corner), got {len(housing.tabs)}.")

    return ValidationReport(errors=errors, warnings=warnings)
