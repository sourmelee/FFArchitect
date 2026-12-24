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
from ffarchitect.games.ffd.command_palette import ENTRIES, STRUCTURES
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
        self.assertEqual([tree.item(i, "text") for i in tree.get_children(if_item)], ["◆ Wait: Frames 2", "◆"])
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
        with patch("tkinter.messagebox.showinfo") as told:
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

    # ---- inserting, deleting and moving ---------------------------------------
    def choose(self, title):
        entry = next(e for e in (*STRUCTURES, *ENTRIES) if e.title == title)
        patcher = patch("ffarchitect.games.ffd.command_picker.choose_command", return_value=entry)
        patcher.start()
        self.addCleanup(patcher.stop)

    def answer(self, value=True):
        patcher = patch("tkinter.messagebox.askokcancel", return_value=value)
        asked = patcher.start()
        self.addCleanup(patcher.stop)
        return asked

    def state(self, window):
        return {key for key, button in window.edit_buttons.items() if str(button["state"]) == "normal"}

    def select_place(self, window, depth):
        window.select_place(next(row for row in window.rows if row.kind == "end-script" and row.depth == depth))
        window.show_selected()

    def test_insert_is_a_draft_first(self):
        app, window = self.open_window()
        form, asked = window.command_form, self.answer()
        self.choose("Wait")
        self.select_place(window, 1)
        window.edit_selected()                                   # as a double-click on the ◆ inside the If
        self.assertIn("not inserted yet", form.title.get())
        self.assertEqual(self.packets(), PACKETS)
        self.assertTrue(window.has_draft())
        form.revert()
        self.assertFalse(window.has_draft())
        window.edit_selected()
        form.variables["Frames"][0].set("77")
        form.apply()
        self.assertIn("for FFSeraph", asked.call_args.args[1])
        self.assertEqual(self.packets(), [PACKETS[0], IF_TO_3[:-1] + b"\x04", PACKETS[2], bytes.fromhex("32 00 4d"), PACKETS[3]])
        self.assertEqual((window.selected_block(), form.active_index, window.has_draft()), (3, 3, False))
        app.undo()
        self.assertEqual((self.packets(), app.project.edits), (PACKETS, {}))
        app.redo()
        self.assertEqual(len(self.packets()), 5)
        self.assertEqual(asked.call_count, 1)
        window.select_block(0)
        self.choose("End event")
        window.insert_command()                                  # nothing to set: goes in at once
        self.assertEqual(self.packets()[0], b"\x57")
        self.assertEqual(asked.call_count, 1)                     # said once per project

    def test_structures_and_required_values(self):
        app, window = self.open_window()
        self.answer()
        self.choose("If switch (bank 0), with Else")
        window.select_block(0)
        window.insert_command()
        form = window.command_form
        self.assertFalse([name for name in form.variables if "block" in name.lower()])
        with patch.object(app, "error") as error:
            form.apply()
        self.assertIn("Switch number", str(error.call_args.args[0]))
        form.variables["Switch number"][0].set("5")
        form.apply()
        self.assertEqual([row.kind for row in window.rows[:7]],
                         ["if", "end-script", "else", "command", "end-script", "end", "command"])
        self.assertEqual(window.chosen_range(), (0, 3))
        self.assertEqual(self.state(window), {"insert", "delete", "cut", "copy", "down"})
        window.tree.selection_set(next(item for item, i in window.items.items() if window.rows[i].kind == "else"))
        window.show_selected()
        self.assertEqual(self.state(window), {"insert", "delete"})
        window.delete_commands()
        self.assertEqual(self.packets()[0][-2:], b"\x00\x01")
        self.assertEqual(len(self.packets()), 5)

    def test_no_means_no(self):
        app, window = self.open_window()
        asked = self.answer(False)
        window.select_block(1)
        window.show_selected()
        window.delete_commands()
        self.assertIn("Delete 2 commands", asked.call_args.args[1])
        self.assertEqual((self.packets(), app.undo_stack), (PACKETS, []))
        self.choose("Wait")
        window.insert_command()
        window.command_form.apply()
        self.assertEqual(self.packets(), PACKETS)
        self.assertTrue(window.has_draft())                      # the draft stays
        window.command_form.revert()

    def test_cut_copy_paste_and_move(self):
        app, window = self.open_window()
        asked = self.answer()
        self.assertNotIn("paste", self.state(window))
        window.select_block(1)
        window.show_selected()
        window.cut_commands()
        self.assertEqual(self.packets(), [PACKETS[0], PACKETS[3]])
        window.select_block(0)
        window.paste_commands()
        self.assertEqual(self.packets(), [IF_TO_3[:-1] + b"\x02", PACKETS[2], PACKETS[0], PACKETS[3]])
        self.assertEqual(window.chosen_range(), (0, 2))
        window.move_commands(1)
        self.assertEqual(self.packets(), PACKETS)
        self.assertEqual(app.project.edits, {})                  # all as in the files again
        self.assertEqual(window.chosen_range(), (1, 3))
        app.script_clipboard = app.script_clipboard[0], "0:0:8"
        asked.reset_mock()
        window.paste_commands()
        self.assertIn("from map 0:0:8", asked.call_args.args[1])
        for _ in range(4):
            app.undo()
        self.assertEqual(self.packets(), PACKETS)

    def test_replace_with_another_size_and_number_of_steps(self):
        app, window = self.open_window()
        self.answer()
        self.choose("Move actor")
        window.select_block(0)
        window.show_selected()
        form = window.command_form
        form.replace()
        steps = form.shown_packet[4]
        with patch("tkinter.simpledialog.askinteger", return_value=steps + 2):
            form.change_steps()
        form.apply()
        self.assertEqual((self.packets()[0][0], self.packets()[0][4]), (0x68, steps + 2))
        self.assertEqual(self.packets()[1:], PACKETS[1:])
        with patch("tkinter.simpledialog.askinteger", return_value=1):
            form.change_steps()
        form.apply()
        self.assertEqual(len(self.packets()[0]), 6)

    def test_several_commands_are_selected_together(self):
        app, window = self.open_window()
        self.answer()
        items = list(window.items)
        window.tree.selection_set(items[0], items[2])            # the first Wait and the one inside the If
        window.show_selected()
        self.assertIsNone(window.command_form.active_index)
        self.assertEqual(window.chosen_range(), (0, 3))
        self.assertEqual(window.command_form.detail.get(), "3 commands selected, blocks 0 to 2.")
        window.delete_commands()
        self.assertEqual(self.packets(), [PACKETS[3]])

    def test_leaving_a_draft_asks_first(self):
        app, window = self.open_window()
        form = window.command_form
        window.select_block(0)
        window.show_selected()
        form.variables["Frames"][0].set("45")
        with patch("tkinter.messagebox.askyesno", return_value=False):
            window.select_block(2)
            window.show_selected()
            self.assertEqual((form.active_index, window.selected_block()), (0, 0))
            window.close()
            self.assertTrue(window.winfo_exists())
            self.assertTrue(app.event_window_draft("another map"))
            self.assertFalse(app.event_window_draft(window.key))
        with patch("tkinter.messagebox.askyesno", return_value=True):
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
