"""New story messages after a bank's own: the project, its builds, the windows and the compare view."""
import copy
import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture, message_fixture
from ffarchitect.games.ffd import comparison as C
from ffarchitect.games.ffd.android_versions import CORE_OPERATIONS, AndroidAssessment
from ffarchitect.games.ffd.messages import _text, message_slots
from ffarchitect.games.ffd.project import Project

KEY = "0:0:7"
SHOW = bytes.fromhex("00 00 01 00 00 00 72 00")          # Show message 1
PACKETS = [bytes.fromhex("32 00 1e"), SHOW, bytes.fromhex("57")]


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = self.root / "source"
        fixture(self.source, packets=PACKETS)
        (self.source / "msg0.msd").write_bytes(message_fixture())
        Image.new("RGBA", (256, 256), "red").save(self.source / "mc1_0.png")
        self.project = Project(self.source)


class ProjectTests(Base):
    def test_new_messages_get_the_next_numbers(self):
        project = self.project
        self.assertEqual((project.message_count(0), project.new_message_count(0)), (2, 0))
        self.assertEqual(project.add_message(0, ("Hello there", "Guard")), 2)
        self.assertEqual(project.add_message(0), 3)
        self.assertEqual((project.message_count(0), project.message_record(0, 2), project.message_record(0, 3)),
                         (4, ("Hello there", "Guard"), ("", "")))
        self.assertEqual([project.is_new_message(0, ident) for ident in (1, 2, 3, 4)], [False, True, True, False])
        project.set_message(0, 3, ("Second", ""), expected_current=("", ""))
        project.set_message(0, 0, ("Changed", "Hero"))
        self.assertEqual(project.message_edits["msg0.msd"]["new"], [["Hello there", "Guard"], ["Second", ""]])
        self.assertEqual(project.structural_changes(), ["Message bank 0 has 2 new messages"])
        made = project.effective_message_file(0)
        slots = message_slots(made)
        self.assertEqual(len(slots), 4)
        self.assertEqual([_text(made, at) for at in slots[2]], ["Hello there", "Guard"])
        self.assertEqual(_text(made, slots[0][0]), "Changed")
        self.assertTrue(made.endswith(b"trailing"))
        # every language of a new record has the text and the speaker
        start = slots[2][0][0] - len(b"\x00\x0bHello there\x00\x00\x05Guard\x00")
        self.assertEqual(made[start:slots[3][0][0] - len(b"\x00\x06Second\x00\x00\x00\x00")],
                         b"\x00\x0bHello there\x00\x00\x05Guard\x00" * 6)

    def test_only_the_last_unused_new_message_goes(self):
        project = self.project
        project.add_message(0, ("a", ""))
        project.add_message(0, ("b", ""))
        for ident in (0, 1, 2, 4):
            with self.assertRaisesRegex(ValueError, "Only the last new message"):
                project.remove_message(0, ident)
        with self.assertRaisesRegex(ValueError, "changed since"):
            project.remove_message(0, 3, expected_current=("x", ""))
        project.set_command(KEY, 0, 1, SHOW[:1] + (3).to_bytes(2, "big") + SHOW[3:])
        self.assertEqual(project.message_users(0, 3), [(KEY, 0, 1)])
        with self.assertRaisesRegex(ValueError, "still used: map 0:0:7, event entry 0, block 1"):
            project.remove_message(0, 3)
        project.set_command(KEY, 0, 1, SHOW)
        project.remove_message(0, 3)
        project.remove_message(0, 2)
        self.assertEqual((project.message_edits, project.structural_changes()), ({}, []))

    def test_what_is_refused(self):
        project = self.project
        for values in (("a",), ("a", "b", "c"), ("a\0", ""), (1, ""), "ab"):
            with self.assertRaises(ValueError):
                project.add_message(0, values)
        for bank in (-1, 16, "0"):
            with self.assertRaises(ValueError):
                project.add_message(bank)
        with self.assertRaises((ValueError, OSError)):
            project.add_message(5)                              # no such file
        with self.assertRaises(ValueError):
            project.message_record(0, 2)
        self.assertEqual(project.message_edits, {})

    def test_saved_loaded_and_refused_when_changed(self):
        project = self.project
        project.add_message(0, ("Hello", "Guard"))
        project.set_message(0, 1, ("Other", ""))
        path = self.root / "project.ffarchitect.json"
        project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual((data["version"], data["message_edits"]["msg0.msd"]["new"]), (15, [["Hello", "Guard"]]))
        self.assertEqual(Project.load(path).message_edits, project.message_edits)
        for change in ({"version": 14}, {"new": []}, {"new": [["a"]]}, {"new": "x"}, {"new": [["a", 1]]},
                       {"extra": 1}, {"source_hash": "0" * 64}):
            bad = copy.deepcopy(data)
            if "version" in change:
                bad.update(change)
            else:
                bad["message_edits"]["msg0.msd"].update(change)
            path.write_text(json.dumps(bad))
            with self.subTest(change=change), self.assertRaises(ValueError):
                Project.load(path)

    def test_projects_without_new_messages_keep_their_format(self):
        self.project.set_message(0, 1, ("Other", ""))
        path = self.root / "project.ffarchitect.json"
        self.project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual((data["version"], "new" in data["message_edits"]["msg0.msd"]), (10, False))

    def test_builds_are_for_ffseraph(self):
        project = self.project
        ident = project.add_message(0, ("Hello", "Guard"))
        project.build(self.root / "build")
        report = json.loads((self.root / "build" / "ffarchitect-compatibility.json").read_text())
        self.assertEqual((report["target"], report["project_format"], report["structural_changes"]),
                         ("ffseraph", 16, ["Message bank 0 has 1 new message"]))
        built = Project(self.root / "build")
        self.assertEqual((built.message_count(0), built.message_record(0, ident)), (3, ("Hello", "Guard")))
        self.assertEqual(sorted(project.build_for_test(self.root / "test")), ["msg0.msd"])

    def test_compare_and_take_over(self):
        project = self.project
        project.add_message(0, ("Hello", "Guard"))
        project.add_message(0, ("Bye", ""))
        project.set_message(0, 1, ("Other", "slot15"))
        other = C.without_edits(project)
        changes = C.Comparison(project, other).run()
        self.assertEqual([(c.kind, c.where, c.before, c.after, c.can_take_over) for c in changes],
                         [("text", (0, 1), "Other", "slot14", True), ("message", (0, 2), ("Hello", "Guard"), None, True),
                          ("message", (0, 3), ("Bye", ""), None, True)])
        target = Project(self.source)
        C.take_over(target, list(reversed(changes)))
        self.assertEqual(target.message_edits, project.message_edits)
        with self.assertRaisesRegex(ValueError, "Nothing was changed"):       # the last one must go first
            C.take_over(target, [c for c in C.Comparison(other, target).run() if c.where == (0, 2)])
        self.assertEqual(target.message_edits, project.message_edits)
        C.take_over(target, C.Comparison(other, target).run())
        self.assertEqual(target.message_edits, {})
        # Another folder with a longer bank: its extra messages come as new ones.
        project.build_for_test(self.root / "made")
        C.take_over(target, C.Comparison(Project(self.root / "made"), other).run())
        self.assertEqual(target.effective_message_file(0), project.effective_message_file(0))


class WindowTests(Base):
    def app(self):
        from ffarchitect.gui import App
        try:
            app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.set_project(self.project)
        app.maps.selection_set(0)
        app.select_map()
        patcher = patch("tkinter.messagebox.askokcancel", return_value=True)
        self.asked = patcher.start()
        self.addCleanup(patcher.stop)
        return app

    def test_message_editor_adds_and_deletes(self):
        from ffarchitect.games.ffd.message_dialog import MessageDialog
        app = self.app()
        dialog = MessageDialog(app, 0, 1)
        self.assertEqual((str(dialog.delete_button["state"]), str(dialog.next["state"])), ("disabled", "disabled"))
        dialog.new_message()
        self.assertIn("for FFSeraph", self.asked.call_args.args[1])
        self.assertEqual((dialog.loaded[:2], str(dialog.delete_button["state"])), ((0, 2), "normal"))
        self.assertIn("(new)", dialog.info.get())
        dialog.text.insert("1.0", "Fresh bread")
        dialog.apply()
        self.assertEqual(self.project.message_record(0, 2), ("Fresh bread", ""))
        dialog.new_message()
        dialog.move_record(-1)
        self.assertEqual((dialog.loaded[1], str(dialog.delete_button["state"]), str(dialog.next["state"])),
                         (2, "disabled", "normal"))
        dialog.move_record(1)
        dialog.delete_message()
        self.assertEqual((self.project.message_count(0), dialog.loaded[1]), (3, 2))
        self.assertEqual(self.asked.call_count, 1)
        for _ in range(4):
            app.undo()
        self.assertEqual((self.project.message_edits, dialog.loaded[1]), ({}, 1))
        app.redo()
        self.assertEqual(self.project.message_count(0), 3)

    def test_no_means_no(self):
        from ffarchitect.games.ffd.message_dialog import MessageDialog
        app = self.app()
        self.asked.return_value = False
        dialog = MessageDialog(app, 0, 1)
        dialog.new_message()
        self.assertEqual((self.project.message_edits, app.undo_stack, dialog.loaded[1]), ({}, [], 1))

    def test_a_command_gets_a_new_message(self):
        app = self.app()
        app.event_list.selection_set(0)
        window = app.open_event_window()
        window.select_block(1)
        window.show_selected()
        form = window.command_form
        self.assertTrue(form.new_message_button.winfo_manager())
        with patch("ffarchitect.games.ffd.message_dialog.ask_new_message", return_value=("Fresh bread", "Baker")) as asked:
            self.assertEqual(form.new_message(), 2)
        self.assertEqual(asked.call_args.args[1:], (0, 2))
        self.assertEqual(form.variables["Message ID (signed)"][0].get(), "2: Baker — Fresh bread")
        self.assertTrue(window.has_draft())
        form.apply()
        packets = [p.data for p in self.project.inspect_event_map(KEY).events[0].packets]
        self.assertEqual(packets[1], SHOW[:1] + (2).to_bytes(2, "big") + SHOW[3:])
        self.assertIn("Show message 2: Baker — Fresh bread", [window.tree.item(i, "text")[2:] for i in window.items])
        with patch.object(app, "error") as error:
            self.assertFalse(app.remove_message(0, 2))
        self.assertIn("still used", str(error.call_args.args[0]))
        app.undo()
        app.undo()
        self.assertEqual((self.project.edits, self.project.message_edits), ({}, {}))
        window.select_block(0)
        window.show_selected()
        self.assertFalse(form.new_message_button.winfo_manager())      # a Wait names no message
        with patch("ffarchitect.games.ffd.message_dialog.ask_new_message", return_value=None):
            window.select_block(1)
            window.show_selected()
            self.assertIsNone(form.new_message())
        self.assertEqual(self.project.message_edits, {})


if __name__ == "__main__":
    unittest.main()
