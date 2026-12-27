"""Exact 3D mesh construction and geometric integrity checks for the 26-face cat.

Coordinate system (right-handed, mm):
  +x: cat's right side   (-x: cat's left side)
  +y: cat's nose / front (-y: cat's rear / tail)
  +z: up                 (-z: belly / floor)

For tapered belts (taper_x_per_z != 0), band vertices lie on tilted mirror planes
x = +-half_width_at_z(z), and side cap octagons are produced by 3D homothety from
outer centers (+-x_h, cy, cz) so all 26 faces stay planar to machine precision.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .spec import PolyCatSpec, Vec2, validate_spec

Vec3 = tuple[float, float, float]

BAND_FACE_NAMES: tuple[str, ...] = (
    "top",
    "back_slope",
    "back",
    "back_bottom",
    "bottom",
    "front_bottom",
    "front",
    "front_slope",
)


@dataclass(frozen=True)
class Face3D:
    fid: str
    part: str  # "band", "cap_r", "cap_l", "ear_r", "ear_l", "tail"
    vertices: tuple[Vec3, ...]
    color_role: str
    normal: Vec3
    planarity_err_mm: float


@dataclass(frozen=True)
class CatMesh:
    body_faces: tuple[Face3D, ...]
    ear_faces: tuple[Face3D, ...]
    tail_faces: tuple[Face3D, ...]
    ear_bases: dict[str, tuple[Vec3, Vec3, Vec3]]  # "R" / "L" -> (b_back, s_back, s_front)
    ear_apexes: dict[str, Vec3]
    band_vertices_r: tuple[Vec3, ...]
    band_vertices_l: tuple[Vec3, ...]
    side_vertices_r: tuple[Vec3, ...]
    side_vertices_l: tuple[Vec3, ...]
    floor_z_mm: float
    front_bottom_y_mm: float
    back_bottom_y_mm: float
    floor_half_width_mm: float

    @property
    def all_faces(self) -> tuple[Face3D, ...]:
        return self.body_faces + self.ear_faces + self.tail_faces


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(a: Vec3) -> float:
    return math.sqrt(_dot(a, a))


def _normalize(a: Vec3) -> Vec3:
    n = _norm(a)
    if n < 1e-12:
        raise ValueError(f"Zero-length vector encountered: {a}")
    return (a[0] / n, a[1] / n, a[2] / n)


def _centroid(pts: tuple[Vec3, ...]) -> Vec3:
    m = float(len(pts))
    return (
        sum(p[0] for p in pts) / m,
        sum(p[1] for p in pts) / m,
        sum(p[2] for p in pts) / m,
    )


def _face_normal_and_err(pts: tuple[Vec3, ...]) -> tuple[Vec3, float]:
    """Compute Newell unit normal and max vertex distance from centroid plane."""
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        p = pts[i]
        q = pts[(i + 1) % n]
        nx += (p[1] - q[1]) * (p[2] + q[2])
        ny += (p[2] - q[2]) * (p[0] + q[0])
        nz += (p[0] - q[0]) * (p[1] + q[1])
    unit = _normalize((nx, ny, nz))
    origin = _centroid(pts)
    err = max(abs(_dot(_sub(p, origin), unit)) for p in pts)
    return unit, err


def _make_outward_face(fid: str, part: str, pts: tuple[Vec3, ...], ref_inside: Vec3, color_role: str) -> Face3D:
    normal, err = _face_normal_and_err(pts)
    center = _centroid(pts)
    if _dot(normal, _sub(center, ref_inside)) < 0.0:
        pts = tuple(reversed(pts))
        normal, err = _face_normal_and_err(pts)
    return Face3D(fid=fid, part=part, vertices=pts, color_role=color_role, normal=normal, planarity_err_mm=err)


def cap_side_basis(face: Face3D, is_right: bool) -> tuple[Vec3, Vec3, Vec3]:
    """Return orthonormal (origin, e_right, e_down) in SVG-like orientation on cap_r_side / cap_l_side.

    e_right aligns with +y on right cap and -y on left cap (so both caps face outward).
    e_down aligns with -z projected onto the tilted side plane.
    """
    origin = _centroid(face.vertices)
    nx, ny, nz = face.normal
    target_y = 1.0 if is_right else -1.0
    # Project (0, target_y, 0) onto the face plane.
    dot_yn = target_y * ny
    ey_raw = (-dot_yn * nx, target_y - dot_yn * ny, -dot_yn * nz)
    e_right = _normalize(ey_raw)
    # e_down points downward (-z side): cross(normal, e_right) yields plane tangent matching outward view.
    e_down = _cross(face.normal, e_right)
    if e_down[2] > 0.0:
        e_down = (-e_down[0], -e_down[1], -e_down[2])
    return origin, e_right, _normalize(e_down)


def cap_front_mm_basis(face: Face3D) -> tuple[Vec3, Vec3, Vec3, float, float, float]:
    """Return orthonormal (origin, e_out, e_up, inner_len, bottom_len, inner_slope) on cap_r/l_front.

    origin      = inner-bottom vertex on the band_front/front_bottom corner
    e_out       = unit vector along the bottom seam toward the outer side cap
    e_up        = unit vector in the face plane perpendicular to e_out pointing upward
    inner_slope = d_out / d_up along the skewed inner fold edge (0 if perpendicular)
    """
    verts = face.vertices
    cx = _centroid(verts)[0]
    inner_pts = sorted((p for p in verts if abs(p[0]) < abs(cx)), key=lambda p: p[2])
    outer_pts = sorted((p for p in verts if abs(p[0]) >= abs(cx)), key=lambda p: p[2])
    orig = inner_pts[0]
    ob = _sub(outer_pts[0], orig)
    bottom_len = _norm(ob)
    e_out = (ob[0] / bottom_len, ob[1] / bottom_len, ob[2] / bottom_len)
    ui = _sub(inner_pts[1], orig)
    inner_len = _norm(ui)
    proj = _dot(ui, e_out)
    up_raw = (ui[0] - proj * e_out[0], ui[1] - proj * e_out[1], ui[2] - proj * e_out[2])
    up_h = _norm(up_raw)
    e_up = (up_raw[0] / up_h, up_raw[1] / up_h, up_raw[2] / up_h)
    inner_slope = proj / up_h
    return orig, e_out, e_up, inner_len, bottom_len, inner_slope


# Reference front-panel metrics from the original 1.0x body so nose, mouth, and paws scale with body size.
BASE_FRONT_BOTTOM_LEN_MM = 20.45
BASE_FRONT_HEIGHT_MM = 21.59


def front_paw_strokes_mm(
    inner_len: float,
    bottom_len: float,
    inner_slope: float,
) -> tuple[list[Vec2], list[Vec2], list[Vec2]]:
    """Return a round tucked front paw scaled to cap_r/l_front and cleared >= 1.5mm from all edges."""
    _ = (inner_len, inner_slope)
    s = bottom_len / BASE_FRONT_BOTTOM_LEN_MM
    cx, cy = 6.4 * s, 4.4 * s
    r = 2.1 * s
    ang = math.radians(212.0)
    ux, uy = math.cos(ang), math.sin(ang)
    nx, ny = -uy, ux

    def pt(lx: float, ly: float) -> Vec2:
        return (cx + lx * ux + ly * nx, cy + lx * uy + ly * ny)

    outline: list[Vec2] = [pt(-4.6 * s, r)]
    steps = 16
    for k in range(steps + 1):
        t = math.radians(90.0 - 180.0 * (k / steps))
        outline.append(pt(r * math.cos(t), r * math.sin(t)))
    outline.append(pt(-3.0 * s, -r))
    toe1 = [pt(r - 0.05 * s, 0.7 * s), pt(r - 1.35 * s, 0.7 * s)]
    toe2 = [pt(r - 0.05 * s, -0.7 * s), pt(r - 1.35 * s, -0.7 * s)]
    return outline, toe1, toe2


def _build_ear(
    side: str,
    b_back: Vec3,
    s_back: Vec3,
    s_front: Vec3,
    spec: PolyCatSpec,
) -> tuple[list[Face3D], Vec3]:
    ear = spec.ear
    sign = 1.0 if side == "R" else -1.0
    w0, w1, w2 = ear.base_weights
    base_pt = (
        w0 * b_back[0] + w1 * s_back[0] + w2 * s_front[0],
        w0 * b_back[1] + w1 * s_back[1] + w2 * s_front[1],
        w0 * b_back[2] + w1 * s_back[2] + w2 * s_front[2],
    )
    apex = (
        base_pt[0] + sign * ear.apex_offset_out_mm,
        base_pt[1] + ear.apex_offset_fwd_mm,
        base_pt[2] + ear.height_mm,
    )
    tet_center = _centroid((b_back, s_back, s_front, apex))
    part = "ear_r" if side == "R" else "ear_l"
    faces = [
        _make_outward_face(f"{part}_front", part, (s_front, b_back, apex), tet_center, f"{part}_front"),
        _make_outward_face(f"{part}_outer", part, (s_back, s_front, apex), tet_center, f"{part}_outer"),
        _make_outward_face(f"{part}_back", part, (b_back, s_back, apex), tet_center, f"{part}_back"),
        _make_outward_face(f"{part}_base", part, (b_back, s_front, s_back), tet_center, f"{part}_base"),
    ]
    return faces, apex


def tail_width_at(u: float, spec: PolyCatSpec) -> float:
    """Width of the flat tail paddle strip at normalized arc position u in [0, 1]."""
    tail = spec.tail
    length = tail.length_mm
    tip_len = min(tail.tip_round_mm, length * 0.45)
    t_body_end = (length - tip_len) / length
    if u <= t_body_end:
        s = u / max(t_body_end, 1e-6)
        return tail.base_width_mm + (tail.tip_width_mm - tail.base_width_mm) * (s**1.6)
    s = (u - t_body_end) / max(1.0 - t_body_end, 1e-6)
    return tail.tip_width_mm * math.sqrt(max(0.0, 1.0 - s * s))


def _build_tail(floor_z: float, back_bottom_y: float, spec: PolyCatSpec) -> list[Face3D]:
    """Build a constant-length strip sweeping backward past the rear wall before curling upward."""
    tail = spec.tail
    n = tail.curl_segments
    ds = tail.length_mm / n

    pts_center: list[Vec3] = []
    y = back_bottom_y
    z = floor_z + 0.15
    pts_center.append((0.0, y, z))
    for i in range(n):
        u = (i + 0.5) / n
        if u < 0.45:
            ang = math.radians(4.0 + 18.0 * (u / 0.45))
        elif u < 0.78:
            ang = math.radians(22.0 + 58.0 * ((u - 0.45) / 0.33))
        else:
            ang = math.radians(80.0 + 26.0 * ((u - 0.78) / 0.22))
        y -= ds * math.cos(ang)
        z += ds * math.sin(ang)
        pts_center.append((0.0, y, z))

    faces: list[Face3D] = []
    for i in range(n):
        u0 = i / n
        u1 = (i + 1) / n
        hw0 = max(tail_width_at(u0, spec) / 2.0, 0.25)
        hw1 = max(tail_width_at(u1, spec) / 2.0, 0.05)
        c0 = pts_center[i]
        c1 = pts_center[i + 1]
        quad = (
            (-hw0, c0[1], c0[2]),
            (hw0, c0[1], c0[2]),
            (hw1, c1[1], c1[2]),
            (-hw1, c1[1], c1[2]),
        )
        normal, err = _face_normal_and_err(quad)
        faces.append(
            Face3D(
                fid=f"tail_{i}",
                part="tail",
                vertices=quad,
                color_role="tail_tip" if u1 > 0.7 else "tail",
                normal=normal,
                planarity_err_mm=err,
            )
        )
    return faces


def build_cat_mesh(spec: PolyCatSpec) -> CatMesh:
    validate_spec(spec)
    body = spec.body
    profile = body.profile_yz
    n = len(profile)

    k = body.cap_scale
    cy, cz = body.scale_center_yz
    w_at_c = body.half_width_at_z(cz)
    x_h = w_at_c + body.cap_depth_mm / (1.0 - k)

    band_r_list: list[Vec3] = []
    band_l_list: list[Vec3] = []
    side_r_list: list[Vec3] = []
    side_l_list: list[Vec3] = []
    for py, pz in profile:
        wb = body.half_width_at_z(pz)
        br: Vec3 = (wb, py, pz)
        bl: Vec3 = (-wb, py, pz)
        sr: Vec3 = (x_h + k * (wb - x_h), cy + k * (py - cy), cz + k * (pz - cz))
        sl: Vec3 = (-sr[0], sr[1], sr[2])
        band_r_list.append(br)
        band_l_list.append(bl)
        side_r_list.append(sr)
        side_l_list.append(sl)

    band_r = tuple(band_r_list)
    band_l = tuple(band_l_list)
    side_r = tuple(side_r_list)
    side_l = tuple(side_l_list)

    body_center = (0.0, cy, cz)
    body_faces: list[Face3D] = []

    for i in range(n):
        j = (i + 1) % n
        fname = BAND_FACE_NAMES[i] if n == len(BAND_FACE_NAMES) else f"seg{i}"
        body_faces.append(
            _make_outward_face(
                f"band_{fname}",
                "band",
                (band_l[j], band_r[j], band_r[i], band_l[i]),
                body_center,
                f"band_{fname}",
            )
        )

    for i in range(n):
        j = (i + 1) % n
        fname = BAND_FACE_NAMES[i] if n == len(BAND_FACE_NAMES) else f"seg{i}"
        body_faces.append(
            _make_outward_face(
                f"cap_r_{fname}",
                "cap_r",
                (band_r[j], side_r[j], side_r[i], band_r[i]),
                body_center,
                f"cap_r_{fname}",
            )
        )
        body_faces.append(
            _make_outward_face(
                f"cap_l_{fname}",
                "cap_l",
                (band_l[i], side_l[i], side_l[j], band_l[j]),
                body_center,
                f"cap_l_{fname}",
            )
        )

    body_faces.append(_make_outward_face("cap_r_side", "cap_r", side_r, body_center, "cap_r_side"))
    body_faces.append(_make_outward_face("cap_l_side", "cap_l", tuple(reversed(side_l)), body_center, "cap_l_side"))

    mi = spec.ear.mount_face_index
    mj = (mi + 1) % n
    ear_base_r = (band_r[mj], side_r[mj], side_r[mi])
    ear_base_l = (band_l[mj], side_l[mj], side_l[mi])
    ear_faces_r, apex_r = _build_ear("R", *ear_base_r, spec)
    ear_faces_l, apex_l = _build_ear("L", *ear_base_l, spec)

    floor_z = min(p[1] for p in profile)
    bottom_pts = [p for p in profile if abs(p[1] - floor_z) < 1e-6]
    front_bottom_y = max(p[0] for p in bottom_pts)
    back_bottom_y = min(p[0] for p in bottom_pts)
    floor_hw = body.floor_half_width_mm

    tail_faces = _build_tail(floor_z, back_bottom_y, spec)

    return CatMesh(
        body_faces=tuple(body_faces),
        ear_faces=tuple(ear_faces_r + ear_faces_l),
        tail_faces=tuple(tail_faces),
        ear_bases={"R": ear_base_r, "L": ear_base_l},
        ear_apexes={"R": apex_r, "L": apex_l},
        band_vertices_r=band_r,
        band_vertices_l=band_l,
        side_vertices_r=side_r,
        side_vertices_l=side_l,
        floor_z_mm=floor_z,
        front_bottom_y_mm=front_bottom_y,
        back_bottom_y_mm=back_bottom_y,
        floor_half_width_mm=floor_hw,
    )


def _quant_pt(p: Vec3) -> tuple[int, int, int]:
    return (round(p[0] * 10000), round(p[1] * 10000), round(p[2] * 10000))


def _dist_pt_to_segment(p: Vec3, a: Vec3, b: Vec3) -> float:
    ab = _sub(b, a)
    ap = _sub(p, a)
    ab2 = _dot(ab, ab)
    if ab2 < 1e-12:
        return _norm(ap)
    t = max(0.0, min(1.0, _dot(ap, ab) / ab2))
    proj = (a[0] + t * ab[0], a[1] + t * ab[1], a[2] + t * ab[2])
    return _norm(_sub(p, proj))


def check_mesh_integrity(mesh: CatMesh) -> list[str]:
    """Verify planarity, closed 2-manifold edge pairing, convexity, and attachment contact across all parts."""
    errors: list[str] = []
    edge_counts: dict[tuple[tuple[int, int, int], tuple[int, int, int]], int] = {}

    all_body_verts = [v for f in mesh.body_faces for v in f.vertices]
    for f in mesh.body_faces:
        if f.planarity_err_mm > 1e-9:
            errors.append(f"{f.fid}: non-planar face (err={f.planarity_err_mm:.3e} mm)")
        origin = f.vertices[0]
        for v in all_body_verts:
            dist = _dot(f.normal, _sub(v, origin))
            if dist > 1e-6:
                errors.append(f"{f.fid}: body mesh is not convex (vertex protrudes {dist:.4f} mm)")
                break
        n = len(f.vertices)
        for i in range(n):
            a = _quant_pt(f.vertices[i])
            b = _quant_pt(f.vertices[(i + 1) % n])
            key = (a, b) if a <= b else (b, a)
            edge_counts[key] = edge_counts.get(key, 0) + 1

    bad_edges = [k for k, cnt in edge_counts.items() if cnt != 2]
    if bad_edges:
        errors.append(f"Body mesh is not a closed 2-manifold ({len(bad_edges)} unpaired/over-shared edge(s)).")

    # Closed 4-face tetrahedron ears must be closed 2-manifolds with planar triangles.
    for side in ("R", "L"):
        part = f"ear_{side.lower()}"
        faces = [f for f in mesh.ear_faces if f.part == part]
        if len(faces) != 4:
            errors.append(f"{part}: expected 4 faces for closed tetrahedron, got {len(faces)}")
            continue
        ear_edges: dict[tuple[tuple[int, int, int], tuple[int, int, int]], int] = {}
        for f in faces:
            if f.planarity_err_mm > 1e-9:
                errors.append(f"{f.fid}: non-planar ear face")
            for i in range(len(f.vertices)):
                a = _quant_pt(f.vertices[i])
                b = _quant_pt(f.vertices[(i + 1) % len(f.vertices)])
                key = (a, b) if a <= b else (b, a)
                ear_edges[key] = ear_edges.get(key, 0) + 1
        bad_ear = [k for k, cnt in ear_edges.items() if cnt != 2]
        if bad_ear:
            errors.append(f"{part}: ear tetrahedron is not a closed 2-manifold ({len(bad_ear)} bad edge(s)).")

    # Tail segments must be strictly planar and attached inside the floor rear edge width.
    for f in mesh.tail_faces:
        if f.planarity_err_mm > 1e-9:
            errors.append(f"{f.fid}: non-planar tail face (err={f.planarity_err_mm:.3e} mm)")
    if mesh.tail_faces:
        back_l = (-mesh.floor_half_width_mm, mesh.back_bottom_y_mm, mesh.floor_z_mm)
        back_r = (mesh.floor_half_width_mm, mesh.back_bottom_y_mm, mesh.floor_z_mm)
        tail_gap = min(_dist_pt_to_segment(v, back_l, back_r) for v in mesh.tail_faces[0].vertices)
        if tail_gap > 0.5:
            errors.append(f"tail: root detached from band back-bottom edge by {tail_gap:.3f} mm")
        max_tx = max(abs(v[0]) for v in mesh.tail_faces[0].vertices[:2])
        if max_tx > mesh.floor_half_width_mm + 1e-6:
            errors.append(
                f"tail: root half-width {max_tx:.2f} exceeds floor half-width {mesh.floor_half_width_mm:.2f}"
            )

    return errors
