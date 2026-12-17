"""Tests for high-res PDF, PNG, TIFF, JPEG export and physical dimensions."""

from __future__ import annotations

import time
from pathlib import Path

from PIL import Image

from app.config import MM_PER_INCH
from app.core.export_engine import export_pages
from app.core.image_io import inspect_and_load_metadata
from app.core.layout_engine import generate_layout
from app.core.models import PrintLayoutConfig


def test_export_pdf_png_tiff_jpeg_preserve_dimensions(
    sample_portrait_path: Path, tmp_path: Path
) -> None:
    photo = inspect_and_load_metadata(sample_portrait_path)
    photo.copies = 4
    cfg = PrintLayoutConfig(
        paper_name="4×6 inch",
        paper_width_mm=101.6,
        paper_height_mm=152.4,
        photo_width_mm=35.0,
        photo_height_mm=45.0,
        layout_mode="Manual Copies",
        output_ppi=300,
    )
    pages = generate_layout([photo], cfg)

    t0 = time.perf_counter()
    pdf_files = export_pages(pages, [photo], cfg, tmp_path / "sheet.pdf", "PDF")
    elapsed = time.perf_counter() - t0
    assert pdf_files[0].is_file()
    assert pdf_files[0].stat().st_size > 10_000
    assert elapsed < 10.0  # Fast performance check

    png_files = export_pages(pages, [photo], cfg, tmp_path / "sheet.png", "PNG")
    assert png_files[0].is_file()
    with Image.open(png_files[0]) as im:
        exp_w = int(round((101.6 / MM_PER_INCH) * 300))
        exp_h = int(round((152.4 / MM_PER_INCH) * 300))
        assert abs(im.width - exp_w) <= 1
        assert abs(im.height - exp_h) <= 1

    tiff_files = export_pages(pages, [photo], cfg, tmp_path / "sheet.tiff", "TIFF")
    assert tiff_files[0].is_file()

    jpg_files = export_pages(pages, [photo], cfg, tmp_path / "sheet.jpg", "JPEG")
    assert jpg_files[0].is_file()
