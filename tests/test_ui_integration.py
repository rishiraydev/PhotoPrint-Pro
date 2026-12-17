"""UI Integration Tests for PhotoPrint Pro 3-Panel Dashboard."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QWheelEvent

from app.core.print_engine import is_virtual_printer
from app.ui.advanced_dialog import AdvancedSettingsDialog
from app.ui.main_window import MainWindow
from app.ui.print_preview_dialog import PrintPreviewDialog


def test_main_window_3_panels_and_workflow(
    qapp, temp_db, sample_portrait_path: Path
) -> None:
    win = MainWindow(db=temp_db)
    assert win.left_panel is not None
    assert win.center_panel is not None
    assert win.right_panel is not None

    # Defaults requested by user
    assert win._theme == "light"
    assert win.config.cut_lines is False
    assert win.left_panel.chk_auto_fill.isChecked() is False
    assert win.left_panel.chk_border.isChecked() is True
    assert win.config.border.enabled is True
    assert win.config.border.color_rgb == (0, 0, 0)
    assert win.left_panel.spin_copies.value() == 6

    # 1.2x1.5 inch is the default preset
    assert win.config.photo_preset_name == "1.2×1.5 inch"
    assert abs(win.config.photo_width_mm - 30.48) < 1e-2
    assert abs(win.config.photo_height_mm - 38.10) < 1e-2

    # Load photo (default 6 copies)
    win.load_files([str(sample_portrait_path)])
    assert len(win.photos) == 1
    assert win.photos[0].copies == 6
    assert len(win.pages) >= 1
    assert len(win.pages[0].placements) == 6

    # Sheet zoom controls + Ctrl+Wheel zoom + normal Wheel pan
    assert win.center_panel.canvas.zoom_factor == 1.0
    ctrl_wheel = QWheelEvent(
        QPointF(150, 150),
        QPointF(150, 150),
        QPointF(0, 120).toPoint(),
        QPointF(0, 120).toPoint(),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    qapp.sendEvent(win.center_panel.canvas, ctrl_wheel)
    assert win.center_panel.canvas.zoom_factor > 1.0

    y_before = win.center_panel.canvas.pan_offset.y()
    plain_wheel = QWheelEvent(
        QPointF(150, 150),
        QPointF(150, 150),
        QPointF(0, 120).toPoint(),
        QPointF(0, 120).toPoint(),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    qapp.sendEvent(win.center_panel.canvas, plain_wheel)
    assert win.center_panel.canvas.pan_offset.y() > y_before

    win.center_panel.btn_zoom_fit.click()
    assert win.center_panel.canvas.zoom_factor == 1.0

    # PrintPreviewDialog instantiates cleanly
    ppd = PrintPreviewDialog(
        pages=win.pages,
        photos=win.photos,
        config=win.config,
        printers=[],
        selected_printer="",
        parent=win,
    )
    assert ppd.btn_print.text() == "Print"
    ppd.close()

    # Scroll wheel must NOT change spinbox numbers
    before_copies = win.left_panel.spin_copies.value()
    wheel_ev = QWheelEvent(
        QPointF(10, 10),
        QPointF(10, 10),
        QPointF(0, 120).toPoint(),
        QPointF(0, 120).toPoint(),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    qapp.sendEvent(win.left_panel.spin_copies, wheel_ev)
    assert win.left_panel.spin_copies.value() == before_copies

    # Virtual vs physical printer detection
    assert is_virtual_printer("Microsoft Print to PDF") is True
    assert is_virtual_printer("HP Smart Tank 580-590 series") is False

    # Unit switching preserves physical mm
    w_before = win.config.photo_width_mm
    h_before = win.config.photo_height_mm
    win.left_panel.combo_unit.setCurrentText("cm")
    assert abs(win.config.photo_width_mm - w_before) < 1e-4
    assert abs(win.config.photo_height_mm - h_before) < 1e-4
    win.left_panel.combo_unit.setCurrentText("mm")

    # Smart Auto + Undo/Redo
    win._run_smart_auto()
    assert win.photos[0].edit_params.smart_auto_applied is True
    win._undo()
    assert win.photos[0].edit_params.smart_auto_applied is False
    win._redo()
    assert win.photos[0].edit_params.smart_auto_applied is True

    # Theme Toggle
    win._toggle_theme()
    assert win._theme == "dark"
    win._toggle_theme()
    assert win._theme == "light"

    # Advanced Settings Dialog + Persistence across restarts
    adv = AdvancedSettingsDialog(
        db=temp_db,
        config=win.config,
        printers=[],
        selected_printer="",
        selected_paper_type="Glossy Photo Paper",
        actual_size=True,
        color_mode="Color",
        parent=win,
    )
    assert adv.tabs.count() == 3
    adv.sp_border_thick.setValue(1.5)
    adv._border_rgb = (255, 0, 0)
    adv._on_apply()
    win.close()

    # Reopen MainWindow with same SQLite DB -> border thickness & color must persist
    win2 = MainWindow(db=temp_db)
    assert abs(win2.config.border.thickness_mm - 1.5) < 1e-4
    assert win2.config.border.color_rgb == (255, 0, 0)
    win2.close()
