"""Regression coverage for reusable fixed-layout command sequences."""
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd.command_sequences import (
    CommandSequence, encode, decode, sequence_path, load_sequences, save_sequences,
)
from ffarchitect.games.ffd.command_templates import actor_context
from ffarchitect.games.ffd.project import Project, digest
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS


class CommandSequenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.packets = tuple(bytes.fromhex(raw) for raw in
            ("21 09 01", "32 00 1e", "21 09 00", "32 00 02", "ee 00"))
        raw = bytearray(fixture(self.source, packets=list(self.packets)))
        event_start = int.from_bytes(raw[:4], "big") + 4
        second = bytearray(raw[event_start+1:event_start+64])
        second[1] = 12
        raw[event_start] = 2
        raw.extend(second + bytes(2))
        self.original = bytes(raw)
        (self.source/"mpk0_0.dat").write_bytes(self.original)
        index = (self.source/"mpkh0.dat").read_bytes()
        (self.source/"mpkh0.dat").write_bytes(index[:-2]+len(raw).to_bytes(2,"big"))
        Image.new("RGBA", (256,256), "red").save(self.source/"mc1_0.png")
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
            return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.project = Project(self.source)
        self.key = "0:0:7"
        self.context, self.actors = actor_context(self.project,self.key)
        self.workspace = self.root/"config"/"workspace.json"
        self.path = sequence_path(self.workspace,self.source)
        self.entry = CommandSequence.capture("Reveal", "Actors", self.packets[:2],
                                             context=self.context, actors=self.actors)

    def test_sequence_roundtrip_and_strict_compatibility(self):
        self.assertEqual(self.entry.replacements(self.packets[2:4],
            context=self.context, actors=self.actors), self.packets[:2])
        for packets in (self.packets[2:3], self.packets[3:5], self.packets[:3]):
            with self.assertRaises(ValueError):
                self.entry.replacements(packets,context=self.context,actors=self.actors)
        with self.assertRaises(ValueError):
            self.entry.replacements(self.packets[2:4],context=("0:0:8",*self.context[1:]),actors=self.actors)
        with self.assertRaises(ValueError):
            self.entry.replacements(self.packets[2:4],context=self.context,actors=())
        for packets in ((self.packets[0],), self.packets[3:], (self.packets[1],)*33):
            with self.assertRaises(ValueError):
                CommandSequence.capture("Invalid","Test",packets,context=self.context,actors=self.actors)
        generic = CommandSequence.capture("Pause","Timing",(self.packets[1],self.packets[3]))
        self.assertEqual(generic.replacements((self.packets[3],self.packets[1])),
                         (self.packets[1],self.packets[3]))
        self.assertEqual(decode(encode(self.entry)),self.entry)
        save_sequences(self.path,(self.entry,generic),expected=())
        self.assertEqual(load_sequences(self.path),(self.entry,generic))
        raw = self.path.read_bytes()
        with self.assertRaises(ValueError):
            save_sequences(self.path,(),expected=())
        with self.assertRaises(ValueError):
            save_sequences(self.path,(self.entry,replace(self.entry,name="reveal")),expected=(self.entry,generic))
        with patch("ffarchitect.games.ffd.command_sequences.os.replace",side_effect=OSError("test failure")):
            with self.assertRaises(OSError):
                save_sequences(self.path,(),expected=(self.entry,generic))
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(list(self.path.parent.glob(".command-sequences-*.tmp")),[])
        bad = encode(self.entry)
        bad["steps"][1]["name"] = "Step 1"
        with self.assertRaises(ValueError):
            decode(bad)
        with self.assertRaises(ValueError):
            sequence_path(self.source/"workspace.json",self.source)

    def test_temporary_parameters_and_grouped_actor_substitution(self):
        self.assertEqual(self.actors, frozenset({9,12}))
        entry = CommandSequence.capture("Gate","Actors",
            (self.packets[0],self.packets[1],self.packets[2]),
            context=self.context,actors=self.actors)
        saved = encode(entry)
        overrides = entry.actor_substitution(9,12,actors=self.actors)
        self.assertEqual(overrides,{0:{"Actor event ID":12},2:{"Actor event ID":12}})
        overrides[1] = {"Frames":90}
        expected = tuple(bytes.fromhex(raw) for raw in ("21 0c 01","32 00 5a","21 0c 00"))
        self.assertEqual(entry.replacements(self.packets[:3],context=self.context,
                         actors=self.actors,overrides=overrides),expected)
        self.assertEqual(encode(entry),saved)
        for invalid in ({-1:{"Frames":1}},{True:{"Frames":1}},{3:{}},
                        {1:{"Frames":-1}},{1:{"Frames":True}},{1:{"Frames":32768}},
                        {0:{"Actor event ID":255}},{0:{"Actor event ID":11}},
                        {0:{"Visibility":2}},{0:{"Unknown":1}},{1:None}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                entry.replacements(self.packets[:3],context=self.context,
                                   actors=self.actors,overrides=invalid)
        for old,new in ((9,255),(11,12),(12,9),(True,12)):
            with self.assertRaises(ValueError):
                entry.actor_substitution(old,new,actors=self.actors)
        with self.assertRaises(ValueError):
            entry.replacements(self.packets[:3],context=("0:0:8",*self.context[1:]),
                               actors=self.actors,overrides=overrides)

    def test_atomic_batch_refuses_partial_changes_and_stale_history(self):
        opts = dict(expected_hash=self.context[1],expected_index_hash=self.context[2])
        changes = [(2,self.packets[0],self.packets[2]),(3,self.packets[1],self.packets[3])]
        for bad in ((3,b"\xee\x00\x00",self.packets[3]),
                    (3,self.packets[1],b"bad"),(2,self.packets[0],self.packets[2]),
                    (99,self.packets[1],None)):
            with self.assertRaises(ValueError):
                self.project.set_commands(self.key,0,[changes[0],bad],**opts)
            self.assertEqual(self.project.edits,{})
        applied = self.project.set_commands(self.key,0,changes,**opts)
        self.assertEqual(applied,[(2,self.packets[2],self.packets[0]),(3,self.packets[3],self.packets[1])])
        before = dict(self.project.edits[self.key]["commands"])
        with self.assertRaises(ValueError):
            self.project.set_commands(self.key,0,[(2,self.packets[2],self.packets[0]),
                (3,self.packets[3],b"stale")],**opts)
        self.assertEqual(self.project.edits[self.key]["commands"],before)
        self.project.set_commands(self.key,0,[(i,old,new) for i,old,new in applied],**opts)
        self.assertEqual(self.project.edits,{})
        self.assertEqual((self.source/"mpk0_0.dat").read_bytes(),self.original)

    def test_gui_save_review_cancel_apply_and_undo(self):
        import tkinter as tk
        from ffarchitect.gui import App, CommandDialog
        try:
            app = App(workspace_path=self.workspace)
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            app.withdraw()
            app.set_project(self.project)
            app.maps.selection_set(0)
            app.select_map()
            dialog = CommandDialog(app,0)
            dialog.go_to_block(0)
            with patch("ffarchitect.gui.simpledialog.askinteger",return_value=2), \
                 patch("ffarchitect.gui.simpledialog.askstring",side_effect=["Reveal","Actors"]):
                dialog.save_command_sequence()
            self.assertEqual(load_sequences(self.path),(self.entry,))
            self.assertFalse(app.dirty)
            dialog.go_to_block(2)
            choose = lambda parent,title,choices: next(iter(choices))
            with patch("ffarchitect.gui.choose_label",side_effect=choose), \
                 patch.object(dialog,"edit_sequence_parameters",return_value=None), \
                 patch.object(dialog,"confirm_sequence_changes") as review:
                dialog.apply_command_sequence()
                review.assert_not_called()
            self.assertFalse(app.dirty)
            overrides = {0:{"Actor event ID":12},1:{"Frames":90}}
            with patch("ffarchitect.gui.choose_label",side_effect=choose), \
                 patch.object(dialog,"edit_sequence_parameters",return_value=overrides), \
                 patch.object(dialog,"confirm_sequence_changes",return_value=False):
                dialog.apply_command_sequence()
            self.assertFalse(app.dirty)
            self.assertFalse(app.undo_stack)
            with patch("ffarchitect.gui.choose_label",side_effect=choose), \
                 patch.object(dialog,"edit_sequence_parameters",return_value=overrides), \
                 patch.object(dialog,"confirm_sequence_changes",return_value=True) as review:
                dialog.apply_command_sequence()
                review.assert_called_once()
                self.assertIn("Actor event ID: 9 → 12", "\n".join(review.call_args.args[1]))
                self.assertIn("Frames: 2 → 90", "\n".join(review.call_args.args[1]))
            expected = (bytes.fromhex("21 0c 01"),bytes.fromhex("32 00 5a"))
            self.assertEqual(tuple(app.events[0]["scripts"][2:4]),expected)
            self.assertEqual(load_sequences(self.path),(self.entry,))
            self.assertEqual(len(app.undo_stack),1)
            app.undo()
            self.assertEqual(tuple(app.events[0]["scripts"]),self.packets)
            self.assertFalse(app.dirty)
            app.redo()
            self.assertEqual(tuple(app.events[0]["scripts"][2:4]),expected)
            self.assertEqual((self.source/"mpk0_0.dat").read_bytes(),self.original)
            with patch("ffarchitect.gui.choose_label",side_effect=choose), \
                 patch("ffarchitect.gui.messagebox.askyesno",return_value=True):
                dialog.delete_command_sequence()
            self.assertEqual(load_sequences(self.path),())
        finally:
            app.destroy()
