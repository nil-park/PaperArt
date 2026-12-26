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
from .geometry import PleatHousingNet, PleatKeycapNet, PleatZigzagStripNet, StiffenerPadNet
from .spec import PleatClickerSpec

_KNEE_MARGIN_MM = 1.0
_WALL_WING_RESTORE_MARGIN_MM = 2.0
_WALL_WING_FLOOR_GAP_MM = 1.0
_WALL_WING_LID_MARGIN_MM = 1.0
_BOTTOM_HOLE_MIN_RIM_MM = 5.0


def _is_exact_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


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

    if spec.wall_wing is not None and (spec.spring is not None or spec.stiffener is not None):
        errors.append("Wall wing mode cannot be combined with 'spring' or 'stiffener'.")

    # Vertical travel & wing/pleat leg geometry
    if spec.wall_wing is None:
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
    else:
        ww = spec.wall_wing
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
        if k.floor_tab_depth_mm <= 0 or k.floor_tab_depth_mm > ww.anchor_height_mm - _WALL_WING_FLOOR_GAP_MM + 1e-6:
            errors.append(
                f"Wall glue tab depth ({k.floor_tab_depth_mm:g} mm) must leave >= "
                f"{_WALL_WING_FLOOR_GAP_MM:g} mm clearance below anchor ({ww.anchor_height_mm:g} mm)."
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

    # Hole clearance
    clr = spec.clearance_per_side_mm
    if clr < 1.5 - 1e-6:
        errors.append(f"Hole clearance ({clr:.2f} mm/side) must be >= 1.5 mm.")

    # Side pocket clearance for flattened pleat leg (housing tabs wrap outside so interior is flush)
    if spec.wall_wing is None:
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

    # Keycap end & corner tab invariants
    if spec.wall_wing is None:
        if k.floor_tab_depth_mm <= 0 or k.floor_tab_taper_mm < k.floor_tab_depth_mm:
            errors.append(
                f"floor_tab_taper ({k.floor_tab_taper_mm:g}) must be >= floor_tab_depth ({k.floor_tab_depth_mm:g}) "
                "to prevent adjacent inward tabs from overlapping."
            )
        if 2.0 * k.floor_tab_taper_mm >= k.width_mm:
            errors.append(
                f"floor_tab_taper (2×{k.floor_tab_taper_mm:g}) eliminates keycap floor tab tip ({k.width_mm:g})."
            )
    else:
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

    # Rough page fit sanity (cotton-only vs spring extension)
    usable_w = spec.page.width_mm - 2.0 * spec.page.safe_margin_mm
    usable_h = spec.page.height_mm - 2.0 * spec.page.safe_margin_mm
    if k.net_span_mm > usable_h or h.net_height_mm > usable_h:
        errors.append("Keycap or housing net height exceeds printable A4 height.")
    if k.net_span_mm + h.net_width_mm > usable_w:
        errors.append("Combined keycap and housing widths exceed printable A4 width.")

    if spec.stiffener is not None:
        st = spec.stiffener
        if not _is_exact_int(st.count) or st.count < 1 or st.size_mm <= 0:
            errors.append("Stiffener size_mm must be > 0 and count must be an integer >= 1.")
        elif st.size_mm + 2.0 > k.width_mm + 1e-6:
            errors.append(
                f"Stiffener size ({st.size_mm:g} mm) + 2mm clearance exceeds keycap width ({k.width_mm:g} mm)."
            )
    if (spec.spring is None) != (spec.stiffener is None):
        errors.append("Spring extension mode requires both 'spring' and 'stiffener' blocks.")

    if spec.spring is not None:
        sp = spec.spring
        if not _is_exact_int(sp.count) or sp.count != 2:
            errors.append(f"Zigzag spring extension expects integer count == 2, got {sp.count!r}.")
        if not _is_exact_int(sp.cells) or sp.cells < 4 or sp.cells % 2 != 0:
            errors.append(f"Spring cells ({sp.cells!r}) must be an even integer >= 4.")
        if sp.width_mm <= 0 or sp.cell_pitch_mm <= 0:
            errors.append("Spring width_mm and cell_pitch_mm must be > 0.")
        else:
            if sp.width_mm + 2.0 > k.width_mm + 1e-6:
                errors.append(
                    f"Spring width ({sp.width_mm:g} mm) leaves < 1 mm/side inside keycap ({k.width_mm:g} mm)."
                )
            if 2.0 * sp.cell_pitch_mm + 2.0 + 2.0 > k.width_mm + 1e-6:
                errors.append(
                    f"Spring pitch pair (2×{sp.cell_pitch_mm:g} + 2mm center + 2mm walls) exceeds keycap ({k.width_mm:g} mm)."
                )
            stiff_t = spec.stiffener.count * spec.paper.thickness_mm if spec.stiffener is not None else 0.0
            eff_rest = k.rest_top_height_mm - stiff_t
            active_len = sp.active_cells * sp.cell_pitch_mm
            if active_len <= 0 or eff_rest >= active_len:
                errors.append(
                    f"Spring active length ({active_len:g} mm) must exceed inner rest height ({eff_rest:.1f} mm)."
                )
            else:
                angle_deg = math.degrees(math.asin(eff_rest / active_len))
                if not (10.0 <= angle_deg <= 25.0):
                    warnings.append(
                        f"Zigzag spring rest angle ({angle_deg:.1f} deg) is outside the 10-25 deg target range."
                    )
            compressed_bulk = sp.cells * spec.paper.thickness_mm * 2.5
            pressed_cavity = eff_rest - k.travel_mm
            if compressed_bulk >= pressed_cavity:
                errors.append(
                    f"Compressed spring (~{compressed_bulk:.1f} mm) exceeds pressed cavity ({pressed_cavity:.1f} mm)."
                )

    return ValidationReport(errors=errors, warnings=warnings)


def _keycap_arm_and_tab_boxes(spec: PleatClickerSpec, kc: PleatKeycapNet) -> list[tuple[str, BBox]]:
    k = spec.keycap
    arm = k.arm_length_mm
    ox = kc.top_x - arm
    oy = kc.top_y - arm
    span = k.net_span_mm
    boxes: list[tuple[str, BBox]] = [
        ("keycap-arm-v", (kc.top_x, oy, kc.top_x + k.width_mm, oy + span)),
        ("keycap-arm-h", (ox, kc.top_y, ox + span, kc.top_y + k.width_mm)),
    ]
    for t in kc.tabs:
        if t.kind == "corner":
            boxes.append((f"keycap-{t.code}", bbox(t.points)))
    return boxes


def validate_layout(
    spec: PleatClickerSpec,
    keycap: PleatKeycapNet,
    housing: PleatHousingNet,
    *,
    stiffeners: tuple[StiffenerPadNet, ...] = (),
    springs: tuple[PleatZigzagStripNet, ...] = (),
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
        errors.append(f"Expected 8 tabs on keycap (4 end + 4 corner), got {len(keycap.tabs)}.")
    if len(housing.tabs) != 7:
        errors.append(f"Expected 7 tabs on housing (3 lid + 4 corner), got {len(housing.tabs)}.")

    if spec.wall_wing is not None:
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

    if spec.stiffener is not None:
        if len(stiffeners) != spec.stiffener.count:
            errors.append(f"Expected {spec.stiffener.count} stiffener pads, got {len(stiffeners)}.")
        kc_obstacles = _keycap_arm_and_tab_boxes(spec, keycap)
        st_boxes: list[tuple[str, BBox]] = []
        for pad_net in stiffeners:
            sname = f"stiffener-{pad_net.index + 1}"
            sb: BBox = (pad_net.x, pad_net.y, pad_net.x + pad_net.size, pad_net.y + pad_net.size)
            check_bbox_in_page(sname, sb, spec.page, errors)
            for oname, obox in kc_obstacles:
                if rects_overlap(sb, obox):
                    errors.append(f"{sname} overlaps {oname}.")
            if rects_overlap(sb, hs_bx):
                errors.append(f"{sname} overlaps housing.")
            for rname, rbox in reserved:
                if rects_overlap(sb, rbox):
                    errors.append(f"{sname} overlaps {rname}.")
            for prev_name, prev_box in st_boxes:
                if rects_overlap(sb, prev_box):
                    errors.append(f"{sname} overlaps {prev_name}.")
            st_boxes.append((sname, sb))

    if spec.spring is not None:
        if len(springs) != spec.spring.count:
            errors.append(f"Expected {spec.spring.count} zigzag spring strips, got {len(springs)}.")
        expected_m = spec.spring.cells // 2
        expected_v = spec.spring.cells // 2 - 1
        sp_boxes: list[tuple[str, BBox]] = []
        for sp_net in springs:
            spb: BBox = (sp_net.x, sp_net.y, sp_net.x + sp_net.length, sp_net.y + sp_net.width)
            check_bbox_in_page(sp_net.name, spb, spec.page, errors)
            if len(sp_net.mountain_segments) != expected_m or len(sp_net.valley_segments) != expected_v:
                errors.append(
                    f"{sp_net.name}: expected {expected_m} mountain and {expected_v} valley creases, "
                    f"got {len(sp_net.mountain_segments)}/{len(sp_net.valley_segments)}."
                )
            if rects_overlap(spb, kc_bx):
                errors.append(f"{sp_net.name} overlaps keycap.")
            if rects_overlap(spb, hs_bx):
                errors.append(f"{sp_net.name} overlaps housing.")
            for pad_net in stiffeners:
                sb = (pad_net.x, pad_net.y, pad_net.x + pad_net.size, pad_net.y + pad_net.size)
                if rects_overlap(spb, sb):
                    errors.append(f"{sp_net.name} overlaps stiffener-{pad_net.index + 1}.")
            for rname, rbox in reserved:
                if rects_overlap(spb, rbox):
                    errors.append(f"{sp_net.name} overlaps {rname}.")
            for prev_name, prev_box in sp_boxes:
                if rects_overlap(spb, prev_box):
                    errors.append(f"{sp_net.name} overlaps {prev_name}.")
            sp_boxes.append((sp_net.name, spb))

    return ValidationReport(errors=errors, warnings=warnings)
