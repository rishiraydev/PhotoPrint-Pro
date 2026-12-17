"""Non-destructive color, tone, and detail processing engine using NumPy & OpenCV."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from app.core.models import CalibrationProfile, EditParams


def get_preset_params(preset_name: str) -> EditParams:
    """Return a fresh EditParams configured for the given preset name."""
    if preset_name == "Original Quality":
        return EditParams(preset_name="Original Quality")

    if preset_name == "Natural Balance":
        # Conservative default: gentle shadow lift & clarity without over-processing
        return EditParams(
            preset_name="Natural Balance",
            contrast=4.0,
            shadows=8.0,
            highlights=-5.0,
            vibrance=6.0,
            sharpness=12.0,
            white_balance_auto=False,
        )

    if preset_name == "Passport Optimized":
        return EditParams(
            preset_name="Passport Optimized",
            brightness=3.0,
            contrast=6.0,
            highlights=-10.0,
            shadows=14.0,
            vibrance=3.0,
            sharpness=18.0,
            shadow_reduction=15.0,
            selective_face_lighting=18.0,
            white_balance_auto=True,
        )

    if preset_name == "Photo Restoration":
        return EditParams(
            preset_name="Photo Restoration",
            contrast=10.0,
            highlights=-8.0,
            shadows=16.0,
            clarity=10.0,
            noise_reduction=22.0,
            sharpness=20.0,
            vibrance=10.0,
            white_balance_auto=True,
        )

    return EditParams(preset_name="Manual Pro")


def _auto_white_balance_grayworld_conservative(rgb_f: np.ndarray) -> np.ndarray:
    """
    Conservative gray-world white balance (blended 45% to preserve natural skin warmth
    and avoid stripping intentional warm/cool lighting).
    """
    means = rgb_f.mean(axis=(0, 1))
    avg = float(means.mean())
    if avg < 1e-3:
        return rgb_f
    gains = avg / np.maximum(means, 1e-3)
    gains = np.clip(gains, 0.85, 1.18)
    # Blend 45% toward neutral to keep skin tones natural
    gains = 1.0 + 0.45 * (gains - 1.0)
    return np.clip(rgb_f * gains[None, None, :], 0.0, 255.0)


def apply_edit_params(
    img: Image.Image,
    params: EditParams,
    calibration: CalibrationProfile | None = None,
    apply_calibration: bool = False,
) -> Image.Image:
    """
    Apply all non-destructive tonal, color, and detail adjustments to an image.
    Preserves alpha channel if present. Works on both preview proxies and full-res images.
    """
    has_alpha = img.mode == "RGBA"
    alpha_ch = img.getchannel("A") if has_alpha else None
    rgb_img = img.convert("RGB")

    # Fast path for completely untouched Original Quality without calibration
    if (
        not apply_calibration
        and params.preset_name == "Original Quality"
        and params.brightness == 0
        and params.contrast == 0
        and params.exposure == 0
        and params.highlights == 0
        and params.shadows == 0
        and params.whites == 0
        and params.blacks == 0
        and abs(params.gamma - 1.0) < 1e-3
        and params.saturation == 0
        and params.vibrance == 0
        and params.temperature == 0
        and params.tint == 0
        and not params.white_balance_auto
        and params.color_balance_r == 0
        and params.color_balance_g == 0
        and params.color_balance_b == 0
        and params.sharpness == 0
        and params.clarity == 0
        and params.noise_reduction == 0
        and params.shadow_reduction == 0
    ):
        out = rgb_img.copy()
        if has_alpha and alpha_ch is not None:
            out = out.convert("RGBA")
            out.putalpha(alpha_ch)
        return out

    arr = np.asarray(rgb_img, dtype=np.float32)

    # 1. Noise Reduction (edge-preserving bilateral filter, mild so skin texture stays intact)
    if params.noise_reduction > 0:
        strength = float(params.noise_reduction) / 100.0
        sigma_color = 12.0 + strength * 35.0
        sigma_space = 3.0 + strength * 5.0
        denoised = cv2.bilateralFilter(
            arr.astype(np.uint8), d=5, sigmaColor=sigma_color, sigmaSpace=sigma_space
        ).astype(np.float32)
        arr = arr * (1.0 - 0.65 * strength) + denoised * (0.65 * strength)

    # 2. Auto White Balance (conservative)
    if params.white_balance_auto:
        arr = _auto_white_balance_grayworld_conservative(arr)

    # 3. Temperature & Tint + Color Balance
    temp = params.temperature + (calibration.temp_comp if (apply_calibration and calibration) else 0.0)
    tint = params.tint + (calibration.tint_comp if (apply_calibration and calibration) else 0.0)
    if temp != 0 or tint != 0 or params.color_balance_r != 0 or params.color_balance_g != 0 or params.color_balance_b != 0:
        r_gain = 1.0 + (temp / 100.0) * 0.16 + (params.color_balance_r / 100.0) * 0.25
        g_gain = 1.0 - (tint / 100.0) * 0.14 + (params.color_balance_g / 100.0) * 0.25
        b_gain = 1.0 - (temp / 100.0) * 0.16 + (tint / 100.0) * 0.10 + (params.color_balance_b / 100.0) * 0.25
        gains = np.array([r_gain, g_gain, b_gain], dtype=np.float32)
        arr = np.clip(arr * gains[None, None, :], 0.0, 255.0)

    # 4. Exposure (EV) & Brightness
    brightness = params.brightness + (calibration.brightness_comp if (apply_calibration and calibration) else 0.0)
    if params.exposure != 0:
        arr = arr * (2.0 ** float(params.exposure))
    if brightness != 0:
        arr = arr + (brightness * 1.25)
    arr = np.clip(arr, 0.0, 255.0)

    # 5. Gamma
    gamma = params.gamma * (calibration.gamma_comp if (apply_calibration and calibration) else 1.0)
    gamma = float(np.clip(gamma, 0.3, 3.0))
    if abs(gamma - 1.0) > 1e-3:
        inv_gamma = 1.0 / gamma
        arr = 255.0 * np.power(np.clip(arr / 255.0, 0.0, 1.0), inv_gamma)

    # 6. Highlights, Shadows, Shadow Reduction, Whites, Blacks (luminance-masked)
    if (
        params.highlights != 0
        or params.shadows != 0
        or params.shadow_reduction != 0
        or params.whites != 0
        or params.blacks != 0
    ):
        norm = arr / 255.0
        lum = 0.2126 * norm[:, :, 0] + 0.7152 * norm[:, :, 1] + 0.0722 * norm[:, :, 2]

        # Smooth masks
        shadow_mask = np.power(np.clip(1.0 - lum, 0.0, 1.0), 1.8)
        highlight_mask = np.power(np.clip(lum, 0.0, 1.0), 1.8)

        total_shadow_lift = (params.shadows / 100.0) * 0.32 + (params.shadow_reduction / 100.0) * 0.28
        hl_adj = (params.highlights / 100.0) * 0.30

        delta = (shadow_mask * total_shadow_lift + highlight_mask * hl_adj) * 255.0
        arr = arr + delta[:, :, None]

        if params.whites != 0:
            white_mask = np.power(np.clip((lum - 0.5) * 2.0, 0.0, 1.0), 1.5)
            arr = arr + white_mask[:, :, None] * (params.whites / 100.0) * 40.0
        if params.blacks != 0:
            black_mask = np.power(np.clip((0.5 - lum) * 2.0, 0.0, 1.0), 1.5)
            arr = arr + black_mask[:, :, None] * (params.blacks / 100.0) * 40.0

        arr = np.clip(arr, 0.0, 255.0)

    # 7. Contrast
    contrast = params.contrast + (calibration.contrast_comp if (apply_calibration and calibration) else 0.0)
    if contrast != 0:
        factor = 1.0 + (contrast / 100.0) * 0.65
        arr = np.clip((arr - 127.5) * factor + 127.5, 0.0, 255.0)

    # 8. Saturation & Vibrance (skin-tone-safe vibrance)
    sat = params.saturation + (calibration.saturation_comp if (apply_calibration and calibration) else 0.0)
    if sat != 0 or params.vibrance != 0:
        hsv = cv2.cvtColor(arr.astype(np.uint8), cv2.COLOR_RGB2HSV).astype(np.float32)
        s_ch = hsv[:, :, 1]
        if sat != 0:
            s_ch = s_ch * (1.0 + sat / 100.0)
        if params.vibrance != 0:
            # Vibrance boosts low-saturation pixels more than already-saturated skin/colors
            low_sat_weight = 1.0 - (s_ch / 255.0)
            s_ch = s_ch + (params.vibrance / 100.0) * 65.0 * low_sat_weight
        hsv[:, :, 1] = np.clip(s_ch, 0.0, 255.0)
        arr = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB).astype(np.float32)

    # 9. Clarity (local midtone contrast via large-radius unsharp mask on luminance)
    if params.clarity != 0:
        c_amt = (params.clarity / 50.0) * 0.35
        blur_large = cv2.GaussianBlur(arr, (0, 0), sigmaX=18.0)
        arr = np.clip(arr + c_amt * (arr - blur_large), 0.0, 255.0)

    # 10. Sharpness (gentle unsharp mask)
    if params.sharpness > 0:
        s_amt = (params.sharpness / 100.0) * 1.15
        blur_small = cv2.GaussianBlur(arr, (0, 0), sigmaX=1.1)
        arr = np.clip(arr + s_amt * (arr - blur_small), 0.0, 255.0)

    out = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    if has_alpha and alpha_ch is not None:
        out = out.convert("RGBA")
        out.putalpha(alpha_ch)
    return out
