"""Geometric invariant checks for clicker nets and A4 page layouts."""

from __future__ import annotations

from ..net import (
    ValidationReport,
    check_bbox_in_page,
    check_tabs_disjoint,
)
from ..net import bbox as _bbox
from ..net import check_outer_simple as _check_outer_simple
from ..net import rects_overlap as _rects_overlap
from .geometry import BaseNet, KeycapNet, SpringStripNet
from .spec import ClickerSpec


def _check_bbox_in_page(
    name: str, box: tuple[float, float, float, float], spec: ClickerSpec, errors: list[str]
) -> None:
    check_bbox_in_page(name, box, spec.page, errors)


def validate_spec(spec: ClickerSpec) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []

    k = spec.keycap
    b = spec.base
    sp = spec.spring

    # Keycap / hole clearance
    clr = spec.clearance_per_side_mm
    if clr <= 0.3:
        errors.append(f"Clearance too tight ({clr:.2f} mm/side); keycap may bind.")
    elif clr < 0.75:
        warnings.append(f"Clearance is snug ({clr:.2f} mm/side); watch fold/glue bulk.")
    elif clr > 2.5:
        warnings.append(f"Clearance is wide ({clr:.2f} mm/side); keycap may wobble.")

    # Bridge & margin sanity
    if b.hole_gap_mm < 3.0:
        warnings.append(f"Hole gap {b.hole_gap_mm:.2f} mm is thin; top bridge may sag on {spec.paper.gsm}g paper.")
    if min(b.margin_left_mm, b.margin_right_mm, b.margin_top_mm, b.margin_bottom_mm) < 4.0:
        warnings.append("One or more base top margins are below 4 mm.")

    # Bottom tabs must not overlap when folded inside the bottom face (>= 45-deg miter)
    if b.bottom_tab_taper_mm < b.bottom_tab_depth_mm:
        errors.append(
            f"Bottom tabs may overlap when folded: taper ({b.bottom_tab_taper_mm}) < depth ({b.bottom_tab_depth_mm})."
        )
    if b.depth_mm - 2.0 * b.bottom_tab_taper_mm < 8.0:
        warnings.append("Side bottom tabs (B2/B3) have a narrow glue tip (< 8 mm).")
    if b.width_mm - 2.0 * b.bottom_tab_taper_mm < 10.0:
        errors.append("Top bottom tab (B1) is tapered away.")

    # Vertical corner tabs must not collide inside left/right walls
    inner_gap = b.depth_mm - 2.0 * b.corner_tab_depth_mm
    if inner_gap < 0:
        errors.append(
            f"Vertical corner tabs collide inside side walls (depth {b.depth_mm} < 2×{b.corner_tab_depth_mm})."
        )
    if b.height_mm - 2.0 * b.corner_tab_taper_mm < 6.0:
        warnings.append("Vertical corner tab tips are narrow (< 6 mm).")

    # Keycap tab taper check
    if k.height_mm - 2.0 * k.tab_taper_mm < 6.0:
        warnings.append("Keycap glue tab tips are narrow (< 6 mm).")

    # Keycap height must exceed base height so full bottom-out stops cleanly with top proud of holes
    if k.height_mm <= b.height_mm:
        warnings.append(
            f"Keycap height ({k.height_mm} mm) <= base height ({b.height_mm} mm); top will sink below rim at bottom-out."
        )

    # Spring dimensions & stroke physics
    if sp.cells < 3:
        errors.append(f"Spring cells ({sp.cells}) must be >= 3.")
    if sp.width_mm >= k.width_mm - 2.0:
        errors.append(f"Spring width ({sp.width_mm} mm) is too wide to fit cleanly inside keycap ({k.width_mm} mm).")
    if sp.width_mm < k.width_mm * 0.4:
        warnings.append(
            f"Single spring width ({sp.width_mm} mm) is narrow relative to keycap ({k.width_mm} mm); may tilt."
        )
    compressed_solid_mm = sp.fold_layers * spec.paper.thickness_mm
    compressed_practical_mm = compressed_solid_mm * 2.5
    if compressed_practical_mm >= k.height_mm - 2.0:
        errors.append(
            f"Compressed spring (~{compressed_practical_mm:.1f} mm) is too thick for keycap height ({k.height_mm} mm)."
        )
    # Retention invariant: keep at least 45% of keycap height (capped at 10 mm) inside the hole at rest
    min_skirt = b.height_mm + k.height_mm - sp.target_rest_max_mm
    required_skirt = min(10.0, k.height_mm * 0.45)
    if min_skirt < 0:
        errors.append(
            f"Target spring rest height ({sp.target_rest_max_mm} mm) ejects keycap skirt from base ({b.height_mm + k.height_mm} mm)."
        )
    elif min_skirt < required_skirt:
        warnings.append(
            f"Target spring rest height ({sp.target_rest_max_mm} mm) leaves only {min_skirt:.1f} mm of skirt inside base (< {required_skirt:.1f} mm)."
        )

    # Check base fits on A4 landscape
    if b.net_width_mm > spec.page.width_mm - 2.0 * spec.page.safe_margin_mm:
        errors.append(f"Base net width ({b.net_width_mm:.1f} mm) exceeds printable page width.")
    if b.net_height_mm > spec.page.height_mm - 2.0 * spec.page.safe_margin_mm:
        errors.append(f"Base net height ({b.net_height_mm:.1f} mm) exceeds printable page height.")

    return ValidationReport(errors=errors, warnings=warnings)


def validate_layout(
    spec: ClickerSpec,
    base_net: BaseNet,
    keycaps: list[KeycapNet],
    p1_springs: list[SpringStripNet],
    p2_springs: list[SpringStripNet],
    bleed: float | None = None,
    base_bbox: tuple[float, float, float, float] | None = None,
) -> ValidationReport:
    report = validate_spec(spec)
    errors = list(report.errors)
    warnings = list(report.warnings)

    eff_bleed = spec.print.bleed_mm if bleed is None else bleed
    if eff_bleed < 0:
        errors.append(f"Bleed ({eff_bleed:.2f} mm) must be non-negative.")

    placed_base_bbox = _bbox(base_net.outer_contour) if base_bbox is None else base_bbox
    _check_outer_simple("base", base_net.outer_contour, errors)
    check_tabs_disjoint("base", base_net.tabs, errors)
    _check_bbox_in_page("base", placed_base_bbox, spec, errors)

    # Verify all 4 holes stay strictly inside base top rectangle
    for h in base_net.local_holes:
        if h.x <= 0 or h.y <= 0 or h.x + h.size >= spec.base.width_mm or h.y + h.size >= spec.base.depth_mm:
            errors.append(f"Base hole #{h.index + 1} crosses top panel boundary.")

    # Verify mirrored bottom spring guides align with holes along X and stay inside bottom face
    for idx, cx, cy, size in base_net.spring_guides:
        hole = base_net.holes[idx]
        if abs(cx - (hole.x + hole.size / 2.0)) > 1e-6:
            errors.append(f"Spring guide #{idx + 1} X center does not match hole #{idx + 1}.")
        y_bot_top = base_net.top_y + spec.base.depth_mm + spec.base.height_mm
        y_bot_end = y_bot_top + spec.base.depth_mm
        if cy - size / 2.0 < y_bot_top or cy + size / 2.0 > y_bot_end:
            errors.append(f"Spring guide #{idx + 1} overflows bottom panel.")

    # Verify keycaps
    for kc in keycaps:
        _check_outer_simple(f"keycap-{kc.index + 1}", kc.outer_contour, errors)
        check_tabs_disjoint(f"keycap-{kc.index + 1}", kc.tabs, errors)
        _check_bbox_in_page(f"keycap-{kc.index + 1}", _bbox(kc.outer_contour), spec, errors)

    # Verify spring strips fit inside page safe margins
    for sp in p1_springs:
        w = sp.length if sp.horizontal else sp.width
        h = sp.width if sp.horizontal else sp.length
        _check_bbox_in_page(sp.name, (sp.x, sp.y, sp.x + w, sp.y + h), spec, errors)
    for sp in p2_springs:
        w = sp.length if sp.horizontal else sp.width
        h = sp.width if sp.horizontal else sp.length
        _check_bbox_in_page(sp.name, (sp.x, sp.y, sp.x + w, sp.y + h), spec, errors)

    # Exact counts: 1 keycap and 2 spring strips per base hole
    if len(keycaps) != spec.base.count:
        errors.append(f"Expected {spec.base.count} keycaps, got {len(keycaps)}.")
    expected = spec.base.count * 2
    actual = len(p1_springs) + len(p2_springs)
    if actual != expected:
        errors.append(f"Expected {expected} spring strips (2 per keycap), got {actual}.")

    def _spring_bbox(sp: SpringStripNet) -> tuple[float, float, float, float]:
        sw = sp.length if sp.horizontal else sp.width
        sh = sp.width if sp.horizontal else sp.length
        return (sp.x, sp.y, sp.x + sw, sp.y + sh)

    # Pairwise non-overlap check for keycaps vs page 2 springs
    check_bleed = max(0.0, eff_bleed)
    kc_page = "page 1" if not p2_springs else "page 2"
    kc_bboxes = [_bbox(kc.outer_contour) for kc in keycaps]
    is_horiz_two_page = bool(p2_springs) and bool(p1_springs) and p1_springs[0].horizontal
    for i in range(len(kc_bboxes)):
        for j in range(i + 1, len(kc_bboxes)):
            box_a = kc_bboxes[i]
            box_b = kc_bboxes[j]
            if p2_springs and not is_horiz_two_page:
                # Vertical 2-page keycaps are separated and carry bleed on all outer sides.
                box_a = (
                    box_a[0] - check_bleed,
                    box_a[1] - check_bleed,
                    box_a[2] + check_bleed,
                    box_a[3] + check_bleed,
                )
                box_b = (
                    box_b[0] - check_bleed,
                    box_b[1] - check_bleed,
                    box_b[2] + check_bleed,
                    box_b[3] + check_bleed,
                )
            if _rects_overlap(box_a, box_b):
                errors.append(f"Keycaps #{i + 1} and #{j + 1} bounding boxes overlap on {kc_page}.")
    for sp in p2_springs:
        sbox = _spring_bbox(sp)
        for i, (kx0, ky0, kx1, ky1) in enumerate(kc_bboxes):
            ekbox = (kx0 - check_bleed, ky0 - check_bleed, kx1 + check_bleed, ky1 + check_bleed)
            if _rects_overlap(sbox, ekbox):
                errors.append(f"Spring {sp.name} overlaps keycap #{i + 1} on page 2.")

    # Pairwise non-overlap among spring strips on the same page
    for page_label, group_sp in (("page 1", p1_springs), ("page 2", p2_springs)):
        for i in range(len(group_sp)):
            abox = _spring_bbox(group_sp[i])
            for j in range(i + 1, len(group_sp)):
                if _rects_overlap(abox, _spring_bbox(group_sp[j])):
                    errors.append(f"Springs {group_sp[i].name} and {group_sp[j].name} overlap on {page_label}.")

    # Non-overlap check for base vs springs sharing page 1 (include bleed on horizontal 2-page and compact 1-page)
    base_check_bbox = (
        (
            placed_base_bbox[0] - check_bleed,
            placed_base_bbox[1] - check_bleed,
            placed_base_bbox[2] + check_bleed,
            placed_base_bbox[3] + check_bleed,
        )
        if is_horiz_two_page or not p2_springs
        else placed_base_bbox
    )
    for sp in p1_springs:
        if _rects_overlap(_spring_bbox(sp), base_check_bbox):
            errors.append(f"Spring {sp.name} overlaps base net on page 1.")

    # When 1-page compact mode puts all keycaps on page 1 (p2_springs empty)
    if not p2_springs:
        compact_reserved = (
            ("legend", (12.0, 158.0, 100.0, 171.0)),
            ("assembly notes", (12.0, 171.5, 100.0, 186.5)),
            ("horizontal ruler", (12.0, 187.5, 72.0, 200.0)),
            ("vertical ruler", (273.0, 60.0, 286.0, 120.0)),
        )
        for rname, rbox in compact_reserved:
            if _rects_overlap(placed_base_bbox, rbox):
                errors.append(f"Base net overlaps {rname} on page 1.")
        for i, (kx0, ky0, kx1, ky1) in enumerate(kc_bboxes):
            ekbox = (kx0 - check_bleed, ky0 - check_bleed, kx1 + check_bleed, ky1 + check_bleed)
            if _rects_overlap(ekbox, placed_base_bbox):
                errors.append(f"Keycap #{i + 1} overlaps base net on page 1.")
            for sp in p1_springs:
                if _rects_overlap(_spring_bbox(sp), ekbox):
                    errors.append(f"Spring {sp.name} overlaps keycap #{i + 1} on page 1.")
            for rname, rbox in compact_reserved:
                if _rects_overlap(ekbox, rbox):
                    errors.append(f"Keycap #{i + 1} overlaps {rname} on page 1.")
        for sp in p1_springs:
            sbox = _spring_bbox(sp)
            for rname, rbox in compact_reserved:
                if _rects_overlap(sbox, rbox):
                    errors.append(f"Spring {sp.name} overlaps {rname} on page 1.")
    elif is_horiz_two_page:
        horiz_p1_reserved = (
            ("legend", (232.0, 17.0, 289.0, 56.0)),
            ("vertical ruler", (275.0, 62.0, 286.0, 119.0)),
            ("horizontal ruler", (232.5, 131.5, 289.0, 144.0)),
        )
        for rname, rbox in horiz_p1_reserved:
            if _rects_overlap(base_check_bbox, rbox):
                errors.append(f"Base net overlaps {rname} on page 1.")
        for sp in p1_springs:
            sbox = _spring_bbox(sp)
            for rname, rbox in horiz_p1_reserved:
                if _rects_overlap(sbox, rbox):
                    errors.append(f"Spring {sp.name} overlaps {rname} on page 1.")
        horiz_p2_reserved = (
            ("vertical ruler", (275.0, 22.0, 286.0, 79.0)),
            ("horizontal ruler", (12.0, 181.5, 68.0, 194.0)),
            ("assembly notes", (80.0, 181.5, 284.0, 194.0)),
        )
        for i, (kx0, ky0, kx1, ky1) in enumerate(kc_bboxes):
            ekbox = (kx0 - check_bleed, ky0 - check_bleed, kx1 + check_bleed, ky1 + check_bleed)
            for rname, rbox in horiz_p2_reserved:
                if _rects_overlap(ekbox, rbox):
                    errors.append(f"Keycap #{i + 1} overlaps {rname} on page 2.")
        for sp in p2_springs:
            sbox = _spring_bbox(sp)
            for rname, rbox in horiz_p2_reserved:
                if _rects_overlap(sbox, rbox):
                    errors.append(f"Spring {sp.name} overlaps {rname} on page 2.")
    else:
        two_page_p1_reserved = (
            ("legend", (14.0, 162.5, 140.0, 190.0)),
            ("horizontal ruler", (158.0, 169.5, 218.0, 182.0)),
            ("vertical ruler", (275.0, 55.0, 286.0, 113.0)),
        )
        for rname, rbox in two_page_p1_reserved:
            if _rects_overlap(placed_base_bbox, rbox):
                errors.append(f"Base net overlaps {rname} on page 1.")
        for sp in p1_springs:
            sbox = _spring_bbox(sp)
            for rname, rbox in two_page_p1_reserved:
                if _rects_overlap(sbox, rbox):
                    errors.append(f"Spring {sp.name} overlaps {rname} on page 1.")
        two_page_p2_reserved = (
            ("assembly notes", (16.0, 173.0, 108.0, 200.0)),
            ("horizontal ruler", (110.0, 177.0, 168.0, 190.0)),
            ("vertical ruler", (278.5, 55.0, 289.5, 113.0)),
        )
        for i, (kx0, ky0, kx1, ky1) in enumerate(kc_bboxes):
            ekbox = (kx0 - check_bleed, ky0 - check_bleed, kx1 + check_bleed, ky1 + check_bleed)
            for rname, rbox in two_page_p2_reserved:
                if _rects_overlap(ekbox, rbox):
                    errors.append(f"Keycap #{i + 1} overlaps {rname} on page 2.")
        for sp in p2_springs:
            sbox = _spring_bbox(sp)
            for rname, rbox in two_page_p2_reserved:
                if _rects_overlap(sbox, rbox):
                    errors.append(f"Spring {sp.name} overlaps {rname} on page 2.")

    return ValidationReport(errors=errors, warnings=warnings)
