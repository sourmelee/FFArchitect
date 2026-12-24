"""Commands that test or change something, in words and with names.

``names(target)`` gives the name of a target of ``usages`` or "". The words for what an
operand refers to follow FFOracle's Script Tools (``ffd/titles/dimensions/scripts.py``);
switches keep their RPG Maker name.
"""
from __future__ import annotations

from .command_palette import PLAYER_EVENT_ID
from .event_commands import command_fields, is_travel
from .usages import BATTLE, SOUND_KIND, TREASURE, WARP, _operands

INN = 264

COMPARE = {0: "is", 1: "is not", 2: ">", 3: "<", 4: ">=", 5: "<=", 6: "has a bit of", 7: "or", 8: "is not"}
CALCULATE = {0: "=", 1: "+=", 2: "-=", 3: "*=", 4: "/=", 5: "%=", 6: "&=", 7: "|=", 8: "^="}
SPECIAL = {(5, 0): "the story bank", (5, 2): "the page of flags", (5, 3): "the scenario", (5, 4): "the language"}
PLAYER_VALUES = {0: "position", 1: "x", 2: "y", 3: "layer", 4: "direction", 5: "map"}
TIMES = ("the timer", "the timer's minutes", "the timer's seconds", "hours played", "minutes played",
         "seconds played")


def nameless(_target) -> str:
    return ""


def named(kind, bank, number, names) -> str:
    text = f"{kind} {bank}:{number}"
    if type(bank) is int and type(number) is int:
        if kind == "variable" and (bank, number) in SPECIAL:
            return SPECIAL[bank, number]
        own = names((kind, bank, number))
        if own:
            return f"{text} ({own})"
    return text


def record(kind, number, names) -> str:
    name = names((kind, number)) if type(number) is int else ""
    word = {"items": "item", "jobs": "job", "magic": "spell", "characters": "character"}.get(kind, kind)
    return name or f"{word} {number}"


def reference_words(target, p2, k, i, names) -> str:
    """What ``GetReference(target, p2, k, i)`` reads; an operand is a number or ``var n``."""
    if target == 1:
        return named("switch", k, i, names)
    if target == 2:
        return "off" if i == 0 else "on" if type(i) is int else f"{i} as on or off"
    if target == 3:
        return named("variable", k, i, names)
    if target in (9, 10):
        return str(i)
    if target == 5:
        if k == 1:
            return f"the player's {PLAYER_VALUES.get(i, i)}"
        if k == 2 and i in (5, 6):
            return "the leader" if i == 5 else "the number of members"
        return {2: f"party member {i}", 3: "the gil", 5: f"{record('jobs', i, names)} is learned",
                6: f"{record('magic', i, names)} is learned"}.get(k, f"party value {k}:{i}")
    if target == 6:
        who = "the player" if p2 == PLAYER_EVENT_ID else f"event {p2}"
        return f"{who}, value {k}:{i}"
    if target == 7:
        item = record("items", p2, names)
        return f"number of {item} held" if k == 3 else item if (k, i) == (0, 0) else f"{item}, value {k}:{i}"
    if target == 0xb and k == 0:
        return TIMES[i] if type(i) is int and 0 <= i < len(TIMES) else f"time {i}"
    if target == 0xf:
        return f"a random number from {k} to {i}"
    return {4: f"{record('characters', p2, names)}, value {k}:{i}", 8: f"battle value {k}:{i}",
            0xe: f"map position {i}, value {k}", 0x11: f"map value {k}:{i}",
            0x12: f"encounter value {p2}:{k}"}.get(target, f"reference {target}:{p2}:{k}:{i}")


def _reader(args):
    def get(name):
        value, indirect, _reference = args[name]
        return f"var {value}" if indirect else value
    return get


def condition_words(packet: bytes, names=nameless) -> str:
    """The condition of a ScriptIf (the body runs when it holds), or ""."""
    if not packet or packet[0] != 0x3d:
        return ""
    args = _operands(packet)
    if args is None:
        return ""
    get = _reader(args)
    left, right = (reference_words(get(f"{side} target"), get(f"{side} P2"), get(f"{side} K"), get(f"{side} I"), names)
                   for side in ("Left", "Right"))
    return f"{left} {COMPARE.get(get('Operator'), '?')} {right}"


def called_words(event, known, names) -> str:
    """What the constants written before a call mean to a common event (FFOracle ``_called``), or ""."""
    get = lambda number: known.get(number, 0)
    if event == WARP and get(0) > 0:
        return f"Go to {names(('place', known[0])) or f'map {known[0]}'} at {get(2)},{get(3)}"
    if event == BATTLE and get(0) > 0:
        return f"Battle with formation {known[0]}" + (f" ({own})" if (own := names(("battle", known[0]))) else "")
    if event == TREASURE and 12 in known:
        found = [record("items", known[8], names) + (f" x{get(9)}" if get(9) > 1 else "")] if (
            get(8) > 0 and get(9) > 0) else []
        found += [f"{get(10)} gil"] if get(10) > 0 else []
        return f"Treasure: {' and '.join(found) or 'nothing'} ({named('switch', 3, get(12), names)})"
    if event == INN and 0 in known:
        return f"Inn, {get(0)} gil a night"
    return ""


def change_words(packet: bytes, names=nameless, known=None) -> str:
    """Switches, variables, items, songs and calls in words; "" for other commands.

    ``known``: the constants in work variables before a call (``usages.work_constants``).
    """
    if not packet or packet[0] not in (0x03, 0x04, 0x08, 0x35, 0x36, 0x66, 0x6b, 0x75):
        return ""
    args = _operands(packet)
    if args is None:
        return ""
    op, get = packet[0], _reader(args)
    if op == 0x04:
        what = named("switch", get("Bank"), get("Flag"), names)
        return {0: f"Turn off {what}", 1: f"Turn on {what}", 2: f"Flip {what}"}.get(
            get("Control"), f"Set {what} to {get('Control')}")
    if op == 0x03:
        source = reference_words(get("Reference target"), get("P2"), get("K"), get("I"), names)
        return f"Set {named('variable', get('Bank'), get('Index'), names)} {CALCULATE.get(get('Operation'), '?=')} {source}"
    if is_travel(packet):
        place, x, y = (field.read(packet) for field in command_fields(packet) if field.name in ("Map ID", "X coordinate", "Y coordinate"))
        return f"Destination: {names(('place', place)) or f'map {place}'} at {x},{y}"
    if op == 0x6b:
        bank = get("Bank")
        pairs = [f"{get(name)} = {get('Value ' + name[6:])}" for name in args if name.startswith("Index ")]
        return f"Set variables of bank {bank}: " + ", ".join(pairs)
    if op == 0x08:
        amount = get("Count")
        return f"Items: {record('items', get('Item'), names)} " + (f"{amount:+}" if type(amount) is int else f"+ {amount}")
    if op == 0x66:
        event = get("Event")
        if known and (called := called_words(event, known, names)):
            return called
        own = names(("common", event)) if type(event) is int and event > 255 else ""
        start = get("Block")
        return f"Call event {event}" + (f" ({own})" if own else "") + (f", from block {start}" if start != 0 else "")
    kind, word = SOUND_KIND[op], {0x35: "Play song", 0x36: "Play sound", 0x75: "Play jingle"}[op]
    number = next(get(name) for name, (_value, _indirect, reference) in args.items() if reference)
    own = names((kind, number)) if type(number) is int else ""
    return f"{word} {number}" + (f" ({own})" if own else "")
