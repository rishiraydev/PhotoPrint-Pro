"""Independent, lazy-loaded AI Background Removal & Alpha Edge Refinement Engine.

Design guarantees:
- Lazy-loaded: ONNX Runtime & u2netp.onnx (~4.7 MB, Apache-2.0) are loaded ONLY when
  the Image Background Remover is used, keeping PhotoPrint Pro startup & printing fast.
- 100% Offline: Bundled locally in assets/models/u2netp.onnx with OpenCV GrabCut fallback.
- Quality Preservation: AI is used strictly to generate a foreground alpha mask;
  original RGB pixels, facial identity, skin texture, and resolution are never regenerated.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np
from PIL import Image

from app.core.color_engine import apply_edit_params
from app.core.face_bg import apply_geometry_and_crop, detect_faces, remove_background_offline
from app.core.models import CropGeometry, EditParams
from app.core.smart_auto import apply_selective_face_lighting

_U2NETP_SESSION = None


def _get_u2netp_path() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "assets" / "models" / "u2netp.onnx"
    return Path(__file__).resolve().parents[2] / "assets" / "models" / "u2netp.onnx"


def _load_u2netp_session():
    global _U2NETP_SESSION
    if _U2NETP_SESSION is not None:
        return _U2NETP_SESSION
    model_path = _get_u2netp_path()
    if not model_path.is_file():
        return None
    try:
        import onnxruntime as ort  # lazy import

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        _U2NETP_SESSION = ort.InferenceSession(
            str(model_path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        return _U2NETP_SESSION
    except Exception:
        return None


@dataclass
class BgEditorState:
    """Independent non-destructive state for the Image Background Remover dialog."""

    bg_mode: str = "Transparent"  # "Transparent", "White", "Blue", "Red", "Gray", "Custom"
    bg_color_rgb: tuple[int, int, int] = (255, 255, 255)
    hair_refinement: int = 35     # 0..100
    edge_smoothing: int = 2       # 0..20

    # Crop & Geometry
    crop_x: float = 0.0
    crop_y: float = 0.0
    crop_w: float = 1.0
    crop_h: float = 1.0
    rotate_90: int = 0
    straighten_deg: float = 0.0
    flip_h: bool = False
    flip_v: bool = False

    # Tone & Color
    brightness: float = 0.0
    contrast: float = 0.0
    highlights: float = 0.0
    shadows: float = 0.0
    saturation: float = 0.0
    face_glow: int = 0            # 0..100 (natural face shadow lift & midtone glow)

    # Alpha mask (uint8 HxW in oriented source space; None = full opaque)
    alpha_mask: Optional[np.ndarray] = field(default=None, repr=False)

    def clone_without_mask(self) -> "BgEditorState":
        import copy

        m = self.alpha_mask
        self.alpha_mask = None
        c = copy.deepcopy(self)
        self.alpha_mask = m
        c.alpha_mask = m.copy() if m is not None else None
        return c


def predict_foreground_mask(
    img: Image.Image,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> tuple[np.ndarray, str]:
    """
    Generate a high-precision foreground alpha mask (uint8 HxW, 0=BG, 255=FG)
    using u2netp.onnx (CPU) with OpenCV GrabCut fallback.
    """
    if cancel_check and cancel_check():
        raise InterruptedError("Cancelled.")
    if progress_cb:
        progress_cb(10, 100, "Loading offline AI segmentation model...")

    rgb = np.asarray(img.convert("RGB"))
    h, w = rgb.shape[:2]

    sess = _load_u2netp_session()
    if sess is not None:
        if cancel_check and cancel_check():
            raise InterruptedError("Cancelled.")
        if progress_cb:
            progress_cb(35, 100, "Analyzing foreground & hair boundary...")

        # U2Net-P standard 320x320 ImageNet normalization
        inp_sz = (320, 320)
        resized = cv2.resize(rgb, inp_sz, interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        norm = (resized - mean) / std
        nchw = np.transpose(norm, (2, 0, 1))[None, ...]

        if cancel_check and cancel_check():
            raise InterruptedError("Cancelled.")
        if progress_cb:
            progress_cb(65, 100, "Generating precision alpha mask...")

        inp_name = sess.get_inputs()[0].name
        preds = sess.run(None, {inp_name: nchw})[0]
        pred = np.squeeze(preds)
        mn, mx = float(pred.min()), float(pred.max())
        if mx - mn > 1e-6:
            pred = (pred - mn) / (mx - mn)
        else:
            pred = np.zeros_like(pred)

        mask = cv2.resize(pred, (w, h), interpolation=cv2.INTER_CUBIC)
        mask_u8 = np.clip(mask * 255.0, 0, 255).astype(np.uint8)
        if progress_cb:
            progress_cb(100, 100, "AI mask ready.")
        return mask_u8, "AI (U2Net-P Offline)"

    # Fallback: OpenCV GrabCut
    if progress_cb:
        progress_cb(50, 100, "Running OpenCV GrabCut segmentation...")
    bg_comp = remove_background_offline(img, bg_color_rgb=(0, 0, 0), edge_feather=2)
    # Derive mask by comparing against white/black or running GrabCut directly
    gray = cv2.cvtColor(np.asarray(bg_comp), cv2.COLOR_RGB2GRAY)
    mask_u8 = np.where(gray > 4, 255, 0).astype(np.uint8)
    if progress_cb:
        progress_cb(100, 100, "Segmentation ready (OpenCV fallback).")
    return mask_u8, "OpenCV GrabCut (Fallback)"


def refine_alpha_mask(
    rgb: np.ndarray,
    alpha_u8: np.ndarray,
    hair_refinement: int = 35,
    edge_smoothing: int = 2,
) -> np.ndarray:
    """
    Refine foreground boundary & hair edges using edge-preserving bilateral filtering
    guided by boundary band, without altering interior face/clothing pixels.
    """
    h, w = rgb.shape[:2]
    if alpha_u8.shape[:2] != (h, w):
        alpha_u8 = cv2.resize(alpha_u8, (w, h), interpolation=cv2.INTER_LINEAR)

    out = alpha_u8.copy()

    # 1. Hair & boundary refinement: sharpen interior alpha & preserve soft edge band
    if hair_refinement > 0:
        # Compute boundary band where 10 < alpha < 245 or around edges
        kernel = np.ones((5, 5), np.uint8)
        dil = cv2.dilate(out, kernel, iterations=2)
        ero = cv2.erode(out, kernel, iterations=2)
        band = (dil > 20) & (ero < 235)

        # Bilateral smooth the alpha only along the boundary band
        sigma_s = 2.0 + (hair_refinement / 100.0) * 6.0
        refined = cv2.bilateralFilter(out, d=7, sigmaColor=40.0, sigmaSpace=sigma_s)
        # Contrast-stretch slightly to reduce hazy halos while keeping hair strands
        f = refined.astype(np.float32) / 255.0
        gain = 1.0 + (hair_refinement / 100.0) * 0.6
        f = np.clip((f - 0.5) * gain + 0.5, 0.0, 1.0)
        refined_u8 = (f * 255.0).astype(np.uint8)
        out = np.where(band, refined_u8, out)

    # 2. Edge smoothing (feathers only the outer edge, never interior)
    if edge_smoothing > 0:
        k = int(edge_smoothing) * 2 + 1
        blurred = cv2.GaussianBlur(out, (k, k), 0)
        kernel = np.ones((3, 3), np.uint8)
        edge_zone = (cv2.dilate(out, kernel, iterations=1) - cv2.erode(out, kernel, iterations=1)) > 10
        out = np.where(edge_zone, blurred, out)

    return out


def render_bg_editor_output(
    source_img: Image.Image,
    state: BgEditorState,
    preserve_transparent: bool = True,
    detected_faces: Optional[list[tuple[int, int, int, int]]] = None,
    face_ref_size: Optional[tuple[int, int]] = None,
) -> Image.Image:
    """
    Apply alpha mask + background replacement + geometry/crop + Face Glow + tonal adjustments
    non-destructively on source_img (works for both preview proxy & full-res original).
    """
    rgb_img = source_img.convert("RGB")
    rgb_arr = np.asarray(rgb_img)

    # 0. Natural Face Glow & Shadow Removal on original RGB before compositing
    #    (preserves background & hair mask cleanly, lifts facial shadows without artificial whitening)
    if state.face_glow > 0:
        faces = detected_faces if detected_faces is not None else detect_faces(rgb_img)
        if faces:
            # Selective face lighting lifts dark facial shadows + gentle midtone warmth
            rgb_img = apply_selective_face_lighting(
                rgb_img, faces, strength=float(state.face_glow), ref_size=face_ref_size or rgb_img.size
            )
            glow_ep = EditParams(
                preset_name="Manual Pro",
                shadows=(state.face_glow / 100.0) * 14.0,
                highlights=-(state.face_glow / 100.0) * 8.0,
                vibrance=(state.face_glow / 100.0) * 6.0,
            )
            rgb_img = apply_edit_params(rgb_img, glow_ep)
        else:
            # Fallback if no face detected: gentle highlight-protected shadow lift
            glow_ep = EditParams(
                preset_name="Manual Pro",
                shadows=(state.face_glow / 100.0) * 24.0,
                highlights=-(state.face_glow / 100.0) * 8.0,
            )
            rgb_img = apply_edit_params(rgb_img, glow_ep)
        rgb_arr = np.asarray(rgb_img)

    # 1. Composite alpha mask if present
    if state.alpha_mask is not None:
        refined_alpha = refine_alpha_mask(
            rgb_arr,
            state.alpha_mask,
            hair_refinement=state.hair_refinement,
            edge_smoothing=state.edge_smoothing,
        )
        if state.bg_mode == "Transparent" and preserve_transparent:
            rgba = rgb_img.convert("RGBA")
            rgba.putalpha(Image.fromarray(refined_alpha, mode="L"))
            composited = rgba
        else:
            alpha_f = refined_alpha.astype(np.float32) / 255.0
            bg_col = (255, 255, 255) if state.bg_mode == "Transparent" else state.bg_color_rgb
            bg = np.full_like(rgb_arr, bg_col, dtype=np.float32)
            comp = rgb_arr.astype(np.float32) * alpha_f[:, :, None] + bg * (1.0 - alpha_f[:, :, None])
            composited = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")
    else:
        composited = rgb_img.copy()

    # 2. Geometry & Crop
    geom = CropGeometry(
        crop_x=state.crop_x,
        crop_y=state.crop_y,
        crop_w=state.crop_w,
        crop_h=state.crop_h,
        rotate_90=state.rotate_90,
        straighten_deg=state.straighten_deg,
        flip_h=state.flip_h,
        flip_v=state.flip_v,
        aspect_lock=False,
        bg_remove_enabled=False,
    )
    has_alpha = composited.mode == "RGBA"
    if has_alpha:
        alpha_ch = composited.getchannel("A")
        rgb_part = apply_geometry_and_crop(composited.convert("RGB"), geom, target_aspect=None)
        alpha_part = apply_geometry_and_crop(alpha_ch.convert("RGB"), geom, target_aspect=None).convert("L")
        geom_img = rgb_part.convert("RGBA")
        geom_img.putalpha(alpha_part)
    else:
        geom_img = apply_geometry_and_crop(composited, geom, target_aspect=None)

    # 3. Tone & Color Adjustments
    ep = EditParams(
        preset_name="Manual Pro",
        brightness=state.brightness,
        contrast=state.contrast,
        highlights=state.highlights,
        shadows=state.shadows,
        saturation=state.saturation,
    )
    return apply_edit_params(geom_img, ep)
