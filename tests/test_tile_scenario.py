import tempfile
import unittest
import hashlib
import json
from pathlib import Path

from PIL import Image
from ffarchitect.games.ffd.tile_scenario import (compare_tile_checkpoint, verify_replay_set,
                                      ORIGINAL_LIBRARY_SHA256, ORIGINAL_OBB_SHA256)


class TileCheckpointTests(unittest.TestCase):
    def test_bounded_comparison_checks_baseline_sample_and_outside_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a, b, c = (root / f"{name}.png" for name in ("a", "b", "c"))
            original = Image.new("RGB", (4, 4), (10, 10, 10))
            original.save(a)
            original.save(b)
            modified = original.copy()
            modified.putpixel((1, 1), (0, 0, 0))
            modified.save(c)
            scenario = {"format": "ffarchitect.tile-checkpoint/1", "image_size": [4, 4],
                        "allowed_rectangles": [[1, 1, 2, 2]], "minimum_changed_pixels": 1,
                        "sample": {"position": [1, 1], "edited_rgb": [0, 0, 0]}}
            result = compare_tile_checkpoint(scenario, a, b, c)
            self.assertEqual(result["status"], "pass")
            self.assertEqual(result["evidence"], [])
            modified.putpixel((3, 3), (10, 10, 11))
            modified.save(c)
            result = compare_tile_checkpoint(scenario, a, b, c)
            self.assertEqual(result["status"], "fail")
            self.assertTrue(result["changes_outside_allowed_rectangles"])
            modified.save(b)
            self.assertFalse(compare_tile_checkpoint(scenario, a, b, c)["baseline_equals_unchanged"])
            scenario["sample"]["edited_rgb"] = [1, 0, 0]
            self.assertFalse(compare_tile_checkpoint(scenario, a, a, c)["sample_matches"])
            scenario["allowed_rectangles"] = [[-1, 0, 2, 2]]
            with self.assertRaisesRegex(ValueError, "rectangle"):
                compare_tile_checkpoint(scenario, a, a, c)

    def test_replay_verification_requires_consistent_provenance_and_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sha = lambda data: hashlib.sha256(data).hexdigest()
            write_json = lambda path, data: path.write_text(json.dumps(data), encoding="utf-8")
            expectation = {"format": "ffarchitect.tile-checkpoint/1", "image_size": [4, 4],
                           "allowed_rectangles": [[1, 1, 2, 2]], "minimum_changed_pixels": 1,
                           "sample": {"position": [1, 1], "edited_rgb": [0, 0, 0]}}
            expected_file = root / "expected.json"
            write_json(expected_file, expectation)
            unchanged_report, edited_report = root / "unchanged.json", root / "edited.json"
            manifest_hash = sha(b"manifest")
            unchanged_hash, edited_hash = sha(b"unchanged"), sha(b"edited")
            write_json(unchanged_report, {"format": "ffarchitect-obb-build/1",
                                         "original_obb_sha256": ORIGINAL_OBB_SHA256,
                                         "output_obb_sha256": unchanged_hash, "changed_files": [],
                                         "entry_count": 2533,
                                         "structural_verification": "all payloads independently re-extracted"})
            write_json(edited_report, {"format": "ffarchitect-obb-build/1",
                                      "original_obb_sha256": ORIGINAL_OBB_SHA256,
                                      "output_obb_sha256": edited_hash, "entry_count": 2533,
                                      "structural_verification": "all payloads independently re-extracted",
                                      "changed_files": [{"file": "mpk0_0.dat", "archive_entry": "mpk0_0.dat",
                                                         "source_sha256": sha(b"original pack"),
                                                         "output_sha256": sha(b"modified pack")}],
                                      "build_manifest_sha256": manifest_hash})
            folders = [root / name for name in ("original", "unchanged", "edited")]
            config = {"frames": 10, "capture_frames": [2], "replay_clock": True, "battle_trace": True}
            inputs = {k: sha(k.encode()) for k in ("python", "adapter", "probe", "control_script", "input_bridge",
                                           "native_graphics")}
            inputs.update(library=ORIGINAL_LIBRARY_SHA256, original_obb=ORIGINAL_OBB_SHA256,
                          expectations=sha(expected_file.read_bytes()))
            for folder, archive, manifest in zip(folders, (ORIGINAL_OBB_SHA256, unchanged_hash, edited_hash),
                                                  (None, sha(unchanged_report.read_bytes()), manifest_hash)):
                folder.mkdir()
                image = Image.new("RGB", (4, 4), (10, 10, 10))
                if folder.name == "edited":
                    image.putpixel((1, 1), (0, 0, 0))
                image.save(folder / "capture-2.png")
                report = {"schema_version": 1, "frame_budget": 10, "graphics": {"presented_frames": 10},
                          "library_sha256": ORIGINAL_LIBRARY_SHA256, "archive": {"sha256": archive},
                          "stop_reason": None, "guest_clock": {"mode": "scripted 30 Hz"},
                          "input_source": {"kind": "scripted native controls", "snapshots_declared": 1,
                                           "snapshots_applied": 1, "physical_input": False}}
                write_json(folder / "report.json", report)
                run = {"format": "ffarchitect.ffdeus-run/1", "backend": "ffdeus", "scenario_id": "test",
                       "revisions": {"ffdeus": {"revision": "a" * 40, "dirty": False}},
                       "configuration": config, "resources_sha256": {"r": sha(b"resource")},
                       "initial_saves_sha256": {"ffl.bin": sha(b"f"), "save.bin": sha(b"s")},
                       "expected_checkpoints": expectation, "input_sha256": inputs | {"obb": archive, "build_manifest": manifest},
                       "process_outcome": {"exit_code": 0}, "post_run_input_integrity": True,
                       "presented_frames": 10,
                       "artifacts": {name: sha((folder / name).read_bytes())
                                     for name in ("report.json", "capture-2.png")}}
                write_json(folder / "provenance.json", run)
            kwargs = dict(expectations=expected_file, original_run=folders[0], unchanged_run=folders[1],
                          edited_run=folders[2], unchanged_obb_report=unchanged_report,
                          edited_obb_report=edited_report, frame=2)
            result = verify_replay_set(**kwargs)
            self.assertEqual(result["status"], "pass")
            self.assertEqual(result["evidence"], ["ffdeus_original_engine_verified"])
            provenance_path = folders[2] / "provenance.json"
            original_run = json.loads(provenance_path.read_text(encoding="utf-8"))
            for field, value in (
                ("initial_saves_sha256", {"ffl.bin": sha(b"other"), "save.bin": sha(b"s")}),
                ("configuration", {"frames": 9}),
                ("revisions", {"ffdeus": {"revision": "a" * 40, "dirty": True}}),
                ("input_sha256", []),
                ("artifacts", []),
            ):
                with self.subTest(field=field):
                    write_json(provenance_path, original_run | {field: value})
                    with self.assertRaises(ValueError):
                        verify_replay_set(**kwargs)
            write_json(provenance_path, original_run)
            edited_build = json.loads(edited_report.read_text(encoding="utf-8"))
            write_json(edited_report, edited_build | {"build_manifest_sha256": sha(b"other")})
            with self.assertRaisesRegex(ValueError, "manifest binding"):
                verify_replay_set(**kwargs)
            write_json(edited_report, edited_build)
            (folders[2] / "capture-2.png").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "artifact hash mismatch"):
                verify_replay_set(**kwargs)


if __name__ == "__main__":
    unittest.main()
