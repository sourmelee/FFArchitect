import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ffarchitect.core.shortcuts import (ACTIONS, canonical, display, merged, sequence_from_event, valid_sequence,
                                   validate_overrides)


class KeymapTests(unittest.TestCase):
    def test_defaults_are_valid_and_distinct(self):
        keymap = merged({})
        self.assertEqual(validate_overrides({}), {})
        self.assertEqual(len({canonical(s) for s in keymap.values()}), len(ACTIONS))
        self.assertEqual(display(keymap["zoom_2"]), "Ctrl+2")
        self.assertEqual(display(keymap["layer_event"]), "F7")
        self.assertEqual(display("<Control-Shift-s>"), "Ctrl+Shift+S")

    def test_sequence_rules(self):
        for good in ("<F9>", "<Control-k>", "<Alt-Key-4>", "<Control-Shift-F2>", "<Shift-F12>"):
            self.assertTrue(valid_sequence(good), good)
        for bad in ("<a>", "<Key-1>", "<Escape>", "<Button-1>", "<Control-Control-a>", "<F13>",
                    "<Control-space>", "Control-a", 5, "<Destroy>"):
            self.assertFalse(valid_sequence(bad), bad)

    def test_overrides_reject_unknown_invalid_and_conflicts(self):
        self.assertEqual(validate_overrides({"layer_event": "<F11>"}), {"layer_event": "<F11>"})
        for bad in ({"fly": "<F11>"}, {"undo": "<a>"}, {"undo": "<Control-y>"},
                    {"zoom_1": "<Control-2>"}, []):
            with self.assertRaises(ValueError):
                validate_overrides(bad)

    def test_sequence_from_event(self):
        def event(keysym, state=0):
            return SimpleNamespace(keysym=keysym, state=state)
        self.assertEqual(sequence_from_event(event("F11")), "<F11>")
        self.assertEqual(sequence_from_event(event("K", 0x4 | 0x1)), "<Control-Shift-k>")
        self.assertEqual(sequence_from_event(event("2", 0x4)), "<Control-Key-2>")
        self.assertIsNone(sequence_from_event(event("Control_L", 0x4)))
        self.assertIsNone(sequence_from_event(event("a")))               # bare letter: not allowed


class ShortcutGuiTests(unittest.TestCase):
    def test_rebinding_applies_saves_and_reloads(self):
        from ffarchitect.gui import App
        from ffarchitect.core.preferences import Workspace, load_workspace, save_workspace
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "w.json"
            save_workspace(path, Workspace())
            data = json.loads(path.read_text(encoding="utf-8"))
            del data["shortcuts"]                                         # pre-shortcuts workspace file
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(load_workspace(path), (Workspace(), None))
            try:
                app = App(workspace_path=path)
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                self.assertTrue(app.bind("<F7>"))
                app.open_shortcuts()
                dialog = app.tool_window("shortcuts")
                app.open_shortcuts()
                self.assertIs(app.tool_window("shortcuts"), dialog)       # single instance
                dialog.tree.selection_set("layer_event")
                dialog.start_capture()
                self.assertEqual(dialog.key_pressed(SimpleNamespace(keysym="F11", state=0)), "break")
                self.assertEqual(app.shortcut_overrides, {"layer_event": "<F11>"})
                self.assertTrue(app.bind("<F11>"))
                self.assertFalse(app.bind("<F7>"))
                self.assertEqual(load_workspace(path)[0].shortcuts, {"layer_event": "<F11>"})
                self.assertIn("custom", dialog.tree.item("layer_event", "values")[1])
                # Conflicts are refused with a message and change nothing.
                dialog.tree.selection_set("undo")
                dialog.start_capture()
                dialog.key_pressed(SimpleNamespace(keysym="F11", state=0))
                self.assertIn("both", dialog.note.get())
                self.assertEqual(app.shortcut_overrides, {"layer_event": "<F11>"})
                dialog.reset_all()
                self.assertEqual((app.shortcut_overrides, load_workspace(path)[0].shortcuts), ({}, {}))
                self.assertTrue(app.bind("<F7>"))
            finally:
                app.update_idletasks()
                app.destroy()

    def test_menu_accelerators_follow_the_keymap(self):
        from ffarchitect.gui import App
        from ffarchitect.core.preferences import Workspace, save_workspace
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "w.json"
            save_workspace(path, Workspace(shortcuts={"undo": "<Control-Shift-z>"}))
            try:
                app = App(workspace_path=path)
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                menu, label, _ = next(m for m in app.menu_shortcuts if m[2] == "undo")
                self.assertEqual(menu.entrycget(menu.index(label), "accelerator"), "Ctrl+Shift+Z")
                self.assertTrue(app.bind("<Control-Shift-z>"))
                self.assertEqual(app.toolbar_tip("undo", "Undo")(), "Undo (Ctrl+Shift+Z)")
            finally:
                app.update_idletasks()
                app.destroy()


if __name__ == "__main__":
    unittest.main()
