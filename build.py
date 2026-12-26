"""CLI entrypoint to list, build, validate, export, and print A4 paper craft sheets."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from paperart.clicker.designs import list_designs as list_clicker_designs
from paperart.clicker.designs import load_design as load_clicker_design
from paperart.clicker.designs.base import DesignSkin
from paperart.clicker.layout import SheetBundle
from paperart.clicker.layout import build_sheets as build_clicker_sheets
from paperart.clicker.spec import ClickerSpec
from paperart.clicker.spec import load_spec as load_clicker_spec
from paperart.clicker.validate import validate_layout as validate_clicker_layout
from paperart.export import write_and_export_sheets
from paperart.piano.designs import list_designs as list_piano_designs
from paperart.piano.designs import load_design as load_piano_design
from paperart.piano.designs.base import PianoSkin
from paperart.piano.layout import PianoSheetBundle
from paperart.piano.layout import build_sheets as build_piano_sheets
from paperart.piano.spec import PianoSpec
from paperart.piano.spec import load_spec as load_piano_spec
from paperart.piano.validate import validate_layout as validate_piano_layout
from paperart.pleat_clicker.designs import list_designs as list_pleat_designs
from paperart.pleat_clicker.designs import load_design as load_pleat_design
from paperart.pleat_clicker.designs.base import PleatClickerSkin
from paperart.pleat_clicker.layout import PleatSheetBundle
from paperart.pleat_clicker.layout import build_sheets as build_pleat_sheets
from paperart.pleat_clicker.spec import PleatClickerSpec
from paperart.pleat_clicker.spec import load_spec as load_pleat_spec
from paperart.pleat_clicker.validate import validate_layout as validate_pleat_layout
from paperart.poly_cat.designs import list_designs as list_poly_cat_designs
from paperart.poly_cat.designs import load_design as load_poly_cat_design
from paperart.poly_cat.designs.base import PolyCatSkin
from paperart.poly_cat.layout import PolyCatSheetBundle
from paperart.poly_cat.layout import build_sheets as build_poly_cat_sheets
from paperart.poly_cat.preview import build_preview_html as build_poly_cat_preview
from paperart.poly_cat.spec import PolyCatSpec
from paperart.poly_cat.spec import load_spec as load_poly_cat_spec
from paperart.poly_cat.validate import validate_layout as validate_poly_cat_layout
from paperart.presets import validate_safe_name
from paperart.printer import default_printer_name

DEFAULT_SPEC_PATH = ROOT / "specs" / "clicker" / "compact.json"
LARGE_SPEC_PATH = ROOT / "specs" / "clicker" / "large.json"
DEFAULT_PIANO_SPEC_PATH = ROOT / "specs" / "piano" / "standard.json"
DEFAULT_PLEAT_SPEC_PATH = ROOT / "specs" / "pleat_clicker" / "large.json"
SPRING_PLEAT_SPEC_PATH = ROOT / "specs" / "pleat_clicker" / "large_spring.json"
WALL_WING_PLEAT_SPEC_PATH = ROOT / "specs" / "pleat_clicker" / "large_wall_wing.json"
DEFAULT_POLY_CAT_SPEC_PATH = ROOT / "specs" / "poly_cat" / "standard.json"


def _add_common_output_args(parser: argparse.ArgumentParser, default_out: str) -> None:
    parser.add_argument(
        "targets",
        nargs="*",
        help="Design ID(s) or file paths (e.g. poc_blank, example_classic, my_bundle/variant_a).",
    )
    parser.add_argument(
        "--list", action="store_true", help="List all available skins, presets, and local bundle variants."
    )
    parser.add_argument("--design", default=None, help="Design ID or path (alias for positional target).")
    parser.add_argument(
        "--out", default=None, help=f"Output directory (single target only; defaults to {default_out})."
    )
    parser.add_argument("--pdf", action="store_true", help="Export A4 landscape PDF via Edge.")
    parser.add_argument("--png", action="store_true", help="Export PNG previews via Edge.")
    parser.add_argument("--dpi", type=int, default=150, help="PNG preview DPI (default: 150).")
    parser.add_argument("--print", dest="do_print", action="store_true", help="Send 1:1 300 DPI sheets to printer.")
    parser.add_argument("--print-dry-run", action="store_true", help="Verify print geometry without sending paper.")
    parser.add_argument("--printer", default=None, help=f"Target Windows printer (default: {default_printer_name()}).")
    parser.add_argument("--print-dpi", type=int, default=300, help="Raster DPI for direct printing (default: 300).")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Build A4 paper craft templates.")
    subparsers = ap.add_subparsers(dest="craft", required=True)

    clicker_ap = subparsers.add_parser("clicker", help="Build A4 paper keycap clicker templates.")
    spec_group = clicker_ap.add_mutually_exclusive_group()
    spec_group.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/clicker/compact.json).",
    )
    spec_group.add_argument(
        "--large",
        action="store_true",
        help="Use the 2-page large spec (26mm keycap, specs/clicker/large.json).",
    )
    _add_common_output_args(clicker_ap, "dist/clicker/<slug>")

    piano_ap = subparsers.add_parser("piano", help="Build A4 3-sheet 1-octave mini piano templates.")
    piano_ap.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/piano/standard.json).",
    )
    _add_common_output_args(piano_ap, "dist/piano/<slug>")

    pleat_ap = subparsers.add_parser("pleat_clicker", help="Build A4 1-sheet 1-key pleated cotton clicker templates.")
    pleat_spec_group = pleat_ap.add_mutually_exclusive_group()
    pleat_spec_group.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/pleat_clicker/large.json).",
    )
    pleat_spec_group.add_argument(
        "--with-spring",
        action="store_true",
        help="Include 2-leg zigzag paper spring strips and 4x top stiffeners (specs/pleat_clicker/large_spring.json).",
    )
    pleat_spec_group.add_argument(
        "--wall-wing",
        action="store_true",
        help="Use 4-side wall-glued upward-lambda wings with taped spring creases (specs/pleat_clicker/large_wall_wing.json).",
    )
    _add_common_output_args(pleat_ap, "dist/pleat_clicker/<slug>")

    cat_ap = subparsers.add_parser("poly_cat", help="Build A4 1-sheet 26-face round low-poly cat templates.")
    cat_ap.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/poly_cat/standard.json).",
    )
    cat_ap.add_argument(
        "--preview",
        action="store_true",
        help="Export standalone zero-CDN 3D interactive preview HTML alongside sheets.",
    )
    _add_common_output_args(cat_ap, "dist/poly_cat/<slug>")
    return ap.parse_args()


def _resolve_spec_path(args: argparse.Namespace) -> Path:
    if args.large:
        return LARGE_SPEC_PATH
    if args.spec is not None:
        return Path(args.spec)
    return DEFAULT_SPEC_PATH


def _resolve_output_slug(raw_slug: str, spec_path: Path) -> str:
    slug = validate_safe_name(raw_slug, "output directory name")
    if spec_path.resolve() == LARGE_SPEC_PATH.resolve():
        return f"{slug}_large"
    return slug


def _resolve_out_dir(dist_root: Path, slug: str, out_arg: str | None, label: str) -> Path:
    if out_arg:
        return Path(out_arg).resolve()
    out_dir = (dist_root / slug).resolve()
    if dist_root not in out_dir.parents:
        raise ValueError(f"Output directory escapes {label}: {out_dir}")
    return out_dir


def _run_clicker(args: argparse.Namespace) -> int:
    if args.list:
        for name in list_clicker_designs():
            print(name)
        return 0

    targets = list(args.targets)
    if args.design:
        targets.append(args.design)
    if not targets:
        targets = ["poc_blank"]
    if args.out and len(targets) > 1:
        print("[ERROR] --out cannot be combined with multiple targets.", file=sys.stderr)
        return 1

    prepared: list[tuple[ClickerSpec, DesignSkin, str, str, SheetBundle]] = []
    seen_slugs: dict[str, str] = {}
    spec_path = _resolve_spec_path(args)
    spec = load_clicker_spec(spec_path)
    for target in targets:
        skin = load_clicker_design(target)
        slug = _resolve_output_slug(getattr(skin, "output_slug", skin.name), spec_path)
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets = build_clicker_sheets(spec, skin)
        report = validate_clicker_layout(
            spec,
            sheets.base_net,
            sheets.keycaps,
            sheets.p1_springs,
            sheets.p2_springs,
            bleed=sheets.bleed_mm,
            base_bbox=sheets.base_bbox,
        )
        for w in report.warnings:
            print(f"[WARN] ({target}) {w}")
        if not report.ok:
            for e in report.errors:
                print(f"[ERROR] ({target}) {e}", file=sys.stderr)
            return 1
        prepared.append((spec, skin, target, slug, sheets))

    dist_root = (ROOT / "dist" / "clicker").resolve()
    for spec, skin, target, slug, sheets in prepared:
        out_dir = _resolve_out_dir(dist_root, slug, args.out, "dist/clicker/")
        result = write_and_export_sheets(
            spec.page,
            f"{skin.title} (A4 1:1)",
            slug,
            f"PaperArt clicker {slug} ({spec.name})",
            sheets.pages_svg,
            out_dir,
            pdf=args.pdf,
            png=args.png,
            dpi=args.dpi,
            do_print=args.do_print,
            print_dry_run=args.print_dry_run,
            printer=args.printer,
            print_dpi=args.print_dpi,
        )
        print(f"OK: {target} -> {slug} ({spec.name}, {len(sheets.pages_svg)} page(s))")
        print(f"  Base net : {spec.base.net_width_mm:g} x {spec.base.net_height_mm:g} mm")
        print(
            f"  Keycap   : {spec.keycap.width_mm:g} x {spec.keycap.width_mm:g} x {spec.keycap.height_mm:g} mm "
            f"(hole {spec.base.hole_mm:g} mm, clearance {spec.clearance_per_side_mm:g} mm/side)"
        )
        print(
            f"  Spring   : {spec.spring.width_mm:g} x {spec.spring.length_mm:g} mm ({spec.spring.cells} cells x 8 strips)"
        )
        print(f"  SVG/HTML : {result.out_dir}")
        if result.pdf_path is not None:
            print(f"  PDF      : {result.pdf_path}")
        if result.png_paths:
            print(f"  PNG      : {', '.join(str(p) for p in result.png_paths)}")
        if result.print_output is not None:
            print(f"  PRINT    : {result.print_output}")
    return 0


def _run_piano(args: argparse.Namespace) -> int:
    if args.list:
        for name in list_piano_designs():
            print(name)
        return 0

    targets = list(args.targets)
    if args.design:
        targets.append(args.design)
    if not targets:
        targets = ["poc_blank"]
    if args.out and len(targets) > 1:
        print("[ERROR] --out cannot be combined with multiple targets.", file=sys.stderr)
        return 1

    prepared: list[tuple[PianoSpec, PianoSkin, str, str, PianoSheetBundle]] = []
    seen_slugs: dict[str, str] = {}
    spec_path = Path(args.spec) if args.spec is not None else DEFAULT_PIANO_SPEC_PATH
    spec = load_piano_spec(spec_path)
    for target in targets:
        skin = load_piano_design(target)
        slug = validate_safe_name(getattr(skin, "output_slug", skin.name), "output directory name")
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets = build_piano_sheets(spec, skin)
        report = validate_piano_layout(
            spec,
            sheets.black_keys,
            sheets.white_keys,
            sheets.keel_ribs,
            sheets.tray,
            sheets.rear_box,
            sheets.front_rail,
            sheets.header_box,
            sheets.black_springs,
            sheets.white_springs,
            p1_reserved=sheets.p1_reserved,
            p2_reserved=sheets.p2_reserved,
            p3_reserved=sheets.p3_reserved,
            bleed=sheets.bleed_mm,
        )
        for w in report.warnings:
            print(f"[WARN] ({target}) {w}")
        if not report.ok:
            for e in report.errors:
                print(f"[ERROR] ({target}) {e}", file=sys.stderr)
            return 1
        prepared.append((spec, skin, target, slug, sheets))

    dist_root = (ROOT / "dist" / "piano").resolve()
    for spec, skin, target, slug, sheets in prepared:
        out_dir = _resolve_out_dir(dist_root, slug, args.out, "dist/piano/")
        result = write_and_export_sheets(
            spec.page,
            f"{skin.title} (A4 1:1)",
            slug,
            f"PaperArt piano {slug} ({spec.name})",
            sheets.pages_svg,
            out_dir,
            pdf=args.pdf,
            png=args.png,
            dpi=args.dpi,
            do_print=args.do_print,
            print_dry_run=args.print_dry_run,
            printer=args.printer,
            print_dpi=args.print_dpi,
        )
        print(f"OK: {target} -> {slug} ({spec.name}, {len(sheets.pages_svg)} page(s))")
        print(
            f"  Keyboard : {spec.keyboard.keyboard_width_mm:g} mm wide "
            f"(pitch {spec.keyboard.white_pitch_mm:g} mm, travel {spec.keyboard.travel_mm:g} mm)"
        )
        print(
            f"  Tray     : {spec.tray_inner_width_mm:g} x {spec.tray_depth_mm:g} mm (box {spec.housing.box_width_mm:g} mm)"
        )
        print(
            f"  Springs  : black {spec.spring.black_cells}x{spec.spring.black_cell_pitch_mm:g}mm (x5), "
            f"white {spec.spring.white_cells}x{spec.spring.white_cell_pitch_mm:g}mm (x7)"
        )
        print(f"  SVG/HTML : {result.out_dir}")
        if result.pdf_path is not None:
            print(f"  PDF      : {result.pdf_path}")
        if result.png_paths:
            print(f"  PNG      : {', '.join(str(p) for p in result.png_paths)}")
        if result.print_output is not None:
            print(f"  PRINT    : {result.print_output}")
    return 0


def _resolve_pleat_spec_path(args: argparse.Namespace) -> Path:
    if args.wall_wing:
        return WALL_WING_PLEAT_SPEC_PATH
    if args.with_spring:
        return SPRING_PLEAT_SPEC_PATH
    if args.spec is not None:
        return Path(args.spec)
    return DEFAULT_PLEAT_SPEC_PATH


def _run_pleat_clicker(args: argparse.Namespace) -> int:
    if args.list:
        for name in list_pleat_designs():
            print(name)
        return 0

    targets = list(args.targets)
    if args.design:
        targets.append(args.design)
    if not targets:
        targets = ["poc_blank"]
    if args.out and len(targets) > 1:
        print("[ERROR] --out cannot be combined with multiple targets.", file=sys.stderr)
        return 1

    prepared: list[tuple[PleatClickerSpec, PleatClickerSkin, str, str, PleatSheetBundle]] = []
    seen_slugs: dict[str, str] = {}
    spec_path = _resolve_pleat_spec_path(args)
    spec = load_pleat_spec(spec_path)
    for target in targets:
        skin = load_pleat_design(target)
        raw_slug = getattr(skin, "output_slug", skin.name)
        slug = validate_safe_name(raw_slug, "output directory name")
        resolved_spec = spec_path.resolve()
        if resolved_spec == SPRING_PLEAT_SPEC_PATH.resolve():
            slug = f"{slug}_spring"
        elif resolved_spec == WALL_WING_PLEAT_SPEC_PATH.resolve():
            slug = f"{slug}_wall_wing"
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets = build_pleat_sheets(spec, skin)
        report = validate_pleat_layout(
            spec,
            sheets.keycap,
            sheets.housing,
            stiffeners=sheets.stiffeners,
            springs=sheets.springs,
            reserved=sheets.reserved,
            bleed=sheets.bleed_mm,
        )
        for w in report.warnings:
            print(f"[WARN] ({target}) {w}")
        if not report.ok:
            for e in report.errors:
                print(f"[ERROR] ({target}) {e}", file=sys.stderr)
            return 1
        prepared.append((spec, skin, target, slug, sheets))

    dist_root = (ROOT / "dist" / "pleat_clicker").resolve()
    for spec, skin, target, slug, sheets in prepared:
        out_dir = _resolve_out_dir(dist_root, slug, args.out, "dist/pleat_clicker/")
        result = write_and_export_sheets(
            spec.page,
            f"{skin.title} (A4 1:1)",
            slug,
            f"PaperArt pleat_clicker {slug} ({spec.name})",
            sheets.pages_svg,
            out_dir,
            pdf=args.pdf,
            png=args.png,
            dpi=args.dpi,
            do_print=args.do_print,
            print_dry_run=args.print_dry_run,
            printer=args.printer,
            print_dpi=args.print_dpi,
        )
        print(f"OK: {target} -> {slug} ({spec.name}, {len(sheets.pages_svg)} page(s))")
        print(
            f"  Keycap   : {spec.keycap.width_mm:g} x {spec.keycap.width_mm:g} mm "
            f"(upper {spec.keycap.upper_wall_mm:g}, pleat {spec.keycap.pleat_segment_mm:g}x2, "
            f"rest protrusion {spec.rest_protrusion_mm:g} mm)"
        )
        print(
            f"  Housing  : {spec.housing.width_mm:g} x {spec.housing.width_mm:g} x {spec.housing.height_mm:g} mm "
            f"(hole {spec.housing.hole_mm:g} mm, clearance {spec.clearance_per_side_mm:g} mm/side)"
        )
        print(f"  SVG/HTML : {result.out_dir}")
        if result.pdf_path is not None:
            print(f"  PDF      : {result.pdf_path}")
        if result.png_paths:
            print(f"  PNG      : {', '.join(str(p) for p in result.png_paths)}")
        if result.print_output is not None:
            print(f"  PRINT    : {result.print_output}")
    return 0


def _run_poly_cat(args: argparse.Namespace) -> int:
    if args.list:
        for name in list_poly_cat_designs():
            print(name)
        return 0

    targets = list(args.targets)
    if args.design:
        targets.append(args.design)
    if not targets:
        targets = ["poc_blank"]
    if args.out and len(targets) > 1:
        print("[ERROR] --out cannot be combined with multiple targets.", file=sys.stderr)
        return 1

    prepared: list[tuple[PolyCatSpec, PolyCatSkin, str, str, PolyCatSheetBundle]] = []
    seen_slugs: dict[str, str] = {}
    spec_path = Path(args.spec) if args.spec is not None else DEFAULT_POLY_CAT_SPEC_PATH
    spec = load_poly_cat_spec(spec_path)
    for target in targets:
        skin = load_poly_cat_design(target)
        slug = validate_safe_name(getattr(skin, "output_slug", skin.name), "output directory name")
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets = build_poly_cat_sheets(spec, skin)
        report = validate_poly_cat_layout(sheets)
        for w in report.warnings:
            print(f"[WARN] ({target}) {w}")
        if not report.ok:
            for e in report.errors:
                print(f"[ERROR] ({target}) {e}", file=sys.stderr)
            return 1
        prepared.append((spec, skin, target, slug, sheets))

    dist_root = (ROOT / "dist" / "poly_cat").resolve()
    for spec, skin, target, slug, sheets in prepared:
        out_dir = _resolve_out_dir(dist_root, slug, args.out, "dist/poly_cat/")
        result = write_and_export_sheets(
            spec.page,
            f"{skin.title} (A4 1:1)",
            slug,
            f"PaperArt poly_cat {slug} ({spec.name})",
            sheets.pages_svg,
            out_dir,
            pdf=args.pdf,
            png=args.png,
            dpi=args.dpi,
            do_print=args.do_print,
            print_dry_run=args.print_dry_run,
            printer=args.printer,
            print_dpi=args.print_dpi,
        )
        preview_path: Path | None = None
        if args.preview:
            preview_path = out_dir / f"{slug}_3d_preview.html"
            preview_path.write_text(
                build_poly_cat_preview(spec, sheets.mesh, title=skin.title, preset=skin.preset_data()),
                encoding="utf-8",
            )
        print(f"OK: {target} -> {slug} ({spec.name}, {len(sheets.pages_svg)} page(s))")
        print(
            f"  Body     : {spec.body.total_width_mm:g} x {spec.body.depth_mm:g} x {spec.body.height_mm:g} mm "
            "(26 faces: 8 band + 2x9 caps)"
        )
        print(f"  SVG/HTML : {result.out_dir}")
        if preview_path is not None:
            print(f"  3D HTML  : {preview_path}")
        if result.pdf_path is not None:
            print(f"  PDF      : {result.pdf_path}")
        if result.png_paths:
            print(f"  PNG      : {', '.join(str(p) for p in result.png_paths)}")
        if result.print_output is not None:
            print(f"  PRINT    : {result.print_output}")
    return 0


def main() -> int:
    args = parse_args()
    if args.craft == "clicker":
        return _run_clicker(args)
    if args.craft == "piano":
        return _run_piano(args)
    if args.craft == "pleat_clicker":
        return _run_pleat_clicker(args)
    if args.craft == "poly_cat":
        return _run_poly_cat(args)
    raise ValueError(f"Unsupported craft: {args.craft}")


if __name__ == "__main__":
    raise SystemExit(main())
