"""Orchestrate the reviewed FFDeus tile scenario without touching an open project."""
from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ... import __version__
from .android_versions import assess_android
from .ffdeus import run_probe, _revision, _sha256, _resource_hashes
from .obb_build import build_obb
from .project import Project
from .tile_scenario import verify_replay_set, ORIGINAL_LIBRARY_SHA256, ORIGINAL_OBB_SHA256
from ...core.paths import checkout_root

SCENARIO_ID = "ffdeus-tile-0-0-1"
MAP_KEY = "0:0:1"
LAYER, X, Y, BEFORE, AFTER = 0, 66, 81, 32, 0
FRAMES = 1800
CAPTURE_FRAMES = (1320, 1550)
EXPECTATIONS = checkout_root() / "scenarios" / (SCENARIO_ID + ".json")


@dataclass(frozen=True)
class TileRunConfig:
    source: Path
    original_obb: Path
    checkout: Path
    python: Path
    library: Path
    resources: Path
    native_graphics: Path
    input_bridge: Path
    control_script: Path
    initial_save_dir: Path
    output_parent: Path
    timeout: float = 600


@dataclass(frozen=True)
class TileRunResult:
    directory: Path
    summary: dict
    local_error: str | None = None


class _Cancelled(Exception):
    pass


def _preflight(config: TileRunConfig) -> dict[str, Path]:
    """Resolve all inputs before creating output; keep evidence outside checkouts."""
    if (isinstance(config.timeout, bool) or not isinstance(config.timeout, (float, int))
            or not math.isfinite(config.timeout) or not 0 < config.timeout <= 3600):
        raise ValueError("Per-replay timeout must be greater than zero and at most 3600 seconds")
    folders = ("source", "checkout", "resources", "initial_save_dir", "output_parent")
    files = ("original_obb", "python", "library", "native_graphics", "input_bridge", "control_script")
    paths = {}
    for name in folders + files:
        value = Path(getattr(config, name)).expanduser().resolve(strict=True)
        if not (value.is_dir() if name in folders else value.is_file()):
            raise ValueError(f"{name} must be an existing {'directory' if name in folders else 'file'}")
        paths[name] = value
    parent = paths["output_parent"]
    protected = [paths[name] for name in folders if name != "output_parent"]
    protected.append(checkout_root())
    if any(parent == p or p in parent.parents for p in protected):
        raise ValueError("Choose an output parent outside source, save, resource and repository directories")
    if not (paths["checkout"] / "tools" / "boot_probe.py").is_file():
        raise ValueError("FFDeus checkout does not contain tools/boot_probe.py")
    for name in ("ffl.bin", "save.bin"):
        p = paths["initial_save_dir"] / name
        if p.is_symlink() or not p.is_file() or p.stat().st_size > 16 * 1024 * 1024:
            raise ValueError("Supply the prepared test-save directory containing regular ffl.bin and save.bin files")
    if not EXPECTATIONS.is_file():
        raise ValueError("Bundled tile expectations are missing")
    return paths


def check_tile_environment(config: TileRunConfig) -> dict:
    """Check prerequisites, not gameplay. No builds or original-engine launches."""
    checks = []

    def add(name, passed, detail):
        checks.append({"check": name, "status": "pass" if passed else "blocked", "detail": detail})

    try:
        paths = _preflight(config)
    except (OSError, ValueError) as exc:
        # Keep absolute paths and raw errors in local UI only.
        add("paths", False, str(exc))
        return {"format": "ffarchitect.verification-preflight/1", "status": "blocked", "checks": checks}
    add("paths", True, "Required paths and prepared save files exist")

    def verify(name, predicate, good, bad):
        try:
            passed = bool(predicate())
            add(name, passed, good if passed else bad)
        except (OSError, ValueError, KeyError) as exc:
            add(name, False, f"{bad}: {exc}")

    verify("original_library", lambda: _sha256(paths["library"]) == ORIGINAL_LIBRARY_SHA256,
           "Matches reviewed Android ARM64 library", "Library fingerprint does not match")
    verify("original_obb", lambda: _sha256(paths["original_obb"]) == ORIGINAL_OBB_SHA256,
           "Matches reviewed original OBB", "Original OBB fingerprint does not match")
    verify("source", lambda: "fixed_map_tiles" in assess_android(paths["source"]).operations,
           "Source is authorized for tile editing", "Source is not authorized for tile editing")

    def clean_checkout():
        revision = _revision(paths["checkout"])
        return (revision.get("dirty") is False
                and isinstance(revision.get("revision"), str)
                and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision["revision"]) is not None)

    verify("ffdeus_revision", clean_checkout, "FFDeus checkout has a clean identified revision",
           "FFDeus checkout must have a clean identified revision")

    def resources_present():
        hashes = _resource_hashes(paths["resources"])
        return {"moogle.png", "r_chocobo.png", "person.anmb2"}.issubset(hashes)

    verify("resources", resources_present, "Required raw resources exist",
           "Required raw resources are missing or unsafe")

    def same_replay():
        reference = paths["checkout"] / "tests" / "fixtures" / "load_first_slot_controls.json"
        return (json.loads(reference.read_text(encoding="utf-8-sig"))
                == json.loads(paths["control_script"].read_text(encoding="utf-8-sig")))

    verify("control_replay", same_replay, "Replay matches the clean checkout's first-slot fixture",
           "Select the documented first-slot replay fixture (or an equivalent JSON copy)")
    # Conservative lower bound, not a guarantee: temporary extracted copies can need more space.
    verify("disk_space", lambda: shutil.disk_usage(paths["output_parent"]).free
           >= 3 * paths["original_obb"].stat().st_size,
           "At least three original OBB sizes free; temporary assets may require more",
           "Insufficient free space for the two output OBBs and temporary files")
    status = "pass" if all(c["status"] == "pass" for c in checks) else "blocked"
    return {"format": "ffarchitect.verification-preflight/1", "status": status, "checks": checks,
            "scope": "Prerequisites only; the prepared save's gameplay state and runtime dependencies still require execution."}


def _checkpoint_summary(result: dict, frame: int) -> dict:
    # Explicit allowlist: no local paths, screenshots, save contents, logs or arbitrary metadata.
    return {
        "frame": frame,
        "status": result["status"],
        "evidence": result["evidence"],
        "baseline_equals_unchanged": result["baseline_equals_unchanged"],
        "changed_pixels": result["changed_pixels"],
        "changes_outside_allowed_rectangles": result["changes_outside_allowed_rectangles"],
        "sample_matches": result["sample_matches"],
        "runtime_revision": result["runtime_revision"],
        "archive_sha256": result["archive_sha256"],
        "build_reports_sha256": result["build_reports_sha256"],
        "input_sha256": result["input_sha256"],
        "initial_saves_sha256": result["initial_saves_sha256"],
    }


def run_tile_scenario(config: TileRunConfig, *,
                      progress: Callable[[str], None] | None = None,
                      cancelled: Callable[[], bool] | None = None) -> TileRunResult:
    """Build and run all three variants; checkpoint outcomes alone determine a pass.

    The caller must close the original game before copying the prepared test saves.
    Cancellation is cooperative between phases, not an interrupt of an active
    build/probe. Each probe retains its own independent wall-clock timeout.
    """
    paths = _preflight(config)
    root = Path(tempfile.mkdtemp(prefix="ffarchitect-tile-", dir=paths["output_parent"]))
    summary = {
        "format": "ffarchitect.verification-summary/1",
        "ffarchitect_version": __version__,
        "scenario_id": SCENARIO_ID,
        "backend": "ffdeus",
        "status": "blocked",
        "reason": "not_completed",
        "edit": {"map": MAP_KEY, "layer": LAYER, "x": X, "y": Y, "before": BEFORE, "after": AFTER},
        "frame_budget": FRAMES,
        "checkpoints": [],
        "evidence": [],
        "other_backends": {"ffseraph": "not_run", "retail_android": "not_run", "fflmod_android": "not_run"},
        "scope": "One bounded original-engine tile replay; not retail-device or FFSeraph compatibility.",
    }
    step = "preflight"
    local_error = None

    def begin(name: str) -> None:
        nonlocal step
        step = name
        if cancelled is not None and cancelled():
            raise _Cancelled()
        if progress is not None:
            progress(name)

    try:
        begin("preflight")
        preflight = check_tile_environment(config)
        if preflight["status"] != "pass":
            failed = [c["check"] for c in preflight["checks"] if c["status"] != "pass"]
            raise ValueError("Environment preflight blocked: " + ", ".join(failed))
        begin("prepare_project")
        project = Project(paths["source"])
        if project.map(MAP_KEY).tile(LAYER, X, Y) != BEFORE:
            raise ValueError("The original test cell does not contain the expected tile")
        project.paint(MAP_KEY, LAYER, X, Y, AFTER)
        project_path = root / "tile.ffarchitect"
        project.save(project_path)

        begin("build_unchanged")
        unchanged_dir = root / "unchanged-build"
        unchanged = build_obb(original=paths["original_obb"], source=paths["source"],
                              destination=unchanged_dir)
        if unchanged["changed_files"] != []:
            raise ValueError("Unchanged repack unexpectedly declares edits")

        begin("build_edited")
        edited_dir = root / "edited-build"
        edited = build_obb(original=paths["original_obb"], source=paths["source"],
                           destination=edited_dir, project=project_path)
        changes = edited["changed_files"]
        if (len(changes) != 1 or changes[0]["file"] != "mpk0_0.dat"
                or changes[0]["source_sha256"] == changes[0]["output_sha256"]):
            raise ValueError("Tile project does not produce the expected single changed map pack")

        common = {name: paths[name] for name in (
            "python", "checkout", "library", "resources", "native_graphics",
            "input_bridge", "control_script", "initial_save_dir", "original_obb")}
        common.update(frames=FRAMES, timeout=config.timeout, fps=0, capture=True,
                      capture_frames=CAPTURE_FRAMES, replay_clock=True, battle_trace=True,
                      expectations=EXPECTATIONS, scenario_id=SCENARIO_ID)
        unchanged_report = unchanged_dir / "ffarchitect-obb-report.json"
        edited_report = edited_dir / "ffarchitect-obb-report.json"
        runs = (
            ("original", paths["original_obb"], None),
            ("unchanged", unchanged_dir / "main.obb", unchanged_report),
            ("edited", edited_dir / "main.obb", edited_dir / "ffarchitect-compatibility.json"),
        )
        for name, archive, manifest in runs:
            begin("replay_" + name)
            run_probe(**common, obb=archive, run_dir=root / name, build_manifest=manifest)

        for frame in CAPTURE_FRAMES:
            begin("verify_" + str(frame))
            result = verify_replay_set(expectations=EXPECTATIONS, original_run=root / "original",
                                       unchanged_run=root / "unchanged", edited_run=root / "edited",
                                       unchanged_obb_report=unchanged_report,
                                       edited_obb_report=edited_report, frame=frame)
            summary["checkpoints"].append(_checkpoint_summary(result, frame))
        passed = all(c["status"] == "pass" and
                     "ffdeus_original_engine_verified" in c["evidence"]
                     for c in summary["checkpoints"])
        summary["status"] = "pass" if passed else "fail"
        summary["reason"] = "all_checkpoints_passed" if passed else "checkpoint_mismatch"
        if passed:
            summary["evidence"] = ["ffdeus_original_engine_verified"]
    except _Cancelled:
        summary["reason"] = "cancelled_between_phases"
        summary["stopped_at"] = step
    except Exception as exc:
        # Worker boundary: preserve diagnostics locally, never leak local paths into the shareable summary.
        local_error = f"{type(exc).__name__}: {exc}"
        summary["reason"] = "phase_error"
        summary["stopped_at"] = step
        summary["error_type"] = type(exc).__name__
        (root / "runner-error.txt").write_text(local_error + "\n", encoding="utf-8")
    (root / "verification-summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                                     encoding="utf-8")
    return TileRunResult(root, summary, local_error)
