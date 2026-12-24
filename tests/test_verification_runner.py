import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ffarchitect.games.ffd.verification_runner import TileRunConfig, run_tile_scenario, CAPTURE_FRAMES


class TileRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name).resolve()
        values = {}
        for name in ("source", "checkout", "resources", "initial_save_dir", "output_parent"):
            values[name] = root / name
            values[name].mkdir()
        (values["checkout"] / "tools").mkdir()
        (values["checkout"] / "tools/boot_probe.py").write_text("")
        for name in ("ffl.bin", "save.bin"):
            (values["initial_save_dir"] / name).write_bytes(b"synthetic")
        for name in ("original_obb", "python", "library", "native_graphics", "input_bridge", "control_script"):
            values[name] = root / name
            values[name].write_bytes(b"synthetic")
        self.config = TileRunConfig(**values)
        # Orchestration tests exercise the pipeline independently of original assets.
        preflight = patch("ffarchitect.games.ffd.verification_runner.check_tile_environment",
                          return_value={"status": "pass"})
        self.preflight = preflight
        preflight.start()
        self.addCleanup(preflight.stop)

    @staticmethod
    def build(**kwargs):
        return {"changed_files": ([{"file": "mpk0_0.dat", "source_sha256": "a", "output_sha256": "b"}]
                                  if "project" in kwargs else [])}

    @staticmethod
    def checkpoint(**kwargs):
        return dict(status="pass", evidence=["ffdeus_original_engine_verified"],
                    baseline_equals_unchanged=True, changed_pixels=4047,
                    changes_outside_allowed_rectangles=False, sample_matches=True,
                    runtime_revision="a" * 40, archive_sha256=["b" * 64] * 3,
                    build_reports_sha256=["c" * 64] * 2, input_sha256={},
                    initial_saves_sha256={}, capture_refs=["private/local/path"])

    def test_orchestrates_three_replays_and_both_verified_checkpoints(self):
        with patch("ffarchitect.games.ffd.verification_runner.Project") as project, \
                patch("ffarchitect.games.ffd.verification_runner.build_obb", side_effect=self.build) as build, \
                patch("ffarchitect.games.ffd.verification_runner.run_probe") as probe, \
                patch("ffarchitect.games.ffd.verification_runner.verify_replay_set", side_effect=self.checkpoint) as check:
            project.return_value.map.return_value.tile.return_value = 32
            result = run_tile_scenario(self.config)
        project.return_value.paint.assert_called_once_with("0:0:1", 0, 66, 81, 0)
        self.assertEqual(build.call_count, 2)
        self.assertEqual(probe.call_count, 3)
        self.assertEqual([x.kwargs["run_dir"].name for x in probe.call_args_list],
                         ["original", "unchanged", "edited"])
        self.assertIsNone(probe.call_args_list[0].kwargs["build_manifest"])
        self.assertEqual(probe.call_args_list[1].kwargs["build_manifest"].name, "ffarchitect-obb-report.json")
        self.assertEqual(probe.call_args_list[2].kwargs["build_manifest"].name, "ffarchitect-compatibility.json")
        self.assertTrue(all(x.kwargs["initial_save_dir"] == self.config.initial_save_dir
                            and x.kwargs["capture_frames"] == CAPTURE_FRAMES for x in probe.call_args_list))
        self.assertEqual([x.kwargs["frame"] for x in check.call_args_list], [1320, 1550])
        self.assertEqual(result.summary["status"], "pass")
        self.assertEqual(result.summary["other_backends"]["ffseraph"], "not_run")
        report = (result.directory / "verification-summary.json").read_text()
        self.assertNotIn("private/local/path", report)
        self.assertNotIn(str(self.config.initial_save_dir), report)

    def test_cancel_before_work_and_private_error_are_blocked(self):
        with patch("ffarchitect.games.ffd.verification_runner.Project") as project:
            result = run_tile_scenario(self.config, cancelled=lambda: True)
        project.assert_not_called()
        self.assertEqual(result.summary["status"], "blocked")
        self.assertEqual(result.summary["reason"], "cancelled_between_phases")
        with patch("ffarchitect.games.ffd.verification_runner.Project", side_effect=ValueError("private/path")):
            error = run_tile_scenario(self.config)
        self.assertEqual(error.summary["status"], "blocked")
        self.assertEqual(error.summary["evidence"], [])
        self.assertNotIn("private/path", (error.directory / "verification-summary.json").read_text())
        self.assertIn("private/path", (error.directory / "runner-error.txt").read_text())

    def test_preflight_block_stops_before_project_and_build(self):
        with patch("ffarchitect.games.ffd.verification_runner.check_tile_environment",
                   return_value={"status": "blocked", "checks": [{"check": "original_obb", "status": "blocked"}]}), \
                patch("ffarchitect.games.ffd.verification_runner.Project") as project, \
                patch("ffarchitect.games.ffd.verification_runner.build_obb") as build:
            result = run_tile_scenario(self.config)
        project.assert_not_called()
        build.assert_not_called()
        self.assertEqual(result.summary["status"], "blocked")
        self.assertEqual(result.summary["stopped_at"], "preflight")

    def test_wrong_tile_stops_before_build_and_probe(self):
        with patch("ffarchitect.games.ffd.verification_runner.Project") as project, \
                patch("ffarchitect.games.ffd.verification_runner.build_obb") as build, \
                patch("ffarchitect.games.ffd.verification_runner.run_probe") as probe:
            project.return_value.map.return_value.tile.return_value = 31
            result = run_tile_scenario(self.config)
        build.assert_not_called()
        probe.assert_not_called()
        self.assertEqual(result.summary["status"], "blocked")

    def test_checkpoint_mismatch_is_not_success(self):
        with patch("ffarchitect.games.ffd.verification_runner.Project") as project, \
                patch("ffarchitect.games.ffd.verification_runner.build_obb", side_effect=self.build), \
                patch("ffarchitect.games.ffd.verification_runner.run_probe"), \
                patch("ffarchitect.games.ffd.verification_runner.verify_replay_set",
                      side_effect=[self.checkpoint(), dict(self.checkpoint(), status="fail", evidence=[])]):
            project.return_value.map.return_value.tile.return_value = 32
            result = run_tile_scenario(self.config)
        self.assertEqual(result.summary["status"], "fail")
        self.assertEqual(result.summary["evidence"], [])

    def test_output_inside_inputs_is_rejected(self):
        from dataclasses import replace
        with self.assertRaises(ValueError):
            run_tile_scenario(replace(self.config, output_parent=self.config.source))


class VerificationDialogTests(unittest.TestCase):
    def test_dialog_defaults_and_busy_close_guard(self):
        import tkinter as tk
        from ffarchitect.games.ffd.verification_gui import VerificationDialog
        try:
            app = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(app.destroy)
        app.withdraw()
        app.project = SimpleNamespace(source=Path("example-assets"))
        window = VerificationDialog(app)
        self.assertEqual(window.inputs["source"].get(), "example-assets")
        self.assertEqual(window.inputs["initial_save_dir"].get(), "")
        self.assertEqual(str(window.copy_button.cget("state")), "disabled")
        window.busy = True
        with patch("ffarchitect.games.ffd.verification_gui.messagebox.showinfo"):
            window.close()
        self.assertTrue(window.winfo_exists())
        window.cancel()
        self.assertTrue(window.cancel_event.is_set())
        window.busy = False
        window.close()
        self.assertFalse(window.winfo_exists())
