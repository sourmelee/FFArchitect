import tkinter as tk
import unittest

from PIL import Image

from ffarchitect.core.map_surface import ChunkedSurface


class ChunkedSurfaceTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.root.withdraw()
        self.canvas = tk.Canvas(self.root, width=400, height=300)
        self.canvas.pack()
        self.composed = []

    def tearDown(self):
        self.root.update_idletasks()
        self.root.destroy()

    def compose(self, x0, y0, x1, y1, px=96):
        self.composed.append((x0, y0, x1, y1))
        return Image.new("RGBA", ((x1 - x0) * px, (y1 - y0) * px), (x0 % 256, y0 % 256, 0, 255))

    def test_world_map_at_3x_realizes_only_visible_chunks(self):
        surface = ChunkedSurface(self.canvas, budget=0, margin=0)
        surface.reset(255, 250, 96, self.compose)           # 24,480 x 24,000 px
        self.root.update_idletasks()
        surface.refresh()
        self.assertEqual(self.canvas.cget("scrollregion"), "0 0 24480 24000")
        self.assertEqual(set(surface.chunks), surface.visible_keys())
        self.assertLessEqual(len(surface.chunks), 4)
        self.canvas.xview_moveto(0.999)
        self.canvas.yview_moveto(0.999)
        surface.refresh()
        self.assertIn((15, 15), surface.chunks)              # last chunk: tiles 240..254 x 240..249
        self.assertEqual(surface.base((15, 15)).size, (15 * 96, 10 * 96))
        self.assertNotIn((0, 0), surface.chunks)             # budget 0: off-screen chunks dropped
        self.assertEqual(len(self.canvas.find_withtag("map-chunk")), len(surface.chunks))

    def test_budget_keeps_recent_chunks_and_cells_update_in_place(self):
        surface = ChunkedSurface(self.canvas, budget=10**9)
        surface.reset(40, 40, 16, lambda *b: self.compose(*b, px=16))
        surface.refresh()
        self.canvas.xview_moveto(1)
        surface.refresh()
        self.assertIn((0, 0), surface.chunks)                # within budget: kept
        tile = Image.new("RGBA", (16, 16), (1, 2, 3, 255))
        self.assertTrue(surface.update_cell(1, 1, tile))
        self.assertEqual(surface.pixel(16, 16), (1, 2, 3, 255))
        self.assertEqual(surface.shown_pixel(17, 17), (1, 2, 3))
        surface.upload((0, 0), Image.new("RGBA", (16, 16), (9, 9, 9, 255)))
        self.assertEqual(surface.shown_pixel(0, 0), (9, 9, 9))
        surface.restore()
        self.assertEqual(surface.shown_pixel(0, 0), (0, 0, 0))
        surface.clear()
        self.assertFalse(surface.active)
        self.assertFalse(self.canvas.find_withtag("map-chunk"))

    def test_compose_size_is_checked(self):
        surface = ChunkedSurface(self.canvas)
        surface.reset(20, 20, 16, lambda *b: Image.new("RGBA", (5, 5)))
        with self.assertRaises(ValueError):
            surface.realize((0, 0))


if __name__ == "__main__":
    unittest.main()
