"""Geometric, topological, and plugin-contract tests for paperart."""

from __future__ import annotations

import json
import math
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from paperart.designs import load_design  # noqa: E402
from paperart.designs.base import BaseSkin, BaseTopCtx, PanelCtx, ThemeStyle  # noqa: E402
from paperart.layout import build_sheets  # noqa: E402
from paperart.spec import load_spec  # noqa: E402
from paperart.svg import rect  # noqa: E402
from paperart.validate import validate_layout  # noqa: E402


def _apply_transform(tf: str, px: float, py: float) -> tuple[float, float]:
    """Parse translate(tx ty) [rotate(deg)] and transform a local point."""
    tx, ty = 0.0, 0.0
    deg = 0.0
    mt = re.search(r"translate\(\s*([-\d.]+)\s+([-\d.]+)\s*\)", tf)
    if mt:
        tx, ty = float(mt.group(1)), float(mt.group(2))
    mr = re.search(r"rotate\(\s*([-\d.]+)\s*\)", tf)
    if mr:
        deg = float(mr.group(1))
    rad = math.radians(deg)
    rx = px * math.cos(rad) - py * math.sin(rad)
    ry = px * math.sin(rad) + py * math.cos(rad)
    return tx + rx, ty + ry


class DummyColorSkin(BaseSkin):
    name = "dummy_color"
    title = "Dummy Color"

    def style(self) -> ThemeStyle:
        return ThemeStyle(show_guides_on_art=False, bleed_mm=1.0)

    def paint_keycap_top(self, ctx: PanelCtx) -> str:
        return rect(0, 0, ctx.width, ctx.height, fill="#ff0000")

    def paint_keycap_wall(self, ctx: PanelCtx) -> str:
        return rect(-ctx.bleed, 0, ctx.width + 2 * ctx.bleed, ctx.height + ctx.bleed, fill="#00aa00")

    def paint_base_top(self, ctx: BaseTopCtx) -> str:
        return rect(0, 0, ctx.width, ctx.height, fill="#0088aa")


class PaperArtTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = load_spec(ROOT / "specs" / "clicker_1x4.json")
        self.skin = load_design("poc_blank")
        self.sheets = build_sheets(self.spec, self.skin)

    def test_layout_invariants_pass(self) -> None:
        report = validate_layout(
            self.spec,
            self.sheets.base_net,
            self.sheets.keycaps,
            self.sheets.p1_springs,
            self.sheets.p2_springs,
        )
        self.assertTrue(report.ok, msg="\n".join(report.errors))

    def test_all_12_base_edges_sealed_and_fold_in_3d(self) -> None:
        bn = self.sheets.base_net
        b = self.spec.base
        self.assertEqual(len(bn.tabs), 7)
        self.assertEqual({t.code for t in bn.tabs}, {"B1", "B2", "B3", "A1", "A2", "A3", "A4"})
        self.assertEqual(len(bn.fold_segments), 12)

        # 3D fold verification: project base walls and tabs into box frame
        # Top face sits at z=0: x in [0, W], y in [0, D]; bottom face sits at z=H.
        bx, by = bn.top_x, bn.top_y
        w, d, h = b.width_mm, b.depth_mm, b.height_mm

        def fold_point(panel: str, px: float, py: float) -> tuple[float, float, float]:
            lx, ly = px - bx, py - by
            if panel == "N":
                # Hinge y=0, rotates downward into z = -ly
                return (lx, 0.0, -ly)
            if panel == "S":
                # Hinge y=d, rotates downward into z = ly - d
                return (lx, d, ly - d)
            if panel == "W":
                # Hinge x=0, rotates downward into z = -lx
                return (0.0, ly, -lx)
            if panel == "E":
                # Hinge x=w, rotates downward into z = lx - w
                return (w, ly, lx - w)
            raise ValueError(panel)

        tab_map = {t.code: t.points for t in bn.tabs}
        # B1 hinges on N bottom edge (z=h, y=0) -> folds inward onto bottom face (z=h, y>=0)
        for px, py in tab_map["B1"]:
            x3 = px - bx
            y3 = (by - h) - py
            self.assertGreaterEqual(x3, -0.01)
            self.assertLessEqual(x3, w + 0.01)
            self.assertGreaterEqual(y3, -0.01)
            self.assertLessEqual(y3, d + 0.01)
        # B2/B3 hinge on W/E bottom edges (z=h) -> fold inward onto bottom face (0<=x<=w, 0<=y<=d)
        for px, py in tab_map["B2"]:
            x3 = (bx - h) - px
            y3 = py - by
            self.assertGreaterEqual(x3, -0.01)
            self.assertLessEqual(x3, w + 0.01)
            self.assertGreaterEqual(y3, -0.01)
            self.assertLessEqual(y3, d + 0.01)
        for px, py in tab_map["B3"]:
            x3 = w - (px - (bx + w + h))
            y3 = py - by
            self.assertGreaterEqual(x3, -0.01)
            self.assertLessEqual(x3, w + 0.01)
            self.assertGreaterEqual(y3, -0.01)
            self.assertLessEqual(y3, d + 0.01)
        # A1/A3 fold from N/S walls onto W wall (x=0, y in [0,d], z in [0,h])
        for px, py in tab_map["A1"]:
            x3, _, z3 = fold_point("N", px, py)
            y3 = -x3  # rotates +90 deg onto W wall (+y)
            self.assertGreaterEqual(y3, -0.01)
            self.assertLessEqual(y3, d + 0.01)
            self.assertGreaterEqual(z3, -0.01)
            self.assertLessEqual(z3, h + 0.01)
        for px, py in tab_map["A3"]:
            x3, _, z3 = fold_point("S", px, py)
            y3 = d + x3
            self.assertGreaterEqual(y3, -0.01)
            self.assertLessEqual(y3, d + 0.01)
            self.assertGreaterEqual(z3, -0.01)
            self.assertLessEqual(z3, h + 0.01)
        # A2/A4 fold onto E wall (x=w, y in [0,d], z in [0,h])
        for px, py in tab_map["A2"]:
            x3, _, z3 = fold_point("N", px, py)
            y3 = x3 - w
            self.assertGreaterEqual(y3, -0.01)
            self.assertLessEqual(y3, d + 0.01)
            self.assertGreaterEqual(z3, -0.01)
            self.assertLessEqual(z3, h + 0.01)
        for px, py in tab_map["A4"]:
            x3, _, z3 = fold_point("S", px, py)
            y3 = d - (x3 - w)
            self.assertGreaterEqual(y3, -0.01)
            self.assertLessEqual(y3, d + 0.01)
            self.assertGreaterEqual(z3, -0.01)
            self.assertLessEqual(z3, h + 0.01)

    def test_keycap_pinwheel_tabs_fold_in_3d(self) -> None:
        w = self.spec.keycap.width_mm
        h = self.spec.keycap.height_mm
        for kc in self.sheets.keycaps:
            self.assertEqual({t.code for t in kc.tabs}, {"NW", "NE", "SE", "SW"})
            self.assertEqual(len(kc.fold_segments), 8)
            cx, cy = kc.top_x, kc.top_y
            tmap = {t.code: t.points for t in kc.tabs}
            # Each pinwheel tab must fold cleanly inside its mating side wall [0,w] x [0,h]
            for px, py in tmap["NW"]:
                y3, z3 = cx - px, cy - py
                self.assertTrue(-0.01 <= y3 <= w + 0.01 and -0.01 <= z3 <= h + 0.01)
            for px, py in tmap["NE"]:
                x3, z3 = w - (cy - py), px - (cx + w)
                self.assertTrue(-0.01 <= x3 <= w + 0.01 and -0.01 <= z3 <= h + 0.01)
            for px, py in tmap["SE"]:
                y3, z3 = w - (px - (cx + w)), py - (cy + w)
                self.assertTrue(-0.01 <= y3 <= w + 0.01 and -0.01 <= z3 <= h + 0.01)
            for px, py in tmap["SW"]:
                x3, z3 = py - (cy + w), cx - px
                self.assertTrue(-0.01 <= x3 <= w + 0.01 and -0.01 <= z3 <= h + 0.01)

    def test_wall_transforms_upright_and_orientation_preserving(self) -> None:
        bn = self.sheets.base_net
        bx, by = bn.top_x, bn.top_y
        w, d, h = self.spec.base.width_mm, self.spec.base.depth_mm, self.spec.base.height_mm
        expected_hinges = {
            "N": ((bx + w, by), (bx, by), (bx + w, by - h)),
            "S": ((bx, by + d), (bx + w, by + d), (bx, by + d + h)),
            "E": ((bx + w, by + d), (bx + w, by), (bx + w + h, by + d)),
            "W": ((bx, by), (bx, by + d), (bx - h, by)),
        }
        for p in bn.panels:
            if p.part != "base_wall":
                continue
            self.assertNotIn("scale(", p.transform)
            p0 = _apply_transform(p.transform, 0.0, 0.0)
            p1 = _apply_transform(p.transform, p.width, 0.0)
            pb = _apply_transform(p.transform, 0.0, p.height)
            e0, e1, eb = expected_hinges[p.side]
            for got, exp in ((p0, e0), (p1, e1), (pb, eb)):
                self.assertAlmostEqual(got[0], exp[0], places=4)
                self.assertAlmostEqual(got[1], exp[1], places=4)

    def test_asymmetric_margin_mirrors_bottom_guides(self) -> None:
        data = json.loads((ROOT / "specs" / "clicker_1x4.json").read_text(encoding="utf-8"))
        data["base"]["margin_top_mm"] = 4.0
        data["base"]["margin_bottom_mm"] = 9.5
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            tmp_path = Path(f.name)
        try:
            spec = load_spec(tmp_path)
            sheets = build_sheets(spec, self.skin)
            top_front_hinge = sheets.base_net.top_y + spec.base.depth_mm
            bot_front_hinge = top_front_hinge + spec.base.height_mm
            for idx, hole in enumerate(sheets.base_net.holes):
                _, gcx, gcy, _ = sheets.base_net.spring_guides[idx]
                self.assertAlmostEqual(gcx, hole.x + hole.size / 2.0, places=4)
                self.assertAlmostEqual(top_front_hinge - (hole.y + hole.size / 2.0), gcy - bot_front_hinge, places=4)
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_guides_off_and_bleed_only_on_cut_edges(self) -> None:
        for svg_text in self.sheets.pages_svg:
            ET.fromstring(svg_text)
        custom = build_sheets(self.spec, DummyColorSkin())
        for svg_text in custom.pages_svg:
            ET.fromstring(svg_text)
        # No guide overlay text inside art nets when show_guides_on_art=False
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        art_texts: list[str] = []
        for svg_text in custom.pages_svg:
            root = ET.fromstring(svg_text)
            for g in root.findall(".//svg:g", ns_svg):
                gid = g.attrib.get("id", "")
                if gid == "base-net" or gid.startswith("keycap-") or gid.startswith("spring-"):
                    for el in g.findall(".//svg:text", ns_svg):
                        if el.text:
                            art_texts.append(el.text)
        self.assertEqual(art_texts, [], msg=f"Unexpected overlay text: {art_texts}")
        # Bleed expands E/W base wall clipX to -1.0, while N/S stay at 0.0
        ew = [p for p in custom.base_net.panels if p.part == "base_wall" and p.side in ("E", "W")]
        ns = [p for p in custom.base_net.panels if p.part == "base_wall" and p.side in ("N", "S")]
        for p in ew:
            self.assertAlmostEqual(p.clip_x, -1.0, places=4)
            self.assertAlmostEqual(p.clip_w, p.width + 2.0, places=4)
        for p in ns:
            self.assertAlmostEqual(p.clip_x, 0.0, places=4)
            self.assertAlmostEqual(p.clip_w, p.width, places=4)

    def test_spring_grain_unified_and_even_cells_rejected(self) -> None:
        all_sp = self.sheets.p1_springs + self.sheets.p2_springs
        self.assertEqual(len(all_sp), 8)
        # All 8 strips share the same orientation (vertical) so paper grain matches across all 4 keys
        self.assertTrue(all(not sp.horizontal for sp in all_sp))
        # B strip first cell must NOT have a glue hatch (only A strip gets 2 glue rects)
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        for svg_text in self.sheets.pages_svg:
            root = ET.fromstring(svg_text)
            for g in root.findall(".//svg:g", ns_svg):
                gid = g.attrib.get("id", "")
                if gid.startswith("spring-"):
                    glue_count = sum(1 for r in g.findall("./svg:rect", ns_svg) if r.attrib.get("class") == "glue")
                    expected_glue = 2 if gid.endswith("-A") else 1
                    self.assertEqual(glue_count, expected_glue, msg=f"{gid} expected {expected_glue} glue rects")
        self.assertEqual(self.spec.spring.cells % 2, 1)
        data = json.loads((ROOT / "specs" / "clicker_1x4.json").read_text(encoding="utf-8"))
        data["spring"]["cells"] = 10
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            tmp_path = Path(f.name)
        try:
            bad = load_spec(tmp_path)
            bad_sheets = build_sheets(bad, self.skin)
            rep = validate_layout(bad, bad_sheets.base_net, bad_sheets.keycaps, bad_sheets.p1_springs, bad_sheets.p2_springs)
            self.assertFalse(rep.ok)
            self.assertTrue(any("odd" in e for e in rep.errors))
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_default_1u_single_page_and_large_two_pages(self) -> None:
        self.assertEqual(len(self.sheets.pages_svg), 1)
        large = load_spec(ROOT / "specs" / "clicker_1x4_large.json")
        large_sheets = build_sheets(large, self.skin)
        self.assertEqual(len(large_sheets.pages_svg), 2)
        rep = validate_layout(
            large,
            large_sheets.base_net,
            large_sheets.keycaps,
            large_sheets.p1_springs,
            large_sheets.p2_springs,
        )
        self.assertTrue(rep.ok, msg="\n".join(rep.errors))

    def test_no_duplicate_fold_segments(self) -> None:
        def norm(seg):
            a, b = seg
            pa = (round(a[0], 3), round(a[1], 3))
            pb = (round(b[0], 3), round(b[1], 3))
            return (pa, pb) if pa <= pb else (pb, pa)

        base_folds = [norm(s) for s in self.sheets.base_net.fold_segments]
        self.assertEqual(len(base_folds), len(set(base_folds)))
        for kc in self.sheets.keycaps:
            kc_folds = [norm(s) for s in kc.fold_segments]
            self.assertEqual(len(kc_folds), len(set(kc_folds)))


if __name__ == "__main__":
    unittest.main()
