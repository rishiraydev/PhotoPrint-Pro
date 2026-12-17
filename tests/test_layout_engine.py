"""Tests for Smart Auto Layout Engine and unit conversions."""

from __future__ import annotations

from app.config import from_mm, to_mm
from app.core.layout_engine import compute_max_copies_per_sheet, generate_layout
from app.core.models import PhotoItem, PrintLayoutConfig


def test_unit_conversions() -> None:
    assert abs(to_mm(2.0, "inch") - 50.8) < 1e-4
    assert abs(to_mm(3.5, "cm") - 35.0) < 1e-4
    assert abs(from_mm(50.8, "inch") - 2.0) < 1e-4


def test_a4_passport_auto_fill_maximizes_fit_without_distortion() -> None:
    cfg = PrintLayoutConfig(
        paper_name="A4",
        paper_width_mm=210.0,
        paper_height_mm=297.0,
        photo_width_mm=35.0,
        photo_height_mm=45.0,
        margin_left_mm=5.0,
        margin_right_mm=5.0,
        margin_top_mm=5.0,
        margin_bottom_mm=5.0,
        spacing_x_mm=3.0,
        spacing_y_mm=3.0,
        layout_mode="Auto Fill Sheet",
    )
    p = PhotoItem(id="p1", orig_width=1200, orig_height=1600)
    pages = generate_layout([p], cfg)
    assert len(pages) == 1
    max_fit = compute_max_copies_per_sheet(cfg)
    assert len(pages[0].placements) == max_fit
    assert max_fit >= 30  # A4 fits 5x6=30 or 6x5=30 passport photos

    # Verify zero stretching/distortion: placed dimensions match photo_width/height
    for pl in pages[0].placements:
        dims = sorted([round(pl.width_mm, 2), round(pl.height_mm, 2)])
        assert dims == [35.0, 45.0]


def test_manual_copies_multi_page_overflow() -> None:
    cfg = PrintLayoutConfig(
        paper_name="4×6 inch",
        paper_width_mm=101.6,
        paper_height_mm=152.4,
        photo_width_mm=35.0,
        photo_height_mm=45.0,
        layout_mode="Manual Copies",
    )
    p1 = PhotoItem(id="p1", copies=10)
    p2 = PhotoItem(id="p2", copies=5)
    pages = generate_layout([p1, p2], cfg)
    total = sum(len(pg.placements) for pg in pages)
    assert total == 15
    assert len(pages) >= 2


def test_mixed_photo_sizes_layout() -> None:
    cfg = PrintLayoutConfig(
        paper_name="A4",
        paper_width_mm=210.0,
        paper_height_mm=297.0,
        layout_mode="Mixed Photo Sizes",
    )
    p1 = PhotoItem(id="p1", copies=2, custom_width_mm=101.6, custom_height_mm=152.4)
    p2 = PhotoItem(id="p2", copies=4, custom_width_mm=35.0, custom_height_mm=45.0)
    pages = generate_layout([p1, p2], cfg)
    total = sum(len(pg.placements) for pg in pages)
    assert total == 6
