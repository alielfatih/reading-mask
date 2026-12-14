"""Main application controller tying together mask panels, UI, config, and shortcuts."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, ttk

from reading_mask.assets import resource_path
from reading_mask.config import AppConfig, SavedPosition, load_config, normalize_hex_color, save_config
from reading_mask.shortcuts import to_tk_sequences
from reading_mask.ui_components import (
    DragHandleOverlay,
    MaskControllerWindow,
    ScreenPickerOverlay,
)
from reading_mask.win32_utils import (
    GlobalHotkeyManager,
    MaskPanel,
    compute_panel_rects,
    enable_dpi_awareness,
    get_cursor_pos,
    get_virtual_screen_bounds,
)


class ReadingMaskApp:
    """Desktop reading mask application with follow and sticky modes."""

    MAX_BLUR = 5

    def __init__(self, config_path: Path | None = None) -> None:
        enable_dpi_awareness()

        self._config_path = config_path
        self.config: AppConfig = load_config(config_path)

        self._save_after_id: str | None = None
        self._bound_sequences: dict[tk.Misc, list[str]] = {}
        self._picker: ScreenPickerOverlay | None = None
        self._icon_image: tk.PhotoImage | None = None

        self.root = tk.Tk()
        self.root.withdraw()
        self._apply_app_icon(self.root)

        self.vx, self.vy, self.vw, self.vh = get_virtual_screen_bounds(
            self.root.winfo_screenwidth(),
            self.root.winfo_screenheight(),
        )

        self.enabled = True
        self.slit_height = self._clamp_height(self.config.slit_height)
        self.slit_width = self._clamp_width(
            self.vw if self.config.slit_width is None else self.config.slit_width
        )
        self.sticky_x, self.sticky_y = self._clamp_center(
            self.vx + self.vw // 2 if self.config.sticky_x is None else self.config.sticky_x,
            self.vy + self.vh // 2 if self.config.sticky_y is None else self.config.sticky_y,
        )

        self.panels = [
            MaskPanel(
                self.root,
                self.config.mask_color,
                self.config.alpha,
                self.config.blur_level,
            )
            for _ in range(4)
        ]
        self.top_panel, self.bot_panel, self.left_panel, self.right_panel = self.panels

        self.drag_handle = DragHandleOverlay(
            self.root,
            on_drag_move=self._on_handle_drag,
            on_drag_end=self._on_handle_drag_end,
            on_focus_bind=lambda _win: None,
        )

        self.ctrl = MaskControllerWindow(
            self, self.config, self.vw, self.vh, self.vx, self.vy
        )
        self._apply_app_icon(self.ctrl.win)

        self.global_hotkeys = GlobalHotkeyManager()
        self._actions: dict[str, Callable[[], None]] = self._build_action_map()

        self._apply_shortcuts()
        self._update_loop()

    def _apply_app_icon(self, window: tk.Toplevel | tk.Tk) -> None:
        ico = resource_path("assets/reading_mask.ico")
        png = resource_path("assets/reading_mask.png")
        try:
            if ico.exists():
                window.iconbitmap(default=str(ico))
        except tk.TclError:
            pass
        try:
            if png.exists():
                if self._icon_image is None:
                    self._icon_image = tk.PhotoImage(file=str(png))
                window.iconphoto(True, self._icon_image)
        except tk.TclError:
            pass

    def _build_action_map(self) -> dict[str, Callable[[], None]]:
        return {
            "toggle_mask": self.toggle_mask,
            "toggle_sticky": self.toggle_mode,
            "move_up": lambda: self.move_sticky(0, -1),
            "move_down": lambda: self.move_sticky(0, 1),
            "move_left": lambda: self.move_sticky(-1, 0),
            "move_right": lambda: self.move_sticky(1, 0),
            "pick_position": self.start_screen_picker,
            "height_inc": lambda: self.adjust_height(20),
            "height_dec": lambda: self.adjust_height(-20),
            "width_inc": lambda: self.adjust_width(80),
            "width_dec": lambda: self.adjust_width(-80),
            "width_full": self.reset_width,
            "opacity_inc": lambda: self.adjust_opacity(0.08),
            "opacity_dec": lambda: self.adjust_opacity(-0.08),
            "blur_inc": lambda: self.adjust_blur(1),
            "blur_dec": lambda: self.adjust_blur(-1),
            "pick_color": self.open_color_picker,
            "quit_app": self.quit_app,
        }

    # ---- Clamping helpers ----
    def _clamp_height(self, height: int) -> int:
        return max(40, min(max(40, self.vh - 40), int(height)))

    def _clamp_width(self, width: int) -> int:
        return max(100, min(self.vw, int(width)))

    def _clamp_center(self, x: int, y: int) -> tuple[int, int]:
        cx = max(self.vx, min(self.vx + self.vw, int(x)))
        cy = max(self.vy, min(self.vy + self.vh, int(y)))
        return cx, cy

    # ---- Persistence ----
    def persist_config(self, debounce_ms: int = 0) -> None:
        """Save configuration immediately or after a short debounce window."""
        self.config.slit_height = self.slit_height
        self.config.slit_width = None if self.slit_width >= self.vw else self.slit_width
        self.config.sticky_x = self.sticky_x
        self.config.sticky_y = self.sticky_y

        if self._save_after_id:
            self.root.after_cancel(self._save_after_id)
            self._save_after_id = None

        if debounce_ms > 0:
            self._save_after_id = self.root.after(debounce_ms, self._flush_config)
        else:
            self._flush_config()

    def _flush_config(self) -> None:
        self._save_after_id = None
        save_config(self.config, self._config_path)

    # ---- Shortcut management ----
    def _apply_shortcuts(self) -> None:
        targets: tuple[tk.Misc, ...] = (self.root, self.ctrl.win, self.drag_handle.win)
        for target, seqs in self._bound_sequences.items():
            for seq in seqs:
                try:
                    target.unbind(seq)
                except tk.TclError:
                    pass
        self._bound_sequences.clear()

        for target in targets:
            bound: list[str] = []
            for action_id, entry in self.config.shortcuts.items():
                key_str = str(entry.get("key", "")).strip()
                if not key_str:
                    continue
                action = self._actions.get(action_id)
                if action is None:
                    continue
                for seq in to_tk_sequences(key_str):
                    try:
                        target.bind(
                            seq,
                            lambda e, fn=action: self._handle_local_shortcut(e, fn),
                        )
                        bound.append(seq)
                    except tk.TclError:
                        pass
            self._bound_sequences[target] = bound

        failed_globals = self.global_hotkeys.update_hotkeys(self.config.shortcuts)
        self.ctrl.sync_from_state(failed_globals=failed_globals)

    def _handle_local_shortcut(self, event: tk.Event, action: Callable[[], None]) -> str | None:
        if isinstance(event.widget, (tk.Entry, tk.Spinbox, ttk.Entry, ttk.Spinbox)):
            return None
        action()
        return "break"

    def update_shortcut(
        self,
        action_id: str,
        *,
        key: str | None = None,
        is_global: bool | None = None,
    ) -> None:
        entry = dict(self.config.shortcuts.get(action_id, {"key": "", "global": False}))
        if key is not None:
            entry["key"] = key
        if is_global is not None:
            entry["global"] = bool(is_global)
        self.config.shortcuts[action_id] = entry
        self._apply_shortcuts()
        self.persist_config()

    def reset_shortcuts(self) -> None:
        from reading_mask.shortcuts import default_shortcuts

        self.config.shortcuts = default_shortcuts()
        self._apply_shortcuts()
        self.persist_config()

    # ---- Style & dimensions ----
    def _sync_panel_styles(self) -> None:
        for panel in self.panels:
            panel.apply_style(
                self.config.mask_color,
                self.config.alpha,
                self.config.blur_level,
            )

    def toggle_mask(self) -> None:
        self.enabled = not self.enabled
        if not self.enabled:
            for panel in self.panels:
                panel.hide()
            self.drag_handle.hide()
        self.ctrl.sync_from_state()

    def set_height(self, height: int) -> None:
        self.slit_height = self._clamp_height(height)
        self.ctrl.sync_from_state()
        self.persist_config(debounce_ms=250)

    def adjust_height(self, delta: int) -> None:
        self.set_height(self.slit_height + delta)

    def set_width(self, width: int) -> None:
        self.slit_width = self._clamp_width(width)
        self.ctrl.sync_from_state()
        self.persist_config(debounce_ms=250)

    def adjust_width(self, delta: int) -> None:
        self.set_width(self.slit_width + delta)

    def reset_width(self) -> None:
        self.set_width(self.vw)

    def set_opacity(self, alpha: float) -> None:
        self.config.alpha = max(0.10, min(0.95, round(alpha, 2)))
        self._sync_panel_styles()
        self.ctrl.sync_from_state()
        self.persist_config(debounce_ms=250)

    def adjust_opacity(self, delta: float) -> None:
        self.set_opacity(self.config.alpha + delta)

    def set_blur(self, level: int) -> None:
        self.config.blur_level = max(0, min(self.MAX_BLUR, int(level)))
        self._sync_panel_styles()
        self.ctrl.sync_from_state()
        self.persist_config()

    def adjust_blur(self, delta: int) -> None:
        self.set_blur(self.config.blur_level + delta)

    def set_color(self, hex_color: str) -> None:
        self.config.mask_color = normalize_hex_color(hex_color, self.config.mask_color)
        self._sync_panel_styles()
        self.ctrl.sync_from_state()
        self.persist_config()

    def open_color_picker(self) -> None:
        chosen = colorchooser.askcolor(
            color=self.config.mask_color,
            title="Select Reading Mask Color",
            parent=self.ctrl.win,
        )
        if chosen and chosen[1]:
            self.set_color(chosen[1])

    # ---- Sticky & positioning ----
    def set_mode(self, mode: str) -> None:
        target = "sticky" if mode == "sticky" else "follow"
        if target == "sticky" and self.config.mode != "sticky":
            cx, cy = get_cursor_pos()
            self.sticky_x, self.sticky_y = self._clamp_center(cx, cy)
        self.config.mode = target
        if target != "sticky":
            self.drag_handle.hide()
        self.ctrl.sync_from_state()
        self.persist_config()

    def toggle_mode(self) -> None:
        self.set_mode("follow" if self.config.mode == "sticky" else "sticky")

    def set_show_drag_handle(self, show: bool) -> None:
        self.config.show_drag_handle = bool(show)
        if not self.config.show_drag_handle:
            self.drag_handle.hide()
        self.ctrl.sync_from_state()
        self.persist_config()

    def set_step_px(self, step: int) -> None:
        self.config.step_px = max(1, min(300, int(step)))
        self.ctrl.sync_from_state()
        self.persist_config()

    def set_sticky_position(self, x: int, y: int, *, switch_to_sticky: bool = True) -> None:
        self.sticky_x, self.sticky_y = self._clamp_center(x, y)
        if switch_to_sticky:
            self.config.mode = "sticky"
        self.ctrl.sync_from_state()
        self.persist_config(debounce_ms=200)

    def center_sticky_position(self) -> None:
        self.set_sticky_position(
            self.vx + self.vw // 2,
            self.vy + self.vh // 2,
            switch_to_sticky=True,
        )

    def move_sticky(self, dx_units: int, dy_units: int) -> None:
        if self.config.mode != "sticky":
            cx, cy = get_cursor_pos()
            self.sticky_x, self.sticky_y = self._clamp_center(cx, cy)
            self.config.mode = "sticky"
        step = self.config.step_px
        self.sticky_x, self.sticky_y = self._clamp_center(
            self.sticky_x + dx_units * step,
            self.sticky_y + dy_units * step,
        )
        self.ctrl.sync_from_state()
        self.persist_config(debounce_ms=250)

    def _on_handle_drag(self, dx: int, dy: int) -> None:
        self.sticky_x, self.sticky_y = self._clamp_center(
            self.sticky_x + dx, self.sticky_y + dy
        )
        self.ctrl.sync_xy_fields()

    def _on_handle_drag_end(self) -> None:
        self.ctrl.sync_from_state()
        self.persist_config()

    def start_screen_picker(self) -> None:
        if self._picker is not None:
            self._picker.close()
        self._picker = ScreenPickerOverlay(
            self.root,
            self.vx,
            self.vy,
            self.vw,
            self.vh,
            on_pick=self._on_screen_picked,
        )

    def _on_screen_picked(self, x: int, y: int) -> None:
        self._picker = None
        self.set_sticky_position(x, y, switch_to_sticky=True)

    def save_position(
        self,
        name: str,
        *,
        use_manual: bool = False,
        manual_xy: tuple[int, int] | None = None,
    ) -> None:
        if use_manual and manual_xy is not None:
            px, py = self._clamp_center(*manual_xy)
        elif self.config.mode == "sticky":
            px, py = self.sticky_x, self.sticky_y
        else:
            px, py = self._clamp_center(*get_cursor_pos())

        label = name.strip() or f"Spot {len(self.config.saved_positions) + 1}"
        self.config.saved_positions.append(SavedPosition(name=label, x=px, y=py))
        self.ctrl.sync_from_state()
        self.persist_config()

    def jump_to_saved_position(self, index: int) -> None:
        if 0 <= index < len(self.config.saved_positions):
            pos = self.config.saved_positions[index]
            self.set_sticky_position(pos.x, pos.y, switch_to_sticky=True)

    def delete_saved_position(self, index: int) -> None:
        if 0 <= index < len(self.config.saved_positions):
            del self.config.saved_positions[index]
            self.ctrl.sync_from_state()
            self.persist_config()

    # ---- Main loop ----
    def _update_loop(self) -> None:
        for action_id in self.global_hotkeys.poll_triggered():
            action = self._actions.get(action_id)
            if action is not None:
                action()

        if self.enabled:
            if self.config.mode == "sticky":
                cx, cy = self.sticky_x, self.sticky_y
            else:
                cx, cy = get_cursor_pos()

            top_rect, bot_rect, left_rect, right_rect = compute_panel_rects(
                cx,
                cy,
                self.slit_width,
                self.slit_height,
                self.vx,
                self.vy,
                self.vw,
                self.vh,
            )
            self.top_panel.set_rect(*top_rect)
            self.bot_panel.set_rect(*bot_rect)
            self.left_panel.set_rect(*left_rect)
            self.right_panel.set_rect(*right_rect)

            show_handle = self.config.mode == "sticky" and self.config.show_drag_handle
            self.drag_handle.update_position(
                cx,
                cy,
                self.slit_width,
                self.slit_height,
                self.vx,
                self.vy,
                self.vw,
                self.vh,
                visible=show_handle,
            )

        self.root.after(self.config.poll_ms, self._update_loop)

    def quit_app(self) -> None:
        try:
            self.config.ctrl_x = self.ctrl.win.winfo_x()
            self.config.ctrl_y = self.ctrl.win.winfo_y()
        except tk.TclError:
            pass
        self.persist_config()
        self.global_hotkeys.stop()
        if self._picker is not None:
            self._picker.close()
        self.drag_handle.destroy()
        for panel in self.panels:
            panel.destroy()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> None:
        self.root.mainloop()
