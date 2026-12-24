"""Minimal millimeter-accurate SVG primitives (stdlib only)."""

from __future__ import annotations

from html import escape
from typing import Iterable

Point = tuple[float, float]


def fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def path_d(points: Iterable[Point], closed: bool = True) -> str:
    pts = list(points)
    if not pts:
        return ""
    parts = [f"M {fmt(pts[0][0])} {fmt(pts[0][1])}"]
    for x, y in pts[1:]:
        parts.append(f"L {fmt(x)} {fmt(y)}")
    if closed:
        parts.append("Z")
    return " ".join(parts)


def poly(points: Iterable[Point], cls: str) -> str:
    pts = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in points)
    return f'<polygon points="{pts}" class="{escape(cls, quote=True)}"/>'


def line(x1: float, y1: float, x2: float, y2: float, cls: str) -> str:
    return (
        f'<line x1="{fmt(x1)}" y1="{fmt(y1)}" x2="{fmt(x2)}" y2="{fmt(y2)}" '
        f'class="{escape(cls, quote=True)}"/>'
    )


def rect(x: float, y: float, w: float, h: float, cls: str = "", **attrs: str) -> str:
    extra = ""
    if cls:
        extra += f' class="{escape(cls, quote=True)}"'
    for k, v in attrs.items():
        extra += f' {k.replace("_", "-")}="{escape(str(v), quote=True)}"'
    return (
        f'<rect x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}"{extra}/>'
    )


def text(x: float, y: float, content: str, cls: str, **attrs: str) -> str:
    extra = ""
    for k, v in attrs.items():
        extra += f' {k.replace("_", "-")}="{escape(str(v), quote=True)}"'
    return (
        f'<text x="{fmt(x)}" y="{fmt(y)}" class="{escape(cls, quote=True)}"{extra}>'
        f"{escape(content)}</text>"
    )


def group(content: Iterable[str], gid: str = "", transform: str = "", clip_path: str = "") -> str:
    attrs = ""
    if gid:
        attrs += f' id="{escape(gid, quote=True)}"'
    if transform:
        attrs += f' transform="{escape(transform, quote=True)}"'
    if clip_path:
        attrs += f' clip-path="url(#{escape(clip_path, quote=True)})"'
    body = "\n".join(item for item in content if item)
    if not body:
        return ""
    return f"<g{attrs}>\n{body}\n</g>"


def wrap_svg(
    width_mm: float,
    height_mm: float,
    title: str,
    defs: Iterable[str],
    body: Iterable[str],
    css: str,
) -> str:
    defs_str = "\n    ".join(d for d in defs if d)
    body_str = "\n  ".join(b for b in body if b)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{fmt(width_mm)}mm" height="{fmt(height_mm)}mm" '
        f'viewBox="0 0 {fmt(width_mm)} {fmt(height_mm)}">\n'
        f"  <title>{escape(title)}</title>\n"
        "  <defs>\n"
        f"    {defs_str}\n"
        "    <style>\n"
        f"{css}\n"
        "    </style>\n"
        "  </defs>\n"
        f'  <rect x="0" y="0" width="{fmt(width_mm)}" height="{fmt(height_mm)}" fill="#ffffff"/>\n'
        f"  {body_str}\n"
        "</svg>\n"
    )
