"""Game modules: everything FFArchitect knows about one game lives in one package here.

A module is registered with :func:`register`. The editor asks :func:`module_for`
which module recognises a source folder and opens the project through it, so the
shared editor never names a game. Only Final Fantasy Dimensions (``ffd``) exists
today; folders no module recognises still go to the default module, which
reports what is wrong with them, exactly as before the split.
"""
from __future__ import annotations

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


def default_module() -> GameModule:
    _load_builtin()
    return _MODULES[_DEFAULT[0]]


def module_for(source: Path) -> GameModule:
    """The first module that recognises ``source``, else the default module."""
    _load_builtin()
    source = Path(source)
    for candidate in _MODULES.values():
        try:
            if candidate.recognises(source):
                return candidate
        except OSError:
            continue
    return default_module()


def _load_builtin() -> None:
    if not _MODULES:
        from . import ffd  # noqa: F401  (registers itself)
