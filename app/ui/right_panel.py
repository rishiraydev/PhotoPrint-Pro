"""Compact Right Panel: Smart Auto Enhance, Essential Adjustments, Crop, Before/After, Reset."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.core.models import EditParams


def _divider() -> QFrame:
    f = QFrame()
    f.setObjectName("divider")
    f.setFrameShape(QFrame.Shape.HLine)
    return f


class CompactSlider(QWidget):
    """Clean, compact slider with numeric value and individual reset."""

    value_changed = Signal(int)

    def __init__(self, label: str, min_v: int, max_v: int, default_v: int = 0, tooltip: str = "", parent=None) -> None:
        super().__init__(parent)
        self.default_v = default_v
        self._blocking = False
        if tooltip:
            self.setToolTip(tooltip)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 2, 0, 2)
        root.setSpacing(2)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(label)
        self.spin = QSpinBox()
        self.spin.setRange(min_v, max_v)
        self.spin.setValue(default_v)
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setFixedWidth(48)
        btn_r = QPushButton("↺")
        btn_r.setObjectName("iconResetBtn")
        btn_r.setFixedSize(22, 22)
        btn_r.setToolTip(f"Reset {label}")

        top.addWidget(lbl, 1)
        top.addWidget(self.spin)
        top.addWidget(btn_r)
        root.addLayout(top)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(min_v, max_v)
        self.slider.setValue(default_v)
        root.addWidget(self.slider)

        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)
        btn_r.clicked.connect(self.reset)

    def _from_slider(self, v: int) -> None:
        if self._blocking:
            return
        self._blocking = True
        self.spin.setValue(v)
        self._blocking = False
        self.value_changed.emit(v)

    def _from_spin(self, v: int) -> None:
        if self._blocking:
            return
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
        self.set_value(self.default_v)
        self.value_changed.emit(self.default_v)


class RightPanel(QScrollArea):
    """Compact right panel with only essential editing controls."""

    smart_auto_requested = Signal()
    edit_params_changed = Signal()
    crop_requested = Signal()
    rotate_90_requested = Signal()
    before_after_toggled = Signal(bool)
    reset_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._blocking = False

        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFixedWidth(292)

        card = QWidget()
        card.setObjectName("sidePanel")
        card.setMaximumWidth(276)
        self.setWidget(card)

        root = QVBoxLayout(card)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(6)

        # Smart Auto Enhance
        lbl_hdr = QLabel("Quick Enhance")
        lbl_hdr.setObjectName("sectionTitle")
        root.addWidget(lbl_hdr)

        self.btn_smart_auto = QPushButton("Smart Auto Enhance")
        self.btn_smart_auto.setObjectName("softBlueBtn")
        self.btn_smart_auto.setToolTip("Conservative, natural print-safe enhancement preserving skin tone")
        root.addWidget(self.btn_smart_auto)

        self.lbl_auto_status = QLabel("Original photo untouched")
        self.lbl_auto_status.setObjectName("mutedLabel")
        self.lbl_auto_status.setWordWrap(True)
        root.addWidget(self.lbl_auto_status)

        root.addWidget(_divider())

        # Essential Sliders
        self.sl_brightness = CompactSlider("Brightness", -100, 100, 0)
        self.sl_contrast = CompactSlider("Contrast", -100, 100, 0)
        self.sl_shadow = CompactSlider(
            "Shadow Correction", 0, 100, 0,
            tooltip="Gently lifts dark shadows (and face shadows when a face is detected)",
        )
        self.sl_color_temp = CompactSlider("Color Balance (Warm/Cool)", -60, 60, 0)
        self.sl_sharpness = CompactSlider("Sharpness", 0, 100, 0)

        for sl in (
            self.sl_brightness,
            self.sl_contrast,
            self.sl_shadow,
            self.sl_color_temp,
            self.sl_sharpness,
        ):
            root.addWidget(sl)

        root.addWidget(_divider())

        # Crop & Transform
        lbl_crop = QLabel("Crop & Orientation")
        lbl_crop.setObjectName("sectionTitle")
        root.addWidget(lbl_crop)

        crop_row = QHBoxLayout()
        crop_row.setSpacing(6)
        self.btn_crop = QPushButton("Crop Photo...")
        self.btn_rotate = QPushButton("Rotate 90°")
        crop_row.addWidget(self.btn_crop, 1)
        crop_row.addWidget(self.btn_rotate, 1)
        root.addLayout(crop_row)

        root.addWidget(_divider())

        # Compare & Reset
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self.btn_before_after = QPushButton("Before / After")
        self.btn_before_after.setCheckable(True)
        self.btn_reset = QPushButton("Reset")
        act_row.addWidget(self.btn_before_after, 1)
        act_row.addWidget(self.btn_reset, 1)
        root.addLayout(act_row)

        root.addStretch(1)

        # Connect signals
        self.btn_smart_auto.clicked.connect(self.smart_auto_requested.emit)
        for sl in (
            self.sl_brightness,
            self.sl_contrast,
            self.sl_shadow,
            self.sl_color_temp,
            self.sl_sharpness,
        ):
            sl.value_changed.connect(self._on_slider_changed)

        self.btn_crop.clicked.connect(self.crop_requested.emit)
        self.btn_rotate.clicked.connect(self.rotate_90_requested.emit)
        self.btn_before_after.toggled.connect(self.before_after_toggled.emit)
        self.btn_reset.clicked.connect(self.reset_requested.emit)

    def _on_slider_changed(self) -> None:
        if not self._blocking:
            self.edit_params_changed.emit()

    def load_photo_state(self, params: EditParams, faces_count: int) -> None:
        self._blocking = True
        self.sl_brightness.set_value(int(round(params.brightness)))
        self.sl_contrast.set_value(int(round(params.contrast)))
        shadow_val = max(params.shadows, params.selective_face_lighting)
        self.sl_shadow.set_value(int(round(shadow_val)))
        self.sl_color_temp.set_value(int(round(params.temperature)))
        self.sl_sharpness.set_value(int(round(params.sharpness)))

        if params.smart_auto_applied:
            if faces_count > 0:
                self.lbl_auto_status.setText(f"Smart Auto applied ({faces_count} face detected)")
            else:
                self.lbl_auto_status.setText("Smart Auto applied (No face detected; safe general balance)")
        else:
            self.lbl_auto_status.setText(
                f"Faces detected: {faces_count}" if faces_count > 0 else "Original photo untouched"
            )
        self._blocking = False

    def collect_edit_params(self, target: EditParams, faces_count: int) -> None:
        target.preset_name = "Manual Pro"
        target.brightness = float(self.sl_brightness.value())
        target.contrast = float(self.sl_contrast.value())
        s_val = float(self.sl_shadow.value())
        target.shadows = s_val * 0.5
        target.selective_face_lighting = s_val * 0.65 if faces_count > 0 else 0.0
        target.temperature = float(self.sl_color_temp.value())
        target.sharpness = float(self.sl_sharpness.value())
