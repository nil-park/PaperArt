"""Shared output cleanup, SVG/HTML writing, Edge PDF/PNG export, and printing."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .page import PageSpec
from .printer import print_pages
from .render import build_print_html, render_pdf, render_png

_GENERATED_PAGE_RE = re.compile(r"^page\d+(_\d+dpi)?\.(svg|png)$")


@dataclass(frozen=True)
class ExportResult:
    out_dir: Path
    html_path: Path
    pdf_path: Path | None
    png_paths: tuple[Path, ...]
    print_output: str | None


def clean_previous_outputs(out_dir: Path, slug: str) -> None:
    """Remove only previously generated artifacts matching exact patterns."""
    if not out_dir.exists():
        return
    for item in out_dir.iterdir():
        if not item.is_file():
            continue
        if _GENERATED_PAGE_RE.match(item.name) or item.name in (f"{slug}_a4.pdf", f"{slug}_a4.html"):
            item.unlink()


def write_and_export_sheets(
    page: PageSpec,
    title: str,
    slug: str,
    job_name: str,
    pages_svg: Sequence[str],
    out_dir: Path,
    *,
    pdf: bool = False,
    png: bool = False,
    dpi: int = 150,
    do_print: bool = False,
    print_dry_run: bool = False,
    printer: str | None = None,
    print_dpi: int = 300,
    media_type: str | None = None,
) -> ExportResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_previous_outputs(out_dir, slug)

    for idx, svg_text in enumerate(pages_svg, start=1):
        (out_dir / f"page{idx}.svg").write_text(svg_text, encoding="utf-8")

    html_path = out_dir / f"{slug}_a4.html"
    html_path.write_text(build_print_html(page, title, list(pages_svg)), encoding="utf-8")

    pdf_path: Path | None = None
    if pdf:
        pdf_path = out_dir / f"{slug}_a4.pdf"
        render_pdf(html_path, pdf_path)

    png_paths: list[Path] = []
    if png:
        for idx, svg_text in enumerate(pages_svg, start=1):
            p = out_dir / f"page{idx}.png"
            render_png(page, svg_text, p, dpi=dpi)
            png_paths.append(p)

    print_output: str | None = None
    if do_print or print_dry_run:
        print_paths: list[Path] = []
        for idx, svg_text in enumerate(pages_svg, start=1):
            p = out_dir / f"page{idx}_{print_dpi}dpi.png"
            render_png(page, svg_text, p, dpi=print_dpi)
            print_paths.append(p)
        print_output = print_pages(
            page,
            print_paths,
            printer_name=printer,
            dry_run=print_dry_run and not do_print,
            job_name=job_name,
            media_type=media_type,
        )

    return ExportResult(
        out_dir=out_dir,
        html_path=html_path,
        pdf_path=pdf_path,
        png_paths=tuple(png_paths),
        print_output=print_output,
    )
