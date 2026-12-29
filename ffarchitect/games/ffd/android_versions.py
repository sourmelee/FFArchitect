"""Android release assessment; filenames alone are not release fingerprints."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

ANDROID_119_CORE_SHA256 = "122784bcc186a616e39b2bb3f2164bae0ff5aa19df691466c2169f3cf418b9e5"
ANDROID_119_CORE_COUNT = 103
ANDROID_119_CHARA_SHA256 = "17a4e01b0fa32683952b504035574616ccc901014ca2c3aefc98e77db11dbba5"
# Android 1.2.0: 102 of 103 core assets are byte-identical to 1.1.9. The only
# difference is one staff-credits string in system_message.msd section 1, which
# FFArchitect neither parses nor edits. chara_set.dat is identical.
ANDROID_120_CORE_SHA256 = "e5a0d69f6e20b08713356624ddce6cae3bd17b283280e50b4673fb6d3debb5cf"
ANDROID_119_OBB_SHA256 = "32821a2af97dcbf4b5fbe28838c2281091e6d46fa7035907f2fba59e48510778"
ANDROID_120_OBB_SHA256 = "04646b37020e0764e8000543efb230b9bc53fa070ca4dc8d8bc360f9a3afb2b3"
# form.bin is the same file in both releases (from the owner's OBBs, 2026-12-24).
ANDROID_119_FORM_SHA256 = "1c435448ac9be9142a3f477e5b4a7e161134b723f56db491eb645fbf8a90f3b6"
CORE_OPERATIONS = frozenset({"build", "fixed_map_tiles", "fixed_event_fields", "encounter_areas", "event_scripts", "event_list", "new_messages",
                             "map_properties", "tile_marks", "map_size", "new_maps", "record_texts", "new_records", "battle_behaviours",
                             "fixed_event_packets", "fixed_database_fields",
                             "existing_english_messages"})
CHARACTER_OPERATION = "fixed_character_fields"
FORMATION_OPERATION = "formation_records"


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
                                   "fixed_character_fields", "encounter_areas", "formation_records",
                                   "map_properties", "tile_marks"),
        evidence="103 core assets and character data separately match FFDeus's documented OBB; runtime compatibility remains unverified.",
    ),
    AndroidRelease(
        application_version="1.2.0",
        version_code=None,  # not recorded: no 1.2.0 manifest in the owner's extracts
        fingerprints=(ANDROID_120_CORE_SHA256,),
        asset_layout="owner-supplied 1.2.0 OBB extract; core assets equal 1.1.9 except a staff-credits string",
        archive_format="FFOracle Android OBB; core payloads verified against extracted folder",
        database_layout="identical to 1.1.9 (boot_data.dat and chara_set.dat byte-identical)",
        event_format="identical to 1.1.9 (all map packs and indexes byte-identical)",
        message_format="story messages identical; system_message.msd differs only in section 1 credits",
        graphics_format="unknown",
        audio_format="unknown",
        behavioral_differences="libjniproxy.so differs from 1.1.9; ScriptEncount ARM behaviour agrees on both",
        supported_editor_features=("fixed_map_tiles", "fixed_event_fields", "fixed_event_packets",
                                   "fixed_database_fields", "existing_english_messages",
                                   "fixed_character_fields", "encounter_areas", "formation_records",
                                   "map_properties", "tile_marks"),
        evidence="Core fingerprint and character data checked against the owner's 1.2.0 extract 2026-12-08; runtime compatibility remains unverified.",
    ),
)

AUTHORIZED_OBB_SHA256 = frozenset({ANDROID_119_OBB_SHA256, ANDROID_120_OBB_SHA256})


@dataclass(frozen=True)
class AndroidAssessment:
    release_id: str | None
    writable: bool
    reason: str
    operations: frozenset[str] = frozenset()


def release_profiles() -> dict[str, tuple[str, str]]:
    """Core fingerprint -> (release ID, label), read at call time.

    The 1.1.9 release ID is unchanged so existing projects and build reports
    keep matching.
    """
    return {
        ANDROID_119_CORE_SHA256: ("android-1.1.9-119-ffdeus-core", "the FFDeus-documented 1.1.9-associated OBB"),
        ANDROID_120_CORE_SHA256: ("android-1.2.0-core", "the Android 1.2.0 OBB"),
    }


def assess_android(source: Path) -> AndroidAssessment:
    """Authorize only the exact, evidenced core asset snapshot."""
    try:
        files = _comparison_files(source)
    except ValueError as exc:
        return AndroidAssessment(None, False, f"{exc}; inspection only.")
    if len(files) == ANDROID_119_CORE_COUNT:
        profiles = release_profiles()
        fingerprint = _core_fingerprint(files)
        if fingerprint in profiles:
            release_id, label = profiles[fingerprint]
            character_verified = _matches(source, "chara_set.dat", ANDROID_119_CHARA_SHA256)
            return AndroidAssessment(
                release_id=release_id,
                writable=True,
                reason=(f"Core assets match {label}; fixed-field editing only. "
                        + ("Character data also matches." if character_verified
                           else "Character data is not verified; character editing is disabled.")),
                operations=(CORE_OPERATIONS | ({CHARACTER_OPERATION} if character_verified else set())
                            | ({FORMATION_OPERATION} if _matches(source, "form.bin", ANDROID_119_FORM_SHA256) else set())),
            )
    return AndroidAssessment(
        release_id=None,
        writable=False,
        reason="Android release and asset layouts are not verified; inspection only.",
    )


def _matches(source: Path, name: str, sha256: str) -> bool:
    path = Path(source) / name
    return path.is_file() and _file_sha256(path) == sha256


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
        # A typical extract also has thousands of pictures and sounds. Only
        # stat candidate names. All selected files are still hashed on every edit.
        if not path.is_file():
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
