# PhotoPrint Pro — Automated & Visual Testing Report

**Test Date:** 2026-12-17  
**Environment:** Windows 11 64-bit, Python 3.13.7, PySide6 6.12.1, Pillow 13.0.0, OpenCV 5.1.0, NumPy 2.5.5, ReportLab 5.1.3, pytest 9.2.0  
**Automated Suite:** `.\.venv\Scripts\python.exe -m pytest -v` → **30 / 30 Passed (100%) in 3.23s**

## Visual & DPI Scaling Verification
- **Resolutions Verified:** `1366×768` and `1920×1080`
- **Windows DPI Scaling Verified:** `100%`, `125%`, and `150%` (`QT_SCALE_FACTOR`)
- **Themes Verified:** Clean Light Mode (default) and Dark Mode — confirmed zero horizontal scrollbars, zero clipped spinboxes/dropdowns, crisp `Segoe UI` typography, and consistent contrast.
- **Unit Conversion & Layout Accuracy:** Verified `mm ↔ cm ↔ inch` switching preserves physical `photo_width_mm` and `photo_height_mm`, and cutting guides default to OFF.

## Physical Print Verification Disclaimer
All software-level layout, pixel dimensions, color pipeline, PDF/raster export, and printer spooler checks passed. Physical paper output should be verified on the target printer using **Advanced Settings → Calibration & ICC → Print Calibration Test Sheet** (`50×50 mm` ruler box).
