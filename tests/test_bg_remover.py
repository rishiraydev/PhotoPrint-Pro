"""Tests for Independent AI Background Remover & Photo Editor Dialog."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.ai_bg_remover import (
    BgEditorState,
    predict_foreground_mask,
    render_bg_editor_output,
)
from app.ui.bg_remover_dialog import BgRemoverDialog
from app.ui.main_window import MainWindow


def test_u2netp_mask_prediction_and_speed(sample_portrait_path: Path) -> None:
    with Image.open(sample_portrait_path) as im:
        t0 = time.perf_counter()
        mask, engine = predict_foreground_mask(im)
        elapsed = time.perf_counter() - t0

    assert "U2Net-P" in engine
    assert mask.shape == (1600, 1200)
    assert mask.dtype == np.uint8
    assert mask.max() > 200
    assert elapsed < 6.0


def test_bg_editor_preserves_resolution_and_transparent_rgba(sample_portrait_path: Path) -> None:
    with Image.open(sample_portrait_path) as im:
        rgb = im.convert("RGB")
        mask = np.zeros((rgb.height, rgb.width), dtype=np.uint8)
        mask[300:1300, 300:900] = 255

        # Transparent PNG mode
        st = BgEditorState(bg_mode="Transparent", alpha_mask=mask)
        out_rgba = render_bg_editor_output(rgb, st, preserve_transparent=True)
        assert out_rgba.mode == "RGBA"
        assert out_rgba.size == rgb.size
        # Interior pixel RGB preserved exactly
        assert out_rgba.getpixel((600, 600))[:3] == rgb.getpixel((600, 600))
        # Background corner transparent
        assert out_rgba.getpixel((10, 10))[3] == 0

        # Blue background replacement
        st.bg_mode = "Blue"
        st.bg_color_rgb = (215, 232, 248)
        out_blue = render_bg_editor_output(rgb, st, preserve_transparent=False)
        assert out_blue.mode == "RGB"
        assert out_blue.getpixel((10, 10)) == (215, 232, 248)


def test_bg_remover_dialog_independent_workflow_and_import(
    qapp, temp_db, sample_portrait_path: Path, tmp_path: Path
) -> None:
    win = MainWindow(db=temp_db)
    assert win.btn_bg_remover.text() == "Image Background Remover"
    assert len(win.photos) == 0

    dlg = BgRemoverDialog(is_dark=False, parent=win)
    dlg.load_image(str(sample_portrait_path))
    assert dlg.proxy_rgb is not None

    # Set Blue BG, Rotate, Brightness, Undo/Redo
    dlg._set_bg("Blue", (215, 232, 248))
    dlg._rotate(90)
    assert dlg.state.rotate_90 == 90
    dlg._undo()
    assert dlg.state.rotate_90 == 0
    dlg._redo()
    assert dlg.state.rotate_90 == 90

    # Full-res export check
    full_out = dlg._render_full_resolution()
    assert full_out.size == (1600, 1200)  # rotated 90° from 1200x1600

    # OK & Import produces a lossless PNG for MainWindow
    dlg._ok_and_import()
    assert dlg.imported_file_path is not None
    assert Path(dlg.imported_file_path).is_file()

    win.load_files([dlg.imported_file_path])
    assert len(win.photos) == 1
    assert win.photos[0].copies == 6
    win.close()
