"""Standalone zero-CDN HTML5 Canvas interactive 3D preview for the hexa-kaleidocycle."""

from __future__ import annotations

import json
from html import escape

from .designs.base import BandArtworkCtx, KaleidocycleSkin
from .geometry import BAND_DISPLAY_PHASES_DEG, KaleidocycleNet
from .spec import KaleidocycleSpec


def build_preview_html(
    spec: KaleidocycleSpec,
    net: KaleidocycleNet,
    skin: KaleidocycleSkin,
) -> str:
    r_img = spec.ring.image_radius_mm
    r_in = spec.ring.inner_radius_mm
    bands = [skin.band_preview_spec(BandArtworkCtx(band=b, radius_mm=r_img, inner_radius_mm=r_in)) for b in range(4)]
    faces = [
        {
            "band": t.band,
            "axis": t.axis_col,
            "side": t.side,
            "ids": [[c, r] for c, r in t.mesh_ids],
            "uv": [[p[0], p[1]] for p in t.image_pts],
        }
        for t in net.triangles
    ]
    payload = {
        "title": skin.title,
        "edgeMm": spec.ring.edge_mm,
        "distMm": spec.ring.midpoint_dist_mm,
        "theta0Deg": spec.ring.theta0_deg,
        "imgRadiusMm": r_img,
        "bandPhases": list(BAND_DISPLAY_PHASES_DEG),
        "bands": bands,
        "faces": faces,
    }
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    safe_title = escape(skin.title)
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8"/>
<title>{safe_title} — 3D 미리보기</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Malgun Gothic", "Noto Sans KR", sans-serif; background: #f6f6f7; color: #222; display: flex; flex-direction: column; height: 100vh; overflow: hidden; }}
  header {{ padding: 10px 16px; background: #fff; border-bottom: 1px solid #e2e2e5; display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }}
  h1 {{ margin: 0 12px 0 0; font-size: 15px; }}
  button {{ padding: 4px 10px; border: 1px solid #ccc; border-radius: 6px; background: #fff; cursor: pointer; font-size: 13px; }}
  button:hover {{ background: #eef3fb; border-color: #7aa3dc; }}
  button.active {{ background: #2c65b8; color: #fff; border-color: #2c65b8; }}
  #phaseBtns {{ display: inline-flex; gap: 10px; }}
  label {{ font-size: 12px; display: inline-flex; align-items: center; gap: 6px; }}
  input[type="range"] {{ width: 170px; }}
  canvas {{ flex: 1; width: 100%; height: 100%; display: block; cursor: grab; }}
  canvas:active {{ cursor: grabbing; }}
  .hint {{ position: fixed; left: 12px; bottom: 10px; background: rgba(255,255,255,0.88); padding: 4px 10px; border-radius: 6px; font-size: 12px; color: #555; border: 1px solid #e4e4e7; }}
</style>
</head>
<body>
<header>
  <h1>{safe_title}</h1>
  <span id="phaseBtns"></span>
  <button id="playBtn">재생</button>
  <label>회전 <input id="phaseSlider" type="range" min="0" max="360" step="0.5" value="90"/> <span id="phaseVal">90°</span></label>
  <label><input id="wireChk" type="checkbox" checked/>접힘선</label>
</header>
<canvas id="cv"></canvas>
<div class="hint">드래그: 시점 회전 · 휠: 확대/축소 · 슬라이더: 안팎 뒤집기</div>
<script>
const DATA = {data_json};
const cv = document.getElementById("cv");
const ctx = cv.getContext("2d");
const slider = document.getElementById("phaseSlider");
const phaseVal = document.getElementById("phaseVal");
const wireChk = document.getElementById("wireChk");
const playBtn = document.getElementById("playBtn");
const phaseBtns = document.getElementById("phaseBtns");

let phaseDeg = DATA.bandPhases[0];
let yaw = 0.0;
let pitch = 0.0;
let zoom = 1.0;
let playing = false;
let dragging = false;
let lastX = 0, lastY = 0;

// Pre-render each band onto a 512x512 square canvas matching [-R, +R] mm.
const TEX_SIZE = 512;
const bandTex = DATA.bands.map((b, idx) => {{
  const off = document.createElement("canvas");
  off.width = TEX_SIZE; off.height = TEX_SIZE;
  const g = off.getContext("2d");
  const drawFallback = () => {{
    g.fillStyle = b.bg || "#ffffff";
    g.fillRect(0, 0, TEX_SIZE, TEX_SIZE);
    if (!b.href) {{
      g.fillStyle = "rgba(0,0,0,0.45)";
      g.font = "bold 56px 'Malgun Gothic', sans-serif";
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText(b.label || `${{idx + 1}}단`, TEX_SIZE / 2, TEX_SIZE * 0.25);
    }}
  }};
  drawFallback();
  if (b.href) {{
    const img = new Image();
    img.onload = () => {{
      g.fillStyle = b.bg || "#ffffff";
      g.fillRect(0, 0, TEX_SIZE, TEX_SIZE);
      const pxPerMm = TEX_SIZE / (2 * DATA.imgRadiusMm);
      const sc = b.scale || 1;
      const box = TEX_SIZE * sc;
      g.save();
      g.translate(TEX_SIZE / 2 + (b.offsetX || 0) * pxPerMm, TEX_SIZE / 2 + (b.offsetY || 0) * pxPerMm);
      if (b.rotateDeg) g.rotate(b.rotateDeg * Math.PI / 180);
      const ar = img.naturalWidth / Math.max(1, img.naturalHeight);
      let dw = box, dh = box;
      if (b.fit === "contain") {{
        if (ar > 1) dh = box / ar; else dw = box * ar;
      }} else if (b.fit === "cover") {{
        g.beginPath();
        g.rect(-box / 2, -box / 2, box, box);
        g.clip();
        if (ar > 1) dw = box * ar; else dh = box / ar;
      }}
      g.drawImage(img, -dw / 2, -dh / 2, dw, dh);
      g.restore();
      render();
    }};
    img.src = b.href;
  }}
  return off;
}});

function cross3(a, b) {{
  return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
}}
function norm3(a) {{ return Math.hypot(a[0], a[1], a[2]); }}
function rotZ(p, deg) {{
  const r = deg * Math.PI / 180, c = Math.cos(r), s = Math.sin(r);
  return [c*p[0]-s*p[1], s*p[0]+c*p[1], p[2]];
}}
function buildHinges(aeDeg) {{
  const a = DATA.edgeMm, d = DATA.distMm;
  const ae = aeDeg * Math.PI / 180;
  const ce = Math.cos(ae), se = Math.sin(ae);
  const ao = Math.atan2(-0.5 * ce, se);
  const co = Math.cos(ao), so = Math.sin(ao);
  const uE = [ce, 0, se];
  const uO = [co * 0.5, co * Math.sqrt(3) / 2, so];
  let n = cross3(uE, uO);
  const nn = norm3(n);
  n = [n[0]/nn, n[1]/nn, n[2]/nn];
  if (n[1] < 0) n = [-n[0], -n[1], -n[2]];
  const rO = 2 * d * n[1] / Math.sqrt(3);
  const rE = 0.5 * rO - d * n[0];
  const dz = d * n[2];
  const mE0 = [rE, 0, -dz / 2];
  const mO0 = [0.5 * rO, Math.sqrt(3) / 2 * rO, dz / 2];
  const h0 = [
    [mE0[0]-0.5*a*uE[0], mE0[1]-0.5*a*uE[1], mE0[2]-0.5*a*uE[2]],
    [mE0[0]+0.5*a*uE[0], mE0[1]+0.5*a*uE[1], mE0[2]+0.5*a*uE[2]],
  ];
  const h1 = [
    [mO0[0]-0.5*a*uO[0], mO0[1]-0.5*a*uO[1], mO0[2]-0.5*a*uO[2]],
    [mO0[0]+0.5*a*uO[0], mO0[1]+0.5*a*uO[1], mO0[2]+0.5*a*uO[2]],
  ];
  const out = [];
  for (let k = 0; k < 3; k++) {{
    for (const h of [h0, h1]) {{
      const p0 = rotZ(h[0], 120 * k + DATA.theta0Deg);
      const p1 = rotZ(h[1], 120 * k + DATA.theta0Deg);
      out.push([[p0[0], p0[1], -p0[2]], [p1[0], p1[1], -p1[2]]]);
    }}
  }}
  return out;
}}
function viewPt(p) {{
  const cy = Math.cos(yaw), sy = Math.sin(yaw);
  const cx = Math.cos(pitch), sx = Math.sin(pitch);
  const x1 = cy * p[0] + sy * p[2];
  const z1 = -sy * p[0] + cy * p[2];
  const y2 = cx * p[1] - sx * z1;
  const z2 = sx * p[1] + cx * z1;
  return [x1, -y2, z2];
}}
function drawTexturedTri(tex, s0, s1, s2, d0, d1, d2) {{
  const sx0 = s0[0], sy0 = s0[1], sx1 = s1[0], sy1 = s1[1], sx2 = s2[0], sy2 = s2[1];
  const dx0 = d0[0], dy0 = d0[1], dx1 = d1[0], dy1 = d1[1], dx2 = d2[0], dy2 = d2[1];
  const det = (sx1 - sx0) * (sy2 - sy0) - (sx2 - sx0) * (sy1 - sy0);
  if (Math.abs(det) < 1e-6) return;
  const mA = ((dx1 - dx0) * (sy2 - sy0) - (dx2 - dx0) * (sy1 - sy0)) / det;
  const mC = ((sx1 - sx0) * (dx2 - dx0) - (sx2 - sx0) * (dx1 - dx0)) / det;
  const mE = dx0 - mA * sx0 - mC * sy0;
  const mB = ((dy1 - dy0) * (sy2 - sy0) - (dy2 - dy0) * (sy1 - sy0)) / det;
  const mD = ((sx1 - sx0) * (dy2 - dy0) - (sx2 - sx0) * (dy1 - dy0)) / det;
  const mF = dy0 - mB * sx0 - mD * sy0;
  ctx.save();
  ctx.beginPath();
  ctx.moveTo(dx0, dy0);
  ctx.lineTo(dx1, dy1);
  ctx.lineTo(dx2, dy2);
  ctx.closePath();
  ctx.clip();
  ctx.transform(mA, mB, mC, mD, mE, mF);
  ctx.drawImage(tex, 0, 0);
  ctx.restore();
}}
function render() {{
  const dpr = window.devicePixelRatio || 1;
  const W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {{
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
  }}
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const scale = Math.min(W, H) * 0.0086 * zoom;
  const cx = W / 2, cy = H / 2;
  const hinges = buildHinges(phaseDeg);
  const toTex = ([ux, uy]) => [(ux / (2 * DATA.imgRadiusMm) + 0.5) * TEX_SIZE, (uy / (2 * DATA.imgRadiusMm) + 0.5) * TEX_SIZE];
  const drawList = DATA.faces.map((f) => {{
    const p3 = f.ids.map(([c, r]) => viewPt(hinges[c][r % 2]));
    const e1 = [p3[1][0]-p3[0][0], p3[1][1]-p3[0][1], p3[1][2]-p3[0][2]];
    const e2 = [p3[2][0]-p3[0][0], p3[2][1]-p3[0][1], p3[2][2]-p3[0][2]];
    const n = cross3(e1, e2);
    const nn = Math.max(1e-9, norm3(n));
    const avgZ = (p3[0][2] + p3[1][2] + p3[2][2]) / 3;
    return {{ f, p3, avgZ, shade: Math.abs(n[2] / nn) }};
  }});
  drawList.sort((a, b) => a.avgZ - b.avgZ);
  for (const item of drawList) {{
    const {{ f, p3, shade }} = item;
    const dpts = p3.map(p => [cx + p[0] * scale, cy + p[1] * scale]);
    const spts = f.uv.map(toTex);
    drawTexturedTri(bandTex[f.band], spts[0], spts[1], spts[2], dpts[0], dpts[1], dpts[2]);
    // Subtle directional facet shading
    const alpha = Math.max(0, (1 - shade) * 0.24);
    if (alpha > 0.01) {{
      ctx.beginPath();
      ctx.moveTo(dpts[0][0], dpts[0][1]);
      ctx.lineTo(dpts[1][0], dpts[1][1]);
      ctx.lineTo(dpts[2][0], dpts[2][1]);
      ctx.closePath();
      ctx.fillStyle = `rgba(0,0,0,${{alpha.toFixed(3)}})`;
      ctx.fill();
    }}
    if (wireChk.checked) {{
      ctx.beginPath();
      ctx.moveTo(dpts[0][0], dpts[0][1]);
      ctx.lineTo(dpts[1][0], dpts[1][1]);
      ctx.lineTo(dpts[2][0], dpts[2][1]);
      ctx.closePath();
      ctx.strokeStyle = "rgba(35,35,35,0.45)";
      ctx.lineWidth = 1.0;
      ctx.stroke();
    }}
  }}
  phaseVal.textContent = `${{Math.round(phaseDeg)}}°`;
}}

function setPhase(deg) {{
  phaseDeg = ((deg % 360) + 360) % 360;
  slider.value = String(phaseDeg);
  render();
}}
DATA.bandPhases.forEach((deg, idx) => {{
  const btn = document.createElement("button");
  btn.textContent = `${{idx + 1}}단`;
  btn.addEventListener("click", () => {{ playing = false; playBtn.classList.remove("active"); playBtn.textContent = "재생"; setPhase(deg); }});
  phaseBtns.appendChild(btn);
}});
slider.addEventListener("input", () => {{ playing = false; playBtn.classList.remove("active"); playBtn.textContent = "재생"; setPhase(Number(slider.value)); }});
wireChk.addEventListener("change", render);
playBtn.addEventListener("click", () => {{
  playing = !playing;
  playBtn.classList.toggle("active", playing);
  playBtn.textContent = playing ? "일시정지" : "재생";
}});
cv.addEventListener("pointerdown", (e) => {{ dragging = true; lastX = e.clientX; lastY = e.clientY; cv.setPointerCapture(e.pointerId); }});
cv.addEventListener("pointermove", (e) => {{
  if (!dragging) return;
  yaw += (e.clientX - lastX) * 0.01;
  pitch += (e.clientY - lastY) * 0.01;
  pitch = Math.max(-1.45, Math.min(1.45, pitch));
  lastX = e.clientX; lastY = e.clientY;
  render();
}});
cv.addEventListener("pointerup", () => {{ dragging = false; }});
cv.addEventListener("wheel", (e) => {{
  e.preventDefault();
  zoom = Math.max(0.5, Math.min(2.4, zoom * (e.deltaY > 0 ? 0.92 : 1.08)));
  render();
}}, {{ passive: false }});
window.addEventListener("resize", render);
function tick() {{
  if (playing) setPhase(phaseDeg + 0.8);
  requestAnimationFrame(tick);
}}
render();
requestAnimationFrame(tick);
</script>
</body>
</html>
"""
