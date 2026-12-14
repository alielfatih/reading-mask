"""Persistent user configuration for Reading Mask."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re

from reading_mask.shortcuts import default_shortcuts, merge_shortcuts

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

PRESET_COLORS: tuple[tuple[str, str], ...] = (
    ("Classic Black", "#000000"),
    ("Charcoal", "#1E1E24"),
    ("Deep Slate", "#16202E"),
    ("Midnight Navy", "#0B1628"),
    ("Dark Forest", "#10241D"),
    ("Warm Umber", "#2C211B"),
    ("Deep Plum", "#261529"),
    ("Soft Gray", "#3A3F47"),
)


def default_config_path() -> Path:
    """Return the per-user JSON settings path inside APPDATA."""
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home()
    return base / "ReadingMask" / "settings.json"


def normalize_hex_color(color: str, fallback: str = "#000000") -> str:
    """Validate and normalize a #RRGGBB hex color string."""
    cleaned = color.strip()
    if not cleaned.startswith("#"):
        cleaned = f"#{cleaned}"
    if HEX_COLOR_RE.match(cleaned):
        return cleaned.upper()
    return fallback.upper()


@dataclass
class SavedPosition:
    """A named sticky mask center coordinate."""

    name: str
    x: int
    y: int

    def to_dict(self) -> dict[str, object]:
        return {"name": self.name, "x": int(self.x), "y": int(self.y)}

    @classmethod
    def from_dict(cls, data: object) -> SavedPosition | None:
        if not isinstance(data, dict):
            return None
        try:
            x = int(data["x"])
            y = int(data["y"])
        except (KeyError, TypeError, ValueError):
            return None
        name = str(data.get("name", f"Pos ({x}, {y})")).strip() or f"Pos ({x}, {y})"
        return cls(name=name, x=x, y=y)


@dataclass
class AppConfig:
    """User preferences and state persisted across sessions."""

    slit_height: int = 120
    slit_width: int | None = None
    mask_color: str = "#000000"
    alpha: float = 0.68
    blur_level: int = 0
    poll_ms: int = 16
    mode: str = "follow"  # "follow" | "sticky"
    sticky_x: int | None = None
    sticky_y: int | None = None
    step_px: int = 20
    show_drag_handle: bool = True
    drawer_expanded: bool = True
    ctrl_x: int | None = None
    ctrl_y: int | None = None
    saved_positions: list[SavedPosition] = field(default_factory=list)
    shortcuts: dict[str, dict[str, object]] = field(default_factory=default_shortcuts)

    def validate(self) -> None:
        """Clamp and sanitize all configuration fields in-place."""
        self.slit_height = max(40, int(self.slit_height))
        if self.slit_width is not None:
            self.slit_width = max(100, int(self.slit_width))
        self.mask_color = normalize_hex_color(self.mask_color)
        self.alpha = max(0.10, min(0.95, round(float(self.alpha), 2)))
        self.blur_level = max(0, min(5, int(self.blur_level)))
        self.poll_ms = max(8, min(100, int(self.poll_ms)))
        self.mode = "sticky" if self.mode == "sticky" else "follow"
        self.step_px = max(1, min(300, int(self.step_px)))
        self.show_drag_handle = bool(self.show_drag_handle)
        self.drawer_expanded = bool(self.drawer_expanded)
        if self.sticky_x is not None:
            self.sticky_x = int(self.sticky_x)
        if self.sticky_y is not None:
            self.sticky_y = int(self.sticky_y)
        self.shortcuts = merge_shortcuts(self.shortcuts)

    def to_dict(self) -> dict[str, object]:
        """Serialize configuration to a JSON-compatible dictionary."""
        data = asdict(self)
        data["saved_positions"] = [pos.to_dict() for pos in self.saved_positions]
        return data

    @classmethod
    def from_dict(cls, data: object) -> AppConfig:
        """Create a validated AppConfig from a raw JSON dictionary."""
        cfg = cls()
        if not isinstance(data, dict):
            cfg.validate()
            return cfg

        for int_field in (
            "slit_height",
            "slit_width",
            "blur_level",
            "poll_ms",
            "sticky_x",
            "sticky_y",
            "step_px",
            "ctrl_x",
            "ctrl_y",
        ):
            if int_field in data and data[int_field] is not None:
                try:
                    setattr(cfg, int_field, int(data[int_field]))
                except (TypeError, ValueError):
                    pass

        if "alpha" in data:
            try:
                cfg.alpha = float(data["alpha"])
            except (TypeError, ValueError):
                pass

        if "mask_color" in data and isinstance(data["mask_color"], str):
            cfg.mask_color = data["mask_color"]

        if "mode" in data and isinstance(data["mode"], str):
            cfg.mode = data["mode"]

        if "show_drag_handle" in data:
            cfg.show_drag_handle = bool(data["show_drag_handle"])

        if "drawer_expanded" in data:
            cfg.drawer_expanded = bool(data["drawer_expanded"])

        raw_positions = data.get("saved_positions", [])
        if isinstance(raw_positions, list):
            parsed = [SavedPosition.from_dict(item) for item in raw_positions]
            cfg.saved_positions = [pos for pos in parsed if pos is not None]

        if "shortcuts" in data:
            cfg.shortcuts = merge_shortcuts(data["shortcuts"])

        cfg.validate()
        return cfg


def load_config(path: Path | None = None) -> AppConfig:
    """Load configuration from disk, returning defaults if missing or invalid."""
    target = path or default_config_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        cfg = AppConfig()
        cfg.validate()
        return cfg
    return AppConfig.from_dict(raw)


def save_config(config: AppConfig, path: Path | None = None) -> None:
    """Persist configuration safely to disk."""
    target = path or default_config_path()
    config.validate()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_suffix(".tmp")
    tmp_path.write_text(
        json.dumps(config.to_dict(), indent=2),
        encoding="utf-8",
    )
    tmp_path.replace(target)
