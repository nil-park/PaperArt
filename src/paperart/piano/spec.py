"""Typed specification model and shared key-slot math for the 1-octave mini piano."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..page import PageSpec

WHITE_KEY_NOTES = ("C", "D", "E", "F", "G", "A", "B")
BLACK_KEY_NOTES = ("C#", "D#", "F#", "G#", "A#")
BLACK_BOUNDARY_INDICES = (1, 2, 4, 5, 6)  # boundaries: C|D, D|E, F|G, G|A, A|B
WHITE_SPRING_FRONT_INSET_MM = 2.0
BLACK_SPRING_FRONT_INSET_MM = 1.5

WhiteKeyShape = Literal["L_right", "L_left", "T"]


@dataclass(frozen=True)
class PaperSpec:
    gsm: int
    thickness_mm: float


@dataclass(frozen=True)
class KeyboardSpec:
    white_pitch_mm: float
    white_gap_mm: float
    white_length_mm: float
    white_front_paddle_len_mm: float
    white_wall_height_mm: float
    black_width_mm: float
    black_gap_mm: float
    black_length_mm: float
    black_wall_height_mm: float
    travel_mm: float
    mount_height_mm: float
    hinge_tab_depth_mm: float
    rear_chamfer_mm: float
    key_tab_depth_mm: float
    key_tab_taper_mm: float

    @property
    def white_count(self) -> int:
        return len(WHITE_KEY_NOTES)

    @property
    def black_count(self) -> int:
        return len(BLACK_KEY_NOTES)

    @property
    def keyboard_width_mm(self) -> float:
        return self.white_count * self.white_pitch_mm

    @property
    def white_front_width_mm(self) -> float:
        return self.white_pitch_mm - self.white_gap_mm

    @property
    def white_step_y_mm(self) -> float:
        return self.white_length_mm - self.white_front_paddle_len_mm

    @property
    def black_slot_half_mm(self) -> float:
        return self.black_width_mm / 2.0 + self.black_gap_mm

    @property
    def black_rear_drop_mm(self) -> float:
        return self.black_wall_height_mm - self.white_wall_height_mm


@dataclass(frozen=True)
class KeelRibSpec:
    width_mm: float
    height_mm: float
    start_y_mm: float
    end_y_mm: float
    rear_chamfer_mm: float

    @property
    def length_mm(self) -> float:
        return self.end_y_mm - self.start_y_mm

    @property
    def net_width_mm(self) -> float:
        return self.width_mm + 2.0 * self.height_mm


@dataclass(frozen=True)
class HousingSpec:
    tray_clearance_per_side_mm: float
    box_width_mm: float
    rear_box_depth_mm: float
    header_setback_mm: float
    header_height_mm: float
    front_rail_gap_mm: float
    front_rail_depth_mm: float
    front_rail_height_mm: float
    tray_wall_height_mm: float
    tray_front_wall_height_mm: float
    tray_wall_taper_mm: float
    box_glue_tab_mm: float
    box_tab_taper_mm: float

    @property
    def header_depth_mm(self) -> float:
        return self.rear_box_depth_mm - self.header_setback_mm


@dataclass(frozen=True)
class SpringSpec:
    black_width_mm: float
    black_cells: int
    black_cell_pitch_mm: float
    white_width_mm: float
    white_cells: int
    white_cell_pitch_mm: float

    @property
    def black_length_mm(self) -> float:
        return self.black_cells * self.black_cell_pitch_mm

    @property
    def white_length_mm(self) -> float:
        return self.white_cells * self.white_cell_pitch_mm


@dataclass(frozen=True)
class PrintSpec:
    bleed_mm: float
    ruler_mm: float
    cut_stroke_mm: float
    fold_stroke_mm: float
    guide_stroke_mm: float


@dataclass(frozen=True)
class KeySlot:
    """Horizontal slot of one key in keyboard coordinates (x=0 is left edge of C pitch)."""

    index: int
    note: str
    is_black: bool
    front_x0: float
    front_x1: float
    stem_x0: float
    stem_x1: float
    shape: WhiteKeyShape | None = None

    @property
    def stem_width(self) -> float:
        return self.stem_x1 - self.stem_x0

    @property
    def stem_center(self) -> float:
        return (self.stem_x0 + self.stem_x1) / 2.0

    @property
    def front_width(self) -> float:
        return self.front_x1 - self.front_x0


@dataclass(frozen=True)
class PianoSpec:
    name: str
    description: str
    page: PageSpec
    paper: PaperSpec
    keyboard: KeyboardSpec
    keel_rib: KeelRibSpec
    housing: HousingSpec
    spring: SpringSpec
    print: PrintSpec

    @property
    def tray_inner_width_mm(self) -> float:
        return self.keyboard.keyboard_width_mm + 2.0 * self.housing.tray_clearance_per_side_mm

    @property
    def tray_depth_mm(self) -> float:
        return (
            self.housing.rear_box_depth_mm
            + self.keyboard.white_length_mm
            + self.housing.front_rail_gap_mm
            + self.housing.front_rail_depth_mm
        )

    @property
    def marker_offset_x_mm(self) -> float:
        """Offset mapping keyboard x=0 into rear/header box coordinates."""
        return (self.housing.box_width_mm - self.keyboard.keyboard_width_mm) / 2.0


def compute_key_slots(spec: PianoSpec) -> tuple[tuple[KeySlot, ...], tuple[KeySlot, ...]]:
    """Return (white_slots, black_slots) computed from a single source of truth."""
    k = spec.keyboard
    p = k.white_pitch_mm
    half_gap = k.white_gap_mm / 2.0
    slot_half = k.black_slot_half_mm
    boundaries = set(BLACK_BOUNDARY_INDICES)

    whites: list[KeySlot] = []
    for i, note in enumerate(WHITE_KEY_NOTES):
        fx0 = i * p + half_gap
        fx1 = (i + 1) * p - half_gap
        has_left_black = i in boundaries
        has_right_black = (i + 1) in boundaries
        sx0 = i * p + slot_half if has_left_black else fx0
        sx1 = (i + 1) * p - slot_half if has_right_black else fx1
        if has_left_black and has_right_black:
            shape: WhiteKeyShape = "T"
        elif has_right_black:
            shape = "L_right"
        else:
            shape = "L_left"
        whites.append(
            KeySlot(
                index=i,
                note=note,
                is_black=False,
                front_x0=fx0,
                front_x1=fx1,
                stem_x0=sx0,
                stem_x1=sx1,
                shape=shape,
            )
        )

    blacks: list[KeySlot] = []
    for i, (note, b_idx) in enumerate(zip(BLACK_KEY_NOTES, BLACK_BOUNDARY_INDICES, strict=True)):
        cx = b_idx * p
        bx0 = cx - k.black_width_mm / 2.0
        bx1 = cx + k.black_width_mm / 2.0
        blacks.append(
            KeySlot(
                index=i,
                note=note,
                is_black=True,
                front_x0=bx0,
                front_x1=bx1,
                stem_x0=bx0,
                stem_x1=bx1,
                shape=None,
            )
        )

    return tuple(whites), tuple(blacks)


def load_spec(path: str | Path) -> PianoSpec:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return PianoSpec(
        name=data["name"],
        description=data.get("description", ""),
        page=PageSpec(**data["page"]),
        paper=PaperSpec(**data["paper"]),
        keyboard=KeyboardSpec(**data["keyboard"]),
        keel_rib=KeelRibSpec(**data["keel_rib"]),
        housing=HousingSpec(**data["housing"]),
        spring=SpringSpec(**data["spring"]),
        print=PrintSpec(**data["print"]),
    )
