"""PoC blank linework skin for the 6-tetrahedron hexa-kaleidocycle."""

from __future__ import annotations

import math

from ...presets import ThemeStyle
from ...svg import fmt, text
from .base import BandArtworkCtx, BaseKaleidocycleSkin

_BAND_TINTS = ("#fff7d6", "#ffe7d6", "#ddf5ea", "#dff1fb")


class PocBlankKaleidocycleSkin(BaseKaleidocycleSkin):
    name = "poc_blank"
    title = "PoC 칼레이도사이클 기본 선 전용"

    def style(self) -> ThemeStyle:
        return ThemeStyle(
            cut_color="#111111",
            fold_color="#444444",
            guide_color="#888888",
            hatch_color="#c8c8c8",
            text_color="#222222",
            muted_text_color="#666666",
            show_guides_on_art=True,
            bleed_mm=0.0,
        )

    def band_bg_color(self, band: int) -> str:
        return _BAND_TINTS[band % len(_BAND_TINTS)]

    def paint_band_artwork(self, ctx: BandArtworkCtx) -> str:
        r = ctx.radius_mm
        bg = self.band_bg_color(ctx.band)
        ring_r = r * 0.64
        label_r = r * 0.48
        # Offset angles off the vertical axes and away from the dashed circle so labels stay clear of all creases.
        base_angles = (90.0, 210.0, 330.0) if ctx.band % 2 == 0 else (30.0, 150.0, 270.0)
        labels: list[str] = []
        for ang in base_angles:
            for offset in (-26.0, 26.0):
                rad = math.radians(ang + offset)
                labels.append(text(label_r * math.cos(rad), label_r * math.sin(rad), f"{ctx.band + 1}단", "tiny"))
        return "\n".join(
            [
                (
                    f'<rect x="{fmt(-r - 4.0)}" y="{fmt(-r - 4.0)}" '
                    f'width="{fmt(2.0 * r + 8.0)}" height="{fmt(2.0 * r + 8.0)}" fill="{bg}" stroke="none"/>'
                ),
                f'<circle cx="0" cy="0" r="{fmt(ring_r)}" fill="none" stroke="#888888" stroke-width="0.45" stroke-dasharray="1.5 1.2"/>',
                *labels,
            ]
        )

    def band_preview_spec(self, ctx: BandArtworkCtx) -> dict[str, object]:
        return {
            "bg": self.band_bg_color(ctx.band),
            "label": f"{ctx.band + 1}단",
        }
