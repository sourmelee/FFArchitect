import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from ffarchitect.games.ffd.verification_profile import load_profile, save_profile, profile_data, SUFFIX
from ffarchitect.games.ffd.verification_runner import TileRunConfig, check_tile_environment


class VerificationSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        values = {}
        for name in ("source", "checkout", "resources", "initial_save_dir", "output_parent"):
            values[name] = self.root / name
            values[name].mkdir()
        for name in ("original_obb", "python", "library", "native_graphics", "input_bridge", "control_script"):
            values[name] = self.root / name
            values[name].write_bytes(b"synthetic")
        (values["checkout"] / "tools").mkdir()
        (values["checkout"] / "tools/boot_probe.py").write_text("")
        (values["checkout"] / "tests/fixtures").mkdir(parents=True)
        for file in (values["control_script"], values["checkout"] / "tests/fixtures/load_first_slot_controls.json"):
            file.write_text("[]", encoding="utf-8")
        for name in ("ffl.bin", "save.bin"):
            (values["initial_save_dir"] / name).write_bytes(b"synthetic")
        self.config = TileRunConfig(**values)

    def test_profile_roundtrip_no_overwrite(self):
        path = self.config.output_parent / ("profile" + SUFFIX)
        save_profile(path, self.config)
        self.assertEqual(load_profile(path), self.config)
        original = path.read_bytes()
        with self.assertRaises(FileExistsError):
            save_profile(path, self.config)
        self.assertEqual(path.read_bytes(), original)

    def test_rejects_bad_profile_and_protected_save(self):
        path = self.config.output_parent / ("profile" + SUFFIX)
        data = profile_data(self.config)
        data["paths"]["source"] = "relative"
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_profile(path)
        with self.assertRaises(ValueError):
            save_profile(self.config.source / ("profile" + SUFFIX), self.config)
        with self.assertRaises(ValueError):
            save_profile(self.config.output_parent / "arbitrary.json", self.config)

    def test_preflight_checks_known_fingerprints_and_replay(self):
        from ffarchitect.games.ffd.tile_scenario import ORIGINAL_LIBRARY_SHA256, ORIGINAL_OBB_SHA256
        with patch("ffarchitect.games.ffd.verification_runner._sha256",
                   side_effect=lambda p: ORIGINAL_LIBRARY_SHA256 if p == self.config.library else ORIGINAL_OBB_SHA256), \
                patch("ffarchitect.games.ffd.verification_runner.assess_android",
                      return_value=SimpleNamespace(operations={"fixed_map_tiles"})), \
                patch("ffarchitect.games.ffd.verification_runner._revision", return_value={"revision": "a" * 40, "dirty": False}), \
                patch("ffarchitect.games.ffd.verification_runner._resource_hashes",
                      return_value={x: "hash" for x in ("moogle.png", "r_chocobo.png", "person.anmb2")}), \
                patch("ffarchitect.games.ffd.verification_runner.shutil.disk_usage", return_value=SimpleNamespace(free=1000000)):
            self.assertEqual(check_tile_environment(self.config)["status"], "pass")
            self.config.control_script.write_text("[1]", encoding="utf-8")
            report = check_tile_environment(self.config)
            self.assertEqual(report["status"], "blocked")
            self.assertEqual([x["check"] for x in report["checks"] if x["status"] == "blocked"],
                             ["control_replay"])

    def test_missing_files_block_without_launch_or_output(self):
        self.config.library.unlink()
        report = check_tile_environment(self.config)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["checks"][0]["check"], "paths")
        self.assertEqual(list(self.config.output_parent.iterdir()), [])
