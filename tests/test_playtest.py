import json
import tempfile
import unittest
from pathlib import Path

from ffarchitect.games.ffd.playtest import check_formation_assets, formation_arguments, formation_result, map_arguments


class PlaytestTests(unittest.TestCase):
    def test_map_preserves_boundaries_and_selected_cell(self):
        args = map_arguments(Path("a b/walk.exe"), Path("test data"), "10:1:302", (10, 7))
        self.assertEqual(args[2:], ["--map", "10:1:302", "--explore", "yes", "--spawn", "10,7"])
        self.assertEqual(len(args[:2]), 2)
        self.assertNotIn("--spawn", map_arguments("walk", "data", "10:1:302"))

    def test_formation_requires_anchor_and_uses_selected_bank(self):
        with tempfile.TemporaryDirectory() as path:
            reports = Path(path)
            with self.assertRaisesRegex(ValueError, "debug-party"):
                formation_arguments("sweep", "data", reports, reports, 10, 176)
            (reports / "debug-party-prepared-122.ffs").touch()
            args = formation_arguments("sweep", "data", reports, reports, 10, 176)
            self.assertEqual(args[4:], ["--formation-sweep", "10", "10", "12000", "5000", "176"])
            with self.assertRaisesRegex(ValueError, "story bank"):
                formation_arguments("sweep", "data", reports, reports, 16, 176)

    def test_formation_reports_stop_even_when_process_can_exit_successfully(self):
        with tempfile.TemporaryDirectory() as path:
            output = Path(path)
            row = dict(bank=10, formation=176, outcome="stop", frames=75, reason="Missing selected actor")
            (output / "formation-sweep-10-10.jsonl").write_text(json.dumps(row), encoding="utf-8")
            code, summary = formation_result(output, 10, 176)
            self.assertEqual(code, "stop")
            self.assertIn("Missing selected actor", summary)
            with self.assertRaisesRegex(ValueError, "selected formation"):
                formation_result(output, 10, 175)

    def test_reference_extract_must_match_formation_and_script_data(self):
        with tempfile.TemporaryDirectory() as path:
            source, reference = Path(path) / "source", Path(path) / "reference"
            for root in (source, reference):
                root.mkdir()
                for name in ("form.bin", "bsc.dat", "boot_data.dat"):
                    (root / name).write_bytes(b"synthetic data")
            check_formation_assets(source, reference)
            (reference / "bsc.dat").write_bytes(b"other script data")
            with self.assertRaisesRegex(ValueError, "bsc.dat"):
                check_formation_assets(source, reference)
