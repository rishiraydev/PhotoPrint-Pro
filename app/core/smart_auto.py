"""Smart Auto Correction Engine & Selective Face Lighting Correction.

Design principles:
- Analyzes brightness distribution, dynamic range, highlights/shadows, color cast,
  and detected face luminance.
- Applies conservative, print-safe corrections to avoid blown-out faces, washed-out
  highlights, dark blotches, or unnatural skin tones.
- Never performs artificial whitening, excessive smoothing, or facial feature modification.
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from app.core.models import EditParams


def analyze_and_compute_smart_auto(
    img: Image.Image,
    faces: list[tuple[int, int, int, int]] | None = None,
    base_preset: str = "Natural Balance",
) -> EditParams:
    """
    Analyze image histogram, color balance, and face lighting to compute conservative
    EditParams suitable for high-quality printing.
    """
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = rgb.shape[:2]

    # Luminance (Rec. 709)
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    p5, p50, p95 = np.percentile(lum, [5, 50, 95])
    highlight_clip_ratio = float(np.mean(lum > 242.0))
    shadow_crush_ratio = float(np.mean(lum < 18.0))

    params = EditParams(preset_name=base_preset, smart_auto_applied=True)

    # 1. Exposure / Brightness (conservative: prevent both dark prints and over-bright washed faces)
    if p50 < 95.0:
        max_lift = 16.0 if p95 > 215.0 else 20.0
        params.brightness = float(np.clip((112.0 - p50) * 0.30, 0.0, max_lift))
        params.shadows = float(np.clip((95.0 - p50) * 0.42, 6.0, 24.0))
    elif p50 > 160.0:
        params.brightness = float(np.clip((145.0 - p50) * 0.32, -20.0, 0.0))

    # 2. Highlight protection (prevent washed-out / blown-out faces on paper)
    if highlight_clip_ratio > 0.04 or p95 > 228.0:
        params.highlights = float(np.clip(-10.0 - highlight_clip_ratio * 120.0, -35.0, -6.0))
    else:
        params.highlights = -5.0

    # 3. Shadow recovery
    if shadow_crush_ratio > 0.06 or p5 < 22.0:
        params.shadows = max(params.shadows, float(np.clip(12.0 + shadow_crush_ratio * 80.0, 10.0, 30.0)))
        params.shadow_reduction = 12.0

    # 4. Contrast (gentle expansion only if flat; reduce slightly if overly harsh)
    dynamic_range = p95 - p5
    if dynamic_range < 140.0:
        params.contrast = float(np.clip((160.0 - dynamic_range) * 0.14, 2.0, 14.0))
    elif dynamic_range > 225.0:
        params.contrast = -5.0
    else:
        params.contrast = 3.0

    # 5. Color cast analysis (check if strong yellow/blue/green cast exists, keep skin natural)
    r_mean, g_mean, b_mean = rgb[:, :, 0].mean(), rgb[:, :, 1].mean(), rgb[:, :, 2].mean()
    avg_rgb = (r_mean + g_mean + b_mean) / 3.0
    if avg_rgb > 10.0:
        # Warm/cool cast: r vs b
        rb_diff = (r_mean - b_mean) / avg_rgb
        if abs(rb_diff) > 0.08:
            # Gently pull back strong cast (never over-correct warm skin)
            params.temperature = float(np.clip(-rb_diff * 45.0, -18.0, 18.0))
        g_diff = (g_mean - 0.5 * (r_mean + b_mean)) / avg_rgb
        if abs(g_diff) > 0.05:
            params.tint = float(np.clip(g_diff * 55.0, -14.0, 14.0))

    # 6. Face-specific lighting check (if faces were detected)
    if faces:
        face_lums = []
        for fx, fy, fw, fh in faces:
            x0, y0 = max(0, fx), max(0, fy)
            x1, y1 = min(w, fx + fw), min(h, fy + fh)
            if x1 > x0 and y1 > y0:
                face_lums.append(float(np.median(lum[y0:y1, x0:x1])))
        if face_lums:
            min_face_lum = min(face_lums)
            # If face is noticeably darker than background or under-lit (< 115), apply selective face lighting
            if min_face_lum < 118.0 or (p50 > 135.0 and min_face_lum < p50 - 18.0):
                deficit = max(118.0 - min_face_lum, p50 - min_face_lum)
                params.selective_face_lighting = float(np.clip(deficit * 0.55, 8.0, 35.0))

    # 7. Conservative print sharpness & vibrance
    params.vibrance = 5.0
    params.sharpness = 12.0

    return params


def apply_selective_face_lighting(
    img: Image.Image,
    faces: list[tuple[int, int, int, int]],
    strength: float,
    ref_size: tuple[int, int] | None = None,
) -> Image.Image:
    """
    Brighten only shadowed areas within detected face regions using a soft elliptical
    feathered mask, leaving the rest of the image and bright skin highlights untouched.
    """
    if strength <= 0 or not faces:
        return img

    has_alpha = img.mode == "RGBA"
    alpha_ch = img.getchannel("A") if has_alpha else None
    rgb_img = img.convert("RGB")
    arr = np.asarray(rgb_img, dtype=np.float32)
    h, w = arr.shape[:2]

    sx = (w / ref_size[0]) if (ref_size and ref_size[0] > 0) else 1.0
    sy = (h / ref_size[1]) if (ref_size and ref_size[1] > 0) else 1.0

    face_mask = np.zeros((h, w), dtype=np.float32)
    for fx, fy, fw, fh in faces:
        cx = int(round((fx + fw * 0.5) * sx))
        cy = int(round((fy + fh * 0.5) * sy))
        rx = max(4, int(round(fw * 0.58 * sx)))
        ry = max(4, int(round(fh * 0.65 * sy)))
        cv2.ellipse(face_mask, (cx, cy), (rx, ry), 0, 0, 360, 1.0, -1)

    # Feather the mask smoothly
    k = max(15, int(min(w, h) * 0.06) | 1)
    face_mask = cv2.GaussianBlur(face_mask, (k, k), 0)

    # Only lift darker/shadowed pixels inside the face (protect already-bright skin)
    lum = (0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]) / 255.0
    shadow_weight = np.power(np.clip(1.0 - lum, 0.0, 1.0), 1.35)

    gain = 1.0 + (strength / 100.0) * 0.42 * face_mask * shadow_weight
    arr = np.clip(arr * gain[:, :, None], 0.0, 255.0)

    out = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    if has_alpha and alpha_ch is not None:
        out = out.convert("RGBA")
        out.putalpha(alpha_ch)
    return out
