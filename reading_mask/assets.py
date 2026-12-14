"""Resource path helpers for both source execution and PyInstaller bundles."""

from __future__ import annotations

from pathlib import Path
import sys


def get_base_dir() -> Path:
    """Return the bundle directory when frozen, or project root otherwise."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def resource_path(relative_path: str) -> Path:
    """Resolve a bundled asset path relative to the application root."""
    return get_base_dir() / relative_path
