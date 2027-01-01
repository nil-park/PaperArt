"""Direct 1:1 Windows printing helper (defaults to Samsung SL-C510W)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .page import PageSpec

DEFAULT_PRINTER = "Samsung SL-C510W"
SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "print_images.ps1"


def default_printer_name() -> str:
    return os.environ.get("PAPERART_PRINTER", DEFAULT_PRINTER)


def print_pages(
    page: PageSpec,
    image_paths: list[Path],
    printer_name: str | None = None,
    dry_run: bool = False,
    job_name: str = "PaperArt",
    media_type: str | None = None,
) -> str:
    target = printer_name or default_printer_name()
    landscape = page.width_mm > page.height_mm
    # PowerShell -File binds only the first item to string[] when passed separately, so use -Command with @(...).
    quoted_imgs = ", ".join("'" + str(p.resolve()).replace("'", "''") + "'" for p in image_paths)
    ps_script = str(SCRIPT_PATH.resolve()).replace("'", "''")
    ps_printer = target.replace("'", "''")
    ps_job = job_name.replace("'", "''")
    flags = ""
    if landscape:
        flags += " -Landscape"
    if dry_run:
        flags += " -DryRun"
    if media_type:
        ps_media = media_type.replace("'", "''")
        flags += f" -MediaType '{ps_media}'"
    ps_cmd = (
        f"& '{ps_script}' -PrinterName '{ps_printer}' "
        f"-WidthMm {page.width_mm:g} -HeightMm {page.height_mm:g} "
        f"-JobName '{ps_job}'{flags} -Images @({quoted_imgs})"
    )
    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()
