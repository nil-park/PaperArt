"""Plugin interface for custom paper keycap clicker design skins.

Every design hook draws inside an upright local coordinate system (0, 0)..(w, h)
in millimeters. The renderer applies panel rotation and <clipPath> automatically
so skins never need to compute fold orientations or clip against tabs/holes.
"""

from __future__ import annotations

import base64
import mimetypes
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from ..svg import fmt

Side = Literal["N", "E", "S", "W"]


def image_data_uri(path: str | Path) -> str:
    """Encode a local PNG/JPG/SVG asset as a self-contained data URI."""
    p = Path(path)
    mime, _ = mimetypes.guess_type(p.name)
    if not mime:
        mime = "application/octet-stream"
    encoded = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def embed_image_rect(
    path: str | Path,
    x: float,
    y: float,
    width: float,
    height: float,
    fit: Literal["cover", "contain", "stretch"] = "cover",
    pixelated: bool = False,
) -> str:
    """Build an SVG <image> tag with explicit fit mode and optional pixel rendering."""
    par = {
        "cover": "xMidYMid slice",
        "contain": "xMidYMid meet",
        "stretch": "none",
    }[fit]
    rendering = ' style="image-rendering:pixelated"' if pixelated else ""
    return (
        f'<image x="{fmt(x)}" y="{fmt(y)}" '
        f'width="{fmt(width)}" height="{fmt(height)}" '
        f'preserveAspectRatio="{par}"{rendering} href="{image_data_uri(path)}"/>'
    )


def pixel_grid(
    rows: list[str],
    palette: dict[str, str],
    x: float,
    y: float,
    cell_w: float,
    cell_h: float | None = None,
    bleed_overlap: float = 0.02,
) -> str:
    """Render an ASCII bitmap as crisp vector rectangles with tiny overlap to avoid seams."""
    ch = cell_w if cell_h is None else cell_h
    parts: list[str] = []
    for r, row in enumerate(rows):
        for c, key in enumerate(row):
            color = palette.get(key)
            if not color:
                continue
            parts.append(
                f'<rect x="{fmt(x + c * cell_w)}" y="{fmt(y + r * ch)}" '
                f'width="{fmt(cell_w + bleed_overlap)}" height="{fmt(ch + bleed_overlap)}" '
                f'fill="{color}" stroke="none" shape-rendering="crispEdges"/>'
            )
    return "\n".join(parts)


@dataclass(frozen=True)
class ThemeStyle:
    cut_color: str = "#111111"
    fold_color: str = "#444444"
    guide_color: str = "#888888"
    hatch_color: str = "#c8c8c8"
    text_color: str = "#222222"
    muted_text_color: str = "#666666"
    show_guides_on_art: bool = True
    bleed_mm: float | None = None


@dataclass(frozen=True)
class PanelCtx:
    """Upright local rectangle (0, 0) .. (width, height) in mm.

    For wall panels, y=0 always touches the TOP face edge and y=height faces the
    bottom when folded into a 3D box.
    """

    part: Literal["keycap_top", "keycap_wall", "base_wall", "base_bottom"]
    width: float
    height: float
    bleed: float = 0.0
    index: int | None = None
    side: Side | None = None
    visible_height_mm: float | None = None

    def image_data_uri(self, path: str | Path) -> str:
        return image_data_uri(path)

    def embed_image(
        self,
        path: str | Path,
        include_bleed: bool = False,
        fit: Literal["cover", "contain", "stretch"] = "cover",
        pixelated: bool = False,
    ) -> str:
        b = self.bleed if include_bleed else 0.0
        return embed_image_rect(path, -b, -b, self.width + 2 * b, self.height + 2 * b, fit=fit, pixelated=pixelated)


@dataclass(frozen=True)
class HoleRect:
    index: int
    x: float
    y: float
    size: float


@dataclass(frozen=True)
class BaseTopCtx:
    width: float
    height: float
    bleed: float
    holes: tuple[HoleRect, ...]
    margin_left: float
    margin_right: float
    margin_top: float
    margin_bottom: float
    extra: dict[str, str] = field(default_factory=dict[str, str])

    def embed_image(
        self,
        path: str | Path,
        include_bleed: bool = False,
        fit: Literal["cover", "contain", "stretch"] = "cover",
        pixelated: bool = False,
    ) -> str:
        b = self.bleed if include_bleed else 0.0
        return embed_image_rect(path, -b, -b, self.width + 2 * b, self.height + 2 * b, fit=fit, pixelated=pixelated)


@dataclass(frozen=True)
class SpringCtx:
    """Normalized local frame (0, 0) .. (length, width) in mm regardless of page orientation."""

    index: int  # 0-based keycap slot
    pair: Literal["A", "B"]
    name: str
    width: float
    length: float
    cells: int

    def embed_image(
        self,
        path: str | Path,
        fit: Literal["cover", "contain", "stretch"] = "cover",
        pixelated: bool = False,
    ) -> str:
        return embed_image_rect(path, 0.0, 0.0, self.length, self.width, fit=fit, pixelated=pixelated)


class DesignSkin(Protocol):
    name: str
    title: str

    def style(self) -> ThemeStyle: ...
    def paint_keycap_top(self, ctx: PanelCtx) -> str: ...
    def paint_keycap_wall(self, ctx: PanelCtx) -> str: ...
    def paint_base_top(self, ctx: BaseTopCtx) -> str: ...
    def paint_base_wall(self, ctx: PanelCtx) -> str: ...
    def paint_base_bottom(self, ctx: PanelCtx) -> str: ...
    def paint_spring_strip(self, ctx: SpringCtx) -> str: ...


class BaseSkin:
    """Convenient default implementation returning empty artwork layers."""

    name = "base"
    title = "Base Skin"

    def style(self) -> ThemeStyle:
        return ThemeStyle()

    def paint_keycap_top(self, ctx: PanelCtx) -> str:
        return ""

    def paint_keycap_wall(self, ctx: PanelCtx) -> str:
        return ""

    def paint_base_top(self, ctx: BaseTopCtx) -> str:
        return ""

    def paint_base_wall(self, ctx: PanelCtx) -> str:
        return ""

    def paint_base_bottom(self, ctx: PanelCtx) -> str:
        return ""

    def paint_spring_strip(self, ctx: SpringCtx) -> str:
        return ""
