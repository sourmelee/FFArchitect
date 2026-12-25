"""Marks on tiles: where the party can walk, and what a tile does besides, tile by tile.

Every tile picture brings its own answer (``capk.dat``). A map can say something else for a cell: a layer may have a
plane of one byte per cell behind its tiles, and a value there replaces what the picture says (FFOracle
``docs/formats/maps.md`` "Cell flags", ARM). 784 of the game's 1,679 maps have such a plane; the game looks at the
layer a character stands on.

A project keeps its marks in the map's edit, ``"marks": {"layer:x:y": value}``; :func:`with_marks` writes them into
the map's bytes and gives a layer the plane when it has none. That makes the map longer, so such a project is for
FFSeraph; on a layer with a plane the bytes change in place.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

OPERATION = "tile_marks"
FORMAT = 18                            # the first project format with marks
LAYERS_AT, LAYER_SIZE = 26, 7
PLANE_BYTE = 1                         # in a layer's header: the plane of marks follows its tiles


@dataclass(frozen=True)
class Mark:
    value: int
    title: str
    hint: str
    common: bool = True


MARKS = (
    Mark(0, "As the tile says", "Takes a mark away: the picture of the tile decides again."),
    Mark(1, "Blocked", "Nobody can walk here."),
    Mark(2, "Free", "Everybody can walk here, from every side."),
    Mark(6, "In front of the upper layer", "Free as the tile says, and who stands here is drawn over the tiles of layer 1 "
         "instead of under them: for the tile before a sign, a shelf or a tree."),
    Mark(8, "Counter", "The party talks across it to who stands behind."),
    Mark(11, "Only for the party", "The party can walk here, other characters cannot."),
    Mark(9, "Shallow water", "Feet are under water; battles have the map's water background."),
    Mark(7, "Damage", "Every step costs HP."),
    Mark(5, "Out of sight", "Who stands here is not drawn: behind a wall, in a house.", False),
    Mark(4, "Steps to layer 0", "Who walks here is on layer 0 afterwards: the lower end of a bridge.", False),
    Mark(3, "Steps to layer 1", "Who walks here is on layer 1 afterwards: the upper end of a bridge.", False),
    Mark(16, "Steps to layer 2", "Who walks here is on layer 2 afterwards.", False),
    Mark(17, "In front of layer 2", "Drawn over the tiles of layers 1 and 2.", False),
)
BY_VALUE = {mark.value: mark for mark in MARKS}


def plane_offsets(info) -> list:
    """For each layer the offset of its plane of marks, or None."""
    pos, cells, found = LAYERS_AT + LAYER_SIZE * info["n_layers"], info["w"] * info["h"], []
    for tiles, other, marks in info["layer_flags"]:
        found.append(pos + cells * (2 + bool(other)) if tiles and marks else None)
        if tiles:
            pos += cells * (2 + bool(other) + bool(marks))
    return found


def layers_of(marks) -> set:
    return {int(cell.split(":")[0]) for cell in marks or ()}


def without_plane(info, marks) -> list:
    """The marked layers that have no plane yet."""
    return sorted(layer for layer in layers_of(marks) if not info["layer_flags"][layer][2])


def with_marks(chunk: bytes, info, marks) -> bytes:
    """``chunk`` with the marks in place."""
    if missing := without_plane(info, marks):
        out, pos, cells = bytearray(chunk[:LAYERS_AT + LAYER_SIZE * info["n_layers"]]), 0, info["w"] * info["h"]
        pos = len(out)
        for layer, (tiles, other, plane) in enumerate(info["layer_flags"]):
            if tiles:
                size = cells * (2 + bool(other) + bool(plane))
                out += chunk[pos:pos + size]
                pos += size
            if layer in missing:
                out[LAYERS_AT + LAYER_SIZE * layer + PLANE_BYTE] = 1
                out += bytes(cells)
        events = int.from_bytes(chunk[:4], "big") + 4
        out += chunk[pos:events]
        out[:4] = (len(out) - 4).to_bytes(4, "big")
        chunk = bytes(out) + chunk[events:]
        info = {**info, "layer_flags": [(tiles, other, plane or layer in missing)
                                        for layer, (tiles, other, plane) in enumerate(info["layer_flags"])]}
    out, planes = bytearray(chunk), plane_offsets(info)
    for cell, value in (marks or {}).items():
        layer, x, y = map(int, cell.split(":"))
        out[planes[layer] + y * info["w"] + x] = value
    return bytes(out)


class TileMarks:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`."""

    def mark(self, m, layer: int, x: int, y: int) -> int:
        """The value at a cell now, 0 without a plane. ``m`` has the project's marks in it already."""
        offset = m.cell_offset(layer, x, y)
        planes = plane_offsets(m.info)
        return m.raw[planes[layer] + (offset - m.offsets[layer]) // 2] if planes[layer] is not None else 0

    def marks_make_longer(self, m, layer: int) -> bool:
        """True when a first mark on this layer makes the map longer."""
        return not m.info["layer_flags"][layer][2]

    def set_marks(self, key: str, layer: int, changes, expected=None) -> list[tuple[int, int, int, int]]:
        """``changes`` = (x, y, value); returns (x, y, before, after) of the cells that changed.
        ``expected`` = {(x, y): value now} for undo."""
        from .map_records import COMMON_EVENTS, base_chunk
        from ffd.maps.android import parse_android_map_engine
        self._require_writable(OPERATION)
        m, changes = self.map(key), list(changes)
        if m.ref.map_id == COMMON_EVENTS:
            raise ValueError("The common events of a chapter are not a map")
        edit = dict(self._checked_edit(m))
        plain = base_chunk(m.source, {**edit, "marks": None})
        info = parse_android_map_engine(plain)
        plane = plane_offsets(info)[layer] if 0 <= layer < len(info["layer_flags"]) else None
        marks, applied, seen = dict(edit["marks"] or {}), [], set()
        for x, y, value in changes:
            now = self.mark(m, layer, x, y)
            if expected is not None and expected.get((x, y)) != now:
                raise ValueError("Tile marks changed since this history entry")
            if (x, y) in seen:
                raise ValueError("Duplicate tile coordinate in batch")
            seen.add((x, y))
            original = plain[plane + y * info["w"] + x] if plane is not None else 0
            if type(value) is not int or value not in BY_VALUE and value != original:
                raise ValueError("Unknown tile mark")
            if value == now:
                continue
            if value == original:
                marks.pop(f"{layer}:{x}:{y}", None)
            else:
                marks[f"{layer}:{x}:{y}"] = value
            applied.append((x, y, now, value))
        if applied:
            self._store_edit(key, {**edit, "marks": marks or None})
        return applied

    def longer_through_marks(self, key: str) -> bool:
        """True when marks gave a layer of a map its plane."""
        from ffd.maps.android import parse_android_map_engine
        marks = self.edits[key].get("marks")
        return bool(marks) and bool(without_plane(parse_android_map_engine(self.map(key).source), marks))

    def load_marks(self, key: str, marks, version: int) -> None:
        if marks is None:
            return
        if (version < FORMAT or not isinstance(marks, dict)
                or any(not isinstance(cell, str) or not re.fullmatch(r"\d+:\d+:\d+", cell) for cell in marks)):
            raise ValueError(f"Invalid tile marks for {key}")
        layers = {}
        for cell, value in marks.items():
            layer, x, y = map(int, cell.split(":"))
            layers.setdefault(layer, []).append((x, y, value))
        for layer, changes in layers.items():
            self.set_marks(key, layer, changes)
