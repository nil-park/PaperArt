"""Pure geometric net builders and upright local->page panel transforms (mm)."""

from __future__ import annotations

from dataclasses import dataclass

from .designs.base import HoleRect, Side
from .spec import ClickerSpec
from .svg import Point, fmt

Segment = tuple[Point, Point]


@dataclass(frozen=True)
class TabPoly:
    code: str            # e.g. "A1", "B1", "NW"
    kind: str            # "corner" | "bottom" | "keycap_corner"
    points: tuple[Point, ...]
    label_pos: Point
    label: str


@dataclass(frozen=True)
class PanelPlacement:
    part: str            # "keycap_top" | "keycap_wall" | "base_top" | "base_wall" | "base_bottom"
    index: int | None
    side: Side | None
    width: float
    height: float
    transform: str
    # Local clip box (negative values expand outward for bleed on cut edges only)
    clip_x: float
    clip_y: float
    clip_w: float
    clip_h: float


@dataclass(frozen=True)
class BaseNet:
    x0: float
    y0: float
    top_x: float
    top_y: float
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    holes: tuple[HoleRect, ...]            # page coords
    local_holes: tuple[HoleRect, ...]      # local coords relative to top panel
    spring_guides: tuple[tuple[int, float, float, float], ...]  # (idx, cx, cy, size)
    tabs: tuple[TabPoly, ...]
    panels: tuple[PanelPlacement, ...]


@dataclass(frozen=True)
class KeycapNet:
    index: int
    x0: float
    y0: float
    top_x: float
    top_y: float
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    tabs: tuple[TabPoly, ...]
    panels: tuple[PanelPlacement, ...]


@dataclass(frozen=True)
class SpringStripNet:
    index: int           # 0-based keycap slot
    pair: str            # "A" | "B"
    name: str            # e.g. "S1-A"
    x: float
    y: float
    width: float
    length: float
    cells: int
    horizontal: bool
    fold_segments: tuple[Segment, ...]


def wall_transform(
    top_x: float,
    top_y: float,
    top_w: float,
    top_h: float,
    side: Side,
) -> tuple[str, float]:
    """Return (SVG transform, upright local width) for a wall panel.

    In the transformed local coordinate frame:
      - x runs left-to-right when viewing the folded wall from outside (top face up)
      - y=0 lies on the hinge touching the top face
      - y=wall_height lies on the bottom outer edge
    """
    if side == "N":
        return f"translate({fmt(top_x + top_w)} {fmt(top_y)}) rotate(180)", top_w
    if side == "S":
        return f"translate({fmt(top_x)} {fmt(top_y + top_h)})", top_w
    if side == "E":
        return f"translate({fmt(top_x + top_w)} {fmt(top_y + top_h)}) rotate(-90)", top_h
    if side == "W":
        return f"translate({fmt(top_x)} {fmt(top_y)}) rotate(90)", top_h
    raise ValueError(f"Unknown side: {side}")


def build_base_net(spec: ClickerSpec, x0: float, y0: float, bleed: float = 0.0) -> BaseNet:
    b = spec.base
    w = b.width_mm
    d = b.depth_mm
    h = b.height_mm
    bt = b.bottom_tab_depth_mm
    btp = b.bottom_tab_taper_mm
    ct = b.corner_tab_depth_mm
    ctp = b.corner_tab_taper_mm

    # Top (hole plate) origin
    bx = x0 + bt + h
    by = y0 + bt + h

    x_l_tab = bx - h - bt
    x_l_wall = bx - h
    x_c_tab_l = bx - ct
    x_r_wall = bx + w
    x_r_tab = bx + w + h
    x_r_out = x_r_tab + bt
    x_c_tab_r = bx + w + ct

    y_t_tab = by - h - bt
    y_t_wall = by - h
    y_top_end = by + d
    y_b_wall_end = y_top_end + h
    y_bot_end = y_b_wall_end + d

    # 3 bottom glue tabs (seal bottom <-> back/left/right walls)
    b1 = TabPoly(
        "B1",
        "bottom",
        ((bx, y_t_wall), (bx + btp, y_t_tab), (x_r_wall - btp, y_t_tab), (x_r_wall, y_t_wall)),
        ((bx + x_r_wall) / 2.0, y_t_tab + bt / 2.0),
        "B1  바닥 날개 (안쪽 접착)",
    )
    b2 = TabPoly(
        "B2",
        "bottom",
        ((x_l_wall, by), (x_l_tab, by + btp), (x_l_tab, y_top_end - btp), (x_l_wall, y_top_end)),
        ((x_l_tab + x_l_wall) / 2.0, by + d / 2.0),
        "B2",
    )
    b3 = TabPoly(
        "B3",
        "bottom",
        ((x_r_tab, by), (x_r_out, by + btp), (x_r_out, y_top_end - btp), (x_r_tab, y_top_end)),
        ((x_r_tab + x_r_out) / 2.0, by + d / 2.0),
        "B3",
    )

    # 4 vertical corner glue tabs (seal back/front walls <-> left/right walls)
    a1 = TabPoly(
        "A1",
        "corner",
        ((bx, y_t_wall), (x_c_tab_l, y_t_wall + ctp), (x_c_tab_l, by - ctp), (bx, by)),
        ((bx + x_c_tab_l) / 2.0, y_t_wall + h / 2.0),
        "A1",
    )
    a2 = TabPoly(
        "A2",
        "corner",
        ((x_r_wall, y_t_wall), (x_c_tab_r, y_t_wall + ctp), (x_c_tab_r, by - ctp), (x_r_wall, by)),
        ((x_r_wall + x_c_tab_r) / 2.0, y_t_wall + h / 2.0),
        "A2",
    )
    a3 = TabPoly(
        "A3",
        "corner",
        ((bx, y_top_end), (x_c_tab_l, y_top_end + ctp), (x_c_tab_l, y_b_wall_end - ctp), (bx, y_b_wall_end)),
        ((bx + x_c_tab_l) / 2.0, y_top_end + h / 2.0),
        "A3",
    )
    a4 = TabPoly(
        "A4",
        "corner",
        ((x_r_wall, y_top_end), (x_c_tab_r, y_top_end + ctp), (x_c_tab_r, y_b_wall_end - ctp), (x_r_wall, y_b_wall_end)),
        ((x_r_wall + x_c_tab_r) / 2.0, y_top_end + h / 2.0),
        "A4",
    )

    outer: tuple[Point, ...] = (
        (bx, y_t_wall),
        # B1
        (bx + btp, y_t_tab),
        (x_r_wall - btp, y_t_tab),
        (x_r_wall, y_t_wall),
        # A2
        (x_c_tab_r, y_t_wall + ctp),
        (x_c_tab_r, by - ctp),
        (x_r_wall, by),
        # Right wall top + B3
        (x_r_tab, by),
        (x_r_out, by + btp),
        (x_r_out, y_top_end - btp),
        (x_r_tab, y_top_end),
        # Right wall bottom
        (x_r_wall, y_top_end),
        # A4
        (x_c_tab_r, y_top_end + ctp),
        (x_c_tab_r, y_b_wall_end - ctp),
        (x_r_wall, y_b_wall_end),
        # Bottom face
        (x_r_wall, y_bot_end),
        (bx, y_bot_end),
        (bx, y_b_wall_end),
        # A3
        (x_c_tab_l, y_b_wall_end - ctp),
        (x_c_tab_l, y_top_end + ctp),
        (bx, y_top_end),
        # Left wall bottom + B2
        (x_l_wall, y_top_end),
        (x_l_tab, y_top_end - btp),
        (x_l_tab, by + btp),
        (x_l_wall, by),
        # Left wall top
        (bx, by),
        # A1
        (x_c_tab_l, by - ctp),
        (x_c_tab_l, y_t_wall + ctp),
    )

    # 5 connected edges + 7 tab hinges = 12 fold segments (zero duplicates)
    folds: tuple[Segment, ...] = (
        ((bx, by), (x_r_wall, by)),
        ((bx, y_top_end), (x_r_wall, y_top_end)),
        ((bx, by), (bx, y_top_end)),
        ((x_r_wall, by), (x_r_wall, y_top_end)),
        ((bx, y_b_wall_end), (x_r_wall, y_b_wall_end)),
        # Bottom flap hinges (B1, B2, B3)
        ((bx, y_t_wall), (x_r_wall, y_t_wall)),
        ((x_l_wall, by), (x_l_wall, y_top_end)),
        ((x_r_tab, by), (x_r_tab, y_top_end)),
        # Corner flap hinges (A1..A4)
        ((bx, y_t_wall), (bx, by)),
        ((x_r_wall, y_t_wall), (x_r_wall, by)),
        ((bx, y_top_end), (bx, y_b_wall_end)),
        ((x_r_wall, y_top_end), (x_r_wall, y_b_wall_end)),
    )

    holes: list[HoleRect] = []
    local_holes: list[HoleRect] = []
    guides: list[tuple[int, float, float, float]] = []
    sw = spec.spring.width_mm
    # Mirror Y across the front wall hinge so asymmetric top/bottom margins still align!
    guide_y_from_front_hinge = b.margin_bottom_mm + b.hole_mm / 2.0

    for i in range(b.count):
        lx = b.margin_left_mm + i * (b.hole_mm + b.hole_gap_mm)
        ly = b.margin_top_mm
        local_holes.append(HoleRect(i, lx, ly, b.hole_mm))
        holes.append(HoleRect(i, bx + lx, by + ly, b.hole_mm))
        guides.append((i, bx + lx + b.hole_mm / 2.0, y_b_wall_end + guide_y_from_front_hinge, sw))

    panels: list[PanelPlacement] = [
        PanelPlacement(
            part="base_top",
            index=None,
            side=None,
            width=w,
            height=d,
            transform=f"translate({fmt(bx)} {fmt(by)})",
            clip_x=0.0,
            clip_y=0.0,
            clip_w=w,
            clip_h=d,
        )
    ]
    for side in ("N", "E", "S", "W"):
        tf, uw = wall_transform(bx, by, w, d, side)
        # E/W walls have outer cut edges at local x=0 and local x=uw (between A corner tabs and B flaps).
        # N/S walls touch A1~A4 fold hinges at x=0/uw and top/bottom hinges at y=0/h, so bleed=0 avoids tab spillover.
        if side in ("E", "W"):
            cx0, cw0 = -bleed, uw + 2.0 * bleed
        else:
            cx0, cw0 = 0.0, uw
        panels.append(
            PanelPlacement(
                part="base_wall",
                index=None,
                side=side,
                width=uw,
                height=h,
                transform=tf,
                clip_x=cx0,
                clip_y=0.0,
                clip_w=cw0,
                clip_h=h,
            )
        )
    panels.append(
        PanelPlacement(
            part="base_bottom",
            index=None,
            side=None,
            width=w,
            height=d,
            transform=f"translate({fmt(bx)} {fmt(y_b_wall_end)})",
            # Outer left/right/bottom edges of bottom face are cut edges -> bleed allowed
            clip_x=-bleed,
            clip_y=0.0,
            clip_w=w + 2.0 * bleed,
            clip_h=d + bleed,
        )
    )

    return BaseNet(
        x0=x0,
        y0=y0,
        top_x=bx,
        top_y=by,
        outer_contour=outer,
        fold_segments=folds,
        holes=tuple(holes),
        local_holes=tuple(local_holes),
        spring_guides=tuple(guides),
        tabs=(b1, b2, b3, a1, a2, a3, a4),
        panels=tuple(panels),
    )


def build_keycap_net(spec: ClickerSpec, index: int, x0: float, y0: float, bleed: float = 0.0) -> KeycapNet:
    k = spec.keycap
    w = k.width_mm
    h = k.height_mm
    t = k.tab_depth_mm
    tp = k.tab_taper_mm

    cx = x0 + h
    cy = y0 + h

    # 4 pinwheel tabs (one per vertical corner: NW, NE, SE, SW)
    t_nw = TabPoly(
        "NW",
        "keycap_corner",
        ((cx, cy - h), (cx - t, cy - h + tp), (cx - t, cy - tp), (cx, cy)),
        (cx - t / 2.0, cy - h / 2.0),
        "",
    )
    t_ne = TabPoly(
        "NE",
        "keycap_corner",
        ((cx + w, cy), (cx + w + tp, cy - t), (cx + w + h - tp, cy - t), (cx + w + h, cy)),
        (cx + w + h / 2.0, cy - t / 2.0),
        "",
    )
    t_se = TabPoly(
        "SE",
        "keycap_corner",
        ((cx + w, cy + w), (cx + w + t, cy + w + tp), (cx + w + t, cy + w + h - tp), (cx + w, cy + w + h)),
        (cx + w + t / 2.0, cy + w + h / 2.0),
        "",
    )
    t_sw = TabPoly(
        "SW",
        "keycap_corner",
        ((cx - h, cy + w), (cx - h + tp, cy + w + t), (cx - tp, cy + w + t), (cx, cy + w)),
        (cx - h / 2.0, cy + w + t / 2.0),
        "",
    )

    outer: tuple[Point, ...] = (
        (cx, cy - h),
        (cx + w, cy - h),
        (cx + w, cy),
        # NE tab
        (cx + w + tp, cy - t),
        (cx + w + h - tp, cy - t),
        (cx + w + h, cy),
        # Right wall
        (cx + w + h, cy + w),
        (cx + w, cy + w),
        # SE tab
        (cx + w + t, cy + w + tp),
        (cx + w + t, cy + w + h - tp),
        (cx + w, cy + w + h),
        # Bottom wall
        (cx, cy + w + h),
        (cx, cy + w),
        # SW tab
        (cx - tp, cy + w + t),
        (cx - h + tp, cy + w + t),
        (cx - h, cy + w),
        # Left wall
        (cx - h, cy),
        (cx, cy),
        # NW tab
        (cx - t, cy - tp),
        (cx - t, cy - h + tp),
    )

    folds: tuple[Segment, ...] = (
        ((cx, cy), (cx + w, cy)),
        ((cx, cy + w), (cx + w, cy + w)),
        ((cx, cy), (cx, cy + w)),
        ((cx + w, cy), (cx + w, cy + w)),
        # Tab hinges
        ((cx, cy - h), (cx, cy)),
        ((cx + w, cy), (cx + w + h, cy)),
        ((cx + w, cy + w), (cx + w, cy + w + h)),
        ((cx - h, cy + w), (cx, cy + w)),
    )

    panels: list[PanelPlacement] = [
        PanelPlacement(
            part="keycap_top",
            index=index,
            side=None,
            width=w,
            height=w,
            transform=f"translate({fmt(cx)} {fmt(cy)})",
            clip_x=0.0,
            clip_y=0.0,
            clip_w=w,
            clip_h=w,
        )
    ]
    for side in ("N", "E", "S", "W"):
        tf, uw = wall_transform(cx, cy, w, w, side)
        # Allow bleed only on the bottom cut edge (local y = h) and the free side (local x = w)
        # In the pinwheel layout, local x=0 always touches the glue tab hinge for all 4 walls!
        # Verify: N hinge is west (x=cx -> local x=w); E hinge is north (y=cy -> local x=w);
        #         S hinge is east (x=cx+w -> local x=w); W hinge is south (y=cy+w -> local x=w).
        # So local x=w is the tab hinge, and local x=0 is the outer cut edge!
        panels.append(
            PanelPlacement(
                part="keycap_wall",
                index=index,
                side=side,
                width=uw,
                height=h,
                transform=tf,
                clip_x=-bleed,
                clip_y=0.0,
                clip_w=uw + bleed,
                clip_h=h + bleed,
            )
        )

    return KeycapNet(
        index=index,
        x0=x0,
        y0=y0,
        top_x=cx,
        top_y=cy,
        outer_contour=outer,
        fold_segments=folds,
        tabs=(t_nw, t_ne, t_se, t_sw),
        panels=tuple(panels),
    )


def build_spring_strip(
    spec: ClickerSpec,
    index: int,
    pair: str,
    x: float,
    y: float,
    horizontal: bool = True,
) -> SpringStripNet:
    sp = spec.spring
    w = sp.width_mm
    length = sp.length_mm
    folds: list[Segment] = []
    for k in range(1, sp.cells):
        offset = k * w
        if horizontal:
            folds.append(((x + offset, y), (x + offset, y + w)))
        else:
            folds.append(((x, y + offset), (x + w, y + offset)))
    return SpringStripNet(
        index=index,
        pair=pair,
        name=f"S{index + 1}-{pair}",
        x=x,
        y=y,
        width=w,
        length=length,
        cells=sp.cells,
        horizontal=horizontal,
        fold_segments=tuple(folds),
    )
