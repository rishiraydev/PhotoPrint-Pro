"""Compact Left Panel: Print Setup (Add Photos, Paper Size, Photo Size, Copies, Quality, Border)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config import (
    OUTPUT_PPI_MODES,
    PAPER_SIZES_MM,
    PHOTO_SIZE_PRESETS_MM,
    from_mm,
    to_mm,
)
from app.core.database import DatabaseManager
from app.core.models import PhotoItem, PrintLayoutConfig


def _divider() -> QFrame:
    f = QFrame()
    f.setObjectName("divider")
    f.setFrameShape(QFrame.Shape.HLine)
    return f


class LeftPanel(QScrollArea):
    """Compact left setup panel with zero horizontal scrolling."""

    upload_requested = Signal()
    remove_photo_requested = Signal()
    clear_photos_requested = Signal()
    photo_selected = Signal(int)
    layout_changed = Signal()
    copies_changed = Signal(int)
    output_ppi_changed = Signal(object)

    def __init__(self, db: DatabaseManager, config: PrintLayoutConfig, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.config = config
        self._block_signals = False

        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFixedWidth(292)

        card = QWidget()
        card.setObjectName("sidePanel")
        card.setMaximumWidth(276)
        self.setWidget(card)

        root = QVBoxLayout(card)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(5)

        # 1. Photos
        lbl_1 = QLabel("1. Add Photos")
        lbl_1.setObjectName("sectionTitle")
        root.addWidget(lbl_1)

        self.btn_upload = QPushButton("+ Add Photos")
        self.btn_upload.setObjectName("softBlueBtn")
        self.btn_upload.setToolTip("Upload single or multiple photos (Ctrl+O) or drag & drop")
        root.addWidget(self.btn_upload)

        self.photo_list = QListWidget()
        self.photo_list.setMaximumHeight(64)
        root.addWidget(self.photo_list)

        rem_row = QHBoxLayout()
        rem_row.setSpacing(6)
        self.btn_remove = QPushButton("Remove")
        self.btn_clear = QPushButton("Clear All")
        rem_row.addWidget(self.btn_remove)
        rem_row.addWidget(self.btn_clear)
        root.addLayout(rem_row)

        self.lbl_photo_meta = QLabel("No photo selected")
        self.lbl_photo_meta.setObjectName("mutedLabel")
        self.lbl_photo_meta.setWordWrap(True)
        root.addWidget(self.lbl_photo_meta)

        root.addWidget(_divider())

        # 2. Paper & Photo Size
        lbl_2 = QLabel("2. Paper & Photo Size")
        lbl_2.setObjectName("sectionTitle")
        root.addWidget(lbl_2)

        root.addWidget(QLabel("Paper Size"))
        self.combo_paper = QComboBox()
        self.combo_paper.addItems(list(PAPER_SIZES_MM.keys()))
        self.combo_paper.setCurrentText(self.config.paper_name)
        root.addWidget(self.combo_paper)

        # Custom Paper Size row (shown only when Paper == "Custom")
        self.custom_paper_widget = QWidget()
        cp_lay = QHBoxLayout(self.custom_paper_widget)
        cp_lay.setContentsMargins(0, 0, 0, 0)
        cp_lay.setSpacing(4)
        self.spin_paper_w = QDoubleSpinBox()
        self.spin_paper_w.setRange(20.0, 1200.0)
        self.spin_paper_w.setDecimals(1)
        self.spin_paper_w.setValue(self.config.paper_width_mm)
        self.spin_paper_h = QDoubleSpinBox()
        self.spin_paper_h.setRange(20.0, 1200.0)
        self.spin_paper_h.setDecimals(1)
        self.spin_paper_h.setValue(self.config.paper_height_mm)
        cp_lay.addWidget(self.spin_paper_w, 1)
        cp_lay.addWidget(QLabel("×"))
        cp_lay.addWidget(self.spin_paper_h, 1)
        cp_lay.addWidget(QLabel("mm"))
        self.custom_paper_widget.setVisible(self.config.paper_name == "Custom")
        root.addWidget(self.custom_paper_widget)

        root.addWidget(QLabel("Photo Size Preset"))
        self.combo_photo_preset = QComboBox()
        self.combo_photo_preset.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo_photo_preset.addItems(list(PHOTO_SIZE_PRESETS_MM.keys()))
        idx = self.combo_photo_preset.findText(self.config.photo_preset_name)
        if idx >= 0:
            self.combo_photo_preset.setCurrentIndex(idx)
        root.addWidget(self.combo_photo_preset)

        dim_lbl_row = QHBoxLayout()
        dim_lbl_row.addWidget(QLabel("Dimensions"))
        dim_lbl_row.addStretch(1)
        self.combo_unit = QComboBox()
        self.combo_unit.addItems(["mm", "cm", "inch"])
        self.combo_unit.setCurrentText(self.config.unit)
        self.combo_unit.setFixedWidth(68)
        dim_lbl_row.addWidget(self.combo_unit)
        root.addLayout(dim_lbl_row)

        dim_row = QHBoxLayout()
        dim_row.setSpacing(4)
        self.spin_photo_w = QDoubleSpinBox()
        self.spin_photo_w.setRange(0.2, 1000.0)
        self.spin_photo_w.setDecimals(2)
        self.spin_photo_w.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin_photo_w.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_photo_w.setMinimumWidth(68)
        self.spin_photo_h = QDoubleSpinBox()
        self.spin_photo_h.setRange(0.2, 1000.0)
        self.spin_photo_h.setDecimals(2)
        self.spin_photo_h.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin_photo_h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_photo_h.setMinimumWidth(68)
        dim_row.addWidget(self.spin_photo_w, 1)
        dim_row.addWidget(QLabel("×"))
        dim_row.addWidget(self.spin_photo_h, 1)
        root.addLayout(dim_row)

        root.addWidget(_divider())

        # 3. Copies, Quality & Guides
        lbl_3 = QLabel("3. Copies & Quality")
        lbl_3.setObjectName("sectionTitle")
        root.addWidget(lbl_3)

        self.chk_auto_fill = QCheckBox("Auto Fill Sheet")
        self.chk_auto_fill.setChecked(self.config.layout_mode == "Auto Fill Sheet")
        root.addWidget(self.chk_auto_fill)

        copies_row = QHBoxLayout()
        copies_row.addWidget(QLabel("Copies:"))
        self.spin_copies = QSpinBox()
        self.spin_copies.setRange(1, 500)
        self.spin_copies.setValue(6)
        self.spin_copies.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin_copies.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin_copies.setEnabled(not self.chk_auto_fill.isChecked())
        copies_row.addWidget(self.spin_copies, 1)
        root.addLayout(copies_row)

        root.addWidget(QLabel("Print Quality"))
        self.combo_ppi = QComboBox()
        for label, _ in OUTPUT_PPI_MODES:
            self.combo_ppi.addItem(label)
        self.combo_ppi.setCurrentIndex(1)  # 600 PPI Preferred
        root.addWidget(self.combo_ppi)

        self.chk_border = QCheckBox("Photo Border")
        self.chk_border.setChecked(self.config.border.enabled)
        root.addWidget(self.chk_border)

        self.chk_cut_lines = QCheckBox("Thin Cutting Guides")
        self.chk_cut_lines.setChecked(self.config.cut_lines)  # Default False
        root.addWidget(self.chk_cut_lines)

        root.addStretch(1)

        self._sync_photo_dim_spinboxes()
        self._connect_signals()

    def _sync_photo_dim_spinboxes(self) -> None:
        self._block_signals = True
        unit = self.config.unit
        self.spin_photo_w.setValue(round(from_mm(self.config.photo_width_mm, unit), 2))
        self.spin_photo_h.setValue(round(from_mm(self.config.photo_height_mm, unit), 2))
        self._block_signals = False

    def _connect_signals(self) -> None:
        self.btn_upload.clicked.connect(self.upload_requested.emit)
        self.btn_remove.clicked.connect(self.remove_photo_requested.emit)
        self.btn_clear.clicked.connect(self.clear_photos_requested.emit)
        self.photo_list.currentRowChanged.connect(self.photo_selected.emit)

        self.combo_paper.currentTextChanged.connect(self._on_paper_changed)
        self.spin_paper_w.valueChanged.connect(self._on_custom_paper_changed)
        self.spin_paper_h.valueChanged.connect(self._on_custom_paper_changed)

        self.combo_photo_preset.currentTextChanged.connect(self._on_photo_preset_changed)
        self.combo_unit.currentTextChanged.connect(self._on_unit_changed)
        self.spin_photo_w.valueChanged.connect(self._on_photo_dim_edited)
        self.spin_photo_h.valueChanged.connect(self._on_photo_dim_edited)

        self.chk_auto_fill.toggled.connect(self._on_auto_fill_toggled)
        self.spin_copies.valueChanged.connect(self._on_copies_changed)
        self.combo_ppi.currentIndexChanged.connect(self._on_ppi_changed)
        self.chk_border.toggled.connect(self._on_border_toggled)
        self.chk_cut_lines.toggled.connect(self._on_cut_lines_toggled)

    def refresh_photo_list(self, photos: list[PhotoItem], selected_idx: int) -> None:
        self._block_signals = True
        self.photo_list.blockSignals(True)
        self.photo_list.clear()
        for i, p in enumerate(photos):
            self.photo_list.addItem(QListWidgetItem(f"{i+1}. {p.file_name} (×{p.copies})"))
        if 0 <= selected_idx < len(photos):
            self.photo_list.setCurrentRow(selected_idx)
            p = photos[selected_idx]
            self.spin_copies.setValue(p.copies)
            self.lbl_photo_meta.setText(f"{p.orig_width}×{p.orig_height} px • {p.file_format}")
        else:
            self.lbl_photo_meta.setText("No photo selected")
        self.photo_list.blockSignals(False)
        self._block_signals = False

    def _on_paper_changed(self, name: str) -> None:
        if self._block_signals:
            return
        self.config.paper_name = name
        self.custom_paper_widget.setVisible(name == "Custom")
        if name in PAPER_SIZES_MM and name != "Custom":
            w, h = PAPER_SIZES_MM[name]
            self._block_signals = True
            self.spin_paper_w.setValue(w)
            self.spin_paper_h.setValue(h)
            self._block_signals = False
            self.config.paper_width_mm = w
            self.config.paper_height_mm = h
        self.layout_changed.emit()

    def _on_custom_paper_changed(self) -> None:
        if self._block_signals:
            return
        self.config.paper_width_mm = self.spin_paper_w.value()
        self.config.paper_height_mm = self.spin_paper_h.value()
        self.layout_changed.emit()

    def _on_photo_preset_changed(self, name: str) -> None:
        if self._block_signals:
            return
        self.config.photo_preset_name = name
        if name in PHOTO_SIZE_PRESETS_MM and name != "Custom":
            w_mm, h_mm = PHOTO_SIZE_PRESETS_MM[name]
            self.config.photo_width_mm = w_mm
            self.config.photo_height_mm = h_mm
            self._sync_photo_dim_spinboxes()
        self.layout_changed.emit()

    def _on_unit_changed(self, unit: str) -> None:
        if self._block_signals:
            return
        # Convert displayed numbers only; physical mm dimensions stay identical
        self.config.unit = unit
        self._sync_photo_dim_spinboxes()

    def _on_photo_dim_edited(self) -> None:
        if self._block_signals:
            return
        self.config.photo_width_mm = max(2.0, to_mm(self.spin_photo_w.value(), self.config.unit))
        self.config.photo_height_mm = max(2.0, to_mm(self.spin_photo_h.value(), self.config.unit))
        self._block_signals = True
        self.combo_photo_preset.setCurrentText("Custom")
        self._block_signals = False
        self.config.photo_preset_name = "Custom"
        self.layout_changed.emit()

    def _on_auto_fill_toggled(self, checked: bool) -> None:
        if self._block_signals:
            return
        self.spin_copies.setEnabled(not checked)
        self.config.layout_mode = "Auto Fill Sheet" if checked else "Manual Copies"
        self.layout_changed.emit()

    def _on_copies_changed(self, val: int) -> None:
        if not self._block_signals:
            self.copies_changed.emit(val)

    def _on_ppi_changed(self, idx: int) -> None:
        if 0 <= idx < len(OUTPUT_PPI_MODES):
            self.output_ppi_changed.emit(OUTPUT_PPI_MODES[idx][1])

    def _on_border_toggled(self, checked: bool) -> None:
        if not self._block_signals:
            self.config.border.enabled = checked
            self.layout_changed.emit()

    def _on_cut_lines_toggled(self, checked: bool) -> None:
        if not self._block_signals:
            self.config.cut_lines = checked
            self.layout_changed.emit()
