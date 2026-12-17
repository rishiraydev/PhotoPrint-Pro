"""Tests for image_io: formats, EXIF orientation, non-destructive safety, and effective PPI."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from PIL import Image

from app.core.image_io import (
    ImageLoadError,
    compute_effective_ppi,
    inspect_and_load_metadata,
    load_oriented_rgb_image,
)


@pytest.mark.parametrize("ext,fmt", [
    (".jpg", "JPEG"),
    (".png", "PNG"),
    (".webp", "WEBP"),
    (".bmp", "BMP"),
    (".tiff", "TIFF"),
])
def test_supported_formats_load(tmp_path: Path, ext: str, fmt: str) -> None:
    p = tmp_path / f"sample{ext}"
    Image.new("RGB", (800, 1000), (120, 150, 180)).save(p, format=fmt)
    meta = inspect_and_load_metadata(p)
    assert meta.orig_width == 800
    assert meta.orig_height == 1000


def test_exif_orientation_transposed(tmp_path: Path) -> None:
    # Save 400x200 image with EXIF Orientation=6 (90° CW -> oriented should be 200x400)
    p = tmp_path / "exif_rot.jpg"
    img = Image.new("RGB", (400, 200), (200, 100, 50))
    exif = img.getexif()
    exif[274] = 6
    img.save(p, format="JPEG", exif=exif)

    meta = inspect_and_load_metadata(p)
    assert meta.exif_orientation == 6
    assert (meta.orig_width, meta.orig_height) == (200, 400)

    loaded = load_oriented_rgb_image(p)
    assert loaded.size == (200, 400)


def test_original_file_never_modified(sample_portrait_path: Path) -> None:
    before_hash = hashlib.sha256(sample_portrait_path.read_bytes()).hexdigest()
    inspect_and_load_metadata(sample_portrait_path)
    _ = load_oriented_rgb_image(sample_portrait_path, max_dimension=400)
    after_hash = hashlib.sha256(sample_portrait_path.read_bytes()).hexdigest()
    assert before_hash == after_hash


def test_invalid_image_raises_clean_error(tmp_path: Path) -> None:
    bad = tmp_path / "corrupt.jpg"
    bad.write_bytes(b"not-a-valid-jpeg")
    with pytest.raises(ImageLoadError):
        inspect_and_load_metadata(bad)


def test_effective_ppi_and_low_res_warning() -> None:
    # 35x45 mm at 300 PPI requires ~413x531 px
    px_x, px_y, status = compute_effective_ppi(500, 600, 35.0, 45.0)
    assert px_x >= 300 and px_y >= 300
    assert "Excellent" in status

    lx, ly, lstatus = compute_effective_ppi(100, 120, 35.0, 45.0)
    assert lx < 150 and ly < 150
    assert "Low Resolution Warning" in lstatus
