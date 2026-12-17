"""Center Live Print Preview: large crisp sheet preview with cursor-centered Ctrl+Wheel zoom."""

from __future__ import annotations

from typing import Optional

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.core.models import PrintLayoutConfig, SheetPage


def pil_to_qpixmap(img: Image.Image) -> QPixmap:
    rgb = img.convert("RGB")
    w, h = rgb.size
    data = rgb.tobytes("raw", "RGB")
    qimg = QImage(data, w, h, w * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimg.copy())


class SheetCanvas(QWidget):
    """Live print preview canvas with cursor-centered Ctrl+Wheel zoom and pan (no scrollbars)."""

    files_dropped = Signal(list)
    photo_clicked = Signal(str)
    manual_position_updated = Signal(str, float, float)
    zoom_changed = Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumSize(360, 400)

        self.page: Optional[SheetPage] = None
        self.config: Optional[PrintLayoutConfig] = None
        self.photo_pixmaps: dict[str, QPixmap] = {}
        self.original_pixmaps: dict[str, QPixmap] = {}
        self.before_after_split: bool = False
        self.selected_photo_id: str = ""
        self.is_dark_mode: bool = False

        self.zoom_factor: float = 1.0
        self.pan_offset = QPointF(0.0, 0.0)

        self._paper_rect = QRectF()
        self._dragging_key: Optional[str] = None
        self._drag_offset_mm = QPointF(0, 0)
        self._panning = False
        self._pan_start = QPointF(0.0, 0.0)

    def set_data(
        self,
        page: Optional[SheetPage],
        config: PrintLayoutConfig,
        enhanced_pixmaps: dict[str, QPixmap],
        original_pixmaps: dict[str, QPixmap],
        selected_photo_id: str,
    ) -> None:
        self.page = page
        self.config = config
        self.photo_pixmaps = enhanced_pixmaps
        self.original_pixmaps = original_pixmaps
        self.selected_photo_id = selected_photo_id
        self.update()

    def set_zoom(self, new_zoom: float, anchor: Optional[QPointF] = None) -> None:
        new_zoom = max(1.0, min(4.0, new_zoom))
        if abs(new_zoom - self.zoom_factor) < 1e-3:
            return
        if new_zoom <= 1.001:
            self.zoom_factor = 1.0
            self.pan_offset = QPointF(0.0, 0.0)
        else:
            if anchor is None:
                anchor = QPointF(self.width() * 0.5, self.height() * 0.5)
            center = QPointF(self.width() * 0.5, self.height() * 0.5)
            rel = anchor - center - self.pan_offset
            ratio = new_zoom / self.zoom_factor
            self.pan_offset = anchor - center - rel * ratio
            self.zoom_factor = new_zoom
        self.zoom_changed.emit(self.zoom_factor)
        self.update()

    def reset_zoom(self) -> None:
        self.zoom_factor = 1.0
        self.pan_offset = QPointF(0.0, 0.0)
        self.zoom_changed.emit(self.zoom_factor)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        is_light = not self.is_dark_mode
        ws_bg = QColor("#E5E9F0") if is_light else QColor("#0B1120")
        painter.fillRect(self.rect(), ws_bg)

        if not self.page or not self.config:
            return

        pw_mm = max(1.0, self.page.paper_width_mm)
        ph_mm = max(1.0, self.page.paper_height_mm)

        avail_w = max(50.0, self.width() - 36.0)
        avail_h = max(50.0, self.height() - 28.0)
        base_scale = min(avail_w / pw_mm, avail_h / ph_mm)
        scale = base_scale * self.zoom_factor

        draw_w = pw_mm * scale
        draw_h = ph_mm * scale
        ox = (self.width() - draw_w) * 0.5 + self.pan_offset.x()
        oy = (self.height() - draw_h) * 0.5 + self.pan_offset.y()
        self._paper_rect = QRectF(ox, oy, draw_w, draw_h)

        # Subtle sheet shadow & pure white paper
        painter.fillRect(QRectF(ox + 3, oy + 4, draw_w, draw_h), QColor(15, 23, 42, 28))
        painter.fillRect(self._paper_rect, QColor("#FFFFFF"))
        painter.setPen(QPen(QColor("#CBD5E1") if is_light else QColor("#334155"), 1))
        painter.drawRect(self._paper_rect)

        if not self.page.placements:
            painter.setPen(QColor("#64748B"))
            painter.drawText(
                self._paper_rect,
                Qt.AlignmentFlag.AlignCenter,
                "Drag & Drop Photos Here\nor click '+ Add Photos' on the left",
            )
            return

        for pl in self.page.placements:
            rx = ox + pl.x_mm * scale
            ry = oy + pl.y_mm * scale
            rw = pl.width_mm * scale
            rh = pl.height_mm * scale
            target = QRectF(rx, ry, rw, rh)

            pix = self.photo_pixmaps.get(pl.photo_id)
            if pix and not pix.isNull():
                pix_draw = (
                    pix.transformed(QTransform().rotate(90), Qt.TransformationMode.SmoothTransformation)
                    if pl.rotated_90
                    else pix
                )

                if self.before_after_split and pl.photo_id in self.original_pixmaps:
                    orig_p = self.original_pixmaps[pl.photo_id]
                    if pl.rotated_90:
                        orig_p = orig_p.transformed(QTransform().rotate(90), Qt.TransformationMode.SmoothTransformation)
                    half_w = rw * 0.5
                    painter.save()
                    painter.setClipRect(QRectF(rx, ry, half_w, rh))
                    painter.drawPixmap(target, orig_p, QRectF(orig_p.rect()))
                    painter.restore()

                    painter.save()
                    painter.setClipRect(QRectF(rx + half_w, ry, rw - half_w, rh))
                    painter.drawPixmap(target, pix_draw, QRectF(pix_draw.rect()))
                    painter.restore()

                    painter.setPen(QPen(QColor("#F59E0B"), 1.5))
                    painter.drawLine(QPointF(rx + half_w, ry), QPointF(rx + half_w, ry + rh))
                else:
                    painter.drawPixmap(target, pix_draw, QRectF(pix_draw.rect()))

            # Optional thin neutral cutting guides (default OFF)
            if self.config.cut_lines:
                painter.setPen(QPen(QColor("#CBD5E1"), 0.7, Qt.PenStyle.DashLine))
                painter.drawRect(target)

            # Optional crop marks (if enabled in Advanced Settings)
            if self.config.crop_marks:
                ml = max(4.0, 3.0 * scale)
                painter.setPen(QPen(QColor("#64748B"), 0.8))
                painter.drawLine(QPointF(rx - ml, ry), QPointF(rx, ry))
                painter.drawLine(QPointF(rx, ry - ml), QPointF(rx, ry))
                painter.drawLine(QPointF(rx + rw, ry), QPointF(rx + rw + ml, ry))
                painter.drawLine(QPointF(rx + rw, ry - ml), QPointF(rx + rw, ry))
                painter.drawLine(QPointF(rx - ml, ry + rh), QPointF(rx, ry + rh))
                painter.drawLine(QPointF(rx, ry + rh), QPointF(rx, ry + rh + ml))
                painter.drawLine(QPointF(rx + rw, ry + rh), QPointF(rx + rw + ml, ry + rh))
                painter.drawLine(QPointF(rx + rw, ry + rh), QPointF(rx + rw, ry + rh + ml))

            # Subtle selection outline ONLY in preview (never in actual print or PDF)
            if pl.photo_id == self.selected_photo_id and len(self.photo_pixmaps) > 1:
                painter.setPen(QPen(QColor("#2563EB"), 1.2))
                painter.drawRect(target)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if delta > 0:
                self.set_zoom(self.zoom_factor * 1.18, anchor=event.position())
            elif delta < 0:
                self.set_zoom(self.zoom_factor / 1.18, anchor=event.position())
            event.accept()
            return

        # Without Ctrl: pan sheet up/down (or left/right with Shift) when zoomed in
        if self.zoom_factor > 1.0 and delta != 0:
            step = delta * 0.45
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.pan_offset += QPointF(step, 0.0)
            else:
                self.pan_offset += QPointF(0.0, step)
            # Clamp pan so sheet stays accessible
            max_x = max(100.0, self.width() * 0.65 * (self.zoom_factor - 1.0))
            max_y = max(100.0, self.height() * 0.65 * (self.zoom_factor - 1.0))
            self.pan_offset.setX(max(-max_x, min(max_x, self.pan_offset.x())))
            self.pan_offset.setY(max(-max_y, min(max_y, self.pan_offset.y())))
            self.update()
            event.accept()
            return

        super().wheelEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if self.zoom_factor > 1.0:
            self.reset_zoom()

    def mousePressEvent(self, event) -> None:
        if not self.page or not self.config or self._paper_rect.width() <= 0:
            return
        scale = self._paper_rect.width() / max(1.0, self.page.paper_width_mm)
        mx_mm = (event.position().x() - self._paper_rect.x()) / scale
        my_mm = (event.position().y() - self._paper_rect.y()) / scale

        clicked_photo = False
        for pl in reversed(self.page.placements):
            if pl.x_mm <= mx_mm <= pl.x_mm + pl.width_mm and pl.y_mm <= my_mm <= pl.y_mm + pl.height_mm:
                self.photo_clicked.emit(pl.photo_id)
                clicked_photo = True
                if self.config.layout_mode == "Manual Positioning":
                    self._dragging_key = f"{pl.photo_id}:{pl.copy_index}"
                    self._drag_offset_mm = QPointF(mx_mm - pl.x_mm, my_mm - pl.y_mm)
                    return
                break

        if self.zoom_factor > 1.0 and (not clicked_photo or self.config.layout_mode != "Manual Positioning"):
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.pan_offset += delta
            self.update()
            return
        if not self._dragging_key or not self.page or self._paper_rect.width() <= 0:
            return
        scale = self._paper_rect.width() / max(1.0, self.page.paper_width_mm)
        mx_mm = (event.position().x() - self._paper_rect.x()) / scale - self._drag_offset_mm.x()
        my_mm = (event.position().y() - self._paper_rect.y()) / scale - self._drag_offset_mm.y()
        mx_mm = max(0.0, min(self.page.paper_width_mm - 5.0, mx_mm))
        my_mm = max(0.0, min(self.page.paper_height_mm - 5.0, my_mm))
        self.manual_position_updated.emit(self._dragging_key, mx_mm, my_mm)

    def mouseReleaseEvent(self, event) -> None:
        self._dragging_key = None
        if self._panning:
            self._panning = False
            self.unsetCursor()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)


class CenterPreviewPanel(QWidget):
    """Center preview workspace with Ctrl+Wheel zoom, zoom buttons, and page navigation."""

    page_changed = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 0, 4, 0)
        root.setSpacing(6)

        self.canvas = SheetCanvas()
        root.addWidget(self.canvas, 1)

        nav = QHBoxLayout()
        nav.setContentsMargins(4, 0, 4, 0)
        nav.setSpacing(6)
        self.lbl_sheet_info = QLabel("A4 Sheet Preview  •  Ctrl + Scroll on sheet to zoom")
        self.lbl_sheet_info.setObjectName("mutedLabel")

        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_out.setFixedWidth(28)
        self.btn_zoom_out.setToolTip("Zoom Out")
        self.btn_zoom_fit = QPushButton("Fit")
        self.btn_zoom_fit.setFixedWidth(52)
        self.btn_zoom_fit.setToolTip("Reset Zoom (or double-click sheet)")
        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setFixedWidth(28)
        self.btn_zoom_in.setToolTip("Zoom In (or Ctrl + Scroll Wheel over sheet)")

        self.btn_prev_page = QPushButton("◀")
        self.btn_prev_page.setFixedWidth(30)
        self.lbl_page = QLabel("Sheet 1 / 1")
        self.btn_next_page = QPushButton("▶")
        self.btn_next_page.setFixedWidth(30)

        nav.addWidget(self.lbl_sheet_info)
        nav.addStretch(1)
        nav.addWidget(self.btn_zoom_out)
        nav.addWidget(self.btn_zoom_fit)
        nav.addWidget(self.btn_zoom_in)
        nav.addSpacing(8)
        nav.addWidget(self.btn_prev_page)
        nav.addWidget(self.lbl_page)
        nav.addWidget(self.btn_next_page)
        root.addLayout(nav)

        self._cur_page = 0
        self._total_pages = 1

        self.btn_prev_page.clicked.connect(lambda: self._step_page(-1))
        self.btn_next_page.clicked.connect(lambda: self._step_page(1))
        self.btn_zoom_out.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom_factor / 1.25))
        self.btn_zoom_in.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom_factor * 1.25))
        self.btn_zoom_fit.clicked.connect(self.canvas.reset_zoom)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)

    def _on_zoom_changed(self, zf: float) -> None:
        self.btn_zoom_fit.setText("Fit" if zf <= 1.001 else f"{int(round(zf * 100))}%")

    def _step_page(self, delta: int) -> None:
        nxt = max(0, min(self._total_pages - 1, self._cur_page + delta))
        if nxt != self._cur_page:
            self._cur_page = nxt
            self.page_changed.emit(nxt)

    def update_page_counter(self, cur: int, total: int, info_text: str = "") -> None:
        self._cur_page = cur
        self._total_pages = max(1, total)
        self.lbl_page.setText(f"Sheet {cur + 1} / {self._total_pages}")
        self.btn_prev_page.setEnabled(cur > 0)
        self.btn_next_page.setEnabled(cur < self._total_pages - 1)
        if info_text:
            self.lbl_sheet_info.setText(f"{info_text}  •  Ctrl + Scroll to zoom")
