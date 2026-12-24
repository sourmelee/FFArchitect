"""Database fields from the FFSentinel schema that FFOracle 0.49+ carries.

``ffd/titles/ffsentinel/schemas/ffd_android_boot_data.json`` names every byte of
the magic, ability, command, item, job and monster records, with a meaning in
plain words, a confidence label and a citation, the names of flag bits, the names
of choice values and the table a number points into. This module turns it into
the editor's fixed-width fields and adds what the schema has no place for: the
groups a form shows them in.

Nothing here writes. ``database_fields`` appends these fields to its own, so
field indexes and edit addresses of projects saved before the schema stay valid.
"""
from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatchcase
from functools import lru_cache

SCHEMA = "schemas/ffd_android_boot_data.json"
TYPES = {"u8": (1, False), "s8": (1, True), "u16be": (2, False), "s16be": (2, True),
         "u32be": (4, False), "s32be": (4, True)}
# Highest record number a reference may hold (the tables' retail sizes; the stored value is always allowed).
REFERENCE_MAXIMUM = {"items": 639, "magic": 511, "abilities": 127, "commands": 49, "jobs": 32}

# Form sections per table: (title, field-name patterns), first match wins, the rest goes to "Other".
GROUPS = {
    "magic": (
        ("Basics", ("school", "level", "price", "cost_type", "mp_cost", "hit", "cast_time", "menu_use")),
        ("Effect", ("power_percent", "effect_kind", "effect_cat", "hp_basis", "formula", "power", "factor",
                    "special", "field_mask", "element")),
        ("Statuses", ("status_mode", "status_mask", "timed_mask", "timed_time")),
        ("Rules", ("target_flags", "target_class", "flags", "script")),
        ("Presentation", ("target_effect*", "cast_effect*", "status_palette", "flash_*", "show_flags")),
    ),
    "abilities": (
        ("Basics", ("cost", "category", "priority", "rank", "command", "sort_*")),
        ("Bonuses", ("stat_*", "mod*", "equip_types")),
        ("Rules", ("flags*",)),
    ),
    "commands": (
        ("Basics", ("target_class", "default_action", "action_script", "side_mask", "menu_*")),
        ("Timing and power", ("wait_*", "power_percent")),
        ("Rules", ("status_block", "weapon_types", "list_flags", "category_mask", "flags*")),
    ),
    "items": (
        ("Basics", ("item_type", "price", "use_category", "job_mask*", "item_flags")),
        ("Use", ("use_flags", "use_magic", "item_power", "target_class", "field_event", "magic_alt*", "ability")),
        ("Attack and defence", ("primary_stat", "accuracy", "mdef", "mevade", "*_bonus", "mod_*")),
        ("Elements and statuses", ("element", "elem_*", "status_mask", "add_status_rate", "race", "auto_status*")),
        ("Presentation", ("weapon_*", "throw_*", "swing", "attack_effect*")),
    ),
    "jobs": (
        ("Basics", ("side_mask", "equip_type_mask", "equip_class", "base_slots", "menu_order", "job_flags")),
        ("Growth", ("*_pct",)),
        ("Innate abilities", ("innate_*",)),
        ("Job levels", ("ap_*", "learn_*")),
        ("Pictures", ("model*", "battle_model*")),
    ),
    "monsters": (
        ("Basics", ("level", "max_hp", "exp", "gil", "ap")),
        ("Attack and defence", ("weapon_atk", "power", "hit", "defense", "evade", "mdef", "mevade", "*_taken_pct",
                                "spd_*", "magic_stat")),
        ("Traits", ("flags", "race", "elem_*", "add_status*", "status_immune", "timed_immune", "auto_timed")),
        ("Drops and stealing", ("drop_*", "steal_*")),
        ("Picture", ("model_*", "hand_item_*")),
    ),
}
OTHER = "Other"


@dataclass(frozen=True)
class SchemaField:
    name: str                       # the schema's field name, unique in its table
    offset: int
    size: int
    signed: bool
    meaning: str
    confidence: str                 # "HIGH", "MEDIUM", "LOW" or a qualified sentence starting with one
    cite: str = ""
    bit_labels: tuple = ()
    choices: tuple = ()             # ((value, label), ...)
    reference: str = ""


@lru_cache(maxsize=1)
def load_schema():
    """The schema as FFOracle ships it, or None with an older FFOracle."""
    try:
        from ffd.titles.ffsentinel import load_json
        schema = load_json(SCHEMA)
        return schema if isinstance(schema, dict) and schema.get("sections") else None
    except Exception:
        return None


def _bit_labels(schema, name, start=0, count=32):
    bits = (schema.get("bitsets", {}).get(name) or {}).get("bits") or ()
    labels = [None if (label is None or str(label).strip("()").isdigit() or str(label).startswith("unnamed"))
              else str(label) for label in bits]
    return tuple(labels[start:start + count])


def expand(schema, table):
    """Every concrete field of ``table``, in record order; arrays and three-byte masks are spread out."""
    section = next((s for s in schema["sections"] if s.get("name") == table), None)
    if section is None:
        return ()
    fields = []
    for spec in section.get("fields", ()):
        names = spec["name"] if isinstance(spec["name"], list) else [spec["name"]]
        count = spec.get("count", 1)
        wide = spec["type"] == "u16be+u8"           # a 24-bit mask: big-endian word, then bits 16-23
        parts = (("u16be", 0, "", 0), ("u8", 2, "_high", 16)) if wide else ((spec["type"], 0, "", 0),)
        step = spec.get("step", sum(TYPES[kind][0] for kind, *_ in parts))
        values = schema.get("values", {}).get(spec.get("values", ""), {})
        choices = tuple(sorted((int(value), str(label)) for value, label in values.items()))
        for index in range(count):
            meaning = spec.get("meaning", "") + (f" {index + 1}" if count > 1 else "")
            for kind, delta, suffix, first_bit in parts:
                size, signed = TYPES[kind]
                bits = _bit_labels(schema, spec["bits"], first_bit, size * 8) if spec.get("bits") else ()
                fields.append(SchemaField(
                    names[index] + suffix, spec["at"] + index * step + delta, size, signed,
                    meaning + (" (bits 16-23)" if suffix else ""), str(spec.get("confidence", "")),
                    str(spec.get("cite", "")), bits, choices, str(spec.get("ref", ""))))
    return tuple(sorted(fields, key=lambda field: field.offset))


def limits(field: SchemaField) -> tuple[int, int]:
    bits = field.size * 8
    if field.signed:
        return -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    top = (1 << bits) - 1
    if field.reference in REFERENCE_MAXIMUM:
        return 0, min(top, REFERENCE_MAXIMUM[field.reference])
    if field.size == 4 and not field.bit_labels:
        return 0, 0x7FFFFFFF                      # the game reads these as signed words
    return 0, top


def level(confidence: str) -> str:
    """``HIGH``, ``MEDIUM`` or ``LOW``: the weakest level a confidence note names (HIGH when it names none)."""
    text = confidence.upper()
    return next((word for word in ("LOW", "MEDIUM") if word in text), "HIGH")


def group_of(table: str, name: str) -> str:
    for title, patterns in GROUPS.get(table, ()):
        if any(fnmatchcase(name, pattern) for pattern in patterns):
            return title
    return OTHER


def group_titles(table: str) -> tuple[str, ...]:
    return tuple(title for title, _ in GROUPS.get(table, ())) + (OTHER,)
