"""Encounter rate and areas: reading, changing, resizing the map pack, and the roll's arithmetic."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from authoring_data import source_folder, verified
from ffarchitect.games.ffd import encounters as E
from ffarchitect.games.ffd.android_versions import CORE_OPERATIONS
from ffarchitect.games.ffd.project import Project, digest

A, B = E.Area(1, 10, 0, 0, 3, 2), E.Area(2, 30, 1, 0, 1, 1)


class ArithmeticTests(unittest.TestCase):
    def test_battle_of_a_tile_is_drawn_by_weight(self):
        now = E.Encounters(8, (A, B))
        self.assertEqual(now.drawn_at(0, 0), {0: 1.0})
        self.assertEqual(now.drawn_at(1, 0), {0: 0.25, 1: 0.75})
        self.assertEqual(E.Encounters(8, (B,)).drawn_at(0, 1), {})
        self.assertEqual(E.Encounters(8, (replace(A, weight=0),)).drawn_at(0, 0), {0: 0.0})

    def test_average_steps(self):
        self.assertIsNone(E.average_steps(0))
        self.assertAlmostEqual(E.average_steps(255), 6)             # the sixth step always starts one
        steps = [E.average_steps(rate) for rate in range(1, 256)]
        self.assertEqual(steps, sorted(steps, reverse=True))
        self.assertGreater(steps[0], 100)


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        verifier = verified()
        verifier.start()
        self.addCleanup(verifier.stop)
        self.source = source_folder(self.root, second=[b"\x57"])
        self.project = Project(self.source)
        self.map = self.project.map("0:0:7")

    def test_read_and_write_the_table(self):
        self.assertEqual(self.project.encounters(self.map), E.Encounters(0, (A, B)))
        self.assertEqual(self.project.encounters(self.project.map("0:0:8")), E.Encounters(0, ()))
        at = E.table_offset(self.map)
        self.assertEqual(self.map.raw[at], 2)
        self.assertEqual(E.with_areas(self.map.raw, at, 2, (A, B)), self.map.raw)
        longer = E.with_areas(self.map.raw, at, 2, (A, B, A))
        self.assertEqual(len(longer), len(self.map.raw) + 7)
        self.assertEqual(longer[int.from_bytes(longer[:4], "big") + 4:],
                         self.map.raw[int.from_bytes(self.map.raw[:4], "big") + 4:])     # the events are the same

    def test_same_number_of_areas_is_written_in_place(self):
        new = E.Encounters(9, (replace(A, formation=2, weight=7), replace(B, x=2, y=1)))
        self.project.set_encounters("0:0:7", new, expected_hash=digest(self.map.raw), expected_current=E.Encounters(0, (A, B)))
        self.assertEqual(self.project.structural_changes(), [])
        self.assertEqual(self.project.encounter_info(self.map)["encount_ratio"], 9)
        self.project.build(self.root / "build")
        built = Project(self.root / "build")
        self.assertEqual(built.encounters(built.map("0:0:7")), new)
        self.assertEqual((self.root / "build/mpkh0.dat").read_bytes(), (self.source / "mpkh0.dat").read_bytes())
        before, after = ((folder / "mpk0_0.dat").read_bytes() for folder in (self.source, self.root / "build"))
        changed = [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b]
        at = E.table_offset(self.map)
        self.assertTrue(set(changed) <= {E.RATE_AT, *range(at + 1, at + 15)}, changed)

    def test_more_and_fewer_areas_move_what_follows(self):
        for name, areas in (("more", (A, B, replace(A, formation=2))), ("none", ())):
            with self.subTest(name):
                self.project.edits.clear()
                self.project.set_encounters("0:0:7", E.Encounters(4, areas))
                self.project.paint("0:0:7", 0, 1, 1, 3)
                self.assertEqual(self.project.structural_changes(), ["Map 0:0:7 has another number of encounter areas"])
                self.project.build(self.root / name)
                report = json.loads((self.root / name / "ffarchitect-compatibility.json").read_text())
                self.assertEqual(report["target"], "ffseraph")
                self.assertEqual({item["file"] for item in report["changed_files"]}, {"mpk0_0.dat", "mpkh0.dat"})
                built = Project(self.root / name)
                m = built.map("0:0:7")
                self.assertEqual(built.encounters(m), E.Encounters(4, areas))
                self.assertEqual(*(raw[int.from_bytes(raw[:4], "big") + 4:] for raw in (m.raw, self.map.raw)))   # events
                self.assertEqual([m.tile(0, x, y) for y in range(2) for x in range(3)], [1, 2, 3, 4, 3, 6])
                self.assertEqual(built.map("0:0:8").raw, self.project.map("0:0:8").raw)

    def test_what_is_refused(self):
        for new in (E.Encounters(256, (A, B)), E.Encounters(True, (A, B)), E.Encounters(1, (A,) * 117),
                    E.Encounters(1, (replace(A, w=4),)), E.Encounters(1, (replace(B, x=3),)), E.Encounters(1, (replace(B, h=0),)),
                    E.Encounters(1, (replace(A, formation=-1),)), E.Encounters(1, (replace(A, weight=256),))):
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.project.set_encounters("0:0:7", new)
        with self.assertRaisesRegex(ValueError, "Source map changed"):
            self.project.set_encounters("0:0:7", E.Encounters(1, ()), expected_hash="0" * 64)
        with self.assertRaisesRegex(ValueError, "changed since"):
            self.project.set_encounters("0:0:7", E.Encounters(1, ()), expected_current=E.Encounters(1, ()))
        self.assertEqual(self.project.edits, {})
        with verified(CORE_OPERATIONS - {E.OPERATION}):
            project = Project(self.source)
        with self.assertRaises(ValueError):
            project.set_encounters("0:0:7", E.Encounters(1, ()))

    def test_project_file(self):
        path = self.root / "p.ffarchitect"
        self.project.set_encounters("0:0:7", E.Encounters(3, (B,)))
        self.project.save(path)
        data = json.loads(path.read_text())
        self.assertEqual(data["version"], 12)
        loaded = Project.load(path)
        self.assertEqual(loaded.encounters(loaded.map("0:0:7")), E.Encounters(3, (B,)))
        for version, areas in ((11, [[2, 30, 1, 0, 1, 1]]), (12, [[1, 2]]), (12, [[1, 1, 9, 9, 1, 1]])):
            data["version"], data["edits"]["0:0:7"]["encounters"]["areas"] = version, areas
            path.write_text(json.dumps(data))
            with self.subTest(version=version, areas=areas), self.assertRaises(ValueError):
                Project.load(path)
        self.project.set_encounters("0:0:7", E.Encounters(0, (A, B)))        # back to the source: no edit left
        self.assertEqual(self.project.edits, {})


if __name__ == "__main__":
    unittest.main()
