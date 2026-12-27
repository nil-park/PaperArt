"""PoC blank linework skin for the 1-key wall-wing clicker."""

from __future__ import annotations

from ...presets import ThemeStyle
from ...svg import line, text
from .base import BaseClickerSkin, HousingTopCtx, PanelCtx


class PocBlankClickerSkin(BaseClickerSkin):
    name = "poc_blank"
    title = "PoC 1구 키캡 클리커 기본 선 전용"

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

    def paint_keycap_top(self, ctx: PanelCtx) -> str:
        cx, cy = ctx.width / 2.0, ctx.height / 2.0
        return "\n".join(
            [
                line(cx - 2.0, cy, cx + 2.0, cy, "guide"),
                line(cx, cy - 2.0, cx, cy + 2.0, "guide"),
                text(cx, cy - 5.2, "키캡 윗면", "label"),
                text(cx, cy + 5.2, f"{ctx.width:g}×{ctx.height:g}", "tiny"),
            ]
        )

    def paint_keycap_wall(self, ctx: PanelCtx) -> str:
        if ctx.side == "N":
            return text(ctx.width / 2.0, ctx.height / 2.0, f"벽 {ctx.height:g}", "tiny")
        return ""

    def paint_pleat_upper(self, ctx: PanelCtx) -> str:
        if ctx.side == "N":
            return text(ctx.width / 2.0, ctx.height / 2.0, f"상 날개 {ctx.height:g}", "tiny")
        return ""

    def paint_pleat_lower(self, ctx: PanelCtx) -> str:
        if ctx.side == "N":
            return text(ctx.width / 2.0, ctx.height / 2.0, f"하 날개 {ctx.height:g}", "tiny")
        return ""

    def paint_housing_top(self, ctx: HousingTopCtx) -> str:
        return text(ctx.width / 2.0, ctx.hole_y / 2.0, "상판 (구멍)", "tiny")

    def paint_housing_wall(self, ctx: PanelCtx) -> str:
        labels = {"N": "뒷벽", "S": "앞벽", "W": "좌벽", "E": "우벽"}
        return text(ctx.width / 2.0, ctx.height / 2.0, f"{labels.get(ctx.side or '', '')} {ctx.height:g}", "tiny")

    def paint_housing_bottom(self, ctx: PanelCtx) -> str:
        return text(ctx.width / 2.0, 5.0, "하우징 바닥면 (바깥)", "tiny")
