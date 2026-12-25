"""Names for everything a command or record can refer to (targets of ``usages``).

A name comes from the project's own notes first, then from the game or FFOracle, and the
identifier always follows in brackets. ``Namer`` reads each table once; make a new one when
the project or its names change.
"""
from __future__ import annotations

import re

from .annotations import ASSET_TABLES, entry
from .catalogs import map_label
from .command_palette import PLAYER_EVENT_ID
from .event_commands import FLAG_COUNTS, VARIABLE_COUNTS, name as command_name

SINGULAR = {"switch": "Switch", "variable": "Variable", "items": "Item", "magic": "Magic", "abilities": "Ability",
            "commands": "Battle command", "jobs": "Job", "characters": "Character", "monsters": "Monster",
            "map": "Map", "event": "Event", "common": "Common event", "message": "Message", "song": "Song",
            "jingle": "Jingle", "sound": "Sound", "formation": "Formation", "sprite": "Character graphic",
            "effect": "Effect", "command": "Command"}
SOUND_BANKS = {"song": 0, "jingle": 1, "sound": 2}
RECORDS = (OSError, ValueError, KeyError, IndexError)


def annotation_key(target) -> str | None:
    """The project's note for a target, or None when notes cannot be attached to it."""
    kind, *rest = target
    if kind in ("switch", "variable", "formation"):
        return f"{kind}:{rest[0]}:{rest[1]}"
    if kind in ASSET_TABLES:
        return f"asset:{kind}:{rest[0]}"
    if kind == "map":
        return "map:" + rest[0]
    return None


class Namer:
    def __init__(self, app):
        self.app, self.project = app, app.project
        self.tables = {}

    def table(self, kind) -> dict:
        """{id: game name} of a database table, read once."""
        if kind not in self.tables:
            from ffd.characters.parser import parse_chara_set_android
            from .database import display_name
            try:
                if kind == "characters":
                    rows = parse_chara_set_android(self.app.assets.get("chara_set.dat") or b"")
                else:
                    rows = self.app.context.rows(kind)
                self.tables[kind] = {(row["id"] if isinstance(row, dict) else row.id):
                                     display_name(row, self.app.character_names) for row in rows}
            except RECORDS:
                self.tables[kind] = {}
        return self.tables[kind]

    def formations(self) -> dict:
        if "formation" not in self.tables:
            from .catalogs import formation_catalogue
            try:
                self.tables["formation"] = {(group, ident): label.rsplit(" [", 1)[0] for label, (group, ident, _record)
                                            in formation_catalogue(self.app).items()}
            except RECORDS:
                self.tables["formation"] = {}
        return self.tables["formation"]

    def messages(self, bank) -> dict:
        key = "message", bank
        if key not in self.tables:
            from .pickers import message_choices
            try:
                self.tables[key] = {ident: label.split(": ", 1)[1] for label, ident
                                    in message_choices(self.project, bank).items()}
            except RECORDS:
                self.tables[key] = {}
        return self.tables[key]

    def name(self, target) -> str:
        """The name alone, or "" when nothing names the target."""
        kind, *rest = target
        note = annotation_key(target)
        if note and (own := entry(self.project, note)["name"]):
            return own
        if kind in ASSET_TABLES:
            return self.table(kind).get(rest[0], "")
        if kind in SOUND_BANKS:
            return self.app.knowledge.sound(SOUND_BANKS[kind], rest[0])
        if kind == "common":
            return self.app.knowledge.common_event(rest[0])
        if kind == "map":
            return map_label(self.app, rest[0]).rsplit(" [", 1)[0]
        if kind == "event":
            return "the player" if rest[1] == PLAYER_EVENT_ID else f"event {rest[1]} on {self.name(('map', rest[0]))}"
        if kind == "message":
            return self.messages(rest[0]).get(rest[1], "")
        if kind == "formation":
            return self.formations().get(tuple(rest), "")
        if kind == "command":
            return command_name(bytes(rest))
        return ""

    def in_chapter(self, group):
        """``name`` for the operands of a map's events: a place or battle number belongs to the map's own pack group."""
        if ("places", group) not in self.tables:
            self.tables["places", group] = {ref.map_id: key for key, ref in reversed(self.project.maps.items())
                                            if ref.group == group}
        places = self.tables["places", group]

        def name(target):
            kind, *rest = target
            if kind == "place":
                return self.name(("map", places[rest[0]])) if rest[0] in places else ""
            return self.name(("formation", group, rest[0]) if kind == "battle" else target)
        return name

    def label(self, target) -> str:
        """``Potion [1]``, ``Boss beaten [switch 1:82]``, ``Switch 1:82``."""
        kind, *rest = target
        ident = ":".join(map(str, rest)) if kind != "command" else f"0x{rest[0]:02X}"
        name = self.name(target)
        if kind in ("switch", "variable"):
            return f"{name} [{ident}]" if name else f"{SINGULAR[kind]} {ident}"
        return f"{name[:1].upper()}{name[1:]} [{ident}]" if name else f"{SINGULAR[kind]} {ident}"

    def every(self, kind) -> list:
        """All targets of a kind that exist in the open source, used or not; [] when only uses are known."""
        if kind in ("switch", "variable"):
            counts = FLAG_COUNTS if kind == "switch" else VARIABLE_COUNTS
            return [(kind, bank, number) for bank, count in enumerate(counts) for number in range(count)]
        if kind in ASSET_TABLES:
            return [(kind, ident) for ident in self.table(kind)]
        if kind == "map":
            return [("map", key) for key in self.project.maps]
        if kind == "formation":
            return [("formation", *key) for key in self.formations()]
        if kind in SOUND_BANKS:
            return [(kind, number) for number in project_sounds(self.project, SOUND_BANKS[kind])]
        return []


def project_sounds(project, bank, prefix="snd") -> dict:
    """:func:`sound_files` of the source with the project's own sounds in place."""
    own = {name: path for name, path in project.own_files().items() if name.startswith(f"{prefix}{bank}_")}
    return dict(sorted({**sound_files(project.source, bank, prefix),
                        **{int(name.rpartition("_")[2][:-4]): path for name, path in own.items()}}.items()))


def sound_files(source, bank, prefix="snd") -> dict:
    """{number: file} of one sound bank (``snd<bank>_<number>``; ``sndc...`` are the chiptune versions)."""
    result = {}
    for path in source.glob(f"{prefix}{bank}_*"):
        match = re.fullmatch(rf"{prefix}{bank}_(\d+)\.(?:ogg|dat)", path.name)
        if match and (int(match[1]) not in result or path.suffix == ".ogg"):
            result[int(match[1])] = path
    return dict(sorted(result.items()))
