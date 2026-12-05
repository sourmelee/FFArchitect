import struct
import hashlib
import tempfile
import tkinter
import unittest
from pathlib import Path
from unittest.mock import patch

from test_project import fixture
from ffd.services.tables import Row
from ffd.items.parser import decode_item_body
from ffd.abilities.parser import decode_magic_body
from ffd.monsters.parser import decode_monster_body
from ffd.jobs.parser import decode_job_body
from ffarchitect.database import DatabaseFieldsDialog
from ffarchitect.database_edits import DatabaseEdits
from ffarchitect.database_fields import FIELDS, TABLES, body_offset, field_value, patch_field
from ffarchitect.gui import App
from ffarchitect.mask_dialog import MaskDialog
from ffarchitect.project import Project
from ffarchitect.android_versions import AndroidAssessment


def boot_fixture():
    sections = [b"\0" for _ in range(16)]
    for table, (toc, size, described) in TABLES.items():
        section = bytearray(b"\x00\x02\xff\x01X")
        if described:
            section += b"\x00"
        section += bytes(size)
        sections[toc // 4] = bytes(section)
    offsets = []
    cursor = 17 * 4
    for section in sections:
        offsets.append(cursor)
        cursor += len(section)
    offsets.append(cursor)
    return struct.pack("<17I", *offsets) + b"".join(sections)


def char_fixture():
    body = bytearray(41)
    body[3] = 12
    records = b"\x00\x01\x01X" + body
    return struct.pack("<IIII", 2, 16, 16 + len(records), 16 + len(records)) + records


class DatabaseFieldTests(unittest.TestCase):
    def setUp(self):
        verifier = patch("ffarchitect.project.assess_android",
                         return_value=AndroidAssessment("synthetic-test", True, "Synthetic fixture"))
        verifier.start()
        self.addCleanup(verifier.stop)

    def test_offsets_and_fixed_width_patches(self):
        boot = boot_fixture()
        chara = char_fixture()
        self.assertEqual(field_value(chara, "characters", 0, 0), 12)
        for table in TABLES:
            off = body_offset(boot, table, 1)
            field = FIELDS[table][0]
            pos, encoded = patch_field(boot, table, 1, 0, 17)
            self.assertEqual(pos, off + field.offset)
            self.assertEqual(len(encoded), field.size)
            changed = bytearray(boot)
            changed[pos:pos + len(encoded)] = encoded
            self.assertEqual(field_value(changed, table, 1, 0), 17)
            self.assertEqual(changed[:pos], boot[:pos])
            self.assertEqual(changed[pos + len(encoded):], boot[pos + len(encoded):])
            with self.assertRaisesRegex(ValueError, "deleted slot"):
                body_offset(boot, table, 0)

    def test_invalid_inputs_are_rejected(self):
        raw = boot_fixture()
        for args in (("items", 1, 0, -1), ("items", 1, 1, 256),
                     ("items", 1, 99, 1), ("items", 5, 0, 1)):
            with self.assertRaises(ValueError):
                patch_field(raw, *args)
        with self.assertRaises(ValueError):
            body_offset(raw[:-20], "monsters", 1)

    def test_expanded_fields_match_fforacle_decoders(self):
        boot = boot_fixture()
        for table, label, value, decoder, key in (
            ("items", "Strength bonus", -12, decode_item_body, "str_bonus"),
            ("items", "Use magic ID", 42, decode_item_body, "use_magic"),
            ("magic", "Status mask", 0x1234, decode_magic_body, "status_mask"),
            ("magic", "Timed status mask", 0x80010002, decode_magic_body, "timed_mask"),
            ("items", "Use flags", 0x8123, decode_item_body, "use_flags"),
            ("items", "Equipment flags", 0x9041, decode_item_body, "item_flags"),
            ("items", "Absorbed elements", 0x81, decode_item_body, "elem_absorb"),
            ("jobs", "Job flags", 0x83, decode_job_body, "job_flags"),
            ("monsters", "Rare drop item ID", 42, decode_monster_body, "drop_rare_item"),
        ):
            index = next(i for i, field in enumerate(FIELDS[table]) if field.label == label)
            pos, encoded = patch_field(boot, table, 1, index, value)
            changed = bytearray(boot)
            changed[pos:pos + len(encoded)] = encoded
            start = body_offset(changed, table, 1)
            body = bytes(changed[start:start + TABLES[table][1]])
            self.assertEqual(decoder(body)[key], value)
            self.assertEqual(field_value(changed, table, 1, index), value)
            self.assertEqual(changed[:pos], boot[:pos])
            self.assertEqual(changed[pos + len(encoded):], boot[pos + len(encoded):])
        index = next(i for i, field in enumerate(FIELDS["items"]) if field.label == "Strength bonus")
        for value in (-129, 128):
            with self.assertRaises(ValueError):
                patch_field(boot, "items", 1, index, value)

    def test_batch_is_atomic_and_source_bound(self):
        class Project(DatabaseEdits):
            def _require_writable(self):
                pass

        with tempfile.TemporaryDirectory() as temp:
            project = Project()
            project.source = Path(temp)
            original = boot_fixture()
            (project.source / "boot_data.dat").write_bytes(original)
            project.database_edits = {}
            old = project.database_values("items", 1)
            new = dict(old)
            new[0] = 100
            new[1] = 256
            with self.assertRaises(ValueError):
                project.set_database_values("items", 1, new)
            self.assertFalse(project.database_edits)
            new[1] = 10
            project.set_database_values("items", 1, new, expected_current=old)
            self.assertEqual(project.database_values("items", 1), new)
            self.assertEqual((project.source / "boot_data.dat").read_bytes(), original)
            with self.assertRaisesRegex(ValueError, "changed since"):
                project.set_database_values("items", 1, old, expected_current=old)
            project.set_database_values("items", 1, old, expected_current=new)
            self.assertFalse(project.database_edits)
            project.set_database_values("items", 1, new)
            saved = project.database_edits["boot_data.dat"]
            project.database_edits = {}
            project.load_database_edits({"boot_data.dat": saved}, 5)
            self.assertEqual(project.database_values("items", 1), new)
            malformed = {"boot_data.dat": {"source_hash": hashlib.sha256(original).hexdigest(),
                                          "values": {"items:1:99": 2}}}
            with self.assertRaisesRegex(ValueError, "Unsupported database field"):
                project.load_database_edits(malformed, 5)
            (project.source / "boot_data.dat").write_bytes(original + b"x")
            with self.assertRaisesRegex(ValueError, "Source database changed"):
                project.effective_database_file("boot_data.dat")

    def test_project_save_reopen_and_copy_build_preserve_other_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            fixture(source)
            raw = boot_fixture()
            (source / "boot_data.dat").write_bytes(raw)
            project = Project(source)
            old = project.database_values("items", 1)
            values = dict(old)
            values[0] = 123456
            bonus = next(i for i, field in enumerate(FIELDS["items"]) if field.label == "Strength bonus")
            values[bonus] = -12
            project.set_database_values("items", 1, values)
            path = root / "project.ffarchitect"
            project.save(path)
            reopened = Project.load(path)
            self.assertEqual(reopened.database_values("items", 1), values)
            output = root / "build"
            reopened.build(output)
            result = (output / "boot_data.dat").read_bytes()
            pos, encoded = patch_field(raw, "items", 1, 0, 123456)
            self.assertEqual(result[:pos], raw[:pos])
            self.assertEqual(result[pos:pos + len(encoded)], encoded)
            bonus_pos, bonus_bytes = patch_field(raw, "items", 1, bonus, -12)
            expected = bytearray(raw)
            expected[pos:pos + len(encoded)] = encoded
            expected[bonus_pos:bonus_pos + len(bonus_bytes)] = bonus_bytes
            self.assertEqual(result, expected)
            self.assertEqual((source / "boot_data.dat").read_bytes(), raw)
            (source / "boot_data.dat").write_bytes(raw + b"x")
            with self.assertRaisesRegex(ValueError, "Source database changed"):
                Project.load(path)
            with self.assertRaisesRegex(ValueError, "Source database changed"):
                reopened.build(root / "failed")
            self.assertFalse((root / "failed").exists())

    def test_database_form_apply_undo_and_redo(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            fixture(source)
            (source / "boot_data.dat").write_bytes(boot_fixture())
            try:
                app = App()
            except tkinter.TclError as exc:
                self.skipTest(f"Tk display unavailable: {exc}")
            try:
                app.withdraw()
                app.set_project(Project(source))
                row = Row(1, "Example", body=bytes(54))
                with patch.object(app.context, "rows", return_value=[row]):
                    app.open_database()
                    browser = app.database_window
                    browser.load("items")
                    view = browser.views["items"]
                    view["rows"].selection_set(0)
                    browser.edit_fields("items")
                    dialog = next(w for w in browser.winfo_children() if isinstance(w, DatabaseFieldsDialog))
                    dialog.values[0].set("123")
                    dialog.apply()
                    self.assertTrue(app.dirty)
                    self.assertEqual(app.project.database_values("items", 1)[0], 123)
                    self.assertIn("Price: 123", view["text"].get("1.0", "end"))
                    app.undo()
                    self.assertFalse(app.dirty)
                    self.assertEqual(app.project.database_values("items", 1)[0], 0)
                    app.redo()
                    self.assertEqual(app.project.database_values("items", 1)[0], 123)
                    browser.edit_fields("items")
                    dialog = next(w for w in browser.winfo_children() if isinstance(w, DatabaseFieldsDialog))
                    dialog.values[0].set("50")
                    app.project = Project(source)
                    with patch("ffarchitect.database.messagebox.showerror") as error:
                        dialog.apply()
                    error.assert_called_once()
                    self.assertIn("Project changed", error.call_args.args[1])
                    self.assertEqual(app.project.database_values("items", 1)[0], 0)
            finally:
                app.update_idletasks()
                app.destroy()

    def test_database_form_named_reference_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            fixture(source)
            (source / "boot_data.dat").write_bytes(boot_fixture())
            try:
                app = App()
            except tkinter.TclError as exc:
                self.skipTest(f"Tk display unavailable: {exc}")
            try:
                app.withdraw()
                app.set_project(Project(source))
                rows = {"monsters": [Row(1, "Monster", body=bytes(64))],
                        "items": [Row(5, "Potion")]}
                with patch.object(app.context, "rows", side_effect=lambda key: rows[key]):
                    app.open_database()
                    browser = app.database_window
                    browser.load("monsters")
                    browser.views["monsters"]["rows"].selection_set(0)
                    browser.edit_fields("monsters")
                    dialog = next(w for w in browser.winfo_children() if isinstance(w, DatabaseFieldsDialog))
                    index = next(i for i, f in enumerate(FIELDS["monsters"]) if f.label == "Common drop item ID")
                    self.assertEqual(dialog.choices[index]["5: Potion"], 5)
                    dialog.values[index].set("5: Potion")
                    dialog.apply()
                    self.assertEqual(app.project.database_values("monsters", 1)[index], 5)
                    self.assertIn(("items", 5), browser.views["monsters"]["targets"])
                    app.undo()
                    self.assertEqual(app.project.database_values("monsters", 1)[index], 0)
                    self.assertNotIn(("items", 5), browser.views["monsters"]["targets"])
            finally:
                app.update_idletasks()
                app.destroy()

    def test_magic_mask_picker_applies_and_preserves_unlisted_status_bit(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            fixture(source)
            raw = bytearray(boot_fixture())
            start = body_offset(raw, "magic", 1)
            raw[start + 33:start + 35] = b"\x80\x00"
            (source / "boot_data.dat").write_bytes(raw)
            try:
                app = App()
            except tkinter.TclError as exc:
                self.skipTest(f"Tk display unavailable: {exc}")
            try:
                app.withdraw()
                app.set_project(Project(source))
                row = Row(1, "Example", body=bytes(54))
                with patch.object(app.context, "rows", return_value=[row]):
                    app.open_database()
                    browser = app.database_window
                    browser.load("magic")
                    browser.views["magic"]["rows"].selection_set(0)
                    browser.edit_fields("magic")
                    dialog = next(w for w in browser.winfo_children() if isinstance(w, DatabaseFieldsDialog))
                    index = next(i for i, f in enumerate(FIELDS["magic"]) if f.label == "Status mask")
                    field = FIELDS["magic"][index]
                    picker = MaskDialog(dialog, dialog.values[index], field.bit_labels, 16)
                    picker.flags[6].set(True)
                    picker.apply()
                    timed = next(i for i, f in enumerate(FIELDS["magic"]) if f.label == "Timed status mask")
                    dialog.values[timed].set(str(0x80004000))
                    field = FIELDS["magic"][timed]
                    picker = MaskDialog(dialog, dialog.values[timed], field.bit_labels, 32)
                    self.assertNotIn(14, picker.flags)
                    picker.flags[1].set(True)
                    picker.apply()
                    dialog.apply()
                    self.assertEqual(app.project.database_values("magic", 1)[index], 0x8040)
                    self.assertEqual(app.project.database_values("magic", 1)[timed], 0x80004002)
                    app.undo()
                    self.assertEqual(app.project.database_values("magic", 1)[index], 0x8000)
            finally:
                app.update_idletasks()
                app.destroy()

    def test_job_innate_ability_none_and_named_selection(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            fixture(source)
            (source / "boot_data.dat").write_bytes(boot_fixture())
            try:
                app = App()
            except tkinter.TclError as exc:
                self.skipTest(f"Tk display unavailable: {exc}")
            try:
                app.withdraw()
                app.set_project(Project(source))
                rows = {"jobs": [Row(1, "Job", body=bytes(126))],
                        "abilities": [Row(0, "Unused"), Row(5, "Ability")]}
                with patch.object(app.context, "rows", side_effect=lambda key: rows[key]):
                    app.open_database()
                    browser = app.database_window
                    browser.load("jobs")
                    browser.views["jobs"]["rows"].selection_set(0)
                    browser.edit_fields("jobs")
                    dialog = next(w for w in browser.winfo_children() if isinstance(w, DatabaseFieldsDialog))
                    index = next(i for i, f in enumerate(FIELDS["jobs"]) if f.label.startswith("Innate ability 1"))
                    self.assertEqual(dialog.values[index].get(), "0: None")
                    dialog.values[index].set("5: Ability")
                    dialog.apply()
                    self.assertEqual(app.project.database_values("jobs", 1)[index], 5)
                    app.undo()
                    self.assertEqual(app.project.database_values("jobs", 1)[index], 0)
            finally:
                app.update_idletasks()
                app.destroy()


if __name__ == "__main__":
    unittest.main()
