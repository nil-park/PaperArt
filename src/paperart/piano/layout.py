"""A4 landscape 3-sheet layout engine for the 1-octave hinged paper mini piano."""

from __future__ import annotations

from dataclasses import dataclass

from ..guides import draw_ruler, stroke_line, stroke_path
from ..net import BBox, PanelPlacement
from ..presets import ThemeStyle
from ..svg import fmt, group, line, path_d, poly, rect, text, wrap_svg
from .designs.base import PianoBoxCtx, PianoKeyCtx, PianoSkin, PianoSpringCtx, PianoTrayCtx
from .geometry import (
    BoxTubeNet,
    KeelRibNet,
    KeyNet,
    SpringGridNet,
    TrayNet,
    build_black_key_net,
    build_front_rail_net,
    build_header_box_net_rotated,
    build_keel_rib_net,
    build_rear_box_net,
    build_spring_grid,
    build_tray_net,
    build_white_key_net,
)
from .spec import (
    BLACK_SPRING_FRONT_INSET_MM,
    WHITE_SPRING_FRONT_INSET_MM,
    PianoSpec,
    compute_key_slots,
)


@dataclass(frozen=True)
class PianoSheetBundle:
    pages_svg: tuple[str, str, str]
    black_keys: list[KeyNet]
    white_keys: list[KeyNet]
    keel_ribs: list[KeelRibNet]
    tray: TrayNet
    rear_box: BoxTubeNet
    front_rail: BoxTubeNet
    header_box: BoxTubeNet
    black_springs: SpringGridNet
    white_springs: SpringGridNet
    p1_reserved: tuple[tuple[str, BBox], ...]
    p2_reserved: tuple[tuple[str, BBox], ...]
    p3_reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float


def _make_defs(
    style: ThemeStyle,
    panels: list[tuple[str, PanelPlacement]],
    poly_clips: list[tuple[str, tuple[tuple[float, float], ...]]],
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
    for cid, pts in poly_clips:
        defs.append(f'<clipPath id="{cid}"><path d="{path_d(pts, closed=True)}"/></clipPath>')
    return defs


def _make_css(style: ThemeStyle, spec: PianoSpec) -> str:
    p = spec.print
    font = '"Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif'
    return (
        f"      .cut-halo  {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.cut_stroke_mm * 2.05, 0.72))}; stroke-linejoin: round; stroke-linecap: round; opacity: 0.85; }}\n"
        f"      .cut       {{ fill: none; stroke: {style.cut_color}; stroke-width: {fmt(p.cut_stroke_mm)}; stroke-linejoin: round; stroke-linecap: round; }}\n"
        f"      .fold-halo   {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.fold_stroke_mm * 2.0, 0.50))}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; opacity: 0.70; }}\n"
        f"      .fold        {{ fill: none; stroke: {style.fold_color}; stroke-width: {fmt(p.fold_stroke_mm)}; stroke-dasharray: 2.0 1.4; stroke-linecap: butt; }}\n"
        f"      .valley-halo {{ fill: none; stroke: #ffffff; stroke-width: {fmt(max(p.fold_stroke_mm * 2.0, 0.50))}; stroke-dasharray: 3.0 1.1 0.6 1.1; stroke-linecap: butt; opacity: 0.75; }}\n"
        f"      .valley      {{ fill: none; stroke: {style.text_color}; stroke-width: {fmt(max(p.fold_stroke_mm, 0.28))}; stroke-dasharray: 3.0 1.1 0.6 1.1; stroke-linecap: butt; }}\n"
        f"      .hinge       {{ fill: none; stroke: {style.text_color}; stroke-width: {fmt(max(p.fold_stroke_mm, 0.28))}; stroke-dasharray: 0.9 0.9; }}\n"
        f"      .guide     {{ fill: none; stroke: {style.guide_color}; stroke-width: {fmt(p.guide_stroke_mm)}; stroke-dasharray: 1.0 1.0; }}\n"
        f"      .marker-b  {{ fill: #d8e5f5; fill-opacity: 0.55; stroke: #5a7ba8; stroke-width: 0.18; stroke-dasharray: 0.9 0.7; }}\n"
        f"      .marker-w  {{ fill: #ffffff; fill-opacity: 0.65; stroke: #777777; stroke-width: 0.18; stroke-dasharray: 0.9 0.7; }}\n"
        f"      .glue      {{ fill: url(#glueHatch); stroke: none; }}\n"
        f"      .title {{ font-family: {font}; font-size: 3.1px; font-weight: 700; fill: {style.text_color}; }}\n"
        f"      .label {{ font-family: {font}; font-size: 2.2px; font-weight: 700; fill: #222222; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .small {{ font-family: {font}; font-size: 1.95px; fill: {style.muted_text_color}; }}\n"
        f"      .tiny  {{ font-family: {font}; font-size: 1.65px; fill: #444444; text-anchor: middle; dominant-baseline: central; }}\n"
        f"      .dim   {{ font-family: {font}; font-size: 1.85px; fill: {style.muted_text_color}; text-anchor: middle; }}"
    )


def _wall_clip_polygon(kn: KeyNet, p: PanelPlacement, spec: PianoSpec) -> tuple[tuple[float, float], ...] | None:
    """Return local chamfered polygon clip for beveled key side walls so art never pokes past the cut."""
    k = spec.keyboard
    c = k.rear_chamfer_mm
    if p.part == "black_wall":
        rd = k.black_rear_drop_mm
        if p.side == "W":
            return ((0.0, 0.0), (p.width, 0.0), (p.width, p.height), (c, p.height), (0.0, rd))
        if p.side == "E":
            return ((0.0, 0.0), (p.width, 0.0), (p.width, rd), (p.width - c, p.height), (0.0, p.height))
    if p.part == "white_wall":
        if kn.slot.shape == "L_right" and p.side == "W":
            return ((0.0, 0.0), (p.width, 0.0), (p.width, p.height), (c, p.height))
        if kn.slot.shape == "L_left" and p.side == "E":
            return ((0.0, 0.0), (p.width, 0.0), (p.width - c, p.height), (0.0, p.height))
    return None


def _tray_wall_clip_polygon(p: PanelPlacement, spec: PianoSpec) -> tuple[tuple[float, float], ...] | None:
    """Return the stepped clip polygon for a tray side wall in panel-local coordinates."""
    if p.part != "tray_wall":
        return None
    h = spec.housing
    wh = h.tray_wall_height_mm
    wf = h.tray_front_wall_height_mm
    rd = h.rear_box_depth_mm
    wt = h.tray_wall_taper_mm
    if wf >= wh:
        return None
    if p.side == "W":
        return ((0.0, 0.0), (p.width, 0.0), (p.width, wf), (rd + wt, wf), (rd, wh), (0.0, wh))
    if p.side == "E":
        return ((0.0, 0.0), (p.width, 0.0), (p.width, wh), (p.width - rd, wh), (p.width - rd - wt, wf), (0.0, wf))
    return None


def _render_key_layer(
    spec: PianoSpec,
    kn: KeyNet,
    skin: PianoSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
    poly_clip_map: dict[str, str],
) -> str:
    art: list[str] = []
    if kn.slot.is_black:
        for p in kn.panels:
            cid = clip_map[(p.part, p.index, p.side)]
            ctx = PianoKeyCtx(
                note=kn.slot.note,
                is_black=True,
                part=p.part,
                width=p.width,
                height=p.height,
                bleed=bleed,
                side=p.side,
            )
            frag = skin.paint_black_key(ctx)
            if frag:
                art.append(group([frag], transform=p.transform, clip_path=cid))
    else:
        top_cid = poly_clip_map[kn.slot.note]
        for p in kn.panels:
            ctx = PianoKeyCtx(
                note=kn.slot.note,
                is_black=False,
                part=p.part,
                width=p.width,
                height=p.height,
                bleed=bleed,
                side=p.side,
            )
            frag = skin.paint_white_key(ctx)
            if not frag:
                continue
            if p.part == "white_top":
                # Clip L/T top face in page coords so cutout notch and hinge tab stay crisp.
                art.append(group([group([frag], transform=p.transform)], clip_path=top_cid))
            else:
                cid = clip_map[(p.part, p.index, p.side)]
                art.append(group([frag], transform=p.transform, clip_path=cid))

    tabs_bg = [poly(t.points, "glue") for t in kn.tabs]
    # Shade hinge tab lightly so glue placement stays obvious without hurting readability.
    sx0, sy0, sx1, sy1 = kn.stem_box
    hinge_bg = [rect(sx0, sy0, sx1 - sx0, sy1 - sy0, "glue")]

    lines: list[str] = []
    for a, b in kn.fold_segments:
        if abs(a[1] - kn.hinge_y) < 1e-6 and abs(b[1] - kn.hinge_y) < 1e-6:
            if kn.slot.is_black:
                # Black key hinge folds inward (valley) opposite to rear_drop face.
                lines.extend([line(a[0], a[1], b[0], b[1], "valley-halo"), line(a[0], a[1], b[0], b[1], "valley")])
            else:
                lines.extend(stroke_line(a[0], a[1], b[0], b[1], "hinge"))
        else:
            lines.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
    lines.extend(stroke_path(path_d(kn.outer_contour, closed=True), "cut"))

    guides: list[str] = []
    if style.show_guides_on_art:
        fx0, fy0, fx1, fy1 = kn.front_box
        guides.append(text((fx0 + fx1) / 2.0, (fy0 + fy1) / 2.0 - 2.0, kn.slot.note, "label"))
        guides.append(text((sx0 + sx1) / 2.0, (sy0 + sy1) / 2.0, "힌지", "tiny"))
        if kn.keel_guide is not None:
            gx0, gy0, gx1, gy1 = kn.keel_guide
            guides.append(rect(gx0, gy0, gx1 - gx0, gy1 - gy0, "guide"))
        if kn.spring_guide is not None:
            gx0, gy0, gx1, gy1 = kn.spring_guide
            guides.append(rect(gx0, gy0, gx1 - gx0, gy1 - gy0, "guide"))
            guides.append(text((gx0 + gx1) / 2.0, (gy0 + gy1) / 2.0, "스프링", "tiny"))

    return group(tabs_bg + hinge_bg + art + lines + guides, gid=f"key-{kn.slot.note}")


def _render_keel_rib(rib: KeelRibNet, style: ThemeStyle) -> str:
    sx0, sy0, sx1, sy1 = rib.spine_rect
    items: list[str] = [rect(sx0, sy0, sx1 - sx0, sy1 - sy0, "glue")]
    for a, b in rib.fold_segments:
        items.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
    items.extend(stroke_path(path_d(rib.outer_contour, closed=True), "cut"))
    # Always label keel ribs because they are hidden under D/G/A keys after assembly.
    items.append(text((sx0 + sx1) / 2.0, (sy0 + sy1) / 2.0, rib.note, "tiny"))
    items.append(text((sx0 + sx1) / 2.0, sy1 - 3.5, "앞", "tiny"))
    return group(items, gid=f"keel-{rib.note}")


def _render_tray(
    tray: TrayNet,
    skin: PianoSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
) -> str:
    art: list[str] = []
    for p in tray.panels:
        cid = clip_map[(p.part, p.index, p.side)]
        frag = skin.paint_tray(PianoTrayCtx(part=p.part, width=p.width, height=p.height, bleed=bleed, side=p.side))
        if frag:
            art.append(group([frag], transform=p.transform, clip_path=cid))
    lines: list[str] = []
    for a, b in tray.fold_segments:
        # Tray side walls fold inward (printed floor guides face up inside the box).
        lines.extend([line(a[0], a[1], b[0], b[1], "valley-halo"), line(a[0], a[1], b[0], b[1], "valley")])
    lines.extend(stroke_path(path_d(tray.outer_contour, closed=True), "cut"))

    # Always draw tray floor placement guides because they are hidden once keys and boxes are glued.
    guides: list[str] = []
    rx0, ry0, rx1, ry1 = tray.rear_box_guide
    guides.append(rect(rx0, ry0, rx1 - rx0, ry1 - ry0, "guide"))
    guides.append(text((rx0 + rx1) / 2.0, (ry0 + ry1) / 2.0, "뒤쪽 박스 부착 위치", "tiny"))
    fx0, fy0, fx1, fy1 = tray.front_rail_guide
    guides.append(rect(fx0, fy0, fx1 - fx0, fy1 - fy0, "guide"))
    guides.append(text((fx0 + fx1) / 2.0, (fy0 + fy1) / 2.0, "앞쪽 레일 부착 위치", "tiny"))
    for note, sx0, sy0, sx1, sy1 in tray.spring_guides:
        guides.append(rect(sx0, sy0, sx1 - sx0, sy1 - sy0, "guide"))
        guides.append(text((sx0 + sx1) / 2.0, (sy0 + sy1) / 2.0, note, "tiny"))
    return group(art + lines + guides, gid="tray")


def _render_box_tube(
    box: BoxTubeNet,
    skin: PianoSkin,
    style: ThemeStyle,
    bleed: float,
    clip_map: dict[tuple[str, int | None, str | None], str],
    spec: PianoSpec,
) -> str:
    art: list[str] = []
    for p in box.panels:
        cid = clip_map[(p.part, p.index, p.side)]
        frag = skin.paint_box(
            PianoBoxCtx(box=box.part, part=p.part, width=p.width, height=p.height, bleed=bleed, side=p.side)
        )
        if frag:
            art.append(group([frag], transform=p.transform, clip_path=cid))
    tabs_bg = [poly(t.points, "glue") for t in box.tabs]
    marker_items: list[str] = []
    for slot, mx0, my0, mx1, my1 in box.markers:
        cls = "marker-b" if slot.is_black else "marker-w"
        marker_items.append(rect(mx0, my0, mx1 - mx0, my1 - my0, cls))
        marker_items.append(text((mx0 + mx1) / 2.0, (my0 + my1) / 2.0, slot.note, "tiny"))
    lines: list[str] = []
    for a, b in box.fold_segments:
        lines.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
    lines.extend(stroke_path(path_d(box.outer_contour, closed=True), "cut"))
    tab_labels = [text(t.label_pos[0], t.label_pos[1], t.label, "tiny") for t in box.tabs if t.label]
    if box.hinge_edge_segment is not None and style.show_guides_on_art:
        a, b = box.hinge_edge_segment
        tab_labels.append(
            text(
                (a[0] + b[0]) / 2.0,
                a[1] - spec.keyboard.hinge_tab_depth_mm - 2.2,
                "힌지 선(앞 모서리)에는 풀칠 금지",
                "tiny",
            )
        )
    if style.show_guides_on_art and box.part == "rear_box":
        tab_labels.append(
            text(box.x0 + box.depth + box.width / 2.0, box.y0 + box.height / 2.0, "뒤쪽 박스 뒷면", "tiny")
        )
    elif style.show_guides_on_art and box.part == "front_rail":
        tab_labels.append(
            text(box.x0 + box.depth + box.width / 2.0, box.y0 + box.height + box.depth / 2.0, "앞쪽 레일 상면", "tiny")
        )
    elif style.show_guides_on_art and box.part == "header_box":
        cx = box.x0 + spec.housing.box_glue_tab_mm + box.height + box.depth / 2.0
        cy = box.y0 + box.height + box.width / 2.0
        tab_labels.append(text(cx, cy, "상단 헤더 상면", "tiny", transform=f"rotate(90 {fmt(cx)} {fmt(cy)})"))
    return group(tabs_bg + art + marker_items + lines + tab_labels, gid=box.part)


def _render_spring_grid(sp: SpringGridNet, skin: PianoSkin, style: ThemeStyle) -> str:
    art: list[str] = []
    for i in range(sp.strips):
        sx = sp.x0 + i * sp.strip_width
        frag = skin.paint_spring_strip(
            PianoSpringCtx(
                group=sp.group_name,
                index=i,
                width=sp.strip_width,
                length=sp.total_length,
                cells=sp.cells,
            )
        )
        if frag:
            art.append(group([frag], transform=f"translate({fmt(sx)} {fmt(sp.y0)})"))
    lines: list[str] = []
    for a, b in sp.fold_segments:
        lines.extend(stroke_line(a[0], a[1], b[0], b[1], "fold"))
    # Draw perimeter cut lines first, interior shared vertical cuts cleanly.
    for a, b in sp.cut_segments:
        lines.extend(stroke_line(a[0], a[1], b[0], b[1], "cut"))
    labels: list[str] = []
    if style.show_guides_on_art:
        prefix = "검" if sp.group_name == "black" else "흰"
        for i in range(sp.strips):
            cx = sp.x0 + (i + 0.5) * sp.strip_width
            labels.append(text(cx, sp.y0 + sp.cell_pitch / 2.0, f"{prefix}{i + 1}", "tiny"))
            labels.append(text(cx, sp.y0 + sp.total_length - sp.cell_pitch / 2.0, "끝", "tiny"))
    return group(art + lines + labels, gid=f"{sp.group_name}-springs")


def build_sheets(spec: PianoSpec, skin: PianoSkin) -> PianoSheetBundle:
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm
    whites, blacks = compute_key_slots(spec)
    k = spec.keyboard
    h = spec.housing

    # --- Sheet 1: 5 black keys + base tray + 5 black-key accordion springs ---
    black_keys: list[KeyNet] = []
    bk_w = k.black_width_mm + 2.0 * k.black_wall_height_mm
    bk_x = 10.0
    for slot in blacks:
        black_keys.append(build_black_key_net(spec, slot, bk_x, 16.0, bleed=bleed))
        bk_x += bk_w + 3.0
    tray = build_tray_net(spec, 10.0, 94.0, bleed=bleed)
    black_springs = build_spring_grid(
        "black",
        207.0,
        96.0,
        strips=k.black_count,
        strip_width=spec.spring.black_width_mm,
        cells=spec.spring.black_cells,
        cell_pitch=spec.spring.black_cell_pitch_mm,
    )
    p1_reserved: tuple[tuple[str, BBox], ...] = (
        ("title", (10.0, 9.0, 220.0, 14.5)),
        ("horizontal ruler", (10.0, 191.5, 66.0, 201.5)),
        ("notes", (72.0, 192.5, 274.0, 201.5)),
        ("vertical ruler", (272.0, 95.0, 288.0, 152.0)),
    )

    # --- Sheet 2: 4 L-keys + 2 keel ribs (row 1), 3 T-keys + 1 keel rib + 7 white springs (row 2) ---
    l_slots = [s for s in whites if s.shape != "T"]
    t_slots = [s for s in whites if s.shape == "T"]
    white_keys: list[KeyNet] = []
    wk_w = k.white_front_width_mm + 2.0 * k.white_wall_height_mm
    lx = 10.0
    for slot in l_slots:
        white_keys.append(build_white_key_net(spec, slot, lx, 16.0, bleed=bleed))
        lx += wk_w + 4.0
    tx = 10.0
    for slot in t_slots:
        white_keys.append(build_white_key_net(spec, slot, tx, 106.0, bleed=bleed))
        tx += wk_w + 4.0
    white_keys.sort(key=lambda kn: kn.slot.index)

    rib_w = spec.keel_rib.net_width_mm
    keel_ribs = [
        build_keel_rib_net(spec, 0, t_slots[0].note, 207.0, 18.0),
        build_keel_rib_net(spec, 1, t_slots[1].note, 207.0 + rib_w + 4.0, 18.0),
        build_keel_rib_net(spec, 2, t_slots[2].note, 158.0, 110.0),
    ]
    white_springs = build_spring_grid(
        "white",
        192.0,
        109.0,
        strips=k.white_count,
        strip_width=spec.spring.white_width_mm,
        cells=spec.spring.white_cells,
        cell_pitch=spec.spring.white_cell_pitch_mm,
    )
    p2_reserved: tuple[tuple[str, BBox], ...] = (
        ("title", (10.0, 9.0, 220.0, 14.5)),
        ("horizontal ruler", (207.0, 76.0, 266.0, 88.0)),
        ("notes", (207.0, 90.0, 286.0, 104.0)),
        ("vertical ruler", (274.0, 17.0, 289.0, 74.0)),
        ("footer note", (10.0, 194.0, 276.0, 201.0)),
    )

    # --- Sheet 3: rear box + front rail + rotated header box ---
    rear_box = build_rear_box_net(spec, 10.0, 17.0, bleed=bleed)
    front_rail = build_front_rail_net(spec, 18.0, 108.0, bleed=bleed)
    header_box = build_header_box_net_rotated(spec, 209.0, 11.0, bleed=bleed)
    p3_reserved: tuple[tuple[str, BBox], ...] = (
        ("title", (10.0, 9.0, 200.0, 14.5)),
        ("vertical ruler", (196.0, 106.0, 208.5, 165.0)),
        ("horizontal ruler", (10.0, 183.0, 66.0, 196.0)),
        ("notes", (73.0, 164.0, 202.0, 200.0)),
    )

    # Validation runs in build.py (and tests) so CLI errors print cleanly without tracebacks or duplicate runs.
    # Build clip maps across all 3 pages
    all_panels: list[tuple[str, PanelPlacement]] = []
    clip_map: dict[tuple[str, int | None, str | None], str] = {}
    poly_clips: list[tuple[str, tuple[tuple[float, float], ...]]] = []
    poly_clip_map: dict[str, str] = {}
    for owner in (*black_keys, *white_keys):
        for i, p in enumerate(owner.panels):
            wpoly = _wall_clip_polygon(owner, p, spec)
            if wpoly is not None:
                cid = f"cp_{owner.slot.note.replace('#', 's')}_{p.part}_{p.side or 'C'}_{i}"
                clip_map[(p.part, p.index, p.side)] = cid
                poly_clips.append((cid, wpoly))
            else:
                cid = f"cp_{owner.slot.note.replace('#', 's')}_{p.part}_{p.side or 'C'}_{i}"
                clip_map[(p.part, p.index, p.side)] = cid
                all_panels.append((cid, p))
    for i, p in enumerate(tray.panels):
        cid = f"cp_tray_{p.part}_{p.side or 'C'}_{i}"
        clip_map[(p.part, p.index, p.side)] = cid
        tpoly = _tray_wall_clip_polygon(p, spec)
        if tpoly is not None:
            poly_clips.append((cid, tpoly))
        else:
            all_panels.append((cid, p))
    for box in (rear_box, front_rail, header_box):
        for i, p in enumerate(box.panels):
            cid = f"cp_{box.part}_{p.part}_{p.side or 'C'}_{i}"
            clip_map[(p.part, p.index, p.side)] = cid
            all_panels.append((cid, p))

    for wk in white_keys:
        cid = f"poly_{wk.slot.note}"
        poly_clip_map[wk.slot.note] = cid
        poly_clips.append((cid, wk.top_polygon))

    defs = _make_defs(style, all_panels, poly_clips)
    css = _make_css(style, spec)
    pw, ph = spec.page.width_mm, spec.page.height_mm
    rl = spec.print.ruler_mm

    # Page 1 SVG
    p1_body = [
        text(10.0, 12.8, f"{skin.title} — 1/3 (검은 건반 · 트레이 · 검은 건반 스프링)", "title"),
        *[_render_key_layer(spec, bk, skin, style, bleed, clip_map, poly_clip_map) for bk in black_keys],
        _render_tray(tray, skin, style, bleed, clip_map),
        _render_spring_grid(black_springs, skin, style),
        draw_ruler(10.0, 194.2, rl, vertical=False),
        draw_ruler(279.0, 100.0, rl, vertical=True),
        group(
            [
                text(
                    74.0,
                    195.2,
                    "실선: 자르기 · 점선: 산접기(인쇄면이 바깥) · 일점쇄선: 골접기(인쇄면이 안쪽, 트레이 측벽·검은 건반 힌지).",
                    "small",
                ),
                text(
                    74.0,
                    199.0,
                    (
                        f"트레이 내폭 {spec.tray_inner_width_mm:g}mm(바깥면 흰색) · 스프링 지그재그 접기(윗면 가이드는 핀으로 뒷면에 표시)."
                        if style.show_guides_on_art
                        else f"트레이 내폭 {spec.tray_inner_width_mm:g}mm(바깥면 흰색) · 검은 건반 스프링은 앞쪽 접는 선에서 {BLACK_SPRING_FRONT_INSET_MM:g}mm 안쪽에 부착."
                    ),
                    "small",
                ),
            ],
            gid="p1-notes",
        ),
    ]
    page1_svg = wrap_svg(pw, ph, f"{skin.title} (Page 1/3)", defs, p1_body, css)

    # Page 2 SVG
    p2_body = [
        text(10.0, 12.8, f"{skin.title} — 2/3 (흰 건반 7개 · 용골 리브 · 흰 건반 스프링)", "title"),
        *[_render_key_layer(spec, wk, skin, style, bleed, clip_map, poly_clip_map) for wk in white_keys],
        *[_render_keel_rib(rib, style) for rib in keel_ribs],
        _render_spring_grid(white_springs, skin, style),
        draw_ruler(208.0, 80.5, rl, vertical=False),
        draw_ruler(279.0, 22.0, rl, vertical=True),
        group(
            [
                text(208.0, 93.0, "용골 리브 3개는 D·G·A 밑면에", "small"),
                text(208.0, 96.8, "빗금 면을 붙여 U자로 세웁니다.", "small"),
                text(208.0, 100.6, "힌지 선은 칼로 깊게 긋지 마세요.", "small"),
            ],
            gid="p2-notes",
        ),
        text(
            10.0,
            198.2,
            (
                "실선: 자르기 · 점선: 산접기(인쇄면이 바깥) · 굵은 점선: 흰 건반 힌지(접지 않고 부착) · 윗면 스프링/리브 가이드는 핀으로 뒷면에 표시 · 스프링 공유 칼선(간격 0)."
                if style.show_guides_on_art
                else f"실선: 자르기 · 점선: 산접기(인쇄면이 바깥) · 굵은 점선: 흰 건반 힌지(접지 않고 부착) · 스프링은 앞쪽 접는 선에서 {WHITE_SPRING_FRONT_INSET_MM:g}mm 안쪽, 리브는 힌지 선에서 {spec.keel_rib.start_y_mm:g}mm 앞쪽부터 부착."
            ),
            "small",
        ),
    ]
    page2_svg = wrap_svg(pw, ph, f"{skin.title} (Page 2/3)", defs, p2_body, css)

    # Page 3 SVG
    p3_body = [
        text(10.0, 12.8, f"{skin.title} — 3/3 (뒤쪽 박스 · 앞쪽 레일 · 상단 헤더)", "title"),
        _render_box_tube(rear_box, skin, style, bleed, clip_map, spec),
        _render_box_tube(front_rail, skin, style, bleed, clip_map, spec),
        _render_box_tube(header_box, skin, style, bleed, clip_map, spec),
        draw_ruler(10.0, 188.0, rl, vertical=False),
        draw_ruler(201.0, 112.0, rl, vertical=True),
        group(
            [
                text(74.0, 166.5, "1. 건반·리브·박스 3개 조립(끝 마개 탭은 모두 안쪽에 부착).", "small"),
                text(74.0, 170.3, "2. 뒤쪽 박스를 트레이 뒤에 붙입니다.", "small"),
                text(74.0, 174.1, "3. 스프링 아래쪽 끝을 트레이 가이드에 붙입니다.", "small"),
                text(
                    74.0,
                    177.9,
                    "4. 힌지 탭 빗금 반대 면을 마커에(힌지 선 풀칠 금지), 스프링 위쪽을 건반 밑면에 붙입니다.",
                    "small",
                ),
                text(74.0, 181.7, "5. 건반을 눌러 움직임을 확인합니다.", "small"),
                text(
                    74.0,
                    185.5,
                    f"6. 헤더 날개를 안쪽으로 산접기해 뒤쪽 박스 윗면({h.header_setback_mm:g}mm 물림)에, 앞쪽 레일은 {h.front_rail_gap_mm:g}mm 띄워 붙입니다.",
                    "small",
                ),
            ],
            gid="p3-notes",
        ),
    ]
    page3_svg = wrap_svg(pw, ph, f"{skin.title} (Page 3/3)", defs, p3_body, css)

    return PianoSheetBundle(
        pages_svg=(page1_svg, page2_svg, page3_svg),
        black_keys=black_keys,
        white_keys=white_keys,
        keel_ribs=keel_ribs,
        tray=tray,
        rear_box=rear_box,
        front_rail=front_rail,
        header_box=header_box,
        black_springs=black_springs,
        white_springs=white_springs,
        p1_reserved=p1_reserved,
        p2_reserved=p2_reserved,
        p3_reserved=p3_reserved,
        bleed_mm=bleed,
    )
