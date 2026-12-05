"""Local named presets for context-independent fixed-layout command operands.

Only generic timing and screen effects are enabled initially. Store no raw
native packets, project paths, map IDs, branch targets or game assets.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile

from .brush_library import bounded_bytes, no_duplicates, library_write_lock
from .event_commands import command_fields, update_fields, validate_change

FORMAT = "ffarchitect.command-templates/1"
MAX_BYTES = 256 * 1024
MAX_ENTRIES = 128
# Verified context-independent layouts: wait, screen fade/flash, music fade.
SIZES = {0x32: 3, 0x2a: 10, 0x2b: 5, 0x34: 5}


def layout(packet):
    if not packet or SIZES.get(packet[0]) != len(packet):
        raise ValueError("Templates currently support Wait, Fade screen, Flash screen and Fade music")
    fields = command_fields(packet)
    if not fields or any(f.reference for f in fields):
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


@dataclass(frozen=True)
class CommandTemplate:
    name: str
    category: str
    opcode: int
    fingerprint: str
    operands: tuple[tuple[str, int], ...]

    @classmethod
    def capture(cls, name, category, packet):
        fields, fingerprint = layout(packet)
        values = checked_values(fields, {f.name: f.read(packet) for f in fields})
        return cls(label(name, 100), label(category, 60), packet[0], fingerprint, values)

    def draft(self, packet):
        fields, fingerprint = layout(packet)
        if packet[0] != self.opcode or fingerprint != self.fingerprint:
            raise ValueError("Template requires the same opcode, operand schema and protected layout")
        values = dict(checked_values(fields, dict(self.operands)))
        validate_change(packet, update_fields(packet, values))
        return values


def encode(entry):
    return {"name": entry.name, "category": entry.category, "opcode": entry.opcode,
            "fingerprint": entry.fingerprint, "operands": dict(entry.operands)}


def decode(data):
    if not isinstance(data, dict) or set(data) != {"name", "category", "opcode", "fingerprint", "operands"}:
        raise ValueError("Invalid command template fields")
    op = data["opcode"]
    if type(op) is not int or op not in SIZES:
        raise ValueError("Unsupported template opcode")
    fp = data["fingerprint"]
    if not isinstance(fp, str) or len(fp) != 64 or any(c not in "0123456789abcdef" for c in fp):
        raise ValueError("Invalid template fingerprint")
    # The allowlisted layouts have a fixed field schema independent of values.
    fields, _ = layout(bytes([op]) + bytes(SIZES[op] - 1))
    return CommandTemplate(label(data["name"], 100), label(data["category"], 60),
                           op, fp, checked_values(fields, data["operands"]))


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
    checkout = Path(__file__).resolve().parents[1]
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
            or data["format"] != FORMAT or not isinstance(data["templates"], list)
            or len(data["templates"]) > MAX_ENTRIES):
        raise ValueError("Invalid command template library")
    return validated(tuple(decode(e) for e in data["templates"]))


def save_templates(path, entries, *, expected):
    path = Path(path)
    entries = validated(tuple(entries))
    raw = (json.dumps({"format": FORMAT, "templates": [encode(e) for e in entries]},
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
