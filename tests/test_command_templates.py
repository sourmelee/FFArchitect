"""Regression coverage for the editor-only command template library."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from PIL import Image
from ffarchitect.brush_library import library_write_lock
from ffarchitect.command_templates import (
    CommandTemplate, decode, encode, load_templates, save_templates, template_path,
)
from ffarchitect.event_commands import update_fields


class CommandTemplateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.path = template_path(self.root / "config" / "workspace.json", self.source)
        self.entry = CommandTemplate.capture("Long pause", "Timing", bytes.fromhex("32 00 78"))

    def test_generic_layouts_and_exact_protected_bytes(self):
        for source, destination in (
            ("32 00 78", "32 00 01"),
            ("2a 01 02 03 04 05 06 00 0a 01", "2a 00 02 00 00 00 00 00 01 00"),
            ("2b 03 04 05 09", "2b 00 00 00 01"),
            ("34 00 01 00 05", "34 00 00 00 01"),
        ):
            with self.subTest(source=source):
                a, b = bytes.fromhex(source), bytes.fromhex(destination)
                entry = CommandTemplate.capture("Example", "Test", a)
                self.assertEqual(update_fields(b, entry.draft(b)), a)
                self.assertEqual(decode(encode(entry)), entry)
        for raw in ("32 ff ff", "ee 00", "35 00 00 01", "3b 00 01 00 00 03",
                    "66 00 00 01 00 00", "2a 00"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                CommandTemplate.capture("Invalid", "Test", bytes.fromhex(raw))
        fade = CommandTemplate.capture("Fade", "Screen", bytes.fromhex("2a 01 02 03 04 05 06 00 0a 01"))
        with self.assertRaises(ValueError):
            fade.draft(bytes.fromhex("2a 01 03 03 04 05 06 00 0a 01"))
        with self.assertRaises(ValueError):
            self.entry.draft(bytes.fromhex("2b 00 00 00 01"))

    def test_roundtrip_stale_and_duplicate_entries(self):
        self.assertEqual(load_templates(self.path), ())
        save_templates(self.path, (self.entry,), expected=())
        self.assertEqual(load_templates(self.path), (self.entry,))
        raw = self.path.read_bytes()
        self.assertNotIn("packet", json.loads(raw)["templates"][0])
        with self.assertRaises(ValueError):
            save_templates(self.path, (), expected=())
        with self.assertRaises(ValueError):
            save_templates(self.path, (self.entry, replace(self.entry, name="long pause")),
                           expected=(self.entry,))
        self.assertEqual(self.path.read_bytes(), raw)
        with library_write_lock(self.path):
            with self.assertRaises(OSError):
                save_templates(self.path, (), expected=(self.entry,))
        with patch("ffarchitect.command_templates.os.replace", side_effect=OSError("test failure")):
            with self.assertRaises(OSError):
                save_templates(self.path, (), expected=(self.entry,))
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(list(self.path.parent.glob(".command-templates-*.tmp")), [])
        save_templates(self.path, (), expected=(self.entry,))
        self.assertEqual(load_templates(self.path), ())

    def test_invalid_schema_and_path_protection(self):
        for field, value in (("opcode", True), ("opcode", 0x66), ("fingerprint", "bad"),
                             ("operands", {"Frames": True}), ("operands", {"Frames": -1}),
                             ("operands", {"Frames": 3, "Unknown": 1}),
                             ("name", "bad\nname")):
            data = encode(self.entry)
            data[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                decode(data)
        self.path.parent.mkdir()
        raw = b'{"format":"ffarchitect.command-templates/1","format":"bad","templates":[]}'
        self.path.write_bytes(raw)
        with self.assertRaises(ValueError):
            save_templates(self.path, (self.entry,), expected=())
        self.assertEqual(self.path.read_bytes(), raw)
        with self.assertRaises(ValueError):
            template_path(self.source / "workspace.json", self.source)
        with self.assertRaises(ValueError):
            template_path(self.root / "command-templates.json", self.source)

    def test_gui_save_reopen_load_adjust_apply_undo_and_delete(self):
        import tkinter as tk
        from ffarchitect.gui import App, CommandDialog
        from ffarchitect.project import Project
        from ffarchitect.android_versions import AndroidAssessment, CORE_OPERATIONS

        source = self.root / "gui-assets"
        fixture(source, packets=[bytes.fromhex("32 00 78"), bytes.fromhex("32 00 02")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        workspace = self.root / "gui-config" / "workspace.json"
        assessment = AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS)
        with patch("ffarchitect.project.assess_android", return_value=assessment):
            try:
                app = App(workspace_path=workspace)
            except tk.TclError as exc:
                self.skipTest(str(exc))
            try:
                app.withdraw()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                dialog = CommandDialog(app, 0)
                dialog.go_to_block(0)
                with patch("ffarchitect.gui.simpledialog.askstring", side_effect=["Long pause", "Timing"]):
                    dialog.save_command_template()
                path = template_path(workspace, source)
                self.assertEqual(load_templates(path), (self.entry,))
                self.assertFalse(app.dirty)
                dialog.destroy()
                app.set_project(Project(source))
                app.maps.selection_set(0)
                app.select_map()
                dialog = CommandDialog(app, 0)
                dialog.go_to_block(1)
                choose = lambda parent, title, choices: next(iter(choices))
                with patch("ffarchitect.gui.choose_label", side_effect=choose):
                    dialog.load_command_template()
                self.assertEqual(dialog.variables["Frames"][0].get(), "120")
                self.assertFalse(app.dirty)
                dialog.variables["Frames"][0].set("60")
                dialog.apply()
                self.assertEqual(app.events[0]["scripts"][1], bytes.fromhex("32 00 3c"))
                self.assertTrue(app.dirty)
                app.undo()
                self.assertEqual(app.events[0]["scripts"][1], bytes.fromhex("32 00 02"))
                self.assertFalse(app.dirty)
                with patch("ffarchitect.gui.choose_label", side_effect=choose), \
                     patch("ffarchitect.gui.messagebox.askyesno", return_value=True):
                    dialog.delete_command_template()
                self.assertEqual(load_templates(path), ())
            finally:
                app.destroy()
