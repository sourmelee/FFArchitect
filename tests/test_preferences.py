import json
import tempfile
import tkinter as tk
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from ffarchitect.preferences import Workspace, load_workspace, save_workspace, window_size
from ffarchitect.gui import App


class WorkspaceTests(unittest.TestCase):
    def test_roundtrip_atomic_and_strict_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "config" / "workspace.json"
            custom = replace(Workspace(), theme="Dark", grouped_maps=True, zoom=2, width=1200)
            self.assertEqual(load_workspace(path), (Workspace(), None))
            save_workspace(path, custom)
            self.assertEqual(load_workspace(path), (custom, None))
            before = path.read_bytes()
            with patch("ffarchitect.preferences.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    save_workspace(path, Workspace())
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(path.parent.iterdir()), [path])
            with self.assertRaises(ValueError):
                save_workspace(path, replace(custom, zoom=True))
            self.assertEqual(path.read_bytes(), before)

    def test_bad_or_future_settings_are_not_modified(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "workspace.json"
            for raw in (b"{broken", b'{"format":"ffarchitect.workspace/99"}', b"x" * 17000):
                path.write_bytes(raw)
                settings, warning = load_workspace(path)
                self.assertEqual(settings, Workspace())
                self.assertIsNotNone(warning)
                self.assertEqual(path.read_bytes(), raw)

    def test_legacy_pixel_zoom_loads_as_1x(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "workspace.json"
            save_workspace(path, Workspace())
            for legacy in (8, 16, 32):
                data = json.loads(path.read_text(encoding="utf-8"))
                data["zoom"] = legacy
                path.write_text(json.dumps(data), encoding="utf-8")
                self.assertEqual(load_workspace(path), (Workspace(zoom=1), None))
            data["zoom"] = 4
            path.write_text(json.dumps(data), encoding="utf-8")
            loaded, warning = load_workspace(path)
            self.assertEqual(loaded, Workspace())
            self.assertIsNotNone(warning)

    def test_window_geometry_clamped(self):
        self.assertEqual(window_size(Workspace(), 800, 600), (768, 520))

    def test_app_restores_and_saves_view_choices(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "workspace.json"
            custom = replace(Workspace(), theme="Dark", grouped_maps=True,
                             show_overview=False, show_toolbar=False, show_grid=True, zoom=3)
            save_workspace(path, custom)
            try:
                probe = tk.Tk()
            except tk.TclError as exc:
                self.skipTest(str(exc))
            probe.destroy()
            app = App(workspace_path=path)
            try:
                app.withdraw()
                self.assertEqual(app.theme_choice.get(), "Dark")
                from ffarchitect.themes import apply_theme
                for theme in ("Light", "Classic", "Dark"):
                    apply_theme(app, theme)
                self.assertEqual(app.zoom_factor, 3)
                self.assertTrue(app.grouped_maps.get())
                self.assertFalse(app.show_overview.get())
                self.assertFalse(app.show_toolbar.get())
                self.assertTrue(app.show_grid.get())
                app.show_event_sprites.set(False)
                app.show_toolbar.set(True)
                app.toggle_toolbar()
                app.save_workspace_now()
                restored, warning = load_workspace(path)
                self.assertIsNone(warning)
                self.assertTrue(restored.show_toolbar)
                self.assertFalse(restored.show_event_sprites)
                self.assertFalse(app.dirty)
            finally:
                app.update_idletasks()
                app.destroy()
