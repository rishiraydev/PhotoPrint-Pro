"""Generate a clean, minimal Photo + Printer logo.png and multi-size Windows icon.ico."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def generate_logo_and_icon(assets_dir: Path) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    # Render at 1024x1024 and downsample with LANCZOS for crisp anti-aliased edges
    s = 1024
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Clean rounded-square professional blue background (#2563EB)
    m = 56
    d.rounded_rectangle([(m, m), (s - m, s - m)], radius=200, fill=(37, 99, 235, 255))

    # Minimal Printer Body (clean white pill/rounded rect in lower half)
    d.rounded_rectangle(
        [(200, 440), (824, 720)],
        radius=64,
        fill=(255, 255, 255, 255),
    )

    # Top Paper / Photo Feed Slot (photo emerging from top)
    d.rounded_rectangle(
        [(310, 210), (714, 480)],
        radius=36,
        fill=(248, 250, 252, 255),
        outline=(219, 234, 254, 255),
        width=12,
    )

    # Minimal Photo Frame inside emerging sheet
    d.rounded_rectangle(
        [(348, 248), (676, 440)],
        radius=20,
        fill=(219, 234, 254, 255),
    )
    # Minimal sun + horizon inside photo
    d.ellipse([(384, 278), (446, 340)], fill=(245, 158, 11, 255))
    d.polygon([(354, 434), (478, 326), (594, 434)], fill=(59, 130, 246, 255))
    d.polygon([(504, 434), (602, 346), (670, 434)], fill=(29, 78, 216, 255))

    # Printer Front Output Slot (deep navy #0F172A)
    d.rounded_rectangle(
        [(290, 560), (734, 624)],
        radius=20,
        fill=(15, 23, 42, 255),
    )

    # Printed Photo Sheet coming out of front slot
    d.rounded_rectangle(
        [(336, 586), (688, 814)],
        radius=24,
        fill=(255, 255, 255, 255),
        outline=(226, 232, 240, 255),
        width=10,
    )
    # Subtle lines on output sheet
    d.rounded_rectangle([(384, 636), (640, 744)], radius=14, fill=(239, 246, 255, 255))

    # Small green status dot on printer top-right
    d.ellipse([(736, 484), (772, 520)], fill=(16, 185, 129, 255))

    logo_512 = img.resize((512, 512), Image.Resampling.LANCZOS)
    logo_path = assets_dir / "logo.png"
    logo_512.save(logo_path, format="PNG")

    ico_path = assets_dir / "icon.ico"
    logo_512.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated minimal logo: {logo_path} and {ico_path}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    generate_logo_and_icon(root / "assets")
