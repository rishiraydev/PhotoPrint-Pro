"""Tests for face_bg: crop accuracy, geometry transforms, background removal, borders."""

from __future__ import annotations

from PIL import Image

from app.core.face_bg import (
    apply_border_and_corners,
    apply_geometry_and_crop,
    compute_auto_face_crop,
    remove_background_offline,
)
from app.core.models import BorderConfig, CropGeometry


def test_auto_face_crop_preserves_target_aspect() -> None:
    cx, cy, cw, ch = compute_auto_face_crop(1200, 1600, [(420, 420, 360, 460)], target_aspect=35.0 / 45.0)
    crop_w_px = cw * 1200
    crop_h_px = ch * 1600
    actual_aspect = crop_w_px / crop_h_px
    assert abs(actual_aspect - (35.0 / 45.0)) < 0.02


def test_geometry_rotation_and_aspect_lock() -> None:
    img = Image.new("RGB", (1000, 500), (100, 150, 200))
    geom = CropGeometry(rotate_90=90, aspect_lock=True)
    out = apply_geometry_and_crop(img, geom, target_aspect=35.0 / 45.0)
    assert abs((out.width / out.height) - (35.0 / 45.0)) < 0.02


def test_border_and_exact_pixel_dimensions() -> None:
    img = Image.new("RGB", (600, 800), (120, 140, 160))
    brd = BorderConfig(enabled=True, thickness_mm=1.0, color_rgb=(255, 0, 0), corner_radius_mm=2.0)
    out = apply_border_and_corners(img, brd, 35.0, 45.0, 413, 531)
    assert out.size == (413, 531)
    # Top-center pixel should be border red (since corners are rounded white)
    assert out.getpixel((206, 0))[0] > 200


def test_offline_background_removal_runs_cleanly() -> None:
    img = Image.new("RGB", (200, 250), (20, 120, 20))
    out = remove_background_offline(img, bg_color_rgb=(255, 255, 255))
    assert out.size == (200, 250)
    assert out.mode == "RGB"
