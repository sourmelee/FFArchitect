"""Names, descriptions and new records of the database: the files, the project, the window and the compare view."""
import json
import struct
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from test_project import fixture
from ffarchitect.games.ffd import comparison as C
from ffarchitect.games.ffd.android_versions import CHARACTER_OPERATION, CORE_OPERATIONS, AndroidAssessment
from ffarchitect.games.ffd.database_fields import FIELDS, TABLES, record_offsets
from ffarchitect.games.ffd.project import Project
from ffarchitect.games.ffd.record_files import (TEXTS, append_records, english, has_name, read_texts, section_offsets,
                                                with_monster_scripts, with_texts)

COUNT = 4                                # records of every table; the last one of items and magic has no name
KEY = "0:0:7"
MONSTER_HP = next(i for i, field in enumerate(FIELDS["monsters"]) if field.offset == 2)
PRICE = next(i for i, field in enumerate(FIELDS["items"]) if field.offset == 1)
DROP = next(i for i, field in enumerate(FIELDS["monsters"]) if field.offset == 48)


def sections(parts, tail=b""):
    """The common start of ``boot_data.dat`` and ``system_message.msd`` with these sections."""
    offsets, at = [], 4 * (len(parts) + 2)
    for part in parts:
        offsets.append(at)
        at += len(part)
    return struct.pack(f"<{len(parts) + 2}I", len(parts), *offsets, at) + b"".join(parts)


def boot_file():
    parts = [bytes([number]) * 3 for number in range(15)]
    for table, (header, size, described) in TABLES.items():
        section = COUNT.to_bytes(2, "big")
        for ident in range(COUNT):
            section += b"\x02n" + bytes([48 + ident]) + (b"\x01d" if described else b"")
            section += bytes(size) if ident != 1 else bytes([0, 0, 0, 0, 10]) + bytes(size - 5)
        parts[header // 4 - 1] = section
    return sections(parts)


def text(value):
    raw = value.encode()
    return len(raw).to_bytes(2, "big") + raw + b"\0"


def text_file():
    parts = [b"xx"] * 15
    for table, (number, texts) in TEXTS.items():
        section = (1 if table == "characters" else COUNT).to_bytes(2, "big")
        for ident in range(1 if table == "characters" else COUNT):
            for language in ("ja", "en", "fr", "zh", "tw", "ko"):
                nameless = ident == 0 or ident == 3 and table in ("items", "magic")
                section += text("" if nameless and ident else f"{language} {table} {ident}" if ident else "-")
                if texts == 2:
                    section += text("" if nameless else f"{language} about {ident}")
        parts[number - 1] = section + (b"old" if table == "items" else b"")
    return sections(parts)


def script_file():
    """Four monster scripts, one at 1000, and a second bank."""
    def bank(scripts):
        offsets, body = [], b""
        for ident in range(1025):
            offsets.append(4100 + len(body))
            body += scripts.get(ident, b"")
        return struct.pack(">1025I", *offsets) + body
    script = lambda mark: b"\xff\xff" * 4 + bytes([mark]) * 3
    one, two = bank({**{i: script(i) for i in range(COUNT)}, 1000: script(100)}), bank({5: script(5)})
    return struct.pack("<4I", 2, 16, 16 + len(one), 16 + len(one) + len(two)) + one + two


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = patch("ffarchitect.games.ffd.project.assess_android", return_value=AndroidAssessment(
            "synthetic-test", True, "Synthetic fixture", CORE_OPERATIONS | {CHARACTER_OPERATION}))
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = self.root / "source"
        fixture(self.source)
        for name, data in (("boot_data.dat", boot_file()), ("system_message.msd", text_file()), ("bsc.dat", script_file()),
                           ("chara_set.dat", struct.pack("<IIII", 2, 16, 61, 61) + b"\0\1\1X" + bytes([0, 0, 0, 5]) + bytes(37))):
            (self.source / name).write_bytes(data)
        Image.new("RGBA", (256, 256), "red").save(self.source / "mc1_0.png")
        self.project = Project(self.source)


class FileTests(unittest.TestCase):
    def test_records_go_after_the_last_one(self):
        data = boot_file()
        made = append_records(data, "monsters", (1, 3))
        before, after = record_offsets(data, "monsters"), record_offsets(made, "monsters")
        self.assertEqual(sorted(after), [0, 1, 2, 3, 4, 5])
        self.assertEqual([made[after[i]:after[i] + 64] for i in (4, 5)], [data[before[i]:before[i] + 64] for i in (1, 3)])
        self.assertEqual(made[after[4] - 3:after[4]], b"\x02n1")
        old, new = section_offsets(data), section_offsets(made)
        for number in range(1, 16):
            if number != TABLES["monsters"][0] // 4:
                self.assertEqual(made[new[number]:new[number + 1]], data[old[number]:old[number + 1]])
        with self.assertRaisesRegex(ValueError, "no record 9"):
            append_records(data, "abilities", (9,))

    def test_texts_keep_what_is_not_theirs(self):
        data = text_file()
        for table in TEXTS:
            self.assertEqual(with_texts(data, table, read_texts(data, table)), data)
        self.assertEqual(english(read_texts(data, "items")[1]), ("en items 1", "en about 1"))
        self.assertEqual([has_name(record) for record in read_texts(data, "items")], [True, True, True, False])
        made = with_texts(data, "items", read_texts(data, "items")[:2])
        at = section_offsets(made)
        self.assertEqual(made[at[8] - 3:at[8]], b"old")          # what follows the last text stays
        for broken in (data[:-1], b"\x01" + data[1:], data[:20]):
            with self.assertRaises(ValueError):
                section_offsets(broken)

    def test_a_new_monster_gets_a_battle_script(self):
        from ffd.bsc.container import parse_bsc
        data = script_file()
        made = parse_bsc(with_monster_scripts(data, COUNT, (2, 0)))
        old = parse_bsc(data)
        body = lambda file, bank, ident: (lambda r: r and file.data[r.offset:r.end])(file.record(bank, ident))
        self.assertEqual([body(made, 0, i) for i in (4, 5)], [body(old, 0, 2), body(old, 0, 0)])
        for bank, ident in ((0, 0), (0, 3), (0, 6), (0, 999), (0, 1000), (1, 5)):
            self.assertEqual(body(made, bank, ident), body(old, bank, ident))
        with self.assertRaisesRegex(ValueError, "no room"):
            with_monster_scripts(data, 999, (1, 1))


class ProjectTests(Base):
    def again(self):
        self.project.save(self.root / "p.json")
        project = Project.load(self.root / "p.json")
        self.assertEqual((project.name_edits, project.database_edits), (self.project.name_edits, self.project.database_edits))
        self.assertEqual(json.loads((self.root / "p.json").read_text())["version"], 17)
        return project

    def built(self, name="made"):
        self.project.build(self.root / name)
        return Project(self.root / name)

    def test_a_name_changes_in_english_only(self):
        project = self.project
        project.set_record_text("items", 1, "Moonlit Knife", "It glows.")
        project.set_record_text("characters", 0, "Hero")
        for one in (project, self.again(), self.built()):
            self.assertEqual((one.record_text("items", 1), one.record_text("characters", 0)), (("Moonlit Knife", "It glows."), ("Hero", "")))
        record = read_texts((self.root / "made" / "system_message.msd").read_bytes(), "items")[1]
        self.assertEqual((record[0], record[2], record[4]), (b"ja items 1", b"Moonlit Knife", b"fr items 1"))
        report = json.loads((self.root / "made" / "ffarchitect-compatibility.json").read_text())
        self.assertEqual((report["target"], report["structural_changes"]),
                         ("ffseraph", ["2 records have another name or description"]))
        with self.assertRaisesRegex(ValueError, "no description"):
            project.set_record_text("monsters", 1, "x", "y")
        with self.assertRaisesRegex(ValueError, "changed since"):
            project.set_record_text("items", 1, "x", "", expected_current=("a", "b"))
        project.set_record_text("items", 1, "en items 1", "en about 1")
        project.set_record_text("characters", 0, "-")
        self.assertEqual(project.name_edits, {})

    def test_a_new_item_takes_a_place_without_a_name(self):
        project = self.project
        project.set_database_values("items", 1, {**project.database_values("items", 1), PRICE: 77})
        self.assertEqual(project.free_records("items"), [3])
        self.assertEqual(project.add_record("items", 1, "Spoon"), 3)
        for one in (project, self.again(), self.built()):
            self.assertEqual((one.record_text("items", 3), one.database_values("items", 3)[PRICE]), (("Spoon", "en about 1"), 77))
        self.assertEqual(set(read_texts((self.root / "made" / "system_message.msd").read_bytes(), "items")[3][::2]), {b"Spoon"})
        self.assertEqual(project.structural_changes(), ["1 new item"])
        self.assertTrue(project.is_new_record("items", 3))
        self.assertFalse(project.is_new_record("items", 1))
        with self.assertRaisesRegex(ValueError, "no free place"):
            project.add_record("items", 1, "Fork")
        with self.assertRaisesRegex(ValueError, "needs a name"):
            project.set_record_text("items", 3, " ")
        # Not while a monster drops it.
        project.set_database_values("monsters", 1, {**project.database_values("monsters", 1), DROP: 3})
        with self.assertRaisesRegex(ValueError, "still used in 1 place"):
            project.delete_record("items", 3)
        project.set_database_values("monsters", 1, {**project.database_values("monsters", 1), DROP: 0})
        project.delete_record("items", 3)
        self.assertEqual((project.name_edits, list(project.database_edits["boot_data.dat"]["values"].values())), ({}, [77]))

    def test_a_place_that_something_names_is_not_free(self):
        self.project.set_database_values("monsters", 1, {**self.project.database_values("monsters", 1), DROP: 3})
        self.assertEqual(self.project.free_records("items"), [])

    def test_new_monsters_and_abilities_go_to_the_end(self):
        project = self.project
        self.assertEqual(project.add_record("monsters", 1, "Mauve"), 4)
        project.set_database_values("monsters", 4, {**project.database_values("monsters", 4), MONSTER_HP: 1234})
        self.assertEqual(project.add_record("monsters", 4, "Second"), 5)          # a copy of the copy, as it is now
        self.assertEqual(project.new_records("monsters"), [1, 1])
        self.assertEqual(project.add_record("abilities", 2, "Calm", "Rest."), 4)
        self.assertEqual(project.add_map_name("Cellar"), 4)
        for one in (project, self.again(), self.built()):
            self.assertEqual([one.database_values("monsters", i)[MONSTER_HP] for i in (4, 5)], [1234, 1234])
            self.assertEqual([one.record_text(*where) for where in (("monsters", 5), ("abilities", 4), ("maps", 4))],
                             [("Second", ""), ("Calm", "Rest."), ("Cellar", "")])
        from ffd.bsc.container import parse_bsc
        scripts = parse_bsc((self.root / "made" / "bsc.dat").read_bytes())
        self.assertEqual({scripts.data[scripts.record(0, i).offset + 8] for i in (1, 4, 5)}, {1})
        report = json.loads((self.root / "made" / "ffarchitect-compatibility.json").read_text())
        self.assertEqual([item["file"] for item in report["changed_files"]], ["boot_data.dat", "bsc.dat", "system_message.msd"])
        self.assertEqual(report["structural_changes"], ["2 new monsters", "1 new ability", "1 new map name"])
        with self.assertRaisesRegex(ValueError, "Only the last new monster"):
            project.delete_record("monsters", 4)
        project.set_map_properties(KEY, {"name": 4})
        with self.assertRaisesRegex(ValueError, "still used"):
            project.delete_record("maps", 4)
        project.set_map_properties(KEY, {"name": 0})
        for table, ident in (("maps", 4), ("abilities", 4), ("monsters", 5), ("monsters", 4)):
            project.delete_record(table, ident)
        self.assertEqual((project.name_edits, project.database_edits, project.edits), ({}, {}, {}))
        self.assertEqual(project.build_for_test(self.root / "test"), [])

    def test_what_cannot_be_added(self):
        for table in ("jobs", "commands", "characters"):
            with self.assertRaisesRegex(ValueError, "knows them by number"):
                self.project.add_record(table, 0, "New")
        with self.assertRaisesRegex(ValueError, "made in this project"):
            self.project.delete_record("monsters", 1)
        with self.assertRaises(ValueError):
            self.project.add_record("monsters", 9, "New")
        with patch.dict("ffarchitect.games.ffd.records.AT_THE_END", monsters=3), self.assertRaisesRegex(ValueError, "no room"):
            self.project.add_record("monsters", 1, "New")
        (self.source / "bsc.dat").unlink()
        with self.assertRaisesRegex(ValueError, "battle script"):
            self.project.add_record("monsters", 1, "New")
        (self.source / "system_message.msd").unlink()
        with self.assertRaisesRegex(ValueError, "names cannot be read"):
            self.project.add_record("items", 1, "New")
        self.assertEqual((self.project.name_edits, self.project.database_edits), ({}, {}))

    def test_project_files_are_checked(self):
        self.project.add_record("monsters", 1, "Mauve")
        self.project.add_record("items", 1, "Spoon")
        self.project.save(self.root / "p.json")
        data = json.loads((self.root / "p.json").read_text())
        def broken(change):
            other = json.loads(json.dumps(data))
            change(other, other["name_edits"]["values"], other["database_edits"]["boot_data.dat"])
            (self.root / "q.json").write_text(json.dumps(other))
            with self.assertRaises(ValueError):
                Project.load(self.root / "q.json")
        broken(lambda d, names, boot: d.update(version=16))
        broken(lambda d, names, boot: names.pop("monsters:4"))
        broken(lambda d, names, boot: names.update({"monsters:5": ["x", ""]}))
        broken(lambda d, names, boot: names.update({"items:9": ["x", ""]}))
        broken(lambda d, names, boot: names.update({"items:3": ["x"]}))
        broken(lambda d, names, boot: names.update({"other:3": ["x", ""]}))
        broken(lambda d, names, boot: boot.update(new={"monsters": [9]}))
        broken(lambda d, names, boot: boot.update(new={"items": [1]}))
        broken(lambda d, names, boot: boot.pop("new"))
        broken(lambda d, names, boot: d["name_edits"].update(source_hash="0" * 64))

    def test_compare_and_take_over(self):
        project = self.project
        project.add_record("monsters", 1, "Mauve")
        project.add_record("items", 1, "Spoon")
        project.add_map_name("Cellar")
        project.set_record_text("jobs", 2, "Baker", "Bakes.")
        plain = C.without_edits(project)
        changes = C.Comparison(project, plain).run()
        self.assertEqual(sorted((c.kind, c.where) for c in changes), [
            ("description", ("jobs", 2)), ("name", ("jobs", 2)), ("new records", ("items",)), ("new records", ("maps",)),
            ("new records", ("monsters",))])
        target = Project(self.source)
        C.take_over(target, changes)
        self.assertEqual((target.name_edits, target.database_edits), (project.name_edits, project.database_edits))
        self.assertEqual(C.Comparison(project, target).run(), [])
        # A new record that the project still uses stays.
        target.set_database_values("monsters", 2, {**target.database_values("monsters", 2), DROP: 3})
        back = C.Comparison(plain, target).run()
        with self.assertRaisesRegex(ValueError, "items 3 would go"):
            C.take_over(target, [c for c in back if c.kind == "new records"])
        self.assertEqual(target.record_text("items", 3)[0], "Spoon")
        C.take_over(target, back)
        self.assertEqual((target.name_edits, target.database_edits), ({}, {}))


class WindowTests(Base):
    def app(self):
        from ffarchitect.gui import App
        try:
            app = App(workspace_path=self.root / "config" / "workspace.json")
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.set_project(self.project)
        for name in ("askokcancel", "askyesno"):
            patcher = patch(f"tkinter.messagebox.{name}", return_value=True)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        patcher = patch("tkinter.messagebox.showerror")
        self.error = patcher.start()
        self.addCleanup(patcher.stop)
        app.open_database()
        return app, app.database_window

    def test_a_new_record_shows_up_everywhere_and_undo_takes_it_away(self):
        app, window = self.app()
        window.select_record("items", 1)
        self.assertEqual(str(window.views["items"]["delete"]["state"]), "disabled")
        self.assertEqual(window.new_record("items", ("Spoon", "Eats soup.")), 3)
        self.assertIn("for FFSeraph", self.askokcancel.call_args.args[1])
        self.assertEqual(window.selected_id("items"), 3)
        self.assertEqual(window.views["items"]["rows"].get(3), "3: Spoon · new")
        self.assertEqual(str(window.views["items"]["delete"]["state"]), "normal")
        self.assertEqual((app.namer().name(("items", 3)), len(app.undo_stack)), ("Spoon", 1))
        window.select_record("monsters", 1)
        window.new_record("monsters", ("Mauve", None))
        self.assertEqual([row.name for row in app.context.rows("monsters")][-1], "Mauve")
        app.undo()
        app.undo()
        self.assertEqual((self.project.name_edits, self.project.database_edits), ({}, {}))
        self.assertNotEqual(app.namer().name(("items", 3)), "Spoon")
        self.assertEqual(len(app.context.rows("monsters")), COUNT)
        app.redo()
        window.select_record("items", 3)
        window.delete_record("items")
        self.assertEqual(self.project.name_edits, {})
        self.error.assert_not_called()

    def test_name_and_values_apply_together(self):
        app, window = self.app()
        window.select_record("jobs", 1)
        form = window.views["jobs"]["form"]
        self.assertEqual(form.shown_texts(), ("en jobs 1", "en about 1"))
        self.assertFalse(form.has_draft())
        form.name.set("Baker")
        form.variables[0].set("50")
        self.assertTrue(form.has_draft())
        form.revert()
        self.assertFalse(form.has_draft())
        form.name.set("Baker")
        form.variables[0].set("50")
        self.assertTrue(form.apply())
        self.assertEqual((self.project.record_text("jobs", 1)[0], self.project.database_values("jobs", 1)[0], len(app.undo_stack)),
                         ("Baker", 50, 1))
        self.assertEqual(window.views["jobs"]["rows"].get(1), "1: Baker")
        app.undo()
        self.assertEqual((self.project.name_edits, self.project.database_edits), ({}, {}))
        self.assertEqual(window.views["jobs"]["form"].shown_texts()[0], "en jobs 1")

    def test_no_means_no(self):
        app, window = self.app()
        self.askokcancel.return_value = False
        window.select_record("items", 1)
        self.assertIsNone(window.new_record("items", ("Spoon", "")))
        form = window.views["items"]["form"]
        form.name.set("Other")
        self.assertFalse(form.apply())
        self.assertTrue(form.has_draft())
        self.assertEqual((self.project.name_edits, self.project.database_edits, app.undo_stack), ({}, {}, []))

    def test_new_map_names_in_the_map_properties(self):
        from ffarchitect.games.ffd.map_dialogs import MapPropertiesDialog
        app, _window = self.app()
        dialog = MapPropertiesDialog(app, app, KEY)
        with patch("tkinter.simpledialog.askstring", return_value=" Cellar "):
            dialog.new_name()
        self.assertEqual(dialog.values()["properties"]["name"], COUNT)
        dialog.destroy()
        app.edit_map_properties(KEY, {"name": "", "size": (2, 2), "tile": 0, "properties": {
            **self.project.map_properties(self.project.map(KEY)), "name": COUNT}})
        self.assertEqual(app.map_names[KEY], "Cellar")


if __name__ == "__main__":
    unittest.main()
