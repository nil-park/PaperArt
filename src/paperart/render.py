"""HTML wrapper and headless Edge PDF/PNG renderer."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .spec import ClickerSpec


def find_edge() -> Path | None:
    found = shutil.which("msedge")
    if found:
        return Path(found)
    for p in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        cand = Path(p)
        if cand.exists():
            return cand
    return None


def _strip_xml_decl(svg: str) -> str:
    lines = svg.splitlines()
    if lines and lines[0].lstrip().startswith("<?xml"):
        return "\n".join(lines[1:])
    return svg


def build_print_html(spec: ClickerSpec, title: str, page1_svg: str, page2_svg: str) -> str:
    pw, ph = spec.page.width_mm, spec.page.height_mm
    p1 = _strip_xml_decl(page1_svg)
    p2 = _strip_xml_decl(page2_svg)
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8">
  <title>{title}</title>
  <style>
    @page {{
      size: {pw:g}mm {ph:g}mm;
      margin: 0;
    }}
    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }}
    html, body {{
      background: #e5e5e5;
      width: {pw:g}mm;
    }}
    .page {{
      width: {pw:g}mm;
      height: {ph:g}mm;
      background: #ffffff;
      page-break-after: always;
      break-after: page;
      overflow: hidden;
      margin: 0 auto 8mm auto;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.15);
    }}
    .page:last-child {{
      page-break-after: auto;
      break-after: auto;
      margin-bottom: 0;
    }}
    .page svg {{
      display: block;
      width: {pw:g}mm;
      height: {ph:g}mm;
    }}
    @media print {{
      html, body {{
        background: #ffffff;
        width: {pw:g}mm;
      }}
      .page {{
        margin: 0;
        box-shadow: none;
      }}
    }}
  </style>
</head>
<body>
  <section class="page">
{p1}
  </section>
  <section class="page">
{p2}
  </section>
</body>
</html>
"""


def _build_single_page_html(spec: ClickerSpec, svg: str) -> str:
    pw, ph = spec.page.width_mm, spec.page.height_mm
    return (
        '<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8">'
        f'<style>*{{margin:0;padding:0;}}html,body{{width:{pw:g}mm;height:{ph:g}mm;background:#fff;overflow:hidden;}}'
        f'svg{{display:block;width:{pw:g}mm;height:{ph:g}mm;}}</style></head>'
        f"<body>{_strip_xml_decl(svg)}</body></html>"
    )


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    edge = find_edge()
    if edge is None:
        raise RuntimeError("Microsoft Edge not found; cannot export PDF headlessly.")
    cmd = [
        str(edge),
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path.resolve()}",
        html_path.resolve().as_uri(),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def render_png(spec: ClickerSpec, svg_text: str, png_path: Path, dpi: int = 150) -> None:
    """Rasterize one SVG page via headless Edge at exact A4 aspect ratio for visual QA."""
    edge = find_edge()
    if edge is None:
        raise RuntimeError("Microsoft Edge not found; cannot export PNG headlessly.")
    # CSS layout always maps 1in = 96px; scale via device-scale-factor so SVG fills the canvas.
    css_w = round(spec.page.width_mm / 25.4 * 96.0)
    css_h = round(spec.page.height_mm / 25.4 * 96.0)
    scale = dpi / 96.0
    tmp_html = png_path.with_suffix(".preview.html")
    tmp_html.write_text(_build_single_page_html(spec, svg_text), encoding="utf-8")
    try:
        cmd = [
            str(edge),
            "--headless",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--force-device-scale-factor={scale:.4f}",
            f"--window-size={css_w},{css_h}",
            f"--screenshot={png_path.resolve()}",
            tmp_html.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        if tmp_html.exists():
            tmp_html.unlink()
