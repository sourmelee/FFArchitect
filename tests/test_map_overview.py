import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from ffarchitect.games.ffd.map_overview import (BLOCKED, DAMAGE, EMPTY, UNKNOWN, WADING, cell_colour, centered_fraction,
                                      minimap_image, overview_scale, overview_size)
from ffarchitect.games.ffd.terrain_overlay import Cell
from ffarchitect.gui import App
from ffarchitect.games.ffd.project import Project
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


class NativePaletteTests(unittest.TestCase):
    def test_retail_sized_sheet_palette_is_native_and_scrolls(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            fixture(source)
            sheet = Image.new("RGBA", (512, 512), "black")
            sheet.paste((10, 20, 30, 255), (32, 0, 64, 32))          # tile 1
            sheet.paste((40, 50, 60, 255), (0, 256, 32, 288))        # tile 128
            sheet.save(source / "mc1_0.png")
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
                self.assertEqual((app.palette_cell, app.tile_px), (32, 32))
                self.assertEqual((app.palette_photo.width(), app.palette_photo.height()), (512, 512))
                self.assertEqual(tuple(app.tk.call(str(app.palette_photo), "get", 40, 8)), (10, 20, 30))
                app.choose_tile(SimpleNamespace(x=40, y=8))
                self.assertEqual(app.selected_tile, 1)
                app.palette_canvas.yview_moveto(0.5)                 # rows 8.. at the top
                app.update_idletasks()
                app.choose_tile(SimpleNamespace(x=8, y=8))
                self.assertEqual(app.selected_tile, 128)
                self.assertEqual(app.palette_cell_at(SimpleNamespace(x=600, y=8)), None)
            finally:
                app.update_idletasks()
                app.destroy()


class ShellStatusTests(unittest.TestCase):
    def test_status_fields_layer_modes_and_zoom_shortcuts(self):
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
                key = app.current.ref.key
                text = app.describe_cell(0, 0)
                self.assertTrue(text.startswith(f"{key} · cell 0, 0 · L0 word 0x"), text)
                self.assertEqual(app.target_info.get(), "Inspect only (source not verified for writing)")
                with patch.object(app, "active_target", return_value="retail-1.2.0"):
                    app.update_target_info()
                    self.assertEqual(app.target_info.get(),
                                     "Target retail-1.2.0 \u00b7 Paint tiles and layers in place: Corpus")
                    app.set_layer_mode("event")
                    self.assertEqual(app.tabs.select(), str(app.event_tab))
                    self.assertEqual(app.target_info.get(),
                                     "Target retail-1.2.0 \u00b7 Edit command fields in place: Corpus")
                app.set_layer_mode("lower")
                self.assertEqual((app.tabs.select(), app.layer.get()), (str(app.palette_tab), "0"))
                app.set_zoom(2)
                self.assertEqual((app.zoom_factor, app.tile_px), (2, 32))
                app.leave_map()
                self.assertEqual(app.cell_info.get(), "")
            finally:
                app.update_idletasks()
                app.destroy()
