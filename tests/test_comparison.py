"""Compare: nothing that differs is missed, taking over gives the same project, and one undo step takes it back."""
import copy
import shutil
import tempfile
import time
import tkinter
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_database_fields import char_fixture
from test_project import message_fixture
from authoring_data import battle, shop, source_folder, start_battle, verified
from ffarchitect.games.ffd import comparison as C
from ffarchitect.games.ffd.android_versions import CHARACTER_OPERATION, CORE_OPERATIONS, FORMATION_OPERATION
from ffarchitect.games.ffd.comparison_window import FOLDER, ORIGINAL, PROJECT, SAVED, cell_groups
from ffarchitect.games.ffd.encounters import Area, Encounters
from ffarchitect.games.ffd.formations import Formation
from ffarchitect.games.ffd.project import Project

EVERYTHING = CORE_OPERATIONS | {CHARACTER_OPERATION, FORMATION_OPERATION}
PACKETS = [start_battle(1), shop((1, 2)), b"\x57"]
KEY = "0:0:7"


def folder(root) -> Path:
    source = source_folder(root, PACKETS, second=[b"\x57"])
    (source / "msg0.msd").write_bytes(message_fixture())
    (source / "chara_set.dat").write_bytes(char_fixture())
    return source


def edit(project):
    """One edit of every kind."""
    project.paint_many(KEY, 0, [(0, 0, 9), (2, 1, 9)])
    project.set_encounters(KEY, Encounters(30, (Area(3, 5, 0, 0, 1, 1),)))
    project.move_event(KEY, 0, 1, 1)
    project.set_trigger(KEY, 0, 4)
    header = project.map(KEY).raw[C.decode_event_map(project.map(KEY).raw).events[0].source_offset:]
    conditions = bytearray(header[9:40])
    conditions[:5] = b"\x01\x00\x00\x07\x01"
    project.set_appearance(KEY, 0, bytes(conditions))
    project.set_event_sprite(KEY, 0, 12, 1)
    project.set_movement(KEY, 0, (2, 1, 3, 1))
    project.set_command(KEY, 0, 1, shop((1, 2, 3)), replace=True)
    for table, ident in (("items", 1), ("characters", 0)):
        values = project.database_values(table, ident)
        project.set_database_values(table, ident, {**values, 0: values[0] + 1})
    project.set_message(0, 0, ("Good morning\nall", "Somebody"))
    project.set_formation(0, 3, battle((1, 5, 5)))
    old = project.formation(0, 2)
    project.set_formation(0, 2, Formation(old.members[:1], 8, 1))
    project.set_annotation("switch:0:7", {"name": "Bridge", "description": "", "favorite": False})


KINDS = Counter(["tiles", "rate", "areas", "place", "start", "conditions", "sprite", "movement", "command", "field", "field",
                 "text", "speaker", "battle", "monsters", "script", "auto", "note"])


class ModelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = verified(EVERYTHING)
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = folder(self.root)
        self.project = Project(self.source)

    def changes(self, left, right):
        comparison = C.Comparison(left, right)
        found = comparison.run()
        self.assertEqual(comparison.failures, {})
        return found

    def test_every_kind_of_edit_is_found_and_put_back(self):
        original = C.without_edits(self.project)
        self.assertEqual(self.changes(original, self.project), [])
        edit(self.project)
        self.assertEqual(original.edits, {})
        found = self.changes(original, self.project)
        self.assertEqual(Counter(change.kind for change in found), KINDS)
        self.assertTrue(all(change.can_take_over for change in found))
        by_kind = {change.kind: change for change in found}
        self.assertEqual((by_kind["tiles"].where, by_kind["tiles"].before, by_kind["tiles"].after),
                         ((KEY, 0), {(0, 0): 1, (2, 1): 6}, {(0, 0): 9, (2, 1): 9}))
        self.assertEqual((by_kind["battle"].where, by_kind["battle"].before), ((0, 3), None))
        C.take_over(self.project, found)
        self.assertEqual(C.edit_tables(self.project), dict.fromkeys(C.TABLES_OF_EDITS, {}))

    def test_taking_over_from_a_project_and_from_a_built_folder(self):
        edit(self.project)
        other = Project(self.source)
        C.take_over(other, self.changes(self.project, other))
        self.assertEqual(C.edit_tables(other), C.edit_tables(self.project))
        self.project.build(self.root / "build")
        built, fresh = Project(self.root / "build"), Project(self.source)
        found = self.changes(built, fresh)
        self.assertEqual(Counter(change.kind for change in found), KINDS - Counter(["note"]))
        C.take_over(fresh, found)
        self.project.annotations.clear()
        self.assertEqual(C.edit_tables(fresh), C.edit_tables(self.project))

    def test_only_what_changed_is_read_again(self):
        comparison = C.Comparison(C.without_edits(self.project), self.project)
        comparison.run()
        self.project.move_event(KEY, 0, 1, 1)
        with patch.object(C, "database_changes", side_effect=AssertionError), \
             patch.object(C, "message_changes", side_effect=AssertionError):
            self.assertEqual([change.kind for change in comparison.run()], ["place"])
            self.project.edits.clear()
            self.assertEqual(comparison.run(), [])

    def test_a_refusal_changes_nothing(self):
        edit(self.project)
        before = C.edit_tables(self.project)
        good = self.changes(C.without_edits(self.project), self.project)
        bad = C.Change("place", (KEY, 0), (200, 200), (1, 1))
        with self.assertRaisesRegex(ValueError, "Nothing was changed"):
            C.take_over(self.project, [*good, bad])
        self.assertEqual(C.edit_tables(self.project), before)
        self.assertFalse(self.project._loading)
        with verified(EVERYTHING - {FORMATION_OPERATION}):
            other = Project(self.source)
            with self.assertRaises(ValueError):
                C.take_over(other, [C.Change("script", (0, 1), 5, 0)])

    def test_every_different_byte_of_a_map_shows(self):
        ref = self.project.maps[KEY]
        pack = (self.source / ref.filename).read_bytes()
        silent, refused = [], 0
        for at in range(ref.offset, ref.offset + ref.size):
            changed = bytearray(pack)
            changed[at] ^= 1
            (self.source / ref.filename).write_bytes(changed)
            other = self.memory(pack)
            try:
                found = C.map_changes(KEY, other, self.project)
            except C.READ_FAILURES:
                refused += 1                      # a length that no longer fits; the window lists the map as unreadable
                continue
            if not found:
                silent.append(at - ref.offset)
        self.assertEqual(silent, [])
        self.assertLess(refused, 40)

    def memory(self, pack):
        """The project over the unchanged pack."""
        if not hasattr(self, "_copy"):
            shutil.copytree(self.source, self.root / "copy")
            (self.root / "copy" / self.project.maps[KEY].filename).write_bytes(pack)
            self._copy = Project(self.root / "copy")
        return self._copy

    def test_every_different_byte_of_the_other_files_shows(self):
        shutil.copytree(self.source, self.root / "copy")
        other = Project(self.root / "copy")
        for name, read in (("boot_data.dat", C.database_changes), ("chara_set.dat", C.database_changes),
                           ("msg0.msd", C.message_changes), ("form.bin", C.battle_changes)):
            raw, silent = (self.source / name).read_bytes(), []
            for at in range(0, len(raw), 3 if name == "boot_data.dat" else 1):
                changed = bytearray(raw)
                changed[at] ^= 1
                (self.root / "copy" / name).write_bytes(changed)
                try:
                    if not read(self.project, other):
                        silent.append(at)
                except C.READ_FAILURES:
                    continue
            (self.root / "copy" / name).write_bytes(raw)
            with self.subTest(file=name):
                self.assertEqual(silent, [])

    def test_inserted_and_removed_commands_and_events(self):
        one = C.decode_event_map(self.project.map(KEY).raw)
        event = one.events[0]
        extra = copy.copy(event.packets[0])
        object.__setattr__(extra, "data", b"\x04\x00\x01\x57")
        longer = copy.copy(event)
        object.__setattr__(longer, "packets", (event.packets[0], extra, *event.packets[1:]))
        two = copy.copy(one)
        object.__setattr__(two, "events", (longer,))
        found = C.event_changes(KEY, one, two)
        self.assertEqual([(c.kind, c.where, c.before, c.after) for c in found],
                         [("command", (KEY, 0, None, 1), None, b"\x04\x00\x01\x57")])
        self.assertFalse(found[0].can_take_over)
        self.assertEqual([c.where for c in C.event_changes(KEY, two, one)], [(KEY, 0, 1, None)])
        object.__setattr__(two, "events", ())
        self.assertEqual([(c.kind, c.where) for c in C.event_changes(KEY, one, two)], [("event", (KEY, 0, None))])

    def test_two_kinds_of_extract_are_the_same(self):
        shutil.copytree(self.source, self.root / "raw")
        raw = self.root / "raw"
        (raw / "msg0.msd").rename(raw / "msg0.dat")
        picture = (raw / "mc1_0.png").read_bytes()
        (raw / "mc1_0.png").unlink()
        (raw / "mc1_0.dat").write_bytes(b"INP\0" + picture)
        (raw / "snd0_1.dat").write_bytes(b"mtxs" + bytes(12) + b"OggS sound")
        (self.source / "snd0_1.ogg").write_bytes(b"OggS sound")
        self.assertEqual(self.changes(Project(raw), self.project), [])
        (self.source / "snd0_1.ogg").write_bytes(b"OggS other")
        (raw / "more.dat").write_bytes(b"x")
        self.assertEqual([(c.kind, c.where, c.before, c.after) for c in self.changes(Project(raw), self.project)],
                         [("file", ("more.dat",), True, False), ("file", ("snd0_1.dat",), True, True)])

    def test_maps_of_one_side(self):
        other = Project(self.source)
        del other.maps["0:0:8"]
        other.source = self.root                       # another folder
        self.assertEqual([c.where for c in C.Comparison(self.project, other)._map("0:0:8")], [("0:0:8",)])

    def test_groups_of_cells(self):
        self.assertEqual(cell_groups({(0, 0): 1, (1, 1): 1, (5, 1): 1}), [(0, 0, 2, 2), (5, 1, 1, 1)])


class WindowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = verified(EVERYTHING)
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = folder(self.root)
        from ffarchitect.gui import App
        try:
            self.app = App()
        except tkinter.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.set_project(Project(self.source))
        self.project = self.app.project

    def open(self):
        edit(self.project)
        self.app.mark_edited()
        window = self.app.open_comparison()
        self.wait(window)
        return window

    def wait(self, window):
        until = time.monotonic() + 10
        while window.after_id is not None and time.monotonic() < until:
            self.app.update()
        self.app.update()

    def item(self, window, kind):
        return next(item for item, change in window.rows.items() if change.kind == kind)

    def branch(self, window, *path):
        return next(item for item, found in window.branches.items() if found == path)

    def test_list_search_and_both_sides(self):
        window = self.open()
        self.assertEqual(len(window.rows), sum(KINDS.values()))
        self.assertIn("18 changes compared with the original files", window.note.get())
        self.assertEqual(window.tree.item(self.item(window, "place"))["values"], ["0, 0", "1, 1"])
        window.query.set("bridge")
        self.app.update()
        self.assertEqual({change.kind for change in window.rows.values()}, {"note", "conditions"})
        window.query.set("")
        for item, change in window.rows.items():
            with self.subTest(kind=change.kind):
                window.tree.selection_set(item)
                self.app.update()
                self.assertTrue(window.heading.get())
                if change.kind != "tiles":
                    self.assertNotEqual(*(text.get("1.0", "end") for text in window.sides))
        window.tree.selection_set(self.item(window, "tiles"))
        self.app.update()
        self.assertEqual(window.maps.groups, [(0, 0, 1, 1), (2, 1, 1, 1)])
        self.assertTrue(window.maps.canvases[0].find_withtag("changed"))
        window.maps.go(1)
        self.assertEqual(window.maps.note.get(), "Place 2 of 2")

    def test_a_branch_is_put_back_in_one_step(self):
        window = self.open()
        before = C.edit_tables(self.project)
        window.tree.selection_set(self.branch(window, "maps"))
        self.app.update()
        self.assertEqual(window.chosen.get(), "9 changes selected")
        window.take_back()
        self.assertEqual((self.project.edits, len(self.app.undo_stack)), ({}, 1))
        self.assertEqual(self.project.database_edits, before["database_edits"])
        self.assertEqual(len(window.rows), 9)
        self.app.undo()
        self.wait(window)
        self.assertEqual((C.edit_tables(self.project), len(window.rows)), (before, 18))
        self.app.redo()
        self.assertEqual(self.project.edits, {})
        window.tree.selection_set(window.tree.get_children())
        self.wait(window)
        window.tree.selection_set(window.tree.get_children())
        window.take_back()
        self.assertIn("No changes compared with", window.note.get())

    def test_the_list_follows_the_editor(self):
        window = self.open()
        self.app.author("encounters", "0:0:8", Encounters(3, ()))
        self.assertIsNotNone(window.after_id)
        self.wait(window)
        self.assertIn(("rate", ("0:0:8",)), {change.id for change in window.rows.values()})

    def test_a_refusal_is_explained(self):
        window = self.open()
        window.tree.selection_set(self.item(window, "place"))
        before = C.edit_tables(self.project)
        with patch("ffarchitect.games.ffd.comparison_window.take_over", side_effect=ValueError("no")), \
             patch("ffarchitect.games.ffd.comparison_window.messagebox.showerror") as error:
            window.take_back()
        error.assert_called_once()
        self.assertEqual((C.edit_tables(self.project), self.app.undo_stack), (before, []))

    def test_other_versions(self):
        path = self.root / "p.ffarchitect"
        edit(self.project)
        self.project.save(path)
        window = self.app.open_comparison()
        self.wait(window)
        self.assertEqual(window.choices(), [ORIGINAL, PROJECT, FOLDER])
        self.app.path = path
        self.assertIn(SAVED, window.choices())
        window.choose(SAVED)
        self.wait(window)
        self.assertEqual(window.rows, {})
        C.take_over(self.project, C.Comparison(C.without_edits(self.project), self.project).run())
        with patch("ffarchitect.games.ffd.comparison_window.filedialog.askopenfilename", return_value=str(path)):
            window.choose(PROJECT)
        self.wait(window)
        self.assertEqual((window.choice.get(), window.back_button.cget("text")), ("p.ffarchitect", "Take from p.ffarchitect"))
        window.tree.selection_set(window.tree.get_children())
        window.take_back()
        self.assertEqual(C.edit_tables(self.project), C.edit_tables(Project.load(path)))
        shutil.copytree(self.source, self.root / "copy")
        Image.new("RGBA", (256, 256), "red").save(self.root / "copy" / "mc1_0.png")
        with patch("ffarchitect.games.ffd.comparison_window.filedialog.askdirectory", return_value=str(self.root / "copy")):
            window.choose(FOLDER)
        self.wait(window)
        self.assertEqual(window.choice.get(), "Folder copy")
        self.assertIn(("file", ("mc1_0.png",)), {change.id for change in window.rows.values()})
        with patch("ffarchitect.games.ffd.comparison_window.filedialog.askdirectory", return_value=str(self.root)), \
             patch("ffarchitect.games.ffd.comparison_window.messagebox.showerror") as error:
            window.choose(FOLDER)
        error.assert_called_once()
        self.assertEqual(window.choice.get(), "Folder copy")

    def test_list_file_and_opening(self):
        window = self.open()
        target = self.root / "changes.md"
        with patch("ffarchitect.games.ffd.comparison_window.filedialog.asksaveasfilename", return_value=str(target)):
            window.save_list()
        text = target.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Changes from the original files to source\n\n## Maps and events\n"))
        self.assertIn("- Position: 0, 0 → 1, 1", text)
        self.assertEqual(text.count("Event 9"), 1)
        for kind, tool in (("rate", "encounters"), ("script", "battles"), ("command", "event")):
            window.tree.selection_set(self.item(window, kind))
            window.open_change()
            self.assertIsNotNone(self.app.tool_window(tool), kind)
        window.tree.selection_set(self.item(window, "note"))
        self.app.update()
        self.assertIn("disabled", window.open_button.state())
        self.app.set_project(Project(self.source))
        self.assertIsNone(self.app.tool_window("compare"))


if __name__ == "__main__":
    unittest.main()
