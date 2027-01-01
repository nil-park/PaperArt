"""A4 landscape sheet layout and SVG assembly for two-half round 3D paper squishies."""

from __future__ import annotations

from dataclasses import dataclass

from ..guides import draw_ruler, stroke_path
from ..net import BBox
from ..svg import Point, fmt, group, path_d, text, wrap_svg
from .designs.base import HalfName, SquishyPartCtx, SquishySkin
from .geometry import ShellGeometry, build_circle_points, build_shell_geometry
from .spec import SquishySpec

PART_GAP_MM = 3.0


@dataclass(frozen=True)
class PlacedCap:
    part_id: str
    half: HalfName
    center: Point
    radius_mm: float
    bleed_mm: float


@dataclass(frozen=True)
class SquishySheetBundle:
    spec: SquishySpec
    shell_top: ShellGeometry
    shell_bottom: ShellGeometry
    cap_top: PlacedCap
    cap_bottom: PlacedCap
    pages_svg: tuple[str, ...]
    reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float


def build_squishy_css(
    spec: SquishySpec,
    cut_color: str,
    fold_color: str,
    guide_color: str,
    text_color: str,
    muted: str,
    *,
    title_size: float = 4.3,
    small_size: float = 2.4,
    include_petal_num: bool = True,
) -> str:
    pr = spec.print
    petal_rule = (
        f"\n      .petal-num {{ font-family: Malgun Gothic, sans-serif; font-size: 2.5px; fill: {muted}; text-anchor: middle; dominant-baseline: central; }}"
        if include_petal_num
        else ""
    )
    return f"""
      .cut-halo {{ fill: none; stroke: #ffffff; stroke-width: {fmt(pr.cut_stroke_mm + 0.5)}; stroke-linejoin: round; stroke-linecap: round; }}
      .cut {{ fill: none; stroke: {cut_color}; stroke-width: {fmt(pr.cut_stroke_mm)}; stroke-linejoin: round; stroke-linecap: round; }}
      .fold-halo {{ fill: none; stroke: rgba(255,255,255,0.7); stroke-width: {fmt(pr.fold_stroke_mm + 0.35)}; stroke-dasharray: 2.4 1.6; stroke-linecap: round; }}
      .fold {{ fill: none; stroke: {fold_color}; stroke-width: {fmt(pr.fold_stroke_mm)}; stroke-dasharray: 2.4 1.6; stroke-linecap: round; }}
      .guide {{ fill: none; stroke: {guide_color}; stroke-width: {fmt(pr.guide_stroke_mm)}; stroke-dasharray: 1.4 1.2; }}
      .title {{ font-family: Malgun Gothic, sans-serif; font-size: {fmt(title_size)}px; font-weight: 700; fill: {text_color}; }}
      .small {{ font-family: Malgun Gothic, sans-serif; font-size: {fmt(small_size)}px; fill: {muted}; }}
      .tiny {{ font-family: Malgun Gothic, sans-serif; font-size: 2.0px; fill: {muted}; }}
      .dim {{ font-family: Malgun Gothic, sans-serif; font-size: 2.2px; fill: {text_color}; text-anchor: middle; }}
      .part-label {{ font-family: Malgun Gothic, sans-serif; font-size: 2.8px; font-weight: 700; fill: {text_color}; text-anchor: middle; dominant-baseline: central; }}{petal_rule}
    """


def build_sheets(spec: SquishySpec, skin: SquishySkin) -> SquishySheetBundle:
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm
    sh = spec.shape
    pg = spec.page
    m = pg.safe_margin_mm

    r_shell_b = sh.outer_radius_mm + bleed
    r_cap_b = sh.cap_radius_mm + bleed

    shell_top_c: Point = (m + PART_GAP_MM + r_shell_b, m + PART_GAP_MM + r_shell_b)
    cap_x = pg.width_mm - m - PART_GAP_MM - r_cap_b
    usable_h = pg.height_mm - 2.0 * m
    cap_v_gap = max(PART_GAP_MM, (usable_h - 4.0 * r_cap_b) / 3.0)
    cap_top_c: Point = (cap_x, m + cap_v_gap + r_cap_b)
    cap_bot_c: Point = (cap_x, pg.height_mm - m - cap_v_gap - r_cap_b)
    shell_bot_x = cap_x - r_cap_b - 5.0 - r_shell_b
    shell_bot_c: Point = (shell_bot_x, pg.height_mm - m - PART_GAP_MM - r_shell_b)

    shell_top = build_shell_geometry(sh, shell_top_c, bleed_mm=bleed)
    shell_bottom = build_shell_geometry(sh, shell_bot_c, bleed_mm=bleed)
    cap_top = PlacedCap("cap_top", "top", cap_top_c, sh.cap_radius_mm, bleed)
    cap_bottom = PlacedCap("cap_bottom", "bottom", cap_bot_c, sh.cap_radius_mm, bleed)

    ctxs = (
        SquishyPartCtx("top", "shell_top", sh.outer_radius_mm, sh.flat_radius_mm, sh.rim_guide_mm, bleed),
        SquishyPartCtx("bottom", "shell_bottom", sh.outer_radius_mm, sh.flat_radius_mm, sh.rim_guide_mm, bleed),
        SquishyPartCtx("top", "cap_top", sh.cap_radius_mm, sh.flat_radius_mm, sh.rim_guide_mm, bleed),
        SquishyPartCtx("bottom", "cap_bottom", sh.cap_radius_mm, sh.flat_radius_mm, sh.rim_guide_mm, bleed),
    )

    defs: list[str] = []
    for shell_geom, ctx in ((shell_top, ctxs[0]), (shell_bottom, ctxs[1])):
        local_bleed = [(p[0] - shell_geom.center[0], p[1] - shell_geom.center[1]) for p in shell_geom.bleed_contour]
        defs.append(f'<clipPath id="clip-{ctx.part_id}"><path d="{path_d(local_bleed, closed=True)}"/></clipPath>')
    for cap, ctx in ((cap_top, ctxs[2]), (cap_bottom, ctxs[3])):
        defs.append(
            f'<clipPath id="clip-{ctx.part_id}"><circle cx="0" cy="0" r="{fmt(cap.radius_mm + bleed)}"/></clipPath>'
        )
    defs.extend(skin.svg_defs(ctxs))

    body: list[str] = []
    half_shell_labels = {"top": "상단 돔 (윗면)", "bottom": "하단 돔 (아랫면)"}
    half_cap_labels = {"top": "상단 뚜껑 (안쪽)", "bottom": "하단 뚜껑 (안쪽)"}

    for shell_geom, ctx in ((shell_top, ctxs[0]), (shell_bottom, ctxs[1])):
        cx, cy = shell_geom.center
        art = skin.paint_shell(ctx)
        if art:
            body.append(
                group(
                    [art],
                    gid=f"art-{ctx.part_id}",
                    transform=f"translate({fmt(cx)} {fmt(cy)})",
                    clip_path=f"clip-{ctx.part_id}",
                )
            )
        if style.show_guides_on_art:
            body.append(f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(sh.flat_radius_mm)}" class="fold-halo"/>')
            body.append(f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(sh.flat_radius_mm)}" class="fold"/>')
            body.append(text(cx, cy - 2.0, half_shell_labels[ctx.half], "part-label"))
            body.append(
                text(
                    cx,
                    cy + 2.8,
                    f"평면 Ø{sh.flat_diameter_mm:g} · 높이 {sh.dome_height_mm:g}mm",
                    "tiny",
                    text_anchor="middle",
                )
            )
            for petal in shell_geom.petals:
                px, py = petal.label_pos
                body.append(text(px, py, str(petal.index + 1), "petal-num"))
        body.extend(stroke_path(path_d(shell_geom.outer_contour, closed=True), "cut"))

    for cap, ctx in ((cap_top, ctxs[2]), (cap_bottom, ctxs[3])):
        cx, cy = cap.center
        art = skin.paint_cap(ctx)
        if art:
            body.append(
                group(
                    [art],
                    gid=f"art-{ctx.part_id}",
                    transform=f"translate({fmt(cx)} {fmt(cy)})",
                    clip_path=f"clip-{ctx.part_id}",
                )
            )
        if style.show_guides_on_art:
            if sh.rim_guide_mm > 0.0:
                inner_r = cap.radius_mm - sh.rim_guide_mm
                body.append(f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(inner_r)}" class="guide"/>')
            body.append(text(cx, cy - 2.0, half_cap_labels[ctx.half], "part-label"))
            body.append(text(cx, cy + 2.8, f"Ø{sh.cap_diameter_mm:g}mm", "tiny", text_anchor="middle"))
        cap_poly = build_circle_points(cap.center, cap.radius_mm)
        body.extend(stroke_path(path_d(cap_poly, closed=True), "cut"))

    legend_x = m + 2.0
    legend_y = 119.5
    guide_lines = [
        f"완성 Ø{sh.cap_diameter_mm:g}mm · 반쪽 높이 {sh.dome_height_mm:g}mm · 조각 {sh.petal_count}개 · 권장 {spec.paper.gsm}g/m²",
        "1. 인쇄면에 투명 테이프를 붙여 코팅한 뒤 실선을 따라 자릅니다.",
        f"2. 조각 1~{sh.petal_count} 옆면을 맞대어 바깥쪽에서 테이프로 이어 돔을 만듭니다.",
        "3. 돔 가장자리에 뚜껑을 테이프로 붙이되 2~3cm 입구를 남깁니다.",
        "4. 솜이나 스펀지를 채우고 입구를 봉해 반쪽 2개나 통스퀴시로 완성합니다.",
    ]
    legend_items = [text(legend_x, legend_y, f"PaperArt Squishy — {skin.title}", "title")]
    for idx, line_txt in enumerate(guide_lines):
        legend_items.append(text(legend_x, legend_y + 5.2 + idx * 3.4, line_txt, "small"))
    body.append(group(legend_items, gid="legend"))

    ruler_len = spec.print.ruler_mm
    hr_x, hr_y = legend_x + 1.0, 189.0
    vr_x, vr_y = legend_x + 76.0, 148.5
    body.append(draw_ruler(hr_x, hr_y, ruler_len, vertical=False))
    body.append(draw_ruler(vr_x, vr_y, ruler_len, vertical=True))

    reserved: tuple[tuple[str, BBox], ...] = (
        ("legend", (legend_x, legend_y - 4.0, legend_x + 86.0, legend_y + 20.5)),
        ("ruler_h", (hr_x - 1.0, hr_y - 4.5, hr_x + ruler_len + 7.5, hr_y + 7.0)),
        ("ruler_v", (vr_x - 4.0, vr_y - 5.0, vr_x + 9.5, vr_y + ruler_len + 2.0)),
    )

    css = build_squishy_css(
        spec,
        style.cut_color,
        style.fold_color,
        style.guide_color,
        style.text_color,
        style.muted_text_color,
    )
    svg = wrap_svg(pg.width_mm, pg.height_mm, f"{skin.title} (A4 1:1)", defs, body, css)
    return SquishySheetBundle(
        spec=spec,
        shell_top=shell_top,
        shell_bottom=shell_bottom,
        cap_top=cap_top,
        cap_bottom=cap_bottom,
        pages_svg=(svg,),
        reserved=reserved,
        bleed_mm=bleed,
    )
