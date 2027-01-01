"""Skin interface and artwork context for two-half round 3D paper squishies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from ...presets import ThemeStyle

HalfName = Literal["top", "bottom"]


@dataclass(frozen=True)
class SquishyPartCtx:
    half: HalfName
    part_id: str
    radius_mm: float
    flat_radius_mm: float
    rim_guide_mm: float
    bleed_mm: float


class SquishySkin(Protocol):
    name: str
    output_slug: str
    title: str

    def style(self) -> ThemeStyle: ...
    def svg_defs(self, part_ctx_list: tuple[SquishyPartCtx, ...]) -> tuple[str, ...]: ...
    def paint_shell(self, ctx: SquishyPartCtx) -> str: ...
    def paint_cap(self, ctx: SquishyPartCtx) -> str: ...


class BaseSquishySkin:
    """Default white POC styling with no extra SVG defs."""

    name: str = "base"
    output_slug: str = "base"
    title: str = "Base Round Squishy"

    def style(self) -> ThemeStyle:
        return ThemeStyle()

    def svg_defs(self, part_ctx_list: tuple[SquishyPartCtx, ...]) -> tuple[str, ...]:
        del part_ctx_list
        return ()

    def paint_shell(self, ctx: SquishyPartCtx) -> str:
        del ctx
        return ""

    def paint_cap(self, ctx: SquishyPartCtx) -> str:
        del ctx
        return ""
