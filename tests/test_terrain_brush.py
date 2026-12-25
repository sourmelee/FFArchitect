"""The terrain brush: terrains and edges learnt from maps, what a stroke changes and leaves, and the tool in the window."""
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from test_event_records import Base, KEY
from ffarchitect.games.ffd import terrain_brush as T

GRASS, WATER = 1, 2                         # full tiles; the edges: 10 + 1 above, 2 below, 4 left, 8 right of the water
LEAF, HOUSE = 40, 50
INFO = {"mc_id_slot0": 5, "mc_id_slot1": -1}


def world(width, height, water, house=()):
    """(words, words above): water in grass with the edge that belongs to it, a leaf over the cell above it."""
    words, above = [], []
    for y in range(height):
        for x in range(width):
            near = sum(bit for bit, (dx, dy) in ((1, (0, 1)), (2, (0, -1)), (4, (1, 0)), (8, (-1, 0))) if (x + dx, y + dy) in water)
            words.append(WATER if (x, y) in water else HOUSE if (x, y) in house else 10 + near if near else GRASS)
            above.append(LEAF if near & 1 and (x, y) not in water else 0)
    return words, above


def block(x, y, w, h):
    return {(cx, cy) for cy in range(y, y + h) for cx in range(x, x + w)}


def samples():
    found = []
    for shape in (block(5, 5, 6, 5), block(3, 4, 9, 7), block(4, 3, 5, 9), block(6, 6, 4, 4) | block(6, 9, 7, 5)):
        words, above = world(18, 18, shape)
        found.append(T.Sample(18, 18, T.words_to_tiles(words, INFO), T.upper_tiles(above, INFO)))
    return found


class BrushTests(unittest.TestCase):
    def setUp(self):
        self.maker = T.TerrainMaker(samples(), INFO)

    def test_terrains_are_what_fills_areas(self):
        self.assertEqual([terrain.pattern[0] for terrain in self.maker.terrains], [(5, GRASS), (5, WATER)])
        checker = tuple((5, 30 + (x + y) % 2) for y in range(14) for x in range(14))
        found = T.find_terrains([T.Sample(14, 14, checker, (None,) * 196)])
        self.assertEqual(found[0].pattern, ((5, 30), (5, 31), (5, 31), (5, 30)))

    def test_a_stroke_makes_the_edges_of_the_games_maps(self):
        grass, water = self.maker.terrains
        for shape in (block(4, 4, 5, 4), block(3, 5, 4, 4) | block(5, 5, 6, 4)):
            words, above = [GRASS] * 196, [0] * 196
            changes = self.maker.stroke(14, 14, words, above, water, shape)
            for (layer, x, y), word in changes.items():
                (above if layer else words)[y * 14 + x] = word
            wanted = world(14, 14, shape)
            self.assertEqual((words, above), wanted)
            back = self.maker.stroke(14, 14, words, above, grass, shape)      # and grass over it takes them away
            for (layer, x, y), word in back.items():
                (above if layer else words)[y * 14 + x] = word
            self.assertEqual((set(words), set(above)), ({GRASS}, {0}))

    def test_other_things_stay(self):
        water = self.maker.terrains[1]
        words, above = [GRASS] * 196, [0] * 196
        words[3 * 14 + 5], above[3 * 14 + 6] = HOUSE, HOUSE
        changes = self.maker.stroke(14, 14, words, above, water, block(4, 4, 5, 4))
        self.assertFalse({(0, 5, 3), (0, 6, 3), (1, 6, 3), (1, 5, 3)} & set(changes))
        self.assertEqual(self.maker.stroke(14, 14, words, above, water, set()), {})
        self.assertEqual(self.maker.stroke(14, 14, words, above, water, {(99, 0)}), {})
        self.assertTrue(all(layer == 0 for layer, _x, _y in self.maker.stroke(14, 14, words, None, water, block(4, 4, 5, 4))))


class WindowTests(Base):
    def test_the_tool_is_one_step_of_undo(self):
        from ffarchitect.gui import App
        try:
            app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.set_project(self.project)
        app.open_map(KEY)
        app.tile_tool.set("Terrain")
        self.assertEqual(app.terrain_maker.terrains, [])                       # this small map has none
        self.assertIn("no terrain", app.terrain_note.get())
        info = app.current.info
        learnt = [T.Sample(sample.width, sample.height, tuple((info["mc_id_slot0"], tile) for _sheet, tile in sample.tiles), (None,) * 324)
                  for sample in samples()]
        app.terrain_maker = T.TerrainMaker(learnt, info)
        self.project.__dict__["_terrain_makers"][info["mc_id_slot0"], info["mc_id_slot1"]] = app.terrain_maker
        for y in range(4):
            for x in range(4):
                self.project.paint(KEY, 0, x, y, GRASS)
        before = dict(self.project.edits[KEY]["cells"])
        at = lambda x, y: SimpleNamespace(x=x * app.tile_px + 2 - int(app.canvas.canvasx(0)), y=y * app.tile_px + 2 - int(app.canvas.canvasy(0)))
        app.terrain_choice.set(1)
        app.terrain_size.set("1")
        with patch.object(app, "redraw_cell"):
            app.canvas_click(at(1, 1))
            app.canvas_drag(at(2, 1))
            app.canvas_drag(at(2, 1))
            app.canvas_release(at(2, 1))
        m = self.project.map(KEY)
        self.assertEqual([self.project.effective_tile(m, 0, x, 1) for x in (1, 2)], [WATER, WATER])
        self.assertEqual([undo[0] for undo in app.undo_stack], ["multilayer stamp"])
        app.undo()
        self.assertEqual(self.project.edits[KEY]["cells"], before)


if __name__ == "__main__":
    unittest.main()
