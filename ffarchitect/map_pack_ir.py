"""Read-only, lossless Android map-pack inspection."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from ffd.maps.mobile import parse_mpkh_index


def checked_index(raw: bytes, name: str):
    if len(raw) < 8:
        raise ValueError(f"Truncated map index {name}")
    count_width, id_width, size_width, count = raw[4:8]
    if any(width < 1 or width > 4 for width in (count_width, id_width, size_width)):
        raise ValueError(f"Invalid field widths in map index {name}")
    pos = 8
    for _ in range(count):
        if pos + count_width > len(raw):
            raise ValueError(f"Truncated pack count in map index {name}")
        entries = int.from_bytes(raw[pos:pos + count_width], "big")
        pos += count_width + entries * (id_width + size_width)
        if pos > len(raw):
            raise ValueError(f"Truncated records in map index {name}")
    return parse_mpkh_index(raw)


@dataclass(frozen=True)
class MapChunk:
    source_index: int
    map_id: int
    source_offset: int
    data: bytes


@dataclass(frozen=True)
class MapPack:
    source_index: bytes
    pack_index: int
    chunks: tuple[MapChunk, ...]
    trailing: bytes
    index_sha256: str
    pack_sha256: str

    def encode_unchanged(self) -> tuple[bytes, bytes]:
        """Return the original index and pack only; reject structural changes."""
        pack = b"".join(chunk.data for chunk in self.chunks) + self.trailing
        if (hashlib.sha256(self.source_index).hexdigest() != self.index_sha256
                or hashlib.sha256(pack).hexdigest() != self.pack_sha256):
            raise ValueError("Map-pack changes are not supported")
        indexes = checked_index(self.source_index, "map index")
        if type(self.pack_index) is not int or not 0 <= self.pack_index < len(indexes):
            raise ValueError("Map-pack changes are not supported")
        expected = [(i, map_id, offset, size)
                    for i, (map_id, offset, size) in enumerate(indexes[self.pack_index])]
        actual = [(chunk.source_index, chunk.map_id, chunk.source_offset, len(chunk.data))
                  for chunk in self.chunks]
        if actual != expected:
            raise ValueError("Map-pack changes are not supported")
        return self.source_index, pack


def decode_map_pack(index: bytes, pack: bytes, pack_index: int) -> MapPack:
    if not isinstance(index, bytes) or not isinstance(pack, bytes):
        raise TypeError("Map index and pack must be bytes")
    packs = checked_index(index, "map index")
    if type(pack_index) is not int or not 0 <= pack_index < len(packs):
        raise ValueError("Map pack index is out of range")
    entries = packs[pack_index]
    end = sum(size for _, _, size in entries)
    if end > len(pack):
        raise ValueError("Map pack is truncated")
    chunks = tuple(MapChunk(i, map_id, offset, pack[offset:offset + size])
                   for i, (map_id, offset, size) in enumerate(entries))
    return MapPack(index, pack_index, chunks, pack[end:],
                   hashlib.sha256(index).hexdigest(), hashlib.sha256(pack).hexdigest())
