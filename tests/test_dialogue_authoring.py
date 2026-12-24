import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ffarchitect.games.ffd.dialogue_authoring import DialogueDraft, EMPTY, SUFFIX
from ffarchitect.games.ffd.messages import append_story_record, message_slots


class DialogueAuthoringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / "source"
        self.source.mkdir()
        _, self.raw = append_story_record(b"\x00\x00tail", EMPTY)
        self.original = self.source / "msg0.msd"
        self.original.write_bytes(self.raw)
        self.draft = DialogueDraft(self.source, 0)

    def test_create_duplicate_edit_and_history(self):
        record = list(EMPTY)
        record[2:4] = ["A new quest awaits.", "Guide"]
        self.assertEqual(self.draft.add(record), 1)
        self.assertEqual(self.draft.duplicate(0), 2)
        self.draft.replace(1, EMPTY)
        self.draft.undo()
        self.assertEqual(self.draft.records[1], tuple(record))
        self.draft.redo()
        self.assertEqual(self.draft.records[1], EMPTY)
        self.draft.remove_last()
        self.assertEqual(len(self.draft.records), 1)
        self.draft.undo()
        self.assertEqual(len(self.draft.records), 2)
        self.assertEqual(self.original.read_bytes(), self.raw)

    def test_save_reload_and_source_mismatch(self):
        self.draft.add()
        path = self.root / ("draft" + SUFFIX)
        self.draft.save(path)
        self.assertFalse(self.draft.dirty)
        loaded = DialogueDraft.load(self.source, path)
        self.assertEqual(loaded.records, self.draft.records)
        self.assertFalse(loaded.dirty)
        self.assertNotIn(str(self.source), path.read_text())
        with self.assertRaises(FileExistsError):
            self.draft.save(path)
        self.original.write_bytes(self.raw + b"changed")
        with self.assertRaises(ValueError):
            DialogueDraft.load(self.source, path)

    def test_export_preserves_original_and_is_explicitly_experimental(self):
        self.draft.add()
        self.draft.duplicate(0)
        dest = self.root / "output"
        assessment = SimpleNamespace(writable=True, operations={"existing_english_messages"},
                                     release_id="synthetic")
        with patch("ffarchitect.games.ffd.dialogue_authoring.assess_android", return_value=assessment):
            report = self.draft.export(dest)
            with self.assertRaises(ValueError):
                self.draft.export(dest)
        output = (dest / "msg0.msd").read_bytes()
        self.assertEqual(len(message_slots(output)), 3)
        self.assertEqual(output[2:len(self.raw)-4], self.raw[2:-4])
        self.assertTrue(output.endswith(b"tail"))
        self.assertEqual(self.original.read_bytes(), self.raw)
        self.assertEqual(report["appended_ids"], [1, 2])
        self.assertFalse(report["ffdeus_verified"])
        self.assertFalse(report["ffseraph_verified"])
        self.assertEqual(report, json.loads((dest / "experimental-dialogue-report.json").read_text()))

    def test_reject_invalid_slots_unsafe_output_and_unauthorized_export(self):
        with self.assertRaises(ValueError):
            self.draft.add(["wrong"])
        with self.assertRaises(ValueError):
            self.draft.add(["\x00"] * 12)
        self.draft.add()
        with self.assertRaises(ValueError):
            self.draft.save(self.source / ("draft" + SUFFIX))
        with self.assertRaises(ValueError):
            self.draft.export(self.source / "output")
        with patch("ffarchitect.games.ffd.dialogue_authoring.assess_android",
                   return_value=SimpleNamespace(writable=False, operations=set())):
            with self.assertRaises(ValueError):
                self.draft.export(self.root / "output")
        self.assertFalse((self.root / "output").exists())

    def test_ambiguous_source_alias_rejected(self):
        (self.source / "msg0.dat").write_bytes(self.raw)
        with self.assertRaises(ValueError):
            DialogueDraft(self.source, 0)


class DialogueAuthoringGuiTests(unittest.TestCase):
    def test_new_apply_duplicate_and_undo(self):
        import tkinter as tk
        from ffarchitect.games.ffd.dialogue_gui import DialogueAuthoring
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)
            (source / "msg0.msd").write_bytes(b"\x00\x00")
            window = DialogueAuthoring(app, DialogueDraft(source, 0))
            try:
                window.new()
                text, speaker = window.editors[1]
                text.insert("1.0", "Welcome!")
                speaker.insert(0, "Guide")
                self.assertTrue(window.has_form_draft())
                window.apply()
                self.assertFalse(window.has_form_draft())
                self.assertEqual(window.draft.records[0][2:4], ("Welcome!", "Guide"))
                window.duplicate()
                self.assertEqual(len(window.draft.records), 2)
                window.undo()
                self.assertEqual(len(window.draft.records), 1)
            finally:
                window.destroy()
