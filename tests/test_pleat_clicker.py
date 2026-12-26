"""Geometric, kinematic, orientation, and layout tests for the 1-key pleated cotton clicker."""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import pytest

from paperart.net import on_segment, orient
from paperart.pleat_clicker.designs import list_designs, load_design
from paperart.pleat_clicker.geometry import housing_floor_wall_transform
from paperart.pleat_clicker.layout import build_sheets
from paperart.pleat_clicker.spec import load_spec
from paperart.pleat_clicker.validate import validate_layout, validate_spec

ROOT = Path(__file__).resolve().parents[1]
LARGE_SPEC = ROOT / "specs" / "pleat_clicker" / "large.json"
SPRING_SPEC = ROOT / "specs" / "pleat_clicker" / "large_spring.json"
WALL_WING_SPEC = ROOT / "specs" / "pleat_clicker" / "large_wall_wing.json"

_TRANSFORM_RE = re.compile(r"translate\(([-0-9.]+) ([-0-9.]+)\)(?: rotate\(([-0-9.]+)\))?")


def _apply_svg_transform(transform: str, lx: float, ly: float) -> tuple[float, float]:
    m = _TRANSFORM_RE.fullmatch(transform)
    assert m is not None, f"Unexpected transform: {transform}"
    tx, ty = float(m.group(1)), float(m.group(2))
    deg = float(m.group(3)) if m.group(3) else 0.0
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (tx + c * lx - s * ly, ty + s * lx + c * ly)


def _edge_in_segments(
    a: tuple[float, float], b: tuple[float, float], segs: tuple[tuple[tuple[float, float], tuple[float, float]], ...]
) -> bool:
    return any(
        abs(orient(s0, s1, a)) < 1e-6
        and abs(orient(s0, s1, b)) < 1e-6
        and on_segment(s0, s1, a)
        and on_segment(s0, s1, b)
        for s0, s1 in segs
    )


def test_large_spec_passes_validation_cleanly() -> None:
    spec = load_spec(LARGE_SPEC)
    report = validate_spec(spec)
    assert report.ok, f"Unexpected errors: {report.errors}"
    # At rest with 10mm protrusion, lid swing clearance is ~0.76mm (press cap down to close).
    assert len(report.warnings) == 1
    assert "Lid swing clearance" in report.warnings[0]


def test_pleat_kinematics_and_clearance_checks() -> None:
    spec = load_spec(LARGE_SPEC)
    k = spec.keycap
    h = spec.housing

    assert k.max_shoulder_height_mm == 20.0
    assert k.knee_protrusion_mm(k.rest_shoulder_height_mm) == pytest.approx(4.3589, abs=1e-3)
    assert k.knee_protrusion_mm(spec.pressed_shoulder_height_mm) == pytest.approx(8.6603, abs=1e-3)
    assert k.knee_protrusion_mm(0.0) == pytest.approx(10.0)
    assert k.knee_protrusion_mm(k.max_shoulder_height_mm) == 0.0

    # Pleat taller than housing height lets shoulder climb above lid.
    tall_pleat = replace(spec, keycap=replace(k, pleat_segment_mm=10.5))
    assert any("2*pleat_segment" in e for e in validate_spec(tall_pleat).errors)

    # Rest height >= 2*pleat_segment loses outward pre-bend bias.
    straight_rest = replace(spec, keycap=replace(k, rest_shoulder_height_mm=20.0))
    assert any("rest_shoulder_height" in e for e in validate_spec(straight_rest).errors)

    # Pressed top below housing rim.
    deep_travel = replace(spec, keycap=replace(k, travel_mm=11.0))
    assert any("proud of housing" in e for e in validate_spec(deep_travel).errors)

    # Tight hole clearance.
    tight_hole = replace(spec, housing=replace(h, hole_mm=28.0))
    assert any("Hole clearance" in e for e in validate_spec(tight_hole).errors)

    # Narrow side pocket traps flattened pleat leg.
    narrow_rim = replace(spec, housing=replace(h, rim_mm=8.0))
    assert any("pocket width" in e for e in validate_spec(narrow_rim).errors)

    # Tall protrusion clips lid while swinging shut.
    tall_cap = replace(spec, keycap=replace(k, upper_wall_mm=16.0))
    assert any("clips resting keycap" in e for e in validate_spec(tall_cap).errors)

    # Adjacent inward floor tabs overlap when taper < depth.
    bad_floor_tab = replace(spec, keycap=replace(k, floor_tab_taper_mm=6.0))
    assert any("floor_tab_taper" in e for e in validate_spec(bad_floor_tab).errors)

    # Corner tab taller than upper_wall interferes with slit legs.
    tall_corner = replace(spec, keycap=replace(k, upper_corner_tab_depth_mm=13.0))
    assert any("upper_corner_tab_depth" in e for e in validate_spec(tall_corner).errors)

    # Degenerate housing tab insets.
    bad_front_inset = replace(spec, housing=replace(h, lid_front_tab_inset_mm=25.0))
    assert any("lid_front_tab_inset" in e for e in validate_spec(bad_front_inset).errors)


def test_housing_floor_wall_orientations_place_hinge_at_bottom() -> None:
    size, height = 52.0, 20.0
    x3, y1 = 190.0, 57.0
    x2, x4, x5 = x3 - height, x3 + size, x3 + size + height
    y0, y2, y3 = y1 - height, y1 + size, y1 + size + height

    # Every wall maps local y=height onto its bottom_floor hinge edge and local y=0 onto its outer rim.
    tf_n, _, _ = housing_floor_wall_transform(x2, y1, size, height, "N")
    assert _apply_svg_transform(tf_n, 0, height) == pytest.approx((x3, y2))
    assert _apply_svg_transform(tf_n, size, 0) == pytest.approx((x2, y1))

    tf_s, _, _ = housing_floor_wall_transform(x4, y1, size, height, "S")
    assert _apply_svg_transform(tf_s, 0, height) == pytest.approx((x4, y1))
    assert _apply_svg_transform(tf_s, size, 0) == pytest.approx((x5, y2))

    tf_w, _, _ = housing_floor_wall_transform(x3, y0, size, height, "W")
    assert _apply_svg_transform(tf_w, 0, height) == pytest.approx((x3, y1))
    assert _apply_svg_transform(tf_w, size, 0) == pytest.approx((x4, y0))

    tf_e, _, _ = housing_floor_wall_transform(x3, y2, size, height, "E")
    assert _apply_svg_transform(tf_e, 0, height) == pytest.approx((x4, y2))
    assert _apply_svg_transform(tf_e, size, 0) == pytest.approx((x3, y3))

    # Housing top_with_hole flips over N_wall hinge so its local (0,0) lands on back-left (u=0, v=0).
    spec = load_spec(LARGE_SPEC)
    sheets = build_sheets(spec, load_design("poc_blank"))
    top_panel = next(p for p in sheets.housing.panels if p.part == "housing_top")
    assert _apply_svg_transform(top_panel.transform, 0, 0) == pytest.approx((sheets.housing.bottom_x - height, y1))
    assert _apply_svg_transform(top_panel.transform, size, 0) == pytest.approx((sheets.housing.bottom_x - height, y2))


def test_every_tab_inner_edge_has_fold_line() -> None:
    spec = load_spec(LARGE_SPEC)
    sheets = build_sheets(spec, load_design("poc_blank"))
    owners = (
        (
            "keycap",
            sheets.keycap.outer_contour,
            sheets.keycap.tabs,
            (*sheets.keycap.fold_segments, *sheets.keycap.valley_segments),
        ),
        (
            "housing",
            sheets.housing.outer_contour,
            sheets.housing.tabs,
            sheets.housing.fold_segments,
        ),
    )
    for name, outer_contour, tabs, all_folds in owners:
        outer_edges = tuple(
            (outer_contour[i], outer_contour[(i + 1) % len(outer_contour)]) for i in range(len(outer_contour))
        )
        for tab in tabs:
            inner_edges = [
                (tab.points[i], tab.points[(i + 1) % len(tab.points)])
                for i in range(len(tab.points))
                if not _edge_in_segments(tab.points[i], tab.points[(i + 1) % len(tab.points)], outer_edges)
            ]
            assert inner_edges, f"{name}/{tab.code}: missing inner fold edge"
            for a, b in inner_edges:
                assert _edge_in_segments(a, b, all_folds), f"{name}/{tab.code}: missing fold line {a}->{b}"


def test_all_pleat_clicker_designs_build_validate_and_show_key_guides() -> None:
    spec = load_spec(LARGE_SPEC)
    designs = list_designs()
    assert "poc_blank" in designs
    assert "example_classic" in designs

    for name in designs:
        skin = load_design(name)
        sheets = build_sheets(spec, skin)
        assert len(sheets.pages_svg) == 1
        report = validate_layout(
            spec,
            sheets.keycap,
            sheets.housing,
            reserved=sheets.reserved,
            bleed=sheets.bleed_mm,
        )
        assert report.ok, f"{name} errors: {report.errors}"
        svg = sheets.pages_svg[0]
        assert 'width="297mm" height="210mm"' in svg
        # 4 shoulder valley folds + 4 pin-prick crosses (4 lines each: halo + stroke x 2 axes)
        assert svg.count('class="valley"') == 5  # 4 shoulder folds + 1 legend sample
        assert svg.count('class="pin-cross"') == 8
        assert "바깥면(인쇄면)" in svg
        assert "한 덩어리" in svg
        assert "눌러 낮춘 채" in svg


def test_preset_paints_pleat_upper_and_outside_housing_tabs() -> None:
    from paperart.pleat_clicker.designs.preset import PleatPresetSkin

    spec = load_spec(LARGE_SPEC)
    skin = PleatPresetSkin(
        {
            "name": "color_check",
            "style": {"show_guides_on_art": False, "bleed_mm": 1.0},
            "keycap": {
                "top": {"type": "solid", "color": "#112233"},
                "wall": {"type": "solid", "color": "#44aacc"},
            },
            "housing": {
                "top": {"type": "solid", "color": "#8899aa"},
                "wall": {"type": "solid", "color": "#cc6677"},
                "bottom": {"type": "solid", "color": "#8899aa"},
            },
        }
    )
    svg = build_sheets(spec, skin).pages_svg[0]
    root = ET.fromstring(svg)
    ns = {"svg": "http://www.w3.org/2000/svg"}
    # Wall color continues onto upper pleat panels (visible through the 2mm hole gap).
    assert svg.count('fill="#44aacc"') == 12
    # Outside-wrapping housing tabs (7) + housing walls (4) share the wall color instead of glue hatch.
    assert svg.count('fill="#cc6677"') == 11
    # Regression guard: page-coordinate tab clipPaths must never share <g> with translate().
    tab_clips = [g for g in root.findall(".//svg:g[@clip-path]", ns) if "hs-tab-clip-" in g.attrib["clip-path"]]
    assert len(tab_clips) == 7
    for g in tab_clips:
        assert "transform" not in g.attrib
        inner = g.find("svg:g[@transform]", ns)
        assert inner is not None
        assert inner.find(".//svg:rect[@fill='#cc6677']", ns) is not None
    # Only the 8 keycap tabs (4 floor + 4 upper corner) remain hatched (+ 1 legend swatch).
    assert svg.count('class="glue"') == 9
    # Pin crosses stay rendered even with show_guides_on_art=False.
    assert svg.count('class="pin-cross"') == 8


def test_oversized_ruler_fails_layout_validation() -> None:
    spec = load_spec(LARGE_SPEC)
    bad_spec = replace(spec, print=replace(spec.print, ruler_mm=80.0))
    sheets = build_sheets(bad_spec, load_design("poc_blank"))
    report = validate_layout(bad_spec, sheets.keycap, sheets.housing, reserved=sheets.reserved, bleed=sheets.bleed_mm)
    assert not report.ok
    assert any("ruler" in e for e in report.errors)


def test_spring_spec_shares_cotton_base_dimensions_and_builds_cleanly() -> None:
    cotton_raw = json.loads(LARGE_SPEC.read_text(encoding="utf-8"))
    spring_raw = json.loads(SPRING_SPEC.read_text(encoding="utf-8"))
    for key in set(cotton_raw) - {"name", "description"}:
        assert spring_raw[key] == cotton_raw[key], f"Mismatch on '{key}' between large.json and large_spring.json"

    cotton_sheets = build_sheets(load_spec(LARGE_SPEC), load_design("poc_blank"))
    assert cotton_sheets.stiffeners == ()
    assert cotton_sheets.springs == ()

    spec = load_spec(SPRING_SPEC)
    for name in list_designs():
        sheets = build_sheets(spec, load_design(name))
        report = validate_layout(
            spec,
            sheets.keycap,
            sheets.housing,
            stiffeners=sheets.stiffeners,
            springs=sheets.springs,
            reserved=sheets.reserved,
            bleed=sheets.bleed_mm,
        )
        assert report.ok, f"{name} errors: {report.errors}"
        # Expect only the 0.76mm resting lid-swing warning (spring angle 15.6° is in range).
        assert len(report.warnings) == 1
        assert "Lid swing clearance" in report.warnings[0]
        assert len(sheets.stiffeners) == 4
        assert len(sheets.springs) == 2
        for s in sheets.springs:
            # 12 cells -> 11 creases: odds (1,3,5,7,9,11) mountain, evens (2,4,6,8,10) valley.
            assert len(s.mountain_segments) == 6
            assert len(s.valley_segments) == 5
            m_xs = [seg[0][0] for seg in s.mountain_segments]
            v_xs = [seg[0][0] for seg in s.valley_segments]
            assert m_xs == [pytest.approx(s.x + k * s.pitch) for k in (1, 3, 5, 7, 9, 11)]
            assert v_xs == [pytest.approx(s.x + k * s.pitch) for k in (2, 4, 6, 8, 10)]


def test_spring_and_stiffener_validation_rejects_bad_dimensions() -> None:
    spec = load_spec(SPRING_SPEC)
    assert spec.spring is not None and spec.stiffener is not None

    odd_cells = replace(spec, spring=replace(spec.spring, cells=11))
    assert any("even integer" in e for e in validate_spec(odd_cells).errors)

    too_few = replace(spec, spring=replace(spec.spring, cells=2))
    assert any("even integer" in e for e in validate_spec(too_few).errors)

    wide_pitch = replace(spec, spring=replace(spec.spring, cell_pitch_mm=12.0))
    assert any("pitch pair" in e for e in validate_spec(wide_pitch).errors)

    wide_strip = replace(spec, spring=replace(spec.spring, width_mm=25.0))
    assert any("Spring width" in e for e in validate_spec(wide_strip).errors)

    big_stiffener = replace(spec, stiffener=replace(spec.stiffener, size_mm=25.0))
    assert any("Stiffener size" in e for e in validate_spec(big_stiffener).errors)

    # Stiffener overlapping the keycap cross arm must fail validate_layout.
    sheets = build_sheets(spec, load_design("poc_blank"))
    bad_pads = (replace(sheets.stiffeners[0], x=50.0, y=50.0), *sheets.stiffeners[1:])
    report = validate_layout(
        spec,
        sheets.keycap,
        sheets.housing,
        stiffeners=bad_pads,
        springs=sheets.springs,
        reserved=sheets.reserved,
        bleed=sheets.bleed_mm,
    )
    assert not report.ok
    assert any("overlaps keycap-" in e for e in report.errors)

    # Excessive compressed bulk fails validate_spec.
    thick_paper = replace(spec, paper=replace(spec.paper, thickness_mm=1.0))
    assert any("Compressed spring" in e for e in validate_spec(thick_paper).errors)


def test_pleat_layout_rejects_excessive_bleed() -> None:
    spec = load_spec(LARGE_SPEC)
    sheets = build_sheets(spec, load_design("poc_blank"))
    report = validate_layout(spec, sheets.keycap, sheets.housing, reserved=sheets.reserved, bleed=10.0)
    assert not report.ok


def test_wall_wing_spec_parity_layout_and_pin_marks() -> None:
    cotton_raw = json.loads(LARGE_SPEC.read_text(encoding="utf-8"))
    wing_raw = json.loads(WALL_WING_SPEC.read_text(encoding="utf-8"))
    for key in ("page", "paper", "housing", "print"):
        assert wing_raw[key] == cotton_raw[key], f"Mismatch on '{key}' between large.json and large_wall_wing.json"
    allowed_keycap_diffs = {"pleat_segment_mm", "floor_tab_depth_mm", "floor_tab_taper_mm"}
    for key in cotton_raw["keycap"]:
        if key not in allowed_keycap_diffs:
            assert wing_raw["keycap"][key] == cotton_raw["keycap"][key], f"Unexpected keycap diff on '{key}'"

    spec = load_spec(WALL_WING_SPEC)
    assert spec.wall_wing is not None
    assert spec.wall_wing_natural_stop_mm == pytest.approx(18.9545, abs=1e-3)
    peak_knee = max(
        pos[1]
        for step in range(101)
        if (
            pos := spec.wall_wing_knee_pos_mm(
                spec.keycap.rest_shoulder_height_mm - spec.keycap.travel_mm * step / 100.0
            )
        )
        is not None
    )
    assert peak_knee == pytest.approx(15.21, abs=0.05)

    ns = {"svg": "http://www.w3.org/2000/svg"}
    for name in list_designs():
        sheets = build_sheets(spec, load_design(name))
        report = validate_layout(
            spec,
            sheets.keycap,
            sheets.housing,
            reserved=sheets.reserved,
            bleed=sheets.bleed_mm,
        )
        assert report.ok, f"{name} errors: {report.errors}"
        assert len(report.warnings) == 1
        assert "Lid swing clearance" in report.warnings[0]
        hs = sheets.housing
        # Centered 30x30mm bottom hole (11mm rim on all 4 sides).
        assert hs.bottom_hole_size == pytest.approx(30.0)
        assert hs.bottom_hole_x == pytest.approx(hs.bottom_x + 11.0)
        assert hs.bottom_hole_y == pytest.approx(hs.bottom_y + 11.0)

        svg = sheets.pages_svg[0]
        root = ET.fromstring(svg)
        # 8 outer-wall pin marks (2 lines each: x/y) and no floor pin crosses.
        assert svg.count('class="pin-cross"') == 16
        assert "십자 4곳" not in svg
        assert "바닥 구멍" in svg
        assert "여유0" not in svg
        assert "바닥에서 0mm 위" not in svg
        assert "바닥 접는 선까지" in svg
        assert "바닥 모서리에" in svg
        assert "표시 2곳에" in svg
        assert "풀칠8" in svg

        # Verify bottom hole cut rect is actually rendered at the centered hole coordinates.
        cut_rects = [
            r
            for r in root.findall(".//svg:g[@id='pleat-housing']//svg:rect[@class='cut']", ns)
            if math.isclose(float(r.attrib["x"]), hs.bottom_hole_x, abs_tol=1e-2)
            and math.isclose(float(r.attrib["y"]), hs.bottom_hole_y, abs_tol=1e-2)
            and math.isclose(float(r.attrib["width"]), 30.0, abs_tol=1e-2)
            and math.isclose(float(r.attrib["height"]), 30.0, abs_tol=1e-2)
        ]
        assert len(cut_rects) == 1

        # Verify W1..W4 edge labels sit on the correct rim sides of housing_bottom.
        rim_labels = {
            (t.text or ""): (float(t.attrib["x"]), float(t.attrib["y"]))
            for t in root.findall(".//svg:g[@id='pleat-housing']//svg:text", ns)
            if (t.text or "").startswith("W")
        }
        assert set(rim_labels) == {"W1(뒷)", "W2(오른)", "W3(앞)", "W4(왼)"}
        assert rim_labels["W1(뒷)"][0] == pytest.approx(hs.bottom_x + 5.5, abs=1e-2)
        assert rim_labels["W2(오른)"][1] == pytest.approx(hs.bottom_y + hs.size - 5.5, abs=1e-2)
        assert rim_labels["W3(앞)"][0] == pytest.approx(hs.bottom_x + hs.size - 5.5, abs=1e-2)
        assert rim_labels["W4(왼)"][1] == pytest.approx(hs.bottom_y + 5.5, abs=1e-2)

    # Verify all 8 outer-wall pin marks (both x and y, asymmetric anchor 8mm vs 20mm wall height).
    hs = build_sheets(spec, load_design("poc_blank")).housing
    lx0, lx1 = 13.0, 39.0
    y1, y2 = hs.top_y, hs.top_y + hs.size
    expected_marks = (
        (hs.bottom_x - 8.0, y2 - lx0),
        (hs.bottom_x - 8.0, y2 - lx1),
        (hs.bottom_x + hs.size + 8.0, y1 + lx0),
        (hs.bottom_x + hs.size + 8.0, y1 + lx1),
        (hs.bottom_x + lx0, y1 - 8.0),
        (hs.bottom_x + lx1, y1 - 8.0),
        (hs.bottom_x + hs.size - lx0, y2 + 8.0),
        (hs.bottom_x + hs.size - lx1, y2 + 8.0),
    )
    assert len(hs.wall_pin_marks) == 8
    for actual, expected in zip(hs.wall_pin_marks, expected_marks, strict=True):
        assert actual == pytest.approx(expected)

    # Verify non-flush glue tab branch renders clearance margin and legacy step text.
    gap_spec = replace(spec, keycap=replace(spec.keycap, floor_tab_depth_mm=6.0))
    gap_svg = build_sheets(gap_spec, load_design("poc_blank")).pages_svg[0]
    assert "풀칠6" in gap_svg
    assert "여유2" in gap_svg
    assert "바닥에서 2mm 위" in gap_svg
    assert "바닥 모서리에" not in gap_svg


def test_wall_wing_validation_rejects_bad_dimensions_and_conflicts() -> None:
    spec = load_spec(WALL_WING_SPEC)
    spring_spec = load_spec(SPRING_SPEC)
    assert spec.wall_wing is not None

    combined = replace(spec, spring=spring_spec.spring, stiffener=spring_spec.stiffener)
    assert any("cannot be combined" in e for e in validate_spec(combined).errors)

    over_center = replace(spec, wall_wing=replace(spec.wall_wing, anchor_height_mm=9.0))
    assert any("over-center" in e for e in validate_spec(over_center).errors)

    short_wing = replace(spec, keycap=replace(spec.keycap, pleat_segment_mm=7.5))
    assert any("must exceed resting span" in e for e in validate_spec(short_wing).errors)

    high_stop = replace(spec, keycap=replace(spec.keycap, pleat_segment_mm=9.5))
    high_report = validate_spec(high_stop)
    assert any("natural stop height" in e for e in high_report.errors)
    assert any("sideways play" in w for w in high_report.warnings)

    knee_hits_lid = replace(spec, keycap=replace(spec.keycap, pleat_segment_mm=12.0))
    assert any("knee peak" in e for e in validate_spec(knee_hits_lid).errors)

    tab_hits_floor = replace(spec, keycap=replace(spec.keycap, floor_tab_depth_mm=8.5))
    assert any("anchor_height_mm" in e for e in validate_spec(tab_hits_floor).errors)

    zero_bottom_hole = replace(spec, wall_wing=replace(spec.wall_wing, bottom_hole_mm=0.0))
    assert any("must be > 0" in e for e in validate_spec(zero_bottom_hole).errors)

    thin_bottom_rim = replace(spec, wall_wing=replace(spec.wall_wing, bottom_hole_mm=46.0))
    assert any("minimum for wall rigidity" in e for e in validate_spec(thin_bottom_rim).errors)

    # Pin mark outside its wall panel must fail validate_layout.
    sheets = build_sheets(spec, load_design("poc_blank"))
    bad_hs = replace(sheets.housing, wall_pin_marks=((1.0, 1.0), *sheets.housing.wall_pin_marks[1:]))
    bad_report = validate_layout(spec, sheets.keycap, bad_hs, reserved=sheets.reserved, bleed=sheets.bleed_mm)
    assert not bad_report.ok
    assert any("outside its wall panel" in e for e in bad_report.errors)
