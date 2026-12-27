"""A4 landscape 1-sheet layout engine for the 6-tetrahedron hexa-kaleidocycle."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..guides import draw_ruler, stroke_line, stroke_path
from ..net import BBox
from ..presets import ThemeStyle
from ..svg import Point, fmt, group, line, path_d, poly, rect, text, wrap_svg
from .designs.base import BandArtworkCtx, KaleidocycleSkin
from .geometry import KaleidocycleNet, NetTriangle, build_kaleidocycle_net
from .spec import KaleidocycleSpec

_HEADER_POS = (12.0, 14.5)
_NET_ORIGIN_Y = 31.0
_LEGEND_POS = (12.0, 148.0)
_H_RULER_POS = (212.0, 188.0)
_V_RULER_POS = (280.0, 148.0)


@dataclass(frozen=True)
class KaleidocycleSheetBundle:
    spec: KaleidocycleSpec
    net: KaleidocycleNet
    pages_svg: tuple[str, ...]
    reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float


def _outer_bleed_quads(tri: NetTriangle, bleed: float) -> list[tuple[Point, Point, Point, Point]]:
    """Extrude only perimeter edges outward by bleed so internal creases never smear into neighbor bands."""
    if bleed <= 0.0:
        return []
    p0, p1, p2 = tri.points_2d
    cx = (p0[0] + p1[0] + p2[0]) / 3.0
    cy = (p0[1] + p1[1] + p2[1]) / 3.0
    edges: list[tuple[Point, Point, bool]] = []
    if tri.band == 0:
        edges.append((p0, p2, True))
    if tri.band == 3:
        edges.append((p1, p2, False))
    if tri.axis_col == 0 and tri.side in ("L", "R"):
        edges.append((p0, p1, False))

    quads: list[tuple[Point, Point, Point, Point]] = []
    for a, b, miter_top_a in edges:
        ex, ey = b[0] - a[0], b[1] - a[1]
        length = math.hypot(ex, ey)
        if length == 0.0:
            continue
        nx, ny = -ey / length, ex / length
        mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        if nx * (mx - cx) + ny * (my - cy) < 0.0:
            nx, ny = -nx, -ny
        oa: Point = (a[0], a[1] - bleed) if miter_top_a and abs(ny) > 1e-6 else (a[0] + nx * bleed, a[1] + ny * bleed)
        ob: Point = (b[0] + nx * bleed, b[1] + ny * bleed)
        quads.append((a, b, ob, oa))
    return quads


def _make_defs(style: ThemeStyle, net: KaleidocycleNet, bleed: float) -> list[str]:
    defs = [
        (
            f'<pattern id="glueHatch" width="3.5" height="3.5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="3.5" stroke="{style.hatch_color}" stroke-width="0.28"/></pattern>'
        )
    ]
    for idx, tri in enumerate(net.triangles):
        paths = [f'<path d="{path_d(tri.points_2d, closed=True)}"/>']
        for quad in _outer_bleed_quads(tri, bleed):
            paths.append(f'<path d="{path_d(quad, closed=True)}"/>')
        defs.append(f'<clipPath id="kc-tri-{idx}">{"".join(paths)}</clipPath>')
    return defs


def _make_css(style: ThemeStyle, spec: KaleidocycleSpec) -> str:
    p = spec.print
    font = '"Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif'
    return (
        f"      .cut-halo   {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.cut_stroke_mm * 2.05, 0.72))}; stroke-linejoin: round; stroke-linecap: round; opacity: 0.85; }}\n"
        f"      .cut        {{ fill: none; stroke: {style.cut_color}; stroke-width: {fmt(p.cut_stroke_mm)}; stroke-linejoin: round; stroke-linecap: round; }}\n"
        f"      .fold-halo  {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.fold_stroke_mm * 2.0, 0.50))}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; opacity: 0.75; }}\n"
        f"      .fold       {{ fill: none; stroke: {style.fold_color}; stroke-width: {fmt(p.fold_stroke_mm)}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; }}\n"
        f"      .hinge-halo {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.fold_stroke_mm * 2.1, 0.56))}; stroke-dasharray: 2.6 1.0 0.5 1.0; stroke-linecap: butt; opacity: 0.80; }}\n"
        f"      .hinge      {{ fill: none; stroke: {style.text_color}; stroke-width: {fmt(max(p.fold_stroke_mm * 1.15, 0.30))}; stroke-dasharray: 2.6 1.0 0.5 1.0; stroke-linecap: butt; }}\n"
        f"      .guide      {{ fill: none; stroke: {style.guide_color}; stroke-width: {fmt(p.guide_stroke_mm)}; stroke-dasharray: 1.0 1.0; }}\n"
        f"      .glue       {{ fill: url(#glueHatch); stroke: none; }}\n"
        f"      .title {{ font-family: {font}; font-size: 3.4px; font-weight: 700; fill: {style.text_color}; }}\n"
        f"      .label {{ font-family: {font}; font-size: 2.8px; font-weight: 700; fill: #222222; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .small {{ font-family: {font}; font-size: 2.0px; fill: {style.muted_text_color}; }}\n"
        f"      .tiny  {{ font-family: {font}; font-size: 1.8px; fill: #444444; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .dim   {{ font-family: {font}; font-size: 1.9px; fill: {style.muted_text_color}; text-anchor: middle; }}"
    )


def _stroke_hinge(x1: float, y1: float, x2: float, y2: float) -> list[str]:
    return [line(x1, y1, x2, y2, "hinge-halo"), line(x1, y1, x2, y2, "hinge")]


def _draw_legend_and_steps(x: float, y: float) -> str:
    return group(
        [
            line(x, y, x + 8.5, y, "cut"),
            text(x + 10.5, y + 0.7, "실선: 자르는 선", "small"),
            line(x + 36, y, x + 44.5, y, "fold"),
            text(x + 46.5, y + 0.7, "점선: 산접기 (대각선 8개)", "small"),
            line(x + 92, y, x + 100.5, y, "hinge"),
            text(x + 102.5, y + 0.7, "일점쇄선: 양방향 경첩 (세로선 6개)", "small"),
            rect(x + 150, y - 1.5, 8.5, 3.0, "glue"),
            rect(x + 150, y - 1.5, 8.5, 3.0, "guide"),
            text(x + 160.5, y + 0.7, "빗금: 풀칠 면", "small"),
            text(
                x,
                y + 7.2,
                "1. 바깥 실선을 따라 전체 도안을 오립니다(아래 탭 6개 사이 틈과 오른쪽 탭 2개 포함).",
                "small",
            ),
            text(
                x,
                y + 12.6,
                "2. 대각선 8개는 인쇄면이 바깥으로 오게 산접기하고, 세로선 6개는 앞뒤 양방향으로 단단히 접어 길을 냅니다.",
                "small",
            ),
            text(
                x,
                y + 18.0,
                "3. 아래 탭 T1~T6 빗금 면에 풀칠하고, 도안을 말아 위쪽 1단 삼각형 뒷면에 붙여 긴 지그재그 튜브를 만듭니다.",
                "small",
            ),
            text(
                x,
                y + 23.4,
                "4. 오른쪽 끝 탭 E1·E2 빗금 면에 풀칠해 왼쪽 끝 틈 안쪽으로 끼워 눌러 붙이면 고리가 완성됩니다.",
                "small",
            ),
            text(
                x,
                y + 28.8,
                "5. 풀이 완전히 마른 뒤 가운데에서 안쪽→바깥쪽으로 밀어 돌리면 4개 그림이 차례로 나타납니다.",
                "small",
            ),
        ],
        gid="legend-and-steps",
    )


def build_sheets(spec: KaleidocycleSpec, skin: KaleidocycleSkin) -> KaleidocycleSheetBundle:
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm

    total_w = spec.ring.net_width_mm + spec.tabs.end_tab_depth_mm
    origin_x = (spec.page.width_mm - total_w) / 2.0
    net = build_kaleidocycle_net(spec, origin_x, _NET_ORIGIN_Y)

    # Pre-render each band's artwork once in centered millimeter space [-R, +R].
    r_img = spec.ring.image_radius_mm
    r_in = spec.ring.inner_radius_mm
    band_art: list[str] = [
        skin.paint_band_artwork(BandArtworkCtx(band=b, radius_mm=r_img, inner_radius_mm=r_in)) for b in range(4)
    ]

    tri_layers: list[str] = []
    for idx, tri in enumerate(net.triangles):
        a, b, c, d, e, f = tri.image_to_sheet
        bg = skin.band_bg_color(tri.band)
        # Band artwork fills past the triangle edges; outer perimeter bleed is controlled by kc-tri-* clipPaths.
        art_content = band_art[tri.band] or f'<rect x="-60" y="-60" width="120" height="120" fill="{bg}"/>'
        mat_attr = f"matrix({fmt(a)} {fmt(b)} {fmt(c)} {fmt(d)} {fmt(e)} {fmt(f)})"
        tri_layers.append(group([group([art_content], transform=mat_attr)], clip_path=f"kc-tri-{idx}"))

    tabs_bg = [poly(t.points, "glue") for t in net.tabs]

    lines: list[str] = []
    for p0, p1 in net.mountain_diagonals:
        lines.extend(stroke_line(p0[0], p0[1], p1[0], p1[1], "fold"))
    for p0, p1 in net.hinge_verticals:
        lines.extend(_stroke_hinge(p0[0], p0[1], p1[0], p1[1]))
    lines.extend(stroke_path(path_d(net.outer_contour, closed=True), "cut"))

    # Always label hatched glue tabs because assembly steps reference T1~T6 and E1~E2.
    guides = [text(t.label_pos[0], t.label_pos[1], t.label, "tiny") for t in net.tabs]

    r = spec.ring
    header = group(
        [
            text(_HEADER_POS[0], _HEADER_POS[1], f"{skin.title} — A4 1:1 (배율 100%)", "title"),
            text(
                _HEADER_POS[0],
                _HEADER_POS[1] + 5.2,
                (
                    f"6사면체 칼레이도사이클 · 변 {r.edge_mm:g}mm · 열 너비 {r.col_width_mm:.1f}mm "
                    f"(비율 {r.width_ratio:g}, 중앙 구멍 반지름 {r.inner_radius_mm:.1f}mm) · "
                    f"완성 지름 약 {2.0 * r.image_radius_mm:.0f}mm · 권장 100~150g/m²"
                ),
                "small",
            ),
        ],
        gid="header",
    )

    ruler_len = spec.print.ruler_mm
    reserved: tuple[tuple[str, BBox], ...] = (
        ("header", (11.0, 9.0, 286.0, 22.5)),
        ("legend and steps", (11.0, 144.0, 204.0, 181.0)),
        ("horizontal ruler", (_H_RULER_POS[0] - 2.0, 183.0, _H_RULER_POS[0] + ruler_len + 10.0, 196.0)),
        (
            "vertical ruler",
            (_V_RULER_POS[0] - 5.0, _V_RULER_POS[1] - 4.0, _V_RULER_POS[0] + 8.0, _V_RULER_POS[1] + ruler_len + 3.0),
        ),
    )

    svg = wrap_svg(
        spec.page.width_mm,
        spec.page.height_mm,
        f"{skin.title} (A4 1:1)",
        _make_defs(style, net, bleed),
        [
            header,
            group([*tri_layers, *tabs_bg, *lines, *guides], gid="kaleidocycle-net"),
            _draw_legend_and_steps(_LEGEND_POS[0], _LEGEND_POS[1]),
            draw_ruler(_H_RULER_POS[0], _H_RULER_POS[1], ruler_len),
            draw_ruler(_V_RULER_POS[0], _V_RULER_POS[1], ruler_len, vertical=True),
        ],
        _make_css(style, spec),
    )

    return KaleidocycleSheetBundle(
        spec=spec,
        net=net,
        pages_svg=(svg,),
        reserved=reserved,
        bleed_mm=bleed,
    )
