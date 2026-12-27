"""Exact 2D net unfolding, 3D kinematics, and affine UV mapping for the hexa-kaleidocycle."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..net import Segment, TabPoly
from ..svg import Point
from .spec import KaleidocycleSpec

Vec3 = tuple[float, float, float]
Affine2D = tuple[float, float, float, float, float, float]  # SVG matrix(a, b, c, d, e, f)
MeshVertexId = tuple[int, int]  # (col % 6, row_idx % 2)

BAND_DISPLAY_PHASES_DEG: tuple[float, float, float, float] = (90.0, 0.0, 270.0, 180.0)


@dataclass(frozen=True)
class NetTriangle:
    band: int
    axis_col: int
    side: str  # "L" | "R"
    points_2d: tuple[Point, Point, Point]
    mesh_ids: tuple[MeshVertexId, MeshVertexId, MeshVertexId]
    image_pts: tuple[Point, Point, Point]  # target coords in band image space (mm, centered at 0,0)
    image_to_sheet: Affine2D  # maps band image mm (x, y) -> sheet mm (X, Y)


@dataclass(frozen=True)
class FoldedTabCheck:
    label: str
    folded_pts: tuple[Point, ...]
    target_tri: tuple[Point, Point, Point]
    target_name: str


@dataclass(frozen=True)
class KaleidocycleNet:
    origin_x: float
    origin_y: float
    triangles: tuple[NetTriangle, ...]
    outer_contour: tuple[Point, ...]
    mountain_diagonals: tuple[Segment, ...]
    hinge_verticals: tuple[Segment, ...]
    tabs: tuple[TabPoly, ...]
    folded_checks: tuple[FoldedTabCheck, ...]


def _add3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _cross3(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm3(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _rot_z3(pt: Vec3, deg: float) -> Vec3:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (c * pt[0] - s * pt[1], s * pt[0] + c * pt[1], pt[2])


def build_ring_hinges(spec: KaleidocycleSpec, alpha_e_deg: float) -> tuple[tuple[Vec3, Vec3], ...]:
    """Return 6 hinge endpoint pairs (H_0..H_5) with right-handed chirality matching printed side outside."""
    a = spec.ring.edge_mm
    d = spec.ring.midpoint_dist_mm
    ae = math.radians(alpha_e_deg)
    ce, se = math.cos(ae), math.sin(ae)
    ao = math.atan2(-0.5 * ce, se)
    co, so = math.cos(ao), math.sin(ao)
    u_e: Vec3 = (ce, 0.0, se)
    u_o: Vec3 = (co * 0.5, co * math.sqrt(3.0) / 2.0, so)
    n = _cross3(u_e, u_o)
    nn = _norm3(n)
    n = (n[0] / nn, n[1] / nn, n[2] / nn)
    if n[1] < 0.0:
        n = (-n[0], -n[1], -n[2])
    r_o = 2.0 * d * n[1] / math.sqrt(3.0)
    r_e = 0.5 * r_o - d * n[0]
    dz = d * n[2]
    m_e0: Vec3 = (r_e, 0.0, -dz / 2.0)
    m_o0: Vec3 = (0.5 * r_o, math.sqrt(3.0) / 2.0 * r_o, dz / 2.0)
    h0 = (
        _add3(m_e0, (-0.5 * a * u_e[0], -0.5 * a * u_e[1], -0.5 * a * u_e[2])),
        _add3(m_e0, (0.5 * a * u_e[0], 0.5 * a * u_e[1], 0.5 * a * u_e[2])),
    )
    h1 = (
        _add3(m_o0, (-0.5 * a * u_o[0], -0.5 * a * u_o[1], -0.5 * a * u_o[2])),
        _add3(m_o0, (0.5 * a * u_o[0], 0.5 * a * u_o[1], 0.5 * a * u_o[2])),
    )
    theta0 = spec.ring.theta0_deg
    hinges: list[tuple[Vec3, Vec3]] = []
    for k in range(3):
        # Negate Z for physical right-handed chirality so printed net faces outward without mirroring.
        for base_h in (h0, h1):
            p0 = _rot_z3(base_h[0], 120.0 * k + theta0)
            p1 = _rot_z3(base_h[1], 120.0 * k + theta0)
            hinges.append(((p0[0], p0[1], -p0[2]), (p1[0], p1[1], -p1[2])))
    return tuple(hinges)


def compute_min_inner_radius(spec: KaleidocycleSpec, steps: int = 360) -> float:
    """Scan turning cycle [0, 360) and return minimum signed radial coordinate across all 12 hinge endpoints."""
    a = spec.ring.edge_mm
    d = spec.ring.midpoint_dist_mm
    if d <= 0.0:
        return -a / 2.0
    best = float("inf")
    for idx in range(steps):
        ae = math.radians(idx * 360.0 / steps)
        ce, se = math.cos(ae), math.sin(ae)
        ao = math.atan2(-0.5 * ce, se)
        co, so = math.cos(ao), math.sin(ao)
        u_e: Vec3 = (ce, 0.0, se)
        u_o: Vec3 = (co * 0.5, co * math.sqrt(3.0) / 2.0, so)
        n = _cross3(u_e, u_o)
        nn = _norm3(n)
        n = (n[0] / nn, n[1] / nn, n[2] / nn)
        if n[1] < 0.0:
            n = (-n[0], -n[1], -n[2])
        r_o = 2.0 * d * n[1] / math.sqrt(3.0)
        r_e = 0.5 * r_o - d * n[0]
        best = min(best, r_e - 0.5 * a * abs(ce), r_o - 0.5 * a * abs(co))
    return best


def solve_affine_matrix(
    src: tuple[Point, Point, Point],
    dst: tuple[Point, Point, Point],
) -> Affine2D:
    """Solve exact 2D affine matrix (a, b, c, d, e, f) mapping src[i] -> dst[i]."""
    (x0, y0), (x1, y1), (x2, y2) = src
    (u0, v0), (u1, v1), (u2, v2) = dst
    dx1, dy1 = x1 - x0, y1 - y0
    dx2, dy2 = x2 - x0, y2 - y0
    det = dx1 * dy2 - dx2 * dy1
    if abs(det) < 1e-12:
        raise ValueError("Degenerate source triangle in solve_affine_matrix.")
    du1, dv1 = u1 - u0, v1 - v0
    du2, dv2 = u2 - u0, v2 - v0
    a = (du1 * dy2 - du2 * dy1) / det
    c = (dx1 * du2 - dx2 * du1) / det
    e = u0 - a * x0 - c * y0
    b = (dv1 * dy2 - dv2 * dy1) / det
    d = (dx1 * dv2 - dx2 * dv1) / det
    f = v0 - b * x0 - d * y0
    return (a, b, c, d, e, f)


def apply_affine(mat: Affine2D, pt: Point) -> Point:
    a, b, c, d, e, f = mat
    return (a * pt[0] + c * pt[1] + e, b * pt[0] + d * pt[1] + f)


def _grid_pt(ox: float, oy: float, a: float, w: float, col: int, row_idx: int) -> Point:
    y_off = 0.5 * a if col % 2 == 0 else 0.0
    return (ox + col * w, oy + y_off + row_idx * a)


def build_kaleidocycle_net(spec: KaleidocycleSpec, origin_x: float, origin_y: float) -> KaleidocycleNet:
    a = spec.ring.edge_mm
    w = spec.ring.col_width_mm
    g = spec.tabs.tube_hinge_gap_mm
    ed = spec.tabs.end_tab_depth_mm
    et = spec.tabs.end_tab_taper_mm

    triangles: list[NetTriangle] = []
    for band in range(4):
        hinges = build_ring_hinges(spec, BAND_DISPLAY_PHASES_DEG[band])
        axes = (1, 3, 5) if band % 2 == 0 else (2, 4, 0)
        r_top = band // 2
        y_top_row = origin_y + 0.5 * a * band
        for c_axis in axes:
            c_left_vert = 5 if c_axis == 0 else c_axis - 1
            c_right_vert = (c_axis + 1) % 6
            side_row = r_top if band % 2 == 0 else r_top + 1
            x_ax_left = origin_x + (6.0 * w if c_axis == 0 else c_axis * w)
            x_ax_right = origin_x + c_axis * w

            p_lt = (x_ax_left, y_top_row)
            p_lb = (x_ax_left, y_top_row + a)
            p_ll = (x_ax_left - w, y_top_row + 0.5 * a)
            ids_l = ((c_axis, r_top), (c_axis, r_top + 1), (c_left_vert, side_row))
            img_l = tuple((hinges[c][r % 2][0], -hinges[c][r % 2][1]) for c, r in ids_l)
            src_l = (img_l[0], img_l[1], img_l[2])
            triangles.append(
                NetTriangle(
                    band=band,
                    axis_col=c_axis,
                    side="L",
                    points_2d=(p_lt, p_lb, p_ll),
                    mesh_ids=ids_l,
                    image_pts=src_l,
                    image_to_sheet=solve_affine_matrix(src_l, (p_lt, p_lb, p_ll)),
                )
            )

            p_rt = (x_ax_right, y_top_row)
            p_rb = (x_ax_right, y_top_row + a)
            p_rr = (x_ax_right + w, y_top_row + 0.5 * a)
            ids_r = ((c_axis, r_top), (c_axis, r_top + 1), (c_right_vert, side_row))
            img_r = tuple((hinges[c][r % 2][0], -hinges[c][r % 2][1]) for c, r in ids_r)
            src_r = (img_r[0], img_r[1], img_r[2])
            triangles.append(
                NetTriangle(
                    band=band,
                    axis_col=c_axis,
                    side="R",
                    points_2d=(p_rt, p_rb, p_rr),
                    mesh_ids=ids_r,
                    image_pts=src_r,
                    image_to_sheet=solve_affine_matrix(src_r, (p_rt, p_rb, p_rr)),
                )
            )

    def gp(col: int, row_idx: int) -> Point:
        return _grid_pt(origin_x, origin_y, a, w, col, row_idx)

    # 8 continuous internal diagonal mountain fold lines (4 '/' + 4 '\').
    mountain_diagonals: tuple[Segment, ...] = (
        (gp(0, 1), gp(3, 0)),
        (gp(0, 2), gp(5, 0)),
        (gp(2, 2), gp(6, 0)),
        (gp(4, 2), gp(6, 1)),
        (gp(4, 0), gp(6, 1)),
        (gp(2, 0), gp(6, 2)),
        (gp(0, 0), gp(4, 2)),
        (gp(0, 1), gp(2, 2)),
    )

    # 5 internal bidirectional vertical hinges + right end seam hinge on col 6.
    hinge_verticals: tuple[Segment, ...] = (
        (gp(1, 0), gp(1, 2)),
        (gp(2, 0), gp(2, 2)),
        (gp(3, 0), gp(3, 2)),
        (gp(4, 0), gp(4, 2)),
        (gp(5, 0), gp(5, 2)),
        (gp(6, 0), gp(6, 2)),
    )

    # 6 split bottom right-triangle tube tabs (clear of hinges x1,x3,x5 and valley corners x0,x2,x4,x6).
    y_bot = origin_y + 2.5 * a
    tabs: list[TabPoly] = []
    folded_checks: list[FoldedTabCheck] = []
    tri_by_key = {(t.band, t.axis_col, t.side): t.points_2d for t in triangles}
    # Use inset dx along base edge and proportional dy so the tab hinge lies cleanly along the bottom cut line.
    g_h = min(g, 0.25 * w)
    dy_step = (0.5 * a / w) * g_h
    for col in range(6):
        is_up = col % 2 == 0  # (0,2.5)->(1,2.0), (2,2.5)->(3,2.0), (4,2.5)->(5,2.0)
        if is_up:
            p_lo = (origin_x + col * w + g_h, y_bot - dy_step)
            p_hi = (origin_x + (col + 1) * w - g_h, origin_y + 2.0 * a + dy_step)
            p_corner = (p_hi[0], y_bot)
            target_tri = tri_by_key[(0, col + 1, "L")]
        else:
            p_hi = (origin_x + col * w + g_h, origin_y + 2.0 * a + dy_step)
            p_lo = (origin_x + (col + 1) * w - g_h, y_bot - dy_step)
            p_corner = (p_hi[0], y_bot)
            target_tri = tri_by_key[(0, col, "R")]
        pts = (p_lo, p_hi, p_corner) if is_up else (p_hi, p_lo, p_corner)
        cx = (pts[0][0] + pts[1][0] + pts[2][0]) / 3.0
        cy = (pts[0][1] + pts[1][1] + pts[2][1]) / 3.0
        tabs.append(TabPoly(f"T-{col + 1}", "tube", pts, (cx, cy), f"T{col + 1}"))
        folded_checks.append(
            FoldedTabCheck(
                label=f"T{col + 1}",
                folded_pts=tuple((px, py - 2.0 * a) for px, py in pts),
                target_tri=target_tri,
                target_name=f"band0-col{col}",
            )
        )

    # 2 right-edge end glue tabs on x6 (Band 1 and Band 3).
    x6 = origin_x + 6.0 * w
    for idx, (r_lo, r_hi, band_idx) in enumerate(((0, 1, 1), (1, 2, 3)), start=1):
        y0 = origin_y + 0.5 * a + r_lo * a
        y1 = origin_y + 0.5 * a + r_hi * a
        pts_e = (
            (x6, y0),
            (x6 + ed, y0 + et),
            (x6 + ed, y1 - et),
            (x6, y1),
        )
        tabs.append(TabPoly(f"E-{idx}", "end", pts_e, (x6 + ed / 2.0, (y0 + y1) / 2.0), f"E{idx}"))
        folded_checks.append(
            FoldedTabCheck(
                label=f"E{idx}",
                folded_pts=tuple((px - 6.0 * w, py) for px, py in pts_e),
                target_tri=tri_by_key[(band_idx, 0, "R")],
                target_name=f"band{band_idx}-col0",
            )
        )

    # Build exact simple clockwise outer contour tracing top zigzag -> right end tabs -> bottom tube tabs -> left edge.
    outer_pts: list[Point] = [
        gp(0, 0),
        gp(1, 0),
        gp(2, 0),
        gp(3, 0),
        gp(4, 0),
        gp(5, 0),
        gp(6, 0),
        # Right end tab E1
        (x6 + ed, origin_y + 0.5 * a + et),
        (x6 + ed, origin_y + 1.5 * a - et),
        gp(6, 1),
        # Right end tab E2
        (x6 + ed, origin_y + 1.5 * a + et),
        (x6 + ed, origin_y + 2.5 * a - et),
        gp(6, 2),
    ]
    # Trace bottom tube tabs from right (col 5) back to left (col 0).
    for col in range(5, -1, -1):
        tab = tabs[col]
        if col % 2 == 1:
            # p_hi (left), p_lo (right), p_corner (left, y_bot)
            p_hi, p_lo, p_corner = tab.points
            outer_pts.extend([p_lo, p_corner, p_hi])
            if col > 0:
                outer_pts.append(gp(col, 2))
        else:
            # p_lo (left), p_hi (right), p_corner (right, y_bot)
            p_lo, p_hi, p_corner = tab.points
            outer_pts.extend([p_hi, p_corner, p_lo])
            if col > 0:
                outer_pts.append(gp(col, 2))
    outer_pts.append(gp(0, 2))
    outer_pts.append(gp(0, 1))
    # Deduplicate consecutive identical points if g_h == 0.
    dedup_outer = tuple(pt for i, pt in enumerate(outer_pts) if i == 0 or pt != outer_pts[i - 1])

    return KaleidocycleNet(
        origin_x=origin_x,
        origin_y=origin_y,
        triangles=tuple(triangles),
        outer_contour=dedup_outer,
        mountain_diagonals=mountain_diagonals,
        hinge_verticals=hinge_verticals,
        tabs=tuple(tabs),
        folded_checks=tuple(folded_checks),
    )
