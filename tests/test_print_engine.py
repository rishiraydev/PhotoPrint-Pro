"""Tests for Windows printer detection and calibration test sheet generation."""

from __future__ import annotations

from app.core.models import CalibrationProfile
from app.core.print_engine import (
    generate_test_calibration_sheet,
    list_system_printers,
)


def test_list_system_printers_returns_list(qapp) -> None:
    printers = list_system_printers()
    assert isinstance(printers, list)
    # On Windows, Microsoft Print to PDF / XPS are normally present
    for pr in printers:
        assert pr.name


def test_generate_calibration_test_sheet() -> None:
    prof = CalibrationProfile(printer_name="TestPrinter", paper_type="Matte Photo Paper")
    img = generate_test_calibration_sheet(prof, ppi=150)
    assert img.mode == "RGB"
    assert img.width > 1000 and img.height > 1500
