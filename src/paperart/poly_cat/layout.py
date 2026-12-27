"""Exact 2D net unfolding, glue tab generation, and A4 landscape SVG builder for the 26-face cat.

Body frame architecture (2+2 diagonal bridges):
  - Left cap (`cap_l`) carries full-width `band` bridge panels on faces 2, 6 (indices 1, 5)
    and short rim glue tabs on the other 6 faces (1, 3, 4, 5, 7, 8).
  - Right cap (`cap_r`) carries full-width `band` bridge panels on faces 4, 8 (indices 3, 7)
    and short rim glue tabs on the other 6 faces (1, 2, 3, 5, 6, 7).
  - Joining the 2+2 bridges to the paired short tabs locks both caps into a rigid body frame
    while faces 1, 3, 5, 7 keep short rim tabs under the smooth tab-free outer wrap strip.
  - The decorative outer `band` strip has NO side tabs (only 1 tinted end tab `BC`) and wraps
    smoothly around the frame starting from the face (`7·앞`).
  - Both ears are closed 4-face tetrahedrons with per-corner mitered internal closure tabs.
  - Front paws are drawn with cocoa lines on `cap_r_front` / `cap_l_front` (>= 1.5mm from seams).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..guides import draw_ruler, stroke_line, stroke_path
from ..net import BBox, TabPoly, bbox
from ..svg import Point, fmt, group, line, path_d, poly, text, wrap_svg
from .designs.base import PolyCatSkin
from .geometry import (
    BAND_FACE_NAMES,
    BASE_FRONT_BOTTOM_LEN_MM,
    BASE_FRONT_HEIGHT_MM,
    CatMesh,
    Vec3,
    build_cat_mesh,
    cap_front_mm_basis,
    cap_side_basis,
    front_paw_strokes_mm,
    tail_width_at,
)
from .spec import PolyCatSpec

CutPath = tuple[tuple[Point, ...], bool]  # (points, closed)

# Start the horizontal band at back_bottom (index 3) so the closure seam hides at the rear-bottom corner.
BAND_START_INDEX = 3
RIGHT_BRIDGE_INDICES: frozenset[int] = frozenset({3, 7})  # faces 4, 8
LEFT_BRIDGE_INDICES: frozenset[int] = frozenset({1, 5})  # faces 2, 6
FACE_KO_LABELS: dict[str, str] = {
    "top": "위",
    "back": "뒤",
    "bottom": "바닥",
    "front": "앞",
}


@dataclass(frozen=True)
class NetFace2D:
    fid: str
    part: str
    points: tuple[Point, ...]
    color_role: str


@dataclass(frozen=True)
class FoldedTabCheck:
    """Rigidly mapped folded tab vertices and target face polygon for containment checks."""

    label: str
    folded_pts: tuple[Point, ...]
    target_poly: tuple[Point, ...]
    target_name: str


@dataclass(frozen=True)
class NetPiece:
    name: str
    faces: tuple[NetFace2D, ...]
    tabs: tuple[TabPoly, ...]
    cut_paths: tuple[CutPath, ...]
    fold_lines: tuple[tuple[Point, Point], ...]
    guide_lines: tuple[tuple[Point, Point], ...]
    guide_polys: tuple[tuple[Point, ...], ...]
    edge_labels: tuple[tuple[Point, str], ...]
    access_hole: tuple[Point, ...] | None
    bbox: BBox
    extra_holes: tuple[tuple[Point, ...], ...] = ()
    folded_checks: tuple[FoldedTabCheck, ...] = ()


@dataclass(frozen=True)
class PolyCatSheetBundle:
    spec: PolyCatSpec
    mesh: CatMesh
    band: NetPiece
    cap_r: NetPiece
    cap_l: NetPiece
    ear_r: NetPiece
    ear_l: NetPiece
    tail: NetPiece
    pages_svg: tuple[str, ...]
    reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float
    band_panel_x0: dict[str, float]
    band_panel_len: dict[str, float]
    band_center_y: float
    cap_side_origin: dict[str, Point]
    cap_side_basis_2d: dict[str, tuple[Vec3, Vec3, Vec3]]
    cap_front_faces_2d: dict[str, tuple[Point, Point, Point, Point]]
    tail_tab_poly: tuple[Point, ...]
    access_hole_rect: BBox | None
    cap_min_tab_width_mm: float

    @property
    def all_pieces(self) -> tuple[NetPiece, ...]:
        return (self.band, self.cap_r, self.cap_l, self.ear_r, self.ear_l, self.tail)


def _dist3(a: Vec3, b: Vec3) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _sub2(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def _add2(a: Point, b: Point) -> Point:
    return (a[0] + b[0], a[1] + b[1])


def _scale2(a: Point, s: float) -> Point:
    return (a[0] * s, a[1] * s)


def _unit2(a: Point) -> Point:
    n = math.hypot(a[0], a[1])
    if n < 1e-12:
        raise ValueError(f"Zero-length 2D vector: {a}")
    return (a[0] / n, a[1] / n)


def _dot2(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _shift_pts(pts: tuple[Point, ...], dx: float, dy: float) -> tuple[Point, ...]:
    return tuple((p[0] + dx, p[1] + dy) for p in pts)


def _rotate_pt(p: Point, cx: float, cy: float, cos_a: float, sin_a: float) -> Point:
    rx, ry = p[0] - cx, p[1] - cy
    return (cx + rx * cos_a - ry * sin_a, cy + rx * sin_a + ry * cos_a)


def _transform_piece(piece: NetPiece, dx: float = 0.0, dy: float = 0.0, rot_deg: float = 0.0) -> NetPiece:
    """Translate and rotate every geometric feature of piece around its bbox center."""
    if abs(dx) < 1e-9 and abs(dy) < 1e-9 and abs(rot_deg) < 1e-9:
        return piece
    cx = 0.5 * (piece.bbox[0] + piece.bbox[2])
    cy = 0.5 * (piece.bbox[1] + piece.bbox[3])
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def xpt(p: Point) -> Point:
        rx, ry = _rotate_pt(p, cx, cy, ca, sa)
        return (rx + dx, ry + dy)

    def xpts(pts: tuple[Point, ...]) -> tuple[Point, ...]:
        return tuple(xpt(p) for p in pts)

    faces = [NetFace2D(f.fid, f.part, xpts(f.points), f.color_role) for f in piece.faces]
    tabs = [TabPoly(t.code, t.kind, xpts(t.points), xpt(t.label_pos), t.label) for t in piece.tabs]
    cut_paths = tuple((xpts(pts), closed) for pts, closed in piece.cut_paths)
    fold_lines = tuple((xpt(a), xpt(b)) for a, b in piece.fold_lines)
    guide_lines = tuple((xpt(a), xpt(b)) for a, b in piece.guide_lines)
    guide_polys = tuple(xpts(gp) for gp in piece.guide_polys)
    edge_labels = tuple((xpt(lp), lbl) for lp, lbl in piece.edge_labels)
    access_hole = xpts(piece.access_hole) if piece.access_hole is not None else None
    extra_holes = tuple(xpts(h) for h in piece.extra_holes)
    folded_checks = tuple(
        FoldedTabCheck(fc.label, xpts(fc.folded_pts), xpts(fc.target_poly), fc.target_name)
        for fc in piece.folded_checks
    )
    return NetPiece(
        name=piece.name,
        faces=tuple(faces),
        tabs=tuple(tabs),
        cut_paths=cut_paths,
        fold_lines=fold_lines,
        guide_lines=guide_lines,
        guide_polys=guide_polys,
        edge_labels=edge_labels,
        access_hole=access_hole,
        bbox=_poly_bbox(faces, tabs),
        extra_holes=extra_holes,
        folded_checks=folded_checks,
    )


def _place_third_point_svg(a: Point, b: Point, len_ac: float, len_bc: float, left_of_ab: bool) -> Point:
    """Place C in SVG coords (+x right, +y down) given edge A->B and distances AC, BC.

    When left_of_ab is True, C lies on the negative cross2(B-A, C-A) side (upward for rightward A->B).
    """
    ab = _sub2(b, a)
    d = math.hypot(ab[0], ab[1])
    if d < 1e-9:
        raise ValueError("Degenerate edge in _place_third_point_svg.")
    ux, uy = ab[0] / d, ab[1] / d
    proj = (d * d + len_ac * len_ac - len_bc * len_bc) / (2.0 * d)
    h2 = len_ac * len_ac - proj * proj
    if h2 < -1e-6:
        raise ValueError(f"Triangle inequality violated: d={d:.3f}, ac={len_ac:.3f}, bc={len_bc:.3f}")
    h = math.sqrt(max(0.0, h2))
    sign = -1.0 if left_of_ab else 1.0
    nx, ny = -uy * sign, ux * sign
    return (a[0] + proj * ux + h * nx, a[1] + proj * uy + h * ny)


def _poly_centroid(pts: tuple[Point, ...]) -> Point:
    m = float(len(pts))
    return (sum(p[0] for p in pts) / m, sum(p[1] for p in pts) / m)


def _poly_bbox(faces: list[NetFace2D], tabs: list[TabPoly]) -> BBox:
    all_pts = [p for f in faces for p in f.points] + [p for t in tabs for p in t.points]
    return bbox(all_pts)


def band_uv_to_svg(
    u: float,
    v: float,
    x0: float,
    panel_len: float,
    y_center: float,
    hw_i: float,
    hw_j: float,
) -> Point:
    """Map shared (u, v) decal coords onto a straight symmetric tapered band panel."""
    hw_here = hw_i + (v + 1.0) * 0.5 * (hw_j - hw_i)
    sx = x0 + (v + 1.0) * 0.5 * panel_len
    sy = y_center - u * hw_here
    return (sx, sy)


def _tab_open_cut(pts: tuple[Point, ...]) -> tuple[Point, ...]:
    """Return the free outer perimeter of a tab polygon omitting hinge edge pts[0]->pts[1]."""
    return (pts[0], *reversed(pts[2:]), pts[1])


def _make_trapezoid_tab(
    a: Point,
    b: Point,
    outward_sign: float,
    depth: float,
    taper: float,
    code: str,
    kind: str = "glue",
    label: str = "",
) -> TabPoly:
    ab = _sub2(b, a)
    length = math.hypot(ab[0], ab[1])
    ux, uy = ab[0] / length, ab[1] / length
    nx, ny = -uy * outward_sign, ux * outward_sign
    tp = min(taper, length * 0.35)
    p0 = a
    p1 = b
    p2 = (b[0] - ux * tp + nx * depth, b[1] - uy * tp + ny * depth)
    p3 = (a[0] + ux * tp + nx * depth, a[1] + uy * tp + ny * depth)
    pts = (p0, p1, p2, p3)
    return TabPoly(code=code, kind=kind, points=pts, label_pos=_poly_centroid(pts), label=label)


def _dist_pt_to_line_signed(p: Point, a: Point, b: Point, inside_ref: Point) -> float:
    """Signed distance from p to infinite line a->b (positive on the same side as inside_ref)."""
    u = _unit2(_sub2(b, a))
    n = (-u[1], u[0])
    if _dot2(n, _sub2(inside_ref, a)) < 0.0:
        n = (-n[0], -n[1])
    return _dot2(n, _sub2(p, a))


def _map_hinge_to_target(
    p: Point,
    h_a: Point,
    h_b: Point,
    t_a: Point,
    t_b: Point,
    t_inside: Point,
) -> Point:
    """Rigidly fold p across hinge h_a->h_b so it lands on the inside of target edge t_a->t_b."""
    hu = _unit2(_sub2(h_b, h_a))
    hn = (-hu[1], hu[0])
    vp = _sub2(p, h_a)
    along = _dot2(vp, hu)
    perp = abs(_dot2(vp, hn))
    tu = _unit2(_sub2(t_b, t_a))
    tn = (-tu[1], tu[0])
    if _dot2(tn, _sub2(t_inside, t_a)) < 0.0:
        tn = (-tn[0], -tn[1])
    return _add2(_add2(t_a, _scale2(tu, along)), _scale2(tn, perp))


def _build_band_piece(
    spec: PolyCatSpec,
    mesh: CatMesh,
    ox: float,
    y_center: float,
) -> tuple[NetPiece, dict[str, float], dict[str, float], BBox | None]:
    """Build tab-free straight outer wrap strip of 8 isosceles trapezoids with 1 tinted end tab BC."""
    ctd = spec.net.closure_tab_depth_mm
    tp = spec.net.tab_taper_mm
    n = len(spec.body.profile_yz)

    faces: list[NetFace2D] = []
    tabs: list[TabPoly] = []
    fold_lines: list[tuple[Point, Point]] = []
    guide_lines: list[tuple[Point, Point]] = []
    panel_x0: dict[str, float] = {}
    panel_len: dict[str, float] = {}
    top_chain: list[Point] = []
    bot_chain: list[Point] = []

    cur_x = ox
    access_hole: tuple[Point, ...] | None = None
    access_hole_rect: BBox | None = None

    for k in range(n):
        i = (BAND_START_INDEX + k) % n
        j = (i + 1) % n
        fname = BAND_FACE_NAMES[i] if n == len(BAND_FACE_NAMES) else f"seg{i}"
        fid = f"band_{fname}"
        seg_len = _dist3(mesh.band_vertices_r[i], mesh.band_vertices_r[j])
        hw_i = mesh.band_vertices_r[i][0]
        hw_j = mesh.band_vertices_r[j][0]
        x0, x1 = cur_x, cur_x + seg_len
        panel_x0[fid] = x0
        panel_len[fid] = seg_len

        p_tl = (x0, y_center - hw_i)
        p_tr = (x1, y_center - hw_j)
        p_br = (x1, y_center + hw_j)
        p_bl = (x0, y_center + hw_i)
        if k == 0:
            top_chain.append(p_tl)
            bot_chain.append(p_bl)
        top_chain.append(p_tr)
        bot_chain.append(p_br)
        faces.append(NetFace2D(fid=fid, part="band", points=(p_tl, p_tr, p_br, p_bl), color_role=fid))

        if k > 0:
            fold_lines.append((p_tl, p_bl))

        if fname == "bottom":
            hw_hole = spec.net.access_hole_width_mm
            hd_hole = spec.net.access_hole_depth_mm
            if hw_hole > 0.0 and hd_hole > 0.0:
                hx0 = x0 + (seg_len - hd_hole) / 2.0
                hx1 = hx0 + hd_hole
                hy0 = y_center - hw_hole / 2.0
                hy1 = y_center + hw_hole / 2.0
                access_hole = ((hx0, hy0), (hx1, hy0), (hx1, hy1), (hx0, hy1))
                access_hole_rect = (hx0, hy0, hx1, hy1)

            ty0 = y_center - spec.tail.base_width_mm / 2.0
            ty1 = y_center + spec.tail.base_width_mm / 2.0
            guide_lines.append(((x0 + spec.tail.base_tab_depth_mm, ty0), (x0 + spec.tail.base_tab_depth_mm, ty1)))
            guide_lines.append(((x0, ty0), (x0 + spec.tail.base_tab_depth_mm, ty0)))
            guide_lines.append(((x0, ty1), (x0 + spec.tail.base_tab_depth_mm, ty1)))

        cur_x = x1

    end_top = top_chain[-1]
    end_bot = bot_chain[-1]
    fold_lines.append((end_top, end_bot))
    bc_tab = _make_trapezoid_tab(end_top, end_bot, outward_sign=-1.0, depth=ctd, taper=tp, code="BC", kind="tinted_bc")
    tabs.append(bc_tab)

    cut_paths: list[CutPath] = [
        ((top_chain[0], bot_chain[0]), False),
        (tuple(top_chain), False),
        (tuple(bot_chain), False),
        (_tab_open_cut(bc_tab.points), False),
    ]
    if access_hole is not None:
        cut_paths.append((access_hole, True))

    piece = NetPiece(
        name="band",
        faces=tuple(faces),
        tabs=tuple(tabs),
        cut_paths=tuple(cut_paths),
        fold_lines=tuple(fold_lines),
        guide_lines=tuple(guide_lines),
        guide_polys=(),
        edge_labels=(),
        access_hole=access_hole,
        bbox=_poly_bbox(faces, tabs),
    )
    return piece, panel_x0, panel_len, access_hole_rect


def _build_cap_piece(
    side: str,
    spec: PolyCatSpec,
    mesh: CatMesh,
    cx: float,
    cy: float,
) -> tuple[
    NetPiece,
    tuple[Vec3, Vec3, Vec3],
    tuple[Point, Point, Point, Point],
    float,
]:
    """Build mirrored cap with 2 diagonal full-width bridges, 6 short rim tabs, and single-cut wedge tabs."""
    is_right = side == "R"
    part = "cap_r" if is_right else "cap_l"
    bridge_set = RIGHT_BRIDGE_INDICES if is_right else LEFT_BRIDGE_INDICES
    n = len(spec.body.profile_yz)
    side_3d = mesh.side_vertices_r if is_right else mesh.side_vertices_l
    band_3d = mesh.band_vertices_r if is_right else mesh.band_vertices_l
    opp_band_3d = mesh.band_vertices_l if is_right else mesh.band_vertices_r
    side_face_3d = next(f for f in mesh.body_faces if f.fid == f"{part}_side")
    orig3, e_right, e_down = cap_side_basis(side_face_3d, is_right)

    def proj(p: Vec3) -> Point:
        v = (p[0] - orig3[0], p[1] - orig3[1], p[2] - orig3[2])
        u_r = v[0] * e_right[0] + v[1] * e_right[1] + v[2] * e_right[2]
        u_d = v[0] * e_down[0] + v[1] * e_down[1] + v[2] * e_down[2]
        return (cx + u_r, cy + u_d)

    s2 = [proj(p) for p in side_3d]
    side_pts = tuple(reversed(s2)) if is_right else tuple(s2)
    faces: list[NetFace2D] = [NetFace2D(fid=f"{part}_side", part=part, points=side_pts, color_role=f"{part}_side")]
    tabs: list[TabPoly] = []
    fold_lines: list[tuple[Point, Point]] = []
    cut_paths: list[CutPath] = []
    guide_polys: list[tuple[Point, ...]] = []
    folded_checks: list[FoldedTabCheck] = []
    front_quad_2d: tuple[Point, Point, Point, Point] = ((0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0))

    petal_q: list[tuple[Point, Point]] = []
    petal_polys: list[tuple[Point, ...]] = []

    for i in range(n):
        j = (i + 1) % n
        fname = BAND_FACE_NAMES[i] if n == len(BAND_FACE_NAMES) else f"seg{i}"
        fid = f"{part}_{fname}"

        si2, sj2 = s2[i], s2[j]
        li = _dist3(side_3d[i], band_3d[i])
        lj = _dist3(side_3d[j], band_3d[j])
        diag_ib = _dist3(side_3d[i], band_3d[j])
        diag_jb = _dist3(side_3d[j], band_3d[i])

        qi2 = _place_third_point_svg(si2, sj2, li, diag_jb, left_of_ab=not is_right)
        qj2 = _place_third_point_svg(si2, sj2, diag_ib, lj, left_of_ab=not is_right)
        petal_q.append((qi2, qj2))

        pts = (si2, sj2, qj2, qi2) if is_right else (sj2, si2, qi2, qj2)
        petal_polys.append(pts)
        faces.append(NetFace2D(fid=fid, part=part, points=pts, color_role=fid))
        fold_lines.append((si2, sj2))
        if fname == "front":
            # Canonical order: (inner_bottom, outer_bottom, outer_top, inner_top) = (qi2, si2, sj2, qj2).
            front_quad_2d = (qi2, si2, sj2, qj2)

        num = str(i + 1)
        ko_tag = FACE_KO_LABELS.get(fname, "")
        lbl = f"{num}·{ko_tag}" if ko_tag else num

        if i in bridge_set:
            # Full-width single-layer band bridge reaching directly across to the opposite cap seam.
            wi = _dist3(band_3d[i], opp_band_3d[i])
            wj = _dist3(band_3d[j], opp_band_3d[j])
            diag_bi_oj = _dist3(band_3d[i], opp_band_3d[j])
            diag_bj_oi = _dist3(band_3d[j], opp_band_3d[i])
            li2 = _place_third_point_svg(qi2, qj2, wi, diag_bj_oi, left_of_ab=not is_right)
            lj2 = _place_third_point_svg(qi2, qj2, diag_bi_oj, wj, left_of_ab=not is_right)
            bridge_pts = (qi2, qj2, lj2, li2) if is_right else (qj2, qi2, li2, lj2)
            tabs.append(
                TabPoly(
                    code=f"{'BRG' if is_right else 'BLG'}{i}",
                    kind="bridge_panel",
                    points=bridge_pts,
                    label_pos=_poly_centroid(bridge_pts),
                    label=lbl,
                )
            )
            fold_lines.append((qi2, qj2))
            cut_paths.append(((qi2, li2, lj2, qj2), False))
        else:
            # Short 4.8mm glue tab along the opposite rim edge for receiving the paired bridge panel or wrap strip.
            out_dir_rim = _unit2(_sub2(_add2(qi2, qj2), _add2(si2, sj2)))
            u_rim = _unit2(_sub2(qj2, qi2))
            rim_n = (-u_rim[1], u_rim[0])
            out_sign = 1.0 if _dot2(rim_n, out_dir_rim) > 0.0 else -1.0
            rtab = _make_trapezoid_tab(
                qi2,
                qj2,
                outward_sign=out_sign,
                depth=4.8,
                taper=1.5,
                code=f"{'RT' if is_right else 'LT'}{i}",
                kind="glue",
                label=lbl,
            )
            tabs.append(rtab)
            fold_lines.append((qi2, qj2))
            cut_paths.append((_tab_open_cut(rtab.points), False))

        if i == spec.ear.mount_face_index:
            guide_polys.append((qj2, sj2, si2))

    # Single-cut full-gap triangle wedge tabs (sj, qj, P) sharing cut line sj->qi_next with neighbor petal j.
    # Pull P inward along sj->qi_next so the folded tab always fits strictly inside neighbor petal j.
    min_tab_w = float("inf")
    for i in range(n):
        j = (i + 1) % n
        _, qj = petal_q[i]
        qi_next, _ = petal_q[j]
        sj = s2[j]
        next_poly = petal_polys[j]
        next_center = _poly_centroid(next_poly)
        len_next = math.hypot(qi_next[0] - sj[0], qi_next[1] - sj[1])
        dir_a = _unit2(_sub2(qj, sj))
        dir_b = _unit2(_sub2(qi_next, sj))
        gap_rad = math.acos(max(-1.0, min(1.0, _dot2(dir_a, dir_b))))

        # Binary search the farthest P along sj->qi_next whose rigidly folded image stays >= 0.5mm inside petal j.
        lo_t, hi_t = 0.25, 0.99
        for _ in range(28):
            mid = 0.5 * (lo_t + hi_t)
            cand_p = _add2(sj, _scale2(dir_b, mid * len_next))
            folded_p = _map_hinge_to_target(cand_p, sj, qj, sj, qi_next, next_center)
            # Measure margin only against non-hinge edges of neighbor petal j.
            m_min = min(
                _dist_pt_to_line_signed(folded_p, next_poly[k], next_poly[(k + 1) % 4], next_center)
                for k in range(4)
                if not (
                    math.hypot(next_poly[k][0] - sj[0], next_poly[k][1] - sj[1]) < 1e-4
                    and math.hypot(next_poly[(k + 1) % 4][0] - qi_next[0], next_poly[(k + 1) % 4][1] - qi_next[1])
                    < 1e-4
                )
                and not (
                    math.hypot(next_poly[k][0] - qi_next[0], next_poly[k][1] - qi_next[1]) < 1e-4
                    and math.hypot(next_poly[(k + 1) % 4][0] - sj[0], next_poly[(k + 1) % 4][1] - sj[1]) < 1e-4
                )
            )
            if m_min >= 0.5:
                lo_t = mid
            else:
                hi_t = mid

        p_tri = _add2(sj, _scale2(dir_b, lo_t * len_next))
        # Perpendicular width of triangle tab at P relative to hinge sj->qj.
        tab_w = (lo_t * len_next) * math.sin(gap_rad)
        min_tab_w = min(min_tab_w, tab_w)

        tab_pts = (sj, qj, p_tri)
        code = f"{'CR' if is_right else 'CL'}{i}"
        tabs.append(TabPoly(code=code, kind="glue", points=tab_pts, label_pos=_poly_centroid(tab_pts), label=""))
        fold_lines.append((sj, qj))
        # Single straight shared cut sj->qi_next + single short cut p_tri->qj (zero acute double-snip wedge!).
        cut_paths.append(((sj, qi_next), False))
        cut_paths.append(((p_tri, qj), False))

        folded_p_final = _map_hinge_to_target(p_tri, sj, qj, sj, qi_next, next_center)
        folded_checks.append(
            FoldedTabCheck(
                label=code,
                folded_pts=(sj, qi_next, folded_p_final),
                target_poly=next_poly,
                target_name=f"{part}_petal{j}",
            )
        )

    piece = NetPiece(
        name=part,
        faces=tuple(faces),
        tabs=tuple(tabs),
        cut_paths=tuple(cut_paths),
        fold_lines=tuple(fold_lines),
        guide_lines=(),
        guide_polys=tuple(guide_polys),
        edge_labels=(),
        access_hole=None,
        bbox=_poly_bbox(faces, tabs),
        folded_checks=tuple(folded_checks),
    )
    return piece, (orig3, e_right, e_down), front_quad_2d, min_tab_w


def _make_mitered_tab_for_target(
    p_a: Point,
    p_b: Point,
    inside_ref: Point,
    t_a: Point,
    t_b: Point,
    t_other: Point,
    max_depth: float,
    code: str,
) -> tuple[TabPoly, tuple[Point, ...]]:
    """Build an outward trapezoid tab whose tapers match the target triangle's corner angles."""
    ab = _sub2(p_b, p_a)
    length = math.hypot(ab[0], ab[1])
    u = (ab[0] / length, ab[1] / length)
    cand = (-u[1], u[0])
    n_out = cand if _dot2(cand, _sub2(inside_ref, p_a)) < 0.0 else (-cand[0], -cand[1])

    # Interior angles of target triangle at t_a and t_b.
    tu = _unit2(_sub2(t_b, t_a))
    va = _unit2(_sub2(t_other, t_a))
    vb = _unit2(_sub2(t_other, t_b))
    ang_a = math.acos(max(-1.0, min(1.0, _dot2(tu, va))))
    ang_b = math.acos(max(-1.0, min(1.0, _dot2((-tu[0], -tu[1]), vb))))
    # Obtuse corners (>= 90 deg) need zero extra taper; using cos/sin avoids negative tan spikes.
    sin_a = math.sin(ang_a)
    sin_b = math.sin(ang_b)
    c_a = max(0.0, math.cos(ang_a) / max(sin_a, 1e-6))
    c_b = max(0.0, math.cos(ang_b) / max(sin_b, 1e-6))
    denom = c_a + c_b
    eff_depth = max_depth if denom < 1e-6 else min(max_depth, max(0.8, (length - 0.9) / denom))
    t_a_off = min(length * 0.48, eff_depth * c_a + 0.30)
    t_b_off = min(length * 0.48, eff_depth * c_b + 0.30)
    if t_a_off + t_b_off >= length - 0.25:
        scale_t = (length - 0.35) / (t_a_off + t_b_off)
        t_a_off *= scale_t
        t_b_off *= scale_t

    p0, p1 = p_a, p_b
    p2 = (p_b[0] - u[0] * t_b_off + n_out[0] * eff_depth, p_b[1] - u[1] * t_b_off + n_out[1] * eff_depth)
    p3 = (p_a[0] + u[0] * t_a_off + n_out[0] * eff_depth, p_a[1] + u[1] * t_a_off + n_out[1] * eff_depth)
    tab = TabPoly(
        code=code, kind="glue", points=(p0, p1, p2, p3), label_pos=_poly_centroid((p0, p1, p2, p3)), label=""
    )

    t_in = _poly_centroid((t_a, t_b, t_other))
    folded = (
        _map_hinge_to_target(p0, p_a, p_b, t_a, t_b, t_in),
        _map_hinge_to_target(p1, p_a, p_b, t_a, t_b, t_in),
        _map_hinge_to_target(p2, p_a, p_b, t_a, t_b, t_in),
        _map_hinge_to_target(p3, p_a, p_b, t_a, t_b, t_in),
    )
    return tab, folded


def _build_ear_piece(
    side: str,
    spec: PolyCatSpec,
    mesh: CatMesh,
    target_cx: float,
    target_cy: float,
) -> NetPiece:
    """Unfold closed 4-face tetrahedron ear with corner-matched internal closure tabs."""
    is_right = side == "R"
    part = "ear_r" if is_right else "ear_l"
    b_back, s_back, s_front = mesh.ear_bases[side]
    apex = mesh.ear_apexes[side]

    l_bb = _dist3(apex, b_back)
    l_sb = _dist3(apex, s_back)
    l_sf = _dist3(apex, s_front)
    d_fb = _dist3(s_front, b_back)
    d_sf_sb = _dist3(s_front, s_back)
    d_bb_sb = _dist3(b_back, s_back)

    a2 = (0.0, 0.0)
    ang_outer = math.acos(max(-1.0, min(1.0, (l_sf * l_sf + l_sb * l_sb - d_sf_sb * d_sf_sb) / (2.0 * l_sf * l_sb))))
    if is_right:
        p_sb = (math.sin(-ang_outer / 2.0) * l_sb, math.cos(-ang_outer / 2.0) * l_sb)
        p_sf = (math.sin(ang_outer / 2.0) * l_sf, math.cos(ang_outer / 2.0) * l_sf)
        p_bb_back = _place_third_point_svg(a2, p_sb, l_bb, d_bb_sb, left_of_ab=False)
        p_bb_front = _place_third_point_svg(a2, p_sf, l_bb, d_fb, left_of_ab=True)
        p_bb_base = _place_third_point_svg(p_sb, p_sf, d_bb_sb, d_fb, left_of_ab=False)
        raw_faces = [
            NetFace2D(fid=f"{part}_back", part=part, points=(a2, p_sb, p_bb_back), color_role=f"{part}_back"),
            NetFace2D(fid=f"{part}_outer", part=part, points=(a2, p_sf, p_sb), color_role=f"{part}_outer"),
            NetFace2D(fid=f"{part}_front", part=part, points=(a2, p_bb_front, p_sf), color_role=f"{part}_front"),
            NetFace2D(fid=f"{part}_base", part=part, points=(p_sb, p_sf, p_bb_base), color_role=f"{part}_base"),
        ]
        free_bf = (p_sf, p_bb_base)
        target_bf = (p_sf, p_bb_front, a2)
        free_bb = (p_sb, p_bb_base)
        target_bb = (p_sb, p_bb_back, a2)
        base_out_ref = _poly_centroid((p_sb, p_sf, p_bb_base))
    else:
        p_sf = (math.sin(-ang_outer / 2.0) * l_sf, math.cos(-ang_outer / 2.0) * l_sf)
        p_sb = (math.sin(ang_outer / 2.0) * l_sb, math.cos(ang_outer / 2.0) * l_sb)
        p_bb_front = _place_third_point_svg(a2, p_sf, l_bb, d_fb, left_of_ab=False)
        p_bb_back = _place_third_point_svg(a2, p_sb, l_bb, d_bb_sb, left_of_ab=True)
        p_bb_base = _place_third_point_svg(p_sf, p_sb, d_fb, d_bb_sb, left_of_ab=False)
        raw_faces = [
            NetFace2D(fid=f"{part}_front", part=part, points=(a2, p_sf, p_bb_front), color_role=f"{part}_front"),
            NetFace2D(fid=f"{part}_outer", part=part, points=(a2, p_sb, p_sf), color_role=f"{part}_outer"),
            NetFace2D(fid=f"{part}_back", part=part, points=(a2, p_bb_back, p_sb), color_role=f"{part}_back"),
            NetFace2D(fid=f"{part}_base", part=part, points=(p_sf, p_bb_base, p_sb), color_role=f"{part}_base"),
        ]
        free_bf = (p_sf, p_bb_base)
        target_bf = (p_sf, p_bb_front, a2)
        free_bb = (p_sb, p_bb_base)
        target_bb = (p_sb, p_bb_back, a2)
        base_out_ref = _poly_centroid((p_sf, p_bb_base, p_sb))

    td = min(spec.ear.tab_depth_mm, 2.5)
    # Match each ear closure tab precisely to the triangle face it glues inside.
    tab_side, fold_side = _make_mitered_tab_for_target(
        a2, p_bb_back, p_sb, a2, p_bb_front, p_sf, max_depth=td, code=f"E{side}S"
    )
    tab_bf, fold_bf = _make_mitered_tab_for_target(
        free_bf[0], free_bf[1], base_out_ref, target_bf[0], target_bf[1], target_bf[2], max_depth=td, code=f"E{side}BF"
    )
    tab_bb, fold_bb = _make_mitered_tab_for_target(
        free_bb[0], free_bb[1], base_out_ref, target_bb[0], target_bb[1], target_bb[2], max_depth=td, code=f"E{side}BB"
    )
    raw_tabs = [tab_side, tab_bf, tab_bb]

    raw_bb = _poly_bbox(raw_faces, raw_tabs)
    dx = target_cx - (raw_bb[0] + raw_bb[2]) / 2.0
    dy = target_cy - (raw_bb[1] + raw_bb[3]) / 2.0

    faces = tuple(NetFace2D(f.fid, f.part, _shift_pts(f.points, dx, dy), f.color_role) for f in raw_faces)
    tabs = tuple(
        TabPoly(t.code, t.kind, _shift_pts(t.points, dx, dy), (t.label_pos[0] + dx, t.label_pos[1] + dy), t.label)
        for t in raw_tabs
    )
    a2s = (a2[0] + dx, a2[1] + dy)
    sfs = (p_sf[0] + dx, p_sf[1] + dy)
    sbs = (p_sb[0] + dx, p_sb[1] + dy)
    bbs_f = (p_bb_front[0] + dx, p_bb_front[1] + dy)
    bbs_b = (p_bb_back[0] + dx, p_bb_back[1] + dy)
    bbs_base = (p_bb_base[0] + dx, p_bb_base[1] + dy)

    front_poly = next(f.points for f in faces if f.fid == f"{part}_front")
    back_poly = next(f.points for f in faces if f.fid == f"{part}_back")
    folded_checks = (
        FoldedTabCheck(f"E{side}S", _shift_pts(fold_side, dx, dy), front_poly, f"{part}_front"),
        FoldedTabCheck(f"E{side}BF", _shift_pts(fold_bf, dx, dy), front_poly, f"{part}_front"),
        FoldedTabCheck(f"E{side}BB", _shift_pts(fold_bb, dx, dy), back_poly, f"{part}_back"),
    )

    fold_lines = (
        (a2s, sfs),
        (a2s, sbs),
        (sfs, sbs),
        (a2s, bbs_b),
        (bbs_base, sfs),
        (bbs_base, sbs),
    )
    cut_paths: tuple[CutPath, ...] = (
        ((a2s, bbs_f), False),
        ((bbs_f, sfs), False),
        ((sbs, bbs_b), False),
        *((_tab_open_cut(t.points), False) for t in tabs),
    )
    base_center = _poly_centroid(faces[3].points)
    return NetPiece(
        name=part,
        faces=faces,
        tabs=tabs,
        cut_paths=cut_paths,
        fold_lines=fold_lines,
        guide_lines=(),
        guide_polys=(),
        edge_labels=((base_center, "바닥"),),
        access_hole=None,
        bbox=_poly_bbox(list(faces), list(tabs)),
        folded_checks=folded_checks,
    )


def _build_tail_piece(spec: PolyCatSpec, ox: float, oy: float) -> tuple[NetPiece, tuple[Point, ...]]:
    """Sample tail_width_at densely along a straight axis so the rounded tip matches the spec exactly."""
    steps = 40
    length = spec.tail.length_mm
    top_pts: list[Point] = []
    bot_pts: list[Point] = []
    cy = oy + spec.tail.tip_width_mm / 2.0
    for i in range(steps + 1):
        u = i / steps
        x = ox + u * length
        hw = max(tail_width_at(u, spec) / 2.0, 0.0)
        top_pts.append((x, cy - hw))
        bot_pts.append((x, cy + hw))
    split_idx = round(steps * 0.70)
    body_pts = tuple(top_pts[: split_idx + 1] + list(reversed(bot_pts[: split_idx + 1])))
    tip_pts = tuple(top_pts[split_idx:] + list(reversed(bot_pts[split_idx:])))
    open_outer = tuple(top_pts + list(reversed(bot_pts)))

    tab = _make_trapezoid_tab(
        top_pts[0],
        bot_pts[0],
        outward_sign=1.0,
        depth=spec.tail.base_tab_depth_mm,
        taper=0.8,
        code="TL",
        kind="back_glue",
        label="",
    )
    faces = [
        NetFace2D(fid="tail_body", part="tail", points=body_pts, color_role="tail"),
        NetFace2D(fid="tail_tip", part="tail", points=tip_pts, color_role="tail_tip"),
    ]
    cut_paths: tuple[CutPath, ...] = (
        (open_outer, False),
        (_tab_open_cut(tab.points), False),
    )
    piece = NetPiece(
        name="tail",
        faces=tuple(faces),
        tabs=(tab,),
        cut_paths=cut_paths,
        fold_lines=(),
        guide_lines=((top_pts[0], bot_pts[0]),),
        guide_polys=(),
        edge_labels=(),
        access_hole=None,
        bbox=_poly_bbox(faces, [tab]),
    )
    return piece, tab.points


def _svg_ellipse(cx: float, cy: float, rx: float, ry: float, fill: str) -> str:
    return f'<ellipse cx="{fmt(cx)}" cy="{fmt(cy)}" rx="{fmt(rx)}" ry="{fmt(ry)}" fill="{fill}"/>'


def _svg_polyline(pts: list[Point], color: str, width_mm: float) -> str:
    d = path_d(tuple(pts), closed=False)
    return (
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{fmt(width_mm)}" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def _svg_w_mouth(
    cx: float,
    cy: float,
    color: str,
    half_span: float = 2.2,
    depth: float = 1.15,
    stroke_width_mm: float = 0.65,
) -> str:
    d = (
        f"M {fmt(cx - half_span)} {fmt(cy - 0.25)} "
        f"Q {fmt(cx - half_span * 0.52)} {fmt(cy + depth)} {fmt(cx)} {fmt(cy - 0.45)} "
        f"Q {fmt(cx + half_span * 0.52)} {fmt(cy + depth)} {fmt(cx + half_span)} {fmt(cy - 0.25)}"
    )
    return (
        f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{fmt(stroke_width_mm)}" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )


def _render_css(spec: PolyCatSpec, skin: PolyCatSkin) -> str:
    st = skin.style()
    pr = spec.print
    return f"""
      .cut {{ fill: none; stroke: {st.cut_color}; stroke-width: {fmt(pr.cut_stroke_mm)}; stroke-linejoin: round; stroke-linecap: round; }}
      .cut-halo {{ fill: none; stroke: #ffffff; stroke-width: {fmt(pr.cut_stroke_mm + 0.35)}; stroke-linejoin: round; stroke-linecap: round; opacity: 0.72; }}
      .fold {{ fill: none; stroke: {st.fold_color}; stroke-width: {fmt(pr.fold_stroke_mm)}; stroke-dasharray: 1.6 1.2; stroke-linecap: round; }}
      .fold-halo {{ fill: none; stroke: #ffffff; stroke-width: {fmt(pr.fold_stroke_mm + 0.25)}; opacity: 0.55; }}
      .guide {{ fill: none; stroke: #6fa3d6; stroke-width: 0.22; stroke-dasharray: 0.9 0.9; opacity: 0.78; }}
      .guide-lbl {{ font: 400 1.85px "Segoe UI", "Malgun Gothic", sans-serif; fill: #5a90c7; }}
      .tab-fill {{ fill: url(#hatch); stroke: none; }}
      .tab-bridge {{ fill: url(#hatch-soft); stroke: none; }}
      .tab-back {{ fill: #f9f9f9; stroke: none; }}
      .title {{ font: 700 3.9px "Segoe UI", "Malgun Gothic", sans-serif; fill: {st.text_color}; }}
      .subtitle {{ font: 400 2.1px "Segoe UI", "Malgun Gothic", sans-serif; fill: {st.muted_text_color}; }}
      .part-label {{ font: 700 2.4px "Segoe UI", "Malgun Gothic", sans-serif; fill: {st.text_color}; }}
      .small {{ font: 400 2.0px "Segoe UI", "Malgun Gothic", sans-serif; fill: {st.muted_text_color}; }}
      .tiny {{ font: 400 1.7px "Segoe UI", "Malgun Gothic", sans-serif; fill: {st.muted_text_color}; }}
      .seam-lbl {{ font: 600 1.85px "Segoe UI", "Malgun Gothic", sans-serif; fill: {st.muted_text_color}; }}
      .dim {{ font: 400 1.95px "Segoe UI", "Malgun Gothic", sans-serif; fill: {st.text_color}; }}
    """


def build_sheets(spec: PolyCatSpec, skin: PolyCatSkin) -> PolyCatSheetBundle:
    mesh = build_cat_mesh(spec)
    preset = skin.preset_data()

    # Tightly packed A4 landscape layout for 1.4x scale: band top-left, ears stacked right,
    # upright caps interlocked diagonally below band, vertical tail + 50mm rulers bottom-right.
    band_ox, band_y_center = 10.0, 44.5
    band, panel_x0, panel_len, access_hole_rect = _build_band_piece(spec, mesh, band_ox, band_y_center)
    ear_r = _transform_piece(_build_ear_piece("R", spec, mesh, 258.0, 31.0), rot_deg=90.0)
    ear_l = _build_ear_piece("L", spec, mesh, 269.0, 86.0)

    # Middle/lower main area: 2+2 diagonal bridges (R: 4,8 / L: 2,6) complete the body frame.
    cap_r_cx, cap_r_cy = 69.0, 131.0
    cap_r, basis_r, front_2d_r, min_w_r = _build_cap_piece("R", spec, mesh, cap_r_cx, cap_r_cy)
    cap_l_cx, cap_l_cy = 179.0, 131.0
    cap_l, basis_l, front_2d_l, min_w_l = _build_cap_piece("L", spec, mesh, cap_l_cx, cap_l_cy)

    # Right lower column: vertical curled tail alongside vertical/horizontal 50mm rulers.
    tail_raw, tail_tab_raw = _build_tail_piece(spec, 0.0, 0.0)
    tail_cx, tail_cy = 279.0, 146.0
    tail = _transform_piece(
        tail_raw,
        dx=tail_cx - 0.5 * (tail_raw.bbox[0] + tail_raw.bbox[2]),
        dy=tail_cy - 0.5 * (tail_raw.bbox[1] + tail_raw.bbox[3]),
        rot_deg=90.0,
    )
    tail_tab = tail.tabs[0].points if tail.tabs else tail_tab_raw

    all_pieces = (band, cap_r, cap_l, ear_r, ear_l, tail)

    st = skin.style()
    bc_col = skin.face_color("band_back_bottom")
    body_tint = skin.face_color("default")
    defs = [
        (
            '<pattern id="hatch" width="2.8" height="2.8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="2.8" stroke="{st.hatch_color}" stroke-width="0.34"/></pattern>'
        ),
        (
            '<pattern id="hatch-soft" width="3.8" height="3.8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="3.8" stroke="{st.hatch_color}" stroke-width="0.28"/></pattern>'
        ),
    ]
    fills_bleed: list[str] = []
    fills_core: list[str] = []
    tab_fills: list[str] = []
    tab_labels: list[str] = []
    for piece in all_pieces:
        for t in piece.tabs:
            if t.kind == "tinted_bc":
                tab_fills.append(poly(t.points, "tab-fill"))
                pts_s = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in t.points)
                fills_core.append(f'<polygon points="{pts_s}" fill="{bc_col}" opacity="0.65"/>')
            elif t.kind == "bridge_panel":
                pts_s = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in t.points)
                # Subtle body tint inside bridge panels avoids stark white gaps beneath the outer wrap strip.
                fills_core.append(f'<polygon points="{pts_s}" fill="{body_tint}"/>')
                tab_fills.append(poly(t.points, "tab-bridge"))
            elif t.kind == "back_glue":
                tab_fills.append(poly(t.points, "tab-back"))
            else:
                tab_fills.append(poly(t.points, "tab-fill"))
            if t.label:
                tab_labels.append(
                    text(t.label_pos[0], t.label_pos[1] + 0.65, t.label, "seam-lbl", text_anchor="middle")
                )
        for f in piece.faces:
            col = skin.face_color(f.color_role)
            pts_str = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in f.points)
            # Draw bleed strokes underneath all crisp face fills so no face bleeds across a fold crease.
            if spec.print.bleed_mm > 0 and col.lower() != "#ffffff" and f.part != "tail":
                fills_bleed.append(
                    f'<polygon points="{pts_str}" fill="{col}" stroke="{col}" '
                    f'stroke-width="{fmt(spec.print.bleed_mm * 1.6)}" stroke-linejoin="round"/>'
                )
            fills_core.append(f'<polygon points="{pts_str}" fill="{col}"/>')
    fills = fills_bleed + fills_core

    decal_items: list[str] = []
    by_fid = {f.fid: f for f in band.faces}
    face_idx = {f"band_{name}": idx for idx, name in enumerate(BAND_FACE_NAMES)}
    n_prof = len(spec.body.profile_yz)

    def _hw_pair(fid: str) -> tuple[float, float]:
        idx = face_idx[fid]
        return (
            mesh.band_vertices_r[idx][0],
            mesh.band_vertices_r[(idx + 1) % n_prof][0],
        )

    for spot in preset.spots:
        if spot.face.startswith("band_") and spot.face in by_fid:
            hw_i, hw_j = _hw_pair(spot.face)
            sx, sy = band_uv_to_svg(
                spot.u, spot.v, panel_x0[spot.face], panel_len[spot.face], band_y_center, hw_i, hw_j
            )
            decal_items.append(_svg_ellipse(sx, sy, spot.ry_mm, spot.rx_mm, spot.color))
        elif spot.face in ("cap_r_side", "cap_l_side"):
            is_r = spot.face == "cap_r_side"
            ccx, ccy = (cap_r_cx, cap_r_cy) if is_r else (cap_l_cx, cap_l_cy)
            decal_items.append(
                _svg_ellipse(ccx + (1.0 if is_r else -1.0) * spot.y, ccy - spot.z, spot.rx_mm, spot.ry_mm, spot.color)
            )

    if preset.face is not None and "band_front" in by_fid:
        fc = preset.face
        x0 = panel_x0["band_front"]
        plen = panel_len["band_front"]
        hw_i, hw_j = _hw_pair("band_front")
        fcx = x0 + plen * 0.5
        hh = plen * 0.5
        f_items: list[str] = []
        for sgn in (1.0, -1.0):
            hw_eye = hw_i + (fc.eye_v + 1.0) * 0.5 * (hw_j - hw_i)
            ex = -sgn * fc.eye_u * hw_eye
            ey = -fc.eye_v * hh
            f_items.append(_svg_ellipse(ex, ey, fc.eye_rx_mm, fc.eye_ry_mm, fc.eye_color))
            hw_hl = hw_i + (fc.eye_v + 0.07 + 1.0) * 0.5 * (hw_j - hw_i)
            f_items.append(
                _svg_ellipse(
                    -sgn * (fc.eye_u + 0.03) * hw_hl,
                    -(fc.eye_v + 0.07) * hh,
                    fc.eye_rx_mm * 0.30,
                    fc.eye_ry_mm * 0.27,
                    "#ffffff",
                )
            )
            bv = fc.eye_v - 0.34
            hw_bl = hw_i + (bv + 1.0) * 0.5 * (hw_j - hw_i)
            bx = -sgn * (fc.eye_u + 0.12) * hw_bl
            by = -bv * hh
            f_items.append(_svg_ellipse(bx, by, fc.eye_rx_mm * 1.15, fc.eye_ry_mm * 0.55, fc.blush_color))
        face_s = plen / BASE_FRONT_HEIGHT_MM
        f_items.append(_svg_ellipse(0.0, -(fc.eye_v - 0.14) * hh, 0.90 * face_s, 0.60 * face_s, fc.nose_color))
        f_items.append(
            _svg_w_mouth(
                0.0,
                -(fc.eye_v - 0.32) * hh,
                fc.eye_color,
                half_span=2.2 * face_s,
                depth=1.15 * face_s,
                stroke_width_mm=0.65 * face_s,
            )
        )
        decal_items.append(group(f_items, transform=f"translate({fmt(fcx)} {fmt(band_y_center)}) rotate(90)"))

        if fc.draw_front_paws:
            body_by_id = {f.fid: f for f in mesh.body_faces}
            for fid, q2 in (("cap_r_front", front_2d_r), ("cap_l_front", front_2d_l)):
                _, _, _, inner_len, bottom_len, inner_slope = cap_front_mm_basis(body_by_id[fid])
                paw_s = bottom_len / BASE_FRONT_BOTTOM_LEN_MM
                outline, toe1, toe2 = front_paw_strokes_mm(inner_len, bottom_len, inner_slope)
                qi2, si2, _, qj2 = q2
                e_out_2 = _unit2(_sub2(si2, qi2))
                ui_2 = _sub2(qj2, qi2)
                dp = _dot2(ui_2, e_out_2)
                e_up_2 = _unit2((ui_2[0] - dp * e_out_2[0], ui_2[1] - dp * e_out_2[1]))

                def map_pt(
                    pt_mm: tuple[float, float],
                    o: Point = qi2,
                    eo: Point = e_out_2,
                    eu: Point = e_up_2,
                ) -> Point:
                    return (o[0] + pt_mm[0] * eo[0] + pt_mm[1] * eu[0], o[1] + pt_mm[0] * eo[1] + pt_mm[1] * eu[1])

                decal_items.append(_svg_polyline([map_pt(p) for p in outline], fc.eye_color, 0.50 * paw_s))
                decal_items.append(_svg_polyline([map_pt(p) for p in toe1], fc.eye_color, 0.42 * paw_s))
                decal_items.append(_svg_polyline([map_pt(p) for p in toe2], fc.eye_color, 0.42 * paw_s))

    inner_col = preset.colors.get("ear_inner")
    if inner_col is not None:
        for ear_piece in (ear_r, ear_l):
            for f in ear_piece.faces:
                if f.fid.endswith("_front"):
                    c = _poly_centroid(f.points)
                    tri = tuple((c[0] + (p[0] - c[0]) * 0.56, c[1] + (p[1] - c[1]) * 0.56) for p in f.points)
                    decal_items.append(
                        f'<polygon points="{" ".join(f"{fmt(x)},{fmt(y)}" for x, y in tri)}" fill="{inner_col}"/>'
                    )

    fills_hole: list[str] = []
    if band.access_hole is not None:
        fills_hole.append(
            f'<polygon points="{" ".join(f"{fmt(x)},{fmt(y)}" for x, y in band.access_hole)}" fill="#ffffff"/>'
        )

    guides: list[str] = []
    folds: list[str] = []
    cuts: list[str] = []
    for piece in all_pieces:
        for gp in piece.guide_polys:
            guides.append(f'<path d="{path_d(gp, closed=True)}" class="guide"/>')
            gc = _poly_centroid(gp)
            guides.append(text(gc[0], gc[1] + 0.6, "귀", "guide-lbl", text_anchor="middle"))
        for g1, g2 in piece.guide_lines:
            guides.extend(stroke_line(g1[0], g1[1], g2[0], g2[1], "guide"))
        for lp, ltxt in piece.edge_labels:
            guides.append(text(lp[0], lp[1] + 0.6, ltxt, "seam-lbl", text_anchor="middle"))
        for f1, f2 in piece.fold_lines:
            folds.extend(stroke_line(f1[0], f1[1], f2[0], f2[1], "fold"))
        for pts_cp, is_closed in piece.cut_paths:
            cuts.extend(stroke_path(path_d(pts_cp, closed=is_closed), "cut"))

    if access_hole_rect is not None:
        hx0, hy0, hx1, hy1 = access_hole_rect
        guides.append(text((hx0 + hx1) / 2.0, (hy0 + hy1) / 2.0 - 0.4, "마무리", "tiny", text_anchor="middle"))
        guides.append(text((hx0 + hx1) / 2.0, (hy0 + hy1) / 2.0 + 1.8, "구멍", "tiny", text_anchor="middle"))

    cap_r_bot_y = max(p[1] for f in cap_r.faces if f.fid == "cap_r_bottom" for p in f.points)
    cap_l_bot_y = max(p[1] for f in cap_l.faces if f.fid == "cap_l_bottom" for p in f.points)

    tail_tab_note = text(tail_cx, tail.bbox[1] - 1.2, "꼬리 탭: 뒷면 풀칠", "tiny", text_anchor="middle")

    labels = [
        text(10.0, 12.2, f"{skin.title} — A4 1:1 (100%)", "title"),
        text(
            10.0,
            16.2,
            (
                f"몸통 26면(교차 뚜껑 2 + 겉띠 1) · "
                f"{spec.body.total_width_mm:.1f}×{spec.body.depth_mm:.1f}×{spec.body.height_mm:.1f}mm · "
                "귀 2 · 꼬리 1 · 권장 80~120g/m²"
            ),
            "subtitle",
        ),
        text(band_ox, band.bbox[1] - 1.8, "겉 몸통 띠 (양옆 탭 없음 · 끝 탭 BC 하나로 감싸 붙임)", "part-label"),
        text(ear_r.bbox[0] - 2.0, 31.0, "우 귀", "part-label", text_anchor="end"),
        text(269.0, ear_l.bbox[1] - 2.0, "좌 귀", "part-label", text_anchor="middle"),
        text(
            cap_r_cx + 12.0,
            cap_r_bot_y + 11.5,
            "오른쪽 뚜껑 (다리 4·8 + 탭 1·2·3·5·6·7)",
            "part-label",
            text_anchor="middle",
        ),
        text(
            cap_l_cx + 12.0,
            cap_l_bot_y + 11.5,
            "왼쪽 뚜껑 (다리 2·6 + 탭 1·3·4·5·7·8)",
            "part-label",
            text_anchor="middle",
        ),
        text(tail_cx, tail.bbox[1] - 4.0, "꼬리 (말아 뒤로 컬)", "part-label", text_anchor="middle"),
        tail_tab_note,
    ]

    inst_x, inst_y = 124.0, 10.6
    instructions = [
        line(inst_x, inst_y, inst_x + 7.5, inst_y, "cut"),
        text(inst_x + 9.0, inst_y + 0.6, "실선: 자르기", "tiny"),
        line(inst_x + 24.5, inst_y, inst_x + 32.0, inst_y, "fold"),
        text(inst_x + 33.5, inst_y + 0.6, "점선: 산접기", "tiny"),
        line(inst_x + 49.0, inst_y, inst_x + 56.5, inst_y, "guide"),
        text(inst_x + 58.0, inst_y + 0.6, "파란 선: 부착 위치", "tiny"),
        f'<rect x="{fmt(inst_x + 77.0)}" y="{fmt(inst_y - 1.1)}" width="5.8" height="2.2" class="tab-fill"/>',
        text(inst_x + 84.0, inst_y + 0.6, "빗금: 인쇄면 풀칠", "tiny"),
        text(
            inst_x,
            inst_y + 4.0,
            "1. 회색 점선만 눌러 자국을 내고 오립니다. 귀 2개를 4면체로 완성해 파란 삼각형에 바닥으로 붙입니다.",
            "tiny",
        ),
        text(
            inst_x,
            inst_y + 7.2,
            "2. 두 뚜껑을 삼각 탭으로 오목하게 접은 뒤 다리(우 4·8, 좌 2·6)를 반대쪽 탭에 붙여 프레임을 완성합니다.",
            "tiny",
        ),
        text(
            inst_x,
            inst_y + 10.4,
            "3. 탭 없는 겉 띠는 얼굴 면부터 붙여 뒤쪽 BC로 닫고, 꼬리(뒷면 풀칠)를 바닥 뒤쪽 파란 선에 붙입니다.",
            "tiny",
        ),
    ]

    ruler_h_x, ruler_h_y = 206.0, 192.0
    ruler_v_x, ruler_v_y = 260.0, 132.0
    ruler_h = draw_ruler(ruler_h_x, ruler_h_y, spec.print.ruler_mm, vertical=False)
    ruler_v = draw_ruler(ruler_v_x, ruler_v_y, spec.print.ruler_mm, vertical=True)
    reserved: tuple[tuple[str, BBox], ...] = (
        ("title", (10.0, 8.2, 118.0, 18.0)),
        ("instructions", (inst_x, inst_y - 2.0, inst_x + 99.0, inst_y + 11.4)),
        ("ruler_h", (ruler_h_x - 2.0, ruler_h_y - 4.0, ruler_h_x + spec.print.ruler_mm + 9.0, ruler_h_y + 9.0)),
        ("ruler_v", (ruler_v_x - 5.0, ruler_v_y - 5.0, ruler_v_x + 8.0, ruler_v_y + spec.print.ruler_mm + 3.0)),
    )

    body = [
        group(fills, gid="fills"),
        group(tab_fills, gid="tabs"),
        group(decal_items, gid="decals"),
        group(fills_hole, gid="hole-white"),
        group(guides, gid="guides"),
        group(tab_labels, gid="tab-labels"),
        group(folds, gid="folds"),
        group(cuts, gid="cuts"),
        group(labels, gid="labels"),
        group(instructions, gid="instructions"),
        ruler_h,
        ruler_v,
    ]
    svg = wrap_svg(
        spec.page.width_mm,
        spec.page.height_mm,
        f"{skin.title} (A4 1:1)",
        defs,
        body,
        _render_css(spec, skin),
    )

    return PolyCatSheetBundle(
        spec=spec,
        mesh=mesh,
        band=band,
        cap_r=cap_r,
        cap_l=cap_l,
        ear_r=ear_r,
        ear_l=ear_l,
        tail=tail,
        pages_svg=(svg,),
        reserved=reserved,
        bleed_mm=spec.print.bleed_mm,
        band_panel_x0=panel_x0,
        band_panel_len=panel_len,
        band_center_y=band_y_center,
        cap_side_origin={"cap_r_side": (cap_r_cx, cap_r_cy), "cap_l_side": (cap_l_cx, cap_l_cy)},
        cap_side_basis_2d={"cap_r_side": basis_r, "cap_l_side": basis_l},
        cap_front_faces_2d={"cap_r_front": front_2d_r, "cap_l_front": front_2d_l},
        tail_tab_poly=tail_tab,
        access_hole_rect=access_hole_rect,
        cap_min_tab_width_mm=min(min_w_r, min_w_l),
    )
