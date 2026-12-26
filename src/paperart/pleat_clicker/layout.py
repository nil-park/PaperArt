"""A4 landscape 1-sheet layout engine for the 1-key pleated cotton clicker."""

from __future__ import annotations

from dataclasses import dataclass

from ..guides import draw_ruler, stroke_line, stroke_path, stroke_rect
from ..net import BBox, PanelPlacement, bbox
from ..presets import ThemeStyle
from ..svg import fmt, group, line, path_d, poly, rect, text, wrap_svg
from .designs.base import HousingTopCtx, PanelCtx, PleatClickerSkin
from .geometry import (
    PleatHousingNet,
    PleatKeycapNet,
    PleatZigzagStripNet,
    StiffenerPadNet,
    build_pleat_housing_net,
    build_pleat_keycap_net,
    build_stiffener_pads,
    build_zigzag_spring_pair,
)
from .spec import PleatClickerSpec

_KEYCAP_ORIGIN = (13.0, 30.0)
_HOUSING_ORIGIN = (132.0, 37.0)
_LEGEND_POS = (13.0, 146.0)
_H_RULER_POS = (212.0, 179.0)
_V_RULER_POS = (280.0, 144.0)

_SP_KEYCAP_ORIGIN = (13.0, 20.0)
_SP_HOUSING_ORIGIN = (132.0, 27.0)
_SP_SPRING_ORIGIN = (13.0, 130.0)
_SP_LEGEND_Y = 178.5
_SP_H_RULER_POS = (210.0, 189.0)
_SP_V_RULER_POS = (280.0, 140.0)

_WW_DIAG_BOX: BBox = (196.0, 134.0, 271.0, 174.0)
_WW_LEGEND_POS = (13.0, 141.0)
_WW_H_RULER_POS = (210.0, 184.0)
_WW_V_RULER_POS = (280.0, 144.0)


@dataclass(frozen=True)
class PleatSheetBundle:
    pages_svg: tuple[str, ...]
    keycap: PleatKeycapNet
    housing: PleatHousingNet
    reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float
    stiffeners: tuple[StiffenerPadNet, ...] = ()
    springs: tuple[PleatZigzagStripNet, ...] = ()


def _make_defs(
    style: ThemeStyle,
    panels: list[tuple[str, PanelPlacement]],
    tab_clips: list[tuple[str, tuple[tuple[float, float], ...]]],
) -> list[str]:
    defs = [
        (
            f'<pattern id="glueHatch" width="3.5" height="3.5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="3.5" stroke="{style.hatch_color}" stroke-width="0.28"/></pattern>'
        )
    ]
    for cid, p in panels:
        defs.append(
            f'<clipPath id="{cid}">'
            f'<rect x="{fmt(p.clip_x)}" y="{fmt(p.clip_y)}" '
            f'width="{fmt(p.clip_w)}" height="{fmt(p.clip_h)}"/></clipPath>'
        )
    for cid, pts in tab_clips:
        defs.append(f'<clipPath id="{cid}"><path d="{path_d(pts, closed=True)}"/></clipPath>')
    return defs


def _make_css(style: ThemeStyle, spec: PleatClickerSpec) -> str:
    p = spec.print
    font = '"Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif'
    return (
        f"      .cut-halo    {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.cut_stroke_mm * 2.05, 0.72))}; stroke-linejoin: round; stroke-linecap: round; opacity: 0.85; }}\n"
        f"      .cut         {{ fill: none; stroke: {style.cut_color}; stroke-width: {fmt(p.cut_stroke_mm)}; stroke-linejoin: round; stroke-linecap: round; }}\n"
        f"      .fold-halo   {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.fold_stroke_mm * 2.0, 0.50))}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; opacity: 0.70; }}\n"
        f"      .fold        {{ fill: none; stroke: {style.fold_color}; stroke-width: {fmt(p.fold_stroke_mm)}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; }}\n"
        f"      .valley-halo {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.fold_stroke_mm * 2.0, 0.50))}; stroke-dasharray: 3.0 1.1 0.6 1.1; stroke-linecap: butt; opacity: 0.75; }}\n"
        f"      .valley      {{ fill: none; stroke: {style.text_color}; stroke-width: {fmt(max(p.fold_stroke_mm, 0.28))}; stroke-dasharray: 3.0 1.1 0.6 1.1; stroke-linecap: butt; }}\n"
        f"      .guide       {{ fill: none; stroke: {style.guide_color}; stroke-width: {fmt(p.guide_stroke_mm)}; stroke-dasharray: 1.0 1.0; }}\n"
        f"      .pin-halo    {{ fill: none; stroke: #ffffff; stroke-width: 0.75; stroke-linecap: round; opacity: 0.90; }}\n"
        f"      .pin-cross   {{ fill: none; stroke: #111111; stroke-width: 0.26; stroke-linecap: round; }}\n"
        f"      .glue        {{ fill: url(#glueHatch); stroke: none; }}\n"
        f"      .diag-wing   {{ fill: none; stroke: #2563eb; stroke-width: 0.48; stroke-linejoin: round; stroke-linecap: round; }}\n"
        f"      .diag-tape   {{ fill: none; stroke: #d97706; stroke-width: 0.85; stroke-linejoin: round; stroke-linecap: round; }}\n"
        f"      .diag-glue   {{ fill: #f2c6d8; stroke: #9d4e6d; stroke-width: 0.22; }}\n"
        f"      .hole-clear  {{ fill: #ffffff; stroke: none; }}\n"
        f"      .title {{ font-family: {font}; font-size: 3.2px; font-weight: 700; fill: {style.text_color}; }}\n"
        f"      .label {{ font-family: {font}; font-size: 2.25px; font-weight: 700; fill: #222222; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .small {{ font-family: {font}; font-size: 1.95px; fill: {style.muted_text_color}; }}\n"
        f"      .tiny  {{ font-family: {font}; font-size: 1.7px; fill: #444444; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .tiny-halo {{ font-family: {font}; font-size: 1.7px; fill: #222222; stroke: #ffffff; stroke-width: 0.65; stroke-linejoin: round; paint-order: stroke; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .dim   {{ font-family: {font}; font-size: 1.9px; fill: {style.muted_text_color}; text-anchor: middle; }}"
    )


def _stroke_valley(x1: float, y1: float, x2: float, y2: float) -> list[str]:
    return [line(x1, y1, x2, y2, "valley-halo"), line(x1, y1, x2, y2, "valley")]


def _draw_pin_cross(cx: float, cy: float, half: float = 1.6) -> list[str]:
    return [
        line(cx - half, cy, cx + half, cy, "pin-halo"),
        line(cx, cy - half, cx, cy + half, "pin-halo"),
        line(cx - half, cy, cx + half, cy, "pin-cross"),
        line(cx, cy - half, cx, cy + half, "pin-cross"),
    ]


def _collect_panel_and_tab_clips(
    keycap: PleatKeycapNet,
    housing: PleatHousingNet,
) -> tuple[
    list[tuple[str, PanelPlacement]],
    dict[tuple[str, int | None, str | None], str],
    list[tuple[str, tuple[tuple[float, float], ...]]],
    dict[str, str],
]:
    all_panels: list[tuple[str, PanelPlacement]] = []
    clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for idx, p in enumerate(keycap.panels):
        cid = f"kc-clip-{idx}"
        all_panels.append((cid, p))
        clip_map[(p.part, p.index, p.side)] = cid
    for idx, p in enumerate(housing.panels):
        cid = f"hs-clip-{idx}"
        all_panels.append((cid, p))
        clip_map[(p.part, p.index, p.side)] = cid

    tab_clips: list[tuple[str, tuple[tuple[float, float], ...]]] = []
    tab_clip_map: dict[str, str] = {}
    for idx, t in enumerate(housing.tabs):
        cid = f"hs-tab-clip-{idx}"
        tab_clips.append((cid, t.points))
        tab_clip_map[t.code] = cid
    return all_panels, clip_map, tab_clips, tab_clip_map


def _render_keycap_layer(
    kc: PleatKeycapNet,
    skin: PleatClickerSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
    origin_y: float = _KEYCAP_ORIGIN[1],
    caption_offset: float = 4.0,
    force_tab_labels: bool = False,
    caption_text: str = "키캡과 주름 다리 4개",
) -> str:
    art: list[str] = []
    for p in kc.panels:
        cid = clip_map[(p.part, p.index, p.side)]
        ctx = PanelCtx(part=p.part, width=p.width, height=p.height, bleed=bleed, side=p.side)
        if p.part == "keycap_top":
            frag = skin.paint_keycap_top(ctx)
        elif p.part == "keycap_wall":
            frag = skin.paint_keycap_wall(ctx)
        elif p.part == "pleat_upper":
            frag = skin.paint_pleat_upper(ctx)
        else:
            frag = skin.paint_pleat_lower(ctx)
        if frag:
            art.append(group([frag], transform=p.transform, clip_path=cid))

    tabs_bg = [poly(t.points, "glue") for t in kc.tabs]
    lines: list[str] = []
    for a, b in kc.fold_segments:
        lines.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
    for a, b in kc.valley_segments:
        lines.extend(_stroke_valley(a[0], a[1], b[0], b[1]))
    lines.extend(stroke_path(path_d(kc.outer_contour, closed=True), "cut"))

    guides: list[str] = []
    if style.show_guides_on_art or force_tab_labels:
        for t in kc.tabs:
            guides.append(text(t.label_pos[0], t.label_pos[1], t.label, "tiny"))
    caption = text(kc.top_x + kc.top_size / 2.0, origin_y - caption_offset, caption_text, "label")
    return group([*art, *tabs_bg, *lines, *guides, caption], gid="pleat-keycap")


def _render_housing_layer(
    spec: PleatClickerSpec,
    hs: PleatHousingNet,
    skin: PleatClickerSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
    tab_clip_map: dict[str, str],
    origin_y: float = _HOUSING_ORIGIN[1],
    caption_offset: float = 4.0,
) -> str:
    art: list[str] = []
    local_hole_xy = spec.housing.rim_mm
    for p in hs.panels:
        cid = clip_map[(p.part, p.index, p.side)]
        if p.part == "housing_top":
            frag = skin.paint_housing_top(
                HousingTopCtx(
                    width=p.width,
                    height=p.height,
                    bleed=bleed,
                    hole_x=local_hole_xy,
                    hole_y=local_hole_xy,
                    hole_size=hs.hole_size,
                )
            )
        elif p.part == "housing_wall":
            frag = skin.paint_housing_wall(
                PanelCtx(part="housing_wall", width=p.width, height=p.height, bleed=bleed, side=p.side)
            )
        else:
            frag = skin.paint_housing_bottom(
                PanelCtx(part="housing_bottom", width=p.width, height=p.height, bleed=bleed)
            )
        if frag:
            art.append(group([frag], transform=p.transform, clip_path=cid))

    # Housing tabs wrap OUTSIDE walls so the interior stays completely flush with zero leg interference.
    # Keep clip_path on the outer <g> because t.points are already in page coordinates.
    tabs_bg: list[str] = []
    for t in hs.tabs:
        tx0, ty0, tx1, ty1 = bbox(t.points)
        tw, th = tx1 - tx0, ty1 - ty0
        tab_frag = skin.paint_housing_tab(PanelCtx(part="housing_tab", width=tw, height=th, bleed=bleed))
        if tab_frag:
            tabs_bg.append(
                group(
                    [group([tab_frag], transform=f"translate({fmt(tx0)} {fmt(ty0)})")],
                    clip_path=tab_clip_map[t.code],
                )
            )
        else:
            tabs_bg.append(poly(t.points, "hole-clear"))

    inset = min(bleed, hs.hole_size * 0.25)
    hole_mask = rect(
        hs.hole_x + inset,
        hs.hole_y + inset,
        hs.hole_size - 2.0 * inset,
        hs.hole_size - 2.0 * inset,
        "hole-clear",
    )
    bottom_hole_elems: list[str] = []
    bottom_hole_cut: list[str] = []
    if hs.bottom_hole_size > 0.0:
        b_inset = min(bleed, hs.bottom_hole_size * 0.25)
        bottom_hole_elems.append(
            rect(
                hs.bottom_hole_x + b_inset,
                hs.bottom_hole_y + b_inset,
                hs.bottom_hole_size - 2.0 * b_inset,
                hs.bottom_hole_size - 2.0 * b_inset,
                "hole-clear",
            )
        )
        bottom_hole_cut.extend(
            stroke_rect(hs.bottom_hole_x, hs.bottom_hole_y, hs.bottom_hole_size, hs.bottom_hole_size, "cut")
        )

    lines: list[str] = []
    for a, b in hs.fold_segments:
        lines.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
    lines.extend(stroke_rect(hs.hole_x, hs.hole_y, hs.hole_size, hs.hole_size, "cut"))
    lines.extend(bottom_hole_cut)
    lines.extend(stroke_path(path_d(hs.outer_contour, closed=True), "cut"))

    pins: list[str] = []
    guides: list[str] = []
    if spec.wall_wing is not None:
        # Only 2 small outer-wall marks per wall (8 total) to minimize visible marks on finished sides.
        for mx, my in hs.wall_pin_marks:
            pins.extend(_draw_pin_cross(mx, my, half=0.8))
        # W1..W4 edge labels sit on the bottom rim aligned with each wall hinge.
        rim_off = (hs.size - hs.bottom_hole_size) / 4.0
        bcx, bcy = hs.guide_center
        guides.append(
            text(
                hs.bottom_x + rim_off,
                bcy,
                "W1(뒷)",
                "tiny-halo",
                transform=f"rotate(-90 {fmt(hs.bottom_x + rim_off)} {fmt(bcy)})",
            )
        )
        guides.append(text(bcx, hs.bottom_y + hs.size - rim_off, "W2(오른)", "tiny-halo"))
        guides.append(
            text(
                hs.bottom_x + hs.size - rim_off,
                bcy,
                "W3(앞)",
                "tiny-halo",
                transform=f"rotate(90 {fmt(hs.bottom_x + hs.size - rim_off)} {fmt(bcy)})",
            )
        )
        guides.append(text(bcx, hs.bottom_y + rim_off, "W4(왼)", "tiny-halo"))
        guides.append(text(bcx, bcy - 1.6, "바닥 구멍", "tiny"))
        guides.append(text(bcx, bcy + 1.8, "(조립·복구용)", "tiny"))
    else:
        # Always draw the 4 pin-prick corner crosses on the outer floor so users can transfer them inside.
        gx0 = hs.guide_center[0] - hs.guide_size / 2.0
        gy0 = hs.guide_center[1] - hs.guide_size / 2.0
        gx1 = gx0 + hs.guide_size
        gy1 = gy0 + hs.guide_size
        for cx, cy in ((gx0, gy0), (gx1, gy0), (gx0, gy1), (gx1, gy1)):
            pins.extend(_draw_pin_cross(cx, cy))

        if style.show_guides_on_art:
            guides.append(rect(gx0, gy0, hs.guide_size, hs.guide_size, "guide"))
            guides.append(
                text(
                    hs.guide_center[0],
                    hs.guide_center[1],
                    f"키캡 부착 위치 ({hs.guide_size:g}×{hs.guide_size:g})",
                    "tiny",
                )
            )
            guides.append(text(hs.guide_center[0], hs.guide_center[1] + 4.0, "십자 4곳 바늘 표시", "tiny"))
        else:
            guides.append(text(hs.guide_center[0], hs.guide_center[1], "십자 4곳→바늘로 안쪽 표시", "tiny-halo"))

    if style.show_guides_on_art:
        for t in hs.tabs:
            lbl = f"{t.label} (뒷면)" if t.code in ("L-W", "L-E") else f"{t.label}(뒷)"
            guides.append(text(t.label_pos[0], t.label_pos[1], lbl, "tiny"))

    caption = text(hs.bottom_x + hs.size / 2.0, origin_y - caption_offset, "하우징 (1조각 접기식)", "label")
    return group([*art, *tabs_bg, hole_mask, *bottom_hole_elems, *lines, *pins, *guides, caption], gid="pleat-housing")


def _render_stiffeners_layer(pads: tuple[StiffenerPadNet, ...]) -> str:
    items: list[str] = []
    for pad_net in pads:
        cx = pad_net.x + pad_net.size / 2.0
        cy = pad_net.y + pad_net.size / 2.0
        items.extend(stroke_rect(pad_net.x, pad_net.y, pad_net.size, pad_net.size, "cut"))
        items.append(text(cx, cy - 2.6, f"덧댐판 #{pad_net.index + 1}", "tiny"))
        items.append(text(cx, cy + 1.0, f"{pad_net.size:g}×{pad_net.size:g}", "tiny"))
        if pad_net.rotate_90:
            items.append(text(cx, cy + 4.4, "90° 돌려 붙이기", "tiny"))
    return group(items, gid="pleat-stiffeners")


def _render_zigzag_springs_layer(
    strips: tuple[PleatZigzagStripNet, ...],
    skin: PleatClickerSkin,
) -> str:
    if not strips:
        return ""
    art: list[str] = []
    glue_bgs: list[str] = []
    lines: list[str] = []
    labels: list[str] = []
    for s in strips:
        frag = skin.paint_spring_strip(PanelCtx(part="spring_strip", width=s.length, height=s.width, bleed=0.0))
        if frag:
            art.append(group([frag], transform=f"translate({fmt(s.x)} {fmt(s.y)})"))
        # Cell 0 (bottom floor/tabs) and final cell (top stiffener) take glue on hatched face.
        glue_bgs.append(rect(s.x, s.y, s.pitch, s.width, "glue"))
        glue_bgs.append(rect(s.x + (s.cells - 1) * s.pitch, s.y, s.pitch, s.width, "glue"))
        for a, b in s.mountain_segments:
            lines.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
        for a, b in s.valley_segments:
            lines.extend(_stroke_valley(a[0], a[1], b[0], b[1]))
        labels.append(text(s.x + s.pitch / 2.0, s.y + s.width / 2.0 - 1.8, s.name, "tiny"))
        labels.append(text(s.x + s.pitch / 2.0, s.y + s.width / 2.0 + 1.8, "바닥·탭", "tiny"))
        labels.append(text(s.x + (s.cells - 0.5) * s.pitch, s.y + s.width / 2.0 - 1.8, "끝 칸", "tiny"))
        labels.append(text(s.x + (s.cells - 0.5) * s.pitch, s.y + s.width / 2.0 + 1.8, "윗면", "tiny"))

    top_y = strips[0].y
    total_w = strips[0].length
    total_h = sum(s.width for s in strips)
    # Single shared horizontal cut line between stacked strips (zero gap).
    for s in strips[1:]:
        lines.extend(stroke_line(s.x, s.y, s.x + s.length, s.y, "cut"))
    lines.extend(stroke_rect(strips[0].x, top_y, total_w, total_h, "cut"))
    labels.append(
        text(
            strips[0].x + total_w / 2.0,
            top_y - 2.2,
            f"지그재그 연장 띠 2개 ({strips[0].width:g}×{strips[0].pitch:g}mm×{strips[0].cells}칸 · 공유 칼선)",
            "tiny",
        )
    )
    return group([*art, *glue_bgs, *lines, *labels], gid="pleat-zigzag-springs")


def _draw_spring_diagram(x: float, y: float, w: float, h: float, spec: PleatClickerSpec) -> str:
    sp = spec.spring
    if sp is None:
        return ""
    items: list[str] = [
        rect(x, y, w, h, "guide"),
        text(x + w / 2.0, y + 3.8, "옆면 단면도 (뒤·앞 절반 배치와 간격)", "tiny"),
    ]
    # 26mm floor span drawn across 78mm horizontally, scaled from spec.
    scale = 78.0 / spec.keycap.width_mm
    fl_x0 = x + (w - 78.0) / 2.0
    fl_x1 = fl_x0 + 78.0
    fl_y = y + h - 8.8
    top_y = y + 10.2
    items.append(line(fl_x0, fl_y, fl_x1, fl_y, "cut"))
    items.append(line(fl_x0, top_y, fl_x0, fl_y, "guide"))
    items.append(line(fl_x1, top_y, fl_x1, fl_y, "guide"))
    items.append(rect(fl_x0, top_y - 2.2, 78.0, 2.2, "cut"))
    st = spec.stiffener
    zy1 = top_y + 0.5
    if st is not None:
        st_w = st.size_mm * scale
        st_x = fl_x0 + (78.0 - st_w) / 2.0
        st_t = st.count * spec.paper.thickness_mm
        items.append(rect(st_x, top_y, st_w, 2.2, "glue"))
        items.append(text(x + w / 2.0, top_y - 3.6, f"키캡 윗면 + 덧댐판 {st.count}장 ({st_t:g}mm)", "tiny"))
        zy1 = top_y + 2.7
    else:
        items.append(text(x + w / 2.0, top_y - 3.6, "키캡 윗면", "tiny"))

    center_gap = max(0.0, spec.keycap.width_mm - 2.0 * sp.cell_pitch_mm - 2.0)
    wall_gap = max(0.0, (spec.keycap.width_mm - 2.0 * sp.cell_pitch_mm - center_gap) / 2.0)
    e1_x0 = fl_x0 + wall_gap * scale
    e1_x1 = e1_x0 + sp.cell_pitch_mm * scale
    e2_x1 = fl_x1 - wall_gap * scale
    e2_x0 = e2_x1 - sp.cell_pitch_mm * scale
    zy0 = fl_y - 0.5
    steps = 6
    dy = (zy0 - zy1) / steps
    pts1 = [(e1_x0, zy0), (e1_x1, zy0)]
    pts2 = [(e2_x1, zy0), (e2_x0, zy0)]
    for i in range(1, steps):
        yy = zy0 - i * dy
        pts1.append((e1_x0 if i % 2 == 1 else e1_x1, yy))
        pts2.append((e2_x1 if i % 2 == 1 else e2_x0, yy))
    pts1.extend([(e1_x1, zy1), (e1_x0, zy1)])
    pts2.extend([(e2_x0, zy1), (e2_x1, zy1)])
    items.append(f'<path d="{path_d(pts1, closed=False)}" class="cut"/>')
    items.append(f'<path d="{path_d(pts2, closed=False)}" class="cut"/>')
    items.append(text((e1_x0 + e1_x1) / 2.0, fl_y + 3.0, "E1 (뒤·F1)", "tiny"))
    items.append(text((e2_x0 + e2_x1) / 2.0, fl_y + 3.0, "E2 (앞·F3)", "tiny"))
    items.append(text(x + w / 2.0, (zy0 + zy1) / 2.0, f"{center_gap:g}mm", "tiny"))
    items.append(text(fl_x0 - 5.5, (zy0 + zy1) / 2.0, f"{wall_gap:g}mm", "tiny"))
    items.append(text(fl_x1 + 5.5, (zy0 + zy1) / 2.0, f"{wall_gap:g}mm", "tiny"))
    items.append(text(x + w / 2.0, y + h - 2.0, "솜 없이 사용 · 자연 높이 약 30~32mm 확인", "tiny"))
    return group(items, gid="spring-diagram")


def _draw_legend_and_steps(x: float, y: float, spec: PleatClickerSpec) -> str:
    k = spec.keycap
    items: list[str] = [
        line(x, y, x + 8.5, y, "cut"),
        text(x + 10.5, y + 0.7, "실선: 자르는 선", "small"),
        line(x + 36, y, x + 44.5, y, "fold"),
        text(x + 46.5, y + 0.7, "점선: 산접기(인쇄면이 바깥)", "small"),
        line(x + 86, y, x + 94.5, y, "valley"),
        text(x + 96.5, y + 0.7, "일점쇄선: 골접기(인쇄면이 안쪽)", "small"),
        rect(x + 142, y - 1.5, 8.5, 3.0, "glue"),
        rect(x + 142, y - 1.5, 8.5, 3.0, "guide"),
        text(x + 152.5, y + 0.7, "빗금: 풀칠 면(빗금 쪽)", "small"),
        text(
            x,
            y + 7.0,
            "1. 모든 접는 선을 먼저 눌러 자국을 낸 뒤 바깥선과 뚜껑의 네모 구멍을 오립니다(다리 4개는 직선 벽 아래 모서리가 트여 있어야 합니다).",
            "small",
        ),
        text(
            x,
            y + 12.2,
            "2. 키캡 위쪽 벽 모서리 탭 4개를 안쪽에 붙여 캡을 조립하고, 다리 4개는 골접기→산접기(무릎)→산접기(발목) 순으로 접습니다.",
            "small",
        ),
        text(
            x,
            y + 17.4,
            f"3. 하우징 벽은 접지 않은 채 바닥 바깥면 십자 4곳을 바늘로 찔러 안쪽에 찍고 연필로 이어 {k.width_mm:g}×{k.width_mm:g}mm 기준선을 그립니다.",
            "small",
        ),
        text(
            x,
            y + 22.6,
            "4. 키캡 그림의 위쪽이 뒷벽(뚜껑과 이어진 벽)을 향하게 맞추고, 바닥 탭 3개를 기준선에 붙입니다(4번째 탭은 양면테이프 권장).",
            "small",
        ),
        text(
            x,
            y + 27.8,
            f"5. 솜을 한 덩어리로 뭉쳐 윗면까지 채운 뒤 4번째 탭을 접어 손으로 바닥에 누른 채 높이를 확인합니다(약 {k.rest_top_height_mm:g}mm 적당, 다리가 일자로 펴지면 덜어 냄).",
            "small",
        ),
        text(
            x,
            y + 33.0,
            "6. 높이가 맞으면 4번째 탭을 붙여 닫고, 외벽 4개를 올려 접은 뒤 모서리 날개 4개의 인쇄되지 않은 뒷면에 풀칠해 앞·뒷벽 바깥면(인쇄면)에 붙입니다.",
            "small",
        ),
        text(
            x,
            y + 38.2,
            "7. 키캡을 눌러 낮춘 채 뚜껑을 닫고, 뚜껑 날개 3개의 인쇄되지 않은 뒷면에 풀칠해 외벽 바깥면(인쇄면)에 눌러 붙입니다(안쪽 간섭 방지).",
            "small",
        ),
        text(
            x,
            y + 44.0,
            f"주의: 솜을 조각내어 넣으면 다리 사이 틈으로 빠지거나 무릎 접힘에 끼일 수 있습니다(목표 누름 {k.travel_mm:g}mm, 상자 높이 {spec.housing.height_mm:g}mm).",
            "small",
        ),
    ]
    return group(items, gid="legend-and-steps")


def _draw_spring_legend_and_steps(x: float, y: float, spec: PleatClickerSpec) -> str:
    k = spec.keycap
    items: list[str] = [
        line(x, y, x + 8.0, y, "cut"),
        text(x + 9.5, y + 0.6, "실선: 자르는 선", "small"),
        line(x + 33, y, x + 41.0, y, "fold"),
        text(x + 42.5, y + 0.6, "점선: 산접기(인쇄면 바깥)", "small"),
        line(x + 79, y, x + 87.0, y, "valley"),
        text(x + 88.5, y + 0.6, "일점쇄선: 골접기(인쇄면 안쪽)", "small"),
        rect(x + 132, y - 1.4, 8.0, 2.8, "glue"),
        rect(x + 132, y - 1.4, 8.0, 2.8, "guide"),
        text(x + 142.0, y + 0.6, "빗금: 풀칠 면(빗금 쪽)", "small"),
        text(
            x,
            y + 4.8,
            "1. 접는 선을 눌러 자국을 낸 뒤 바깥선·구멍·덧댐판·띠 2개를 오립니다(E1·E2 사이 공유 칼선은 한 번만 자르기).",
            "small",
        ),
        text(
            x,
            y + 9.2,
            "2. 키캡 K 탭을 붙여 조립하고 다리는 골접기→산접기(무릎)→산접기(발목) 순으로 접은 뒤, 윗면 안쪽에 덧댐판 4장을 전면 풀칠로 붙입니다(2장은 90° 회전).",
            "small",
        ),
        text(
            x,
            y + 13.6,
            "3. E1·E2를 산→골→산 순으로 교대 접어 놓았을 때 높이 약 30~32mm인지 맞춥니다(높으면 더 누르고 낮으면 살짝 폄).",
            "small",
        ),
        text(
            x,
            y + 18.0,
            "4. E1(그림 위쪽 절반)·E2(아래쪽 절반) '윗면' 칸을 덧댐판에 붙이고, F1은 E1·F3은 E2 '바닥·탭' 칸에 빗금 없는 안쪽 면으로 붙인 뒤 F2·F4도 두 칸에 걸쳐 붙입니다.",
            "small",
        ),
        text(
            x,
            y + 22.4,
            f"5. 바닥 십자 4곳을 바늘로 찔러 안쪽에 {k.width_mm:g}×{k.width_mm:g} 기준선을 그린 뒤 솜 없이 밑면 빗금 면을 붙이고, 키캡을 눌러 낮춘 채 뚜껑을 닫아 외벽·뚜껑 날개를 뒷면 풀칠로 감쌉니다.",
            "small",
        ),
    ]
    return group(items, gid="legend-and-steps")


def _draw_wall_wing_diagram(x: float, y: float, w: float, h: float, spec: PleatClickerSpec) -> str:
    ww = spec.wall_wing
    if ww is None:
        return ""
    k = spec.keycap
    hs = spec.housing
    scale = 0.78
    cx = x + w / 2.0
    floor_y = y + h - 7.0

    def px(mm: float) -> float:
        return cx + mm * scale

    def py(mm: float) -> float:
        return floor_y - mm * scale

    hw = hs.width_mm / 2.0
    hh = hs.height_mm
    hole_half = hs.hole_mm / 2.0
    kw = k.width_mm / 2.0
    sh_y = k.rest_shoulder_height_mm
    top_y = sh_y + k.upper_wall_mm
    ay = ww.anchor_height_mm
    glue_bottom = ay - k.floor_tab_depth_mm
    seg = k.pleat_segment_mm
    knee = spec.wall_wing_knee_pos_mm(sh_y)
    if knee is None:
        return ""
    kx, ky = knee

    items: list[str] = [
        rect(x, y, w, h, "guide"),
        text(cx, y + 3.0, "옆면 단면도 (파란 실선=날개 · 주황=테이프 · 분홍=풀칠)", "tiny"),
    ]
    # Housing outline with centered bottom access hole gap
    hx_l, hx_r = px(-hw), px(hw)
    hy_t, hy_b = py(hh), py(0.0)
    bh = ww.bottom_hole_mm / 2.0
    items.append(
        f'<path d="{path_d(((px(-hole_half), hy_t), (hx_l, hy_t), (hx_l, hy_b)), closed=False)}" class="cut"/>'
    )
    items.append(
        f'<path d="{path_d(((px(hole_half), hy_t), (hx_r, hy_t), (hx_r, hy_b)), closed=False)}" class="cut"/>'
    )
    items.append(line(hx_l, hy_b, px(-bh), hy_b, "cut"))
    items.append(line(px(bh), hy_b, hx_r, hy_b, "cut"))
    items.append(line(px(-bh), hy_b, px(bh), hy_b, "guide"))
    items.append(text(cx, hy_b + 3.0, f"바닥 구멍 {ww.bottom_hole_mm:g}mm", "tiny"))

    # Solid pink glue strips on both inner walls (legible even at narrow width)
    glue_w = 1.6
    items.append(rect(hx_l + 0.3, py(ay), glue_w, py(glue_bottom) - py(ay), "diag-glue"))
    items.append(rect(hx_r - 0.3 - glue_w, py(ay), glue_w, py(glue_bottom) - py(ay), "diag-glue"))

    # Keycap + upward-Λ wing polyline (dedicated solid style so it is not read as a fold line)
    l_ax, r_ax = hx_l + 2.0, hx_r - 2.0
    wing_pts = (
        (l_ax, py(glue_bottom)),
        (l_ax, py(ay)),
        (px(-kx), py(ky)),
        (px(-kw), py(sh_y)),
        (px(-kw), py(top_y)),
        (px(kw), py(top_y)),
        (px(kw), py(sh_y)),
        (px(kx), py(ky)),
        (r_ax, py(ay)),
        (r_ax, py(glue_bottom)),
    )
    items.append(f'<path d="{path_d(wing_pts, closed=False)}" class="diag-wing"/>')
    # Tape indicator above both Λ knee ridges (dedicated amber highlight)
    for sgn in (-1.0, 1.0):
        t_x1 = px(sgn * (kx + (hw - kx) * 0.55))
        t_y1 = py(ky + (ay - ky) * 0.55 + 0.9)
        t_xm = px(sgn * kx)
        t_ym = py(ky + 0.9)
        t_x2 = px(sgn * (kx + (kw - kx) * 0.55))
        t_y2 = py(ky + (sh_y - ky) * 0.55 + 0.9)
        items.append(
            f'<path d="{path_d(((t_x1, t_y1), (t_xm, t_ym), (t_x2, t_y2)), closed=False)}" class="diag-tape"/>'
        )

    items.append(text(cx, py(sh_y + k.upper_wall_mm / 2.0), f"{k.width_mm:g}×{k.upper_wall_mm:g}", "tiny"))
    items.append(text(px(-hw) - 5.2, py((ay + glue_bottom) / 2.0), f"풀칠{k.floor_tab_depth_mm:g}", "tiny"))
    if glue_bottom > 1e-6:
        items.append(text(px(-hw) - 5.2, py(glue_bottom / 2.0), f"여유{glue_bottom:g}", "tiny"))
    items.append(text(px(hw) + 5.2, py(ay), f"높이{ay:g}", "tiny"))
    items.append(text(cx, py(ay / 2.0), f"날개 {seg:g}+{seg:g}mm", "tiny"))
    # Leader callout outside the right housing wall so "테이프" never touches wall lines.
    items.append(
        f'<path d="{path_d(((px(kx), py(ky + 1.2)), (px(hw) + 2.0, py(16.5))), closed=False)}" class="guide"/>'
    )
    items.append(text(px(hw) + 6.0, py(16.5), "테이프", "tiny"))
    return group(items, gid="wall-wing-diagram")


def _draw_wall_wing_legend_and_steps(x: float, y: float, spec: PleatClickerSpec) -> str:
    ww = spec.wall_wing
    assert ww is not None
    k = spec.keycap
    floor_gap = ww.anchor_height_mm - k.floor_tab_depth_mm
    glue_range = "바닥 접는 선까지" if floor_gap <= 1e-6 else f"바닥에서 {floor_gap:g}mm 위"
    step_5 = (
        "5. 모서리 탭을 붙이기 전 벽을 하나씩 기울여 W1~W4 아랫변은 바닥 모서리에, 접는 선 양 끝은 표시 2곳에 맞춰 빗금 면을 붙입니다."
        if floor_gap <= 1e-6
        else "5. 모서리 탭을 붙이기 전 벽을 하나씩 기울여 W1~W4 빗금 면을 표시선에 붙입니다."
    )
    hole_step = (
        f"뚜껑({spec.housing.hole_mm:g}×{spec.housing.hole_mm:g})과 "
        f"바닥({ww.bottom_hole_mm:g}×{ww.bottom_hole_mm:g}) 구멍"
    )
    items: list[str] = [
        line(x, y, x + 8.0, y, "cut"),
        text(x + 9.5, y + 0.6, "실선: 자르는 선", "small"),
        line(x + 33, y, x + 41.0, y, "fold"),
        text(x + 42.5, y + 0.6, "점선: 산접기(인쇄면 바깥)", "small"),
        line(x + 79, y, x + 87.0, y, "valley"),
        text(x + 88.5, y + 0.6, "일점쇄선: 골접기(인쇄면 안쪽)", "small"),
        rect(x + 132, y - 1.4, 8.0, 2.8, "glue"),
        rect(x + 132, y - 1.4, 8.0, 2.8, "guide"),
        text(x + 142.0, y + 0.6, "빗금: 풀칠 면(빗금 쪽)", "small"),
        text(x, y + 6.2, f"1. 모든 접는 선을 눌러 자국을 낸 뒤 바깥선과 {hole_step}을 오립니다.", "small"),
        text(x, y + 11.4, "2. 키캡 K 탭 4개를 안쪽에 붙여 상자를 만들고, 날개 4개를 접습니다.", "small"),
        text(x, y + 16.0, "   (어깨=골접기, 무릎 Λ=산접기, 끝 벽 탭=산접기)", "small"),
        text(x, y + 21.2, "3. 날개를 Λ로 접은 채 무릎 윗면 양쪽 약 6mm씩만 테이프를 붙입니다.", "small"),
        text(x, y + 25.8, "   (어깨와 벽 접는 선 위에는 붙이지 않기 · 솜 없이 테이프 탄성 사용)", "small"),
        text(
            x,
            y + 31.0,
            f"4. 외벽 4면의 십자 2곳씩(8곳)을 바늘로 찔러 안쪽에 높이 {ww.anchor_height_mm:g}mm 선을 긋고,",
            "small",
        ),
        text(
            x,
            y + 35.6,
            f"   그 아래 {k.floor_tab_depth_mm:g}mm 구간({glue_range})을 표시합니다.",
            "small",
        ),
        text(
            x,
            y + 40.8,
            step_5,
            "small",
        ),
        text(
            x,
            y + 46.0,
            "6. 모서리 탭 뒷면 풀칠 후 바깥에 붙이고, 키캡을 누른 채 뚜껑 날개를 바깥면에 붙입니다.",
            "small",
        ),
        text(
            x,
            y + 50.6,
            "   (탭을 붙일 때 바닥 구멍으로 안쪽을 받치고, 키캡이 너무 깊이 눌려 걸리면 구멍으로 밀어 올립니다.)",
            "small",
        ),
    ]
    return group(items, gid="legend-and-steps")


def build_sheets(spec: PleatClickerSpec, skin: PleatClickerSkin) -> PleatSheetBundle:
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm

    if spec.wall_wing is not None:
        return _build_wall_wing_sheets(spec, skin, style, bleed)
    if spec.spring is not None or spec.stiffener is not None:
        return _build_spring_sheets(spec, skin, style, bleed)

    keycap = build_pleat_keycap_net(spec, _KEYCAP_ORIGIN[0], _KEYCAP_ORIGIN[1], bleed=bleed)
    housing = build_pleat_housing_net(spec, _HOUSING_ORIGIN[0], _HOUSING_ORIGIN[1], bleed=bleed)
    all_panels, clip_map, tab_clips, tab_clip_map = _collect_panel_and_tab_clips(keycap, housing)

    header = group(
        [
            text(13.0, 14.5, f"{skin.title} — A4 1:1 (배율 100%)", "title"),
            text(
                13.0,
                19.5,
                (
                    f"키캡 {spec.keycap.width_mm:g}×{spec.keycap.width_mm:g}mm · "
                    f"주름 {spec.keycap.pleat_segment_mm:g}×2mm · "
                    f"하우징 {spec.housing.width_mm:g}×{spec.housing.width_mm:g}×{spec.housing.height_mm:g}mm · "
                    f"구멍 {spec.housing.hole_mm:g}mm (유격 {spec.clearance_per_side_mm:g}mm/면)"
                ),
                "small",
            ),
        ],
        gid="header",
    )

    ruler_len = spec.print.ruler_mm
    reserved: tuple[tuple[str, BBox], ...] = (
        ("header", (12.0, 10.0, 285.0, 22.0)),
        ("legend and steps", (12.0, 142.0, 206.0, 194.0)),
        ("horizontal ruler", (_H_RULER_POS[0] - 2.0, 174.0, _H_RULER_POS[0] + ruler_len + 10.0, 187.0)),
        ("vertical ruler", (275.0, _V_RULER_POS[1] - 4.0, 288.0, _V_RULER_POS[1] + ruler_len + 3.0)),
    )

    svg = wrap_svg(
        spec.page.width_mm,
        spec.page.height_mm,
        f"{skin.title} (A4 1:1)",
        _make_defs(style, all_panels, tab_clips),
        [
            header,
            _render_keycap_layer(keycap, skin, style, bleed, clip_map),
            _render_housing_layer(spec, housing, skin, style, bleed, clip_map, tab_clip_map),
            _draw_legend_and_steps(_LEGEND_POS[0], _LEGEND_POS[1], spec),
            draw_ruler(_H_RULER_POS[0], _H_RULER_POS[1], spec.print.ruler_mm),
            draw_ruler(_V_RULER_POS[0], _V_RULER_POS[1], spec.print.ruler_mm, vertical=True),
        ],
        _make_css(style, spec),
    )
    return PleatSheetBundle(
        pages_svg=(svg,),
        keycap=keycap,
        housing=housing,
        reserved=reserved,
        bleed_mm=bleed,
    )


def _build_spring_sheets(
    spec: PleatClickerSpec,
    skin: PleatClickerSkin,
    style: ThemeStyle,
    bleed: float,
) -> PleatSheetBundle:
    keycap = build_pleat_keycap_net(spec, _SP_KEYCAP_ORIGIN[0], _SP_KEYCAP_ORIGIN[1], bleed=bleed)
    housing = build_pleat_housing_net(spec, _SP_HOUSING_ORIGIN[0], _SP_HOUSING_ORIGIN[1], bleed=bleed)
    stiffeners = build_stiffener_pads(spec, _SP_KEYCAP_ORIGIN[0], _SP_KEYCAP_ORIGIN[1])
    springs = build_zigzag_spring_pair(spec, _SP_SPRING_ORIGIN[0], _SP_SPRING_ORIGIN[1])
    all_panels, clip_map, tab_clips, tab_clip_map = _collect_panel_and_tab_clips(keycap, housing)

    sp = spec.spring
    st = spec.stiffener
    parts_note = f"키캡 {spec.keycap.width_mm:g}×{spec.keycap.width_mm:g} · 주름 {spec.keycap.pleat_segment_mm:g}×2"
    if sp is not None:
        parts_note += f" · 지그재그 {sp.width_mm:g}×{sp.cell_pitch_mm:g}×{sp.cells}칸×{sp.count}"
    if st is not None:
        parts_note += f" · 덧댐판 {st.size_mm:g}×{st.count}"
    parts_note += f" · 하우징 {spec.housing.width_mm:g}×{spec.housing.width_mm:g}×{spec.housing.height_mm:g}"

    header = group(
        [
            text(13.0, 11.8, f"{skin.title} — A4 1:1 (배율 100%)", "title"),
            text(120.0, 11.8, parts_note, "small"),
        ],
        gid="header",
    )

    ruler_len = spec.print.ruler_mm
    diag_box = (154.0, 130.0, 266.0, 174.0)
    reserved: tuple[tuple[str, BBox], ...] = (
        ("header", (12.0, 8.5, 285.0, 14.5)),
        ("spring diagram", diag_box),
        ("legend and steps", (12.0, 176.5, 206.0, 201.8)),
        ("horizontal ruler", (_SP_H_RULER_POS[0] - 2.0, 184.0, _SP_H_RULER_POS[0] + ruler_len + 10.0, 197.0)),
        ("vertical ruler", (275.0, _SP_V_RULER_POS[1] - 4.0, 288.0, _SP_V_RULER_POS[1] + ruler_len + 3.0)),
    )

    svg = wrap_svg(
        spec.page.width_mm,
        spec.page.height_mm,
        f"{skin.title} (A4 1:1)",
        _make_defs(style, all_panels, tab_clips),
        [
            header,
            _render_keycap_layer(
                keycap,
                skin,
                style,
                bleed,
                clip_map,
                origin_y=_SP_KEYCAP_ORIGIN[1],
                caption_offset=2.4,
                force_tab_labels=True,
            ),
            _render_housing_layer(
                spec,
                housing,
                skin,
                style,
                bleed,
                clip_map,
                tab_clip_map,
                origin_y=_SP_HOUSING_ORIGIN[1],
                caption_offset=2.4,
            ),
            _render_stiffeners_layer(stiffeners),
            _render_zigzag_springs_layer(springs, skin),
            _draw_spring_diagram(diag_box[0], diag_box[1], diag_box[2] - diag_box[0], diag_box[3] - diag_box[1], spec),
            _draw_spring_legend_and_steps(13.0, _SP_LEGEND_Y, spec),
            draw_ruler(_SP_H_RULER_POS[0], _SP_H_RULER_POS[1], ruler_len),
            draw_ruler(_SP_V_RULER_POS[0], _SP_V_RULER_POS[1], ruler_len, vertical=True),
        ],
        _make_css(style, spec),
    )
    return PleatSheetBundle(
        pages_svg=(svg,),
        keycap=keycap,
        housing=housing,
        reserved=reserved,
        bleed_mm=bleed,
        stiffeners=stiffeners,
        springs=springs,
    )


def _build_wall_wing_sheets(
    spec: PleatClickerSpec,
    skin: PleatClickerSkin,
    style: ThemeStyle,
    bleed: float,
) -> PleatSheetBundle:
    ww = spec.wall_wing
    assert ww is not None
    keycap = build_pleat_keycap_net(spec, _KEYCAP_ORIGIN[0], _KEYCAP_ORIGIN[1], bleed=bleed)
    housing = build_pleat_housing_net(spec, _HOUSING_ORIGIN[0], _HOUSING_ORIGIN[1], bleed=bleed)
    all_panels, clip_map, tab_clips, tab_clip_map = _collect_panel_and_tab_clips(keycap, housing)

    header = group(
        [
            text(13.0, 14.5, f"{skin.title} — A4 1:1 (배율 100%)", "title"),
            text(
                13.0,
                19.5,
                (
                    f"키캡 {spec.keycap.width_mm:g}×{spec.keycap.width_mm:g}mm · "
                    f"상향 Λ 날개 {spec.keycap.pleat_segment_mm:g}×2mm · "
                    f"높이 {ww.anchor_height_mm:g}mm 아래 풀칠 {spec.keycap.floor_tab_depth_mm:g}mm · "
                    f"하우징 {spec.housing.width_mm:g}×{spec.housing.width_mm:g}×{spec.housing.height_mm:g}mm · "
                    f"바닥 구멍 {ww.bottom_hole_mm:g}mm"
                ),
                "small",
            ),
        ],
        gid="header",
    )

    ruler_len = spec.print.ruler_mm
    dx0, dy0, dx1, dy1 = _WW_DIAG_BOX
    reserved: tuple[tuple[str, BBox], ...] = (
        ("header", (12.0, 10.0, 285.0, 22.0)),
        ("wall-wing diagram", _WW_DIAG_BOX),
        ("legend and steps", (12.0, 138.0, 192.0, 195.0)),
        ("horizontal ruler", (_WW_H_RULER_POS[0] - 2.0, 179.0, _WW_H_RULER_POS[0] + ruler_len + 10.0, 192.0)),
        ("vertical ruler", (275.0, _WW_V_RULER_POS[1] - 4.0, 288.0, _WW_V_RULER_POS[1] + ruler_len + 3.0)),
    )

    svg = wrap_svg(
        spec.page.width_mm,
        spec.page.height_mm,
        f"{skin.title} (A4 1:1)",
        _make_defs(style, all_panels, tab_clips),
        [
            header,
            _render_keycap_layer(
                keycap,
                skin,
                style,
                bleed,
                clip_map,
                force_tab_labels=True,
                caption_text="키캡과 벽면 날개 4개 (상향 Λ)",
            ),
            _render_housing_layer(spec, housing, skin, style, bleed, clip_map, tab_clip_map),
            _draw_wall_wing_diagram(dx0, dy0, dx1 - dx0, dy1 - dy0, spec),
            _draw_wall_wing_legend_and_steps(_WW_LEGEND_POS[0], _WW_LEGEND_POS[1], spec),
            draw_ruler(_WW_H_RULER_POS[0], _WW_H_RULER_POS[1], ruler_len),
            draw_ruler(_WW_V_RULER_POS[0], _WW_V_RULER_POS[1], ruler_len, vertical=True),
        ],
        _make_css(style, spec),
    )
    return PleatSheetBundle(
        pages_svg=(svg,),
        keycap=keycap,
        housing=housing,
        reserved=reserved,
        bleed_mm=bleed,
    )
