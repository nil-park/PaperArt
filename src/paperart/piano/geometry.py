"""Pure geometric net builders for the 1-octave hinged paper mini piano (mm)."""

from __future__ import annotations

from dataclasses import dataclass

from ..net import PanelPlacement, Segment, TabPoly
from ..svg import Point, fmt
from .spec import (
    BLACK_SPRING_FRONT_INSET_MM,
    WHITE_SPRING_FRONT_INSET_MM,
    KeySlot,
    PianoSpec,
    compute_key_slots,
)


@dataclass(frozen=True)
class KeyNet:
    slot: KeySlot
    x0: float
    y0: float
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    tabs: tuple[TabPoly, ...]
    panels: tuple[PanelPlacement, ...]
    hinge_y: float
    stem_box: tuple[float, float, float, float]
    front_box: tuple[float, float, float, float]
    top_polygon: tuple[Point, ...]
    keel_guide: tuple[float, float, float, float] | None = None
    spring_guide: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class KeelRibNet:
    index: int
    note: str
    x0: float
    y0: float
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    spine_rect: tuple[float, float, float, float]


@dataclass(frozen=True)
class TrayNet:
    x0: float
    y0: float
    inner_x: float
    inner_y: float
    inner_w: float
    inner_d: float
    wall_h: float
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    panels: tuple[PanelPlacement, ...]
    rear_box_guide: tuple[float, float, float, float]
    front_rail_guide: tuple[float, float, float, float]
    spring_guides: tuple[tuple[str, float, float, float, float], ...]


@dataclass(frozen=True)
class BoxTubeNet:
    part: str  # "rear_box" | "front_rail" | "header_box"
    x0: float
    y0: float
    width: float
    height: float
    depth: float
    rotated: bool
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    tabs: tuple[TabPoly, ...]
    panels: tuple[PanelPlacement, ...]
    markers: tuple[tuple[KeySlot, float, float, float, float], ...]
    hinge_edge_segment: Segment | None = None


@dataclass(frozen=True)
class SpringGridNet:
    group_name: str  # "black" | "white"
    x0: float
    y0: float
    strips: int
    strip_width: float
    cells: int
    cell_pitch: float
    cut_segments: tuple[Segment, ...]
    fold_segments: tuple[Segment, ...]

    @property
    def total_width(self) -> float:
        return self.strips * self.strip_width

    @property
    def total_length(self) -> float:
        return self.cells * self.cell_pitch


def _end_tab_left(x_edge: float, y_top: float, y_bot: float, depth: float, taper: float, code: str) -> TabPoly:
    pts = (
        (x_edge, y_top),
        (x_edge - depth, y_top + taper),
        (x_edge - depth, y_bot - taper),
        (x_edge, y_bot),
    )
    return TabPoly(
        code=code,
        kind="key_tab",
        points=pts,
        label_pos=(x_edge - depth / 2.0, (y_top + y_bot) / 2.0),
        label="",
    )


def _end_tab_right(x_edge: float, y_top: float, y_bot: float, depth: float, taper: float, code: str) -> TabPoly:
    pts = (
        (x_edge, y_top),
        (x_edge + depth, y_top + taper),
        (x_edge + depth, y_bot - taper),
        (x_edge, y_bot),
    )
    return TabPoly(
        code=code,
        kind="key_tab",
        points=pts,
        label_pos=(x_edge + depth / 2.0, (y_top + y_bot) / 2.0),
        label="",
    )


def build_black_key_net(spec: PianoSpec, slot: KeySlot, x0: float, y0: float, bleed: float = 0.0) -> KeyNet:
    """Build one raised black key net with partial rear drop (hinge aligned to z=mount_height)."""
    k = spec.keyboard
    bw = k.black_width_mm
    bl = k.black_length_mm
    hb = k.black_wall_height_mm
    rd = k.black_rear_drop_mm
    ht = k.hinge_tab_depth_mm
    c = k.rear_chamfer_mm
    td = min(k.key_tab_depth_mm, bl * 0.4)
    ft = k.key_tab_taper_mm
    rt = min(k.key_tab_taper_mm, rd * 0.25)

    lx = x0 + hb
    rx = lx + bw
    y_ht = y0
    y_rd = y_ht + ht
    y_top = y_rd + rd
    y_fe = y_top + bl
    y_bot = y_fe + hb

    outer: tuple[Point, ...] = (
        (lx, y_ht),
        (rx, y_ht),
        (rx, y_rd),
        (rx + td, y_rd + rt),
        (rx + td, y_top - rt),
        (rx, y_top),
        (rx + rd, y_top),
        (rx + hb, y_top + c),
        (rx + hb, y_fe),
        (rx, y_fe),
        (rx + td, y_fe + ft),
        (rx + td, y_bot - ft),
        (rx, y_bot),
        (lx, y_bot),
        (lx - td, y_bot - ft),
        (lx - td, y_fe + ft),
        (lx, y_fe),
        (lx - hb, y_fe),
        (lx - hb, y_top + c),
        (lx - rd, y_top),
        (lx, y_top),
        (lx - td, y_top - rt),
        (lx - td, y_rd + rt),
        (lx, y_rd),
    )

    tabs = (
        _end_tab_left(lx, y_rd, y_top, td, rt, f"{slot.note}-RL"),
        _end_tab_right(rx, y_rd, y_top, td, rt, f"{slot.note}-RR"),
        _end_tab_left(lx, y_fe, y_bot, td, ft, f"{slot.note}-FL"),
        _end_tab_right(rx, y_fe, y_bot, td, ft, f"{slot.note}-FR"),
    )

    folds: tuple[Segment, ...] = (
        ((lx, y_rd), (rx, y_rd)),
        ((lx, y_top), (rx, y_top)),
        ((lx, y_fe), (rx, y_fe)),
        ((lx, y_rd), (lx, y_bot)),
        ((rx, y_rd), (rx, y_bot)),
    )

    # Top face artwork fills rear drop + top + front end + both side walls cleanly using panel clips.
    b = bleed
    panels = (
        PanelPlacement("black_top", slot.index, None, bw, bl, f"translate({fmt(lx)} {fmt(y_top)})", 0.0, 0.0, bw, bl),
        PanelPlacement(
            "black_rear_drop",
            slot.index,
            "N",
            bw,
            rd,
            f"translate({fmt(rx)} {fmt(y_top)}) rotate(180)",
            0.0,
            0.0,
            bw,
            rd,
        ),
        PanelPlacement(
            "black_front", slot.index, "S", bw, hb, f"translate({fmt(lx)} {fmt(y_fe)})", 0.0, 0.0, bw, hb + b
        ),
        PanelPlacement(
            "black_wall",
            slot.index,
            "W",
            bl,
            hb,
            f"translate({fmt(lx)} {fmt(y_top)}) rotate(90)",
            0.0,
            0.0,
            bl,
            hb + b,
        ),
        PanelPlacement(
            "black_wall",
            slot.index,
            "E",
            bl,
            hb,
            f"translate({fmt(rx)} {fmt(y_fe)}) rotate(-90)",
            0.0,
            0.0,
            bl,
            hb + b,
        ),
    )

    sp_w = spec.spring.black_width_mm
    sp_d = spec.spring.black_cell_pitch_mm
    sp_cx = lx + bw / 2.0
    sp_y1 = y_fe - BLACK_SPRING_FRONT_INSET_MM
    sp_y0 = sp_y1 - sp_d

    return KeyNet(
        slot=slot,
        x0=x0,
        y0=y0,
        outer_contour=outer,
        fold_segments=folds,
        tabs=tabs,
        panels=panels,
        hinge_y=y_rd,
        stem_box=(lx, y_ht, rx, y_rd),
        front_box=(lx, y_top, rx, y_fe),
        top_polygon=((lx, y_top), (rx, y_top), (rx, y_fe), (lx, y_fe)),
        keel_guide=None,
        spring_guide=(sp_cx - sp_w / 2.0, sp_y0, sp_cx + sp_w / 2.0, sp_y1),
    )


def build_white_key_net(spec: PianoSpec, slot: KeySlot, x0: float, y0: float, bleed: float = 0.0) -> KeyNet:
    """Build one white key net (L_right: C/F, L_left: E/B, T: D/G/A)."""
    k = spec.keyboard
    fw = slot.front_width
    sw = slot.stem_width
    stem_off_l = slot.stem_x0 - slot.front_x0
    wl = k.white_length_mm
    step = k.white_step_y_mm
    hw = k.white_wall_height_mm
    ht = k.hinge_tab_depth_mm
    c = k.rear_chamfer_mm
    td = k.key_tab_depth_mm
    ft = k.key_tab_taper_mm

    lx = x0 + hw
    rx = lx + fw
    sx0 = lx + stem_off_l
    sx1 = sx0 + sw

    y_ht = y0
    y_top = y_ht + ht
    y_step = y_top + step
    y_fe = y_top + wl
    y_bot = y_fe + hw

    tabs = (
        _end_tab_left(lx, y_fe, y_bot, td, ft, f"{slot.note}-FL"),
        _end_tab_right(rx, y_fe, y_bot, td, ft, f"{slot.note}-FR"),
    )

    if slot.shape == "L_right":
        outer: tuple[Point, ...] = (
            (lx, y_ht),
            (sx1, y_ht),
            (sx1, y_step),
            (rx + hw, y_step),
            (rx + hw, y_fe),
            (rx, y_fe),
            (rx + td, y_fe + ft),
            (rx + td, y_bot - ft),
            (rx, y_bot),
            (lx, y_bot),
            (lx - td, y_bot - ft),
            (lx - td, y_fe + ft),
            (lx, y_fe),
            (lx - hw, y_fe),
            (lx - hw, y_top + c),
            (lx, y_top),
        )
        folds: tuple[Segment, ...] = (
            ((lx, y_top), (sx1, y_top)),
            ((lx, y_top), (lx, y_bot)),
            ((rx, y_step), (rx, y_bot)),
            ((lx, y_fe), (rx, y_fe)),
        )
        top_poly: tuple[Point, ...] = (
            (lx, y_top),
            (sx1, y_top),
            (sx1, y_step),
            (rx, y_step),
            (rx, y_fe),
            (lx, y_fe),
        )
        b = bleed
        panels: tuple[PanelPlacement, ...] = (
            PanelPlacement(
                "white_top",
                slot.index,
                None,
                fw,
                wl,
                f"translate({fmt(lx)} {fmt(y_top)})",
                0.0,
                0.0,
                fw,
                wl,
            ),
            PanelPlacement(
                "white_front",
                slot.index,
                "S",
                fw,
                hw,
                f"translate({fmt(lx)} {fmt(y_fe)})",
                0.0,
                0.0,
                fw,
                hw + b,
            ),
            PanelPlacement(
                "white_wall",
                slot.index,
                "W",
                wl,
                hw,
                f"translate({fmt(lx)} {fmt(y_top)}) rotate(90)",
                0.0,
                0.0,
                wl,
                hw + b,
            ),
            PanelPlacement(
                "white_wall",
                slot.index,
                "E",
                k.white_front_paddle_len_mm,
                hw,
                f"translate({fmt(rx)} {fmt(y_fe)}) rotate(-90)",
                0.0,
                0.0,
                k.white_front_paddle_len_mm,
                hw + b,
            ),
        )
        keel_guide = None
    elif slot.shape == "L_left":
        outer = (
            (sx0, y_ht),
            (rx, y_ht),
            (rx, y_top),
            (rx + hw, y_top + c),
            (rx + hw, y_fe),
            (rx, y_fe),
            (rx + td, y_fe + ft),
            (rx + td, y_bot - ft),
            (rx, y_bot),
            (lx, y_bot),
            (lx - td, y_bot - ft),
            (lx - td, y_fe + ft),
            (lx, y_fe),
            (lx - hw, y_fe),
            (lx - hw, y_step),
            (sx0, y_step),
        )
        folds = (
            ((sx0, y_top), (rx, y_top)),
            ((rx, y_top), (rx, y_bot)),
            ((lx, y_step), (lx, y_bot)),
            ((lx, y_fe), (rx, y_fe)),
        )
        top_poly = (
            (sx0, y_top),
            (rx, y_top),
            (rx, y_fe),
            (lx, y_fe),
            (lx, y_step),
            (sx0, y_step),
        )
        b = bleed
        panels = (
            PanelPlacement(
                "white_top",
                slot.index,
                None,
                fw,
                wl,
                f"translate({fmt(lx)} {fmt(y_top)})",
                0.0,
                0.0,
                fw,
                wl,
            ),
            PanelPlacement(
                "white_front",
                slot.index,
                "S",
                fw,
                hw,
                f"translate({fmt(lx)} {fmt(y_fe)})",
                0.0,
                0.0,
                fw,
                hw + b,
            ),
            PanelPlacement(
                "white_wall",
                slot.index,
                "W",
                k.white_front_paddle_len_mm,
                hw,
                f"translate({fmt(lx)} {fmt(y_step)}) rotate(90)",
                0.0,
                0.0,
                k.white_front_paddle_len_mm,
                hw + b,
            ),
            PanelPlacement(
                "white_wall",
                slot.index,
                "E",
                wl,
                hw,
                f"translate({fmt(rx)} {fmt(y_fe)}) rotate(-90)",
                0.0,
                0.0,
                wl,
                hw + b,
            ),
        )
        keel_guide = None
    else:
        outer = (
            (sx0, y_ht),
            (sx1, y_ht),
            (sx1, y_step),
            (rx + hw, y_step),
            (rx + hw, y_fe),
            (rx, y_fe),
            (rx + td, y_fe + ft),
            (rx + td, y_bot - ft),
            (rx, y_bot),
            (lx, y_bot),
            (lx - td, y_bot - ft),
            (lx - td, y_fe + ft),
            (lx, y_fe),
            (lx - hw, y_fe),
            (lx - hw, y_step),
            (sx0, y_step),
        )
        folds = (
            ((sx0, y_top), (sx1, y_top)),
            ((lx, y_step), (lx, y_bot)),
            ((rx, y_step), (rx, y_bot)),
            ((lx, y_fe), (rx, y_fe)),
        )
        top_poly = (
            (sx0, y_top),
            (sx1, y_top),
            (sx1, y_step),
            (rx, y_step),
            (rx, y_fe),
            (lx, y_fe),
            (lx, y_step),
            (sx0, y_step),
        )
        b = bleed
        panels = (
            PanelPlacement(
                "white_top",
                slot.index,
                None,
                fw,
                wl,
                f"translate({fmt(lx)} {fmt(y_top)})",
                0.0,
                0.0,
                fw,
                wl,
            ),
            PanelPlacement(
                "white_front",
                slot.index,
                "S",
                fw,
                hw,
                f"translate({fmt(lx)} {fmt(y_fe)})",
                0.0,
                0.0,
                fw,
                hw + b,
            ),
            PanelPlacement(
                "white_wall",
                slot.index,
                "W",
                k.white_front_paddle_len_mm,
                hw,
                f"translate({fmt(lx)} {fmt(y_step)}) rotate(90)",
                0.0,
                0.0,
                k.white_front_paddle_len_mm,
                hw + b,
            ),
            PanelPlacement(
                "white_wall",
                slot.index,
                "E",
                k.white_front_paddle_len_mm,
                hw,
                f"translate({fmt(rx)} {fmt(y_fe)}) rotate(-90)",
                0.0,
                0.0,
                k.white_front_paddle_len_mm,
                hw + b,
            ),
        )
        rib = spec.keel_rib
        rib_cx = (sx0 + sx1) / 2.0
        keel_guide = (
            rib_cx - rib.width_mm / 2.0,
            y_top + rib.start_y_mm,
            rib_cx + rib.width_mm / 2.0,
            y_top + rib.end_y_mm,
        )

    sp_w = spec.spring.white_width_mm
    sp_d = spec.spring.white_cell_pitch_mm
    sp_cx = lx + fw / 2.0
    sp_y1 = y_fe - WHITE_SPRING_FRONT_INSET_MM
    sp_y0 = sp_y1 - sp_d

    return KeyNet(
        slot=slot,
        x0=x0,
        y0=y0,
        outer_contour=outer,
        fold_segments=folds,
        tabs=tabs,
        panels=panels,
        hinge_y=y_top,
        stem_box=(sx0, y_ht, sx1, y_top),
        front_box=(lx, y_step, rx, y_fe),
        top_polygon=top_poly,
        keel_guide=keel_guide,
        spring_guide=(sp_cx - sp_w / 2.0, sp_y0, sp_cx + sp_w / 2.0, sp_y1),
    )


def build_keel_rib_net(spec: PianoSpec, index: int, note: str, x0: float, y0: float) -> KeelRibNet:
    """Build one U-channel keel rib that crosses the y=40 step under T-keys (D, G, A)."""
    r = spec.keel_rib
    h = r.height_mm
    w = r.width_mm
    ln = r.length_mm
    c = r.rear_chamfer_mm
    sx0 = x0 + h
    sx1 = sx0 + w
    rx = sx1 + h
    y1 = y0 + ln
    outer: tuple[Point, ...] = (
        (sx0, y0),
        (sx1, y0),
        (rx, y0 + c),
        (rx, y1),
        (x0, y1),
        (x0, y0 + c),
    )
    folds: tuple[Segment, ...] = (
        ((sx0, y0), (sx0, y1)),
        ((sx1, y0), (sx1, y1)),
    )
    return KeelRibNet(
        index=index,
        note=note,
        x0=x0,
        y0=y0,
        outer_contour=outer,
        fold_segments=folds,
        spine_rect=(sx0, y0, sx1, y1),
    )


def build_tray_net(spec: PianoSpec, x0: float, y0: float, bleed: float = 0.0) -> TrayNet:
    """Build base tray with left/right folded side walls and internal placement guides."""
    h = spec.housing
    iw = spec.tray_inner_width_mm
    id_ = spec.tray_depth_mm
    wh = h.tray_wall_height_mm
    wf = h.tray_front_wall_height_mm
    wt = h.tray_wall_taper_mm
    ix = x0 + wh
    rx = ix + iw
    y_step0 = y0 + h.rear_box_depth_mm
    y_step1 = y_step0 + wt
    y1 = y0 + id_

    outer: tuple[Point, ...] = (
        (ix - wh, y0),
        (rx + wh, y0),
        (rx + wh, y_step0),
        (rx + wf, y_step1),
        (rx + wf, y1),
        (ix - wf, y1),
        (ix - wf, y_step1),
        (ix - wh, y_step0),
    )
    folds: tuple[Segment, ...] = (
        ((ix, y0), (ix, y1)),
        ((rx, y0), (rx, y1)),
    )
    b = bleed
    panels = (
        PanelPlacement("tray_floor", None, None, iw, id_, f"translate({fmt(ix)} {fmt(y0)})", 0.0, -b, iw, id_ + 2 * b),
        PanelPlacement(
            "tray_wall", None, "W", id_, wh, f"translate({fmt(ix)} {fmt(y0)}) rotate(90)", -b, 0.0, id_ + 2 * b, wh + b
        ),
        PanelPlacement(
            "tray_wall",
            None,
            "E",
            id_,
            wh,
            f"translate({fmt(rx)} {fmt(y1)}) rotate(-90)",
            -b,
            0.0,
            id_ + 2 * b,
            wh + b,
        ),
    )

    box_off = (iw - h.box_width_mm) / 2.0
    rear_guide = (ix + box_off, y0, ix + box_off + h.box_width_mm, y0 + h.rear_box_depth_mm)
    front_y0 = y1 - h.front_rail_depth_mm
    front_guide = (ix + box_off, front_y0, ix + box_off + h.box_width_mm, y1)

    whites, blacks = compute_key_slots(spec)
    key_x0 = ix + h.tray_clearance_per_side_mm
    key_y0 = y0 + h.rear_box_depth_mm
    guides: list[tuple[str, float, float, float, float]] = []
    for s in whites:
        cx = key_x0 + (s.front_x0 + s.front_x1) / 2.0
        sy1 = key_y0 + spec.keyboard.white_length_mm - WHITE_SPRING_FRONT_INSET_MM
        guides.append(
            (
                s.note,
                cx - spec.spring.white_width_mm / 2.0,
                sy1 - spec.spring.white_cell_pitch_mm,
                cx + spec.spring.white_width_mm / 2.0,
                sy1,
            )
        )
    for s in blacks:
        cx = key_x0 + (s.front_x0 + s.front_x1) / 2.0
        sy1 = key_y0 + spec.keyboard.black_length_mm - BLACK_SPRING_FRONT_INSET_MM
        guides.append(
            (
                s.note,
                cx - spec.spring.black_width_mm / 2.0,
                sy1 - spec.spring.black_cell_pitch_mm,
                cx + spec.spring.black_width_mm / 2.0,
                sy1,
            )
        )

    return TrayNet(
        x0=x0,
        y0=y0,
        inner_x=ix,
        inner_y=y0,
        inner_w=iw,
        inner_d=id_,
        wall_h=wh,
        outer_contour=outer,
        fold_segments=folds,
        panels=panels,
        rear_box_guide=rear_guide,
        front_rail_guide=front_guide,
        spring_guides=tuple(guides),
    )


def _build_tube_net_horiz(
    spec: PianoSpec,
    part: str,
    width: float,
    height: float,
    depth: float,
    x0: float,
    y0: float,
    bleed: float,
    *,
    include_markers: bool = False,
) -> BoxTubeNet:
    """Horizontal rectangular tube net (no outer tabs on end caps so total width = width + 2*depth)."""
    gt = spec.housing.box_glue_tab_mm
    t = spec.housing.box_tab_taper_mm
    cap_td = min(gt, depth * 0.45)

    lx = x0 + depth
    rx = lx + width
    y_back = y0
    y_top = y_back + height
    y_front = y_top + depth
    y_bot = y_front + height
    y_glue = y_bot + depth
    y_end = y_glue + gt

    # End caps attach to the front band (height tall, depth wide); top/bottom tabs fold inside top/bottom bands.
    outer: tuple[Point, ...] = (
        (lx, y_back),
        (rx, y_back),
        (rx, y_front),
        (rx + t, y_front - cap_td),
        (rx + depth - t, y_front - cap_td),
        (rx + depth, y_front),
        (rx + depth, y_bot),
        (rx + depth - t, y_bot + cap_td),
        (rx + t, y_bot + cap_td),
        (rx, y_bot),
        (rx, y_glue),
        (rx - t, y_end),
        (lx + t, y_end),
        (lx, y_glue),
        (lx, y_bot),
        (lx - t, y_bot + cap_td),
        (lx - depth + t, y_bot + cap_td),
        (lx - depth, y_bot),
        (lx - depth, y_front),
        (lx - depth + t, y_front - cap_td),
        (lx - t, y_front - cap_td),
        (lx, y_front),
    )

    tabs = (
        TabPoly(
            f"{part}-LT",
            "box_tab",
            ((lx, y_front), (lx - t, y_front - cap_td), (lx - depth + t, y_front - cap_td), (lx - depth, y_front)),
            (lx - depth / 2.0, y_front - cap_td / 2.0),
            "",
        ),
        TabPoly(
            f"{part}-LB",
            "box_tab",
            ((lx, y_bot), (lx - depth, y_bot), (lx - depth + t, y_bot + cap_td), (lx - t, y_bot + cap_td)),
            (lx - depth / 2.0, y_bot + cap_td / 2.0),
            "",
        ),
        TabPoly(
            f"{part}-RT",
            "box_tab",
            ((rx, y_front), (rx + depth, y_front), (rx + depth - t, y_front - cap_td), (rx + t, y_front - cap_td)),
            (rx + depth / 2.0, y_front - cap_td / 2.0),
            "",
        ),
        TabPoly(
            f"{part}-RB",
            "box_tab",
            ((rx, y_bot), (rx + t, y_bot + cap_td), (rx + depth - t, y_bot + cap_td), (rx + depth, y_bot)),
            (rx + depth / 2.0, y_bot + cap_td / 2.0),
            "",
        ),
        TabPoly(
            f"{part}-BG",
            "box_tab",
            ((lx, y_glue), (rx, y_glue), (rx - t, y_end), (lx + t, y_end)),
            ((lx + rx) / 2.0, (y_glue + y_end) / 2.0),
            "풀칠",
        ),
    )

    folds: tuple[Segment, ...] = (
        ((lx, y_top), (rx, y_top)),
        ((lx, y_front), (rx, y_front)),
        ((lx, y_bot), (rx, y_bot)),
        ((lx, y_glue), (rx, y_glue)),
        ((lx, y_front), (lx, y_bot)),
        ((rx, y_front), (rx, y_bot)),
        ((lx - depth, y_front), (lx, y_front)),
        ((rx, y_front), (rx + depth, y_front)),
        ((lx - depth, y_bot), (lx, y_bot)),
        ((rx, y_bot), (rx + depth, y_bot)),
    )

    b = bleed
    panels = (
        PanelPlacement(
            f"{part}_back",
            None,
            "N",
            width,
            height,
            f"translate({fmt(lx)} {fmt(y_back)})",
            -b,
            -b,
            width + 2 * b,
            height + b,
        ),
        PanelPlacement(
            f"{part}_top",
            None,
            None,
            width,
            depth,
            f"translate({fmt(lx)} {fmt(y_top)})",
            -b,
            0.0,
            width + 2 * b,
            depth,
        ),
        PanelPlacement(
            f"{part}_front",
            None,
            "S",
            width,
            height,
            f"translate({fmt(lx)} {fmt(y_front)})",
            -b,
            0.0,
            width + 2 * b,
            height,
        ),
        PanelPlacement(
            f"{part}_bottom",
            None,
            None,
            width,
            depth,
            f"translate({fmt(lx)} {fmt(y_bot)})",
            -b,
            0.0,
            width + 2 * b,
            depth,
        ),
        PanelPlacement(
            f"{part}_cap", None, "W", depth, height, f"translate({fmt(x0)} {fmt(y_front)})", -b, 0.0, depth, height
        ),
        PanelPlacement(
            f"{part}_cap",
            None,
            "E",
            depth,
            height,
            f"translate({fmt(rx)} {fmt(y_front)})",
            0.0,
            0.0,
            depth + b,
            height,
        ),
    )

    markers: list[tuple[KeySlot, float, float, float, float]] = []
    hinge_edge: Segment | None = None
    if include_markers:
        whites, blacks = compute_key_slots(spec)
        ox = lx + spec.marker_offset_x_mm
        ht = spec.keyboard.hinge_tab_depth_mm
        my0 = y_front - ht
        my1 = y_front
        for slot in whites:
            markers.append((slot, ox + slot.stem_x0, my0, ox + slot.stem_x1, my1))
        for slot in blacks:
            markers.append((slot, ox + slot.stem_x0, my0, ox + slot.stem_x1, my1))
        hinge_edge = ((lx, y_front), (rx, y_front))

    return BoxTubeNet(
        part=part,
        x0=x0,
        y0=y0,
        width=width,
        height=height,
        depth=depth,
        rotated=False,
        outer_contour=outer,
        fold_segments=folds,
        tabs=tabs,
        panels=panels,
        markers=tuple(markers),
        hinge_edge_segment=hinge_edge,
    )


def build_rear_box_net(spec: PianoSpec, x0: float, y0: float, bleed: float = 0.0) -> BoxTubeNet:
    h = spec.housing
    return _build_tube_net_horiz(
        spec,
        "rear_box",
        h.box_width_mm,
        spec.keyboard.mount_height_mm,
        h.rear_box_depth_mm,
        x0,
        y0,
        bleed,
        include_markers=True,
    )


def build_front_rail_net(spec: PianoSpec, x0: float, y0: float, bleed: float = 0.0) -> BoxTubeNet:
    h = spec.housing
    return _build_tube_net_horiz(
        spec,
        "front_rail",
        h.box_width_mm,
        h.front_rail_height_mm,
        h.front_rail_depth_mm,
        x0,
        y0,
        bleed,
    )


def build_header_box_net_rotated(spec: PianoSpec, x0: float, y0: float, bleed: float = 0.0) -> BoxTubeNet:
    """Open-bottom 3-band header lid (back | top | front + inward glue flaps) rotated vertically on Sheet 3."""
    h = spec.housing
    width = h.box_width_mm
    height = h.header_height_mm
    depth = h.header_depth_mm
    gt = h.box_glue_tab_mm
    t = h.box_tab_taper_mm
    cap_td = min(gt, depth * 0.45)

    # Cross-section along X: front_glue(gt) | front(h) | top(d) | back(h) | back_glue(gt).
    total_v = 2 * gt + 2 * height + depth

    def pt(u: float, v: float) -> Point:
        return (x0 + total_v - v, y0 + u)

    def map_seg(a: Point, b: Point) -> Segment:
        return (pt(a[0], a[1]), pt(b[0], b[1]))

    lu = height
    ru = lu + width
    v_bg0 = 0.0
    v_back = gt
    v_top = v_back + height
    v_front = v_top + depth
    v_fg = v_front + height
    v_end = v_fg + gt

    # End caps attach to the top band (no outer tab on far ends so height stays width + 2*height).
    local_outer: tuple[Point, ...] = (
        (lu + t, v_bg0),
        (ru - t, v_bg0),
        (ru, v_back),
        (ru, v_top),
        (ru + t, v_top - cap_td),
        (ru + height - t, v_top - cap_td),
        (ru + height, v_top),
        (ru + height, v_front),
        (ru + height - t, v_front + cap_td),
        (ru + t, v_front + cap_td),
        (ru, v_front),
        (ru, v_fg),
        (ru - t, v_end),
        (lu + t, v_end),
        (lu, v_fg),
        (lu, v_front),
        (lu - t, v_front + cap_td),
        (lu - height + t, v_front + cap_td),
        (lu - height, v_front),
        (lu - height, v_top),
        (lu - height + t, v_top - cap_td),
        (lu - t, v_top - cap_td),
        (lu, v_top),
        (lu, v_back),
    )
    outer = tuple(pt(u, v) for u, v in local_outer)

    def make_tab(code: str, pts_uv: tuple[Point, ...], lbl: str) -> TabPoly:
        mapped = tuple(pt(u, v) for u, v in pts_uv)
        cx = sum(p[0] for p in mapped) / len(mapped)
        cy = sum(p[1] for p in mapped) / len(mapped)
        return TabPoly(code=code, kind="box_tab", points=mapped, label_pos=(cx, cy), label=lbl)

    tabs = (
        make_tab(
            "header-LT",
            ((lu, v_top), (lu - t, v_top - cap_td), (lu - height + t, v_top - cap_td), (lu - height, v_top)),
            "",
        ),
        make_tab(
            "header-LB",
            ((lu, v_front), (lu - height, v_front), (lu - height + t, v_front + cap_td), (lu - t, v_front + cap_td)),
            "",
        ),
        make_tab(
            "header-RT",
            ((ru, v_top), (ru + height, v_top), (ru + height - t, v_top - cap_td), (ru + t, v_top - cap_td)),
            "",
        ),
        make_tab(
            "header-RB",
            ((ru, v_front), (ru + t, v_front + cap_td), (ru + height - t, v_front + cap_td), (ru + height, v_front)),
            "",
        ),
        make_tab("header-BG-BACK", ((lu + t, v_bg0), (ru - t, v_bg0), (ru, v_back), (lu, v_back)), "풀칠"),
        make_tab("header-BG-FRONT", ((lu, v_fg), (ru, v_fg), (ru - t, v_end), (lu + t, v_end)), "풀칠"),
    )

    folds = (
        map_seg((lu, v_back), (ru, v_back)),
        map_seg((lu, v_top), (ru, v_top)),
        map_seg((lu, v_front), (ru, v_front)),
        map_seg((lu, v_fg), (ru, v_fg)),
        map_seg((lu, v_top), (lu, v_front)),
        map_seg((ru, v_top), (ru, v_front)),
        map_seg((lu - height, v_top), (lu, v_top)),
        map_seg((ru, v_top), (ru + height, v_top)),
        map_seg((lu - height, v_front), (lu, v_front)),
        map_seg((ru, v_front), (ru + height, v_front)),
    )

    # Local frame rotated 90 deg CW: x_local -> y downward, y_local -> -x leftward from (x0 + total_v - v0).
    def panel_tf(u0: float, v0: float) -> str:
        p0 = pt(u0, v0)
        return f"translate({fmt(p0[0])} {fmt(p0[1])}) rotate(90)"

    b = bleed
    panels = (
        PanelPlacement(
            "header_box_back", None, "N", width, height, panel_tf(lu, v_back), -b, 0.0, width + 2 * b, height
        ),
        PanelPlacement("header_box_top", None, None, width, depth, panel_tf(lu, v_top), -b, 0.0, width + 2 * b, depth),
        PanelPlacement(
            "header_box_front", None, "S", width, height, panel_tf(lu, v_front), -b, 0.0, width + 2 * b, height
        ),
        PanelPlacement("header_box_cap", None, "W", height, depth, panel_tf(0.0, v_top), -b, 0.0, height, depth),
        PanelPlacement("header_box_cap", None, "E", height, depth, panel_tf(ru, v_top), 0.0, 0.0, height + b, depth),
    )

    return BoxTubeNet(
        part="header_box",
        x0=x0,
        y0=y0,
        width=width,
        height=height,
        depth=depth,
        rotated=True,
        outer_contour=outer,
        fold_segments=folds,
        tabs=tabs,
        panels=panels,
        markers=(),
    )


def build_spring_grid(
    group_name: str,
    x0: float,
    y0: float,
    strips: int,
    strip_width: float,
    cells: int,
    cell_pitch: float,
) -> SpringGridNet:
    """Build zero-gap vertical accordion spring strips (shared cut lines between strips)."""
    tw = strips * strip_width
    tl = cells * cell_pitch
    cuts: list[Segment] = [
        ((x0, y0), (x0 + tw, y0)),
        ((x0, y0 + tl), (x0 + tw, y0 + tl)),
    ]
    for i in range(strips + 1):
        sx = x0 + i * strip_width
        cuts.append(((sx, y0), (sx, y0 + tl)))
    folds: list[Segment] = []
    for c in range(1, cells):
        fy = y0 + c * cell_pitch
        folds.append(((x0, fy), (x0 + tw, fy)))
    return SpringGridNet(
        group_name=group_name,
        x0=x0,
        y0=y0,
        strips=strips,
        strip_width=strip_width,
        cells=cells,
        cell_pitch=cell_pitch,
        cut_segments=tuple(cuts),
        fold_segments=tuple(folds),
    )
