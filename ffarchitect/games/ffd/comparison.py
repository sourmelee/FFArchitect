"""What is different between two projects or two extracted folders, change by change.

Both sides are :class:`~ffarchitect.games.ffd.project.Project` objects: the open project, a saved one,
another folder without edits, or :func:`without_edits` for the original files. ``left`` is the version a
change comes from (*before*), ``right`` the one it leads to (*after*).

Nothing is left out silently. Every byte of a map belongs to one of its parts (properties, tiles, encounters,
events, commands), every byte of a record to a field, and what is not taken apart shows as a changed file.

:func:`take_over` puts the *before* side of chosen changes into a project, through the same checked setters
as every editor, all or none.
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, replace
from difflib import SequenceMatcher

from . import behaviour, behaviour_edits, encounters, event_records, formations, map_records, record_files, records, script_edits
from .command_palette import without_destinations
from .database_fields import FIELDS, TABLES, record_offsets, source_file
from .event_ir import decode_event_map
from .event_references import local_branch_references
from .messages import NEW_OPERATION, _text, message_slots
from .project import MOVEMENT_OFFSETS

READ_FAILURES = (OSError, ValueError, KeyError, IndexError)
SPRITE = slice(0x2b, 0x2e)
CONDITIONS = slice(9, 40)
# Header bytes that have a part of their own; the others together are the "event data".
OWN_BYTES = {2, 3, 8, *range(9, 40), *range(0x2b, 0x2e)}
CHARACTER_BODY = 41
EVENT_KINDS = ("event", "place", "start", "conditions", "sprite", "movement", "commands", "command")

# kind -> the operation that taking it over needs; the other kinds can only be looked at
OPERATIONS = {"tiles": "fixed_map_tiles", "rate": encounters.OPERATION, "areas": encounters.OPERATION,
              "place": "fixed_event_fields", "start": "fixed_event_fields", "conditions": "fixed_event_fields",
              "sprite": "fixed_event_fields", "movement": "fixed_event_fields", "command": "fixed_event_packets",
              "commands": script_edits.OPERATION, "events": event_records.OPERATION,
              "map": map_records.NEW_OPERATION, "settings": map_records.PROPERTY_OPERATION,
              "new records": records.NEW_OPERATION, "name": records.TEXT_OPERATION, "description": records.TEXT_OPERATION,
              "field": "fixed_database_fields", "text": "existing_english_messages",
              "speaker": "existing_english_messages", "message": NEW_OPERATION, "battle": formations.OPERATION,
              "monsters": formations.OPERATION, "script": formations.OPERATION, "auto": formations.OPERATION,
              "behaviour": behaviour_edits.OPERATION, "note": None}


@dataclass(frozen=True)
class Change:
    """One difference. ``where`` by kind:

    tiles (map, layer): {(x, y): word} on both sides · map data (map, name) · map (map): only on one side, or new
    on both but made from different maps · settings (map): size, properties and tile marks together ·
    events (map): the whole list of events with everything about them, when events were added or deleted ·
    rate, areas (map) · event (map, left index, right index): only on one side, or its other header bytes ·
    place, start, conditions, sprite, movement (map, index) · command (map, index, left block, right block) ·
    commands (map, index): the whole list, when places or sizes differ ·
    new records (table): all of a project's new ones · name, description (table, id) ·
    field (table, id, field index) · record (table, id): only on one side, or its bytes without a field · text, speaker, message (bank, id) ·
    behaviour (monster): what it does in battle, by part ·
    battle, monsters, script, auto (bank, number) · note (annotation key) · file (name)
    """
    kind: str
    where: tuple
    before: object
    after: object

    @property
    def id(self) -> tuple:
        return self.kind, self.where

    @property
    def can_take_over(self) -> bool:
        if self.kind == "map":              # only a project's own maps can come and go
            return all(side is None or isinstance(side, OwnMap) for side in (self.before, self.after))
        return self.kind in OPERATIONS and not (self.kind == "command" and (
            None in self.where or len(self.before) != len(self.after)))


@dataclass(frozen=True)
class EventList:
    """The events of a map on one side: their numbers, and what the project keeps about them (JSON)."""
    numbers: tuple
    stored: str


@dataclass(frozen=True)
class OwnMap:
    """A new map of a project: the map it was made from, its size, and everything the project keeps of it (JSON)."""
    like: str
    size: tuple
    stored: str


@dataclass(frozen=True)
class Settings:
    """Size, properties and tile marks of a map on one side (JSON); with the painted tiles when the sizes differ."""
    size: tuple
    stored: str


@dataclass(frozen=True)
class NewRecords:
    """A project's new records of one table, and what it keeps about them (JSON)."""
    names: tuple                       # ((number, name), ...)
    stored: str


EVENT_PARTS = ("structure", "commands", *event_records.BY_EVENT)


def event_list(project, m) -> EventList:
    edit = project.edits.get(m.ref.key) or {}
    events = decode_event_map(project.effective_events(m)).events
    return EventList(tuple(event_records.number_of(event.header) for event in events),
                     json.dumps({name: edit.get(name) or ({} if name != "structure" else None) for name in EVENT_PARTS},
                                sort_keys=True))


def map_side(project, key):
    """None: there is no such map; True: a map of the files; else the project's own map."""
    ref = project.maps.get(key)
    if ref is None or not ref.like:
        return True if ref is not None else None
    info = project.map(key).info
    return OwnMap(ref.like, (info["w"], info["h"]), json.dumps(project.edits[key], sort_keys=True))


def map_settings(project, m, tiles: bool) -> Settings:
    edit = project.edits.get(m.ref.key) or {}
    kept = {"size": edit.get("size"), "properties": edit.get("properties"), "marks": edit.get("marks"), **({"cells": edit.get("cells", {})} if tiles else {})}
    return Settings((m.info["w"], m.info["h"]), json.dumps(kept, sort_keys=True))


def without_edits(project):
    """The files the project started from, as a project."""
    blank = copy.copy(project)
    for name in TABLES_OF_EDITS:
        setattr(blank, name, {})
    blank.asset_pack = None
    return blank


# ---- maps ------------------------------------------------------------------------
def map_properties(m) -> dict:
    """Every byte of the map header but the tiles, the encounter rate and the areas, by name."""
    raw, cells = m.raw, m.info["w"] * m.info["h"]
    word = lambda at: int.from_bytes(raw[at:at + 2], "big", signed=True)
    found = {"Name number": word(6), "Width": word(8), "Height": word(10), "Song": raw[18], "Battle song": raw[19],
             "Battle background": raw[20], "Battle background on water": raw[21], "Layers": raw[25]}
    layers = 26 + 7 * m.info["n_layers"]
    end = layers
    for layer, (tiles, first, second) in enumerate(m.info["layer_flags"]):
        if tiles:
            end = m.offsets[layer] + cells * (2 + bool(first) + bool(second))
            if first or second:
                found[f"Tile attributes of layer {layer}"] = raw[m.offsets[layer] + 2 * cells:end]
    spawn = raw[end:end + 6]
    found["Default place"] = (spawn[0], int.from_bytes(spawn[1:3], "big", signed=True),
                              int.from_bytes(spawn[3:5], "big", signed=True), spawn[5])
    for slot in (0, 1):
        ident, variant = raw[end + 6 + 2 * slot:end + 8 + 2 * slot]
        found[f"Tileset {slot}"] = (ident - 256 if ident > 127 else ident, variant)
    found["Other header data"] = raw[4:6] + raw[12:18] + raw[22:24] + raw[26:layers]
    found["Other data after the tiles"] = raw[end + 10:encounters.table_offset(m)]
    return found


def map_changes(key, left, right) -> list[Change]:
    """Differences of one map that both sides have."""
    a, b = left.map(key), right.map(key)
    found = []
    if a.raw != b.raw:
        one, two = map_properties(a), map_properties(b)
        if left.source == right.source:
            sides = [map_settings(side, m, (a.info["w"], a.info["h"]) != (b.info["w"], b.info["h"]))
                     for side, m in ((left, a), (right, b))]
            if sides[0] != sides[1]:
                found.append(Change("settings", (key,), *sides))
        found += [Change("map data", (key, name), one.get(name), two.get(name))
                  for name in dict.fromkeys((*one, *two)) if one.get(name) != two.get(name)]
    same_size = (a.info["w"], a.info["h"]) == (b.info["w"], b.info["h"])
    tiles = [left.tile_snapshot(a), right.tile_snapshot(b)]
    for layer in range(max(len(a.offsets), len(b.offsets))):
        there = [layer < len(m.offsets) and m.offsets[layer] is not None for m in (a, b)]
        if same_size and all(there):
            cells = different_cells(tiles, layer, a.raw == b.raw)
            if cells:
                found.append(Change("tiles", (key, layer), {c: tiles[0].tile(layer, *c) for c in cells},
                                    {c: tiles[1].tile(layer, *c) for c in cells}))
        elif any(there):
            found.append(Change("map data", (key, f"Tiles of layer {layer}"), *(
                bytes(m.raw[m.offsets[layer]:m.offsets[layer] + 2 * m.info["w"] * m.info["h"]]) if has else None
                for m, has in zip((a, b), there))))
    one, two = left.encounters(a), right.encounters(b)
    if one.rate != two.rate:
        found.append(Change("rate", (key,), one.rate, two.rate))
    if one.areas != two.areas:
        found.append(Change("areas", (key,), one.areas, two.areas))
    raws = left.effective_events(a), right.effective_events(b)
    if left.source == right.source and left.structure(a) != right.structure(b):
        found.append(Change("events", (key,), event_list(left, a), event_list(right, b)))
    if raws[0] != raws[1]:
        found += event_changes(key, *map(decode_event_map, raws),
                               lambda i, j: (tuple(left.event_script(a, i)), tuple(right.event_script(b, j))))
    return found


def different_cells(tiles, layer, same_source) -> list:
    width, height = tiles[0].width, tiles[0].height
    if same_source:                 # only painted cells can differ
        cells = {tuple(map(int, cell.split(":")[1:])) for side in tiles for cell in side.cells
                 if int(cell.split(":")[0]) == layer}
    else:
        cells = ((x, y) for y in range(height) for x in range(width))
    return sorted((c for c in cells if tiles[0].tile(layer, *c) != tiles[1].tile(layer, *c)), key=lambda c: c[::-1])


def pairs(one, two) -> list[tuple]:
    """Aligned (left index, right index); None where one side has no counterpart."""
    return [(i, i) for i in range(len(one))] if list(one) == list(two) else _pairs(one, two)


def _pairs(one, two) -> list[tuple]:
    found = []
    for tag, a0, a1, b0, b1 in SequenceMatcher(None, one, two, autojunk=False).get_opcodes():
        both = min(a1 - a0, b1 - b0)
        found += [(a0 + i, b0 + i) for i in range(both)]
        found += [(i, None) for i in range(a0 + both, a1)] + [(None, i) for i in range(b0 + both, b1)]
    return found


def command_pairs(one, two) -> list[tuple]:
    """Aligned (left block, right block, left command with the right side's destinations, right command). A command
    that only leads to the same command under another number is equal."""
    if [len(packet) for packet in one] == [len(packet) for packet in two]:
        return [(i, i, a, b) for i, (a, b) in enumerate(zip(one, two))]
    aligned, number, now = _pairs([without_destinations(p) for p in one], [without_destinations(p) for p in two]), {}, len(two)
    for i, j in reversed(aligned):               # a removed command: the next one there is
        now = now if j is None else j
        if i is not None:
            number[i] = now
    number[len(one)] = len(two)
    found = []
    for i, j in aligned:
        before = None if i is None else bytearray(one[i])
        if i is not None and j is not None:
            for ref in local_branch_references(one[i]):
                if ref.destination_block in number:
                    before[ref.operand_offset:ref.operand_offset + 2] = number[ref.destination_block].to_bytes(2, "big")
        found.append((i, j, None if before is None else bytes(before), None if j is None else two[j]))
    return found


def event_changes(key, one, two, scripts=None) -> list[Change]:
    """``scripts(left index, right index)``: the two command lists as :class:`~.event_script.Command` tuples."""
    found = []
    for i, j in pairs([event.header[:2] for event in one.events], [event.header[:2] for event in two.events]):
        if i is None or j is None:
            found.append(Change("event", (key, i, j), one.events[i] if i is not None else None,
                                two.events[j] if j is not None else None))
            continue
        a, b = one.events[i].header, two.events[j].header
        own = OWN_BYTES | (set(MOVEMENT_OFFSETS) if a[7] == b[7] == 0 else set())
        parts = [("place", tuple(a[2:4]), tuple(b[2:4])), ("start", a[8], b[8]), ("conditions", a[CONDITIONS], b[CONDITIONS]),
                 ("sprite", a[SPRITE], b[SPRITE])]
        if a[7] == b[7] == 0:
            parts.append(("movement", tuple(a[at] for at in MOVEMENT_OFFSETS), tuple(b[at] for at in MOVEMENT_OFFSETS)))
        found += [Change(kind, (key, j), before, after) for kind, before, after in parts if before != after]
        if any(a[at] != b[at] for at in range(63) if at not in own):
            found.append(Change("event", (key, i, j), a, b))
        left, right = ([packet.data for packet in event.packets] for event in (one.events[i], two.events[j]))
        if [len(packet) for packet in left] != [len(packet) for packet in right] and scripts is not None:
            found.append(Change("commands", (key, j), *scripts(i, j)))
        for m, n, before, after in command_pairs(left, right):
            if before != after:
                found.append(Change("command", (key, j, m, n), before, after))
    if one.trailing != two.trailing:
        found.append(Change("map data", (key, "Data after the events"), one.trailing, two.trailing))
    return found


# ---- database, messages, battles, notes ---------------------------------------------
def _file(read):
    try:
        return read()
    except FileNotFoundError:
        return None


def new_records(project, table) -> NewRecords:
    numbers = sorted(int(address.split(":")[1]) for address in project.name_edits.get("values", {})
                     if address.split(":")[0] == table and project.is_new_record(table, int(address.split(":")[1])))
    mine = tuple(f"{table}:{number}:" for number in numbers)
    values = project.database_edits.get(records.BOOT, {}).get("values", {})
    own = project.behaviour_edits.get("values", {}) if table == "monsters" else {}
    return NewRecords(tuple((number, project.record_text(table, number)[0]) for number in numbers), json.dumps({
        "behaviours": {str(number): own[str(number)] for number in numbers if str(number) in own},
        "new": project.new_records(table) if table not in records.ONLY_TEXTS else [],
        "values": {address: value for address, value in values.items() if address.startswith(mine)} if mine else {},
        "names": {f"{table}:{number}": list(project.record_text(table, number)) for number in numbers}}, sort_keys=True))


def name_changes(left, right) -> list[Change]:
    """New records of a project, and names and descriptions."""
    if not all((side.source / records.TEXT_FILE).is_file() for side in (left, right)):
        return []
    found = []
    for table in record_files.TEXTS:
        new = [new_records(side, table) for side in (left, right)]
        if left.source == right.source and new[0] != new[1]:
            found.append(Change("new records", (table,), *new))
        only = {number for number, _name in new[0].names} ^ {number for number, _name in new[1].names}
        for ident, (a, b) in enumerate(zip(left.record_texts(table), right.record_texts(table))):
            if ident not in only and a != b:
                found += [Change(kind, (table, ident), x, y) for kind, x, y in zip(("name", "description"), a, b) if x != y]
    return found


def database_changes(left, right) -> list[Change]:
    found = name_changes(left, right)
    skip = {(c.where[0], number) for c in found if c.kind == "new records"
            for number, _name in set(c.before.names) ^ set(c.after.names)
            if (number in dict(c.before.names)) != (number in dict(c.after.names))}
    for filename in ("boot_data.dat", "chara_set.dat"):
        data = [_file(lambda side=side: side.effective_database_file(filename)) for side in (left, right)]
        if data[0] == data[1]:
            continue
        if None in data:
            found.append(Change("file", (filename,), *(raw is not None for raw in data)))
            continue
        rest = [bytearray(raw) for raw in data]
        for table in FIELDS:
            if source_file(table) != filename:
                continue
            size = CHARACTER_BODY if table == "characters" else TABLES[table][1]
            unnamed = set(range(size)) - {field.offset + i for field in FIELDS[table] for i in range(field.size)}
            places = [record_offsets(raw, table) for raw in data]
            for ident in sorted(places[0].keys() | places[1].keys()):
                if (table, ident) in skip:
                    continue
                bodies = [raw[at[ident]:at[ident] + size] if ident in at else None for raw, at in zip(data, places)]
                if None in bodies:
                    found.append(Change("record", (table, ident), *bodies))
                elif bodies[0] != bodies[1]:
                    for index, field in enumerate(FIELDS[table]):
                        values = [int.from_bytes(body[field.offset:field.offset + field.size], "big", signed=field.signed)
                                  for body in bodies]
                        if values[0] != values[1]:
                            found.append(Change("field", (table, ident, index), *values))
                    if any(bodies[0][at] != bodies[1][at] for at in unnamed):
                        found.append(Change("record", (table, ident), *bodies))
            for raw, at in zip(rest, places):
                for pos in at.values():
                    raw[pos:pos + size] = bytes(size)
        if left.source != right.source and rest[0] != rest[1]:
            found.append(Change("file", (filename,), True, True))
    return found


def _messages(project, bank):
    """(data, bounds of the English texts, the project's own texts, its new messages); raw extracts call the file
    ``.dat``."""
    if not (project.source / f"msg{bank}.msd").is_file():
        data = (project.source / f"msg{bank}.dat").read_bytes()
        return data, message_slots(data), {}, []
    filename, data = project.message_source(bank)
    edit = project.message_edits.get(filename, {})
    return data, message_slots(data), edit.get("values", {}), [tuple(pair) for pair in edit.get("new", ())]


def message_changes(left, right) -> list[Change]:
    found = []
    for bank in range(16):
        sides = [_file(lambda side=side: _messages(side, bank)) for side in (left, right)]
        name = f"msg{bank}.msd"
        if None in sides:
            if sides != [None, None]:
                found.append(Change("file", (name,), *(side is not None for side in sides)))
            continue
        (one, slots1, own1, new1), (two, slots2, own2, new2) = sides
        most = max(len(slots1) + len(new1), len(slots2) + len(new2))
        if one == two:
            idents = sorted(set(map(int, own1)) | set(map(int, own2)) | set(range(len(slots1), most)))
        else:
            idents = range(most)
        for ident in idents:
            texts = [tuple(own[str(ident)]) if str(ident) in own else tuple(_text(data, at) for at in slots[ident])
                     if ident < len(slots) else new[ident - len(slots)] if ident - len(slots) < len(new) else None
                     for data, slots, own, new in sides]
            if None in texts:
                found.append(Change("message", (bank, ident), *texts))
                continue
            found += [Change(kind, (bank, ident), a, b) for kind, a, b in zip(("text", "speaker"), *texts) if a != b]
        if one != two:
            rest = []
            for data, slots, _own, _new in sides:
                raw = bytearray(data)
                for bounds in reversed([at for record in slots for at in record]):
                    del raw[bounds[0]:bounds[1]]
                rest.append(raw)
            if rest[0] != rest[1]:
                found.append(Change("file", (name,), True, True))
    return found


def battle_changes(left, right) -> list[Change]:
    if not all((side.source / formations.FILE).is_file() for side in (left, right)):
        return []
    found, sides = [], (left.formations(), right.formations())
    for bank in range(formations.BANKS):
        one, two = (side.get(bank, {}) for side in sides)
        for ident in sorted(one.keys() | two.keys()):
            a, b = one.get(ident), two.get(ident)
            if a == b:
                continue
            if a is None or b is None or a.entries != b.entries:
                found.append(Change("battle", (bank, ident), a, b))
                continue
            found += [Change(kind, (bank, ident), x, y) for kind, x, y in (
                ("monsters", a.members, b.members), ("script", a.script, b.script), ("auto", a.auto_off, b.auto_off)) if x != y]
    return found


def behaviour_changes(left, right) -> list[Change]:
    """Monsters that do something else in battle. Those that only one side has come with its new records."""
    files = [side.source / records.SCRIPT_FILE for side in (left, right)]
    if not all(path.is_file() for path in files):
        return []
    count = min(side.file_records("monsters") for side in (left, right))
    if left.source == right.source or same_file(*files):
        numbers = sorted({int(number) for side in (left, right) for number in side.behaviour_edits.get("values", {}) if int(number) < count})
    else:
        numbers = range(count)
    found = []
    for monster in numbers:
        one, two = left.behaviour(monster), right.behaviour(monster)
        if one != two:
            found.append(Change("behaviour", (monster,), one, two))
    return found


def note_changes(left, right) -> list[Change]:
    one, two = left.annotations, right.annotations
    return [Change("note", (key,), one.get(key), two.get(key)) for key in sorted(one.keys() | two.keys())
            if one.get(key) != two.get(key)]


def pack_changes(left, right) -> list[Change]:
    """Tilesets and own pictures and sounds, each as one line; they are changed back in their own windows."""
    found, last = [], max(side.tileset_count() for side in (left, right))
    for ident in range(last):
        there = [ident < side.tileset_count() for side in (left, right)]
        if not all(there):
            found.append(Change("file", (f"Tileset {ident}",), *there))
        elif left._tileset(ident) != right._tileset(ident):
            count = sum(a != b for a, b in zip(left.tiles(ident), right.tiles(ident)))
            found.append(Change("file", (f"Tileset {ident}: {count} tile{'s' if count != 1 else ''}",), True, True))
    one, two = left.own_files(), right.own_files()
    for name in sorted(one.keys() | two.keys()):
        if name not in one or name not in two or not same_content(one[name], two[name]):
            found.append(Change("file", (f"{name} (your own)",), name in one or (left.source / name).is_file(),
                                name in two or (right.source / name).is_file()))
    return found


# ---- the whole comparison --------------------------------------------------------------
class Comparison:
    """Reads what changed since the last run; exhaust :meth:`steps`, then use :attr:`changes`."""

    def __init__(self, left, right):
        self.left, self.right = left, right
        self.maps, self.others = {}, {}         # name -> (stamp, changes)
        self.failures = {}
        self.same_folder = left.source == right.source
        self.equal_packs = {}                   # pack file name -> both folders have the same bytes
        self.changes = []

    @staticmethod
    def _stamp(*tables):
        return tuple(repr(table) for table in tables)

    def _keys(self) -> list:
        """Maps that can differ."""
        if self.same_folder:
            both = {**self.left.maps, **self.right.maps}
            return [key for key in both if key in self.left.edits or key in self.right.edits]
        return sorted(self.left.maps.keys() | self.right.maps.keys(), key=lambda key: tuple(map(int, key.split(":"))))

    def _same_pack(self, name) -> bool:
        if name not in self.equal_packs:
            self.equal_packs[name] = same_file(self.left.source / name, self.right.source / name)
        return self.equal_packs[name]

    def _map(self, key) -> list[Change]:
        left, right = self.left.maps.get(key), self.right.maps.get(key)
        if left is None or right is None or left.like != right.like:
            return [Change("map", (key,), map_side(self.left, key), map_side(self.right, key))]
        if (not self.same_folder and key not in self.left.edits and key not in self.right.edits
                and left == right and self._same_pack(left.filename)):
            return []
        return map_changes(key, self.left, self.right)

    def steps(self):
        """Yields (done, to do)."""
        left, right, keys = self.left, self.right, self._keys()
        others = (("database", database_changes, (left.database_edits, left.name_edits), (right.database_edits, right.name_edits)),
                  ("messages", message_changes, left.message_edits, right.message_edits),
                  ("battles", battle_changes, left.formation_edits, right.formation_edits),
                  ("behaviours", behaviour_changes, (left.behaviour_edits, left.database_edits), (right.behaviour_edits, right.database_edits)),
                  ("notes", note_changes, left.annotations, right.annotations),
                  ("pack", pack_changes, *((side.tileset_edits, [(name, path.stat().st_size, path.stat().st_mtime_ns)
                                                                 for name, path in side.own_files().items()]) for side in (left, right))))
        loose = [] if self.same_folder or "files" in self.others else [loose_files(side.source) for side in (left, right)]
        files = sorted(set().union(*loose))
        total, done = len(keys) + len(others) + len(files), 0
        self.maps = {key: self.maps[key] for key in keys if key in self.maps}
        for key in keys:
            stamp = self._stamp(left.edits.get(key), right.edits.get(key))
            if self.maps.get(key, (None,))[0] != stamp:
                self.maps[key] = stamp, self._read(key, self._map, key)
            done += 1
            yield done, total
        for name, read, *tables in others:
            stamp = self._stamp(*tables)
            if self.others.get(name, (None,))[0] != stamp:
                self.others[name] = stamp, self._read(name, read, left, right)
            done += 1
            yield done, total
        different = []
        for name in files:
            paths = [side.get(name) for side in loose]
            if None in paths or not same_content(*paths):
                shown = next(path for path in paths if path is not None).name
                different.append(Change("file", (shown,), *(path is not None for path in paths)))
            done += 1
            yield done, total
        if files:
            self.others["files"] = None, different
        self.changes = [change for _stamp, found in (*(self.maps[key] for key in keys), *self.others.values())
                        for change in found]

    def _read(self, name, read, *args) -> list[Change]:
        self.failures.pop(name, None)
        try:
            return read(*args)
        except READ_FAILURES as exc:
            self.failures[name] = str(exc)
            return []

    def run(self) -> list[Change]:
        for _progress in self.steps():
            pass
        return self.changes


TAKEN_APART = re.compile(r"mpkh?\d+(_\d+)?\.dat|msg\d+\.(msd|dat)|(boot_data|chara_set|form)\.\w+"
                         r"|ffarchitect-compatibility\.json", re.IGNORECASE)


def loose_files(folder) -> dict:
    """{name: path} of the files that are not taken apart above. An extract holds either the raw ``.dat`` or the
    ``.msd``, ``.png`` or ``.ogg`` made from it, so these count as one name."""
    found = {}
    for path in sorted(folder.iterdir()):
        if path.is_file() and not TAKEN_APART.fullmatch(path.name):
            found.setdefault(path.stem if path.suffix.lower() in (".dat", ".msd", ".png", ".ogg") else path.name, path)
    return found


def same_content(one, two) -> bool:
    """Equal bytes, or the same picture or sound in its raw and its converted form."""
    if same_file(one, two):
        return True
    raws = [path.read_bytes() for path in (one, two)]
    if raws[0][:4] == raws[1][:4]:
        return False
    plain = [raw[4:] if raw[:4] == b"INP\0" else raw[16:] if raw[:4] == b"mtxs" else raw for raw in raws]
    if plain[0] == plain[1]:
        return True
    if b"\x89PNG" not in (plain[0][:4], plain[1][:4]):
        return False
    from ffd.services.assets import decode_image_bytes
    try:
        pictures = [decode_image_bytes(raw).convert("RGBA") for raw in raws]
    except Exception:                       # not a picture after all
        return False
    return pictures[0].size == pictures[1].size and pictures[0].tobytes() == pictures[1].tobytes()


def same_file(one, two) -> bool:
    if not one.is_file() or not two.is_file() or one.stat().st_size != two.stat().st_size:
        return False
    with one.open("rb") as a, two.open("rb") as b:
        while True:
            left, right = a.read(1 << 20), b.read(1 << 20)
            if left != right:
                return False
            if not left:
                return True


# ---- taking over -------------------------------------------------------------------------
TABLES_OF_EDITS = ("edits", "database_edits", "name_edits", "message_edits", "formation_edits", "annotations", "tileset_edits", "behaviour_edits")


def edit_tables(project) -> dict:
    return {name: copy.deepcopy(getattr(project, name)) for name in TABLES_OF_EDITS}


def set_edit_tables(project, tables) -> None:
    for name in TABLES_OF_EDITS:
        setattr(project, name, copy.deepcopy(tables[name]))


def take_over(project, changes) -> None:
    """Give ``project`` the *before* side of ``changes``; ValueError and no change when one is refused."""
    changes = [change for change in changes if change.can_take_over]
    for operation in sorted({_operation(change) for change in changes} - {None}):
        project._require_writable(operation)
    before = edit_tables(project)
    project._loading = True                       # the source was checked above, once for all changes
    try:
        _take_over(project, changes)
    except READ_FAILURES as exc:
        set_edit_tables(project, before)
        raise ValueError(f"Nothing was changed: {exc}") from exc
    finally:
        project._loading = False


def adopted(project, commands) -> list:
    """Commands of another project as commands of this one: from its own files, or offered by FFArchitect."""
    found, maps = [], {}
    for block, command in enumerate(commands):
        for origin in dict.fromkeys((command.origin, None)):
            try:
                project.check_command(replace(command, origin=origin), maps)
            except ValueError:
                continue
            found.append(replace(command, origin=origin))
            break
        else:
            raise ValueError(f"Command {block} of the list is not in this project's game files")
    return found


def _operation(change):
    if change.kind == "field" and change.where[0] == "characters":
        return "fixed_character_fields"
    return OPERATIONS[change.kind]


def _take_records(project, table, value) -> list:
    """The project's new records of a table become those of ``value``; returns the numbers that are gone."""
    kept, mine = json.loads(value.stored), new_records(project, table)
    gone = {number for number, _name in mine.names} - {number for number, _name in value.names}
    own = tuple(f"{table}:{number}:" for number, _name in mine.names)
    names = {address: texts for address, texts in project.name_edits.get("values", {}).items()
             if not (address + ":").startswith(own or (" ",))}
    boot = copy.deepcopy(project.database_edits.get(records.BOOT))
    if boot is not None:
        boot["values"] = {address: v for address, v in boot["values"].items() if not address.startswith(own or (" ",))}
        project.database_edits[records.BOOT] = boot
    project._store_names({**names, **kept["names"]}, project._texts_source())
    if table not in records.ONLY_TEXTS:
        if table in records.AT_THE_END:
            project._append(table, kept["new"])
        for ident in sorted({int(address.split(":")[1]) for address in kept["values"]}):
            now = project.database_values(table, ident)
            project.set_database_values(table, ident, {index: kept["values"].get(f"{table}:{ident}:{field.offset}", now[index])
                                                       for index, field in enumerate(FIELDS[table])})
        boot = project.database_edits.get(records.BOOT)
        if boot is not None and not boot["values"] and not boot.get("new"):
            del project.database_edits[records.BOOT]
        if table == "monsters":
            for number, _name in mine.names:
                project._store_behaviour(number, None)
            for number, parts in kept["behaviours"].items():
                project.set_behaviour(int(number), behaviour.parts_from_json(parts))
    if any(not project.is_new_record(table, number) for number, _name in value.names):
        raise ValueError(f"The new records do not fit this project's files: {table}")
    return [(table, number) for number in sorted(gone)]


def _take_map(project, key, value) -> None:
    if project.is_new_map(key):
        project.delete_map(key)
    if value is None:
        return
    edit = json.loads(value.stored)
    project.load_new_maps({key: edit}, 18)
    if any(project.edits[key][name] != edit[name] for name in ("chunk_hash", "index_hash")):
        raise ValueError(f"Map {value.like}, which map {key} was made from, is another one in this project's files")
    project.edits[key] = edit
    m = project.map(key)
    project._check_list(m, project.structure(m))
    project.effective_chunk(m)


def _take_settings(project, key, value) -> None:
    project._store_edit(key, {**project._checked_edit(project.map(key)), **json.loads(value.stored)})
    m = project.map(key)
    if outside := project.outside(m, m.info["w"], m.info["h"]):
        raise ValueError(f"On map {key} these would lie outside: " + "; ".join(outside) + ". Take over the map's events and areas too")
    project.effective_chunk(m)


def _take_over(project, changes):
    commands, values_of, messages, battles, listed = {}, {}, {}, [], []
    gone = [record for change in changes if change.kind == "new records"
            for record in _take_records(project, change.where[0], change.before)]
    changes = [change for change in changes if change.kind != "new records"]
    lists = {change.where[0] for change in changes if change.kind == "events"}
    for change in sorted(changes, key=lambda change: ("map", "settings").index(change.kind)
                         if change.kind in ("map", "settings") else 2):
        kind, where, value = change.kind, change.where, change.before
        if kind == "map":
            _take_map(project, where[0], value)
            continue
        if kind == "settings":
            _take_settings(project, where[0], value)
            continue
        if kind == "events":                      # with everything about the events of that side
            m = project.map(where[0])
            project._store_edit(where[0], {**project._checked_edit(m), **json.loads(value.stored)})
            m = project.map(where[0])
            project._check_list(m, project.structure(m))
            decode_event_map(project.effective_events(m))
            continue
        if where[0] in lists and kind in EVENT_KINDS:
            continue
        if kind == "tiles":
            project._paint_layers(project.map(where[0]), [(where[1], x, y, word) for (x, y), word in value.items()])
        elif kind in ("rate", "areas"):
            now = project.encounters(project.map(where[0]))
            project.set_encounters(where[0], replace(now, **{kind: value}))
        elif kind == "place":
            project.move_event(*where, *value)
        elif kind == "start":
            project.set_trigger(*where, value)
        elif kind == "conditions":
            project.set_appearance(*where, bytes(value))
        elif kind == "sprite":
            project.set_event_sprite(*where, int.from_bytes(value[:2], "big"), value[2])
        elif kind == "movement":
            project.set_movement(*where, value)
        elif kind == "commands":
            project.set_script(*where, adopted(project, value))
        elif kind == "command":
            commands.setdefault(where[:2], []).append((where[3], value, change.after))
        elif kind == "field":
            values_of.setdefault(where[:2], {})[where[2]] = value
        elif kind in ("name", "description"):
            now = project.record_text(*where)
            project.set_record_text(*where, *((value, now[1]) if kind == "name" else (now[0], value)))
        elif kind in ("text", "speaker"):
            texts = messages.setdefault(where, list(project.message_record(*where)))
            texts[kind == "speaker"] = value
        elif kind == "message":
            listed.append(change)
        elif kind == "behaviour":
            project.set_behaviour(*where, value)
        elif kind == "note":
            from .annotations import EMPTY
            project.set_annotation(where[0], dict(value or EMPTY))
        else:
            battles.append(change)                # after the maps: they may stop using a new battle
    whole = {change.where for change in changes if change.kind == "commands"}
    for where, packets in commands.items():
        if where in whole or where[0] in lists:                         # already there with the whole list
            continue
        project.set_commands(*where, packets, replace=True)
    for where, values in values_of.items():
        project.set_database_values(*where, {**project.database_values(*where), **values})
    for change in sorted(listed, key=lambda change: change.where):         # new messages, in their order
        if change.before is not None:
            if project.add_message(change.where[0], change.before) != change.where[1]:
                raise ValueError(f"Message {change.where[1]} would get another number here")
    for where, texts in messages.items():
        project.set_message(*where, texts)
    for change in sorted(listed, key=lambda change: change.where, reverse=True):
        if change.before is None:                  # after the maps: they may stop using it
            project.remove_message(*change.where)
    names = {"monsters": "members", "script": "script", "auto": "auto_off"}
    for change in battles:
        new = change.before
        if change.kind != "battle":
            new = replace(project.formation(*change.where), **{names[change.kind]: new})
        project.set_formation(*change.where, new)
    for table, number in gone:
        if project.record_users(table, number):
            raise ValueError(f"New record {table} {number} would go, but the project still uses it")
