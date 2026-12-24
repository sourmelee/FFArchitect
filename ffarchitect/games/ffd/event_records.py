"""A project's changes to the list of events of a map: new events, copies, deleted ones.

A map edit's ``structure`` is the list of the map's events in order. A number stands for an event of the game's
files, by its place there; anything else is a new event, stored whole::

    {"from": "map:event", "header": hex, "commands": [[hex, origin], ...]}

``from`` names the event of the game's files that the new one was made from. Of its 63 header bytes only those that
FFArchitect edits anyway may differ from that event (number, position, start, conditions, graphic, movement), and
every command is one of the game's own or one that FFArchitect offers (``script_edits``). Nothing is invented.

:meth:`Project.map` gives a map with this list already in place (``MapData.raw``; ``MapData.source`` are the bytes of
the file). Every other event edit is kept by the event's place in that list, as before, so position, conditions,
graphic and commands of a new event are edited like those of any other. Deleting moves the edits of later events
along. A map with another list gets another size, so such a project is for FFSeraph.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .appearance import validate_appearance
from .event_ir import decode_event_map, with_events
from .event_script import Command

OPERATION = "event_list"
COMMON_EVENTS = 10000                  # the map ID of a chapter's common events
PLAYER = 125                           # the player's event number (field_constant.dat byte 0x0b)
MOST_EVENTS = 255                      # the count is one byte
MOST_CHARACTERS = 63                   # 64 actor slots, one of them the player (InitChara)
HIGHEST_NUMBER = 254
CHARACTER, PLACE = 0, 1                # header byte 7
MOVEMENT = (0x35, 0x36, 0x38, 0x3b)
MOVEMENT_RANGES = (range(1, 4), range(4), range(8), range(5))
# Header bytes that may differ from the event a new one was made from.
FREE = frozenset((0, 1, 2, 3, 8, *range(9, 40), 0x2b, 0x2c, 0x2d, *MOVEMENT))
BY_EVENT = ("events", "triggers", "sprites", "appearance", "movement", "scripts")
# The commonest forms of the game's own events, free bytes cleared: a character of one tile that has something to say
# (it blocks the way, and it turns to the party), and a place of one tile. A new empty event is made from the first
# event of the files that has the form.
FORMS = {
    CHARACTER: bytes.fromhex("0000000001010100" + "00" * 32 + "0102020000000000000000020100000300000000000000"),
    PLACE: bytes.fromhex("0000000001010001" + "00" * 55),
}
WORDS = {CHARACTER: "character", PLACE: "place"}


@dataclass(frozen=True)
class EventCopy:
    """An event as it can be put on a map: ``origin`` is the event of the game's files it comes from."""
    origin: str
    header: bytes
    commands: tuple[Command, ...]
    map_key: str = ""                  # the map it was copied on; "" for a new empty event

    def to_json(self) -> dict:
        return {"from": self.origin, "header": self.header.hex(),
                "commands": [[command.packet.hex(), command.origin] for command in self.commands]}


def form_of(header: bytes) -> bytes:
    return bytes(0 if at in FREE else value for at, value in enumerate(header))


def record_from_json(stored) -> EventCopy:
    if (not isinstance(stored, dict) or set(stored) != {"from", "header", "commands"}
            or not isinstance(stored["from"], str) or not re.fullmatch(r"\d+:\d+:\d+:\d+", stored["from"])
            or not isinstance(stored["header"], str) or not re.fullmatch(r"[0-9a-f]{126}", stored["header"])):
        raise ValueError("Invalid new event in the project")
    from .script_edits import commands_from_json
    return EventCopy(stored["from"], bytes.fromhex(stored["header"]), tuple(commands_from_json(stored["commands"])))


def number_of(header: bytes) -> int:
    return int.from_bytes(header[:2], "big")


class EventRecords:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`."""

    # ---- reading ---------------------------------------------------------------
    def structure(self, m) -> list:
        """The map's events in order: a number for an event of the files, a stored record for a new one."""
        stored = (self.edits.get(m.ref.key) or {}).get("structure")
        return list(stored) if stored is not None else list(range(len(decode_event_map(m.source).events)))

    def _structured(self, key: str, source: bytes, stored, base: bytes) -> bytes:
        """``base``, the map before its events, with the stored list of events in place."""
        events, found = decode_event_map(source).events, []
        for entry in stored:
            if type(entry) is int:
                if not 0 <= entry < len(events):
                    raise ValueError(f"Map {key} has no event entry {entry} in the source files")
                found.append((events[entry].header, [packet.data for packet in events[entry].packets]))
            else:
                record = record_from_json(entry)
                found.append((record.header, [command.packet for command in record.commands]))
        return with_events(base, found)

    def event_origin(self, m, event_index: int) -> str | None:
        """None for an event of the map's own files, else the event (``map:event``) a new one was made from."""
        entry = self.structure(m)[event_index]
        return None if type(entry) is int else entry["from"]

    def _origins(self, m, event_index: int) -> list:
        """Where each command of the event comes from, before any edit of the command list."""
        entry = self.structure(m)[event_index]
        if type(entry) is int:
            count = len(decode_event_map(m.source).events[entry].packets)
            return [f"{self.file_map(m)}:{entry}:{block}" for block in range(count)]
        return [origin for _packet, origin in entry["commands"]]

    def source_header(self, origin: str) -> bytes:
        match = re.fullmatch(r"(\d+:\d+:\d+):(\d+)", origin) if isinstance(origin, str) else None
        if match is None or match[1] not in self.source_maps:
            raise ValueError(f"There is no event {origin} in the source files")
        events = decode_event_map(self.map(match[1]).source).events
        if int(match[2]) >= len(events):
            raise ValueError(f"There is no event {origin} in the source files")
        return events[int(match[2])].header

    def copy_event(self, key: str, event_index: int) -> EventCopy:
        """The event as it is in the project now."""
        m = self.map(key)
        events = decode_event_map(self.effective_events(m)).events
        if type(event_index) is not int or not 0 <= event_index < len(events):
            raise ValueError("Event index is outside the map")
        entry = self.structure(m)[event_index]
        origin = f"{self.file_map(m)}:{entry}" if type(entry) is int else entry["from"]
        return EventCopy(origin, events[event_index].header, tuple(self.event_script(m, event_index)), key)

    def empty_event(self, kind: int, near: str | None = None) -> EventCopy:
        """A new event without commands or conditions, made from the game's commonest event of its kind."""
        cache = self.__dict__.setdefault("_event_forms", {})
        if kind not in cache:
            keys = sorted(self.source_maps, key=lambda key: (key != near, self.source_maps[key].map_id == COMMON_EVENTS))
            for key in keys:
                events = decode_event_map(self.map(key).source).events
                index = next((i for i, event in enumerate(events) if form_of(event.header) == FORMS[kind]), None)
                if index is not None:
                    cache[kind] = f"{key}:{index}", events[index].header
                    break
            else:
                raise ValueError(f"The source files have no plain {WORDS[kind]} event to start from")
        origin, header = cache[kind]
        new = bytearray(header)
        for at in (9, 14, 19, 28, 31, 34):                  # conditions off; their operands stay
            new[at] = 0
        new[8] = 1 if kind == CHARACTER else 6              # talk to it; step on it
        return EventCopy(origin, bytes(new), ())

    def free_event_number(self, m) -> int:
        numbers = [number_of(event.header) for event in decode_event_map(m.raw).events]
        number = max(numbers, default=0) + 1
        number += number == PLAYER
        if number > HIGHEST_NUMBER:
            raise ValueError("This map has no free event number")
        return number

    # ---- checking --------------------------------------------------------------
    def _check_record(self, m, record: EventCopy, others) -> None:
        """ValueError unless ``record`` can stand on map ``m`` beside the events with the headers ``others``."""
        header = record.header
        base = self.source_header(record.origin)
        if len(header) != 63 or form_of(header) != form_of(base):
            raise ValueError("A new event may differ from the event it was made from only in its number, position, "
                             "start, conditions, graphic and movement")
        number = number_of(header)
        if not 1 <= number <= HIGHEST_NUMBER or number == PLAYER:
            raise ValueError("Unsupported event number")
        if number in {number_of(other) for other in others}:
            raise ValueError(f"The map has an event {number} already")
        if header[8] != base[8] and (header[8] not in range(9) or header[8] in (2, 3) and header[7] != CHARACTER):
            raise ValueError("Unsupported event trigger")
        validate_appearance(base[9:40], header[9:40])
        if header[7] == CHARACTER:
            for at, permitted in zip(MOVEMENT, MOVEMENT_RANGES):
                if header[at] != base[at] and header[at] not in permitted:
                    raise ValueError("Unsupported movement setting")
        elif any(header[at] != base[at] for at in (0x2b, 0x2c, 0x2d, *MOVEMENT)):
            raise ValueError("Only character events have a graphic and movement settings")
        if header[0x2b] > 127 and header[0x2b:0x2d] != base[0x2b:0x2d]:
            raise ValueError("Sprite ID must be 0–32767 and variant 0–255")
        x, y, width, height = header[2], header[3], max(1, header[4]), max(1, header[5])
        if not (x + width <= m.info["w"] and y + height <= m.info["h"]
                and x + header[0x39] < m.info["w"] and y + header[0x3a] < m.info["h"]):
            raise ValueError("Event rectangle and actor spawn must fit within the map")
        self._check_script(m, list(record.commands))

    def _check_list(self, m, structure) -> None:
        if m.ref.map_id == COMMON_EVENTS:
            raise ValueError("Common events are the same in every chapter; FFArchitect cannot add or delete them")
        if len(structure) > MOST_EVENTS:
            raise ValueError(f"A map cannot have more than {MOST_EVENTS} events")
        source = decode_event_map(m.source).events
        kept = [entry for entry in structure if type(entry) is int]
        if kept != sorted(set(kept)) or any(not 0 <= entry < len(source) for entry in kept):
            raise ValueError("Invalid list of events")
        headers = []
        for entry in structure:
            if type(entry) is int:
                headers.append(source[entry].header)
            else:
                record = record_from_json(entry)
                self._check_record(m, record, headers)
                headers.append(record.header)
        if sum(header[7] == CHARACTER for header in headers) > MOST_CHARACTERS:
            raise ValueError(f"A map cannot have more than {MOST_CHARACTERS} character events: the game has 64 "
                             "places for characters, and the player needs one")

    # ---- changing --------------------------------------------------------------
    def _set_structure(self, key: str, structure, moved=None) -> None:
        """Store another list; ``moved`` = {old place: new place or None} for the edits kept by place."""
        self._require_writable(OPERATION)
        m = self.map(key)
        edit = dict(self._checked_edit(m))
        before, notes = self.edits.get(key), dict(self.annotations)
        self._check_list(m, structure)
        if structure == list(range(len(decode_event_map(m.source).events))):
            structure = None
        if moved is not None:
            place = lambda old: moved.get(int(old), int(old))
            for name in BY_EVENT:
                edit[name] = {str(place(old)): value for old, value in edit[name].items() if place(old) is not None}
            edit["commands"] = {f"{place(old.split(':')[0])}:{old.split(':')[1]}": value
                                for old, value in edit["commands"].items() if place(old.split(":")[0]) is not None}
            prefix = f"event:{key}:"
            mine = {name: value for name, value in self.annotations.items() if name.startswith(prefix)}
            for name in mine:
                del self.annotations[name]
            for name, value in mine.items():
                if (new := place(name[len(prefix):])) is not None:
                    self.annotations[f"{prefix}{new}"] = value
        self._store_edit(key, {**edit, "structure": structure})
        try:
            decode_event_map(self.effective_events(self.map(key)))
        except (ValueError, IndexError, KeyError):
            self.annotations = notes
            self.edits.pop(key, None)
            if before is not None:
                self.edits[key] = before
            raise

    def paste_event(self, key: str, event: EventCopy, x: int, y: int) -> int:
        """Put ``event`` on the map with its rectangle at ``x``, ``y``, as the last event; returns its place."""
        m = self.map(key)
        if any(type(value) is not int or not 0 <= value <= 255 for value in (x, y)):
            raise ValueError("Event rectangle and actor spawn must fit within the map")
        header = bytearray(event.header)
        header[0:2] = self.free_event_number(m).to_bytes(2, "big")
        header[2:4] = x, y
        record = EventCopy(event.origin, bytes(header), event.commands)
        structure = self.structure(m)
        self._set_structure(key, [*structure, record.to_json()])
        return len(structure)

    def delete_event(self, key: str, event_index: int) -> None:
        """Take an event off the map. The events after it move up one place; their numbers stay."""
        m = self.map(key)
        structure = self.structure(m)
        if type(event_index) is not int or not 0 <= event_index < len(structure):
            raise ValueError("Event index is outside the map")
        moved = {event_index: None, **{old: old - 1 for old in range(event_index + 1, len(structure))}}
        self._set_structure(key, structure[:event_index] + structure[event_index + 1:], moved)

    def event_users(self, key: str, event_index: int) -> list[tuple[int, int]]:
        """(event, block) of the map's commands that name the event: move it, show it, call it."""
        from .usages import packet_targets
        m = self.map(key)
        events = decode_event_map(self.effective_events(m)).events
        number = number_of(events[event_index].header)
        return [(index, block) for index, event in enumerate(events) if index != event_index
                for block, packet in enumerate(event.packets)
                if any(kind in ("actor", "call") and rest and rest[0] == number
                       for (kind, *rest), _role in packet_targets(packet.data))]

    def load_structure(self, key: str, stored, version: int) -> None:
        if stored is None:
            return
        if version < 14 or not isinstance(stored, list) or any(
                type(entry) is not int and not isinstance(entry, dict) for entry in stored):
            raise ValueError(f"Invalid list of events for {key}")
        self._set_structure(key, stored)
