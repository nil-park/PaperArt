"""Typed skin and preset models for the 26-face low-poly cat.

Decal coordinate convention shared between 3D preview and 2D SVG net:
  - Band faces (`band_*`):
      u in [-1, +1] runs along world +x (+1 = cat's right = viewer's left when facing nose),
      scaled by the panel's local half-width w(v) for tapered belts.
      v in [-1, +1] runs along profile edge O[i] -> O[j] (front: bottom->top, top: front->back,
                    back: top->bottom, bottom: back->front).
  - Side cap faces (`cap_r_side`, `cap_l_side`):
      (y, z) are local mm coordinates on the side cap plane (+y forward/nose, +z up).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from ...presets import ThemeStyle


@dataclass(frozen=True)
class CatFaceConfig:
    eye_color: str = "#3d312d"
    blush_color: str = "#f8bcc8"
    nose_color: str = "#e596a6"
    eye_u: float = 0.56
    eye_v: float = 0.12
    eye_rx_mm: float = 2.15
    eye_ry_mm: float = 2.40
    draw_front_paws: bool = False


@dataclass(frozen=True)
class CatSpotConfig:
    face: str
    color: str
    rx_mm: float
    ry_mm: float
    u: float = 0.0
    v: float = 0.0
    y: float = 0.0
    z: float = 0.0


@dataclass(frozen=True)
class CatPresetData:
    colors: dict[str, str]
    face: CatFaceConfig | None
    spots: tuple[CatSpotConfig, ...]


class PolyCatSkin(Protocol):
    name: str
    output_slug: str
    title: str

    def style(self) -> ThemeStyle: ...
    def preset_data(self) -> CatPresetData: ...
    def face_color(self, role: str) -> str: ...
