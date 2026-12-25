"""Tilesets: what each of a tileset's 256 tiles does (``capk.dat``), and tilesets of the maker's own.

``capk.dat`` has one section a tileset: the count of tiles (256), seven bytes a tile and two bytes that belong to the
whole tileset (FFOracle ``docs/formats/maps.md``, ``ffd/field/chips.py``). A project keeps changed tiles in
``tileset_edits``, ``{"13": {"tiles": {"17": "14 hex digits"}}}``. A new tileset has the next number after the game's 80
and says which tileset it began as: ``{"80": {"like": 13, "tiles": {...}}}``. Its picture is ``mc80_0.png`` in the
project's own pictures. The original game has not been run with changed tilesets, so such a project is for FFSeraph.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, replace

FILE = "capk.dat"
TILES, RECORD = 256, 7
MOST = 128                              # a map's header has seven bits for a tileset
SIDES = (("Up", 1), ("Down", 2), ("Left", 4), ("Right", 8))
MOVES = ("Stands still", "Goes round", "Back and forth")
MAP_LOOK = 15                           # battle background: the look that the map has
WALKING = (
    (0x000, "Free", "The party walks here, through the open sides."),
    (0x001, "Blocked", "Nobody can walk here."),
    (0x020, "Counter", "The party talks across it to who stands behind."),
    (0x080, "In front of the upper layer", "Who stands here is drawn over the tiles of layer 1 instead of under them."),
    (0x100, "Shallow", "Feet are covered: tall grass, sand, water."),
    (0x500, "Shallow water", "Feet are under water, and battles have the map's water background."),
    (0x010, "Damage", "Every step costs HP."),
    (0x200, "Only for the party", "The party can walk here, other characters cannot."),
    (0x040, "Out of sight", "Who stands here is not drawn."),
)


@dataclass(frozen=True)
class Tile:
    """One tile of a tileset. ``flags`` are the walking rules, ``sides`` the sides that are open (:data:`SIDES`)."""

    sides: int = 15
    flags: int = 0
    moves: int = 0                      # MOVES
    pictures: int = 1                   # of a moving tile: this one and the next ones of the tileset
    speed: int = 1                      # 0 to 7, a row of field_constant.dat
    background: int = 0                 # battle background while the party stands here; 0 = the map's
    look: int = 0
    colour: int = 1                     # of the small map
    spare: int = 0                      # everything else, kept as it is

    @classmethod
    def read(cls, raw: bytes) -> "Tile":
        word, low = int.from_bytes(raw[:4], "big"), int.from_bytes(raw[4:7], "big")
        moving, mode = word >> 8 & 1, word >> 9 & 3
        known = moving and mode < 2
        return cls(word & 15, low & 0x7fffff, mode + 1 if known else 0, word >> 11 & 15, word >> 15 & 7, word >> 18 & 63,
                   word >> 24 & 15, word >> 28, (word & 0xf0) | (0 if known else word & 0x700) | (low >> 23 & 1) << 11)

    def packed(self) -> bytes:
        for name, most in (("sides", 15), ("flags", 0x7fffff), ("moves", 2), ("pictures", 15), ("speed", 7), ("background", 63),
                           ("look", 15), ("colour", 15)):
            if type(value := getattr(self, name)) is not int or not 0 <= value <= most:
                raise ValueError(f"A tile's {name} is 0 to {most}")
        if self.moves and self.pictures < (2 if self.moves == 2 else 1):
            raise ValueError("A tile that goes back and forth needs two pictures")
        kind = 1 << 8 | self.moves - 1 << 9 if self.moves else self.spare & 0x700
        word = (self.sides | self.spare & 0xf0 | kind | self.pictures << 11 | self.speed << 15 | self.background << 18
                | self.look << 24 | self.colour << 28)
        return word.to_bytes(4, "big") + (self.flags | (self.spare >> 11 & 1) << 23).to_bytes(3, "big")


def sections(capk: bytes) -> list:
    """The bytes of every tileset; ValueError when the file is not what the game reads."""
    try:
        count, = struct.unpack_from("<I", capk)
        offsets = struct.unpack_from(f"<{count + 1}I", capk, 4)
    except struct.error:
        raise ValueError(f"{FILE} is damaged") from None
    if (not 0 < count <= MOST or offsets[0] != 4 * (count + 2) or offsets[-1] != len(capk)
            or any(b - a != 4 + RECORD * TILES or capk[a:a + 2] != TILES.to_bytes(2, "big") for a, b in zip(offsets, offsets[1:]))):
        raise ValueError(f"{FILE} has another layout than the game's")
    return [capk[a:b] for a, b in zip(offsets, offsets[1:])]


def joined(parts: list) -> bytes:
    offsets, at = [], 4 * (len(parts) + 2)
    for part in parts:
        offsets.append(at)
        at += len(part)
    return struct.pack(f"<{len(parts) + 2}I", len(parts), *offsets, at) + b"".join(parts)


class TilesetEdits:
    """Part of ``project.Project``; ``tileset_edits`` as in the module's text."""

    def _tileset_sections(self) -> list:
        if getattr(self, "_capk", None) is None:
            path = self.source / FILE
            self._capk = sections(path.read_bytes()) if path.is_file() else []
        return self._capk

    def tileset_count(self) -> int:
        return len(self._tileset_sections()) + len([edit for edit in self.tileset_edits.values() if "like" in edit])

    def is_new_tileset(self, ident: int) -> bool:
        return "like" in self.tileset_edits.get(str(ident), {})

    def _tileset(self, ident: int) -> bytes:
        """A tileset's section with the project's tiles in place."""
        edit = self.tileset_edits.get(str(ident), {})
        original = self._tileset_sections()
        base = edit["like"] if "like" in edit else ident
        if type(ident) is not int or not 0 <= base < len(original):
            raise ValueError(f"There is no tileset {ident}")
        out = bytearray(original[base])
        for tile, packed in edit.get("tiles", {}).items():
            at = 2 + RECORD * int(tile)
            out[at:at + RECORD] = bytes.fromhex(packed)
        return bytes(out)

    def tiles(self, ident: int) -> list:
        """The 256 tiles of a tileset."""
        raw = self._tileset(ident)
        return [Tile.read(raw[2 + RECORD * n:2 + RECORD * (n + 1)]) for n in range(TILES)]

    def set_tiles(self, ident: int, tiles: dict) -> None:
        """``{number: Tile}``; a tile that is as in the game's files again leaves the project."""
        edit = self.tileset_edits.get(str(ident), {})
        base = self._tileset_sections()[edit.get("like", ident) if ident < self.tileset_count() else len(self._tileset_sections())]
        kept = dict(edit.get("tiles", {}))
        for number, tile in tiles.items():
            if type(number) is not int or not 0 <= number < TILES:
                raise ValueError("A tileset has tiles 0 to 255")
            packed, at = tile.packed(), 2 + RECORD * number
            if packed == base[at:at + RECORD]:
                kept.pop(str(number), None)
            else:
                kept[str(number)] = packed.hex()
        if kept or "like" in edit:
            self.tileset_edits[str(ident)] = {**({"like": edit["like"]} if "like" in edit else {}), "tiles": kept}
        else:
            self.tileset_edits.pop(str(ident), None)

    def add_tileset(self, like: int, plain: bool = False) -> int:
        """A new tileset with the properties of ``like``, or with 256 free tiles; returns its number."""
        if not 0 <= like < len(self._tileset_sections()):
            raise ValueError("Begin with one of the game's tilesets")
        ident = self.tileset_count()
        if ident >= MOST:
            raise ValueError(f"A game can have {MOST} tilesets")
        self.tileset_edits[str(ident)] = {"like": like, "tiles": {}}
        if plain:
            self.set_tiles(ident, dict.fromkeys(range(TILES), Tile()))
        return ident

    def maps_with_tileset(self, ident: int) -> list:
        return [key for key in self.maps if ident in [self.map(key).info[f"mc_id_slot{slot}"] for slot in (0, 1)]
                or any((self.edits.get(key, {}).get("properties") or {}).get(f"tileset_{slot}", (-1,))[0] == ident for slot in (0, 1))]

    def remove_tileset(self, ident: int) -> None:
        if not self.is_new_tileset(ident) or ident != self.tileset_count() - 1:
            raise ValueError("Only the last tileset of your own can be taken away")
        if used := self.maps_with_tileset(ident):
            raise ValueError(f"Map {used[0]} uses tileset {ident}" + (f", and {len(used) - 1} more" if len(used) > 1 else ""))
        del self.tileset_edits[str(ident)]

    def effective_tileset_file(self) -> bytes:
        return joined([self._tileset(ident) for ident in range(self.tileset_count())])

    def tileset_changes(self) -> list:
        """In words, for the build report."""
        found = []
        for ident, edit in sorted(self.tileset_edits.items(), key=lambda item: int(item[0])):
            count = len(edit["tiles"])
            found.append(f"Tileset {ident} is new" if "like" in edit else
                         f"Tileset {ident} has {count} tile{'s' if count != 1 else ''} with other properties")
        return found

    def load_tileset_edits(self, edits) -> None:
        """From a project file: every tile is checked again."""
        if not isinstance(edits, dict):
            raise ValueError("Invalid tileset edits")
        for ident, edit in sorted(edits.items(), key=lambda item: int(item[0]) if str(item[0]).isdigit() else -1):
            if (not str(ident).isdigit() or not isinstance(edit, dict) or not isinstance(edit.get("tiles"), dict)
                    or not all(str(tile).isdigit() and isinstance(raw, str) and len(raw) == 2 * RECORD for tile, raw in edit["tiles"].items())):
                raise ValueError(f"Invalid edit of tileset {ident}")
            if "like" in edit and self.add_tileset(edit["like"]) != int(ident) or int(ident) >= self.tileset_count():
                raise ValueError(f"Invalid new tileset {ident}")
            self.set_tiles(int(ident), {int(tile): Tile.read(bytes.fromhex(raw)) for tile, raw in edit["tiles"].items()})


def walking_name(flags: int) -> str:
    return next((title for value, title, _hint in WALKING if value == flags), f"Other (0x{flags:X})")


def with_walking(tile: Tile, flags: int) -> Tile:
    """Another walking rule; a tile that is walkable now has its sides open."""
    return replace(tile, flags=flags, sides=tile.sides if tile.sides or flags & 1 else 15)
