"""Tests for Smart Auto Correction Engine & Selective Face Lighting."""

from __future__ import annotations

import numpy as np
from PIL import Image

from app.core.smart_auto import (
    analyze_and_compute_smart_auto,
    apply_selective_face_lighting,
)


def test_smart_auto_lifts_underexposed_conservatively() -> None:
    dark = Image.new("RGB", (200, 200), (55, 50, 48))
    params = analyze_and_compute_smart_auto(dark)
    assert params.smart_auto_applied is True
    assert params.brightness > 0
    assert params.shadows > 0
    # Never artificially over-brightens
    assert params.brightness <= 25.0


def test_smart_auto_protects_overexposed_highlights() -> None:
    bright = Image.new("RGB", (200, 200), (242, 240, 238))
    params = analyze_and_compute_smart_auto(bright)
    assert params.highlights < 0
    assert params.brightness <= 0


def test_selective_face_lighting_only_affects_face_region(dark_face_image: Image.Image) -> None:
    faces = [(200, 150, 200, 240)]
    out = apply_selective_face_lighting(dark_face_image, faces, strength=60.0)
    in_arr = np.asarray(dark_face_image)
    out_arr = np.asarray(out)

    # Face center should become noticeably brighter
    assert out_arr[270, 300].mean() > in_arr[270, 300].mean() + 8.0
    # Far background corner should remain unchanged
    assert np.allclose(out_arr[20, 20], in_arr[20, 20], atol=1)
