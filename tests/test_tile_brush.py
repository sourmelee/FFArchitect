import unittest

from PIL import Image
from ffarchitect.core.tile_brush import TileBrush, palette_rectangle, palette_brush


class TileBrushTests(unittest.TestCase):
    def setUp(self):
        self.info = {"w": 4, "h": 4, "mc_id_slot0": 1, "variant_slot0": 0,
                     "mc_id_slot1": 2, "variant_slot1": 0}
        self.sheets = {0: (Image.new("RGBA", (256, 256), "red"), 16),
                       1: (Image.new("RGBA", (256, 256), "blue"), 16)}
        self.brush = TileBrush.capture(2, 2, [1, 257, 0, 3], self.info, self.sheets)

    def test_preserves_native_words_and_mirror_order(self):
        self.assertEqual(self.brush.changes(1, 1, self.info, self.sheets),
                         [(1, 1, 1), (2, 1, 257), (1, 2, 0), (2, 2, 3)])
        self.assertEqual(self.brush.changes(1, 1, self.info, self.sheets, mirror_x=True,
                                            mirror_y=True, skip_empty=True),
                         [(1, 1, 3), (1, 2, 257), (2, 2, 1)])

    def test_rejects_mismatched_atlas_and_destination_bounds(self):
        for info, sheets in ((dict(self.info, variant_slot1=1), self.sheets),
                             (self.info, dict(self.sheets, **{}) | {1: (Image.new("RGBA", (256, 256), "green"), 16)})):
            with self.assertRaises(ValueError):
                self.brush.changes(0, 0, info, sheets)
        with self.assertRaises(ValueError):
            self.brush.changes(3, 3, self.info, self.sheets)
        with self.assertRaises(ValueError):
            self.brush.changes(-1, 0, self.info, self.sheets)

    def test_palette_rectangle_reverse_drag_and_slot_identity(self):
        self.assertEqual(palette_rectangle((2, 1), (-3, 0)), (0, 0, 2, 1))
        brush = palette_brush(1, (1, 1, 2, 2), self.info, self.sheets)
        self.assertEqual(brush.words, (273, 274, 289, 290))
        self.assertEqual(brush.width, 2)
        self.assertEqual(brush.height, 2)
        self.assertEqual([slot for slot, identity in brush.identities], [1])
        with self.assertRaises(ValueError):
            palette_brush(1, (0, 0, 1, 1), self.info, {0: self.sheets[0]})

    def test_invalid_source_words_and_size(self):
        for words in ((512,), (True,), (256,), (1, 2)):
            sheets = {0: self.sheets[0]}
            with self.assertRaises(ValueError):
                TileBrush.capture(1, 1, words, self.info, sheets)
        with self.assertRaises(ValueError):
            TileBrush.capture(65, 65, (), self.info, self.sheets)
