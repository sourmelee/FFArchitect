"""Rebuild a verified Android OBB from a source-bound FFArchitect folder build."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import struct
import tempfile
from pathlib import Path

from ffd.containers.obb import load_obb_as_dict, repack_obb

from .android_versions import ANDROID_119_OBB_SHA256, AUTHORIZED_OBB_SHA256, assess_android, _comparison_files
from .project import Project, publish_directory


ORIGINAL_OBB_SHA256 = ANDROID_119_OBB_SHA256


def _authorized(digest: str) -> bool:
    # A release's OBB and asset folder must also agree payload by payload
    # (checked below), so a 1.1.9 OBB cannot be combined with 1.2.0 assets.
    return digest == ORIGINAL_OBB_SHA256 or digest in AUTHORIZED_OBB_SHA256
_XOR = bytes(i ^ 0x14 for i in range(256))


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _inventory(path: Path) -> dict[str, tuple[int, int]]:
    """Validate the file table independently of FFOracle's permissive extractor."""
    size = path.stat().st_size
    with path.open("rb") as stream:
        def read(offset, length, decoded=True):
            if offset < 0 or length < 0 or offset + length > size:
                raise ValueError("OBB range exceeds container")
            stream.seek(offset)
            data = stream.read(length)
            if len(data) != length:
                raise ValueError("Short OBB read")
            return data.translate(_XOR) if decoded else data

        if size < 16 or read(0, 4, False) != b"FFDL":
            raise ValueError("Invalid OBB header")
        count = struct.unpack("<I", read(8, 4))[0]
        if not 1 <= count <= 100000 or 12 + 4 * (count + 1) > size:
            raise ValueError("Invalid OBB chunk count")
        chunks = struct.unpack(f"<{count + 1}I", read(12, 4 * (count + 1)))
        if (chunks[0] < 12 + 4 * (count + 1) or chunks[-1] > size
                or any(a > b for a, b in zip(chunks, chunks[1:]))):
            raise ValueError("Invalid OBB chunk bounds")
        fat = read(chunks[0], chunks[1] - chunks[0])
        if len(fat) < 20 or fat[:4] != b"FFDL":
            raise ValueError("Invalid OBB file table")
        version, records_end, strings_end, count = struct.unpack_from("<4I", fat, 4)
        if version != 0x10 or records_end != 20 + 24 * count or not records_end <= strings_end <= len(fat):
            raise ValueError("Invalid OBB file table bounds")
        result = {}
        lower_names = set()
        for i in range(count):
            name_offset, stored, decoded, chunk, relative, high = struct.unpack_from("<6I", fat, 20 + i * 24)
            at = records_end + name_offset
            if not records_end <= at < strings_end:
                raise ValueError("Invalid OBB entry name offset")
            length = fat[at]
            if at + length + 1 >= strings_end or fat[at + length + 1] != 0:
                raise ValueError("Invalid OBB entry name")
            try:
                name = fat[at + 1:at + 1 + length].decode("ascii")
            except UnicodeDecodeError as exc:
                raise ValueError("Unsupported OBB entry name") from exc
            if (not re.fullmatch(r"[A-Za-z0-9._-]+", name) or name in (".", "..")
                    or name.lower() in lower_names):
                raise ValueError("Ambiguous or unsupported OBB entry name")
            if not 1 <= chunk < len(chunks) - 1 or high or stored != decoded:
                raise ValueError("Unsupported OBB entry encoding")
            offset = chunks[chunk] + relative
            if offset > chunks[chunk + 1] or stored > chunks[chunk + 1] - offset:
                raise ValueError("OBB entry exceeds its chunk")
            lower_names.add(name.lower())
            result[name] = (offset, stored)
        return result


def _verify_payloads(path: Path, expected: dict[str, bytes]) -> None:
    entries = _inventory(path)
    if set(entries) != set(expected):
        raise ValueError("OBB entry inventory differs from expected payloads")
    with path.open("rb") as stream:
        for name, (offset, length) in entries.items():
            stream.seek(offset)
            data = stream.read(length)
            if len(data) != length or data.translate(_XOR) != expected[name]:
                raise ValueError(f"OBB payload verification failed: {name}")


def _tree(folder: Path) -> dict[str, Path]:
    result = {}
    names = set()
    def fail(error):
        raise error
    for root, dirs, files in os.walk(folder, onerror=fail):
        for name in dirs + files:
            entry = Path(root) / name
            metadata = entry.lstat()
            if entry.is_symlink() or getattr(metadata, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
                raise ValueError("Asset trees must not contain links or reparse points")
            if name in files:
                if not stat.S_ISREG(metadata.st_mode):
                    raise ValueError("Asset trees must contain only regular files")
                relative = entry.relative_to(folder).as_posix()
                if relative.lower() in names:
                    raise ValueError("Ambiguous asset filenames")
                names.add(relative.lower())
                result[relative] = entry
    return result


def _archive_name(filename: str) -> str:
    if re.fullmatch(r"msg(?:[0-9]|1[0-5])\.msd", filename):
        return filename[:-4] + ".dat"
    if re.fullmatch(r"mpk\d+_\d+\.dat", filename) or filename in ("boot_data.dat", "chara_set.dat"):
        return filename
    raise ValueError(f"Unsupported changed asset: {filename}")


def build_obb(*, original: Path, source: Path, destination: Path,
              project: Path | None = None) -> dict:
    """Publish a new directory containing a verified OBB and local JSON report."""
    source = Path(source).resolve(strict=True)
    original = Path(original).resolve(strict=True)
    destination = Path(destination).resolve()
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError("Output directory must not exist and its parent must exist")
    for path in (source, original):
        if destination == path or destination in path.parents or path in destination.parents:
            raise ValueError("Output directory must be separate from input paths")
    if not _authorized(_file_hash(original)):
        raise ValueError("Original OBB fingerprint does not match the authorized profile")
    if project is None:
        return _build_obb(original=original, source=source, destination=destination)
    project_path = Path(project).resolve(strict=True)
    if destination == project_path or destination in project_path.parents or project_path in destination.parents:
        raise ValueError("Output directory must be separate from the project")
    if not destination.parent.is_dir():
        raise ValueError("Output directory's parent must exist")
    project_hash = _file_hash(project_path)
    authoring = Project.load(project_path)
    if authoring.source != source:
        raise ValueError("Project source does not match the selected source")
    with tempfile.TemporaryDirectory(prefix=".ffarchitect-obb-", dir=destination.parent) as temp:
        built = Path(temp) / "assets"
        authoring.build(built)
        return _build_obb(original=original, source=source, destination=destination, built=built,
                          project_path=project_path, project_hash=project_hash)


def _build_obb(*, original: Path, source: Path, destination: Path,
               built: Path | None = None, project_path: Path | None = None,
               project_hash: str | None = None) -> dict:
    original = Path(original).resolve(strict=True)
    source = Path(source).resolve(strict=True)
    built = Path(built).resolve(strict=True) if built is not None else None
    destination = Path(destination).resolve()
    if not original.is_file() or not source.is_dir() or (built is not None and not built.is_dir()):
        raise ValueError("Choose an existing OBB and asset folders")
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError("Output directory must not exist and its parent must exist")
    for path in (original, source, built):
        if path is not None and (destination == path or destination in path.parents or path in destination.parents):
            raise ValueError("Output directory must be separate from input paths")
    assessment = assess_android(source)
    if not assessment.writable:
        raise ValueError(assessment.reason)
    original_hash = _file_hash(original)
    if not _authorized(original_hash):
        raise ValueError("Original OBB fingerprint does not match the authorized profile")
    _inventory(original)
    payloads = load_obb_as_dict(original, mode="raw")
    _verify_payloads(original, payloads)
    entries = {name.lower(): name for name in payloads}
    for key, (_, path) in _comparison_files(source).items():
        archive_key = key + ".dat" if "." not in key else key
        if archive_key not in entries or path.read_bytes() != payloads[entries[archive_key]]:
            raise ValueError(f"Source does not match original OBB: {path.name}")
    chara = source / "chara_set.dat"
    if chara.is_file() and ("chara_set.dat" not in entries
                            or chara.read_bytes() != payloads[entries["chara_set.dat"]]):
        raise ValueError("Source does not match original OBB: chara_set.dat")

    changed = []
    replacements = {}
    manifest_hash = None
    manifest_bytes = None
    source_snapshot = None
    if built is not None:
        source_files, built_files = _tree(source), _tree(built)
        source_snapshot = {}
        report_name = "ffarchitect-compatibility.json"
        if report_name in source_files or report_name not in built_files:
            raise ValueError("Expected FFArchitect build report is missing or ambiguous")
        if set(built_files) != set(source_files) | {report_name}:
            raise ValueError("Built folder contains missing or unexpected files")
        manifest_bytes = built_files[report_name].read_bytes()
        manifest_hash = _hash(manifest_bytes)
        try:
            manifest = json.loads(manifest_bytes)
        except (UnicodeError, ValueError) as exc:
            raise ValueError("Invalid build report") from exc
        if (not isinstance(manifest, dict) or manifest.get("format") != "ffarchitect-compatibility-report/1"
                or manifest.get("android_version") != assessment.release_id
                or not isinstance(manifest.get("changed_files"), list)):
            raise ValueError("Build report does not match the source profile")
        if manifest.get("target", "retail") != "retail":
            raise ValueError("This build is for FFSeraph: it has files of another size. "
                             + "; ".join(map(str, manifest.get("structural_changes") or ())))
        declared = {}
        for item in manifest["changed_files"]:
            if not isinstance(item, dict) or not isinstance(item.get("file"), str):
                raise ValueError("Invalid changed-file manifest entry")
            name = item["file"]
            archive_key = _archive_name(name)
            if name in declared or archive_key not in entries:
                raise ValueError(f"Duplicate or unmapped changed file: {name}")
            operations = ({"fixed_character_fields"} if name == "chara_set.dat"
                          else {"fixed_database_fields"} if name == "boot_data.dat"
                          else {"existing_english_messages"} if name.endswith(".msd")
                          else {"formation_records"} if name == "form.bin"
                          else {"fixed_map_tiles", "fixed_event_fields", "fixed_event_packets", "encounter_areas",
                                "map_properties", "tile_marks"})
            if not operations & assessment.operations:
                raise ValueError(f"Source does not authorize changes to {name}")
            declared[name] = (item, entries[archive_key])
        for name, path in source_files.items():
            source_hash = _file_hash(path)
            source_snapshot[name] = source_hash
            output_hash = _file_hash(built_files[name])
            if name not in declared:
                if source_hash != output_hash:
                    raise ValueError(f"Undeclared modified file: {name}")
                continue
            item, archive_name = declared[name]
            if (source_hash != item.get("source_sha256") or output_hash != item.get("output_sha256")
                    or path.stat().st_size != item.get("source_size")
                    or built_files[name].stat().st_size != item.get("output_size")
                    or source_hash != _hash(payloads[archive_name])):
                raise ValueError(f"Build manifest or original payload mismatch: {name}")
            data = built_files[name].read_bytes()
            if _hash(data) != output_hash:
                raise ValueError(f"Built file changed during verification: {name}")
            payloads[archive_name] = data
            replacements[archive_name] = data
            changed.append({"file": name, "archive_entry": archive_name,
                            "source_sha256": source_hash, "output_sha256": output_hash})
        if set(declared) - set(source_files):
            raise ValueError("Build manifest names missing source files")
    if assess_android(source) != assessment or _file_hash(original) != original_hash:
        raise ValueError("Source or original OBB changed during verification")

    with tempfile.TemporaryDirectory(prefix=".ffarchitect-obb-", dir=destination.parent) as temp:
        stage = Path(temp) / "output"
        stage.mkdir()
        output = stage / "main.obb"
        # Preserve the original container layout; only replaced payloads move.
        repack_obb(original, replacements, output)
        _verify_payloads(output, payloads)
        if not replacements and _file_hash(output) != original_hash:
            raise ValueError("Unchanged rebuild is not byte-identical to the original OBB")
        if assess_android(source) != assessment or _file_hash(original) != original_hash:
            raise ValueError("Source or original OBB changed during rebuilding")
        if source_snapshot is not None:
            current_files = _tree(source)
            if (set(current_files) != set(source_snapshot)
                    or any(_file_hash(path) != source_snapshot[name] for name, path in current_files.items())):
                raise ValueError("Source folder changed during rebuilding")
        if project_path is not None and _file_hash(project_path) != project_hash:
            raise ValueError("Project changed during rebuilding")
        report = {"format": "ffarchitect-obb-build/1", "android_profile": assessment.release_id,
                  "original_obb_sha256": original_hash, "output_obb_sha256": _file_hash(output),
                  "build_manifest_sha256": manifest_hash, "project_sha256": project_hash,
                  "entry_count": len(payloads),
                  "changed_files": changed, "structural_verification": "all payloads independently re-extracted",
                  "container_layout": "original chunk layout preserved (FFOracle repack_obb)",
                  "original_engine_verification": "not performed",
                  "retail_device_verification": "not performed", "ffseraph_verification": "not performed"}
        (stage / "ffarchitect-obb-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if manifest_bytes is not None:
            (stage / "ffarchitect-compatibility.json").write_bytes(manifest_bytes)
        publish_directory(stage, destination)
    return report
