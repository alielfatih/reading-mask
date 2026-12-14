"""Generate Microsoft Store / MSIX visual PNG assets from assets/reading_mask.png."""

from __future__ import annotations

from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ICON = ROOT / "assets" / "reading_mask.png"
OUT_DIR = Path(__file__).resolve().parent / "Assets"
BG_COLOR = (24, 26, 31, 255)  # Matches THEME["bg"] (#181A1F)

SCALES = (100, 125, 150, 200, 400)
TARGET_SIZES = (16, 24, 32, 48, 256)


def _render_centered(
    icon: Image.Image,
    width: int,
    height: int,
    *,
    fill_bg: bool,
    padding_ratio: float = 0.16,
) -> Image.Image:
    canvas_bg = BG_COLOR if fill_bg else (0, 0, 0, 0)
    canvas = Image.new("RGBA", (width, height), canvas_bg)
    usable = int(min(width, height) * (1.0 - padding_ratio * 2))
    usable = max(8, usable)
    resized = icon.resize((usable, usable), Image.Resampling.LANCZOS)
    x = (width - usable) // 2
    y = (height - usable) // 2
    canvas.paste(resized, (x, y), resized)
    return canvas


def generate_assets(source: Path = SOURCE_ICON, out_dir: Path = OUT_DIR) -> list[Path]:
    """Create all MSIX tile, app-list, and Partner Center listing PNG assets."""
    if not source.is_file():
        raise FileNotFoundError(f"Source icon not found: {source}")

    out_dir.mkdir(parents=True, exist_ok=True)
    icon = Image.open(source).convert("RGBA")
    written: list[Path] = []

    def _save(name: str, img: Image.Image) -> None:
        dest = out_dir / name
        img.save(dest, format="PNG")
        written.append(dest)

    # Base fallback logos referenced directly in AppxManifest.xml
    _save("Square44x44Logo.png", _render_centered(icon, 44, 44, fill_bg=False, padding_ratio=0.06))
    _save("Square71x71Logo.png", _render_centered(icon, 71, 71, fill_bg=True, padding_ratio=0.18))
    _save("Square150x150Logo.png", _render_centered(icon, 150, 150, fill_bg=True, padding_ratio=0.18))
    _save("Wide310x150Logo.png", _render_centered(icon, 310, 150, fill_bg=True, padding_ratio=0.18))
    _save("StoreLogo.png", _render_centered(icon, 50, 50, fill_bg=False, padding_ratio=0.06))

    # Scaled variants
    for scale in SCALES:
        factor = scale / 100.0
        _save(
            f"Square44x44Logo.scale-{scale}.png",
            _render_centered(icon, round(44 * factor), round(44 * factor), fill_bg=False, padding_ratio=0.06),
        )
        _save(
            f"Square71x71Logo.scale-{scale}.png",
            _render_centered(icon, round(71 * factor), round(71 * factor), fill_bg=True, padding_ratio=0.18),
        )
        _save(
            f"Square150x150Logo.scale-{scale}.png",
            _render_centered(icon, round(150 * factor), round(150 * factor), fill_bg=True, padding_ratio=0.18),
        )
        _save(
            f"Wide310x150Logo.scale-{scale}.png",
            _render_centered(icon, round(310 * factor), round(150 * factor), fill_bg=True, padding_ratio=0.18),
        )
        _save(
            f"StoreLogo.scale-{scale}.png",
            _render_centered(icon, round(50 * factor), round(50 * factor), fill_bg=False, padding_ratio=0.06),
        )

    # Unplated target-size icons for Windows taskbar & Start menu
    for tsize in TARGET_SIZES:
        _save(
            f"Square44x44Logo.targetsize-{tsize}_altform-unplated.png",
            _render_centered(icon, tsize, tsize, fill_bg=False, padding_ratio=0.04),
        )

    # 300x300 icon for Partner Center Store listing upload
    _save("StoreListingIcon_300x300.png", _render_centered(icon, 300, 300, fill_bg=False, padding_ratio=0.04))
    return written


if __name__ == "__main__":
    files = generate_assets()
    print(f"Generated {len(files)} Store/MSIX PNG assets in {OUT_DIR}")
