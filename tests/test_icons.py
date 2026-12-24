import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from ffarchitect.core.icons import DRAW, SIZE, icon, ui_scale


class IconTests(unittest.TestCase):
    def test_every_icon_is_16px_pixel_art_at_whole_scales(self):
        for name in DRAW:
            with self.subTest(icon=name):
                base = icon(name)
                self.assertEqual(base.size, (SIZE, SIZE))
                self.assertGreater(sum(1 for p in base.getdata() if p[3]), 20)   # not blank
                double = icon(name, 2)
                self.assertEqual(double.size, (32, 32))
                self.assertEqual(double.getpixel((5, 9)), base.getpixel((2, 4)))  # nearest neighbour
        self.assertEqual(len({icon(n).tobytes() for n in DRAW}), len(DRAW))      # all distinct
        for bad in (0, 1.5, "2"):
            with self.assertRaises(ValueError):
                icon("save", bad)

    def test_ui_scale_is_whole_number(self):
        self.assertEqual(ui_scale(1.3333), 1)     # 96 DPI
        self.assertEqual(ui_scale(2.0), 1)        # 144 DPI: no fractional icons
        self.assertEqual(ui_scale(2.6667), 2)     # 192 DPI
        self.assertEqual(ui_scale(0.5), 1)


class IconToolbarTests(unittest.TestCase):
    def test_toolbar_drives_tools_layers_and_zoom(self):
        from PIL import Image
        from test_project import fixture
        from ffarchitect.gui import App
        from ffarchitect.core.preferences import Workspace, save_workspace
        from ffarchitect.games.ffd.project import Project
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            fixture(source)
            Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
            save_workspace(root / "w.json", Workspace())
            try:
                app = App(workspace_path=root / "w.json")
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                buttons = app.toolbar_buttons
                self.assertEqual(set(buttons), {n for g in app.TOOLBAR
                                                for n, *_ in (g[1] if isinstance(g[0], str) else g)})
                buttons["layer_event"].invoke()
                self.assertEqual((app.tabs.select(), app.layer_mode.get()), (str(app.event_tab), "event"))
                buttons["fill"].invoke()                          # a map tool returns to tile editing
                self.assertEqual((app.tile_tool.get(), app.tabs.select()), ("Fill", str(app.palette_tab)))
                self.assertEqual(app.layer_mode.get(), "lower")
                buttons["zoom_3"].invoke()
                self.assertEqual((app.zoom_factor, app.tile_px), (3, 48))
                app.tabs.select(app.event_tab)
                app.change_tab()
                self.assertEqual(app.layer_mode.get(), "event")
            finally:
                app.update_idletasks()
                app.destroy()


if __name__ == "__main__":
    unittest.main()
