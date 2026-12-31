"""Regression tests for Multi-Photo Row Borders, Cutting Guides, PPI Export, and BgRemover UI."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from app.config import mm_to_pixels
from app.core.export_engine import export_pages, render_sheet_to_image
from app.core.image_io import inspect_and_load_metadata
from app.core.layout_engine import generate_layout
from app.core.models import BorderConfig, PrintLayoutConfig
from app.ui.bg_remover_dialog import BgRemoverDialog
from app.ui.main_window import MainWindow


def _make_white_bg_photo(path: Path, color: tuple[int, int, int]) -> Path:
    img = Image.new("RGB", (600, 750), (255, 255, 255))
    # Colored center subject leaving white edges
    arr = np.asarray(img).copy()
    arr[150:650, 150:450] = color
    Image.fromarray(arr, mode="RGB").save(path, format="PNG")
    return path


def test_multi_photo_rows_black_border_only_no_blue_leak(tmp_path: Path) -> None:
    p1_path = _make_white_bg_photo(tmp_path / "p1.png", (180, 90, 80))
    p2_path = _make_white_bg_photo(tmp_path / "p2.png", (80, 150, 90))
    p3_path = _make_white_bg_photo(tmp_path / "p3.png", (90, 90, 160))

    p1 = inspect_and_load_metadata(p1_path)
    p2 = inspect_and_load_metadata(p2_path)
    p3 = inspect_and_load_metadata(p3_path)
    p1.copies = 5  # fills row 1
    p2.copies = 5  # fills row 2
    p3.copies = 5  # fills row 3

    for ppi in (300, 600):
        cfg = PrintLayoutConfig(
            paper_name="A4",
            paper_width_mm=210.0,
            paper_height_mm=297.0,
            photo_width_mm=30.48,
            photo_height_mm=38.10,
            layout_mode="Manual Copies",
            cut_lines=False,
            border=BorderConfig(enabled=True, thickness_mm=0.5, color_rgb=(0, 0, 0)),
            output_ppi=ppi,
        )
        pages = generate_layout([p1, p2, p3], cfg)
        assert len(pages) == 1
        assert len(pages[0].placements) == 15

        sheet = render_sheet_to_image(pages[0], {p1.id: p1, p2.id: p2, p3.id: p3}, cfg, ppi=ppi)
        arr = np.asarray(sheet)

        # Verify every placement across rows 1, 2, 3 has a dark Black border (R,G,B < 40), NEVER Blue
        for pl in pages[0].placements:
            x0 = mm_to_pixels(pl.x_mm, ppi)
            y0 = mm_to_pixels(pl.y_mm, ppi)
            mid_x = x0 + mm_to_pixels(pl.width_mm, ppi) // 2
            top_px = arr[y0, mid_x]
            assert int(top_px[0]) < 40 and int(top_px[1]) < 40 and int(top_px[2]) < 40, (
                f"Expected black border at {pl.photo_id}, got {top_px}"
            )
            # Ensure blue channel never dominates red/green on border
            assert int(top_px[2]) - int(top_px[0]) < 15

        # Export PDF at this PPI
        pdf_out = export_pages(pages, [p1, p2, p3], cfg, tmp_path / f"multi_{ppi}.pdf", "PDF")
        assert pdf_out[0].is_file()


def test_border_off_and_cutting_guides_independent(tmp_path: Path) -> None:
    p1_path = _make_white_bg_photo(tmp_path / "p1.png", (150, 120, 100))
    p1 = inspect_and_load_metadata(p1_path)
    p1.copies = 6

    cfg = PrintLayoutConfig(
        paper_name="A4",
        paper_width_mm=210.0,
        paper_height_mm=297.0,
        photo_width_mm=30.48,
        photo_height_mm=38.10,
        layout_mode="Manual Copies",
        cut_lines=False,
        border=BorderConfig(enabled=False, thickness_mm=0.5, color_rgb=(0, 0, 0)),
        output_ppi=300,
    )
    pages = generate_layout([p1], cfg)
    sheet = render_sheet_to_image(pages[0], {p1.id: p1}, cfg, ppi=300)
    arr = np.asarray(sheet)

    # With border=False and cut_lines=False, photo edge should remain white (255,255,255)
    pl = pages[0].placements[0]
    x0 = mm_to_pixels(pl.x_mm, 300)
    y0 = mm_to_pixels(pl.y_mm, 300)
    mid_x = x0 + mm_to_pixels(pl.width_mm, 300) // 2
    assert np.all(arr[y0, mid_x] > 245)

    # Now enable cut_lines=True independently while border=False -> gray cutting guide (~150)
    cfg.cut_lines = True
    sheet_cg = render_sheet_to_image(pages[0], {p1.id: p1}, cfg, ppi=300)
    arr_cg = np.asarray(sheet_cg)
    px_cg = arr_cg[y0, mid_x]
    assert 120 <= int(px_cg[0]) <= 180 and abs(int(px_cg[0]) - int(px_cg[2])) < 5


def test_ui_multi_photo_light_dark_and_bg_remover_polish(
    qapp, temp_db, tmp_path: Path
) -> None:
    p1_path = _make_white_bg_photo(tmp_path / "a.png", (180, 90, 80))
    p2_path = _make_white_bg_photo(tmp_path / "b.png", (80, 150, 90))

    win = MainWindow(db=temp_db)
    win.load_files([str(p1_path), str(p2_path)])
    assert len(win.photos) == 2

    # Light & Dark mode render cleanly
    win._apply_theme("light")
    win.center_panel.canvas.repaint()
    win._apply_theme("dark")
    win.center_panel.canvas.repaint()

    # BgRemoverDialog swatches, view modes, and dashboard ratio
    dlg = BgRemoverDialog(
        is_dark=True,
        dashboard_photo_size_mm=(win.config.photo_width_mm, win.config.photo_height_mm),
        dashboard_preset_name=win.config.photo_preset_name,
        parent=win,
    )
    assert len(dlg._swatches) == 6
    assert dlg.combo_view_mode.count() == 3
    dlg.combo_view_mode.setCurrentText("Side-by-Side")
    assert dlg.canvas.view_mode == "Side-by-Side"

    # Face Glow button & slider check
    dlg.load_image(str(p1_path))
    dlg._apply_auto_face_glow()
    assert dlg.state.face_glow == 45
    assert dlg.sl_face_glow.value() == 45
    dlg.close()
    win.close()
