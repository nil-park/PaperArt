"""A4 landscape 1-page/2-page layout engine separating geometry from pluggable skins."""

from __future__ import annotations

from dataclasses import dataclass

from ..assets import Side
from ..svg import fmt, group, line, path_d, poly, rect, text, wrap_svg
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
from .validate import validate_layout


@dataclass(frozen=True)
class SheetBundle:
    pages_svg: tuple[str, ...]
    base_net: BaseNet
    keycaps: list[KeycapNet]
    p1_springs: list[SpringStripNet]
    p2_springs: list[SpringStripNet]
    bleed_mm: float = 0.0
    base_bbox: tuple[float, float, float, float] | None = None

    @property
    def page1_svg(self) -> str:
        return self.pages_svg[0]

    @property
    def page2_svg(self) -> str:
        return self.pages_svg[1] if len(self.pages_svg) > 1 else ""


def _make_defs(style: ThemeStyle, spec: ClickerSpec, panels: list[tuple[str, PanelPlacement]]) -> list[str]:
    defs = [
        (
            f'<pattern id="glueHatch" width="3.5" height="3.5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="3.5" stroke="{style.hatch_color}" stroke-width="0.28"/></pattern>'
        )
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
        f"      .cut-halo  {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.cut_stroke_mm * 2.05, 0.72))}; stroke-linejoin: round; stroke-linecap: round; opacity: 0.85; }}\n"
        f"      .cut       {{ fill: none; stroke: {style.cut_color}; stroke-width: {fmt(p.cut_stroke_mm)}; stroke-linejoin: round; stroke-linecap: round; }}\n"
        f"      .fold-halo {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.fold_stroke_mm * 2.0, 0.50))}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; opacity: 0.70; }}\n"
        f"      .fold      {{ fill: none; stroke: {style.fold_color}; stroke-width: {fmt(p.fold_stroke_mm)}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; }}\n"
        f"      .guide     {{ fill: none; stroke: {style.guide_color}; stroke-width: {fmt(p.guide_stroke_mm)}; stroke-dasharray: 1.0 1.0; }}\n"
        f"      .glue      {{ fill: url(#glueHatch); stroke: none; }}\n"
        f"      .hole-clear {{ fill: #ffffff; stroke: none; }}\n"
        f"      .title {{ font-family: {font}; font-size: 3.3px; font-weight: 700; fill: {style.text_color}; }}\n"
        f"      .label {{ font-family: {font}; font-size: 2.35px; font-weight: 700; fill: #222222; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .small {{ font-family: {font}; font-size: 2.1px; fill: {style.muted_text_color}; }}\n"
        f"      .tiny  {{ font-family: {font}; font-size: 1.85px; fill: #444444; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .dim   {{ font-family: {font}; font-size: 1.95px; fill: {style.muted_text_color}; text-anchor: middle; }}"
    )


def _stroke_path(d: str, cls: str) -> list[str]:
    if cls == "cut":
        return [f'<path d="{d}" class="cut-halo"/>', f'<path d="{d}" class="cut"/>']
    return [f'<path d="{d}" class="{cls}"/>']


def _stroke_rect(x: float, y: float, w: float, h: float, cls: str) -> list[str]:
    if cls == "cut":
        return [rect(x, y, w, h, "cut-halo"), rect(x, y, w, h, "cut")]
    return [rect(x, y, w, h, cls)]


def _stroke_line(x1: float, y1: float, x2: float, y2: float, cls: str) -> list[str]:
    if cls == "cut":
        return [line(x1, y1, x2, y2, "cut-halo"), line(x1, y1, x2, y2, "cut")]
    if cls == "fold":
        return [line(x1, y1, x2, y2, "fold-halo"), line(x1, y1, x2, y2, "fold")]
    return [line(x1, y1, x2, y2, cls)]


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


def _draw_legend(x: float, y: float, show_guides: bool) -> str:
    pin_note = (
        "바닥·키캡 가이드는 핀으로 찍어 안쪽에 표시하세요."
        if show_guides
        else "스프링은 구멍 중앙에 맞춰 연필 뒤끝 등으로 눌러 붙이세요."
    )
    return group(
        [
            line(x, y, x + 9, y, "cut"),
            text(x + 11, y + 0.7, "실선: 자르는 선 (칼선)", "small"),
            line(x, y + 4.4, x + 9, y + 4.4, "fold"),
            text(x + 11, y + 5.1, "점선: 접는 선 (인쇄면이 바깥으로 오게 접기)", "small"),
            rect(x, y + 7.4, 9, 3.0, "glue"),
            rect(x, y + 7.4, 9, 3.0, "guide"),
            text(x + 11, y + 9.6, "빗금: 풀칠 면 (베이스 A=세로 모서리, B=바닥 안쪽)", "small"),
            text(
                x,
                y + 14.5,
                "스프링 띠 2개를 90°로 붙여 교차 접은 뒤, 남는 끝칸은 자유롭게 접착하거나 자르세요.",
                "small",
            ),
            text(x, y + 18.7, f"베이스 A1~A4·B1~B3 날개는 모두 풀칠합니다. {pin_note}", "small"),
            text(
                x,
                y + 22.9,
                "스프링 띠는 공유 칼선(간격 0)으로 한 번씩만 자르고, 키캡은 하나씩 오려 냅니다.",
                "small",
            ),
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
    show_base_caption: bool = True,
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

    tabs_bg = [poly(t.points, "glue") for t in net.tabs]

    # Inset hole white masks by bleed so inward cut drift never exposes a white rim
    hole_masks: list[str] = []
    for h in net.holes:
        inset = min(bleed, h.size * 0.25)
        hole_masks.append(rect(h.x + inset, h.y + inset, h.size - 2.0 * inset, h.size - 2.0 * inset, "hole-clear"))

    # Cut & fold lines ALWAYS on top of artwork, with subtle white halos for dark walls
    line_items: list[str] = []
    for a, b in net.fold_segments:
        line_items.extend(_stroke_line(a[0], a[1], b[0], b[1], "fold"))
    line_items.extend(_stroke_path(path_d(net.outer_contour, closed=True), "cut"))
    for h in net.holes:
        line_items.extend(_stroke_rect(h.x, h.y, h.size, h.size, "cut"))

    # Hidden tab labels ALWAYS render so assembly instructions always match the printed sheet
    tab_labels = [text(t.label_pos[0], t.label_pos[1], t.label, "tiny") for t in net.tabs]

    # Visible technical labels & spring guides strictly gated by style.show_guides_on_art
    label_items: list[str] = []
    if style.show_guides_on_art:
        for h in net.holes:
            label_items.append(text(h.x + h.size / 2.0, h.y + h.size / 2.0 - 2.0, f"구멍 {h.index + 1}", "label"))
            label_items.append(text(h.x + h.size / 2.0, h.y + h.size / 2.0 + 2.0, f"({h.size:g}×{h.size:g})", "tiny"))
        for idx, cx, cy, sz in net.spring_guides:
            label_items.append(rect(cx - sz / 2.0, cy - sz / 2.0, sz, sz, "guide"))
            label_items.append(text(cx, cy, f"스프링 {idx + 1}", "tiny"))
        if show_base_caption:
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

    return group(tabs_bg + art_layers + hole_masks + line_items + tab_labels + label_items, gid="base-net")


def _render_keycap_body(
    spec: ClickerSpec,
    kc: KeycapNet,
    skin: DesignSkin,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
) -> list[str]:
    """Render shared tab, artwork, and fold layers for one keycap net."""
    art_layers: list[str] = []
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
    folds: list[str] = []
    for a, b in kc.fold_segments:
        folds.extend(_stroke_line(a[0], a[1], b[0], b[1], "fold"))
    return tabs_bg + art_layers + folds


def _render_keycap_svg_layer(
    spec: ClickerSpec,
    kc: KeycapNet,
    skin: DesignSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
) -> str:
    body = _render_keycap_body(spec, kc, skin, bleed, clip_map)
    cuts = _stroke_path(path_d(kc.outer_contour, closed=True), "cut")
    return group(body + cuts, gid=f"keycap-{kc.index + 1}")


def _render_keycap_column(
    spec: ClickerSpec,
    keycaps: list[KeycapNet],
    skin: DesignSkin,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
    group_id: str = "keycaps",
) -> str:
    """Render vertically abutting keycaps (gap=0) with a single outer cut path and shared interior cuts."""
    items = [
        group(_render_keycap_body(spec, kc, skin, bleed, clip_map), gid=f"keycap-{kc.index + 1}") for kc in keycaps
    ]

    # Combined outer contour: walk top->bottom down right side (outer[0..10]),
    # then bottom->top up left side (outer[11..19]), skipping duplicate seam vertices.
    perimeter: list[tuple[float, float]] = []
    for i, kc in enumerate(keycaps):
        o = kc.outer_contour
        perimeter.extend(o[0:11] if i == 0 else o[2:11])
    for i in range(len(keycaps) - 1, -1, -1):
        o = keycaps[i].outer_contour
        perimeter.extend(o[11:20])

    # Draw all halos before all cut strokes so T-junction halos never break the outer cut line.
    perim_d = path_d(perimeter, closed=True)
    halo_items = [f'<path d="{perim_d}" class="cut-halo"/>']
    stroke_items = [f'<path d="{perim_d}" class="cut"/>']
    for kc in keycaps[:-1]:
        left_pt = kc.outer_contour[11]
        right_pt = kc.outer_contour[10]
        halo_items.append(line(left_pt[0], left_pt[1], right_pt[0], right_pt[1], "cut-halo"))
        stroke_items.append(line(left_pt[0], left_pt[1], right_pt[0], right_pt[1], "cut"))
    items.append(group(halo_items + stroke_items, gid=f"{group_id}-cuts"))
    return group(items, gid=group_id)


def _render_keycap_row(
    spec: ClickerSpec,
    keycaps: list[KeycapNet],
    skin: DesignSkin,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
    group_id: str = "keycaps",
) -> str:
    """Render horizontally abutting keycaps (gap=0) with a single outer cut path and shared interior cuts."""
    items = [
        group(_render_keycap_body(spec, kc, skin, bleed, clip_map), gid=f"keycap-{kc.index + 1}") for kc in keycaps
    ]

    # Combined outer contour: walk left->right across top (outer[16..19, 0..5]),
    # then right->left across bottom (outer[6..15]), skipping duplicate seam vertices.
    perimeter: list[tuple[float, float]] = []
    for i, kc in enumerate(keycaps):
        o = kc.outer_contour
        perimeter.extend(o[16:20] if i == 0 else o[17:20])
        perimeter.extend(o[0:6])
    for i in range(len(keycaps) - 1, -1, -1):
        o = keycaps[i].outer_contour
        perimeter.extend(o[6:16] if i == len(keycaps) - 1 else o[7:16])

    # Draw all halos before all cut strokes so T-junction halos never break the outer cut line.
    perim_d = path_d(perimeter, closed=True)
    halo_items = [f'<path d="{perim_d}" class="cut-halo"/>']
    stroke_items = [f'<path d="{perim_d}" class="cut"/>']
    for kc in keycaps[:-1]:
        top_pt = kc.outer_contour[5]
        bot_pt = kc.outer_contour[6]
        halo_items.append(line(top_pt[0], top_pt[1], bot_pt[0], bot_pt[1], "cut-halo"))
        stroke_items.append(line(top_pt[0], top_pt[1], bot_pt[0], bot_pt[1], "cut"))
    items.append(group(halo_items + stroke_items, gid=f"{group_id}-cuts"))
    return group(items, gid=group_id)


def _render_spring_group(
    springs: list[SpringStripNet],
    skin: DesignSkin,
    style: ThemeStyle,
    clip_ids: list[str],
    group_id: str,
) -> str:
    """Render abutting spring strips (vertical or horizontal) with zero gap and shared cut lines."""
    if not springs:
        return ""
    items: list[str] = []
    is_horizontal = springs[0].horizontal
    for sp, clip_id in zip(springs, clip_ids):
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
        strip_items: list[str] = []
        if art:
            tf = (
                f"translate({fmt(sp.x)} {fmt(sp.y)})"
                if sp.horizontal
                else f"translate({fmt(sp.x + sp.width)} {fmt(sp.y)}) rotate(90)"
            )
            strip_items.append(group([art], transform=tf, clip_path=clip_id))
        for a, b in sp.fold_segments:
            strip_items.extend(_stroke_line(a[0], a[1], b[0], b[1], "fold"))
        items.append(group(strip_items, gid=f"spring-{sp.name}"))

    # Deduplicated cut lines: one outer rect + single shared interior dividers
    x0 = springs[0].x
    y0 = springs[0].y
    if is_horizontal:
        total_w = springs[0].length
        total_h = sum(sp.width for sp in springs)
    else:
        total_w = sum(sp.width for sp in springs)
        total_h = springs[0].length
    # Draw all halos before all cut strokes so T-junction halos never break the outer cut line.
    halo_items = [rect(x0, y0, total_w, total_h, "cut-halo")]
    stroke_items = [rect(x0, y0, total_w, total_h, "cut")]
    for sp in springs[1:]:
        if is_horizontal:
            halo_items.append(line(x0, sp.y, x0 + total_w, sp.y, "cut-halo"))
            stroke_items.append(line(x0, sp.y, x0 + total_w, sp.y, "cut"))
        else:
            halo_items.append(line(sp.x, y0, sp.x, y0 + total_h, "cut-halo"))
            stroke_items.append(line(sp.x, y0, sp.x, y0 + total_h, "cut"))
    items.append(group(halo_items + stroke_items, gid=f"{group_id}-cuts"))
    return group(items, gid=group_id)


def _build_compact_single_page(spec: ClickerSpec, skin: DesignSkin, style: ThemeStyle, bleed: float) -> SheetBundle:
    pw, ph = spec.page.width_mm, spec.page.height_mm

    # Rotate base net 90° CCW to maximize vertical room for wider/longer springs on 1 A4 sheet.
    base_px, base_py = 12.0, 15.0
    base_net = build_base_net(spec, 0.0, 0.0, bleed=bleed)
    base_rot_w = spec.base.net_height_mm
    base_rot_h = spec.base.net_width_mm
    base_tf = f"translate({fmt(base_px)} {fmt(base_py + base_rot_h)}) rotate(-90)"
    base_bbox = (base_px, base_py, base_px + base_rot_w, base_py + base_rot_h)

    # All 8 spring strips vertical, zero gap (single shared cut lines, unified paper grain)
    sx0, sy0 = 108.0, 17.5
    p1_springs: list[SpringStripNet] = []
    slot = 0
    for key_i in range(spec.base.count):
        for pair in ("A", "B"):
            p1_springs.append(
                build_spring_strip(spec, key_i, pair, sx0 + slot * spec.spring.width_mm, sy0, horizontal=False)
            )
            slot += 1

    # All 4 keycaps abutting in one vertical column (zero gap, shared horizontal cut lines)
    gx, gy, kgap = 219.0, 17.5, 0.0
    span = spec.keycap.net_span_mm
    count = spec.base.count
    keycaps: list[KeycapNet] = []
    for i in range(count):
        shared: list[Side] = []
        if i > 0:
            shared.append("N")
        if i < count - 1:
            shared.append("S")
        keycaps.append(build_keycap_net(spec, i, gx, gy + i * (span + kgap), bleed=bleed, shared_sides=tuple(shared)))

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
        (
            f"clip-sp-{i}",
            PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width),
        )
        for i, sp in enumerate(p1_springs)
    ]

    compact_legend_first = (
        f"키캡·스프링: 공유 칼선(간격 0) · 구멍 {spec.base.hole_mm:g}mm(유격 {spec.clearance_per_side_mm:g}mm)"
        if style.show_guides_on_art
        else "키캡·스프링: 공유 칼선(간격 0)"
    )
    compact_legend = group(
        [
            text(12.0, 160.2, compact_legend_first, "small"),
            line(12.0, 164.4, 20.0, 164.4, "cut"),
            text(22.0, 165.1, "실선: 자르기  |  점선: 바깥 접기", "small"),
            rect(12.0, 167.8, 8.0, 2.8, "glue"),
            rect(12.0, 167.8, 8.0, 2.8, "guide"),
            text(22.0, 169.9, "빗금: 풀칠 면 (베이스·키캡)", "small"),
        ],
        gid="legend",
    )

    body = [
        text(
            14.0,
            11.2,
            f"{skin.title} — 1/1 (키캡 {spec.keycap.width_mm:g}mm · 스프링 {spec.spring.width_mm:g}mm×{spec.spring.cells}칸 · A4 1장)",
            "title",
        ),
        text(pw - 14.0, 11.2, "A4 가로 · 100% 실제 크기로 인쇄 (페이지 맞춤 해제)", "small", text_anchor="end"),
        line(14.0, 13.6, pw - 14.0, 13.6, "guide"),
        group(
            [_render_base_svg_layer(spec, base_net, skin, style, bleed, base_clip_map, show_base_caption=False)],
            transform=base_tf,
            gid="base-placed",
        ),
        *[text(sp.x + sp.width / 2.0, sp.y - 1.5, f"{sp.index + 1}{sp.pair}", "tiny") for sp in p1_springs],
        _render_spring_group(p1_springs, skin, style, [c[0] for c in sp_clips], "springs-p1"),
        _render_keycap_column(spec, keycaps, skin, bleed, kc_clip_map, "keycaps"),
        compact_legend,
        text(12.0, 174.0, "조립 순서:", "small", font_weight="700"),
        text(12.0, 177.6, "1. 베이스·키캡 날개를 안쪽에 붙여 닫습니다.", "small"),
        text(12.0, 181.2, "2. 스프링 띠 2개를 90°로 붙여 교차 접습니다.", "small"),
        text(12.0, 184.8, "3. 구멍 중앙에 붙이고 양면테이프로 키캡 부착.", "small"),
        _draw_ruler(14.0, 192.2, spec.print.ruler_mm, vertical=False),
        _draw_ruler(278.0, 65.0, spec.print.ruler_mm, vertical=True),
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
        bleed_mm=bleed,
        base_bbox=base_bbox,
    )


def _build_two_page_horizontal(spec: ClickerSpec, skin: DesignSkin, style: ThemeStyle, bleed: float) -> SheetBundle:
    """Pack long springs (>182.5mm) horizontally across 2 A4 pages (3+5 strips) with a zero-gap keycap row.

    Coordinates are tuned for clicker_1x4_large (A4 landscape, safe_margin_mm=8.0, 26mm keycap, 16x224mm springs).
    """
    pw, ph = spec.page.width_mm, spec.page.height_mm
    all_pairs = [(key_i, pair) for key_i in range(spec.base.count) for pair in ("A", "B")]

    # Page 1: base net + first 3 horizontal spring strips (1A, 1B, 2A)
    base_net = build_base_net(spec, 10.0, 15.0, bleed=bleed)
    sx0, sy1 = 10.0, 154.0
    p1_springs = [
        build_spring_strip(spec, key_i, pair, sx0, sy1 + idx * spec.spring.width_mm, horizontal=True)
        for idx, (key_i, pair) in enumerate(all_pairs[:3])
    ]

    p1_panel_clips: list[tuple[str, PanelPlacement]] = []
    p1_clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for idx, p in enumerate(base_net.panels):
        cid = f"clip-base-{idx}"
        p1_panel_clips.append((cid, p))
        p1_clip_map[(p.part, p.index, p.side)] = cid

    p1_spring_clips = [
        (
            f"clip-sp1-{i}",
            PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width),
        )
        for i, sp in enumerate(p1_springs)
    ]

    legend_items = [
        line(233.0, 20.0, 241.0, 20.0, "cut"),
        text(243.0, 20.7, "실선: 자르기 (칼선)", "small"),
        line(233.0, 24.4, 241.0, 24.4, "fold"),
        text(243.0, 25.1, "점선: 바깥 접기", "small"),
        rect(233.0, 27.6, 8.0, 2.8, "glue"),
        rect(233.0, 27.6, 8.0, 2.8, "guide"),
        text(243.0, 29.7, "빗금: 풀칠 면 (베이스·키캡)", "small"),
        text(233.0, 35.0, "키캡·스프링: 공유 칼선(간격 0)", "small"),
        text(233.0, 39.2, f"1쪽 스프링 {len(p1_springs)}장 + 2쪽 {len(all_pairs) - len(p1_springs)}장", "small"),
        text(233.0, 43.4, f"({spec.spring.width_mm:g}×{spec.spring.length_mm:g}mm, {spec.spring.cells}칸)", "small"),
        text(233.0, 47.6, "모든 스프링 가로 결 통일", "small"),
    ]
    if style.show_guides_on_art:
        legend_items.append(
            text(
                233.0,
                52.8,
                f"베이스 {spec.base.width_mm:g}×{spec.base.depth_mm:g}×{spec.base.height_mm:g} · 유격 {spec.clearance_per_side_mm:g}mm",
                "small",
            )
        )
    p1_legend = group(legend_items, gid="legend")

    p1_body = [
        text(
            14.0,
            11.2,
            f"{skin.title} — 1/2 (베이스 + 스프링 1A·1B·2A · {spec.spring.cells}칸)",
            "title",
        ),
        text(pw - 14.0, 11.2, "A4 가로 · 100% 실제 크기로 인쇄 (페이지 맞춤 해제)", "small", text_anchor="end"),
        line(14.0, 13.6, pw - 14.0, 13.6, "guide"),
        _render_base_svg_layer(spec, base_net, skin, style, bleed, p1_clip_map, show_base_caption=False),
        _render_spring_group(p1_springs, skin, style, [c[0] for c in p1_spring_clips], "springs-p1"),
        *[
            text(sp.x + sp.length + 3.5, sp.y + sp.width / 2.0, f"{sp.index + 1}{sp.pair}", "tiny")
            for sp in p1_springs
        ],
        p1_legend,
        _draw_ruler(278.0, 66.0, spec.print.ruler_mm, vertical=True),
        _draw_ruler(233.5, 136.0, spec.print.ruler_mm, vertical=False),
    ]
    page1_svg = wrap_svg(
        pw,
        ph,
        f"{spec.name} ({skin.name}) - Page 1/2",
        _make_defs(style, spec, p1_panel_clips + p1_spring_clips),
        p1_body,
        _make_css(style, spec),
    )

    # Page 2: remaining 5 horizontal spring strips (2B~4B) + 4 keycaps in one zero-gap horizontal row
    sy2 = 17.0
    p2_springs = [
        build_spring_strip(spec, key_i, pair, sx0, sy2 + idx * spec.spring.width_mm, horizontal=True)
        for idx, (key_i, pair) in enumerate(all_pairs[3:])
    ]

    span = spec.keycap.net_span_mm
    count = spec.base.count
    row_w = count * span
    kx0 = (pw - row_w) / 2.0
    ky0 = 104.0
    keycaps: list[KeycapNet] = []
    for i in range(count):
        shared: list[Side] = []
        if i > 0:
            shared.append("W")
        if i < count - 1:
            shared.append("E")
        keycaps.append(build_keycap_net(spec, i, kx0 + i * span, ky0, bleed=bleed, shared_sides=tuple(shared)))

    p2_panel_clips: list[tuple[str, PanelPlacement]] = []
    p2_clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for kc in keycaps:
        for p_idx, p in enumerate(kc.panels):
            cid = f"clip-kc{kc.index}-{p_idx}"
            p2_panel_clips.append((cid, p))
            p2_clip_map[(p.part, p.index, p.side)] = cid

    p2_spring_clips = [
        (
            f"clip-sp2-{i}",
            PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width),
        )
        for i, sp in enumerate(p2_springs)
    ]

    p2_body = [
        text(
            14.0,
            11.2,
            f"{skin.title} — 2/2 (스프링 {p2_springs[0].index + 1}{p2_springs[0].pair}~{p2_springs[-1].index + 1}{p2_springs[-1].pair} + 키캡 {count}개 · {spec.spring.cells}칸)"
            if p2_springs
            else f"{skin.title} — 2/2 (키캡 {count}개 · {spec.spring.cells}칸)",
            "title",
        ),
        text(pw - 14.0, 11.2, "A4 가로 · 100% 실제 크기로 인쇄 (페이지 맞춤 해제)", "small", text_anchor="end"),
        line(14.0, 13.6, pw - 14.0, 13.6, "guide"),
        _render_spring_group(p2_springs, skin, style, [c[0] for c in p2_spring_clips], "springs-p2"),
        *[
            text(sp.x + sp.length + 3.5, sp.y + sp.width / 2.0, f"{sp.index + 1}{sp.pair}", "tiny")
            for sp in p2_springs
        ],
        _draw_ruler(278.0, 26.0, spec.print.ruler_mm, vertical=True),
        _render_keycap_row(spec, keycaps, skin, bleed, p2_clip_map, "keycaps"),
        _draw_ruler(14.0, 186.0, spec.print.ruler_mm, vertical=False),
        text(
            82.0,
            184.5,
            f"1. 베이스·키캡 날개를 안쪽에 붙여 닫고, 같은 번호 A·B 띠를 90°로 교차 접어 높이 {spec.spring.target_rest_min_mm:g}~{spec.spring.target_rest_max_mm:g}mm를 확인합니다.",
            "small",
        ),
        text(
            82.0,
            189.0,
            "2. 길면 양 띠 끝을 잘라 높이를 맞춘 뒤 구멍 중앙과 키캡에 양면테이프로 붙입니다.",
            "small",
        ),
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
        bleed_mm=bleed,
    )


def _build_two_page(spec: ClickerSpec, skin: DesignSkin, style: ThemeStyle, bleed: float) -> SheetBundle:
    if spec.spring.length_mm > 182.5:
        return _build_two_page_horizontal(spec, skin, style, bleed)
    pw, ph = spec.page.width_mm, spec.page.height_mm

    base_x0 = 14.0
    base_y0 = 17.5
    base_net = build_base_net(spec, base_x0, base_y0, bleed=bleed)
    p1_springs = [
        build_spring_strip(spec, 0, "A", 236.0, 17.5, horizontal=False),
        build_spring_strip(spec, 0, "B", 236.0 + spec.spring.width_mm, 17.5, horizontal=False),
    ]

    p1_panel_clips: list[tuple[str, PanelPlacement]] = []
    p1_clip_map: dict[tuple[str, int | None, str | None], str] = {}
    for idx, p in enumerate(base_net.panels):
        cid = f"clip-base-{idx}"
        p1_panel_clips.append((cid, p))
        p1_clip_map[(p.part, p.index, p.side)] = cid

    p1_spring_clips = [
        (
            f"clip-sp1-{i}",
            PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width),
        )
        for i, sp in enumerate(p1_springs)
    ]

    p1_body = [
        text(14.0, 11.2, f"{skin.title} — 1/2 (보강 베이스 + 스프링 1세트)", "title"),
        text(pw - 14.0, 11.2, "A4 가로 · 100% 실제 크기로 인쇄 (페이지 맞춤 해제)", "small", text_anchor="end"),
        line(14.0, 13.6, pw - 14.0, 13.6, "guide"),
        _render_base_svg_layer(spec, base_net, skin, style, bleed, p1_clip_map),
        text(
            236.0,
            15.9,
            f"스프링 1세트 ({spec.spring.width_mm:g}×{spec.spring.length_mm:g}, {spec.spring.cells}칸 · 공유 칼선)",
            "small",
        ),
        _render_spring_group(p1_springs, skin, style, [c[0] for c in p1_spring_clips], "springs-p1"),
        _draw_legend(14.0, 165.0, style.show_guides_on_art),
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

    gx, gy, gap = 16.0, 19.0, 8.0
    span = spec.keycap.net_span_mm
    keycaps = [
        build_keycap_net(spec, 0, gx, gy, bleed=bleed),
        build_keycap_net(spec, 1, gx + span + gap, gy, bleed=bleed),
        build_keycap_net(spec, 2, gx, gy + span + gap, bleed=bleed),
        build_keycap_net(spec, 3, gx + span + gap, gy + span + gap, bleed=bleed),
    ]
    p2_springs: list[SpringStripNet] = []
    sx0, sy0 = 174.0, 17.5
    slot_idx = 0
    for key_i in range(1, spec.base.count):
        for pair in ("A", "B"):
            p2_springs.append(
                build_spring_strip(
                    spec,
                    key_i,
                    pair,
                    sx0 + slot_idx * spec.spring.width_mm,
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
        (
            f"clip-sp2-{i}",
            PanelPlacement("spring", sp.index, None, sp.length, sp.width, "", 0.0, 0.0, sp.length, sp.width),
        )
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
        text(16.0, 186.9, "2. 스프링 띠 2개를 90°로 붙여 교차 접습니다.", "small"),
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
            15.9,
            f"스프링 3세트 (각 {spec.spring.width_mm:g}×{spec.spring.length_mm:g} mm, {spec.spring.cells}칸 · 공유 칼선)",
            "small",
        ),
        _render_spring_group(p2_springs, skin, style, [c[0] for c in p2_spring_clips], "springs-p2"),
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
        bleed_mm=bleed,
    )


def build_sheets(spec: ClickerSpec, skin: DesignSkin) -> SheetBundle:
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm
    # Try compact 1-page layout first; fall back to 2-page layout if actual validation fails.
    compact = _build_compact_single_page(spec, skin, style, bleed)
    if validate_layout(
        spec,
        compact.base_net,
        compact.keycaps,
        compact.p1_springs,
        compact.p2_springs,
        bleed=bleed,
        base_bbox=compact.base_bbox,
    ).ok:
        return compact
    return _build_two_page(spec, skin, style, bleed)
