"""Geometric and kinematic invariant checks for the 1-octave hinged paper mini piano."""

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
from .geometry import BoxTubeNet, KeelRibNet, KeyNet, SpringGridNet, TrayNet
from .spec import WHITE_SPRING_FRONT_INSET_MM, PianoSpec, compute_key_slots


def _expand(box: BBox, pad: float) -> BBox:
    if pad <= 0:
        return box
    return (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)


def _spring_bbox(sp: SpringGridNet) -> BBox:
    return (sp.x0, sp.y0, sp.x0 + sp.total_width, sp.y0 + sp.total_length)


def validate_spec(spec: PianoSpec) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []

    k = spec.keyboard
    r = spec.keel_rib
    h = spec.housing
    sp = spec.spring

    # 1. Hinge height vs sidewall height separation
    if k.travel_mm <= 0:
        errors.append(f"Key travel ({k.travel_mm:.2f} mm) must be > 0.")
    if abs((k.mount_height_mm - k.white_wall_height_mm) - k.travel_mm) > 1e-6:
        errors.append(
            f"mount_height ({k.mount_height_mm:g}) - white_wall_height ({k.white_wall_height_mm:g}) "
            f"must equal travel ({k.travel_mm:g})."
        )
    if k.black_rear_drop_mm <= 0:
        errors.append(
            f"Black key wall height ({k.black_wall_height_mm:g}) must exceed white ({k.white_wall_height_mm:g})."
        )

    # 2. Rotation kinematics & clearances
    if k.travel_mm >= k.white_length_mm or k.travel_mm >= k.black_length_mm:
        errors.append("Key travel must be smaller than both white and black key lengths.")
    else:
        theta_w = math.asin(k.travel_mm / k.white_length_mm)
        theta_b = math.asin(k.travel_mm / k.black_length_mm)
        white_backswing = k.white_wall_height_mm * math.sin(theta_w)
        black_sub_hinge = k.black_wall_height_mm - k.black_rear_drop_mm
        black_backswing = black_sub_hinge * math.sin(theta_b)
        if k.rear_chamfer_mm < white_backswing:
            errors.append(
                f"rear_chamfer ({k.rear_chamfer_mm:.2f} mm) < white key backswing ({white_backswing:.2f} mm)."
            )
        if k.rear_chamfer_mm < black_backswing:
            errors.append(
                f"rear_chamfer ({k.rear_chamfer_mm:.2f} mm) < black key backswing ({black_backswing:.2f} mm)."
            )
        # Pressed black key front edge stays above resting white key surface.
        black_front_pressed_z = (k.mount_height_mm + k.black_rear_drop_mm) - k.travel_mm
        if black_front_pressed_z <= k.mount_height_mm:
            errors.append(
                f"Pressed black key front top ({black_front_pressed_z:.2f} mm) drops to or below resting white key ({k.mount_height_mm:.2f} mm)."
            )
        elif black_front_pressed_z - k.mount_height_mm < 0.5:
            warnings.append(
                f"Pressed black key clearance above resting white key is tight ({black_front_pressed_z - k.mount_height_mm:.2f} mm)."
            )
        # Front rail clearance check.
        if h.front_rail_gap_mm < 1.0:
            errors.append(f"front_rail_gap ({h.front_rail_gap_mm:.2f} mm) must be >= 1.0 mm.")
        if h.front_rail_gap_mm < white_backswing:
            warnings.append(
                f"front_rail_gap ({h.front_rail_gap_mm:.2f} mm) < white sidewall backswing ({white_backswing:.2f} mm)."
            )

    if k.black_length_mm >= k.white_step_y_mm:
        errors.append(f"Black key length ({k.black_length_mm:g}) must be < white step y ({k.white_step_y_mm:g}).")
    if h.header_setback_mm < 1.0:
        errors.append(f"header_setback ({h.header_setback_mm:.2f} mm) must be >= 1.0 mm to clear black key rear drop.")
    if h.header_depth_mm <= 0.0:
        errors.append(f"header_depth ({h.header_depth_mm:.2f} mm) must be > 0 (reduce header_setback).")
    elif 2.0 * h.box_glue_tab_mm >= h.header_depth_mm:
        errors.append(
            f"header_box inward glue flaps (2×{h.box_glue_tab_mm:g}) overlap inside header_depth ({h.header_depth_mm:g})."
        )
    if k.hinge_tab_depth_mm > h.rear_box_depth_mm:
        errors.append(
            f"hinge_tab_depth ({k.hinge_tab_depth_mm:g}) must be <= rear_box_depth ({h.rear_box_depth_mm:g})."
        )
    if h.tray_wall_height_mm <= 0.0:
        errors.append(f"tray_wall_height ({h.tray_wall_height_mm:.2f} mm) must be > 0.")
    elif h.tray_wall_height_mm > k.mount_height_mm:
        errors.append(f"tray_wall_height ({h.tray_wall_height_mm:g}) exceeds mount_height ({k.mount_height_mm:g}).")
    if h.tray_front_wall_height_mm <= 0.0 or h.tray_front_wall_height_mm > h.tray_wall_height_mm:
        errors.append(
            f"tray_front_wall_height ({h.tray_front_wall_height_mm:g}) must be in (0, tray_wall_height={h.tray_wall_height_mm:g}]."
        )
    pressed_white_front_z = k.mount_height_mm - k.travel_mm
    if h.tray_front_wall_height_mm > pressed_white_front_z:
        errors.append(
            f"tray_front_wall_height ({h.tray_front_wall_height_mm:g}) exceeds pressed white key front height ({pressed_white_front_z:g})."
        )
    if h.tray_wall_taper_mm < 0.0 or h.rear_box_depth_mm + h.tray_wall_taper_mm > spec.tray_depth_mm:
        errors.append(f"tray_wall_taper ({h.tray_wall_taper_mm:g}) must be >= 0 and fit within tray depth.")
    elif h.tray_wall_taper_mm > k.white_length_mm:
        errors.append(
            f"tray_wall_taper ({h.tray_wall_taper_mm:g}) exceeds white_length ({k.white_length_mm:g}); ramp rises above pressed key."
        )

    # 3. All 12 rear stem slots must be non-overlapping and positively spaced
    whites, blacks = compute_key_slots(spec)
    all_slots = sorted((*whites, *blacks), key=lambda s: s.stem_x0)
    for i in range(len(all_slots)):
        s = all_slots[i]
        if s.stem_width < 5.0:
            warnings.append(f"Key {s.note} rear stem is narrow ({s.stem_width:.2f} mm).")
        if i + 1 < len(all_slots):
            nxt = all_slots[i + 1]
            gap = nxt.stem_x0 - s.stem_x1
            if gap < 0.5:
                errors.append(f"Rear slots {s.note} and {nxt.note} are too close or overlap (gap {gap:.2f} mm).")

    # 4. Keel rib stiffness & floor/spring clearance for T-keys
    t_stems = [s.stem_width for s in whites if s.shape == "T"]
    min_t_stem = min(t_stems)
    if r.width_mm >= min_t_stem:
        errors.append(f"Keel rib width ({r.width_mm:g}) must fit inside T-key stem ({min_t_stem:g}).")
    if r.start_y_mm <= 0.5:
        errors.append(f"Keel rib start_y ({r.start_y_mm:g}) leaves insufficient hinge bend margin.")
    if r.end_y_mm <= k.white_step_y_mm:
        errors.append(f"Keel rib end_y ({r.end_y_mm:g}) must cross white step y ({k.white_step_y_mm:g}).")
    if r.height_mm > k.white_wall_height_mm:
        errors.append(f"Keel rib height ({r.height_mm:g}) exceeds white key wall height ({k.white_wall_height_mm:g}).")
    pressed_rib_drop = k.travel_mm * (r.end_y_mm / k.white_length_mm)
    rib_floor_clr = k.mount_height_mm - r.height_mm - pressed_rib_drop
    if rib_floor_clr <= 0.0:
        errors.append(f"Keel rib hits tray floor when pressed (clearance {rib_floor_clr:.2f} mm).")
    white_spring_y0 = k.white_length_mm - WHITE_SPRING_FRONT_INSET_MM - sp.white_cell_pitch_mm
    if r.end_y_mm >= white_spring_y0:
        errors.append(f"Keel rib end_y ({r.end_y_mm:g}) overlaps white spring zone (starts {white_spring_y0:g}).")

    # 5. Housing tolerances
    if spec.tray_inner_width_mm <= k.keyboard_width_mm + 0.5:
        errors.append(
            f"Tray inner width ({spec.tray_inner_width_mm:g}) lacks clearance around keyboard ({k.keyboard_width_mm:g})."
        )
    if h.box_width_mm >= spec.tray_inner_width_mm or h.box_width_mm < k.keyboard_width_mm:
        errors.append(
            f"Box width ({h.box_width_mm:g}) must satisfy keyboard ({k.keyboard_width_mm:g}) <= box < tray ({spec.tray_inner_width_mm:g})."
        )

    # 6. Spring fit checks
    if sp.black_width_mm >= k.black_width_mm:
        errors.append(f"Black spring width ({sp.black_width_mm:g}) must be < black key width ({k.black_width_mm:g}).")
    if sp.white_width_mm >= k.white_front_width_mm:
        errors.append(
            f"White spring width ({sp.white_width_mm:g}) must be < white key width ({k.white_front_width_mm:g})."
        )
    if sp.black_cells < 4 or sp.white_cells < 4:
        errors.append("Accordion springs require at least 4 cells (2 glue ends + >=2 flexing cells).")
    else:
        white_active = (sp.white_cells - 2) * sp.white_cell_pitch_mm
        if white_active <= k.mount_height_mm:
            errors.append(
                f"White spring active length ({white_active:.1f} mm) must exceed mount_height ({k.mount_height_mm:g} mm)."
            )
        black_top_z = k.mount_height_mm + k.black_rear_drop_mm
        black_active = (sp.black_cells - 2) * sp.black_cell_pitch_mm
        if black_active <= black_top_z:
            errors.append(
                f"Black spring active length ({black_active:.1f} mm) must exceed black key height ({black_top_z:g} mm)."
            )

    return ValidationReport(errors=errors, warnings=warnings)


def validate_layout(
    spec: PianoSpec,
    black_keys: list[KeyNet],
    white_keys: list[KeyNet],
    keel_ribs: list[KeelRibNet],
    tray: TrayNet,
    rear_box: BoxTubeNet,
    front_rail: BoxTubeNet,
    header_box: BoxTubeNet,
    black_springs: SpringGridNet,
    white_springs: SpringGridNet,
    *,
    p1_reserved: tuple[tuple[str, BBox], ...] = (),
    p2_reserved: tuple[tuple[str, BBox], ...] = (),
    p3_reserved: tuple[tuple[str, BBox], ...] = (),
    bleed: float | None = None,
) -> ValidationReport:
    report = validate_spec(spec)
    errors = list(report.errors)
    warnings = list(report.warnings)

    eff_bleed = spec.print.bleed_mm if bleed is None else bleed
    if eff_bleed < 0:
        errors.append(f"Bleed ({eff_bleed:.2f} mm) must be non-negative.")
    pad = max(0.0, eff_bleed)

    # Exact counts
    if len(black_keys) != spec.keyboard.black_count:
        errors.append(f"Expected {spec.keyboard.black_count} black keys, got {len(black_keys)}.")
    if len(white_keys) != spec.keyboard.white_count:
        errors.append(f"Expected {spec.keyboard.white_count} white keys, got {len(white_keys)}.")
    if len(keel_ribs) != 3:
        errors.append(f"Expected 3 keel ribs (D, G, A), got {len(keel_ribs)}.")
    if len(rear_box.markers) != spec.keyboard.white_count + spec.keyboard.black_count:
        errors.append(f"Expected 12 hinge markers on rear_box, got {len(rear_box.markers)}.")

    # Sheet 1 checks
    s1_items: list[tuple[str, BBox]] = []
    for bk in black_keys:
        name = f"black-{bk.slot.note}"
        check_outer_simple(name, bk.outer_contour, errors)
        check_tabs_disjoint(name, bk.tabs, errors)
        bx = _expand(bbox(bk.outer_contour), pad)
        check_bbox_in_page(name, bx, spec.page, errors)
        s1_items.append((name, bx))
    check_outer_simple("tray", tray.outer_contour, errors)
    tray_bx = _expand(bbox(tray.outer_contour), pad)
    check_bbox_in_page("tray", tray_bx, spec.page, errors)
    s1_items.append(("tray", tray_bx))
    bs_bx = _spring_bbox(black_springs)
    check_bbox_in_page("black-springs", bs_bx, spec.page, errors)
    s1_items.append(("black-springs", bs_bx))
    _check_sheet_disjoint("page 1", s1_items, p1_reserved, errors)

    # Sheet 2 checks
    s2_items: list[tuple[str, BBox]] = []
    for wk in white_keys:
        name = f"white-{wk.slot.note}"
        check_outer_simple(name, wk.outer_contour, errors)
        check_tabs_disjoint(name, wk.tabs, errors)
        wx = _expand(bbox(wk.outer_contour), pad)
        check_bbox_in_page(name, wx, spec.page, errors)
        s2_items.append((name, wx))
    for rib in keel_ribs:
        name = f"keel-{rib.note}"
        check_outer_simple(name, rib.outer_contour, errors)
        rx = bbox(rib.outer_contour)
        check_bbox_in_page(name, rx, spec.page, errors)
        s2_items.append((name, rx))
    ws_bx = _spring_bbox(white_springs)
    check_bbox_in_page("white-springs", ws_bx, spec.page, errors)
    s2_items.append(("white-springs", ws_bx))
    _check_sheet_disjoint("page 2", s2_items, p2_reserved, errors)

    # Sheet 3 checks
    s3_items: list[tuple[str, BBox]] = []
    for box in (rear_box, front_rail, header_box):
        check_outer_simple(box.part, box.outer_contour, errors)
        check_tabs_disjoint(box.part, box.tabs, errors)
        bb = _expand(bbox(box.outer_contour), pad)
        check_bbox_in_page(box.part, bb, spec.page, errors)
        s3_items.append((box.part, bb))
    _check_sheet_disjoint("page 3", s3_items, p3_reserved, errors)

    return ValidationReport(errors=errors, warnings=warnings)


def _check_sheet_disjoint(
    sheet: str,
    items: list[tuple[str, BBox]],
    reserved: tuple[tuple[str, BBox], ...],
    errors: list[str],
) -> None:
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if rects_overlap(items[i][1], items[j][1]):
                errors.append(f"{items[i][0]} overlaps {items[j][0]} on {sheet}.")
        for rname, rbox in reserved:
            if rects_overlap(items[i][1], rbox):
                errors.append(f"{items[i][0]} overlaps {rname} on {sheet}.")
