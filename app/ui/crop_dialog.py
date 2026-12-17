"""Interactive Manual Crop Dialog with Aspect Ratio Lock."""

from __future__ import annotations

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.center_preview import pil_to_qpixmap


class _CropCanvas(QWidget):
    def __init__(self, pixmap: QPixmap, init_rect: tuple[float, float, float, float], aspect: float | None, parent=None):
        super().__init__(parent)
        self.pixmap = pixmap
        self.norm_rect = list(init_rect)  # [x, y, w, h]
        self.target_aspect = aspect
        self.lock_aspect = aspect is not None
        self._dragging = False
        self._start_pt = QPointF()
        self._img_rect = QRectF()
        self.setMinimumSize(460, 420)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0F172A"))
        if self.pixmap.isNull():
            return

        aw = max(40.0, self.width() - 24.0)
        ah = max(40.0, self.height() - 24.0)
        scale = min(aw / self.pixmap.width(), ah / self.pixmap.height())
        dw = self.pixmap.width() * scale
        dh = self.pixmap.height() * scale
        ox = (self.width() - dw) * 0.5
        oy = (self.height() - dh) * 0.5
        self._img_rect = QRectF(ox, oy, dw, dh)

        painter.drawPixmap(self._img_rect, self.pixmap, QRectF(self.pixmap.rect()))

        # Darken outside crop
        cx = ox + self.norm_rect[0] * dw
        cy = oy + self.norm_rect[1] * dh
        cw = self.norm_rect[2] * dw
        ch = self.norm_rect[3] * dh
        crop_r = QRectF(cx, cy, cw, ch)

        painter.setBrush(QColor(0, 0, 0, 120))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(QRectF(ox, oy, dw, cy - oy))
        painter.drawRect(QRectF(ox, cy + ch, dw, oy + dh - (cy + ch)))
        painter.drawRect(QRectF(ox, cy, cx - ox, ch))
        painter.drawRect(QRectF(cx + cw, cy, ox + dw - (cx + cw), ch))

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#38BDF8"), 2))
        painter.drawRect(crop_r)

    def mousePressEvent(self, event) -> None:
        if self._img_rect.contains(event.position()):
            self._dragging = True
            self._start_pt = event.position()

    def mouseMoveEvent(self, event) -> None:
        if not self._dragging or self._img_rect.width() <= 0:
            return
        x0 = max(self._img_rect.left(), min(self._img_rect.right(), self._start_pt.x()))
        y0 = max(self._img_rect.top(), min(self._img_rect.bottom(), self._start_pt.y()))
        x1 = max(self._img_rect.left(), min(self._img_rect.right(), event.position().x()))
        y1 = max(self._img_rect.top(), min(self._img_rect.bottom(), event.position().y()))

        rx = min(x0, x1)
        ry = min(y0, y1)
        rw = max(10.0, abs(x1 - x0))
        rh = max(10.0, abs(y1 - y0))

        if self.lock_aspect and self.target_aspect:
            rh = rw / self.target_aspect
            if ry + rh > self._img_rect.bottom():
                rh = self._img_rect.bottom() - ry
                rw = rh * self.target_aspect

        self.norm_rect = [
            (rx - self._img_rect.left()) / self._img_rect.width(),
            (ry - self._img_rect.top()) / self._img_rect.height(),
            min(1.0, rw / self._img_rect.width()),
            min(1.0, rh / self._img_rect.height()),
        ]
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False


class CropDialog(QDialog):
    """Modal dialog for dragging a custom crop box on the photo."""

    def __init__(
        self,
        img: Image.Image,
        init_rect: tuple[float, float, float, float],
        target_aspect: float | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Interactive Manual Crop - PhotoPrint Pro")
        self.resize(620, 560)

        root = QVBoxLayout(self)
        root.addWidget(QLabel("Drag on the image to select the crop area:"))

        pix = pil_to_qpixmap(img)
        self.canvas = _CropCanvas(pix, init_rect, target_aspect)
        root.addWidget(self.canvas, 1)

        bottom = QHBoxLayout()
        self.chk_lock = QCheckBox("Lock Aspect Ratio")
        self.chk_lock.setChecked(target_aspect is not None)
        self.chk_lock.toggled.connect(self._toggle_lock)

        btn_reset = QPushButton("Reset Full Frame")
        btn_reset.clicked.connect(self._reset_full)
        btn_ok = QPushButton("Apply Crop")
        btn_ok.setObjectName("primaryBtn")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)

        bottom.addWidget(self.chk_lock)
        bottom.addWidget(btn_reset)
        bottom.addStretch(1)
        bottom.addWidget(btn_cancel)
        bottom.addWidget(btn_ok)
        root.addLayout(bottom)

    def _toggle_lock(self, checked: bool) -> None:
        self.canvas.lock_aspect = checked

    def _reset_full(self) -> None:
        self.canvas.norm_rect = [0.0, 0.0, 1.0, 1.0]
        self.canvas.update()

    def get_crop_rect(self) -> tuple[float, float, float, float]:
        r = self.canvas.norm_rect
        return (float(r[0]), float(r[1]), float(r[2]), float(r[3]))
