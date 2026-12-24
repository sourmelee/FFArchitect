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
                self.assertFalse(tree.exists("pack:0:0"))           # storage detail: Advanced only
                self.assertEqual(tree.parent("map:0:0:7"), "bank:0")
                app.advanced.set(True)
                app.toggle_advanced()
                self.assertTrue(tree.exists("pack:0:0"))
                self.assertEqual(tree.parent("map:0:0:7"), "pack:0:0")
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


class ChapterLabelTests(unittest.TestCase):
    def test_chapter_title_or_bank_number(self):
        from ffarchitect.games.ffd.map_tree import chapter_label

        class Known:
            def chapter(self, bank):
                return {1: "Chapter 1: Dawn"}.get(bank, "")
        self.assertEqual(chapter_label(Known(), 1, 12), "Chapter 1: Dawn (12)")
        self.assertEqual(chapter_label(Known(), 2, 3), "Bank 2 (3)")
        self.assertEqual(chapter_label(None, 0, 1), "Bank 0 (1)")

    def test_knowledge_degrades_without_game_files(self):
        import tempfile
        from pathlib import Path
        from ffarchitect.games.ffd.knowledge import Knowledge, fallback_map_name
        with tempfile.TemporaryDirectory() as temp:
            knowledge = Knowledge(Path(temp))
            self.assertEqual(knowledge.chapter(0), "")
            self.assertEqual(knowledge.system_text("Character", 1), "")
        self.assertEqual(fallback_map_name(301), "Map 301")

    def test_start_conditions_use_plain_words(self):
        from ffarchitect.games.ffd.wording import DIRECTIONS, START_HELP, TRIGGER_LABELS
        self.assertEqual(TRIGGER_LABELS[1], "Talk to or examine")
        self.assertEqual(TRIGGER_LABELS[6], "Step on")
        self.assertEqual(set(TRIGGER_LABELS), set(START_HELP), "every start condition has a help line")
        self.assertEqual((DIRECTIONS[0], DIRECTIONS[1]), ("Up", "Down"))    # FFSeraph step table; see U14

    def test_walk_and_face_labels_agree_with_fforacle_directions(self):
        try:
            from ffd.field import directions
        except ImportError:
            self.skipTest("FFOracle before ffd.field.directions (b6fc622)")
        from ffarchitect.games.ffd.event_commands import WALK
        from ffarchitect.games.ffd.wording import DIRECTIONS
        labels = dict(WALK)
        for command in range(8):
            self.assertEqual(labels[command], "Walk " + directions.name(directions.walk_direction(command)))
        for command in range(0x10, 0x14):
            self.assertEqual(labels[command], "Face " + directions.name(directions.face_direction(command)))
        self.assertEqual({number: name.lower() for number, name in DIRECTIONS.items()}, directions.FACING)

    def test_frequency_speed_opacity_and_altitude_labels_agree_with_fforacle(self):
        try:
            from ffd.field import chara_commands as oracle
        except ImportError:
            self.skipTest("FFOracle before ffd.field.chara_commands (495097a)")
        from ffarchitect.games.ffd.event_commands import WALK
        labels = dict(WALK)
        verbs = {oracle.UP: "Increase", oracle.DOWN: "Decrease", oracle.HIGHEST: "Maximum", oracle.LOWEST: "Minimum",
                 oracle.DEFAULT: "Reset"}
        for first, last, shift, what in ((0x20, 0x24, 16, "movement frequency"), (0x25, 0x29, 20, "speed"),
                                         (0x2a, 0x2d, 24, "opacity")):
            for command in range(first, last + 1):
                verb = verbs[oracle.TABLE[command] >> shift & 15]
                self.assertTrue(labels[command].startswith(f"{verb} {what}"), (hex(command), labels[command]))
        self.assertEqual([oracle.TABLE[c] & 15 for c in (0x0c, 0x0d)], [oracle.RISE, oracle.SINK])
        self.assertEqual((labels[0x0c], labels[0x0d]), ("Move upward in altitude", "Move downward in altitude"))

