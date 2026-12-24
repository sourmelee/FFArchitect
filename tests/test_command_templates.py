"""Regression coverage for the editor-only command template library."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from PIL import Image
from ffarchitect.games.ffd.brush_library import library_write_lock
from ffarchitect.games.ffd.command_templates import (
    CommandTemplate, decode, encode, load_templates, save_templates, template_path, actor_context,
)
from ffarchitect.games.ffd.event_commands import update_fields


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

    def test_actor_context_and_versioned_library(self):
        context = ("0:0:7", "a"*64, "b"*64)
        actors = frozenset({9, 12})
        for raw, target in (("1f 09 04", "1f 0c 01"),
                            ("21 09 01", "21 0c 00"),
                            ("24 09 00", "24 0c 01"),
                            ("22 09 ff fe", "22 0c 00 01"),
                            ("23 09 00 20", "23 0c 00 00")):
            source, destination = bytes.fromhex(raw), bytes.fromhex(target)
            with self.subTest(raw=raw):
                entry = CommandTemplate.capture("Actor preset", "Actors", source,
                                                context=context, actors=actors)
                self.assertEqual(update_fields(destination, entry.draft(destination,
                                 context=context, actors=actors)), source)
                self.assertEqual(decode(encode(entry)), entry)
                with self.assertRaises(ValueError):
                    entry.draft(destination, context=("0:0:8", *context[1:]), actors=actors)
                with self.assertRaises(ValueError):
                    entry.draft(destination, context=context, actors={12})
                with self.assertRaises(ValueError):
                    CommandTemplate.capture("Missing", "Actors", source)
        entry = CommandTemplate.capture("Show actor", "Actors", bytes.fromhex("21 09 01"),
                                        context=context, actors=actors)
        save_templates(self.path, (self.entry,), expected=())
        self.assertEqual(json.loads(self.path.read_bytes())["format"],"ffarchitect.command-templates/1")
        save_templates(self.path, (self.entry,entry), expected=(self.entry,))
        self.assertEqual(load_templates(self.path),(self.entry,entry))
        self.assertEqual(json.loads(self.path.read_bytes())["format"],"ffarchitect.command-templates/2")
        data = encode(entry)
        data["operands"]["Actor event ID"] = 255
        with self.assertRaises(ValueError):
            decode(data)
        with self.assertRaises(ValueError):
            CommandTemplate.capture("Ambiguous", "Actors", bytes.fromhex("21 09 01"),
                                    context=context, actors=())

    def test_actor_context_reads_native_event_identity(self):
        from ffarchitect.games.ffd.project import Project
        from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
        source = self.root / "actor-assets"
        fixture(source, packets=[bytes.fromhex("21 09 01")])
        assessment = AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS)
        with patch("ffarchitect.games.ffd.project.assess_android", return_value=assessment):
            project = Project(source)
            context, actors = actor_context(project, "0:0:7")
            self.assertEqual(context[0],"0:0:7")
            self.assertEqual(actors,frozenset({9}))
            original = project.inspect_event_map("0:0:7")
            duplicate = replace(original,events=original.events*2)
            with patch.object(project,"inspect_event_map",return_value=duplicate):
                self.assertEqual(actor_context(project,"0:0:7")[1],frozenset())
            event = original.events[0]
            header = bytearray(event.header)
            header[7] = 1
            changed = replace(original,events=(replace(event,header=bytes(header)),))
            with patch.object(project,"inspect_event_map",return_value=changed):
                self.assertEqual(actor_context(project,"0:0:7")[1],frozenset())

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
        with patch("ffarchitect.games.ffd.command_templates.os.replace", side_effect=OSError("test failure")):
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
        from ffarchitect.games.ffd.project import Project
        from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS

        source = self.root / "gui-assets"
        fixture(source, packets=[bytes.fromhex("32 00 78"), bytes.fromhex("32 00 02"),
                                 bytes.fromhex("21 09 01"), bytes.fromhex("21 09 00")])
        Image.new("RGBA", (256, 256), "red").save(source / "mc1_0.png")
        workspace = self.root / "gui-config" / "workspace.json"
        assessment = AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS)
        with patch("ffarchitect.games.ffd.project.assess_android", return_value=assessment):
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
                dialog.destroy()
                dialog = CommandDialog(app, 0)
                dialog.go_to_block(2)
                with patch("ffarchitect.gui.simpledialog.askstring",side_effect=["Show actor","Actors"]):
                    dialog.save_command_template()
                saved = load_templates(path)
                self.assertEqual(saved[0].context[0],"0:0:7")
                dialog.go_to_block(3)
                with patch("ffarchitect.gui.choose_label",side_effect=choose):
                    dialog.load_command_template()
                self.assertFalse(app.dirty)
                dialog.apply()
                self.assertEqual(app.events[0]["scripts"][3],bytes.fromhex("21 09 01"))
                app.undo()
                self.assertEqual(app.events[0]["scripts"][3],bytes.fromhex("21 09 00"))
                self.assertFalse(app.dirty)
            finally:
                app.destroy()
