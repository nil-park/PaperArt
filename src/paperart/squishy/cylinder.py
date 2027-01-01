"""A4 landscape sheet layout and validation for thick cylindrical and donut paper squishies."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..guides import draw_ruler, stroke_path, stroke_rect
from ..net import BBox, ValidationReport, check_bbox_in_page, rects_overlap
from ..svg import Point, fmt, group, path_d, text, wrap_svg
from .designs.base import HalfName, SquishyBandCtx, SquishyPartCtx, SquishySkin
from .geometry import build_circle_points
from .layout import PART_GAP_MM, build_squishy_css
from .spec import SquishySpec
from .validate import circle_intersects_bbox

MIN_PART_GAP_MM = 2.0


@dataclass(frozen=True)
class PlacedDisc:
    part_id: str
    half: HalfName
    center: Point
    radius_mm: float
    hole_radius_mm: float
    hole_is_optional: bool
    bleed_mm: float


@dataclass(frozen=True)
class PlacedBand:
    ctx: SquishyBandCtx
    x: float
    y: float
    label: str
    is_optional: bool

    @property
    def cut_bbox(self) -> BBox:
        return (self.x, self.y, self.x + self.ctx.width_mm, self.y + self.ctx.height_mm)

    @property
    def bleed_bbox(self) -> BBox:
        b = self.ctx.bleed_mm
        return (self.x - b, self.y - b, self.x + self.ctx.width_mm + b, self.y + self.ctx.height_mm + b)


@dataclass(frozen=True)
class CylinderSheetBundle:
    spec: SquishySpec
    discs: tuple[PlacedDisc, ...]
    bands: tuple[PlacedBand, ...]
    hole_diameter_mm: float
    pages_svg: tuple[str, ...]
    reserved: tuple[tuple[str, BBox], ...]
    bleed_mm: float


def _effective_hole_diameter(spec: SquishySpec, skin: SquishySkin) -> float:
    cyl = spec.cylinder
    if cyl is None:
        return 0.0
    override = skin.hole_diameter_override()
    return cyl.hole_diameter_mm if override is None else override


def _disc_bbox(disc: PlacedDisc) -> BBox:
    r = disc.radius_mm + disc.bleed_mm
    return (disc.center[0] - r, disc.center[1] - r, disc.center[0] + r, disc.center[1] + r)


def _expand_bbox(box: BBox, pad: float) -> BBox:
    return (box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad)


def validate_cylinder_spec(spec: SquishySpec, *, hole_diameter_override: float | None = None) -> ValidationReport:
    errors: list[str] = []
    warnings: list[str] = []
    cyl = spec.cylinder
    if cyl is None:
        errors.append("Cylinder spec missing cylinder dimensions.")
        return ValidationReport(errors=errors, warnings=warnings)
    if spec.paper.gsm <= 0 or not math.isfinite(spec.paper.thickness_mm) or spec.paper.thickness_mm <= 0.0:
        errors.append("Paper gsm and thickness_mm must be finite and > 0.")
    if (
        not math.isfinite(cyl.diameter_mm)
        or not math.isfinite(cyl.height_mm)
        or cyl.diameter_mm <= 0.0
        or cyl.height_mm <= 0.0
    ):
        errors.append("cylinder diameter_mm and height_mm must be finite and > 0.")
    if not math.isfinite(spec.print.bleed_mm) or spec.print.bleed_mm < 0.0:
        errors.append(f"print.bleed_mm ({spec.print.bleed_mm:g}) must be finite and >= 0.")
    hole = cyl.hole_diameter_mm if hole_diameter_override is None else hole_diameter_override
    if not math.isfinite(hole) or hole < 0.0:
        errors.append(f"hole_diameter_mm ({hole:g}) must be finite and >= 0.")
    elif math.isfinite(cyl.diameter_mm) and hole >= cyl.diameter_mm - 10.0:
        errors.append(f"hole_diameter_mm ({hole:g}) must leave at least 5 mm ring width per side.")
    if not math.isfinite(cyl.optional_hole_diameter_mm) or cyl.optional_hole_diameter_mm < 0.0:
        errors.append(f"optional_hole_diameter_mm ({cyl.optional_hole_diameter_mm:g}) must be finite and >= 0.")
    elif math.isfinite(cyl.diameter_mm) and cyl.optional_hole_diameter_mm >= cyl.diameter_mm - 10.0:
        errors.append(
            f"optional_hole_diameter_mm ({cyl.optional_hole_diameter_mm:g}) must leave at least 5 mm ring width per side."
        )
    return ValidationReport(errors=errors, warnings=warnings)


def build_cylinder_sheets(spec: SquishySpec, skin: SquishySkin) -> CylinderSheetBundle:
    if spec.cylinder is None:
        raise ValueError("build_cylinder_sheets requires a cylinder-mode SquishySpec.")
    cyl = spec.cylinder
    style = skin.style()
    bleed = spec.print.bleed_mm if style.bleed_mm is None else style.bleed_mm
    pg = spec.page
    m = pg.safe_margin_mm
    usable_w = pg.width_mm - 2.0 * m

    override = skin.hole_diameter_override()
    eff_hole = _effective_hole_diameter(spec, skin)
    extra = skin.extra_cutout()
    show_optional_hole = (
        eff_hole <= 0.0
        and override is None
        and extra is None
        and style.show_guides_on_art
        and cyl.optional_hole_diameter_mm > 0.0
    )
    display_hole_d = eff_hole if eff_hole > 0.0 else (cyl.optional_hole_diameter_mm if show_optional_hole else 0.0)
    hole_is_optional = eff_hole <= 0.0 and show_optional_hole

    r_disc = cyl.radius_mm
    r_disc_b = r_disc + bleed
    top_c: Point = (m + r_disc_b, m + r_disc_b)
    bot_c: Point = (m + 2.0 * r_disc_b + 4.0 + r_disc_b, m + r_disc_b)
    discs = (
        PlacedDisc("cap_top", "top", top_c, r_disc, display_hole_d / 2.0, hole_is_optional, bleed),
        PlacedDisc("cap_bottom", "bottom", bot_c, r_disc, display_hole_d / 2.0, hole_is_optional, bleed),
    )

    outer_len = cyl.outer_circumference_mm
    split_outer = outer_len + 2.0 * bleed > usable_w
    band_count = 2 if split_outer else 1
    outer_w = outer_len / band_count
    band_h = cyl.height_mm
    band_top_y = m + 2.0 * r_disc_b + 7.0 + bleed

    bands: list[PlacedBand] = []
    for idx in range(band_count):
        by = band_top_y + idx * (band_h + 2.0 * bleed + 7.0)
        label = f"옆면 띠 {idx + 1}/{band_count}" if band_count > 1 else "옆면 띠"
        bands.append(
            PlacedBand(
                ctx=SquishyBandCtx(
                    part_id=f"side_outer_{idx + 1}",
                    role="outer",
                    band_index=idx,
                    band_count=band_count,
                    width_mm=outer_w,
                    height_mm=band_h,
                    full_length_mm=outer_len,
                    bleed_mm=bleed,
                ),
                x=m + bleed,
                y=by,
                label=label,
                is_optional=False,
            )
        )

    if display_hole_d > 0.0:
        inner_len = math.pi * display_hole_d
        inner_x = m + bleed + outer_w + 2.0 * bleed + 7.0 if band_count == 2 else m + bleed
        inner_y = band_top_y if band_count == 2 else band_top_y + band_h + 2.0 * bleed + 7.0
        inner_label = (
            f"안쪽 구멍 띠 (선택·Ø{display_hole_d:g})" if hole_is_optional else f"안쪽 구멍 띠 (Ø{display_hole_d:g})"
        )
        bands.append(
            PlacedBand(
                ctx=SquishyBandCtx(
                    part_id="side_inner",
                    role="inner",
                    band_index=0,
                    band_count=1,
                    width_mm=inner_len,
                    height_mm=band_h,
                    full_length_mm=inner_len,
                    bleed_mm=bleed,
                ),
                x=inner_x,
                y=inner_y,
                label=inner_label,
                is_optional=hole_is_optional,
            )
        )

    disc_ctxs = tuple(SquishyPartCtx(d.half, d.part_id, d.radius_mm, d.radius_mm, 0.0, d.bleed_mm) for d in discs)
    band_ctxs = tuple(b.ctx for b in bands)

    defs: list[str] = []
    for d in discs:
        defs.append(
            f'<clipPath id="clip-{d.part_id}"><circle cx="0" cy="0" r="{fmt(d.radius_mm + bleed)}"/></clipPath>'
        )
    for b in bands:
        defs.append(
            f'<clipPath id="clip-{b.ctx.part_id}">'
            f'<rect x="{fmt(-bleed)}" y="{fmt(-bleed)}" '
            f'width="{fmt(b.ctx.width_mm + 2.0 * bleed)}" height="{fmt(b.ctx.height_mm + 2.0 * bleed)}"/></clipPath>'
        )
    defs.extend(skin.svg_defs(disc_ctxs))
    defs.extend(skin.band_svg_defs(band_ctxs))

    body: list[str] = []
    disc_labels = {"top": "앞판", "bottom": "뒷판"}
    for d, ctx in zip(discs, disc_ctxs, strict=True):
        cx, cy = d.center
        art = skin.paint_cap(ctx)
        if art:
            body.append(
                group(
                    [art],
                    gid=f"art-{d.part_id}",
                    transform=f"translate({fmt(cx)} {fmt(cy)})",
                    clip_path=f"clip-{d.part_id}",
                )
            )
        if style.show_guides_on_art:
            lbl_y = cy - d.hole_radius_mm - 8.5 if d.hole_radius_mm > 0.0 else cy - 2.0
            body.append(text(cx, lbl_y, disc_labels[d.half], "part-label"))
            body.append(text(cx, lbl_y + 4.8, f"Ø{cyl.diameter_mm:g}mm", "tiny", text_anchor="middle"))
        body.extend(stroke_path(path_d(build_circle_points(d.center, d.radius_mm), closed=True), "cut"))
        if d.hole_radius_mm > 0.0:
            hole_poly = build_circle_points(d.center, d.hole_radius_mm)
            if d.hole_is_optional:
                body.append(f'<path d="{path_d(hole_poly, closed=True)}" class="guide"/>')
                if style.show_guides_on_art:
                    body.append(text(cx, cy, f"선택 구멍 Ø{display_hole_d:g}", "tiny", text_anchor="middle"))
            else:
                body.extend(stroke_path(path_d(hole_poly, closed=True), "cut"))

    for b in bands:
        art = skin.paint_band(b.ctx)
        if art:
            body.append(
                group(
                    [art],
                    gid=f"art-{b.ctx.part_id}",
                    transform=f"translate({fmt(b.x)} {fmt(b.y)})",
                    clip_path=f"clip-{b.ctx.part_id}",
                )
            )
        if style.show_guides_on_art:
            body.append(
                text(
                    b.x + b.ctx.width_mm / 2.0,
                    b.y + b.ctx.height_mm / 2.0,
                    f"{b.label} ({b.ctx.width_mm:.1f}×{b.ctx.height_mm:g}mm)",
                    "part-label",
                )
            )
        body.extend(stroke_rect(b.x, b.y, b.ctx.width_mm, b.ctx.height_mm, "cut"))

    ruler_len = spec.print.ruler_mm
    vr_x, vr_y = pg.width_mm - m - 29.0, m + 16.0
    if band_count == 2:
        hr_x, hr_y = pg.width_mm - m - ruler_len - 8.5, m + 86.0
        legend_x = m + outer_w + 2.0 * bleed + 7.0
        legend_y = band_top_y + band_h + 2.0 * bleed + 11.0 if display_hole_d > 0.0 else band_top_y + 4.0
    else:
        last_band_bot = bands[-1].bleed_bbox[3]
        legend_x = m
        legend_y = last_band_bot + 10.0
        hr_x, hr_y = pg.width_mm - m - ruler_len - 30.0, last_band_bot + 14.5
    body.append(draw_ruler(vr_x, vr_y, ruler_len, vertical=True))
    body.append(draw_ruler(hr_x, hr_y, ruler_len, vertical=False))

    mode_tag = (
        f"구멍 Ø{eff_hole:g}mm"
        if eff_hole > 0.0
        else ("선택 구멍 Ø" + f"{cyl.optional_hole_diameter_mm:g}mm" if hole_is_optional else "막힌 원기둥")
    )
    guide_lines = [
        f"Ø{cyl.diameter_mm:g} × {cyl.height_mm:g}mm · {mode_tag} · 옆면 {band_count}조각 · 권장 {spec.paper.gsm}g/m²",
        "1. 인쇄면에 투명 테이프를 붙여 코팅한 뒤 실선을 따라 자릅니다.",
        "2. 도넛형은 앞·뒷판 구멍을 잘라 내고 안쪽 띠로 먼저 잇습니다.",
        "3. 옆면 띠를 원형으로 잇고 앞·뒷판 가장자리에 테이프로 붙이되 3~4cm 입구를 남깁니다.",
        "4. 입구로 솜이나 스펀지를 채운 뒤 테이프로 봉해 완성합니다.",
    ]
    legend_items = [text(legend_x, legend_y, f"PaperArt Squishy — {skin.title}", "title")]
    for idx, txt in enumerate(guide_lines):
        legend_items.append(text(legend_x, legend_y + 5.2 + idx * 3.5, txt, "small"))
    body.append(group(legend_items, gid="legend"))

    reserved_list: list[tuple[str, BBox]] = [
        ("legend", (legend_x, legend_y - 4.0, legend_x + 108.0, legend_y + 20.5)),
        ("ruler_h", (hr_x - 1.0, hr_y - 4.5, hr_x + ruler_len + 7.5, hr_y + 7.0)),
        ("ruler_v", (vr_x - 4.0, vr_y - 5.0, vr_x + 9.5, vr_y + ruler_len + 2.0)),
    ]

    if extra is not None:
        ex = legend_x
        ey = legend_y + 27.0
        body.append(group([extra.svg_markup], gid="extras", transform=f"translate({fmt(ex)} {fmt(ey)})"))
        reserved_list.append(("extras", (ex, ey, ex + extra.width_mm, ey + extra.height_mm)))

    reserved: tuple[tuple[str, BBox], ...] = tuple(reserved_list)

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
    return CylinderSheetBundle(
        spec=spec,
        discs=discs,
        bands=tuple(bands),
        hole_diameter_mm=eff_hole,
        pages_svg=(svg,),
        reserved=reserved,
        bleed_mm=bleed,
    )


def validate_cylinder_layout(bundle: CylinderSheetBundle) -> ValidationReport:
    report = validate_cylinder_spec(bundle.spec, hole_diameter_override=bundle.hole_diameter_mm)
    errors = list(report.errors)
    warnings = list(report.warnings)
    if errors:
        return ValidationReport(errors=errors, warnings=warnings)
    if bundle.bleed_mm < 0.0:
        errors.append(f"Effective bleed ({bundle.bleed_mm:.2f} mm) must be >= 0.")
        return ValidationReport(errors=errors, warnings=warnings)

    cyl = bundle.spec.cylinder
    assert cyl is not None
    outer_total = sum(b.ctx.width_mm for b in bundle.bands if b.ctx.role == "outer")
    if abs(outer_total - cyl.outer_circumference_mm) > 0.1:
        errors.append(
            f"Outer band length ({outer_total:.3f} mm) diverges from circumference ({cyl.outer_circumference_mm:.3f} mm)."
        )
    inner_bands = [b for b in bundle.bands if b.ctx.role == "inner"]
    if inner_bands:
        expected_inner = math.pi * (2.0 * bundle.discs[0].hole_radius_mm)
        if abs(inner_bands[0].ctx.width_mm - expected_inner) > 0.1:
            errors.append(
                f"Inner band length ({inner_bands[0].ctx.width_mm:.3f} mm) diverges from hole circumference ({expected_inner:.3f} mm)."
            )

    for d in bundle.discs:
        check_bbox_in_page(d.part_id, _disc_bbox(d), bundle.spec.page, errors)
    for b in bundle.bands:
        check_bbox_in_page(b.ctx.part_id, b.bleed_bbox, bundle.spec.page, errors)

    for i in range(len(bundle.discs)):
        for j in range(i + 1, len(bundle.discs)):
            da, db = bundle.discs[i], bundle.discs[j]
            dist = math.hypot(da.center[0] - db.center[0], da.center[1] - db.center[1])
            gap = dist - (da.radius_mm + da.bleed_mm + db.radius_mm + db.bleed_mm)
            if gap < MIN_PART_GAP_MM:
                errors.append(
                    f"Layout overlap/too close between '{da.part_id}' and '{db.part_id}' (clearance {gap:.2f} mm)."
                )

    for i in range(len(bundle.bands)):
        for j in range(i + 1, len(bundle.bands)):
            ba, bb = bundle.bands[i], bundle.bands[j]
            if rects_overlap(_expand_bbox(ba.bleed_bbox, PART_GAP_MM * 0.5), bb.bleed_bbox):
                errors.append(f"Layout overlap/too close between '{ba.ctx.part_id}' and '{bb.ctx.part_id}'.")

    for d in bundle.discs:
        for b in bundle.bands:
            if circle_intersects_bbox(d.center, d.radius_mm + d.bleed_mm + 1.0, b.bleed_bbox):
                errors.append(f"Layout overlap/too close between '{d.part_id}' and '{b.ctx.part_id}'.")

    for rname, rbox in bundle.reserved:
        check_bbox_in_page(rname, rbox, bundle.spec.page, errors)
        for d in bundle.discs:
            if circle_intersects_bbox(d.center, d.radius_mm + d.bleed_mm + 1.0, rbox):
                errors.append(f"Layout overlap/too close between '{d.part_id}' and '{rname}'.")
        for b in bundle.bands:
            if rects_overlap(_expand_bbox(b.bleed_bbox, 1.0), rbox):
                errors.append(f"Layout overlap/too close between '{b.ctx.part_id}' and '{rname}'.")

    for i in range(len(bundle.reserved)):
        for j in range(i + 1, len(bundle.reserved)):
            if rects_overlap(bundle.reserved[i][1], bundle.reserved[j][1]):
                errors.append(f"Layout overlap between '{bundle.reserved[i][0]}' and '{bundle.reserved[j][0]}'.")

    return ValidationReport(errors=errors, warnings=warnings)
