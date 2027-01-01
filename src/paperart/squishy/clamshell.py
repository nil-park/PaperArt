"""A4 landscape one-piece clamshell layout and validation for thick paper squishies."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..guides import draw_ruler, stroke_path
from ..net import BBox, ValidationReport, bbox, check_bbox_in_page, check_outer_simple, rects_overlap
from ..svg import Point, fmt, group, path_d, text, wrap_svg
from .designs.base import HalfName, SquishyBandCtx, SquishyPartCtx, SquishySkin
from .layout import build_squishy_css
from .spec import SquishySpec


@dataclass(frozen=True)
class ClamshellFlap:
    ctx: SquishyBandCtx
    half: HalfName
    segment_index: int
    p0: Point
    p1: Point
    mid_angle_rad: float
    is_bridge: bool = False


@dataclass(frozen=True)
class ClamshellSheetBundle:
    spec: SquishySpec
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[tuple[Point, Point], ...]
    flaps: tuple[ClamshellFlap, ...]
    pages_svg: tuple[str, ...]
    reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float


def _polar(center: Point, radius: float, angle_rad: float) -> Point:
    return (center[0] + radius * math.cos(angle_rad), center[1] + radius * math.sin(angle_rad))


def _fold_segment_d(segments: tuple[tuple[Point, Point], ...]) -> str:
    return " ".join(f"M {fmt(p0[0])} {fmt(p0[1])} L {fmt(p1[0])} {fmt(p1[1])}" for p0, p1 in segments)


def _append_unique(pts: list[Point], pt: Point) -> None:
    if not pts or math.hypot(pt[0] - pts[-1][0], pt[1] - pts[-1][1]) > 1e-9:
        pts.append(pt)


def _shift_pt(pt: Point, dx: float, dy: float) -> Point:
    return (pt[0] + dx, pt[1] + dy)


def _band_ctx(
    part_id: str, band_index: int, side_count: int, chord: float, height: float, bleed: float
) -> SquishyBandCtx:
    return SquishyBandCtx(
        part_id=part_id,
        role="outer",
        band_index=band_index,
        band_count=side_count,
        width_mm=chord,
        height_mm=height,
        full_length_mm=chord * side_count,
        bleed_mm=bleed,
    )


def _flap_trapezoid_local(
    chord: float,
    depth: float,
    taper: float,
    *,
    v_top: float,
    v_bottom: float,
    side_pad: float = 0.0,
) -> tuple[Point, ...]:
    t_bot = taper * (v_bottom / depth)
    t_top = taper * (max(0.0, v_top) / depth)
    return (
        (t_top - side_pad, v_top),
        (chord - t_top + side_pad, v_top),
        (chord - t_bot + side_pad, v_bottom),
        (t_bot - side_pad, v_bottom),
    )


def validate_clamshell_spec(spec: SquishySpec) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    cs = spec.clamshell
    if cs is None:
        errors.append("Clamshell spec missing clamshell dimensions.")
        return ValidationReport(errors=errors, warnings=warnings)
    if spec.paper.gsm <= 0 or not math.isfinite(spec.paper.thickness_mm) or spec.paper.thickness_mm <= 0.0:
        errors.append("Paper gsm and thickness_mm must be finite and > 0.")
    if (
        not math.isfinite(cs.diameter_mm)
        or not math.isfinite(cs.height_mm)
        or cs.diameter_mm <= 0.0
        or cs.height_mm <= 0.0
    ):
        errors.append("clamshell diameter_mm and height_mm must be finite and > 0.")
    if cs.side_count < 6 or cs.side_count % 2 != 0:
        errors.append(f"clamshell side_count ({cs.side_count}) must be even and >= 6.")
    if not math.isfinite(cs.flap_depth_mm) or cs.flap_depth_mm <= 0.0:
        errors.append(f"clamshell flap_depth_mm ({cs.flap_depth_mm:g}) must be finite and > 0.")
    if not math.isfinite(cs.flap_taper_deg) or not 0.0 <= cs.flap_taper_deg <= 30.0:
        errors.append(f"clamshell flap_taper_deg ({cs.flap_taper_deg:g}) must be finite and in [0, 30].")
    if not math.isfinite(spec.print.bleed_mm) or spec.print.bleed_mm < 0.0:
        errors.append(f"print.bleed_mm ({spec.print.bleed_mm:g}) must be finite and >= 0.")
    if not errors:
        if cs.flap_depth_mm > cs.height_mm:
            errors.append(f"flap_depth_mm ({cs.flap_depth_mm:g}) must not exceed height_mm ({cs.height_mm:g}).")
        if cs.overlap_mm < 2.0:
            errors.append(
                f"Flap overlap ({cs.overlap_mm:.2f} mm) must be >= 2.0 mm (increase flap_depth_mm or reduce height_mm)."
            )
        taper = cs.flap_depth_mm * math.tan(math.radians(cs.flap_taper_deg))
        tip_w = cs.chord_mm - 2.0 * taper
        if tip_w < 5.0:
            errors.append(f"Flap tip width ({tip_w:.2f} mm) must be >= 5.0 mm.")
        # Exact horizontal reach of the bridge-adjacent flap tip toward the bridge midpoint.
        sector = 2.0 * math.pi / cs.side_count
        reach_x = cs.flap_depth_mm * math.cos(sector) - taper * math.sin(sector)
        if reach_x >= cs.height_mm * 0.5 - 0.5:
            errors.append(
                f"Flaps next to the bridge collide (reach {reach_x:.2f} mm >= half bridge {cs.height_mm * 0.5:.2f} mm); "
                "reduce side_count or flap_depth_mm."
            )
    return ValidationReport(errors=errors, warnings=warnings)


def _polygon_vertices(center: Point, radius: float, side_count: int) -> tuple[Point, ...]:
    sector = 2.0 * math.pi / side_count
    return tuple(_polar(center, radius, (k - 0.5) * sector) for k in range(side_count))


def build_clamshell_sheets(spec: SquishySpec, skin: SquishySkin) -> ClamshellSheetBundle:
    if spec.clamshell is None:
        raise ValueError("build_clamshell_sheets requires a clamshell-mode SquishySpec.")
    cs = spec.clamshell
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm
    pg = spec.page
    m = pg.safe_margin_mm

    n = cs.side_count
    sector = 2.0 * math.pi / n
    radius = cs.radius_mm
    apothem = cs.apothem_mm
    chord = cs.chord_mm
    height = cs.height_mm
    depth = cs.flap_depth_mm
    taper = depth * math.tan(math.radians(cs.flap_taper_deg))
    half_bridge_idx = n // 2

    # Build relative to top_origin=(0, 0), then shift by exact outer bbox so any even side_count >= 6 aligns cleanly.
    top_origin: Point = (0.0, 0.0)
    bot_origin: Point = (2.0 * apothem + height, 0.0)

    raw_outer: list[Point] = []
    raw_folds: list[tuple[Point, Point]] = []
    raw_flaps: list[ClamshellFlap] = []

    def _add_flap_side(half: HalfName, center: Point, seg_idx: int) -> None:
        a0 = (seg_idx - 0.5) * sector
        a1 = (seg_idx + 0.5) * sector
        mid_a = seg_idx * sector
        p0 = _polar(center, radius, a0)
        p1 = _polar(center, radius, a1)
        nx, ny = math.cos(mid_a), math.sin(mid_a)
        tx, ty = (p1[0] - p0[0]) / chord, (p1[1] - p0[1]) / chord
        t0: Point = (p0[0] + nx * depth + tx * taper, p0[1] + ny * depth + ty * taper)
        t1: Point = (p1[0] + nx * depth - tx * taper, p1[1] + ny * depth - ty * taper)
        _append_unique(raw_outer, p0)
        _append_unique(raw_outer, t0)
        _append_unique(raw_outer, t1)
        raw_folds.append((p0, p1))
        # Local +x runs p1->p0 (decreasing angle); pair bottom[k] with top[(n//2 - k) % n] when folded shut.
        band_idx = (n - seg_idx) % n if half == "top" else (seg_idx + half_bridge_idx) % n
        raw_flaps.append(
            ClamshellFlap(
                ctx=_band_ctx(f"flap_{half}_{seg_idx}", band_idx, n, chord, height, bleed),
                half=half,
                segment_index=seg_idx,
                p0=p0,
                p1=p1,
                mid_angle_rad=mid_a,
            )
        )

    for k in range(1, n):
        _add_flap_side("top", top_origin, k)
    top_bridge_p0 = _polar(top_origin, radius, -0.5 * sector)
    top_bridge_p1 = _polar(top_origin, radius, 0.5 * sector)
    _append_unique(raw_outer, top_bridge_p0)
    raw_folds.append((top_bridge_p0, top_bridge_p1))
    raw_flaps.append(
        ClamshellFlap(
            ctx=_band_ctx("bridge_0", 0, n, chord, height, bleed),
            half="top",
            segment_index=0,
            p0=top_bridge_p0,
            p1=top_bridge_p1,
            mid_angle_rad=0.0,
            is_bridge=True,
        )
    )

    bot_order = [((half_bridge_idx + offset) % n) for offset in range(1, n)]
    for k in bot_order:
        _add_flap_side("bottom", bot_origin, k)
    bot_bridge_p0 = _polar(bot_origin, radius, (half_bridge_idx - 0.5) * sector)
    bot_bridge_p1 = _polar(bot_origin, radius, (half_bridge_idx + 0.5) * sector)
    _append_unique(raw_outer, bot_bridge_p0)
    raw_folds.append((bot_bridge_p0, bot_bridge_p1))

    raw_box = bbox(raw_outer)
    dx = m + bleed - raw_box[0]
    dy = m + bleed - raw_box[1]

    top_c = _shift_pt(top_origin, dx, dy)
    bot_c = _shift_pt(bot_origin, dx, dy)
    outer_pts = tuple(_shift_pt(p, dx, dy) for p in raw_outer)
    fold_segs = tuple((_shift_pt(p0, dx, dy), _shift_pt(p1, dx, dy)) for p0, p1 in raw_folds)
    flaps = tuple(
        ClamshellFlap(
            ctx=f.ctx,
            half=f.half,
            segment_index=f.segment_index,
            p0=_shift_pt(f.p0, dx, dy),
            p1=_shift_pt(f.p1, dx, dy),
            mid_angle_rad=f.mid_angle_rad,
            is_bridge=f.is_bridge,
        )
        for f in raw_flaps
    )

    top_poly = _polygon_vertices(top_c, radius, n)
    bot_poly = _polygon_vertices(bot_c, radius, n)
    net_box = bbox(outer_pts)

    cap_ctxs = (
        SquishyPartCtx("top", "cap_top", radius, apothem, 0.0, bleed),
        SquishyPartCtx("bottom", "cap_bottom", radius, apothem, 0.0, bleed),
    )
    band_ctxs = tuple(f.ctx for f in flaps)

    defs: list[str] = []
    local_top = [(p[0] - top_c[0], p[1] - top_c[1]) for p in top_poly]
    local_bot = [(p[0] - bot_c[0], p[1] - bot_c[1]) for p in bot_poly]
    defs.append(f'<clipPath id="clip-cap_top"><path d="{path_d(local_top, closed=True)}"/></clipPath>')
    defs.append(f'<clipPath id="clip-cap_bottom"><path d="{path_d(local_bot, closed=True)}"/></clipPath>')

    bot_paint_depth = min(depth, max(0.0, height - depth) + bleed)
    for f in flaps:
        if f.is_bridge:
            defs.append(
                f'<clipPath id="clip-{f.ctx.part_id}">'
                f'<rect x="{fmt(-bleed)}" y="{fmt(-bleed)}" '
                f'width="{fmt(chord + 2.0 * bleed)}" height="{fmt(height + 2.0 * bleed)}"/></clipPath>'
            )
        elif f.half == "top":
            trap = _flap_trapezoid_local(chord, depth, taper, v_top=-bleed, v_bottom=depth + bleed, side_pad=bleed)
            defs.append(f'<clipPath id="clip-{f.ctx.part_id}"><path d="{path_d(trap, closed=True)}"/></clipPath>')
        else:
            trap = _flap_trapezoid_local(chord, depth, taper, v_top=-bleed, v_bottom=bot_paint_depth, side_pad=bleed)
            defs.append(f'<clipPath id="clip-{f.ctx.part_id}"><path d="{path_d(trap, closed=True)}"/></clipPath>')

    defs.extend(skin.svg_defs(cap_ctxs))
    defs.extend(skin.band_svg_defs(band_ctxs))

    body: list[str] = []

    # Paint bridge and flaps underneath the cap polygons so fold seams never show white gaps.
    for f in flaps:
        art = skin.paint_band(f.ctx)
        rot_deg = math.degrees(f.mid_angle_rad) - 90.0
        tf = f"translate({fmt(f.p1[0])} {fmt(f.p1[1])}) rotate({fmt(rot_deg)})"
        if art:
            if f.half == "bottom":
                # 180-degree rotation (not mirror flip) keeps side-band text and images upright when closed.
                inner = group([art], transform=f"translate({fmt(chord)} {fmt(height)}) scale(-1 -1)")
                body.append(
                    group([inner], gid=f"art-{f.ctx.part_id}", transform=tf, clip_path=f"clip-{f.ctx.part_id}")
                )
            else:
                body.append(group([art], gid=f"art-{f.ctx.part_id}", transform=tf, clip_path=f"clip-{f.ctx.part_id}"))
        if style.show_guides_on_art and f.half == "bottom" and not f.is_bridge:
            glue_start = max(0.0, height - depth)
            gy = glue_start + (depth - glue_start) * 0.5
            body.append(
                group(
                    [text(chord / 2.0, gy + 0.7, "풀칠", "tiny", text_anchor="middle")],
                    transform=tf,
                )
            )

    for ctx, center in zip(cap_ctxs, (top_c, bot_c), strict=True):
        art = skin.paint_cap(ctx)
        if art:
            body.append(
                group(
                    [art],
                    gid=f"art-{ctx.part_id}",
                    transform=f"translate({fmt(center[0])} {fmt(center[1])})",
                    clip_path=f"clip-{ctx.part_id}",
                )
            )

    if style.show_guides_on_art:
        body.append(text(top_c[0], top_c[1] - 2.0, "앞판 (바깥 날개)", "part-label"))
        body.append(text(top_c[0], top_c[1] + 2.8, f"Ø{cs.diameter_mm:g}mm · {n}각형", "tiny", text_anchor="middle"))
        body.append(text(bot_c[0], bot_c[1] - 2.0, "뒷판 (안쪽 풀칠 날개)", "part-label"))
        body.append(text(bot_c[0], bot_c[1] + 2.8, f"겹침 {cs.overlap_mm:g}mm", "tiny", text_anchor="middle"))
        hinge_mid_x = (top_c[0] + apothem + bot_c[0] - apothem) / 2.0
        body.append(text(hinge_mid_x, top_c[1], f"{height:g}mm", "tiny", text_anchor="middle"))

    body.extend(stroke_path(_fold_segment_d(fold_segs), "fold"))
    body.extend(stroke_path(path_d(outer_pts, closed=True), "cut"))

    ruler_len = spec.print.ruler_mm
    vr_x, vr_y = pg.width_mm - m - 21.0, m + 16.0
    legend_x = m
    legend_y = net_box[3] + 12.0
    hr_x, hr_y = legend_x + 1.0, legend_y + 38.0
    body.append(draw_ruler(vr_x, vr_y, ruler_len, vertical=True))
    body.append(draw_ruler(hr_x, hr_y, ruler_len, vertical=False))

    guide_lines = [
        f"한 덩어리 {n}각 Ø{cs.diameter_mm:g} × {height:g}mm · 날개 {depth:g}mm(겹침 {cs.overlap_mm:g}mm) · 권장 {spec.paper.gsm}g/m²",
        "1. 뒷판 날개의 흰 풀칠 면을 빼고 인쇄면에 투명 테이프를 붙인 뒤 바깥 실선을 따라 자릅니다.",
        "2. 점선을 모두 인쇄면 반대쪽으로 90° 접습니다.",
        "3. 날개 1~2칸을 남기고 뒷판 흰 풀칠 면에 풀칠해 앞판 날개를 겹쳐 붙입니다.",
        "4. 남긴 칸으로 솜이나 스펀지를 채운 뒤 붙이고, 모서리 틈을 테이프로 봉합니다.",
    ]
    legend_items = [text(legend_x, legend_y, f"PaperArt Squishy — {skin.title}", "title")]
    for idx, txt in enumerate(guide_lines):
        legend_items.append(text(legend_x, legend_y + 5.2 + idx * 3.5, txt, "small"))
    body.append(group(legend_items, gid="legend"))

    reserved_list: list[tuple[str, BBox]] = [
        ("legend", (legend_x, legend_y - 4.0, legend_x + 120.0, legend_y + 20.5)),
        ("ruler_h", (hr_x - 1.0, hr_y - 4.5, hr_x + ruler_len + 7.5, hr_y + 7.0)),
        ("ruler_v", (vr_x - 4.0, vr_y - 5.0, vr_x + 9.5, vr_y + ruler_len + 2.0)),
    ]

    extra = skin.extra_cutout()
    if extra is not None:
        ex = pg.width_mm - m - extra.width_mm - 2.0
        ey = net_box[3] + 12.0
        body.append(group([extra.svg_markup], gid="extras", transform=f"translate({fmt(ex)} {fmt(ey)})"))
        reserved_list.append(("extras", (ex, ey, ex + extra.width_mm, ey + extra.height_mm)))

    css = build_squishy_css(
        spec,
        style.cut_color,
        style.fold_color,
        style.guide_color,
        style.text_color,
        style.muted_text_color,
        title_size=4.1,
        small_size=2.3,
        include_petal_num=False,
    )
    svg = wrap_svg(pg.width_mm, pg.height_mm, f"{skin.title} (A4 1:1)", defs, body, css)
    return ClamshellSheetBundle(
        spec=spec,
        outer_contour=outer_pts,
        fold_segments=fold_segs,
        flaps=flaps,
        pages_svg=(svg,),
        reserved=tuple(reserved_list),
        bleed_mm=bleed,
    )


def validate_clamshell_layout(bundle: ClamshellSheetBundle) -> ValidationReport:
    report = validate_clamshell_spec(bundle.spec)
    errors = list(report.errors)
    warnings = list(report.warnings)
    if errors:
        return ValidationReport(errors=errors, warnings=warnings)
    if bundle.bleed_mm < 0.0:
        errors.append(f"Effective bleed ({bundle.bleed_mm:.2f} mm) must be >= 0.")
        return ValidationReport(errors=errors, warnings=warnings)

    check_outer_simple("clamshell_net", bundle.outer_contour, errors)
    net_box = bbox(bundle.outer_contour)
    check_bbox_in_page("clamshell_net", net_box, bundle.spec.page, errors)

    for rname, rbox in bundle.reserved:
        check_bbox_in_page(rname, rbox, bundle.spec.page, errors)
        if rects_overlap(net_box, rbox):
            errors.append(f"Layout overlap between 'clamshell_net' and '{rname}'.")

    for i in range(len(bundle.reserved)):
        for j in range(i + 1, len(bundle.reserved)):
            if rects_overlap(bundle.reserved[i][1], bundle.reserved[j][1]):
                errors.append(f"Layout overlap between '{bundle.reserved[i][0]}' and '{bundle.reserved[j][0]}'.")

    return ValidationReport(errors=errors, warnings=warnings)
