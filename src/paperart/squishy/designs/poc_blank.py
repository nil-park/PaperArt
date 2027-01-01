"""Minimal uncolored POC skin for verifying 3D squishy proportions and tape assembly."""

from __future__ import annotations

from ...presets import ThemeStyle
from ...svg import fmt
from .base import BaseSquishySkin, SquishyPartCtx


class PocBlankSquishySkin(BaseSquishySkin):
    name = "poc_blank"
    output_slug = "poc_blank"
    title = "Round Squishy POC Blank"

    def style(self) -> ThemeStyle:
        return ThemeStyle(show_guides_on_art=True)

    def paint_shell(self, ctx: SquishyPartCtx) -> str:
        r = ctx.radius_mm + ctx.bleed_mm
        return f'<circle cx="0" cy="0" r="{fmt(r)}" fill="#ffffff" stroke="none"/>'

    def paint_cap(self, ctx: SquishyPartCtx) -> str:
        r = ctx.radius_mm + ctx.bleed_mm
        return f'<circle cx="0" cy="0" r="{fmt(r)}" fill="#ffffff" stroke="none"/>'
