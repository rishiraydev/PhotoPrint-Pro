"""Clean, high-contrast Light & Dark QSS themes for PhotoPrint Pro."""

from __future__ import annotations

import sys
from pathlib import Path


def _check_svg_url() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        p = Path(sys._MEIPASS) / "assets" / "check.svg"
    else:
        p = Path(__file__).resolve().parents[2] / "assets" / "check.svg"
    return p.as_posix()

LIGHT_QSS = """
QMainWindow, QDialog, QMessageBox {
    background-color: #F3F5F8;
    color: #0F172A;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 9.5pt;
}
QWidget {
    color: #0F172A;
    font-family: "Segoe UI", Arial, sans-serif;
}
QWidget#topHeader {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2E8F0;
}
QWidget#sidePanel {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
}
QWidget#bottomBar {
    background-color: #FFFFFF;
    border-top: 1px solid #E2E8F0;
}
QLabel#sectionTitle {
    color: #0F172A;
    font-size: 9.5pt;
    font-weight: 600;
    padding-top: 4px;
    padding-bottom: 2px;
}
QLabel#mutedLabel {
    color: #64748B;
    font-size: 8.5pt;
}
QFrame#divider {
    background-color: #E2E8F0;
    max-height: 1px;
    min-height: 1px;
}
QPushButton {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
}
QPushButton:pressed {
    background-color: #E2E8F0;
}
QPushButton:checked {
    background-color: #EFF6FF;
    color: #1D4ED8;
    border-color: #2563EB;
}
QPushButton#primaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#primaryBtn:pressed {
    background-color: #1E40AF;
}
QPushButton#softBlueBtn {
    background-color: #EFF6FF;
    color: #1D4ED8;
    border: 1px solid #BFDBFE;
    font-weight: 600;
}
QPushButton#softBlueBtn:hover {
    background-color: #DBEAFE;
    border-color: #93C5FD;
}
QPushButton#iconResetBtn {
    background-color: transparent;
    color: #64748B;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 2px;
    min-height: 18px;
}
QPushButton#iconResetBtn:hover {
    background-color: #F1F5F9;
    color: #0F172A;
    border-color: #CBD5E1;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 4px 8px;
    min-height: 22px;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
    border-color: #2563EB;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    selection-background-color: #EFF6FF;
    selection-color: #1D4ED8;
    outline: none;
}
QCheckBox {
    spacing: 8px;
    color: #0F172A;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #94A3B8;
    border-radius: 4px;
    background-color: #FFFFFF;
}
QCheckBox::indicator:checked {
    background-color: #2563EB;
    border-color: #2563EB;
}
QListWidget {
    background-color: #F8FAFC;
    color: #0F172A;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    padding: 2px;
    outline: none;
}
QListWidget::item {
    padding: 5px 6px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #EFF6FF;
    color: #1D4ED8;
    font-weight: 600;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #CBD5E1;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #2563EB;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #FFFFFF;
    border: 2px solid #2563EB;
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #EFF6FF;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #CBD5E1;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QGroupBox {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
    color: #1D4ED8;
}
QTabWidget::pane {
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    background-color: #FFFFFF;
}
QTabBar::tab {
    background: #E2E8F0;
    color: #475569;
    padding: 7px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background: #FFFFFF;
    color: #1D4ED8;
    font-weight: 600;
}
"""

DARK_QSS = """
QMainWindow, QDialog, QMessageBox {
    background-color: #0F172A;
    color: #F1F5F9;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 9.5pt;
}
QWidget {
    color: #F1F5F9;
    font-family: "Segoe UI", Arial, sans-serif;
}
QWidget#topHeader {
    background-color: #1E293B;
    border-bottom: 1px solid #334155;
}
QWidget#sidePanel {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
}
QWidget#bottomBar {
    background-color: #1E293B;
    border-top: 1px solid #334155;
}
QLabel#sectionTitle {
    color: #F8FAFC;
    font-size: 9.5pt;
    font-weight: 600;
    padding-top: 4px;
    padding-bottom: 2px;
}
QLabel#mutedLabel {
    color: #94A3B8;
    font-size: 8.5pt;
}
QFrame#divider {
    background-color: #334155;
    max-height: 1px;
    min-height: 1px;
}
QPushButton {
    background-color: #1E293B;
    color: #F1F5F9;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 500;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #334155;
    border-color: #60A5FA;
}
QPushButton:pressed {
    background-color: #0F172A;
}
QPushButton:checked {
    background-color: #1E3A8A;
    color: #DBEAFE;
    border-color: #3B82F6;
}
QPushButton#primaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#softBlueBtn {
    background-color: #1E3A8A;
    color: #DBEAFE;
    border: 1px solid #3B82F6;
    font-weight: 600;
}
QPushButton#softBlueBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#iconResetBtn {
    background-color: transparent;
    color: #94A3B8;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 2px;
    min-height: 18px;
}
QPushButton#iconResetBtn:hover {
    background-color: #334155;
    color: #F8FAFC;
    border-color: #475569;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 4px 8px;
    min-height: 22px;
    selection-background-color: #3B82F6;
    selection-color: #FFFFFF;
}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
    border-color: #60A5FA;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #475569;
    selection-background-color: #1E3A8A;
    selection-color: #FFFFFF;
    outline: none;
}
QCheckBox {
    spacing: 8px;
    color: #F1F5F9;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #64748B;
    border-radius: 4px;
    background-color: #0F172A;
}
QCheckBox::indicator:checked {
    background-color: #3B82F6;
    border-color: #3B82F6;
}
QListWidget {
    background-color: #0F172A;
    color: #F1F5F9;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 2px;
    outline: none;
}
QListWidget::item {
    padding: 5px 6px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #1E3A8A;
    color: #FFFFFF;
    font-weight: 600;
}
QSlider::groove:horizontal {
    height: 4px;
    background: #334155;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #3B82F6;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #F8FAFC;
    border: 2px solid #3B82F6;
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background: #DBEAFE;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 7px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #475569;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #64748B;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QGroupBox {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
    color: #60A5FA;
}
QTabWidget::pane {
    border: 1px solid #334155;
    border-radius: 6px;
    background-color: #1E293B;
}
QTabBar::tab {
    background: #0F172A;
    color: #94A3B8;
    padding: 7px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background: #1E293B;
    color: #60A5FA;
    font-weight: 600;
}
"""


def get_stylesheet(theme: str) -> str:
    base = DARK_QSS if theme.lower() == "dark" else LIGHT_QSS
    check_url = _check_svg_url()
    return base.replace(
        "QCheckBox::indicator:checked {",
        f"QCheckBox::indicator:checked {{\n    image: url({check_url});",
    )
