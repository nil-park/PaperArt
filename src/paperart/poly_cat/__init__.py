"""Modular 26-face low-poly cat paper craft (2-piece full-overlap body + 2 closed tetrahedron ears)."""

from .geometry import CatMesh, Face3D, Vec2, Vec3, build_cat_mesh, check_mesh_integrity
from .preview import build_preview_html
from .spec import CatEarSpec, CatTailSpec, PolyCatSpec, load_spec

__all__ = [
    "CatEarSpec",
    "CatMesh",
    "CatTailSpec",
    "Face3D",
    "PolyCatSpec",
    "Vec2",
    "Vec3",
    "build_cat_mesh",
    "build_preview_html",
    "check_mesh_integrity",
    "load_spec",
]
