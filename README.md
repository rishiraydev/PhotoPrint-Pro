<p align="center">
  <img src="assets/logo.png" width="84" alt="PhotoPrint Pro Logo" />
</p>

<h1 align="center">PhotoPrint Pro</h1>

<p align="center">
  Offline Windows desktop application for photo preparation, automatic sheet layout, and accurate physical-size printing.
</p>

---

PhotoPrint Pro is built in Python using PySide6, Pillow, OpenCV, NumPy, ReportLab, and SQLite, and is designed for daily use in photo studios, cyber cafes, and print shops where speed, predictable output size, and natural skin tones matter.

---

## Privacy and Data Security

PhotoPrint Pro operates 100% locally with zero network dependencies:

- **No network or telemetry libraries**: Core modules do not import HTTP clients (`requests`, `httpx`, `urllib`, `aiohttp`) and make zero outbound connections.
- **No original file modification**: Source images on disk are opened read-only. Original files are never overwritten or recompressed.
- **No photo storage in database**: Local SQLite (`%LOCALAPPDATA%\PhotoPrintPro\photoprint_pro.db`) stores only application preferences, custom presets, and printer calibration offsets.

---

## How PhotoPrint Pro Improves on Existing Tools

| Area | Typical Existing Software | PhotoPrint Pro |
|---|---|---|
| **Offline Privacy** | Many modern tools require cloud sign-in, upload photos for background/auto tools, or phone home for telemetry. | Runs completely offline on the local machine; customer photos never leave the PC. |
| **Workflow Speed** | Heavy suites (Photoshop, CorelDRAW) require manual canvas creation, resizing, and grid alignment for every print job. | 3-step workflow (`Add Photo -> Select Size -> Print Now`) auto-arranges copies onto A4 or custom sheets in seconds. |
| **Physical Size Accuracy** | Windows Photo Viewer and browser print dialogs frequently apply "Fit to Page" or silent margin scaling, causing passport/ID photos to print off-size. | Calculates exact millimeter-to-pixel dimensions, supports `mm`/`cm`/`inch` without altering physical size, and prints at Actual Size. |
| **Skin Tone & Auto Enhance** | Aggressive auto-filters over-brighten highlights, smooth away skin texture, or shift skin tones unnaturally. | Conservative luminance/cast analysis with highlight protection and optional face-only shadow lift, keeping natural texture intact. |
| **Non-Destructive Pipeline** | Repeatedly saving edited JPEGs degrades sharpness and introduces compression artifacts. | Edits run on a fast preview proxy on screen; final export/print applies adjustments once directly to the full-resolution source and embeds lossless PNG streams in PDF. |
| **Printer Calibration** | Users must re-adjust brightness or driver settings every time they switch between glossy, matte, or plain paper. | Saves per-printer and per-paper calibration profiles (including ICC soft-proofing and 50x50 mm ruler test sheet) in SQLite. |

---

## Key Features

- **3-Panel Studio Interface**: Compact print setup on the left, live sheet preview in the center (`Ctrl + Scroll` to zoom at cursor, `Scroll` to pan), and quick adjustments on the right, paired with a fixed bottom action bar.
- **Light and Dark Themes**: Clean high-contrast Light Mode (default) and consistent Dark Mode, tested across 1366x768 and 1920x1080 at 100%, 125%, and 150% Windows DPI scaling.
- **Supported Formats**: `JPG`, `JPEG`, `PNG`, `WEBP`, `BMP`, and `TIFF` with automatic EXIF orientation transpose and `ImageCms` ICC-to-sRGB handling.
- **Presets & Units**: Built-in paper sizes (`A4`, `A3`, `A5`, `Letter`, `Legal`, `4x6"`, `5x7"`, `6x8"`, `Custom`) and photo presets (`1.2x1.5 inch`, `Passport 35x45 mm`, `Indian Passport 35x35 mm`, `US Passport 2x2 inch`, `Stamp 20x25 mm`, `4x6"`, `5x7"`, `Custom`) with `mm`, `cm`, and `inch` unit conversion.
- **Print Preview & Direct Print**: In-app print preview dialog with zoom/pan, printer selection (prioritizing physical printers over virtual PDF drivers), and live job progress.
- **High-Resolution Export**: `300`, `600` (preferred), `1200` PPI, or Original Resolution export to PDF (ReportLab), PNG, LZW TIFF, and max-quality JPEG.

---

## Architecture

```
app/
├── main.py                  # Entry point, single-instance lock (QLocalServer), clean exit
├── config.py                # Paper sizes, photo presets, unit conversions, brand baselines
├── core/
│   ├── models.py            # Dataclasses for EditParams, CropGeometry, PhotoItem, Layout, Calibration
│   ├── database.py          # SQLite persistence for settings, presets, and printer calibrations
│   ├── image_io.py          # Read-only loader, EXIF orientation, ICC extraction, effective PPI check
│   ├── color_engine.py      # Non-destructive tone, color balance, sharpness, and noise pipeline
│   ├── smart_auto.py        # Conservative histogram/cast analyzer & selective face lighting
│   ├── face_bg.py           # Offline OpenCV Haar face detection, crop, GrabCut BG removal, borders
│   ├── icc_manager.py       # ImageCms sRGB conversion and ICC soft-proofing
│   ├── layout_engine.py     # Multi-page grid and mixed-size shelf packing without distortion
│   ├── export_engine.py     # Full-resolution sheet renderer and PDF/PNG/TIFF/JPEG exporter
│   ├── print_engine.py      # Qt PrintSupport printer discovery, actual-size printing, test sheet
│   ├── ai_optional.py       # Optional ONNX Runtime CPU hook with OpenCV/Lanczos fallback
│   └── workers.py           # Cancellable QRunnable workers on QThreadPool
└── ui/
    ├── theme.py             # Light and Dark QSS stylesheets
    ├── main_window.py       # Main 3-panel layout, shortcuts, undo/redo, persistence
    ├── left_panel.py        # Upload queue, paper/photo sizes, copies, quality, border toggles
    ├── center_preview.py    # Interactive sheet canvas with cursor-centered zoom and pan
    ├── right_panel.py       # Smart Auto, Brightness, Contrast, Shadows, Color Balance, Sharpness, Crop
    ├── print_preview_dialog.py # In-app print preview and live print job progress
    ├── advanced_dialog.py   # Margins, spacing, printer setup, ICC, and calibration
    └── crop_dialog.py       # Interactive aspect-locked crop tool
```

---

## Development Setup

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe scripts\generate_assets.py
.\.venv\Scripts\python.exe -m app.main
```

### Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

### Building Windows EXE and Installer

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1
```

To build the Windows installer, compile `scripts/installer.iss` with Inno Setup 6 (`ISCC.exe scripts\installer.iss`).

---

## Documentation

- [Installation Guide](docs/INSTALLATION_GUIDE.md)
- [User Manual](docs/USER_MANUAL.md)
- [Testing Report](docs/TESTING_REPORT.md)
- [Third-Party Licenses](docs/LICENSES.md)
