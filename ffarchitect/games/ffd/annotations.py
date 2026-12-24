"""Editor-only aliases and notes; these never modify native game records."""
from __future__ import annotations

import re
from .event_commands import FLAG_COUNTS, VARIABLE_COUNTS

EMPTY = {"name": "", "description": "", "favorite": False}
ASSET_TABLES = ("characters", "jobs", "items", "magic", "abilities", "commands", "monsters")


def validate_key(key):
    if not isinstance(key, str) or len(key) > 160:
        raise ValueError("Invalid annotation identity")
    parts = key.split(":")
    kind, values = parts[0], parts[1:]
    if kind == "asset":
        if len(values) != 2 or values[0] not in ASSET_TABLES:
            raise ValueError("Invalid asset annotation identity")
        values = values[1:]
        count = 1
    else:
        count = {"map": 3, "event": 4, "switch": 2, "variable": 2,
                 "formation": 2, "sprite": 2}.get(kind)
    if count is None or len(values) != count or any(
            not re.fullmatch(r"0|[1-9][0-9]{0,8}", value) for value in values):
        raise ValueError("Invalid annotation identity")
    numbers = tuple(map(int, values))
    if kind in ("switch", "variable"):
        bounds = FLAG_COUNTS if kind == "switch" else VARIABLE_COUNTS
        bank, ident = numbers
        if bank >= len(bounds) or ident >= bounds[bank]:
            raise ValueError("Annotation is outside the nominal switch/variable bank")
    if kind == "formation" and (numbers[0] > 15 or numbers[1] > 32767):
        raise ValueError("Formation annotation is outside the encoded range")
    if kind == "sprite" and (numbers[0] > 32767 or numbers[1] > 255):
        raise ValueError("Sprite annotation is outside the encoded range")
    return key


def validate_annotation(key, value):
    validate_key(key)
    if (not isinstance(value, dict) or set(value) != set(EMPTY)
            or not isinstance(value["name"], str) or not isinstance(value["description"], str)
            or type(value["favorite"]) is not bool):
        raise ValueError("Invalid annotation fields")
    name, description = value["name"].strip(), value["description"].strip()
    if (len(name) > 120 or len(description) > 4000 or "\0" in name or "\0" in description
            or "\n" in name or "\r" in name):
        raise ValueError("Invalid annotation text")
    return {"name": name, "description": description, "favorite": value["favorite"]}


def load_annotations(data):
    if not isinstance(data, dict) or len(data) > 20000:
        raise ValueError("Invalid project annotations")
    result = {}
    for key, value in data.items():
        entry = validate_annotation(key, value)
        if entry != EMPTY:
            result[key] = entry
    return result


def entry(project, key):
    return dict(getattr(project, "annotations", {}).get(key, EMPTY))


def display(project, key, fallback):
    return entry(project, key)["name"] or fallback


def label(project, key, fallback, identifier):
    return f"{display(project, key, fallback)} [{identifier}]"


def bank_number_choices(project, kind, bank):
    bounds = FLAG_COUNTS if kind == "switch" else VARIABLE_COUNTS
    if type(bank) is not int or not 0 <= bank < len(bounds):
        return {}
    return {label(project, f"{kind}:{bank}:{i}", kind.title(), f"{bank}:{i}"): i
            for i in range(bounds[bank])}


def command_number_choices(project, packet, field):
    """Only direct operands whose bank is encoded and understood."""
    if field.reference == "work_variable":           # indirect operand: a bank-2 variable number
        return bank_number_choices(project, "variable", 2)
    if field.name == "Switch number" and len(packet) == 8 and packet[0] == 0x04:
        return bank_number_choices(project, "switch", int.from_bytes(packet[2:4], "big", signed=True))
    if len(packet) == 26 and packet[0] == 0x3d and field.name in ("Switch number", "Variable number"):
        return bank_number_choices(project, field.name.split()[0].lower(), int.from_bytes(packet[6:8], "big", signed=True))
    if field.name == "Destination variable":
        if len(packet) == 5 and packet[0] == 0x67:
            return bank_number_choices(project, "variable", packet[1])
        if len(packet) == 17 and packet[0] == 0x03:
            return bank_number_choices(project, "variable", int.from_bytes(packet[3:5], "big", signed=True))
    if field.name.startswith("Entry ") and field.name.endswith(" variable") and len(packet) >= 3:
        return bank_number_choices(project, "variable", packet[1])
    return {}
