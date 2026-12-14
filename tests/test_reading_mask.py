"""Unit and smoke tests for Reading Mask."""

from __future__ import annotations

from pathlib import Path
import json
import tempfile
from types import SimpleNamespace
import unittest
import xml.etree.ElementTree as ET

from reading_mask.app import ReadingMaskApp
from reading_mask.assets import resource_path
from reading_mask.config import AppConfig, SavedPosition, load_config, normalize_hex_color, save_config
from reading_mask.shortcuts import (
    ACTION_SPECS,
    default_shortcuts,
    event_to_shortcut,
    find_shortcut_conflicts,
    has_modifiers,
    merge_shortcuts,
    normalize_shortcut,
    to_tk_sequences,
    to_win32_hotkey,
)
from reading_mask.win32_utils import GlobalHotkeyManager, compute_panel_rects


class TestConfig(unittest.TestCase):
    def test_normalize_hex_color(self) -> None:
        self.assertEqual(normalize_hex_color("#1a2b3c"), "#1A2B3C")
        self.assertEqual(normalize_hex_color("abcdef"), "#ABCDEF")
        self.assertEqual(normalize_hex_color("not-a-color", "#123456"), "#123456")

    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "settings.json"
            cfg = AppConfig(
                slit_height=180,
                slit_width=900,
                mask_color="#16202e",
                alpha=0.75,
                blur_level=3,
                mode="sticky",
                sticky_x=500,
                sticky_y=320,
                step_px=25,
                saved_positions=[SavedPosition("Header", 500, 200)],
            )
            save_config(cfg, cfg_path)

            loaded = load_config(cfg_path)
            self.assertEqual(loaded.slit_height, 180)
            self.assertEqual(loaded.slit_width, 900)
            self.assertEqual(loaded.mask_color, "#16202E")
            self.assertEqual(loaded.alpha, 0.75)
            self.assertEqual(loaded.blur_level, 3)
            self.assertEqual(loaded.mode, "sticky")
            self.assertEqual((loaded.sticky_x, loaded.sticky_y), (500, 320))
            self.assertEqual(loaded.step_px, 25)
            self.assertEqual(len(loaded.saved_positions), 1)
            self.assertEqual(loaded.saved_positions[0].name, "Header")

    def test_corrupt_json_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "settings.json"
            cfg_path.write_text("{broken json", encoding="utf-8")
            loaded = load_config(cfg_path)
            self.assertEqual(loaded.mode, "follow")
            self.assertEqual(loaded.mask_color, "#000000")


class TestShortcuts(unittest.TestCase):
    def test_normalize_and_sequences(self) -> None:
        self.assertEqual(normalize_shortcut("control+shift+b"), "Ctrl+Shift+B")
        self.assertEqual(normalize_shortcut("space"), "Space")
        self.assertEqual(normalize_shortcut("+"), "+")
        self.assertIn("<Control-Shift-B>", to_tk_sequences("Ctrl+Shift+B"))
        self.assertEqual(to_tk_sequences("Space"), ["<space>"])
        self.assertEqual(to_tk_sequences("+"), ["<plus>", "<KP_Add>"])

    def test_win32_hotkey_and_modifiers(self) -> None:
        self.assertTrue(has_modifiers("Ctrl+Alt+M"))
        self.assertFalse(has_modifiers("Shift+B"))
        self.assertFalse(has_modifiers("Up"))
        mods, vk = to_win32_hotkey("Ctrl+Alt+M") or (0, 0)
        self.assertEqual(vk, ord("M"))
        self.assertTrue(mods & 0x0002)  # MOD_CONTROL
        self.assertTrue(mods & 0x0001)  # MOD_ALT

    def test_event_to_shortcut(self) -> None:
        ev = SimpleNamespace(keysym="m", state=0x0004)  # Ctrl+m
        self.assertEqual(event_to_shortcut(ev), "Ctrl+M")  # type: ignore[arg-type]
        mod_only = SimpleNamespace(keysym="Control_L", state=0x0004)
        self.assertIsNone(event_to_shortcut(mod_only))  # type: ignore[arg-type]

    def test_conflicts_and_merge(self) -> None:
        shortcuts = default_shortcuts()
        self.assertEqual(find_shortcut_conflicts(shortcuts), {})
        shortcuts["toggle_sticky"]["key"] = "Space"
        conflicts = find_shortcut_conflicts(shortcuts)
        self.assertIn("Space", conflicts)
        self.assertEqual(set(conflicts["Space"]), {"toggle_mask", "toggle_sticky"})

        merged = merge_shortcuts({"toggle_mask": {"key": "F8", "global": True}})
        self.assertEqual(merged["toggle_mask"], {"key": "F8", "global": True})
        self.assertEqual(len(merged), len(ACTION_SPECS))


class TestGeometryAndAssets(unittest.TestCase):
    def test_compute_panel_rects_full_width(self) -> None:
        top, bot, left, right = compute_panel_rects(500, 400, 1920, 100, 0, 0, 1920, 1080)
        self.assertEqual(top, (0, 0, 1920, 350))
        self.assertEqual(bot, (0, 450, 1920, 630))
        self.assertEqual(left, (0, 0, 0, 0))
        self.assertEqual(right, (0, 0, 0, 0))

    def test_compute_panel_rects_narrow_negative_monitor(self) -> None:
        top, bot, left, right = compute_panel_rects(-960, 540, 400, 120, -1920, 0, 3840, 1080)
        self.assertEqual(top, (-1920, 0, 3840, 480))
        self.assertEqual(bot, (-1920, 600, 3840, 480))
        self.assertEqual(left, (-1920, 480, 760, 120))
        self.assertEqual(right, (-760, 480, 2680, 120))

    def test_bundled_assets_exist(self) -> None:
        self.assertTrue(resource_path("assets/reading_mask.ico").is_file())
        self.assertTrue(resource_path("assets/reading_mask.png").is_file())

    def test_msix_manifest_template_and_assets(self) -> None:
        root = Path(__file__).resolve().parent.parent
        identity = json.loads((root / "msix" / "msix_identity.json").read_text(encoding="utf-8"))
        template = (root / "msix" / "AppxManifest.template.xml").read_text(encoding="utf-8")
        rendered = template
        for key, val in identity.items():
            rendered = rendered.replace(f"${{{key}}}", str(val))
        parsed = ET.fromstring(rendered)
        self.assertTrue(parsed.tag.endswith("Package"))

        assets_dir = root / "msix" / "Assets"
        for filename in (
            "Square44x44Logo.png",
            "Square71x71Logo.png",
            "Square150x150Logo.png",
            "Wide310x150Logo.png",
            "StoreLogo.png",
            "StoreListingIcon_300x300.png",
        ):
            self.assertTrue((assets_dir / filename).is_file(), f"Missing {filename}")

    def test_global_hotkey_manager_lifecycle(self) -> None:
        mgr = GlobalHotkeyManager()
        try:
            failed = mgr.update_hotkeys(
                {"toggle_mask": {"key": "Ctrl+Alt+Shift+F12", "global": True}}
            )
            self.assertEqual(failed, [])
            self.assertEqual(mgr.poll_triggered(), [])
        finally:
            mgr.stop()


class TestAppSmoke(unittest.TestCase):
    def test_app_actions_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "settings.json"
            app = ReadingMaskApp(config_path=cfg_path)
            try:
                app.set_color("#123456")
                app.set_mode("sticky")
                app.set_sticky_position(300, 250)
                app.move_sticky(1, -1)
                expected_x = 300 + app.config.step_px
                expected_y = 250 - app.config.step_px
                self.assertEqual((app.sticky_x, app.sticky_y), (expected_x, expected_y))

                app.save_position("My Spot")
                self.assertEqual(len(app.config.saved_positions), 1)
                app.update_shortcut("toggle_mask", key="F9", is_global=False)
                app.root.update_idletasks()
            finally:
                app.quit_app()

            reloaded = load_config(cfg_path)
            self.assertEqual(reloaded.mask_color, "#123456")
            self.assertEqual(reloaded.mode, "sticky")
            self.assertEqual(reloaded.shortcuts["toggle_mask"]["key"], "F9")
            self.assertEqual(len(reloaded.saved_positions), 1)


if __name__ == "__main__":
    unittest.main()
