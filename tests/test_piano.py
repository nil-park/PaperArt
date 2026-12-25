"""Geometric, kinematic, and layout tests for the 1-octave hinged paper mini piano."""

from __future__ import annotations

import itertools
import math
from dataclasses import replace
from pathlib import Path

import pytest

from paperart.net import on_segment, orient
from paperart.piano.designs import list_designs, load_design
from paperart.piano.layout import build_sheets
from paperart.piano.spec import compute_key_slots, load_spec
from paperart.piano.validate import validate_layout, validate_spec

ROOT = Path(__file__).resolve().parents[1]
STANDARD_SPEC = ROOT / "specs" / "piano" / "standard.json"


def test_standard_spec_passes_validation() -> None:
    spec = load_spec(STANDARD_SPEC)
    report = validate_spec(spec)
    assert report.ok, f"Unexpected errors: {report.errors}"
    assert report.warnings == [], f"Unexpected warnings: {report.warnings}"


def test_mount_height_and_travel_invariant() -> None:
    spec = load_spec(STANDARD_SPEC)
    assert spec.keyboard.mount_height_mm - spec.keyboard.white_wall_height_mm == pytest.approx(spec.keyboard.travel_mm)

    broken = replace(spec, keyboard=replace(spec.keyboard, mount_height_mm=spec.keyboard.white_wall_height_mm))
    report = validate_spec(broken)
    assert not report.ok
    assert any("mount_height" in e for e in report.errors)

    zero_travel = replace(spec, keyboard=replace(spec.keyboard, travel_mm=0.0, mount_height_mm=12.0))
    assert not validate_spec(zero_travel).ok


def test_kinematics_chamfer_front_rail_and_pressed_black_height() -> None:
    spec = load_spec(STANDARD_SPEC)
    k = spec.keyboard
    theta_w = math.asin(k.travel_mm / k.white_length_mm)
    theta_b = math.asin(k.travel_mm / k.black_length_mm)
    assert k.rear_chamfer_mm >= k.white_wall_height_mm * math.sin(theta_w)
    assert k.rear_chamfer_mm >= (k.black_wall_height_mm - k.black_rear_drop_mm) * math.sin(theta_b)
    assert (k.mount_height_mm + k.black_rear_drop_mm) - k.travel_mm > k.mount_height_mm

    bad_chamfer = replace(spec, keyboard=replace(k, rear_chamfer_mm=0.5))
    assert any("rear_chamfer" in e for e in validate_spec(bad_chamfer).errors)

    bad_rail = replace(spec, housing=replace(spec.housing, front_rail_gap_mm=0.5))
    assert any("front_rail_gap" in e for e in validate_spec(bad_rail).errors)

    over_travel = replace(
        spec,
        keyboard=replace(k, travel_mm=8.0, mount_height_mm=k.white_wall_height_mm + 8.0),
    )
    assert any("Pressed black key" in e for e in validate_spec(over_travel).errors)


def test_key_slots_and_rear_markers_share_exact_positions() -> None:
    spec = load_spec(STANDARD_SPEC)
    whites, blacks = compute_key_slots(spec)
    by_note = {s.note: s for s in (*whites, *blacks)}

    assert by_note["C"].stem_center == pytest.approx(7.5)
    assert by_note["D"].stem_center == pytest.approx(33.0)
    assert by_note["E"].stem_center == pytest.approx(58.5)
    assert by_note["F"].stem_center == pytest.approx(73.5)
    assert by_note["G"].stem_center == pytest.approx(99.0)
    assert by_note["A"].stem_center == pytest.approx(121.0)
    assert by_note["B"].stem_center == pytest.approx(146.5)

    assert by_note["C#"].stem_center == pytest.approx(22.0)
    assert by_note["D#"].stem_center == pytest.approx(44.0)
    assert by_note["F#"].stem_center == pytest.approx(88.0)
    assert by_note["G#"].stem_center == pytest.approx(110.0)
    assert by_note["A#"].stem_center == pytest.approx(132.0)

    # All 12 rear stems stay disjoint with 1.5 mm gap around black keys.
    ordered = sorted((*whites, *blacks), key=lambda s: s.stem_x0)
    for cur, nxt in itertools.pairwise(ordered):
        assert nxt.stem_x0 - cur.stem_x1 >= 0.99

    # Rear box markers match key slots shifted by marker_offset_x_mm.
    sheets = build_sheets(spec, load_design("poc_blank"))
    assert len(sheets.rear_box.markers) == 12
    ox = sheets.rear_box.x0 + sheets.rear_box.depth + spec.marker_offset_x_mm
    for slot, mx0, _, mx1, _ in sheets.rear_box.markers:
        assert mx0 == pytest.approx(ox + slot.stem_x0)
        assert mx1 == pytest.approx(ox + slot.stem_x1)


def test_l_key_cutout_orientation_not_mirrored() -> None:
    spec = load_spec(STANDARD_SPEC)
    sheets = build_sheets(spec, load_design("poc_blank"))
    white_by_note = {wk.slot.note: wk for wk in sheets.white_keys}

    for note in ("C", "F"):
        wk = white_by_note[note]
        assert wk.slot.shape == "L_right"
        assert wk.stem_box[0] == pytest.approx(wk.front_box[0])
        assert wk.stem_box[2] < wk.front_box[2]

    for note in ("E", "B"):
        wk = white_by_note[note]
        assert wk.slot.shape == "L_left"
        assert wk.stem_box[2] == pytest.approx(wk.front_box[2])
        assert wk.stem_box[0] > wk.front_box[0]


def test_keel_rib_crosses_step_and_clears_spring_and_floor() -> None:
    spec = load_spec(STANDARD_SPEC)
    assert spec.keel_rib.end_y_mm > spec.keyboard.white_step_y_mm
    spring_y0 = spec.keyboard.white_length_mm - 2.0 - spec.spring.white_cell_pitch_mm
    assert spec.keel_rib.end_y_mm < spring_y0

    short_rib = replace(spec, keel_rib=replace(spec.keel_rib, end_y_mm=39.0))
    assert any("cross white step" in e for e in validate_spec(short_rib).errors)

    colliding_rib = replace(spec, keel_rib=replace(spec.keel_rib, end_y_mm=53.0))
    assert any("overlaps white spring" in e for e in validate_spec(colliding_rib).errors)

    tall_rib = replace(spec, keel_rib=replace(spec.keel_rib, height_mm=15.0))
    assert any("tray floor" in e for e in validate_spec(tall_rib).errors)


def test_all_piano_designs_build_and_validate_cleanly() -> None:
    spec = load_spec(STANDARD_SPEC)
    designs = list_designs()
    assert "poc_blank" in designs
    assert "example_classic" in designs
    for name in designs:
        skin = load_design(name)
        sheets = build_sheets(spec, skin)
        assert len(sheets.pages_svg) == 3
        report = validate_layout(
            spec,
            sheets.black_keys,
            sheets.white_keys,
            sheets.keel_ribs,
            sheets.tray,
            sheets.rear_box,
            sheets.front_rail,
            sheets.header_box,
            sheets.black_springs,
            sheets.white_springs,
            p1_reserved=sheets.p1_reserved,
            p2_reserved=sheets.p2_reserved,
            p3_reserved=sheets.p3_reserved,
            bleed=sheets.bleed_mm,
        )
        assert report.ok, f"{name} errors: {report.errors}"
        assert report.warnings == [], f"{name} warnings: {report.warnings}"
        for idx, svg in enumerate(sheets.pages_svg, start=1):
            assert 'width="297mm" height="210mm"' in svg, f"{name} page {idx} wrong page size"


def test_piano_layout_rejects_bleed_overlap() -> None:
    spec = load_spec(STANDARD_SPEC)
    # Build sheets must not raise on validation failure; build.py reports errors cleanly.
    sheets = build_sheets(spec, load_design("poc_blank"))
    report = validate_layout(
        spec,
        sheets.black_keys,
        sheets.white_keys,
        sheets.keel_ribs,
        sheets.tray,
        sheets.rear_box,
        sheets.front_rail,
        sheets.header_box,
        sheets.black_springs,
        sheets.white_springs,
        p1_reserved=sheets.p1_reserved,
        p2_reserved=sheets.p2_reserved,
        p3_reserved=sheets.p3_reserved,
        bleed=5.0,
    )
    assert not report.ok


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


def test_every_tab_inner_edge_has_fold_line() -> None:
    spec = load_spec(STANDARD_SPEC)
    sheets = build_sheets(spec, load_design("poc_blank"))
    owners = (
        *sheets.black_keys,
        *sheets.white_keys,
        sheets.rear_box,
        sheets.front_rail,
        sheets.header_box,
    )
    for owner in owners:
        outer_edges = tuple(
            (owner.outer_contour[i], owner.outer_contour[(i + 1) % len(owner.outer_contour)])
            for i in range(len(owner.outer_contour))
        )
        for tab in owner.tabs:
            inner_edges = [
                (tab.points[i], tab.points[(i + 1) % len(tab.points)])
                for i in range(len(tab.points))
                if not _edge_in_segments(tab.points[i], tab.points[(i + 1) % len(tab.points)], outer_edges)
            ]
            assert inner_edges, f"{tab.code}: expected at least one inner fold edge"
            for a, b in inner_edges:
                assert _edge_in_segments(a, b, owner.fold_segments), f"{tab.code}: missing fold line {a}->{b}"


def test_spec_validation_rejects_degenerate_dimensions() -> None:
    spec = load_spec(STANDARD_SPEC)

    bad_header = replace(spec, housing=replace(spec.housing, header_setback_mm=25.0))
    assert any("header_depth" in e for e in validate_spec(bad_header).errors)

    bad_spring = replace(spec, spring=replace(spec.spring, white_cell_pitch_mm=1.0))
    assert any("White spring active length" in e for e in validate_spec(bad_spring).errors)

    bad_black_spring = replace(spec, spring=replace(spec.spring, black_cell_pitch_mm=1.0))
    assert any("Black spring active length" in e for e in validate_spec(bad_black_spring).errors)

    bad_rib = replace(spec, keel_rib=replace(spec.keel_rib, height_mm=12.5))
    assert any("exceeds white key wall height" in e for e in validate_spec(bad_rib).errors)

    bad_tray = replace(spec, housing=replace(spec.housing, tray_wall_height_mm=0.0))
    assert any("tray_wall_height" in e for e in validate_spec(bad_tray).errors)

    tall_tray_front = replace(spec, housing=replace(spec.housing, tray_front_wall_height_mm=15.0))
    assert any("exceeds pressed white key front height" in e for e in validate_spec(tall_tray_front).errors)

    long_taper = replace(spec, housing=replace(spec.housing, tray_wall_taper_mm=75.0))
    assert any("ramp rises above pressed key" in e for e in validate_spec(long_taper).errors)

    tall_tray_rear = replace(spec, housing=replace(spec.housing, tray_wall_height_mm=22.0))
    assert any("tray_wall_height" in e and "mount_height" in e for e in validate_spec(tall_tray_rear).errors)

    bad_hinge = replace(spec, keyboard=replace(spec.keyboard, hinge_tab_depth_mm=25.0))
    assert any("hinge_tab_depth" in e for e in validate_spec(bad_hinge).errors)


def test_valley_fold_and_always_on_guides_rendered_on_color_preset() -> None:
    spec = load_spec(STANDARD_SPEC)
    sheets = build_sheets(spec, load_design("example_classic"))
    assert sheets.pages_svg[0].count('class="valley"') == 7
    assert "뒤쪽 박스 부착 위치" in sheets.pages_svg[0]
    assert "앞쪽 레일 부착 위치" in sheets.pages_svg[0]
    assert "앞" in sheets.pages_svg[1]
    assert "빗금 반대 면" in sheets.pages_svg[2]


def test_preset_paint_box_dispatches_header_box_top() -> None:
    from paperart.piano.designs.base import PianoBoxCtx
    from paperart.piano.designs.preset import PianoPresetSkin

    skin = PianoPresetSkin(
        {
            "name": "test_box",
            "boxes": {
                "header_box": {
                    "default": {"type": "solid", "color": "#111111"},
                    "top": {"type": "solid", "color": "#22cc33"},
                },
                "rear_box": {
                    "default": {"type": "solid", "color": "#111111"},
                    "top": {"type": "solid", "color": "#3366cc"},
                },
                "front_rail": {
                    "default": {"type": "solid", "color": "#111111"},
                    "top": {"type": "solid", "color": "#cc6633"},
                },
            },
        }
    )
    assert "#22cc33" in skin.paint_box(PianoBoxCtx("header_box", "header_box_top", 155.0, 18.5))
    assert "#3366cc" in skin.paint_box(PianoBoxCtx("rear_box", "rear_box_top", 155.0, 20.0))
    assert "#cc6633" in skin.paint_box(PianoBoxCtx("front_rail", "front_rail_top", 155.0, 10.0))
    spec = load_spec(STANDARD_SPEC)
    sheets = build_sheets(spec, skin)
    # Regression guard: header_box is an open-bottom 3-band lid (no header_box_bottom panel).
    assert all(p.part != "header_box_bottom" for p in sheets.header_box.panels)
    assert len(sheets.header_box.tabs) == 6
    # Regression guard: build_sheets must emit header_box_top so preset top artwork is actually painted.
    assert "#22cc33" in sheets.pages_svg[2]
