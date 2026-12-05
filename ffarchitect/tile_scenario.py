"""Bounded local checkpoint comparison for FFDeus tile replay captures."""
from __future__ import annotations

import json
import hashlib
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ORIGINAL_LIBRARY_SHA256 = "4c6dec4cec9cb58dddcb85a7dd70e289356d55564902949da2a21844b38ef93e"
ORIGINAL_OBB_SHA256 = "32821a2af97dcbf4b5fbe28838c2281091e6d46fa7035907f2fba59e48510778"

def compare_tile_checkpoint(scenario: dict, original: Path, unchanged: Path, edited: Path) -> dict:
    """Compare one three-way checkpoint; no pixel equality is required across runtimes."""
    if not isinstance(scenario, dict) or scenario.get("format") != "ffarchitect.tile-checkpoint/1":
        raise ValueError("Unsupported tile checkpoint format")
    size = scenario.get("image_size")
    rects = scenario.get("allowed_rectangles")
    sample = scenario.get("sample")
    minimum = scenario.get("minimum_changed_pixels")
    if (not isinstance(size, list) or len(size) != 2 or any(type(v) is not int or v <= 0 for v in size)
            or not isinstance(rects, list) or not rects or type(minimum) is not int or minimum < 1
            or not isinstance(sample, dict)):
        raise ValueError("Invalid tile checkpoint expectations")
    for rect in rects:
        if (not isinstance(rect, list) or len(rect) != 4 or any(type(v) is not int for v in rect)
                or not (0 <= rect[0] < rect[2] <= size[0] and 0 <= rect[1] < rect[3] <= size[1])):
            raise ValueError("Invalid allowed rectangle")
    xy, after = sample.get("position"), sample.get("edited_rgb")
    if (not isinstance(xy, list) or len(xy) != 2 or any(type(v) is not int for v in xy)
            or not (0 <= xy[0] < size[0] and 0 <= xy[1] < size[1])
            or not any(r[0] <= xy[0] < r[2] and r[1] <= xy[1] < r[3] for r in rects)
            or not isinstance(after, list) or len(after) != 3
            or any(type(v) is not int or not 0 <= v <= 255 for v in after)):
        raise ValueError("Invalid expected sample")
    images = []
    for path in (original, unchanged, edited):
        with Image.open(path) as image:
            images.append(image.convert("RGB"))
    if any(list(image.size) != size for image in images):
        raise ValueError("Capture dimensions do not match checkpoint")
    baseline, repack, changed = images
    identical = ImageChops.difference(baseline, repack).getbbox() is None
    diff = ImageChops.difference(baseline, changed).convert("RGB")
    # RGB-to-luma can round a one-level blue difference to zero.
    channels = [channel.point(lambda p: 255 if p else 0) for channel in diff.split()]
    changed_mask = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    allowed = Image.new("L", baseline.size, 0)
    draw = ImageDraw.Draw(allowed)
    for x1, y1, x2, y2 in rects:
        draw.rectangle((x1, y1, x2 - 1, y2 - 1), fill=255)
    outside = ImageChops.subtract(changed_mask, allowed).getbbox()
    changed_pixels = changed_mask.histogram()[255]
    original_pixel, edited_pixel = baseline.getpixel(tuple(xy)), changed.getpixel(tuple(xy))
    sample_matches = edited_pixel == tuple(after) and original_pixel != edited_pixel
    passed = identical and outside is None and changed_pixels >= minimum and sample_matches
    return {"format": "ffarchitect.tile-result/1", "status": "pass" if passed else "fail",
            "baseline_equals_unchanged": identical, "changed_pixels": changed_pixels,
            "changes_outside_allowed_rectangles": outside is not None, "sample_matches": sample_matches,
            "evidence": [],
            "scope": "Capture comparison only; input identities and process provenance must be verified separately."}


def load_checkpoint(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_replay_set(*, expectations: Path, original_run: Path, unchanged_run: Path,
                      edited_run: Path, unchanged_obb_report: Path,
                      edited_obb_report: Path, frame: int) -> dict:
    """Verify local run provenance and one comparable three-way checkpoint."""
    if type(frame) is not int or frame < 0:
        raise ValueError("Frame must be a nonnegative integer")
    expected = load_checkpoint(expectations)
    expected_hash = _file_hash(Path(expectations))
    folders = [Path(p) for p in (original_run, unchanged_run, edited_run)]
    metadata = [json.loads((p / "provenance.json").read_text(encoding="utf-8")) for p in folders]
    if any(not isinstance(run, dict) for run in metadata):
        raise ValueError("Invalid FFDeus provenance object")
    reference = metadata[0]
    if (reference.get("format") != "ffarchitect.ffdeus-run/1"
            or not reference.get("scenario_id")
            or reference.get("backend") != "ffdeus"):
        raise ValueError("Missing or invalid FFDeus scenario provenance")
    revisions = reference.get("revisions")
    ffdeus = revisions.get("ffdeus") if isinstance(revisions, dict) else None
    if (not isinstance(ffdeus, dict)
            or not isinstance(ffdeus.get("revision"), str)
            or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", ffdeus["revision"])
            or ffdeus.get("dirty") is not False):
        raise ValueError("FFDeus revision must be identified and clean")
    config = reference.get("configuration", {})
    saves = reference.get("initial_saves_sha256")
    resources = reference.get("resources_sha256")
    is_hash = lambda value: isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
    if (not isinstance(config, dict) or type(config.get("frames")) is not int
            or not isinstance(config.get("capture_frames"), list)
            or config.get("replay_clock") is not True or config.get("battle_trace") is not True
            or frame not in config.get("capture_frames", [])
            or not isinstance(saves, dict) or set(saves) != {"ffl.bin", "save.bin"}
            or not all(is_hash(v) for v in saves.values())
            or not isinstance(resources, dict) or not all(is_hash(v) for v in resources.values())):
        raise ValueError("Scenario requires replay clock, trace, initial saves and the requested capture")
    common_inputs = ("library", "python", "adapter", "probe", "control_script", "input_bridge",
                     "native_graphics", "original_obb", "expectations")
    inputs = reference.get("input_sha256")
    if (not isinstance(inputs, dict) or any(not is_hash(inputs.get(name)) for name in common_inputs)
            or inputs["original_obb"] != inputs.get("obb")
            or inputs["original_obb"] != ORIGINAL_OBB_SHA256
            or inputs["library"] != ORIGINAL_LIBRARY_SHA256
            or inputs["expectations"] != expected_hash
            or reference.get("expected_checkpoints") != expected):
        raise ValueError("Original replay input identities or expectations are incomplete")
    for folder, run in zip(folders, metadata):
        hashes = run.get("input_sha256")
        revisions = run.get("revisions")
        if not isinstance(hashes, dict) or not isinstance(revisions, dict):
            raise ValueError("Replay input identities are invalid")
        if (run.get("format") != reference["format"] or run.get("scenario_id") != reference["scenario_id"]
                or run.get("backend") != "ffdeus" or revisions.get("ffdeus") != ffdeus
                or run.get("configuration") != config
                or run.get("resources_sha256") != reference.get("resources_sha256")
                or run.get("initial_saves_sha256") != reference["initial_saves_sha256"]
                or run.get("expected_checkpoints") != expected
                or not is_hash(hashes.get("obb"))
                or any(hashes.get(name) != inputs[name] for name in common_inputs)
                or run.get("process_outcome") != {"exit_code": 0}
                or run.get("post_run_input_integrity") is not True
                or run.get("presented_frames") != config.get("frames")):
            raise ValueError("Replay provenance differs or execution did not complete")
        artifacts = run.get("artifacts", {})
        if not isinstance(artifacts, dict):
            raise ValueError("Invalid replay artifact inventory")
        capture = f"capture-{frame}.png"
        for name in ("report.json", capture):
            if not is_hash(artifacts.get(name)) or _file_hash(folder / name) != artifacts[name]:
                raise ValueError(f"Replay artifact hash mismatch: {name}")
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        if not isinstance(report, dict) or not all(isinstance(report.get(k), dict)
                for k in ("input_source", "archive", "guest_clock", "graphics")):
            raise ValueError("Invalid FFDeus report")
        source = report.get("input_source", {})
        if (report.get("schema_version") != 1 or report.get("frame_budget") != config["frames"]
                or report["graphics"].get("presented_frames") != config["frames"]
                or report.get("library_sha256") != inputs["library"]
                or report.get("archive", {}).get("sha256") != hashes.get("obb")
                or report.get("stop_reason") is not None
                or report.get("guest_clock", {}).get("mode") != "scripted 30 Hz"
                or source.get("kind") != "scripted native controls"
                or source.get("physical_input") is not False
                or type(source.get("snapshots_declared")) is not int
                or source["snapshots_declared"] <= 0
                or source.get("snapshots_declared") != source.get("snapshots_applied")):
            raise ValueError("FFDeus report does not match replay provenance")
    reports = [json.loads(Path(p).read_text(encoding="utf-8"))
               for p in (unchanged_obb_report, edited_obb_report)]
    for run, report in zip(metadata[1:], reports):
        if (not isinstance(report, dict) or report.get("format") != "ffarchitect-obb-build/1"
                or report.get("original_obb_sha256") != inputs["original_obb"]
                or report.get("entry_count") != 2533
                or report.get("structural_verification") != "all payloads independently re-extracted"
                or report.get("output_obb_sha256") != run["input_sha256"]["obb"]):
            raise ValueError("OBB build report does not match replay")
    changes = reports[1].get("changed_files")
    if (reports[0].get("changed_files") != []
            or metadata[1]["input_sha256"]["build_manifest"] != _file_hash(Path(unchanged_obb_report))
            or not isinstance(changes, list) or len(changes) != 1
            or not isinstance(changes[0], dict)
            or not isinstance(changes[0].get("file"), str)
            or not re.fullmatch(r"mpk\d+_\d+\.dat", changes[0]["file"])
            or changes[0].get("archive_entry") != changes[0]["file"]
            or not is_hash(changes[0].get("source_sha256"))
            or not is_hash(changes[0].get("output_sha256"))
            or changes[0]["source_sha256"] == changes[0]["output_sha256"]
            or not is_hash(reports[1].get("build_manifest_sha256"))
            or reports[1].get("build_manifest_sha256") != metadata[2]["input_sha256"]["build_manifest"]):
        raise ValueError("OBB build manifest binding is incomplete")
    result = compare_tile_checkpoint(expected, *(p / f"capture-{frame}.png" for p in folders))
    result["scenario_id"] = reference["scenario_id"]
    result["frame"] = frame
    result["evidence"] = ["ffdeus_original_engine_verified"] if result["status"] == "pass" else []
    result["expected"] = expected
    result["runtime_revision"] = ffdeus["revision"]
    result["android_version"] = "1.1.9-associated"
    result["initial_saves_sha256"] = saves
    result["input_sha256"] = {name: inputs[name] for name in common_inputs}
    result["archive_sha256"] = [run["input_sha256"]["obb"] for run in metadata]
    result["build_reports_sha256"] = [_file_hash(Path(unchanged_obb_report)),
                                       _file_hash(Path(edited_obb_report))]
    result["capture_refs"] = [str(p / f"capture-{frame}.png") for p in folders]
    result["process_outcomes"] = [run["process_outcome"] for run in metadata]
    result["scope"] = ("Bounded captured-pixel comparison with matched local FFDeus replay provenance; "
                       "not unmodified retail Android or FFSeraph verification.")
    return result
