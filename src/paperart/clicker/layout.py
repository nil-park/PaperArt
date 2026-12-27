"""A4 landscape 1-sheet layout engine for the 1-key wall-wing clicker."""

from __future__ import annotations

from dataclasses import dataclass

from ..guides import draw_ruler, stroke_line, stroke_path, stroke_rect
from ..net import BBox, PanelPlacement, bbox
from ..presets import ThemeStyle
from ..svg import fmt, group, line, path_d, poly, rect, text, wrap_svg
from .designs.base import ClickerSkin, HousingTopCtx, PanelCtx
from .geometry import HousingNet, KeycapNet, build_housing_net, build_keycap_net
from .spec import ClickerSpec

_KEYCAP_ORIGIN = (13.0, 30.0)
_HOUSING_ORIGIN = (132.0, 37.0)
_DIAG_BOX: BBox = (196.0, 134.0, 271.0, 174.0)
_LEGEND_POS = (13.0, 141.0)
_H_RULER_POS = (210.0, 184.0)
_V_RULER_POS = (280.0, 144.0)


@dataclass(frozen=True)
class SheetBundle:
    pages_svg: tuple[str, ...]
    keycap: KeycapNet
    housing: HousingNet
    reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float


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


def _make_css(style: ThemeStyle, spec: ClickerSpec) -> str:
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


def _draw_pin_cross(cx: float, cy: float, half: float = 0.8) -> list[str]:
    return [
        line(cx - half, cy, cx + half, cy, "pin-halo"),
        line(cx, cy - half, cx, cy + half, "pin-halo"),
        line(cx - half, cy, cx + half, cy, "pin-cross"),
        line(cx, cy - half, cx, cy + half, "pin-cross"),
    ]


def _collect_panel_and_tab_clips(
    keycap: KeycapNet,
    housing: HousingNet,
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
    kc: KeycapNet,
    skin: ClickerSkin,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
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

    guides = [text(t.label_pos[0], t.label_pos[1], t.label, "tiny") for t in kc.tabs]
    caption = text(kc.top_x + kc.top_size / 2.0, _KEYCAP_ORIGIN[1] - 4.0, "키캡과 벽면 날개 4개 (상향 Λ)", "label")
    return group([*art, *tabs_bg, *lines, *guides, caption], gid="clicker-keycap")


def _render_housing_layer(
    spec: ClickerSpec,
    hs: HousingNet,
    skin: ClickerSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
    tab_clip_map: dict[str, str],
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

    # Housing tabs wrap outside walls so the interior stays flush with zero wing interference.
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
    b_inset = min(bleed, hs.bottom_hole_size * 0.25)
    bottom_hole_mask = rect(
        hs.bottom_hole_x + b_inset,
        hs.bottom_hole_y + b_inset,
        hs.bottom_hole_size - 2.0 * b_inset,
        hs.bottom_hole_size - 2.0 * b_inset,
        "hole-clear",
    )

    lines: list[str] = []
    for a, b in hs.fold_segments:
        lines.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
    lines.extend(stroke_rect(hs.hole_x, hs.hole_y, hs.hole_size, hs.hole_size, "cut"))
    lines.extend(stroke_rect(hs.bottom_hole_x, hs.bottom_hole_y, hs.bottom_hole_size, hs.bottom_hole_size, "cut"))
    lines.extend(stroke_path(path_d(hs.outer_contour, closed=True), "cut"))

    pins: list[str] = []
    for mx, my in hs.wall_pin_marks:
        pins.extend(_draw_pin_cross(mx, my))

    rim_off = (hs.size - hs.bottom_hole_size) / 4.0
    bcx, bcy = hs.guide_center
    guides: list[str] = [
        text(
            hs.bottom_x + rim_off,
            bcy,
            "W1(뒷)",
            "tiny-halo",
            transform=f"rotate(-90 {fmt(hs.bottom_x + rim_off)} {fmt(bcy)})",
        ),
        text(bcx, hs.bottom_y + hs.size - rim_off, "W2(오른)", "tiny-halo"),
        text(
            hs.bottom_x + hs.size - rim_off,
            bcy,
            "W3(앞)",
            "tiny-halo",
            transform=f"rotate(90 {fmt(hs.bottom_x + hs.size - rim_off)} {fmt(bcy)})",
        ),
        text(bcx, hs.bottom_y + rim_off, "W4(왼)", "tiny-halo"),
        text(bcx, bcy - 1.6, "바닥 구멍", "tiny"),
        text(bcx, bcy + 1.8, "(조립·복구용)", "tiny"),
    ]
    if style.show_guides_on_art:
        for t in hs.tabs:
            lbl = f"{t.label} (뒷면)" if t.code in ("L-W", "L-E") else f"{t.label}(뒷)"
            guides.append(text(t.label_pos[0], t.label_pos[1], lbl, "tiny"))

    caption = text(hs.bottom_x + hs.size / 2.0, _HOUSING_ORIGIN[1] - 4.0, "하우징 (1조각 접기식)", "label")
    return group([*art, *tabs_bg, hole_mask, bottom_hole_mask, *lines, *pins, *guides, caption], gid="clicker-housing")


def _draw_cross_section_diagram(x: float, y: float, w: float, h: float, spec: ClickerSpec) -> str:
    ww = spec.wall_wing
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

    glue_w = 1.6
    items.append(rect(hx_l + 0.3, py(ay), glue_w, py(glue_bottom) - py(ay), "diag-glue"))
    items.append(rect(hx_r - 0.3 - glue_w, py(ay), glue_w, py(glue_bottom) - py(ay), "diag-glue"))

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
    items.append(
        f'<path d="{path_d(((px(kx), py(ky + 1.2)), (px(hw) + 2.0, py(16.5))), closed=False)}" class="guide"/>'
    )
    items.append(text(px(hw) + 6.0, py(16.5), "테이프", "tiny"))
    return group(items, gid="clicker-diagram")


def _draw_legend_and_steps(x: float, y: float, spec: ClickerSpec) -> str:
    ww = spec.wall_wing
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
        text(x, y + 40.8, step_5, "small"),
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


def build_sheets(spec: ClickerSpec, skin: ClickerSkin) -> SheetBundle:
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm
    ww = spec.wall_wing

    keycap = build_keycap_net(spec, _KEYCAP_ORIGIN[0], _KEYCAP_ORIGIN[1], bleed=bleed)
    housing = build_housing_net(spec, _HOUSING_ORIGIN[0], _HOUSING_ORIGIN[1], bleed=bleed)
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
    dx0, dy0, dx1, dy1 = _DIAG_BOX
    reserved: tuple[tuple[str, BBox], ...] = (
        ("header", (12.0, 10.0, 285.0, 22.0)),
        ("wall-wing diagram", _DIAG_BOX),
        ("legend and steps", (12.0, 138.0, 192.0, 195.0)),
        ("horizontal ruler", (_H_RULER_POS[0] - 2.0, 179.0, _H_RULER_POS[0] + ruler_len + 10.0, 192.0)),
        ("vertical ruler", (275.0, _V_RULER_POS[1] - 4.0, 288.0, _V_RULER_POS[1] + ruler_len + 3.0)),
    )

    svg = wrap_svg(
        spec.page.width_mm,
        spec.page.height_mm,
        f"{skin.title} (A4 1:1)",
        _make_defs(style, all_panels, tab_clips),
        [
            header,
            _render_keycap_layer(keycap, skin, bleed, clip_map),
            _render_housing_layer(spec, housing, skin, style, bleed, clip_map, tab_clip_map),
            _draw_cross_section_diagram(dx0, dy0, dx1 - dx0, dy1 - dy0, spec),
            _draw_legend_and_steps(_LEGEND_POS[0], _LEGEND_POS[1], spec),
            draw_ruler(_H_RULER_POS[0], _H_RULER_POS[1], ruler_len),
            draw_ruler(_V_RULER_POS[0], _V_RULER_POS[1], ruler_len, vertical=True),
        ],
        _make_css(style, spec),
    )
    return SheetBundle(
        pages_svg=(svg,),
        keycap=keycap,
        housing=housing,
        reserved=reserved,
        bleed_mm=bleed,
    )
