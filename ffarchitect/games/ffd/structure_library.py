"""Persistent, exact-map-bound multilayer structures, independent of native files."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile

from .brush_library import (SavedBrush, bounded_bytes, decode as decode_brush,
    encode as encode_brush, hash_field, library_write_lock, metadata_identity,
    no_duplicates, text_field)
from ...core.tile_brush import LayerBrush, MAX_BRUSH_CELLS
from ...core.paths import checkout_root

FORMAT = "ffarchitect.structures/1"
MAX_ENTRIES = 128
MAX_BYTES = 2 * 1024 * 1024


def checked_context(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 3
            or not isinstance(value[0], str) or len(value[0]) > 40
            or not re.fullmatch(r"[0-9]+:[0-9]+:[0-9]+", value[0])):
        raise ValueError("Invalid structure map identity")
    return value[0], hash_field(value[1]), hash_field(value[2])


@dataclass(frozen=True)
class SavedStructure:
    name: str
    category: str
    brush: LayerBrush
    context: tuple[str, str, str]
    metadata: tuple[tuple[str, str], ...]

    @classmethod
    def capture(cls, name, category, brush, context, source, info):
        return decode(encode(cls(name, category, brush, checked_context(context),
                                tuple(metadata_identity(source, plane, info)
                                      for _, plane in brush.planes))))

    def validate_destination(self, context, info, sheets, source, offsets):
        if checked_context(context) != self.context:
            raise ValueError("Saved structure requires its original map and index snapshot")
        for (layer, plane), metadata in zip(self.brush.planes, self.metadata, strict=True):
            if layer >= len(offsets) or offsets[layer] is None:
                raise ValueError(f"Destination layer {layer} is missing")
            SavedBrush(self.name, self.category, plane, metadata).validate_destination(
                info, sheets, source)


def map_layout_identity(m):
    """Conservative raw layout comparison, not a proof of gameplay equivalence.

    FFOracle's pinned LoadMapInfo model documents the seven-byte layer
    descriptors, clear chip/color, chip slots and overhead threshold.
    Reject attribute/second planes entirely for cross-map stamping: their
    per-cell data is not captured by a structure.
    """
    raw, info = m.raw, m.info
    count = info["n_layers"]
    end = int.from_bytes(raw[:4], "big") + 4
    pos = 26 + 7 * count
    if not 1 <= count <= 255 or pos > end or end > len(raw):
        raise ValueError("Incomplete map layer descriptors")
    descriptors = raw[26:pos]
    for layer in range(count):
        tiles, attr, second, *_ = descriptors[layer*7:layer*7+7]
        if attr or second:
            raise ValueError("Cross-map structures do not support attribute or effect planes")
        if tiles:
            pos += info["w"] * info["h"] * 2
    # Default spawn (6 bytes) is deliberately excluded. Compare both chip
    # slots, far/background setup, overhead threshold and three map flags.
    if pos + 24 > end:
        raise ValueError("Incomplete map layout tail")
    return (raw[12:18], descriptors, raw[pos+6:pos+24])


def validate_cross_map(entry, original, destination):
    """Require the original source snapshot and exact raw layer configuration."""
    from .project import digest
    context = original.ref.key, digest(original.raw), original.ref.index_hash
    if context != entry.context:
        raise ValueError("Original structure map or index changed")
    if map_layout_identity(original) != map_layout_identity(destination):
        raise ValueError("Cross-map structure requires identical native layer and rendering configuration")
    if original.ref.key == destination.ref.key:
        raise ValueError("Original map snapshot changed")
    for layer, _ in entry.brush.planes:
        if (layer >= len(original.offsets) or original.offsets[layer] is None
                or layer >= len(destination.offsets) or destination.offsets[layer] is None):
            raise ValueError(f"Destination layer {layer} is missing")


def encode(entry):
    b = entry.brush
    planes = []
    for (layer, plane), metadata in zip(b.planes, entry.metadata, strict=True):
        data = encode_brush(SavedBrush(entry.name, entry.category, plane, metadata))
        planes.append({"layer": layer, **{k: data[k] for k in ("words", "identities", "metadata")}})
    return {"name": entry.name, "category": entry.category, "context": list(entry.context),
            "width": b.width, "height": b.height, "planes": planes}


def decode(data):
    if not isinstance(data, dict) or set(data) != {"name", "category", "context", "width", "height", "planes"}:
        raise ValueError("Invalid saved structure fields")
    name = text_field(data["name"], 100, "name")
    category = text_field(data["category"], 60, "category")
    context = checked_context(data["context"])
    w, h, planes = data["width"], data["height"], data["planes"]
    if (type(w) is not int or type(h) is not int or w < 1 or h < 1
            or not isinstance(planes, list) or not 2 <= len(planes) <= 255
            or w*h*len(planes) > MAX_BRUSH_CELLS):
        raise ValueError("Invalid structure dimensions or layer count")
    result, metadata = [], []
    for item in planes:
        if not isinstance(item, dict) or set(item) != {"layer", "words", "identities", "metadata"}:
            raise ValueError("Invalid structure plane")
        layer = item["layer"]
        if type(layer) is not int or not 0 <= layer < 255 or (result and layer <= result[-1][0]):
            raise ValueError("Invalid or duplicate structure layer")
        entry = decode_brush({"name": name, "category": category, "width": w, "height": h,
                              **{k: item[k] for k in ("words", "identities", "metadata")}})
        result.append((layer, entry.brush))
        metadata.append(entry.metadata)
    return SavedStructure(name, category, LayerBrush(w, h, tuple(result)), context, tuple(metadata))


def validated(entries):
    if len(entries) > MAX_ENTRIES:
        raise ValueError("Structure library is full")
    result = tuple(decode(encode(e)) for e in entries)
    names = [(e.category.casefold(), e.name.casefold()) for e in result]
    if len(set(names)) != len(names):
        raise ValueError("Structure name already exists in this category")
    return result


def structure_path(workspace, source):
    workspace = Path(workspace).resolve()
    path = workspace.with_name("structures.json")
    source = Path(source).resolve()
    checkout = checkout_root()
    for candidate in (path, path.with_name(path.name + ".lock")):
        resolved = candidate.resolve()
        if (candidate.is_symlink() or resolved == workspace or resolved == source
                or source in resolved.parents or resolved == checkout or checkout in resolved.parents):
            raise ValueError("Structure library must be outside the source and editor checkout")
    return path


def read_structure_document(path):
    raw = bounded_bytes(path, MAX_BYTES)
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates)
    if (not isinstance(data, dict) or set(data) != {"format", "structures"}
            or data["format"] != FORMAT or not isinstance(data["structures"], list)
            or len(data["structures"]) > MAX_ENTRIES):
        raise ValueError("Invalid structure library format")
    return validated(tuple(decode(e) for e in data["structures"]))


def load_structures(path):
    try:
        return read_structure_document(path)
    except FileNotFoundError:
        return ()


def structure_document(entries):
    entries = validated(tuple(entries))
    raw = (json.dumps({"format": FORMAT, "structures": [encode(e) for e in entries]},
                      ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Structure library exceeds size limit")
    return raw


def relabel_structure(entries, entry, name, category, *, duplicate=False):
    if entry not in entries:
        raise ValueError("Structure no longer exists; reopen the library")
    updated = SavedStructure(text_field(name, 100, "name"),
                             text_field(category, 60, "category"),
                             entry.brush, entry.context, entry.metadata)
    result = (*entries, updated) if duplicate else tuple(
        updated if e == entry else e for e in entries)
    return validated(result), updated


def merge_structures(existing, incoming):
    existing = validated(tuple(existing))
    incoming = validated(tuple(incoming))
    known = {(e.category.casefold(), e.name.casefold()): e for e in existing}
    added, skipped = [], 0
    for entry in incoming:
        key = entry.category.casefold(), entry.name.casefold()
        if key in known:
            if known[key] != entry:
                raise ValueError(f"Conflicting structure name: {entry.category} / {entry.name}")
            skipped += 1
        else:
            added.append(entry)
            known[key] = entry
    merged = validated((*existing, *added))
    structure_document(merged)
    return merged, len(added), skipped


def export_structures(path, entries, *, source, workspace):
    """Atomically publish a new exchange file; never replace existing data."""
    path = Path(path)
    resolved = path.resolve()
    source = Path(source).resolve()
    checkout = checkout_root()
    library = structure_path(workspace, source)
    if (path.is_symlink() or resolved.suffix.lower() != ".ffstructure"
            or resolved in (Path(workspace).resolve(), library)
            or resolved == source or source in resolved.parents
            or resolved == checkout or checkout in resolved.parents):
        raise ValueError("Export a new .ffstructure file outside the source and editor checkout")
    if not entries:
        raise ValueError("Choose at least one structure to export")
    raw = structure_document(entries)
    fd, tmp = tempfile.mkstemp(prefix=".structure-export-", suffix=".tmp", dir=resolved.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.link(tmp, resolved)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def save_structures(path, entries, *, expected):
    path = Path(path)
    raw = structure_document(entries)
    with library_write_lock(path, kind="Structure"):
        if load_structures(path) != expected:
            raise ValueError("Structure library changed; reopen it")
        fd, tmp = tempfile.mkstemp(prefix=".structures-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
