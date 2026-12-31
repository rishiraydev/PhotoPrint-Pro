# Privacy Policy — PhotoPrint Pro

**Effective Date:** December 31, 2026  
**Publisher:** Rishi Ray  
**Application:** PhotoPrint Pro (Windows Desktop)

## 1. Overview
PhotoPrint Pro is a 100% offline Windows desktop application for photo editing, background removal, sheet layout, and printing. We respect your privacy and do not collect, transmit, sell, or share any personal data or user photos.

## 2. Data Collection and Network Access
- **Zero Telemetry or Analytics:** PhotoPrint Pro does not include tracking SDKs, advertising IDs, or analytics services.
- **No Cloud Uploads:** All image processing, AI background removal (`u2netp.onnx`), PDF generation, and printing run locally on your Windows PC. Photos are never uploaded to any external server.
- **No Account Required:** The application works without sign-in or internet connectivity.

## 3. Local Storage
PhotoPrint Pro stores only non-personal application preferences (theme, last selected printer, margin/border preferences, custom photo size presets, and printer calibration offsets) locally in an SQLite database inside `%LOCALAPPDATA%\PhotoPrintPro\`. No original user photos are stored in the database.

## 4. Permissions
The application accesses local image files only when explicitly selected or dropped by the user, and communicates with locally installed Windows printers via standard Windows Print Spooler APIs when the user initiates printing.

## 5. Contact
For privacy questions or support, please contact:
- **Email:** rishiray.info@gmail.com
- **GitHub Issues:** https://github.com/rishiraydev/PhotoPrint-Pro/issues
