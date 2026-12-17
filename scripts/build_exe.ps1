# PhotoPrint Pro - Standalone Windows 64-bit EXE Build Script (PyInstaller)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$PyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $PyInstaller)) {
    Write-Error "PyInstaller not found in .venv. Run pip install -r requirements.txt first."
}

Write-Host "Generating assets..."
& (Join-Path $Root ".venv\Scripts\python.exe") "scripts\generate_assets.py"

Write-Host "Building PhotoPrint Pro standalone EXE..."
& $PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onedir `
    --name "PhotoPrintPro" `
    --icon "assets\icon.ico" `
    --add-data "assets;assets" `
    --add-data "docs\LICENSES.md;docs" `
    --exclude-module "PySide6.QtWebEngineCore" `
    --exclude-module "PySide6.QtWebEngineWidgets" `
    --exclude-module "PySide6.QtWebEngineQuick" `
    --exclude-module "PySide6.Qt3DCore" `
    --exclude-module "PySide6.Qt3DRender" `
    --exclude-module "PySide6.QtQuick" `
    --exclude-module "PySide6.QtQml" `
    --exclude-module "PySide6.QtMultimedia" `
    --exclude-module "tkinter" `
    "app\main.py"

Write-Host "Build complete! Output folder: $Root\dist\PhotoPrintPro"
