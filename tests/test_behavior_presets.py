"""Built-in behavior recipes must never fabricate or resize native packets."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from PIL import Image
from ffarchitect.games.ffd.behavior_presets import BUILTIN_BEHAVIORS, compatible_behaviors
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.command_templates import actor_context


class BehaviorPresetTests(unittest.TestCase):
    def test_gate_and_fade_recipes_preserve_layout(self):
        context = ("0:0:7", "a"*64, "b"*64)
        actors = frozenset({9,12})
        packets = tuple(bytes.fromhex(raw) for raw in
            ("2a 01 02 01 02 03 04 00 05 00", "21 09 01", "24 0c 01",
             "32 00 02", "2a 00 03 01 02 03 04 00 05 00"))
        choices = compatible_behaviors(packets,context=context,actors=actors)
        self.assertEqual(len(choices),1)
        preset, entry = choices[0]
        self.assertEqual(preset.name,"Reveal passage with fade")
        result = entry.replacements(packets,context=context,actors=actors)
        self.assertEqual(result,tuple(bytes.fromhex(raw) for raw in
            ("2a 00 02 00 00 00 ff 00 3c 01","21 09 00","24 09 00",
             "32 00 1e","2a 01 03 00 00 00 ff 00 3c 01")))
        self.assertEqual(compatible_behaviors(packets,context=context,actors={9}),())
        self.assertEqual(compatible_behaviors(packets[:-1],context=context,actors=actors),())
        self.assertEqual(compatible_behaviors((b"\x66",)+packets[1:],context=context,actors=actors),())
        choices = compatible_behaviors(packets[1:],context=context,actors=actors)
        self.assertEqual([p.name for p,_ in choices],["Open gate (tile actor)","Close gate (tile actor)"])
        self.assertEqual(choices[1][1].replacements(packets[1:3],context=context,actors=actors),
                         (bytes.fromhex("21 09 01"),bytes.fromhex("24 09 01")))

    def test_other_recipes_and_refused_invalid_layout(self):
        context = ("0:0:7", "a"*64, "b"*64)
        packets = (bytes.fromhex("2b 00 00 00 01"),bytes.fromhex("32 00 01"))
        choices = compatible_behaviors(packets)
        self.assertEqual(len(choices),1)
        self.assertEqual(choices[0][1].replacements(packets),
                         (bytes.fromhex("2b ff ff ff 0f"),bytes.fromhex("32 00 1e")))
        offsets = (bytes.fromhex("22 09 ff ff"),bytes.fromhex("23 09 00 0a"))
        choices = compatible_behaviors(offsets,context=context,actors={9})
        self.assertEqual(choices[0][1].replacements(offsets,context=context,actors={9}),
                         (bytes.fromhex("22 09 00 00"),bytes.fromhex("23 09 00 00")))
        self.assertFalse(compatible_behaviors((b"\x21\x09",bytes.fromhex("24 09 01")),context=context,actors={9}))
        self.assertEqual(len(BUILTIN_BEHAVIORS),5)

    def test_gui_quick_behavior_review_and_undo(self):
        import tkinter as tk
        from ffarchitect.gui import App, CommandDialog
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/"assets"
            packets = [bytes.fromhex("21 09 01"),bytes.fromhex("24 09 01")]
            original = fixture(source,packets=packets)
            Image.new("RGBA",(256,256),"red").save(source/"mc1_0.png")
            assessment = AndroidAssessment("synthetic-test",True,"Synthetic fixture",CORE_OPERATIONS)
            with patch("ffarchitect.games.ffd.project.assess_android",return_value=assessment):
                try:
                    app = App(workspace_path=root/"config"/"workspace.json")
                except tk.TclError as exc:
                    self.skipTest(str(exc))
                try:
                    app.withdraw()
                    app.set_project(Project(source))
                    app.maps.selection_set(0)
                    app.select_map()
                    dialog = CommandDialog(app,0)
                    dialog.go_to_block(0)
                    choose = lambda parent,title,choices: next(iter(choices))
                    with patch("ffarchitect.core.pickers.choose_label",side_effect=choose), patch.object(dialog,"edit_sequence_parameters",return_value={}), patch.object(dialog,"confirm_sequence_changes",return_value=False):
                        dialog.apply_builtin_behavior()
                    self.assertFalse(app.dirty)
                    with patch("ffarchitect.core.pickers.choose_label",side_effect=choose), patch.object(dialog,"edit_sequence_parameters",return_value={}), patch.object(dialog,"confirm_sequence_changes",return_value=True):
                        dialog.apply_builtin_behavior()
                    self.assertEqual(app.events[0]["scripts"],[bytes.fromhex("21 09 00"),bytes.fromhex("24 09 00")])
                    self.assertEqual(len(app.undo_stack),1)
                    app.undo()
                    self.assertEqual(app.events[0]["scripts"],packets)
                    self.assertFalse(app.dirty)
                    self.assertEqual((source/"mpk0_0.dat").read_bytes(),original)
                finally:
                    app.destroy()
