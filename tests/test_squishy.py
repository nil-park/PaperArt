"""Tests for round two-half 3D paper squishy geometry, validation, and skin presets."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from paperart.squishy.designs import list_designs, load_design
from paperart.squishy.designs.preset import SquishyPresetSkin, load_bundle_variant, load_preset_json
from paperart.squishy.geometry import build_shell_geometry, polyline_length, total_petal_rim_length_mm
from paperart.squishy.layout import build_sheets
from paperart.squishy.spec import load_spec
from paperart.squishy.validate import validate_layout, validate_spec

ROOT = Path(__file__).resolve().parents[1]
STANDARD_SPEC = ROOT / "specs" / "squishy" / "standard.json"


def test_standard_spec_and_builtin_designs_validate() -> None:
    spec = load_spec(STANDARD_SPEC)
    assert validate_spec(spec).ok
    designs = list_designs()
    assert "poc_blank" in designs
    assert "example_classic" in designs

    for target in ("poc_blank", "example_classic"):
        skin = load_design(target)
        bundle = build_sheets(spec, skin)
        report = validate_layout(bundle)
        assert report.ok, f"{target} failed validation: {report.errors}"
        assert len(bundle.pages_svg) == 1
        assert "<svg" in bundle.pages_svg[0]


def test_petal_rim_closes_onto_cap_circumference() -> None:
    spec = load_spec(STANDARD_SPEC)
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
    spec = load_spec(STANDARD_SPEC)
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
    spec = load_spec(STANDARD_SPEC)
    bad_flat = replace(spec, shape=replace(spec.shape, flat_diameter_mm=spec.shape.cap_diameter_mm))
    assert not validate_spec(bad_flat).ok
    bad_petals = replace(spec, shape=replace(spec.shape, petal_count=3))
    assert not validate_spec(bad_petals).ok
    bad_rim = replace(spec, shape=replace(spec.shape, rim_guide_mm=spec.shape.cap_radius_mm))
    assert not validate_spec(bad_rim).ok


def test_skin_overrides_and_bundle_variant(tmp_path: Path) -> None:
    svg_icon = tmp_path / "dot.svg"
    svg_icon.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><circle cx="5" cy="5" r="4" fill="{{c}}"/></svg>', encoding="utf-8"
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

    spec = load_spec(STANDARD_SPEC)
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


def test_rim_wider_than_cap_radius_raises() -> None:
    spec = load_spec(STANDARD_SPEC)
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


def test_cli_list_and_build_poc(tmp_path: Path) -> None:
    list_proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "squishy", "--list"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert "poc_blank" in list_proc.stdout
    assert "example_classic" in list_proc.stdout

    build_proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "squishy", "poc_blank", "--out", str(tmp_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert "OK: poc_blank" in build_proc.stdout
    assert (tmp_path / "page1.svg").exists()
    assert (tmp_path / "poc_blank_a4.html").exists()
