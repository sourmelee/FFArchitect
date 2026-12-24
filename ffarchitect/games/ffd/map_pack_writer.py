"""Source-bound map chunk replacement; this does not authorize event relocation."""
from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path

from ffd.maps.android import parse_android_map_engine

from .event_ir import decode_event_map
from .map_pack_ir import checked_index, decode_map_pack
from .project import publish_directory


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_chunk(index: bytes, pack: bytes, pack_index: int, chunk_index: int,
                  replacement: bytes, expected_chunk_sha256: str) -> tuple[bytes, bytes]:
    """Return a new index and pack together, without mutating either input."""
    original = decode_map_pack(index, pack, pack_index)
    original.encode_unchanged()
    if type(chunk_index) is not int or not 0 <= chunk_index < len(original.chunks):
        raise ValueError("Map chunk index is out of range")
    if (not isinstance(expected_chunk_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected_chunk_sha256)
            or _sha(original.chunks[chunk_index].data) != expected_chunk_sha256):
        raise ValueError("Original map chunk fingerprint does not match")
    if not isinstance(replacement, bytes):
        raise TypeError("Replacement chunk must be bytes")
    if parse_android_map_engine(original.chunks[chunk_index].data) is None or parse_android_map_engine(replacement) is None:
        raise ValueError("Original or replacement map header is invalid")
    decode_event_map(original.chunks[chunk_index].data).encode_unchanged()
    decode_event_map(replacement).encode_unchanged()
    count_width, id_width, size_width, _ = index[4:8]
    if len(replacement) >= 1 << (8 * size_width):
        raise ValueError("Replacement map chunk exceeds index size field")
    pos = 8
    size_pos = None
    for group, records in enumerate(checked_index(index, "map index")):
        pos += count_width
        for number, _ in enumerate(records):
            pos += id_width
            if group == pack_index and number == chunk_index:
                size_pos = pos
            pos += size_width
    if size_pos is None:
        raise ValueError("Map chunk size field is missing")
    new_index = bytearray(index)
    new_index[size_pos:size_pos + size_width] = len(replacement).to_bytes(size_width, "big")
    new_pack = b"".join(replacement if c.source_index == chunk_index else c.data
                        for c in original.chunks) + original.trailing
    new_index = bytes(new_index)
    reread = decode_map_pack(new_index, new_pack, pack_index)
    reread.encode_unchanged()
    if (reread.trailing != original.trailing
            or [c.data for c in reread.chunks] !=
               [replacement if c.source_index == chunk_index else c.data for c in original.chunks]
            or [c.map_id for c in reread.chunks] != [c.map_id for c in original.chunks]
            or new_index[:size_pos] != index[:size_pos]
            or new_index[size_pos + size_width:] != index[size_pos + size_width:]):
        raise ValueError("Map pack verification failed")
    return new_index, new_pack


def insert_chunk(index: bytes, pack: bytes, pack_index: int, map_id: int, chunk: bytes) -> tuple[bytes, bytes]:
    """A new index and pack with one more map, before the first map with a higher ID; neither input is changed."""
    original = decode_map_pack(index, pack, pack_index)
    original.encode_unchanged()
    if original.trailing:
        raise ValueError("The map pack has data after its last map")
    if parse_android_map_engine(chunk) is None:
        raise ValueError("The new map's header is invalid")
    decode_event_map(chunk).encode_unchanged()
    count_width, id_width, size_width, _ = index[4:8]
    if type(map_id) is not int or not 0 <= map_id < 1 << (8 * id_width - 1) or len(chunk) >= 1 << (8 * size_width):
        raise ValueError("The new map does not fit into the index")
    packs = checked_index(index, "map index")
    if any(map_id == ident for records in packs for ident, _offset, _size in records):
        raise ValueError(f"The chapter has a map {map_id} already")
    before = len(original.chunks)
    for at, other in enumerate(original.chunks):
        if other.map_id > map_id:
            before = at
            break
    count_at = 8 + sum(count_width + len(records) * (id_width + size_width) for records in packs[:pack_index])
    if len(original.chunks) + 1 >= 1 << (8 * count_width):
        raise ValueError("The map pack is full")
    at = count_at + count_width + before * (id_width + size_width)
    new_index = (index[:count_at] + (len(original.chunks) + 1).to_bytes(count_width, "big") + index[count_at + count_width:at]
                 + map_id.to_bytes(id_width, "big") + len(chunk).to_bytes(size_width, "big") + index[at:])
    parts = [c.data for c in original.chunks]
    parts.insert(before, chunk)
    new_pack = b"".join(parts)
    reread = decode_map_pack(new_index, new_pack, pack_index)
    reread.encode_unchanged()
    idents = [c.map_id for c in original.chunks]
    idents.insert(before, map_id)
    others = checked_index(new_index, "map index")
    if ([c.data for c in reread.chunks] != parts or [c.map_id for c in reread.chunks] != idents or reread.trailing
            or others[:pack_index] + others[pack_index + 1:] != packs[:pack_index] + packs[pack_index + 1:]):
        raise ValueError("Map pack verification failed")
    return new_index, new_pack


def write_replacement(*, index_path: Path, pack_path: Path, pack_index: int,
                      chunk_index: int, replacement: bytes, expected_index_sha256: str,
                      expected_pack_sha256: str, expected_chunk_sha256: str,
                      destination: Path) -> None:
    """Publish both replacement files atomically in a new directory."""
    index_path = Path(index_path).resolve(strict=True)
    pack_path = Path(pack_path).resolve(strict=True)
    destination = Path(destination).resolve()
    if index_path == pack_path or index_path.name.lower() == pack_path.name.lower():
        raise ValueError("Index and pack must be distinct files")
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError("Output directory must not exist and its parent must exist")
    for folder in (index_path.parent, pack_path.parent):
        if destination == folder or destination in folder.parents or folder in destination.parents:
            raise ValueError("Output directory must be separate from input folders")
    index, pack = index_path.read_bytes(), pack_path.read_bytes()
    if _sha(index) != expected_index_sha256 or _sha(pack) != expected_pack_sha256:
        raise ValueError("Source map index or pack fingerprint does not match")
    new_index, new_pack = replace_chunk(index, pack, pack_index, chunk_index,
                                        replacement, expected_chunk_sha256)
    with tempfile.TemporaryDirectory(prefix=".ffarchitect-map-", dir=destination.parent) as temp:
        stage = Path(temp) / "output"
        stage.mkdir()
        (stage / index_path.name).write_bytes(new_index)
        (stage / pack_path.name).write_bytes(new_pack)
        if ((stage / index_path.name).read_bytes() != new_index
                or (stage / pack_path.name).read_bytes() != new_pack):
            raise OSError("Map pack output verification failed")
        if _sha(index_path.read_bytes()) != expected_index_sha256 or _sha(pack_path.read_bytes()) != expected_pack_sha256:
            raise ValueError("Source map index or pack changed during replacement")
        publish_directory(stage, destination)
