"""Zero-CDN standalone interactive 3D HTML preview generated directly from CatMesh and CatPresetData."""

from __future__ import annotations

import json
import math
from html import escape
from typing import TypedDict

from .designs.base import CatPresetData
from .geometry import (
    BASE_FRONT_HEIGHT_MM,
    CatMesh,
    Face3D,
    Vec3,
    cap_front_mm_basis,
    cap_side_basis,
    front_paw_strokes_mm,
)
from .spec import PolyCatSpec

DEFAULT_ROLE_COLORS: dict[str, str] = {
    "default": "#fff8ee",
    "cap_r_side": "#fff8ee",
    "cap_l_side": "#fff8ee",
    "ear_r_front": "#f4c39e",
    "ear_r_outer": "#e9ae82",
    "ear_r_back": "#e0a070",
    "ear_r_base": "#fff8ee",
    "ear_l_front": "#f4c39e",
    "ear_l_outer": "#e9ae82",
    "ear_l_back": "#e0a070",
    "ear_l_base": "#fff8ee",
    "tail": "#f4c39e",
    "tail_tip": "#e9ae82",
}


class _FacePayload(TypedDict):
    id: str
    part: str
    v: list[list[float]]
    n: list[float]
    c: str


class _DecalPayload(TypedDict):
    kind: str
    part: str
    c: str
    v: list[list[float]]
    w: float


def _band_point_3d(
    face: Face3D,
    u: float,
    v: float,
    dx_mm: float = 0.0,
    dv_mm: float = 0.0,
    offset_n: float = 0.09,
) -> list[float]:
    """Project (u, v) plus local mm offset (dx_mm, dv_mm) onto a tapered/tilted band trapezoid."""
    # face.vertices order: (l_j, r_j, r_i, l_i) where O[i]->O[j] is +v.
    fp = face.vertices
    top_mid = (
        0.5 * (fp[0][0] + fp[1][0]),
        0.5 * (fp[0][1] + fp[1][1]),
        0.5 * (fp[0][2] + fp[1][2]),
    )
    bot_mid = (
        0.5 * (fp[2][0] + fp[3][0]),
        0.5 * (fp[2][1] + fp[3][1]),
        0.5 * (fp[2][2] + fp[3][2]),
    )
    hw_top = abs(fp[1][0] - fp[0][0]) * 0.5
    hw_bot = abs(fp[2][0] - fp[3][0]) * 0.5
    hw_here = hw_bot + (v + 1.0) * 0.5 * (hw_top - hw_bot)

    vy = top_mid[1] - bot_mid[1]
    vz = top_mid[2] - bot_mid[2]
    h_len = math.hypot(vy, vz)
    if h_len < 1e-6:
        return [0.0, 0.0, 0.0]
    vy_u, vz_u = vy / h_len, vz / h_len
    cy = 0.5 * (top_mid[1] + bot_mid[1])
    cz = 0.5 * (top_mid[2] + bot_mid[2])
    nx, ny, nz = face.normal

    px = u * hw_here + dx_mm
    dv = v * (h_len * 0.5) + dv_mm
    py = cy + dv * vy_u
    pz = cz + dv * vz_u
    return [round(px + offset_n * nx, 3), round(py + offset_n * ny, 3), round(pz + offset_n * nz, 3)]


def _ellipse_on_band_face(
    face: Face3D,
    u: float,
    v: float,
    rx: float,
    ry: float,
    segs: int = 20,
) -> list[list[float]]:
    return [
        _band_point_3d(
            face,
            u,
            v,
            rx * math.cos(2.0 * math.pi * s / segs),
            ry * math.sin(2.0 * math.pi * s / segs),
            offset_n=0.09,
        )
        for s in range(segs)
    ]


def _ellipse_on_side_face(
    face: Face3D,
    is_right: bool,
    cy_off: float,
    cz_off: float,
    ry: float,
    rz: float,
    segs: int = 22,
) -> list[list[float]]:
    """Project an ellipse directly onto the tilted planar side cap via its shared orthonormal basis."""
    orig, e_right, e_down = cap_side_basis(face, is_right)
    sign_y = 1.0 if is_right else -1.0
    nx, ny, nz = face.normal
    pts: list[list[float]] = []
    for s in range(segs):
        ang = 2.0 * math.pi * s / segs
        d_right = sign_y * (cy_off + ry * math.cos(ang))
        d_down = -(cz_off + rz * math.sin(ang))
        px = orig[0] + d_right * e_right[0] + d_down * e_down[0] + 0.09 * nx
        py = orig[1] + d_right * e_right[1] + d_down * e_down[1] + 0.09 * ny
        pz = orig[2] + d_right * e_right[2] + d_down * e_down[2] + 0.09 * nz
        pts.append([round(px, 3), round(py, 3), round(pz, 3)])
    return pts


def _ear_inner_triangle(face: Face3D, scale: float = 0.56) -> list[list[float]]:
    cx = sum(p[0] for p in face.vertices) / 3.0
    cy = sum(p[1] for p in face.vertices) / 3.0
    cz = sum(p[2] for p in face.vertices) / 3.0
    nx, ny, nz = face.normal
    return [
        [
            round(cx + (p[0] - cx) * scale + 0.06 * nx, 3),
            round(cy + (p[1] - cy) * scale + 0.06 * ny, 3),
            round(cz + (p[2] - cz) * scale + 0.06 * nz, 3),
        ]
        for p in face.vertices
    ]


def _sampled_w_mouth_3d(
    face: Face3D,
    v_center: float,
    half_span: float = 2.2,
    depth: float = 1.15,
) -> list[list[float]]:
    """Sample a smooth rounded w-shape cat mouth in the tilted band_front tangent plane."""
    pts: list[list[float]] = []
    for lobe in (-1.0, 1.0):
        x0, dv0 = (0.0, 0.45) if lobe > 0 else (-half_span, 0.25)
        x1, dv1 = (lobe * half_span * 0.52, -depth)
        x2, dv2 = (half_span, 0.25) if lobe > 0 else (0.0, 0.45)
        steps = 10
        for s in range(1 if lobe > 0 else 0, steps + 1):
            t = s / steps
            mt = 1.0 - t
            dx = mt * mt * x0 + 2.0 * mt * t * x1 + t * t * x2
            dv = mt * mt * dv0 + 2.0 * mt * t * dv1 + t * t * dv2
            pts.append(_band_point_3d(face, 0.0, v_center, dx, dv, offset_n=0.11))
    return pts


def _front_paw_decals(face: Face3D, color: str) -> list[_DecalPayload]:
    orig, e_out, e_up, inner_len, bottom_len, inner_slope = cap_front_mm_basis(face)
    outline, toe1, toe2 = front_paw_strokes_mm(inner_len, bottom_len, inner_slope)
    nx, ny, nz = face.normal

    def lift(pts_2d: list[tuple[float, float]], off: float) -> list[list[float]]:
        out: list[list[float]] = []
        for d_out, d_up in pts_2d:
            px = orig[0] + d_out * e_out[0] + d_up * e_up[0] + off * nx
            py = orig[1] + d_out * e_out[1] + d_up * e_up[1] + off * ny
            pz = orig[2] + d_out * e_out[2] + d_up * e_up[2] + off * nz
            out.append([round(px, 3), round(py, 3), round(pz, 3)])
        return out

    return [
        {"kind": "line", "part": face.fid, "c": color, "w": 1.65, "v": lift(outline, 0.12)},
        {"kind": "line", "part": face.fid, "c": color, "w": 1.35, "v": lift(toe1, 0.13)},
        {"kind": "line", "part": face.fid, "c": color, "w": 1.35, "v": lift(toe2, 0.13)},
    ]


def _build_decals(mesh: CatMesh, preset: CatPresetData | None) -> list[_DecalPayload]:
    if preset is None:
        return []
    decals: list[_DecalPayload] = []
    by_id = {f.fid: f for f in mesh.all_faces}

    if preset.face is not None and "band_front" in by_id:
        fc = preset.face
        ff = by_id["band_front"]
        for s in (1.0, -1.0):
            decals.append(
                {
                    "kind": "poly",
                    "part": "band_front",
                    "c": fc.eye_color,
                    "w": 1.0,
                    "v": _ellipse_on_band_face(ff, s * fc.eye_u, fc.eye_v, fc.eye_rx_mm, fc.eye_ry_mm),
                }
            )
            decals.append(
                {
                    "kind": "poly",
                    "part": "band_front",
                    "c": "#ffffff",
                    "w": 1.0,
                    "v": _ellipse_on_band_face(
                        ff, s * fc.eye_u + 0.03, fc.eye_v + 0.07, fc.eye_rx_mm * 0.30, fc.eye_ry_mm * 0.27, 10
                    ),
                }
            )
            decals.append(
                {
                    "kind": "poly",
                    "part": "band_front",
                    "c": fc.blush_color,
                    "w": 1.0,
                    "v": _ellipse_on_band_face(
                        ff, s * (fc.eye_u + 0.12), fc.eye_v - 0.34, fc.eye_rx_mm * 1.15, fc.eye_ry_mm * 0.55
                    ),
                }
            )
        fp = ff.vertices
        tm = (0.5 * (fp[0][0] + fp[1][0]), 0.5 * (fp[0][1] + fp[1][1]), 0.5 * (fp[0][2] + fp[1][2]))
        bm = (0.5 * (fp[2][0] + fp[3][0]), 0.5 * (fp[2][1] + fp[3][1]), 0.5 * (fp[2][2] + fp[3][2]))
        face_s = math.hypot(tm[1] - bm[1], tm[2] - bm[2]) / BASE_FRONT_HEIGHT_MM
        decals.append(
            {
                "kind": "poly",
                "part": "band_front",
                "c": fc.nose_color,
                "w": 1.0,
                "v": _ellipse_on_band_face(ff, 0.0, fc.eye_v - 0.14, 0.90 * face_s, 0.60 * face_s, 12),
            }
        )
        decals.append(
            {
                "kind": "line",
                "part": "band_front",
                "c": fc.eye_color,
                "w": 1.6,
                "v": _sampled_w_mouth_3d(ff, fc.eye_v - 0.32, half_span=2.2 * face_s, depth=1.15 * face_s),
            }
        )
        if fc.draw_front_paws:
            for fid in ("cap_r_front", "cap_l_front"):
                if fid in by_id:
                    decals.extend(_front_paw_decals(by_id[fid], fc.eye_color))

    for spot in preset.spots:
        if spot.face not in by_id:
            raise ValueError(f"Spot target face '{spot.face}' not found in CatMesh.")
        if spot.face in ("cap_r_side", "cap_l_side"):
            is_right = spot.face == "cap_r_side"
            decals.append(
                {
                    "kind": "poly",
                    "part": spot.face,
                    "c": spot.color,
                    "w": 1.0,
                    "v": _ellipse_on_side_face(by_id[spot.face], is_right, spot.y, spot.z, spot.rx_mm, spot.ry_mm),
                }
            )
        elif spot.face.startswith("band_"):
            decals.append(
                {
                    "kind": "poly",
                    "part": spot.face,
                    "c": spot.color,
                    "w": 1.0,
                    "v": _ellipse_on_band_face(by_id[spot.face], spot.u, spot.v, spot.rx_mm, spot.ry_mm),
                }
            )

    inner_ear_col = preset.colors.get("ear_inner")
    if inner_ear_col is not None:
        for fid in ("ear_r_front", "ear_l_front"):
            if fid in by_id:
                decals.append(
                    {
                        "kind": "poly",
                        "part": fid,
                        "c": inner_ear_col,
                        "w": 1.0,
                        "v": _ear_inner_triangle(by_id[fid]),
                    }
                )

    return decals


def _face_payload(f: Face3D, colors: dict[str, str]) -> _FacePayload:
    base_col = colors.get("default", "#fff8ee")
    color = colors.get(f.color_role, base_col)
    return {
        "id": f.fid,
        "part": f.part,
        "v": [[round(p[0], 4), round(p[1], 4), round(p[2], 4)] for p in f.vertices],
        "n": [round(f.normal[0], 5), round(f.normal[1], 5), round(f.normal[2], 5)],
        "c": color,
    }


def _round_vec(p: Vec3) -> list[float]:
    return [round(p[0], 4), round(p[1], 4), round(p[2], 4)]


def build_preview_html(
    spec: PolyCatSpec,
    mesh: CatMesh,
    *,
    title: str | None = None,
    preset: CatPresetData | None = None,
    colors: dict[str, str] | None = None,
    init_yaw_deg: float = -32.0,
    init_pitch_deg: float = 15.0,
    init_zoom: float = 6.2,
    auto_hide_ui: bool = False,
) -> str:
    palette = dict(DEFAULT_ROLE_COLORS)
    if preset is not None:
        palette.update(preset.colors)
    if colors is not None:
        palette.update(colors)
    faces = [_face_payload(f, palette) for f in mesh.all_faces]
    decals = _build_decals(mesh, preset)
    ear_bases = {k: [_round_vec(p) for p in pts] for k, pts in mesh.ear_bases.items()}
    payload: dict[str, object] = {
        "faces": faces,
        "decals": decals,
        "earBases": ear_bases,
        "floorZ": round(mesh.floor_z_mm, 4),
        "dims": {
            "width": round(spec.body.total_width_mm, 1),
            "depth": round(spec.body.depth_mm, 1),
            "height": round(spec.body.height_mm, 1),
        },
        "init": {"yaw": init_yaw_deg, "pitch": init_pitch_deg, "zoom": init_zoom},
    }
    page_title = escape(title or f"{spec.name} 3D Preview")
    data_json = json.dumps(payload, ensure_ascii=False)
    ui_style = "display:none;" if auto_hide_ui else ""

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{page_title}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{ width: 100%; height: 100%; overflow: hidden; background: #f6f7f9; color: #1f2328; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .wrap {{ display: flex; flex-direction: column; width: 100%; height: 100%; }}
    .bar {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 14px; background: #fff; border-bottom: 1px solid #d8dee4; font-size: 13px; {ui_style} }}
    .btns {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
    button {{ padding: 4px 10px; border: 1px solid #cbd2d9; border-radius: 6px; background: #fff; color: #1f2328; cursor: pointer; font-size: 12px; }}
    button:hover {{ background: #eef1f5; }}
    label {{ display: inline-flex; gap: 4px; align-items: center; font-size: 12px; cursor: pointer; }}
    .stage {{ flex: 1; position: relative; min-height: 0; }}
    canvas {{ width: 100%; height: 100%; display: block; cursor: grab; }}
    canvas:active {{ cursor: grabbing; }}
    .meta {{ position: absolute; left: 12px; bottom: 10px; font-size: 12px; color: #57606a; background: rgba(255,255,255,0.86); padding: 4px 8px; border-radius: 5px; pointer-events: none; {ui_style} }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="bar">
      <strong>{page_title} · 몸통 {spec.body.total_width_mm:.1f}×{spec.body.depth_mm:.1f}×{spec.body.height_mm:.1f}mm (26면)</strong>
      <div class="btns">
        <button data-view="-32,15">앞 3/4</button>
        <button data-view="0,6">정면</button>
        <button data-view="146,20">뒤 3/4</button>
        <button data-view="-90,4">우측면</button>
        <button data-view="90,4">좌측면</button>
        <button data-view="-25,76">위</button>
        <button data-view="-25,-75">아래</button>
        <label><input type="checkbox" id="chkWire" checked />접힘선</label>
        <label><input type="checkbox" id="chkGuide" />귀 자리</label>
        <label><input type="checkbox" id="chkAxes" />축</label>
      </div>
    </div>
    <div class="stage">
      <canvas id="cv"></canvas>
      <div class="meta">드래그: 회전 · 휠: 확대/축소</div>
    </div>
  </div>
  <script>
    const DATA = {data_json};
    const cv = document.getElementById("cv");
    const ctx = cv.getContext("2d");
    const chkWire = document.getElementById("chkWire");
    const chkGuide = document.getElementById("chkGuide");
    const chkAxes = document.getElementById("chkAxes");

    let yaw = DATA.init.yaw * Math.PI / 180;
    let pitch = DATA.init.pitch * Math.PI / 180;
    let zoom = DATA.init.zoom;

    function project(p, cx, cy, scale) {{
      const sy = Math.sin(yaw), cyaw = Math.cos(yaw);
      const sp = Math.sin(pitch), cp = Math.cos(pitch);
      const rx = p[0] * cyaw + p[1] * sy;
      const ry = -p[0] * sy + p[1] * cyaw;
      const rz = p[2];
      return [cx - rx * scale, cy - (-ry * sp + rz * cp) * scale, ry * cp + rz * sp];
    }}

    function hexToRgb(h) {{
      const s = h.replace("#", "");
      return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
    }}

    function shade(hex, nx, ny, nz, isDouble) {{
      const [r, g, b] = hexToRgb(hex);
      const sy = Math.sin(yaw), cyaw = Math.cos(yaw);
      const sp = Math.sin(pitch), cp = Math.cos(pitch);
      const vnx = nx * cyaw + ny * sy;
      const vny = -nx * sy + ny * cyaw;
      const vd = vny * cp + nz * sp;
      const vu = -vny * sp + nz * cp;
      const lx = -0.35, ly = 0.65, lz = 0.68;
      const lLen = Math.hypot(lx, ly, lz);
      const dl = vnx * lx / lLen + vu * lz / lLen + vd * ly / lLen;
      const diff = isDouble ? Math.abs(dl) : Math.max(0, dl);
      const nDot = isDouble ? Math.abs(vd) : Math.max(0, vd);
      const f = 0.72 + 0.21 * diff + 0.07 * nDot;
      return `rgb(${{Math.min(255, Math.round(r * f))}},${{Math.min(255, Math.round(g * f))}},${{Math.min(255, Math.round(b * f))}})`;
    }}

    function draw() {{
      const dpr = window.devicePixelRatio || 1;
      const rect = cv.getBoundingClientRect();
      cv.width = Math.max(1, Math.round(rect.width * dpr));
      cv.height = Math.max(1, Math.round(rect.height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const w = rect.width, h = rect.height;
      const cx = w / 2, cy = h / 2 + 12;
      const fitSpan = Math.max(92, DATA.dims.width * 1.56);
      const scale = Math.min(w, h) / fitSpan * (zoom / 6.2);

      ctx.fillStyle = "#f7f8fa";
      ctx.fillRect(0, 0, w, h);

      const fz = DATA.floorZ;
      const gHalf = Math.ceil((DATA.dims.width * 0.62) / 12) * 12;
      const gSpan = Math.ceil((DATA.dims.depth * 0.88) / 12) * 12;
      ctx.strokeStyle = "#e3e8ee";
      ctx.lineWidth = 1;
      for (let g = -gHalf; g <= gHalf; g += 12) {{
        const a = project([g, -gSpan, fz], cx, cy, scale);
        const b = project([g, gSpan, fz], cx, cy, scale);
        ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
      }}
      for (let g = -gSpan; g <= gSpan; g += 12) {{
        const c = project([-gHalf, g, fz], cx, cy, scale);
        const d = project([gHalf, g, fz], cx, cy, scale);
        ctx.beginPath(); ctx.moveTo(c[0], c[1]); ctx.lineTo(d[0], d[1]); ctx.stroke();
      }}

      const sy = Math.sin(yaw), cyaw = Math.cos(yaw);
      const sp = Math.sin(pitch), cp = Math.cos(pitch);
      const isClosedSolid = (p) => p === "band" || p.startsWith("cap_") || p.startsWith("ear_");

      const items = [];
      for (const f of DATA.faces) {{
        const vny = -f.n[0] * sy + f.n[1] * cyaw;
        const vd = vny * cp + f.n[2] * sp;
        if (isClosedSolid(f.part) && vd < -0.02) continue;
        const pts = f.v.map(p => project(p, cx, cy, scale));
        const avgD = pts.reduce((acc, p) => acc + p[2], 0) / pts.length;
        const bias = (f.part === "tail") ? 0.3 : (f.part.startsWith("ear") ? 0.6 : 0);
        items.push({{ f, pts, z: avgD + bias }});
      }}
      items.sort((a, b) => a.z - b.z);

      const drawGuides = () => {{
        if (!chkGuide.checked) return;
        ctx.strokeStyle = "#d946ef";
        ctx.lineWidth = 1.6;
        ctx.setLineDash([4, 3]);
        for (const tri of Object.values(DATA.earBases)) {{
          const pts = tri.map(p => project(p, cx, cy, scale));
          ctx.beginPath();
          ctx.moveTo(pts[0][0], pts[0][1]);
          ctx.lineTo(pts[1][0], pts[1][1]);
          ctx.lineTo(pts[2][0], pts[2][1]);
          ctx.closePath();
          ctx.stroke();
        }}
        ctx.setLineDash([]);
      }};

      let guidesDrawn = false;
      for (const it of items) {{
        if (!guidesDrawn && it.f.part.startsWith("ear")) {{
          drawGuides();
          guidesDrawn = true;
        }}
        const {{ f, pts }} = it;
        const isDouble = f.part === "tail";
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
        ctx.closePath();
        ctx.fillStyle = shade(f.c, f.n[0], f.n[1], f.n[2], isDouble);
        ctx.fill();
        if (chkWire.checked) {{
          ctx.strokeStyle = "rgba(70,60,55,0.22)";
          ctx.lineWidth = 0.75;
          ctx.stroke();
        }} else {{
          ctx.strokeStyle = ctx.fillStyle;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }}

        for (const d of DATA.decals) {{
          if (d.part !== f.id) continue;
          const dpts = d.v.map(p => project(p, cx, cy, scale));
          ctx.beginPath();
          ctx.moveTo(dpts[0][0], dpts[0][1]);
          for (let i = 1; i < dpts.length; i++) ctx.lineTo(dpts[i][0], dpts[i][1]);
          if (d.kind === "poly") {{
            ctx.closePath();
            ctx.fillStyle = d.c;
            ctx.fill();
          }} else {{
            ctx.strokeStyle = d.c;
            ctx.lineWidth = d.w || 1.5;
            ctx.lineCap = "round";
            ctx.lineJoin = "round";
            ctx.stroke();
          }}
        }}
      }}
      if (!guidesDrawn) drawGuides();

      if (chkAxes.checked) {{
        const o = project([0, 0, 0], cx, cy, scale);
        for (const [vec, col, lbl] of [
          [[40, 0, 0], "#e11d48", "+X(우)"],
          [[0, 40, 0], "#2563eb", "+Y(앞)"],
          [[0, 0, 40], "#16a34a", "+Z(위)"],
        ]) {{
          const e = project(vec, cx, cy, scale);
          ctx.strokeStyle = col; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.moveTo(o[0], o[1]); ctx.lineTo(e[0], e[1]); ctx.stroke();
          ctx.fillStyle = col; ctx.font = "12px sans-serif"; ctx.fillText(lbl, e[0] + 4, e[1]);
        }}
      }}
    }}

    let drag = null;
    cv.addEventListener("pointerdown", (e) => {{
      drag = {{ x: e.clientX, y: e.clientY, yaw, pitch }};
      cv.setPointerCapture(e.pointerId);
    }});
    cv.addEventListener("pointermove", (e) => {{
      if (!drag) return;
      yaw = drag.yaw + (e.clientX - drag.x) * 0.01;
      pitch = Math.max(-1.45, Math.min(1.45, drag.pitch + (e.clientY - drag.y) * 0.01));
      draw();
    }});
    cv.addEventListener("pointerup", () => {{ drag = null; }});
    cv.addEventListener("wheel", (e) => {{
      e.preventDefault();
      zoom = Math.max(2.5, Math.min(14, zoom * (e.deltaY < 0 ? 1.08 : 0.92)));
      draw();
    }}, {{ passive: false }});
    for (const btn of document.querySelectorAll("button[data-view]")) {{
      btn.addEventListener("click", () => {{
        const [y, p] = btn.dataset.view.split(",").map(Number);
        yaw = y * Math.PI / 180;
        pitch = p * Math.PI / 180;
        draw();
      }});
    }}
    chkWire.addEventListener("change", draw);
    chkGuide.addEventListener("change", draw);
    chkAxes.addEventListener("change", draw);
    window.addEventListener("resize", draw);
    draw();
  </script>
</body>
</html>
"""
