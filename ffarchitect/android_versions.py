"""Android release assessment; filenames alone are not release fingerprints."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re


@dataclass(frozen=True)
class AndroidRelease:
    application_version: str
    version_code: int | None
    fingerprints: tuple[str, ...]
    asset_layout: str
    archive_format: str
    database_layout: str
    event_format: str
    message_format: str
    graphics_format: str
    audio_format: str
    behavioral_differences: str
    supported_editor_features: tuple[str, ...]
    evidence: str


OBSERVED_RELEASES = (
    AndroidRelease(
        application_version="1.1.9",
        version_code=119,
        fingerprints=(),
        asset_layout="unknown",
        archive_format="unknown",
        database_layout="unknown",
        event_format="unknown",
        message_format="unknown",
        graphics_format="unknown",
        audio_format="unknown",
        behavioral_differences="unknown",
        supported_editor_features=(),
        evidence="Local Android APKtool metadata reports version 1.1.9, code 119; extracted asset association unverified.",
    ),
)


@dataclass(frozen=True)
class AndroidAssessment:
    release_id: str | None
    writable: bool
    reason: str


def assess_android(source: Path) -> AndroidAssessment:
    """Fail closed until a release and its asset layouts have been verified."""
    return AndroidAssessment(
        release_id=None,
        writable=False,
        reason="Android release and asset layouts are not verified; inspection only.",
    )


@dataclass(frozen=True)
class AssetComparison:
    asset: str
    category: str
    left_sha256: str | None
    right_sha256: str | None
    status: str


def _comparison_files(source: Path) -> dict[str, tuple[str, Path]]:
    source = Path(source)
    if not source.is_dir():
        raise ValueError(f"Not an asset folder: {source}")
    files = {}
    for path in source.iterdir():
        if not path.is_file():
            continue
        name = path.name.lower()
        if re.fullmatch(r"mpkh\d+\.dat", name):
            key, category = name, "map index"
        elif re.fullmatch(r"mpk\d+_\d+\.dat", name):
            key, category = name, "map pack"
        elif name == "boot_data.dat":
            key, category = name, "database"
        elif re.fullmatch(r"(?:msg\d+|system_message)\.(?:msd|dat)", name):
            key, category = name.rsplit(".", 1)[0], "message"
        else:
            continue
        if key in files:
            raise ValueError(f"Ambiguous asset {key} in {source}")
        files[key] = (category, path)
    return files


def _file_sha256(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def compare_android_sources(left: Path, right: Path) -> tuple[AssetComparison, ...]:
    """Compare selected file bytes; matching fingerprints do not identify a release."""
    a, b = _comparison_files(left), _comparison_files(right)
    if not a and not b:
        raise ValueError("Neither folder contains selected Android assets")
    results = []
    for key in sorted(a.keys() | b.keys()):
        left_hash = _file_sha256(a[key][1]) if key in a else None
        right_hash = _file_sha256(b[key][1]) if key in b else None
        status = ("missing-left" if left_hash is None else "missing-right" if right_hash is None
                  else "identical" if left_hash == right_hash else "different")
        results.append(AssetComparison(key, (a.get(key) or b[key])[0], left_hash, right_hash, status))
    return tuple(results)
