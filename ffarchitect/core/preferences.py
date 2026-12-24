"""Local workspace preferences; never include game data or project paths."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .themes import THEMES

FORMAT = "ffarchitect.workspace/1"
MAX_BYTES = 16 * 1024


@dataclass(frozen=True)
class Workspace:
    theme: str = "Light"
    grouped_maps: bool = True   # map tree by chapter (default since 2026-12-24)
    show_overview: bool = True
    show_grid: bool = False
    show_event_sprites: bool = True
    show_toolbar: bool = True
    layout: str = "rpgmaker"    # rpgmaker | classic (applied at startup; owner default 2026-12-08)
    show_output: bool = True
    shortcuts: dict = field(default_factory=dict)   # action -> Tk sequence overrides only
    zoom: int = 1             # whole-number factor of the native tile size
    width: int = 1380
    height: int = 850
    advanced: bool = False      # show evidence labels, raw bytes, storage detail and research tools
    game: str = ""              # game module used last; empty is the default one
    modules: dict = field(default_factory=dict)     # game module -> {name: text} it remembers, such as paths


LEGACY_ZOOM_PX = (8, 16, 32)
LAYOUTS = ("classic", "rpgmaker")
# Fields added after format 1 shipped; files written before them stay valid.
ADDED_FIELDS = {"layout": "rpgmaker", "show_output": True, "shortcuts": {}, "advanced": False,
                "game": "", "modules": {}}


def default_path():
    override = os.environ.get("FFARCHITECT_WORKSPACE_FILE")
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "FFArchitect" / "workspace.json"


def validate(data):
    if isinstance(data, dict):
        data = {**{k: v for k, v in ADDED_FIELDS.items() if k not in data}, **data}
    if not isinstance(data, dict) or set(data) != {"format", *asdict(Workspace())}:
        raise ValueError("Invalid workspace preference fields")
    if data["layout"] not in LAYOUTS:
        raise ValueError("Invalid workspace layout")
    from .shortcuts import validate_overrides
    data = {**data, "shortcuts": validate_overrides(data["shortcuts"])}
    if data["format"] != FORMAT or data["theme"] not in THEMES:
        raise ValueError("Unsupported workspace preference version or theme")
    for key in ("grouped_maps", "show_overview", "show_grid", "show_event_sprites", "show_toolbar", "show_output",
                "advanced"):
        if type(data[key]) is not bool:
            raise ValueError(f"Invalid workspace setting: {key}")
    if not isinstance(data["game"], str) or not re.fullmatch(r"[a-z0-9-]{0,32}", data["game"]):
        raise ValueError("Invalid workspace game")
    if not isinstance(data["modules"], dict) or not all(
            isinstance(key, str) and isinstance(kept, dict) and all(
                isinstance(name, str) and isinstance(value, str) and len(value) <= 4096 for name, value in kept.items())
            for key, kept in data["modules"].items()):
        raise ValueError("Invalid workspace module settings")
    if type(data["zoom"]) is not int or data["zoom"] not in (1, 2, 3, *LEGACY_ZOOM_PX):
        raise ValueError("Invalid workspace zoom")
    if data["zoom"] in LEGACY_ZOOM_PX:
        # Before 2026-12-08 zoom was a tile size (8/16/32 px, downscaled); 1x is
        # the closest whole-number view.
        data = {**data, "zoom": 1}
    for key, minimum in (("width", 320), ("height", 240)):
        if type(data[key]) is not int or not minimum <= data[key] <= 16384:
            raise ValueError(f"Invalid workspace {key}")
    return Workspace(**{key: data[key] for key in asdict(Workspace())})


def load_workspace(path):
    """Return defaults and a local diagnostic for an unreadable or invalid file."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("Workspace preferences are too large")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Workspace preferences are too large")
        return validate(json.loads(raw.decode("utf-8-sig"))), None
    except FileNotFoundError:
        return Workspace(), None
    except (OSError, ValueError, UnicodeError) as exc:
        return Workspace(), str(exc)


def save_workspace(path, workspace):
    """Atomically replace only the local preference document."""
    data = {"format": FORMAT, **asdict(workspace)}
    validate(data)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".workspace-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def window_size(workspace, screen_width, screen_height):
    # Leave room for title bars and desktop panels on smaller monitors.
    return (min(workspace.width, max(320, screen_width - 32)),
            min(workspace.height, max(240, screen_height - 80)))
