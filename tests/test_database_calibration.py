"""Tests for SQLite settings, custom presets, printer calibration, and offline guarantee."""

from __future__ import annotations

from pathlib import Path

from app.core.database import DatabaseManager
from app.core.models import CalibrationProfile


def test_settings_and_custom_presets(temp_db: DatabaseManager) -> None:
    temp_db.set_setting("theme", "dark")
    assert temp_db.get_setting("theme") == "dark"

    temp_db.save_custom_preset("PAN Card", 25.0, 35.0)
    presets = temp_db.list_custom_presets()
    assert ("PAN Card", 25.0, 35.0) in presets


def test_calibration_persistence_per_printer_and_paper(temp_db: DatabaseManager) -> None:
    prof = CalibrationProfile(
        printer_name="HP Smart Tank 580",
        brand_profile="HP Smart Tank / Envy / DeskJet",
        paper_type="Glossy Photo Paper",
        color_management="Application-Managed",
        brightness_comp=4.0,
        contrast_comp=2.0,
        gamma_comp=1.05,
        scale_x=1.002,
        scale_y=0.998,
    )
    temp_db.save_calibration(prof)

    loaded = temp_db.get_calibration("HP Smart Tank 580", "Glossy Photo Paper")
    assert loaded is not None
    assert loaded.brightness_comp == 4.0
    assert loaded.gamma_comp == 1.05
    assert loaded.scale_x == 1.002


def test_no_network_libraries_imported_in_app_core() -> None:
    """Verify core modules remain 100% offline with zero cloud/HTTP client imports."""
    core_dir = Path(__file__).resolve().parents[1] / "app" / "core"
    for py_file in core_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for forbidden in ("import requests", "import httpx", "import urllib", "import aiohttp"):
            assert forbidden not in text, f"Unexpected network import in {py_file.name}"
