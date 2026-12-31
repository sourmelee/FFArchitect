"""Bounded access to FFKeymaker GBA form 8. No engine execution or relocation."""
from __future__ import annotations

import struct
from collections import namedtuple
from dataclasses import dataclass
from pathlib import Path

from .format import regular

MAX_ROM = 32 * 1024 * 1024
MAP = struct.Struct("<5HBBHHBBH8I8H")
GAME = struct.Struct("<IBBBBHHH9H6I")
PERSON = struct.Struct("<hhHBBHBBhhHHHBBHH")
CHEST = struct.Struct("<hhHBBHHHHHHI")
Person = namedtuple("Person", "x y figure facing bits pause pace over left top width height says pages reserved row keeps")
Chest = namedtuple("Chest", "x y mark bits pages picture says row number count reserved gil")


def _require(test, detail):
    if not test:
        raise ValueError(f"Invalid FFKeymaker cartridge · {detail}")


def _align(n):
    return (n + 3) & ~3


@dataclass(frozen=True)
class Field:
    label: str
    offset: int
    kind: str
    maximum: int
    minimum: int = 0

    def read(self, data):
        return struct.unpack_from("<" + self.kind, data, self.offset)[0]


class Map:
    def __init__(self, number, offset, blob):
        _require(len(blob) >= MAP.size, "short map header")
        self.number, self.offset, self.blob = number, offset, blob
        (w, h, tiles, squares, colours, layers, under, x, y, facing, flags, exits,
         palette, pictures, blocks, cells, walls, ways, people, chests, _, _, _, persons,
         _, boxes, _, _) = MAP.unpack_from(blob)
        _require(w and h and 0 < tiles <= 768 and squares and 0 < colours <= 248
                 and 1 <= layers <= 3 and under <= layers and flags == 1
                 and x < w and y < h and facing < 4, f"map {number} dimensions or start")
        _require(palette == MAP.size and pictures == palette + _align(2*colours)
                 and blocks >= pictures + 4 and blocks % 4 == 0 and cells == blocks + squares*8
                 and walls == cells + _align(w*h*layers*2) and ways == walls + _align(w*h)
                 and people == ways + 16*exits and chests == people + 28*persons
                 and chests + 24*boxes <= len(blob), f"map {number} section boundaries")
        _require(struct.unpack_from("<I", blob, pictures)[0] == ((tiles*64 << 8) | 16),
                 f"map {number} packed tile size")
        self.width, self.height, self.start = w, h, (x, y, facing)
        self.tiles, self.squares, self.colours, self.layers = tiles, squares, colours, layers
        self.palette, self.pictures, self.blocks, self.cells = palette, pictures, blocks, cells
        self.wall_offset, self.person_offset, self.chest_offset = walls, people, chests
        self.walls = blob[walls:ways]
        self.exits = list(struct.iter_unpack("<hhHH8x", blob[ways:people]))
        self.people = list(struct.iter_unpack("<hh3xB20x", blob[people:chests]))
        self.chests = list(struct.iter_unpack("<hh2xB17x", blob[chests:chests+24*boxes]))

    def person(self, index):
        if not 0 <= index < len(self.people):
            raise ValueError("Choose a person on this map.")
        return Person(*PERSON.unpack_from(self.blob, self.person_offset + index*PERSON.size))

    def chest(self, index):
        if not 0 <= index < len(self.chests):
            raise ValueError("Choose a chest on this map.")
        return Chest(*CHEST.unpack_from(self.blob, self.chest_offset + index*CHEST.size))

    def cell(self, x, y):
        if not 0 <= x < self.width or not 0 <= y < self.height:
            raise ValueError("Choose a square inside the map.")
        return y*self.width+x

    def square(self, layer, x, y):
        if not 0 <= layer < self.layers:
            raise ValueError("Choose a layer on this map.")
        at = self.cells + 2*(layer*self.width*self.height+self.cell(x, y))
        return struct.unpack_from("<H", self.blob, at)[0]

    def check_start(self, x, y, facing):
        if not (all(type(v) is int for v in (x, y, facing))
                and 0 <= x < self.width and 0 <= y < self.height and 0 <= facing < 4):
            raise ValueError("Choose a square on this map and a direction.")
        if (self.walls[y*self.width+x] not in (0, 2)
                or any(px == x and py == y and flags & 1 for px, py, flags in self.people + self.chests)
                or any(a <= x < a+w and b <= y < b+h for a, b, w, h in self.exits)):
            raise ValueError("Choose an open square away from exits, solid people and chests.")


class Cartridge:
    @classmethod
    def open(cls, path):
        path = Path(path)
        regular(path)
        with path.open("rb") as stream:
            return cls(stream.read(MAX_ROM + 1))

    def __init__(self, data):
        if not 0xe0 <= len(data) <= MAX_ROM or data[0xc0:0xc4] != b"FFKM":
            raise ValueError("Choose a GBA cartridge built with FFKeymaker (up to 32 MiB).")
        self.data = bytes(data)
        version, base, reserved = struct.unpack_from("<III", data, 0xc4)
        if version != 8:
            raise ValueError(f"FFKeymaker pack {version} detected. This editor supports form 8 only.")
        _require(data[0xbd] == (-(sum(data[0xa0:0xbd])+25) & 255), "GBA header checksum")
        _require(not reserved and 0xd0 <= base <= len(data)-16 and base % 16 == 0, "engine boundary")
        tag, form, count, size, self.start, figure = struct.unpack_from("<4sHHIHH", data, base)
        cursor = 16 + count*12
        _require(tag == b"FFKP" and form == version and cursor <= size == len(data)-base, "pack header")
        self.title = data[0xa0:0xac].rstrip(b"\0 ").decode("ascii", "replace")
        self.base = base
        self.maps, self.fields, self.party = {}, [], []
        self.bag, self.pages = [], []
        self.limits = {}
        self.slots = self.initial_page = 0
        view = memoryview(self.data)[base:]
        parts = {}
        for kind, number, at, length in struct.iter_unpack("<HHII", view[16:cursor]):
            _require(1 <= kind <= 6 and (kind, number) not in parts and at == cursor
                     and length and length % 4 == 0 and at+length <= size, "part directory")
            parts[kind, number] = (base+at, view[at:at+length])
            cursor += length
        _require(cursor == size and (1, self.start) in parts and (2, figure) in parts, "starting map or figure")
        for (kind, number), part in parts.items():
            if kind == 1:
                self.maps[number] = Map(number, *part)
        if (6, 0) in parts:
            self._game(*parts[6, 0])

    def _game(self, base, blob):
        _require(len(blob) >= GAME.size, "short game header")
        _, players, kinds, pages, _, slots, stacks, names, *rest = GAME.unpack_from(blob)
        members, groups, bag, commands, labels, helps = rest[-6:]
        _require(players <= 4 and pages <= 32 and stacks <= slots <= 1024 and members == GAME.size
                 and groups == members + 12*players and bag == groups + 8*kinds
                 and commands == bag + 8*stacks and labels == commands + 4*pages
                 and helps == labels + _align(names*2) and helps + _align(names*2) == len(blob),
                 "new game section boundaries")
        self.fields.append(Field("Starting gil", base, "I", 0xffffffff))
        self.slots = slots
        commands_in_order = sorted(struct.iter_unpack("<BBH", blob[commands:labels]), key=lambda row: -row[1])
        self.pages = [page for page, _, _ in commands_in_order]
        self.initial_page = next((i for i, (_, above, _) in enumerate(commands_in_order) if not above), 0)
        for i in range(players):
            at = base + members + 12*i
            self.party.append(len(self.fields))
            for label, offset, kind, limit in (("Level", 6, "B", 255), ("HP", 8, "H", 65535),
                                               ("Max HP", 10, "H", 65535)):
                self.fields.append(Field(f"Member {i+1} · {label}", at+offset, kind, limit))
        limits = {}
        for first, many, most in struct.iter_unpack("<HHB3x", blob[groups:bag]):
            _require(most and many and first+many <= names and len(limits)+many <= slots, "bag range")
            limits.update(dict.fromkeys(range(first, first+many), most))
        _require(len(limits) == slots, "overlapping or missing bag ranges")
        self.limits = limits
        places, items = set(), set()
        for i, (place, number, count) in enumerate(struct.iter_unpack("<HHB3x", blob[bag:commands])):
            _require(place < slots and place not in places and number not in items
                     and 1 <= count <= limits.get(number, 0), "starting bag")
            places.add(place)
            items.add(number)
            self.bag.append((place, number, count))
            self.fields.append(Field(f"Slot {place} · Item {number}", base+bag+8*i+4, "B", limits[number], 1))
        self._check_party(self.data)

    def _check_party(self, data):
        for index in self.party:
            if self.fields[index+1].read(data) > self.fields[index+2].read(data):
                raise ValueError("Starting HP cannot exceed maximum HP.")

    def edited(self, changes, start=None, draft=None):
        """Apply only known field indices and a single optional (map, x, y, facing)."""
        result = bytearray(self.data)
        if draft is not None:
            if draft.cart is not self:
                raise ValueError("These edits belong to another cartridge.")
            draft.write(result, start)
        for index, value in changes.items():
            if type(index) is not int or not 0 <= index < len(self.fields):
                raise ValueError("Unknown cartridge field")
            field = self.fields[index]
            if type(value) is not int or not field.minimum <= value <= field.maximum:
                raise ValueError(f"{field.label} must be between {field.minimum} and {field.maximum}.")
            struct.pack_into("<" + field.kind, result, field.offset, value)
        self._check_party(result)
        if start is not None:
            number, x, y, facing = start
            if type(number) is not int or number not in self.maps:
                raise ValueError("Choose a map included in this cartridge.")
            land = draft.land(number) if draft is not None else self.maps[number]
            land.check_start(x, y, facing)
            struct.pack_into("<H", result, self.base+12, number)
            struct.pack_into("<HHB", result, land.offset+12, x, y, facing)
        return bytes(result)

    def save_copy(self, path, changes, start=None, draft=None):
        path = Path(path)
        if path.suffix.lower() != ".gba":
            raise ValueError("Choose a new .gba filename.")
        data = self.edited(changes, start, draft)
        Cartridge(data)  # Re-read before creating any file.
        with path.open("xb") as stream:
            stream.write(data)
