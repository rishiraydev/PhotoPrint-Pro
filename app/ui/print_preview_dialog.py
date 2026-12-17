"""In-app Print Preview & Direct Print Dialog with live job progress."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config import MM_PER_INCH
from app.core.export_engine import render_sheet_to_image, resolve_effective_output_ppi
from app.core.models import CalibrationProfile, PhotoItem, PrintLayoutConfig, SheetPage
from app.core.print_engine import (
    PrinterCapabilities,
    configure_printer_for_actual_size,
    is_virtual_printer,
)


class _PreviewSheetWidget(QWidget):
    """Zoomable & pannable high-res sheet preview widget inside PrintPreviewDialog."""

    def __init__(self, is_dark: bool, parent=None) -> None:
        super().__init__(parent)
        self.is_dark = is_dark
        self.pixmap: Optional[QPixmap] = None
        self.zoom = 1.0
        self.pan = QPointF(0.0, 0.0)
        self._panning = False
        self._pan_start = QPointF()
        self.setMinimumSize(520, 420)

    def set_pixmap(self, pix: QPixmap) -> None:
        self.pixmap = pix
        self.update()

    def set_zoom(self, z: float, anchor: Optional[QPointF] = None) -> None:
        z = max(1.0, min(4.0, z))
        if z <= 1.001:
            self.zoom = 1.0
            self.pan = QPointF(0.0, 0.0)
        else:
            if anchor is None:
                anchor = QPointF(self.width() * 0.5, self.height() * 0.5)
            center = QPointF(self.width() * 0.5, self.height() * 0.5)
            rel = anchor - center - self.pan
            self.pan = anchor - center - rel * (z / self.zoom)
            self.zoom = z
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.fillRect(self.rect(), QColor("#0B1120") if self.is_dark else QColor("#E5E9F0"))
        if not self.pixmap or self.pixmap.isNull():
            p.setPen(QColor("#64748B"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Rendering high-resolution print preview...")
            return

        aw = max(40.0, self.width() - 32.0)
        ah = max(40.0, self.height() - 24.0)
        base = min(aw / self.pixmap.width(), ah / self.pixmap.height())
        scale = base * self.zoom
        dw = self.pixmap.width() * scale
        dh = self.pixmap.height() * scale
        ox = (self.width() - dw) * 0.5 + self.pan.x()
        oy = (self.height() - dh) * 0.5 + self.pan.y()

        p.fillRect(QRectF(ox + 3, oy + 4, dw, dh), QColor(0, 0, 0, 35))
        p.drawPixmap(QRectF(ox, oy, dw, dh), self.pixmap, QRectF(self.pixmap.rect()))
        p.setPen(QPen(QColor("#CBD5E1") if not self.is_dark else QColor("#334155"), 1))
        p.drawRect(QRectF(ox, oy, dw, dh))

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_zoom(self.zoom * (1.18 if delta > 0 else 1 / 1.18), anchor=event.position())
            event.accept()
            return
        if self.zoom > 1.0 and delta != 0:
            step = delta * 0.45
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.pan += QPointF(step, 0.0)
            else:
                self.pan += QPointF(0.0, step)
            mx = max(100.0, self.width() * 0.65 * (self.zoom - 1.0))
            my = max(100.0, self.height() * 0.65 * (self.zoom - 1.0))
            self.pan.setX(max(-mx, min(mx, self.pan.x())))
            self.pan.setY(max(-my, min(my, self.pan.y())))
            self.update()
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        self.set_zoom(1.0)

    def mousePressEvent(self, event) -> None:
        if self.zoom > 1.0:
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        if self._panning:
            self.pan += event.position() - self._pan_start
            self._pan_start = event.position()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._panning:
            self._panning = False
            self.unsetCursor()


class PrintPreviewDialog(QDialog):
    """Clean in-app Print Preview with Printer selection, Zoom, and Live Print Job Progress."""

    def __init__(
        self,
        pages: list[SheetPage],
        photos: list[PhotoItem],
        config: PrintLayoutConfig,
        printers: list[PrinterCapabilities],
        selected_printer: str,
        calibration: Optional[CalibrationProfile] = None,
        color_mode: str = "Color",
        actual_size: bool = True,
        is_dark: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.pages = pages
        self.photos = photos
        self.config = config
        self.printers = printers
        self.calibration = calibration
        self.color_mode = color_mode
        self.actual_size = actual_size
        self.selected_printer = selected_printer

        self.setWindowTitle("Print Preview — PhotoPrint Pro")
        self.resize(960, 720)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # Top toolbar: Page nav + Zoom
        top = QHBoxLayout()
        self.lbl_info = QLabel(
            f"Paper: {config.paper_name}  •  {len(pages)} sheet(s)  •  Ctrl+Scroll to Zoom, Scroll to Pan"
        )
        self.lbl_info.setObjectName("mutedLabel")

        self.btn_z_out = QPushButton("−")
        self.btn_z_out.setFixedWidth(28)
        self.btn_z_fit = QPushButton("Fit")
        self.btn_z_fit.setFixedWidth(48)
        self.btn_z_in = QPushButton("+")
        self.btn_z_in.setFixedWidth(28)

        self.btn_prev = QPushButton("◀")
        self.btn_prev.setFixedWidth(30)
        self.lbl_page = QLabel(f"Page 1 / {max(1, len(pages))}")
        self.btn_next = QPushButton("▶")
        self.btn_next.setFixedWidth(30)

        top.addWidget(self.lbl_info, 1)
        top.addWidget(self.btn_z_out)
        top.addWidget(self.btn_z_fit)
        top.addWidget(self.btn_z_in)
        top.addSpacing(10)
        top.addWidget(self.btn_prev)
        top.addWidget(self.lbl_page)
        top.addWidget(self.btn_next)
        root.addLayout(top)

        # Preview Canvas
        self.preview_widget = _PreviewSheetWidget(is_dark=is_dark)
        root.addWidget(self.preview_widget, 1)

        # Live Print Progress Strip
        self.progress_box = QWidget()
        pb_lay = QVBoxLayout(self.progress_box)
        pb_lay.setContentsMargins(0, 2, 0, 2)
        pb_lay.setSpacing(4)
        self.lbl_job_status = QLabel("Ready to print")
        self.lbl_job_status.setStyleSheet("font-weight: 600;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        pb_lay.addWidget(self.lbl_job_status)
        pb_lay.addWidget(self.progress_bar)
        self.progress_box.setVisible(False)
        root.addWidget(self.progress_box)

        # Bottom Print Controls
        bot = QHBoxLayout()
        bot.addWidget(QLabel("Printer:"))
        self.combo_printer = QComboBox()
        self.combo_printer.setMinimumWidth(240)
        for pr in printers:
            self.combo_printer.addItem(pr.name)
        if selected_printer:
            idx = self.combo_printer.findText(selected_printer)
            if idx >= 0:
                self.combo_printer.setCurrentIndex(idx)

        bot.addWidget(self.combo_printer)
        bot.addWidget(QLabel("Copies:"))
        self.spin_copies = QSpinBox()
        self.spin_copies.setRange(1, 50)
        self.spin_copies.setValue(1)
        self.spin_copies.setFixedWidth(56)
        bot.addWidget(self.spin_copies)
        bot.addStretch(1)

        self.btn_close = QPushButton("Close")
        self.btn_print = QPushButton("Print")
        self.btn_print.setObjectName("primaryBtn")
        self.btn_print.setMinimumWidth(130)
        self.btn_print.setMinimumHeight(34)

        bot.addWidget(self.btn_close)
        bot.addWidget(self.btn_print)
        root.addLayout(bot)

        self._cur_page = 0
        self._rendered_qimages: list[QImage] = []
        self._rendered_pixmaps: list[QPixmap] = []

        self.btn_prev.clicked.connect(lambda: self._show_page(self._cur_page - 1))
        self.btn_next.clicked.connect(lambda: self._show_page(self._cur_page + 1))
        self.btn_z_out.clicked.connect(lambda: self.preview_widget.set_zoom(self.preview_widget.zoom / 1.25))
        self.btn_z_in.clicked.connect(lambda: self.preview_widget.set_zoom(self.preview_widget.zoom * 1.25))
        self.btn_z_fit.clicked.connect(lambda: self.preview_widget.set_zoom(1.0))
        self.btn_close.clicked.connect(self.reject)
        self.btn_print.clicked.connect(self._start_direct_print)

        # Render preview right after dialog opens
        QTimer.singleShot(20, self._render_all_pages)

    def _render_all_pages(self) -> None:
        ppi = resolve_effective_output_ppi(self.config, self.photos)
        # Use max 300 PPI for fast crisp preview; full PPI is used if <= 600
        preview_ppi = min(ppi, 300)
        apply_cal = bool(self.calibration and self.calibration.color_management == "Application-Managed")
        photos_by_id = {p.id: p for p in self.photos}

        self._rendered_qimages.clear()
        self._rendered_pixmaps.clear()
        for page in self.pages:
            sheet_img = render_sheet_to_image(
                page,
                photos_by_id,
                self.config,
                ppi=preview_ppi,
                calibration=self.calibration,
                apply_calibration=apply_cal,
            )
            rgb = sheet_img.convert("RGB")
            qimg = QImage(
                rgb.tobytes("raw", "RGB"), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888
            ).copy()
            self._rendered_qimages.append(qimg)
            self._rendered_pixmaps.append(QPixmap.fromImage(qimg))

        self._show_page(0)

    def _show_page(self, idx: int) -> None:
        if not self._rendered_pixmaps:
            return
        self._cur_page = max(0, min(len(self._rendered_pixmaps) - 1, idx))
        self.preview_widget.set_pixmap(self._rendered_pixmaps[self._cur_page])
        self.lbl_page.setText(f"Page {self._cur_page + 1} / {len(self._rendered_pixmaps)}")
        self.btn_prev.setEnabled(self._cur_page > 0)
        self.btn_next.setEnabled(self._cur_page < len(self._rendered_pixmaps) - 1)

    def _start_direct_print(self) -> None:
        pr_name = self.combo_printer.currentText()
        if not pr_name or is_virtual_printer(pr_name):
            reply = QMessageBox.question(
                self,
                "Virtual Printer Selected",
                f"'{pr_name or 'None'}' is a virtual PDF/XPS printer.\nDo you still want to send the print job to it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        info = QPrinterInfo.printerInfo(pr_name)
        if info.isNull():
            QMessageBox.warning(self, "Printer Unavailable", f"Printer '{pr_name}' is offline or unavailable.")
            return

        self.selected_printer = pr_name
        self.btn_print.setEnabled(False)
        self.progress_box.setVisible(True)
        self.progress_bar.setValue(10)
        self.lbl_job_status.setText(f"Preparing full-resolution sheet for '{pr_name}'...")
        QApplication.processEvents()

        ppi = resolve_effective_output_ppi(self.config, self.photos)
        apply_cal = bool(self.calibration and self.calibration.color_management == "Application-Managed")
        photos_by_id = {p.id: p for p in self.photos}

        printer = QPrinter(info, QPrinter.PrinterMode.HighResolution)
        configure_printer_for_actual_size(
            printer,
            self.config,
            printer_name=info.printerName(),
            color_mode=self.color_mode,
            quality_dpi=min(ppi, 600),
        )
        printer.setCopyCount(self.spin_copies.value())

        painter = QPainter()
        if not painter.begin(printer):
            self.btn_print.setEnabled(True)
            self.lbl_job_status.setText("Failed to connect to printer.")
            QMessageBox.critical(self, "Print Error", f"Could not start print job on '{pr_name}'.")
            return

        try:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            dpi_x = printer.logicalDpiX() or ppi
            dpi_y = printer.logicalDpiY() or ppi
            total = len(self.pages)

            for idx, page in enumerate(self.pages):
                self.lbl_job_status.setText(f"Printing page {idx + 1} of {total} to '{pr_name}'...")
                self.progress_bar.setValue(int(20 + (idx / max(1, total)) * 70))
                QApplication.processEvents()

                if idx > 0 and not printer.newPage():
                    raise RuntimeError("Printer failed to advance to next page.")

                sheet_img = render_sheet_to_image(
                    page,
                    photos_by_id,
                    self.config,
                    ppi=ppi,
                    calibration=self.calibration,
                    apply_calibration=apply_cal,
                )
                rgb = sheet_img.convert("RGB")
                qimg = QImage(
                    rgb.tobytes("raw", "RGB"), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888
                ).copy()

                if self.actual_size:
                    tw = (page.paper_width_mm / MM_PER_INCH) * dpi_x
                    th = (page.paper_height_mm / MM_PER_INCH) * dpi_y
                    if self.calibration:
                        tw *= self.calibration.scale_x
                        th *= self.calibration.scale_y
                        ox = (self.calibration.offset_x_mm / MM_PER_INCH) * dpi_x
                        oy = (self.calibration.offset_y_mm / MM_PER_INCH) * dpi_y
                    else:
                        ox, oy = 0.0, 0.0
                    rect = QRectF(ox, oy, tw, th)
                else:
                    rect = QRectF(printer.pageRect(QPrinter.Unit.DevicePixel))

                painter.drawImage(rect, qimg)

            self.progress_bar.setValue(100)
            self.lbl_job_status.setText(f"✓ Print job completed and sent to '{pr_name}'!")
            QApplication.processEvents()
        except Exception as exc:
            self.lbl_job_status.setText(f"Print failed: {exc}")
            QMessageBox.critical(self, "Print Error", str(exc))
            self.btn_print.setEnabled(True)
            return
        finally:
            painter.end()

        self.btn_print.setEnabled(True)
        self.btn_print.setText("Print Again")
