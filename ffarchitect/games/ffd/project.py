"""Source-bound, fixed-size map edits over Android map packs."""
from __future__ import annotations

import copy
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import sys
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from ffd.maps.android import parse_android_map_engine

from .database_edits import DatabaseEdits
from . import behaviour_edits, encounters, event_records, formations, game_file, map_records, messages, records, script_edits, tile_marks
from .android_versions import assess_android
from .annotations import EMPTY, validate_annotation, load_annotations
from .appearance import validate_appearance
from .command_palette import is_replacement, validate_stored
from .event_commands import is_operand_change, validate_block_targets, validate_change
from .event_ir import decode_event_map, with_scripts
from .map_pack_ir import checked_index
from .messages import MessageEdits
from .own_assets import OwnAssets
from .tilesets import FILE as TILESETS, TilesetEdits
from .validation import all_map_findings


SUPPORTED_TRIGGERS = frozenset(range(9))


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def publish_directory(staged: Path, destination: Path) -> None:
    """Atomically publish without replacing even an empty destination directory."""
    if os.name == "nt":
        os.rename(staged, destination)
        return
    if not sys.platform.startswith("linux"):
        raise OSError(errno.ENOTSUP, "Atomic no-replace directory publication is unavailable")
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        rename = libc.renameat2
    except AttributeError as exc:
        raise OSError(errno.ENOTSUP, "renameat2 is unavailable") from exc
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(staged), -100, os.fsencode(destination), 1) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(destination))


@dataclass(frozen=True)
class MapRef:
    group: int
    pack: int
    map_id: int
    offset: int
    size: int
    index_hash: str
    like: str = ""             # a new map (``map_records``): the map of the files it was made from, whose bytes these are

    @property
    def key(self) -> str:
        return f"{self.group}:{self.pack}:{self.map_id}"

    @property
    def filename(self) -> str:
        return f"mpk{self.group}_{self.pack}.dat"


@dataclass
class MapData:
    """``raw`` is the map with the project's list of events in place (``event_records``); ``source`` are the bytes
    of the file (``map_records`` for a new map). They are the same unless events were added or deleted, or the map has
    another size or other properties; ``info`` and ``offsets`` belong to ``raw``."""
    ref: MapRef
    raw: bytes
    info: dict
    offsets: list[int | None]
    source: bytes = b""

    def __post_init__(self):
        self.source = self.source or self.raw

    def tile(self, layer: int, x: int, y: int) -> int:
        offset = self.cell_offset(layer, x, y)
        return int.from_bytes(self.raw[offset:offset + 2], "little")

    def cell_offset(self, layer: int, x: int, y: int) -> int:
        if not (0 <= layer < len(self.offsets)) or self.offsets[layer] is None:
            raise ValueError("Selected layer has no tile plane")
        if not (0 <= x < self.info["w"] and 0 <= y < self.info["h"]):
            raise ValueError("Tile coordinate is outside the map")
        return self.offsets[layer] + 2 * (y * self.info["w"] + x)


@dataclass(frozen=True)
class TileSnapshot:
    """Immutable, operation-local view of effective tile words.

    The caller supplies an already opened map. This does not re-read disk or
    authorize writes; write methods still perform their own fresh checks.
    """
    raw: bytes
    width: int
    height: int
    offsets: tuple[int | None, ...]
    cells: Mapping[str, int]

    def tile(self, layer: int, x: int, y: int) -> int:
        if not (0 <= layer < len(self.offsets)) or self.offsets[layer] is None:
            raise ValueError("Selected layer has no tile plane")
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Tile coordinate is outside the map")
        offset = self.offsets[layer] + 2 * (y * self.width + x)
        word = self.cells.get(f"{layer}:{x}:{y}")
        return self.raw[offset] | (self.raw[offset+1] << 8) if word is None else word


def event_offsets(raw: bytes) -> list[int]:
    """Return fixed-header offsets, rejecting truncated event packets."""
    if len(raw) < 5:
        raise ValueError("Truncated event pack")
    start = int.from_bytes(raw[:4], "big") + 4
    if start >= len(raw):
        raise ValueError("Event count is outside the map")
    count = raw[start]
    pos = start + 1
    offsets = []
    for _ in range(count):
        if pos + 0x41 > len(raw):
            raise ValueError("Truncated event header")
        offsets.append(pos)
        scripts = int.from_bytes(raw[pos + 0x3f:pos + 0x41], "big")
        pos += 0x41
        for _ in range(scripts):
            if pos >= len(raw):
                raise ValueError("Truncated event script length")
            length = raw[pos]
            pos += 1 + length
            if pos > len(raw):
                raise ValueError("Truncated event script")
    return offsets


def _event_contents(raw: bytes) -> list:
    return [(event.header, [packet.data for packet in event.packets]) for event in decode_event_map(raw).events]


def command_offsets(raw: bytes, event_index: int) -> list[tuple[int, int]]:
    offsets = event_offsets(raw)
    if type(event_index) is not int or not 0 <= event_index < len(offsets):
        raise ValueError("Event index is outside the map")
    pos = offsets[event_index]
    count = int.from_bytes(raw[pos + 0x3f:pos + 0x41], "big")
    pos += 0x41
    result = []
    for _ in range(count):
        length = raw[pos]
        pos += 1
        result.append((pos, length))
        pos += length
    return result


MOVEMENT_OFFSETS = (0x35, 0x36, 0x38, 0x3b)


def validate_movement(raw, pos, values):
    if raw[pos + 7] != 0:
        raise ValueError("Only character events have movement settings")
    original = tuple(raw[pos + index] for index in MOVEMENT_OFFSETS)
    if not isinstance(values, (tuple, list)) or len(values) != 4:
        raise ValueError("Invalid movement settings")
    for value, old, permitted in zip(values, original, (range(1, 4), range(4), range(8), range(5))):
        if type(value) is not int or (value != old and value not in permitted):
            raise ValueError("Unsupported movement setting")
    return original


GAME = "ffd"                      # the game module's key, stored in project files


class Project(DatabaseEdits, MessageEdits, encounters.EncounterEdits, formations.FormationEdits, script_edits.ScriptEdits,
              event_records.EventRecords, map_records.MapRecords, tile_marks.TileMarks, records.RecordEdits, OwnAssets, TilesetEdits,
              behaviour_edits.BehaviourEdits):
    def __init__(self, source: Path):
        self.source = Path(source).resolve(strict=True)
        if not self.source.is_dir():
            raise ValueError("Choose an extracted Android asset directory")
        self.android = assess_android(self.source)
        self._loading = False
        self.source_maps = self._index()
        if not self.source_maps:
            raise ValueError("No map records found; select an extracted Android asset folder")
        self.edits: dict[str, dict] = {}
        self.database_edits: dict[str, dict] = {}
        self.message_edits: dict[str, dict] = {}
        self.formation_edits: dict[str, dict] = {}
        self.name_edits: dict = {}
        self.annotations: dict[str, dict] = {}
        self.tileset_edits: dict[str, dict] = {}
        self.behaviour_edits: dict = {}
        self.game_details: dict = {}        # game_file.Details.stored(), when the project has been made a game

    def set_annotation(self, key, value):
        """Metadata is editor-only and may be edited even for inspection-only sources."""
        value = validate_annotation(key, value)
        if key.startswith(("map:", "event:")):
            parts = key.split(":")
            map_key = ":".join(parts[1:4])
            if map_key not in self.maps:
                raise ValueError("Annotation refers to an unknown map")
            if parts[0] == "event" and int(parts[4]) >= len(event_offsets(self.map(map_key).raw)):
                raise ValueError("Annotation refers to an unknown event entry")
        if value == EMPTY:
            self.annotations.pop(key, None)
        else:
            if key not in self.annotations and len(self.annotations) >= 20000:
                raise ValueError("Too many project annotations")
            self.annotations[key] = value

    def _require_writable(self, operation="build"):
        if self._loading:
            return
        current = assess_android(self.source)
        if not current.writable:
            raise ValueError(current.reason)
        if current != self.android:
            raise ValueError("Android source assessment changed since this project was opened")
        if operation not in current.operations:
            raise ValueError(f"Android source does not authorize {operation}: {current.reason}")

    def _index(self) -> dict[str, MapRef]:
        result = {}
        for path in sorted(self.source.glob("mpkh*.dat")):
            match = re.fullmatch(r"mpkh(\d+)\.dat", path.name)
            if not match:
                continue
            group = int(match.group(1))
            raw = path.read_bytes()
            packs = checked_index(raw, path.name)
            for pack, records in enumerate(packs):
                pack_path = self.source / f"mpk{group}_{pack}.dat"
                if records and not pack_path.is_file():
                    raise ValueError(f"Missing map pack {pack_path.name}")
                size = pack_path.stat().st_size if records else 0
                for map_id, offset, length in records:
                    if length <= 0 or offset + length > size:
                        raise ValueError(f"Invalid map range in {path.name}, pack {pack}, map {map_id}")
                    ref = MapRef(group, pack, map_id, offset, length, digest(raw))
                    if ref.key in result:
                        raise ValueError(f"Duplicate map identity {ref.key}")
                    result[ref.key] = ref
        return result

    def map(self, key: str) -> MapData:
        ref = self.maps[key]
        if digest((self.source / f"mpkh{ref.group}.dat").read_bytes()) != ref.index_hash:
            raise ValueError(f"Source map index changed: {key}")
        with (self.source / ref.filename).open("rb") as stream:
            stream.seek(ref.offset)
            raw = stream.read(ref.size)
        if len(raw) != ref.size:
            raise ValueError(f"Truncated map {key}")
        source, edit = raw, self.edits.get(key) or {}
        if edit.get("size") or edit.get("properties") or edit.get("marks"):
            raw = map_records.base_chunk(source, edit)
        info = parse_android_map_engine(raw)
        if not info or not (1 <= info["w"] <= 1024 and 1 <= info["h"] <= 1024):
            raise ValueError(f"Map {key} has an unsupported header")
        cells = info["w"] * info["h"]
        if cells > 262144:
            raise ValueError("Map is too large for the prototype")
        pos = 26 + 7 * info["n_layers"]
        event_start = int.from_bytes(raw[:4], "big") + 4
        offsets = []
        if event_start > len(raw):
            raise ValueError(f"Map {key} has an invalid event offset")
        for has_tiles, plane_a, plane_b in info["layer_flags"]:
            offsets.append(pos if has_tiles else None)
            if has_tiles:
                pos += cells * (2 + bool(plane_a) + bool(plane_b))
        if pos > event_start:
            raise ValueError(f"Map {key} tile planes overlap the event section")
        stored = edit.get("structure")
        return MapData(ref, raw if stored is None else self._structured(key, source, stored, raw), info, offsets, source)

    def map_name_ids(self) -> dict[str, int]:
        """Read the signed name ID from each indexed map header."""
        result = {}
        streams = {}
        try:
            for key, ref in self.maps.items():
                if ref.size < 8:
                    continue
                if ref.filename not in streams:
                    streams[ref.filename] = (self.source / ref.filename).open("rb")
                stream = streams[ref.filename]
                stream.seek(ref.offset + 6)
                raw = stream.read(2)
                if len(raw) != 2:
                    raise ValueError(f"Truncated map name header: {key}")
                own = (self.edits.get(key) or {}).get("properties") or {}
                result[key] = own.get("name", int.from_bytes(raw, "big", signed=True))
        finally:
            for stream in streams.values():
                stream.close()
        return result

    def _checked_edit(self, m: MapData) -> dict:
        edit = self.edits.get(m.ref.key)
        if edit and (edit["chunk_hash"] != digest(m.source) or edit["index_hash"] != m.ref.index_hash):
            raise ValueError(f"Source map {m.ref.key} changed since it was edited")
        if edit:
            for name in ("structure", *map_records.OWN):
                edit.setdefault(name, None)
        return edit or {"chunk_hash": digest(m.source), "index_hash": m.ref.index_hash,
                        "cells": {}, "events": {}, "triggers": {}, "commands": {}, "sprites": {},
                        "appearance": {}, "movement": {}, "encounters": None, "scripts": {}, "structure": None,
                        "like": m.ref.like or None, "size": None, "properties": None, "marks": None}

    def _store_edit(self, key: str, edit: dict) -> None:
        if (edit["cells"] or edit["events"] or edit["triggers"] or edit["commands"]
                or edit["sprites"] or edit["appearance"] or edit["movement"] or edit["encounters"] or edit["scripts"]
                or edit.get("structure") is not None or any(edit.get(name) for name in map_records.OWN)):
            self.edits[key] = edit
        else:
            self.edits.pop(key, None)

    def paint(self, key: str, layer: int, x: int, y: int, tile: int) -> None:
        self._require_writable("fixed_map_tiles")
        m = self.map(key)
        original = m.tile(layer, x, y)
        self._validate_tile(m, tile, original)
        edit = self._checked_edit(m)
        cell = f"{layer}:{x}:{y}"
        if tile == original:
            edit["cells"].pop(cell, None)
        else:
            edit["cells"][cell] = tile
        self._store_edit(key, edit)

    @staticmethod
    def _validate_tile(m: MapData, tile: int, original: int) -> None:
        if type(tile) is not int or (not 0 <= tile <= 0x1ff and tile != original):
            raise ValueError("Tile must use sheet slot 0 or 1 and a byte-sized tile ID")
        if tile == original:
            return
        slot = tile >> 8
        if tile and m.info[f"mc_id_slot{slot}"] < 0:
            raise ValueError(f"Map has no tileset in slot {slot}")

    def _paint_layers(self, m: MapData, changes) -> list[tuple[int, int, int, int, int]]:
        """Validate all layers and cells before publishing one sparse edit."""
        self._require_writable("fixed_map_tiles")
        edit = self._checked_edit(m)
        cells = edit["cells"].copy()
        applied = []
        seen = set()
        for layer, x, y, tile in changes:
            if any(type(v) is not int for v in (layer, x, y)):
                raise ValueError("Layer and tile coordinates must be integers")
            if (layer, x, y) in seen:
                raise ValueError("Duplicate tile coordinate in batch")
            seen.add((layer, x, y))
            original = m.tile(layer, x, y)
            self._validate_tile(m, tile, original)
            cell = f"{layer}:{x}:{y}"
            old = cells.get(cell, original)
            if old == tile:
                continue
            if tile == original:
                cells.pop(cell, None)
            else:
                cells[cell] = tile
            applied.append((layer, x, y, old, tile))
        if applied:
            self._store_edit(m.ref.key, {**edit, "cells": cells})
        return applied

    def _paint_many(self, m: MapData, layer: int, changes) -> list[tuple[int, int, int, int]]:
        return [(x, y, old, tile) for _, x, y, old, tile in
                self._paint_layers(m, ((layer, x, y, tile) for x, y, tile in changes))]

    def paint_many(self, key: str, layer: int, changes,
                   expected_hash: str | None = None) -> list[tuple[int, int, int, int]]:
        m = self.map(key)
        if expected_hash is not None and digest(m.source) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        return self._paint_many(m, layer, changes)

    def paint_layers(self, key: str, changes, *, expected_hash: str,
                     expected_index_hash: str, expected_current=None):
        """One atomic fixed-cell operation across existing native layers.

        History supplies an exact expected-current mapping; no partial undo
        or redo is possible if any touched cell or source identity changed.
        """
        m = self.map(key)
        if digest(m.source) != expected_hash or m.ref.index_hash != expected_index_hash:
            raise ValueError("Source map or index changed; reopen the map")
        changes = tuple(changes)
        if expected_current is not None:
            snapshot = self.tile_snapshot(m)
            if set(expected_current) != {(layer, x, y) for layer, x, y, _ in changes}:
                raise ValueError("History cell set does not match")
            for (layer, x, y), word in expected_current.items():
                if snapshot.tile(layer, x, y) != word:
                    raise ValueError("Tile changed since this history entry")
        return self._paint_layers(m, changes)

    def fill(self, key: str, layer: int, x: int, y: int, tile: int,
             expected_hash: str | None = None) -> list[tuple[int, int, int, int]]:
        self._require_writable("fixed_map_tiles")
        m = self.map(key)
        if expected_hash is not None and digest(m.source) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        edit = self._checked_edit(m)
        width, height = m.info["w"], m.info["h"]
        target = edit["cells"].get(f"{layer}:{x}:{y}", m.tile(layer, x, y))
        self._validate_tile(m, tile, m.tile(layer, x, y))
        if target == tile:
            return []
        seen = bytearray(width * height)
        pending = [(x, y)]
        seen[y * width + x] = 1
        changes = []
        while pending:
            cx, cy = pending.pop()
            word = edit["cells"].get(f"{layer}:{cx}:{cy}", m.tile(layer, cx, cy))
            if word != target:
                continue
            changes.append((cx, cy, tile))
            for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                if 0 <= nx < width and 0 <= ny < height and not seen[ny * width + nx]:
                    seen[ny * width + nx] = 1
                    pending.append((nx, ny))
        return self._paint_many(m, layer, changes)

    def set_trigger(self, key: str, event_index: int, trigger: int) -> None:
        self._require_writable("fixed_event_fields")
        if type(event_index) is not int or type(trigger) is not int:
            raise ValueError("Event index and trigger must be integers")
        m = self.map(key)
        offsets = event_offsets(m.raw)
        if not 0 <= event_index < len(offsets):
            raise ValueError("Event index is outside the map")
        original = m.raw[offsets[event_index] + 8]
        if trigger not in SUPPORTED_TRIGGERS and trigger != original:
            raise ValueError("Unsupported event trigger")
        if trigger in (2, 3) and trigger != original and m.raw[offsets[event_index] + 7] != 0:
            raise ValueError("Hit triggers require a character event")
        edit = self._checked_edit(m)
        event = str(event_index)
        if trigger == original:
            edit["triggers"].pop(event, None)
        else:
            edit["triggers"][event] = trigger
        self._store_edit(key, edit)

    def move_event(self, key: str, event_index: int, x: int, y: int) -> None:
        self._require_writable("fixed_event_fields")
        if any(type(value) is not int for value in (event_index, x, y)):
            raise ValueError("Event index and coordinates must be integers")
        m = self.map(key)
        offsets = event_offsets(m.raw)
        if not 0 <= event_index < len(offsets):
            raise ValueError("Event index is outside the map")
        pos = offsets[event_index]
        original = (m.raw[pos + 2], m.raw[pos + 3])
        if (x, y) != original:
            width, height = max(1, m.raw[pos + 4]), max(1, m.raw[pos + 5])
            off_x, off_y = m.raw[pos + 0x39], m.raw[pos + 0x3a]
            if not (0 <= x <= 255 and 0 <= y <= 255
                    and x + width <= m.info["w"] and y + height <= m.info["h"]
                    and x + off_x < m.info["w"] and y + off_y < m.info["h"]):
                raise ValueError("Event rectangle and actor spawn must fit within the map")
        edit = self._checked_edit(m)
        event = str(event_index)
        if (x, y) == original:
            edit["events"].pop(event, None)
        else:
            edit["events"][event] = [x, y]
        self._store_edit(key, edit)

    def set_commands(self, key: str, event_index: int, changes, *,
                     expected_hash: str | None = None,
                     expected_index_hash: str | None = None, replace: bool = False):
        """Atomically edit existing fixed-size packets in one event.

        Each change is (block, replacement, expected_current). Validate
        all replacements against the original native packet, then publish
        a copied sparse command dictionary once. A replacement keeps the
        original command and its protected bytes, unless ``replace`` allows
        another command of the same size (``command_palette``) or the block
        already holds one.
        """
        self._require_writable("fixed_event_packets")
        m = self.map(key)
        if expected_hash is not None and digest(m.raw) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        if expected_index_hash is not None and m.ref.index_hash != expected_index_hash:
            raise ValueError("Source map index changed; reopen the event")
        offsets = command_offsets(m.raw, event_index)
        edit = self._checked_edit(m)
        if str(event_index) in edit["scripts"]:
            return self._set_script_commands(key, m, event_index, changes, replace)
        commands = edit["commands"].copy()
        applied, seen = [], set()
        for block_index, packet, expected_current in changes:
            if type(block_index) is not int or not 0 <= block_index < len(offsets):
                raise ValueError("Command block index is outside the event")
            if block_index in seen:
                raise ValueError("Duplicate command block in batch")
            seen.add(block_index)
            pos, length = offsets[block_index]
            original = m.raw[pos:pos + length]
            address = f"{event_index}:{block_index}"
            current = bytes.fromhex(commands[address]) if address in commands else original
            replaced = is_replacement(original, packet) and (replace or is_operand_change(current, packet))
            if not replaced:
                validate_change(original, packet)
            validate_block_targets(original if is_operand_change(original, packet) else None,
                                   packet, block_index, len(offsets))
            if expected_current is not None and current != expected_current:
                raise ValueError("Command changed since it was opened")
            if packet == current:
                continue
            if packet == original:
                commands.pop(address, None)
            else:
                commands[address] = packet.hex()
            applied.append((block_index, current, packet))
        if applied:
            self._store_edit(key, {**edit, "commands": commands})
        return applied

    def set_command(self, key: str, event_index: int, block_index: int, packet: bytes,
                    expected_hash: str | None = None, expected_current: bytes | None = None,
                    replace: bool = False) -> None:
        self.set_commands(key, event_index, ((block_index, packet, expected_current),),
                          expected_hash=expected_hash, replace=replace)

    def set_event_sprite(self, key: str, event_index: int, model: int, variant: int,
                         expected_hash: str | None = None, expected_current=None) -> None:
        self._require_writable("fixed_event_fields")
        if any(type(value) is not int for value in (event_index, model, variant)):
            raise ValueError("Event index, sprite ID and variant must be integers")
        m = self.map(key)
        if expected_hash is not None and digest(m.raw) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        offsets = event_offsets(m.raw)
        if not 0 <= event_index < len(offsets):
            raise ValueError("Event index is outside the map")
        pos = offsets[event_index]
        if m.raw[pos + 7] != 0:
            raise ValueError("Only character events have a sprite")
        original = (int.from_bytes(m.raw[pos + 0x2b:pos + 0x2d], "big"), m.raw[pos + 0x2d])
        if (model, variant) != original and not (0 <= model < 32768 and 0 <= variant <= 255):
            raise ValueError("Sprite ID must be 0–32767 and variant 0–255")
        edit = self._checked_edit(m)
        event = str(event_index)
        current = tuple(edit["sprites"].get(event, original))
        if expected_current is not None and current != expected_current:
            raise ValueError("Event sprite changed since the editor opened")
        if (model, variant) == original:
            edit["sprites"].pop(event, None)
        else:
            edit["sprites"][event] = [model, variant]
        self._store_edit(key, edit)

    def set_appearance(self, key: str, event_index: int, data: bytes,
                       expected_hash: str | None = None, expected_current: bytes | None = None) -> None:
        self._require_writable("fixed_event_fields")
        m = self.map(key)
        if expected_hash is not None and digest(m.raw) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        offsets = event_offsets(m.raw)
        if type(event_index) is not int or not 0 <= event_index < len(offsets):
            raise ValueError("Event index is outside the map")
        pos = offsets[event_index] + 9
        original = m.raw[pos:pos + 31]
        validate_appearance(original, data)
        edit = self._checked_edit(m)
        address = str(event_index)
        current = bytes.fromhex(edit["appearance"][address]) if address in edit["appearance"] else original
        if expected_current is not None and current != expected_current:
            raise ValueError("Appearance conditions changed since the editor opened")
        if data == original:
            edit["appearance"].pop(address, None)
        else:
            edit["appearance"][address] = data.hex()
        self._store_edit(key, edit)

    def set_movement(self, key: str, event_index: int, values,
                     expected_hash: str | None = None, expected_current=None) -> None:
        self._require_writable("fixed_event_fields")
        m = self.map(key)
        if expected_hash is not None and digest(m.raw) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        offsets = event_offsets(m.raw)
        if type(event_index) is not int or not 0 <= event_index < len(offsets):
            raise ValueError("Event index is outside the map")
        pos = offsets[event_index]
        original = validate_movement(m.raw, pos, values)
        edit = self._checked_edit(m)
        address = str(event_index)
        current = tuple(edit["movement"].get(address, original))
        if expected_current is not None and current != tuple(expected_current):
            raise ValueError("Movement settings changed since the editor opened")
        if tuple(values) == original:
            edit["movement"].pop(address, None)
        else:
            edit["movement"][address] = list(values)
        self._store_edit(key, edit)

    def effective_events(self, m: MapData) -> bytes:
        """Return a map chunk with only staged event properties applied."""
        edit = self.edits.get(m.ref.key)
        if not edit:
            return m.raw
        self._checked_edit(m)
        if not any(edit[key] for key in ("events", "triggers", "commands", "sprites", "appearance", "movement", "scripts")):
            return m.raw                # with the project's list of events, when it has one
        raw = bytearray(m.raw)
        offsets = event_offsets(m.raw)
        for event, coords in edit["events"].items():
            pos = offsets[int(event)]
            raw[pos + 2:pos + 4] = bytes(coords)
        for event, trigger in edit["triggers"].items():
            raw[offsets[int(event)] + 8] = trigger
        for event, (model, variant) in edit["sprites"].items():
            pos = offsets[int(event)] + 0x2b
            raw[pos:pos + 3] = model.to_bytes(2, "big") + bytes([variant])
        for event, encoded in edit["appearance"].items():
            pos = offsets[int(event)] + 9
            data = bytes.fromhex(encoded)
            validate_appearance(m.raw[pos:pos + 31], data)
            raw[pos:pos + 31] = data
        for event, values in edit["movement"].items():
            pos = offsets[int(event)]
            validate_movement(m.raw, pos, values)
            for offset, value in zip(MOVEMENT_OFFSETS, values):
                raw[pos + offset] = value
        for address, encoded in edit["commands"].items():
            event, block = map(int, address.split(":"))
            pos, length = command_offsets(m.raw, event)[block]
            packet = bytes.fromhex(encoded)
            validate_stored(m.raw[pos:pos + length], packet)
            raw[pos:pos + length] = packet
        if not edit["scripts"]:
            return bytes(raw)
        return with_scripts(bytes(raw), {int(event): [bytes.fromhex(packet) for packet, _origin in stored]
                                         for event, stored in edit["scripts"].items()})

    def inspect_event_map(self, key: str):
        """Inspect the effective event section without enabling structural edits."""
        m = self.map(key)
        return decode_event_map(self.effective_events(m))

    def tile_snapshot(self, m: MapData) -> TileSnapshot:
        """Check edit provenance once, then freeze a copy of the sparse edits."""
        edit = self.edits.get(m.ref.key)
        if edit and (edit["chunk_hash"] != digest(m.source) or edit["index_hash"] != m.ref.index_hash):
            raise ValueError(f"Source map {m.ref.key} changed since it was edited")
        return TileSnapshot(m.raw, m.info["w"], m.info["h"], tuple(m.offsets),
                            MappingProxyType(dict(edit["cells"]) if edit else {}))

    def effective_tile(self, m: MapData, layer: int, x: int, y: int) -> int:
        edit = self.edits.get(m.ref.key)
        if edit and (edit["chunk_hash"] != digest(m.source) or edit["index_hash"] != m.ref.index_hash):
            raise ValueError(f"Source map {m.ref.key} changed since it was edited")
        return edit["cells"].get(f"{layer}:{x}:{y}", m.tile(layer, x, y)) if edit else m.tile(layer, x, y)

    def save(self, path: Path) -> None:
        path = Path(path).resolve()
        if path == self.source or self.source in path.parents:
            raise ValueError("Save the project outside the original asset folder")
        edits = {key: {name: value for name, value in edit.items()
                       if name not in ("encounters", "scripts", "structure", *map_records.OWN) or value
                       or name == "structure" and value is not None}
                 for key, edit in self.edits.items()}
        data = {"format": "ffarchitect", "version": 10, "game": GAME, "source": str(self.source), "edits": edits,
                "database_edits": self.database_edits, "message_edits": self.message_edits}
        if self.annotations:
            data["version"] = 11
            data["annotations"] = self.annotations
        if self.formation_edits or any("encounters" in edit for edit in edits.values()):
            data["version"] = 12
            data["formation_edits"] = self.formation_edits
        if any("scripts" in edit for edit in edits.values()):
            data["version"] = 13
        if any("structure" in edit for edit in edits.values()):
            data["version"] = 14
        if any("new" in edit for edit in self.message_edits.values()):
            data["version"] = 15
        if any(name in edit for edit in edits.values() for name in map_records.OWN):
            data["version"] = 16
        if self.name_edits or any("new" in edit for edit in self.database_edits.values()):
            data["version"] = 17
            data["name_edits"] = self.name_edits
        if any("marks" in edit for edit in edits.values()):
            data["version"] = tile_marks.FORMAT
        if self.game_details:
            data["version"] = game_file.PROJECT_FORMAT
            data["game_details"] = self.game_details
        if self.tileset_edits:
            data["version"] = game_file.PROJECT_FORMAT
            data["tileset_edits"] = self.tileset_edits
        if self.asset_pack is not None:
            data["version"] = game_file.PROJECT_FORMAT
            inside = path.parent in self.asset_pack.parents     # goes along when the folder of the project moves
            data["asset_pack"] = self.asset_pack.relative_to(path.parent).as_posix() if inside else str(self.asset_pack)
        if self.behaviour_edits or any(address.startswith("battle_messages:") for address in self.name_edits.get("values", ())):
            data["version"] = behaviour_edits.PROJECT_FORMAT
            data["behaviour_edits"] = self.behaviour_edits
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".ffarchitect-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2, sort_keys=True)
                stream.write("\n")
            os.replace(name, path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    @classmethod
    def load(cls, path: Path) -> "Project":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or data.get("format") != "ffarchitect"
                or type(data.get("version")) is not int or data["version"] not in range(1, behaviour_edits.PROJECT_FORMAT + 1)):
            raise ValueError("Unsupported FFArchitect project format")
        if data.get("game", GAME) != GAME:         # absent in files from before 2026-12-24
            raise ValueError("This project belongs to another game module")
        if not isinstance(data.get("source"), str) or not isinstance(data.get("edits"), dict):
            raise ValueError("Invalid project source or edits")
        project = cls(Path(data["source"]))
        project._loading = True
        if (tilesets := data.get("tileset_edits")) is not None:       # before the maps, which can use new ones
            if data["version"] < game_file.PROJECT_FORMAT:
                raise ValueError("Invalid tileset edits")
            project.load_tileset_edits(tilesets)
        project.load_new_maps(data["edits"], data["version"])
        for key, edit in data["edits"].items():
            if key not in project.maps or not isinstance(edit, dict) or not isinstance(edit.get("cells"), dict):
                raise ValueError(f"Invalid map edit {key}")
            m = project.map(key)
            if edit.get("chunk_hash") != digest(m.source) or edit.get("index_hash") != m.ref.index_hash:
                raise ValueError(f"Source map or index changed: {key}")
            project.load_map_record(key, edit, data["version"])
            project.load_structure(key, edit.get("structure"), data["version"])
            m = project.map(key)
            layers = {}
            for cell, tile in edit["cells"].items():
                if not isinstance(cell, str) or not re.fullmatch(r"\d+:\d+:\d+", cell):
                    raise ValueError(f"Invalid cell {cell}")
                layer, x, y = map(int, cell.split(":"))
                layers.setdefault(layer, []).append((x, y, tile))
            for layer, changes in layers.items():
                project._paint_many(m, layer, changes)
            events = edit.get("events", {})
            if not isinstance(events, dict) or (data["version"] == 1 and events):
                raise ValueError(f"Invalid event edits for {key}")
            for event, coords in events.items():
                if not isinstance(event, str) or not re.fullmatch(r"\d+", event):
                    raise ValueError(f"Invalid event index {event}")
                if not isinstance(coords, list) or len(coords) != 2:
                    raise ValueError(f"Invalid event position {event}")
                project.move_event(key, int(event), *coords)
            triggers = edit.get("triggers", {})
            if not isinstance(triggers, dict) or (data["version"] < 3 and triggers):
                raise ValueError(f"Invalid event trigger edits for {key}")
            for event, trigger in triggers.items():
                if not isinstance(event, str) or not re.fullmatch(r"\d+", event):
                    raise ValueError(f"Invalid event index {event}")
                project.set_trigger(key, int(event), trigger)
            commands = edit.get("commands", {})
            if not isinstance(commands, dict) or (data["version"] < 4 and commands):
                raise ValueError(f"Invalid command edits for {key}")
            for address, encoded in commands.items():
                if not isinstance(address, str) or not re.fullmatch(r"\d+:\d+", address):
                    raise ValueError(f"Invalid command address {address}")
                if not isinstance(encoded, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{2})*", encoded):
                    raise ValueError(f"Invalid command bytes at {address}")
                event, block = map(int, address.split(":"))
                project.set_command(key, event, block, bytes.fromhex(encoded), replace=True)
            sprites = edit.get("sprites", {})
            if not isinstance(sprites, dict) or (data["version"] < 6 and sprites):
                raise ValueError(f"Invalid event sprite edits for {key}")
            for event, sprite in sprites.items():
                if not isinstance(event, str) or not re.fullmatch(r"\d+", event):
                    raise ValueError(f"Invalid event index {event}")
                if not isinstance(sprite, list) or len(sprite) != 2:
                    raise ValueError(f"Invalid event sprite {event}")
                project.set_event_sprite(key, int(event), *sprite)
            appearance = edit.get("appearance", {})
            if not isinstance(appearance, dict) or (data["version"] < 8 and appearance):
                raise ValueError(f"Invalid event appearance edits for {key}")
            for event, encoded in appearance.items():
                length = 38 if data["version"] == 8 else 62
                if (not isinstance(event, str) or not re.fullmatch(r"\d+", event)
                        or not isinstance(encoded, str) or not re.fullmatch(rf"[0-9a-fA-F]{{{length}}}", encoded)):
                    raise ValueError(f"Invalid event appearance data {event}")
                value = bytes.fromhex(encoded)
                if data["version"] == 8:
                    offsets = event_offsets(m.raw)
                    if not 0 <= int(event) < len(offsets):
                        raise ValueError(f"Invalid event index {event}")
                    pos = offsets[int(event)] + 28
                    value += m.raw[pos:pos + 12]
                project.set_appearance(key, int(event), value)
            movement = edit.get("movement", {})
            if not isinstance(movement, dict) or (data["version"] < 10 and movement):
                raise ValueError(f"Invalid event movement edits for {key}")
            for event, values in movement.items():
                if not isinstance(event, str) or not re.fullmatch(r"\d+", event):
                    raise ValueError(f"Invalid event index {event}")
                project.set_movement(key, int(event), values)
            if edit.get("encounters") is not None:
                if data["version"] < 12:
                    raise ValueError(f"Invalid encounter edits for {key}")
                project.set_encounters(key, encounters.Encounters.from_json(edit["encounters"]))
            project.load_scripts(key, edit.get("scripts", {}), data["version"])
        project.load_database_edits(data.get("database_edits", {}), data["version"])
        project.load_name_edits(data.get("name_edits", {}), data["version"])
        project.load_behaviour_edits(data.get("behaviour_edits", {}), data["version"])
        project.load_message_edits(data.get("message_edits", {}), data["version"])
        project.load_formation_edits(data.get("formation_edits", {}), data["version"])
        if data["version"] < 11 and data.get("annotations"):
            raise ValueError("Annotations require project format 11")
        for key, value in load_annotations(data.get("annotations", {})).items():
            project.set_annotation(key, value)
        if details := data.get("game_details"):
            if data["version"] < game_file.PROJECT_FORMAT or not isinstance(details, dict):
                raise ValueError("The details of the game file are damaged")
            game_file.read_details(details)
            project.game_details = details
        if (pack := data.get("asset_pack")) is not None:
            if data["version"] < game_file.PROJECT_FORMAT or not isinstance(pack, str) or not pack:
                raise ValueError("Invalid folder of own pictures and sounds")
            project.set_asset_pack(Path(path).resolve().parent / pack)
        project._loading = False
        return project

    def _changed_files(self) -> list[str]:
        """Names of the source files that the applied edits touch."""
        return sorted({self.maps[key].filename for key in self.edits}
                      | {f"mpkh{self.maps[key].group}.dat" for key in self._resized_maps()}
                      | ({TILESETS} if self.tileset_edits else set())
                      | set(self.record_files()) | set(self.database_edits) | set(self.message_edits) | set(self.formation_edits))

    def _other_areas(self, key) -> bool:
        """True when a map has another number of encounter areas than in the source."""
        now = self.edits[key]["encounters"]
        return bool(now) and len(now["areas"]) != len(self.map(key).info["encount_areas"])

    def _resized_maps(self) -> list[str]:
        """Maps that are written anew, with the pack and the index they are in."""
        return [key for key, edit in self.edits.items()
                if edit["scripts"] or edit.get("structure") is not None or edit.get("like") or edit.get("size")
                or self._other_areas(key) or self.longer_through_marks(key)]

    def structural_changes(self) -> list[str]:
        """Why this project is for FFSeraph: changes that make a file longer or shorter, in words."""
        found = [f"Map {key} is new, made from map {edit['like']}" for key, edit in self.edits.items() if edit.get("like")]
        found += [f"Map {key} has another number of encounter areas" for key, edit in self.edits.items()
                  if not edit.get("like") and self._other_areas(key)]
        for key, edit in self.edits.items():
            if edit.get("like"):
                continue
            if edit.get("size"):
                source = parse_android_map_engine(self.map(key).source)
                found.append(f"Map {key} has {edit['size']['w']} × {edit['size']['h']} tiles instead of {source['w']} × {source['h']}")
            if self.longer_through_marks(key):
                found.append(f"Map {key} has marks on a layer that had none")
            if edit.get("structure") is not None:
                new = sum(type(entry) is not int for entry in edit["structure"])
                gone = len(decode_event_map(self.map(key).source).events) - len(edit["structure"]) + new
                found += [f"Map {key} has {count} {what} event{'s' if count != 1 else ''}"
                          for count, what in ((new, "new"), (gone, "deleted")) if count]
            for event in sorted(edit["scripts"], key=int):
                found.append(f"Event entry {event} of map {key} has another list of commands")
        for filename, edit in sorted(self.message_edits.items()):
            if count := len(edit.get("new", ())):
                bank = filename[3:-4]
                found.append(f"Message bank {bank} has {count} new message{'s' if count != 1 else ''}")
        if own := len(self.own_files()):
            found.append(f"{own} picture{'s' if own != 1 else ''} or sound{'s' if own != 1 else ''} of your own")
        found += self.tileset_changes()
        found += self.record_changes()
        if self.formation_edits:
            source = self.formations_of_source()
            for bank, records in self.formations().items():
                for ident, record in records.items():
                    old = source[bank].get(ident)
                    if old is None:
                        found.append(f"Battle {bank}:{ident} is new")
                    elif len(old.members) != len(record.members):
                        found.append(f"Battle {bank}:{ident} has another number of monsters")
        return found

    def _check_operations(self) -> None:
        """Every kind of edit in the project must be authorized for this release."""
        self._require_writable()
        required = set()
        for edit in self.edits.values():
            if edit["cells"]:
                required.add("fixed_map_tiles")
            if any(edit[name] for name in ("events", "triggers", "sprites", "appearance", "movement")):
                required.add("fixed_event_fields")
            if edit["commands"]:
                required.add("fixed_event_packets")
            if edit["encounters"]:
                required.add(encounters.OPERATION)
            if edit["scripts"]:
                required.add(script_edits.OPERATION)
            if edit.get("structure") is not None and not edit.get("like"):
                required.add(event_records.OPERATION)
            for name, operation in (("like", map_records.NEW_OPERATION), ("size", map_records.SIZE_OPERATION),
                                    ("properties", map_records.PROPERTY_OPERATION), ("marks", tile_marks.OPERATION)):
                if edit.get(name):
                    required.add(operation)
        for filename in self.database_edits:
            required.add("fixed_character_fields" if filename == "chara_set.dat"
                         else "fixed_database_fields")
        if self.name_edits:
            required.add(records.TEXT_OPERATION)
            if any(self.is_new_record(address.split(":")[0], int(address.split(":")[1])) for address in self.name_edits["values"]):
                required.add(records.NEW_OPERATION)
        if self.behaviour_edits:
            required.add(behaviour_edits.OPERATION)
        if self.formation_edits:
            required.add(formations.OPERATION)
        if any(edit["values"] for edit in self.message_edits.values()):
            required.add("existing_english_messages")
        if any(edit.get("new") for edit in self.message_edits.values()):
            required.add(messages.NEW_OPERATION)
        for operation in sorted(required):
            self._require_writable(operation)

    def _check_destination(self, destination: Path) -> None:
        """Separate from a source that holds only regular files and folders."""
        if destination == self.source or self.source in destination.parents or destination in self.source.parents:
            raise ValueError("Build destination must be separate from the source folder")
        if not destination.parent.is_dir():
            raise ValueError("Build destination's parent folder does not exist")
        for root, dirs, files in os.walk(self.source):
            for name in dirs + files:
                entry = Path(root) / name
                metadata = entry.lstat()
                if entry.is_symlink() or getattr(metadata, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
                    raise ValueError("Source contains a symbolic link; use a regular extracted folder")

    def _write_edits(self, staged: Path, findings: bool = False):
        """Write the applied edits into ``staged``, a copy of the source, and read them back.

        Returns the changed files, their original bytes and, when asked for, the event findings.
        """
        copied = Project(staged)
        if copied.android != self.android:
            raise ValueError("Copied Android source assessment differs from the opened project")
        if copied.source_maps != self.source_maps:
            raise ValueError("Source map indexes changed since the project was opened")
        copied.edits = copy.deepcopy(self.edits)
        copied.load_database_edits(self.database_edits, 17)
        copied.load_name_edits(self.name_edits, 17)
        copied.load_behaviour_edits(self.behaviour_edits, behaviour_edits.PROJECT_FORMAT)
        copied.load_message_edits(self.message_edits, 15)
        copied.load_formation_edits(self.formation_edits, 12)
        report = all_map_findings(copied) if findings else []
        changed_files = self._changed_files()
        original_files = {filename: (staged / filename).read_bytes() for filename in changed_files}
        rewritten = self._resized_maps()
        for key, edit in self.edits.items():
            if key not in copied.maps:
                raise ValueError(f"Map {key} is missing from copied source")
            m = copied.map(key)
            if digest(m.source) != edit["chunk_hash"] or m.ref.index_hash != edit["index_hash"]:
                raise ValueError(f"Source map or index changed: {key}")
            if key in rewritten:
                continue
            chunk = self.effective_chunk(m)
            if len(chunk) != m.ref.size:
                raise OSError(f"Verification failed while writing map {key}")
            with (staged / m.ref.filename).open("r+b") as stream:
                stream.seek(m.ref.offset)
                stream.write(chunk)
                stream.flush()
                stream.seek(m.ref.offset)
                if stream.read(m.ref.size) != chunk:
                    raise OSError(f"Verification failed while writing map {key}")
        for key in rewritten:
            self._rewrite_map(staged, key)
        # Names and battle scripts first: they are made from the files as they were.
        for filename, data in [(filename, make()) for filename, make in copied.record_files().items()]:
            (staged / filename).write_bytes(data)
            if (staged / filename).read_bytes() != data:
                raise OSError(f"Verification failed while writing {filename}")
        if self.tileset_edits:
            copied.load_tileset_edits(self.tileset_edits)
            data = copied.effective_tileset_file()
            (staged / TILESETS).write_bytes(data)
            if Project(staged).effective_tileset_file() != data:
                raise OSError(f"Verification failed while writing {TILESETS}")
        for filename in copied.formation_edits:
            data = copied.effective_formation_file()
            (staged / filename).write_bytes(data)
            if (staged / filename).read_bytes() != data:
                raise OSError(f"Verification failed while writing battles {filename}")
        for filename in copied.database_edits:
            data = copied.effective_database_file(filename)
            path = staged / filename
            path.write_bytes(data)
            if path.read_bytes() != data:
                raise OSError(f"Verification failed while writing database {filename}")
        for filename in copied.message_edits:
            bank = int(filename[3:-4])
            data = copied.effective_message_file(bank)
            path = staged / filename
            path.write_bytes(data)
            if path.read_bytes() != data:
                raise OSError(f"Verification failed while writing messages {filename}")
        return changed_files, original_files, report

    def effective_chunk(self, m: MapData) -> bytes:
        """The whole map with every edit of the project, as it is built."""
        edit, raw = self._checked_edit(m), bytearray(self.effective_events(m))
        for cell, tile in edit["cells"].items():
            pos = m.cell_offset(*map(int, cell.split(":")))
            raw[pos:pos + 2] = tile.to_bytes(2, "little")
        if not edit["encounters"]:
            return bytes(raw)
        now = self.encounters(m)
        raw[encounters.RATE_AT] = now.rate
        return encounters.with_areas(bytes(raw), encounters.table_offset(m), len(m.info["encount_areas"]), now.areas)

    def _rewrite_map(self, staged: Path, key: str) -> None:
        """Put a map of another size, or a new one, into the written copy: pack and index together."""
        from .map_pack_writer import insert_chunk, replace_chunk
        ref, m = self.maps[key], self.map(key)
        index_path, pack_path = staged / f"mpkh{ref.group}.dat", staged / ref.filename
        index, pack = index_path.read_bytes(), pack_path.read_bytes()
        chunk = self.effective_chunk(m)
        written, tiles = parse_android_map_engine(chunk), self.tile_snapshot(m)
        cells = m.info["w"] * m.info["h"]
        if ((written["w"], written["h"], written["layer_flags"]) != (m.info["w"], m.info["h"], m.info["layer_flags"])
                or len(written["encount_areas"]) != len(self.encounters(m).areas)
                or _event_contents(chunk) != _event_contents(self.effective_events(m))
                or any(int.from_bytes(chunk[at:at + 2], "little") != tiles.tile(layer, *map(int, cell.split(":")[1:]))
                       for cell in self._checked_edit(m)["cells"] for layer in [int(cell.split(":")[0])]
                       for at in [m.cell_offset(layer, *map(int, cell.split(":")[1:]))])
                or any(offset is not None and offset + 2 * cells > len(chunk) for offset in m.offsets)):
            raise OSError(f"Verification failed while writing map {key}")
        if ref.like:
            new_index, new_pack = insert_chunk(index, pack, ref.pack, ref.map_id, chunk)
        else:
            entries = checked_index(index, index_path.name)[ref.pack]
            number = next(i for i, (map_id, _offset, _size) in enumerate(entries) if map_id == ref.map_id)
            new_index, new_pack = replace_chunk(index, pack, ref.pack, number, chunk, digest(m.source))
        index_path.write_bytes(new_index)
        pack_path.write_bytes(new_pack)
        if index_path.read_bytes() != new_index or pack_path.read_bytes() != new_pack:
            raise OSError(f"Verification failed while writing map {key}")

    def build_for_test(self, folder: Path, previous=()) -> list[str]:
        """Write the edited assets for a test play into a temporary ``folder``; returns the changed files.

        The first call copies the source. Later calls with the files that ``previous`` returned only
        restore those from the source and write the current edits. A failed call leaves the folder
        unusable: delete it. A folder made here has no compatibility report and is not a build.
        """
        self._check_operations()
        folder = Path(folder).resolve()
        self._check_destination(folder)
        if folder.exists():
            for filename in {*previous, *self._changed_files()}:
                if (self.source / filename).is_file():
                    shutil.copyfile(self.source / filename, folder / filename)
                else:                       # an own picture or sound without an original
                    (folder / filename).unlink(missing_ok=True)
        else:
            shutil.copytree(self.source, folder)
        return sorted({*self.build_data(folder), *self.write_own_files(folder)})

    def build_data(self, folder: Path) -> list[str]:
        """Write the edits, without the own pictures and sounds, into ``folder``, which has the source's data files."""
        self._check_operations()
        self._write_edits(folder)
        return self._changed_files()

    def build(self, destination: Path) -> None:
        self._check_operations()
        destination = Path(destination).resolve()
        if destination.exists():
            raise ValueError("Build destination must not already exist")
        self._check_destination(destination)
        with tempfile.TemporaryDirectory(prefix=".ffarchitect-build-", dir=destination.parent) as temp:
            staged = Path(temp) / "assets"
            shutil.copytree(self.source, staged)
            report_path = staged / "ffarchitect-compatibility.json"
            if report_path.exists():
                raise ValueError("Source already contains ffarchitect-compatibility.json; cannot create build report")
            changed_files, original_files, findings = self._write_edits(staged, findings=True)
            from ffd import __version__ as oracle_version
            from ... import __version__
            report = {
                "format": "ffarchitect-compatibility-report/1",
                "editor_version": __version__,
                "project_format": 19,
                "fforacle_version": oracle_version,
                "fforacle_revision": None,
                "android_version": self.android.release_id,
                "target": "ffseraph" if (structural := self.structural_changes()) else "retail",
                "structural_changes": structural,
                "authorized_operations": sorted(self.android.operations),
                "executable_identity": "unknown",
                "retail_device_verification": "not performed",
                "ffseraph_verification": "not performed",
                "ffseraph_version": None,
                "project_profile": None,
                "compatibility": "unknown",
                "structural_verification": "edited output bytes reread; independent full-format verification not performed",
                "semantic_verification": "partial",
                "scope": "Known command hazards and selected FFSeraph appearance discrepancies in all indexed maps; not a full project validation.",
                "runtime_verification": "not performed",
                "findings": findings,
                "changed_files": [],
            }
            for filename in changed_files:
                before, after = original_files[filename], (staged / filename).read_bytes()
                report["changed_files"].append({"file": filename, "source_size": len(before),
                    "output_size": len(after), "source_sha256": digest(before), "output_sha256": digest(after)})
            report["own_files"] = [{"file": name, "output_sha256": digest((staged / name).read_bytes())}
                                   for name in self.write_own_files(staged) if (staged / name).is_file()]
            report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            publish_directory(staged, destination)
