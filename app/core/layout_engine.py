"""Smart Auto Layout Engine for multi-photo, multi-page, and mixed-size sheet packing."""

from __future__ import annotations

import math
from typing import Optional

from app.core.models import PhotoItem, PlacedPhoto, PrintLayoutConfig, SheetPage


def get_effective_paper_dimensions(config: PrintLayoutConfig) -> tuple[float, float]:
    """Return (width_mm, height_mm) accounting for Portrait/Landscape orientation."""
    w, h = float(config.paper_width_mm), float(config.paper_height_mm)
    if config.orientation == "Landscape":
        return max(w, h), min(w, h)
    return min(w, h), max(w, h)


def get_printable_bounds(config: PrintLayoutConfig) -> tuple[float, float, float, float]:
    """Return (left_mm, top_mm, usable_w_mm, usable_h_mm)."""
    pw, ph = get_effective_paper_dimensions(config)
    if config.borderless:
        return 0.0, 0.0, pw, ph

    ml = max(0.0, config.margin_left_mm)
    mr = max(0.0, config.margin_right_mm)
    mt = max(0.0, config.margin_top_mm)
    mb = max(0.0, config.margin_bottom_mm)
    usable_w = max(1.0, pw - ml - mr)
    usable_h = max(1.0, ph - mt - mb)
    return ml, mt, usable_w, usable_h


def _best_grid_orientation(
    usable_w: float,
    usable_h: float,
    photo_w: float,
    photo_h: float,
    spacing_x: float,
    spacing_y: float,
) -> tuple[int, int, bool]:
    """
    Determine whether placing photos upright or rotated 90° fits more copies on a sheet.
    Returns (cols, rows, rotated_90). Never stretches or distorts photos.
    """
    def _fit_count(uw: float, uh: float, iw: float, ih: float, sx: float, sy: float) -> tuple[int, int]:
        if iw > uw + 1e-4 or ih > uh + 1e-4:
            return 0, 0
        cols = int(math.floor((uw + sx + 1e-4) / (iw + sx)))
        rows = int(math.floor((uh + sy + 1e-4) / (ih + sy)))
        return max(0, cols), max(0, rows)

    c1, r1 = _fit_count(usable_w, usable_h, photo_w, photo_h, spacing_x, spacing_y)
    c2, r2 = _fit_count(usable_w, usable_h, photo_h, photo_w, spacing_x, spacing_y)

    if c2 * r2 > c1 * r1:
        return c2, r2, True
    return c1, r1, False


def compute_max_copies_per_sheet(config: PrintLayoutConfig) -> int:
    """Compute maximum copies of the configured photo size that fit on one sheet."""
    _, _, uw, uh = get_printable_bounds(config)
    cols, rows, _ = _best_grid_orientation(
        uw,
        uh,
        config.photo_width_mm,
        config.photo_height_mm,
        config.spacing_x_mm,
        config.spacing_y_mm,
    )
    return cols * rows


def generate_layout(
    photos: list[PhotoItem],
    config: PrintLayoutConfig,
    manual_overrides: Optional[dict[str, tuple[float, float]]] = None,
) -> list[SheetPage]:
    """
    Generate one or more SheetPage objects containing PlacedPhoto items.

    Modes:
    - "Auto Fill Sheet": Fills sheet 1 with maximum possible copies.
      If multiple photos are loaded, distributes sheet capacity fairly or uses each photo's copies.
    - "Manual Copies": Places exact `photo.copies` for each photo across as many sheets as needed.
    - "Mixed Photo Sizes": Shelf-packs photos with per-photo custom_width_mm/custom_height_mm.
    - "Manual Positioning": Places photos using manual_overrides {(photo_id, copy_idx) or photo_id: (x_mm, y_mm)}.
    """
    pw, ph = get_effective_paper_dimensions(config)
    left_m, top_m, uw, uh = get_printable_bounds(config)

    if not photos:
        return [SheetPage(page_index=0, paper_width_mm=pw, paper_height_mm=ph, placements=[])]

    # 1. Mixed Photo Sizes (Shelf / Row Packing with automatic rotation check)
    if config.layout_mode == "Mixed Photo Sizes":
        return _pack_mixed_sizes(photos, config, pw, ph, left_m, top_m, uw, uh)

    # 2. Uniform Grid Modes (Auto Fill Sheet, Manual Copies, Manual Positioning)
    item_w = max(1.0, config.photo_width_mm)
    item_h = max(1.0, config.photo_height_mm)
    sx = max(0.0, config.spacing_x_mm)
    sy = max(0.0, config.spacing_y_mm)

    cols, rows, rotated = _best_grid_orientation(uw, uh, item_w, item_h, sx, sy)
    if cols == 0 or rows == 0:
        # Photo is larger than printable area; place 1 centered clipped-warning item
        return [
            SheetPage(
                page_index=0,
                paper_width_mm=pw,
                paper_height_mm=ph,
                placements=[
                    PlacedPhoto(
                        photo_id=photos[0].id,
                        x_mm=left_m,
                        y_mm=top_m,
                        width_mm=min(item_w, uw),
                        height_mm=min(item_h, uh),
                        rotated_90=False,
                        copy_index=0,
                    )
                ],
            )
        ]

    cell_w = item_h if rotated else item_w
    cell_h = item_w if rotated else item_h
    per_sheet = cols * rows
    config.auto_fill_copies = per_sheet

    # Build flat queue of (photo_id, copy_index)
    queue: list[tuple[str, int]] = []
    if config.layout_mode == "Auto Fill Sheet":
        if len(photos) == 1:
            queue = [(photos[0].id, i) for i in range(per_sheet)]
        else:
            # Distribute sheet capacity evenly across all uploaded photos
            idx = 0
            while len(queue) < per_sheet:
                p = photos[idx % len(photos)]
                queue.append((p.id, idx // len(photos)))
                idx += 1
    else:
        for p in photos:
            count = max(1, int(p.copies))
            for c in range(count):
                queue.append((p.id, c))

    pages: list[SheetPage] = []
    total_items = len(queue)
    num_pages = max(1, math.ceil(total_items / per_sheet))

    # Center grid horizontally inside printable area for balanced margins
    grid_total_w = cols * cell_w + max(0, cols - 1) * sx
    x_start = left_m + max(0.0, (uw - grid_total_w) * 0.5)

    for page_idx in range(num_pages):
        chunk = queue[page_idx * per_sheet : (page_idx + 1) * per_sheet]
        placements: list[PlacedPhoto] = []
        for slot_idx, (pid, c_idx) in enumerate(chunk):
            r = slot_idx // cols
            c = slot_idx % cols
            px = x_start + c * (cell_w + sx)
            py = top_m + r * (cell_h + sy)

            if config.layout_mode == "Manual Positioning" and manual_overrides:
                key = f"{pid}:{c_idx}"
                if key in manual_overrides:
                    px, py = manual_overrides[key]
                elif pid in manual_overrides:
                    px, py = manual_overrides[pid]

            placements.append(
                PlacedPhoto(
                    photo_id=pid,
                    x_mm=round(px, 3),
                    y_mm=round(py, 3),
                    width_mm=cell_w,
                    height_mm=cell_h,
                    rotated_90=rotated,
                    copy_index=c_idx,
                )
            )
        pages.append(
            SheetPage(
                page_index=page_idx,
                paper_width_mm=pw,
                paper_height_mm=ph,
                placements=placements,
            )
        )

    return pages


def _pack_mixed_sizes(
    photos: list[PhotoItem],
    config: PrintLayoutConfig,
    pw: float,
    ph: float,
    left_m: float,
    top_m: float,
    uw: float,
    uh: float,
) -> list[SheetPage]:
    """Shelf-packing algorithm for mixed photo sizes across one or more pages."""
    sx = max(0.0, config.spacing_x_mm)
    sy = max(0.0, config.spacing_y_mm)

    items: list[tuple[str, int, float, float]] = []
    for p in photos:
        w_mm = p.custom_width_mm if p.custom_width_mm else config.photo_width_mm
        h_mm = p.custom_height_mm if p.custom_height_mm else config.photo_height_mm
        for c in range(max(1, int(p.copies))):
            items.append((p.id, c, max(1.0, w_mm), max(1.0, h_mm)))

    # Sort tallest first for tighter shelf packing
    items.sort(key=lambda it: max(it[2], it[3]), reverse=True)

    pages: list[SheetPage] = []
    cur_placements: list[PlacedPhoto] = []
    cur_x = left_m
    cur_y = top_m
    row_h = 0.0
    right_limit = left_m + uw
    bottom_limit = top_m + uh

    for pid, c_idx, iw, ih in items:
        rotated = False
        # Rotate 90° if it doesn't fit upright on current row or page
        if cur_x + iw > right_limit + 1e-4 and (cur_x + ih <= right_limit + 1e-4 and ih <= uh):
            iw, ih = ih, iw
            rotated = True

        if cur_x + iw > right_limit + 1e-4:
            # Move to next row
            cur_x = left_m
            cur_y += row_h + sy
            row_h = 0.0

        if cur_y + ih > bottom_limit + 1e-4:
            # Start new page
            pages.append(
                SheetPage(
                    page_index=len(pages),
                    paper_width_mm=pw,
                    paper_height_mm=ph,
                    placements=cur_placements,
                )
            )
            cur_placements = []
            cur_x = left_m
            cur_y = top_m
            row_h = 0.0

        cur_placements.append(
            PlacedPhoto(
                photo_id=pid,
                x_mm=round(cur_x, 3),
                y_mm=round(cur_y, 3),
                width_mm=iw,
                height_mm=ih,
                rotated_90=rotated,
                copy_index=c_idx,
            )
        )
        cur_x += iw + sx
        row_h = max(row_h, ih)

    if cur_placements or not pages:
        pages.append(
            SheetPage(
                page_index=len(pages),
                paper_width_mm=pw,
                paper_height_mm=ph,
                placements=cur_placements,
            )
        )

    return pages
