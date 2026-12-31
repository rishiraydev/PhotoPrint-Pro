# Microsoft Store Publishing Guide & SEO Metadata — PhotoPrint Pro

This guide covers everything needed to package, list, and publish **PhotoPrint Pro** on the Microsoft Store using your active Microsoft Partner Center developer account.

---

## Part 1: Step-by-Step Publishing Process

### Step 1: Reserve Your App Name in Partner Center
1. Sign in to **Microsoft Partner Center**: https://partner.microsoft.com/dashboard
2. Go to **Apps and games** → **New product** → **MSIX or PWA app** (or **EXE/MSI app** if using Inno Setup).
3. Reserve the name **`PhotoPrint Pro`** (if already taken globally, use **`PhotoPrint Pro Studio`** or **`PhotoPrint Pro Offline`**).

### Step 2: Prepare Your Store Package (MSIX Recommended)
MSIX is recommended because Microsoft Store **automatically signs** your MSIX package upon certification (no paid EV code-signing certificate required).

1. In Partner Center, open your app → **Product management** → **Product identity**.
2. Copy the two values:
   - `Package/Identity/Name`
   - `Package/Identity/Publisher` (starts with `CN=...`)
3. Paste those exact values into `scripts/store/AppxManifest.xml`.
4. Install **Windows 11 SDK** (provides `makeappx.exe`, free from Microsoft) if not already installed.
5. Run the MSIX packager:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\build_msix.ps1
   ```
   This generates `dist\PhotoPrintPro_1.0.0.0_x64.msix` using the pre-generated Store visual assets in `assets/store/`.

*(Alternative — Win32 EXE Installer: Compile `scripts/installer.iss` with Inno Setup 6, publish the `.exe` on GitHub Releases, and submit the public HTTPS URL in Partner Center under EXE/MSI submission.)*

### Step 3: Start a New Submission
In Partner Center → **Overview** → **Start your submission**, complete each section:

1. **Pricing and availability**
   - Markets: All markets (or India + target regions).
   - Pricing: Free (or your chosen paid tier).
   - Visibility: Public.
2. **Properties**
   - Category: **Photo & video** (or **Utilities & tools**).
   - Hardware preferences: Keyboard, Mouse.
   - Declarations: Check *"This app uses full-trust desktop capabilities (`runFullTrust`)"* if prompted.
   - Privacy Policy URL: Host `PRIVACY_POLICY.md` on GitHub Pages or use the raw/blob URL:  
     `https://github.com/rishiraydev/PhotoPrint-Pro/blob/main/PRIVACY_POLICY.md`
3. **Age ratings**
   - Answer **No** to violence, gambling, user-generated content, personal data sharing, and web browsing → results in **3+ / Everyone** rating.
4. **Packages**
   - Upload `dist\PhotoPrintPro_1.0.0.0_x64.msix` (or provide your Win32 installer URL).
5. **Store listings → English (United States)**
   - Paste the SEO metadata from **Part 2** below.
   - Upload **Store Logo** (`assets/store/PartnerCenter_Icon_300x300.png`) and **4–6 Desktop Screenshots** (`1366×768` or `1920×1080` PNG showing: Main Dashboard Light Mode, Main Dashboard Dark Mode, Image Background Remover with Color Swatches, Print Preview Dialog, and Advanced Calibration Dialog).
6. **Submission options & Notes for certification**
   - Paste the certification notes from **Part 2** below and click **Submit to the Store**.
   - Typical Microsoft Store certification takes **1–3 business days**.

---

## Part 2: Complete Store Metadata & SEO Content (Copy-Paste Ready)

### App Name & Identity
- **Product Name:** `PhotoPrint Pro`
- **Short Title:** `PhotoPrint Pro`
- **Category:** `Photo & video`
- **Subcategory:** `Photo editing`
- **Publisher Display Name:** `Rishi Ray`

### Short Description (162 characters)
> Fast, 100% offline Windows photo printing & AI background remover. Auto-arrange passport & ID photos on A4/custom sheets with exact physical sizes and 600 PPI PDF export.

### Full Store Description (SEO Optimized)
```text
PhotoPrint Pro is a fast, lightweight, 100% offline Windows desktop application built for photo studios, print shops, cyber cafes, and everyday home printing. Go from raw photo to print-ready A4 sheet in three simple steps: Add Photo, Select Size, and Print Now.

WHY PHOTOPRINT PRO?
• 100% Offline & Private: Your customer and personal photos never leave your computer. Zero cloud uploads, zero sign-in required, and zero telemetry.
• Exact Physical Size Printing: Stop fighting Windows "Fit to Page" scaling errors. Print passport, stamp, and ID photos at exact millimeter, centimeter, or inch dimensions.
• Non-Destructive Quality: Original files are never overwritten or compressed. Edits preview instantaneously and render at full original resolution (300, 600, or 1200 PPI) when printing or exporting to PDF.

KEY FEATURES
1. Smart Sheet Layout Engine
• Supports A4, A3, A5, Letter, Legal, 4x6", 5x7", 6x8", and Custom paper sizes.
• Built-in photo presets: 1.2x1.5 inch, Passport (35x45 mm), Indian Passport (35x35 mm), US Passport (2x2 inch), Stamp (20x25 mm), 4x6", 5x7", and Custom dimensions.
• Supports single and multiple different photos on the same sheet, Auto Fill Sheet, manual copies, optional thin cutting guides, and customizable borders.

2. Built-in Offline AI Image Background Remover
• Powered by a lightweight local AI segmentation model (U2Net-P) running offline on your CPU.
• Replace backgrounds with Transparent (PNG), White, Passport Blue, Red, Gray, or any Custom color.
• Includes Manual Erase & Restore brushes, Hair Edge Refinement, Edge Smoothing, Face Glow (shadow removal), Crop (Free, 35:45, or Dashboard Ratio), Rotate, Straighten, and Side-by-Side Before/After view.

3. Natural Photo Enhancement & Printer Calibration
• Conservative Smart Auto Enhance and manual Brightness, Contrast, Shadow Correction, Color Balance, and Sharpness controls that preserve natural skin tones and facial identity.
• In-app Print Preview with Ctrl+Scroll zoom, physical printer selection, and live job progress.
• Save per-printer and per-paper calibration profiles (including ICC soft-proofing and a 50x50 mm ruler test sheet).
• Supports JPG, JPEG, PNG, WEBP, BMP, and TIFF with automatic EXIF orientation and ICC color profile handling.
```

### Search Keywords (Maximum 7 in Partner Center)
1. `passport photo maker`
2. `photo print layout`
3. `background remover offline`
4. `id photo print a4`
5. `photo editor print`
6. `passport size photo`
7. `offline background eraser`

### What's New in This Version (v1.0.0)
```text
Initial release of PhotoPrint Pro:
• 3-step offline photo layout and actual-size Windows printing workflow.
• Built-in offline AI Image Background Remover with manual brush refinement and Face Glow.
• High-resolution PDF (300/600/1200 PPI) export and per-printer calibration profiles.
• Clean Light Mode and Dark Mode interface with DPI scaling support.
```

### System Requirements
- **Minimum:** Windows 10 (64-bit, build 19041+) or Windows 11, 4 GB RAM, Dual-Core CPU, 400 MB free disk space.
- **Recommended:** Windows 11 (64-bit), 8 GB RAM, Quad-Core CPU, Color Inkjet/Photo Printer.

### Support & Legal URLs
- **Website:** `https://github.com/rishiraydev/PhotoPrint-Pro`
- **Support Contact / Issues:** `https://github.com/rishiraydev/PhotoPrint-Pro/issues`
- **Privacy Policy URL:** `https://github.com/rishiraydev/PhotoPrint-Pro/blob/main/PRIVACY_POLICY.md`

### Notes for Certification (For Microsoft Store Reviewers)
```text
PhotoPrint Pro is a 100% offline Windows desktop application (PySide6 / Win32 full-trust).
• No account or login is required to test the application.
• To test: Click "+ Add Photos" (or drag & drop any JPG/PNG), select a photo size (e.g., 1.2x1.5 inch or Passport 35x45 mm), and click "Save PDF" or "Print Now" to open the in-app Print Preview.
• To test the offline AI Background Remover: Click "Image Background Remover" in the top bar, upload any portrait image, and click "Auto Remove Background". All AI inference runs locally via ONNX Runtime (u2netp.onnx).
• The runFullTrust capability is required for standard Windows Print Spooler access and reading/saving user-selected local image and PDF files.
```
