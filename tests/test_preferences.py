import json
import tempfile
import tkinter as tk
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from ffarchitect.core.preferences import Workspace, load_workspace, save_workspace, window_size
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
            with patch("ffarchitect.core.preferences.os.replace", side_effect=OSError("interrupted")):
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

    def test_every_theme_is_readable(self):
        """Text against its background in lists, fields and buttons, also when disabled or selected."""
        from tkinter import ttk
        from ffarchitect.core.themes import THEMES, apply_theme
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()

        def light(colour):
            parts = (value / 65535 for value in root.winfo_rgb(str(colour)))
            red, green, blue = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in parts)
            return 0.2126 * red + 0.7152 * green + 0.0722 * blue

        plain, own = tk.Canvas(root), tk.Canvas(root, background="#252a32")
        # each theme also after another one: ttk keeps the old settings of a theme it shares
        for theme in (*THEMES, *reversed(THEMES)):
            apply_theme(root, theme)
            style = ttk.Style(root)
            for canvas in (plain, tk.Canvas(root)):         # there before the theme, and made after it
                self.assertEqual(str(canvas.cget("background")), style.lookup(".", "background"))
            self.assertEqual(str(own.cget("background")), "#252a32")
            for widget, back, states in (
                    ("Treeview", "background", ((), ("selected",), ("selected", "focus"))),
                    ("TEntry", "fieldbackground", ((), ("focus",))), ("TSpinbox", "fieldbackground", ((), ("focus",))),
                    ("TCombobox", "fieldbackground", (("readonly",), ("readonly", "focus"))),
                    ("TButton", "background", ((), ("active",), ("pressed",), ("disabled",))),
                    ("TCheckbutton", "background", ((), ("active",), ("disabled",))),
                    ("TNotebook.Tab", "background", ((), ("selected",)))):
                for state in states:
                    one, two = sorted((light(style.lookup(widget, option, state)) for option in ("foreground", back)))
                    with self.subTest(theme=theme, widget=widget, state=state):
                        self.assertGreater((two + 0.05) / (one + 0.05), 2 if "disabled" in state else 4)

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
                from ffarchitect.core.themes import apply_theme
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


class LayoutPreferenceTests(unittest.TestCase):
    def test_files_without_layout_load_and_invalid_layout_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "workspace.json"
            save_workspace(path, Workspace(layout="classic"))
            self.assertEqual(load_workspace(path)[0].layout, "classic")
            self.assertEqual(Workspace().layout, "rpgmaker")
            data = json.loads(path.read_text(encoding="utf-8"))
            del data["layout"]                                   # written before the field existed
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(load_workspace(path), (Workspace(), None))
            data["layout"] = "tabs"
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertIsNotNone(load_workspace(path)[1])

    def test_rpgmaker_layout_docks_palette_left_and_paints(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            fixture(source)
            from PIL import Image
            Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
            save_workspace(root / "workspace.json", Workspace(layout="rpgmaker"))
            try:
                app = App(workspace_path=root / "workspace.json")
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                from ffarchitect.games.ffd.project import Project
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                app.update_idletasks()
                self.assertIsNotNone(app.palette_dock)
                self.assertTrue(str(app.palette_canvas).startswith(str(app.palette_dock)))
                self.assertFalse(str(app.palette_canvas).startswith(str(app.palette_tab)))
                self.assertEqual(app.palette_photo.width(), 256)
                from types import SimpleNamespace
                app.choose_tile(SimpleNamespace(x=20, y=4))
                self.assertEqual(app.selected_tile, 1)
                app.deiconify()
                app.geometry("1600x900")
                app.update()
                app.apply_layout_sashes()
                app.update()
                width = app.workspace_panes.winfo_width()
                if width > 1000:                                  # window manager honoured the size
                    self.assertEqual(app.workspace_panes.sashpos(0), app.DOCK_PX[0])
                    self.assertEqual(app.workspace_panes.sashpos(1), width - app.DOCK_PX[1])
                app.layout_choice.set("classic")
                app.change_layout()
                self.assertEqual(load_workspace(root / "workspace.json")[0].layout, "classic")
                self.assertIn("restart", app.status.get())
            finally:
                app.update_idletasks()
                app.destroy()


class ThemeGuardTests(unittest.TestCase):
    def test_theme_changed_broadcast_errors_are_contained(self):
        from ffarchitect.core.themes import guard_theme_changed
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            root.withdraw()
            guard_theme_changed(root)
            guard_theme_changed(root)                            # idempotent
            self.assertIn("catch", root.tk.eval("info body ::ttk::ThemeChanged"))
            # Simulate the Windows teardown failure inside the original broadcast.
            root.tk.eval('proc ::ttk::FFArchitectThemeChanged {} { error "application has been destroyed" }')
            root.tk.eval("::ttk::ThemeChanged")                  # must not raise
        finally:
            root.destroy()
