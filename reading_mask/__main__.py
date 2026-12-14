"""Module execution entry point (`python -m reading_mask`)."""

from __future__ import annotations

from reading_mask.app import ReadingMaskApp


def main() -> None:
    """Launch the Reading Mask application."""
    ReadingMaskApp().run()


if __name__ == "__main__":
    main()
