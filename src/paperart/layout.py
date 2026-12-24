"""A4 landscape 2-page layout engine separating geometry from pluggable skins."""

from __future__ import annotations

from dataclasses import dataclass

from .designs.base import BaseTopCtx, DesignSkin, PanelCtx, SpringCtx, ThemeStyle
from .geometry import (
    BaseNet,
    KeycapNet,
    PanelPlacement,
    SpringStripNet,
    build_base_net,
    build_keycap_net,
    build_spring_strip,
)
from .spec import ClickerSpec
from .svg import fmt, group, line, path_d, poly, rect, text, wrap_svg


@dataclass(frozen=True)
class SheetBundle:
    pages_svg: tuple[str, ...]
    base_net: BaseNet
    keycaps: list[KeycapNet]
    p1_springs: list[SpringStripNet]
    p2_springs: list[SpringStripNet]

    @property
    def page1_svg(self) -> str:
        return self.pages_svg[0]

    @property
    def page2_svg(self) -> str:
        return self.pages_svg[1] if len(self.pages_svg) > 1 else ""


def _make_defs(style: ThemeStyle, spec: ClickerSpec, panels: list[tuple[str, PanelPlacement]]) -> list[str]:
    defs = [
        f'<pattern id="glueHatch" width="3.5" height="3.5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<line x1="0" y1="0" x2="0" y2="3.5" stroke="{style.hatch_color}" stroke-width="0.28"/></pattern>'
    ]
    for clip_id, p in panels:
        defs.append(
            f'<clipPath id="{clip_id}">'
            f'<rect x="{fmt(p.clip_x)}" y="{fmt(p.clip_y)}" '
            f'width="{fmt(p.clip_w)}" height="{fmt(p.clip_h)}"/></clipPath>'
        )
    return defs


def _make_css(style: ThemeStyle, spec: ClickerSpec) -> str:
    p = spec.print
    font = '"Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif'
    return (
        f"      .cut   {{ fill: none; stroke: {style.cut_color}; stroke-width: {fmt(p.cut_stroke_mm)}; stroke-linejoin: round; stroke-linecap: round; }}\n"
        f"      .fold  {{ fill: none; stroke: {style.fold_color}; stroke-width: {fmt(p.fold_stroke_mm)}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; }}\n"
        f"      .guide {{ fill: none; stroke: {style.guide_color}; stroke-width: {fmt(p.guide_stroke_mm)}; stroke-dasharray: 1.0 1.0; }}\n"
        f"      .glue  {{ fill: url(#glueHatch); stroke: none; }}\n"
        f"      .hole-clear {{ fill: #ffffff; stroke: none; }}\n"
        f"      .title {{ font-family: {font}; font-size: 3.3px; font-weight: 700; fill: {style.text_color}; }}\n"
        f"      .label {{ font-family: {font}; font-size: 2.45px; font-weight: 600; fill: {style.muted_text_color}; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .small {{ font-family: {font}; font-size: 2.1px; fill: {style.muted_text_color}; }}\n"
        f"      .tiny  {{ font-family: {font}; font-size: 1.85px; fill: {style.muted_text_color}; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .dim   {{ font-family: {font}; font-size: 1.95px; fill: {style.muted_text_color}; text-anchor: middle; }}"
    )


def _draw_ruler(x: float, y: float, length: float, vertical: bool = False) -> str:
    """Draw a horizontal or vertical scale check ruler (mm)."""
    if not vertical:
        items = [
            text(x, y - 1.8, f"가로 축척 자 ({length:g}mm 확인)", "small"),
            line(x, y, x + length, y, "cut"),
        ]
        for mm in range(int(length) + 1):
            if mm % 10 == 0:
                tick = 3.2
                items.append(text(x + mm, y + 5.6, str(mm), "dim"))
            elif mm % 5 == 0:
                tick = 2.2
            else:
                tick = 1.2
            items.append(line(x + mm, y, x + mm, y + tick, "cut" if mm % 5 == 0 else "fold"))
        items.append(text(x + length + 3.5, y + 5.6, "mm", "dim"))
        return group(items, gid="ruler-h")

    items = [
        text(x + 1.5, y - 3.2, f"세로 {length:g}mm", "tiny"),
        line(x, y, x, y + length, "cut"),
    ]
    for mm in range(int(length) + 1):
        if mm % 10 == 0:
            tick = 2.8
            items.append(text(x + 2.0, y + mm + 0.65, str(mm), "small"))
        elif mm % 5 == 0:
            tick = 1.9
        else:
            tick = 1.0
        items.append(line(x - tick, y + mm, x, y + mm, "cut" if mm % 5 == 0 else "fold"))
    return group(items, gid="ruler-v")


def _draw_legend(x: float, y: float) -> str:
    return group(
        [
            line(x, y, x + 9, y, "cut"),
            text(x + 11, y + 0.7, "실선: 자르는 선 (칼선)", "small"),
            line(x, y + 4.4, x + 9, y + 4.4, "fold"),
            text(x + 11, y + 5.1, "점선: 접는 선 (인쇄면이 바깥으로 오게 접기)", "small"),
            rect(x, y + 7.4, 9, 3.0, "glue"),
            rect(x, y + 7.4, 9, 3.0, "guide"),
            text(x + 11, y + 9.6, "빗금: 풀칠 면 (A=세로 모서리, B=바닥 안쪽)", "small"),
            text(x, y + 14.5, "주의: 스프링은 A띠 첫 칸 인쇄면에 B띠 첫 칸 뒷면을 붙입니다 (B띠 첫 칸 인쇄면 풀칠 금지).", "small"),
            text(x, y + 18.7, "베이스 A1~A4·B1~B3 날개는 모두 풀칠합니다. 바닥·키캡 가이드는 핀으로 찍어 안쪽에 표시하세요.", "small"),
            text(x, y + 22.9, "스프링 S1~S4는 종이 결을 맞추기 위해 모두 세로 방향으로 배치했습니다.", "small"),
        ],
        gid="legend",
    )


def _render_base_svg_layer(
    spec: ClickerSpec,
    net: BaseNet,
    skin: DesignSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
) -> str:
    art_layers: list[str] = []
    for p in net.panels:
        cid = clip_map[(p.part, p.index, p.side)]
        if p.part == "base_top":
            ctx = BaseTopCtx(
                width=p.width,
                height=p.height,
                bleed=bleed,
                holes=net.local_holes,
                margin_left=spec.base.margin_left_mm,
                margin_right=spec.base.margin_right_mm,
                margin_top=spec.base.margin_top_mm,
                margin_bottom=spec.base.margin_bottom_mm,
            )
            fragment = skin.paint_base_top(ctx)
        elif p.part == "base_wall":
            fragment = skin.paint_base_wall(
                PanelCtx(part="base_wall", width=p.width, height=p.height, bleed=bleed, side=p.side)
            )
        else:
            fragment = skin.paint_base_bottom(
                PanelCtx(part="base_bottom", width=p.width, height=p.height, bleed=bleed)
            )
        if fragment:
            art_layers.append(group([fragment], transform=p.transform, clip_path=cid))

    # Glue tab hatches behind lines
    tabs_bg = [poly(t.points, "glue") for t in net.tabs]

    # Mask cutout holes white after art so skins can draw seamless backgrounds
    hole_masks = [rect(h.x, h.y, h.size, h.size, "hole-clear") for h in net.holes]

    # Cut & fold lines ALWAYS on top of artwork
    line_items = [
        f'<path d="{path_d(net.outer_contour, closed=True)}" class="cut"/>',
        *[line(a[0], a[1], b[0], b[1], "fold") for a, b in net.fold_segments],
        *[rect(h.x, h.y, h.size, h.size, "cut") for h in net.holes],
    ]

    # Technical labels & spring guides strictly controlled by style.show_guides_on_art
    label_items: list[str] = []
    if style.show_guides_on_art:
        for h in net.holes:
            label_items.append(text(h.x + h.size / 2.0, h.y + h.size / 2.0 - 2.0, f"구멍 {h.index + 1}", "label"))
            label_items.append(text(h.x + h.size / 2.0, h.y + h.size / 2.0 + 2.0, f"({h.size:g}×{h.size:g})", "tiny"))
        for idx, cx, cy, sz in net.spring_guides:
            label_items.append(rect(cx - sz / 2.0, cy - sz / 2.0, sz, sz, "guide"))
            label_items.append(text(cx, cy, f"스프링 {idx + 1}", "tiny"))
        for t in net.tabs:
            label_items.append(text(t.label_pos[0], t.label_pos[1], t.label, "tiny"))

        y_bot_end = net.top_y + 2.0 * spec.base.depth_mm + spec.base.height_mm
        label_items.append(
            text(
                net.top_x + spec.base.width_mm / 2.0,
                y_bot_end + 4.2,
                f"베이스: {spec.base.width_mm:g}×{spec.base.depth_mm:g}×{spec.base.height_mm:g} mm  |  "
                f"구멍 {spec.base.hole_mm:g} mm (유격 {spec.clearance_per_side_mm:g} mm/면)  |  "
                f"전개도 {spec.base.net_width_mm:g}×{spec.base.net_height_mm:g} mm",
                "dim",
            )
        )

    return group(tabs_bg + art_layers + hole_masks + line_items + label_items, gid="base-net")


def _render_keycap_svg_layer(
    spec: ClickerSpec,
    kc: KeycapNet,
    skin: DesignSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
) -> str:
    art_layers: list[str] = []
    # Exposed height on keycap wall at typical spring rest midpoint
    rest_mid = (spec.spring.target_rest_min_mm + spec.spring.target_rest_max_mm) / 2.0
    visible_wall_h = max(0.0, min(spec.keycap.height_mm, rest_mid - spec.base.height_mm))
    for p in kc.panels:
        cid = clip_map[(p.part, p.index, p.side)]
        if p.part == "keycap_top":
            fragment = skin.paint_keycap_top(
                PanelCtx(part="keycap_top", width=p.width, height=p.height, bleed=bleed, index=kc.index)
            )
        else:
            fragment = skin.paint_keycap_wall(
                PanelCtx(
                    part="keycap_wall",
                    width=p.width,
                    height=p.height,
                    bleed=bleed,
                    index=kc.index,
                    side=p.side,
                    visible_height_mm=visible_wall_h,
                )
            )
        if fragment:
            art_layers.append(group([fragment], transform=p.transform, clip_path=cid))

    tabs_bg = [poly(t.points, "glue") for t in kc.tabs]
    lines = [
        f'<path d="{path_d(kc.outer_contour, closed=True)}" class="cut"/>',
        *[line(a[0], a[1], b[0], b[1], "fold") for a, b in kc.fold_segments],
    ]
    return group(tabs_bg + art_layers + lines, gid=f"keycap-{kc.index + 1}")


def _render_spring_layer(
    sp: SpringStripNet,
    skin: DesignSkin,
    style: ThemeStyle,
    clip_id: str,
) -> str:
    # Always hand normalized local frame (0,0)..(length,width) to the skin.
    art = skin.paint_spring_strip(
        SpringCtx(
            index=sp.index,
            pair=sp.pair,  # type: ignore[arg-type]
            name=sp.name,
            width=sp.width,
            length=sp.length,
            cells=sp.cells,
        )
    )
    items: list[str] = []
    if art:
        tf = (
            f"translate({fmt(sp.x)} {fmt(sp.y)})"
            if sp.horizontal
            else f"translate({fmt(sp.x + sp.width)} {fmt(sp.y)}) rotate(90)"
        )
        items.append(group([art], transform=tf, clip_path=clip_id))

    w = sp.length if sp.horizontal else sp.width
    h = sp.width if sp.horizontal else sp.length

    # Glue zone hatches:
    #   A strip: FIRST cell hatched (glue B1 BACK onto A1 printed face) + LAST cell hatched (glue B11 BACK onto A11)
    #   B strip: FIRST cell NOT hatched (B1 printed face touches A2 fold — gluing it jams the first hinge!)
    #            + LAST cell hatched (attach spring to keycap ceiling or base floor)
    if sp.horizontal:
        if sp.pair == "A":
            items.append(rect(sp.x, sp.y, sp.width, sp.width, "glue"))
        items.append(rect(sp.x + (sp.cells - 1) * sp.width, sp.y, sp.width, sp.width, "glue"))
        items.append(rect(sp.x, sp.y, w, h, "cut"))
        items.extend(line(a[0], a[1], b[0], b[1], "fold") for a, b in sp.fold_segments)
        if style.show_guides_on_art:
            c1x, c1y = sp.x + sp.width / 2.0, sp.y + sp.width / 2.0
            c2x, c2y = sp.x + (sp.cells - 0.5) * sp.width, sp.y + sp.width / 2.0
            items.append(text(c1x, c1y - 2.0, sp.name, "label"))
            items.append(text(c1x, c1y + 2.0, "풀칠(B뒤)" if sp.pair == "A" else "풀칠금지", "tiny"))
            items.append(text(c2x, c2y, "B끝접착" if sp.pair == "A" else "상/하부착", "tiny"))
    else:
        if sp.pair == "A":
            items.append(rect(sp.x, sp.y, sp.width, sp.width, "glue"))
        items.append(rect(sp.x, sp.y + (sp.cells - 1) * sp.width, sp.width, sp.width, "glue"))
        items.append(rect(sp.x, sp.y, w, h, "cut"))
        items.extend(line(a[0], a[1], b[0], b[1], "fold") for a, b in sp.fold_segments)
        if style.show_guides_on_art:
            c1x, c1y = sp.x + sp.width / 2.0, sp.y + sp.width / 2.0
            c2x, c2y = sp.x + sp.width / 2.0, sp.y + (sp.cells - 0.5) * sp.width
            items.append(text(c1x, c1y - 2.0, sp.name, "label"))
            items.append(text(c1x, c1y + 2.0, "풀칠(B뒤)" if sp.pair == "A" else "풀칠금지", "tiny"))
            items.append(text(c2x, c2y, "B끝접착" if sp.pair == "A" else "상/하부착", "tiny"))
    return group(items, gid=f"spring-{sp.name}")


def _can_fit_single_page(spec: ClickerSpec) -> bool:
    """Return True when base, 4 keycaps in one row, and 8 vertical spring strips fit on one sheet."""
    b = spec.base
    k = spec.keycap
    sp = spec.spring
    pw, ph = spec.page.width_mm, spec.page.height_mm
    m = spec.page.safe_margin_mm
    springs_w = b.count * 2 * sp.width_mm + (b.count * 2 - 1) * 2.5
    top_row_w = b.net_width_mm + 12.0 + springs_w
    keycaps_w = b.count * k.net_span_mm + (b.count - 1) * 5.0
    total_h = 17.5 + max(b.net_height_mm + 5.0, sp.length_mm + 3.0) + 5.0 + k.net_span_mm + 24.0
    return (
        top_row_w <= pw - 2.0 * m
        and keycaps_w <= pw - 2.0 * m - 60.0
        and total_h <= ph - m
    )


def _build_compact_single_page(spec: ClickerSpec, skin: DesignSkin, style: ThemeStyle, bleed: float) -> SheetBundle:
    pw, ph = spec.page.width_mm, spec.page.height_mm

    base_x0, base_y0 = 14.0, 17.5
    base_net = build_base_net(spec, base_x0, base_y0, bleed=bleed)

    # All 8 spring strips vertical in one row on the upper right (unified paper grain)
    sx0 = base_x0 + spec.base.net_width_mm + 12.0
    sy0 = 20.5
    sgap = 2.5
    p1_springs: list[SpringStripNet] = []
    slot = 0
    for key_i in range(spec.base.count):
        for pair in ("A", "B"):
            p1_springs.append(
                build_spring_strip(spec, key_i, pair, sx0 + slot * (spec.spring.width_mm + sgap), sy0, horizontal=False)
            )
            slot += 1

    # All 4 keycaps in one horizontal row below the base
    gx, gy, kgap = 14.0, 125.0, 5.0
    span = spec.keycap.net_span_mm
    keycaps = [
        build_keycap_net(spec, i, gx + i * (span + kgap), gy, bleed=bleed)
        for i in range(spec.base.count)
    ]

    panel_clips: list[tuple[str, PanelPlacement]] = []
    base_clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for idx, p in enumerate(base_net.panels):
        cid = f"clip-base-{idx}"
        panel_clips.append((cid, p))
        base_clip_map[(p.part, p.index, p.side)] = cid

    kc_clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for kc in keycaps:
        for p_idx, p in enumerate(kc.panels):
            cid = f"clip-kc{kc.index}-{p_idx}"
            panel_clips.append((cid, p))
            kc_clip_map[(p.part, p.index, p.side)] = cid

    sp_clips = [
        (f"clip-sp-{i}", PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width))
        for i, sp in enumerate(p1_springs)
    ]

    compact_legend = group(
        [
            line(226.0, 134.0, 234.0, 134.0, "cut"),
            text(236.0, 134.7, "실선: 자르는 선", "small"),
            line(226.0, 139.0, 234.0, 139.0, "fold"),
            text(236.0, 139.7, "점선: 인쇄면 바깥 접기", "small"),
            rect(226.0, 142.8, 8.0, 3.0, "glue"),
            rect(226.0, 142.8, 8.0, 3.0, "guide"),
            text(236.0, 145.0, "빗금: 풀칠 면", "small"),
            text(226.0, 151.0, "A=모서리, B=바닥 안쪽", "small"),
            text(226.0, 156.0, "B띠 첫 칸 인쇄면:", "small"),
            text(226.0, 160.2, "풀칠 금지 (A2 닿음)", "small"),
            text(226.0, 166.0, "가이드는 핀으로 찍어", "small"),
            text(226.0, 170.2, "안쪽에 표시하세요.", "small"),
        ],
        gid="legend",
    )

    body = [
        text(14.0, 11.2, f"{skin.title} — 1/1 (표준 1u 키보드 크기 {spec.keycap.width_mm:g}mm · A4 1장)", "title"),
        text(pw - 14.0, 11.2, "A4 가로 · 100% 실제 크기로 인쇄 (페이지 맞춤 해제)", "small", text_anchor="end"),
        line(14.0, 13.6, pw - 14.0, 13.6, "guide"),
        _render_base_svg_layer(spec, base_net, skin, style, bleed, base_clip_map),
        text(
            sx0,
            18.0,
            f"스프링 4세트 (각 {spec.spring.width_mm:g}×{spec.spring.length_mm:g} mm, {spec.spring.cells}칸 · 세로 결 통일)",
            "small",
        ),
        *[_render_spring_layer(sp, skin, style, sp_clips[i][0]) for i, sp in enumerate(p1_springs)],
        *[_render_keycap_svg_layer(spec, kc, skin, style, bleed, kc_clip_map) for kc in keycaps],
        compact_legend,
        _draw_ruler(280.0, 128.0, spec.print.ruler_mm, vertical=True),
        text(14.0, 179.5, "권장 조립 순서:", "small", font_weight="700"),
        text(14.0, 183.7, "1. 베이스 A1~A4·B1~B3 날개를 모두 붙여 상자를 닫고, 키캡 날개 4개를 옆면 안쪽에 붙여 뚜껑을 만듭니다.", "small"),
        text(14.0, 187.9, "2. A띠 첫 칸 인쇄면에 B띠 첫 칸 뒷면을 90°로 붙여 지그재그 접습니다 (B띠 첫 칸 인쇄면 풀칠 금지).", "small"),
        text(
            14.0,
            192.1,
            f"3. 끝칸을 임시로 잡고 단독 자연 높이 {spec.spring.target_rest_min_mm:g}~{spec.spring.target_rest_max_mm:g}mm 확인 뒤, 길면 양 띠 2칸씩 자르고 새 끝칸끼리 붙입니다.",
            "small",
        ),
        text(14.0, 196.3, "4. 구멍으로 스프링을 바닥 중앙에 붙이고, 양면테이프로 키캡 천장 안쪽에 씌워 동작을 확인합니다.", "small"),
        _draw_ruler(225.0, 185.0, spec.print.ruler_mm, vertical=False),
    ]
    page1_svg = wrap_svg(
        pw,
        ph,
        f"{spec.name} ({skin.name}) - Page 1/1",
        _make_defs(style, spec, panel_clips + sp_clips),
        body,
        _make_css(style, spec),
    )
    return SheetBundle(
        pages_svg=(page1_svg,),
        base_net=base_net,
        keycaps=keycaps,
        p1_springs=p1_springs,
        p2_springs=[],
    )


def build_sheets(spec: ClickerSpec, skin: DesignSkin) -> SheetBundle:
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm
    if _can_fit_single_page(spec):
        return _build_compact_single_page(spec, skin, style, bleed)

    pw, ph = spec.page.width_mm, spec.page.height_mm

    # Page 1 geometry: base net on the left + spring set 1 (VERTICAL to match S2~S4 grain!) + H/V rulers
    base_x0 = 14.0
    base_y0 = 17.5
    base_net = build_base_net(spec, base_x0, base_y0, bleed=bleed)
    p1_springs = [
        build_spring_strip(spec, 0, "A", 234.0, 20.5, horizontal=False),
        build_spring_strip(spec, 0, "B", 253.0, 20.5, horizontal=False),
    ]

    p1_panel_clips: list[tuple[str, PanelPlacement]] = []
    p1_clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for idx, p in enumerate(base_net.panels):
        cid = f"clip-base-{idx}"
        p1_panel_clips.append((cid, p))
        p1_clip_map[(p.part, p.index, p.side)] = cid

    p1_spring_clips = [
        (f"clip-sp1-{i}", PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width))
        for i, sp in enumerate(p1_springs)
    ]

    p1_body = [
        text(14.0, 11.2, f"{skin.title} — 1/2 (보강 베이스 + 스프링 1세트)", "title"),
        text(pw - 14.0, 11.2, "A4 가로 · 100% 실제 크기로 인쇄 (페이지 맞춤 해제)", "small", text_anchor="end"),
        line(14.0, 13.6, pw - 14.0, 13.6, "guide"),
        _render_base_svg_layer(spec, base_net, skin, style, bleed, p1_clip_map),
        text(234.0, 18.0, f"스프링 1세트 ({spec.spring.width_mm:g}×{spec.spring.length_mm:g}, {spec.spring.cells}칸)", "small"),
        *[_render_spring_layer(sp, skin, style, p1_spring_clips[i][0]) for i, sp in enumerate(p1_springs)],
        _draw_legend(14.0, 165.0),
        _draw_ruler(160.0, 174.0, spec.print.ruler_mm, vertical=False),
        _draw_ruler(278.0, 60.0, spec.print.ruler_mm, vertical=True),
    ]
    page1_svg = wrap_svg(
        pw,
        ph,
        f"{spec.name} ({skin.name}) - Page 1/2",
        _make_defs(style, spec, p1_panel_clips + p1_spring_clips),
        p1_body,
        _make_css(style, spec),
    )

    # Page 2 geometry: 4 keycaps (2x2 on left) + 3 spring sets (6 vertical strips on right) + H/V rulers
    gx, gy, gap = 16.0, 19.0, 8.0
    span = spec.keycap.net_span_mm
    keycaps = [
        build_keycap_net(spec, 0, gx, gy, bleed=bleed),
        build_keycap_net(spec, 1, gx + span + gap, gy, bleed=bleed),
        build_keycap_net(spec, 2, gx, gy + span + gap, bleed=bleed),
        build_keycap_net(spec, 3, gx + span + gap, gy + span + gap, bleed=bleed),
    ]
    p2_springs: list[SpringStripNet] = []
    sx0, sy0, sgap = 169.5, 20.5, 2.0
    slot_idx = 0
    for key_i in range(1, spec.base.count):
        for pair in ("A", "B"):
            p2_springs.append(
                build_spring_strip(
                    spec,
                    key_i,
                    pair,
                    sx0 + slot_idx * (spec.spring.width_mm + sgap),
                    sy0,
                    horizontal=False,
                )
            )
            slot_idx += 1

    p2_panel_clips: list[tuple[str, PanelPlacement]] = []
    p2_clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for kc in keycaps:
        for p_idx, p in enumerate(kc.panels):
            cid = f"clip-kc{kc.index}-{p_idx}"
            p2_panel_clips.append((cid, p))
            p2_clip_map[(p.part, p.index, p.side)] = cid

    p2_spring_clips = [
        (f"clip-sp2-{i}", PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width))
        for i, sp in enumerate(p2_springs)
    ]

    p2_body = [
        text(14.0, 11.2, f"{skin.title} — 2/2 (키캡 4개 + 스프링 3세트)", "title"),
        text(pw - 14.0, 11.2, "A4 가로 · 100% 실제 크기로 인쇄 (페이지 맞춤 해제)", "small", text_anchor="end"),
        line(14.0, 13.6, pw - 14.0, 13.6, "guide"),
        *[_render_keycap_svg_layer(spec, kc, skin, style, bleed, p2_clip_map) for kc in keycaps],
        text(16.0, 175.8, "권장 조립 순서:", "small", font_weight="700"),
        text(16.0, 179.6, "1. 베이스 A1~A4·B1~B3을 모두 붙여 상자를 닫고,", "small"),
        text(16.0, 183.1, "   키캡 날개 4개를 옆면 안쪽에 붙여 뚜껑을 만듭니다.", "small"),
        text(16.0, 186.9, "2. A띠 첫 칸 인쇄면에 B띠 첫 칸 뒷면을 90° 붙여 접습니다.", "small"),
        text(
            16.0,
            190.7,
            f"3. 끝칸은 임시로 잡고 높이 {spec.spring.target_rest_min_mm:g}~{spec.spring.target_rest_max_mm:g}mm 확인,",
            "small",
        ),
        text(16.0, 194.2, "   길면 양 띠 2칸씩 자른 뒤 새 끝칸끼리 붙입니다.", "small"),
        text(16.0, 198.0, "4. 구멍으로 스프링을 바닥에 붙이고 양면테이프로 키캡 부착.", "small"),
        _draw_ruler(112.0, 181.5, spec.print.ruler_mm, vertical=False),
        text(
            sx0,
            18.0,
            f"스프링 3세트 (각 {spec.spring.width_mm:g}×{spec.spring.length_mm:g} mm, {spec.spring.cells}칸)",
            "small",
        ),
        *[_render_spring_layer(sp, skin, style, p2_spring_clips[i][0]) for i, sp in enumerate(p2_springs)],
        _draw_ruler(281.5, 60.0, spec.print.ruler_mm, vertical=True),
    ]
    page2_svg = wrap_svg(
        pw,
        ph,
        f"{spec.name} ({skin.name}) - Page 2/2",
        _make_defs(style, spec, p2_panel_clips + p2_spring_clips),
        p2_body,
        _make_css(style, spec),
    )

    return SheetBundle(
        pages_svg=(page1_svg, page2_svg),
        base_net=base_net,
        keycaps=keycaps,
        p1_springs=p1_springs,
        p2_springs=p2_springs,
    )
