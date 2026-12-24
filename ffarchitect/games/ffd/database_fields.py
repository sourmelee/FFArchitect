"""Conservative, fixed-width edits to documented Android database fields."""
from __future__ import annotations

import struct
from dataclasses import dataclass
from ffd.constants import ELEMENTS, STATUSES, TIMED_STATUSES


@dataclass(frozen=True)
class Field:
    label: str
    offset: int
    size: int = 1
    minimum: int = 0
    maximum: int = 255
    signed: bool = False
    reference: str = ""
    bit_labels: tuple[str | None, ...] = ()
    # From the FFSentinel schema (FFOracle 0.49+); empty for fields it does not describe.
    name: str = ""
    meaning: str = ""
    confidence: str = ""
    cite: str = ""
    choices: tuple[tuple[int, str], ...] = ()


TIMED_LABELS = tuple(label if i not in (14, 15) else None for i, label in enumerate(TIMED_STATUSES))
ITEM_USE_FLAGS = ("Usable in field", "Restricted in special field state", "Usable in battle",
                  "Requires save point", "Consumed on field use", "Field event only", "Throwable")
ITEM_FLAGS = ("Two-handed", "Supports two-handed grip", "Supports dual wield",
              "Cannot sell or discard", "Sells for 1 gil", "Ranged weapon", "No counter on use")


# Source: FFOracle ffd/{characters,items,jobs,abilities,monsters}/parser.py
# and ffd/jobs/progression.py. Values are stored big-endian.
FIELDS = {
    "characters": (
        Field("Starting level", 3, minimum=1, maximum=99),
        Field("Strength", 4), Field("Speed", 5), Field("Vitality", 6),
        Field("Intelligence", 7), Field("Mind", 8),
        Field("Starting job ID", 2, maximum=32, reference="jobs"),
        Field("Right-hand item ID", 12, 2, maximum=639, reference="items"),
        Field("Left-hand item ID", 14, 2, maximum=639, reference="items"),
        Field("Head item ID", 16, 2, maximum=639, reference="items"),
        Field("Body item ID", 18, 2, maximum=639, reference="items"),
        Field("Accessory item ID", 20, 2, maximum=639, reference="items"),
    ),
    "jobs": (
        Field("HP growth (%)", 9), Field("MP growth (%)", 10),
        Field("Strength growth (%)", 11), Field("Speed growth (%)", 12),
        Field("Vitality growth (%)", 13), Field("Intelligence growth (%)", 14),
        Field("Mind growth (%)", 15), Field("Base ability slots", 17),
        Field("Available sides", 0, bit_labels=("Light", "Dark")),
        Field("Equipment class", 16, maximum=17),
        Field("Job menu order", 124),
        Field("Job flags", 125, bit_labels=("Gains AP / job levels", "Listed in job menu")),
        *(Field(f"Innate ability {i + 1} (0 = none)", 18 + i, maximum=127, reference="abilities")
          for i in range(6)),
    ),
    "items": (
        Field("Price", 1, 4, maximum=2147483647),
        Field("Power / defence", 32), Field("Accuracy / evasion", 33),
        Field("Magic defence", 34), Field("Magic evasion", 35),
        Field("Item type ID", 0, maximum=25), Field("Use category ID", 5),
        Field("Use magic ID", 9, 2, maximum=511, reference="magic"), Field("Item power", 11),
        Field("Strength bonus", 36, minimum=-128, maximum=127, signed=True),
        Field("Speed bonus", 37, minimum=-128, maximum=127, signed=True),
        Field("Vitality bonus", 38, minimum=-128, maximum=127, signed=True),
        Field("Intelligence bonus", 39, minimum=-128, maximum=127, signed=True),
        Field("Mind bonus", 40, minimum=-128, maximum=127, signed=True),
        Field("Granted ability ID (0 = none)", 6, maximum=127, reference="abilities"),
        Field("Field event ID + 1", 7, 2, maximum=65535),
        Field("Target class ID", 12),
        Field("Use flags", 13, 2, maximum=65535, bit_labels=ITEM_USE_FLAGS),
        Field("Equipment flags", 19, 2, maximum=65535, bit_labels=ITEM_FLAGS),
        Field("Element (weapon / armour weakness)", 21, bit_labels=tuple(ELEMENTS)),
        Field("Half damage elements", 22, bit_labels=tuple(ELEMENTS)),
        Field("Null damage elements", 23, bit_labels=tuple(ELEMENTS)),
        Field("Absorbed elements", 24, bit_labels=tuple(ELEMENTS)),
        Field("On-hit / immunity status mask", 25, 2, maximum=65535, bit_labels=tuple(STATUSES[:15])),
        Field("On-hit status chance", 27),
    ),
    "magic": (
        Field("MP cost", 7), Field("Hit", 8), Field("Power", 19),
        Field("Factor", 20),
        Field("School ID", 0), Field("Effect kind ID", 15),
        Field("Effect mode ID", 16), Field("Formula ID", 18),
        Field("Element mask", 31, bit_labels=tuple(ELEMENTS)),
        Field("Status mask", 33, 2, maximum=65535, bit_labels=tuple(STATUSES[:15])),
        Field("Timed status mask", 22, 4, maximum=4294967295, bit_labels=TIMED_LABELS),
        Field("Timed status duration", 26),
    ),
    "abilities": (
        Field("Ability slot cost", 0), Field("Flat stat bonus", 2),
        Field("Stat bonus (%)", 3), Field("Priority", 5),
        Field("Category ID", 4), Field("Command ID", 6, maximum=49, reference="commands"),
        Field("Rank", 7, 2, minimum=-32768, maximum=32767, signed=True),
    ),
    "commands": (
        Field("Target class ID", 10), Field("Default action ID", 19),
        Field("Action script ID + 1", 20, 2, maximum=65535),
        Field("Menu sort order", 23),
    ),
    "monsters": (
        Field("Level / bestiary order", 0),
        Field("Maximum HP", 2, 4, maximum=2147483647),
        Field("EXP", 6, 4, maximum=2147483647),
        Field("Gil", 10, 4, maximum=2147483647), Field("AP", 14),
        Field("Drop rate (out of 255)", 46), Field("Common drop weight", 47),
        Field("Rare drop weight", 50), Field("Steal rate", 53),
        Field("Common drop item ID", 48, 2, maximum=639, reference="items"),
        Field("Rare drop item ID", 51, 2, maximum=639, reference="items"),
        Field("Steal item ID", 54, 2, maximum=639, reference="items"),
        Field("Battle model ID", 56, 2, maximum=65535),
        Field("Battle model variant", 58),
    ),
}



def _with_schema(fields):
    """Describe the hand-written fields from the schema and append every field it names besides.

    Existing fields keep their position, label, range and reference, so field indexes and
    the ``table:record:offset`` addresses of saved projects do not change. The schema must
    agree with them on offset, size and sign; a field it contradicts is left as it was.
    """
    from dataclasses import replace
    from . import schema_fields
    schema = schema_fields.load_schema()
    if schema is None:
        return fields
    result = {}
    for table, own in fields.items():
        described = {field.offset: field for field in schema_fields.expand(schema, table)}
        merged = []
        for field in own:
            info = described.pop(field.offset, None)
            if info is not None and (info.size, info.signed) == (field.size, field.signed):
                field = replace(field, name=info.name, meaning=info.meaning, confidence=info.confidence,
                                cite=info.cite, choices=info.choices,
                                bit_labels=info.bit_labels or field.bit_labels,
                                reference=field.reference or info.reference,
                                # a value the schema names is a value the field may hold
                                maximum=max([field.maximum, *(value for value, _ in info.choices)]))
            merged.append(field)
        taken = {field.offset + i for field in merged for i in range(field.size)}
        for info in described.values():
            if taken.isdisjoint(range(info.offset, info.offset + info.size)):
                minimum, maximum = schema_fields.limits(info)
                merged.append(Field(display_label(info.meaning) or info.name, info.offset, info.size, minimum, maximum,
                                    info.signed, info.reference, info.bit_labels, info.name, info.meaning,
                                    info.confidence, info.cite, info.choices))
        result[table] = tuple(merged)
    return result


def display_label(text: str) -> str:
    """A schema meaning as a form label: first letter upper case, nothing else changed."""
    text = " ".join(str(text).split())
    return text[:1].upper() + text[1:]


def field_title(field: Field) -> str:
    """What a form calls the field: the schema's words when it has them, else the editor's label."""
    return display_label(field.meaning) or field.label


BASE_FIELD_COUNTS = {table: len(fields) for table, fields in FIELDS.items()}
FIELDS = _with_schema(FIELDS)

# (TOC offset, body size, description string present)
TABLES = {
    "magic": (0x08, 54, True), "abilities": (0x0c, 24, True),
    "commands": (0x10, 25, True), "items": (0x14, 54, True),
    "jobs": (0x18, 126, True), "monsters": (0x24, 64, False),
}


def source_file(table):
    if table == "characters":
        return "chara_set.dat"
    if table in TABLES:
        return "boot_data.dat"
    raise ValueError(f"Unsupported database section: {table}")


def body_offset(data: bytes, table: str, ident: int) -> int:
    if type(ident) is not int or ident < 0:
        raise ValueError("Invalid database record ID")
    try:
        if table == "characters":
            start, end = struct.unpack_from("<II", data, 4)
            if not 16 <= start < end <= len(data):
                raise ValueError("Invalid character record section")
            size, described, sentinel = 41, False, False
        else:
            toc, size, described = TABLES[table]
            start, end = struct.unpack_from("<II", data, toc)
            if not 0 < start < end <= len(data):
                raise ValueError("Invalid database section")
            sentinel = True
        if start + 2 > end:
            raise ValueError("Truncated database section")
        count = int.from_bytes(data[start:start + 2], "big")
        if not 0 <= ident < count or count >= 4096:
            raise ValueError("Database record ID is out of range")
        pos = start + 2
        for i in range(ident + 1):
            if pos >= end:
                raise ValueError("Truncated database record")
            if sentinel and data[pos] == 255:
                pos += 1
                if i == ident:
                    raise ValueError("Database record is a deleted slot")
                continue
            length = data[pos]
            if sentinel and length > 80:
                raise ValueError("Invalid database name length")
            pos += 1 + length
            if pos > end:
                raise ValueError("Truncated database name")
            if described:
                if pos >= end or data[pos] > 80:
                    raise ValueError("Invalid database description")
                pos += 1 + data[pos]
            if pos + size > end:
                raise ValueError("Truncated database body")
            if i == ident:
                return pos
            pos += size
    except (struct.error, KeyError) as exc:
        raise ValueError(f"Invalid database source: {exc}") from exc
    raise ValueError("Database record not found")


def record_offsets(data: bytes, table: str) -> dict[int, int]:
    """{record id: body offset} of a whole table in one pass; deleted slots are left out."""
    if table == "characters":
        start, end = struct.unpack_from("<II", data, 4)
        size, described, sentinel = 41, False, False
    else:
        toc, size, described = TABLES[table]
        start, end = struct.unpack_from("<II", data, toc)
        sentinel = True
    if not 0 < start < end <= len(data):
        raise ValueError("Invalid database section")
    result, pos = {}, start + 2
    for ident in range(int.from_bytes(data[start:pos], "big")):
        if pos >= end:
            raise ValueError("Truncated database record")
        if sentinel and data[pos] == 255:
            pos += 1
            continue
        pos += 1 + data[pos]
        if described:
            pos += 1 + data[pos]
        if pos + size > end:
            raise ValueError("Truncated database body")
        result[ident] = pos
        pos += size
    return result


def field_value(data, table, ident, field_index):
    if type(field_index) is not int or not 0 <= field_index < len(FIELDS.get(table, ())):
        raise ValueError("Unsupported database field")
    field = FIELDS[table][field_index]
    offset = body_offset(data, table, ident) + field.offset
    return int.from_bytes(data[offset:offset + field.size], "big", signed=field.signed)


def patch_field(data, table, ident, field_index, value):
    original = field_value(data, table, ident, field_index)
    field = FIELDS[table][field_index]
    if type(value) is not int or not (field.minimum <= value <= field.maximum or value == original):
        raise ValueError(f"{field.label} must be {field.minimum}–{field.maximum}")
    pos = body_offset(data, table, ident) + field.offset
    return pos, value.to_bytes(field.size, "big", signed=field.signed)
