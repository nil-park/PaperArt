"""Geometric, kinematic, seam-continuity, tab-fit, and preview tests for the hexa-kaleidocycle."""

from __future__ import annotations

import base64
import json
import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import pytest

from paperart.kaleidocycle.designs import list_designs, load_design
from paperart.kaleidocycle.designs.preset import KaleidocyclePresetSkin
from paperart.kaleidocycle.geometry import (
    BAND_DISPLAY_PHASES_DEG,
    apply_affine,
    build_kaleidocycle_net,
    build_ring_hinges,
    compute_min_inner_radius,
)
from paperart.kaleidocycle.layout import build_sheets
from paperart.kaleidocycle.preview import build_preview_html
from paperart.kaleidocycle.spec import load_spec
from paperart.kaleidocycle.validate import validate_layout, validate_spec

ROOT = Path(__file__).resolve().parents[1]
STANDARD_SPEC = ROOT / "specs" / "kaleidocycle" / "standard.json"


def _dist3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.dist(a, b)


def test_standard_spec_kinematics_preserve_all_edge_lengths() -> None:
    spec = load_spec(STANDARD_SPEC)
    report = validate_spec(spec)
    assert report.ok, f"Unexpected errors: {report.errors}"
    assert report.warnings == []

    a = spec.ring.edge_mm
    l_edge = spec.ring.lateral_edge_mm
    assert compute_min_inner_radius(spec, steps=360) == pytest.approx(spec.ring.inner_radius_mm, abs=0.05)
    assert spec.ring.inner_radius_mm > 1.3

    for deg in range(0, 360, 15):
        hinges = build_ring_hinges(spec, float(deg))
        for k in range(6):
            p0, p1 = hinges[k]
            q0, q1 = hinges[(k + 1) % 6]
            assert _dist3(p0, p1) == pytest.approx(a, abs=1e-9)
            for p in (p0, p1):
                for q in (q0, q1):
                    assert _dist3(p, q) == pytest.approx(l_edge, abs=1e-9)


def test_width_ratio_bounds_center_hole_and_self_intersection() -> None:
    spec = load_spec(STANDARD_SPEC)

    narrow = replace(spec, ring=replace(spec.ring, width_ratio=0.95))
    assert compute_min_inner_radius(narrow, steps=360) < 0.0
    assert any("self-intersects" in e for e in validate_spec(narrow).errors)

    exact = replace(spec, ring=replace(spec.ring, width_ratio=1.0))
    assert compute_min_inner_radius(exact, steps=360) == pytest.approx(0.0, abs=1e-3)
    exact_report = validate_spec(exact)
    assert exact_report.ok
    assert any("tight" in w for w in exact_report.warnings)

    equilateral = replace(spec, ring=replace(spec.ring, width_ratio=math.sqrt(3.0) / 2.0))
    assert any("self-intersects" in e for e in validate_spec(equilateral).errors)


def test_net_topology_affine_mapping_and_top_tip_at_center() -> None:
    spec = load_spec(STANDARD_SPEC)
    net = build_kaleidocycle_net(spec, 10.0, 30.0)
    assert len(net.triangles) == 24
    assert len(net.mountain_diagonals) == 8
    assert len(net.hinge_verticals) == 6
    assert len(net.tabs) == 8

    for tri in net.triangles:
        for src_pt, dst_pt in zip(tri.image_pts, tri.points_2d, strict=True):
            mapped = apply_affine(tri.image_to_sheet, src_pt)
            assert mapped == pytest.approx(dst_pt, abs=1e-6)
        r_top = math.hypot(*tri.image_pts[0])
        r_bot = math.hypot(*tri.image_pts[1])
        assert r_top == pytest.approx(spec.ring.inner_radius_mm, abs=1e-6)
        assert r_bot == pytest.approx(spec.ring.outer_radius_mm, abs=1e-6)

    # All 4 bands must preserve chirality (printed face outward toward +Z) at their display phase.
    for band, phase in enumerate(BAND_DISPLAY_PHASES_DEG):
        hinges = build_ring_hinges(spec, phase)
        for sample in (t for t in net.triangles if t.band == band):
            v0, v1, v2 = (hinges[c][r % 2] for c, r in sample.mesh_ids)
            e1 = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
            e2 = (v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2])
            nz = e1[0] * e2[1] - e1[1] * e2[0]
            p0, p1, p2 = sample.points_2d
            det2 = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
            tet_idx = sample.axis_col if sample.side == "R" else (sample.axis_col - 1) % 6
            tet_pts = [*hinges[tet_idx], *hinges[(tet_idx + 1) % 6]]
            ctr_z = sum(p[2] for p in tet_pts) / 4.0
            fc_z = (v0[2] + v1[2] + v2[2]) / 3.0
            assert (fc_z - ctr_z) > 0.0
            assert (det2 < 0.0) == (nz > 0.0)


def test_all_kaleidocycle_designs_build_validate_and_export_preview() -> None:
    spec = load_spec(STANDARD_SPEC)
    designs = list_designs()
    assert "poc_blank" in designs
    assert "example_classic" in designs

    for name in designs:
        skin = load_design(name)
        bundle = build_sheets(spec, skin)
        assert len(bundle.pages_svg) == 1
        report = validate_layout(spec, bundle.net, reserved=bundle.reserved, bleed=bundle.bleed_mm)
        assert report.ok, f"{name} errors: {report.errors}"
        svg = bundle.pages_svg[0]
        assert 'width="297mm" height="210mm"' in svg
        root = ET.fromstring(svg)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        net_group = root.find(".//svg:g[@id='kaleidocycle-net']", ns)
        assert net_group is not None
        assert len(net_group.findall(".//svg:line[@class='hinge']", ns)) == 6
        assert len(net_group.findall(".//svg:line[@class='fold']", ns)) == 8  # no double-drawn tab_folds
        assert svg.count('class="hinge"') == 7  # 6 vertical hinges + 1 legend sample
        assert "탭 8개" not in svg
        assert "약 90mm" in svg
        assert "양방향 경첩" in svg
        for lbl in ("T1", "T2", "T3", "T4", "T5", "T6", "E1", "E2"):
            assert f">{lbl}</text>" in svg
        html = build_preview_html(spec, bundle.net, skin)
        assert "<!DOCTYPE html>" in html
        assert "cdn." not in html.lower()
        assert "https://" not in html.lower()
        assert "g.clip();" in html


def test_bleed_extrudes_outer_clip_paths_only() -> None:
    spec = load_spec(STANDARD_SPEC)
    skin = load_design("example_classic")
    svg0 = build_sheets(replace(spec, print=replace(spec.print, bleed_mm=0.0)), skin).pages_svg[0]
    svg2 = build_sheets(replace(spec, print=replace(spec.print, bleed_mm=2.0)), skin).pages_svg[0]
    skin0 = KaleidocyclePresetSkin(
        {
            "name": "bleed_zero",
            "style": {"bleed_mm": 0.0},
            "bands": [{"bg_color": "#ff0000"}] * 4,
        }
    )
    skin2 = KaleidocyclePresetSkin(
        {
            "name": "bleed_two",
            "style": {"bleed_mm": 2.0},
            "bands": [{"bg_color": "#ff0000"}] * 4,
        }
    )
    assert build_sheets(spec, skin0).pages_svg[0] != build_sheets(spec, skin2).pages_svg[0]
    assert svg0 == svg2  # preset style.bleed_mm overrides spec.print.bleed_mm
    assert build_sheets(spec, skin2).pages_svg[0].count("</clipPath>") == 24
    # 6 top + 6 bottom + 4 left/right perimeter triangles get an extruded quad path alongside the base triangle.
    assert build_sheets(spec, skin2).pages_svg[0].count("<path ") > build_sheets(spec, skin0).pages_svg[0].count(
        "<path "
    )


def test_preset_svg_token_substitution_and_validation(tmp_path: Path) -> None:
    icon = tmp_path / "badge.svg"
    icon.write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect fill="{{color}}"/></svg>', encoding="utf-8")
    skin = KaleidocyclePresetSkin(
        {
            "name": "tok",
            "bands": [
                {"bg_color": "#ffffff", "path": "badge.svg", "tokens": {"color": "#112233"}},
                {"bg_color": "#ffffff"},
                {"bg_color": "#ffffff"},
                {"bg_color": "#ffffff"},
            ],
        },
        source_dir=tmp_path,
    )
    svg = build_sheets(load_spec(STANDARD_SPEC), skin).pages_svg[0]
    expected_b64 = base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"><rect fill="#112233"/></svg>').decode(
        "ascii"
    )
    assert expected_b64 in svg

    missing = KaleidocyclePresetSkin(
        {
            "name": "tok_missing",
            "bands": [
                {"bg_color": "#ffffff", "path": "badge.svg"},
                {"bg_color": "#ffffff"},
                {"bg_color": "#ffffff"},
                {"bg_color": "#ffffff"},
            ],
        },
        source_dir=tmp_path,
    )
    with pytest.raises(ValueError, match="Missing token 'color'"):
        build_sheets(load_spec(STANDARD_SPEC), missing)


def test_validation_rejects_bad_tabs_oversized_layout_and_cli_reports_clean_error(tmp_path: Path) -> None:
    spec = load_spec(STANDARD_SPEC)

    bad_taper = replace(spec, tabs=replace(spec.tabs, end_tab_taper_mm=2.0))
    assert any("end_tab_taper_mm" in e for e in validate_spec(bad_taper).errors)

    too_wide = replace(spec, ring=replace(spec.ring, edge_mm=50.0))
    assert any("usable A4 width" in e for e in validate_spec(too_wide).errors)

    bad_ruler = replace(spec, print=replace(spec.print, ruler_mm=80.0))
    bundle = build_sheets(bad_ruler, load_design("poc_blank"))
    assert any(
        "ruler" in e
        for e in validate_layout(bad_ruler, bundle.net, reserved=bundle.reserved, bleed=bundle.bleed_mm).errors
    )

    bad_spec_path = tmp_path / "bad_spec.json"
    raw = json.loads(STANDARD_SPEC.read_text(encoding="utf-8"))
    raw["ring"]["width_ratio"] = 0.5
    bad_spec_path.write_text(json.dumps(raw), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "kaleidocycle", "--spec", str(bad_spec_path), "poc_blank"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 1
    assert "Traceback" not in proc.stderr
    assert "[ERROR]" in proc.stderr
    assert "non-degenerate disphenoid" in proc.stderr


def test_preset_rejects_wrong_band_count() -> None:
    with pytest.raises(ValueError, match="exactly 4 'bands'"):
        KaleidocyclePresetSkin({"name": "bad", "bands": [{"bg_color": "#ffffff"}] * 3})
