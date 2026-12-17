"""High-resolution sheet renderer and lossless/max-quality PDF, PNG, TIFF, JPEG exporter."""

from __future__ import annotations

import io
import tempfile
from pathlib import Path
from typing import Callable, Optional

from PIL import Image, ImageDraw
from reportlab.lib.units import mm as rl_mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas

from app.config import MM_PER_INCH, mm_to_pixels
from app.core.color_engine import apply_edit_params
from app.core.face_bg import apply_border_and_corners, apply_geometry_and_crop
from app.core.icc_manager import get_srgb_bytes
from app.core.image_io import load_oriented_rgb_image
from app.core.models import (
    CalibrationProfile,
    PhotoItem,
    PrintLayoutConfig,
    SheetPage,
)
from app.core.smart_auto import apply_selective_face_lighting


def resolve_effective_output_ppi(
    config: PrintLayoutConfig,
    photos: list[PhotoItem],
) -> int:
    """
    Determine the target PPI for sheet rendering.
    - If config.output_ppi is 300/600/1200, use it (with a memory-safe cap for huge A3@1200).
    - If None (Original Resolution Mode), derive from the highest source PPI among placed photos,
      clamped between 150 and 1200 PPI.
    """
    if config.output_ppi is not None:
        ppi = int(config.output_ppi)
    else:
        best_ppi = 300.0
        for p in photos:
            pw_mm = p.custom_width_mm or config.photo_width_mm
            ph_mm = p.custom_height_mm or config.photo_height_mm
            if pw_mm > 0 and ph_mm > 0 and p.orig_width > 0 and p.orig_height > 0:
                px_ppi = p.orig_width / (pw_mm / MM_PER_INCH)
                py_ppi = p.orig_height / (ph_mm / MM_PER_INCH)
                best_ppi = max(best_ppi, min(px_ppi, py_ppi))
        ppi = int(round(max(150.0, min(1200.0, best_ppi))))

    # Memory safety guard: ensure single sheet doesn't exceed ~160 MP (~480 MB RGB)
    pw_px = (config.paper_width_mm / MM_PER_INCH) * ppi
    ph_px = (config.paper_height_mm / MM_PER_INCH) * ppi
    while pw_px * ph_px > 160_000_000 and ppi > 300:
        ppi = max(300, ppi - 150)
        pw_px = (config.paper_width_mm / MM_PER_INCH) * ppi
        ph_px = (config.paper_height_mm / MM_PER_INCH) * ppi

    return ppi


def render_photo_full_quality(
    photo: PhotoItem,
    target_w_mm: float,
    target_h_mm: float,
    ppi: int,
    config: PrintLayoutConfig,
    calibration: Optional[CalibrationProfile] = None,
    apply_calibration: bool = False,
    for_preview_max_dim: Optional[int] = None,
) -> Image.Image:
    """
    Execute the complete non-destructive pipeline on a photo:
    Original (or preview proxy) -> Geometry/Crop/BG -> Selective Face Lighting ->
    Color/Tone/Detail -> Calibration (if enabled) -> Border/Corners & Lanczos resize.
    """
    raw = load_oriented_rgb_image(
        photo.file_path,
        max_dimension=for_preview_max_dim,
        convert_icc_to_srgb=True,
    )

    aspect = target_w_mm / max(0.1, target_h_mm) if photo.geometry.aspect_lock else None
    geom_img = apply_geometry_and_crop(raw, photo.geometry, target_aspect=aspect)

    if photo.edit_params.selective_face_lighting > 0 and photo.detected_faces:
        geom_img = apply_selective_face_lighting(
            geom_img,
            photo.detected_faces,
            photo.edit_params.selective_face_lighting,
            ref_size=(photo.orig_width, photo.orig_height),
        )

    edited = apply_edit_params(
        geom_img,
        photo.edit_params,
        calibration=calibration,
        apply_calibration=apply_calibration,
    )

    target_px_w = mm_to_pixels(target_w_mm, ppi)
    target_px_h = mm_to_pixels(target_h_mm, ppi)

    return apply_border_and_corners(
        edited,
        config.border,
        target_w_mm=target_w_mm,
        target_h_mm=target_h_mm,
        target_px_w=target_px_w,
        target_px_h=target_px_h,
    )


def _draw_cut_lines_and_crop_marks(
    sheet: Image.Image,
    page: SheetPage,
    ppi: int,
    cut_lines: bool,
    crop_marks: bool,
) -> None:
    if not cut_lines and not crop_marks:
        return

    draw = ImageDraw.Draw(sheet)
    line_w = max(1, int(round(ppi / 300.0)))
    mark_len = max(6, mm_to_pixels(3.0, ppi))
    sheet_w, sheet_h = sheet.size

    for pl in page.placements:
        x0 = mm_to_pixels(pl.x_mm, ppi)
        y0 = mm_to_pixels(pl.y_mm, ppi)
        x1 = x0 + mm_to_pixels(pl.width_mm, ppi)
        y1 = y0 + mm_to_pixels(pl.height_mm, ppi)

        if cut_lines:
            # Subtle light-gray dashed-look guide outside photo
            draw.rectangle([(x0, y0), (x1, y1)], outline=(150, 150, 150), width=line_w)

        if crop_marks:
            c = (40, 40, 40)
            # Top-left
            draw.line([(max(0, x0 - mark_len), y0), (x0, y0)], fill=c, width=line_w)
            draw.line([(x0, max(0, y0 - mark_len)), (x0, y0)], fill=c, width=line_w)
            # Top-right
            draw.line([(x1, y0), (min(sheet_w - 1, x1 + mark_len), y0)], fill=c, width=line_w)
            draw.line([(x1, max(0, y0 - mark_len)), (x1, y0)], fill=c, width=line_w)
            # Bottom-left
            draw.line([(max(0, x0 - mark_len), y1), (x0, y1)], fill=c, width=line_w)
            draw.line([(x0, y1), (x0, min(sheet_h - 1, y1 + mark_len))], fill=c, width=line_w)
            # Bottom-right
            draw.line([(x1, y1), (min(sheet_w - 1, x1 + mark_len), y1)], fill=c, width=line_w)
            draw.line([(x1, y1), (x1, min(sheet_h - 1, y1 + mark_len))], fill=c, width=line_w)


def render_sheet_to_image(
    page: SheetPage,
    photos_by_id: dict[str, PhotoItem],
    config: PrintLayoutConfig,
    ppi: int,
    calibration: Optional[CalibrationProfile] = None,
    apply_calibration: bool = False,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> Image.Image:
    """Render a full SheetPage to an RGB PIL Image at exact physical pixel dimensions."""
    sheet_w_px = mm_to_pixels(page.paper_width_mm, ppi)
    sheet_h_px = mm_to_pixels(page.paper_height_mm, ppi)
    sheet = Image.new("RGB", (sheet_w_px, sheet_h_px), (255, 255, 255))

    # Cache rendered photos by (photo_id, w_mm, h_mm, rotated_90) so copies are instant
    cache: dict[tuple[str, float, float, bool], Image.Image] = {}
    total = len(page.placements)

    for idx, pl in enumerate(page.placements):
        if cancel_check and cancel_check():
            raise InterruptedError("Operation cancelled by user.")
        photo = photos_by_id.get(pl.photo_id)
        if not photo:
            continue

        # Target unrotated photo dimensions
        unrot_w_mm = pl.height_mm if pl.rotated_90 else pl.width_mm
        unrot_h_mm = pl.width_mm if pl.rotated_90 else pl.height_mm
        key = (pl.photo_id, round(unrot_w_mm, 2), round(unrot_h_mm, 2), pl.rotated_90)

        if key not in cache:
            rendered = render_photo_full_quality(
                photo=photo,
                target_w_mm=unrot_w_mm,
                target_h_mm=unrot_h_mm,
                ppi=ppi,
                config=config,
                calibration=calibration,
                apply_calibration=apply_calibration,
            )
            if pl.rotated_90:
                rendered = rendered.transpose(Image.Transpose.ROTATE_270)
            cache[key] = rendered

        tile = cache[key]
        x_px = mm_to_pixels(pl.x_mm, ppi)
        y_px = mm_to_pixels(pl.y_mm, ppi)
        sheet.paste(tile, (x_px, y_px))

        if progress_cb:
            progress_cb(idx + 1, total)

    _draw_cut_lines_and_crop_marks(
        sheet, page, ppi, cut_lines=config.cut_lines, crop_marks=config.crop_marks
    )
    return sheet


def export_pages(
    pages: list[SheetPage],
    photos: list[PhotoItem],
    config: PrintLayoutConfig,
    output_path: str | Path,
    export_format: str,
    calibration: Optional[CalibrationProfile] = None,
    apply_calibration: bool = False,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> list[Path]:
    """
    Export sheets to PDF, PNG, TIFF, or maximum-quality JPEG.
    Returns list of created file paths.
    """
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    photos_by_id = {p.id: p for p in photos}
    ppi = resolve_effective_output_ppi(config, photos)
    fmt = export_format.upper().strip()
    srgb_icc = get_srgb_bytes()

    if fmt == "PDF":
        pdf_path = out_path if out_path.suffix.lower() == ".pdf" else out_path.with_suffix(".pdf")
        c = rl_canvas.Canvas(str(pdf_path))
        total_pages = len(pages)
        with tempfile.TemporaryDirectory(prefix="photoprint_pdf_") as tmpdir:
            for p_idx, page in enumerate(pages):
                if cancel_check and cancel_check():
                    raise InterruptedError("Export cancelled.")
                if progress_cb:
                    progress_cb(p_idx, total_pages, f"Rendering PDF page {p_idx + 1}/{total_pages}...")
                sheet_img = render_sheet_to_image(
                    page,
                    photos_by_id,
                    config,
                    ppi,
                    calibration=calibration,
                    apply_calibration=apply_calibration,
                    cancel_check=cancel_check,
                )
                w_pt = page.paper_width_mm * rl_mm
                h_pt = page.paper_height_mm * rl_mm
                c.setPageSize((w_pt, h_pt))
                # Save lossless PNG to temp for ReportLab so zero JPEG artifacts occur
                tmp_png = Path(tmpdir) / f"page_{p_idx}.png"
                sheet_img.save(tmp_png, format="PNG", compress_level=1)
                c.drawImage(ImageReader(str(tmp_png)), 0, 0, width=w_pt, height=h_pt)
                c.showPage()
        c.save()
        if progress_cb:
            progress_cb(total_pages, total_pages, "PDF export complete.")
        return [pdf_path]

    # Raster exports: PNG, TIFF, JPEG (multi-page creates _page1, _page2, etc.)
    created: list[Path] = []
    ext_map = {"PNG": ".png", "TIFF": ".tiff", "TIF": ".tiff", "JPEG": ".jpg", "JPG": ".jpg"}
    ext = ext_map.get(fmt, ".png")
    total_pages = len(pages)

    for p_idx, page in enumerate(pages):
        if cancel_check and cancel_check():
            raise InterruptedError("Export cancelled.")
        if progress_cb:
            progress_cb(p_idx, total_pages, f"Rendering {fmt} page {p_idx + 1}/{total_pages}...")

        sheet_img = render_sheet_to_image(
            page,
            photos_by_id,
            config,
            ppi,
            calibration=calibration,
            apply_calibration=apply_calibration,
            cancel_check=cancel_check,
        )

        if total_pages == 1:
            target = out_path.with_suffix(ext)
        else:
            target = out_path.with_name(f"{out_path.stem}_page{p_idx + 1}{ext}")

        if fmt == "PNG":
            sheet_img.save(target, format="PNG", dpi=(ppi, ppi), icc_profile=srgb_icc, compress_level=3)
        elif fmt in ("TIFF", "TIF"):
            sheet_img.save(target, format="TIFF", compression="tiff_lzw", dpi=(ppi, ppi), icc_profile=srgb_icc)
        else:
            sheet_img.save(target, format="JPEG", quality=98, subsampling=0, dpi=(ppi, ppi), icc_profile=srgb_icc)
        created.append(target)

    if progress_cb:
        progress_cb(total_pages, total_pages, f"{fmt} export complete.")
    return created
