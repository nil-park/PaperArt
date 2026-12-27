"""Geometric, kinematic, orientation, and layout tests for the 1-key wall-wing clicker."""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import pytest

from paperart.clicker.designs import list_designs, load_design
from paperart.clicker.designs.preset import ClickerPresetSkin
from paperart.clicker.geometry import housing_floor_wall_transform
from paperart.clicker.layout import build_sheets
from paperart.clicker.spec import load_spec
from paperart.clicker.validate import validate_layout, validate_spec
from paperart.net import on_segment, orient

ROOT = Path(__file__).resolve().parents[1]
STANDARD_SPEC = ROOT / "specs" / "clicker" / "standard.json"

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


def test_standard_spec_passes_validation_cleanly() -> None:
    spec = load_spec(STANDARD_SPEC)
    report = validate_spec(spec)
    assert report.ok, f"Unexpected errors: {report.errors}"
    assert len(report.warnings) == 1
    assert "Lid swing clearance" in report.warnings[0]


def test_housing_floor_wall_orientations_place_hinge_at_bottom() -> None:
    size, height = 52.0, 20.0
    x3, y1 = 190.0, 57.0
    x2, x4, x5 = x3 - height, x3 + size, x3 + size + height
    y0, y2, y3 = y1 - height, y1 + size, y1 + size + height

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

    spec = load_spec(STANDARD_SPEC)
    sheets = build_sheets(spec, load_design("poc_blank"))
    top_panel = next(p for p in sheets.housing.panels if p.part == "housing_top")
    assert _apply_svg_transform(top_panel.transform, 0, 0) == pytest.approx((sheets.housing.bottom_x - height, y1))
    assert _apply_svg_transform(top_panel.transform, size, 0) == pytest.approx((sheets.housing.bottom_x - height, y2))


def test_every_tab_inner_edge_has_fold_line() -> None:
    spec = load_spec(STANDARD_SPEC)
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


def test_preset_paints_upper_wings_and_outside_housing_tabs() -> None:
    spec = load_spec(STANDARD_SPEC)
    skin = ClickerPresetSkin(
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
    assert svg.count('fill="#44aacc"') == 12
    assert svg.count('fill="#cc6677"') == 11
    # Regression guard: page-coordinate tab clipPaths must never share <g> with translate().
    tab_clips = [g for g in root.findall(".//svg:g[@clip-path]", ns) if "hs-tab-clip-" in g.attrib["clip-path"]]
    assert len(tab_clips) == 7
    for g in tab_clips:
        assert "transform" not in g.attrib
        inner = g.find("svg:g[@transform]", ns)
        assert inner is not None
        assert inner.find(".//svg:rect[@fill='#cc6677']", ns) is not None
    assert svg.count('class="glue"') == 9
    assert svg.count('class="pin-cross"') == 16


def test_all_clicker_designs_build_validate_and_show_pin_marks() -> None:
    spec = load_spec(STANDARD_SPEC)
    designs = list_designs()
    assert "poc_blank" in designs
    assert "example_classic" in designs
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
    for name in designs:
        sheets = build_sheets(spec, load_design(name))
        assert len(sheets.pages_svg) == 1
        report = validate_layout(spec, sheets.keycap, sheets.housing, reserved=sheets.reserved, bleed=sheets.bleed_mm)
        assert report.ok, f"{name} errors: {report.errors}"
        assert len(report.warnings) == 1
        assert "Lid swing clearance" in report.warnings[0]

        hs = sheets.housing
        assert hs.bottom_hole_size == pytest.approx(30.0)
        assert hs.bottom_hole_x == pytest.approx(hs.bottom_x + 11.0)
        assert hs.bottom_hole_y == pytest.approx(hs.bottom_y + 11.0)

        svg = sheets.pages_svg[0]
        assert 'width="297mm" height="210mm"' in svg
        root = ET.fromstring(svg)
        assert svg.count('class="valley"') == 5
        assert svg.count('class="pin-cross"') == 16
        assert "바닥 구멍" in svg
        assert "여유0" not in svg
        assert "바닥 접는 선까지" in svg
        assert "바닥 모서리에" in svg
        assert "표시 2곳에" in svg
        assert "풀칠8" in svg

        cut_rects = [
            r
            for r in root.findall(".//svg:g[@id='clicker-housing']//svg:rect[@class='cut']", ns)
            if math.isclose(float(r.attrib["x"]), hs.bottom_hole_x, abs_tol=1e-2)
            and math.isclose(float(r.attrib["y"]), hs.bottom_hole_y, abs_tol=1e-2)
            and math.isclose(float(r.attrib["width"]), 30.0, abs_tol=1e-2)
            and math.isclose(float(r.attrib["height"]), 30.0, abs_tol=1e-2)
        ]
        assert len(cut_rects) == 1

        rim_labels = {
            (t.text or ""): (float(t.attrib["x"]), float(t.attrib["y"]))
            for t in root.findall(".//svg:g[@id='clicker-housing']//svg:text", ns)
            if (t.text or "").startswith("W")
        }
        assert set(rim_labels) == {"W1(뒷)", "W2(오른)", "W3(앞)", "W4(왼)"}
        assert rim_labels["W1(뒷)"][0] == pytest.approx(hs.bottom_x + 5.5, abs=1e-2)
        assert rim_labels["W2(오른)"][1] == pytest.approx(hs.bottom_y + hs.size - 5.5, abs=1e-2)
        assert rim_labels["W3(앞)"][0] == pytest.approx(hs.bottom_x + hs.size - 5.5, abs=1e-2)
        assert rim_labels["W4(왼)"][1] == pytest.approx(hs.bottom_y + 5.5, abs=1e-2)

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

    gap_spec = replace(spec, keycap=replace(spec.keycap, floor_tab_depth_mm=6.0))
    gap_svg = build_sheets(gap_spec, load_design("poc_blank")).pages_svg[0]
    assert "풀칠6" in gap_svg
    assert "여유2" in gap_svg
    assert "바닥에서 2mm 위" in gap_svg
    assert "바닥 모서리에" not in gap_svg


def test_validation_rejects_bad_dimensions_and_layout() -> None:
    spec = load_spec(STANDARD_SPEC)
    k = spec.keycap
    h = spec.housing
    ww = spec.wall_wing

    assert any("proud of housing" in e for e in validate_spec(replace(spec, keycap=replace(k, travel_mm=11.0))).errors)
    assert any("Hole clearance" in e for e in validate_spec(replace(spec, housing=replace(h, hole_mm=28.0))).errors)
    assert any(
        "clips resting keycap" in e for e in validate_spec(replace(spec, keycap=replace(k, upper_wall_mm=16.0))).errors
    )
    assert any(
        "upper_corner_tab_depth" in e
        for e in validate_spec(replace(spec, keycap=replace(k, upper_corner_tab_depth_mm=13.0))).errors
    )
    assert any(
        "lid_front_tab_inset" in e
        for e in validate_spec(replace(spec, housing=replace(h, lid_front_tab_inset_mm=25.0))).errors
    )
    assert any(
        "over-center" in e for e in validate_spec(replace(spec, wall_wing=replace(ww, anchor_height_mm=9.0))).errors
    )
    assert any(
        "must exceed resting span" in e
        for e in validate_spec(replace(spec, keycap=replace(k, pleat_segment_mm=7.5))).errors
    )
    high_report = validate_spec(replace(spec, keycap=replace(k, pleat_segment_mm=9.5)))
    assert any("natural stop height" in e for e in high_report.errors)
    assert any("sideways play" in w for w in high_report.warnings)
    assert any("knee peak" in e for e in validate_spec(replace(spec, keycap=replace(k, pleat_segment_mm=12.0))).errors)
    assert any(
        "anchor_height_mm" in e for e in validate_spec(replace(spec, keycap=replace(k, floor_tab_depth_mm=8.5))).errors
    )
    assert any(
        "must be > 0" in e for e in validate_spec(replace(spec, wall_wing=replace(ww, bottom_hole_mm=0.0))).errors
    )
    assert any(
        "minimum for wall rigidity" in e
        for e in validate_spec(replace(spec, wall_wing=replace(ww, bottom_hole_mm=46.0))).errors
    )

    bad_ruler = replace(spec, print=replace(spec.print, ruler_mm=80.0))
    ruler_sheets = build_sheets(bad_ruler, load_design("poc_blank"))
    assert any(
        "ruler" in e
        for e in validate_layout(
            bad_ruler,
            ruler_sheets.keycap,
            ruler_sheets.housing,
            reserved=ruler_sheets.reserved,
            bleed=ruler_sheets.bleed_mm,
        ).errors
    )

    sheets = build_sheets(spec, load_design("poc_blank"))
    assert not validate_layout(spec, sheets.keycap, sheets.housing, reserved=sheets.reserved, bleed=10.0).ok

    bad_hs = replace(sheets.housing, wall_pin_marks=((1.0, 1.0), *sheets.housing.wall_pin_marks[1:]))
    bad_pin = validate_layout(spec, sheets.keycap, bad_hs, reserved=sheets.reserved, bleed=sheets.bleed_mm)
    assert any("outside its wall panel" in e for e in bad_pin.errors)
