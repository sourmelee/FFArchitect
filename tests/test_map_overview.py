import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from ffarchitect.map_overview import (BLOCKED, DAMAGE, EMPTY, UNKNOWN, WADING, cell_colour, centered_fraction,
                                      minimap_image, overview_scale, overview_size)
from ffarchitect.terrain_overlay import Cell
from ffarchitect.gui import App
from ffarchitect.project import Project
from test_project import fixture


class OverviewTests(unittest.TestCase):
    def test_native_minimap_colours_and_integer_scale(self):
        self.assertEqual(overview_scale(255, 250), 1)
        self.assertEqual(overview_scale(17, 22), 11)
        # capk: one tileset, chips 0..2 with minimap classes 0, 1, 2 (word 9 = A >> 28).
        chips = b"".join((cls << 28).to_bytes(4, "big") + bytes(3) for cls in (0, 1, 2))
        section = (3).to_bytes(2, "big") + chips + b"\0\0"
        capk = (1).to_bytes(4, "little") + (12).to_bytes(4, "little") + (12 + len(section)).to_bytes(4, "little") + section
        const = bytearray(0xc0)
        const[0xab] = 3                                   # palette entries
        const[0xac:0xb5] = bytes((0, 0, 0, 10, 200, 30, 240, 240, 240))
        const[0xb8:0xbb] = bytes((0, 2, 1))               # class -> palette index
        image = minimap_image(3, 1, [0, 1, 2], capk, {0: 0, 1: -1}, bytes(const))
        # palette 0 is transparent (black backing); class 1 -> palette 2, class 2 -> palette 1
        self.assertEqual(list(image.getdata()), [(0, 0, 0), (240, 240, 240), (10, 200, 30)])
        with self.assertRaises(ValueError):
            minimap_image(2, 2, [0], capk, {0: 0}, bytes(const))

    def test_passage_fallback_colours(self):
        self.assertEqual(cell_colour(0, None), EMPTY)
        self.assertEqual(cell_colour(5, None), UNKNOWN)
        self.assertEqual(cell_colour(5, Cell(15, None, (0, 0))), UNKNOWN)
        self.assertEqual(cell_colour(5, Cell(15, 1, (0, 0))), BLOCKED)
        self.assertEqual(cell_colour(5, Cell(15, 0x11, (0, 0))), DAMAGE)
        self.assertEqual(cell_colour(5, Cell(15, 0x100, (0, 0))), WADING)
        self.assertNotEqual(cell_colour(5, Cell(15, 0x400, (0, 0))), WADING)   # water battle bg only
        open_a = cell_colour(5, Cell(15, 0, (3, 0)))
        self.assertNotIn(open_a, (EMPTY, UNKNOWN, BLOCKED, DAMAGE, WADING))
        self.assertEqual(open_a, cell_colour(9, Cell(0, 0, (3, 0))))      # stable per chip terrain ID

    def test_aspect_and_viewport_clamping(self):
        # Whole-number cell sizes only; never below one pixel per cell.
        self.assertEqual(overview_size(1000, 500), (1000, 500))
        self.assertEqual(overview_size(255, 250), (255, 250))
        self.assertEqual(overview_size(40, 20), (240, 120))
        self.assertEqual(overview_size(17, 22), (187, 242))
        self.assertEqual(overview_size(1, 2000), (1, 2000))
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
                # The fixture has no minimap classes, so the passage view is used.
                self.assertIn("passage", app.overview.cget("text"))
                self.assertEqual(app.surface.pixel(0, 0), (255, 0, 0, 255))
                app.hidden_layers.add(0)
                app.refresh_layer_view()
                self.assertEqual(app.surface.pixel(0, 0), (0, 0, 0, 255))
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
                self.assertEqual(app.surface.pixel(0, 0), (255, 0, 0, 255))
                self.assertEqual(app.project.edits, {})
            finally:
                app.update_idletasks()
                app.destroy()
