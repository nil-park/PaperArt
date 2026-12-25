"""Shared SVG stroke helpers (with contrast halos) and millimeter scale rulers."""

from __future__ import annotations

from .svg import group, line, rect, text


def stroke_path(d: str, cls: str) -> list[str]:
    if cls == "cut":
        return [f'<path d="{d}" class="cut-halo"/>', f'<path d="{d}" class="cut"/>']
    return [f'<path d="{d}" class="{cls}"/>']


def stroke_rect(x: float, y: float, w: float, h: float, cls: str) -> list[str]:
    if cls == "cut":
        return [rect(x, y, w, h, "cut-halo"), rect(x, y, w, h, "cut")]
    return [rect(x, y, w, h, cls)]


def stroke_line(x1: float, y1: float, x2: float, y2: float, cls: str) -> list[str]:
    if cls == "cut":
        return [line(x1, y1, x2, y2, "cut-halo"), line(x1, y1, x2, y2, "cut")]
    if cls == "fold":
        return [line(x1, y1, x2, y2, "fold-halo"), line(x1, y1, x2, y2, "fold")]
    return [line(x1, y1, x2, y2, cls)]


def draw_ruler(x: float, y: float, length: float, vertical: bool = False) -> str:
    """Draw a horizontal or vertical scale check ruler (mm)."""
    if not vertical:
        items = [
            text(x, y - 1.8, f"가로 축척 자 ({length:g}mm 확인)", "small"),
            line(x, y, x + length, y, "cut"),
        ]
        for mm in range(int(length) + 1):
            if mm % 10 == 0:
                tick = 3.2
                items.append(text(x + mm, y + 5.6, str(mm), "dim"))
            elif mm % 5 == 0:
                tick = 2.2
            else:
                tick = 1.2
            items.append(line(x + mm, y, x + mm, y + tick, "cut" if mm % 5 == 0 else "fold"))
        items.append(text(x + length + 3.5, y + 5.6, "mm", "dim"))
        return group(items, gid="ruler-h")

    items = [
        text(x + 1.5, y - 3.2, f"세로 {length:g}mm", "tiny"),
        line(x, y, x, y + length, "cut"),
    ]
    for mm in range(int(length) + 1):
        if mm % 10 == 0:
            tick = 2.8
            items.append(text(x + 2.0, y + mm + 0.65, str(mm), "small"))
        elif mm % 5 == 0:
            tick = 1.9
        else:
            tick = 1.0
        items.append(line(x - tick, y + mm, x, y + mm, "cut" if mm % 5 == 0 else "fold"))
    return group(items, gid="ruler-v")
