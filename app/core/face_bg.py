"""Offline Face Detection, Cropping, Geometry Transforms, Background Removal, and Borders."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw

from app.config import mm_to_pixels
from app.core.models import BorderConfig, CropGeometry


_FACE_CASCADE: Optional[cv2.CascadeClassifier] = None


def _get_face_cascade() -> Optional[cv2.CascadeClassifier]:
    global _FACE_CASCADE
    if _FACE_CASCADE is not None:
        return _FACE_CASCADE
    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    if cascade_path.is_file():
        clf = cv2.CascadeClassifier(str(cascade_path))
        if not clf.empty():
            _FACE_CASCADE = clf
            return _FACE_CASCADE
    return None


def detect_faces(img: Image.Image) -> list[tuple[int, int, int, int]]:
    """
    Detect frontal faces offline using OpenCV Haar Cascade.
    Returns list of (x, y, w, h) in the image's pixel coordinates.
    """
    cascade = _get_face_cascade()
    if cascade is None:
        return []

    w, h = img.size
    # Downscale for fast detection on huge images, then map coordinates back
    max_dim = 900
    scale = 1.0
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        small = img.convert("RGB").resize(
            (max(1, int(w * scale)), max(1, int(h * scale))),
            Image.Resampling.BILINEAR,
        )
    else:
        small = img.convert("RGB")

    gray = cv2.cvtColor(np.asarray(small), cv2.COLOR_RGB2GRAY)
    gray = cv2.equalizeHist(gray)
    min_sz = max(24, int(min(small.size) * 0.08))
    rects = cascade.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(min_sz, min_sz)
    )
    if len(rects) == 0:
        return []

    inv = 1.0 / scale
    faces = [
        (int(round(x * inv)), int(round(y * inv)), int(round(fw * inv)), int(round(fh * inv)))
        for (x, y, fw, fh) in rects
    ]
    # Sort largest face first
    faces.sort(key=lambda r: r[2] * r[3], reverse=True)
    return faces


def compute_auto_face_crop(
    img_w: int,
    img_h: int,
    faces: list[tuple[int, int, int, int]],
    target_aspect: float,
) -> tuple[float, float, float, float]:
    """
    Compute normalized (crop_x, crop_y, crop_w, crop_h) centered on the primary face
    with passport-friendly headroom and shoulder framing, matching target_aspect (w/h).
    """
    if img_w <= 0 or img_h <= 0 or target_aspect <= 0:
        return 0.0, 0.0, 1.0, 1.0

    if not faces:
        # Center crop to target_aspect
        img_aspect = img_w / img_h
        if img_aspect > target_aspect:
            cw = (img_h * target_aspect) / img_w
            ch = 1.0
            cx = (1.0 - cw) * 0.5
            cy = 0.0
        else:
            cw = 1.0
            ch = (img_w / target_aspect) / img_h
            cx = 0.0
            cy = (1.0 - ch) * 0.5
        return cx, cy, cw, ch

    fx, fy, fw, fh = faces[0]
    face_cx = fx + fw * 0.5
    face_cy = fy + fh * 0.45

    # Desired crop height ~ 2.35x face height for standard passport/ID framing
    desired_h_px = min(float(img_h), max(fh * 2.35, min(img_w, img_h) * 0.35))
    desired_w_px = desired_h_px * target_aspect

    if desired_w_px > img_w:
        desired_w_px = float(img_w)
        desired_h_px = desired_w_px / target_aspect
    if desired_h_px > img_h:
        desired_h_px = float(img_h)
        desired_w_px = desired_h_px * target_aspect

    # Place face center around 42% from top for proper headroom
    x0 = face_cx - desired_w_px * 0.5
    y0 = face_cy - desired_h_px * 0.42

    x0 = max(0.0, min(x0, img_w - desired_w_px))
    y0 = max(0.0, min(y0, img_h - desired_h_px))

    return (
        x0 / img_w,
        y0 / img_h,
        desired_w_px / img_w,
        desired_h_px / img_h,
    )


def remove_background_offline(
    img: Image.Image,
    bg_color_rgb: tuple[int, int, int] = (255, 255, 255),
    edge_feather: int = 2,
) -> Image.Image:
    """
    Offline background removal using OpenCV GrabCut initialized with a portrait-aware
    foreground rectangle + soft alpha feathering, composited onto bg_color_rgb.
    """
    rgb = np.asarray(img.convert("RGB"))
    h, w = rgb.shape[:2]

    # Run GrabCut on a working size for speed & clean edges, then upscale mask cleanly
    max_work = 600
    scale = min(1.0, max_work / float(max(w, h)))
    if scale < 1.0:
        work = cv2.resize(
            rgb, (max(16, int(w * scale)), max(16, int(h * scale))), interpolation=cv2.INTER_AREA
        )
    else:
        work = rgb

    wh, ww = work.shape[:2]
    mask = np.zeros((wh, ww), np.uint8)
    bg_model = np.zeros((1, 65), np.float64)
    fg_model = np.zeros((1, 65), np.float64)

    # Portrait-friendly bounding rect (leaves outer border as probable background)
    margin_x = max(2, int(ww * 0.06))
    margin_y_top = max(2, int(wh * 0.04))
    margin_y_bot = max(2, int(wh * 0.02))
    rect = (margin_x, margin_y_top, max(8, ww - 2 * margin_x), max(8, wh - margin_y_top - margin_y_bot))

    try:
        cv2.grabCut(work, mask, rect, bg_model, fg_model, 4, cv2.GC_INIT_WITH_RECT)
        fg_mask = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    except Exception:
        fg_mask = np.full((wh, ww), 255, dtype=np.uint8)

    # Upscale mask back to image size and feather edges
    if scale < 1.0:
        fg_mask = cv2.resize(fg_mask, (w, h), interpolation=cv2.INTER_LINEAR)

    if edge_feather > 0:
        k = edge_feather * 2 + 1
        fg_mask = cv2.GaussianBlur(fg_mask, (k, k), 0)

    alpha = fg_mask.astype(np.float32) / 255.0
    bg = np.full_like(rgb, bg_color_rgb, dtype=np.float32)
    comp = rgb.astype(np.float32) * alpha[:, :, None] + bg * (1.0 - alpha[:, :, None])
    return Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")


def apply_geometry_and_crop(
    img: Image.Image,
    geom: CropGeometry,
    target_aspect: Optional[float] = None,
) -> Image.Image:
    """
    Apply rotation, straightening, flips, crop rectangle, zoom/pan, and optional
    background replacement in a single clean non-destructive pass.
    """
    out = img.copy()

    # 1. Flips
    if geom.flip_h:
        out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if geom.flip_v:
        out = out.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    # 2. 90-degree rotations
    rot = geom.rotate_90 % 360
    if rot == 90:
        out = out.transpose(Image.Transpose.ROTATE_270)
    elif rot == 180:
        out = out.transpose(Image.Transpose.ROTATE_180)
    elif rot == 270:
        out = out.transpose(Image.Transpose.ROTATE_90)

    # 3. Fine straightening
    if abs(geom.straighten_deg) > 0.05:
        out = out.rotate(
            -geom.straighten_deg,
            resample=Image.Resampling.BICUBIC,
            expand=False,
            fillcolor=(255, 255, 255),
        )

    w, h = out.size

    # 4. Crop rect + Zoom/Pan
    cx = max(0.0, min(1.0, geom.crop_x))
    cy = max(0.0, min(1.0, geom.crop_y))
    cw = max(0.05, min(1.0 - cx, geom.crop_w))
    ch = max(0.05, min(1.0 - cy, geom.crop_h))

    if geom.zoom > 1.001:
        zoom = max(1.0, min(4.0, geom.zoom))
        new_cw = cw / zoom
        new_ch = ch / zoom
        center_x = cx + cw * 0.5 + geom.pan_x * (cw - new_cw)
        center_y = cy + ch * 0.5 + geom.pan_y * (ch - new_ch)
        cx = max(0.0, min(1.0 - new_cw, center_x - new_cw * 0.5))
        cy = max(0.0, min(1.0 - new_ch, center_y - new_ch * 0.5))
        cw = new_cw
        ch = new_ch

    x0 = int(round(cx * w))
    y0 = int(round(cy * h))
    x1 = max(x0 + 2, int(round((cx + cw) * w)))
    y1 = max(y0 + 2, int(round((cy + ch) * h)))
    out = out.crop((x0, y0, min(w, x1), min(h, y1)))

    # 5. Aspect-lock center fit if target_aspect is specified
    if target_aspect and target_aspect > 0:
        cur_w, cur_h = out.size
        cur_aspect = cur_w / max(1, cur_h)
        if abs(cur_aspect - target_aspect) > 0.01:
            if cur_aspect > target_aspect:
                new_w = max(2, int(round(cur_h * target_aspect)))
                left = (cur_w - new_w) // 2
                out = out.crop((left, 0, left + new_w, cur_h))
            else:
                new_h = max(2, int(round(cur_w / target_aspect)))
                top = (cur_h - new_h) // 2
                out = out.crop((0, top, cur_w, top + new_h))

    # 6. Background removal if enabled
    if geom.bg_remove_enabled:
        out = remove_background_offline(
            out, bg_color_rgb=geom.bg_color_rgb, edge_feather=geom.bg_edge_feather
        )

    return out


def apply_border_and_corners(
    img: Image.Image,
    border: BorderConfig,
    target_w_mm: float,
    target_h_mm: float,
    target_px_w: int,
    target_px_h: int,
) -> Image.Image:
    """Resize photo with Lanczos to exact target pixels and apply optional border/rounded corners."""
    resized = img.convert("RGB").resize((target_px_w, target_px_h), Image.Resampling.LANCZOS)

    ppi_est = target_px_w / max(0.1, target_w_mm / 25.4)
    radius_px = max(0, mm_to_pixels(border.corner_radius_mm, int(round(ppi_est)))) if border.corner_radius_mm > 0 else 0

    if radius_px > 0:
        mask = Image.new("L", (target_px_w, target_px_h), 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle(
            [(0, 0), (target_px_w - 1, target_px_h - 1)], radius=radius_px, fill=255
        )
        white_bg = Image.new("RGB", (target_px_w, target_px_h), (255, 255, 255))
        white_bg.paste(resized, mask=mask)
        resized = white_bg

    if border.enabled and border.thickness_mm > 0:
        thick_px = max(1, int(round((border.thickness_mm / max(0.1, target_w_mm)) * target_px_w)))
        draw = ImageDraw.Draw(resized)
        if radius_px > 0:
            draw.rounded_rectangle(
                [(0, 0), (target_px_w - 1, target_px_h - 1)],
                radius=radius_px,
                outline=border.color_rgb,
                width=thick_px,
            )
        else:
            for i in range(thick_px):
                draw.rectangle(
                    [(i, i), (target_px_w - 1 - i, target_px_h - 1 - i)],
                    outline=border.color_rgb,
                )

    return resized
