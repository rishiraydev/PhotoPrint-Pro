"""Core data models for non-destructive editing, layout, calibration, and printing."""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EditParams:
    """Non-destructive tonal, color, and detail adjustment parameters."""

    preset_name: str = "Natural Balance"

    # Tone & Exposure
    brightness: float = 0.0        # -100 to +100
    contrast: float = 0.0          # -100 to +100
    exposure: float = 0.0          # -2.0 to +2.0 EV
    highlights: float = 0.0        # -100 to +100
    shadows: float = 0.0           # -100 to +100
    whites: float = 0.0            # -100 to +100
    blacks: float = 0.0            # -100 to +100
    gamma: float = 1.0             # 0.4 to 2.5

    # Color
    saturation: float = 0.0        # -100 to +100
    vibrance: float = 0.0          # -100 to +100
    temperature: float = 0.0       # -100 (cool) to +100 (warm)
    tint: float = 0.0              # -100 (green) to +100 (magenta)
    white_balance_auto: bool = False
    color_balance_r: float = 0.0   # -50 to +50
    color_balance_g: float = 0.0   # -50 to +50
    color_balance_b: float = 0.0   # -50 to +50

    # Detail & Face
    sharpness: float = 0.0         # 0 to 100
    clarity: float = 0.0           # -50 to +50
    noise_reduction: float = 0.0   # 0 to 100
    shadow_reduction: float = 0.0  # 0 to 100 (general shadow lift/smoothing)
    selective_face_lighting: float = 0.0  # 0 to 100 (face-only shadow lift)
    smart_auto_applied: bool = False

    # Optional AI flags (only used if ONNX model is available & user enables)
    ai_denoise: bool = False
    ai_upscale: bool = False

    def clone(self) -> "EditParams":
        return copy.deepcopy(self)


@dataclass
class CropGeometry:
    """Non-destructive crop, rotation, flip, and background settings."""

    # Normalized crop rectangle [0..1] in source-oriented image space
    crop_x: float = 0.0
    crop_y: float = 0.0
    crop_w: float = 1.0
    crop_h: float = 1.0

    zoom: float = 1.0              # 1.0 to 4.0
    pan_x: float = 0.0             # -0.5 to +0.5
    pan_y: float = 0.0             # -0.5 to +0.5
    rotate_90: int = 0             # 0, 90, 180, 270
    straighten_deg: float = 0.0    # -45.0 to +45.0
    flip_h: bool = False
    flip_v: bool = False
    aspect_lock: bool = True

    # Background replacement
    bg_remove_enabled: bool = False
    bg_color_rgb: tuple[int, int, int] = (255, 255, 255)
    bg_edge_feather: int = 2

    def clone(self) -> "CropGeometry":
        return copy.deepcopy(self)


@dataclass
class BorderConfig:
    """Photo border and corner radius configuration."""

    enabled: bool = True
    thickness_mm: float = 0.4
    color_rgb: tuple[int, int, int] = (0, 0, 0)
    corner_radius_mm: float = 0.0


@dataclass
class PhotoItem:
    """Represents a loaded photo with metadata and non-destructive edit state."""

    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    file_path: str = ""
    file_name: str = ""
    orig_width: int = 0
    orig_height: int = 0
    file_format: str = ""
    color_profile_name: str = "sRGB (assumed)"
    has_embedded_icc: bool = False
    icc_bytes: Optional[bytes] = None
    exif_orientation: int = 1
    source_dpi: tuple[float, float] = (300.0, 300.0)

    # Per-photo print overrides
    copies: int = 6
    custom_width_mm: Optional[float] = None
    custom_height_mm: Optional[float] = None

    edit_params: EditParams = field(default_factory=EditParams)
    geometry: CropGeometry = field(default_factory=CropGeometry)

    # Detected faces in oriented image coordinates [(x, y, w, h), ...]
    detected_faces: list[tuple[int, int, int, int]] = field(default_factory=list)


@dataclass
class PrintLayoutConfig:
    """Sheet layout, paper, photo size, margins, and output settings."""

    paper_name: str = "A4"
    paper_width_mm: float = 210.0
    paper_height_mm: float = 297.0
    orientation: str = "Portrait"  # "Portrait" or "Landscape"

    photo_preset_name: str = "1.2×1.5 inch"
    photo_width_mm: float = 30.48
    photo_height_mm: float = 38.10
    unit: str = "inch"             # "mm", "cm", "inch"

    margin_top_mm: float = 5.0
    margin_bottom_mm: float = 5.0
    margin_left_mm: float = 5.0
    margin_right_mm: float = 5.0
    spacing_x_mm: float = 3.0
    spacing_y_mm: float = 3.0

    layout_mode: str = "Manual Copies"  # "Auto Fill Sheet", "Manual Copies", "Mixed Photo Sizes", "Manual Positioning"
    auto_fill_copies: int = 0             # computed by layout engine
    borderless: bool = False
    cut_lines: bool = False
    crop_marks: bool = False

    border: BorderConfig = field(default_factory=BorderConfig)
    output_ppi: Optional[int] = 600       # 300, 600, 1200, or None (Original)


@dataclass
class PlacedPhoto:
    """A single photo placement on a sheet in millimeters."""

    photo_id: str
    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float
    rotated_90: bool = False
    copy_index: int = 0


@dataclass
class SheetPage:
    """A single printable sheet containing placed photos."""

    page_index: int
    paper_width_mm: float
    paper_height_mm: float
    placements: list[PlacedPhoto] = field(default_factory=list)


@dataclass
class CalibrationProfile:
    """Printer & paper calibration settings stored in SQLite."""

    id: Optional[int] = None
    printer_name: str = ""
    brand_profile: str = "Generic Windows Printer"
    paper_type: str = "Glossy Photo Paper"
    color_management: str = "Application-Managed"  # "Application-Managed" or "Printer-Managed"
    icc_profile_path: str = ""
    brightness_comp: float = 0.0
    contrast_comp: float = 0.0
    saturation_comp: float = 0.0
    temp_comp: float = 0.0
    tint_comp: float = 0.0
    gamma_comp: float = 1.0
    scale_x: float = 1.0
    scale_y: float = 1.0
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0
