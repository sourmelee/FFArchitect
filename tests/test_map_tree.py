import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd.map_tree import group_maps
from ffarchitect.gui import App
from ffarchitect.games.ffd.project import Project


class MapTreeTests(unittest.TestCase):
    def test_grouping_keeps_full_identity_and_filter(self):
        maps = {key: SimpleNamespace(group=bank, pack=pack) for key, bank, pack in
                [("2:0:7", 2, 0), ("0:1:7", 0, 1), ("0:0:7", 0, 0)]}
        self.assertEqual(group_maps(maps, ["2:0:7", "0:1:7"]),
                         {0: {1: ["0:1:7"]}, 2: {0: ["2:0:7"]}})

    def test_tree_filter_and_activation_reuses_map_selection(self):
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
                app.grouped_maps.set(True)
                app.toggle_map_view()
                tree = app.map_tree.tree
                self.assertTrue(tree.exists("bank:0"))
                self.assertTrue(tree.exists("pack:0:0"))
                self.assertTrue(tree.exists("map:0:0:7"))
                tree.selection_set("map:0:0:7")
                app.map_tree.activate()
                self.assertEqual(app.current.ref.key, "0:0:7")
                app.filter.set("not-a-map")
                self.assertEqual(tree.get_children(), ())
                app.filter.set("")
                self.assertTrue(tree.exists("map:0:0:7"))
                self.assertEqual(tree.selection(), ("map:0:0:7",))
                self.assertFalse(app.dirty)
                app.grouped_maps.set(False)
                app.toggle_map_view()
                self.assertEqual(app.maps.curselection(), (0,))
            finally:
                app.update_idletasks()
                app.destroy()
