"""CLI entrypoint to build, validate, and export A4 clicker sheets."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from paperart.designs import list_designs, load_design  # noqa: E402
from paperart.layout import build_sheets  # noqa: E402
from paperart.printer import default_printer_name, print_pages  # noqa: E402
from paperart.render import build_print_html, render_pdf, render_png  # noqa: E402
from paperart.spec import load_spec  # noqa: E402
from paperart.validate import validate_layout  # noqa: E402


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Build A4 paper keycap clicker templates.")
    ap.add_argument("--spec", default="specs/clicker_1x4.json", help="Path to JSON dimension spec.")
    ap.add_argument(
        "--design",
        default="poc_blank",
        help=f"Built-in design ({', '.join(list_designs())}) or path to custom .py skin.",
    )
    ap.add_argument("--out", default=None, help="Output directory (defaults to dist/<design_name>).")
    ap.add_argument("--pdf", action="store_true", help="Export 2-page A4 landscape PDF via Edge.")
    ap.add_argument("--png", action="store_true", help="Export PNG previews via Edge.")
    ap.add_argument("--dpi", type=int, default=150, help="PNG preview DPI (default: 150).")
    ap.add_argument("--print", dest="do_print", action="store_true", help="Send 1:1 300 DPI sheets to printer.")
    ap.add_argument("--print-dry-run", action="store_true", help="Verify print geometry without sending paper.")
    ap.add_argument("--printer", default=None, help=f"Target Windows printer (default: {default_printer_name()}).")
    ap.add_argument("--print-dpi", type=int, default=300, help="Raster DPI for direct printing (default: 300).")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    spec = load_spec(args.spec)
    skin = load_design(args.design)
    sheets = build_sheets(spec, skin)

    report = validate_layout(spec, sheets.base_net, sheets.keycaps, sheets.p1_springs, sheets.p2_springs)
    for w in report.warnings:
        print(f"[WARN] {w}")
    if not report.ok:
        for e in report.errors:
            print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    out_dir = Path(args.out) if args.out else ROOT / "dist" / skin.name
    out_dir.mkdir(parents=True, exist_ok=True)

    p1_svg = out_dir / "page1.svg"
    p2_svg = out_dir / "page2.svg"
    html_path = out_dir / f"{skin.name}_a4.html"

    p1_svg.write_text(sheets.page1_svg, encoding="utf-8")
    p2_svg.write_text(sheets.page2_svg, encoding="utf-8")
    html_path.write_text(
        build_print_html(spec, f"{skin.title} (A4 1:1)", sheets.page1_svg, sheets.page2_svg),
        encoding="utf-8",
    )

    print(f"OK: {skin.name} ({spec.name})")
    print(f"  Base net : {spec.base.net_width_mm:g} x {spec.base.net_height_mm:g} mm")
    print(f"  Keycap   : {spec.keycap.width_mm:g} x {spec.keycap.width_mm:g} x {spec.keycap.height_mm:g} mm "
          f"(hole {spec.base.hole_mm:g} mm, clearance {spec.clearance_per_side_mm:g} mm/side)")
    print(f"  Spring   : {spec.spring.width_mm:g} x {spec.spring.length_mm:g} mm ({spec.spring.cells} cells x 8 strips)")
    print(f"  SVG/HTML : {out_dir}")

    if args.pdf:
        pdf_path = out_dir / f"{skin.name}_a4.pdf"
        render_pdf(html_path, pdf_path)
        print(f"  PDF      : {pdf_path}")

    if args.png:
        p1_png = out_dir / "page1.png"
        p2_png = out_dir / "page2.png"
        render_png(spec, sheets.page1_svg, p1_png, dpi=args.dpi)
        render_png(spec, sheets.page2_svg, p2_png, dpi=args.dpi)
        print(f"  PNG      : {p1_png}, {p2_png}")

    if args.do_print or args.print_dry_run:
        p1_print = out_dir / f"page1_{args.print_dpi}dpi.png"
        p2_print = out_dir / f"page2_{args.print_dpi}dpi.png"
        render_png(spec, sheets.page1_svg, p1_print, dpi=args.print_dpi)
        render_png(spec, sheets.page2_svg, p2_print, dpi=args.print_dpi)
        out = print_pages(
            spec,
            [p1_print, p2_print],
            printer_name=args.printer,
            dry_run=args.print_dry_run and not args.do_print,
            job_name=f"PaperArt {skin.name} ({spec.name})",
        )
        print(f"  PRINT    : {out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
