"""Plugin interface for custom 1-octave paper mini piano skins."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ...assets import Side
from ...presets import ThemeStyle

__all__ = ["BasePianoSkin", "PianoBoxCtx", "PianoKeyCtx", "PianoSkin", "PianoSpringCtx", "PianoTrayCtx", "ThemeStyle"]


@dataclass(frozen=True)
class PianoKeyCtx:
    note: str
    is_black: bool
    part: str  # "white_top" | "white_front" | "white_wall" | "black_top" | "black_rear_drop" | "black_front" | "black_wall"
    width: float
    height: float
    bleed: float = 0.0
    side: Side | None = None


@dataclass(frozen=True)
class PianoTrayCtx:
    part: str  # "tray_floor" | "tray_wall"
    width: float
    height: float
    bleed: float = 0.0
    side: Side | None = None


@dataclass(frozen=True)
class PianoBoxCtx:
    box: str  # "rear_box" | "front_rail" | "header_box"
    part: str  # "<box>_back" | "<box>_top" | "<box>_front" | "<box>_bottom" | "<box>_cap"
    width: float
    height: float
    bleed: float = 0.0
    side: Side | None = None


@dataclass(frozen=True)
class PianoSpringCtx:
    group: str  # "black" | "white"
    index: int
    width: float
    length: float
    cells: int


class PianoSkin(Protocol):
    name: str
    title: str

    def style(self) -> ThemeStyle: ...
    def paint_white_key(self, ctx: PianoKeyCtx) -> str: ...
    def paint_black_key(self, ctx: PianoKeyCtx) -> str: ...
    def paint_tray(self, ctx: PianoTrayCtx) -> str: ...
    def paint_box(self, ctx: PianoBoxCtx) -> str: ...
    def paint_spring_strip(self, ctx: PianoSpringCtx) -> str: ...


class BasePianoSkin:
    """Default empty-layer implementation for piano skins."""

    name = "base"
    title = "Base Piano Skin"

    def style(self) -> ThemeStyle:
        return ThemeStyle()

    def paint_white_key(self, ctx: PianoKeyCtx) -> str:
        return ""

    def paint_black_key(self, ctx: PianoKeyCtx) -> str:
        return ""

    def paint_tray(self, ctx: PianoTrayCtx) -> str:
        return ""

    def paint_box(self, ctx: PianoBoxCtx) -> str:
        return ""

    def paint_spring_strip(self, ctx: PianoSpringCtx) -> str:
        return ""
