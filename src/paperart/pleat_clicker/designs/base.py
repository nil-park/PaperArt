"""Plugin interface for custom 1-key pleated cotton clicker skins."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ...assets import Side
from ...presets import ThemeStyle

__all__ = ["BasePleatSkin", "HousingTopCtx", "PanelCtx", "PleatClickerSkin", "ThemeStyle"]


@dataclass(frozen=True)
class PanelCtx:
    part: str  # "keycap_top" | "keycap_wall" | "pleat_upper" | "pleat_lower" | "housing_wall" | "housing_bottom" | "housing_tab" | "spring_strip"
    width: float
    height: float
    bleed: float = 0.0
    side: Side | None = None


@dataclass(frozen=True)
class HousingTopCtx:
    width: float
    height: float
    bleed: float
    hole_x: float
    hole_y: float
    hole_size: float


class PleatClickerSkin(Protocol):
    name: str
    title: str

    def style(self) -> ThemeStyle: ...
    def paint_keycap_top(self, ctx: PanelCtx) -> str: ...
    def paint_keycap_wall(self, ctx: PanelCtx) -> str: ...
    def paint_pleat_upper(self, ctx: PanelCtx) -> str: ...
    def paint_pleat_lower(self, ctx: PanelCtx) -> str: ...
    def paint_housing_top(self, ctx: HousingTopCtx) -> str: ...
    def paint_housing_wall(self, ctx: PanelCtx) -> str: ...
    def paint_housing_bottom(self, ctx: PanelCtx) -> str: ...
    def paint_housing_tab(self, ctx: PanelCtx) -> str: ...
    def paint_spring_strip(self, ctx: PanelCtx) -> str: ...


class BasePleatSkin:
    name = "base"
    title = "Base Pleat Clicker Skin"

    def style(self) -> ThemeStyle:
        return ThemeStyle()

    def paint_keycap_top(self, ctx: PanelCtx) -> str:
        return ""

    def paint_keycap_wall(self, ctx: PanelCtx) -> str:
        return ""

    def paint_pleat_upper(self, ctx: PanelCtx) -> str:
        return ""

    def paint_pleat_lower(self, ctx: PanelCtx) -> str:
        return ""

    def paint_housing_top(self, ctx: HousingTopCtx) -> str:
        return ""

    def paint_housing_wall(self, ctx: PanelCtx) -> str:
        return ""

    def paint_housing_bottom(self, ctx: PanelCtx) -> str:
        return ""

    def paint_housing_tab(self, ctx: PanelCtx) -> str:
        return ""

    def paint_spring_strip(self, ctx: PanelCtx) -> str:
        return ""
