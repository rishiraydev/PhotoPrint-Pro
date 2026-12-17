"""Pytest fixtures for PhotoPrint Pro test suite."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from PySide6.QtWidgets import QApplication

from app.core.database import DatabaseManager


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture()
def temp_db(tmp_path: Path) -> DatabaseManager:
    return DatabaseManager(db_path=tmp_path / "test_photoprint.db")


@pytest.fixture()
def sample_portrait_path(tmp_path: Path) -> Path:
    """Create a synthetic 1200x1600 portrait image with neutral background and skin-tone face."""
    img = Image.new("RGB", (1200, 1600), (235, 240, 245))
    draw = ImageDraw.Draw(img)
    # Shoulders
    draw.ellipse([(280, 1050), (920, 1700)], fill=(45, 70, 110))
    # Face
    draw.ellipse([(420, 420), (780, 880)], fill=(210, 165, 135))
    # Eyes & mouth (for realistic structure)
    draw.ellipse([(500, 580), (540, 610)], fill=(40, 30, 25))
    draw.ellipse([(660, 580), (700, 610)], fill=(40, 30, 25))
    draw.arc([(540, 720), (660, 780)], start=10, end=170, fill=(160, 80, 80), width=6)

    p = tmp_path / "portrait_sample.jpg"
    img.save(p, format="JPEG", quality=95, dpi=(300, 300))
    return p


@pytest.fixture()
def dark_face_image() -> Image.Image:
    """Image with bright background and shadowed face region."""
    arr = np.full((600, 600, 3), 210, dtype=np.uint8)
    # Dark shadowed face box at (200, 150, 200, 240)
    arr[150:390, 200:400] = [65, 50, 42]
    return Image.fromarray(arr, mode="RGB")
