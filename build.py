"""CLI entrypoint to list, build, validate, export, and print A4 clicker sheets."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from paperart.designs import list_designs, load_design
from paperart.designs.base import DesignSkin
from paperart.designs.preset import validate_safe_name
from paperart.layout import SheetBundle, build_sheets
from paperart.printer import default_printer_name, print_pages
from paperart.render import build_print_html, render_pdf, render_png
from paperart.spec import ClickerSpec, load_spec
from paperart.validate import validate_layout

DEFAULT_SPEC_PATH = ROOT / "specs" / "clicker_1x4.json"
LARGE_SPEC_PATH = ROOT / "specs" / "clicker_1x4_large.json"

_GENERATED_PAGE_RE = re.compile(r"^page\d+(_\d+dpi)?\.(svg|png)$")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Build A4 paper keycap clicker templates.")
    ap.add_argument(
        "targets",
        nargs="*",
        help="Design ID(s) or file paths (e.g. poc_blank, example_classic, my_bundle/variant_a).",
    )
    ap.add_argument(
        "--list", action="store_true", help="List all available skins, presets, and local bundle variants."
    )
    spec_group = ap.add_mutually_exclusive_group()
    spec_group.add_argument(
        "--spec",
        default=None,
        help="Path to JSON dimension spec (defaults to specs/clicker_1x4.json).",
    )
    spec_group.add_argument(
        "--large",
        action="store_true",
        help="Use the 2-page large spec (26mm keycap, specs/clicker_1x4_large.json).",
    )
    ap.add_argument("--design", default=None, help="Design ID or path (alias for positional target).")
    ap.add_argument("--out", default=None, help="Output directory (single target only; defaults to dist/<slug>).")
    ap.add_argument("--pdf", action="store_true", help="Export A4 landscape PDF via Edge.")
    ap.add_argument("--png", action="store_true", help="Export PNG previews via Edge.")
    ap.add_argument("--dpi", type=int, default=150, help="PNG preview DPI (default: 150).")
    ap.add_argument("--print", dest="do_print", action="store_true", help="Send 1:1 300 DPI sheets to printer.")
    ap.add_argument("--print-dry-run", action="store_true", help="Verify print geometry without sending paper.")
    ap.add_argument("--printer", default=None, help=f"Target Windows printer (default: {default_printer_name()}).")
    ap.add_argument("--print-dpi", type=int, default=300, help="Raster DPI for direct printing (default: 300).")
    return ap.parse_args()


def _clean_previous_outputs(out_dir: Path, slug: str) -> None:
    """Remove only previously generated artifacts matching exact patterns."""
    if not out_dir.exists():
        return
    for item in out_dir.iterdir():
        if not item.is_file():
            continue
        if _GENERATED_PAGE_RE.match(item.name) or item.name in (f"{slug}_a4.pdf", f"{slug}_a4.html"):
            item.unlink()


def _write_and_export(
    spec: ClickerSpec,
    skin: DesignSkin,
    target: str,
    slug: str,
    sheets: SheetBundle,
    args: argparse.Namespace,
) -> None:
    dist_root = (ROOT / "dist").resolve()
    if args.out:
        out_dir = Path(args.out).resolve()
    else:
        out_dir = (dist_root / slug).resolve()
        if dist_root not in out_dir.parents:
            raise ValueError(f"Output directory escapes dist/: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    _clean_previous_outputs(out_dir, slug)

    for idx, svg_text in enumerate(sheets.pages_svg, start=1):
        (out_dir / f"page{idx}.svg").write_text(svg_text, encoding="utf-8")

    html_path = out_dir / f"{slug}_a4.html"
    html_path.write_text(
        build_print_html(spec, f"{skin.title} (A4 1:1)", sheets.pages_svg),
        encoding="utf-8",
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
    print(f"  SVG/HTML : {out_dir}")

    if args.pdf:
        pdf_path = out_dir / f"{slug}_a4.pdf"
        render_pdf(html_path, pdf_path)
        print(f"  PDF      : {pdf_path}")

    if args.png:
        png_paths: list[Path] = []
        for idx, svg_text in enumerate(sheets.pages_svg, start=1):
            p = out_dir / f"page{idx}.png"
            render_png(spec, svg_text, p, dpi=args.dpi)
            png_paths.append(p)
        print(f"  PNG      : {', '.join(str(p) for p in png_paths)}")

    if args.do_print or args.print_dry_run:
        print_paths: list[Path] = []
        for idx, svg_text in enumerate(sheets.pages_svg, start=1):
            p = out_dir / f"page{idx}_{args.print_dpi}dpi.png"
            render_png(spec, svg_text, p, dpi=args.print_dpi)
            print_paths.append(p)
        out = print_pages(
            spec,
            print_paths,
            printer_name=args.printer,
            dry_run=args.print_dry_run and not args.do_print,
            job_name=f"PaperArt {slug} ({spec.name})",
        )
        print(f"  PRINT    : {out}")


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


def main() -> int:
    args = parse_args()
    if args.list:
        for name in list_designs():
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

    # Preflight every target before writing files or sending any print job.
    prepared: list[tuple[ClickerSpec, DesignSkin, str, str, SheetBundle]] = []
    seen_slugs: dict[str, str] = {}
    spec_path = _resolve_spec_path(args)
    spec = load_spec(spec_path)
    for target in targets:
        skin = load_design(target)
        slug = _resolve_output_slug(getattr(skin, "output_slug", skin.name), spec_path)
        if slug in seen_slugs:
            print(
                f"[ERROR] Output slug collision '{slug}' between '{seen_slugs[slug]}' and '{target}'.", file=sys.stderr
            )
            return 1
        seen_slugs[slug] = target
        sheets = build_sheets(spec, skin)
        report = validate_layout(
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

    for spec, skin, target, slug, sheets in prepared:
        _write_and_export(spec, skin, target, slug, sheets, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
