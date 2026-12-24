"""The files behind database records, as bytes: records at the end of a table, their texts, a monster's battle script.

``boot_data.dat`` and ``system_message.msd`` start alike: the number of sections, the offset of each, and the size of
the file, all little-endian. Counts and lengths inside the sections are big-endian. ``bsc.dat`` has a table of 1,025
script offsets per bank; a monster runs the script of its own number in bank 0. Slots without a script of their own
run the next one that is there (FFOracle ``battle_scripts.md``), so a new monster needs one.
"""
from __future__ import annotations

import struct
from functools import lru_cache

from .database_fields import TABLES, record_offsets

LANGUAGES = 6
ENGLISH = 1
# (section of system_message.msd, texts per language: the name, and a description where there is one)
TEXTS = {"characters": (5, 1), "commands": (6, 2), "items": (7, 2), "jobs": (8, 2), "magic": (9, 2),
         "abilities": (10, 2), "maps": (11, 1), "monsters": (13, 1)}


def section_offsets(data: bytes) -> list[int]:
    """Where each section starts, by its number from 1, then the end of the file; index 0 is unused."""
    if len(data) < 8:
        raise ValueError("Truncated section table")
    count = int.from_bytes(data[:4], "little")
    if not 1 <= count <= 64 or len(data) < 4 * (count + 2):
        raise ValueError("Unsupported section table")
    found = [0, *struct.unpack_from(f"<{count + 1}I", data, 4)]
    if found[1] < 4 * (count + 2) or found[-1] != len(data) or found[1:] != sorted(found[1:]):
        raise ValueError("Unsupported section table")
    return found


def with_section(data: bytes, number: int, body: bytes) -> bytes:
    """``data`` with other bytes in one section; the later ones move."""
    at = section_offsets(data)
    if not 1 <= number < len(at) - 1:
        raise ValueError("There is no such section")
    moved = len(body) - (at[number + 1] - at[number])
    table = struct.pack(f"<{len(at) - 1}I", *(offset + (moved if i > number else 0) for i, offset in enumerate(at) if i))
    result = data[:4] + table + data[4 + len(table):at[number]] + body + data[at[number + 1]:]
    section_offsets(result)
    return result


# ---- records -------------------------------------------------------------------------
@lru_cache(maxsize=8)
def append_records(data: bytes, table: str, templates: tuple) -> bytes:
    """``boot_data.dat`` with copies of the records ``templates`` (their old names included) after the last one."""
    header, size, described = TABLES[table]
    number, offsets = header // 4, record_offsets(data, table)
    start, end = section_offsets(data)[number:number + 2]
    count, last = int.from_bytes(data[start:start + 2], "big"), max(offsets)
    if last != count - 1 or offsets[last] + size != end:
        raise ValueError("The table does not end with its last record")
    parts = []
    for ident in templates:
        if ident not in offsets:
            raise ValueError(f"There is no record {ident} in the source files")
        body, at = offsets[ident], start + 2
        if ident > 0:                          # the texts begin where the record before it ends
            before = max(i for i in offsets if i < ident)
            at = offsets[before] + size + (ident - before - 1)
        parts.append(data[at:body + size])
    section = (count + len(templates)).to_bytes(2, "big") + data[start + 2:end] + b"".join(parts)
    result = with_section(data, number, section)
    again = record_offsets(result, table)
    if (sorted(again) != sorted([*offsets, *range(count, count + len(templates))])
            or any(result[again[count + i]:again[count + i] + size] != data[offsets[ident]:offsets[ident] + size]
                   for i, ident in enumerate(templates))):
        raise ValueError("The new records could not be verified")
    return result


# ---- texts -----------------------------------------------------------------------------
def read_texts(data: bytes, table: str) -> tuple:
    """Per record the texts of all languages as bytes, in file order: Japanese name, its description, English ..."""
    return _read(data, table)[0]


@lru_cache(maxsize=24)
def _read(data: bytes, table: str) -> tuple:
    """(records, bytes after the last one). Some of the game's tables have remains of an older version there."""
    number, texts = TEXTS[table]
    offsets = section_offsets(data)
    if number + 1 >= len(offsets):
        raise ValueError("The message file has no such table")
    pos, end = offsets[number], offsets[number + 1]
    count, pos, found = int.from_bytes(data[pos:pos + 2], "big", signed=True), pos + 2, []
    for _ in range(count):
        record = []
        for _ in range(LANGUAGES * texts):
            size = int.from_bytes(data[pos:pos + 2], "big", signed=True)
            if size < 0 or pos + 3 + size > end or data[pos + 2 + size] != 0:
                raise ValueError("Invalid or unterminated text")
            record.append(data[pos + 2:pos + 2 + size])
            pos += 3 + size
        found.append(tuple(record))
    if count < 0:
        raise ValueError("Invalid count of texts")
    return tuple(found), data[pos:end]


def with_texts(data: bytes, table: str, records) -> bytes:
    if len(records) > 32767:
        raise ValueError("Too many texts")
    body = bytearray(len(records).to_bytes(2, "big"))
    for record in records:
        for text in record:
            body += len(text).to_bytes(2, "big") + text + b"\0"
    rest = _read(data, table)[1]
    result = with_section(data, TEXTS[table][0], bytes(body) + rest)
    if _read(result, table) != (tuple(map(tuple, records)), rest):
        raise ValueError("The texts could not be verified")
    return result


def english(record) -> tuple[str, str]:
    """(name, description) of a record of :func:`read_texts`."""
    texts = len(record) // LANGUAGES
    name, *rest = (part.decode("utf-8", errors="replace") for part in record[ENGLISH * texts:(ENGLISH + 1) * texts])
    return name, rest[0] if rest else ""


def has_name(record) -> bool:
    """Whether the record is named in any language."""
    texts = len(record) // LANGUAGES
    return any(record[language * texts].strip() for language in range(LANGUAGES))


def encoded(text: str) -> bytes:
    if not isinstance(text, str) or "\0" in text:
        raise ValueError("A name or description must be text")
    try:
        raw = text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("The text contains invalid characters") from exc
    if len(raw) > 32767:
        raise ValueError("The text is too long")
    return raw


def with_english(record, name: str, description: str) -> tuple:
    """The record with another English name and description. One that has no name yet gets them in all languages."""
    texts, new = len(record) // LANGUAGES, (encoded(name), encoded(description))
    if texts == 1 and description:
        raise ValueError("These records have no description")
    languages = (ENGLISH,) if has_name(record) else range(LANGUAGES)
    found = list(record)
    for language in languages:
        found[language * texts:(language + 1) * texts] = new[:texts]
    return tuple(found)


# ---- battle scripts of monsters ------------------------------------------------------------
@lru_cache(maxsize=8)
def with_monster_scripts(data: bytes, first: int, templates: tuple) -> bytes:
    """``bsc.dat`` with a script for each monster from ``first`` on: that of the monster ``templates`` names."""
    from ffd.bsc.container import parse_bsc
    source = parse_bsc(data)
    start, end = source.section_bounds(0)
    offsets = list(source.raw_offsets[0])
    if source.end_offset != len(data):
        raise ValueError("Unsupported battle script file")
    parts = []
    for ident, template in enumerate(templates, first):
        script = source.record(0, template)
        if script is None or not source.is_empty_slot(0, ident) or ident + 1 >= len(offsets):
            raise ValueError(f"There is no room for a battle script {ident}")
        parts.append(data[script.offset:script.end])
    at = offsets[first]
    if any(offsets[ident] != at for ident in range(first, first + len(templates) + 1)) or start + at > end:
        raise ValueError("Unsupported battle script table")
    moved, done = sum(map(len, parts)), 0
    for ident, part in enumerate(parts, first):
        offsets[ident] = at + done
        done += len(part)
    size = end - start
    for ident in range(first + len(parts), len(offsets)):
        offsets[ident] += moved                          # slots after the last script stay after it
    banks = len(source.bank_offsets)
    header = struct.pack("<I", banks) + struct.pack(f"<{banks + 1}I", *(
        offset + (moved if offset > start else 0) for offset in (*source.bank_offsets, source.end_offset)))
    table = struct.pack(f">{len(offsets)}I", *offsets)
    result = header + data[len(header):start] + table + data[start + len(table):start + at] + b"".join(parts) + data[start + at:]
    again = parse_bsc(result)
    body = lambda file, bank, ident: (lambda r: None if r is None else file.data[r.offset:r.end])(file.record(bank, ident))
    if (again.section_bounds(0) != (start, start + size + moved) or [body(again, 0, ident) for ident in range(first, first + len(parts))] != parts
            or any(body(again, bank, ident) != body(source, bank, ident) for bank in range(banks)
                   for ident in range(len(source.records[bank])) if bank or not first <= ident < first + len(parts))):
        raise ValueError("The battle scripts could not be verified")
    return result
