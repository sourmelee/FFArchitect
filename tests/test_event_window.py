"""RPG Maker-style event window (M3a): page summary and structured command tree."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
from ffarchitect.games.ffd.command_list import structure
from ffarchitect.games.ffd.event_window import condition_lines, message_id, movement_line, with_message_text
from ffarchitect.games.ffd.project import Project

IF_TO_3 = bytes([0x3d]) + bytes(23) + (3).to_bytes(2, "big")
PACKETS = [bytes.fromhex("32 00 1e"), IF_TO_3, bytes.fromhex("32 00 02"), bytes.fromhex("57")]


class SummaryTests(unittest.TestCase):
    def test_condition_lines(self):
        appearance = bytearray(31)
        self.assertEqual(condition_lines(bytes(appearance)), ["None (always appears)"])
        appearance[0:5] = bytes([1, 0, 0, 82, 1])
        appearance[10:19] = bytes([1, 2, 0, 5]) + (7).to_bytes(4, "big") + bytes([4])
        appearance[19:22] = bytes([1, 0, 30])
        appearance[25:31] = bytes([1]) + (90).to_bytes(4, "big") + bytes([3])
        self.assertEqual(condition_lines(bytes(appearance)),
                         ["Switch 0:82 is On", "Variable 2:5 greater than or equal 7",
                          "Item 30 in the bag", "Script timer below t, t = 90"])

    def test_message_rows_name_the_story_text(self):
        show = bytes.fromhex("00 02 2b 00 00 00 72 00")          # message 555
        packets = [show, bytes.fromhex("32 00 02")]
        self.assertEqual(message_id(show), 555)
        rows = with_message_text(structure(packets), packets,
                                 lambda ident: {555: "555: Sol — Hello"}.get(ident))
        self.assertEqual(rows[0].text, "Show message 555: Sol — Hello")
        self.assertTrue(rows[1].text.startswith("Wait"))
        long = with_message_text(structure(packets), packets, lambda ident: "x" * 300)
        self.assertEqual(len(long[0].text), len("Show message ") + 110)

    def test_movement_line(self):
        event = {"move_type": 2, "facing": 1, "speed": 3, "freq": 0}
        self.assertEqual(movement_line(event), "Wander within rectangle, facing Down, speed 3, frequency 0")


class EventWindowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        source = root / "source"
        fixture(source, packets=PACKETS)
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.project = Project(source)
        self.workspace = root / "config" / "workspace.json"

    def app(self):
        from ffarchitect.gui import App
        try:
            app = App(workspace_path=self.workspace)
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.set_project(self.project)
        app.maps.selection_set(0)
        app.select_map()
        return app

    def test_window_lists_nested_commands_and_is_single_instance(self):
        app = self.app()
        self.assertIsNone(app.open_event_window())            # nothing selected
        app.event_list.selection_set(0)
        window = app.open_event_window()
        tree = window.tree
        top = tree.get_children()
        self.assertEqual([tree.item(i, "text") for i in top][:1], ["◆ Wait: Frames 30"])
        if_item = top[1]
        self.assertTrue(tree.item(if_item, "text").startswith("◆ "))
        self.assertEqual([tree.item(i, "text") for i in tree.get_children(if_item)], ["◆ Wait: Frames 2"])
        self.assertEqual(tree.item(top[2], "text"), ": End")
        self.assertEqual(tree.item(top[-1], "values"), ("4",))     # tail row after the last block
        self.assertIs(app.open_event_window(0), window)
        self.assertIn("None (always appears)", window.conditions.get())

    def test_edit_selected_opens_the_command_editor_at_the_block(self):
        app = self.app()
        app.event_list.selection_set(0)
        window = app.open_event_window()
        self.assertTrue(window.select_block(2))
        dialog = window.open_tools(window.selected_block())
        self.assertEqual(dialog.indices[dialog.blocks.curselection()[0]], 2)
        dialog.destroy()

    def open_window(self):
        app = self.app()
        app.event_list.selection_set(0)
        return app, app.open_event_window()

    def packets(self):
        return [p.data for p in self.project.inspect_event_map(self.project_key()).events[0].packets]

    def project_key(self):
        return next(iter(self.project.maps))

    def test_selected_command_is_edited_in_the_window(self):
        app, window = self.open_window()
        form = window.command_form
        self.assertEqual(str(form.apply_button["state"]), "disabled")
        window.select_block(0)
        window.show_selected()
        self.assertEqual(form.title.get(), "◆ Wait")
        form.variables["Frames"][0].set("45")
        self.assertTrue(window.has_draft())
        with patch("ffarchitect.gui.messagebox.showinfo") as told:
            app.save_project()                                  # refuses: the draft is not applied
        self.assertIn("command", told.call_args.args[1])
        form.apply()
        self.assertEqual(self.packets()[0], bytes.fromhex("32 00 2d"))
        self.assertFalse(window.has_draft())
        self.assertEqual(window.tree.item(window.tree.get_children()[0], "text"), "◆ Wait: Frames 45")
        self.assertEqual(window.selected_block(), 0)
        app.undo()
        self.assertEqual(self.packets()[0], PACKETS[0])
        self.assertEqual(form.variables["Frames"][0].get(), "30")

    def test_leaving_a_draft_asks_first(self):
        app, window = self.open_window()
        form = window.command_form
        window.select_block(0)
        window.show_selected()
        form.variables["Frames"][0].set("45")
        with patch("ffarchitect.gui.messagebox.askyesno", return_value=False):
            window.select_block(2)
            window.show_selected()
            self.assertEqual((form.active_index, window.selected_block()), (0, 0))
            window.close()
            self.assertTrue(window.winfo_exists())
            self.assertTrue(app.event_window_draft("another map"))
            self.assertFalse(app.event_window_draft(window.key))
        with patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
            window.select_block(2)
            window.show_selected()
        self.assertEqual(form.active_index, 2)
        self.assertFalse(window.has_draft())
        self.assertEqual(self.project.edits, {})

    def test_draft_survives_another_change_to_the_event(self):
        app, window = self.open_window()
        window.select_block(0)
        window.show_selected()
        window.command_form.variables["Frames"][0].set("45")
        window.trigger.set(next(label for label, number in window.trigger_values.items() if number == 4))
        window.apply_trigger()
        self.assertEqual(window.command_form.variables["Frames"][0].get(), "45")

    def test_replace_command_is_one_undo_step_and_survives_saving(self):
        from ffarchitect.games.ffd.command_palette import ENTRIES
        nothing = next(entry for entry in ENTRIES if entry.title.startswith("Do nothing"))
        app, window = self.open_window()
        form = window.command_form
        window.select_block(0)
        window.show_selected()
        with patch("ffarchitect.games.ffd.command_picker.choose_command", return_value=nothing) as choose:
            form.replace()
        self.assertEqual(choose.call_args.args[1], 3)
        self.assertTrue(form.has_draft())
        self.assertEqual(self.project.edits, {})
        form.apply()
        self.assertEqual(self.packets()[0], bytes.fromhex("3f 00 01"))
        # A replaced command stays editable, and the project file loads again.
        form.variables["Destination block"][0].set("3")
        form.apply()
        self.assertEqual(self.packets()[0], bytes.fromhex("3f 00 03"))
        path = self.workspace.parent / "p.ffarchitect"
        path.parent.mkdir(exist_ok=True)
        self.project.save(path)
        again = Project.load(path)
        self.assertEqual(again.edits, self.project.edits)
        app.undo()
        app.undo()
        self.assertEqual(self.project.edits, {})
        app.redo()
        self.assertEqual(self.packets()[0], bytes.fromhex("3f 00 01"))

    def test_replacing_a_branch_warns_and_empty_operands_are_named(self):
        from ffarchitect.games.ffd.command_form import replacement_findings
        self.assertEqual(replacement_findings(PACKETS, 0, PACKETS[0]), ())
        self.assertEqual([f.code for f in replacement_findings(PACKETS, 1, PACKETS[1])], ["event.replace.flow"])
        from ffarchitect.games.ffd.command_palette import ENTRIES
        jump = next(entry for entry in ENTRIES if entry.title == "Jump to block")
        app, window = self.open_window()
        window.select_block(0)
        window.show_selected()
        with patch("ffarchitect.games.ffd.command_picker.choose_command", return_value=jump):
            window.command_form.replace()
        with patch.object(app, "error") as error:
            window.command_form.apply()
        self.assertIn("Destination block", str(error.call_args.args[0]))
        self.assertEqual(self.project.edits, {})
        window.command_form.revert()
        self.assertFalse(window.has_draft())

    def test_movement_and_conditions_are_forms_in_the_window(self):
        app, window = self.open_window()
        variable, choices = window.movement_form.values[1]
        variable.set(next(label for label, number in choices.items() if number == 2))
        self.assertTrue(window.has_draft())
        window.movement_form.apply()
        self.assertEqual(app.events[0]["facing"], 2)
        self.assertFalse(window.has_draft())
        offset, enabled, fields, choice, options = window.appearance_form.groups[0]
        enabled.set(True)
        fields[1].set("82")
        window.appearance_form.apply()
        self.assertIn("Switch 0:82", window.conditions.get())
        self.assertFalse(window.has_draft())
        app.undo()
        self.assertEqual(window.conditions.get(), "None (always appears)")
        self.assertFalse(window.appearance_form.groups[0][1].get())

    def test_window_refreshes_after_trigger_change_and_closes_on_new_project(self):
        app = self.app()
        app.event_list.selection_set(0)
        window = app.open_event_window()
        label = next(label for label, number in window.trigger_values.items() if number == 4)
        window.trigger.set(label)
        window.apply_trigger()
        self.assertEqual(app.events[0]["boot"], 4)
        self.assertEqual(window.trigger.get(), label)
        app.set_project(self.project)
        self.assertIsNone(app.tool_window("event"))


if __name__ == "__main__":
    unittest.main()
