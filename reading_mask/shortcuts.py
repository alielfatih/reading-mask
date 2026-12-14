"""Shortcut definitions, canonical formatting, Tkinter bindings, and Win32 VK mapping."""

from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from typing import Iterable


@dataclass(frozen=True)
class ActionSpec:
    """Metadata and default binding for a user-configurable action."""

    action_id: str
    label: str
    category: str
    default_key: str
    default_global: bool = False


ACTION_SPECS: tuple[ActionSpec, ...] = (
    ActionSpec("toggle_mask", "Show / Hide Mask", "General", "Space"),
    ActionSpec("toggle_sticky", "Toggle Sticky / Follow Mode", "Position", "s"),
    ActionSpec("move_up", "Move Mask Up (Sticky)", "Position", "Up"),
    ActionSpec("move_down", "Move Mask Down (Sticky)", "Position", "Down"),
    ActionSpec("move_left", "Move Mask Left (Sticky)", "Position", "Left"),
    ActionSpec("move_right", "Move Mask Right (Sticky)", "Position", "Right"),
    ActionSpec("pick_position", "Pick Position on Screen", "Position", "p"),
    ActionSpec("height_inc", "Increase Slit Height", "Slit Size", "+"),
    ActionSpec("height_dec", "Decrease Slit Height", "Slit Size", "-"),
    ActionSpec("width_inc", "Increase Slit Width", "Slit Size", "]"),
    ActionSpec("width_dec", "Decrease Slit Width", "Slit Size", "["),
    ActionSpec("width_full", "Reset to Full Width", "Slit Size", "0"),
    ActionSpec("opacity_inc", "Increase Opacity", "Appearance", "."),
    ActionSpec("opacity_dec", "Decrease Opacity", "Appearance", ","),
    ActionSpec("blur_inc", "Increase Blur", "Appearance", "b"),
    ActionSpec("blur_dec", "Decrease Blur", "Appearance", "Shift+B"),
    ActionSpec("pick_color", "Select Mask Color", "Appearance", "c"),
    ActionSpec("quit_app", "Quit Application", "General", "Ctrl+Q"),
)

ACTION_MAP: dict[str, ActionSpec] = {spec.action_id: spec for spec in ACTION_SPECS}

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MODIFIER_KEYSYMS = {
    "Control_L",
    "Control_R",
    "Shift_L",
    "Shift_R",
    "Alt_L",
    "Alt_R",
    "Super_L",
    "Super_R",
    "Win_L",
    "Win_R",
    "Meta_L",
    "Meta_R",
}

_MOD_ALIASES = {
    "ctrl": "Ctrl",
    "control": "Ctrl",
    "alt": "Alt",
    "shift": "Shift",
    "win": "Win",
    "super": "Win",
}

_SPECIAL_KEY_CANONICAL = {
    "space": "Space",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "return": "Enter",
    "enter": "Enter",
    "escape": "Esc",
    "esc": "Esc",
    "tab": "Tab",
    "backspace": "Backspace",
    "delete": "Delete",
    "insert": "Insert",
    "home": "Home",
    "end": "End",
    "prior": "PageUp",
    "pageup": "PageUp",
    "next": "PageDown",
    "pagedown": "PageDown",
    "plus": "+",
    "kp_add": "+",
    "minus": "-",
    "kp_subtract": "-",
    "bracketleft": "[",
    "bracketright": "]",
    "period": ".",
    "comma": ",",
    "semicolon": ";",
    "apostrophe": "'",
    "slash": "/",
    "backslash": "\\",
    "equal": "=",
    "grave": "`",
}

_CANONICAL_TO_TK = {
    "Space": ["<space>"],
    "Up": ["<Up>"],
    "Down": ["<Down>"],
    "Left": ["<Left>"],
    "Right": ["<Right>"],
    "Enter": ["<Return>"],
    "Esc": ["<Escape>"],
    "Tab": ["<Tab>"],
    "Backspace": ["<BackSpace>"],
    "Delete": ["<Delete>"],
    "Insert": ["<Insert>"],
    "Home": ["<Home>"],
    "End": ["<End>"],
    "PageUp": ["<Prior>"],
    "PageDown": ["<Next>"],
    "+": ["<plus>", "<KP_Add>"],
    "-": ["<minus>", "<KP_Subtract>"],
    "[": ["<bracketleft>"],
    "]": ["<bracketright>"],
    ".": ["<period>"],
    ",": ["<comma>"],
    ";": ["<semicolon>"],
    "'": ["<apostrophe>"],
    "/": ["<slash>"],
    "\\": ["<backslash>"],
    "=": ["<equal>"],
    "`": ["<grave>"],
}

_CANONICAL_TO_VK: dict[str, tuple[int, int]] = {
    # key -> (extra_modifiers, vk_code)
    "Space": (0, 0x20),
    "Up": (0, 0x26),
    "Down": (0, 0x28),
    "Left": (0, 0x25),
    "Right": (0, 0x27),
    "Enter": (0, 0x0D),
    "Esc": (0, 0x1B),
    "Tab": (0, 0x09),
    "Backspace": (0, 0x08),
    "Delete": (0, 0x2E),
    "Insert": (0, 0x2D),
    "Home": (0, 0x24),
    "End": (0, 0x23),
    "PageUp": (0, 0x21),
    "PageDown": (0, 0x22),
    "+": (0, 0xBB),  # VK_OEM_PLUS
    "=": (0, 0xBB),
    "-": (0, 0xBD),  # VK_OEM_MINUS
    "[": (0, 0xDB),
    "]": (0, 0xDD),
    ".": (0, 0xBE),
    ",": (0, 0xBC),
    ";": (0, 0xBA),
    "'": (0, 0xDE),
    "/": (0, 0xBF),
    "\\": (0, 0xDC),
    "`": (0, 0xC0),
}
for _i in range(1, 13):
    _CANONICAL_TO_VK[f"F{_i}"] = (0, 0x6F + _i)
    _CANONICAL_TO_TK[f"F{_i}"] = [f"<F{_i}>"]


def normalize_shortcut(shortcut: str) -> str:
    """Normalize a shortcut string into a canonical form like 'Ctrl+Shift+B'."""
    raw = shortcut.strip()
    if not raw:
        return ""

    if raw == "+":
        return "+"

    parts = [p.strip() for p in raw.split("+") if p.strip()]
    if raw.endswith("++"):
        parts = [p.strip() for p in raw[:-1].split("+") if p.strip()]
        parts.append("+")
    elif raw.endswith("+") and len(raw) > 1:
        parts = [p.strip() for p in raw[:-1].split("+") if p.strip()]
        parts.append("+")

    if not parts:
        return ""

    mods: list[str] = []
    key_raw = parts[-1]
    for mod in parts[:-1]:
        canon_mod = _MOD_ALIASES.get(mod.lower())
        if canon_mod and canon_mod not in mods:
            mods.append(canon_mod)

    ordered_mods = [m for m in ("Ctrl", "Alt", "Shift", "Win") if m in mods]

    low = key_raw.lower()
    if low in _SPECIAL_KEY_CANONICAL:
        key = _SPECIAL_KEY_CANONICAL[low]
    elif low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 12:
        key = f"F{int(low[1:])}"
    elif len(key_raw) == 1 and key_raw.isalpha():
        if "Shift" in ordered_mods or any(m in ordered_mods for m in ("Ctrl", "Alt", "Win")):
            key = key_raw.upper()
        else:
            key = key_raw
    else:
        key = key_raw

    return "+".join([*ordered_mods, key])


def event_to_shortcut(event: tk.Event) -> str | None:
    """Convert a Tkinter KeyPress event into a canonical shortcut string."""
    keysym = getattr(event, "keysym", "") or ""
    if not keysym or keysym in _MODIFIER_KEYSYMS:
        return None

    state = getattr(event, "state", 0)
    mods: list[str] = []
    if state & 0x0004:
        mods.append("Ctrl")
    if state & 0x0008 or state & 0x20000:
        mods.append("Alt")
    if state & 0x0001:
        mods.append("Shift")

    low = keysym.lower()
    if low in _SPECIAL_KEY_CANONICAL:
        key = _SPECIAL_KEY_CANONICAL[low]
        # Pressing '+' often sets Shift on US keyboards; keep canonical '+' when no Ctrl/Alt.
        if key == "+" and mods == ["Shift"]:
            mods = []
    elif low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 12:
        key = f"F{int(low[1:])}"
    elif len(keysym) == 1 and keysym.isalpha():
        if mods:
            key = keysym.upper()
        else:
            key = keysym
    elif len(keysym) == 1 and keysym.isdigit():
        key = keysym
    else:
        return None

    return normalize_shortcut("+".join([*mods, key]))


def to_tk_sequences(shortcut: str) -> list[str]:
    """Convert a canonical shortcut string into Tkinter bind sequences."""
    canon = normalize_shortcut(shortcut)
    if not canon:
        return []

    if canon == "+":
        return _CANONICAL_TO_TK["+"]

    parts = canon.split("+")
    mods = parts[:-1]
    key = parts[-1]

    if not mods:
        if key in _CANONICAL_TO_TK:
            return list(_CANONICAL_TO_TK[key])
        if len(key) == 1:
            return [key]
        return [f"<{key}>"]

    tk_mods: list[str] = []
    for mod in mods:
        if mod == "Ctrl":
            tk_mods.append("Control")
        elif mod == "Alt":
            tk_mods.append("Alt")
        elif mod == "Shift":
            tk_mods.append("Shift")
        elif mod == "Win":
            tk_mods.append("Super")

    base_keys = _CANONICAL_TO_TK.get(key)
    if base_keys:
        sequences: list[str] = []
        for seq in base_keys:
            inner = seq.strip("<>")
            sequences.append(f"<{'-'.join([*tk_mods, inner])}>")
        return sequences

    if len(key) == 1 and key.isalpha():
        # Include both upper and lower keysym variants for Ctrl/Alt combos when Shift is absent.
        if "Shift" in mods:
            return [f"<{'-'.join([*tk_mods, key.upper()])}>"]
        lower = f"<{'-'.join([*tk_mods, key.lower()])}>"
        upper = f"<{'-'.join([*tk_mods, key.upper()])}>"
        return [lower] if lower == upper else [lower, upper]

    return [f"<{'-'.join([*tk_mods, key])}>"]


def to_win32_hotkey(shortcut: str) -> tuple[int, int] | None:
    """Convert a canonical shortcut into (modifiers, vk_code) for RegisterHotKey."""
    canon = normalize_shortcut(shortcut)
    if not canon:
        return None

    if canon == "+":
        mods: list[str] = []
        key = "+"
    else:
        parts = canon.split("+")
        mods = parts[:-1]
        key = parts[-1]

    mod_mask = MOD_NOREPEAT
    for mod in mods:
        if mod == "Ctrl":
            mod_mask |= MOD_CONTROL
        elif mod == "Alt":
            mod_mask |= MOD_ALT
        elif mod == "Shift":
            mod_mask |= MOD_SHIFT
        elif mod == "Win":
            mod_mask |= MOD_WIN

    if key in _CANONICAL_TO_VK:
        extra_mod, vk = _CANONICAL_TO_VK[key]
        return mod_mask | extra_mod, vk

    if len(key) == 1:
        if key.isalpha():
            if not mods and key.isupper():
                mod_mask |= MOD_SHIFT
            return mod_mask, ord(key.upper())
        if key.isdigit():
            return mod_mask, ord(key)

    return None


def has_modifiers(shortcut: str) -> bool:
    """Return True if the shortcut includes Ctrl, Alt, or Win modifiers."""
    canon = normalize_shortcut(shortcut)
    if not canon or canon == "+":
        return False
    parts = canon.split("+")[:-1]
    return any(m in ("Ctrl", "Alt", "Win") for m in parts)


def find_shortcut_conflicts(
    shortcuts: dict[str, dict[str, object]],
) -> dict[str, list[str]]:
    """Return a map of normalized shortcut -> list of action_ids sharing it."""
    seen: dict[str, list[str]] = {}
    for action_id, entry in shortcuts.items():
        key = normalize_shortcut(str(entry.get("key", "")))
        if not key:
            continue
        seen.setdefault(key, []).append(action_id)
    return {k: v for k, v in seen.items() if len(v) > 1}


def default_shortcuts() -> dict[str, dict[str, object]]:
    """Return a fresh dictionary of default shortcut settings."""
    return {
        spec.action_id: {
            "key": spec.default_key,
            "global": spec.default_global,
        }
        for spec in ACTION_SPECS
    }


def merge_shortcuts(raw: object) -> dict[str, dict[str, object]]:
    """Merge persisted shortcut entries with current ACTION_SPECS defaults."""
    merged = default_shortcuts()
    if not isinstance(raw, dict):
        return merged

    for action_id, spec in ACTION_MAP.items():
        item = raw.get(action_id)
        if isinstance(item, dict):
            key = normalize_shortcut(str(item.get("key", spec.default_key)))
            is_global = bool(item.get("global", spec.default_global))
            merged[action_id] = {"key": key, "global": is_global}
        elif isinstance(item, str):
            merged[action_id] = {
                "key": normalize_shortcut(item),
                "global": spec.default_global,
            }
    return merged


def format_shortcut_summary(shortcuts: dict[str, dict[str, object]], action_id: str) -> str:
    """Return a concise display label for an action's shortcut."""
    entry = shortcuts.get(action_id, {})
    key = str(entry.get("key", "")).strip()
    return key if key else "Unbound"


def iter_categories() -> Iterable[tuple[str, list[ActionSpec]]]:
    """Yield (category_name, specs) in display order."""
    grouped: dict[str, list[ActionSpec]] = {}
    for spec in ACTION_SPECS:
        grouped.setdefault(spec.category, []).append(spec)
    return grouped.items()
