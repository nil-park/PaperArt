"""Strict geometric and layout validation for the 26-face low-poly cat net."""

from __future__ import annotations

import math

from ..net import (
    BBox,
    ValidationReport,
    check_bbox_in_page,
    on_segment,
    orient,
    point_in_poly_strict,
    proper_intersect,
    rects_overlap,
)
from ..svg import Point
from .geometry import BAND_FACE_NAMES, Vec3, cap_front_mm_basis, check_mesh_integrity, front_paw_strokes_mm
from .layout import LEFT_BRIDGE_INDICES, RIGHT_BRIDGE_INDICES, NetPiece, PolyCatSheetBundle


def _dist2(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dist3(a: Vec3, b: Vec3) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _signed_area_svg(poly: tuple[Point, ...]) -> float:
    """Positive signed area means CW in SVG coords (+x right, +y down)."""
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s * 0.5


def collinear_overlap_length(a1: Point, a2: Point, b1: Point, b2: Point, eps: float = 1e-5) -> float:
    """Return overlap length if segments a1->a2 and b1->b2 are collinear, else 0.0."""
    vx, vy = a2[0] - a1[0], a2[1] - a1[1]
    len_a = math.hypot(vx, vy)
    len_b = math.hypot(b2[0] - b1[0], b2[1] - b1[1])
    if len_a < eps or len_b < eps:
        return 0.0
    ux, uy = vx / len_a, vy / len_a
    d1 = abs((b1[0] - a1[0]) * uy - (b1[1] - a1[1]) * ux)
    d2 = abs((b2[0] - a1[0]) * uy - (b2[1] - a1[1]) * ux)
    if d1 > eps or d2 > eps:
        return 0.0
    t1 = (b1[0] - a1[0]) * ux + (b1[1] - a1[1]) * uy
    t2 = (b2[0] - a1[0]) * ux + (b2[1] - a1[1]) * uy
    lo = max(0.0, min(t1, t2))
    hi = min(len_a, max(t1, t2))
    return max(0.0, hi - lo)


def total_cut_fold_overlap_mm(piece: NetPiece, eps: float = 1e-5) -> float:
    """Total collinear length where a cut stroke lies on top of a fold crease."""
    cut_segs: list[tuple[Point, Point]] = []
    for pts, closed in piece.cut_paths:
        n = len(pts)
        limit = n if closed else n - 1
        for i in range(limit):
            cut_segs.append((pts[i], pts[(i + 1) % n]))
    total = 0.0
    for f1, f2 in piece.fold_lines:
        for c1, c2 in cut_segs:
            total += collinear_overlap_length(f1, f2, c1, c2, eps=eps)
    return total


def has_self_intersection(poly: tuple[Point, ...], eps: float = 1e-6) -> bool:
    """Return True if any two non-adjacent edges of a simple closed polygon cross."""
    n = len(poly)
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if proper_intersect(a1, a2, poly[j], poly[(j + 1) % n], eps=eps):
                return True
    return False


def polys_have_area_overlap(a: tuple[Point, ...], b: tuple[Point, ...], eps: float = 1e-5) -> bool:
    """Return True if two simple polygons share positive interior area."""
    na, nb = len(a), len(b)
    for i in range(na):
        a1, a2 = a[i], a[(i + 1) % na]
        for j in range(nb):
            b1, b2 = b[j], b[(j + 1) % nb]
            if proper_intersect(a1, a2, b1, b2, eps=eps):
                return True
    for i in range(na):
        p = a[i]
        if point_in_poly_strict(p, b, eps=eps):
            return True
        mid = ((p[0] + a[(i + 1) % na][0]) * 0.5, (p[1] + a[(i + 1) % na][1]) * 0.5)
        if point_in_poly_strict(mid, b, eps=eps):
            return True
    for j in range(nb):
        p = b[j]
        if point_in_poly_strict(p, a, eps=eps):
            return True
        mid = ((p[0] + b[(j + 1) % nb][0]) * 0.5, (p[1] + b[(j + 1) % nb][1]) * 0.5)
        if point_in_poly_strict(mid, a, eps=eps):
            return True
    ca = (sum(p[0] for p in a) / na, sum(p[1] for p in a) / na)
    cb = (sum(p[0] for p in b) / nb, sum(p[1] for p in b) / nb)
    return point_in_poly_strict(ca, b, eps=eps) or point_in_poly_strict(cb, a, eps=eps)


def _point_in_or_on_poly(p: Point, poly_pts: tuple[Point, ...], eps: float = 1e-4) -> bool:
    if point_in_poly_strict(p, poly_pts, eps=eps):
        return True
    n = len(poly_pts)
    for k in range(n):
        a, b = poly_pts[k], poly_pts[(k + 1) % n]
        if abs(orient(a, b, p)) < eps * max(1.0, _dist2(a, b)) and on_segment(a, b, p, eps=eps):
            return True
    return False


def _dist_pt_to_segment(p: Point, a: Point, b: Point) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return _dist2(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / l2))
    return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy))


def _check_piece_internal_disjoint(piece: NetPiece, errors: list[str]) -> None:
    polys: list[tuple[str, tuple[Point, ...]]] = [(f.fid, f.points) for f in piece.faces] + [
        (f"tab_{t.code}", t.points) for t in piece.tabs
    ]
    for name, pts in polys:
        if has_self_intersection(pts):
            errors.append(f"{piece.name}: self-intersecting polygon {name}")
    for i in range(len(polys)):
        for j in range(i + 1, len(polys)):
            na, pa = polys[i]
            nb, pb = polys[j]
            if polys_have_area_overlap(pa, pb):
                errors.append(f"{piece.name}: interior overlap between {na} and {nb}")


def _check_folded_tabs_contained(piece: NetPiece, errors: list[str]) -> None:
    """Verify every rigidly folded tab stays inside its mating face polygon."""
    for fc in piece.folded_checks:
        for pt in fc.folded_pts:
            if not _point_in_or_on_poly(pt, fc.target_poly):
                errors.append(f"{piece.name}: folded tab {fc.label} protrudes outside {fc.target_name}")


def _check_drawn_front_paws_margin(bundle: PolyCatSheetBundle, errors: list[str], min_mm: float = 1.5) -> None:
    """Ensure every point on the drawn front paw strokes stays >= min_mm inside cap_*_front."""
    body_by_id = {f.fid: f for f in bundle.mesh.body_faces}
    for fid in ("cap_r_front", "cap_l_front"):
        _, _, _, inner_len, bottom_len, inner_slope = cap_front_mm_basis(body_by_id[fid])
        outline, toe1, toe2 = front_paw_strokes_mm(inner_len, bottom_len, inner_slope)
        # In (d_out, d_up) mm coords, build the exact cap_*_front trapezoid vertices.
        q_ib = (0.0, 0.0)
        q_ob = (bottom_len, 0.0)
        # Compute outer-top vertex distance from inner-top using parallel seam ratio.
        fv = body_by_id[fid].vertices
        cx = sum(p[0] for p in fv) / 4.0
        inner_pts = sorted((p for p in fv if abs(p[0]) < abs(cx)), key=lambda p: p[2])
        outer_pts = sorted((p for p in fv if abs(p[0]) >= abs(cx)), key=lambda p: p[2])
        top_len = _dist3(inner_pts[1], outer_pts[1])
        h_inner = math.sqrt(
            max(0.0, inner_len * inner_len - (inner_slope**2) * (inner_len**2) / (1.0 + inner_slope**2))
        )
        q_it = (h_inner * inner_slope, h_inner)
        q_ot = (q_it[0] + top_len, h_inner)
        edges = ((q_ib, q_ob), (q_ob, q_ot), (q_ot, q_it), (q_it, q_ib))
        for stroke in (outline, toe1, toe2):
            for pt in stroke:
                d_min = min(_dist_pt_to_segment(pt, e0, e1) for e0, e1 in edges)
                if d_min < min_mm - 1e-4:
                    errors.append(f"{fid}: drawn paw point {pt} is only {d_min:.2f} mm from seam (min {min_mm} mm)")
                    return


def _check_edge_lengths_match_3d(bundle: PolyCatSheetBundle, errors: list[str]) -> None:
    mesh = bundle.mesh
    n = len(bundle.spec.body.profile_yz)

    for i in range(n):
        j = (i + 1) % n
        fname = BAND_FACE_NAMES[i] if n == len(BAND_FACE_NAMES) else f"seg{i}"
        fid = f"band_{fname}"
        expected_len = _dist3(mesh.band_vertices_r[i], mesh.band_vertices_r[j])
        actual_len = bundle.band_panel_len[fid]
        if abs(expected_len - actual_len) > 1e-6:
            errors.append(f"{fid}: unfolded length {actual_len:.4f} != 3D length {expected_len:.4f}")
        f = next(fp for fp in bundle.band.faces if fp.fid == fid)
        exp_wi = 2.0 * mesh.band_vertices_r[i][0]
        exp_wj = 2.0 * mesh.band_vertices_r[j][0]
        got_wi = _dist2(f.points[0], f.points[3])
        got_wj = _dist2(f.points[1], f.points[2])
        if abs(got_wi - exp_wi) > 1e-6:
            errors.append(f"{fid}: start width {got_wi:.4f} != 3D {exp_wi:.4f}")
        if abs(got_wj - exp_wj) > 1e-6:
            errors.append(f"{fid}: end width {got_wj:.4f} != 3D {exp_wj:.4f}")

    for side, piece, band_v, opp_band_v, side_v, bridge_set in (
        ("R", bundle.cap_r, mesh.band_vertices_r, mesh.band_vertices_l, mesh.side_vertices_r, RIGHT_BRIDGE_INDICES),
        ("L", bundle.cap_l, mesh.band_vertices_l, mesh.band_vertices_r, mesh.side_vertices_l, LEFT_BRIDGE_INDICES),
    ):
        part = f"cap_{side.lower()}"
        prefix = "BRG" if side == "R" else "BLG"
        side_f = next(fp for fp in piece.faces if fp.fid == f"{part}_side")
        got_s = sorted(_dist2(side_f.points[k], side_f.points[(k + 1) % n]) for k in range(n))
        exp_s = sorted(_dist3(side_v[k], side_v[(k + 1) % n]) for k in range(n))
        for k, (got, exp) in enumerate(zip(got_s, exp_s, strict=True)):
            if abs(got - exp) > 1e-5:
                errors.append(f"{part}_side: edge[{k}] {got:.4f} != 3D {exp:.4f}")

        for i in range(n):
            j = (i + 1) % n
            fname = BAND_FACE_NAMES[i] if n == len(BAND_FACE_NAMES) else f"seg{i}"
            f = next(fp for fp in piece.faces if fp.fid == f"{part}_{fname}")
            pts = f.points
            if side == "R":
                d_s, d_out, d_li, d_lj = (
                    _dist2(pts[0], pts[1]),
                    _dist2(pts[2], pts[3]),
                    _dist2(pts[0], pts[3]),
                    _dist2(pts[1], pts[2]),
                )
            else:
                d_s, d_out, d_li, d_lj = (
                    _dist2(pts[1], pts[0]),
                    _dist2(pts[3], pts[2]),
                    _dist2(pts[1], pts[2]),
                    _dist2(pts[0], pts[3]),
                )
            for lbl, got, exp in (
                ("inner", d_s, _dist3(side_v[i], side_v[j])),
                ("outer", d_out, _dist3(band_v[i], band_v[j])),
                ("leg_i", d_li, _dist3(side_v[i], band_v[i])),
                ("leg_j", d_lj, _dist3(side_v[j], band_v[j])),
            ):
                if abs(got - exp) > 1e-5:
                    errors.append(f"{f.fid}: {lbl} edge {got:.4f} != 3D {exp:.4f}")

            if i in bridge_set:
                flap = next(t for t in piece.tabs if t.code == f"{prefix}{i}")
                fp = flap.points
                if side == "R":
                    f_wi, f_wj, f_opp = _dist2(fp[0], fp[3]), _dist2(fp[1], fp[2]), _dist2(fp[2], fp[3])
                else:
                    f_wi, f_wj, f_opp = _dist2(fp[1], fp[2]), _dist2(fp[0], fp[3]), _dist2(fp[2], fp[3])
                for lbl, got, exp in (
                    ("wi", f_wi, _dist3(band_v[i], opp_band_v[i])),
                    ("wj", f_wj, _dist3(band_v[j], opp_band_v[j])),
                    ("opp", f_opp, _dist3(opp_band_v[i], opp_band_v[j])),
                ):
                    if abs(got - exp) > 1e-5:
                        errors.append(f"{flap.code}: {lbl} edge {got:.4f} != 3D {exp:.4f}")

    for side, piece in (("R", bundle.ear_r), ("L", bundle.ear_l)):
        part = f"ear_{side.lower()}"
        b_back, s_back, s_front = mesh.ear_bases[side]
        apex = mesh.ear_apexes[side]
        checks = (
            (f"{part}_front", (_dist3(apex, b_back), _dist3(b_back, s_front), _dist3(s_front, apex))),
            (f"{part}_outer", (_dist3(apex, s_front), _dist3(s_front, s_back), _dist3(s_back, apex))),
            (f"{part}_back", (_dist3(apex, s_back), _dist3(s_back, b_back), _dist3(b_back, apex))),
            (f"{part}_base", (_dist3(s_back, s_front), _dist3(s_front, b_back), _dist3(b_back, s_back))),
        )
        for fid, exp_edges in checks:
            f = next(fp for fp in piece.faces if fp.fid == fid)
            got_edges = sorted(
                (_dist2(f.points[0], f.points[1]), _dist2(f.points[1], f.points[2]), _dist2(f.points[2], f.points[0]))
            )
            for k, (got, exp) in enumerate(zip(got_edges, sorted(exp_edges), strict=True)):
                if abs(got - exp) > 1e-5:
                    errors.append(f"{fid}: edge[{k}] {got:.4f} != 3D {exp:.4f}")


def _cross3(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot3(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _ear_face_is_not_mirrored(
    tri_2d: tuple[Point, Point, Point],
    tri_3d: tuple[Vec3, Vec3, Vec3],
    outward_n: Vec3,
) -> bool:
    """Verify 2D vertex order in SVG coords matches 3D CCW order when viewed from outside (+outward_n)."""
    e1 = (tri_3d[1][0] - tri_3d[0][0], tri_3d[1][1] - tri_3d[0][1], tri_3d[1][2] - tri_3d[0][2])
    e2 = (tri_3d[2][0] - tri_3d[0][0], tri_3d[2][1] - tri_3d[0][1], tri_3d[2][2] - tri_3d[0][2])
    is_3d_ccw = _dot3(_cross3(e1, e2), outward_n) > 0.0
    is_2d_ccw_math = _signed_area_svg(tri_2d) < 0.0
    return is_3d_ccw == is_2d_ccw_math


def _check_consistent_winding(bundle: PolyCatSheetBundle, errors: list[str]) -> None:
    for piece in (bundle.band, bundle.cap_r, bundle.cap_l):
        for f in piece.faces:
            area = _signed_area_svg(f.points)
            if area <= 1e-6:
                errors.append(f"{f.fid}: inverted or degenerate face winding (signed area={area:.4f})")

    ear_by_id = {f.fid: f for f in bundle.mesh.ear_faces}
    for side, piece in (("R", bundle.ear_r), ("L", bundle.ear_l)):
        part = f"ear_{side.lower()}"
        b_back, s_back, s_front = bundle.mesh.ear_bases[side]
        apex = bundle.mesh.ear_apexes[side]
        if side == "R":
            expected_3d = {
                f"{part}_back": (apex, s_back, b_back),
                f"{part}_outer": (apex, s_front, s_back),
                f"{part}_front": (apex, b_back, s_front),
                f"{part}_base": (s_back, s_front, b_back),
            }
        else:
            expected_3d = {
                f"{part}_front": (apex, s_front, b_back),
                f"{part}_outer": (apex, s_back, s_front),
                f"{part}_back": (apex, b_back, s_back),
                f"{part}_base": (s_front, b_back, s_back),
            }
        for f in piece.faces:
            tri2 = (f.points[0], f.points[1], f.points[2])
            if not _ear_face_is_not_mirrored(tri2, expected_3d[f.fid], ear_by_id[f.fid].normal):
                errors.append(f"{f.fid}: mirrored ear unfolding relative to 3D outward normal")


def _check_tab_counts(bundle: PolyCatSheetBundle, errors: list[str]) -> None:
    n = len(bundle.spec.body.profile_yz)
    for part, piece in (("cap_r", bundle.cap_r), ("cap_l", bundle.cap_l)):
        if len(piece.tabs) != 2 * n:
            errors.append(f"{part}: expected {2 * n} tabs (side wedges + bridges/rim tabs), got {len(piece.tabs)}")
        bridges = [t for t in piece.tabs if t.kind == "bridge_panel"]
        if len(bridges) != 2:
            errors.append(f"{part}: expected 2 diagonal bridge panels, got {len(bridges)}")
    if len(bundle.band.tabs) != 1:
        errors.append(f"band: expected 1 closure tab (BC), got {len(bundle.band.tabs)}")
    for part, piece in (("ear_r", bundle.ear_r), ("ear_l", bundle.ear_l)):
        if len(piece.tabs) != 3:
            errors.append(f"{part}: expected 3 closure tabs for closed tetrahedron, got {len(piece.tabs)}")


def _check_access_hole_clear(bundle: PolyCatSheetBundle, errors: list[str]) -> None:
    if bundle.access_hole_rect is None:
        return
    hx0, hy0, hx1, hy1 = bundle.access_hole_rect
    bottom_face = next(f for f in bundle.band.faces if f.fid == "band_bottom")
    bx0, by0 = bottom_face.points[0]
    bx1, by1 = bottom_face.points[2]
    if not (bx0 + 1.0 <= hx0 and hx1 <= bx1 - 1.0 and by0 + 1.0 <= hy0 and hy1 <= by1 - 1.0):
        errors.append("access hole violates bottom panel margin")
    margin_back = hx0 - bx0
    if margin_back < bundle.spec.tail.base_tab_depth_mm - 1e-6:
        errors.append("access hole overlaps tail glue tab region on band_bottom")


def _min_polys_clearance_mm(polys_a: list[tuple[Point, ...]], polys_b: list[tuple[Point, ...]]) -> float:
    """Return -1.0 if any polygons overlap in area, otherwise the minimum cut-edge separation in mm."""
    for pa in polys_a:
        for pb in polys_b:
            if polys_have_area_overlap(pa, pb):
                return -1.0
    best = float("inf")
    for pa in polys_a:
        for pb in polys_b:
            nb = len(pb)
            for p in pa:
                for k in range(nb):
                    d = _dist_pt_to_segment(p, pb[k], pb[(k + 1) % nb])
                    best = min(best, d)
            na = len(pa)
            for p in pb:
                for k in range(na):
                    d = _dist_pt_to_segment(p, pa[k], pa[(k + 1) % na])
                    best = min(best, d)
    return best


def _rect_poly(box: BBox) -> tuple[Point, ...]:
    x0, y0, x1, y1 = box
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def _expand_bbox(box: BBox, margin: float) -> BBox:
    return (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)


def validate_layout(bundle: PolyCatSheetBundle) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []

    errors.extend(check_mesh_integrity(bundle.mesh))
    _check_edge_lengths_match_3d(bundle, errors)
    _check_consistent_winding(bundle, errors)
    _check_tab_counts(bundle, errors)
    _check_access_hole_clear(bundle, errors)
    _check_drawn_front_paws_margin(bundle, errors)

    for piece in bundle.all_pieces:
        overlap_len = total_cut_fold_overlap_mm(piece)
        if overlap_len > 1e-4:
            errors.append(f"{piece.name}: cut line overlaps fold crease by {overlap_len:.2f} mm")
        _check_piece_internal_disjoint(piece, errors)
        _check_folded_tabs_contained(piece, errors)
        check_bbox_in_page(piece.name, piece.bbox, bundle.spec.page, errors)

    for rname, rbox in bundle.reserved:
        check_bbox_in_page(rname, rbox, bundle.spec.page, errors)

    # Allow diagonal interlocking of pieces as long as actual polygons keep >= 2.0mm clearance.
    piece_polys = {p.name: [f.points for f in p.faces] + [t.points for t in p.tabs] for p in bundle.all_pieces}
    pieces = bundle.all_pieces
    for i in range(len(pieces)):
        for j in range(i + 1, len(pieces)):
            na, nb = pieces[i].name, pieces[j].name
            if not rects_overlap(_expand_bbox(pieces[i].bbox, 2.0), pieces[j].bbox):
                continue
            gap = _min_polys_clearance_mm(piece_polys[na], piece_polys[nb])
            if gap < 2.0:
                errors.append(f"Layout overlap/too close between '{na}' and '{nb}' (clearance {gap:.2f} mm < 2.0 mm)")

    for p in pieces:
        for rname, rbox in bundle.reserved:
            if not rects_overlap(_expand_bbox(p.bbox, 1.0), rbox):
                continue
            gap = _min_polys_clearance_mm(piece_polys[p.name], [_rect_poly(rbox)])
            if gap < 1.0:
                errors.append(f"Layout overlap/too close between '{p.name}' and '{rname}' (clearance {gap:.2f} mm)")

    for i in range(len(bundle.reserved)):
        for j in range(i + 1, len(bundle.reserved)):
            na, ba = bundle.reserved[i]
            nb, bb = bundle.reserved[j]
            if rects_overlap(ba, bb):
                errors.append(f"Layout overlap between '{na}' and '{nb}' ({ba} vs {bb})")

    return ValidationReport(errors=errors, warnings=warnings)
