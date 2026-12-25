"""Shared page dimensions and safe print margin model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PageSpec:
    width_mm: float
    height_mm: float
    safe_margin_mm: float
