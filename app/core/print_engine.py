"""Windows Printer Detection, Driver Capability Inspection, Actual-Size Printing, and Test Sheet."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PIL import Image, ImageDraw
from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrintPreviewDialog, QPrinter, QPrinterInfo

from app.config import MM_PER_INCH
from app.core.export_engine import render_sheet_to_image, resolve_effective_output_ppi
from app.core.models import CalibrationProfile, PhotoItem, PrintLayoutConfig, SheetPage


@dataclass
class PrinterCapabilities:
    """Driver-reported capabilities for a Windows printer."""

    name: str
    is_default: bool
    is_valid: bool
    supported_resolutions: list[int]
    supports_color: bool
    supported_page_sizes: list[str]
    min_margins_mm: tuple[float, float, float, float]  # left, top, right, bottom


VIRTUAL_PRINTER_KEYWORDS = (
    "microsoft print to pdf",
    "microsoft xps",
    "onenote",
    "fax",
    "adobe pdf",
    "foxit",
    "cutepdf",
)


def is_virtual_printer(name: str) -> bool:
    """Return True if the printer name appears to be a virtual PDF/XPS/Fax driver."""
    low = (name or "").strip().lower()
    if not low:
        return True
    return any(k in low for k in VIRTUAL_PRINTER_KEYWORDS)


def list_system_printers() -> list[PrinterCapabilities]:
    """Enumerate all Windows printers via Qt PrintSupport without blocking on network drivers."""
    default_name = QPrinterInfo.defaultPrinterName()
    result: list[PrinterCapabilities] = []

    for info in QPrinterInfo.availablePrinters():
        name = info.printerName()
        resolutions = [int(r) for r in info.supportedResolutions() if r > 0]
        page_sizes = [ps.name() for ps in info.supportedPageSizes()]

        result.append(
            PrinterCapabilities(
                name=name,
                is_default=(name == default_name),
                is_valid=not info.isNull(),
                supported_resolutions=sorted(set(resolutions)),
                supports_color=True,
                supported_page_sizes=page_sizes,
                min_margins_mm=(3.0, 3.0, 3.0, 3.0),
            )
        )
    return result


def _pil_to_qimage(img: Image.Image) -> QImage:
    rgb = img.convert("RGB")
    w, h = rgb.size
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, w, h, w * 3, QImage.Format.Format_RGB888)
    return qimg.copy()


def configure_printer_for_actual_size(
    printer: QPrinter,
    config: PrintLayoutConfig,
    printer_name: Optional[str] = None,
    color_mode: str = "Color",
    quality_dpi: Optional[int] = None,
) -> None:
    """
    Configure QPrinter with exact physical page size, orientation, resolution,
    and full-page/margin settings so physical printed dimensions stay accurate.
    """
    if printer_name:
        printer.setPrinterName(printer_name)

    # Custom or standard page size in mm
    w_mm = min(config.paper_width_mm, config.paper_height_mm)
    h_mm = max(config.paper_width_mm, config.paper_height_mm)
    page_size = QPageSize(QSizeF(w_mm, h_mm), QPageSize.Unit.Millimeter, config.paper_name)
    printer.setPageSize(page_size)

    orientation = (
        QPageLayout.Orientation.Landscape
        if config.orientation == "Landscape"
        else QPageLayout.Orientation.Portrait
    )
    printer.setPageOrientation(orientation)

    if config.borderless:
        printer.setFullPage(True)
        printer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)
    else:
        printer.setFullPage(True)

    if color_mode == "Grayscale":
        printer.setColorMode(QPrinter.ColorMode.GrayScale)
    else:
        printer.setColorMode(QPrinter.ColorMode.Color)

    if quality_dpi and quality_dpi > 0:
        printer.setResolution(int(quality_dpi))


def print_pages_direct(
    pages: list[SheetPage],
    photos: list[PhotoItem],
    config: PrintLayoutConfig,
    printer_name: str,
    calibration: Optional[CalibrationProfile] = None,
    copies: int = 1,
    color_mode: str = "Color",
    actual_size: bool = True,
    show_dialog: bool = False,
    parent_widget=None,
) -> tuple[bool, str]:
    """
    Print rendered sheets to the selected Windows printer.
    - Respects Actual Size (no Fit-to-Page distortion).
    - Supports both One-Click Direct Print (show_dialog=False) and Standard Print Dialog.
    Returns (success, message).
    """
    if not pages:
        return False, "No pages to print."

    info = QPrinterInfo.printerInfo(printer_name) if printer_name else QPrinterInfo.defaultPrinter()
    if info.isNull():
        return False, f"Printer '{printer_name or 'Default'}' is unavailable or offline."

    printer = QPrinter(info, QPrinter.PrinterMode.HighResolution)
    ppi = resolve_effective_output_ppi(config, photos)
    configure_printer_for_actual_size(
        printer,
        config,
        printer_name=info.printerName(),
        color_mode=color_mode,
        quality_dpi=min(ppi, 600),
    )
    printer.setCopyCount(max(1, int(copies)))

    if show_dialog:
        dlg = QPrintDialog(printer, parent_widget)
        dlg.setWindowTitle("Print - PhotoPrint Pro")
        if dlg.exec() != QPrintDialog.DialogCode.Accepted:
            return False, "Print cancelled by user."

    apply_cal = bool(
        calibration and calibration.color_management == "Application-Managed"
    )
    photos_by_id = {p.id: p for p in photos}

    painter = QPainter()
    if not painter.begin(printer):
        return False, f"Failed to start print job on '{printer.printerName()}'. Check printer connection."

    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        dpi_x = printer.logicalDpiX() or ppi
        dpi_y = printer.logicalDpiY() or ppi

        for idx, page in enumerate(pages):
            if idx > 0:
                if not printer.newPage():
                    return False, "Printer failed to advance to next page."

            sheet_img = render_sheet_to_image(
                page,
                photos_by_id,
                config,
                ppi=ppi,
                calibration=calibration,
                apply_calibration=apply_cal,
            )
            qimg = _pil_to_qimage(sheet_img)

            if actual_size:
                # Exact physical size in printer device pixels
                target_w_px = (page.paper_width_mm / MM_PER_INCH) * dpi_x
                target_h_px = (page.paper_height_mm / MM_PER_INCH) * dpi_y
                if calibration:
                    target_w_px *= calibration.scale_x
                    target_h_px *= calibration.scale_y
                    off_x_px = (calibration.offset_x_mm / MM_PER_INCH) * dpi_x
                    off_y_px = (calibration.offset_y_mm / MM_PER_INCH) * dpi_y
                else:
                    off_x_px, off_y_px = 0.0, 0.0
                target_rect = QRectF(off_x_px, off_y_px, target_w_px, target_h_px)
            else:
                # Fit to printable page rect
                target_rect = QRectF(printer.pageRect(QPrinter.Unit.DevicePixel))

            painter.drawImage(target_rect, qimg)
    except Exception as exc:
        return False, f"Printing error: {exc}"
    finally:
        painter.end()

    return True, f"Sent {len(pages)} page(s) to '{printer.printerName()}'."


def print_pages_with_preview(
    pages: list[SheetPage],
    photos: list[PhotoItem],
    config: PrintLayoutConfig,
    printer_name: str,
    calibration: Optional[CalibrationProfile] = None,
    color_mode: str = "Color",
    actual_size: bool = True,
    parent_widget=None,
) -> tuple[bool, str]:
    """
    Open Qt's Print Preview Dialog showing the rendered sheets and allowing the user
    to inspect pages, adjust page setup, and select the target printer before printing.
    """
    if not pages:
        return False, "No pages to print."

    info = QPrinterInfo.printerInfo(printer_name) if printer_name else QPrinterInfo.defaultPrinter()
    printer = (
        QPrinter(info, QPrinter.PrinterMode.HighResolution)
        if not info.isNull()
        else QPrinter(QPrinter.PrinterMode.HighResolution)
    )

    ppi = resolve_effective_output_ppi(config, photos)
    configure_printer_for_actual_size(
        printer,
        config,
        printer_name=info.printerName() if not info.isNull() else None,
        color_mode=color_mode,
        quality_dpi=min(ppi, 600),
    )

    apply_cal = bool(calibration and calibration.color_management == "Application-Managed")
    photos_by_id = {p.id: p for p in photos}
    rendered_qimages: list[QImage] = []
    for page in pages:
        sheet_img = render_sheet_to_image(
            page,
            photos_by_id,
            config,
            ppi=ppi,
            calibration=calibration,
            apply_calibration=apply_cal,
        )
        rendered_qimages.append(_pil_to_qimage(sheet_img))

    def _paint_preview(target_printer: QPrinter) -> None:
        painter = QPainter()
        if not painter.begin(target_printer):
            return
        try:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            dpi_x = target_printer.logicalDpiX() or ppi
            dpi_y = target_printer.logicalDpiY() or ppi

            for idx, (page, qimg) in enumerate(zip(pages, rendered_qimages)):
                if idx > 0 and not target_printer.newPage():
                    break
                if actual_size:
                    target_w_px = (page.paper_width_mm / MM_PER_INCH) * dpi_x
                    target_h_px = (page.paper_height_mm / MM_PER_INCH) * dpi_y
                    if calibration:
                        target_w_px *= calibration.scale_x
                        target_h_px *= calibration.scale_y
                        off_x_px = (calibration.offset_x_mm / MM_PER_INCH) * dpi_x
                        off_y_px = (calibration.offset_y_mm / MM_PER_INCH) * dpi_y
                    else:
                        off_x_px, off_y_px = 0.0, 0.0
                    rect = QRectF(off_x_px, off_y_px, target_w_px, target_h_px)
                else:
                    rect = QRectF(target_printer.pageRect(QPrinter.Unit.DevicePixel))
                painter.drawImage(rect, qimg)
        finally:
            painter.end()

    dlg = QPrintPreviewDialog(printer, parent_widget)
    dlg.setWindowTitle("Print Preview & Printer Selection — PhotoPrint Pro")
    dlg.resize(980, 720)
    dlg.paintRequested.connect(_paint_preview)
    result = dlg.exec()

    if result == QPrintPreviewDialog.DialogCode.Accepted:
        return True, f"Print job sent to '{printer.printerName()}'."
    return False, "Print preview closed."


def generate_test_calibration_sheet(
    calibration: CalibrationProfile,
    ppi: int = 300,
) -> Image.Image:
    """
    Generate an A4 Calibration Test Print Sheet with:
    - 50x50 mm physical ruler verification box
    - Neutral grayscale ramp (0..255)
    - Natural skin-tone reference patches
    - RGB/CMY color bars
    - Calibration metadata text
    """
    w_px = int(round((210.0 / MM_PER_INCH) * ppi))
    h_px = int(round((297.0 / MM_PER_INCH) * ppi))
    img = Image.new("RGB", (w_px, h_px), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    m = int(round((15.0 / MM_PER_INCH) * ppi))
    draw.text((m, m), f"PhotoPrint Pro - Printer Calibration Test Sheet", fill=(20, 20, 20))
    draw.text(
        (m, m + 40),
        f"Printer: {calibration.printer_name or 'Default'} | Paper: {calibration.paper_type} | Mode: {calibration.color_management}",
        fill=(60, 60, 60),
    )

    # 1. Grayscale Ramp
    y_ramp = m + 120
    ramp_h = 100
    steps = 16
    box_w = (w_px - 2 * m) // steps
    for i in range(steps):
        v = int(round((i / (steps - 1)) * 255))
        x0 = m + i * box_w
        draw.rectangle([(x0, y_ramp), (x0 + box_w - 4, y_ramp + ramp_h)], fill=(v, v, v), outline=(120, 120, 120))

    # 2. Skin-tone & Color Reference Patches
    y_skin = y_ramp + ramp_h + 60
    patches = [
        ("Fair", (242, 210, 188)),
        ("Medium", (214, 168, 134)),
        ("Warm", (184, 130, 96)),
        ("Deep", (126, 82, 58)),
        ("Red", (215, 45, 45)),
        ("Green", (45, 180, 75)),
        ("Blue", (45, 95, 215)),
        ("Cyan", (0, 180, 220)),
        ("Magenta", (205, 50, 165)),
        ("Yellow", (235, 205, 35)),
    ]
    pw = (w_px - 2 * m) // len(patches)
    for idx, (_, col) in enumerate(patches):
        x0 = m + idx * pw
        draw.rectangle([(x0, y_skin), (x0 + pw - 6, y_skin + 120)], fill=col, outline=(80, 80, 80))

    # 3. Exact 50mm x 50mm Physical Size Verification Box
    y_box = y_skin + 180
    box_50_px = int(round((50.0 / MM_PER_INCH) * ppi))
    draw.rectangle([(m, y_box), (m + box_50_px, y_box + box_50_px)], outline=(0, 0, 0), width=3)
    draw.text((m + 20, y_box + 20), "50 mm x 50 mm\nVerify with ruler", fill=(0, 0, 0))

    return img
