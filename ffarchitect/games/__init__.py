"""Game modules: everything FFArchitect knows about one game lives in one package here.

A module is registered with :func:`register`. The editor asks :func:`module_for`
which module recognises a source folder and opens the project through it, so the
shared editor never names a game. Only Final Fantasy Dimensions (``ffd``) exists
today; folders no module recognises still go to the default module, which
reports what is wrong with them, exactly as before the split.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

# What a module can offer. The editor shows only what the open project's module lists.
MAPS, EVENTS, DATABASE, DIALOGUE, BUILDS, PLAYTEST, VERIFICATION = (
    "maps", "events", "database", "dialogue", "builds", "playtest", "verification")


@dataclass(frozen=True)
class GameModule:
    key: str                                   # short stable id, e.g. "ffd"
    title: str                                 # shown to the user
    platforms: tuple[str, ...]                 # editions this module edits or inspects
    capabilities: frozenset[str]
    recognises: Callable[[Path], bool]         # cheap check of a source folder, no parsing
    open_source: Callable[[Path], object]      # source folder -> project
    load_project: Callable[[Path], object]     # saved project file -> project
    source_prompt: str = "Select the extracted game assets"
    project_filetypes: tuple[tuple[str, str], ...] = ()
    window: Callable[..., object] | None = None    # (workspace_path) -> its shell.Shell; None: the plain shell

    def open_window(self, workspace_path=None):
        if self.window is not None:
            return self.window(workspace_path)
        from ..shell import Shell
        return Shell(workspace_path, self)


_MODULES: dict[str, GameModule] = {}
_DEFAULT: list[str] = []


def register(module: GameModule, *, default: bool = False) -> GameModule:
    if module.key in _MODULES and _MODULES[module.key] is not module:
        raise ValueError(f"Game module {module.key!r} is already registered")
    _MODULES[module.key] = module
    if default or not _DEFAULT:
        _DEFAULT[:] = [module.key]
    return module


def modules() -> tuple[GameModule, ...]:
    _load_builtin()
    return tuple(_MODULES.values())


def module(key: str) -> GameModule:
    _load_builtin()
    return _MODULES[key]


def find(key: str) -> GameModule | None:
    _load_builtin()
    return _MODULES.get(key)


def default_module() -> GameModule:
    _load_builtin()
    return _MODULES[_DEFAULT[0]]


def module_for(source: Path, otherwise: GameModule | None = None) -> GameModule:
    """The first module that recognises ``source``, else ``otherwise`` or the default module."""
    _load_builtin()
    source = Path(source)
    for candidate in _MODULES.values():
        try:
            if candidate.recognises(source):
                return candidate
        except OSError:
            continue
    return otherwise or default_module()


def module_for_project(path: Path) -> GameModule:
    """The module a saved project names. Files from before 2026-12-24 name none: they are the default's."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format") != "ffarchitect":
        raise ValueError("Unsupported FFArchitect project format")
    key = data.get("game")
    if key is None:
        return default_module()
    found = find(key) if isinstance(key, str) else None
    if found is None:
        raise ValueError(f"This project is for the game module {key!r}, which this FFArchitect does not have")
    return found


def _load_builtin() -> None:
    if not _MODULES:
        from . import ffd  # noqa: F401  (registers itself)
