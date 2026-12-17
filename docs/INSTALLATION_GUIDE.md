# PhotoPrint Pro — Installation & Build Guide

## 1. End-User Installation (Windows 10 / 11 64-bit)
1. Run `PhotoPrintPro_Setup_x64_v1.0.0.exe` (or extract the `dist\PhotoPrintPro\` portable folder).
2. Follow the setup wizard to install to `C:\Program Files\PhotoPrint Pro` and optionally create Desktop / Start Menu shortcuts.
3. No separate Python installation or internet connection is required.
4. To uninstall, use **Windows Settings → Apps → PhotoPrint Pro → Uninstall** or the Start Menu uninstaller.

## 2. Developer Setup (Running from Source)
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe scripts\generate_assets.py
.\.venv\Scripts\python.exe -m app.main
```

## 3. Building the Standalone Windows EXE (PyInstaller)
```powershell
.\scripts\build_exe.ps1
```
Output is created in `dist\PhotoPrintPro\PhotoPrintPro.exe`.

## 4. Building the Windows Installer (Inno Setup 6)
1. Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) on Windows.
2. Compile `scripts\installer.iss` using Inno Setup Compiler (`ISCC.exe scripts\installer.iss`).
3. Output installer is generated in `dist\installer\PhotoPrintPro_Setup_x64_v1.0.0.exe`.
