"""Private, explicitly saved path selections for the verification GUI."""
from __future__ import annotations

import json
import math
from dataclasses import fields
from pathlib import Path

from .verification_runner import TileRunConfig
from ...core.paths import checkout_root

FORMAT = "ffarchitect.verification-profile/1"
SUFFIX = ".ffarchitect-verification.json"
PATH_FIELDS = tuple(field.name for field in fields(TileRunConfig) if field.name != "timeout")


def profile_data(config: TileRunConfig) -> dict:
    if (isinstance(config.timeout, bool) or not isinstance(config.timeout, (float, int))
            or not math.isfinite(config.timeout) or not 0 < config.timeout <= 3600):
        raise ValueError("Invalid per-replay timeout")
    paths = {}
    for name in PATH_FIELDS:
        path = Path(getattr(config, name)).expanduser()
        if not path.is_absolute():
            raise ValueError(f"{name} must be an absolute path")
        paths[name] = str(path.resolve())
    return {"format": FORMAT, "paths": paths, "timeout": config.timeout}


def load_profile(path: Path) -> TileRunConfig:
    path = Path(path)
    if path.stat().st_size > 64 * 1024:
        raise ValueError("Verification profile is too large")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(data, dict) or set(data) != {"format", "paths", "timeout"}
            or data["format"] != FORMAT or not isinstance(data["paths"], dict)
            or set(data["paths"]) != set(PATH_FIELDS)
            or not all(isinstance(v, str) and v.strip() and "\x00" not in v
                       for v in data["paths"].values())):
        raise ValueError("Invalid verification profile")
    config = TileRunConfig(**{name: Path(value) for name, value in data["paths"].items()},
                           timeout=data["timeout"])
    profile_data(config)
    return config


def save_profile(path: Path, config: TileRunConfig) -> None:
    """Save a new file only; never overwrite existing files or store in an input tree."""
    data = profile_data(config)
    path = Path(path).expanduser().resolve()
    if not path.name.endswith(SUFFIX):
        raise ValueError("Use the " + SUFFIX + " suffix")
    protected = [Path(data["paths"][name]) for name in (
        "source", "checkout", "resources", "initial_save_dir")]
    protected.append(checkout_root())
    if any(path == p or p in path.parents for p in protected):
        raise ValueError("Save the private profile outside source, resource, save and repository folders")
    # Exclusive creation protects existing inputs and other profiles.
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
