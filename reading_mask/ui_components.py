"""Modern dark-themed Tkinter controller UI, drag handle, and dialogs."""

from __future__ import annotations

from collections.abc import Callable
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from reading_mask.config import AppConfig, PRESET_COLORS, normalize_hex_color
from reading_mask.shortcuts import (
    ACTION_MAP,
    event_to_shortcut,
    find_shortcut_conflicts,
    has_modifiers,
    iter_categories,
    normalize_shortcut,
)
from reading_mask.win32_utils import get_cursor_pos, make_tool_window

THEME = {
    "bg": "#181A1F",
    "card": "#21242B",
    "border": "#2E333D",
    "control": "#2B303A",
    "control_hover": "#373E4B",
    "accent": "#3B82F6",
    "accent_hover": "#2563EB",
    "success": "#10B981",
    "warn": "#F59E0B",
    "danger": "#DC2626",
    "danger_hover": "#B91C1C",
    "text": "#F3F4F6",
    "muted": "#9CA3AF",
    "input_bg": "#121418",
}

FONT_UI = ("Segoe UI", 9)
FONT_UI_BOLD = ("Segoe UI", 9, "bold")
FONT_SMALL = ("Segoe UI", 8)
FONT_MONO = ("Consolas", 9)


def apply_dark_ttk_theme(root: tk.Misc) -> None:
    """Configure ttk widgets with a cohesive dark clam theme."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(
        "Dark.TNotebook",
        background=THEME["bg"],
        borderwidth=0,
        tabmargins=[4, 4, 4, 0],
    )
    style.configure(
        "Dark.TNotebook.Tab",
        background=THEME["control"],
        foreground=THEME["muted"],
        padding=[12, 6],
        borderwidth=0,
        font=FONT_UI_BOLD,
    )
    style.map(
        "Dark.TNotebook.Tab",
        background=[("selected", THEME["card"]), ("active", THEME["control_hover"])],
        foreground=[("selected", THEME["text"]), ("active", THEME["text"])],
    )
    style.configure(
        "Dark.Vertical.TScrollbar",
        background=THEME["control"],
        troughcolor=THEME["bg"],
        bordercolor=THEME["bg"],
        arrowcolor=THEME["muted"],
    )


def make_button(
    parent: tk.Misc,
    text: str,
    command: Callable[[], None],
    *,
    variant: str = "default",
    padx: int = 10,
    pady: int = 4,
    font: tuple[str, ...] = FONT_UI,
    width: int | None = None,
) -> tk.Button:
    """Create a flat, hover-reactive dark button."""
    if variant == "accent":
        bg, hover, fg = THEME["accent"], THEME["accent_hover"], "#FFFFFF"
    elif variant == "danger":
        bg, hover, fg = THEME["danger"], THEME["danger_hover"], "#FFFFFF"
    elif variant == "subtle":
        bg, hover, fg = THEME["card"], THEME["control"], THEME["muted"]
    else:
        bg, hover, fg = THEME["control"], THEME["control_hover"], THEME["text"]

    kwargs: dict[str, object] = {
        "text": text,
        "command": command,
        "bg": bg,
        "fg": fg,
        "activebackground": hover,
        "activeforeground": fg,
        "bd": 0,
        "highlightthickness": 0,
        "relief": tk.FLAT,
        "cursor": "hand2",
        "padx": padx,
        "pady": pady,
        "font": font,
    }
    if width is not None:
        kwargs["width"] = width

    btn = tk.Button(parent, **kwargs)
    btn._base_bg = bg  # type: ignore[attr-defined]
    btn._hover_bg = hover  # type: ignore[attr-defined]

    def _on_enter(_e: tk.Event) -> None:
        btn.configure(bg=btn._hover_bg)  # type: ignore[attr-defined]

    def _on_leave(_e: tk.Event) -> None:
        btn.configure(bg=btn._base_bg)  # type: ignore[attr-defined]

    btn.bind("<Enter>", _on_enter)
    btn.bind("<Leave>", _on_leave)
    return btn


def set_button_active(btn: tk.Button, active: bool) -> None:
    """Switch a toggle button between accented active and default states."""
    if active:
        btn._base_bg = THEME["accent"]  # type: ignore[attr-defined]
        btn._hover_bg = THEME["accent_hover"]  # type: ignore[attr-defined]
        btn.configure(bg=THEME["accent"], fg="#FFFFFF", activebackground=THEME["accent_hover"])
    else:
        btn._base_bg = THEME["control"]  # type: ignore[attr-defined]
        btn._hover_bg = THEME["control_hover"]  # type: ignore[attr-defined]
        btn.configure(bg=THEME["control"], fg=THEME["text"], activebackground=THEME["control_hover"])


class Tooltip:
    """Lightweight delayed hover tooltip for Tkinter widgets."""

    def __init__(self, widget: tk.Widget, text: str, delay_ms: int = 380) -> None:
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._after_id: str | None = None
        self._tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _e: tk.Event) -> None:
        self._cancel()
        self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self) -> None:
        if self._after_id:
            self.widget.after_cancel(self._after_id)
            self._after_id = None

    def _show(self) -> None:
        if self._tip is not None or not self.text:
            return
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        tip = tk.Toplevel(self.widget)
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tip.configure(bg=THEME["border"])
        lbl = tk.Label(
            tip,
            text=self.text,
            bg="#101216",
            fg=THEME["text"],
            font=FONT_SMALL,
            padx=8,
            pady=4,
        )
        lbl.pack(padx=1, pady=1)
        tip.geometry(f"+{x}+{y}")
        self._tip = tip

    def _hide(self, _e: tk.Event | None = None) -> None:
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None


class DragHandleOverlay:
    """Floating grip pill docked beside the slit for dragging in Sticky mode."""

    def __init__(
        self,
        root: tk.Tk,
        on_drag_move: Callable[[int, int], None],
        on_drag_end: Callable[[], None],
        on_focus_bind: Callable[[tk.Toplevel], None],
    ) -> None:
        self._on_drag_move = on_drag_move
        self._on_drag_end = on_drag_end
        self._dragging = False
        self._drag_offset = (0, 0)
        self._shown = False
        self._last_pos: tuple[int, int] | None = None

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", 0.92)
        self.win.configure(bg=THEME["accent"])
        make_tool_window(self.win)

        inner = tk.Frame(self.win, bg=THEME["card"], padx=8, pady=3)
        inner.pack(padx=1, pady=1)

        self.label = tk.Label(
            inner,
            text="⠿ Move",
            bg=THEME["card"],
            fg=THEME["text"],
            font=FONT_SMALL,
            cursor="fleur",
        )
        self.label.pack(side=tk.LEFT)

        for widget in (self.win, inner, self.label):
            widget.configure(cursor="fleur")
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._do_drag)
            widget.bind("<ButtonRelease-1>", self._end_drag)

        on_focus_bind(self.win)
        self.win.withdraw()

    def _start_drag(self, _e: tk.Event) -> None:
        self._dragging = True
        self.win.focus_force()
        mx, my = get_cursor_pos()
        self._drag_offset = (mx, my)

    def _do_drag(self, _e: tk.Event) -> None:
        if not self._dragging:
            return
        mx, my = get_cursor_pos()
        dx = mx - self._drag_offset[0]
        dy = my - self._drag_offset[1]
        if dx or dy:
            self._drag_offset = (mx, my)
            self._on_drag_move(dx, dy)

    def _end_drag(self, _e: tk.Event) -> None:
        if self._dragging:
            self._dragging = False
            self._on_drag_end()

    def update_position(
        self,
        cx: int,
        cy: int,
        slit_w: int,
        slit_h: int,
        vx: int,
        vy: int,
        vw: int,
        vh: int,
        visible: bool,
    ) -> None:
        if not visible:
            self.hide()
            return

        self.label.configure(text=f"⠿ Move ({cx}, {cy})")
        self.win.update_idletasks()
        pill_w = max(92, self.win.winfo_reqwidth())
        pill_h = max(22, self.win.winfo_reqheight())

        slit_left = vx if slit_w >= vw else max(vx, cx - slit_w // 2)
        slit_top = max(vy, cy - slit_h // 2)
        slit_bot = min(vy + vh, cy + slit_h // 2)

        px = min(vx + vw - pill_w - 8, max(vx + 8, slit_left + 12))
        if slit_top - pill_h - 4 >= vy:
            py = slit_top - pill_h - 4
        elif slit_bot + 4 + pill_h <= vy + vh:
            py = slit_bot + 4
        else:
            py = max(vy + 4, slit_top + 4)

        if not self._shown:
            self.win.deiconify()
            self.win.attributes("-topmost", True)
            self._shown = True

        pos = (px, py)
        if pos != self._last_pos:
            self.win.geometry(f"{px:+d}{py:+d}")
            self._last_pos = pos

    def hide(self) -> None:
        if self._shown:
            self.win.withdraw()
            self._shown = False
            self._last_pos = None

    def destroy(self) -> None:
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class ScreenPickerOverlay:
    """Click-once translucent overlay to place the sticky mask anywhere on screen."""

    def __init__(
        self,
        root: tk.Tk,
        vx: int,
        vy: int,
        vw: int,
        vh: int,
        on_pick: Callable[[int, int], None],
    ) -> None:
        self._on_pick = on_pick
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", 0.16)
        self.win.configure(bg=THEME["accent"], cursor="crosshair")
        self.win.geometry(f"{vw}x{vh}{vx:+d}{vy:+d}")

        banner = tk.Label(
            self.win,
            text="Click anywhere to place Sticky Mask  •  Press Esc to cancel",
            bg="#0F172A",
            fg="#FFFFFF",
            font=FONT_UI_BOLD,
            padx=16,
            pady=8,
        )
        banner.place(relx=0.5, y=28, anchor="n")

        self.win.bind("<Button-1>", self._handle_click)
        self.win.bind("<Escape>", lambda _e: self.close())
        self.win.bind("<Button-3>", lambda _e: self.close())
        self.win.focus_force()

    def _handle_click(self, _e: tk.Event) -> None:
        mx, my = get_cursor_pos()
        self.close()
        self._on_pick(mx, my)

    def close(self) -> None:
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class ShortcutCaptureDialog(tk.Toplevel):
    """Modal dialog that captures a pressed key combination."""

    def __init__(
        self,
        parent: tk.Misc,
        action_label: str,
        current_key: str,
        is_global: bool,
    ) -> None:
        super().__init__(parent)
        self.title("Edit Shortcut")
        self.configure(bg=THEME["bg"])
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.transient(parent)
        self.grab_set()

        self.result_key: str | None = None
        self._captured: str = current_key
        self._is_global = is_global

        body = tk.Frame(self, bg=THEME["bg"], padx=20, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            body,
            text=f"Press a key combination for:\n{action_label}",
            bg=THEME["bg"],
            fg=THEME["text"],
            font=FONT_UI_BOLD,
            justify=tk.CENTER,
        ).pack(pady=(0, 12))

        self.preview_lbl = tk.Label(
            body,
            text=current_key or "Press keys...",
            bg=THEME["input_bg"],
            fg=THEME["accent"],
            font=("Consolas", 13, "bold"),
            width=22,
            pady=10,
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        self.preview_lbl.pack(pady=(0, 8))

        self.warn_lbl = tk.Label(
            body,
            text="",
            bg=THEME["bg"],
            fg=THEME["warn"],
            font=FONT_SMALL,
            wraplength=280,
            justify=tk.CENTER,
        )
        self.warn_lbl.pack(pady=(0, 10))
        self._update_warning()

        btn_row = tk.Frame(body, bg=THEME["bg"])
        btn_row.pack(fill=tk.X)

        make_button(btn_row, "Save", self._save, variant="accent", width=8).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        make_button(btn_row, "Clear", self._clear, width=8).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        make_button(btn_row, "Cancel", self._cancel, width=8).pack(side=tk.RIGHT)

        self.bind("<KeyPress>", self._on_key)
        self.update_idletasks()

        px = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_width()) // 2)
        py = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_height()) // 2)
        self.geometry(f"+{px}+{py}")
        self.focus_force()

    def _update_warning(self) -> None:
        if self._is_global and self._captured and not has_modifiers(self._captured):
            self.warn_lbl.configure(
                text="Tip: Global hotkeys without Ctrl/Alt/Win may block typing in other apps."
            )
        else:
            self.warn_lbl.configure(text="")

    def _on_key(self, event: tk.Event) -> str:
        captured = event_to_shortcut(event)
        if captured is None:
            return "break"
        self._captured = normalize_shortcut(captured)
        self.preview_lbl.configure(text=self._captured)
        self._update_warning()
        return "break"

    def _save(self) -> None:
        self.result_key = self._captured
        self.destroy()

    def _clear(self) -> None:
        self.result_key = ""
        self.destroy()

    def _cancel(self) -> None:
        self.result_key = None
        self.destroy()


class MaskControllerWindow:
    """Organized, compact-or-expanded dark controller UI for Reading Mask."""

    def __init__(self, app: object, config: AppConfig, vw: int, vh: int, vx: int, vy: int) -> None:
        self.app = app
        self.config = config
        self.vx, self.vy, self.vw, self.vh = vx, vy, vw, vh

        self.win = tk.Toplevel(app.root)  # type: ignore[attr-defined]
        self.win.title("Reading Mask Controls")
        self.win.configure(bg=THEME["bg"])
        self.win.attributes("-topmost", True)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.app.quit_app)  # type: ignore[attr-defined]

        apply_dark_ttk_theme(self.win)

        self._updating_widgets = False
        self._blur_buttons: dict[int, tk.Button] = {}
        self._shortcut_widgets: dict[str, tuple[tk.Label, tk.BooleanVar]] = {}

        self._build_ui()

        if config.ctrl_x is not None and config.ctrl_y is not None:
            cx = max(vx, min(vx + vw - 320, config.ctrl_x))
            cy = max(vy, min(vy + vh - 120, config.ctrl_y))
            self.win.geometry(f"{cx:+d}{cy:+d}")
        else:
            self.win.geometry("+24+24")

        self.sync_from_state()

    def _build_ui(self) -> None:
        # ---- Top Quick Toolbar ----
        toolbar = tk.Frame(self.win, bg=THEME["card"], padx=8, pady=6)
        toolbar.pack(fill=tk.X)

        self.status_dot = tk.Label(
            toolbar, text="●", bg=THEME["card"], fg=THEME["success"], font=("Segoe UI", 11)
        )
        self.status_dot.pack(side=tk.LEFT, padx=(2, 4))

        self.toggle_btn = make_button(
            toolbar, "Hide Mask", self.app.toggle_mask, variant="accent", padx=10, pady=4  # type: ignore[attr-defined]
        )
        self.toggle_btn.pack(side=tk.LEFT, padx=(0, 8))
        Tooltip(self.toggle_btn, "Show or hide the reading mask overlay")

        # Mode switch pill
        mode_frame = tk.Frame(toolbar, bg=THEME["input_bg"], padx=2, pady=2)
        mode_frame.pack(side=tk.LEFT, padx=(0, 8))

        self.follow_top_btn = make_button(
            mode_frame,
            "Follow",
            lambda: self.app.set_mode("follow"),  # type: ignore[attr-defined]
            padx=8,
            pady=3,
            font=FONT_SMALL,
        )
        self.follow_top_btn.pack(side=tk.LEFT, padx=(0, 2))
        Tooltip(self.follow_top_btn, "Slit follows your mouse cursor")

        self.sticky_top_btn = make_button(
            mode_frame,
            "Sticky",
            lambda: self.app.set_mode("sticky"),  # type: ignore[attr-defined]
            padx=8,
            pady=3,
            font=FONT_SMALL,
        )
        self.sticky_top_btn.pack(side=tk.LEFT)
        Tooltip(self.sticky_top_btn, "Lock slit at a fixed position (drag, arrows, or coordinates)")

        # Quick color swatch button
        self.top_color_btn = tk.Button(
            toolbar,
            text=" ",
            width=3,
            bg=self.config.mask_color,
            activebackground=self.config.mask_color,
            bd=1,
            relief=tk.SOLID,
            highlightthickness=1,
            highlightbackground=THEME["border"],
            cursor="hand2",
            command=self._choose_color,
        )
        self.top_color_btn.pack(side=tk.LEFT, padx=(0, 8), ipady=1)
        Tooltip(self.top_color_btn, "Choose mask color")

        # Quick readout
        self.summary_lbl = tk.Label(
            toolbar, text="", bg=THEME["card"], fg=THEME["muted"], font=FONT_SMALL
        )
        self.summary_lbl.pack(side=tk.LEFT, padx=(0, 8))

        # Right side: Quit + Drawer toggle
        quit_btn = make_button(
            toolbar, "Quit", self.app.quit_app, variant="danger", padx=8, pady=4, font=FONT_SMALL  # type: ignore[attr-defined]
        )
        quit_btn.pack(side=tk.RIGHT, padx=(4, 0))

        self.drawer_btn = make_button(
            toolbar,
            "▴ Compact" if self.config.drawer_expanded else "▾ Settings",
            self._toggle_drawer,
            padx=8,
            pady=4,
            font=FONT_SMALL,
        )
        self.drawer_btn.pack(side=tk.RIGHT)
        Tooltip(self.drawer_btn, "Expand or collapse detailed controls")

        # Divider
        tk.Frame(self.win, bg=THEME["border"], height=1).pack(fill=tk.X)

        # ---- Expandable Tabbed Drawer ----
        self.drawer = tk.Frame(self.win, bg=THEME["bg"], padx=8, pady=8)
        self.notebook = ttk.Notebook(self.drawer, style="Dark.TNotebook")
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._build_style_tab()
        self._build_position_tab()
        self._build_shortcuts_tab()

        if self.config.drawer_expanded:
            self.drawer.pack(fill=tk.BOTH, expand=True)

    def _card(self, parent: tk.Misc, title: str) -> tk.Frame:
        outer = tk.Frame(
            parent,
            bg=THEME["card"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        outer.pack(fill=tk.X, pady=(0, 8))
        tk.Label(
            outer,
            text=title,
            bg=THEME["card"],
            fg=THEME["text"],
            font=FONT_UI_BOLD,
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 6))
        return outer

    def _build_style_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg=THEME["bg"], padx=4, pady=6)
        self.notebook.add(tab, text="Mask & Style")

        # --- Dimensions card ---
        dim_card = self._card(tab, "Slit Dimensions")

        # Height row
        h_row = tk.Frame(dim_card, bg=THEME["card"])
        h_row.pack(fill=tk.X, pady=(0, 6))
        tk.Label(h_row, text="Height", bg=THEME["card"], fg=THEME["muted"], font=FONT_UI, width=7, anchor="w").pack(side=tk.LEFT)
        make_button(h_row, "-", lambda: self.app.adjust_height(-20), width=3, padx=4, pady=2).pack(side=tk.LEFT, padx=(0, 4))  # type: ignore[attr-defined]

        self.height_var = tk.IntVar(value=self.config.slit_height)
        self.height_scale = tk.Scale(
            h_row,
            from_=40,
            to=max(120, self.vh - 40),
            orient=tk.HORIZONTAL,
            variable=self.height_var,
            showvalue=False,
            bg=THEME["card"],
            fg=THEME["text"],
            troughcolor=THEME["input_bg"],
            activebackground=THEME["accent"],
            highlightthickness=0,
            bd=0,
            command=self._on_height_scale,
        )
        self.height_scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        make_button(h_row, "+", lambda: self.app.adjust_height(20), width=3, padx=4, pady=2).pack(side=tk.LEFT, padx=(4, 6))  # type: ignore[attr-defined]
        self.height_val_lbl = tk.Label(h_row, text="120 px", bg=THEME["card"], fg=THEME["text"], font=FONT_MONO, width=7, anchor="e")
        self.height_val_lbl.pack(side=tk.LEFT)

        # Width row
        w_row = tk.Frame(dim_card, bg=THEME["card"])
        w_row.pack(fill=tk.X)
        tk.Label(w_row, text="Width", bg=THEME["card"], fg=THEME["muted"], font=FONT_UI, width=7, anchor="w").pack(side=tk.LEFT)
        make_button(w_row, "-", lambda: self.app.adjust_width(-80), width=3, padx=4, pady=2).pack(side=tk.LEFT, padx=(0, 4))  # type: ignore[attr-defined]

        self.width_var = tk.IntVar(value=self.app.slit_width)  # type: ignore[attr-defined]
        self.width_scale = tk.Scale(
            w_row,
            from_=100,
            to=self.vw,
            orient=tk.HORIZONTAL,
            variable=self.width_var,
            showvalue=False,
            bg=THEME["card"],
            fg=THEME["text"],
            troughcolor=THEME["input_bg"],
            activebackground=THEME["accent"],
            highlightthickness=0,
            bd=0,
            command=self._on_width_scale,
        )
        self.width_scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        make_button(w_row, "+", lambda: self.app.adjust_width(80), width=3, padx=4, pady=2).pack(side=tk.LEFT, padx=(4, 4))  # type: ignore[attr-defined]
        make_button(w_row, "Full", self.app.reset_width, padx=6, pady=2, font=FONT_SMALL).pack(side=tk.LEFT, padx=(0, 4))  # type: ignore[attr-defined]
        self.width_val_lbl = tk.Label(w_row, text="Full", bg=THEME["card"], fg=THEME["text"], font=FONT_MONO, width=7, anchor="e")
        self.width_val_lbl.pack(side=tk.LEFT)

        # --- Opacity & Blur card ---
        vis_card = self._card(tab, "Opacity & Blur")

        op_row = tk.Frame(vis_card, bg=THEME["card"])
        op_row.pack(fill=tk.X, pady=(0, 8))
        tk.Label(op_row, text="Opacity", bg=THEME["card"], fg=THEME["muted"], font=FONT_UI, width=7, anchor="w").pack(side=tk.LEFT)
        make_button(op_row, "-", lambda: self.app.adjust_opacity(-0.08), width=3, padx=4, pady=2).pack(side=tk.LEFT, padx=(0, 4))  # type: ignore[attr-defined]

        self.alpha_var = tk.IntVar(value=int(self.config.alpha * 100))
        self.alpha_scale = tk.Scale(
            op_row,
            from_=10,
            to=95,
            orient=tk.HORIZONTAL,
            variable=self.alpha_var,
            showvalue=False,
            bg=THEME["card"],
            fg=THEME["text"],
            troughcolor=THEME["input_bg"],
            activebackground=THEME["accent"],
            highlightthickness=0,
            bd=0,
            command=self._on_alpha_scale,
        )
        self.alpha_scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        make_button(op_row, "+", lambda: self.app.adjust_opacity(0.08), width=3, padx=4, pady=2).pack(side=tk.LEFT, padx=(4, 6))  # type: ignore[attr-defined]
        self.alpha_val_lbl = tk.Label(op_row, text="68%", bg=THEME["card"], fg=THEME["text"], font=FONT_MONO, width=7, anchor="e")
        self.alpha_val_lbl.pack(side=tk.LEFT)

        blur_row = tk.Frame(vis_card, bg=THEME["card"])
        blur_row.pack(fill=tk.X)
        tk.Label(blur_row, text="Blur", bg=THEME["card"], fg=THEME["muted"], font=FONT_UI, width=7, anchor="w").pack(side=tk.LEFT)
        for level in range(6):
            label = "OFF" if level == 0 else str(level)
            btn = make_button(
                blur_row,
                label,
                lambda lvl=level: self.app.set_blur(lvl),  # type: ignore[attr-defined]
                padx=9,
                pady=3,
                font=FONT_SMALL,
            )
            btn.pack(side=tk.LEFT, padx=(0, 4))
            self._blur_buttons[level] = btn

        # --- Color card ---
        color_card = self._card(tab, "Mask Color")

        top_c_row = tk.Frame(color_card, bg=THEME["card"])
        top_c_row.pack(fill=tk.X, pady=(0, 8))

        self.color_preview = tk.Label(
            top_c_row,
            text="  ",
            width=4,
            bg=self.config.mask_color,
            relief=tk.SOLID,
            bd=1,
            highlightthickness=1,
            highlightbackground=THEME["border"],
        )
        self.color_preview.pack(side=tk.LEFT, padx=(0, 8), ipady=2)

        self.hex_var = tk.StringVar(value=self.config.mask_color)
        hex_entry = tk.Entry(
            top_c_row,
            textvariable=self.hex_var,
            bg=THEME["input_bg"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            bd=0,
            highlightthickness=1,
            highlightbackground=THEME["border"],
            font=FONT_MONO,
            width=10,
        )
        hex_entry.pack(side=tk.LEFT, ipady=3, padx=(0, 6))
        hex_entry.bind("<Return>", lambda _e: self._apply_hex_entry())

        make_button(top_c_row, "Apply Hex", self._apply_hex_entry, padx=8, pady=3, font=FONT_SMALL).pack(side=tk.LEFT, padx=(0, 6))
        make_button(top_c_row, "Color Picker...", self._choose_color, variant="accent", padx=10, pady=3, font=FONT_SMALL).pack(side=tk.RIGHT)

        swatches_row = tk.Frame(color_card, bg=THEME["card"])
        swatches_row.pack(fill=tk.X)
        tk.Label(swatches_row, text="Presets:", bg=THEME["card"], fg=THEME["muted"], font=FONT_SMALL).pack(side=tk.LEFT, padx=(0, 6))

        for name, hex_code in PRESET_COLORS:
            sw = tk.Button(
                swatches_row,
                text="",
                width=3,
                bg=hex_code,
                activebackground=hex_code,
                bd=1,
                relief=tk.SOLID,
                cursor="hand2",
                command=lambda c=hex_code: self.app.set_color(c),  # type: ignore[attr-defined]
            )
            sw.pack(side=tk.LEFT, padx=2, ipady=1)
            Tooltip(sw, f"{name} ({hex_code})")

    def _build_position_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg=THEME["bg"], padx=4, pady=6)
        self.notebook.add(tab, text="Position (Sticky)")

        # --- Tracking mode card ---
        mode_card = self._card(tab, "Tracking Mode")
        m_row = tk.Frame(mode_card, bg=THEME["card"])
        m_row.pack(fill=tk.X, pady=(0, 6))

        self.follow_tab_btn = make_button(
            m_row, "Follow Cursor", lambda: self.app.set_mode("follow"), padx=10, pady=4  # type: ignore[attr-defined]
        )
        self.follow_tab_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.sticky_tab_btn = make_button(
            m_row, "Sticky Position", lambda: self.app.set_mode("sticky"), padx=10, pady=4  # type: ignore[attr-defined]
        )
        self.sticky_tab_btn.pack(side=tk.LEFT, padx=(0, 10))

        make_button(m_row, "Pick on Screen", self.app.start_screen_picker, padx=8, pady=4, font=FONT_SMALL).pack(side=tk.RIGHT)  # type: ignore[attr-defined]

        opt_row = tk.Frame(mode_card, bg=THEME["card"])
        opt_row.pack(fill=tk.X)
        self.drag_handle_var = tk.BooleanVar(value=self.config.show_drag_handle)
        chk = tk.Checkbutton(
            opt_row,
            text="Show on-screen drag handle (⠿ Move) in Sticky mode",
            variable=self.drag_handle_var,
            command=self._on_toggle_drag_handle,
            bg=THEME["card"],
            fg=THEME["muted"],
            selectcolor=THEME["input_bg"],
            activebackground=THEME["card"],
            activeforeground=THEME["text"],
            font=FONT_SMALL,
            bd=0,
            highlightthickness=0,
        )
        chk.pack(side=tk.LEFT)

        # --- Manual Coordinates & Arrow Nudge card ---
        pos_card = self._card(tab, "Manual Coordinates & Arrow Nudge")
        split = tk.Frame(pos_card, bg=THEME["card"])
        split.pack(fill=tk.X)

        left_col = tk.Frame(split, bg=THEME["card"])
        left_col.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))

        xy_row = tk.Frame(left_col, bg=THEME["card"])
        xy_row.pack(fill=tk.X, pady=(0, 6))

        tk.Label(xy_row, text="X:", bg=THEME["card"], fg=THEME["muted"], font=FONT_UI).pack(side=tk.LEFT)
        self.x_var = tk.StringVar(value=str(self.app.sticky_x))  # type: ignore[attr-defined]
        self.x_entry = tk.Entry(
            xy_row,
            textvariable=self.x_var,
            width=7,
            bg=THEME["input_bg"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            bd=0,
            highlightthickness=1,
            highlightbackground=THEME["border"],
            font=FONT_MONO,
        )
        self.x_entry.pack(side=tk.LEFT, padx=(4, 10), ipady=3)

        tk.Label(xy_row, text="Y:", bg=THEME["card"], fg=THEME["muted"], font=FONT_UI).pack(side=tk.LEFT)
        self.y_var = tk.StringVar(value=str(self.app.sticky_y))  # type: ignore[attr-defined]
        self.y_entry = tk.Entry(
            xy_row,
            textvariable=self.y_var,
            width=7,
            bg=THEME["input_bg"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            bd=0,
            highlightthickness=1,
            highlightbackground=THEME["border"],
            font=FONT_MONO,
        )
        self.y_entry.pack(side=tk.LEFT, padx=(4, 0), ipady=3)

        for entry in (self.x_entry, self.y_entry):
            entry.bind("<Return>", lambda _e: self._apply_manual_xy())

        xy_btns = tk.Frame(left_col, bg=THEME["card"])
        xy_btns.pack(fill=tk.X, pady=(0, 6))
        make_button(xy_btns, "Set Position", self._apply_manual_xy, variant="accent", padx=8, pady=3, font=FONT_SMALL).pack(side=tk.LEFT, padx=(0, 6))
        make_button(xy_btns, "Center", self.app.center_sticky_position, padx=8, pady=3, font=FONT_SMALL).pack(side=tk.LEFT)  # type: ignore[attr-defined]

        step_row = tk.Frame(left_col, bg=THEME["card"])
        step_row.pack(fill=tk.X)
        tk.Label(step_row, text="Arrow step (px):", bg=THEME["card"], fg=THEME["muted"], font=FONT_SMALL).pack(side=tk.LEFT, padx=(0, 6))
        self.step_var = tk.StringVar(value=str(self.config.step_px))
        step_spin = tk.Spinbox(
            step_row,
            from_=1,
            to=300,
            increment=5,
            textvariable=self.step_var,
            width=5,
            bg=THEME["input_bg"],
            fg=THEME["text"],
            buttonbackground=THEME["control"],
            insertbackground=THEME["text"],
            bd=0,
            highlightthickness=1,
            highlightbackground=THEME["border"],
            font=FONT_MONO,
            command=self._apply_step_size,
        )
        step_spin.pack(side=tk.LEFT)
        step_spin.bind("<Return>", lambda _e: self._apply_step_size())
        step_spin.bind("<FocusOut>", lambda _e: self._apply_step_size())

        # D-pad on right
        dpad = tk.Frame(split, bg=THEME["card"])
        dpad.pack(side=tk.RIGHT)
        make_button(dpad, "▲", lambda: self.app.move_sticky(0, -1), width=3, padx=4, pady=2).grid(row=0, column=1, padx=2, pady=2)  # type: ignore[attr-defined]
        make_button(dpad, "◀", lambda: self.app.move_sticky(-1, 0), width=3, padx=4, pady=2).grid(row=1, column=0, padx=2, pady=2)  # type: ignore[attr-defined]
        make_button(dpad, "●", self.app.center_sticky_position, width=3, padx=4, pady=2).grid(row=1, column=1, padx=2, pady=2)  # type: ignore[attr-defined]
        make_button(dpad, "▶", lambda: self.app.move_sticky(1, 0), width=3, padx=4, pady=2).grid(row=1, column=2, padx=2, pady=2)  # type: ignore[attr-defined]
        make_button(dpad, "▼", lambda: self.app.move_sticky(0, 1), width=3, padx=4, pady=2).grid(row=2, column=1, padx=2, pady=2)  # type: ignore[attr-defined]

        # --- Saved Positions card ---
        saved_card = self._card(tab, "Saved Positions")

        add_row = tk.Frame(saved_card, bg=THEME["card"])
        add_row.pack(fill=tk.X, pady=(0, 6))
        tk.Label(add_row, text="Label:", bg=THEME["card"], fg=THEME["muted"], font=FONT_SMALL).pack(side=tk.LEFT, padx=(0, 4))
        self.pos_name_var = tk.StringVar()
        name_entry = tk.Entry(
            add_row,
            textvariable=self.pos_name_var,
            bg=THEME["input_bg"],
            fg=THEME["text"],
            insertbackground=THEME["text"],
            bd=0,
            highlightthickness=1,
            highlightbackground=THEME["border"],
            font=FONT_UI,
        )
        name_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6), ipady=3)
        name_entry.bind("<Return>", lambda _e: self._save_current_position())

        make_button(add_row, "Save Current", self._save_current_position, variant="accent", padx=8, pady=3, font=FONT_SMALL).pack(side=tk.LEFT, padx=(0, 4))
        make_button(add_row, "Add X,Y", self._add_manual_position, padx=8, pady=3, font=FONT_SMALL).pack(side=tk.LEFT)

        list_row = tk.Frame(saved_card, bg=THEME["card"])
        list_row.pack(fill=tk.BOTH, expand=True)

        self.pos_listbox = tk.Listbox(
            list_row,
            height=4,
            bg=THEME["input_bg"],
            fg=THEME["text"],
            selectbackground=THEME["accent"],
            selectforeground="#FFFFFF",
            bd=0,
            highlightthickness=1,
            highlightbackground=THEME["border"],
            font=FONT_MONO,
            activestyle="none",
        )
        self.pos_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))
        self.pos_listbox.bind("<Double-Button-1>", lambda _e: self._jump_selected_position())

        pos_actions = tk.Frame(list_row, bg=THEME["card"])
        pos_actions.pack(side=tk.RIGHT, fill=tk.Y)
        make_button(pos_actions, "Go", self._jump_selected_position, variant="accent", width=7, pady=2, font=FONT_SMALL).pack(pady=(0, 4))
        make_button(pos_actions, "Delete", self._delete_selected_position, width=7, pady=2, font=FONT_SMALL).pack()

    def _build_shortcuts_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg=THEME["bg"], padx=4, pady=6)
        self.notebook.add(tab, text="Shortcuts")

        top_bar = tk.Frame(tab, bg=THEME["bg"])
        top_bar.pack(fill=tk.X, pady=(0, 6))

        self.shortcut_status_lbl = tk.Label(
            top_bar,
            text="Click Edit to change a key. Check Global to use from any app.",
            bg=THEME["bg"],
            fg=THEME["muted"],
            font=FONT_SMALL,
            anchor="w",
        )
        self.shortcut_status_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        make_button(
            top_bar,
            "Reset Defaults",
            self._reset_shortcuts,
            padx=8,
            pady=3,
            font=FONT_SMALL,
        ).pack(side=tk.RIGHT)

        container = tk.Frame(
            tab,
            bg=THEME["card"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        container.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(
            container,
            bg=THEME["card"],
            highlightthickness=0,
            height=220,
        )
        scrollbar = ttk.Scrollbar(
            container,
            orient=tk.VERTICAL,
            command=canvas.yview,
            style="Dark.Vertical.TScrollbar",
        )
        inner = tk.Frame(canvas, bg=THEME["card"], padx=8, pady=6)

        inner.bind(
            "<Configure>",
            lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfigure(win_id, width=e.width),
        )
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Mouse wheel scrolling inside shortcuts list
        def _on_wheel(e: tk.Event) -> None:
            canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

        canvas.bind("<MouseWheel>", _on_wheel)
        inner.bind("<MouseWheel>", _on_wheel)

        for cat_name, specs in iter_categories():
            tk.Label(
                inner,
                text=cat_name.upper(),
                bg=THEME["card"],
                fg=THEME["accent"],
                font=("Segoe UI", 8, "bold"),
                anchor="w",
            ).pack(fill=tk.X, pady=(6, 2))

            for spec in specs:
                row = tk.Frame(inner, bg=THEME["card"], pady=2)
                row.pack(fill=tk.X)
                row.bind("<MouseWheel>", _on_wheel)

                tk.Label(
                    row,
                    text=spec.label,
                    bg=THEME["card"],
                    fg=THEME["text"],
                    font=FONT_SMALL,
                    anchor="w",
                ).pack(side=tk.LEFT, fill=tk.X, expand=True)

                key_lbl = tk.Label(
                    row,
                    text="",
                    bg=THEME["input_bg"],
                    fg=THEME["text"],
                    font=FONT_MONO,
                    width=13,
                    pady=2,
                    highlightbackground=THEME["border"],
                    highlightthickness=1,
                )
                key_lbl.pack(side=tk.LEFT, padx=(4, 6))

                global_var = tk.BooleanVar(value=False)
                g_chk = tk.Checkbutton(
                    row,
                    text="Global",
                    variable=global_var,
                    command=lambda aid=spec.action_id: self._toggle_global_shortcut(aid),
                    bg=THEME["card"],
                    fg=THEME["muted"],
                    selectcolor=THEME["input_bg"],
                    activebackground=THEME["card"],
                    activeforeground=THEME["text"],
                    font=FONT_SMALL,
                    bd=0,
                    highlightthickness=0,
                )
                g_chk.pack(side=tk.LEFT, padx=(0, 6))

                make_button(
                    row,
                    "Edit",
                    lambda aid=spec.action_id: self._edit_shortcut(aid),
                    padx=7,
                    pady=1,
                    font=FONT_SMALL,
                ).pack(side=tk.LEFT)

                self._shortcut_widgets[spec.action_id] = (key_lbl, global_var)

    # ---- Callbacks ----
    def _toggle_drawer(self) -> None:
        self.config.drawer_expanded = not self.config.drawer_expanded
        if self.config.drawer_expanded:
            self.drawer.pack(fill=tk.BOTH, expand=True)
            self.drawer_btn.configure(text="▴ Compact")
        else:
            self.drawer.pack_forget()
            self.drawer_btn.configure(text="▾ Settings")
        self.app.persist_config()  # type: ignore[attr-defined]

    def _on_height_scale(self, val: str) -> None:
        if not self._updating_widgets:
            self.app.set_height(int(float(val)))  # type: ignore[attr-defined]

    def _on_width_scale(self, val: str) -> None:
        if not self._updating_widgets:
            self.app.set_width(int(float(val)))  # type: ignore[attr-defined]

    def _on_alpha_scale(self, val: str) -> None:
        if not self._updating_widgets:
            self.app.set_opacity(int(float(val)) / 100.0)  # type: ignore[attr-defined]

    def _choose_color(self) -> None:
        chosen = colorchooser.askcolor(
            color=self.config.mask_color,
            title="Select Reading Mask Color",
            parent=self.win,
        )
        if chosen and chosen[1]:
            self.app.set_color(chosen[1])  # type: ignore[attr-defined]

    def _apply_hex_entry(self) -> None:
        raw = self.hex_var.get().strip()
        normalized = normalize_hex_color(raw, fallback="")
        if not normalized:
            messagebox.showwarning(
                "Invalid Hex Color",
                "Please enter a 6-digit hex color like #1A2230.",
                parent=self.win,
            )
            self.hex_var.set(self.config.mask_color)
            return
        self.app.set_color(normalized)  # type: ignore[attr-defined]

    def _on_toggle_drag_handle(self) -> None:
        self.app.set_show_drag_handle(bool(self.drag_handle_var.get()))  # type: ignore[attr-defined]

    def _apply_manual_xy(self) -> None:
        try:
            x = int(self.x_var.get().strip())
            y = int(self.y_var.get().strip())
        except ValueError:
            messagebox.showwarning(
                "Invalid Coordinates",
                "Please enter valid integer values for X and Y.",
                parent=self.win,
            )
            return
        self.app.set_sticky_position(x, y, switch_to_sticky=True)  # type: ignore[attr-defined]

    def _apply_step_size(self) -> None:
        try:
            step = int(self.step_var.get().strip())
        except ValueError:
            self.step_var.set(str(self.config.step_px))
            return
        self.app.set_step_px(step)  # type: ignore[attr-defined]

    def _save_current_position(self) -> None:
        name = self.pos_name_var.get().strip()
        self.app.save_position(name, use_manual=False)  # type: ignore[attr-defined]
        self.pos_name_var.set("")

    def _add_manual_position(self) -> None:
        try:
            x = int(self.x_var.get().strip())
            y = int(self.y_var.get().strip())
        except ValueError:
            messagebox.showwarning(
                "Invalid Coordinates",
                "Please enter valid integer values for X and Y before adding.",
                parent=self.win,
            )
            return
        name = self.pos_name_var.get().strip()
        self.app.save_position(name, use_manual=True, manual_xy=(x, y))  # type: ignore[attr-defined]
        self.pos_name_var.set("")

    def _jump_selected_position(self) -> None:
        sel = self.pos_listbox.curselection()
        if sel:
            self.app.jump_to_saved_position(int(sel[0]))  # type: ignore[attr-defined]

    def _delete_selected_position(self) -> None:
        sel = self.pos_listbox.curselection()
        if sel:
            self.app.delete_saved_position(int(sel[0]))  # type: ignore[attr-defined]

    def _edit_shortcut(self, action_id: str) -> None:
        spec = ACTION_MAP[action_id]
        entry = self.config.shortcuts.get(action_id, {})
        self.app.global_hotkeys.update_hotkeys({})  # type: ignore[attr-defined]
        dlg = ShortcutCaptureDialog(
            self.win,
            spec.label,
            str(entry.get("key", "")),
            bool(entry.get("global", False)),
        )
        self.win.wait_window(dlg)
        if dlg.result_key is not None:
            self.app.update_shortcut(action_id, key=dlg.result_key)  # type: ignore[attr-defined]
        else:
            failed = self.app.global_hotkeys.update_hotkeys(self.config.shortcuts)  # type: ignore[attr-defined]
            self.sync_from_state(failed_globals=failed)

    def _toggle_global_shortcut(self, action_id: str) -> None:
        _, var = self._shortcut_widgets[action_id]
        self.app.update_shortcut(action_id, is_global=bool(var.get()))  # type: ignore[attr-defined]

    def _reset_shortcuts(self) -> None:
        self.app.reset_shortcuts()  # type: ignore[attr-defined]

    # ---- State Sync ----
    def sync_from_state(self, failed_globals: list[str] | None = None) -> None:
        """Refresh all UI labels, sliders, swatches, and lists from app state."""
        self._updating_widgets = True
        try:
            enabled = self.app.enabled  # type: ignore[attr-defined]
            self.status_dot.configure(fg=THEME["success"] if enabled else THEME["muted"])
            self.toggle_btn.configure(text="Hide Mask" if enabled else "Show Mask")
            set_button_active(self.toggle_btn, enabled)

            is_sticky = self.config.mode == "sticky"
            set_button_active(self.follow_top_btn, not is_sticky)
            set_button_active(self.sticky_top_btn, is_sticky)
            set_button_active(self.follow_tab_btn, not is_sticky)
            set_button_active(self.sticky_tab_btn, is_sticky)

            self.top_color_btn.configure(
                bg=self.config.mask_color, activebackground=self.config.mask_color
            )
            self.color_preview.configure(bg=self.config.mask_color)
            self.hex_var.set(self.config.mask_color)

            h = self.app.slit_height  # type: ignore[attr-defined]
            w = self.app.slit_width  # type: ignore[attr-defined]
            pct = int(round(self.config.alpha * 100))
            w_text = "Full" if w >= self.vw else f"{w} px"
            mode_tag = f"Sticky ({self.app.sticky_x},{self.app.sticky_y})" if is_sticky else "Follow"  # type: ignore[attr-defined]
            self.summary_lbl.configure(text=f"H:{h}  W:{w_text}  {pct}%  •  {mode_tag}")

            self.height_var.set(h)
            self.height_val_lbl.configure(text=f"{h} px")
            self.width_var.set(w)
            self.width_val_lbl.configure(text=w_text)
            self.alpha_var.set(pct)
            self.alpha_val_lbl.configure(text=f"{pct}%")

            for lvl, btn in self._blur_buttons.items():
                set_button_active(btn, lvl == self.config.blur_level)

            self.drag_handle_var.set(self.config.show_drag_handle)
            self.sync_xy_fields()
            self.step_var.set(str(self.config.step_px))

            self.pos_listbox.delete(0, tk.END)
            for pos in self.config.saved_positions:
                self.pos_listbox.insert(tk.END, f"{pos.name}  ({pos.x}, {pos.y})")

            conflicts = find_shortcut_conflicts(self.config.shortcuts)
            conflict_actions = {aid for group in conflicts.values() for aid in group}

            for action_id, (lbl, gvar) in self._shortcut_widgets.items():
                entry = self.config.shortcuts.get(action_id, {})
                key_str = str(entry.get("key", "")).strip()
                lbl.configure(
                    text=key_str if key_str else "Unbound",
                    fg=THEME["warn"] if action_id in conflict_actions else (THEME["text"] if key_str else THEME["muted"]),
                )
                gvar.set(bool(entry.get("global", False)))

            if failed_globals:
                names = ", ".join(ACTION_MAP[a].label for a in failed_globals if a in ACTION_MAP)
                self.shortcut_status_lbl.configure(
                    text=f"Could not register global hotkey (already in use): {names}",
                    fg=THEME["danger"],
                )
            elif conflicts:
                keys = ", ".join(conflicts.keys())
                self.shortcut_status_lbl.configure(
                    text=f"Shortcut conflict detected on: {keys}",
                    fg=THEME["warn"],
                )
            else:
                self.shortcut_status_lbl.configure(
                    text="Click Edit to change a key. Check Global to use from any app.",
                    fg=THEME["muted"],
                )
        finally:
            self._updating_widgets = False

    def sync_xy_fields(self) -> None:
        """Update X/Y entries without clobbering active user typing."""
        focused = self.win.focus_get()
        if focused not in (self.x_entry, self.y_entry):
            self.x_var.set(str(self.app.sticky_x))  # type: ignore[attr-defined]
            self.y_var.set(str(self.app.sticky_y))  # type: ignore[attr-defined]
