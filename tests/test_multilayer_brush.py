"""Multilayer structure clipboard and atomic placement regressions."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_project import fixture
from PIL import Image
from ffarchitect.tile_brush import LayerBrush


class MultilayerBrushTests(unittest.TestCase):
    def test_exact_layer_indices_mirror_and_skip_empty(self):
        info = {"w": 4, "h": 4, "mc_id_slot0": 1, "variant_slot0": 0}
        sheets = {0: (Image.new("RGBA", (256, 256)), 16)}
        brush = LayerBrush.capture(2, 1, [(0, (1, 2)), (2, (0, 3))], info, sheets)
        self.assertEqual(brush.changes(1, 2, info, sheets, [1, None, 2],
                                       lambda _: True, mirror_x=True, skip_empty=True),
                         [(0, 1, 2, 2), (0, 2, 2, 1), (2, 1, 2, 3)])
        for offsets, visible in (([1, None, None], lambda _: True),
                                 ([1, None, 2], lambda layer: layer == 0)):
            with self.assertRaises(ValueError):
                brush.changes(1, 2, info, sheets, offsets, visible)
        with self.assertRaises(ValueError):
            brush.changes(3, 0, info, sheets, [1, None, 2], lambda _: True)
        with self.assertRaises(ValueError):
            LayerBrush.capture(64, 64, [(0, (1,)*4096), (1, (2,)*4096)], info, sheets)

    def test_gui_structure_stamp_hidden_layer_and_undo_redo(self):
        import tkinter as tk
        from ffarchitect.gui import App
        from ffarchitect.project import Project
        from ffarchitect.android_versions import AndroidAssessment, CORE_OPERATIONS
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "assets"
            original = fixture(source, extra_layers=((5, 6, 7, 8),))
            atlas = source / "mc1_0.png"
            Image.new("RGBA", (256, 256), "red").save(atlas)
            assessment = AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS)
            with patch("ffarchitect.project.assess_android", return_value=assessment):
                try:
                    app = App(workspace_path=root/"config"/"workspace.json")
                except tk.TclError as exc:
                    self.skipTest(str(exc))
                try:
                    app.withdraw()
                    app.set_project(Project(source))
                    app.maps.selection_set(0)
                    app.select_map()
                    app.tile_tool.set("Select")
                    app.canvas_click(SimpleNamespace(x=8, y=8))
                    app.canvas_drag(SimpleNamespace(x=24, y=8))
                    app.canvas_release(SimpleNamespace(x=24, y=8))
                    app.copy_visible_layers()
                    self.assertIsInstance(app.tile_brush, LayerBrush)
                    self.assertEqual([p.words for _, p in app.tile_brush.planes], [(1,2),(5,6)])
                    self.assertFalse(app.dirty)
                    app.hidden_layers.add(1)
                    with patch.object(app, "error") as error:
                        app.stamp_tiles(SimpleNamespace(x=8, y=24))
                        error.assert_called_once()
                    self.assertFalse(app.undo_stack)
                    app.hidden_layers.clear()
                    Image.new("RGBA", (256,256), "green").save(atlas)
                    with patch.object(app,"error") as error:
                        app.stamp_tiles(SimpleNamespace(x=8,y=24))
                        error.assert_called_once()
                    self.assertFalse(app.project.edits)
                    Image.new("RGBA", (256,256), "red").save(atlas)
                    app.stamp_tiles(SimpleNamespace(x=8,y=24))
                    self.assertEqual(len(app.undo_stack),1)
                    def row(layer):
                        return [app.project.effective_tile(app.current,layer,x,1) for x in (0,1)]
                    self.assertEqual((row(0),row(1)),([1,2],[5,6]))
                    app.undo()
                    self.assertEqual((row(0),row(1)),([3,4],[7,8]))
                    self.assertFalse(app.dirty)
                    app.redo()
                    self.assertEqual((row(0),row(1)),([1,2],[5,6]))
                    self.assertEqual((source/"mpk0_0.dat").read_bytes(),original)
                finally:
                    app.destroy()
