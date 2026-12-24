import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ffarchitect.games.ffd.ffdeus import FFDeusError, run_probe


class FFDeusTests(unittest.TestCase):
    def setUp(self):
        revision = patch("ffarchitect.games.ffd.ffdeus._revision", return_value={"revision": "synthetic", "dirty": False})
        revision.start()
        self.addCleanup(revision.stop)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.checkout = self.root / "checkout"
        (self.checkout / "tools").mkdir(parents=True)
        (self.checkout / "tools" / "boot_probe.py").write_text("", encoding="utf-8")
        self.resources = self.root / "resources"
        self.resources.mkdir()
        self.python = self.root / "python.exe"
        self.library = self.root / "library.so"
        self.obb = self.root / "input.obb"
        self.script = self.root / "controls.json"
        self.bridge = self.root / "input.dll"
        self.native = self.root / "graphics.dll"
        for path in (self.python, self.library, self.obb, self.script, self.bridge, self.native):
            path.write_bytes(path.name.encode())
        self.kwargs = dict(python=self.python, checkout=self.checkout, library=self.library,
                           obb=self.obb, resources=self.resources, run_dir=self.root / "run",
                           frames=10, timeout=30)

    def report(self, **changes):
        result = dict(schema_version=1, stop_reason=None, frame_budget=10,
                      graphics=dict(presented_frames=10),
                      library_sha256=hashlib.sha256(self.library.read_bytes()).hexdigest(),
                      archive=dict(sha256=hashlib.sha256(self.obb.read_bytes()).hexdigest()))
        result.update(changes)
        return result

    def mock_run(self, report=None, returncode=0, capture=False):
        def execute(command, **kwargs):
            output = Path(command[command.index("--output") + 1])
            self.assertTrue(output.parent.is_dir())
            self.assertEqual(list((output.parent / "saves").iterdir()), [])
            if report is not None:
                output.write_text(json.dumps(report), encoding="utf-8")
            if capture:
                image = Path(command[command.index("--capture") + 1])
                image.write_bytes(b"synthetic")
                if "--capture-frames" in command:
                    for frame in command[command.index("--capture-frames") + 1].split(","):
                        image.with_name(f"capture-{frame}.png").write_bytes(b"synthetic")
            return SimpleNamespace(returncode=returncode)
        return execute

    def test_command_isolation_and_metadata(self):
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=self.mock_run(self.report())) as run:
            result = run_probe(**self.kwargs)
        command = run.call_args.args[0]
        options = run.call_args.kwargs
        self.assertEqual(command[:3], [str(self.python), "-B", str(self.checkout / "tools" / "boot_probe.py")])
        self.assertEqual(command[command.index("--obb") + 1], str(self.obb))
        self.assertEqual(command[command.index("--resources") + 1], str(self.resources))
        self.assertEqual(command[command.index("--save-dir") + 1], str(result.save_dir))
        self.assertEqual(command[command.index("--output") + 1], str(result.report_path))
        self.assertNotIn("--control-script", command)
        self.assertNotIn("--replay-clock", command)
        self.assertNotIn("--battle-trace", command)
        self.assertEqual(options["cwd"], self.checkout)
        self.assertFalse(options["shell"])
        self.assertEqual(options["timeout"], 30)
        self.assertEqual(Path(options["stdout"].name), result.run_dir / "probe.log")
        self.assertEqual(options["stderr"], subprocess.STDOUT)
        self.assertEqual(command[command.index("--instructions") + 1], "0")
        self.assertTrue(result.process_success)
        self.assertFalse(result.checkpoints_verified)
        self.assertEqual(result.presented_frames, 10)
        self.assertEqual(self.obb.read_bytes(), self.obb.name.encode())
        provenance = json.loads((result.run_dir / "provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(provenance["format"], "ffarchitect.ffdeus-run/1")
        self.assertEqual(provenance["input_sha256"]["obb"], result.archive_sha256)
        self.assertEqual(provenance["process_outcome"], {"exit_code": 0})
        self.assertTrue(provenance["post_run_input_integrity"])
        self.assertEqual(provenance["checkpoint_status"], "not_verified")

    def test_initial_save_is_copied_and_identified_without_modifying_source(self):
        source = self.root / "source-saves"
        source.mkdir()
        for name in ("ffl.bin", "save.bin"):
            (source / name).write_bytes(name.encode())

        def execute(command, **kwargs):
            output = Path(command[command.index("--output") + 1])
            save_dir = output.parent / "saves"
            for name in ("ffl.bin", "save.bin"):
                self.assertEqual((save_dir / name).read_bytes(), name.encode())
            (save_dir / "save.bin").write_bytes(b"modified only in copy")
            output.write_text(json.dumps(self.report()), encoding="utf-8")
            return SimpleNamespace(returncode=0)

        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=execute):
            result = run_probe(**self.kwargs, initial_save_dir=source)
        self.assertEqual((source / "save.bin").read_bytes(), b"save.bin")
        self.assertEqual(dict(result.initial_save_sha256)["save.bin"],
                         hashlib.sha256(b"save.bin").hexdigest())

    def test_replay_and_capture_options(self):
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=self.mock_run(self.report(), capture=True)) as run:
            result = run_probe(**self.kwargs, control_script=self.script, input_bridge=self.bridge,
                               native_graphics=self.native, replay_clock=True, battle_trace=True,
                               capture=True, capture_frames=(2, 9))
        command = run.call_args.args[0]
        for flag, path in (("--control-script", self.script), ("--input-bridge", self.bridge),
                           ("--native-graphics", self.native), ("--capture", result.capture_path)):
            self.assertEqual(command[command.index(flag) + 1], str(path))
        self.assertEqual(command[command.index("--capture-frames") + 1], "2,9")
        self.assertEqual(command[command.index("--audio") + 1], "timed")
        self.assertIn("--replay-clock", command)
        self.assertIn("--battle-trace", command)
        self.assertFalse(result.checkpoints_verified)

    def test_raw_touch_replay_and_live_controls(self):
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=self.mock_run(self.report())) as run:
            result = run_probe(**self.kwargs, touch_script=self.script,
                               replay_clock=True, live_status=True)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("--touch-script") + 1], str(self.script))
        self.assertEqual(command[command.index("--live-status") + 1], str(result.run_dir / "status.json"))
        self.assertEqual(command[command.index("--stop-file") + 1], str(result.run_dir / "stop"))
        self.assertIn("--replay-clock", command)

    def test_records_provenance_and_rejects_changed_inputs(self):
        (self.resources / "resource.dat").write_bytes(b"resource")
        source = self.root / "source-saves"
        source.mkdir()
        for name in ("ffl.bin", "save.bin"):
            (source / name).write_bytes(name.encode())
        expectations = self.root / "expected.json"
        expectations.write_text('{"checkpoint": "expected"}', encoding="utf-8")
        manifest = self.root / "manifest.json"
        manifest.write_text("{}", encoding="utf-8")
        def execute(command, **kwargs):
            output = Path(command[command.index("--output") + 1])
            output.write_text(json.dumps(self.report()), encoding="utf-8")
            (self.resources / "resource.dat").write_bytes(b"changed")
            return SimpleNamespace(returncode=0)
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=execute):
            with self.assertRaisesRegex(FFDeusError, "changed"):
                run_probe(**self.kwargs, control_script=self.script, input_bridge=self.bridge,
                          initial_save_dir=source, original_obb=self.obb, build_manifest=manifest,
                          expectations=expectations)
        provenance = json.loads((self.root / "run" / "provenance.json").read_text(encoding="utf-8"))
        self.assertFalse(provenance["post_run_input_integrity"])
        self.assertEqual(provenance["expected_checkpoints"], {"checkpoint": "expected"})
        self.assertEqual(provenance["input_sha256"]["original_obb"], provenance["input_sha256"]["obb"])
        self.assertEqual(provenance["initial_saves_sha256"]["save.bin"], hashlib.sha256(b"save.bin").hexdigest())
        self.assertEqual(provenance["resources_sha256"]["resource.dat"], hashlib.sha256(b"resource").hexdigest())
        self.assertEqual(provenance["input_sha256"]["input_bridge"], hashlib.sha256(self.bridge.read_bytes()).hexdigest())

    def test_invalid_options_are_rejected_before_creation(self):
        cases = [
            dict(frames=0), dict(frames=True), dict(frames=100001),
            dict(timeout=0), dict(timeout=float("inf")), dict(timeout=float("nan")),
            dict(graphics="other"), dict(control_script=self.script),
            dict(input_bridge=self.bridge), dict(replay_clock=True), dict(battle_trace=True),
            dict(control_script=self.script, input_bridge=self.bridge, battle_trace=True),
            dict(touch_script=self.script, control_script=self.script, input_bridge=self.bridge),
            dict(touch_script=self.script, replay_clock=True, battle_trace=True),
            dict(graphics="stop", capture=True), dict(capture_frames=(1,)),
            dict(capture=True, capture_frames=(10,)), dict(capture=True, capture_frames=(1, 1)),
            dict(capture=True, capture_frames=(True,)),
        ]
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run") as run:
            for case in cases:
                with self.subTest(case=case), self.assertRaises(ValueError):
                    run_probe(**(self.kwargs | case))
                self.assertFalse((self.root / "run").exists())
            run.assert_not_called()

    def test_existing_and_overlapping_run_dirs_are_rejected(self):
        existing = self.root / "existing"
        existing.mkdir()
        sentinel = existing / "keep"
        sentinel.write_text("unchanged", encoding="utf-8")
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run") as run:
            for target in (existing, self.checkout / "run", self.resources / "run",
                           self.root, self.obb):
                with self.subTest(target=target), self.assertRaises((ValueError, FFDeusError)):
                    run_probe(**(self.kwargs | dict(run_dir=target)))
            run.assert_not_called()
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "unchanged")

    def test_symlink_parent_cannot_escape_isolation(self):
        alias = self.root / "alias"
        try:
            alias.symlink_to(self.resources, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        with self.assertRaises(ValueError):
            run_probe(**(self.kwargs | dict(run_dir=alias / "run")))
        self.assertFalse((self.resources / "run").exists())

    def test_process_failures_and_timeout_are_explicit(self):
        for failure, message in ((SimpleNamespace(returncode=2), "code 2"),
                                 (subprocess.TimeoutExpired("probe", 30), "timeout"),
                                 (OSError("cannot launch"), "could not start")):
            with self.subTest(message=message):
                run_dir = self.root / message.replace(" ", "-")
                with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=(
                        failure if isinstance(failure, Exception) else None),
                        return_value=failure):
                    with self.assertRaisesRegex(FFDeusError, message):
                        run_probe(**(self.kwargs | dict(run_dir=run_dir)))
                self.assertTrue((run_dir / "saves").is_dir())

    def test_invalid_or_missing_reports_fail(self):
        cases = [
            None, [], self.report(schema_version=2), self.report(frame_budget=9),
            self.report(library_sha256="wrong"), self.report(archive={"sha256": "wrong"}),
            self.report(stop_reason="stopped"), self.report(graphics=None),
            self.report(graphics={"presented_frames": True}),
        ]
        for index, report in enumerate(cases):
            with self.subTest(report=report):
                with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=self.mock_run(report)):
                    with self.assertRaises(FFDeusError):
                        run_probe(**(self.kwargs | dict(run_dir=self.root / f"bad-{index}")))
        def malformed(command, **kwargs):
            Path(command[command.index("--output") + 1]).write_text("{", encoding="utf-8")
            return SimpleNamespace(returncode=0)
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=malformed):
            with self.assertRaisesRegex(FFDeusError, "malformed"):
                run_probe(**(self.kwargs | dict(run_dir=self.root / "malformed")))

    def test_missing_requested_capture_fails_and_early_completion_is_not_verified(self):
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=self.mock_run(self.report())):
            with self.assertRaisesRegex(FFDeusError, "captures"):
                run_probe(**self.kwargs, capture=True)
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run",
                   side_effect=self.mock_run(self.report(graphics={"presented_frames": 2}))):
            result = run_probe(**(self.kwargs | dict(run_dir=self.root / "early")))
        self.assertEqual(result.presented_frames, 2)
        self.assertFalse(result.checkpoints_verified)

    def test_cli_help(self):
        result = subprocess.run([sys.executable, "-m", "ffarchitect.games.ffd.ffdeus", "--help"],
                                cwd=ROOT, capture_output=True, text=True, check=True)
        self.assertIn("--touch-script", result.stdout)
        self.assertIn("--live-status", result.stdout)

    def test_stop_graphics_report(self):
        with patch("ffarchitect.games.ffd.ffdeus.subprocess.run", side_effect=self.mock_run(self.report(graphics=None))):
            result = run_probe(**self.kwargs, graphics="stop")
        self.assertIsNone(result.presented_frames)
        self.assertFalse(result.checkpoints_verified)


if __name__ == "__main__":
    unittest.main()
