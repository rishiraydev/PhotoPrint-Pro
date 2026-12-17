"""Printer Calibration System Dialog: Brand profiles, Paper types, ICC import, Test Print, SQLite Save."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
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
    QVBoxLayout,
)

from app.config import PAPER_TYPES, PRINTER_BRAND_PROFILES
from app.core.database import DatabaseManager
from app.core.models import CalibrationProfile
from app.core.print_engine import generate_test_calibration_sheet


class CalibrationDialog(QDialog):
    """Configure, test-print, and persist printer + paper calibration profiles."""

    def __init__(
        self,
        db: DatabaseManager,
        printer_name: str,
        paper_type: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.printer_name = printer_name or "Default"
        self.paper_type = paper_type or "Glossy Photo Paper"
        self.setWindowTitle("Printer Calibration & Color Management - PhotoPrint Pro")
        self.setMinimumWidth(520)

        self.profile = self.db.get_calibration(self.printer_name, self.paper_type) or CalibrationProfile(
            printer_name=self.printer_name,
            paper_type=self.paper_type,
        )

        root = QVBoxLayout(self)

        # Header
        hdr = QLabel(
            f"<b>Printer:</b> {self.printer_name} &nbsp;|&nbsp; <b>Paper:</b> {self.paper_type}<br>"
            "<span style='color:#64748B; font-size:8.5pt;'>"
            "Calibration settings are saved per printer + paper combination in local SQLite."
            "</span>"
        )
        hdr.setWordWrap(True)
        root.addWidget(hdr)

        # Brand & Color Management
        cm_grp = QGroupBox("Color Management & Brand Baseline")
        cm_form = QFormLayout(cm_grp)

        self.combo_brand = QComboBox()
        self.combo_brand.addItems(list(PRINTER_BRAND_PROFILES.keys()))
        self.combo_brand.setCurrentText(self.profile.brand_profile)

        self.btn_apply_brand = QPushButton("Load Brand + Paper Defaults")
        b_row = QHBoxLayout()
        b_row.addWidget(self.combo_brand, 1)
        b_row.addWidget(self.btn_apply_brand)

        self.combo_cm = QComboBox()
        self.combo_cm.addItems(["Application-Managed", "Printer-Managed"])
        self.combo_cm.setCurrentText(self.profile.color_management)
        self.combo_cm.setToolTip(
            "Application-Managed: PhotoPrint Pro applies calibration & ICC profile (disable color correction in printer driver to avoid double correction).\n"
            "Printer-Managed: Printer driver handles color correction; PhotoPrint Pro sends sRGB."
        )

        icc_row = QHBoxLayout()
        self.edit_icc = QLineEdit(self.profile.icc_profile_path)
        self.edit_icc.setPlaceholderText("Optional .icc / .icm printer profile path...")
        self.btn_browse_icc = QPushButton("Browse ICC...")
        icc_row.addWidget(self.edit_icc, 1)
        icc_row.addWidget(self.btn_browse_icc)

        cm_form.addRow("Brand Profile:", b_row)
        cm_form.addRow("Color Mgmt:", self.combo_cm)
        cm_form.addRow("Printer ICC:", icc_row)
        root.addWidget(cm_grp)

        # Tone & Color Compensation
        adj_grp = QGroupBox("Print Brightness, Color Cast & Physical Scale Compensation")
        adj_form = QFormLayout(adj_grp)

        self.sp_bright = self._mk_spin(-50, 50, self.profile.brightness_comp, 1.0, 1)
        self.sp_contrast = self._mk_spin(-50, 50, self.profile.contrast_comp, 1.0, 1)
        self.sp_sat = self._mk_spin(-50, 50, self.profile.saturation_comp, 1.0, 1)
        self.sp_temp = self._mk_spin(-50, 50, self.profile.temp_comp, 1.0, 1)
        self.sp_tint = self._mk_spin(-50, 50, self.profile.tint_comp, 1.0, 1)
        self.sp_gamma = self._mk_spin(0.5, 2.0, self.profile.gamma_comp, 0.02, 2)
        self.sp_scale_x = self._mk_spin(0.90, 1.10, self.profile.scale_x, 0.002, 3)
        self.sp_scale_y = self._mk_spin(0.90, 1.10, self.profile.scale_y, 0.002, 3)
        self.sp_off_x = self._mk_spin(-15.0, 15.0, self.profile.offset_x_mm, 0.5, 1)
        self.sp_off_y = self._mk_spin(-15.0, 15.0, self.profile.offset_y_mm, 0.5, 1)

        adj_form.addRow("Brightness Comp:", self.sp_bright)
        adj_form.addRow("Contrast Comp:", self.sp_contrast)
        adj_form.addRow("Saturation Comp:", self.sp_sat)
        adj_form.addRow("Temperature Comp:", self.sp_temp)
        adj_form.addRow("Tint Comp:", self.sp_tint)
        adj_form.addRow("Gamma Comp:", self.sp_gamma)
        adj_form.addRow("Physical Scale X:", self.sp_scale_x)
        adj_form.addRow("Physical Scale Y:", self.sp_scale_y)
        adj_form.addRow("Offset X (mm):", self.sp_off_x)
        adj_form.addRow("Offset Y (mm):", self.sp_off_y)
        root.addWidget(adj_grp)

        # Disclaimer
        note = QLabel(
            "Note: Without a hardware-calibrated monitor and printer ICC profile, screen colors and physical print output cannot be guaranteed to match identically. Use the Test Print Sheet to fine-tune."
        )
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 8pt; color: #64748B;")
        root.addWidget(note)

        # Actions
        btn_row = QHBoxLayout()
        self.btn_test_print = QPushButton("Print Calibration Test Sheet")
        self.btn_save = QPushButton("Save Calibration")
        self.btn_save.setObjectName("primaryBtn")
        self.btn_cancel = QPushButton("Cancel")
        btn_row.addWidget(self.btn_test_print)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

        self.btn_apply_brand.clicked.connect(self._load_brand_defaults)
        self.btn_browse_icc.clicked.connect(self._browse_icc)
        self.btn_test_print.clicked.connect(self._print_test_sheet)
        self.btn_save.clicked.connect(self._save_and_close)
        self.btn_cancel.clicked.connect(self.reject)

    def _mk_spin(self, mn: float, mx: float, val: float, step: float, dec: int) -> QDoubleSpinBox:
        sp = QDoubleSpinBox()
        sp.setRange(mn, mx)
        sp.setSingleStep(step)
        sp.setDecimals(dec)
        sp.setValue(val)
        return sp

    def _load_brand_defaults(self) -> None:
        brand = self.combo_brand.currentText()
        b_data = PRINTER_BRAND_PROFILES.get(brand, {})
        p_data = PAPER_TYPES.get(self.paper_type, {})
        self.sp_bright.setValue(float(b_data.get("brightness_comp", 0.0)) + float(p_data.get("brightness_comp", 0.0)))
        self.sp_contrast.setValue(float(b_data.get("contrast_comp", 0.0)) + float(p_data.get("contrast_comp", 0.0)))
        self.sp_sat.setValue(float(p_data.get("saturation_comp", 0.0)))
        self.sp_temp.setValue(float(b_data.get("temp_comp", 0.0)))
        self.sp_tint.setValue(float(b_data.get("tint_comp", 0.0)))
        self.sp_gamma.setValue(float(b_data.get("gamma_comp", 1.0)))

    def _browse_icc(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Printer ICC Profile", "", "ICC Profiles (*.icc *.icm)"
        )
        if path:
            self.edit_icc.setText(path)

    def _collect_profile(self) -> CalibrationProfile:
        return CalibrationProfile(
            printer_name=self.printer_name,
            brand_profile=self.combo_brand.currentText(),
            paper_type=self.paper_type,
            color_management=self.combo_cm.currentText(),
            icc_profile_path=self.edit_icc.text().strip(),
            brightness_comp=self.sp_bright.value(),
            contrast_comp=self.sp_contrast.value(),
            saturation_comp=self.sp_sat.value(),
            temp_comp=self.sp_temp.value(),
            tint_comp=self.sp_tint.value(),
            gamma_comp=self.sp_gamma.value(),
            scale_x=self.sp_scale_x.value(),
            scale_y=self.sp_scale_y.value(),
            offset_x_mm=self.sp_off_x.value(),
            offset_y_mm=self.sp_off_y.value(),
        )

    def _print_test_sheet(self) -> None:
        prof = self._collect_profile()
        info = QPrinterInfo.printerInfo(self.printer_name)
        if info.isNull():
            QMessageBox.warning(
                self, "Printer Unavailable", f"Printer '{self.printer_name}' is not available."
            )
            return

        sheet = generate_test_calibration_sheet(prof, ppi=300)
        rgb = sheet.convert("RGB")
        qimg = QImage(rgb.tobytes("raw", "RGB"), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy()

        printer = QPrinter(info, QPrinter.PrinterMode.HighResolution)
        printer.setFullPage(True)
        painter = QPainter()
        if not painter.begin(printer):
            QMessageBox.critical(self, "Print Failed", "Could not start test print job.")
            return
        try:
            painter.drawImage(printer.pageRect(QPrinter.Unit.DevicePixel), qimg)
        finally:
            painter.end()
        QMessageBox.information(
            self,
            "Test Sheet Sent",
            "Calibration test sheet sent to printer. Measure the 50×50 mm box with a ruler and inspect skin tones.",
        )

    def _save_and_close(self) -> None:
        self.profile = self._collect_profile()
        self.db.save_calibration(self.profile)
        self.accept()
