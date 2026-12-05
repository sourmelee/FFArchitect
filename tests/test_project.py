from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, os.environ.get("FFORACLE_DIR", str(ROOT.parent / "Python")))

from ffarchitect.project import Project


def fixture(root: Path):
    root.mkdir()
    header = bytearray(22)
    header[4:6] = (2).to_bytes(2, "big")
    header[6:8] = (2).to_bytes(2, "big")
    header[21] = 1
    layer = bytes([1, 0, 0, 0, 0, 0, 0])
    cells = bytes([1, 0, 2, 0, 3, 0, 4, 0])
    spawn = bytes(6)
    slots = bytes([1, 0, 255, 0])
    tail = bytes(15)
    chunk = bytearray(bytes(4) + header + layer + cells + spawn + slots + tail + bytes(1))
    chunk[:4] = (len(chunk) - 5).to_bytes(4, "big")
    index = bytes(4) + bytes([1, 1, 2, 1, 1, 7]) + len(chunk).to_bytes(2, "big")
    (root / "mpkh0.dat").write_bytes(index)
    (root / "mpk0_0.dat").write_bytes(chunk)
    (root / "other.dat").write_bytes(b"untouched")
    return bytes(chunk)


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.original = fixture(self.source)
        self.project = Project(self.source)

    def tearDown(self):
        self.temp.cleanup()

    def test_paint_save_reopen_build_preserves_other_bytes(self):
        m = self.project.map("0:0:7")
        self.assertEqual((m.info["w"], m.info["h"]), (2, 2))
        self.project.paint("0:0:7", 0, 1, 0, 9)
        saved = self.root / "test.ffarchitect"
        self.project.save(saved)
        restored = Project.load(saved)
        self.assertEqual(restored.effective_tile(restored.map("0:0:7"), 0, 1, 0), 9)
        output = self.root / "built"
        restored.build(output)
        edited = (output / "mpk0_0.dat").read_bytes()
        position = m.cell_offset(0, 1, 0)
        self.assertEqual(edited[:position], self.original[:position])
        self.assertEqual(edited[position:position + 2], b"\x09\x00")
        self.assertEqual(edited[position + 2:], self.original[position + 2:])
        self.assertEqual((self.source / "mpk0_0.dat").read_bytes(), self.original)
        self.assertEqual((output / "other.dat").read_bytes(), b"untouched")

    def test_rejects_source_changes_and_existing_output(self):
        self.project.paint("0:0:7", 0, 0, 0, 5)
        saved = self.root / "test.ffarchitect"
        self.project.save(saved)
        pack = self.source / "mpk0_0.dat"
        pack.write_bytes(self.original[:-1] + b"\x01")
        with self.assertRaisesRegex(ValueError, "changed"):
            Project.load(saved)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.project.build(self.root / "built")
        self.assertFalse((self.root / "built").exists())
        with self.assertRaisesRegex(ValueError, "already exist"):
            self.project.build(self.source)

    def test_rejects_invalid_edits_and_source_nested_output(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.project.paint("0:0:7", 0, 2, 0, 1)
        with self.assertRaisesRegex(ValueError, "no tileset"):
            self.project.paint("0:0:7", 0, 0, 0, 0x101)
        with self.assertRaisesRegex(ValueError, "separate"):
            self.project.build(self.source / "build")
        with self.assertRaisesRegex(ValueError, "outside"):
            self.project.save(self.source / "project.ffarchitect")

    def test_painting_original_removes_edit(self):
        self.project.paint("0:0:7", 0, 0, 0, 5)
        self.project.paint("0:0:7", 0, 0, 0, 1)
        self.assertEqual(self.project.edits, {})

    def test_truncated_index_is_rejected(self):
        index = self.source / "mpkh0.dat"
        index.write_bytes(index.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, "Truncated records"):
            Project(self.source)

    def test_changed_index_is_rejected_before_build(self):
        self.project.paint("0:0:7", 0, 0, 0, 5)
        index = self.source / "mpkh0.dat"
        index.write_bytes(index.read_bytes() + b"\x00")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.project.build(self.root / "built")
        self.assertFalse((self.root / "built").exists())


if __name__ == "__main__":
    unittest.main()
