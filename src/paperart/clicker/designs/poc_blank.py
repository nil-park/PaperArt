"""PoC blank linework skin (no artwork, crisp cut/fold/glue geometry only)."""

from __future__ import annotations

from ...svg import line, text
from .base import BaseSkin, BaseTopCtx, PanelCtx, SpringCtx, ThemeStyle


class PocBlankSkin(BaseSkin):
    name = "poc_blank"
    title = "PoC 기본 선 전용"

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
        idx = (ctx.index or 0) + 1
        off_top = min(5.2, ctx.height * 0.27)
        off_dim = min(5.2, ctx.height * 0.20)
        off_hint = min(8.3, ctx.height * 0.36)
        cross = min(2.0, ctx.height * 0.08)
        return "\n".join(
            [
                line(cx - cross, cy, cx + cross, cy, "guide"),
                line(cx, cy - cross, cx, cy + cross, "guide"),
                text(cx, cy - off_top, f"키캡 #{idx}", "label"),
                text(cx, cy + off_dim, f"{ctx.width:g}×{ctx.height:g}", "tiny"),
                text(cx, cy + off_hint, "뒷면 스프링", "tiny"),
            ]
        )

    def paint_keycap_wall(self, ctx: PanelCtx) -> str:
        if ctx.side == "N":
            return text(ctx.width / 2.0, ctx.height / 2.0, f"높이 {ctx.height:g}", "tiny")
        return ""

    def paint_base_top(self, ctx: BaseTopCtx) -> str:
        return ""

    def paint_base_wall(self, ctx: PanelCtx) -> str:
        labels = {"N": "뒷벽", "S": "앞벽", "W": "좌벽", "E": "우벽"}
        lbl = labels.get(ctx.side or "", "")
        if ctx.side in ("N", "S"):
            return text(ctx.width / 2.0, ctx.height / 2.0, f"{lbl} ({ctx.height:g} mm)", "tiny")
        return text(ctx.width / 2.0, ctx.height / 2.0, lbl, "tiny")

    def paint_base_bottom(self, ctx: PanelCtx) -> str:
        return text(ctx.width / 2.0, 4.0, "바닥면 (안쪽 스프링 부착 가이드)", "tiny")

    def paint_spring_strip(self, ctx: SpringCtx) -> str:
        return ""
