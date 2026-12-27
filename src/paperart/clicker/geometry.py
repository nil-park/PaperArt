"""Net geometry builders for the 1-key wall-wing clicker (mm)."""

from __future__ import annotations

from dataclasses import dataclass

from ..assets import Side
from ..net import PanelPlacement, Segment, TabPoly, wall_transform
from ..svg import Point, fmt
from .spec import ClickerSpec


@dataclass(frozen=True)
class KeycapNet:
    top_x: float
    top_y: float
    top_size: float
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    valley_segments: tuple[Segment, ...]
    tabs: tuple[TabPoly, ...]
    panels: tuple[PanelPlacement, ...]


@dataclass(frozen=True)
class HousingNet:
    origin_x: float
    origin_y: float
    top_x: float
    top_y: float
    bottom_x: float
    bottom_y: float
    size: float
    hole_x: float
    hole_y: float
    hole_size: float
    bottom_hole_x: float
    bottom_hole_y: float
    bottom_hole_size: float
    guide_center: Point
    outer_contour: tuple[Point, ...]
    fold_segments: tuple[Segment, ...]
    tabs: tuple[TabPoly, ...]
    panels: tuple[PanelPlacement, ...]
    wall_pin_marks: tuple[Point, ...]


def housing_floor_wall_transform(
    x0: float,
    y0: float,
    size: float,
    height: float,
    side: Side,
) -> tuple[str, float, float]:
    """Return (SVG transform, upright local width, local height) for a wall attached to the housing floor.

    In the transformed local coordinate frame:
      - x runs left-to-right when viewing the folded wall from outside (lid up)
      - y=0 lies at the outer lid rim
      - y=height lies on the fold hinge attached to bottom_floor
    """
    if side == "N":
        return f"translate({fmt(x0)} {fmt(y0 + size)}) rotate(-90)", size, height
    if side == "S":
        return f"translate({fmt(x0 + height)} {fmt(y0)}) rotate(90)", size, height
    if side == "W":
        return f"translate({fmt(x0)} {fmt(y0)})", size, height
    if side == "E":
        return f"translate({fmt(x0 + size)} {fmt(y0 + height)}) rotate(180)", size, height
    raise ValueError(f"Unknown side: {side}")


def build_keycap_net(spec: ClickerSpec, origin_x: float, origin_y: float, *, bleed: float = 0.0) -> KeycapNet:
    k = spec.keycap
    w = k.width_mm
    u = k.upper_wall_mm
    p = k.pleat_segment_mm
    fd = k.floor_tab_depth_mm
    ft = k.floor_tab_taper_mm
    cd = k.upper_corner_tab_depth_mm
    ct = k.upper_corner_tab_taper_mm
    arm = k.arm_length_mm

    tx0 = origin_x + arm
    ty0 = origin_y + arm
    tx1 = tx0 + w
    ty1 = ty0 + w

    outer: tuple[Point, ...] = (
        (tx0 + ft, origin_y),
        (tx1 - ft, origin_y),
        (tx1, origin_y + fd),
        (tx1, ty0 - u),
        (tx1 + cd, ty0 - u + ct),
        (tx1 + cd, ty0 - ct),
        (tx1, ty0),
        (tx1 + u + 2.0 * p, ty0),
        (tx1 + arm, ty0 + ft),
        (tx1 + arm, ty1 - ft),
        (tx1 + u + 2.0 * p, ty1),
        (tx1 + u, ty1),
        (tx1 + u - ct, ty1 + cd),
        (tx1 + ct, ty1 + cd),
        (tx1, ty1),
        (tx1, ty1 + u + 2.0 * p),
        (tx1 - ft, ty1 + arm),
        (tx0 + ft, ty1 + arm),
        (tx0, ty1 + u + 2.0 * p),
        (tx0, ty1 + u),
        (tx0 - cd, ty1 + u - ct),
        (tx0 - cd, ty1 + ct),
        (tx0, ty1),
        (tx0 - u - 2.0 * p, ty1),
        (origin_x, ty1 - ft),
        (origin_x, ty0 + ft),
        (tx0 - u - 2.0 * p, ty0),
        (tx0 - u, ty0),
        (tx0 - u + ct, ty0 - cd),
        (tx0 - ct, ty0 - cd),
        (tx0, ty0),
        (tx0, origin_y + fd),
    )

    fold_segments: tuple[Segment, ...] = (
        # Top -> upper_wall (4 mountain folds)
        ((tx0, ty0), (tx1, ty0)),
        ((tx1, ty0), (tx1, ty1)),
        ((tx0, ty1), (tx1, ty1)),
        ((tx0, ty0), (tx0, ty1)),
        # Knee folds: pleat_upper -> pleat_lower (4 mountain folds)
        ((tx0, ty0 - u - p), (tx1, ty0 - u - p)),
        ((tx1 + u + p, ty0), (tx1 + u + p, ty1)),
        ((tx0, ty1 + u + p), (tx1, ty1 + u + p)),
        ((tx0 - u - p, ty0), (tx0 - u - p, ty1)),
        # Ankle folds: pleat_lower -> wall glue tab (4 mountain folds)
        ((tx0, ty0 - u - 2.0 * p), (tx1, ty0 - u - 2.0 * p)),
        ((tx1 + u + 2.0 * p, ty0), (tx1 + u + 2.0 * p, ty1)),
        ((tx0, ty1 + u + 2.0 * p), (tx1, ty1 + u + 2.0 * p)),
        ((tx0 - u - 2.0 * p, ty0), (tx0 - u - 2.0 * p, ty1)),
        # Upper corner glue tabs (4 mountain folds)
        ((tx1, ty0 - u), (tx1, ty0)),
        ((tx1, ty1), (tx1 + u, ty1)),
        ((tx0, ty1), (tx0, ty1 + u)),
        ((tx0 - u, ty0), (tx0, ty0)),
    )

    valley_segments: tuple[Segment, ...] = (
        # Shoulder folds: upper_wall -> pleat_upper (4 valley folds, printed face inside crease)
        ((tx0, ty0 - u), (tx1, ty0 - u)),
        ((tx1 + u, ty0), (tx1 + u, ty1)),
        ((tx0, ty1 + u), (tx1, ty1 + u)),
        ((tx0 - u, ty0), (tx0 - u, ty1)),
    )

    tabs: tuple[TabPoly, ...] = (
        TabPoly(
            "W-N",
            "wall",
            ((tx0, origin_y + fd), (tx0 + ft, origin_y), (tx1 - ft, origin_y), (tx1, origin_y + fd)),
            (tx0 + w / 2.0, origin_y + fd / 2.0),
            "W1",
        ),
        TabPoly(
            "W-E",
            "wall",
            ((tx1 + u + 2.0 * p, ty0), (tx1 + arm, ty0 + ft), (tx1 + arm, ty1 - ft), (tx1 + u + 2.0 * p, ty1)),
            (tx1 + u + 2.0 * p + fd / 2.0, ty0 + w / 2.0),
            "W2",
        ),
        TabPoly(
            "W-S",
            "wall",
            ((tx1, ty1 + u + 2.0 * p), (tx1 - ft, ty1 + arm), (tx0 + ft, ty1 + arm), (tx0, ty1 + u + 2.0 * p)),
            (tx0 + w / 2.0, ty1 + u + 2.0 * p + fd / 2.0),
            "W3",
        ),
        TabPoly(
            "W-W",
            "wall",
            ((tx0 - u - 2.0 * p, ty1), (origin_x, ty1 - ft), (origin_x, ty0 + ft), (tx0 - u - 2.0 * p, ty0)),
            (origin_x + fd / 2.0, ty0 + w / 2.0),
            "W4",
        ),
        TabPoly(
            "K-N",
            "corner",
            ((tx1, ty0 - u), (tx1 + cd, ty0 - u + ct), (tx1 + cd, ty0 - ct), (tx1, ty0)),
            (tx1 + cd / 2.0, ty0 - u / 2.0),
            "K",
        ),
        TabPoly(
            "K-E",
            "corner",
            ((tx1 + u, ty1), (tx1 + u - ct, ty1 + cd), (tx1 + ct, ty1 + cd), (tx1, ty1)),
            (tx1 + u / 2.0, ty1 + cd / 2.0),
            "K",
        ),
        TabPoly(
            "K-S",
            "corner",
            ((tx0, ty1 + u), (tx0 - cd, ty1 + u - ct), (tx0 - cd, ty1 + ct), (tx0, ty1)),
            (tx0 - cd / 2.0, ty1 + u / 2.0),
            "K",
        ),
        TabPoly(
            "K-W",
            "corner",
            ((tx0 - u, ty0), (tx0 - u + ct, ty0 - cd), (tx0 - ct, ty0 - cd), (tx0, ty0)),
            (tx0 - u / 2.0, ty0 - cd / 2.0),
            "K",
        ),
    )

    panels: list[PanelPlacement] = [
        PanelPlacement(
            part="keycap_top",
            index=0,
            side=None,
            width=w,
            height=w,
            transform=f"translate({fmt(tx0)} {fmt(ty0)})",
            clip_x=0.0,
            clip_y=0.0,
            clip_w=w,
            clip_h=w,
        )
    ]
    sides: tuple[Side, ...] = ("N", "E", "S", "W")
    for side in sides:
        base_tf, lw = wall_transform(tx0, ty0, w, w, side)
        panels.append(
            PanelPlacement(
                part="keycap_wall",
                index=0,
                side=side,
                width=lw,
                height=u,
                transform=base_tf,
                clip_x=0.0,
                clip_y=0.0,
                clip_w=lw,
                clip_h=u,
            )
        )
        panels.append(
            PanelPlacement(
                part="pleat_upper",
                index=0,
                side=side,
                width=lw,
                height=p,
                transform=f"{base_tf} translate(0 {fmt(u)})",
                clip_x=-bleed,
                clip_y=0.0,
                clip_w=lw + 2.0 * bleed,
                clip_h=p,
            )
        )
        panels.append(
            PanelPlacement(
                part="pleat_lower",
                index=0,
                side=side,
                width=lw,
                height=p,
                transform=f"{base_tf} translate(0 {fmt(u + p)})",
                clip_x=-bleed,
                clip_y=0.0,
                clip_w=lw + 2.0 * bleed,
                clip_h=p,
            )
        )

    return KeycapNet(
        top_x=tx0,
        top_y=ty0,
        top_size=w,
        outer_contour=outer,
        fold_segments=fold_segments,
        valley_segments=valley_segments,
        tabs=tabs,
        panels=tuple(panels),
    )


def build_housing_net(spec: ClickerSpec, origin_x: float, origin_y: float, *, bleed: float = 0.0) -> HousingNet:
    h = spec.housing
    size = h.width_mm
    wh = h.height_mm
    td = h.tab_depth_mm
    tt = h.tab_taper_mm
    fi = h.lid_front_tab_inset_mm
    si = h.lid_side_tab_inset_mm
    front_taper = min(tt, 2.0)

    x0 = origin_x
    x1 = x0 + td
    x2 = x1 + size
    x3 = x2 + wh
    x4 = x3 + size
    x5 = x4 + wh

    y0 = origin_y
    y1 = y0 + wh
    y2 = y1 + size
    y3 = y2 + wh

    outer: tuple[Point, ...] = (
        (x1, y1),
        (x1 + si, y1),
        (x1 + si + tt, y1 - td),
        (x2 - si - tt, y1 - td),
        (x2 - si, y1),
        (x2, y1),
        (x3, y1),
        (x3 - td, y1 - tt),
        (x3 - td, y0 + tt),
        (x3, y0),
        (x4, y0),
        (x4 + td, y0 + tt),
        (x4 + td, y1 - tt),
        (x4, y1),
        (x5, y1),
        (x5, y2),
        (x4, y2),
        (x4 + td, y2 + tt),
        (x4 + td, y3 - tt),
        (x4, y3),
        (x3, y3),
        (x3 - td, y3 - tt),
        (x3 - td, y2 + tt),
        (x3, y2),
        (x2, y2),
        (x2 - si, y2),
        (x2 - si - tt, y2 + td),
        (x1 + si + tt, y2 + td),
        (x1 + si, y2),
        (x1, y2),
        # Lid S tab wraps outside S_wall so the interior stays flush.
        (x1, y2 - fi),
        (x0, y2 - fi - front_taper),
        (x0, y1 + fi + front_taper),
        (x1, y1 + fi),
    )
    dedup_outer = tuple(pt for i, pt in enumerate(outer) if i == 0 or pt != outer[i - 1])

    fold_segments: tuple[Segment, ...] = (
        ((x1 + si, y1), (x2 - si, y1)),
        ((x1 + si, y2), (x2 - si, y2)),
        ((x1, y1 + fi), (x1, y2 - fi)),
        ((x2, y1), (x2, y2)),
        ((x3, y1), (x3, y2)),
        ((x4, y1), (x4, y2)),
        ((x3, y1), (x4, y1)),
        ((x3, y2), (x4, y2)),
        ((x3, y0), (x3, y1)),
        ((x4, y0), (x4, y1)),
        ((x3, y2), (x3, y3)),
        ((x4, y2), (x4, y3)),
    )

    tabs: tuple[TabPoly, ...] = (
        TabPoly(
            "L-W",
            "lid",
            ((x1 + si, y1), (x1 + si + tt, y1 - td), (x2 - si - tt, y1 - td), (x2 - si, y1)),
            ((x1 + x2) / 2.0, y1 - td / 2.0),
            "T1",
        ),
        TabPoly(
            "L-E",
            "lid",
            ((x2 - si, y2), (x2 - si - tt, y2 + td), (x1 + si + tt, y2 + td), (x1 + si, y2)),
            ((x1 + x2) / 2.0, y2 + td / 2.0),
            "T2",
        ),
        TabPoly(
            "L-S",
            "lid",
            ((x1, y2 - fi), (x0, y2 - fi - front_taper), (x0, y1 + fi + front_taper), (x1, y1 + fi)),
            (x0 + td / 2.0, (y1 + y2) / 2.0),
            "T3",
        ),
        TabPoly(
            "C-WN",
            "corner",
            ((x3, y1), (x3 - td, y1 - tt), (x3 - td, y0 + tt), (x3, y0)),
            (x3 - td / 2.0, (y0 + y1) / 2.0),
            "A",
        ),
        TabPoly(
            "C-WS",
            "corner",
            ((x4, y0), (x4 + td, y0 + tt), (x4 + td, y1 - tt), (x4, y1)),
            (x4 + td / 2.0, (y0 + y1) / 2.0),
            "A",
        ),
        TabPoly(
            "C-ES",
            "corner",
            ((x4, y2), (x4 + td, y2 + tt), (x4 + td, y3 - tt), (x4, y3)),
            (x4 + td / 2.0, (y2 + y3) / 2.0),
            "A",
        ),
        TabPoly(
            "C-EN",
            "corner",
            ((x3, y3), (x3 - td, y3 - tt), (x3 - td, y2 + tt), (x3, y2)),
            (x3 - td / 2.0, (y2 + y3) / 2.0),
            "A",
        ),
    )

    n_tf, n_w, n_h = housing_floor_wall_transform(x2, y1, size, wh, "N")
    s_tf, s_w, s_h = housing_floor_wall_transform(x4, y1, size, wh, "S")
    w_tf, w_w, w_h = housing_floor_wall_transform(x3, y0, size, wh, "W")
    e_tf, e_w, e_h = housing_floor_wall_transform(x3, y2, size, wh, "E")

    panels: tuple[PanelPlacement, ...] = (
        # top_with_hole flips over N_wall hinge: +X sheet runs S->N (-v), +Y sheet runs left->right (+u).
        PanelPlacement(
            part="housing_top",
            index=None,
            side=None,
            width=size,
            height=size,
            transform=f"translate({fmt(x2)} {fmt(y1)}) rotate(90)",
            clip_x=0.0,
            clip_y=0.0,
            clip_w=size,
            clip_h=size,
        ),
        PanelPlacement(
            part="housing_wall",
            index=None,
            side="N",
            width=n_w,
            height=n_h,
            transform=n_tf,
            clip_x=-bleed,
            clip_y=0.0,
            clip_w=n_w + 2.0 * bleed,
            clip_h=n_h,
        ),
        PanelPlacement(
            part="housing_bottom",
            index=None,
            side=None,
            width=size,
            height=size,
            transform=f"translate({fmt(x3)} {fmt(y1)})",
            clip_x=0.0,
            clip_y=0.0,
            clip_w=size,
            clip_h=size,
        ),
        PanelPlacement(
            part="housing_wall",
            index=None,
            side="S",
            width=s_w,
            height=s_h,
            transform=s_tf,
            clip_x=-bleed,
            clip_y=-bleed,
            clip_w=s_w + 2.0 * bleed,
            clip_h=s_h + bleed,
        ),
        PanelPlacement(
            part="housing_wall",
            index=None,
            side="W",
            width=w_w,
            height=w_h,
            transform=w_tf,
            clip_x=0.0,
            clip_y=-bleed,
            clip_w=w_w,
            clip_h=w_h + bleed,
        ),
        PanelPlacement(
            part="housing_wall",
            index=None,
            side="E",
            width=e_w,
            height=e_h,
            transform=e_tf,
            clip_x=0.0,
            clip_y=-bleed,
            clip_w=e_w,
            clip_h=e_h + bleed,
        ),
    )

    bottom_hole_size = spec.wall_wing.bottom_hole_mm
    bottom_rim = (size - bottom_hole_size) / 2.0
    bottom_hole_x = x3 + bottom_rim
    bottom_hole_y = y1 + bottom_rim
    # Two upper corner pin-prick marks per wall define the anchor hinge line inside the housing.
    ly = wh - spec.wall_wing.anchor_height_mm
    lx0 = (size - spec.keycap.width_mm) / 2.0
    lx1 = lx0 + spec.keycap.width_mm
    wall_pin_marks: tuple[Point, ...] = (
        (x2 + ly, y2 - lx0),
        (x2 + ly, y2 - lx1),
        (x5 - ly, y1 + lx0),
        (x5 - ly, y1 + lx1),
        (x3 + lx0, y0 + ly),
        (x3 + lx1, y0 + ly),
        (x4 - lx0, y3 - ly),
        (x4 - lx1, y3 - ly),
    )

    return HousingNet(
        origin_x=origin_x,
        origin_y=origin_y,
        top_x=x1,
        top_y=y1,
        bottom_x=x3,
        bottom_y=y1,
        size=size,
        hole_x=x1 + h.rim_mm,
        hole_y=y1 + h.rim_mm,
        hole_size=h.hole_mm,
        bottom_hole_x=bottom_hole_x,
        bottom_hole_y=bottom_hole_y,
        bottom_hole_size=bottom_hole_size,
        guide_center=(x3 + size / 2.0, y1 + size / 2.0),
        outer_contour=dedup_outer,
        fold_segments=fold_segments,
        tabs=tabs,
        panels=panels,
        wall_pin_marks=wall_pin_marks,
    )
