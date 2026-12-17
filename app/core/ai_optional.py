"""Optional offline AI enhancement using ONNX Runtime with graceful CPU fallback.

Design notes:
- AI models are completely optional; standard features run fast on low-RAM PCs without them.
- If `onnxruntime` is installed and a compatible `.onnx` model is placed in `assets/models/`,
  it can be used for denoising or 2x/4x upscaling.
- Never claims to hallucinate or recover truly lost photographic detail.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PIL import Image

try:
    import onnxruntime as ort  # type: ignore

    ONNX_AVAILABLE = True
except ImportError:
    ort = None
    ONNX_AVAILABLE = False


def get_models_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "assets" / "models"


def list_available_onnx_models() -> dict[str, Optional[Path]]:
    """Scan assets/models/ for optional ONNX models."""
    models_dir = get_models_dir()
    found: dict[str, Optional[Path]] = {
        "upscale": None,
        "denoise": None,
        "bg_remove": None,
    }
    if not models_dir.is_dir():
        return found

    for p in models_dir.glob("*.onnx"):
        name = p.stem.lower()
        if "upscale" in name or "esrgan" in name or "edsr" in name:
            found["upscale"] = p
        elif "denoise" in name or "dncnn" in name:
            found["denoise"] = p
        elif "bg" in name or "u2net" in name or "modnet" in name:
            found["bg_remove"] = p
    return found


def get_ai_status_summary() -> str:
    if not ONNX_AVAILABLE:
        return "ONNX Runtime not bundled (Fast OpenCV/Lanczos mode active)"
    models = list_available_onnx_models()
    loaded = [k for k, v in models.items() if v is not None]
    if loaded:
        return f"ONNX Runtime ready (Models: {', '.join(loaded)})"
    return "ONNX Runtime ready (No .onnx models in assets/models; fast OpenCV fallback active)"


def run_optional_ai_upscale(img: Image.Image, scale: int = 2) -> tuple[Image.Image, str]:
    """
    Upscale image using an ONNX super-resolution model if available,
    otherwise fall back to high-quality Lanczos resampling.
    Note: Upscaling smooths edges for printing; it cannot recreate lost original detail.
    """
    models = list_available_onnx_models()
    model_path = models.get("upscale")

    if ONNX_AVAILABLE and model_path and model_path.is_file():
        try:
            sess = ort.InferenceSession(
                str(model_path), providers=["CPUExecutionProvider"]
            )
            inp_name = sess.get_inputs()[0].name
            arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
            # NCHW
            nchw = np.transpose(arr, (2, 0, 1))[None, ...]
            out = sess.run(None, {inp_name: nchw})[0][0]
            out = np.clip(np.transpose(out, (1, 2, 0)) * 255.0, 0, 255).astype(np.uint8)
            return Image.fromarray(out, mode="RGB"), f"ONNX Upscale ({model_path.name})"
        except Exception:
            pass

    w, h = img.size
    upscaled = img.resize((w * scale, h * scale), Image.Resampling.LANCZOS)
    return upscaled, "Lanczos Resampling (Standard)"


def run_optional_ai_denoise(img: Image.Image) -> tuple[Image.Image, str]:
    """
    Denoise image using an ONNX denoise model if available,
    otherwise fall back to edge-preserving OpenCV Non-Local Means / Bilateral filter.
    """
    models = list_available_onnx_models()
    model_path = models.get("denoise")

    if ONNX_AVAILABLE and model_path and model_path.is_file():
        try:
            sess = ort.InferenceSession(
                str(model_path), providers=["CPUExecutionProvider"]
            )
            inp_name = sess.get_inputs()[0].name
            arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
            nchw = np.transpose(arr, (2, 0, 1))[None, ...]
            out = sess.run(None, {inp_name: nchw})[0][0]
            out = np.clip(np.transpose(out, (1, 2, 0)) * 255.0, 0, 255).astype(np.uint8)
            return Image.fromarray(out, mode="RGB"), f"ONNX Denoise ({model_path.name})"
        except Exception:
            pass

    arr = np.asarray(img.convert("RGB"))
    denoised = cv2.fastNlMeansDenoisingColored(arr, None, 4, 4, 7, 15)
    return Image.fromarray(denoised, mode="RGB"), "OpenCV NLM Denoise (Standard)"
