"""Run an isolated FFDeus boot probe; a successful probe is not a gameplay check.

All paths are supplied by the caller. Reports, saves and optional captures remain
in the newly created local run directory, and subprocess output is discarded.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


class FFDeusError(RuntimeError):
    """Probe execution or report validation failed."""


@dataclass(frozen=True)
class ProbeResult:
    run_dir: Path
    report_path: Path
    save_dir: Path
    capture_path: Path | None
    frame_budget: int
    presented_frames: int | None
    library_sha256: str
    archive_sha256: str
    initial_save_sha256: tuple[tuple[str, str], ...]
    process_success: bool = True
    checkpoints_verified: bool = False


def _file(path: Path | str, label: str) -> Path:
    try:
        result = Path(path).resolve(strict=True)
        if not result.is_file():
            raise ValueError(f"{label} must be a file")
        return result
    except OSError as exc:
        raise ValueError(f"{label} is not an existing file") from exc


def _directory(path: Path | str, label: str) -> Path:
    try:
        result = Path(path).resolve(strict=True)
        if not result.is_dir():
            raise ValueError(f"{label} must be a directory")
        return result
    except OSError as exc:
        raise ValueError(f"{label} is not an existing directory") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _report(path: Path, frames: int, graphics: str, library_hash: str,
            archive_hash: str) -> int | None:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise FFDeusError("FFDeus report missing or malformed") from exc
    if not isinstance(report, dict):
        raise FFDeusError("FFDeus report must be an object")
    if (type(report.get("schema_version")) is not int or report["schema_version"] != 1
            or type(report.get("frame_budget")) is not int or report["frame_budget"] != frames
            or "stop_reason" not in report
            or not (report["stop_reason"] is None or isinstance(report["stop_reason"], str))
            or report.get("library_sha256") != library_hash
            or not isinstance(report.get("archive"), dict)
            or report["archive"].get("sha256") != archive_hash
            or "graphics" not in report):
        raise FFDeusError("FFDeus report has invalid schema, budget or input hashes")
    if report["stop_reason"] is not None:
        raise FFDeusError("FFDeus reported a stop reason; inspect the local report")
    summary = report["graphics"]
    if graphics == "stop":
        if summary is not None:
            raise FFDeusError("FFDeus report has unexpected graphics data")
        return None
    if (not isinstance(summary, dict) or type(summary.get("presented_frames")) is not int
            or not 0 <= summary["presented_frames"] <= frames):
        raise FFDeusError("FFDeus report has invalid graphics data")
    return summary["presented_frames"]


def run_probe(*, python: Path | str, checkout: Path | str, library: Path | str,
              obb: Path | str, resources: Path | str, run_dir: Path | str,
              frames: int, timeout: float, graphics: str = "opengl",
              native_graphics: Path | str | None = None,
              control_script: Path | str | None = None,
              touch_script: Path | str | None = None,
              input_bridge: Path | str | None = None,
              replay_clock: bool = False, battle_trace: bool = False,
              capture: bool = False, capture_frames: tuple[int, ...] = (),
              initial_save_dir: Path | str | None = None, fps: float = 30,
              live_status: bool = False) -> ProbeResult:
    """Run one bounded probe. ``timeout`` is the whole-process wall-clock limit.

    The parent of ``run_dir`` must exist; the run directory itself must not.
    If supplied, the two initial save files are copied into the isolated run.
    Copy only while the original game is closed. A returned result never claims
    verified checkpoints: evaluate captures or observations independently.
    """
    if type(frames) is not int or not 1 <= frames <= 100000:
        raise ValueError("frames must be an integer between 1 and 100000")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite number")
    if graphics not in ("stop", "opengl"):
        raise ValueError("graphics must be stop or opengl")
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or not 0 <= fps <= 240:
        raise ValueError("fps must be finite and between 0 and 240")
    if any(type(x) is not bool for x in (replay_clock, battle_trace, capture, live_status)):
        raise ValueError("replay_clock, battle_trace, capture and live_status must be booleans")
    if bool(control_script) != bool(input_bridge):
        raise ValueError("control_script and input_bridge must be supplied together")
    if touch_script and (control_script or input_bridge):
        raise ValueError("touch_script and native controls cannot be combined")
    if replay_clock and not (control_script or touch_script):
        raise ValueError("replay_clock requires scripted input")
    if battle_trace and not (replay_clock and control_script):
        raise ValueError("battle_trace requires replay_clock and native control replay")
    if graphics != "opengl" and (native_graphics or control_script or touch_script or capture or capture_frames):
        raise ValueError("native graphics, replay and capture require opengl")
    if (not isinstance(capture_frames, (tuple, list)) or len(capture_frames) > 64
            or any(type(i) is not int or not 0 <= i < frames for i in capture_frames)
            or len(set(capture_frames)) != len(capture_frames)
            or (capture_frames and not capture)):
        raise ValueError("capture_frames require capture and unique indices within the frame budget")

    python_path = _file(python, "python")
    checkout_path = _directory(checkout, "checkout")
    probe = _file(checkout_path / "tools" / "boot_probe.py", "boot probe")
    library_path = _file(library, "library")
    obb_path = _file(obb, "obb")
    resources_path = _directory(resources, "resources")
    native_path = _file(native_graphics, "native graphics") if native_graphics else None
    control_path = _file(control_script, "control script") if control_script else None
    touch_path = _file(touch_script, "touch script") if touch_script else None
    bridge_path = _file(input_bridge, "input bridge") if input_bridge else None
    initial_path = _directory(initial_save_dir, "initial save directory") if initial_save_dir else None
    initial_files = []
    if initial_path:
        for name in ("ffl.bin", "save.bin"):
            path = initial_path / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 16 * 1024 * 1024:
                raise ValueError(f"Initial {name} must be a regular file no larger than 16 MiB")
            initial_files.append(path)
    supplied_run = Path(run_dir)
    parent = _directory(supplied_run.parent, "run directory parent")
    if supplied_run.name in ("", ".", ".."):
        raise ValueError("run directory must name a new directory")
    target = parent / supplied_run.name
    protected = (python_path, checkout_path, library_path, obb_path, resources_path,
                 native_path, control_path, touch_path, bridge_path, initial_path)
    if any(target == p or target in p.parents or p in target.parents
           for p in protected if p is not None):
        raise ValueError("run directory must be separate from all source inputs and checkout")

    library_hash, archive_hash = _sha256(library_path), _sha256(obb_path)
    try:
        target.mkdir(mode=0o700)
        save_dir = target / "saves"
        save_dir.mkdir(mode=0o700)
        initial_hashes = []
        for path in initial_files:
            data = path.read_bytes()
            if len(data) > 16 * 1024 * 1024:
                raise ValueError(f"Initial {path.name} exceeds 16 MiB")
            with (save_dir / path.name).open("xb") as stream:
                stream.write(data)
            initial_hashes.append((path.name, hashlib.sha256(data).hexdigest()))
    except OSError as exc:
        raise FFDeusError("cannot create an exclusive fresh run and save directory") from exc
    output = target / "report.json"
    capture_path = target / "capture.png" if capture else None
    command = [str(python_path), "-B", str(probe), "--library", str(library_path),
               "--obb", str(obb_path), "--resources", str(resources_path),
               "--frames", str(frames), "--graphics", graphics, "--audio", "timed",
               "--instructions", "0", "--fps", str(fps),
               "--save-dir", str(save_dir), "--output", str(output)]
    if native_path:
        command.extend(["--native-graphics", str(native_path)])
    if control_path:
        command.extend(["--input-bridge", str(bridge_path), "--control-script", str(control_path)])
    if touch_path:
        command.extend(["--touch-script", str(touch_path)])
    if replay_clock:
        command.append("--replay-clock")
    if battle_trace:
        command.append("--battle-trace")
    if capture_path:
        command.extend(["--capture", str(capture_path)])
    if capture_frames:
        command.extend(["--capture-frames", ",".join(str(i) for i in capture_frames)])
    if live_status:
        command.extend(["--live-status", str(target / "status.json"),
                        "--stop-file", str(target / "stop")])
    log_path = target / "probe.log"
    try:
        with log_path.open("xb") as log:
            completed = subprocess.run(command, cwd=checkout_path, shell=False, timeout=timeout,
                                       stdin=subprocess.DEVNULL, stdout=log,
                                       stderr=subprocess.STDOUT, check=False)
    except subprocess.TimeoutExpired as exc:
        raise FFDeusError(f"FFDeus exceeded the {timeout}s wall-clock timeout; run retained locally") from exc
    except OSError as exc:
        raise FFDeusError("could not start FFDeus; run retained locally") from exc
    if completed.returncode != 0:
        raise FFDeusError(f"FFDeus exited with code {completed.returncode}; inspect the local probe log and report")
    presented_frames = _report(output, frames, graphics, library_hash, archive_hash)
    if capture_path:
        captures = [capture_path, *(capture_path.with_name(f"capture-{i}.png") for i in capture_frames)]
        if any(not path.is_file() for path in captures):
            raise FFDeusError("FFDeus did not produce all requested local captures")
    return ProbeResult(target, output, save_dir, capture_path, frames, presented_frames,
                       library_hash, archive_hash, tuple(initial_hashes))


def main() -> None:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Run an isolated, local FFDeus probe")
    for name in ("python", "checkout", "library", "obb", "resources", "run-dir"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--frames", type=int, required=True)
    parser.add_argument("--timeout", type=float, required=True, help="whole-process timeout in seconds")
    parser.add_argument("--graphics", choices=("stop", "opengl"), default="opengl")
    parser.add_argument("--native-graphics", type=Path)
    parser.add_argument("--control-script", type=Path)
    parser.add_argument("--touch-script", type=Path)
    parser.add_argument("--input-bridge", type=Path)
    parser.add_argument("--initial-save-dir", type=Path)
    parser.add_argument("--fps", type=float, default=30)
    parser.add_argument("--replay-clock", action="store_true")
    parser.add_argument("--battle-trace", action="store_true")
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--capture-frames", type=int, nargs="+", default=[])
    parser.add_argument("--live-status", action="store_true")
    args = parser.parse_args()
    try:
        result = run_probe(**vars(args))
    except (ValueError, FFDeusError, OSError) as exc:
        print(f"FFDeus probe failed: {exc}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(asdict(result), indent=2, default=str))


if __name__ == "__main__":
    main()
