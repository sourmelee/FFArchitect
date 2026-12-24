"""Local named fixed-layout command presets, generic or exact-map-bound.

Actor presets require an unambiguous direct actor ID in the original map.
No raw packets, project paths, branch targets or game assets are stored.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile

from .brush_library import bounded_bytes, no_duplicates, library_write_lock, hash_field
from .event_commands import command_fields, update_fields, validate_change
from ...core.paths import checkout_root

FORMAT = "ffarchitect.command-templates/1"
CONTEXT_FORMAT = "ffarchitect.command-templates/2"
MAX_BYTES = 256 * 1024
MAX_ENTRIES = 128
# Verified context-independent layouts: wait, screen fade/flash, music fade.
SIZES = {0x32: 3, 0x2a: 10, 0x2b: 5, 0x34: 5}
ACTOR_SIZES = {0x1f: 3, 0x21: 3, 0x24: 3, 0x22: 4, 0x23: 4}
ALL_SIZES = {**SIZES, **ACTOR_SIZES}


def layout(packet):
    if not packet or ALL_SIZES.get(packet[0]) != len(packet):
        raise ValueError("Unsupported template command or packet length")
    fields = command_fields(packet)
    references = [f.reference for f in fields if f.reference]
    if not fields or references != (["events"] if packet[0] in ACTOR_SIZES else []):
        raise ValueError("Unsupported template operand layout")
    # Hash all protected bits and the complete reviewed operand schema.
    masked = bytearray(packet)
    for field in fields:
        if field.bit_mask:
            masked[field.offset] &= ~field.bit_mask
        else:
            masked[field.offset:field.offset + field.size] = bytes(field.size)
    schema = json.dumps([asdict(f) for f in fields], sort_keys=True,
                        separators=(",", ":"), ensure_ascii=True).encode("ascii")
    fingerprint = hashlib.sha256(b"ffarchitect.command-layout/1\0" +
                                 bytes(masked) + b"\0" + schema).hexdigest()
    return fields, fingerprint


def label(value, limit):
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value) > limit or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("Invalid template name or category")
    return value


def checked_values(fields, values):
    if not isinstance(values, dict) or set(values) != {f.name for f in fields}:
        raise ValueError("Invalid template operand fields")
    for f in fields:
        v = values[f.name]
        if (type(v) is not int or not f.minimum <= v <= f.maximum
                or f.choices and v not in {n for n, _ in f.choices}):
            raise ValueError(f"Invalid template operand: {f.name}")
    return tuple((f.name, values[f.name]) for f in fields)


def checked_context(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 3
            or not isinstance(value[0], str) or len(value[0]) > 40
            or not re.fullmatch(r"[0-9]+:[0-9]+:[0-9]+", value[0])):
        raise ValueError("Invalid template map identity")
    return value[0], hash_field(value[1]), hash_field(value[2])


def actor_context(project, key):
    """Re-read native map and effective event headers; reject ambiguous IDs."""
    from .project import digest
    from collections import Counter
    m = project.map(key)
    events = project.inspect_event_map(key).events
    ids = [int.from_bytes(e.header[:2], "big") for e in events]
    counts = Counter(ids)
    # Exclude reserved/special endpoints conservatively.
    actors = frozenset(ident for ident, event in zip(ids, events)
                       if 1 <= ident <= 254 and counts[ident] == 1 and event.header[7] == 0)
    return (key, digest(m.raw), m.ref.index_hash), actors


def check_actor(values, actors):
    if values["Actor event ID"] not in actors:
        raise ValueError("Template actor must be a unique direct character event in this map")


@dataclass(frozen=True)
class CommandTemplate:
    name: str
    category: str
    opcode: int
    fingerprint: str
    operands: tuple[tuple[str, int], ...]
    context: tuple[str, str, str] | None = None

    @classmethod
    def capture(cls, name, category, packet, *, context=None, actors=()):
        fields, fingerprint = layout(packet)
        values = checked_values(fields, {f.name: f.read(packet) for f in fields})
        if packet[0] in ACTOR_SIZES:
            context = checked_context(context)
            check_actor(dict(values), actors)
        else:
            context = None
        return cls(label(name, 100), label(category, 60), packet[0], fingerprint, values, context)

    def draft(self, packet, *, context=None, actors=()):
        fields, fingerprint = layout(packet)
        if packet[0] != self.opcode or fingerprint != self.fingerprint:
            raise ValueError("Template requires the same opcode, operand schema and protected layout")
        values = dict(checked_values(fields, dict(self.operands)))
        if self.opcode in ACTOR_SIZES:
            if self.context != checked_context(context):
                raise ValueError("Actor template requires its original map and index snapshot")
            check_actor(values, actors)
        validate_change(packet, update_fields(packet, values))
        return values


def encode(entry):
    data = {"name": entry.name, "category": entry.category, "opcode": entry.opcode,
            "fingerprint": entry.fingerprint, "operands": dict(entry.operands)}
    if entry.context is not None:
        data["context"] = list(entry.context)
    return data


def decode(data):
    base = {"name", "category", "opcode", "fingerprint", "operands"}
    if not isinstance(data, dict) or set(data) not in (base, base | {"context"}):
        raise ValueError("Invalid command template fields")
    op = data["opcode"]
    if type(op) is not int or op not in ALL_SIZES:
        raise ValueError("Unsupported template opcode")
    if (op in ACTOR_SIZES) != ("context" in data):
        raise ValueError("Actor templates require context; generic templates cannot have one")
    context = checked_context(data["context"]) if "context" in data else None
    fp = data["fingerprint"]
    if not isinstance(fp, str) or len(fp) != 64 or any(c not in "0123456789abcdef" for c in fp):
        raise ValueError("Invalid template fingerprint")
    # The allowlisted layouts have a fixed field schema independent of values.
    fields, _ = layout(bytes([op]) + bytes(ALL_SIZES[op] - 1))
    operands = checked_values(fields, data["operands"])
    if op in ACTOR_SIZES and not 1 <= dict(operands)["Actor event ID"] <= 254:
        raise ValueError("Reserved actor ID is not a template target")
    return CommandTemplate(label(data["name"], 100), label(data["category"], 60),
                           op, fp, operands, context)


def validated(entries):
    if len(entries) > MAX_ENTRIES:
        raise ValueError("Command template library is full")
    result = tuple(decode(encode(e)) for e in entries)
    names = [(e.category.casefold(), e.name.casefold()) for e in result]
    if len(set(names)) != len(names):
        raise ValueError("Template name already exists in this category")
    return result


def template_path(workspace, source):
    workspace = Path(workspace).resolve()
    path = workspace.with_name("command-templates.json")
    lock = path.with_name(path.name + ".lock")
    source = Path(source).resolve()
    checkout = checkout_root()
    for candidate in (path, lock):
        resolved = candidate.resolve()
        if (candidate.is_symlink() or resolved == workspace or resolved == source
                or source in resolved.parents or resolved == checkout or checkout in resolved.parents):
            raise ValueError("Template library must be outside the source and editor checkout")
    return path


def load_templates(path):
    try:
        raw = bounded_bytes(path, MAX_BYTES)
    except FileNotFoundError:
        return ()
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates)
    if (not isinstance(data, dict) or set(data) != {"format", "templates"}
            or data["format"] not in (FORMAT, CONTEXT_FORMAT) or not isinstance(data["templates"], list)
            or len(data["templates"]) > MAX_ENTRIES):
        raise ValueError("Invalid command template library")
    entries = validated(tuple(decode(e) for e in data["templates"]))
    if data["format"] == FORMAT and any(e.context is not None for e in entries):
        raise ValueError("Version 1 template documents cannot contain actor contexts")
    return entries


def save_templates(path, entries, *, expected):
    path = Path(path)
    entries = validated(tuple(entries))
    version = CONTEXT_FORMAT if any(e.context is not None for e in entries) else FORMAT
    raw = (json.dumps({"format": version, "templates": [encode(e) for e in entries]},
                      ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Command template library exceeds size limit")
    with library_write_lock(path, kind="Command template"):
        if load_templates(path) != expected:
            raise ValueError("Command template library changed; reopen it")
        fd, tmp = tempfile.mkstemp(prefix=".command-templates-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
