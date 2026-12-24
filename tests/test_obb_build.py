import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_project import fixture, message_fixture
from ffd.containers.obb import dict_to_obb, load_obb_as_dict, repack_obb
from ffarchitect.games.ffd.android_versions import AndroidAssessment, CORE_OPERATIONS, CHARACTER_OPERATION
from ffarchitect.games.ffd.obb_build import build_obb, _inventory
from ffarchitect.games.ffd.project import Project


class ObbBuildTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        fixture(self.source)
        (self.source / "msg0.msd").write_bytes(message_fixture())
        self.archive = self.root / "original.obb"
        self.payloads = {p.name.replace(".msd", ".dat"): p.read_bytes()
                         for p in self.source.iterdir() if p.is_file()}
        self.payloads["unrelated.dat"] = b"unrelated raw payload"
        dict_to_obb(self.payloads, self.archive)
        assessment = AndroidAssessment("synthetic-test", True, "Synthetic fixture",
                                       CORE_OPERATIONS | {CHARACTER_OPERATION})
        for target, value in (("ffarchitect.games.ffd.project.assess_android", assessment),
                              ("ffarchitect.games.ffd.obb_build.assess_android", assessment),
                              ("ffarchitect.games.ffd.obb_build.ORIGINAL_OBB_SHA256",
                               hashlib.sha256(self.archive.read_bytes()).hexdigest())):
            mocked = patch(target, return_value=value) if "assess_android" in target else patch(target, value)
            mocked.start()
            self.addCleanup(mocked.stop)

    def project(self):
        project = Project(self.source)
        project.paint("0:0:7", 0, 0, 0, 9)
        project.set_message(0, 0, ("New text", "New speaker"))
        path = self.root / "project.ffarchitect"
        project.save(path)
        return path

    def test_either_release_obb_is_authorized_but_others_are_not(self):
        from ffarchitect.games.ffd.android_versions import ANDROID_119_OBB_SHA256, ANDROID_120_OBB_SHA256
        from ffarchitect.games.ffd.obb_build import _authorized
        self.assertTrue(_authorized(ANDROID_119_OBB_SHA256))
        self.assertTrue(_authorized(ANDROID_120_OBB_SHA256))
        self.assertFalse(_authorized("0" * 64))
        foreign = self.root / "foreign.obb"
        dict_to_obb({"other.dat": b"x"}, foreign)
        with self.assertRaisesRegex(ValueError, "authorized profile"):
            build_obb(original=foreign, source=self.source, destination=self.root / "never")
        self.assertFalse((self.root / "never").exists())

    def test_a_build_for_ffseraph_is_refused(self):
        from ffarchitect.games.ffd.encounters import Area, Encounters
        project = Project(self.source)
        project.set_encounters("0:0:7", Encounters(8, (Area(1, 1, 0, 0, 1, 1),)))
        path = self.root / "project.ffarchitect"
        project.save(path)
        with self.assertRaisesRegex(ValueError, "for FFSeraph.*Map 0:0:7 has another number"):
            build_obb(original=self.archive, source=self.source, destination=self.root / "never", project=path)
        self.assertFalse((self.root / "never").exists())
        project.set_encounters("0:0:7", Encounters(8, ()))                      # the rate alone keeps every size
        project.save(path)
        build_obb(original=self.archive, source=self.source, destination=self.root / "rate", project=path)
        self.assertTrue((self.root / "rate").is_dir())

    def test_unchanged_and_project_repack_preserve_raw_payloads(self):
        original = self.archive.read_bytes()
        unchanged = self.root / "unchanged"
        report = build_obb(original=self.archive, source=self.source, destination=unchanged)
        self.assertEqual(report["entry_count"], len(self.payloads))
        self.assertEqual(report["changed_files"], [])
        self.assertEqual(load_obb_as_dict(unchanged / "main.obb", mode="raw"), self.payloads)
        self.assertEqual((unchanged / "main.obb").read_bytes(), original)
        self.assertEqual(report["output_obb_sha256"], report["original_obb_sha256"])
        project = self.project()
        changed = self.root / "changed"
        report = build_obb(original=self.archive, source=self.source, destination=changed, project=project)
        payloads = load_obb_as_dict(changed / "main.obb", mode="raw")
        self.assertEqual(set(payloads), set(self.payloads))
        self.assertEqual({entry["archive_entry"] for entry in report["changed_files"]},
                         {"mpk0_0.dat", "msg0.dat"})
        for name in set(payloads) - {"mpk0_0.dat", "msg0.dat"}:
            self.assertEqual(payloads[name], self.payloads[name])
        self.assertNotEqual(payloads["mpk0_0.dat"], self.payloads["mpk0_0.dat"])
        self.assertNotEqual(payloads["msg0.dat"], self.payloads["msg0.dat"])
        self.assertEqual(self.archive.read_bytes(), original)
        stored = json.loads((changed / "ffarchitect-obb-report.json").read_text())
        self.assertEqual(stored["entry_count"], len(self.payloads))
        self.assertEqual(hashlib.sha256((changed / "ffarchitect-compatibility.json").read_bytes()).hexdigest(),
                         stored["build_manifest_sha256"])

    def test_wrong_original_source_and_destination_fail_closed(self):
        output = self.root / "output"
        self.archive.write_bytes(self.archive.read_bytes() + b"x")
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            build_obb(original=self.archive, source=self.source, destination=output)
        dict_to_obb(self.payloads, self.archive)
        (self.source / "mpk0_0.dat").write_bytes(b"different")
        with self.assertRaisesRegex(ValueError, "does not match"):
            build_obb(original=self.archive, source=self.source, destination=output)
        self.assertFalse(output.exists())
        with self.assertRaisesRegex(ValueError, "separate"):
            build_obb(original=self.archive, source=self.source, destination=self.source / "output")

    def test_collision_never_replaces_existing_directory(self):
        output = self.root / "output"
        output.mkdir()
        sentinel = output / "keep"
        sentinel.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "must not exist"):
            build_obb(original=self.archive, source=self.source, destination=output)
        self.assertEqual(sentinel.read_bytes(), b"keep")

    def test_duplicate_archive_entries_are_rejected(self):
        path = self.root / "duplicates.obb"
        dict_to_obb({"aaa.dat": b"a", "bbb.dat": b"b"}, path)
        encrypted = bytearray(path.read_bytes())
        data = bytearray(encrypted[:4] + bytes(v ^ 0x14 for v in encrypted[4:]))
        fat = struct.unpack_from("<I", data, 12)[0]
        struct.pack_into("<I", data, fat + 20 + 24, 0)
        path.write_bytes(data[:4] + bytes(v ^ 0x14 for v in data[4:]))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            _inventory(path)

    def test_rejects_unexpected_or_tampered_build_files(self):
        project = self.project()
        original_build = Project.build
        for kind in ("new", "undeclared", "manifest"):
            def tamper(obj, dest):
                original_build(obj, dest)
                if kind == "new":
                    (dest / "unexpected.dat").write_bytes(b"added")
                elif kind == "undeclared":
                    (dest / "mpkh0.dat").write_bytes(b"changed")
                else:
                    (dest / "msg0.msd").write_bytes(b"tampered")
            output = self.root / f"bad-{kind}"
            with self.subTest(kind=kind), patch.object(Project, "build", tamper):
                with self.assertRaisesRegex(ValueError, "unexpected|Undeclared|manifest"):
                    build_obb(original=self.archive, source=self.source, destination=output, project=project)
            self.assertFalse(output.exists())

    def test_output_payload_verification_failure_never_publishes(self):
        output = self.root / "output"
        def corrupt(original, replacements, path):
            repack_obb(original, replacements, path)
            with path.open("r+b") as stream:
                stream.seek(-1, 2)
                byte = stream.read(1)
                stream.seek(-1, 2)
                stream.write(bytes([byte[0] ^ 1]))
        with patch("ffarchitect.games.ffd.obb_build.repack_obb", side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, "payload verification"):
                build_obb(original=self.archive, source=self.source, destination=output)
        self.assertFalse(output.exists())

    def test_source_change_during_repacking_never_publishes(self):
        project = self.project()
        output = self.root / "output"
        def mutate(original, replacements, path):
            repack_obb(original, replacements, path)
            (self.source / "other.dat").write_bytes(b"changed while building")
        with patch("ffarchitect.games.ffd.obb_build.repack_obb", side_effect=mutate):
            with self.assertRaisesRegex(ValueError, "Source folder changed"):
                build_obb(original=self.archive, source=self.source, destination=output, project=project)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
