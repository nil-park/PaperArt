"""Unit and integration tests for the 26-face low-poly cat craft."""

from __future__ import annotations

import math
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from paperart.poly_cat import build_cat_mesh, build_preview_html, check_mesh_integrity, load_spec
from paperart.poly_cat.designs import list_designs, load_design
from paperart.poly_cat.designs.base import CatPresetData, CatSpotConfig
from paperart.poly_cat.designs.preset import parse_preset_data
from paperart.poly_cat.geometry import Vec3, tail_width_at
from paperart.poly_cat.layout import build_sheets
from paperart.poly_cat.preview import _build_decals  # pyright: ignore[reportPrivateUsage]
from paperart.poly_cat.spec import validate_spec
from paperart.poly_cat.validate import (
    has_self_intersection,
    polys_have_area_overlap,
    total_cut_fold_overlap_mm,
    validate_layout,
)

ROOT = Path(__file__).resolve().parents[1]
STANDARD_SPEC = ROOT / "specs" / "poly_cat" / "standard.json"


def test_standard_mesh_integrity() -> None:
    spec = load_spec(STANDARD_SPEC)
    mesh = build_cat_mesh(spec)
    assert len(mesh.body_faces) == 26
    assert len(mesh.ear_faces) == 8  # two closed 4-face tetrahedrons
    assert len(mesh.tail_faces) == spec.tail.curl_segments
    assert check_mesh_integrity(mesh) == []
    assert max(f.planarity_err_mm for f in mesh.body_faces) < 1e-12
    assert max(f.planarity_err_mm for f in mesh.tail_faces) < 1e-12
    # Face tilts upward and forehead is wider than floor.
    front = next(f for f in mesh.body_faces if f.fid == "band_front")
    assert math.degrees(math.atan2(front.normal[2], front.normal[1])) > 12.0
    assert spec.body.half_width_at_z(max(p[1] for p in spec.body.profile_yz)) > spec.body.floor_half_width_mm + 2.0


def test_layout_validation_passes_builtin_and_classic() -> None:
    spec = load_spec(STANDARD_SPEC)
    assert "poc_blank" in list_designs()
    assert "example_classic" in list_designs()
    for name in ("poc_blank", "example_classic"):
        skin = load_design(name)
        bundle = build_sheets(spec, skin)
        report = validate_layout(bundle)
        assert report.ok, f"{name} validation errors: {report.errors}"
        assert len(bundle.cap_r.tabs) == 16  # 8 single-cut triangle tabs + 2 bridges (4,8) + 6 short rim tabs
        assert len(bundle.cap_l.tabs) == 16  # 8 single-cut triangle tabs + 2 bridges (2,6) + 6 short rim tabs
        assert {t.code for t in bundle.cap_r.tabs if t.kind == "bridge_panel"} == {"BRG3", "BRG7"}
        assert {t.code for t in bundle.cap_l.tabs if t.kind == "bridge_panel"} == {"BLG1", "BLG5"}
        assert len(bundle.band.tabs) == 1  # tab-free wrap strip with 1 tinted end tab BC
        assert len(bundle.ear_r.tabs) == 3
        assert len(bundle.ear_l.tabs) == 3
        assert bundle.cap_min_tab_width_mm >= 3.5
        for ear_piece, side in ((bundle.ear_r, "R"), (bundle.ear_l, "L")):
            es = next(t for t in ear_piece.tabs if t.code == f"E{side}S")
            p0, p1, p2, _ = es.points
            ux, uy = p1[0] - p0[0], p1[1] - p0[1]
            ulen = math.hypot(ux, uy)
            depth = abs((p2[0] - p0[0]) * (-uy / ulen) + (p2[1] - p0[1]) * (ux / ulen))
            assert depth >= 2.4, f"E{side}S tab depth shrunk to {depth:.2f} mm"


def test_overlap_and_self_intersection_detectors() -> None:
    outer = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))
    touching_inside = ((0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 5.0))
    disjoint_edge = ((10.0, 0.0), (20.0, 0.0), (20.0, 10.0), (10.0, 10.0))
    bowtie = ((0.0, 0.0), (10.0, 10.0), (10.0, 0.0), (0.0, 10.0))
    assert polys_have_area_overlap(outer, touching_inside)
    assert not polys_have_area_overlap(outer, disjoint_edge)
    assert has_self_intersection(bowtie)
    assert not has_self_intersection(outer)


def test_validate_spec_rejects_invalid_inputs() -> None:
    base = load_spec(STANDARD_SPEC)
    bad_cases = [
        replace(base, ear=replace(base.ear, apex_offset_out_mm=math.nan)),
        replace(base, ear=replace(base.ear, apex_offset_fwd_mm=math.inf)),
        replace(base, ear=replace(base.ear, mount_face_index=3)),
        replace(base, ear=replace(base.ear, mount_face_index=8)),
        replace(base, net=replace(base.net, tab_depth_mm=-1.0)),
        replace(base, net=replace(base.net, access_hole_depth_mm=18.0)),
        replace(base, print=replace(base.print, bleed_mm=math.nan)),
        replace(base, tail=replace(base.tail, curl_segments=True)),  # type: ignore[arg-type]
        replace(
            base, tail=replace(base.tail, base_width_mm=2.0 * base.body.floor_half_width_mm + 2.0)
        ),  # exceeds floor width
        replace(base, body=replace(base.body, cap_scale=1.0)),
        replace(base, body=replace(base.body, taper_x_per_z=0.6)),
        replace(base, body=replace(base.body, scale_center_yz=(99.0, 0.0))),
    ]
    for bad in bad_cases:
        with pytest.raises((ValueError, TypeError)):
            validate_spec(bad)


def test_preset_parser_rejects_bad_face_and_color() -> None:
    with pytest.raises(ValueError, match="invalid"):
        parse_preset_data({"spots": [{"face": "band_nonexistent", "color": "#f4c39e", "rx_mm": 3.0, "ry_mm": 3.0}]})
    with pytest.raises(ValueError, match="hex"):
        parse_preset_data({"colors": {"default": "cream"}})
    with pytest.raises(ValueError, match="positive"):
        parse_preset_data({"spots": [{"face": "band_top", "color": "#f4c39e", "rx_mm": -1.0, "ry_mm": 3.0}]})
    with pytest.raises(TypeError, match="boolean"):
        parse_preset_data({"face": {"draw_front_paws": "yes"}})


def test_cut_lines_never_overlap_fold_lines_and_tail_back_glue() -> None:
    spec = load_spec(STANDARD_SPEC)
    bundle = build_sheets(spec, load_design("example_classic"))
    for piece in bundle.all_pieces:
        assert total_cut_fold_overlap_mm(piece) == pytest.approx(0.0, abs=1e-6), f"{piece.name} cut/fold overlap"
    assert bundle.tail.fold_lines == ()
    assert bundle.tail.tabs[0].kind == "back_glue"
    assert "꼬리 탭: 뒷면 풀칠" in bundle.pages_svg[0]
    assert "4면체" in bundle.pages_svg[0]
    assert bundle.access_hole_rect is None


def _mean3(pts: list[list[float]]) -> Vec3:
    n = float(len(pts))
    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)


def test_decal_orientation_3d_matches_2d_and_caps_mirror() -> None:
    spec = load_spec(STANDARD_SPEC)
    mesh = build_cat_mesh(spec)
    preset = CatPresetData(
        colors={"default": "#fff8ef", "ear_inner": "#f7cbd2"},
        face=load_design("example_classic").preset_data().face,
        spots=(
            CatSpotConfig(face="band_back", color="#112233", u=0.45, v=-0.32, rx_mm=2.0, ry_mm=1.5),
            CatSpotConfig(face="cap_r_side", color="#223344", y=-2.5, z=1.5, rx_mm=2.0, ry_mm=1.5),
            CatSpotConfig(face="cap_l_side", color="#334455", y=2.5, z=-1.5, rx_mm=2.0, ry_mm=1.5),
        ),
    )

    class _CustomSkin:
        name = "test_decal"
        output_slug = "test_decal"
        title = "Test Decal"

        def style(self):
            return load_design("example_classic").style()

        def preset_data(self) -> CatPresetData:
            return preset

        def face_color(self, role: str) -> str:
            return preset.colors.get(role, preset.colors["default"])

    bundle = build_sheets(spec, _CustomSkin())
    report = validate_layout(bundle)
    assert report.ok, f"Unexpected errors: {report.errors}"
    decals_3d = _build_decals(mesh, preset)
    svg = bundle.pages_svg[0]

    # 1. Compare asymmetric white eye highlight on tapered tilted band_front (3D vs parsed SVG).
    front_3d = next(f for f in mesh.body_faces if f.fid == "band_front").vertices
    hl_3d = [d for d in decals_3d if d["part"] == "band_front" and d["c"] == "#ffffff"]
    assert len(hl_3d) == 2
    right_hl = max(hl_3d, key=lambda d: _mean3(d["v"])[0])
    rc = _mean3(right_hl["v"])
    hw_bot = abs(front_3d[2][0] - front_3d[3][0]) * 0.5
    hw_top = abs(front_3d[1][0] - front_3d[0][0]) * 0.5
    fc_y = 0.5 * (front_3d[0][1] + front_3d[2][1])
    fc_z = 0.5 * (front_3d[0][2] + front_3d[2][2])
    vy = 0.5 * (front_3d[0][1] + front_3d[1][1]) - 0.5 * (front_3d[2][1] + front_3d[3][1])
    vz = 0.5 * (front_3d[0][2] + front_3d[1][2]) - 0.5 * (front_3d[2][2] + front_3d[3][2])
    half_h = 0.5 * math.hypot(vy, vz)
    v_3d = ((rc[1] - fc_y) * (vy / (2.0 * half_h)) + (rc[2] - fc_z) * (vz / (2.0 * half_h))) / half_h
    hw_at_v = hw_bot + (v_3d + 1.0) * 0.5 * (hw_top - hw_bot)
    u_3d = rc[0] / hw_at_v

    m_grp = re.search(
        r'<g transform="translate\(([0-9.-]+) ([0-9.-]+)\) rotate\(90\)">(.*?)</g>',
        svg,
        flags=re.DOTALL,
    )
    assert m_grp is not None
    tx, ty = float(m_grp.group(1)), float(m_grp.group(2))
    white_ellipses = re.findall(
        r'<ellipse cx="([0-9.-]+)" cy="([0-9.-]+)"[^>]*fill="#ffffff"/>',
        m_grp.group(3),
    )
    assert len(white_ellipses) == 2
    svg_hl_pts = [(tx - float(ey_s), ty + float(ex_s)) for ex_s, ey_s in white_ellipses]
    right_svg_x, right_svg_y = min(svg_hl_pts, key=lambda pt: pt[1])
    x0 = bundle.band_panel_x0["band_front"]
    v_2d = ((right_svg_x - x0) / half_h) - 1.0
    hw_2d = hw_bot + (v_2d + 1.0) * 0.5 * (hw_top - hw_bot)
    u_2d = (bundle.band_center_y - right_svg_y) / hw_2d
    assert u_3d == pytest.approx(u_2d, abs=1e-2)
    assert v_3d == pytest.approx(v_2d, abs=1e-2)

    # 2. Compare asymmetric band_back spot (3D vs SVG) verifying panel width orientation is not flipped.
    back_3d = next(f for f in mesh.body_faces if f.fid == "band_back").vertices
    back_spot_3d = next(d for d in decals_3d if d["part"] == "band_back" and d["c"] == "#112233")
    bc = _mean3(back_spot_3d["v"])
    b_hw_i = abs(back_3d[2][0] - back_3d[3][0]) * 0.5
    b_hw_j = abs(back_3d[1][0] - back_3d[0][0]) * 0.5
    b_vy = 0.5 * (back_3d[0][1] + back_3d[1][1]) - 0.5 * (back_3d[2][1] + back_3d[3][1])
    b_vz = 0.5 * (back_3d[0][2] + back_3d[1][2]) - 0.5 * (back_3d[2][2] + back_3d[3][2])
    b_hh = 0.5 * math.hypot(b_vy, b_vz)
    b_cy = 0.5 * (back_3d[0][1] + back_3d[2][1])
    b_cz = 0.5 * (back_3d[0][2] + back_3d[2][2])
    back_v_3d = ((bc[1] - b_cy) * (b_vy / (2.0 * b_hh)) + (bc[2] - b_cz) * (b_vz / (2.0 * b_hh))) / b_hh
    back_hw = b_hw_i + (back_v_3d + 1.0) * 0.5 * (b_hw_j - b_hw_i)
    back_u_3d = bc[0] / back_hw
    m_back = re.search(r'<ellipse cx="([0-9.-]+)" cy="([0-9.-]+)"[^>]*fill="#112233"', svg)
    assert m_back is not None
    bx_svg, by_svg = float(m_back.group(1)), float(m_back.group(2))
    back_v_2d = 2.0 * (bx_svg - bundle.band_panel_x0["band_back"]) / bundle.band_panel_len["band_back"] - 1.0
    back_hw_2d = b_hw_i + (back_v_2d + 1.0) * 0.5 * (b_hw_j - b_hw_i)
    back_u_2d = (bundle.band_center_y - by_svg) / back_hw_2d
    assert back_u_3d == pytest.approx(back_u_2d, abs=1e-2)
    assert back_v_3d == pytest.approx(back_v_2d, abs=1e-2)

    # 3. Verify side cap spots in SVG match actual 3D _build_decals centroids and caps mirror.
    for fid, hex_col in (("cap_r_side", "#223344"), ("cap_l_side", "#334455")):
        sp3 = next(d for d in decals_3d if d["part"] == fid and d["c"] == hex_col)
        sc = _mean3(sp3["v"])
        orig3, e_r, e_d = bundle.cap_side_basis_2d[fid]
        dv = (sc[0] - orig3[0], sc[1] - orig3[1], sc[2] - orig3[2])
        exp_dr = dv[0] * e_r[0] + dv[1] * e_r[1] + dv[2] * e_r[2]
        exp_dd = dv[0] * e_d[0] + dv[1] * e_d[1] + dv[2] * e_d[2]
        m_cap = re.search(rf'<ellipse cx="([0-9.-]+)" cy="([0-9.-]+)"[^>]*fill="{hex_col}"', svg)
        assert m_cap is not None
        ox, oy = bundle.cap_side_origin[fid]
        assert float(m_cap.group(1)) - ox == pytest.approx(exp_dr, abs=0.05)
        assert float(m_cap.group(2)) - oy == pytest.approx(exp_dd, abs=0.05)

    rcx, rcy = bundle.cap_side_origin["cap_r_side"]
    lcx, lcy = bundle.cap_side_origin["cap_l_side"]
    r_side = next(f for f in bundle.cap_r.faces if f.fid == "cap_r_side").points
    l_side = next(f for f in bundle.cap_l.faces if f.fid == "cap_l_side").points
    r_rel = {(round(x - rcx, 4), round(y - rcy, 4)) for x, y in r_side}
    l_rel_mirrored = {(round(-(x - lcx), 4), round(y - lcy, 4)) for x, y in l_side}
    assert r_rel == l_rel_mirrored

    # 4. Ear inner triangles exist on both unfolded ears.
    inner_polys = re.findall(r'<polygon points="([^"]+)" fill="#f7cbd2"/>', svg)
    assert len(inner_polys) == 2

    # 5. Drawn front paws exist in actual SVG output, match horizontal & vertical mirror, and stay clear of seams.
    paw_paths = re.findall(
        r'<path d="(M [0-9.-]+ [0-9.-]+ L [^"]+)" fill="none" stroke="#3d312d"',
        svg,
    )
    assert len(paw_paths) == 6  # (outline + 2 toes) * 2 caps
    first_pts: list[tuple[float, float]] = []
    for d_str in paw_paths:
        m0 = re.match(r"M ([0-9.-]+) ([0-9.-]+)", d_str)
        assert m0 is not None
        first_pts.append((float(m0.group(1)), float(m0.group(2))))
    right_rel = sorted((x - rcx, y - rcy) for x, y in first_pts if x < (rcx + lcx) * 0.5)
    left_rel = sorted((-(x - lcx), y - lcy) for x, y in first_pts if x >= (rcx + lcx) * 0.5)
    assert len(right_rel) == 3 and len(left_rel) == 3
    for (rx, ry), (lx, ly) in zip(right_rel, left_rel, strict=True):
        assert rx == pytest.approx(lx, abs=0.05)
        assert ry == pytest.approx(ly, abs=0.05)


def test_tail_net_matches_analytic_width_profile() -> None:
    spec = load_spec(STANDARD_SPEC)
    bundle = build_sheets(spec, load_design("poc_blank"))
    outer = bundle.tail.cut_paths[0][0]
    # Tail is rotated vertically (90 deg) on the sheet, so its rounded tip sits at max y.
    tip_y = max(p[1] for p in outer)
    xs_at_tip = [p[0] for p in outer if abs(p[1] - tip_y) < 1e-6]
    assert max(xs_at_tip) - min(xs_at_tip) < 1e-6
    assert tail_width_at(0.0, spec) == pytest.approx(spec.tail.base_width_mm)


def test_clearance_broadphase_catches_near_miss_reserved_box() -> None:
    spec = load_spec(STANDARD_SPEC)
    bundle = build_sheets(spec, load_design("example_classic"))
    assert validate_layout(bundle).ok
    # Place a reserved box 0.5mm left of ear_r (no bbox overlap, but violates 1.0mm clearance).
    ex0, ey0, _, ey1 = bundle.ear_r.bbox
    tight_reserved = (*bundle.reserved, ("near_miss", (ex0 - 5.5, ey0, ex0 - 0.5, ey1)))
    bad = replace(bundle, reserved=tight_reserved)
    report = validate_layout(bad)
    assert not report.ok
    assert any("near_miss" in err for err in report.errors)


def test_preview_html_is_zero_cdn() -> None:
    spec = load_spec(STANDARD_SPEC)
    skin = load_design("example_classic")
    html = build_preview_html(spec, build_cat_mesh(spec), title=skin.title, preset=skin.preset_data())
    assert "http://" not in html
    assert "https://" not in html
    assert "<canvas" in html


def test_cli_build_smoke(tmp_path: Path) -> None:
    res = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "poly_cat", "example_classic", "--preview", "--out", str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "OK: example_classic" in res.stdout
    assert (tmp_path / "page1.svg").exists()
    assert (tmp_path / "example_classic_a4.html").exists()
    assert (tmp_path / "example_classic_3d_preview.html").exists()
