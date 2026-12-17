"""Safe, non-destructive image loading, EXIF orientation, metadata, and proxy caching."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import MM_PER_INCH, SUPPORTED_IMAGE_EXTENSIONS
from app.core.icc_manager import convert_to_srgb, describe_icc_profile
from app.core.models import PhotoItem

# Allow large studio/DSLR photos safely without triggering false DecompressionBombError
# while still protecting against malicious 500MP+ bombs.
Image.MAX_IMAGE_PIXELS = 200_000_000


class ImageLoadError(Exception):
    """Raised when an image file is invalid, unsupported, or unreadable."""


def inspect_and_load_metadata(file_path: str | Path) -> PhotoItem:
    """
    Inspect an image file without modifying it on disk.
    Extracts EXIF-oriented dimensions, format, DPI, and embedded ICC profile.
    """
    path = Path(file_path)
    if not path.is_file():
        raise ImageLoadError(f"File not found: {path}")
    if path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
        raise ImageLoadError(f"Unsupported image format: {path.suffix}")

    try:
        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            exif = img.getexif()
            orientation = int(exif.get(274, 1)) if exif else 1
            icc_bytes = img.info.get("icc_profile")
            dpi = img.info.get("dpi", (300.0, 300.0))
            if not isinstance(dpi, (tuple, list)) or len(dpi) < 2:
                dpi = (300.0, 300.0)
            dpi_x = float(dpi[0]) if dpi[0] and dpi[0] > 0 else 300.0
            dpi_y = float(dpi[1]) if dpi[1] and dpi[1] > 0 else 300.0

            # Compute oriented dimensions without decoding full pixel buffer if possible
            w, h = img.size
            if orientation in (5, 6, 7, 8):
                w, h = h, w

            return PhotoItem(
                file_path=str(path.resolve()),
                file_name=path.name,
                orig_width=w,
                orig_height=h,
                file_format=(img.format or path.suffix.lstrip(".")).upper(),
                color_profile_name=describe_icc_profile(icc_bytes),
                has_embedded_icc=bool(icc_bytes),
                icc_bytes=icc_bytes,
                exif_orientation=orientation,
                source_dpi=(dpi_x, dpi_y),
            )
    except UnidentifiedImageError as exc:
        raise ImageLoadError(f"Corrupted or unreadable image: {path.name}") from exc
    except Image.DecompressionBombError as exc:
        raise ImageLoadError(f"Image exceeds safe resolution limit (200 MP): {path.name}") from exc
    except Exception as exc:
        raise ImageLoadError(f"Failed to load {path.name}: {exc}") from exc


def load_oriented_rgb_image(
    file_path: str | Path,
    max_dimension: Optional[int] = None,
    convert_icc_to_srgb: bool = True,
) -> Image.Image:
    """
    Load image with EXIF orientation applied and optional ICC->sRGB conversion.
    If max_dimension is provided, returns a fast Lanczos preview proxy;
    if None, returns the full original resolution image for final export/print.
    """
    path = Path(file_path)
    try:
        with Image.open(path) as raw:
            icc_bytes = raw.info.get("icc_profile")
            oriented = ImageOps.exif_transpose(raw)
            if oriented.mode not in ("RGB", "RGBA"):
                oriented = oriented.convert("RGB")
            else:
                oriented = oriented.copy()
    except Exception as exc:
        raise ImageLoadError(f"Failed to decode {path.name}: {exc}") from exc

    if convert_icc_to_srgb and icc_bytes:
        oriented = convert_to_srgb(oriented, icc_bytes)

    if max_dimension is not None and max(oriented.size) > max_dimension:
        oriented.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

    return oriented


def compute_effective_ppi(
    pixel_w: int,
    pixel_h: int,
    print_width_mm: float,
    print_height_mm: float,
) -> tuple[float, float, str]:
    """
    Compute effective print PPI along width & height and return a quality status.
    Returns (ppi_x, ppi_y, status_label).
    """
    if print_width_mm <= 0 or print_height_mm <= 0 or pixel_w <= 0 or pixel_h <= 0:
        return 0.0, 0.0, "Invalid"

    ppi_x = pixel_w / (print_width_mm / MM_PER_INCH)
    ppi_y = pixel_h / (print_height_mm / MM_PER_INCH)
    min_ppi = min(ppi_x, ppi_y)

    if min_ppi >= 300.0:
        status = "Excellent (300+ PPI)"
    elif min_ppi >= 200.0:
        status = "Good (200–299 PPI)"
    elif min_ppi >= 150.0:
        status = "Acceptable (150–199 PPI)"
    else:
        status = "Low Resolution Warning (<150 PPI)"

    return round(ppi_x, 1), round(ppi_y, 1), status
