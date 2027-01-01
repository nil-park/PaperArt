"""CLI entrypoint to list, build, validate, export, and print A4 paper craft sheets."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from paperart.clicker.designs import list_designs as list_clicker_designs
from paperart.clicker.designs import load_design as load_clicker_design
from paperart.clicker.designs.base import ClickerSkin
from paperart.clicker.layout import SheetBundle
from paperart.clicker.layout import build_sheets as build_clicker_sheets
from paperart.clicker.spec import ClickerSpec
from paperart.clicker.spec import load_spec as load_clicker_spec
from paperart.clicker.validate import validate_layout as validate_clicker_layout
from paperart.export import write_and_export_sheets
from paperart.kaleidocycle.designs import list_designs as list_kaleidocycle_designs
from paperart.kaleidocycle.designs import load_design as load_kaleidocycle_design
from paperart.kaleidocycle.designs.base import KaleidocycleSkin
from paperart.kaleidocycle.layout import KaleidocycleSheetBundle
from paperart.kaleidocycle.layout import build_sheets as build_kaleidocycle_sheets
from paperart.kaleidocycle.preview import build_preview_html as build_kaleidocycle_preview
from paperart.kaleidocycle.spec import KaleidocycleSpec
from paperart.kaleidocycle.spec import load_spec as load_kaleidocycle_spec
from paperart.kaleidocycle.validate import validate_layout as validate_kaleidocycle_layout
from paperart.kaleidocycle.validate import validate_spec as validate_kaleidocycle_spec
from paperart.piano.designs import list_designs as list_piano_designs
from paperart.piano.designs import load_design as load_piano_design
from paperart.piano.designs.base import PianoSkin
from paperart.piano.layout import PianoSheetBundle
from paperart.piano.layout import build_sheets as build_piano_sheets
from paperart.piano.spec import PianoSpec
from paperart.piano.spec import load_spec as load_piano_spec
from paperart.piano.validate import validate_layout as validate_piano_layout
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
from paperart.squishy.clamshell import (
    ClamshellSheetBundle,
    build_clamshell_sheets,
    validate_clamshell_layout,
    validate_clamshell_spec,
)
from paperart.squishy.cylinder import (
    CylinderSheetBundle,
    build_cylinder_sheets,
    validate_cylinder_layout,
    validate_cylinder_spec,
)
from paperart.squishy.designs import list_designs as list_squishy_designs
from paperart.squishy.designs import load_design as load_squishy_design
from paperart.squishy.designs.base import SquishySkin
from paperart.squishy.layout import SquishySheetBundle
from paperart.squishy.layout import build_sheets as build_squishy_sheets
from paperart.squishy.spec import SquishySpec
from paperart.squishy.spec import load_spec as load_squishy_spec
from paperart.squishy.validate import validate_layout as validate_squishy_layout
from paperart.squishy.validate import validate_spec as validate_squishy_spec

DEFAULT_CLICKER_SPEC_PATH = ROOT / "specs" / "clicker" / "standard.json"
DEFAULT_KALEIDOCYCLE_SPEC_PATH = ROOT / "specs" / "kaleidocycle" / "standard.json"
DEFAULT_PIANO_SPEC_PATH = ROOT / "specs" / "piano" / "standard.json"
DEFAULT_POLY_CAT_SPEC_PATH = ROOT / "specs" / "poly_cat" / "standard.json"
DEFAULT_SQUISHY_SPEC_PATH = ROOT / "specs" / "squishy" / "dome.json"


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
    parser.add_argument(
        "--media-type",
        default=None,
        help="Optional per-job PrintTicket PageMediaType (e.g. ns0001:StationeryHeavyweight).",
    )


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Build A4 paper craft templates.")
    subparsers = ap.add_subparsers(dest="craft", required=True)

    clicker_ap = subparsers.add_parser("clicker", help="Build A4 1-sheet 1-key wall-wing clicker templates.")
    clicker_ap.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/clicker/standard.json).",
    )
    _add_common_output_args(clicker_ap, "dist/clicker/<slug>")

    kc_ap = subparsers.add_parser("kaleidocycle", help="Build A4 1-sheet 6-tetrahedron kaleidocycle templates.")
    kc_ap.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/kaleidocycle/standard.json).",
    )
    kc_ap.add_argument(
        "--preview",
        action="store_true",
        help="Export standalone zero-CDN 3D interactive preview HTML alongside sheets.",
    )
    _add_common_output_args(kc_ap, "dist/kaleidocycle/<slug>")

    piano_ap = subparsers.add_parser("piano", help="Build A4 3-sheet 1-octave mini piano templates.")
    piano_ap.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/piano/standard.json).",
    )
    _add_common_output_args(piano_ap, "dist/piano/<slug>")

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

    sq_ap = subparsers.add_parser(
        "squishy", help="Build A4 1-sheet dome or cylinder/donut 3D paper squishy templates."
    )
    sq_ap.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/squishy/dome.json; use cylinder.json for thick discs/donuts).",
    )
    _add_common_output_args(sq_ap, "dist/squishy/<slug>")
    return ap.parse_args()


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

    prepared: list[tuple[ClickerSpec, ClickerSkin, str, str, SheetBundle]] = []
    seen_slugs: dict[str, str] = {}
    spec_path = Path(args.spec) if args.spec is not None else DEFAULT_CLICKER_SPEC_PATH
    spec = load_clicker_spec(spec_path)
    for target in targets:
        skin = load_clicker_design(target)
        slug = validate_safe_name(getattr(skin, "output_slug", skin.name), "output directory name")
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets = build_clicker_sheets(spec, skin)
        report = validate_clicker_layout(
            spec,
            sheets.keycap,
            sheets.housing,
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
            media_type=args.media_type,
        )
        print(f"OK: {target} -> {slug} ({spec.name}, {len(sheets.pages_svg)} page(s))")
        print(
            f"  Keycap   : {spec.keycap.width_mm:g} x {spec.keycap.width_mm:g} mm "
            f"(upper {spec.keycap.upper_wall_mm:g}, wing {spec.keycap.pleat_segment_mm:g}x2, "
            f"rest protrusion {spec.rest_protrusion_mm:g} mm)"
        )
        print(
            f"  Housing  : {spec.housing.width_mm:g} x {spec.housing.width_mm:g} x {spec.housing.height_mm:g} mm "
            f"(hole {spec.housing.hole_mm:g} mm, bottom hole {spec.wall_wing.bottom_hole_mm:g} mm, "
            f"clearance {spec.clearance_per_side_mm:g} mm/side)"
        )
        print(f"  SVG/HTML : {result.out_dir}")
        if result.pdf_path is not None:
            print(f"  PDF      : {result.pdf_path}")
        if result.png_paths:
            print(f"  PNG      : {', '.join(str(p) for p in result.png_paths)}")
        if result.print_output is not None:
            print(f"  PRINT    : {result.print_output}")
    return 0


def _run_kaleidocycle(args: argparse.Namespace) -> int:
    if args.list:
        for name in list_kaleidocycle_designs():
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

    prepared: list[tuple[KaleidocycleSpec, KaleidocycleSkin, str, str, KaleidocycleSheetBundle]] = []
    seen_slugs: dict[str, str] = {}
    spec_path = Path(args.spec) if args.spec is not None else DEFAULT_KALEIDOCYCLE_SPEC_PATH
    spec = load_kaleidocycle_spec(spec_path)
    spec_report = validate_kaleidocycle_spec(spec)
    if not spec_report.ok:
        for e in spec_report.errors:
            print(f"[ERROR] ({spec.name}) {e}", file=sys.stderr)
        return 1
    for target in targets:
        skin = load_kaleidocycle_design(target)
        slug = validate_safe_name(getattr(skin, "output_slug", skin.name), "output directory name")
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets = build_kaleidocycle_sheets(spec, skin)
        report = validate_kaleidocycle_layout(spec, sheets.net, reserved=sheets.reserved, bleed=sheets.bleed_mm)
        for w in report.warnings:
            print(f"[WARN] ({target}) {w}")
        if not report.ok:
            for e in report.errors:
                print(f"[ERROR] ({target}) {e}", file=sys.stderr)
            return 1
        prepared.append((spec, skin, target, slug, sheets))

    dist_root = (ROOT / "dist" / "kaleidocycle").resolve()
    for spec, skin, target, slug, sheets in prepared:
        out_dir = _resolve_out_dir(dist_root, slug, args.out, "dist/kaleidocycle/")
        result = write_and_export_sheets(
            spec.page,
            f"{skin.title} (A4 1:1)",
            slug,
            f"PaperArt kaleidocycle {slug} ({spec.name})",
            sheets.pages_svg,
            out_dir,
            pdf=args.pdf,
            png=args.png,
            dpi=args.dpi,
            do_print=args.do_print,
            print_dry_run=args.print_dry_run,
            printer=args.printer,
            print_dpi=args.print_dpi,
            media_type=args.media_type,
        )
        preview_path: Path | None = None
        if args.preview:
            preview_path = out_dir / f"{slug}_3d_preview.html"
            preview_path.write_text(
                build_kaleidocycle_preview(spec, sheets.net, skin),
                encoding="utf-8",
            )
        print(f"OK: {target} -> {slug} ({spec.name}, {len(sheets.pages_svg)} page(s))")
        print(
            f"  Ring     : edge {spec.ring.edge_mm:g} mm, col {spec.ring.col_width_mm:.1f} mm "
            f"(ratio {spec.ring.width_ratio:g}, inner hole r={spec.ring.inner_radius_mm:.2f} mm)"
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
            media_type=args.media_type,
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
            media_type=args.media_type,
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


def _run_squishy(args: argparse.Namespace) -> int:
    if args.list:
        for name in list_squishy_designs():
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

    prepared: list[
        tuple[SquishySpec, SquishySkin, str, str, SquishySheetBundle | CylinderSheetBundle | ClamshellSheetBundle]
    ] = []
    seen_slugs: dict[str, str] = {}
    spec_path = Path(args.spec) if args.spec is not None else DEFAULT_SQUISHY_SPEC_PATH
    spec = load_squishy_spec(spec_path)
    if spec.mode == "dome":
        spec_report = validate_squishy_spec(spec)
        if not spec_report.ok:
            for e in spec_report.errors:
                print(f"[ERROR] ({spec.name}) {e}", file=sys.stderr)
            return 1
    for target in targets:
        skin = load_squishy_design(target)
        slug = validate_safe_name(getattr(skin, "output_slug", skin.name), "output directory name")
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets: SquishySheetBundle | CylinderSheetBundle | ClamshellSheetBundle
        if spec.mode == "clamshell":
            hole_override = skin.hole_diameter_override()
            if hole_override is not None and hole_override > 0.0:
                print(
                    f"[ERROR] ({target}) Donut presets (hole_diameter_mm > 0) are not supported in clamshell mode; "
                    "pass --spec specs/squishy/cylinder.json.",
                    file=sys.stderr,
                )
                return 1
            cs_spec_report = validate_clamshell_spec(spec)
            if not cs_spec_report.ok:
                for e in cs_spec_report.errors:
                    print(f"[ERROR] ({target}) {e}", file=sys.stderr)
                return 1
            sheets = build_clamshell_sheets(spec, skin)
            report = validate_clamshell_layout(sheets)
        elif spec.mode == "cylinder":
            cyl_spec_report = validate_cylinder_spec(spec, hole_diameter_override=skin.hole_diameter_override())
            if not cyl_spec_report.ok:
                for e in cyl_spec_report.errors:
                    print(f"[ERROR] ({target}) {e}", file=sys.stderr)
                return 1
            sheets = build_cylinder_sheets(spec, skin)
            report = validate_cylinder_layout(sheets)
        else:
            hole_override = skin.hole_diameter_override()
            if hole_override is not None and hole_override > 0.0:
                print(
                    f"[ERROR] ({target}) Preset requires cylinder mode (hole_diameter_mm > 0); "
                    "pass --spec specs/squishy/cylinder.json.",
                    file=sys.stderr,
                )
                return 1
            if skin.extra_cutout() is not None:
                print(
                    f"[ERROR] ({target}) Preset uses extras cutouts not supported in dome mode; "
                    "pass --spec specs/squishy/cylinder.json or specs/squishy/clamshell.json.",
                    file=sys.stderr,
                )
                return 1
            sheets = build_squishy_sheets(spec, skin)
            report = validate_squishy_layout(sheets)
        for w in report.warnings:
            print(f"[WARN] ({target}) {w}")
        if not report.ok:
            for e in report.errors:
                print(f"[ERROR] ({target}) {e}", file=sys.stderr)
            return 1
        prepared.append((spec, skin, target, slug, sheets))

    dist_root = (ROOT / "dist" / "squishy").resolve()
    for spec, skin, target, slug, sheets in prepared:
        out_dir = _resolve_out_dir(dist_root, slug, args.out, "dist/squishy/")
        result = write_and_export_sheets(
            spec.page,
            f"{skin.title} (A4 1:1)",
            slug,
            f"PaperArt squishy {slug} ({spec.name})",
            sheets.pages_svg,
            out_dir,
            pdf=args.pdf,
            png=args.png,
            dpi=args.dpi,
            do_print=args.do_print,
            print_dry_run=args.print_dry_run,
            printer=args.printer,
            print_dpi=args.print_dpi,
            media_type=args.media_type,
        )
        print(f"OK: {target} -> {slug} ({spec.name}, {len(sheets.pages_svg)} page(s))")
        if isinstance(sheets, ClamshellSheetBundle) and spec.clamshell is not None:
            cs = spec.clamshell
            print(
                f"  Shape    : 1-piece {cs.side_count}-sided clamshell Ø{cs.diameter_mm:g} x {cs.height_mm:g} mm, "
                f"flaps {cs.flap_depth_mm:g} mm (overlap {cs.overlap_mm:g} mm)"
            )
        elif isinstance(sheets, CylinderSheetBundle) and spec.cylinder is not None:
            hole_info = f", hole Ø{sheets.hole_diameter_mm:g} mm" if sheets.hole_diameter_mm > 0.0 else ""
            print(
                f"  Shape    : Ø{spec.cylinder.diameter_mm:g} x {spec.cylinder.height_mm:g} mm"
                f"{hole_info}, outer bands {sum(1 for b in sheets.bands if b.ctx.role == 'outer')}"
            )
        else:
            print(
                f"  Shape    : cap Ø{spec.shape.cap_diameter_mm:g} mm, flat Ø{spec.shape.flat_diameter_mm:g} mm, "
                f"half height {spec.shape.dome_height_mm:g} mm, {spec.shape.petal_count} petals"
            )
        print(f"  SVG/HTML : {result.out_dir}")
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
    if args.craft == "kaleidocycle":
        return _run_kaleidocycle(args)
    if args.craft == "piano":
        return _run_piano(args)
    if args.craft == "poly_cat":
        return _run_poly_cat(args)
    if args.craft == "squishy":
        return _run_squishy(args)
    raise ValueError(f"Unsupported craft: {args.craft}")


if __name__ == "__main__":
    raise SystemExit(main())
