"""Android release assessment; filenames alone are not release fingerprints."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

ANDROID_119_CORE_SHA256 = "122784bcc186a616e39b2bb3f2164bae0ff5aa19df691466c2169f3cf418b9e5"
ANDROID_119_CORE_COUNT = 103
ANDROID_119_CHARA_SHA256 = "17a4e01b0fa32683952b504035574616ccc901014ca2c3aefc98e77db11dbba5"
CORE_OPERATIONS = frozenset({"build", "fixed_map_tiles", "fixed_event_fields",
                             "fixed_event_packets", "fixed_database_fields",
                             "existing_english_messages"})
CHARACTER_OPERATION = "fixed_character_fields"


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
        fingerprints=(ANDROID_119_CORE_SHA256,),
        asset_layout="FFDeus documented 1.1.9-associated OBB core asset fingerprint",
        archive_format="FFOracle Android OBB; core payloads verified against extracted folder",
        database_layout="fixed-width fields supported by FFArchitect; other semantics incomplete",
        event_format="existing fixed-size Android event fields and packets",
        message_format="existing English story-message slots",
        graphics_format="unknown",
        audio_format="unknown",
        behavioral_differences="unknown",
        supported_editor_features=("fixed_map_tiles", "fixed_event_fields", "fixed_event_packets",
                                   "fixed_database_fields", "existing_english_messages",
                                   "fixed_character_fields"),
        evidence="103 core assets and character data separately match FFDeus's documented OBB; runtime compatibility remains unverified.",
    ),
)


@dataclass(frozen=True)
class AndroidAssessment:
    release_id: str | None
    writable: bool
    reason: str
    operations: frozenset[str] = frozenset()


def assess_android(source: Path) -> AndroidAssessment:
    """Authorize only the exact, evidenced core asset snapshot."""
    try:
        files = _comparison_files(source)
    except ValueError as exc:
        return AndroidAssessment(None, False, f"{exc}; inspection only.")
    if len(files) == ANDROID_119_CORE_COUNT and _core_fingerprint(files) == ANDROID_119_CORE_SHA256:
        chara = Path(source) / "chara_set.dat"
        character_verified = chara.is_file() and _file_sha256(chara) == ANDROID_119_CHARA_SHA256
        return AndroidAssessment(
            release_id="android-1.1.9-119-ffdeus-core",
            writable=True,
            reason=("Core assets match the FFDeus-documented 1.1.9-associated OBB; fixed-field editing only. "
                    + ("Character data also matches." if character_verified
                       else "Character data is not verified; character editing is disabled.")),
            operations=CORE_OPERATIONS | ({CHARACTER_OPERATION} if character_verified else set()),
        )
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


def _core_fingerprint(files: dict[str, tuple[str, Path]]) -> str:
    sha = hashlib.sha256()
    for key in sorted(files):
        sha.update(key.encode("ascii") + b"\0")
        sha.update(bytes.fromhex(_file_sha256(files[key][1])))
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
