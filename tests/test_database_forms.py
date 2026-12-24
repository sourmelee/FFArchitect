"""Database records as forms: groups, flags by name, apply, undo and the Advanced detail."""
import tempfile
import tkinter
import unittest
from pathlib import Path
from unittest.mock import patch

from ffd.services.tables import Row
from test_database_fields import boot_fixture
from test_project import fixture
from ffarchitect.games.ffd import schema_fields
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS
from ffarchitect.games.ffd.database_fields import FIELDS, Field
from ffarchitect.games.ffd.database_forms import (grouped_fields, help_text, mask_summary, short_title,
                                                  technical_note)
from ffarchitect.games.ffd.project import Project


class ModelTests(unittest.TestCase):
    def test_mask_summary(self):
        labels = ("Fire", "Ice", None, "Dark", "Holy", "Wind", "Earth")
        self.assertEqual(mask_summary(0, labels), "None")
        self.assertEqual(mask_summary(0b1011, labels), "Fire, Ice, Dark")
        self.assertEqual(mask_summary(0b100 | 1 << 12, labels), "2 unnamed")
        self.assertEqual(mask_summary(0b1111011, labels), "Fire, Ice, Dark, Holy, +2 more")

    def test_titles_notes_and_help(self):
        field = Field("Gil", 10, 4, maximum=2147483647, name="gil", meaning="gil; stealing gil takes a quarter",
                      confidence="HIGH", cite="GetGil 12")
        self.assertEqual(short_title(field), "Gil")
        self.assertEqual(technical_note(field), "+10 · HIGH")
        self.assertIn("Stored at byte 10 of the record, four bytes", help_text(field))
        self.assertIn("Source: GetGil 12", help_text(field))
        plain = Field("Starting level", 3, minimum=1, maximum=99)
        self.assertEqual(short_title(plain), "Starting level")
        self.assertEqual(technical_note(plain), "+3")
        wide = Field("x", 53, name="job_mask_high", meaning="who can equip it: bit = equip class of the job + 1 "
                     "(the third byte holds bits 16-23) (bits 16-23)")
        self.assertEqual(short_title(wide), "Who can equip it (bits 16-23)")
        self.assertEqual(short_title(Field("x", 1, meaning="weapon: element; armour: weakness")), "Weapon: element")

    def test_every_field_is_on_the_form_once(self):
        for table, fields in FIELDS.items():
            with self.subTest(table=table):
                shown = [index for _title, members in grouped_fields(table) for index, _field in members]
                self.assertEqual(sorted(shown), list(range(len(fields))))
        self.assertEqual(grouped_fields("characters")[0][0], "Character")


class FormTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source"
        fixture(self.source)
        (self.source / "boot_data.dat").write_bytes(boot_fixture())
        verifier = patch("ffarchitect.games.ffd.project.assess_android", return_value=AndroidAssessment(
            "synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS))
        verifier.start()
        self.addCleanup(verifier.stop)
        from ffarchitect.gui import App
        try:
            self.app = App()
        except tkinter.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.addCleanup(self.app.destroy)
        self.app.withdraw()
        self.app.set_project(Project(self.source))
        rows = [Row(0, "First", body=bytes(54)), Row(1, "Example", body=bytes(54))]
        patcher = patch.object(self.app.context, "rows", return_value=rows)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app.open_database()
        self.browser = self.app.database_window
        self.browser.load("magic")
        self.view = self.browser.views["magic"]

    def select(self, index):
        self.view["rows"].selection_clear(0, "end")
        self.view["rows"].selection_set(index)
        self.browser.show_row("magic")
        return self.view["form"]

    def index(self, label):
        return next(i for i, field in enumerate(FIELDS["magic"]) if field.label == label)

    def test_record_fills_the_form_and_apply_goes_through_history(self):
        form = self.select(1)
        self.assertEqual(self.view["heading"].get(), "1: Example")
        cost = self.index("MP cost")
        before = self.app.project.database_values("magic", 1)[cost]
        self.assertEqual(form._value(cost), before)
        self.assertFalse(form.has_draft())
        self.assertEqual(str(form.apply_button.cget("state")), "disabled")
        form.variables[cost].set(str(before + 3))
        self.assertTrue(form.has_draft())
        self.assertEqual(str(form.apply_button.cget("state")), "normal")
        self.assertTrue(form.apply())
        self.assertEqual(self.app.project.database_values("magic", 1)[cost], before + 3)
        self.assertFalse(self.view["form"].has_draft())
        self.assertEqual(self.view["form"]._value(cost), before + 3)
        self.app.undo()
        self.assertEqual(self.app.project.database_values("magic", 1)[cost], before)
        self.assertEqual(self.view["form"]._value(cost), before)

    def test_revert_and_refused_values(self):
        form = self.select(1)
        cost = self.index("MP cost")
        original = form.variables[cost].get()
        form.variables[cost].set("999")
        with patch("ffarchitect.games.ffd.database_forms.messagebox.showerror") as error:
            self.assertFalse(form.apply())
            error.assert_called_once()
        self.assertFalse(self.app.dirty)
        form.revert()
        self.assertEqual(form.variables[cost].get(), original)
        self.assertFalse(form.has_draft())

    def test_switching_records_with_a_draft_asks_first(self):
        form = self.select(1)
        form.variables[self.index("MP cost")].set("9")
        with patch("ffarchitect.games.ffd.database.messagebox.askyesno", return_value=False):
            self.select(0)
        self.assertEqual(form.ident, 1)
        self.assertEqual(self.view["rows"].curselection(), (1,))
        self.assertTrue(form.has_draft())
        with patch("ffarchitect.games.ffd.database.messagebox.askyesno", return_value=True):
            self.select(0)
        self.assertNotEqual(form.ident, 1)                 # record 0 of the fixture has no body to edit
        self.assertEqual(self.view["rows"].curselection(), (0,))
        self.assertFalse(form.has_draft())

    def test_inspection_only_source_shows_values_but_cannot_be_changed(self):
        self.app.project.android = AndroidAssessment("unknown", False, "Not verified", frozenset())
        form = self.select(1)
        self.assertFalse(form.writable)
        self.assertIn("inspection-only", form.message.get())
        self.assertTrue(form.variables[self.index("MP cost")].get())
        form.variables[self.index("MP cost")].set("9")
        self.assertEqual(str(form.apply_button.cget("state")), "disabled")

    def test_advanced_shows_offsets_and_the_text_view(self):
        form = self.select(1)
        self.assertTrue(form.writable)
        self.assertFalse(form.notes[0].winfo_manager())
        self.assertFalse(self.view["raw_check"].winfo_manager())
        self.app.advanced.set(True)
        self.app.toggle_advanced()
        self.assertEqual(form.notes[0].winfo_manager(), "grid")
        self.assertEqual(self.view["raw_check"].winfo_manager(), "pack")
        self.view["raw"].set(True)
        self.browser.show_raw("magic")
        self.assertEqual(self.view["text_frame"].winfo_manager(), "pack")
        self.app.advanced.set(False)
        self.app.toggle_advanced()
        self.assertFalse(self.view["text_frame"].winfo_manager())
        self.assertEqual(self.view["form_frame"].winfo_manager(), "pack")

    @unittest.skipIf(schema_fields.load_schema() is None, "FFOracle without the FFSentinel schema")
    def test_schema_choices_and_flags_are_named(self):
        form = self.select(1)
        formula = next(i for i, field in enumerate(FIELDS["magic"]) if field.name == "formula")
        self.assertEqual(form.variables[formula].get(), "0: none")
        form.variables[formula].set("2: Mind x power")
        element = next(i for i, field in enumerate(FIELDS["magic"]) if field.name == "element")
        form.variables[element].set("3")
        self.assertTrue(form.apply())
        values = self.app.project.database_values("magic", 1)
        self.assertEqual((values[formula], values[element]), (2, 3))


if __name__ == "__main__":
    unittest.main()
