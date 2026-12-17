"""Application-wide constants, paper sizes, photo presets, and unit conversions."""

from __future__ import annotations

MM_PER_INCH = 25.4
MM_PER_CM = 10.0

SUPPORTED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif")
SUPPORTED_IMAGE_FILTER = (
    "Images (*.jpg *.jpeg *.png *.webp *.bmp *.tiff *.tif);;"
    "JPEG (*.jpg *.jpeg);;PNG (*.png);;TIFF (*.tif *.tiff);;WEBP (*.webp);;BMP (*.bmp)"
)

# Paper sizes in millimeters (width_mm, height_mm)
PAPER_SIZES_MM: dict[str, tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "A5": (148.0, 210.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
    "4×6 inch": (101.6, 152.4),
    "5×7 inch": (127.0, 177.8),
    "6×8 inch": (152.4, 203.2),
    "Custom": (210.0, 297.0),
}

# Photo size presets in millimeters (width_mm, height_mm)
PHOTO_SIZE_PRESETS_MM: dict[str, tuple[float, float]] = {
    "Passport Size (35×45 mm)": (35.0, 45.0),
    "1.2×1.5 inch": (30.48, 38.10),
    "Indian Passport (35×35 mm)": (35.0, 35.0),
    "US Passport (2×2 inch)": (50.8, 50.8),
    "Stamp Size (20×25 mm)": (20.0, 25.0),
    "4×6 inch": (101.6, 152.4),
    "5×7 inch": (127.0, 177.8),
    "Custom": (35.0, 45.0),
}

OUTPUT_PPI_MODES: list[tuple[str, int | None]] = [
    ("300 PPI (Standard Print)", 300),
    ("600 PPI (High Quality - Preferred)", 600),
    ("1200 PPI (Ultra Fine)", 1200),
    ("Original Resolution", None),
]

ENHANCEMENT_PRESETS: list[str] = [
    "Original Quality",
    "Natural Balance",
    "Passport Optimized",
    "Photo Restoration",
    "Manual Pro",
]

PRINTER_BRAND_PROFILES: dict[str, dict[str, float | str]] = {
    "Generic Windows Printer": {
        "brightness_comp": 0.0,
        "contrast_comp": 0.0,
        "temp_comp": 0.0,
        "tint_comp": 0.0,
        "gamma_comp": 1.0,
        "note": "Standard sRGB baseline profile.",
    },
    "Epson Inkjet (Photo)": {
        "brightness_comp": 3.0,
        "contrast_comp": 2.0,
        "temp_comp": -2.0,
        "tint_comp": 0.0,
        "gamma_comp": 1.04,
        "note": "Slight shadow lift & cool balance for Epson dye/pigment inks.",
    },
    "Canon PIXMA / imagePROGRAF": {
        "brightness_comp": 2.0,
        "contrast_comp": 1.0,
        "temp_comp": -1.0,
        "tint_comp": -1.0,
        "gamma_comp": 1.02,
        "note": "Balanced skin tone compensation for Canon ChromaLife inks.",
    },
    "HP Smart Tank / Envy / DeskJet": {
        "brightness_comp": 4.0,
        "contrast_comp": 3.0,
        "temp_comp": 1.0,
        "tint_comp": 0.0,
        "gamma_comp": 1.05,
        "note": "Midtone lift & warmth balance for HP thermal inkjet drivers.",
    },
}

PAPER_TYPES: dict[str, dict[str, float | str]] = {
    "Glossy Photo Paper": {
        "brightness_comp": 2.0,
        "contrast_comp": 4.0,
        "saturation_comp": 2.0,
        "note": "Rich blacks and high D-max.",
    },
    "Matte Photo Paper": {
        "brightness_comp": 5.0,
        "contrast_comp": -2.0,
        "saturation_comp": 4.0,
        "note": "Lifted shadows to compensate for matte ink absorption.",
    },
    "Premium Luster / Satin": {
        "brightness_comp": 2.0,
        "contrast_comp": 2.0,
        "saturation_comp": 1.0,
        "note": "Balanced studio finish.",
    },
    "Plain Paper": {
        "brightness_comp": 7.0,
        "contrast_comp": -4.0,
        "saturation_comp": 6.0,
        "note": "Compensates for higher ink spread and lower gamut on plain paper.",
    },
}


def to_mm(value: float, unit: str) -> float:
    """Convert value from 'mm', 'cm', or 'inch' to millimeters."""
    unit_l = unit.lower().strip()
    if unit_l == "mm":
        return float(value)
    if unit_l == "cm":
        return float(value) * MM_PER_CM
    if unit_l in ("inch", "in", "inches"):
        return float(value) * MM_PER_INCH
    raise ValueError(f"Unsupported unit: {unit}")


def from_mm(mm: float, unit: str) -> float:
    """Convert millimeters to 'mm', 'cm', or 'inch'."""
    unit_l = unit.lower().strip()
    if unit_l == "mm":
        return float(mm)
    if unit_l == "cm":
        return float(mm) / MM_PER_CM
    if unit_l in ("inch", "in", "inches"):
        return float(mm) / MM_PER_INCH
    raise ValueError(f"Unsupported unit: {unit}")


def mm_to_pixels(mm: float, ppi: int) -> int:
    """Convert millimeters to integer pixels at the given PPI."""
    return max(1, int(round((mm / MM_PER_INCH) * ppi)))


def pixels_to_mm(px: int, ppi: float) -> float:
    """Convert pixels to millimeters at the given PPI."""
    if ppi <= 0:
        return 0.0
    return (px / ppi) * MM_PER_INCH
