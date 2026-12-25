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

from paperart.clicker.designs import load_design
from paperart.clicker.designs.base import BaseSkin, BaseTopCtx, PanelCtx, ThemeStyle
from paperart.clicker.layout import build_sheets
from paperart.clicker.spec import load_spec
from paperart.clicker.validate import validate_layout
from paperart.svg import rect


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
        self.spec = load_spec(ROOT / "specs" / "clicker" / "compact.json")
        self.skin = load_design("poc_blank")
        self.sheets = build_sheets(self.spec, self.skin)

    def test_layout_invariants_pass(self) -> None:
        report = validate_layout(
            self.spec,
            self.sheets.base_net,
            self.sheets.keycaps,
            self.sheets.p1_springs,
            self.sheets.p2_springs,
            bleed=self.sheets.bleed_mm,
            base_bbox=self.sheets.base_bbox,
        )
        self.assertTrue(report.ok, msg="\n".join(report.errors))
        # Verify SVG transform of base-placed matches the bbox passed to validate_layout.
        assert self.sheets.base_bbox is not None
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        p1_root = ET.fromstring(self.sheets.pages_svg[0])
        base_placed = p1_root.find(".//svg:g[@id='base-placed']", ns_svg)
        assert base_placed is not None
        tf = base_placed.attrib["transform"]
        pts = [_apply_transform(tf, px, py) for px, py in self.sheets.base_net.outer_contour]
        actual_bbox = (
            min(p[0] for p in pts),
            min(p[1] for p in pts),
            max(p[0] for p in pts),
            max(p[1] for p in pts),
        )
        for got, exp in zip(actual_bbox, self.sheets.base_bbox):
            self.assertAlmostEqual(got, exp, places=4)
        # Compact poc_blank must not print the "베이스:" caption across the spring 1A seam.
        base_group = p1_root.find(".//svg:g[@id='base-net']", ns_svg)
        assert base_group is not None
        base_texts = [el.text for el in base_group.findall(".//svg:text", ns_svg) if el.text]
        self.assertFalse(any("베이스:" in t for t in base_texts), msg=base_texts)
        # Compact base bleed must be checked against spring 1A (4.0 mm gap -> bleed=5.0 fails).
        bad_b5 = validate_layout(
            self.spec,
            self.sheets.base_net,
            self.sheets.keycaps,
            self.sheets.p1_springs,
            self.sheets.p2_springs,
            bleed=5.0,
            base_bbox=self.sheets.base_bbox,
        )
        self.assertFalse(bad_b5.ok)
        self.assertTrue(any("base net" in e for e in bad_b5.errors), msg=bad_b5.errors)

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
            assert p.side is not None
            e0, e1, eb = expected_hinges[p.side]
            for got, exp in ((p0, e0), (p1, e1), (pb, eb)):
                self.assertAlmostEqual(got[0], exp[0], places=4)
                self.assertAlmostEqual(got[1], exp[1], places=4)

    def test_asymmetric_margin_mirrors_bottom_guides(self) -> None:
        data = json.loads((ROOT / "specs" / "clicker" / "compact.json").read_text(encoding="utf-8"))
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
        # Hidden assembly labels (base tabs A/B) stay even with show_guides_on_art=False,
        # while visible guide labels ("구멍 ", "스프링 ", "키캡 ") are suppressed.
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        all_art_texts: list[str] = []
        for svg_text in custom.pages_svg:
            root = ET.fromstring(svg_text)
            for g in root.findall(".//svg:g", ns_svg):
                gid = g.attrib.get("id", "")
                if gid == "base-net" or gid.startswith(("keycap-", "spring-")):
                    for el in g.findall(".//svg:text", ns_svg):
                        if el.text:
                            all_art_texts.append(el.text)
        for forbidden in ("구멍 ", "스프링 ", "키캡 ", "뒷면 스프링", "베이스:"):
            self.assertFalse(any(forbidden in t for t in all_art_texts), msg=f"Leaked {forbidden}: {all_art_texts}")
        self.assertTrue(any("A1" == t for t in all_art_texts))
        self.assertFalse(any("풀칠" in t for t in all_art_texts))
        # Bleed expands E/W base wall clipX to -1.0, while N/S stay at 0.0
        ew = [p for p in custom.base_net.panels if p.part == "base_wall" and p.side in ("E", "W")]
        ns = [p for p in custom.base_net.panels if p.part == "base_wall" and p.side in ("N", "S")]
        for p in ew:
            self.assertAlmostEqual(p.clip_x, -1.0, places=4)
            self.assertAlmostEqual(p.clip_w, p.width + 2.0, places=4)
        for p in ns:
            self.assertAlmostEqual(p.clip_x, 0.0, places=4)
            self.assertAlmostEqual(p.clip_w, p.width, places=4)

    def test_spring_grain_unified_and_clean_strips(self) -> None:
        all_sp = self.sheets.p1_springs + self.sheets.p2_springs
        self.assertEqual(len(all_sp), 8)
        # All 8 strips share vertical grain and abut with zero gap (single shared cut lines)
        self.assertTrue(all(not sp.horizontal for sp in all_sp))
        for i in range(len(all_sp) - 1):
            self.assertAlmostEqual(all_sp[i].x + all_sp[i].width, all_sp[i + 1].x, places=4)
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        p1_root = ET.fromstring(self.sheets.pages_svg[0])
        cuts_group = p1_root.find(".//svg:g[@id='springs-p1-cuts']", ns_svg)
        assert cuts_group is not None
        # All halos precede all cut strokes so T-junction halos never break outer cut lines
        sp_classes = [el.attrib.get("class") for el in cuts_group]
        self.assertEqual(sp_classes, sorted(sp_classes, key=lambda c: 0 if c == "cut-halo" else 1))
        cut_rects = [r for r in cuts_group.findall("./svg:rect", ns_svg) if r.attrib.get("class") == "cut"]
        cut_lines = [l for l in cuts_group.findall("./svg:line", ns_svg) if l.attrib.get("class") == "cut"]
        self.assertEqual(len(cut_rects), 1)
        self.assertEqual(len(cut_lines), len(all_sp) - 1)
        # Spring strips stay clean (no white end boxes, glue hatches, or attachment labels)
        for svg_text in self.sheets.pages_svg:
            root = ET.fromstring(svg_text)
            for g in root.findall(".//svg:g", ns_svg):
                gid = g.attrib.get("id", "")
                if gid.startswith("spring-"):
                    for r in g.findall("./svg:rect", ns_svg):
                        self.assertNotIn(r.attrib.get("class"), ("glue", "end-white"))
                    self.assertEqual(g.findall(".//svg:text", ns_svg), [])
        # Fewer than 3 cells must still fail validation
        data = json.loads((ROOT / "specs" / "clicker" / "compact.json").read_text(encoding="utf-8"))
        data["spring"]["cells"] = 2
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            tmp_path = Path(f.name)
        try:
            bad = load_spec(tmp_path)
            bad_sheets = build_sheets(bad, self.skin)
            rep = validate_layout(
                bad,
                bad_sheets.base_net,
                bad_sheets.keycaps,
                bad_sheets.p1_springs,
                bad_sheets.p2_springs,
                bleed=bad_sheets.bleed_mm,
                base_bbox=bad_sheets.base_bbox,
            )
            self.assertFalse(rep.ok)
            self.assertTrue(any(">= 3" in e for e in rep.errors))
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_keycaps_zero_gap_shared_cuts_and_bleed(self) -> None:
        from paperart.clicker.validate import check_tabs_disjoint

        keycaps = self.sheets.keycaps
        span = self.spec.keycap.net_span_mm
        self.assertEqual(len(keycaps), 4)
        for i in range(len(keycaps) - 1):
            self.assertAlmostEqual(keycaps[i].y0 + span, keycaps[i + 1].y0, places=4)
        # All tabs across all keycaps in the zero-gap column must stay strictly disjoint
        all_tabs = [t for kc in keycaps for t in kc.tabs]
        tab_errors: list[str] = []
        check_tabs_disjoint("keycap-col", all_tabs, tab_errors)
        self.assertEqual(tab_errors, [])
        # Single outer closed cut path + exactly N-1 interior shared horizontal cut lines
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        p1_root = ET.fromstring(self.sheets.pages_svg[0])
        cuts_group = p1_root.find(".//svg:g[@id='keycaps-cuts']", ns_svg)
        assert cuts_group is not None
        kc_classes = [el.attrib.get("class") for el in cuts_group]
        self.assertEqual(kc_classes, sorted(kc_classes, key=lambda c: 0 if c == "cut-halo" else 1))
        cut_paths = [p for p in cuts_group.findall("./svg:path", ns_svg) if p.attrib.get("class") == "cut"]
        cut_lines = [l for l in cuts_group.findall("./svg:line", ns_svg) if l.attrib.get("class") == "cut"]
        self.assertEqual(len(cut_paths), 1)
        self.assertEqual(len(cut_lines), len(keycaps) - 1)
        for kc in keycaps:
            kc_group = p1_root.find(f".//svg:g[@id='keycap-{kc.index + 1}']", ns_svg)
            assert kc_group is not None
            self.assertEqual([e for e in kc_group.iter() if e.attrib.get("class") == "cut"], [])
        # Shared N/S edges carry bleed=0 while unshared outer edges retain bleed=1.0
        custom = build_sheets(self.spec, DummyColorSkin())
        h = self.spec.keycap.height_mm
        for kc in custom.keycaps:
            for p in kc.panels:
                if p.part != "keycap_wall":
                    continue
                is_shared = (p.side == "N" and kc.index > 0) or (p.side == "S" and kc.index < len(custom.keycaps) - 1)
                expected_h = h if is_shared else h + 1.0
                self.assertAlmostEqual(
                    p.clip_h,
                    expected_h,
                    places=4,
                    msg=f"keycap-{kc.index + 1} side={p.side}",
                )

    def test_default_compact_single_page_and_large_two_pages(self) -> None:
        self.assertEqual(len(self.sheets.pages_svg), 1)
        large = load_spec(ROOT / "specs" / "clicker" / "large.json")
        large_sheets = build_sheets(large, self.skin)
        self.assertEqual(len(large_sheets.pages_svg), 2)
        self.assertEqual(large.spring.cells, 14)
        self.assertTrue(all(sp.horizontal for sp in large_sheets.p1_springs + large_sheets.p2_springs))
        rep = validate_layout(
            large,
            large_sheets.base_net,
            large_sheets.keycaps,
            large_sheets.p1_springs,
            large_sheets.p2_springs,
            bleed=large_sheets.bleed_mm,
            base_bbox=large_sheets.base_bbox,
        )
        self.assertTrue(rep.ok, msg="\n".join(rep.errors))

    def test_json_preset_builds_clean_svgs(self) -> None:
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        large = load_spec(ROOT / "specs" / "clicker" / "large.json")
        skin = load_design("example_classic")
        for spec in (self.spec, large):
            sheets = build_sheets(spec, skin)
            rep = validate_layout(
                spec,
                sheets.base_net,
                sheets.keycaps,
                sheets.p1_springs,
                sheets.p2_springs,
                bleed=sheets.bleed_mm,
                base_bbox=sheets.base_bbox,
            )
            self.assertTrue(rep.ok, msg=f"example_classic/{spec.name}: {rep.errors}")
            for svg_text in sheets.pages_svg:
                root = ET.fromstring(svg_text)
                for g in root.findall(".//svg:g", ns_svg):
                    gid = g.attrib.get("id", "")
                    if gid == "base-net" or gid.startswith("keycap-"):
                        texts = [el.text for el in g.findall(".//svg:text", ns_svg) if el.text]
                        for forbidden in ("구멍 ", "스프링 ", "뒷벽", "앞벽", "좌벽", "우벽", "풀칠"):
                            self.assertFalse(
                                any(forbidden in t for t in texts),
                                msg=f"Leaked guide text in {gid}: {texts}",
                            )
                    elif gid.startswith("spring-"):
                        texts = [el.text for el in g.findall(".//svg:text", ns_svg) if el.text]
                        self.assertEqual(texts, [], msg=f"Unexpected spring text in {gid}: {texts}")

    def test_unknown_preset_fill_raises(self) -> None:
        from paperart.clicker.designs.preset import PresetSkin

        bad_skin = PresetSkin({"name": "bad", "keycaps": [{"top": {"type": "nonexistent"}}]})
        with self.assertRaises(ValueError):
            build_sheets(self.spec, bad_skin)

    def test_preset_validation_escaping_and_bundle_tokens(self) -> None:
        from paperart.assets import circle_letter_top, validate_hex_color
        from paperart.clicker.designs.preset import PresetSkin, load_bundle_variant

        # Unsafe name rejected
        with self.assertRaises(ValueError):
            PresetSkin({"name": "../evil", "keycaps": []})
        # Bad hex colors rejected
        for bad in ("#fff", "red", "123456"):
            with self.assertRaises(ValueError):
                validate_hex_color(bad)
        # Special char '&' escaped into valid SVG
        frag = circle_letter_top(18.0, 18.0, "#112233", "#445566", letter="&")
        ET.fromstring(f'<svg xmlns="http://www.w3.org/2000/svg">{frag}</svg>')

        # Bundle manifest + templated transparent SVG icon
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "demo"
            (bdir / "icons").mkdir(parents=True)
            (bdir / "icons" / "dot.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4" fill="{{dot_color}}"/></svg>',
                encoding="utf-8",
            )
            manifest = {
                "bundle": "demo",
                "defaults": {"style": {"show_guides_on_art": False, "bleed_mm": 1.0}},
                "variants": {
                    "red": {
                        "title": "Demo Red",
                        "keycaps": [
                            {
                                "top": {
                                    "type": "icon",
                                    "bg_color": "#ffffff",
                                    "path": "icons/dot.svg",
                                    "tokens": {"dot_color": "#cc0000"},
                                }
                            }
                        ],
                    }
                },
            }
            mp = bdir / "manifest.json"
            mp.write_text(json.dumps(manifest), encoding="utf-8")
            skin = load_bundle_variant(mp, "red")
            self.assertEqual(skin.output_slug, "demo_red")
            sheets = build_sheets(self.spec, skin)
            self.assertIn("data:image/svg+xml;base64,", sheets.pages_svg[0])
            ET.fromstring(sheets.pages_svg[0])

    def test_validate_uses_effective_bleed_and_rejects_negative(self) -> None:
        from paperart.clicker.designs.preset import PresetSkin

        huge_bleed_skin = PresetSkin(
            {
                "name": "huge_bleed",
                "style": {"bleed_mm": 20.0},
                "keycaps": [{"top": {"type": "solid", "color": "#ff0000"}}],
            }
        )
        huge_sheets = build_sheets(self.spec, huge_bleed_skin)
        # Compact 1-page rejects bleed=20 overlap, so build_sheets falls back to 2 pages;
        # forcing validate_layout on compact geometry or negative bleed must fail explicitly.
        neg_rep = validate_layout(
            self.spec,
            self.sheets.base_net,
            self.sheets.keycaps,
            self.sheets.p1_springs,
            self.sheets.p2_springs,
            bleed=-1.0,
        )
        self.assertFalse(neg_rep.ok)
        self.assertTrue(any("non-negative" in e for e in neg_rep.errors))
        huge_rep_on_compact = validate_layout(
            self.spec,
            self.sheets.base_net,
            self.sheets.keycaps,
            self.sheets.p1_springs,
            self.sheets.p2_springs,
            bleed=huge_sheets.bleed_mm,
            base_bbox=self.sheets.base_bbox,
        )
        self.assertFalse(huge_rep_on_compact.ok)
        huge_rep_on_two_page = validate_layout(
            self.spec,
            huge_sheets.base_net,
            huge_sheets.keycaps,
            huge_sheets.p1_springs,
            huge_sheets.p2_springs,
            bleed=huge_sheets.bleed_mm,
            base_bbox=huge_sheets.base_bbox,
        )
        self.assertFalse(huge_rep_on_two_page.ok)
        self.assertEqual(len(huge_sheets.pages_svg), 2)

    def test_two_page_float_spring_abut_and_reserved_checks(self) -> None:
        data = json.loads((ROOT / "specs" / "clicker" / "large.json").read_text(encoding="utf-8"))
        data["spring"]["width_mm"] = 17.4
        data["spring"]["cells"] = 10
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            tmp_path = Path(f.name)
        try:
            custom = load_spec(tmp_path)
            sheets = build_sheets(custom, self.skin)
            rep = validate_layout(
                custom,
                sheets.base_net,
                sheets.keycaps,
                sheets.p1_springs,
                sheets.p2_springs,
                bleed=sheets.bleed_mm,
                base_bbox=sheets.base_bbox,
            )
            self.assertTrue(rep.ok, msg="\n".join(rep.errors))
        finally:
            tmp_path.unlink(missing_ok=True)

        bad_data = json.loads((ROOT / "specs" / "clicker" / "large.json").read_text(encoding="utf-8"))
        bad_data["spring"]["cells"] = 11
        bad_data["base"]["margin_top_mm"] = 13.0
        bad_data["base"]["margin_bottom_mm"] = 13.0
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(bad_data, f)
            tmp_bad = Path(f.name)
        try:
            bad = load_spec(tmp_bad)
            bad_sheets = build_sheets(bad, self.skin)
            bad_rep = validate_layout(
                bad,
                bad_sheets.base_net,
                bad_sheets.keycaps,
                bad_sheets.p1_springs,
                bad_sheets.p2_springs,
                bleed=bad_sheets.bleed_mm,
                base_bbox=bad_sheets.base_bbox,
            )
            self.assertFalse(bad_rep.ok)
            self.assertTrue(any("legend" in e for e in bad_rep.errors), msg=bad_rep.errors)
        finally:
            tmp_bad.unlink(missing_ok=True)

        # Horizontal 2-page (16x224mm 14-cell) uses zero-gap keycap row + shared cuts,
        # accepts bleed=1.0, and rejects bleed=8.0 hitting springs/reserved areas.
        from paperart.clicker.validate import check_tabs_disjoint

        large = load_spec(ROOT / "specs" / "clicker" / "large.json")
        large_sheets = build_sheets(large, self.skin)
        span = large.keycap.net_span_mm
        for i in range(len(large_sheets.keycaps) - 1):
            self.assertAlmostEqual(large_sheets.keycaps[i].x0 + span, large_sheets.keycaps[i + 1].x0, places=4)
        tab_errors: list[str] = []
        check_tabs_disjoint("keycap-row", [t for kc in large_sheets.keycaps for t in kc.tabs], tab_errors)
        self.assertEqual(tab_errors, [])
        ns_svg = {"svg": "http://www.w3.org/2000/svg"}
        p2_root = ET.fromstring(large_sheets.pages_svg[1])
        cuts_group = p2_root.find(".//svg:g[@id='keycaps-cuts']", ns_svg)
        assert cuts_group is not None
        kc_classes = [el.attrib.get("class") for el in cuts_group]
        self.assertEqual(kc_classes, sorted(kc_classes, key=lambda c: 0 if c == "cut-halo" else 1))
        self.assertEqual(
            len([p for p in cuts_group.findall("./svg:path", ns_svg) if p.attrib.get("class") == "cut"]), 1
        )
        self.assertEqual(
            len([l for l in cuts_group.findall("./svg:line", ns_svg) if l.attrib.get("class") == "cut"]),
            len(large_sheets.keycaps) - 1,
        )
        ok_b1 = validate_layout(
            large,
            large_sheets.base_net,
            large_sheets.keycaps,
            large_sheets.p1_springs,
            large_sheets.p2_springs,
            bleed=1.0,
            base_bbox=large_sheets.base_bbox,
        )
        self.assertTrue(ok_b1.ok, msg=ok_b1.errors)
        ok_b2 = validate_layout(
            large,
            large_sheets.base_net,
            large_sheets.keycaps,
            large_sheets.p1_springs,
            large_sheets.p2_springs,
            bleed=2.0,
            base_bbox=large_sheets.base_bbox,
        )
        self.assertTrue(ok_b2.ok, msg=ok_b2.errors)
        bad_b25 = validate_layout(
            large,
            large_sheets.base_net,
            large_sheets.keycaps,
            large_sheets.p1_springs,
            large_sheets.p2_springs,
            bleed=2.5,
            base_bbox=large_sheets.base_bbox,
        )
        self.assertFalse(bad_b25.ok)
        self.assertTrue(any("base net" in e for e in bad_b25.errors), msg=bad_b25.errors)
        # poc_blank large must not print the "베이스:" caption across the horizontal spring strip.
        p1_root = ET.fromstring(large_sheets.pages_svg[0])
        base_group = p1_root.find(".//svg:g[@id='base-net']", ns_svg)
        assert base_group is not None
        base_texts = [el.text for el in base_group.findall(".//svg:text", ns_svg) if el.text]
        self.assertFalse(any("베이스:" in t for t in base_texts), msg=base_texts)

    def test_single_page_falls_back_to_two_pages_when_gap_grows(self) -> None:
        data = json.loads((ROOT / "specs" / "clicker" / "compact.json").read_text(encoding="utf-8"))
        data["base"]["hole_gap_mm"] = 10.0
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(data, f)
            tmp_path = Path(f.name)
        try:
            wider = load_spec(tmp_path)
            sheets = build_sheets(wider, self.skin)
            self.assertEqual(len(sheets.pages_svg), 2)
            rep = validate_layout(
                wider,
                sheets.base_net,
                sheets.keycaps,
                sheets.p1_springs,
                sheets.p2_springs,
                bleed=sheets.bleed_mm,
                base_bbox=sheets.base_bbox,
            )
            self.assertTrue(rep.ok, msg="\n".join(rep.errors))
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_cli_large_option_and_spec_mutex(self) -> None:
        import subprocess

        with tempfile.TemporaryDirectory() as td:
            res = subprocess.run(
                [sys.executable, str(ROOT / "build.py"), "clicker", "example_classic", "--large", "--out", td],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("-> example_classic_large (clicker_1x4_large, 2 page(s))", res.stdout)
            out_dir = Path(td)
            self.assertTrue((out_dir / "page1.svg").is_file())
            self.assertTrue((out_dir / "page2.svg").is_file())
            self.assertTrue((out_dir / "example_classic_large_a4.html").is_file())

        with tempfile.TemporaryDirectory() as td_conflict:
            conflict = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "build.py"),
                    "clicker",
                    "example_classic",
                    "--large",
                    "--spec",
                    "specs/clicker/compact.json",
                    "--out",
                    td_conflict,
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(conflict.returncode, 2)
        self.assertIn("not allowed with argument", conflict.stderr)

    def test_local_dirs_never_tracked_in_git(self) -> None:
        import subprocess

        res = subprocess.run(
            ["git", "ls-files", "presets/local", "assets/local"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(res.stdout.strip(), "", msg=f"Untracked local dir violation: {res.stdout}")

    def test_no_duplicate_fold_segments(self) -> None:
        from paperart.clicker.geometry import Segment
        from paperart.svg import Point

        def norm(seg: Segment) -> tuple[Point, Point]:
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
