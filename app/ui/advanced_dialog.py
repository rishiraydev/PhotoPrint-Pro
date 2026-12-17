"""Advanced Settings, Printer Setup & Calibration Dialog."""

from __future__ import annotations

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import PAPER_TYPES, PRINTER_BRAND_PROFILES
from app.core.database import DatabaseManager
from app.core.models import CalibrationProfile, PrintLayoutConfig
from app.core.print_engine import PrinterCapabilities, generate_test_calibration_sheet


class AdvancedSettingsDialog(QDialog):
    """Houses technical layout, printer setup, ICC, and calibration controls."""

    def __init__(
        self,
        db: DatabaseManager,
        config: PrintLayoutConfig,
        printers: list[PrinterCapabilities],
        selected_printer: str,
        selected_paper_type: str,
        actual_size: bool,
        color_mode: str,
        initial_tab: int = 0,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.config = config
        self.printers = printers
        self.selected_printer = selected_printer
        self.selected_paper_type = selected_paper_type
        self.actual_size = actual_size
        self.color_mode = color_mode
        self._border_rgb = config.border.color_rgb

        self.setWindowTitle("Advanced Settings & Printer Calibration — PhotoPrint Pro")
        self.setMinimumWidth(540)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        self._build_layout_tab()
        self._build_printer_tab()
        self._build_calibration_tab()
        self.tabs.setCurrentIndex(initial_tab)
        root.addWidget(self.tabs, 1)

        btn_row = QHBoxLayout()
        self.btn_cancel = QPushButton("Cancel")
        self.btn_apply = QPushButton("Save && Apply")
        self.btn_apply.setObjectName("primaryBtn")
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_apply)
        root.addLayout(btn_row)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_apply.clicked.connect(self._on_apply)

    def _mk_spin(self, mn: float, mx: float, val: float, step: float = 0.5, dec: int = 1) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(mn, mx)
        sp.setSingleStep(step)
        sp.setDecimals(dec)
        sp.setValue(val)
        sp.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        return sp

    # ---- TAB 1: Layout, Margins & Borders ----
    def _build_layout_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        m_grp = QGroupBox("Sheet Margins, Spacing && Guides")
        mf = QFormLayout(m_grp)

        self.combo_orient = QComboBox()
        self.combo_orient.addItems(["Portrait", "Landscape"])
        self.combo_orient.setCurrentText(self.config.orientation)

        self.combo_layout_mode = QComboBox()
        self.combo_layout_mode.addItems(["Auto Fill Sheet", "Manual Copies", "Mixed Photo Sizes", "Manual Positioning"])
        self.combo_layout_mode.setCurrentText(self.config.layout_mode)

        self.sp_margin_lr = self._mk_spin(0, 50, self.config.margin_left_mm)
        self.sp_margin_tb = self._mk_spin(0, 50, self.config.margin_top_mm)
        self.sp_space_x = self._mk_spin(0, 50, self.config.spacing_x_mm)
        self.sp_space_y = self._mk_spin(0, 50, self.config.spacing_y_mm)

        self.chk_borderless = QCheckBox("Borderless Sheet (0 mm margins)")
        self.chk_borderless.setChecked(self.config.borderless)

        self.chk_crop_marks = QCheckBox("Show Corner Crop Marks")
        self.chk_crop_marks.setChecked(self.config.crop_marks)

        mf.addRow("Orientation:", self.combo_orient)
        mf.addRow("Layout Mode:", self.combo_layout_mode)
        mf.addRow("Left / Right Margin (mm):", self.sp_margin_lr)
        mf.addRow("Top / Bottom Margin (mm):", self.sp_margin_tb)
        mf.addRow("Horizontal Spacing (mm):", self.sp_space_x)
        mf.addRow("Vertical Spacing (mm):", self.sp_space_y)
        mf.addRow("", self.chk_borderless)
        mf.addRow("", self.chk_crop_marks)
        lay.addWidget(m_grp)

        b_grp = QGroupBox("Photo Border && Corners")
        bf = QFormLayout(b_grp)
        self.sp_border_thick = self._mk_spin(0.1, 10.0, self.config.border.thickness_mm, 0.1, 1)
        self.sp_corner_radius = self._mk_spin(0.0, 20.0, self.config.border.corner_radius_mm, 0.5, 1)

        c_row = QHBoxLayout()
        c_row.setSpacing(8)
        self.lbl_color_swatch = QLabel()
        self.lbl_color_swatch.setFixedSize(28, 24)
        self._update_swatch()
        self.btn_border_color = QPushButton("Choose Border Color...")
        self.btn_border_color.clicked.connect(self._pick_border_color)
        c_row.addWidget(self.lbl_color_swatch)
        c_row.addWidget(self.btn_border_color, 1)

        bf.addRow("Border Thickness (mm):", self.sp_border_thick)
        bf.addRow("Corner Radius (mm):", self.sp_corner_radius)
        bf.addRow("Border Color:", c_row)
        lay.addWidget(b_grp)

        lay.addStretch(1)
        self.tabs.addTab(tab, "Margins && Layout")

    # ---- TAB 2: Printer Setup ----
    def _build_printer_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        p_grp = QGroupBox("Windows Printer & Paper")
        pf = QFormLayout(p_grp)

        self.combo_printer = QComboBox()
        for pr in self.printers:
            self.combo_printer.addItem(pr.name)
        if self.selected_printer:
            idx = self.combo_printer.findText(self.selected_printer)
            if idx >= 0:
                self.combo_printer.setCurrentIndex(idx)

        self.combo_paper_type = QComboBox()
        self.combo_paper_type.addItems(list(PAPER_TYPES.keys()))
        self.combo_paper_type.setCurrentText(self.selected_paper_type)

        self.combo_color_mode = QComboBox()
        self.combo_color_mode.addItems(["Color", "Grayscale"])
        self.combo_color_mode.setCurrentText(self.color_mode)

        self.chk_actual_size = QCheckBox("Actual Size Printing (Disable Fit-to-Page scaling)")
        self.chk_actual_size.setChecked(self.actual_size)

        self.lbl_driver = QLabel("")
        self.lbl_driver.setWordWrap(True)
        self.lbl_driver.setObjectName("mutedLabel")
        self._update_driver_label()
        self.combo_printer.currentTextChanged.connect(lambda _: self._update_driver_label())

        pf.addRow("Printer:", self.combo_printer)
        pf.addRow("Paper Type:", self.combo_paper_type)
        pf.addRow("Color Mode:", self.combo_color_mode)
        pf.addRow("", self.chk_actual_size)
        pf.addRow("Driver Info:", self.lbl_driver)
        lay.addWidget(p_grp)

        lay.addStretch(1)
        self.tabs.addTab(tab, "Printer Setup")

    # ---- TAB 3: Calibration & ICC ----
    def _build_calibration_tab(self) -> None:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        cal = self.db.get_calibration(self.selected_printer or "Default", self.selected_paper_type) or CalibrationProfile(
            printer_name=self.selected_printer or "Default",
            paper_type=self.selected_paper_type,
        )

        c_grp = QGroupBox("Color Management & ICC Profile")
        cf = QFormLayout(c_grp)
        self.combo_brand = QComboBox()
        self.combo_brand.addItems(list(PRINTER_BRAND_PROFILES.keys()))
        self.combo_brand.setCurrentText(cal.brand_profile)

        self.btn_load_brand = QPushButton("Load Brand Defaults")
        self.btn_load_brand.clicked.connect(self._load_brand_defaults)
        b_row = QHBoxLayout()
        b_row.addWidget(self.combo_brand, 1)
        b_row.addWidget(self.btn_load_brand)

        self.combo_cm = QComboBox()
        self.combo_cm.addItems(["Application-Managed", "Printer-Managed"])
        self.combo_cm.setCurrentText(cal.color_management)

        icc_row = QHBoxLayout()
        self.edit_icc = QLineEdit(cal.icc_profile_path)
        self.edit_icc.setPlaceholderText("Optional .icc / .icm printer profile...")
        btn_icc = QPushButton("Browse...")
        btn_icc.clicked.connect(self._browse_icc)
        icc_row.addWidget(self.edit_icc, 1)
        icc_row.addWidget(btn_icc)

        cf.addRow("Brand Profile:", b_row)
        cf.addRow("Color Mgmt:", self.combo_cm)
        cf.addRow("Printer ICC:", icc_row)
        lay.addWidget(c_grp)

        adj_grp = QGroupBox("Print Calibration Compensation (Saved per Printer + Paper)")
        af = QFormLayout(adj_grp)
        self.sp_cal_bright = self._mk_spin(-50, 50, cal.brightness_comp, 1.0, 1)
        self.sp_cal_contrast = self._mk_spin(-50, 50, cal.contrast_comp, 1.0, 1)
        self.sp_cal_temp = self._mk_spin(-50, 50, cal.temp_comp, 1.0, 1)
        self.sp_cal_gamma = self._mk_spin(0.5, 2.0, cal.gamma_comp, 0.02, 2)
        self.sp_scale_x = self._mk_spin(0.90, 1.10, cal.scale_x, 0.002, 3)
        self.sp_scale_y = self._mk_spin(0.90, 1.10, cal.scale_y, 0.002, 3)

        af.addRow("Brightness Comp:", self.sp_cal_bright)
        af.addRow("Contrast Comp:", self.sp_cal_contrast)
        af.addRow("Temperature Comp:", self.sp_cal_temp)
        af.addRow("Gamma Comp:", self.sp_cal_gamma)
        af.addRow("Physical Scale X:", self.sp_scale_x)
        af.addRow("Physical Scale Y:", self.sp_scale_y)
        lay.addWidget(adj_grp)

        self.btn_test_sheet = QPushButton("Print Calibration Test Sheet (50×50 mm Ruler Check)")
        self.btn_test_sheet.clicked.connect(self._print_test_sheet)
        lay.addWidget(self.btn_test_sheet)

        lay.addStretch(1)
        self.tabs.addTab(tab, "Calibration && ICC")

    def _update_driver_label(self) -> None:
        name = self.combo_printer.currentText()
        cap = next((p for p in self.printers if p.name == name), None)
        if not cap:
            self.lbl_driver.setText("No printer selected.")
            return
        res = ", ".join(str(r) for r in cap.supported_resolutions[:4]) or "Driver Default"
        self.lbl_driver.setText(f"Supported DPI: {res} | Default: {'Yes' if cap.is_default else 'No'}")

    def _update_swatch(self) -> None:
        r, g, b = self._border_rgb
        self.lbl_color_swatch.setStyleSheet(
            f"background-color: rgb({r}, {g}, {b}); border: 1px solid #94A3B8; border-radius: 4px;"
        )

    def _pick_border_color(self) -> None:
        col = QColorDialog.getColor(QColor(*self._border_rgb), self, "Select Border Color")
        if col.isValid():
            self._border_rgb = (col.red(), col.green(), col.blue())
            self._update_swatch()

    def _browse_icc(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Select ICC Profile", "", "ICC Profiles (*.icc *.icm)")
        if p:
            self.edit_icc.setText(p)

    def _load_brand_defaults(self) -> None:
        b = PRINTER_BRAND_PROFILES.get(self.combo_brand.currentText(), {})
        pt = PAPER_TYPES.get(self.combo_paper_type.currentText(), {})
        self.sp_cal_bright.setValue(float(b.get("brightness_comp", 0.0)) + float(pt.get("brightness_comp", 0.0)))
        self.sp_cal_contrast.setValue(float(b.get("contrast_comp", 0.0)) + float(pt.get("contrast_comp", 0.0)))
        self.sp_cal_temp.setValue(float(b.get("temp_comp", 0.0)))
        self.sp_cal_gamma.setValue(float(b.get("gamma_comp", 1.0)))

    def _build_cal_profile(self) -> CalibrationProfile:
        return CalibrationProfile(
            printer_name=self.combo_printer.currentText() or "Default",
            brand_profile=self.combo_brand.currentText(),
            paper_type=self.combo_paper_type.currentText(),
            color_management=self.combo_cm.currentText(),
            icc_profile_path=self.edit_icc.text().strip(),
            brightness_comp=self.sp_cal_bright.value(),
            contrast_comp=self.sp_cal_contrast.value(),
            temp_comp=self.sp_cal_temp.value(),
            gamma_comp=self.sp_cal_gamma.value(),
            scale_x=self.sp_scale_x.value(),
            scale_y=self.sp_scale_y.value(),
        )

    def _print_test_sheet(self) -> None:
        pr_name = self.combo_printer.currentText()
        info = QPrinterInfo.printerInfo(pr_name)
        if info.isNull():
            QMessageBox.warning(self, "Printer Unavailable", f"Printer '{pr_name}' is not available.")
            return
        prof = self._build_cal_profile()
        sheet = generate_test_calibration_sheet(prof, ppi=300)
        rgb = sheet.convert("RGB")
        qimg = QImage(rgb.tobytes("raw", "RGB"), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy()
        printer = QPrinter(info, QPrinter.PrinterMode.HighResolution)
        printer.setFullPage(True)
        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.critical(self, "Print Failed", "Could not start calibration test print.")
            return
        try:
            painter.drawImage(printer.pageRect(QPrinter.Unit.DevicePixel), qimg)
        finally:
            painter.end()
        QMessageBox.information(self, "Test Sheet Sent", "Calibration test sheet sent to printer.")

    def _on_apply(self) -> None:
        self.config.orientation = self.combo_orient.currentText()
        self.config.layout_mode = self.combo_layout_mode.currentText()
        self.config.margin_left_mm = self.sp_margin_lr.value()
        self.config.margin_right_mm = self.sp_margin_lr.value()
        self.config.margin_top_mm = self.sp_margin_tb.value()
        self.config.margin_bottom_mm = self.sp_margin_tb.value()
        self.config.spacing_x_mm = self.sp_space_x.value()
        self.config.spacing_y_mm = self.sp_space_y.value()
        self.config.borderless = self.chk_borderless.isChecked()
        self.config.crop_marks = self.chk_crop_marks.isChecked()
        self.config.border.thickness_mm = self.sp_border_thick.value()
        self.config.border.corner_radius_mm = self.sp_corner_radius.value()
        self.config.border.color_rgb = self._border_rgb

        self.selected_printer = self.combo_printer.currentText()
        self.selected_paper_type = self.combo_paper_type.currentText()
        self.color_mode = self.combo_color_mode.currentText()
        self.actual_size = self.chk_actual_size.isChecked()

        self.db.save_calibration(self._build_cal_profile())

        # Persist layout & border settings so they survive app restart
        self.db.set_setting("adv_orientation", self.config.orientation)
        self.db.set_setting("adv_margin_lr", str(self.config.margin_left_mm))
        self.db.set_setting("adv_margin_tb", str(self.config.margin_top_mm))
        self.db.set_setting("adv_space_x", str(self.config.spacing_x_mm))
        self.db.set_setting("adv_space_y", str(self.config.spacing_y_mm))
        self.db.set_setting("adv_borderless", "1" if self.config.borderless else "0")
        self.db.set_setting("adv_crop_marks", "1" if self.config.crop_marks else "0")
        self.db.set_setting("adv_border_thickness", str(self.config.border.thickness_mm))
        self.db.set_setting("adv_corner_radius", str(self.config.border.corner_radius_mm))
        r, g, b = self.config.border.color_rgb
        self.db.set_setting("adv_border_color", f"{r},{g},{b}")

        self.accept()
