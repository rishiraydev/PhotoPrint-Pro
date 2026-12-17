# Third-Party Licenses & Commercial Use Notices

PhotoPrint Pro is built using open-source libraries that are compatible with commercial desktop distribution when their respective license notices are preserved:

| Component | License | Commercial Distribution Notes |
|---|---|---|
| **Python 3.13** | PSF License 2.0 | Permissive; commercial distribution allowed. |
| **PySide6 / Qt 6** | LGPL v3 | Dynamic linking preserved via PySide6 shared libraries (`.dll` / `.pyd` in `--onedir` distribution). Users may replace/relink Qt libraries per LGPL v3. |
| **Pillow (PIL Fork)** | HPND (MIT-style) | Permissive; copyright notice retained. |
| **OpenCV (`opencv-python`)** | Apache License 2.0 | Permissive; commercial use allowed with attribution & patent grant. |
| **NumPy** | BSD 3-Clause | Permissive; commercial use allowed. |
| **ReportLab** | BSD 3-Clause | Permissive; commercial use allowed. |
| **SQLite** | Public Domain | No restrictions. |
| **ONNX Runtime (Optional)** | MIT License | Permissive; commercial use allowed. Any optional `.onnx` model placed in `assets/models/` must have its own commercial-compatible license verified by the distributor. |
| **Inno Setup (Installer)** | Inno Setup License | Free for commercial and non-commercial installers. |
