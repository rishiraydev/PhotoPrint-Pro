# PhotoPrint Pro - Build MSIX Package for Microsoft Store
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$DistApp = Join-Path $Root "dist\PhotoPrintPro"
$StageDir = Join-Path $Root "build\msix_stage"
$OutMsix = Join-Path $Root "dist\PhotoPrintPro_1.0.0.0_x64.msix"

if (-not (Test-Path (Join-Path $DistApp "PhotoPrintPro.exe"))) {
    Write-Error "PhotoPrintPro.exe not found in dist\PhotoPrintPro. Run scripts\build_exe.ps1 first."
}

$MakeAppx = Get-ChildItem "C:\Program Files (x86)\Windows Kits\10\bin" -Recurse -Filter "makeappx.exe" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match "\\x64\\" } |
    Select-Object -First 1 -ExpandProperty FullName

if (-not $MakeAppx) {
    Write-Error "makeappx.exe not found. Install Windows 10/11 SDK (Desktop C++ / MSIX Packaging Tools) and re-run."
}

$ManifestSrc = Join-Path $Root "scripts\store\AppxManifest.xml"
$ManifestText = Get-Content $ManifestSrc -Raw
if ($ManifestText -match "REPLACE_WITH_PARTNER_CENTER") {
    Write-Error "Update scripts\store\AppxManifest.xml with your Partner Center Identity Name and Publisher CN before packing."
}

if (Test-Path $StageDir) { Remove-Item $StageDir -Recurse -Force }
New-Item -ItemType Directory -Path $StageDir | Out-Null

Write-Host "Staging application files..."
Copy-Item "$DistApp\*" $StageDir -Recurse -Force
Copy-Item $ManifestSrc (Join-Path $StageDir "AppxManifest.xml") -Force

$AssetsDest = Join-Path $StageDir "Assets"
New-Item -ItemType Directory -Path $AssetsDest -Force | Out-Null
Copy-Item (Join-Path $Root "assets\store\*.png") $AssetsDest -Force

Write-Host "Packing MSIX with $MakeAppx..."
& $MakeAppx pack /d $StageDir /p $OutMsix /o

Write-Host "MSIX package created: $OutMsix"
