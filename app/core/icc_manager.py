"""ICC Color Management and Soft-Proof Print Simulation via Pillow ImageCms."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Optional

from PIL import Image, ImageCms


def get_srgb_profile() -> ImageCms.ImageCmsProfile:
    """Return built-in sRGB ICC profile."""
    return ImageCms.createProfile("sRGB")


def get_srgb_bytes() -> bytes:
    """Return sRGB ICC profile as bytes for embedding in exports."""
    profile = get_srgb_profile()
    return ImageCms.ImageCmsProfile(profile).tobytes()


def describe_icc_profile(icc_bytes: Optional[bytes]) -> str:
    """Return human-readable color profile name from ICC bytes."""
    if not icc_bytes:
        return "sRGB (assumed)"
    try:
        prof = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
        desc = ImageCms.getProfileDescription(prof)
        return desc.strip() if desc else "Embedded ICC"
    except Exception:
        return "Custom ICC"


def convert_to_srgb(img: Image.Image, icc_bytes: Optional[bytes]) -> Image.Image:
    """Convert an image with an embedded ICC profile to sRGB without altering alpha."""
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    if not icc_bytes:
        return img
    try:
        src_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
        dst_profile = get_srgb_profile()
        has_alpha = img.mode == "RGBA"
        rgb_img = img.convert("RGB") if has_alpha else img
        converted = ImageCms.profileToProfile(
            rgb_img,
            src_profile,
            dst_profile,
            renderingIntent=ImageCms.Intent.PERCEPTUAL,
            outputMode="RGB",
        )
        if has_alpha:
            converted = converted.convert("RGBA")
            converted.putalpha(img.getchannel("A"))
        return converted
    except Exception:
        return img


def simulate_icc_print_preview(
    img: Image.Image,
    printer_icc_path: str = "",
    paper_type: str = "Glossy Photo Paper",
) -> Image.Image:
    """
    Simulate how an sRGB image appears when printed using a printer ICC profile
    (or paper-characteristics fallback when no ICC file is loaded).
    Note: Exact screen-to-print matching requires a calibrated monitor & printer ICC.
    """
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    has_alpha = img.mode == "RGBA"
    rgb_img = img.convert("RGB") if has_alpha else img

    if printer_icc_path and Path(printer_icc_path).is_file():
        try:
            srgb = get_srgb_profile()
            printer_prof = ImageCms.getOpenProfile(printer_icc_path)
            # Round-trip soft proof: sRGB -> Printer -> sRGB with relative colorimetric
            to_printer = ImageCms.buildTransformFromOpenProfiles(
                srgb,
                printer_prof,
                "RGB",
                "RGB",
                renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                flags=ImageCms.Flags.BLACKPOINTCOMPENSATION,
            )
            back_to_srgb = ImageCms.buildTransformFromOpenProfiles(
                printer_prof,
                srgb,
                "RGB",
                "RGB",
                renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
            )
            proofed = ImageCms.applyTransform(rgb_img, to_printer)
            proofed = ImageCms.applyTransform(proofed, back_to_srgb)
            if has_alpha:
                proofed = proofed.convert("RGBA")
                proofed.putalpha(img.getchannel("A"))
            return proofed
        except Exception:
            pass

    # Paper-type soft-proof approximation (simulates paper black-point & gamut compression)
    import numpy as np

    arr = np.asarray(rgb_img, dtype=np.float32)
    if paper_type == "Plain Paper":
        # Higher black level (ink spread / paper grey), slightly muted saturation
        arr = arr * 0.86 + 18.0
    elif paper_type == "Matte Photo Paper":
        arr = arr * 0.92 + 10.0
    elif paper_type == "Premium Luster / Satin":
        arr = arr * 0.96 + 5.0
    else:  # Glossy Photo Paper
        arr = arr * 0.98 + 2.0
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    out = Image.fromarray(arr, mode="RGB")
    if has_alpha:
        out = out.convert("RGBA")
        out.putalpha(img.getchannel("A"))
    return out
