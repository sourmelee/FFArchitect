"""Pixel-art previews use integer nearest-neighbour scaling only."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, os.environ.get("FFORACLE_DIR", str(ROOT.parent / "Python")))

from PIL import Image
from ffarchitect.graphics import fit_image, integer_scale


def checker(width, height):
    image = Image.new("RGBA", (width, height))
    image.putdata([(255, 0, 0, 255) if (x + y) % 2 else (0, 0, 255, 255)
                   for y in range(height) for x in range(width)])
    return image


class PixelScalingTests(unittest.TestCase):
    def test_upscale_uses_largest_whole_factor(self):
        source = checker(30, 20)
        result = fit_image(source, 128, 128)
        # 128/30 = 4.27 and 128/20 = 6.4: only 4x is allowed, never 4.27x.
        self.assertEqual(result.size, (120, 80))
        self.assertEqual(result.info["ffarchitect_scale"], 4)
        self.assertFalse(result.info["ffarchitect_clipped"])
        for x in range(30):
            for y in range(20):
                block = {result.getpixel((x * 4 + i, y * 4 + j)) for i in range(4) for j in range(4)}
                self.assertEqual(block, {source.getpixel((x, y))})

    def test_no_upscale_keeps_native_pixels(self):
        source = checker(40, 30)
        result = fit_image(source, 128, 96, upscale=False)
        self.assertEqual(result.size, (40, 30))
        self.assertEqual(list(result.getdata()), list(source.getdata()))
        self.assertIsNot(result, source)

    def test_oversized_image_is_clipped_at_one_x_not_shrunk(self):
        source = checker(300, 200)
        result = fit_image(source, 120, 100, upscale=False)
        self.assertEqual(result.size, (120, 100))
        self.assertTrue(result.info["ffarchitect_clipped"])
        self.assertEqual(result.info["ffarchitect_scale"], 1)
        self.assertEqual(list(result.getdata()), list(source.crop((0, 0, 120, 100)).getdata()))
        centred = fit_image(source, 120, 100, anchor="center")
        self.assertEqual(list(centred.getdata()), list(source.crop((90, 50, 210, 150)).getdata()))

    def test_partial_overflow_clips_only_the_overflowing_axis(self):
        result = fit_image(checker(500, 40), 420, 230, anchor="center")
        self.assertEqual(result.size, (420, 40))
        self.assertTrue(result.info["ffarchitect_clipped"])

    def test_invalid_arguments(self):
        with self.assertRaises(ValueError):
            fit_image(checker(4, 4), 0, 10)
        with self.assertRaises(ValueError):
            fit_image(checker(4, 4), 10, 10, anchor="se")
        self.assertEqual(integer_scale(checker(7, 3), 20, 20), 2)


if __name__ == "__main__":
    unittest.main()
