"""Windows-specific overlay panels, DWM blur, screen metrics, and global hotkeys."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import queue
import threading
import tkinter as tk

from reading_mask.shortcuts import to_win32_hotkey

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Window styles
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080

# DWM Accent policy
WCA_ACCENT_POLICY = 19
ACCENT_DISABLED = 0
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4

# Virtual screen metrics
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

# Windows messages for hotkey thread
WM_QUIT = 0x0012
WM_HOTKEY = 0x0312
WM_APP_RELOAD = 0x8001


class ACCENTPOLICY(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId", ctypes.c_int),
    ]


class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.c_void_p),
        ("SizeOfData", ctypes.c_size_t),
    ]


def enable_dpi_awareness() -> None:
    """Enable system DPI awareness so cursor and Tkinter coordinates align."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def get_virtual_screen_bounds(
    fallback_w: int, fallback_h: int
) -> tuple[int, int, int, int]:
    """Return (x, y, width, height) covering the full Windows virtual desktop."""
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    if vw > 0 and vh > 0:
        vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        return int(vx), int(vy), int(vw), int(vh)
    return 0, 0, int(fallback_w), int(fallback_h)


def get_cursor_pos() -> tuple[int, int]:
    """Return current Windows cursor coordinates (x, y)."""
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return int(pt.x), int(pt.y)


def compute_panel_rects(
    cx: int,
    cy: int,
    slit_w: int,
    slit_h: int,
    vx: int,
    vy: int,
    vw: int,
    vh: int,
) -> tuple[
    tuple[int, int, int, int],
    tuple[int, int, int, int],
    tuple[int, int, int, int],
    tuple[int, int, int, int],
]:
    """Compute (top, bottom, left, right) overlay rectangles around the slit."""
    right_edge = vx + vw
    bottom_edge = vy + vh

    half_h = slit_h // 2
    slit_top = max(vy, min(bottom_edge, cy - half_h))
    slit_bot = max(vy, min(bottom_edge, cy + half_h))

    top_rect = (vx, vy, vw, max(0, slit_top - vy))
    bot_rect = (vx, slit_bot, vw, max(0, bottom_edge - slit_bot))

    if slit_w >= vw:
        return top_rect, bot_rect, (0, 0, 0, 0), (0, 0, 0, 0)

    half_w = slit_w // 2
    slit_left = max(vx, min(right_edge, cx - half_w))
    slit_right = max(vx, min(right_edge, cx + half_w))
    band_h = max(0, slit_bot - slit_top)

    left_rect = (vx, slit_top, max(0, slit_left - vx), band_h)
    right_rect = (slit_right, slit_top, max(0, right_edge - slit_right), band_h)
    return top_rect, bot_rect, left_rect, right_rect


def _set_blur(
    hwnd: int,
    blur_level: int,
    color_hex: str = "#000000",
    alpha: float = 0.68,
) -> None:
    """Apply Windows DWM blur (0 = off, 1..5 = light to heavy)."""
    try:
        set_comp = user32.SetWindowCompositionAttribute
    except AttributeError:
        return

    policy = ACCENTPOLICY()
    if blur_level <= 0:
        policy.AccentState = ACCENT_DISABLED
        policy.AccentFlags = 0
        policy.GradientColor = 0
    else:
        hex_clean = color_hex.lstrip("#")
        r = int(hex_clean[0:2], 16)
        g = int(hex_clean[2:4], 16)
        b = int(hex_clean[4:6], 16)

        level_factor = blur_level / 5.0
        tint_alpha = max(25, min(225, int((0.25 + 0.65 * level_factor) * alpha * 255)))
        abgr = (tint_alpha << 24) | (b << 16) | (g << 8) | r

        policy.AccentState = (
            ACCENT_ENABLE_ACRYLICBLURBEHIND
            if blur_level >= 3
            else ACCENT_ENABLE_BLURBEHIND
        )
        policy.AccentFlags = 2
        policy.GradientColor = abgr

    data = WINDOWCOMPOSITIONATTRIBDATA()
    data.Attribute = WCA_ACCENT_POLICY
    data.Data = ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p)
    data.SizeOfData = ctypes.sizeof(policy)
    set_comp(hwnd, ctypes.byref(data))


class MaskPanel:
    """A click-through, always-on-top translucent mask panel."""

    def __init__(self, root: tk.Tk, color: str, alpha: float, blur_level: int):
        self.color = color
        self.alpha = alpha
        self.blur_level = blur_level

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=color)
        self.win.attributes("-topmost", True)
        self.win.geometry("1x1+0+0")
        self.win.update_idletasks()

        hwnd = user32.GetParent(self.win.winfo_id())
        self.hwnd = hwnd if hwnd else self.win.winfo_id()

        style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        new_style = (
            style
            | WS_EX_LAYERED
            | WS_EX_TRANSPARENT
            | WS_EX_TOPMOST
            | WS_EX_TOOLWINDOW
        )
        user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, new_style)
        self.apply_style(color, alpha, blur_level)

        self._last_rect: tuple[int, int, int, int] | None = None
        self._shown = True

    def apply_style(self, color: str, alpha: float, blur_level: int) -> None:
        self.color = color
        self.alpha = alpha
        self.blur_level = blur_level
        self.win.configure(bg=color)

        if blur_level > 0:
            blur_window_alpha = max(
                0.35, min(0.95, alpha * (0.65 + 0.08 * blur_level))
            )
            self.win.attributes("-alpha", blur_window_alpha)
        else:
            self.win.attributes("-alpha", alpha)

        _set_blur(self.hwnd, blur_level, color, alpha)

    def hide(self) -> None:
        if self._shown:
            self.win.withdraw()
            self._shown = False
            self._last_rect = None

    def set_rect(self, x: int, y: int, w: int, h: int) -> None:
        if w <= 0 or h <= 0:
            self.hide()
            return

        rect = (x, y, w, h)
        if not self._shown:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self._shown = True

        if rect != self._last_rect:
            self.win.geometry(f"{w}x{h}{x:+d}{y:+d}")
            self._last_rect = rect

    def destroy(self) -> None:
        try:
            self.win.destroy()
        except tk.TclError:
            pass


def make_tool_window(win: tk.Toplevel) -> None:
    """Hide a floating Tk Toplevel from the Windows taskbar/Alt-Tab."""
    win.update_idletasks()
    hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)


class GlobalHotkeyManager:
    """Manages Windows global hotkeys on a dedicated message-loop thread."""

    def __init__(self) -> None:
        self._events: queue.SimpleQueue[str] = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._desired: dict[int, tuple[str, int, int]] = {}
        self._failed_actions: list[str] = []
        self._ready = threading.Event()
        self._reloaded = threading.Event()
        self._thread_id: int | None = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def update_hotkeys(self, shortcuts: dict[str, dict[str, object]]) -> list[str]:
        """Update registered global hotkeys and return any action IDs that failed."""
        desired: dict[int, tuple[str, int, int]] = {}
        hotkey_id = 1
        for action_id, entry in shortcuts.items():
            if not entry.get("global"):
                continue
            key_str = str(entry.get("key", "")).strip()
            parsed = to_win32_hotkey(key_str)
            if parsed is None:
                continue
            mods, vk = parsed
            desired[hotkey_id] = (action_id, mods, vk)
            hotkey_id += 1

        with self._lock:
            self._desired = desired
            self._failed_actions = []
            self._reloaded.clear()

        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_APP_RELOAD, 0, 0)
            self._reloaded.wait(timeout=1.5)

        with self._lock:
            return list(self._failed_actions)

    def poll_triggered(self) -> list[str]:
        """Drain all triggered global action IDs queued since the last poll."""
        triggered: list[str] = []
        while True:
            try:
                triggered.append(self._events.get_nowait())
            except queue.Empty:
                break
        return triggered

    def stop(self) -> None:
        """Unregister all hotkeys and stop the background message thread."""
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self._thread.join(timeout=1.5)

    def _run(self) -> None:
        msg = wintypes.MSG()
        # Force message queue creation on this thread before signaling ready
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self._thread_id = int(kernel32.GetCurrentThreadId())
        self._ready.set()

        registered_ids: dict[int, str] = {}

        def _sync() -> None:
            for hk_id in list(registered_ids):
                user32.UnregisterHotKey(None, hk_id)
            registered_ids.clear()

            with self._lock:
                desired_copy = dict(self._desired)

            failed: list[str] = []
            for hk_id, (action_id, mods, vk) in desired_copy.items():
                if user32.RegisterHotKey(None, hk_id, mods, vk):
                    registered_ids[hk_id] = action_id
                else:
                    failed.append(action_id)

            with self._lock:
                self._failed_actions = failed
            self._reloaded.set()

        while True:
            res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if res <= 0:
                break
            if msg.message == WM_APP_RELOAD:
                _sync()
            elif msg.message == WM_HOTKEY:
                action_id = registered_ids.get(int(msg.wParam))
                if action_id:
                    self._events.put(action_id)

        for hk_id in list(registered_ids):
            user32.UnregisterHotKey(None, hk_id)
