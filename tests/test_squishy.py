"""Tests for dome, cylindrical/donut, and clamshell 3D paper squishy geometry, validation, and skin presets."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from paperart.squishy.clamshell import (
    build_clamshell_sheets,
    validate_clamshell_layout,
    validate_clamshell_spec,
)
from paperart.squishy.cylinder import build_cylinder_sheets, validate_cylinder_layout, validate_cylinder_spec
from paperart.squishy.designs import list_designs, load_design
from paperart.squishy.designs.preset import SquishyPresetSkin, load_bundle_variant, load_preset_json
from paperart.squishy.geometry import build_shell_geometry, polyline_length, total_petal_rim_length_mm
from paperart.squishy.layout import build_sheets
from paperart.squishy.spec import SquishyCylinderSpec, load_spec
from paperart.squishy.validate import validate_layout, validate_spec
from paperart.svg import fmt

ROOT = Path(__file__).resolve().parents[1]
DOME_SPEC = ROOT / "specs" / "squishy" / "dome.json"
CYLINDER_SPEC = ROOT / "specs" / "squishy" / "cylinder.json"
CLAMSHELL_SPEC = ROOT / "specs" / "squishy" / "clamshell.json"


def test_dome_spec_and_builtin_designs_validate() -> None:
    spec = load_spec(DOME_SPEC)
    assert spec.mode == "dome"
    assert validate_spec(spec).ok
    designs = list_designs()
    assert "poc_blank" in designs
    assert "example_classic" in designs
    assert "example_donut" in designs

    for target in ("poc_blank", "example_classic"):
        skin = load_design(target)
        bundle = build_sheets(spec, skin)
        report = validate_layout(bundle)
        assert report.ok, f"{target} failed validation: {report.errors}"
        assert len(bundle.pages_svg) == 1
        assert "<svg" in bundle.pages_svg[0]


def test_cylinder_and_donut_designs_validate() -> None:
    spec = load_spec(CYLINDER_SPEC)
    assert spec.mode == "cylinder"
    assert spec.cylinder is not None
    assert validate_cylinder_spec(spec).ok

    poc = load_design("poc_blank")
    poc_bundle = build_cylinder_sheets(spec, poc)
    poc_report = validate_cylinder_layout(poc_bundle)
    assert poc_report.ok, f"cylinder poc_blank failed: {poc_report.errors}"
    assert len([b for b in poc_bundle.bands if b.ctx.role == "outer"]) == 2
    assert len([b for b in poc_bundle.bands if b.ctx.role == "inner" and b.is_optional]) == 1
    assert 'class="guide"' in poc_bundle.pages_svg[0]

    donut = load_design("example_donut")
    assert validate_cylinder_spec(spec, hole_diameter_override=donut.hole_diameter_override()).ok
    donut_bundle = build_cylinder_sheets(spec, donut)
    donut_report = validate_cylinder_layout(donut_bundle)
    assert donut_report.ok, f"example_donut failed: {donut_report.errors}"
    assert math.isclose(donut_bundle.hole_diameter_mm, 28.0)
    inner_bands = [b for b in donut_bundle.bands if b.ctx.role == "inner" and not b.is_optional]
    assert len(inner_bands) == 1
    assert math.isclose(inner_bands[0].ctx.width_mm, math.pi * 28.0, abs_tol=1e-4)
    svg = donut_bundle.pages_svg[0]
    assert 'class="guide"' not in svg
    assert 'class="part-label"' not in svg
    assert 'id="art-side_outer_1"' in svg
    assert 'id="art-side_inner"' in svg
    assert 'fill="#f0c26b"' in svg

    # Assembly instructions must cut/join the inner ring before closing the outer seam with an opening left.
    assert "2. 도넛형은 앞·뒷판 구멍을 잘라 내고 안쪽 띠로 먼저 잇습니다." in svg
    assert "3~4cm 입구를 남깁니다." in svg

    # Dome presets remain usable directly on the cylinder spec via shell/cap fallback.
    classic = load_design("example_classic")
    classic_bundle = build_cylinder_sheets(spec, classic)
    assert validate_cylinder_layout(classic_bundle).ok


@pytest.mark.parametrize(
    ("diameter_mm", "height_mm", "hole_mm"), [(70.0, 22.0, 20.0), (60.0, 25.0, 20.0), (80.0, 15.0, 20.0)]
)
def test_single_band_donut_fits_with_top_right_vertical_ruler(
    diameter_mm: float, height_mm: float, hole_mm: float
) -> None:
    spec = load_spec(CYLINDER_SPEC)
    single = replace(
        spec,
        cylinder=SquishyCylinderSpec(
            diameter_mm=diameter_mm, height_mm=height_mm, hole_diameter_mm=hole_mm, optional_hole_diameter_mm=0.0
        ),
    )
    bundle = build_cylinder_sheets(single, load_design("example_classic"))
    report = validate_cylinder_layout(bundle)
    assert report.ok, f"{diameter_mm}x{height_mm} hole {hole_mm} failed: {report.errors}"
    outer_bands = [b for b in bundle.bands if b.ctx.role == "outer"]
    inner_bands = [b for b in bundle.bands if b.ctx.role == "inner"]
    assert len(outer_bands) == 1
    assert len(inner_bands) == 1
    assert math.isclose(outer_bands[0].ctx.width_mm, math.pi * diameter_mm, abs_tol=1e-4)
    assert math.isclose(inner_bands[0].ctx.width_mm, math.pi * hole_mm, abs_tol=1e-4)


def test_cylinder_layout_rejects_overflow_and_invalid_dimensions() -> None:
    spec = load_spec(CYLINDER_SPEC)
    skin = load_design("poc_blank")

    too_big_hole = replace(
        spec,
        cylinder=SquishyCylinderSpec(diameter_mm=100.0, height_mm=25.0, hole_diameter_mm=36.0),
    )
    hole_report = validate_cylinder_layout(build_cylinder_sheets(too_big_hole, skin))
    assert not hole_report.ok
    assert any("side_inner" in err for err in hole_report.errors)

    too_wide = replace(
        spec,
        cylinder=SquishyCylinderSpec(diameter_mm=110.0, height_mm=25.0, hole_diameter_mm=0.0),
    )
    wide_report = validate_cylinder_layout(build_cylinder_sheets(too_wide, skin))
    assert not wide_report.ok

    nan_cyl = replace(
        spec,
        cylinder=SquishyCylinderSpec(diameter_mm=math.nan, height_mm=25.0, hole_diameter_mm=0.0),
    )
    assert not validate_cylinder_spec(nan_cyl).ok
    assert not validate_cylinder_spec(spec, hole_diameter_override=math.nan).ok
    assert not validate_cylinder_spec(spec, hole_diameter_override=math.inf).ok


def test_explicit_zero_hole_suppresses_optional_guide() -> None:
    spec = load_spec(CYLINDER_SPEC)
    skin = SquishyPresetSkin(
        {
            "name": "solid_explicit",
            "style": {"show_guides_on_art": True},
            "top": {"type": "solid", "color": "#ffffff"},
            "bottom": {"type": "solid", "color": "#ffffff"},
            "side": {"type": "solid", "color": "#cccccc"},
            "hole_diameter_mm": 0.0,
        }
    )
    bundle = build_cylinder_sheets(spec, skin)
    assert validate_cylinder_layout(bundle).ok
    assert not any(b.ctx.role == "inner" for b in bundle.bands)
    assert 'class="guide"' not in bundle.pages_svg[0]


def test_band_image_applies_transforms_continuously(tmp_path: Path) -> None:
    icon = tmp_path / "stripe.svg"
    icon.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><rect width="20" height="10" fill="#112233"/></svg>', encoding="utf-8"
    )
    skin = SquishyPresetSkin(
        {
            "name": "band_tf",
            "top": {"type": "solid", "color": "#ffffff"},
            "bottom": {"type": "solid", "color": "#ffffff"},
            "side": {
                "type": "image",
                "path": "stripe.svg",
                "scale": 0.5,
                "offset_x_mm": 40.0,
                "offset_y_mm": -2.0,
                "rotate_deg": 15.0,
            },
        },
        source_dir=tmp_path,
    )
    spec = load_spec(CYLINDER_SPEC)
    bundle = build_cylinder_sheets(spec, skin)
    assert validate_cylinder_layout(bundle).ok
    svg = bundle.pages_svg[0]
    outer_w = math.pi * 100.0 / 2.0
    full_cx = math.pi * 100.0 / 2.0 + 40.0
    second_cx = full_cx - outer_w
    assert f"translate({fmt(full_cx)} {fmt(10.5)}) rotate({fmt(15.0)})" in svg
    assert f"translate({fmt(second_cx)} {fmt(10.5)}) rotate({fmt(15.0)})" in svg


def test_load_spec_rejects_invalid_mode(tmp_path: Path) -> None:
    bad_spec = tmp_path / "bad_mode.json"
    raw = json.loads(DOME_SPEC.read_text(encoding="utf-8"))
    raw["shape"]["mode"] = "pyramid"
    bad_spec.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=r"Unsupported squishy shape\.mode"):
        load_spec(bad_spec)

    raw["shape"]["mode"] = 123
    bad_spec.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=r"Unsupported squishy shape\.mode"):
        load_spec(bad_spec)


def test_small_cylinder_uses_single_outer_band() -> None:
    spec = load_spec(CYLINDER_SPEC)
    assert spec.cylinder is not None
    small = replace(
        spec,
        cylinder=SquishyCylinderSpec(
            diameter_mm=70.0, height_mm=22.0, hole_diameter_mm=0.0, optional_hole_diameter_mm=0.0
        ),
    )
    bundle = build_cylinder_sheets(small, load_design("example_classic"))
    assert validate_cylinder_layout(bundle).ok
    outer_bands = [b for b in bundle.bands if b.ctx.role == "outer"]
    assert len(outer_bands) == 1
    assert math.isclose(outer_bands[0].ctx.width_mm, math.pi * 70.0, abs_tol=1e-4)


def test_petal_rim_closes_onto_cap_circumference() -> None:
    spec = load_spec(DOME_SPEC)
    shell = build_shell_geometry(spec.shape, (100.0, 100.0), bleed_mm=spec.print.bleed_mm)
    rim_total = total_petal_rim_length_mm(shell)
    assert math.isclose(rim_total, spec.shape.cap_circumference_mm, abs_tol=0.1)

    for idx, petal in enumerate(shell.petals):
        next_petal = shell.petals[(idx + 1) % len(shell.petals)]
        assert math.isclose(
            polyline_length(petal.right_edge),
            polyline_length(next_petal.left_edge),
            abs_tol=1e-6,
        )


def test_example_classic_renders_radial_and_rim_clip() -> None:
    spec = load_spec(DOME_SPEC)
    skin = load_design("example_classic")
    svg = build_sheets(spec, skin).pages_svg[0]
    assert 'id="sq-grad-cap_top"' in svg
    assert 'id="sq-grad-cap_bottom"' in svg
    assert 'id="sq-cap-inner-top"' in svg
    assert 'id="sq-cap-inner-bottom"' in svg
    assert "data:image/svg+xml;base64," in svg
    assert 'class="petal-num"' not in svg
    assert 'class="fold-halo"' not in svg
    assert 'class="guide"' not in svg


def test_invalid_spec_is_rejected() -> None:
    spec = load_spec(DOME_SPEC)
    bad_flat = replace(spec, shape=replace(spec.shape, flat_diameter_mm=spec.shape.cap_diameter_mm))
    assert not validate_spec(bad_flat).ok
    bad_petals = replace(spec, shape=replace(spec.shape, petal_count=3))
    assert not validate_spec(bad_petals).ok
    bad_rim = replace(spec, shape=replace(spec.shape, rim_guide_mm=spec.shape.cap_radius_mm))
    assert not validate_spec(bad_rim).ok
    nan_dome = replace(spec, shape=replace(spec.shape, cap_diameter_mm=math.nan))
    assert not validate_spec(nan_dome).ok

    cyl_spec = load_spec(CYLINDER_SPEC)
    assert not validate_cylinder_spec(cyl_spec, hole_diameter_override=95.0).ok
    assert not validate_cylinder_spec(cyl_spec, hole_diameter_override=-1.0).ok


def test_skin_overrides_and_bundle_variant(tmp_path: Path) -> None:
    svg_icon = tmp_path / "dot.svg"
    svg_icon.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><circle cx="5" cy="5" r="4" fill="{{c}}"/></svg>',
        encoding="utf-8",
    )

    manifest = {
        "bundle": "bakery",
        "defaults": {
            "style": {"show_guides_on_art": False, "bleed_mm": 1.0},
            "shell": {"type": "solid", "color": "#aa5522"},
            "cap": {"type": "solid", "color": "#ffdd88"},
        },
        "variants": {
            "layered": {
                "title": "Layered Test",
                "shell_top": {
                    "type": "icon",
                    "bg_color": "#884411",
                    "path": "dot.svg",
                    "tokens": {"c": "#ffffff"},
                },
                "cap_bottom": {
                    "rim": {"color": "#663311", "width_mm": 3.0},
                    "center": {"type": "radial", "inner_color": "#fff4cc", "outer_color": "#ffcc66"},
                },
            }
        },
    }
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps(manifest), encoding="utf-8")

    spec = load_spec(DOME_SPEC)
    skin = load_bundle_variant(mp, "layered")
    assert skin.output_slug == "bakery_layered"
    svg = build_sheets(spec, skin).pages_svg[0]
    assert 'fill="#aa5522"' in svg
    assert 'fill="#ffdd88"' in svg
    assert 'id="sq-grad-cap_bottom"' in svg
    assert 'id="sq-cap-inner-bottom"' in svg
    assert "data:image/svg+xml;base64," in svg


def test_preset_rejects_path_escape_and_invalid_schema(tmp_path: Path) -> None:
    outside = tmp_path.parent / "secret_escape.svg"
    bad_preset = tmp_path / "escape.json"
    bad_preset.write_text(
        json.dumps(
            {
                "name": "escape",
                "shell": {"type": "image", "path": f"../{outside.name}"},
                "cap": {"type": "solid", "color": "#ffffff"},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="escapes"):
        load_preset_json(bad_preset)

    with pytest.raises(ValueError, match="shared 'shell'"):
        SquishyPresetSkin({"name": "missing_shell", "cap": {"type": "solid", "color": "#ffffff"}})

    with pytest.raises(ValueError, match="shared 'cap'"):
        SquishyPresetSkin({"name": "missing_cap", "shell": {"type": "solid", "color": "#ffffff"}})

    with pytest.raises(ValueError, match="Conflicting keys 'top' and 'cap_top'"):
        SquishyPresetSkin(
            {
                "name": "conflict",
                "side": {"type": "solid", "color": "#ffffff"},
                "top": {"type": "solid", "color": "#ffffff"},
                "cap_top": {"type": "solid", "color": "#ff0000"},
                "bottom": {"type": "solid", "color": "#ffffff"},
            }
        )

    with pytest.raises(ValueError, match=r"top\.color"):
        SquishyPresetSkin(
            {
                "name": "bad_top_color",
                "side": {"type": "solid", "color": "#ffffff"},
                "top": {"type": "solid", "color": "not-a-color"},
                "bottom": {"type": "solid", "color": "#ffffff"},
            }
        )

    with pytest.raises(ValueError, match=r"side\.color"):
        SquishyPresetSkin(
            {
                "name": "bad_side_color",
                "side": {"type": "solid", "color": "bad"},
                "top": {"type": "solid", "color": "#ffffff"},
                "bottom": {"type": "solid", "color": "#ffffff"},
            }
        )

    acc = tmp_path / "ears.svg"
    acc.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    with pytest.raises(ValueError, match=r"extras\.width_mm is required"):
        SquishyPresetSkin(
            {
                "name": "bad_extras",
                "side": {"type": "solid", "color": "#ffffff"},
                "top": {"type": "solid", "color": "#ffffff"},
                "bottom": {"type": "solid", "color": "#ffffff"},
                "extras": {"path": "ears.svg", "height_mm": 10.0},
            },
            source_dir=tmp_path,
        )


def test_rim_wider_than_cap_radius_raises() -> None:
    spec = load_spec(DOME_SPEC)
    skin = SquishyPresetSkin(
        {
            "name": "too_wide_rim",
            "shell": {"type": "solid", "color": "#aa5522"},
            "cap": {
                "rim": {"color": "#663311", "width_mm": spec.shape.cap_radius_mm},
                "center": {"type": "solid", "color": "#ffdd88"},
            },
        }
    )
    with pytest.raises(ValueError, match="smaller than cap radius"):
        build_sheets(spec, skin)


def test_preset_extras_places_cutout_in_open_space(tmp_path: Path) -> None:
    acc = tmp_path / "ears.svg"
    acc.write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle cx="10" cy="10" r="8"/></svg>', encoding="utf-8")
    preset_path = tmp_path / "with_extras.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "with_extras",
                "top": {"type": "solid", "color": "#fff8ee"},
                "bottom": {"type": "solid", "color": "#fff8ee"},
                "side": {"type": "solid", "color": "#f5c6d6"},
                "extras": {"path": "ears.svg", "width_mm": 80.0, "height_mm": 36.0},
            }
        ),
        encoding="utf-8",
    )
    spec = load_spec(CYLINDER_SPEC)
    skin = load_preset_json(preset_path)
    bundle = build_cylinder_sheets(spec, skin)
    report = validate_cylinder_layout(bundle)
    assert report.ok, f"with_extras failed: {report.errors}"
    assert 'id="extras"' in bundle.pages_svg[0]
    assert any(name == "extras" for name, _ in bundle.reserved)


def test_cli_list_and_build_dome_and_cylinder(tmp_path: Path) -> None:
    utf8_env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    list_proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "squishy", "--list"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
        check=True,
    )
    assert "poc_blank" in list_proc.stdout
    assert "example_classic" in list_proc.stdout
    assert "example_donut" in list_proc.stdout

    dome_out = tmp_path / "dome"
    build_proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "squishy", "poc_blank", "--out", str(dome_out)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
        check=True,
    )
    assert "OK: poc_blank" in build_proc.stdout
    assert (dome_out / "page1.svg").exists()

    cyl_out = tmp_path / "cyl"
    cyl_proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "build.py"),
            "squishy",
            "--spec",
            str(CYLINDER_SPEC),
            "example_donut",
            "--out",
            str(cyl_out),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
        check=True,
    )
    assert "hole Ø28 mm" in cyl_proc.stdout
    assert (cyl_out / "page1.svg").exists()

    wrong_mode = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "squishy", "example_donut", "--out", str(tmp_path / "wrong")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
        check=False,
    )
    assert wrong_mode.returncode != 0
    assert "cylinder.json" in wrong_mode.stderr

    clamshell_out = tmp_path / "clamshell"
    cs_proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "build.py"),
            "squishy",
            "--spec",
            str(CLAMSHELL_SPEC),
            "poc_blank",
            "--out",
            str(clamshell_out),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
        check=True,
    )
    assert "1-piece 8-sided clamshell" in cs_proc.stdout
    assert (clamshell_out / "page1.svg").exists()

    wrong_donut_cs = subprocess.run(
        [
            sys.executable,
            str(ROOT / "build.py"),
            "squishy",
            "--spec",
            str(CLAMSHELL_SPEC),
            "example_donut",
            "--out",
            str(tmp_path / "wrong_cs"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=utf8_env,
        check=False,
    )
    assert wrong_donut_cs.returncode != 0
    assert "cylinder.json" in wrong_donut_cs.stderr


def test_clamshell_validates_and_rejects_bad_geometry(tmp_path: Path) -> None:
    spec = load_spec(CLAMSHELL_SPEC)
    assert spec.mode == "clamshell"
    assert spec.clamshell is not None
    assert validate_clamshell_spec(spec).ok
    assert math.isclose(spec.clamshell.overlap_mm, 10.0)

    poc_bundle = build_clamshell_sheets(spec, load_design("poc_blank"))
    report = validate_clamshell_layout(poc_bundle)
    assert report.ok, f"clamshell poc_blank failed: {report.errors}"
    assert len(poc_bundle.fold_segments) == 16
    assert 'class="fold"' in poc_bundle.pages_svg[0]
    assert "겹침 10mm" in poc_bundle.pages_svg[0]
    assert "흰 풀칠 면을 빼고" in poc_bundle.pages_svg[0]

    # Verify side-band artwork indices match closed-shell face pairing and bottom flaps rotate 180° (no mirror flip).
    stripe_svg = tmp_path / "band.svg"
    stripe_svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><rect width="80" height="25"/></svg>', encoding="utf-8"
    )
    band_skin = SquishyPresetSkin(
        {
            "name": "clamshell_band_dir",
            "top": {"type": "solid", "color": "#fff8ee"},
            "bottom": {"type": "solid", "color": "#fff8ee"},
            "side": {"type": "image", "path": "band.svg"},
        },
        source_dir=tmp_path,
    )
    dir_bundle = build_clamshell_sheets(spec, band_skin)
    assert validate_clamshell_layout(dir_bundle).ok
    for flap in dir_bundle.flaps:
        n = spec.clamshell.side_count
        expected_idx = (n - flap.segment_index) % n if flap.half == "top" else (flap.segment_index + n // 2) % n
        assert flap.ctx.band_index == expected_idx
    assert "scale(-1 -1)" in dir_bundle.pages_svg[0]
    assert "scale(1 -1)" not in dir_bundle.pages_svg[0]

    classic_bundle = build_clamshell_sheets(spec, load_design("example_classic"))
    assert validate_clamshell_layout(classic_bundle).ok

    # Verify default curved clamshell widens flaps/bridge (+2 mm/side) and stays simple.
    assert math.isclose(spec.clamshell.flap_bulge_mm, 2.0)
    assert math.isclose(spec.clamshell.flap_taper_deg, 0.0)
    assert "곡선 +2mm" in poc_bundle.pages_svg[0]
    assert len(poc_bundle.outer_contour) > 48
    bridge_flaps = [f for f in poc_bundle.flaps if f.is_bridge]
    assert len(bridge_flaps) == 1
    assert math.isclose(bridge_flaps[0].ctx.side_pad_mm, 2.0)
    assert sum(1 for f in poc_bundle.flaps if f.p0_faces_bridge or f.p1_faces_bridge) == 4

    # Backward compatibility: flap_bulge_mm=0.0 reproduces straight trapezoid contour.
    straight_spec = replace(spec, clamshell=replace(spec.clamshell, flap_bulge_mm=0.0, flap_taper_deg=3.0))
    straight_bundle = build_clamshell_sheets(straight_spec, load_design("poc_blank"))
    assert validate_clamshell_layout(straight_bundle).ok
    assert len(straight_bundle.outer_contour) == 44
    assert "곡선 +" not in straight_bundle.pages_svg[0]

    def _bridge_flap_tip_gaps(bundle: object) -> tuple[float, float]:
        from paperart.squishy.clamshell import ClamshellSheetBundle

        assert isinstance(bundle, ClamshellSheetBundle)
        assert bundle.spec.clamshell is not None
        cs_b = bundle.spec.clamshell
        bridge_f = next(f for f in bundle.flaps if f.is_bridge)
        mid_x = bridge_f.p0[0] + cs_b.height_mm * 0.5
        y_clear = cs_b.flap_bulge_mm + 0.1
        top_y, bot_y = bridge_f.p0[1], bridge_f.p1[1]
        lt = [p[0] for p in bundle.outer_contour if top_y - 20.0 <= p[1] < top_y - y_clear and p[0] < mid_x]
        rt = [p[0] for p in bundle.outer_contour if top_y - 20.0 <= p[1] < top_y - y_clear and p[0] > mid_x]
        lb = [p[0] for p in bundle.outer_contour if bot_y + y_clear < p[1] <= bot_y + 20.0 and p[0] < mid_x]
        rb = [p[0] for p in bundle.outer_contour if bot_y + y_clear < p[1] <= bot_y + 20.0 and p[0] > mid_x]
        return (min(rt) - max(lt), min(rb) - max(lb))

    # Non-multiple-of-4 even polygons (6- and 10-sided) align cleanly and keep >= 0.9 mm tip gap across the bridge.
    for side_count, depth in ((6, 17.5), (8, 17.5), (10, 14.0)):
        poly_spec = replace(spec, clamshell=replace(spec.clamshell, side_count=side_count, flap_depth_mm=depth))
        poly_bundle = build_clamshell_sheets(poly_spec, load_design("poc_blank"))
        assert validate_clamshell_layout(poly_bundle).ok, f"{side_count}-sided clamshell failed"
        top_gap, bot_gap = _bridge_flap_tip_gaps(poly_bundle)
        assert top_gap >= 0.9 and bot_gap >= 0.9, (
            f"{side_count}-sided tip gaps too small: {top_gap:.2f}, {bot_gap:.2f}"
        )

    # Panoramic image mirrors only the 3 edge-reaching seam sides (band 0 left + two band n-1 rights).
    wrap_svg = dir_bundle.pages_svg[0]
    assert wrap_svg.count("scale(-1 1)") == 3
    for flap in dir_bundle.flaps:
        marker = f'id="art-{flap.ctx.part_id}"'
        seg = wrap_svg.split(marker, 1)[1].split('id="art-', 1)[0]
        if flap.ctx.band_index in (0, spec.clamshell.side_count - 1):
            assert "scale(-1 1)" in seg
        else:
            assert "scale(-1 1)" not in seg

    # Vertical offset still mirrors seam edges; scaled-down icon that does not reach edges must NOT mirror.
    oy_skin = SquishyPresetSkin(
        {
            "name": "clamshell_oy",
            "top": {"type": "solid", "color": "#fff8ee"},
            "bottom": {"type": "solid", "color": "#fff8ee"},
            "side": {"type": "image", "path": "band.svg", "offset_y_mm": 1.0},
        },
        source_dir=tmp_path,
    )
    assert build_clamshell_sheets(spec, oy_skin).pages_svg[0].count("scale(-1 1)") == 3

    small_icon_skin = SquishyPresetSkin(
        {
            "name": "clamshell_small_icon",
            "top": {"type": "solid", "color": "#fff8ee"},
            "bottom": {"type": "solid", "color": "#fff8ee"},
            "side": {"type": "icon", "path": "band.svg", "scale": 0.5},
        },
        source_dir=tmp_path,
    )
    assert build_clamshell_sheets(spec, small_icon_skin).pages_svg[0].count("scale(-1 1)") == 0

    # Bridge clipPath stops at the vertex fold line (zero bleed intrusion past v=0 / v=height).
    assert '<clipPath id="clip-bridge_0"><path d="M 0 -1.5 L ' in poc_bundle.pages_svg[0]

    # Extras cutout fits comfortably in bottom-right open space.
    acc = tmp_path / "ears.svg"
    acc.write_text('<svg xmlns="http://www.w3.org/2000/svg"><circle cx="10" cy="10" r="8"/></svg>', encoding="utf-8")
    preset_path = tmp_path / "cs_extras.json"
    preset_path.write_text(
        json.dumps(
            {
                "name": "cs_extras",
                "top": {"type": "solid", "color": "#fff8ee"},
                "bottom": {"type": "solid", "color": "#fff8ee"},
                "side": {"type": "solid", "color": "#f5c6d6"},
                "extras": {"path": "ears.svg", "width_mm": 108.0, "height_mm": 44.0},
            }
        ),
        encoding="utf-8",
    )
    extra_bundle = build_clamshell_sheets(spec, load_preset_json(preset_path))
    extra_report = validate_clamshell_layout(extra_bundle)
    assert extra_report.ok, f"clamshell extras failed: {extra_report.errors}"
    assert 'id="extras"' in extra_bundle.pages_svg[0]

    # Layout failure paths: oversized diameter collides with ruler_v; oversized extras exits page / overlaps legend.
    too_big = replace(spec, clamshell=replace(spec.clamshell, diameter_mm=110.0))
    big_report = validate_clamshell_layout(build_clamshell_sheets(too_big, load_design("poc_blank")))
    assert not big_report.ok
    assert any("ruler_v" in err or "exceeds" in err for err in big_report.errors)

    wide_extras = SquishyPresetSkin(
        {
            "name": "wide_extras",
            "top": {"type": "solid", "color": "#ffffff"},
            "bottom": {"type": "solid", "color": "#ffffff"},
            "side": {"type": "solid", "color": "#cccccc"},
            "extras": {"path": "ears.svg", "width_mm": 200.0, "height_mm": 44.0},
        },
        source_dir=tmp_path,
    )
    wide_report = validate_clamshell_layout(build_clamshell_sheets(spec, wide_extras))
    assert not wide_report.ok
    assert any("extras" in err for err in wide_report.errors)

    # Invalid specs assert specific failure reasons.
    bad_sides = replace(spec, clamshell=replace(spec.clamshell, side_count=7))
    assert any("even and >= 6" in err for err in validate_clamshell_spec(bad_sides).errors)
    bad_overlap = replace(spec, clamshell=replace(spec.clamshell, flap_depth_mm=12.0))
    assert any("overlap" in err for err in validate_clamshell_spec(bad_overlap).errors)
    bad_collide = replace(spec, clamshell=replace(spec.clamshell, side_count=12, flap_depth_mm=17.5))
    assert any("bridge" in err for err in validate_clamshell_spec(bad_collide).errors)
    bad_nan = replace(spec, clamshell=replace(spec.clamshell, flap_depth_mm=math.nan))
    assert any("finite" in err for err in validate_clamshell_spec(bad_nan).errors)
    bad_neg_bulge = replace(spec, clamshell=replace(spec.clamshell, flap_bulge_mm=-0.5))
    assert any("flap_bulge_mm" in err for err in validate_clamshell_spec(bad_neg_bulge).errors)
    bad_huge_bulge = replace(spec, clamshell=replace(spec.clamshell, flap_bulge_mm=4.0))
    assert any("flap_bulge_mm" in err for err in validate_clamshell_spec(bad_huge_bulge).errors)
    # Non-45° sector regression checks (exact reach formula passes layout with >= 0.9 mm tip gap).
    for sides, depth, bulge in ((10, 16.0, 2.0), (12, 15.0, 2.0), (10, 17.5, 1.0)):
        poly_spec = replace(
            spec, clamshell=replace(spec.clamshell, side_count=sides, flap_depth_mm=depth, flap_bulge_mm=bulge)
        )
        poly_bundle = build_clamshell_sheets(poly_spec, load_design("poc_blank"))
        assert validate_clamshell_layout(poly_bundle).ok, f"n={sides}, d={depth}, b={bulge} failed"
        top_gap, bot_gap = _bridge_flap_tip_gaps(poly_bundle)
        assert top_gap >= 0.9 and bot_gap >= 0.9, f"n={sides}, d={depth}, b={bulge} gaps: {top_gap:.2f}, {bot_gap:.2f}"
    bad_straight_collide = replace(
        spec,
        clamshell=replace(spec.clamshell, side_count=12, flap_depth_mm=16.1, flap_bulge_mm=0.0, flap_taper_deg=3.0),
    )
    assert any("bridge" in err for err in validate_clamshell_spec(bad_straight_collide).errors)
