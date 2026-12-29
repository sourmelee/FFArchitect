"""Final Fantasy Dimensions (Android 1.1.9 and 1.2.0): formats, editors and verification.

FFOracle (``ffd``) is this module's decoding authority; FFSeraph is its runtime.
Importing the package registers the module and nothing else; its parts load on use.
"""
from __future__ import annotations

from pathlib import Path

from .. import (BUILDS, DATABASE, DIALOGUE, EVENTS, MAPS, PLAYTEST, VERIFICATION, GameModule, register)


def recognises(source: Path) -> bool:
    """An extracted Android asset folder: a map-pack index or the boot data is present."""
    source = Path(source)
    return source.is_dir() and ((source / "boot_data.dat").is_file() or any(source.glob("mpkh*.dat")))


def open_source(source: Path):
    from . import project
    return project.Project(Path(source))


def load_project(path: Path):
    from . import project
    return project.Project.load(Path(path))


def window(workspace_path=None):
    from .window import App
    return App(workspace_path)


MODULE = register(GameModule(
    key="ffd",
    title="Final Fantasy Dimensions",
    platforms=("Android 1.1.9", "Android 1.2.0"),
    capabilities=frozenset({MAPS, EVENTS, DATABASE, DIALOGUE, BUILDS, PLAYTEST, VERIFICATION}),
    recognises=recognises,
    open_source=open_source,
    load_project=load_project,
    source_prompt="Select extracted Android assets or an FFSeraph module folder",
    project_filetypes=(("FFArchitect project", "*.ffarchitect"),),
    window=window,
), default=True)
