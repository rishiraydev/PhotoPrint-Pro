"""Tests for non-destructive color engine and presets."""

from __future__ import annotations

import numpy as np
from PIL import Image

from app.core.color_engine import apply_edit_params, get_preset_params
from app.core.models import EditParams


def test_original_quality_is_exact_passthrough() -> None:
    arr = np.random.randint(0, 255, (120, 120, 3), dtype=np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    params = get_preset_params("Original Quality")
    out = apply_edit_params(img, params)
    assert np.array_equal(np.asarray(out), arr)


def test_natural_balance_is_conservative() -> None:
    p = get_preset_params("Natural Balance")
    assert p.preset_name == "Natural Balance"
    assert abs(p.brightness) <= 10
    assert abs(p.contrast) <= 10
    assert p.sharpness <= 20


def test_manual_controls_modify_output_predictably() -> None:
    img = Image.new("RGB", (100, 100), (100, 100, 100))
    bright_p = EditParams(preset_name="Manual Pro", brightness=30.0)
    out_b = apply_edit_params(img, bright_p)
    assert np.asarray(out_b).mean() > 125.0

    warm_p = EditParams(preset_name="Manual Pro", temperature=50.0)
    out_w = np.asarray(apply_edit_params(img, warm_p))
    assert out_w[:, :, 0].mean() > out_w[:, :, 2].mean()
