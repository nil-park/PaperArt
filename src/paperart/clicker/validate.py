"""Geometric and kinematic invariant checks for the 1-key wall-wing clicker."""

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
from .geometry import HousingNet, KeycapNet
from .spec import ClickerSpec

_WALL_WING_RESTORE_MARGIN_MM = 2.0
_WALL_WING_LID_MARGIN_MM = 1.0
_BOTTOM_HOLE_MIN_RIM_MM = 5.0


def _expand(box: BBox, pad: float) -> BBox:
    if pad <= 0:
        return box
    return (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)


def validate_spec(spec: ClickerSpec) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []

    k = spec.keycap
    h = spec.housing
    ww = spec.wall_wing

    if k.width_mm <= 0 or k.upper_wall_mm <= 0 or k.pleat_segment_mm <= 0:
        errors.append("Keycap width, upper_wall, and pleat_segment must all be > 0.")
        return ValidationReport(errors=errors, warnings=warnings)
    if h.hole_mm <= 0 or h.rim_mm <= 0 or h.height_mm <= 0:
        errors.append("Housing hole, rim, and height must all be > 0.")
        return ValidationReport(errors=errors, warnings=warnings)

    if not (0.0 < k.travel_mm < k.rest_shoulder_height_mm < h.height_mm):
        errors.append(
            f"Expected 0 < travel ({k.travel_mm:g}) < rest_shoulder_height ({k.rest_shoulder_height_mm:g}) "
            f"< housing height ({h.height_mm:g})."
        )
    if not (0.0 < ww.anchor_height_mm < h.height_mm):
        errors.append(
            f"Wall wing anchor_height_mm ({ww.anchor_height_mm:g}) must be in (0, housing height={h.height_mm:g})."
        )
    elif spec.pressed_shoulder_height_mm - ww.anchor_height_mm < _WALL_WING_RESTORE_MARGIN_MM - 1e-6:
        errors.append(
            f"Pressed shoulder ({spec.pressed_shoulder_height_mm:g} mm) must stay at least "
            f"{_WALL_WING_RESTORE_MARGIN_MM:g} mm above anchor ({ww.anchor_height_mm:g} mm) "
            "to prevent over-center snap-through."
        )
    if k.floor_tab_depth_mm <= 0 or k.floor_tab_depth_mm > ww.anchor_height_mm + 1e-6:
        errors.append(
            f"Wall glue tab depth ({k.floor_tab_depth_mm:g} mm) must be in "
            f"(0, anchor_height_mm={ww.anchor_height_mm:g}]."
        )

    pocket = spec.pocket_width_mm
    wing_len = k.max_shoulder_height_mm
    rest_dist = math.hypot(pocket, k.rest_shoulder_height_mm - ww.anchor_height_mm)
    pressed_dist = math.hypot(pocket, spec.pressed_shoulder_height_mm - ww.anchor_height_mm)
    if wing_len <= rest_dist + 1e-6:
        errors.append(f"Wall wing length ({wing_len:g} mm) must exceed resting span ({rest_dist:.2f} mm).")
    if wing_len <= pressed_dist + 1e-6:
        errors.append(f"Wall wing length ({wing_len:g} mm) must exceed pressed span ({pressed_dist:.2f} mm).")
    natural_stop = spec.wall_wing_natural_stop_mm
    if natural_stop is not None and natural_stop > h.height_mm + 1e-6:
        errors.append(
            f"Wall wing natural stop height ({natural_stop:.2f} mm) exceeds housing height ({h.height_mm:g} mm)."
        )
    if wing_len > rest_dist + 1e-6:
        max_knee = max(
            pos[1]
            for step in range(101)
            if (pos := spec.wall_wing_knee_pos_mm(k.rest_shoulder_height_mm - k.travel_mm * (step / 100.0)))
            is not None
        )
        if max_knee > h.height_mm - _WALL_WING_LID_MARGIN_MM + 1e-6:
            errors.append(
                f"Wall wing knee peak ({max_knee:.2f} mm) leaves < {_WALL_WING_LID_MARGIN_MM:g} mm "
                f"below housing lid ({h.height_mm:g} mm)."
            )
        rest_dy = k.rest_shoulder_height_mm - ww.anchor_height_mm
        if wing_len > abs(rest_dy) + 1e-6:
            max_dx = math.sqrt(wing_len**2 - rest_dy**2) - pocket
            if max_dx > spec.clearance_per_side_mm + 1e-6:
                warnings.append(
                    f"Wall wing sideways play at rest ({max_dx:.2f} mm) exceeds hole clearance "
                    f"({spec.clearance_per_side_mm:.2f} mm/side)."
                )
    if ww.bottom_hole_mm <= 0.0:
        errors.append(f"bottom_hole_mm ({ww.bottom_hole_mm:g}) must be > 0.")
    else:
        bottom_rim = (h.width_mm - ww.bottom_hole_mm) / 2.0
        if bottom_rim < _BOTTOM_HOLE_MIN_RIM_MM - 1e-6:
            errors.append(
                f"Bottom hole ({ww.bottom_hole_mm:g} mm) leaves rim {bottom_rim:.2f} mm "
                f"(< {_BOTTOM_HOLE_MIN_RIM_MM:g} mm minimum for wall rigidity)."
            )

    if k.rest_top_height_mm - k.travel_mm <= h.height_mm:
        errors.append(
            f"Pressed keycap top ({k.rest_top_height_mm - k.travel_mm:g} mm) does not stay proud of housing "
            f"({h.height_mm:g} mm)."
        )

    clr = spec.clearance_per_side_mm
    if clr < 1.5 - 1e-6:
        errors.append(f"Hole clearance ({clr:.2f} mm/side) must be >= 1.5 mm.")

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

    if k.floor_tab_taper_mm < 0.0 or 2.0 * k.floor_tab_taper_mm >= k.width_mm:
        errors.append(f"Wall glue tab taper (2×{k.floor_tab_taper_mm:g}) must be in [0, {k.width_mm:g}).")
    if k.upper_corner_tab_depth_mm <= 0 or k.upper_corner_tab_depth_mm > k.upper_wall_mm:
        errors.append(
            f"upper_corner_tab_depth ({k.upper_corner_tab_depth_mm:g}) must be in (0, upper_wall={k.upper_wall_mm:g}]."
        )
    if 2.0 * k.upper_corner_tab_taper_mm >= k.upper_wall_mm:
        errors.append(
            f"upper_corner_tab_taper (2×{k.upper_corner_tab_taper_mm:g}) eliminates corner tab tip ({k.upper_wall_mm:g})."
        )

    if h.tab_depth_mm <= 0 or h.tab_taper_mm < 0:
        errors.append("Housing tab depth must be > 0 and taper >= 0.")
    if 2.0 * h.tab_taper_mm >= h.height_mm:
        errors.append(f"Housing corner tab taper (2×{h.tab_taper_mm:g}) eliminates tip ({h.height_mm:g}).")
    front_taper = min(h.tab_taper_mm, 2.0)
    if h.lid_front_tab_inset_mm < 0.0 or 2.0 * (h.lid_front_tab_inset_mm + front_taper) >= h.width_mm:
        errors.append("lid_front_tab_inset leaves no lid front tab tip.")
    if h.lid_side_tab_inset_mm < 0.0 or 2.0 * (h.lid_side_tab_inset_mm + h.tab_taper_mm) >= h.width_mm:
        errors.append("lid_side_tab_inset/tab_taper leaves no lid side tab tip.")

    usable_w = spec.page.width_mm - 2.0 * spec.page.safe_margin_mm
    usable_h = spec.page.height_mm - 2.0 * spec.page.safe_margin_mm
    if k.net_span_mm > usable_h or h.net_height_mm > usable_h:
        errors.append("Keycap or housing net height exceeds printable A4 height.")
    if k.net_span_mm + h.net_width_mm > usable_w:
        errors.append("Combined keycap and housing widths exceed printable A4 width.")

    return ValidationReport(errors=errors, warnings=warnings)


def validate_layout(
    spec: ClickerSpec,
    keycap: KeycapNet,
    housing: HousingNet,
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
        errors.append(f"Expected 8 tabs on keycap (4 wall + 4 corner), got {len(keycap.tabs)}.")
    if len(housing.tabs) != 7:
        errors.append(f"Expected 7 tabs on housing (3 lid + 4 corner), got {len(housing.tabs)}.")

    wall_tabs = [t for t in keycap.tabs if t.kind == "wall"]
    if len(wall_tabs) != 4:
        errors.append(f"Expected 4 wall glue tabs on keycap, got {len(wall_tabs)}.")
    if len(housing.wall_pin_marks) != 8:
        errors.append(f"Expected 8 outer-wall pin marks on housing, got {len(housing.wall_pin_marks)}.")
    else:
        wall_boxes = [
            (
                housing.bottom_x - spec.housing.height_mm,
                housing.top_y,
                housing.bottom_x,
                housing.top_y + housing.size,
            ),
            (
                housing.bottom_x + housing.size,
                housing.top_y,
                housing.bottom_x + housing.size + spec.housing.height_mm,
                housing.top_y + housing.size,
            ),
            (
                housing.bottom_x,
                housing.top_y - spec.housing.height_mm,
                housing.bottom_x + housing.size,
                housing.top_y,
            ),
            (
                housing.bottom_x,
                housing.top_y + housing.size,
                housing.bottom_x + housing.size,
                housing.top_y + housing.size + spec.housing.height_mm,
            ),
        ]
        for idx, (mx, my) in enumerate(housing.wall_pin_marks):
            wx0, wy0, wx1, wy1 = wall_boxes[idx // 2]
            if not (wx0 < mx < wx1 and wy0 < my < wy1):
                errors.append(f"Wall pin mark {idx + 1} ({mx:.2f}, {my:.2f}) falls outside its wall panel.")

    if (
        housing.bottom_hole_size != spec.wall_wing.bottom_hole_mm
        or housing.bottom_hole_x <= housing.bottom_x
        or housing.bottom_hole_y <= housing.bottom_y
        or housing.bottom_hole_x + housing.bottom_hole_size >= housing.bottom_x + housing.size
        or housing.bottom_hole_y + housing.bottom_hole_size >= housing.bottom_y + housing.size
    ):
        errors.append("Housing bottom hole crosses bottom panel boundary.")

    return ValidationReport(errors=errors, warnings=warnings)
