"""A project's own maps: new maps, another size of a map, and the properties in the map's header.

All of it is part of the map's edit (``Project.edits``), next to its tiles and events::

    "like": "0:0:507"                                      a new map, made from this map of the game's files
    "size": {"w": 32, "h": 20, "tile": 17, "blank": false} another size
    "properties": {"song": 12, "start": [0, 5, 5, 0], ...} other header values

:meth:`Project.map` gives a map with these already in place. ``MapData.source`` stay the bytes of the file; for a new
map these are the bytes of the map it was made from, so every byte of a new map that FFArchitect does not know comes
from the game's own files.

A map grows and shrinks at its right and bottom edges, so every position on it keeps its meaning. New tiles take one
tile on the lowest layer and are empty above. Tiles that the file has come back when a map is made smaller and then
larger again.

New maps and other sizes change the size of the map's pack, so such a project is for FFSeraph. Properties are changed
in place.
"""
from __future__ import annotations

import copy
import re

from ffd.maps.android import parse_android_map_engine
from .tile_marks import with_marks

SIZE_OPERATION, NEW_OPERATION, PROPERTY_OPERATION = "map_size", "new_maps", "map_properties"
COMMON_EVENTS = 10000                  # the map ID of a chapter's common events
HIGHEST_ID = 9999                      # field_constant.dat 0x89 and 0x8b: the map IDs the game accepts
LONGEST_SIDE = 255                     # positions of events and encounter areas are one byte
MOST_TILES = 63750                     # the largest of the game's own maps (255 x 250)
LAYERS_AT, LAYER_SIZE = 26, 7
OWN = ("like", "size", "properties", "marks")   # the parts of a map's edit that are kept here (marks: tile_marks)
# Header bytes by name: (offset, length, signed). The rest of the header follows the tiles (see ``_places``).
HEADER = {"name": (6, 2, True), "show_name": (5, 1, False), "around": (12, 2, True), "song": (18, 1, False),
          "battle_song": (19, 1, False)}
PLACES = ("start", "background", "water_background", "tileset_0", "tileset_1", "teleport", "terrain_backgrounds")
PROPERTIES = (*HEADER, *PLACES)


def _end_of_tiles(info) -> int:
    cells = info["w"] * info["h"]
    return LAYERS_AT + LAYER_SIZE * info["n_layers"] + sum(
        cells * (2 + bool(a) + bool(b)) for tiles, a, b in info["layer_flags"] if tiles)


def lowest_layer(info) -> int:
    """The first layer that has tiles; ValueError for a map without tiles."""
    for layer, (tiles, _a, _b) in enumerate(info["layer_flags"]):
        if tiles:
            return layer
    raise ValueError("This map has no layer with tiles")


def check_size(width, height) -> None:
    if any(type(side) is not int or not 1 <= side <= LONGEST_SIDE for side in (width, height)):
        raise ValueError(f"A map is 1 to {LONGEST_SIDE} tiles wide and high")
    if width * height > MOST_TILES:
        raise ValueError(f"A map has at most {MOST_TILES:,} tiles, like the largest of the game's own; "
                         f"{width} × {height} are {width * height:,}")


# ---- the bytes ---------------------------------------------------------------------
def with_size(chunk: bytes, info, width: int, height: int, tile: int, blank=False) -> bytes:
    """``chunk`` with another size; see the module's text. ``blank``: every tile is new, and no encounter areas."""
    old_w, old_h, lowest = info["w"], info["h"], lowest_layer(info)
    pos = LAYERS_AT + LAYER_SIZE * info["n_layers"]
    out = bytearray(chunk[:pos])
    out[8:12] = width.to_bytes(2, "big") + height.to_bytes(2, "big")
    keep, rows = min(width, old_w), 0 if blank else min(height, old_h)
    for layer, (tiles, first, second) in enumerate(info["layer_flags"]):
        if not tiles:
            continue
        # The tiles, then up to two bytes per tile that FFArchitect does not change; 0 is their usual value.
        for size in (2, *([1] * (bool(first) + bool(second)))):
            new = (tile if size == 2 and layer == lowest else 0).to_bytes(size, "little")
            tail = new * (width - keep)
            for y in range(rows):
                at = pos + y * old_w * size
                out += chunk[at:at + keep * size] + tail
            out += new * (width * (height - rows))
            pos += old_w * old_h * size
    events = int.from_bytes(chunk[:4], "big") + 4
    rest = bytearray(chunk[pos:events])             # default place, tilesets, ..., encounter areas
    x, y = (int.from_bytes(rest[at:at + 2], "big", signed=True) for at in (1, 3))
    rest[1:5] = (max(0, min(x, width - 1)).to_bytes(2, "big") + max(0, min(y, height - 1)).to_bytes(2, "big"))
    if blank:
        areas = len(info["encount_areas"])
        out[24] = 0
        rest = rest[:len(rest) - LAYER_SIZE * areas - 1] + b"\0"
    out += rest
    out[:4] = (len(out) - 4).to_bytes(4, "big")
    return bytes(out) + chunk[events:]


def _places(info) -> dict:
    """{property: offsets of its bytes} for the values after the tiles and the split ones."""
    end = _end_of_tiles(info)
    return {"start": tuple(range(end, end + 6)), "tileset_0": (end + 6, end + 7), "tileset_1": (end + 8, end + 9),
            "teleport": (end + 21,), "terrain_backgrounds": (end + 22,),
            "background": (20, 22), "water_background": (21, 23)}


def read_properties(chunk: bytes, info) -> dict:
    """The header values that can be changed; pairs and the start place as tuples."""
    found = {name: int.from_bytes(chunk[at:at + size], "big", signed=signed) for name, (at, size, signed) in HEADER.items()}
    signed8 = lambda value: value - 256 if value > 127 else value
    for name, offsets in _places(info).items():
        raw = bytes(chunk[at] for at in offsets)
        if name == "start":
            value = (raw[0], int.from_bytes(raw[1:3], "big", signed=True), int.from_bytes(raw[3:5], "big", signed=True), raw[5])
        elif len(raw) == 1:
            value = raw[0]
        else:
            value = (signed8(raw[0]) if name.startswith("tileset") else raw[0], raw[1])
        found[name] = value
    return found


def with_properties(chunk: bytes, info, values) -> bytes:
    out, places = bytearray(chunk), _places(info)
    for name, value in values.items():
        if name in HEADER:
            at, size, signed = HEADER[name]
            out[at:at + size] = value.to_bytes(size, "big", signed=signed)
        elif name == "start":
            layer, x, y, facing = value
            at = places[name][0]
            out[at:at + 6] = bytes([layer]) + x.to_bytes(2, "big") + y.to_bytes(2, "big") + bytes([facing])
        else:
            for at, part in zip(places[name], value if isinstance(value, (tuple, list)) else (value,)):
                out[at] = part & 255
    return bytes(out)


def base_chunk(source: bytes, edit) -> bytes:
    """The bytes of a map with its size, properties and tile marks, before the project's list of events."""
    chunk, info = source, None
    if size := edit.get("size"):
        info = parse_android_map_engine(chunk)
        chunk = with_size(chunk, info, size["w"], size["h"], size["tile"], size["blank"])
    if values := edit.get("properties"):
        chunk = with_properties(chunk, parse_android_map_engine(chunk), values)
    if marks := edit.get("marks"):
        chunk = with_marks(chunk, parse_android_map_engine(chunk), marks)
    return chunk


# ---- the project -------------------------------------------------------------------
class MapRecords:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`; ``source_maps`` are the maps of the files."""

    @property
    def maps(self) -> dict:
        """Every map: those of the files, and the project's new ones after the maps of their pack with lower IDs."""
        new = tuple([(key, edit["like"]) for key, edit in self.edits.items() if edit.get("like")])
        if not new:
            return self.source_maps
        if self.__dict__.get("_maps", (None,))[0] != new:
            from dataclasses import replace
            made = {}
            for key, like in new:
                ref = self.source_maps[like]
                made.setdefault((ref.group, ref.pack), []).append(
                    replace(ref, map_id=int(key.rsplit(":", 1)[1]), like=like))
            refs = []
            for ref in self.source_maps.values():
                waiting = made.get((ref.group, ref.pack), [])
                for other in sorted((r for r in waiting if r.map_id < ref.map_id), key=lambda r: r.map_id):
                    refs.append(other)
                    waiting.remove(other)
                refs.append(ref)
            last = {(ref.group, ref.pack): at for at, ref in enumerate(refs)}
            for place in sorted((place for place, waiting in made.items() if waiting), key=last.get, reverse=True):
                refs[last[place] + 1:last[place] + 1] = sorted(made[place], key=lambda r: r.map_id)
            self._maps = new, {ref.key: ref for ref in refs}
        return self._maps[1]

    def is_new_map(self, key: str) -> bool:
        return bool((self.edits.get(key) or {}).get("like"))

    def file_map(self, m) -> str:
        """The map of the game's files that the bytes of ``m`` come from."""
        return m.ref.like or m.ref.key

    # ---- new maps -----------------------------------------------------------------
    def free_map_id(self, group: int) -> int:
        """The next number after the chapter's own maps that no chapter uses."""
        used = {ref.map_id for ref in self.maps.values()}
        own = [ref.map_id for ref in self.maps.values() if ref.group == group and ref.map_id < 9000]
        for number in (*range(max(own, default=-1) + 1, HIGHEST_ID + 1), *range(HIGHEST_ID + 1)):
            if number not in used:
                return number
        raise ValueError("There is no free map number")

    def _check_new_map(self, key: str, like: str) -> None:
        if like not in self.source_maps:
            raise ValueError(f"There is no map {like} in the source files")
        base = self.source_maps[like]
        if base.map_id == COMMON_EVENTS:
            raise ValueError("The common events of a chapter are not a map; choose another map to start from")
        match = re.fullmatch(r"(\d+):(\d+):(0|[1-9]\d*)", key) if isinstance(key, str) else None
        if match is None or (int(match[1]), int(match[2])) != (base.group, base.pack):
            raise ValueError("A new map belongs to the chapter and pack of the map it was made from")
        if int(match[3]) > HIGHEST_ID:
            raise ValueError(f"A map number is 0 to {HIGHEST_ID}")
        if any(ref.group == base.group and ref.map_id == int(match[3]) for ref in self.maps.values()):
            raise ValueError(f"The chapter has a map {match[3]} already")

    def add_map(self, near: str, map_id: int, size=None, tile: int = 0) -> str:
        """A new map in the chapter of ``near``; returns its key.

        Without ``size`` it is a copy of ``near`` as it is in the project now, with tiles, events and encounters.
        With ``size`` (width, height) it is empty: ``tile`` everywhere on the lowest layer, no events and no
        encounters, and the tilesets, songs and backgrounds of ``near``.
        """
        self._require_writable(NEW_OPERATION)
        m = self.map(near)
        like = self.file_map(m)
        key = f"{m.ref.group}:{m.ref.pack}:{map_id}"
        self._check_new_map(key, like)
        edit = copy.deepcopy(self._checked_edit(m))
        if size is not None:
            check_size(*size)
            lowest_layer(m.info)
            self._validate_tile(m, tile, -1)
            empty = {name: type(value)() for name, value in edit.items() if isinstance(value, dict)}
            edit = {**edit, **empty, "encounters": None, "structure": [], "properties": edit["properties"],
                    "size": {"w": size[0], "h": size[1], "tile": tile, "blank": True}}
            if (values := edit["properties"]) and "start" in values:
                edit["properties"] = {name: value for name, value in values.items() if name != "start"} or None
        self.edits[key] = {**edit, "like": like}
        try:
            self.map(key)
        except (ValueError, IndexError):
            del self.edits[key]
            raise
        if size is None:
            self.annotations.update({f"event:{key}:{name.rsplit(':', 1)[1]}": copy.deepcopy(value)
                                     for name, value in self.annotations.items() if name.startswith(f"event:{near}:")})
        return key

    def delete_map(self, key: str) -> None:
        """Take a new map out of the project again, with everything that was done on it."""
        self._require_writable(NEW_OPERATION)
        if not self.is_new_map(key):
            raise ValueError("Only maps that were made in this project can be deleted")
        del self.edits[key]
        for name in [name for name in self.annotations if name == f"map:{key}" or name.startswith(f"event:{key}:")]:
            del self.annotations[name]

    # ---- size ------------------------------------------------------------------------
    def outside(self, m, width: int, height: int) -> list[str]:
        """What would lie outside a map of this size, in words: events and encounter areas."""
        from .event_ir import decode_event_map
        found, numbers = [], []
        for event in decode_event_map(self.effective_events(m)).events:
            h = event.header
            if (h[2] + max(1, h[4]) > width or h[3] + max(1, h[5]) > height
                    or h[2] + h[0x39] >= width or h[3] + h[0x3a] >= height):
                numbers.append(int.from_bytes(h[:2], "big"))
        if numbers:
            found.append(f"event{'s' if len(numbers) > 1 else ''} " + ", ".join(map(str, numbers[:8]))
                         + (" and more" if len(numbers) > 8 else ""))
        areas = [i for i, area in enumerate(self.encounters(m).areas, 1) if area.x + area.w > width or area.y + area.h > height]
        if areas:
            found.append(f"encounter area{'s' if len(areas) > 1 else ''} " + ", ".join(map(str, areas[:8]))
                         + (" and more" if len(areas) > 8 else ""))
        return found

    def resize_map(self, key: str, width: int, height: int, tile: int = 0) -> None:
        """Another size, at the right and bottom edges; ``tile`` fills what is new on the lowest layer."""
        self._require_writable(SIZE_OPERATION)
        check_size(width, height)
        m = self.map(key)
        if m.ref.map_id == COMMON_EVENTS:
            raise ValueError("The common events of a chapter are not a map")
        old_w, old_h = m.info["w"], m.info["h"]
        if (width, height) == (old_w, old_h):
            return
        if beyond := self.outside(m, width, height):
            raise ValueError("Move or delete first what would lie outside the map: " + "; ".join(beyond))
        self._validate_tile(m, tile, -1)
        before = self.edits.get(key)
        edit, now = dict(self._checked_edit(m)), self.tile_snapshot(m)
        blank = bool(edit["size"] and edit["size"]["blank"])
        original = parse_android_map_engine(m.source)
        same = not blank and (width, height) == (original["w"], original["h"])
        edit["size"] = None if same else {"w": width, "h": height, "tile": tile, "blank": blank}
        if (values := edit["properties"]) and "start" in values:
            layer, x, y, facing = values["start"]
            edit["properties"] = {**values, "start": [layer, min(x, width - 1), min(y, height - 1), facing]}
        edit["marks"] = {cell: value for cell, value in (edit["marks"] or {}).items()
                         if int(cell.split(":")[1]) < width and int(cell.split(":")[2]) < height} or None
        edit["cells"] = {}
        self.edits[key] = edit
        try:
            new, cells = self.map(key), {}
            for layer, offset in enumerate(new.offsets):       # what the map showed before stays as it was
                if offset is None:
                    continue
                for y in range(min(old_h, height)):
                    for x in range(min(old_w, width)):
                        if (word := now.tile(layer, x, y)) != new.tile(layer, x, y):
                            cells[f"{layer}:{x}:{y}"] = word
            self._store_edit(key, {**edit, "cells": cells})
        except BaseException:
            self.edits.pop(key, None)
            if before is not None:
                self.edits[key] = before
            raise

    # ---- properties --------------------------------------------------------------------
    def map_properties(self, m) -> dict:
        return read_properties(m.raw, m.info)

    def set_map_properties(self, key: str, new: dict, expected_current=None) -> None:
        """Give a map other header values; names that ``new`` leaves out stay."""
        self._require_writable(PROPERTY_OPERATION)
        m = self.map(key)
        if m.ref.map_id == COMMON_EVENTS:
            raise ValueError("The common events of a chapter are not a map")
        now = self.map_properties(m)
        if expected_current is not None and now != expected_current:
            raise ValueError("The properties of the map changed since they were opened")
        if not isinstance(new, dict) or not set(new) <= set(PROPERTIES):
            raise ValueError("Unknown map property")
        new = {name: tuple(value) if isinstance(value, (list, tuple)) else value for name, value in new.items()}
        changed = {name: value for name, value in new.items() if value != now[name]}
        edit = dict(self._checked_edit(m))
        plain = base_chunk(m.source, {"size": edit["size"]})
        original = read_properties(plain, parse_android_map_engine(plain))
        self._check_properties(m, {name: value for name, value in changed.items() if value != original[name]})
        values = {name: value for name, value in {**now, **changed}.items() if value != original[name]}
        self._store_edit(key, {**edit, "properties": {
            name: list(value) if isinstance(value, tuple) else value for name, value in values.items()} or None})

    def _check_properties(self, m, changed) -> None:
        for name, value in changed.items():
            parts = value if isinstance(value, tuple) else (value,)
            if (any(type(part) is not int for part in parts)
                    or len(parts) != {"start": 4, "background": 2, "water_background": 2, "tileset_0": 2, "tileset_1": 2}.get(name, 1)):
                raise ValueError("Invalid map property")
            if name == "name" and not 0 <= value <= 32767:
                raise ValueError("Invalid map name number")
            if name in ("show_name", "teleport", "terrain_backgrounds") and value not in (0, 1):
                raise ValueError("Invalid map property")
            if name in ("song", "battle_song") and not 0 <= value <= 255:
                raise ValueError("A song number is 0 to 255")
            if name == "around":
                slot = value >> 8
                tileset = changed.get(f"tileset_{slot}", (m.info.get(f"mc_id_slot{slot}", -1), 0))
                if not 0 <= value <= 0x1ff or value and tileset[0] < 0:
                    raise ValueError("The tile around the map must be one of its tilesets")
            if name in ("background", "water_background"):
                self._need_picture("battle background", "btlbg", *value)
            if name == "start":
                layer, x, y, facing = value
                if not (0 <= x < m.info["w"] and 0 <= y < m.info["h"]):
                    raise ValueError("The default place must lie on the map")
                if not 0 <= facing <= 3 or not (0 <= layer < len(m.offsets) and m.offsets[layer] is not None):
                    raise ValueError("Invalid default place")
            if name.startswith("tileset"):
                slot = int(name[-1])
                if value[0] >= 0:
                    self._need_picture("tileset", "mc", *value)
                    continue
                snapshot, cells = self.tile_snapshot(m), range(m.info["w"] * m.info["h"])
                if value[0] != -1 or any((word := snapshot.tile(layer, at % m.info["w"], at // m.info["w"])) and word >> 8 == slot
                                         for layer, offset in enumerate(m.offsets) if offset is not None for at in cells):
                    raise ValueError(f"Tiles of tileset {slot} are on the map; it cannot be taken away")

    def _need_picture(self, what, stem, ident, variant) -> None:
        if not 0 <= ident <= 127 or not 0 <= variant <= 255 or not self._loading and not any(
                (folder / f"{stem}{ident}_{variant}{end}").is_file()
                for folder in (self.source, self.asset_pack) if folder is not None for end in (".dat", ".png")):
            raise ValueError(f"There is no {what} {ident}:{variant} in the game or among your own pictures")

    # ---- the project file ------------------------------------------------------------
    def load_new_maps(self, edits, version: int) -> None:
        """Before the other edits: they may be on a new map, or name one."""
        for key, edit in edits.items():
            like = edit.get("like") if isinstance(edit, dict) else None
            if like is None:
                continue
            if version < 16 or not isinstance(like, str):
                raise ValueError(f"Invalid new map {key}")
            self._check_new_map(key, like)
            self.edits[key] = {**self._checked_edit(self.map(like)), "like": like}

    def load_map_record(self, key: str, edit, version: int) -> None:
        size, values = edit.get("size"), edit.get("properties")
        if version < 16 and (size is not None or values is not None):
            raise ValueError(f"Invalid map size or properties for {key}")
        if size is not None:
            if (not isinstance(size, dict) or set(size) != {"w", "h", "tile", "blank"} or type(size["blank"]) is not bool
                    or size["blank"] and not self.is_new_map(key)):
                raise ValueError(f"Invalid map size for {key}")
            check_size(size["w"], size["h"])
            m = self.map(key)
            lowest_layer(m.info)
            self._validate_tile(m, size["tile"], -1)
            self._store_edit(key, {**self._checked_edit(m), "size": dict(size)})
        if values is not None:
            self.set_map_properties(key, values)
        self.load_marks(key, edit.get("marks"), version)
