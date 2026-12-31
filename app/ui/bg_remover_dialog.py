"""Independent Image Background Remover & Photo Editor Modal Dialog."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, QThreadPool, QTimer, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QImage,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config import SUPPORTED_IMAGE_FILTER
from app.core.ai_bg_remover import (
    BgEditorState,
    predict_foreground_mask,
    render_bg_editor_output,
)
from app.core.face_bg import detect_faces
from app.core.image_io import ImageLoadError, inspect_and_load_metadata, load_oriented_rgb_image
from app.core.workers import BackgroundTask


def _pil_to_qpixmap_rgba(img: Image.Image) -> QPixmap:
    rgba = img.convert("RGBA")
    w, h = rgba.size
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, w, h, w * 4, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


def _divider() -> QFrame:
    f = QFrame()
    f.setObjectName("divider")
    f.setFrameShape(QFrame.Shape.HLine)
    return f


class _ColorSwatchButton(QWidget):
    """Clickable visual color swatch with checkerboard/solid/multicolor preview and label."""

    clicked = Signal()

    def __init__(
        self,
        label: str,
        mode: str,
        color_rgb: tuple[int, int, int] = (255, 255, 255),
        tooltip: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.label_text = label
        self.mode = mode
        self.color_rgb = color_rgb
        self.selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(68, 56)
        if tooltip:
            self.setToolTip(tooltip)

    def set_selected(self, sel: bool) -> None:
        self.selected = sel
        self.update()

    def set_custom_color(self, rgb: tuple[int, int, int]) -> None:
        self.color_rgb = rgb
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        box = QRectF(8, 3, self.width() - 16, 30)

        # Draw swatch fill
        if self.mode == "Transparent":
            p.save()
            p.setClipRect(box)
            c1, c2 = QColor("#FFFFFF"), QColor("#CBD5E1")
            sz = 6
            for iy, y in enumerate(range(int(box.top()), int(box.bottom()) + sz, sz)):
                for ix, x in enumerate(range(int(box.left()), int(box.right()) + sz, sz)):
                    p.fillRect(x, y, sz, sz, c1 if (ix + iy) % 2 == 0 else c2)
            p.restore()
        elif self.mode == "Custom":
            grad = QConicalGradient(box.center(), 0)
            grad.setColorAt(0.0, QColor("#EF4444"))
            grad.setColorAt(0.2, QColor("#F59E0B"))
            grad.setColorAt(0.4, QColor("#10B981"))
            grad.setColorAt(0.6, QColor("#3B82F6"))
            grad.setColorAt(0.8, QColor("#8B5CF6"))
            grad.setColorAt(1.0, QColor("#EF4444"))
            p.setBrush(grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(box, 6, 6)
            # Inner dot showing active custom color
            inner = QRectF(box.center().x() - 7, box.center().y() - 7, 14, 14)
            p.setBrush(QColor(*self.color_rgb))
            p.setPen(QPen(QColor("#FFFFFF"), 1.5))
            p.drawEllipse(inner)
        else:
            p.setBrush(QColor(*self.color_rgb))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(box, 6, 6)

        # Border / Selection Indicator
        if self.selected:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#2563EB"), 2.5))
            p.drawRoundedRect(box.adjusted(-1, -1, 1, 1), 7, 7)
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#94A3B8"), 1.0))
            p.drawRoundedRect(box, 6, 6)

        # Label below swatch
        text_col = QColor("#2563EB") if self.selected else self.palette().windowText().color()
        p.setPen(text_col)
        font = p.font()
        font.setPointSize(8)
        font.setBold(self.selected)
        p.setFont(font)
        p.drawText(QRectF(0, 36, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.label_text)


class _BgSlider(QWidget):
    value_changed = Signal(int)

    def __init__(self, label: str, mn: int, mx: int, default: int = 0, tooltip: str = "", parent=None) -> None:
        super().__init__(parent)
        self.default = default
        self._blocking = False
        if tooltip:
            self.setToolTip(tooltip)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 1, 0, 1)
        lay.setSpacing(2)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(QLabel(label), 1)
        self.spin = QSpinBox()
        self.spin.setRange(mn, mx)
        self.spin.setValue(default)
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setFixedWidth(44)
        btn_r = QPushButton("↺")
        btn_r.setObjectName("iconResetBtn")
        btn_r.setFixedSize(20, 20)
        btn_r.setToolTip(f"Reset {label} to {default}")
        top.addWidget(self.spin)
        top.addWidget(btn_r)
        lay.addLayout(top)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(mn, mx)
        self.slider.setValue(default)
        lay.addWidget(self.slider)

        self.slider.valueChanged.connect(self._from_sl)
        self.spin.valueChanged.connect(self._from_sp)
        btn_r.clicked.connect(self.reset)

    def _from_sl(self, v: int) -> None:
        if not self._blocking:
            self._blocking = True
            self.spin.setValue(v)
            self._blocking = False
            self.value_changed.emit(v)

    def _from_sp(self, v: int) -> None:
        if not self._blocking:
            self._blocking = True
            self.slider.setValue(v)
            self._blocking = False
            self.value_changed.emit(v)

    def set_value(self, v: int) -> None:
        self._blocking = True
        self.spin.setValue(int(round(v)))
        self.slider.setValue(int(round(v)))
        self._blocking = False

    def value(self) -> int:
        return self.spin.value()

    def reset(self) -> None:
        self.set_value(self.default)
        self.value_changed.emit(self.default)


class _BgEditorCanvas(QWidget):
    """Interactive canvas with attractive Empty Upload State, Single/Split/Side-by-Side Views, Zoom/Pan, Brush, Crop."""

    files_dropped = Signal(list)
    browse_requested = Signal()
    brush_stroke_finished = Signal()
    brush_painted = Signal(float, float, float, float, bool)
    crop_changed = Signal(float, float, float, float)
    zoom_changed = Signal(float)

    def __init__(self, is_dark: bool, parent=None) -> None:
        super().__init__(parent)
        self.is_dark = is_dark
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setMinimumSize(460, 420)

        self.edited_pix: Optional[QPixmap] = None
        self.orig_pix: Optional[QPixmap] = None
        self.view_mode: str = "Single View"  # "Single View", "Split Before/After", "Side-by-Side"

        self.zoom: float = 1.0
        self.pan = QPointF(0.0, 0.0)
        self._img_rect = QRectF()
        self._browse_btn_rect = QRectF()

        self.tool_mode: str = "view"
        self.brush_size_px: int = 26
        self.crop_aspect: Optional[float] = None
        self.crop_rect_norm: list[float] = [0.0, 0.0, 1.0, 1.0]
        self.show_crop_box: bool = False

        self._cursor_pos = QPointF(-1, -1)
        self._panning = False
        self._pan_start = QPointF()
        self._painting = False
        self._last_norm = QPointF()
        self._cropping = False
        self._crop_start = QPointF()

    def set_pixmaps(self, edited: Optional[QPixmap], orig: Optional[QPixmap]) -> None:
        self.edited_pix = edited
        self.orig_pix = orig
        self.update()

    def set_zoom(self, z: float, anchor: Optional[QPointF] = None) -> None:
        z = max(1.0, min(5.0, z))
        if z <= 1.001:
            self.zoom = 1.0
            self.pan = QPointF(0.0, 0.0)
        else:
            if anchor is None:
                anchor = QPointF(self.width() * 0.5, self.height() * 0.5)
            c = QPointF(self.width() * 0.5, self.height() * 0.5)
            rel = anchor - c - self.pan
            self.pan = anchor - c - rel * (z / self.zoom)
            self.zoom = z
        self.zoom_changed.emit(self.zoom)
        self.update()

    def _draw_checkerboard(self, p: QPainter, r: QRectF) -> None:
        p.save()
        p.setClipRect(r)
        cell = 14
        c1, c2 = QColor("#FFFFFF"), QColor("#E2E8F0")
        x0, y0 = int(r.left()), int(r.top())
        x1, y1 = int(r.right()) + cell, int(r.bottom()) + cell
        for iy, y in enumerate(range(y0, y1, cell)):
            for ix, x in enumerate(range(x0, x1, cell)):
                p.fillRect(x, y, cell, cell, c1 if (ix + iy) % 2 == 0 else c2)
        p.restore()

    def _paint_empty_state(self, p: QPainter) -> None:
        card_w, card_h = min(400.0, self.width() - 40.0), 230.0
        cx, cy = self.width() * 0.5, self.height() * 0.5
        card = QRectF(cx - card_w * 0.5, cy - card_h * 0.5, card_w, card_h)

        p.setBrush(QColor("#1E293B") if self.is_dark else QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#334155") if self.is_dark else QColor("#CBD5E1"), 1.5, Qt.PenStyle.DashLine))
        p.drawRoundedRect(card, 12, 12)

        # Upload Icon Circle
        ic = QRectF(cx - 26, card.top() + 24, 52, 52)
        p.setBrush(QColor("#1E3A8A") if self.is_dark else QColor("#EFF6FF"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(ic)

        # Up-arrow inside circle
        p.setPen(QPen(QColor("#60A5FA") if self.is_dark else QColor("#2563EB"), 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx, ic.center().y() + 10), QPointF(cx, ic.center().y() - 10))
        p.drawLine(QPointF(cx, ic.center().y() - 10), QPointF(cx - 8, ic.center().y() - 2))
        p.drawLine(QPointF(cx, ic.center().y() - 10), QPointF(cx + 8, ic.center().y() - 2))

        p.setPen(QColor("#F1F5F9") if self.is_dark else QColor("#0F172A"))
        f = p.font()
        f.setPointSize(11)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QRectF(card.left() + 16, ic.bottom() + 10, card_w - 32, 24), Qt.AlignmentFlag.AlignCenter, "Drop an Image Here")

        p.setPen(QColor("#94A3B8") if self.is_dark else QColor("#64748B"))
        f.setPointSize(8.5)
        f.setBold(False)
        p.setFont(f)
        p.drawText(
            QRectF(card.left() + 16, ic.bottom() + 34, card_w - 32, 22),
            Qt.AlignmentFlag.AlignCenter,
            "JPG, PNG, WEBP, BMP, TIFF • Preserves Original Quality",
        )

        # Browse Image Button
        btn_r = QRectF(cx - 75, card.bottom() - 52, 150, 34)
        self._browse_btn_rect = btn_r
        p.setBrush(QColor("#2563EB"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(btn_r, 6, 6)
        p.setPen(QColor("#FFFFFF"))
        f.setPointSize(9.5)
        f.setBold(True)
        p.setFont(f)
        p.drawText(btn_r, Qt.AlignmentFlag.AlignCenter, "Browse Image...")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        p.fillRect(self.rect(), QColor("#0B1120") if self.is_dark else QColor("#E5E9F0"))

        if not self.edited_pix or self.edited_pix.isNull():
            self._paint_empty_state(p)
            return

        # Side-by-Side Before/After View
        if self.view_mode == "Side-by-Side" and self.orig_pix and not self.orig_pix.isNull():
            gap = 14.0
            half_w = max(40.0, (self.width() - 36.0 - gap) * 0.5)
            avail_h = max(40.0, self.height() - 40.0)
            s_orig = min(half_w / self.orig_pix.width(), avail_h / self.orig_pix.height())
            s_edit = min(half_w / self.edited_pix.width(), avail_h / self.edited_pix.height())

            ow, oh = self.orig_pix.width() * s_orig, self.orig_pix.height() * s_orig
            ew, eh = self.edited_pix.width() * s_edit, self.edited_pix.height() * s_edit

            r_orig = QRectF(14.0 + (half_w - ow) * 0.5, (self.height() - oh) * 0.5 + 8, ow, oh)
            r_edit = QRectF(14.0 + half_w + gap + (half_w - ew) * 0.5, (self.height() - eh) * 0.5 + 8, ew, eh)

            self._draw_checkerboard(p, r_orig)
            p.drawPixmap(r_orig, self.orig_pix, QRectF(self.orig_pix.rect()))
            p.setPen(QPen(QColor("#94A3B8"), 1))
            p.drawRect(r_orig)

            self._draw_checkerboard(p, r_edit)
            p.drawPixmap(r_edit, self.edited_pix, QRectF(self.edited_pix.rect()))
            p.setPen(QPen(QColor("#2563EB"), 1.2))
            p.drawRect(r_edit)
            self._img_rect = r_edit

            # Labels
            p.setPen(QColor("#F1F5F9") if self.is_dark else QColor("#0F172A"))
            p.drawText(QRectF(r_orig.left(), r_orig.top() - 22, r_orig.width(), 18), Qt.AlignmentFlag.AlignCenter, "Before (Original)")
            p.drawText(QRectF(r_edit.left(), r_edit.top() - 22, r_edit.width(), 18), Qt.AlignmentFlag.AlignCenter, "After (Edited)")
            return

        aw = max(40.0, self.width() - 32.0)
        ah = max(40.0, self.height() - 24.0)
        base = min(aw / self.edited_pix.width(), ah / self.edited_pix.height())
        scale = base * self.zoom
        dw = self.edited_pix.width() * scale
        dh = self.edited_pix.height() * scale
        ox = (self.width() - dw) * 0.5 + self.pan.x()
        oy = (self.height() - dh) * 0.5 + self.pan.y()
        self._img_rect = QRectF(ox, oy, dw, dh)

        self._draw_checkerboard(p, self._img_rect)

        if self.view_mode == "Split Before/After" and self.orig_pix and not self.orig_pix.isNull():
            hw = dw * 0.5
            p.save()
            p.setClipRect(QRectF(ox, oy, hw, dh))
            p.drawPixmap(self._img_rect, self.orig_pix, QRectF(self.orig_pix.rect()))
            p.restore()

            p.save()
            p.setClipRect(QRectF(ox + hw, oy, dw - hw, dh))
            p.drawPixmap(self._img_rect, self.edited_pix, QRectF(self.edited_pix.rect()))
            p.restore()

            p.setPen(QPen(QColor("#F59E0B"), 2.0))
            p.drawLine(QPointF(ox + hw, oy), QPointF(ox + hw, oy + dh))
        else:
            p.drawPixmap(self._img_rect, self.edited_pix, QRectF(self.edited_pix.rect()))

        p.setPen(QPen(QColor("#94A3B8"), 1))
        p.drawRect(self._img_rect)

        if self.show_crop_box:
            cx = ox + self.crop_rect_norm[0] * dw
            cy = oy + self.crop_rect_norm[1] * dh
            cw = self.crop_rect_norm[2] * dw
            ch = self.crop_rect_norm[3] * dh
            p.setPen(QPen(QColor("#2563EB"), 2.0, Qt.PenStyle.DashLine))
            p.drawRect(QRectF(cx, cy, cw, ch))

        if self.tool_mode in ("erase", "restore") and self._img_rect.contains(self._cursor_pos):
            r_px = max(3.0, self.brush_size_px * 0.5 * self.zoom)
            col = QColor("#EF4444") if self.tool_mode == "erase" else QColor("#10B981")
            p.setPen(QPen(col, 1.5))
            p.drawEllipse(self._cursor_pos, r_px, r_px)

    def _to_norm(self, pt: QPointF) -> QPointF:
        if self._img_rect.width() <= 0 or self._img_rect.height() <= 0:
            return QPointF(0.0, 0.0)
        nx = max(0.0, min(1.0, (pt.x() - self._img_rect.left()) / self._img_rect.width()))
        ny = max(0.0, min(1.0, (pt.y() - self._img_rect.top()) / self._img_rect.height()))
        return QPointF(nx, ny)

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
            self.update()
            event.accept()

    def mousePressEvent(self, event) -> None:
        if not self.edited_pix or self.edited_pix.isNull():
            if self._browse_btn_rect.contains(event.position()):
                self.browse_requested.emit()
            return
        if self.tool_mode in ("erase", "restore") and self._img_rect.contains(event.position()):
            self._painting = True
            n = self._to_norm(event.position())
            self._last_norm = n
            self.brush_painted.emit(n.x(), n.y(), n.x(), n.y(), self.tool_mode == "erase")
            return
        if self.tool_mode == "crop" and self._img_rect.contains(event.position()):
            self._cropping = True
            self._crop_start = event.position()
            self.show_crop_box = True
            return
        if self.zoom > 1.0 or self.tool_mode == "view":
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        self._cursor_pos = event.position()
        if self._painting:
            n = self._to_norm(event.position())
            self.brush_painted.emit(
                self._last_norm.x(), self._last_norm.y(), n.x(), n.y(), self.tool_mode == "erase"
            )
            self._last_norm = n
            return
        if self._cropping:
            x0 = max(self._img_rect.left(), min(self._img_rect.right(), self._crop_start.x()))
            y0 = max(self._img_rect.top(), min(self._img_rect.bottom(), self._crop_start.y()))
            x1 = max(self._img_rect.left(), min(self._img_rect.right(), event.position().x()))
            y1 = max(self._img_rect.top(), min(self._img_rect.bottom(), event.position().y()))
            rx, ry = min(x0, x1), min(y0, y1)
            rw, rh = max(12.0, abs(x1 - x0)), max(12.0, abs(y1 - y0))
            if self.crop_aspect:
                rh = rw / self.crop_aspect
                if ry + rh > self._img_rect.bottom():
                    rh = self._img_rect.bottom() - ry
                    rw = rh * self.crop_aspect
            self.crop_rect_norm = [
                (rx - self._img_rect.left()) / self._img_rect.width(),
                (ry - self._img_rect.top()) / self._img_rect.height(),
                min(1.0, rw / self._img_rect.width()),
                min(1.0, rh / self._img_rect.height()),
            ]
            self.update()
            return
        if self._panning:
            self.pan += event.position() - self._pan_start
            self._pan_start = event.position()
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._painting:
            self._painting = False
            self.brush_stroke_finished.emit()
        if self._cropping:
            self._cropping = False
            self.crop_changed.emit(*self.crop_rect_norm)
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


class BgRemoverDialog(QDialog):
    """Independent Photo Background Remover & Editor Dialog."""

    def __init__(
        self,
        is_dark: bool = False,
        dashboard_photo_size_mm: tuple[float, float] = (30.48, 38.10),
        dashboard_preset_name: str = "1.2×1.5 inch",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.is_dark = is_dark
        self.dashboard_photo_size_mm = dashboard_photo_size_mm
        self.dashboard_preset_name = dashboard_preset_name
        self.setWindowTitle("Image Background Remover — Independent Studio Editor")
        self.resize(1220, 780)
        self.setMinimumSize(980, 640)

        self.thread_pool = QThreadPool.globalInstance()
        self._active_task: Optional[BackgroundTask] = None
        self.imported_file_path: Optional[str] = None

        self.source_path: Optional[str] = None
        self.orig_size: tuple[int, int] = (0, 0)
        self.proxy_rgb: Optional[Image.Image] = None
        self._detected_faces: list[tuple[int, int, int, int]] = []
        self.state = BgEditorState()
        self._undo_stack: list[BgEditorState] = []
        self._redo_stack: list[BgEditorState] = []
        self._blocking = False
        self._swatches: dict[str, _ColorSwatchButton] = {}

        self._build_ui()
        self._connect_signals()

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(35)
        self._render_timer.timeout.connect(self._render_preview)

        QShortcut(QKeySequence.StandardKey.Undo, self, self._undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self._redo)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # Top Bar
        top = QHBoxLayout()
        self.btn_upload = QPushButton("📁 Upload Image...")
        self.btn_upload.setObjectName("primaryBtn")
        self.btn_upload.setToolTip("Open an image independently of the main dashboard")
        self.btn_undo = QPushButton("↶ Undo")
        self.btn_undo.setToolTip("Undo last action (Ctrl+Z)")
        self.btn_redo = QPushButton("↷ Redo")
        self.btn_redo.setToolTip("Redo action (Ctrl+Y)")
        self.btn_reset_all = QPushButton("↺ Reset All")
        self.btn_reset_all.setToolTip("Reset all background, crop, and color edits")

        self.combo_view_mode = QComboBox()
        self.combo_view_mode.addItems(["Single View", "Split Before/After", "Side-by-Side"])
        self.combo_view_mode.setToolTip("Switch between Single, Split, and Side-by-Side Before/After view")

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(180)
        self.progress_bar.setVisible(False)
        self.btn_cancel_task = QPushButton("Cancel AI")
        self.btn_cancel_task.setVisible(False)

        top.addWidget(self.btn_upload)
        top.addWidget(self.btn_undo)
        top.addWidget(self.btn_redo)
        top.addWidget(self.btn_reset_all)
        top.addWidget(QLabel("View:"))
        top.addWidget(self.combo_view_mode)
        top.addStretch(1)
        top.addWidget(self.progress_bar)
        top.addWidget(self.btn_cancel_task)
        root.addLayout(top)

        # Body: Left Tools | Center Canvas | Right Adjustments
        body = QHBoxLayout()
        body.setSpacing(10)

        # LEFT PANEL
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_scroll.setFixedWidth(265)
        left_card = QWidget()
        left_card.setObjectName("sidePanel")
        left_card.setMaximumWidth(250)
        left_scroll.setWidget(left_card)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(10, 10, 10, 10)
        ll.setSpacing(6)

        lbl_ai = QLabel("AI Background Removal")
        lbl_ai.setObjectName("sectionTitle")
        ll.addWidget(lbl_ai)

        self.btn_ai_remove = QPushButton("✨ Auto Remove Background")
        self.btn_ai_remove.setObjectName("softBlueBtn")
        self.btn_ai_remove.setToolTip("Offline U2Net-P AI segmentation (preserves original face & resolution)")
        ll.addWidget(self.btn_ai_remove)

        self.lbl_ai_info = QLabel("Offline AI (U2Net-P) • Preserves original resolution")
        self.lbl_ai_info.setObjectName("mutedLabel")
        self.lbl_ai_info.setWordWrap(True)
        ll.addWidget(self.lbl_ai_info)

        ll.addWidget(_divider())

        lbl_bg = QLabel("Background Color")
        lbl_bg.setObjectName("sectionTitle")
        ll.addWidget(lbl_bg)

        swatch_grid = QGridLayout()
        swatch_grid.setSpacing(4)
        swatch_defs = [
            ("Transparent", "Transparent", (255, 255, 255), "Transparent background (PNG alpha)"),
            ("White", "White", (255, 255, 255), "Pure White (#FFFFFF)"),
            ("Blue", "Blue", (215, 232, 248), "Passport Blue (#D7E8F8)"),
            ("Red", "Red", (210, 45, 45), "Studio Red (#D22D2D)"),
            ("Gray", "Gray", (210, 214, 220), "Neutral Gray (#D2D6DC)"),
            ("Custom", "Custom", (59, 130, 246), "Pick any custom background color"),
        ]
        for idx, (lbl, mode, rgb, tip) in enumerate(swatch_defs):
            sw = _ColorSwatchButton(lbl, mode, rgb, tooltip=tip)
            self._swatches[mode] = sw
            swatch_grid.addWidget(sw, idx // 3, idx % 3)
        self._swatches["Transparent"].set_selected(True)
        ll.addLayout(swatch_grid)

        ll.addWidget(_divider())

        lbl_br = QLabel("Manual Brush")
        lbl_br.setObjectName("sectionTitle")
        ll.addWidget(lbl_br)

        br_row = QHBoxLayout()
        self.btn_tool_view = QPushButton("✋ Pan")
        self.btn_tool_view.setToolTip("Pan / Inspect view")
        self.btn_tool_erase = QPushButton("⌫ Erase")
        self.btn_tool_erase.setToolTip("Manually erase background areas")
        self.btn_tool_restore = QPushButton("🖌 Restore")
        self.btn_tool_restore.setToolTip("Manually restore foreground/hair areas")
        for b in (self.btn_tool_view, self.btn_tool_erase, self.btn_tool_restore):
            b.setCheckable(True)
        self.btn_tool_view.setChecked(True)
        br_row.addWidget(self.btn_tool_view)
        br_row.addWidget(self.btn_tool_erase)
        br_row.addWidget(self.btn_tool_restore)
        ll.addLayout(br_row)

        self.sl_brush_sz = _BgSlider("Brush Size", 5, 100, 26, tooltip="Brush diameter in pixels")
        ll.addWidget(self.sl_brush_sz)

        ll.addWidget(_divider())

        lbl_ed = QLabel("Edge Refinement")
        lbl_ed.setObjectName("sectionTitle")
        ll.addWidget(lbl_ed)
        self.sl_hair = _BgSlider("Hair Edge Refinement", 0, 100, 35, tooltip="Refines hair & shoulder boundary edges")
        self.sl_smooth = _BgSlider("Edge Smoothing", 0, 20, 2, tooltip="Softens outer cut edge without blurring face")
        ll.addWidget(self.sl_hair)
        ll.addWidget(self.sl_smooth)
        ll.addStretch(1)
        body.addWidget(left_scroll)

        # CENTER CANVAS
        center_col = QVBoxLayout()
        self.canvas = _BgEditorCanvas(is_dark=self.is_dark)
        center_col.addWidget(self.canvas, 1)

        c_nav = QHBoxLayout()
        self.lbl_canvas_hint = QLabel("Ctrl+Scroll: Zoom • Scroll: Pan • Drag: Pan/Paint")
        self.lbl_canvas_hint.setObjectName("mutedLabel")
        self.btn_z_out = QPushButton("−")
        self.btn_z_out.setFixedWidth(28)
        self.btn_z_out.setToolTip("Zoom Out")
        self.btn_z_fit = QPushButton("Fit")
        self.btn_z_fit.setFixedWidth(48)
        self.btn_z_fit.setToolTip("Reset Zoom to Fit")
        self.btn_z_in = QPushButton("+")
        self.btn_z_in.setFixedWidth(28)
        self.btn_z_in.setToolTip("Zoom In")
        c_nav.addWidget(self.lbl_canvas_hint, 1)
        c_nav.addWidget(self.btn_z_out)
        c_nav.addWidget(self.btn_z_fit)
        c_nav.addWidget(self.btn_z_in)
        center_col.addLayout(c_nav)
        body.addLayout(center_col, 1)

        # RIGHT PANEL
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_scroll.setFixedWidth(265)
        right_card = QWidget()
        right_card.setObjectName("sidePanel")
        right_card.setMaximumWidth(250)
        right_scroll.setWidget(right_card)
        rl = QVBoxLayout(right_card)
        rl.setContentsMargins(10, 10, 10, 10)
        rl.setSpacing(6)

        lbl_cr = QLabel("Crop & Transform")
        lbl_cr.setObjectName("sectionTitle")
        rl.addWidget(lbl_cr)

        cr1 = QHBoxLayout()
        self.btn_crop_free = QPushButton("✂ Free Crop")
        self.btn_crop_free.setToolTip("Drag any custom crop rectangle")
        dw, dh = self.dashboard_photo_size_mm
        self.btn_crop_dash = QPushButton(f"🪪 Dashboard Ratio")
        self.btn_crop_dash.setToolTip(f"Lock crop ratio to current Dashboard preset ({self.dashboard_preset_name}: {dw:.1f}×{dh:.1f} mm)")
        cr1.addWidget(self.btn_crop_free)
        cr1.addWidget(self.btn_crop_dash)
        rl.addLayout(cr1)

        cr1b = QHBoxLayout()
        self.btn_crop_3545 = QPushButton("Passport (35:45)")
        self.btn_crop_3545.setToolTip("Standard 35×45 mm passport ratio")
        self.btn_crop_apply = QPushButton("✓ Apply")
        self.btn_crop_apply.setToolTip("Apply drawn crop rectangle")
        self.btn_crop_reset = QPushButton("Reset")
        self.btn_crop_reset.setToolTip("Reset crop to full image")
        cr1b.addWidget(self.btn_crop_3545)
        cr1b.addWidget(self.btn_crop_apply)
        cr1b.addWidget(self.btn_crop_reset)
        rl.addLayout(cr1b)

        tr1 = QHBoxLayout()
        self.btn_rot_l = QPushButton("↺ 90°")
        self.btn_rot_l.setToolTip("Rotate Left 90°")
        self.btn_rot_r = QPushButton("↻ 90°")
        self.btn_rot_r.setToolTip("Rotate Right 90°")
        self.btn_flip_h = QPushButton("⇆ Flip H")
        self.btn_flip_h.setToolTip("Flip Horizontally")
        self.btn_flip_v = QPushButton("⇅ Flip V")
        self.btn_flip_v.setToolTip("Flip Vertically")
        tr1.addWidget(self.btn_rot_l)
        tr1.addWidget(self.btn_rot_r)
        tr1.addWidget(self.btn_flip_h)
        tr1.addWidget(self.btn_flip_v)
        rl.addLayout(tr1)

        self.sl_angle = _BgSlider("Straighten (°)", -45, 45, 0, tooltip="Fine angle straighten adjustment")
        rl.addWidget(self.sl_angle)
        rl.addWidget(_divider())

        lbl_tn = QLabel("Color & Lighting")
        lbl_tn.setObjectName("sectionTitle")
        rl.addWidget(lbl_tn)

        self.btn_face_glow = QPushButton("✨ Face Glow (Remove Shadows)")
        self.btn_face_glow.setObjectName("softBlueBtn")
        self.btn_face_glow.setToolTip(
            "Naturally brighten dark facial shadows & add subtle skin glow without altering identity"
        )
        rl.addWidget(self.btn_face_glow)

        self.sl_face_glow = _BgSlider(
            "Face Glow", 0, 100, 0,
            tooltip="Selective face shadow lift & natural glow (0 = off)",
        )
        self.sl_bright = _BgSlider("Brightness", -100, 100, 0)
        self.sl_contrast = _BgSlider("Contrast", -100, 100, 0)
        self.sl_high = _BgSlider("Highlights", -100, 100, 0)
        self.sl_shad = _BgSlider("Shadows", -100, 100, 0)
        self.sl_sat = _BgSlider("Saturation", -100, 100, 0)
        for s in (self.sl_face_glow, self.sl_bright, self.sl_contrast, self.sl_high, self.sl_shad, self.sl_sat):
            rl.addWidget(s)
        rl.addStretch(1)
        body.addWidget(right_scroll)

        root.addLayout(body, 1)

        # Bottom Action Bar
        bot = QHBoxLayout()
        self.lbl_status = QLabel("No image loaded")
        self.lbl_status.setObjectName("mutedLabel")
        self.btn_save_img = QPushButton("Save Image...")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_ok_import = QPushButton("OK && Import to PhotoPrint Pro")
        self.btn_ok_import.setObjectName("primaryBtn")
        self.btn_ok_import.setMinimumHeight(34)

        bot.addWidget(self.lbl_status, 1)
        bot.addWidget(self.btn_save_img)
        bot.addWidget(self.btn_cancel)
        bot.addWidget(self.btn_ok_import)
        root.addLayout(bot)

    def _connect_signals(self) -> None:
        self.btn_upload.clicked.connect(self._open_image_dialog)
        self.canvas.browse_requested.connect(self._open_image_dialog)
        self.canvas.files_dropped.connect(lambda paths: self.load_image(paths[0]) if paths else None)
        self.btn_undo.clicked.connect(self._undo)
        self.btn_redo.clicked.connect(self._redo)
        self.btn_reset_all.clicked.connect(self._reset_all)
        self.combo_view_mode.currentTextChanged.connect(self._on_view_mode_changed)

        self.btn_ai_remove.clicked.connect(self._run_ai_remove_bg)
        self.btn_cancel_task.clicked.connect(self._cancel_ai_task)

        self._swatches["Transparent"].clicked.connect(lambda: self._set_bg("Transparent", (255, 255, 255)))
        self._swatches["White"].clicked.connect(lambda: self._set_bg("White", (255, 255, 255)))
        self._swatches["Blue"].clicked.connect(lambda: self._set_bg("Blue", (215, 232, 248)))
        self._swatches["Red"].clicked.connect(lambda: self._set_bg("Red", (210, 45, 45)))
        self._swatches["Gray"].clicked.connect(lambda: self._set_bg("Gray", (210, 214, 220)))
        self._swatches["Custom"].clicked.connect(self._pick_custom_bg)

        self.btn_tool_view.clicked.connect(lambda: self._set_tool("view"))
        self.btn_tool_erase.clicked.connect(lambda: self._set_tool("erase"))
        self.btn_tool_restore.clicked.connect(lambda: self._set_tool("restore"))
        self.sl_brush_sz.value_changed.connect(lambda v: setattr(self.canvas, "brush_size_px", v))

        self.canvas.brush_painted.connect(self._on_brush_painted)
        self.canvas.brush_stroke_finished.connect(lambda: self._render_preview())

        self.btn_z_out.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom / 1.25))
        self.btn_z_in.clicked.connect(lambda: self.canvas.set_zoom(self.canvas.zoom * 1.25))
        self.btn_z_fit.clicked.connect(lambda: self.canvas.set_zoom(1.0))
        self.canvas.zoom_changed.connect(lambda z: self.btn_z_fit.setText("Fit" if z <= 1.001 else f"{int(z*100)}%"))

        self.btn_crop_free.clicked.connect(lambda: self._start_crop(None))
        dw, dh = self.dashboard_photo_size_mm
        self.btn_crop_dash.clicked.connect(lambda: self._start_crop(dw / max(0.1, dh)))
        self.btn_crop_3545.clicked.connect(lambda: self._start_crop(35.0 / 45.0))
        self.btn_crop_apply.clicked.connect(self._apply_crop)
        self.btn_crop_reset.clicked.connect(self._reset_crop)

        self.btn_rot_l.clicked.connect(lambda: self._rotate(-90))
        self.btn_rot_r.clicked.connect(lambda: self._rotate(90))
        self.btn_flip_h.clicked.connect(lambda: self._flip(True, False))
        self.btn_flip_v.clicked.connect(lambda: self._flip(False, True))

        self.btn_face_glow.clicked.connect(self._apply_auto_face_glow)

        for sl in (
            self.sl_hair, self.sl_smooth, self.sl_angle, self.sl_face_glow,
            self.sl_bright, self.sl_contrast, self.sl_high, self.sl_shad, self.sl_sat,
        ):
            sl.value_changed.connect(self._on_sliders_changed)

        self.btn_save_img.clicked.connect(self._save_image_dialog)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok_import.clicked.connect(self._ok_and_import)

    def _open_image_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select Image", "", SUPPORTED_IMAGE_FILTER)
        if path:
            self.load_image(path)

    def load_image(self, path: str) -> None:
        try:
            meta = inspect_and_load_metadata(path)
            proxy = load_oriented_rgb_image(path, max_dimension=1000, convert_icc_to_srgb=True)
        except ImageLoadError as exc:
            QMessageBox.warning(self, "Load Error", str(exc))
            return

        self.source_path = path
        self.orig_size = (meta.orig_width, meta.orig_height)
        self.proxy_rgb = proxy
        self._detected_faces = detect_faces(proxy)
        self.state = BgEditorState()
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._sync_sliders_from_state()
        self._update_swatch_selection()
        self.canvas.set_zoom(1.0)
        self._update_bottom_status()
        self._render_preview()

    def _update_bottom_status(self) -> None:
        if not self.source_path:
            self.lbl_status.setText("No image loaded")
            return
        ow, oh = self.orig_size
        if self.state.rotate_90 % 180 == 90:
            ow, oh = oh, ow
        ew = max(1, int(round(ow * self.state.crop_w)))
        eh = max(1, int(round(oh * self.state.crop_h)))
        self.lbl_status.setText(
            f"{Path(self.source_path).name}  |  Original: {self.orig_size[0]}×{self.orig_size[1]} px  |  Edited: {ew}×{eh} px"
        )

    def _update_swatch_selection(self) -> None:
        for mode, sw in self._swatches.items():
            sw.set_selected(mode == self.state.bg_mode)
        if self.state.bg_mode == "Custom":
            self._swatches["Custom"].set_custom_color(self.state.bg_color_rgb)

    def _push_undo(self) -> None:
        self._undo_stack.append(self.state.clone_without_mask())
        if len(self._undo_stack) > 20:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def _undo(self) -> None:
        if not self._undo_stack:
            return
        self._redo_stack.append(self.state.clone_without_mask())
        self.state = self._undo_stack.pop()
        self._sync_sliders_from_state()
        self._update_swatch_selection()
        self._update_bottom_status()
        self._render_preview()

    def _redo(self) -> None:
        if not self._redo_stack:
            return
        self._undo_stack.append(self.state.clone_without_mask())
        self.state = self._redo_stack.pop()
        self._sync_sliders_from_state()
        self._update_swatch_selection()
        self._update_bottom_status()
        self._render_preview()

    def _reset_all(self) -> None:
        if not self.proxy_rgb:
            return
        self._push_undo()
        self.state = BgEditorState()
        self._sync_sliders_from_state()
        self._update_swatch_selection()
        self._update_bottom_status()
        self._render_preview()

    def _sync_sliders_from_state(self) -> None:
        self._blocking = True
        self.sl_hair.set_value(self.state.hair_refinement)
        self.sl_smooth.set_value(self.state.edge_smoothing)
        self.sl_angle.set_value(int(round(self.state.straighten_deg)))
        self.sl_face_glow.set_value(int(self.state.face_glow))
        self.sl_bright.set_value(int(round(self.state.brightness)))
        self.sl_contrast.set_value(int(round(self.state.contrast)))
        self.sl_high.set_value(int(round(self.state.highlights)))
        self.sl_shad.set_value(int(round(self.state.shadows)))
        self.sl_sat.set_value(int(round(self.state.saturation)))
        self._blocking = False

    def _on_sliders_changed(self) -> None:
        if self._blocking or not self.proxy_rgb:
            return
        self.state.hair_refinement = self.sl_hair.value()
        self.state.edge_smoothing = self.sl_smooth.value()
        self.state.straighten_deg = float(self.sl_angle.value())
        self.state.face_glow = self.sl_face_glow.value()
        self.state.brightness = float(self.sl_bright.value())
        self.state.contrast = float(self.sl_contrast.value())
        self.state.highlights = float(self.sl_high.value())
        self.state.shadows = float(self.sl_shad.value())
        self.state.saturation = float(self.sl_sat.value())
        self._render_timer.start()

    def _set_bg(self, mode: str, rgb: tuple[int, int, int]) -> None:
        self.state.bg_mode = mode
        self.state.bg_color_rgb = rgb
        self._update_swatch_selection()
        if self.proxy_rgb:
            self._push_undo()
            self._render_preview()

    def _pick_custom_bg(self) -> None:
        col = QColorDialog.getColor(QColor(*self.state.bg_color_rgb), self, "Select Background Color")
        if col.isValid():
            self._set_bg("Custom", (col.red(), col.green(), col.blue()))

    def _set_tool(self, mode: str) -> None:
        self.canvas.tool_mode = mode
        self.canvas.show_crop_box = (mode == "crop")
        self.btn_tool_view.setChecked(mode == "view")
        self.btn_tool_erase.setChecked(mode == "erase")
        self.btn_tool_restore.setChecked(mode == "restore")
        self.canvas.update()

    def _on_brush_painted(self, x0: float, y0: float, x1: float, y1: float, is_erase: bool) -> None:
        if not self.proxy_rgb:
            return
        w, h = self.proxy_rgb.size
        if self.state.alpha_mask is None:
            self.state.alpha_mask = np.full((h, w), 255, dtype=np.uint8)
        mh, mw = self.state.alpha_mask.shape[:2]
        p0 = (int(round(x0 * mw)), int(round(y0 * mh)))
        p1 = (int(round(x1 * mw)), int(round(y1 * mh)))
        radius = max(2, int(round(self.sl_brush_sz.value() * 0.5 * (mw / max(1, self.canvas.width())))))
        cv2.line(self.state.alpha_mask, p0, p1, 0 if is_erase else 255, thickness=max(2, radius * 2))
        self._render_timer.start()

    def _start_crop(self, aspect: Optional[float]) -> None:
        if not self.proxy_rgb:
            return
        self.canvas.crop_aspect = aspect
        self.canvas.crop_rect_norm = [0.05, 0.05, 0.9, 0.9]
        self._set_tool("crop")

    def _apply_crop(self) -> None:
        if not self.proxy_rgb:
            return
        self._push_undo()
        r = self.canvas.crop_rect_norm
        self.state.crop_x, self.state.crop_y, self.state.crop_w, self.state.crop_h = r[0], r[1], r[2], r[3]
        self._set_tool("view")
        self._update_bottom_status()
        self._render_preview()

    def _reset_crop(self) -> None:
        if not self.proxy_rgb:
            return
        self._push_undo()
        self.state.crop_x, self.state.crop_y, self.state.crop_w, self.state.crop_h = 0.0, 0.0, 1.0, 1.0
        self.canvas.crop_rect_norm = [0.0, 0.0, 1.0, 1.0]
        self._set_tool("view")
        self._update_bottom_status()
        self._render_preview()

    def _rotate(self, delta: int) -> None:
        if not self.proxy_rgb:
            return
        self._push_undo()
        self.state.rotate_90 = (self.state.rotate_90 + delta) % 360
        self._update_bottom_status()
        self._render_preview()

    def _flip(self, fh: bool, fv: bool) -> None:
        if not self.proxy_rgb:
            return
        self._push_undo()
        if fh:
            self.state.flip_h = not self.state.flip_h
        if fv:
            self.state.flip_v = not self.state.flip_v
        self._render_preview()

    def _apply_auto_face_glow(self) -> None:
        if not self.proxy_rgb:
            QMessageBox.information(self, "No Image", "Please upload an image first.")
            return
        self._push_undo()
        self.state.face_glow = 45
        self._sync_sliders_from_state()
        self._render_preview()

    def _on_view_mode_changed(self, mode: str) -> None:
        self.canvas.view_mode = mode
        self.canvas.update()

    def _run_ai_remove_bg(self) -> None:
        if not self.proxy_rgb:
            QMessageBox.information(self, "No Image", "Please upload an image first.")
            return
        self._push_undo()
        self.btn_ai_remove.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.btn_cancel_task.setVisible(True)

        task = BackgroundTask(predict_foreground_mask, self.proxy_rgb)
        self._active_task = task

        def on_prog(cur: int, tot: int, msg: str) -> None:
            self.progress_bar.setMaximum(max(1, tot))
            self.progress_bar.setValue(cur)
            self.lbl_ai_info.setText(msg)

        def on_done(res) -> None:
            mask_u8, engine_name = res
            self.state.alpha_mask = mask_u8
            self.progress_bar.setVisible(False)
            self.btn_cancel_task.setVisible(False)
            self.btn_ai_remove.setEnabled(True)
            self.lbl_ai_info.setText(f"Done ({engine_name})")
            self._render_preview()

        def on_err(err: str) -> None:
            self.progress_bar.setVisible(False)
            self.btn_cancel_task.setVisible(False)
            self.btn_ai_remove.setEnabled(True)
            self.lbl_ai_info.setText(err)

        task.signals.progress.connect(on_prog)
        task.signals.finished.connect(on_done)
        task.signals.error.connect(on_err)
        self.thread_pool.start(task)

    def _cancel_ai_task(self) -> None:
        if self._active_task:
            self._active_task.cancel()

    def _render_preview(self) -> None:
        if not self.proxy_rgb:
            return
        edited = render_bg_editor_output(
            self.proxy_rgb,
            self.state,
            preserve_transparent=True,
            detected_faces=self._detected_faces,
            face_ref_size=self.proxy_rgb.size,
        )
        self.canvas.set_pixmaps(_pil_to_qpixmap_rgba(edited), _pil_to_qpixmap_rgba(self.proxy_rgb))

    def _render_full_resolution(self) -> Image.Image:
        assert self.source_path is not None
        full_rgb = load_oriented_rgb_image(self.source_path, max_dimension=None, convert_icc_to_srgb=True)
        full_state = self.state.clone_without_mask()
        if full_state.alpha_mask is not None:
            full_state.alpha_mask = cv2.resize(
                full_state.alpha_mask, full_rgb.size, interpolation=cv2.INTER_CUBIC
            )
        preserve_alpha = (full_state.bg_mode == "Transparent")
        return render_bg_editor_output(
            full_rgb,
            full_state,
            preserve_transparent=preserve_alpha,
            detected_faces=self._detected_faces,
            face_ref_size=self.proxy_rgb.size if self.proxy_rgb else full_rgb.size,
        )

    def _save_image_dialog(self) -> None:
        if not self.source_path:
            QMessageBox.information(self, "No Image", "Please upload an image first.")
            return
        filt = "PNG Image (*.png);;JPEG High Quality (*.jpg *.jpeg)"
        out, _ = QFileDialog.getSaveFileName(self, "Save Edited Image", "bg_removed.png", filt)
        if not out:
            return
        try:
            full_out = self._render_full_resolution()
            p = Path(out)
            if p.suffix.lower() in (".jpg", ".jpeg"):
                full_out.convert("RGB").save(p, format="JPEG", quality=98, subsampling=0)
            else:
                full_out.save(p, format="PNG", compress_level=3)
            QMessageBox.information(self, "Image Saved", f"Saved full-resolution image:\n{p}")
        except Exception as exc:
            QMessageBox.critical(self, "Save Error", str(exc))

    def _ok_and_import(self) -> None:
        if not self.source_path:
            QMessageBox.information(self, "No Image", "Please upload an image first.")
            return
        try:
            full_out = self._render_full_resolution()
            appdata = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
            imp_dir = Path(appdata) / "PhotoPrintPro" / "imports"
            imp_dir.mkdir(parents=True, exist_ok=True)
            stem = Path(self.source_path).stem
            target = imp_dir / f"{stem}_bg_edited_{int(time.time())}.png"
            full_out.convert("RGB").save(target, format="PNG", compress_level=1)
            self.imported_file_path = str(target)
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Import Error", str(exc))
