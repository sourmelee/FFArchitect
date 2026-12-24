"""Command picker: which commands may take the place of a block, and the write gate behind it."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
from ffarchitect.games.ffd.command_palette import ENTRIES, PLAYER_EVENT_ID, is_replacement, validate_stored
from ffarchitect.games.ffd.command_picker import matching_entries
from ffarchitect.games.ffd.event_commands import (command_fields, has_no_operands, indirect_operands,
                                                  operand_layout)
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.validation import command_findings

WAIT, END = bytes.fromhex("32 00 1e"), b"\x57"


class PaletteTests(unittest.TestCase):
    def test_every_entry_is_a_readable_command_with_constant_operands(self):
        self.assertEqual(len({entry.title for entry in ENTRIES}), len(ENTRIES))
        for entry in ENTRIES:
            for length in (6, 12, 37) if entry.steps else (len(entry.packet),):
                with self.subTest(entry=entry.title, length=length):
                    packet = entry.start(length, block=4, actor=7)
                    self.assertEqual(len(packet), length)
                    self.assertIsNotNone(operand_layout(packet))
                    self.assertTrue(command_fields(packet) or has_no_operands(packet)
                                    or packet == b"\x16\x01")            # its one value is fixed
                    self.assertEqual(indirect_operands(packet), ())
                    self.assertTrue(set(entry.ask) <= {field.name for field in command_fields(packet)})
                    self.assertTrue(is_replacement(bytes(length), packet))
                    self.assertEqual(command_findings(packet), ())       # no entry starts with a known hazard
                    self.assertTrue(entry.hint)
                    for field in command_fields(packet):
                        self.assertTrue(field.minimum <= field.read(packet) <= field.maximum, field.name)

    def test_defaults_come_from_the_place_of_the_block(self):
        by_title = {entry.title: entry for entry in ENTRIES}
        self.assertEqual(by_title["Do nothing (go on with the next block)"].start(3, 7), bytes.fromhex("3f 00 08"))
        self.assertEqual(by_title["Show or hide actor"].start(3), bytes([0x21, PLAYER_EVENT_ID, 1]))
        self.assertEqual(by_title["Move actor"].start(8, actor=3), bytes.fromhex("68 03 04 00 03 0b 0b 0b"))
        with self.assertRaises(ValueError):
            by_title["Wait"].shape(4)

    def test_only_palette_forms_with_valid_operands_are_replacements(self):
        self.assertTrue(is_replacement(WAIT, bytes.fromhex("21 05 00")))
        for bad in ("21 05 02", "32 00", "57 00 00", "99 00 00", "1b 01 05"):
            self.assertFalse(is_replacement(WAIT, bytes.fromhex(bad)), bad)
        self.assertFalse(is_replacement(bytes(26), bytes([0x3d]) + bytes(25)))       # If is not offered
        validate_stored(b"\x99\x01", b"\x99\x01")                                  # unchanged unknown command
        with self.assertRaises(ValueError):
            validate_stored(b"\x99\x01", b"\x99\x02")

    def test_search_and_sizes(self):
        groups = dict(matching_entries(3))
        self.assertIn("Wait", [entry.title for entry in groups["Wait"]])
        self.assertTrue(all(entry.fits(3) for found in groups.values() for entry in found))
        self.assertEqual([entry.title for _group, found in matching_entries(3, "nothing") for entry in found],
                         ["Do nothing (go on with the next block)"])
        self.assertEqual(sum(len(found) for _group, found in matching_entries(3, every=True)), len(ENTRIES))
        self.assertEqual([entry.title for _group, found in matching_entries(26) for entry in found], ["Move actor"])
        self.assertEqual(matching_entries(57), [])


class GateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source"
        fixture(self.source, packets=[WAIT, bytes.fromhex("04 01 00 02 00 01 00 01"), END])
        verifier = patch("ffarchitect.games.ffd.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.project = Project(self.source)
        self.key = next(iter(self.project.maps))

    def test_replacement_needs_the_flag_and_a_valid_destination(self):
        show = bytes.fromhex("21 05 01")
        with self.assertRaises(ValueError):
            self.project.set_command(self.key, 0, 0, show)
        for bad in ("3f 00 00", "3f 00 04"):                    # its own block; past the end
            with self.assertRaises(ValueError):
                self.project.set_command(self.key, 0, 0, bytes.fromhex(bad), replace=True)
        with self.assertRaises(ValueError):
            self.project.set_command(self.key, 0, 0, bytes.fromhex("21 05 01 00"), replace=True)
        self.assertEqual(self.project.edits, {})
        self.project.set_command(self.key, 0, 0, show, replace=True)
        # Its operands are then ordinary edits; another command needs the flag again.
        self.project.set_command(self.key, 0, 0, bytes.fromhex("21 05 00"))
        with self.assertRaises(ValueError):
            self.project.set_command(self.key, 0, 0, bytes.fromhex("24 05 00"))
        self.project.set_command(self.key, 0, 0, WAIT)
        self.assertEqual(self.project.edits, {})

    def test_same_opcode_in_another_mode_also_needs_the_flag(self):
        direct = bytes.fromhex("04 00 00 02 00 01 00 01")
        with self.assertRaises(ValueError):
            self.project.set_command(self.key, 0, 1, direct)
        self.project.set_command(self.key, 0, 1, direct, replace=True)

    def test_build_changes_only_the_block(self):
        self.project.set_command(self.key, 0, 0, bytes.fromhex("21 7d 00"), replace=True)
        target = self.source.parent / "build"
        self.project.build(target)
        old, new = ((folder / "mpk0_0.dat").read_bytes() for folder in (self.source, target))
        self.assertEqual(len(old), len(new))
        self.assertEqual(sum(a != b for a, b in zip(old, new)), 3)
        self.assertEqual((self.source / "mpkh0.dat").read_bytes(), (target / "mpkh0.dat").read_bytes())


class PickerTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.root.withdraw()

    def test_picker_offers_what_fits_and_explains_the_rest(self):
        from ffarchitect.games.ffd.command_picker import CommandPicker
        dialog = CommandPicker(self.root, 3)
        titles = {entry.title: item for item, entry in dialog.entries.items()}
        self.assertIn("Wait", titles)
        self.assertNotIn("Show message", titles)
        dialog.every.set(True)
        dialog.fill()
        titles = {entry.title: item for item, entry in dialog.entries.items()}
        dialog.tree.selection_set(titles["Show message"])
        dialog.show_detail()
        self.assertIn("It has 8 bytes and this block 3 bytes", dialog.detail.get())
        self.assertIn("for FFSeraph, not for the original game", dialog.detail.get())
        dialog.query.set("collision")
        dialog.focus_tree()
        dialog.accept()
        self.assertEqual(dialog.result.title, "Change actor collision")
        self.assertFalse(dialog.winfo_exists())


if __name__ == "__main__":
    unittest.main()
