import tempfile
import unittest
from pathlib import Path

from PIL import Image
from ffarchitect.tile_scenario import compare_tile_checkpoint


class TileCheckpointTests(unittest.TestCase):
    def test_bounded_comparison_checks_baseline_sample_and_outside_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a, b, c = (root / f"{name}.png" for name in ("a", "b", "c"))
            original = Image.new("RGB", (4, 4), (10, 10, 10))
            original.save(a)
            original.save(b)
            modified = original.copy()
            modified.putpixel((1, 1), (0, 0, 0))
            modified.save(c)
            scenario = {"format": "ffarchitect.tile-checkpoint/1", "image_size": [4, 4],
                        "allowed_rectangles": [[1, 1, 2, 2]], "minimum_changed_pixels": 1,
                        "sample": {"position": [1, 1], "edited_rgb": [0, 0, 0]}}
            result = compare_tile_checkpoint(scenario, a, b, c)
            self.assertEqual(result["status"], "pass")
            self.assertEqual(result["evidence"], [])
            modified.putpixel((3, 3), (10, 10, 11))
            modified.save(c)
            result = compare_tile_checkpoint(scenario, a, b, c)
            self.assertEqual(result["status"], "fail")
            self.assertTrue(result["changes_outside_allowed_rectangles"])
            modified.save(b)
            self.assertFalse(compare_tile_checkpoint(scenario, a, b, c)["baseline_equals_unchanged"])
            scenario["sample"]["edited_rgb"] = [1, 0, 0]
            self.assertFalse(compare_tile_checkpoint(scenario, a, a, c)["sample_matches"])
            scenario["allowed_rectangles"] = [[-1, 0, 2, 2]]
            with self.assertRaisesRegex(ValueError, "rectangle"):
                compare_tile_checkpoint(scenario, a, a, c)


if __name__ == "__main__":
    unittest.main()
