"""What FFOracle knows about the open source, in one place (names, schema, words).

FFOracle 0.49.0 and later carry the FFSentinel schemas and a names service for
Final Fantasy Dimensions (``ffd.titles.dimensions``). This module is the only
place FFArchitect reaches for them, so an older FFOracle checkout degrades to
"not available" instead of failing. It reads the unedited source folder; values
that a project has edited come from the project, not from here.
"""
from __future__ import annotations

from functools import cached_property
from pathlib import Path


def chapter_title(text: str) -> str:
    return " ".join(str(text or "").split())


class _Folder:
    """An extracted folder as FFOracle's names service reads it: plain file name -> bytes.

    Nothing is listed or read until a name is asked for; text files extracted as
    ``.msd`` answer to their ``.dat`` name too.
    """

    def __init__(self, source: Path):
        self.source = Path(source)

    def get(self, name, default=None):
        for candidate in (name, name[:-4] + ".msd" if name.endswith(".dat") else None):
            if candidate and (self.source / candidate).is_file():
                return (self.source / candidate).read_bytes()
        return default

    def __iter__(self):
        return (path.name for path in self.source.iterdir() if path.is_file())


class Knowledge:
    """Names for one extracted source folder. Every lookup returns "" when unknown."""

    def __init__(self, source: Path, records=None):
        """``records``: FFOracle's ``DataContext`` of the same folder (for the system texts)."""
        self.source, self.records = Path(source), records

    @cached_property
    def names(self):
        """FFOracle's names service, or None (older FFOracle)."""
        try:
            from ffd.services.names import AndroidNames
            from ffd.services.tables import DataContext
            from ffd.services.assets import AssetSource
            records = self.records or DataContext(AssetSource(raw_dir=str(self.source)))
            return AndroidNames(_Folder(self.source), records)
        except Exception:                      # FFOracle is an optional source of names only
            return None

    @property
    def available(self) -> bool:
        return self.names is not None

    def _ask(self, method, *args) -> str:
        if self.names is None:
            return ""
        try:
            return chapter_title(getattr(self.names, method)(*args))
        except Exception:
            return ""

    def chapter(self, group: int) -> str:
        """A map group is a scenario; its title, for example ``Chapter 1: Dawn``."""
        return self._ask("group_name", group)

    def sound(self, bank: int, number: int) -> str:
        """Label of a song (bank 0), jingle (1) or sound effect (2)."""
        return self._ask("sound", bank, number)

    def common_event(self, number: int) -> str:
        """What FFOracle calls a common event, for example ``treasure`` for 259."""
        labels = getattr(self.names, "labels", None) if self.names is not None else None
        return chapter_title((labels or {}).get("common_events", {}).get(str(number), ""))

    def system_text(self, table: str, number: int) -> str:
        """An English system text such as ``Character`` 3 or ``MapName`` 12."""
        return self._ask("text", table, number)


def fallback_map_name(map_id: int) -> str:
    """What a map without a name in the game data is called: its number."""
    return f"Map {map_id}"
