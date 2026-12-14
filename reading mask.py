"""Entry point for the Reading Mask desktop overlay application."""

from __future__ import annotations

from reading_mask.app import ReadingMaskApp


def main() -> None:
    """Launch the Reading Mask application."""
    ReadingMaskApp().run()


if __name__ == "__main__":
    main()
