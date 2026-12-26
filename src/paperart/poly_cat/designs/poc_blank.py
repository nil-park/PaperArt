"""Uncolored structural PoC skin for the 26-face low-poly cat."""

from __future__ import annotations

from ...presets import ThemeStyle
from .base import CatPresetData


class PocBlankPolyCatSkin:
    name = "poc_blank"
    output_slug = "poc_blank"
    title = "둥근 26면 고양이 (무지 PoC)"

    def style(self) -> ThemeStyle:
        return ThemeStyle(
            cut_color="#222222",
            fold_color="#888888",
            guide_color="#a0a0a0",
            hatch_color="#c8c8c8",
            text_color="#222222",
            muted_text_color="#555555",
            show_guides_on_art=True,
            bleed_mm=0.0,
        )

    def preset_data(self) -> CatPresetData:
        return CatPresetData(colors={"default": "#ffffff"}, face=None, spots=())

    def face_color(self, role: str) -> str:
        return "#ffffff"
