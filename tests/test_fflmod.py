"""Small independent FFLP fixtures plus an optional real-data round trip."""
from pathlib import Path
import json
import os
import struct
import tempfile
import unittest
import zipfile

from ffarchitect.games.ffd import fflmod as mod


def sample(stem="msg0", payload=b"abc", off=257):
    names = stem.encode() + b"\0"
    start = 40 + len(names)
    index = struct.pack("<III", 0, start, len(payload))
    mid = struct.pack("<IIII", off, 1, len(names), start + len(payload))
    total = 2166136261
    for byte in mid + index + names:
        total = (total ^ byte) * 16777619 & 0xffffffff
    return b"FFLP" + struct.pack("<I", 1) + mid + struct.pack("<I", total) + index + names + payload


class Snapshot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "sample.pak"

    def test_reads_mask_and_exact_bytes(self):
        self.path.write_bytes(sample())
        self.assertEqual(mod.read_pak(self.path), (257, [("msg0", b"abc")]))

    def test_rejects_broken_or_unsafe_files(self):
        damaged = bytearray(sample())
        damaged[25] ^= 1
        for data in (damaged, sample()[:-1], sample("../x"), sample(""), sample(off=4096), sample(payload=b""), b""):
            self.path.write_bytes(data)
            with self.assertRaises(ValueError):
                mod.read_pak(self.path)

    def test_manager_wrappers(self):
        png = b"\x89PNG\r\n\x1a\nabc"
        self.assertEqual(mod.unpack("pic", b"INM\x01" + png + b"FLGS\x10\0\x10\0", {}), ("pic.png", png))
        self.assertEqual(mod.unpack("form", b"123", {"form": "form.bin"}), ("form.bin", b"123"))
        self.assertEqual(mod.unpack("snd0_1", b"mtxs" + bytes(12) + b"OggS123", {}), ("snd0_1.ogg", b"OggS123"))

    @unittest.skipUnless(os.getenv("FFARCHITECT_MOD_PROJECT"), "Requires a local imported project")
    def test_imported_editor(self):
        from ffarchitect.gui import App
        from ffarchitect.games.ffd.fflmod_window import switches
        app = App()
        self.addCleanup(app.destroy)
        path = Path(os.environ["FFARCHITECT_MOD_PROJECT"])
        app.set_project(mod.Project.load(path), path)
        app.update_idletasks()
        switches(app)
        app.update_idletasks()
        self.assertIsInstance(app.project, mod.ModProject)
        app.project.off ^= 1
        app.mark_edited()
        self.assertTrue(app.dirty)

    @unittest.skipUnless(os.getenv("FFARCHITECT_RETAIL_120"), "Requires a local 1.2.0 extract")
    def test_roundtrip(self):
        source = Path(os.environ["FFARCHITECT_RETAIL_120"])
        raw = (source / "mpk0_0.dat").read_bytes()
        self.path.write_bytes(sample("mpk0_0", raw))
        project, path = mod.import_pak(source, self.path, self.root / "work")
        project.off = 71
        key = "0:0:501"
        word = 1 if project.map(key).tile(0, 0, 0) != 1 else 2
        project.paint(key, 0, 0, 0, word)
        project.save(path)
        edited = mod.Project.load(path)
        self.assertEqual(edited.off, 71)
        with self.assertRaises(ValueError):
            edited.build(self.root / "retail")
        out = self.root / "private.zip"
        mod.export_pack(edited, out)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(json.loads(z.read("pack.json"))["fflmodOff"], 71)
            self.assertNotEqual(z.read("mpk0_0.dat"), raw)
        self.assertEqual((source / "mpk0_0.dat").read_bytes(), raw)
        with self.assertRaises(ValueError):
            mod.export_pack(edited, out)
        (edited.source / "mpk0_0.dat").write_bytes(raw + b"!")
        with self.assertRaises(ValueError):
            mod.export_pack(edited, self.root / "invalid.zip")
