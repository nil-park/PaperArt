"""Skin interface and artwork context for dome and cylindrical/donut 3D paper squishies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from ...presets import ThemeStyle

HalfName = Literal["top", "bottom"]
BandRole = Literal["outer", "inner"]


@dataclass(frozen=True)
class SquishyPartCtx:
    half: HalfName
    part_id: str
    radius_mm: float
    flat_radius_mm: float
    rim_guide_mm: float
    bleed_mm: float


@dataclass(frozen=True)
class SquishyBandCtx:
    part_id: str
    role: BandRole
    band_index: int
    band_count: int
    width_mm: float
    height_mm: float
    full_length_mm: float
    bleed_mm: float
    side_pad_mm: float = 0.0


@dataclass(frozen=True)
class SquishyExtraCfg:
    """Optional standalone cutout accessory SVG/image placed in open sheet space."""

    svg_markup: str
    width_mm: float
    height_mm: float


class SquishySkin(Protocol):
    name: str
    output_slug: str
    title: str

    def style(self) -> ThemeStyle: ...
    def hole_diameter_override(self) -> float | None: ...
    def extra_cutout(self) -> SquishyExtraCfg | None: ...
    def svg_defs(self, part_ctx_list: tuple[SquishyPartCtx, ...]) -> tuple[str, ...]: ...
    def band_svg_defs(self, band_ctx_list: tuple[SquishyBandCtx, ...]) -> tuple[str, ...]: ...
    def paint_shell(self, ctx: SquishyPartCtx) -> str: ...
    def paint_cap(self, ctx: SquishyPartCtx) -> str: ...
    def paint_band(self, ctx: SquishyBandCtx) -> str: ...


class BaseSquishySkin:
    """Default white POC styling with no extra SVG defs."""

    name: str = "base"
    output_slug: str = "base"
    title: str = "Base Round Squishy"

    def style(self) -> ThemeStyle:
        return ThemeStyle()

    def hole_diameter_override(self) -> float | None:
        return None

    def extra_cutout(self) -> SquishyExtraCfg | None:
        return None

    def svg_defs(self, part_ctx_list: tuple[SquishyPartCtx, ...]) -> tuple[str, ...]:
        del part_ctx_list
        return ()

    def band_svg_defs(self, band_ctx_list: tuple[SquishyBandCtx, ...]) -> tuple[str, ...]:
        del band_ctx_list
        return ()

    def paint_shell(self, ctx: SquishyPartCtx) -> str:
        del ctx
        return ""

    def paint_cap(self, ctx: SquishyPartCtx) -> str:
        del ctx
        return ""

    def paint_band(self, ctx: SquishyBandCtx) -> str:
        del ctx
        return ""
