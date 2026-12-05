"""Android release assessment; filenames alone are not release fingerprints."""
from dataclasses import dataclass
from pathlib import Path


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
