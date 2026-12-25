"""PoC blank linework skin for the 1-octave paper mini piano."""

from __future__ import annotations

from ...presets import ThemeStyle
from .base import BasePianoSkin


class PocBlankPianoSkin(BasePianoSkin):
    name = "poc_blank"
    title = "PoC 피아노 기본 선 전용"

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
