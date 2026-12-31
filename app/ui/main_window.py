"""Main Window: Clean 3-Part Dashboard + Top Header + Fixed Bottom Action Bar."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PIL import Image
from PySide6.QtCore import QEvent, QObject, QThreadPool, QTimer, Qt
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app import __app_name__, __version__
from app.config import SUPPORTED_IMAGE_FILTER
from app.core.color_engine import apply_edit_params, get_preset_params
from app.core.database import DatabaseManager
from app.core.export_engine import export_pages
from app.core.face_bg import apply_border_and_corners, apply_geometry_and_crop, detect_faces
from app.core.image_io import (
    ImageLoadError,
    compute_effective_ppi,
    inspect_and_load_metadata,
    load_oriented_rgb_image,
)
from app.core.layout_engine import generate_layout
from app.core.models import (
    CalibrationProfile,
    CropGeometry,
    EditParams,
    PhotoItem,
    PrintLayoutConfig,
    SheetPage,
)
from app.core.print_engine import (
    PrinterCapabilities,
    is_virtual_printer,
    list_system_printers,
)
from app.core.smart_auto import (
    analyze_and_compute_smart_auto,
    apply_selective_face_lighting,
)
from app.core.workers import BackgroundTask
from app.ui.advanced_dialog import AdvancedSettingsDialog
from app.ui.bg_remover_dialog import BgRemoverDialog
from app.ui.center_preview import CenterPreviewPanel, pil_to_qpixmap
from app.ui.crop_dialog import CropDialog
from app.ui.left_panel import LeftPanel
from app.ui.print_preview_dialog import PrintPreviewDialog
from app.ui.right_panel import RightPanel
from app.ui.theme import get_stylesheet


def _resource_path(rel: str) -> Path:
    import sys

    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / rel
    return Path(__file__).resolve().parents[2] / rel


class _NoWheelFilter(QObject):
    """Prevents mouse scroll wheel from accidentally changing spinboxes, combos, or sliders."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel and isinstance(
            obj, (QAbstractSpinBox, QComboBox, QSlider)
        ):
            event.ignore()
            return True
        return super().eventFilter(obj, event)


class MainWindow(QMainWindow):
    """PhotoPrint Pro clean 3-step studio window: Add Photo -> Select Size -> Print Now."""

    def __init__(self, db: Optional[DatabaseManager] = None) -> None:
        super().__init__()
        self.db = db or DatabaseManager()
        self.thread_pool = QThreadPool.globalInstance()

        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.resize(1320, 820)
        self.setMinimumSize(1024, 680)

        icon_path = _resource_path("assets/icon.ico")
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))

        # State
        self.photos: list[PhotoItem] = []
        self.selected_idx: int = -1
        self.config = PrintLayoutConfig()
        self._load_persisted_layout_settings()
        self.pages: list[SheetPage] = []
        self.current_page_idx: int = 0
        self.manual_overrides: dict[str, tuple[float, float]] = {}

        # Printer state: prefer a real physical printer over virtual PDF/XPS drivers
        self._printers: list[PrinterCapabilities] = list_system_printers()
        saved_pr = self.db.get_setting("last_printer", "")
        if saved_pr and not is_virtual_printer(saved_pr) and any(p.name == saved_pr for p in self._printers):
            self.selected_printer = saved_pr
        else:
            physical = [p.name for p in self._printers if not is_virtual_printer(p.name)]
            default_phys = next((p.name for p in self._printers if p.is_default and not is_virtual_printer(p.name)), "")
            self.selected_printer = default_phys or (physical[0] if physical else "")

        self.selected_paper_type = self.db.get_setting("last_paper_type", "Glossy Photo Paper")
        self.color_mode = "Color"
        self.actual_size = True
        self._active_tasks: list[BackgroundTask] = []

        # Install global NoWheelFilter on QApplication so scroll wheel never changes numbers
        app = QApplication.instance()
        if app and not getattr(app, "_no_wheel_filter", None):
            self._wheel_filter = _NoWheelFilter(app)
            app.installEventFilter(self._wheel_filter)
            app._no_wheel_filter = self._wheel_filter  # type: ignore[attr-defined]

        # Caches
        self._proxy_originals: dict[str, Image.Image] = {}
        self._enhanced_pixmaps: dict[str, QPixmap] = {}
        self._original_pixmaps: dict[str, QPixmap] = {}
        self._undo_stacks: dict[str, list[tuple[EditParams, CropGeometry]]] = {}
        self._redo_stacks: dict[str, list[tuple[EditParams, CropGeometry]]] = {}

        # Default theme is clean Light Mode
        self._theme = self.db.get_setting("theme", "light")

        # Build Clean Layout: Top Header + 3-Panel Body + Fixed Bottom Action Bar
        central = QWidget()
        self.setCentralWidget(central)
        main_vbox = QVBoxLayout(central)
        main_vbox.setContentsMargins(0, 0, 0, 0)
        main_vbox.setSpacing(0)

        main_vbox.addWidget(self._build_top_header())

        body = QWidget()
        body_hbox = QHBoxLayout(body)
        body_hbox.setContentsMargins(10, 10, 10, 10)
        body_hbox.setSpacing(10)

        self.left_panel = LeftPanel(self.db, self.config)
        self.center_panel = CenterPreviewPanel()
        self.right_panel = RightPanel()

        body_hbox.addWidget(self.left_panel)
        body_hbox.addWidget(self.center_panel, 1)
        body_hbox.addWidget(self.right_panel)
        main_vbox.addWidget(body, 1)

        main_vbox.addWidget(self._build_bottom_bar())

        self._apply_theme(self._theme)
        self._setup_shortcuts()

        # Debounce timer for live sliders
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(40)
        self._preview_timer.timeout.connect(self._render_selected_preview)

        self._connect_signals()
        self._recompute_layout_and_preview()

    def _load_persisted_layout_settings(self) -> None:
        """Restore saved Advanced Settings (border thickness, color, margins, spacing) from SQLite."""
        def _f(key: str, default: float) -> float:
            raw = self.db.get_setting(key, "")
            try:
                return float(raw) if raw != "" else default
            except ValueError:
                return default

        orient = self.db.get_setting("adv_orientation", "")
        if orient in ("Portrait", "Landscape"):
            self.config.orientation = orient
        mlr = _f("adv_margin_lr", self.config.margin_left_mm)
        mtb = _f("adv_margin_tb", self.config.margin_top_mm)
        self.config.margin_left_mm = mlr
        self.config.margin_right_mm = mlr
        self.config.margin_top_mm = mtb
        self.config.margin_bottom_mm = mtb
        self.config.spacing_x_mm = _f("adv_space_x", self.config.spacing_x_mm)
        self.config.spacing_y_mm = _f("adv_space_y", self.config.spacing_y_mm)
        if self.db.get_setting("adv_borderless", "") in ("0", "1"):
            self.config.borderless = self.db.get_setting("adv_borderless") == "1"
        if self.db.get_setting("adv_crop_marks", "") in ("0", "1"):
            self.config.crop_marks = self.db.get_setting("adv_crop_marks") == "1"
        self.config.border.thickness_mm = _f("adv_border_thickness", self.config.border.thickness_mm)
        self.config.border.corner_radius_mm = _f("adv_corner_radius", self.config.border.corner_radius_mm)
        col_str = self.db.get_setting("adv_border_color", "")
        if col_str:
            parts = col_str.split(",")
            if len(parts) == 3:
                try:
                    self.config.border.color_rgb = (int(parts[0]), int(parts[1]), int(parts[2]))
                except ValueError:
                    pass

    def _build_top_header(self) -> QWidget:
        hdr = QWidget()
        hdr.setObjectName("topHeader")
        hdr.setFixedHeight(48)
        lay = QHBoxLayout(hdr)
        lay.setContentsMargins(14, 6, 14, 6)
        lay.setSpacing(10)

        logo_lbl = QLabel()
        logo_path = _resource_path("assets/logo.png")
        if logo_path.is_file():
            pix = QPixmap(str(logo_path)).scaled(
                28, 28, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            logo_lbl.setPixmap(pix)

        title_lbl = QLabel(f"<b>{__app_name__}</b>")
        title_lbl.setStyleSheet("font-size: 11pt;")

        sub_lbl = QLabel("Add Photo  •  Select Size  •  Print Now")
        sub_lbl.setObjectName("mutedLabel")

        self.btn_bg_remover = QPushButton("Image Background Remover")
        self.btn_bg_remover.setObjectName("softBlueBtn")
        self.btn_bg_remover.setToolTip("Open independent AI Background Remover & Photo Editor")

        self.btn_undo = QPushButton("Undo")
        self.btn_redo = QPushButton("Redo")
        self.btn_advanced = QPushButton("Advanced Settings...")
        self.btn_theme = QPushButton("Dark Mode")
        self.btn_theme.setToolTip("Switch between Light Mode and Dark Mode (Ctrl+T)")

        lay.addWidget(logo_lbl)
        lay.addWidget(title_lbl)
        lay.addWidget(sub_lbl)
        lay.addStretch(1)
        lay.addWidget(self.btn_bg_remover)
        lay.addStretch(1)
        lay.addWidget(self.btn_undo)
        lay.addWidget(self.btn_redo)
        lay.addWidget(self.btn_advanced)
        lay.addWidget(self.btn_theme)
        return hdr

    def _build_bottom_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("bottomBar")
        bar.setFixedHeight(56)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(10)

        self.lbl_status_summary = QLabel("0 photos  |  0 sheets  |  Ready")
        self.lbl_status_summary.setStyleSheet("font-weight: 500;")

        self.btn_printer_setup = QPushButton("Printer Setup...")
        self.btn_save_pdf = QPushButton("Save PDF")
        self.btn_print_now = QPushButton("Print Now")
        self.btn_print_now.setObjectName("primaryBtn")
        self.btn_print_now.setMinimumWidth(140)
        self.btn_print_now.setMinimumHeight(34)

        lay.addWidget(self.lbl_status_summary, 1)
        lay.addWidget(self.btn_printer_setup)
        lay.addWidget(self.btn_save_pdf)
        lay.addWidget(self.btn_print_now)
        return bar

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence.StandardKey.Open, self, self._open_file_dialog)
        QShortcut(QKeySequence.StandardKey.Undo, self, self._undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self._redo)
        QShortcut(QKeySequence.StandardKey.Print, self, self._print_now)
        QShortcut(QKeySequence("Ctrl+E"), self, self._export_pdf)
        QShortcut(QKeySequence("Ctrl+T"), self, self._toggle_theme)

    def _apply_theme(self, theme: str) -> None:
        self._theme = theme
        app = QApplication.instance()
        if app:
            app.setStyleSheet(get_stylesheet(theme))
        self.btn_theme.setText("Light Mode" if theme == "dark" else "Dark Mode")
        self.db.set_setting("theme", theme)
        self.center_panel.canvas.is_dark_mode = (theme == "dark")
        self.center_panel.canvas.update()

    def _toggle_theme(self) -> None:
        self._apply_theme("dark" if self._theme == "light" else "light")

    def _connect_signals(self) -> None:
        self.btn_bg_remover.clicked.connect(self._open_bg_remover)
        self.btn_undo.clicked.connect(self._undo)
        self.btn_redo.clicked.connect(self._redo)
        self.btn_advanced.clicked.connect(lambda: self._open_advanced_dialog(0))
        self.btn_theme.clicked.connect(self._toggle_theme)

        self.left_panel.upload_requested.connect(self._open_file_dialog)
        self.left_panel.remove_photo_requested.connect(self._remove_selected_photo)
        self.left_panel.clear_photos_requested.connect(self._clear_all_photos)
        self.left_panel.photo_selected.connect(self._on_photo_selected)
        self.left_panel.copies_changed.connect(self._on_copies_changed)
        self.left_panel.layout_changed.connect(self._on_layout_changed)
        self.left_panel.output_ppi_changed.connect(self._on_ppi_changed)

        self.center_panel.canvas.files_dropped.connect(self.load_files)
        self.center_panel.canvas.photo_clicked.connect(self._select_photo_by_id)
        self.center_panel.canvas.manual_position_updated.connect(self._on_manual_pos_updated)
        self.center_panel.page_changed.connect(self._on_page_changed)

        self.right_panel.smart_auto_requested.connect(self._run_smart_auto)
        self.right_panel.edit_params_changed.connect(self._on_edit_slider_changed)
        self.right_panel.crop_requested.connect(self._open_interactive_crop)
        self.right_panel.rotate_90_requested.connect(self._rotate_current_90)
        self.right_panel.before_after_toggled.connect(self._on_before_after_toggled)
        self.right_panel.reset_requested.connect(self._reset_current_edits)

        self.btn_printer_setup.clicked.connect(lambda: self._open_advanced_dialog(1))
        self.btn_save_pdf.clicked.connect(self._export_pdf)
        self.btn_print_now.clicked.connect(self._print_now)

    # ---- Photo Loading ----
    def _open_file_dialog(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Select Photos", "", SUPPORTED_IMAGE_FILTER)
        if paths:
            self.load_files(paths)

    def load_files(self, paths: list[str]) -> None:
        errors: list[str] = []
        for p in paths:
            try:
                item = inspect_and_load_metadata(p)
                # Keep original photo untouched until user clicks Smart Auto or adjusts sliders
                item.edit_params = get_preset_params("Original Quality")
                proxy = load_oriented_rgb_image(item.file_path, max_dimension=900, convert_icc_to_srgb=True)
                faces = detect_faces(proxy)
                if faces and proxy.width > 0 and proxy.height > 0:
                    sx = item.orig_width / proxy.width
                    sy = item.orig_height / proxy.height
                    item.detected_faces = [
                        (int(x * sx), int(y * sy), int(w * sx), int(h * sy))
                        for (x, y, w, h) in faces
                    ]

                self.photos.append(item)
                self._proxy_originals[item.id] = proxy
                self._undo_stacks[item.id] = []
                self._redo_stacks[item.id] = []
            except ImageLoadError as exc:
                errors.append(str(exc))

        if self.photos:
            self.selected_idx = len(self.photos) - 1

        self._render_all_previews()
        self._sync_ui_to_selected()
        self._recompute_layout_and_preview()

        if errors:
            QMessageBox.warning(self, "Load Error", "\n".join(errors))

    def _remove_selected_photo(self) -> None:
        if 0 <= self.selected_idx < len(self.photos):
            rem = self.photos.pop(self.selected_idx)
            self._proxy_originals.pop(rem.id, None)
            self._enhanced_pixmaps.pop(rem.id, None)
            self._original_pixmaps.pop(rem.id, None)
            self._undo_stacks.pop(rem.id, None)
            self._redo_stacks.pop(rem.id, None)
            self.selected_idx = min(self.selected_idx, len(self.photos) - 1)
            self._sync_ui_to_selected()
            self._recompute_layout_and_preview()

    def _clear_all_photos(self) -> None:
        self.photos.clear()
        self._proxy_originals.clear()
        self._enhanced_pixmaps.clear()
        self._original_pixmaps.clear()
        self._undo_stacks.clear()
        self._redo_stacks.clear()
        self.selected_idx = -1
        self._sync_ui_to_selected()
        self._recompute_layout_and_preview()

    def _current_photo(self) -> Optional[PhotoItem]:
        if 0 <= self.selected_idx < len(self.photos):
            return self.photos[self.selected_idx]
        return None

    def _select_photo_by_id(self, pid: str) -> None:
        for i, p in enumerate(self.photos):
            if p.id == pid:
                self._on_photo_selected(i)
                break

    def _on_photo_selected(self, idx: int) -> None:
        if 0 <= idx < len(self.photos):
            self.selected_idx = idx
            self._sync_ui_to_selected()
            self._update_canvas_view()

    def _sync_ui_to_selected(self) -> None:
        self.left_panel.refresh_photo_list(self.photos, self.selected_idx)
        p = self._current_photo()
        if p:
            self.right_panel.load_photo_state(p.edit_params, len(p.detected_faces))
        else:
            self.right_panel.load_photo_state(EditParams(preset_name="Original Quality"), 0)

    def _push_undo(self, p: PhotoItem) -> None:
        st = self._undo_stacks.setdefault(p.id, [])
        st.append((p.edit_params.clone(), p.geometry.clone()))
        if len(st) > 30:
            st.pop(0)
        self._redo_stacks[p.id] = []

    def _undo(self) -> None:
        p = self._current_photo()
        if not p:
            return
        st = self._undo_stacks.get(p.id, [])
        if not st:
            return
        self._redo_stacks.setdefault(p.id, []).append((p.edit_params.clone(), p.geometry.clone()))
        p.edit_params, p.geometry = st.pop()
        self._sync_ui_to_selected()
        self._render_selected_preview()

    def _redo(self) -> None:
        p = self._current_photo()
        if not p:
            return
        rst = self._redo_stacks.get(p.id, [])
        if not rst:
            return
        self._undo_stacks.setdefault(p.id, []).append((p.edit_params.clone(), p.geometry.clone()))
        p.edit_params, p.geometry = rst.pop()
        self._sync_ui_to_selected()
        self._render_selected_preview()

    # ---- Quick Enhance & Crop ----
    def _run_smart_auto(self) -> None:
        p = self._current_photo()
        if not p or p.id not in self._proxy_originals:
            return
        self._push_undo(p)
        proxy = self._proxy_originals[p.id]
        sx = proxy.width / max(1, p.orig_width)
        sy = proxy.height / max(1, p.orig_height)
        proxy_faces = [
            (int(x * sx), int(y * sy), int(w * sx), int(h * sy))
            for (x, y, w, h) in p.detected_faces
        ]
        p.edit_params = analyze_and_compute_smart_auto(proxy, faces=proxy_faces)
        self._sync_ui_to_selected()
        self._render_selected_preview()

    def _on_edit_slider_changed(self) -> None:
        p = self._current_photo()
        if not p:
            return
        self.right_panel.collect_edit_params(p.edit_params, len(p.detected_faces))
        self._preview_timer.start()

    def _reset_current_edits(self) -> None:
        p = self._current_photo()
        if not p:
            return
        self._push_undo(p)
        p.edit_params = get_preset_params("Original Quality")
        p.geometry = CropGeometry()
        self._sync_ui_to_selected()
        self._render_selected_preview()

    def _open_interactive_crop(self) -> None:
        p = self._current_photo()
        if not p or p.id not in self._proxy_originals:
            return
        proxy = self._proxy_originals[p.id]
        aspect = self.config.photo_width_mm / max(0.1, self.config.photo_height_mm)
        dlg = CropDialog(
            proxy,
            (p.geometry.crop_x, p.geometry.crop_y, p.geometry.crop_w, p.geometry.crop_h),
            aspect,
            self,
        )
        if dlg.exec() == CropDialog.DialogCode.Accepted:
            self._push_undo(p)
            cx, cy, cw, ch = dlg.get_crop_rect()
            p.geometry.crop_x = cx
            p.geometry.crop_y = cy
            p.geometry.crop_w = cw
            p.geometry.crop_h = ch
            self._render_selected_preview()

    def _rotate_current_90(self) -> None:
        p = self._current_photo()
        if not p:
            return
        self._push_undo(p)
        p.geometry.rotate_90 = (p.geometry.rotate_90 + 90) % 360
        self._render_selected_preview()

    def _on_before_after_toggled(self, checked: bool) -> None:
        self.center_panel.canvas.before_after_split = checked
        self.center_panel.canvas.update()

    # ---- Preview Rendering ----
    def _render_photo_preview(self, p: PhotoItem) -> None:
        proxy = self._proxy_originals.get(p.id)
        if not proxy:
            return
        aspect = self.config.photo_width_mm / max(0.1, self.config.photo_height_mm)
        geom_img = apply_geometry_and_crop(proxy, p.geometry, target_aspect=aspect)

        px_w = min(400, geom_img.width)
        px_h = max(10, int(round(px_w * (self.config.photo_height_mm / max(0.1, self.config.photo_width_mm)))))

        orig_b = apply_border_and_corners(
            geom_img, self.config.border, self.config.photo_width_mm, self.config.photo_height_mm, px_w, px_h
        )
        self._original_pixmaps[p.id] = pil_to_qpixmap(orig_b)

        work = geom_img
        if p.edit_params.selective_face_lighting > 0 and p.detected_faces:
            work = apply_selective_face_lighting(
                work, p.detected_faces, p.edit_params.selective_face_lighting,
                ref_size=(p.orig_width, p.orig_height),
            )

        cal = self._get_active_calibration()
        apply_cal = bool(cal and cal.color_management == "Application-Managed")
        edited = apply_edit_params(work, p.edit_params, calibration=cal, apply_calibration=apply_cal)

        enh_b = apply_border_and_corners(
            edited, self.config.border, self.config.photo_width_mm, self.config.photo_height_mm, px_w, px_h
        )
        self._enhanced_pixmaps[p.id] = pil_to_qpixmap(enh_b)

    def _render_selected_preview(self) -> None:
        p = self._current_photo()
        if p:
            self._render_photo_preview(p)
            self._update_canvas_view()

    def _render_all_previews(self) -> None:
        for p in self.photos:
            self._render_photo_preview(p)
        self._update_canvas_view()

    # ---- Layout & Bottom Summary ----
    def _on_copies_changed(self, copies: int) -> None:
        p = self._current_photo()
        if p:
            p.copies = copies
            self.left_panel.refresh_photo_list(self.photos, self.selected_idx)
            self._recompute_layout_and_preview()

    def _on_layout_changed(self) -> None:
        self._render_all_previews()
        self._recompute_layout_and_preview()

    def _on_ppi_changed(self, ppi_val) -> None:
        self.config.output_ppi = ppi_val
        self._update_canvas_view()

    def _on_manual_pos_updated(self, key: str, x_mm: float, y_mm: float) -> None:
        self.manual_overrides[key] = (x_mm, y_mm)
        self._recompute_layout_and_preview()

    def _on_page_changed(self, idx: int) -> None:
        self.current_page_idx = idx
        self._update_canvas_view()

    def _recompute_layout_and_preview(self) -> None:
        self.pages = generate_layout(self.photos, self.config, self.manual_overrides)
        self.current_page_idx = min(self.current_page_idx, max(0, len(self.pages) - 1))
        self._update_canvas_view()

    def _update_canvas_view(self) -> None:
        page = self.pages[self.current_page_idx] if self.pages else None
        sel_id = self.photos[self.selected_idx].id if 0 <= self.selected_idx < len(self.photos) else ""
        self.center_panel.canvas.set_data(
            page, self.config, self._enhanced_pixmaps, self._original_pixmaps, sel_id
        )

        total_copies = sum(len(pg.placements) for pg in self.pages)
        sheet_info = (
            f"{self.config.paper_name} ({page.paper_width_mm:.0f}×{page.paper_height_mm:.0f} mm) • "
            f"Photo: {self.config.photo_width_mm:.1f}×{self.config.photo_height_mm:.1f} mm"
            if page else "Ready"
        )
        self.center_panel.update_page_counter(self.current_page_idx, len(self.pages), sheet_info)

        p = self._current_photo()
        if p:
            ppi_x, ppi_y, status = compute_effective_ppi(
                p.orig_width, p.orig_height, self.config.photo_width_mm, self.config.photo_height_mm
            )
            min_ppi = min(ppi_x, ppi_y)
            warn_col = "#DC2626" if min_ppi < 150.0 else ("#059669" if min_ppi >= 300.0 else "#D97706")
            pr_label = self.selected_printer or "No Printer"
            self.lbl_status_summary.setText(
                f"Photos: {len(self.photos)}  |  Sheets: {len(self.pages)} ({total_copies} copies)  |  "
                f"<span style='color:{warn_col};'>Quality: {min_ppi:.0f} PPI ({status.split('(')[0].strip()})</span>  |  "
                f"Printer: {pr_label}"
            )
        else:
            self.lbl_status_summary.setText(
                f"0 photos  |  {self.config.paper_name} Ready  |  Printer: {self.selected_printer or 'Default'}"
            )

    # ---- Advanced Settings, Print & PDF ----
    def _get_active_calibration(self) -> Optional[CalibrationProfile]:
        return self.db.get_calibration(self.selected_printer or "Default", self.selected_paper_type)

    def _open_bg_remover(self) -> None:
        dlg = BgRemoverDialog(
            is_dark=(self._theme == "dark"),
            dashboard_photo_size_mm=(self.config.photo_width_mm, self.config.photo_height_mm),
            dashboard_preset_name=self.config.photo_preset_name,
            parent=self,
        )
        if dlg.exec() == BgRemoverDialog.DialogCode.Accepted and dlg.imported_file_path:
            self.load_files([dlg.imported_file_path])

    def _open_advanced_dialog(self, tab_idx: int = 0) -> None:
        self._printers = list_system_printers()
        dlg = AdvancedSettingsDialog(
            db=self.db,
            config=self.config,
            printers=self._printers,
            selected_printer=self.selected_printer,
            selected_paper_type=self.selected_paper_type,
            actual_size=self.actual_size,
            color_mode=self.color_mode,
            initial_tab=tab_idx,
            parent=self,
        )
        if dlg.exec() == AdvancedSettingsDialog.DialogCode.Accepted:
            self.selected_printer = dlg.selected_printer
            self.selected_paper_type = dlg.selected_paper_type
            self.actual_size = dlg.actual_size
            self.color_mode = dlg.color_mode
            self.db.set_setting("last_printer", self.selected_printer)
            self.db.set_setting("last_paper_type", self.selected_paper_type)
            self._render_all_previews()
            self._recompute_layout_and_preview()

    def _print_now(self) -> None:
        if not self.photos:
            QMessageBox.information(self, "No Photos", "Please add a photo first (Step 1: Add Photos).")
            return

        self._printers = list_system_printers()
        if not self.selected_printer or is_virtual_printer(self.selected_printer):
            physical = [p.name for p in self._printers if not is_virtual_printer(p.name)]
            if physical:
                self.selected_printer = physical[0]

        cal = self._get_active_calibration()
        dlg = PrintPreviewDialog(
            pages=self.pages,
            photos=self.photos,
            config=self.config,
            printers=self._printers,
            selected_printer=self.selected_printer,
            calibration=cal,
            color_mode=self.color_mode,
            actual_size=self.actual_size,
            is_dark=(self._theme == "dark"),
            parent=self,
        )
        dlg.exec()
        if dlg.selected_printer and dlg.selected_printer != self.selected_printer:
            self.selected_printer = dlg.selected_printer
            self.db.set_setting("last_printer", self.selected_printer)
            self._update_canvas_view()

    def closeEvent(self, event) -> None:
        """Cancel any active background tasks so the window & process always close cleanly."""
        self._preview_timer.stop()
        for t in list(self._active_tasks):
            try:
                t.cancel()
            except Exception:
                pass
        self.thread_pool.waitForDone(400)
        event.accept()
        app = QApplication.instance()
        if app:
            app.quit()

    def _export_pdf(self) -> None:
        if not self.photos:
            QMessageBox.information(self, "No Photos", "Please add a photo first.")
            return
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Print Sheet as PDF", "PhotoPrint_Sheet.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return

        cal = self._get_active_calibration()
        apply_cal = bool(cal and cal.color_management == "Application-Managed")
        progress = QProgressDialog("Generating high-resolution PDF...", "Cancel", 0, max(1, len(self.pages)), self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)

        task = BackgroundTask(
            export_pages,
            self.pages,
            self.photos,
            self.config,
            out_path,
            "PDF",
            calibration=cal,
            apply_calibration=apply_cal,
        )
        self._active_tasks.append(task)
        progress.canceled.connect(task.cancel)
        task.signals.progress.connect(lambda c, t, m: (progress.setMaximum(max(1, t)), progress.setValue(c), progress.setLabelText(m)))
        task.signals.finished.connect(lambda files: (progress.close(), QMessageBox.information(self, "PDF Saved", f"Saved:\n{files[0]}")))
        task.signals.error.connect(lambda err: (progress.close(), QMessageBox.critical(self, "Export Failed", err)))
        self.thread_pool.start(task)
