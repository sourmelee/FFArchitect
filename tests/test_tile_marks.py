"""Marks on tiles: the bytes, the project, its file and builds, and the Walking tab."""
import json
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_event_records import Base, EVENTS, KEY, contents
from ffarchitect.games.ffd import comparison as C, mark_advice
from ffarchitect.games.ffd.chip_properties import cell_attribute
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.terrain_overlay import Cell
from ffarchitect.games.ffd.walk_panel import cell_picture


class ProjectTests(Base):
    def test_a_first_mark_gives_the_layer_room_and_the_last_takes_it_back(self):
        project = self.project
        before, events = project.map(KEY), contents(project)
        self.assertTrue(project.marks_make_longer(before, 0))
        self.assertEqual(project.set_marks(KEY, 0, [(1, 2, 1), (3, 3, 6), (0, 0, 0)]), [(1, 2, 0, 1), (3, 3, 0, 6)])
        m = project.map(KEY)
        self.assertEqual(len(m.raw), len(before.raw) + 16)
        self.assertEqual([cell_attribute(m, 0, *cell) for cell in ((1, 2), (3, 3), (0, 0))], [1, 6, 0])
        self.assertEqual([m.tile(0, x, y) for y in range(4) for x in range(4)], [before.tile(0, x, y) for y in range(4) for x in range(4)])
        self.assertEqual(contents(project), events)
        self.assertEqual(project.structural_changes(), [f"Map {KEY} has marks on a layer that had none"])
        path = self.root / "marks.ffarchitect"
        project.save(path)
        self.assertEqual(json.loads(path.read_text())["version"], 18)
        self.assertEqual((Project.load(path).edits, Project.load(path).map(KEY).raw), (project.edits, m.raw))
        project.set_marks(KEY, 0, [(1, 2, 0), (3, 3, 0)])
        self.assertEqual(project.edits, {})

    def test_builds_sizes_copies_and_other_edits(self):
        project = self.project
        project.set_marks(KEY, 0, [(1, 2, 1), (3, 3, 6)])
        project.paint(KEY, 0, 1, 2, 9)
        project.build_for_test(self.root / "test")
        built = Project(self.root / "test")
        self.assertEqual((built.map(KEY).raw, built.map(KEY).tile(0, 1, 2)), (project.effective_chunk(project.map(KEY)), 9))
        copy = project.add_map(KEY, 20)
        self.assertEqual(project.mark(project.map(copy), 0, 3, 3), 6)
        blank = project.add_map(KEY, 21, (5, 5), 1)
        self.assertEqual(project.mark(project.map(blank), 0, 3, 3), 0)
        project.delete_event(KEY, 2)                               # it stands at 3, 3
        project.resize_map(KEY, 4, 3)
        self.assertEqual(project.edits[KEY]["marks"], {"0:1:2": 1})
        project.resize_map(KEY, 6, 6)
        m = project.map(KEY)
        self.assertEqual([project.mark(m, 0, *cell) for cell in ((1, 2), (3, 3), (5, 5))], [1, 0, 0])

    def test_what_is_refused(self):
        for changes, words in (([(0, 0, 99)], "Unknown"), ([(9, 0, 1)], "outside"), ([(0, 0, 1), (0, 0, 2)], "Duplicate")):
            with self.subTest(words), self.assertRaisesRegex(ValueError, words):
                self.project.set_marks(KEY, 0, changes)
        self.project.set_marks(KEY, 0, [(0, 0, 1)])
        with self.assertRaisesRegex(ValueError, "changed since"):
            self.project.set_marks(KEY, 0, [(0, 0, 2)], expected={(0, 0): 0})
        path = self.root / "marks.ffarchitect"
        self.project.save(path)
        data = json.loads(path.read_text())
        path.write_text(json.dumps({**data, "version": 17}))
        with self.assertRaisesRegex(ValueError, "Invalid tile marks"):
            Project.load(path)

    def test_compare_takes_them_over(self):
        other = Project(self.source)
        self.project.set_marks(KEY, 0, [(1, 1, 8)])
        changes = C.Comparison(other, self.project).run()
        settings = [change for change in changes if change.kind == "settings"]
        self.assertEqual(len(settings), 1)
        C.take_over(self.project, settings)
        self.assertEqual(self.project.edits, {})

    def test_pictures(self):
        self.assertIsNone(cell_picture(Cell(15, 0, (0, 0)), 0, 32))
        self.assertIsNotNone(cell_picture(None, 0, 32))
        closed = cell_picture(Cell(14, 0, (0, 0)), 0, 32)                    # closed upwards only
        self.assertTrue(closed.getpixel((16, 0))[3] and not closed.getpixel((16, 31))[3])
        blocked = cell_picture(Cell(15, 1, (0, 0)), 1, 32)
        self.assertTrue(blocked.getpixel((1, 16))[3])
        self.assertFalse(cell_picture(Cell(0, 2, (0, 0)), 2, 32).getpixel((0, 0))[3])


class AdviceTests(Base):
    """A sign (tile 7) on the upper layer; the game's maps let the party stand in front of it."""

    def test_most_maps_decide(self):
        sign, floor = (5, 7), (5, 1)
        info = {"w": 3, "h": 3, "n_layers": 2, "layer_flags": [(1, 0, 1), (1, 0, 0)], "mc_id_slot0": 5, "mc_id_slot1": -1,
                "overhead_threshold": 0}

        def one_map(at, marks):
            words = [1] * 9, [7 if cell == at else 0 for cell in range(9)]
            planes = [b"".join(word.to_bytes(2, "little") for word in layer) for layer in words]
            raw = bytes(40) + planes[0] + bytes(marks) + planes[1]
            return SimpleNamespace(info=info, offsets=[40, 40 + 18 + 9], raw=raw, source=raw)
        front = [0] * 9
        maps = [one_map(1, [0, 0, 0, 0, 6, 0, 0, 0, 0]), one_map(4, [0, 0, 0, 0, 0, 0, 0, 6, 0]), one_map(3, [0] * 9)]
        mine = one_map(2, front)
        project = SimpleNamespace(mark=lambda m, _layer, x, y: 0, tile_snapshot=lambda m: SimpleNamespace(
            tile=lambda layer, x, y: int.from_bytes(m.raw[m.offsets[layer] + 2 * (3 * y + x):][:2], "little")))
        with patch("ffarchitect.games.ffd.mark_advice.plane_offsets", return_value=[58, None]), patch(
                "ffarchitect.games.ffd.mark_advice.maps_with_tiles_of", return_value=maps):
            exact, _loose = mark_advice.learn(project, mine)
            self.assertEqual(exact[floor, None, sign], {6: 2, 0: 1})
            self.assertEqual(mark_advice.advice(project, mine), [(2, 1, 6)])


class WindowTests(Base):
    def test_strokes_undo_and_picking(self):
        from ffarchitect.gui import App
        try:
            app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.set_project(self.project)
        app.open_map(KEY)
        app.set_layer_mode("walk")
        self.assertEqual((app.layer_mode.get(), app.walk_level.get()), ("walk", "0"))
        at = lambda x, y: SimpleNamespace(x=x * app.tile_px + 2 - int(app.canvas.canvasx(0)), y=y * app.tile_px + 2 - int(app.canvas.canvasy(0)))
        with patch("tkinter.messagebox.askokcancel", return_value=False) as asked:
            app.canvas_click(at(0, 0))
            app.canvas_release(at(0, 0))
            self.assertIn("for FFSeraph", asked.call_args.args[1])
            self.assertEqual(self.project.edits, {})
            asked.return_value = True
            app.canvas_click(at(0, 0))
            app.canvas_drag(at(1, 0))
            app.canvas_drag(at(1, 0))
            app.canvas_release(at(1, 0))
        self.assertEqual(self.project.edits[KEY]["marks"], {"0:0:0": 1, "0:1:0": 1})
        self.assertEqual([undo[0] for undo in app.undo_stack], ["marks"])
        with patch("ffarchitect.games.ffd.mark_advice.advice", return_value=[(3, 3, 6)]), patch(
                "tkinter.messagebox.askokcancel", return_value=True) as asked:
            self.assertEqual(app.advise_marks(), 1)
            self.assertIn("1 in front of the upper layer", asked.call_args.args[1])
        app.undo()
        app.walk_mark.set(2)
        app.walk_shape.set("Rectangle")
        app.canvas_click(at(1, 0))
        app.canvas_drag(at(2, 1))
        app.canvas_release(at(2, 1))
        self.assertEqual(sorted(self.project.edits[KEY]["marks"].items()), [("0:0:0", 1), ("0:1:0", 2), ("0:1:1", 2), ("0:2:0", 2), ("0:2:1", 2)])
        app.canvas_pick(at(0, 0))
        self.assertEqual(app.walk_mark.get(), 1)
        app.undo()
        app.undo()
        self.assertEqual((self.project.edits, len(app.events)), ({}, len(EVENTS)))
        app.redo()
        self.assertEqual(self.project.edits[KEY]["marks"], {"0:0:0": 1, "0:1:0": 1})
        app.set_layer_mode("lower")
        self.assertEqual((app.layer_mode.get(), app.walk_shown), ("lower", False))


if __name__ == "__main__":
    unittest.main()
