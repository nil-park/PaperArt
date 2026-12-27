"""Generic, IP-free SVG panel painters for data-driven JSON presets and SVG icon bundles."""

from __future__ import annotations

import base64
import mimetypes
import re
from html import escape
from pathlib import Path
from typing import Any, Literal

from .svg import fmt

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


_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_PLACEHOLDER_RE = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")

_WALL_SHADE_FACTOR = {
    "N": 1.12,
    "W": 1.00,
    "E": 0.96,
    "S": 0.86,
}


def validate_hex_color(value: Any, field_name: str = "color") -> str:
    if not isinstance(value, str) or not _HEX_COLOR_RE.match(value):
        raise ValueError(f"Invalid {field_name}: '{value}' (expected #rrggbb)")
    return value.lower()


def _scale_hex(hex_color: str, factor: float) -> str:
    hx = validate_hex_color(hex_color).lstrip("#")
    r = max(0, min(255, round(int(hx[0:2], 16) * factor)))
    g = max(0, min(255, round(int(hx[2:4], 16) * factor)))
    b = max(0, min(255, round(int(hx[4:6], 16) * factor)))
    return f"#{r:02x}{g:02x}{b:02x}"


def solid_panel(w: float, h: float, color: str, bleed: float = 0.0) -> str:
    col = validate_hex_color(color, "solid.color")
    return (
        f'<rect x="{fmt(-bleed)}" y="{fmt(-bleed)}" '
        f'width="{fmt(w + 2 * bleed)}" height="{fmt(h + 2 * bleed)}" '
        f'fill="{col}" stroke="none"/>'
    )


def shaded_wall(w: float, h: float, top_color: str, bottom_color: str, bleed: float = 0.0, bands: int = 16) -> str:
    """Smooth vertical gradient approximated with self-contained horizontal bands."""
    tc = validate_hex_color(top_color, "shaded.top_color")
    bc = validate_hex_color(bottom_color, "shaded.bottom_color")
    n_bands = max(2, int(bands))
    parts: list[str] = []
    t_rgb = [int(tc[i : i + 2], 16) for i in (1, 3, 5)]
    b_rgb = [int(bc[i : i + 2], 16) for i in (1, 3, 5)]
    y_start = -bleed
    total_h = h + 2 * bleed
    bh = total_h / n_bands
    for i in range(n_bands):
        u = i / (n_bands - 1)
        col = f"#{round(t_rgb[0] + (b_rgb[0] - t_rgb[0]) * u):02x}{round(t_rgb[1] + (b_rgb[1] - t_rgb[1]) * u):02x}{round(t_rgb[2] + (b_rgb[2] - t_rgb[2]) * u):02x}"
        parts.append(
            f'<rect x="{fmt(-bleed)}" y="{fmt(y_start + i * bh)}" '
            f'width="{fmt(w + 2 * bleed)}" height="{fmt(bh + 0.06)}" '
            f'fill="{col}" stroke="none"/>'
        )
    return "\n".join(parts)


def brick_wall(
    w: float,
    h: float,
    base_color: str,
    mortar_color: str,
    side: Side | None = None,
    bleed: float = 0.0,
    rows: int = 4,
    cols: int = 3,
) -> str:
    mc = validate_hex_color(mortar_color, "brick.mortar_color")
    col = _scale_hex(base_color, _WALL_SHADE_FACTOR.get(side or "W", 1.0))
    mortar_w = max(0.35, min(w, h) * 0.036)
    row_h = h / rows
    brick_w = w / cols
    parts = [solid_panel(w, h, col, bleed=bleed)]
    for r in range(1, rows):
        my = r * row_h - mortar_w / 2.0
        parts.append(
            f'<rect x="{fmt(-bleed)}" y="{fmt(my)}" '
            f'width="{fmt(w + 2 * bleed)}" height="{fmt(mortar_w)}" '
            f'fill="{mc}" stroke="none"/>'
        )
    for r in range(rows):
        ry = r * row_h
        offset = brick_w * 0.5 if r % 2 == 1 else 0.0
        for c in range(cols + 1):
            mx = c * brick_w + offset - mortar_w / 2.0
            if -mortar_w <= mx <= w + bleed:
                parts.append(
                    f'<rect x="{fmt(mx)}" y="{fmt(ry)}" '
                    f'width="{fmt(mortar_w)}" height="{fmt(row_h)}" '
                    f'fill="{mc}" stroke="none"/>'
                )
    return "\n".join(parts)


def circle_letter_top(
    w: float,
    h: float,
    bg_color: str,
    letter_color: str,
    letter: str = "A",
    bleed: float = 0.0,
) -> str:
    lc = validate_hex_color(letter_color, "circle_letter.letter_color")
    cx, cy = w / 2.0, h / 2.0
    r = w * 0.365
    stroke_w = max(0.28, w * 0.022)
    font_size = w * 0.44
    safe_letter = escape(letter)
    return "\n".join(
        [
            solid_panel(w, h, bg_color, bleed=bleed),
            f'<circle cx="{fmt(cx)}" cy="{fmt(cy)}" r="{fmt(r)}" fill="#ffffff" stroke="#1a1a1a" stroke-width="{fmt(stroke_w)}"/>',
            (
                f'<text x="{fmt(cx)}" y="{fmt(cy + font_size * 0.04)}" '
                f'font-family="Malgun Gothic, Arial, sans-serif" font-weight="900" font-size="{fmt(font_size)}" '
                f'text-anchor="middle" dominant-baseline="central" '
                f'fill="{lc}" stroke="#1a1a1a" stroke-width="{fmt(stroke_w * 0.55)}" paint-order="stroke">{safe_letter}</text>'
            ),
        ]
    )


def resolve_asset_path(raw_path: str, base_dir: Path | None) -> Path:
    p = Path(raw_path)
    if p.is_absolute():
        return p.resolve()
    if base_dir is not None:
        resolved = (base_dir / p).resolve()
        # Prevent escaping the preset/bundle directory via ../
        if base_dir.resolve() not in resolved.parents and resolved != base_dir.resolve():
            raise ValueError(f"Asset path escapes preset directory: '{raw_path}'")
        return resolved
    return p.resolve()


def svg_data_uri(path: Path, tokens: dict[str, str] | None = None) -> str:
    """Encode an SVG file as a data URI after optional {{token}} substitution."""
    raw = path.read_text(encoding="utf-8")
    token_map = tokens or {}

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in token_map:
            raise ValueError(f"Missing token '{key}' for SVG icon {path.name}")
        return escape(str(token_map[key]), quote=True)

    rendered = _PLACEHOLDER_RE.sub(replace, raw)
    encoded = base64.b64encode(rendered.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{encoded}"


def _embed_templated_svg(
    path: Path,
    x: float,
    y: float,
    w: float,
    h: float,
    tokens: dict[str, str],
    fit: str,
    pixelated: bool,
) -> str:
    href = svg_data_uri(path, tokens)
    par = {"cover": "xMidYMid slice", "contain": "xMidYMid meet", "stretch": "none"}[fit]
    style = ' style="image-rendering:pixelated"' if pixelated else ""
    return (
        f'<image x="{fmt(x)}" y="{fmt(y)}" width="{fmt(w)}" height="{fmt(h)}" '
        f'preserveAspectRatio="{par}"{style} href="{href}"/>'
    )


def icon_panel(
    cfg: dict[str, Any],
    w: float,
    h: float,
    *,
    bleed: float = 0.0,
    preset_dir: Path | None = None,
) -> str:
    """Draw a background color plus a transparent SVG/PNG icon with optional {{token}} substitution."""
    parts: list[str] = []
    if cfg.get("bg_color"):
        parts.append(solid_panel(w, h, cfg["bg_color"], bleed=bleed))
    icon_path = resolve_asset_path(str(cfg["path"]), preset_dir)
    if not icon_path.exists():
        raise FileNotFoundError(f"Icon file not found: {icon_path}")
    inset = float(cfg.get("inset_mm", 0.0))
    ix, iy = inset, inset
    iw, ih = max(0.1, w - 2.0 * inset), max(0.1, h - 2.0 * inset)
    fit_raw = str(cfg.get("fit", "contain"))
    if fit_raw not in ("cover", "contain", "stretch"):
        raise ValueError(f"Unsupported fit mode: '{fit_raw}'")
    fit: Literal["cover", "contain", "stretch"] = fit_raw
    pixelated = bool(cfg.get("pixelated", False))
    tokens = {
        str(k): validate_hex_color(v, f"icon.tokens.{k}") if str(v).startswith("#") else str(v)
        for k, v in cfg.get("tokens", {}).items()
    }
    if icon_path.suffix.lower() == ".svg":
        parts.append(_embed_templated_svg(icon_path, ix, iy, iw, ih, tokens, fit=fit, pixelated=pixelated))
    else:
        mime, _ = mimetypes.guess_type(icon_path.name)
        if not mime:
            raise ValueError(f"Unsupported icon format: {icon_path.name}")
        parts.append(embed_image_rect(icon_path, ix, iy, iw, ih, fit=fit, pixelated=pixelated))
    return "\n".join(parts)


def render_fill(
    cfg: dict[str, Any],
    w: float,
    h: float,
    *,
    bleed: float = 0.0,
    side: Side | None = None,
    preset_dir: Path | None = None,
) -> str:
    """Dispatch a declarative JSON fill spec to a generic SVG painter (zero Python plugins)."""
    kind = cfg.get("type")
    if not kind:
        return ""
    if kind == "solid":
        return solid_panel(w, h, cfg["color"], bleed=bleed)
    if kind == "shaded":
        return shaded_wall(w, h, cfg["top_color"], cfg["bottom_color"], bleed=bleed, bands=int(cfg.get("bands", 16)))
    if kind == "brick":
        return brick_wall(
            w,
            h,
            cfg["base_color"],
            cfg["mortar_color"],
            side=side,
            bleed=bleed,
            rows=int(cfg.get("rows", 4)),
            cols=int(cfg.get("cols", 3)),
        )
    if kind == "circle_letter":
        return circle_letter_top(
            w,
            h,
            cfg["bg_color"],
            cfg.get("letter_color", "#222222"),
            letter=str(cfg.get("letter", "A")),
            bleed=bleed,
        )
    if kind == "icon":
        return icon_panel(cfg, w, h, bleed=bleed, preset_dir=preset_dir)
    if kind == "image":
        img_path = resolve_asset_path(cfg["path"], preset_dir)
        b = bleed if cfg.get("include_bleed", True) else 0.0
        return embed_image_rect(
            img_path,
            -b,
            -b,
            w + 2 * b,
            h + 2 * b,
            fit=cfg.get("fit", "cover"),
            pixelated=bool(cfg.get("pixelated", False)),
        )
    raise ValueError(f"Unknown preset fill type: '{kind}'")
