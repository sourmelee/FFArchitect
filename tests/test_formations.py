"""Battles of form.bin as values, a project's changes to them, and what they may do to a build."""
import json
import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from authoring_data import BATTLES, battle, form, source_folder, start_battle, verified
from ffd.formats.form_bin import parse_form_bin_android
from ffarchitect.games.ffd import formations as F
from ffarchitect.games.ffd.android_versions import CORE_OPERATIONS
from ffarchitect.games.ffd.encounters import Area, Encounters
from ffarchitect.games.ffd.formation_layout import record_layout
from ffarchitect.games.ffd.project import Project


class FileTests(unittest.TestCase):
    def test_split_and_join_give_the_file_back(self):
        raw = form()
        banks = F.split(raw)
        self.assertEqual({n: bank.records for n, bank in enumerate(banks)}, BATTLES)
        self.assertEqual([bank.size for bank in banks], [6] * 16)
        self.assertEqual(F.join(banks), raw)
        self.assertEqual(struct.unpack_from("<I", raw, 68)[0], len(raw))          # the 17th word
        read = parse_form_bin_android(raw)                                        # FFOracle reads the same
        self.assertEqual([(e["enemy_id"], e["x"], e["y"], e["flags"]) for e in read[0][2]["enemies"]],
                         [(2, -5, 30, 0), (2, 60, 30, 1)])
        self.assertEqual((read[0][2]["battle_script"], read[3][1]["no_escape"]), (7, 1))
        self.assertEqual(record_layout(raw, 0, 2).member_offsets[0] + 7, record_layout(raw, 0, 2).member_offsets[1])

    def test_a_file_that_does_not_come_back_is_refused(self):
        raw = form()
        gap = bytearray(raw)
        first = struct.unpack_from("<I", raw, 4)[0]
        gap[first + 12 + 3] = 9                                                   # member count past the record
        for bad in (raw[:40], raw + b"x", b"\x0f" + raw[1:], bytes(gap)):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                F.split(bad)

    def test_json(self):
        value = battle((1, 2, 3, 1), script=-1, auto_off=1, entries=b"abcd")
        self.assertEqual(F.Formation.from_json(json.loads(json.dumps(value.to_json()))), value)
        good = value.to_json()
        for change in ({"members": [[1, 2, 3]]}, {"entries": "zz"}, {"script": True}, {"more": 1}, {"members": None}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                F.Formation.from_json({**good, **change})


class ProjectTests(unittest.TestCase):
    PACKETS = [bytes.fromhex("2b 00 00 00 00"), start_battle(1)]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = verified()
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = source_folder(self.root, self.PACKETS)
        self.project = Project(self.source)

    def build(self, name="build"):
        self.project.build(self.root / name)
        return self.root / name, json.loads((self.root / name / "ffarchitect-compatibility.json").read_text())

    def test_values_are_written_in_place(self):
        old = self.project.formation(0, 2)
        new = replace(old, members=(F.Member(3, -40, 99), old.members[1]), script=9, auto_off=1)
        self.project.set_formation(0, 2, new, expected_current=old)
        self.assertEqual(self.project.structural_changes(), [])
        folder, report = self.build()
        raw, source = (folder / "form.bin").read_bytes(), (self.source / "form.bin").read_bytes()
        self.assertEqual((len(raw), report["target"], report["structural_changes"]), (len(source), "retail", []))
        self.assertEqual(F.split(raw)[0].records, {1: BATTLES[0][1], 2: new})
        layout = record_layout(source, 0, 2)
        self.assertEqual(raw[:layout.start] + raw[layout.end:], source[:layout.start] + source[layout.end:])
        self.assertEqual(source, form())
        self.project.set_formation(0, 2, old)
        self.assertEqual(self.project.formation_edits, {})

    def test_new_battles_and_other_counts_are_for_ffseraph(self):
        ident = self.project.free_formation(0)
        self.assertEqual(ident, 3)
        self.project.set_formation(0, ident, battle((1, 0, 0)))
        self.project.set_formation(3, 1, battle((3, 0, 0), (1, 9, 9), auto_off=1))
        self.assertTrue(self.project.is_new_formation(0, 3))
        self.assertEqual(self.project.structural_changes(),
                         ["Battle 0:3 is new", "Battle 3:1 has another number of monsters"])
        folder, report = self.build()
        self.assertEqual((report["target"], len(report["structural_changes"])), ("ffseraph", 2))
        banks = F.split((folder / "form.bin").read_bytes())
        self.assertEqual({n: b.records for n, b in enumerate(banks)}, self.project.formations())
        self.assertEqual(banks[0].order, (1, 2, 3))

    def test_what_is_refused(self):
        set_formation, old = self.project.set_formation, self.project.formation(0, 1)
        for bank, ident, new in ((0, 1, battle()), (0, 1, battle(*[(1, 0, 0)] * 9)), (0, 1, battle((9, 0, 0))),
                                 (0, 1, battle((0, 0, 0))), (0, 1, battle((1, 40000, 0))), (0, 1, battle((1, 0, 0, 4))),
                                 (0, 1, replace(old, entries=b"abcd")), (0, 1, replace(old, auto_off=2)),
                                 (0, 1, replace(old, script=40000)), (0, 6, old), (16, 1, old), (0, 1, None)):
            with self.subTest(bank=bank, ident=ident, new=new), self.assertRaises(ValueError):
                set_formation(bank, ident, new)
        with self.assertRaisesRegex(ValueError, "changed since"):
            set_formation(0, 1, battle((2, 0, 0)), expected_current=battle((3, 0, 0)))
        self.assertEqual(self.project.formation_edits, {})
        for _ in range(3):
            set_formation(0, self.project.free_formation(0), battle((1, 0, 0)))
        with self.assertRaisesRegex(ValueError, "no free battle number"):
            self.project.free_formation(0)

    def test_a_used_new_battle_cannot_be_deleted(self):
        self.project.set_formation(0, 3, battle((1, 0, 0)))
        self.project.set_encounters("0:0:7", Encounters(5, (Area(3, 1, 0, 0, 1, 1), Area(2, 1, 0, 0, 1, 1))))
        with self.assertRaisesRegex(ValueError, "Map 0:0:7 still uses this battle"):
            self.project.set_formation(0, 3, None)
        self.project.edits.clear()
        self.project.set_command("0:0:7", 0, 1, start_battle(3), replace=True)
        self.assertEqual(self.project.maps_with_formation(0, 3), ["0:0:7"])
        with self.assertRaisesRegex(ValueError, "still uses this battle"):
            self.project.set_formation(0, 3, None)
        self.project.edits.clear()
        self.project.set_formation(0, 3, None)
        self.assertIsNone(self.project.formation(0, 3))

    def test_project_file(self):
        path = self.root / "p.ffarchitect"
        self.project.save(path)
        self.assertEqual(json.loads(path.read_text())["version"], 10)
        self.project.set_formation(0, 3, battle((1, 5, 6)))
        self.project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual(data["version"], 12)
        self.assertEqual(Project.load(path).formations(), self.project.formations())
        for change in ({"version": 11}, {"formation_edits": {"other.bin": {}}},
                       {"formation_edits": {"form.bin": {**data["formation_edits"]["form.bin"], "source_hash": "0" * 64}}},
                       {"formation_edits": {"form.bin": {**data["formation_edits"]["form.bin"], "values": {"0:x": {}}}}}):
            path.write_text(json.dumps({**data, **change}))
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                Project.load(path)

    def test_only_the_known_file_may_be_changed(self):
        with verified(CORE_OPERATIONS):
            project = Project(self.source)
        with self.assertRaises(ValueError):
            project.set_formation(0, 1, battle((2, 0, 0)))
        self.assertEqual(project.formations()[0], BATTLES[0])
        self.project.set_formation(0, 1, battle((2, 0, 0)))
        (self.source / "form.bin").write_bytes(form(7))
        with self.assertRaisesRegex(ValueError, "changed since it was edited"):
            self.project.formations()


if __name__ == "__main__":
    unittest.main()
