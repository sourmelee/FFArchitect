import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from ffarchitect.map_overview import overview_size, centered_fraction
from ffarchitect.gui import App
from ffarchitect.project import Project
from test_project import fixture


class OverviewTests(unittest.TestCase):
    def test_aspect_and_viewport_clamping(self):
        self.assertEqual(overview_size(1000, 500), (180, 90))
        self.assertEqual(overview_size(1, 2000), (1, 180))
        self.assertEqual(centered_fraction(90, 180, 1000, 200), 0.4)
        self.assertEqual(centered_fraction(0, 180, 1000, 200), 0)
        self.assertEqual(centered_fraction(180, 180, 1000, 200), 0.8)
        self.assertEqual(centered_fraction(90, 180, 100, 200), 0)

    def test_hidden_layer_view_and_paint_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            fixture(source)
            Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
            try:
                app = App()
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                app.update_idletasks()
                self.assertIsNotNone(app.overview.photo)
                self.assertEqual(app.map_image.getpixel((0, 0)), (255, 0, 0, 255))
                app.hidden_layers.add(0)
                app.refresh_layer_view()
                self.assertEqual(app.map_image.getpixel((0, 0)), (0, 0, 0, 255))
                with patch.object(app.project, "paint") as paint, patch.object(app.project, "fill") as fill:
                    event = SimpleNamespace(x=0, y=0)
                    app.paint(event)
                    app.fill(event)
                    app.start_rectangle(event)
                    paint.assert_not_called()
                    fill.assert_not_called()
                    self.assertIsNone(app.rectangle_start)
                self.assertFalse(app.dirty)
                app.solo_layer.set(True)
                app.refresh_layer_view()
                self.assertEqual(app.map_image.getpixel((0, 0)), (255, 0, 0, 255))
                self.assertEqual(app.project.edits, {})
            finally:
                app.update_idletasks()
                app.destroy()
