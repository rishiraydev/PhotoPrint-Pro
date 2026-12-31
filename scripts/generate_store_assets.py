"""Generate all required Microsoft Store visual assets from assets/logo.png."""

from __future__ import annotations

from pathlib import Path
from PIL import Image


def _place_centered(logo: Image.Image, w: int, h: int, bg_rgba: tuple[int, int, int, int], scale: float = 0.68) -> Image.Image:
    canvas = Image.new("RGBA", (w, h), bg_rgba)
    target = int(min(w, h) * scale)
    resized = logo.resize((target, target), Image.Resampling.LANCZOS)
    ox = (w - target) // 2
    oy = (h - target) // 2
    canvas.paste(resized, (ox, oy), resized)
    return canvas


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    logo_path = root / "assets" / "logo.png"
    out_dir = root / "assets" / "store"
    out_dir.mkdir(parents=True, exist_ok=True)

    logo = Image.open(logo_path).convert("RGBA")

    # Standard MSIX / Partner Center required sizes (100% scale)
    specs = {
        "StoreLogo.png": (50, 50, (0, 0, 0, 0), 0.92),
        "Square44x44Logo.png": (44, 44, (0, 0, 0, 0), 0.92),
        "Square150x150Logo.png": (150, 150, (0, 0, 0, 0), 0.80),
        "Wide310x150Logo.png": (310, 150, (37, 99, 235, 255), 0.72),
        "Square310x310Logo.png": (310, 310, (0, 0, 0, 0), 0.78),
        "SplashScreen.png": (620, 300, (243, 245, 248, 255), 0.60),
        "PartnerCenter_Icon_300x300.png": (300, 300, (0, 0, 0, 0), 0.94),
    }

    for name, (w, h, bg, sc) in specs.items():
        img = _place_centered(logo, w, h, bg, scale=sc)
        img.save(out_dir / name, format="PNG")
        print(f"Created {out_dir / name} ({w}x{h})")


if __name__ == "__main__":
    main()
