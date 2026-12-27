"""Plugin interface for custom hexa-kaleidocycle skins."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ...presets import ThemeStyle

__all__ = ["BandArtworkCtx", "BaseKaleidocycleSkin", "KaleidocycleSkin", "ThemeStyle"]


@dataclass(frozen=True)
class BandArtworkCtx:
    band: int  # 0..3
    radius_mm: float  # artwork spans [-radius_mm, +radius_mm] centered at (0, 0)
    inner_radius_mm: float


class KaleidocycleSkin(Protocol):
    name: str
    title: str

    def style(self) -> ThemeStyle: ...
    def band_bg_color(self, band: int) -> str: ...
    def paint_band_artwork(self, ctx: BandArtworkCtx) -> str: ...
    def band_preview_spec(self, ctx: BandArtworkCtx) -> dict[str, object]: ...


class BaseKaleidocycleSkin:
    name = "base"
    title = "Base Kaleidocycle Skin"

    def style(self) -> ThemeStyle:
        return ThemeStyle()

    def band_bg_color(self, band: int) -> str:
        return "#ffffff"

    def paint_band_artwork(self, ctx: BandArtworkCtx) -> str:
        return ""

    def band_preview_spec(self, ctx: BandArtworkCtx) -> dict[str, object]:
        return {"bg": self.band_bg_color(ctx.band), "label": f"{ctx.band + 1}"}
