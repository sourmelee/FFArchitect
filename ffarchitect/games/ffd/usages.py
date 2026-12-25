"""Where things are used: an index over every map's events, headers, formations and the database.

A *target* is what is used, a tuple whose first item is its kind (:data:`KINDS`)::

    ("switch", bank, number)  ("variable", bank, number)  ("items", id) and the other tables
    ("event", map key, event id)  ("common", event id)  ("map", map key)
    ("message", bank, id)  ("song" | "jingle" | "sound", id)  ("formation", bank, id)
    ("sprite", model)  ("effect", bank, entry)  ("command", opcode)

A :class:`Use` says where and how. Operands come from FFOracle's byte-exact layouts, so a
command is read exactly as the game reads it; an operand taken from a work variable counts as
a read of that variable, never as a guess at its value. Two readings are less certain and say
so in their role: constants written before a common event is called (chests, warps, battles)
are followed along the script's order, not every branch; and story messages and formations use
the map's pack group as their bank, while the game uses the active scenario.

Absence of a use is not proof that something is unused: the program itself can use it.
"""
from __future__ import annotations

import hashlib
import struct
from collections import defaultdict
from dataclasses import dataclass, field

from .command_palette import PLAYER_EVENT_ID
from .event_commands import FLAG_COUNTS, VARIABLE_COUNTS, operand_layout
from .validation import COMMON_EVENT_MAP

KINDS = {
    "switch": "Switches", "variable": "Variables", "items": "Items", "magic": "Magic", "abilities": "Abilities",
    "commands": "Battle commands", "jobs": "Jobs", "characters": "Characters", "monsters": "Monsters", "map": "Maps",
    "event": "Map events", "common": "Common events", "message": "Messages", "song": "Songs", "jingle": "Jingles",
    "sound": "Sounds", "command": "Event commands", "formation": "Battle formations", "sprite": "Character graphics", "effect": "Effects",
}
REFERENCES = {"item": "items", "magic": "magic", "ability": "abilities", "job": "jobs", "character": "characters",
              "bgm": "song", "se": "sound", "jingle": "jingle"}
SOUND_KIND = {0x35: "song", 0x36: "sound", 0x75: "jingle"}
WORK_BANK = 2
BATTLE, TREASURE, WARP = 257, 259, 260          # common events that take constants in bank 2 (FFOracle)
FROM_CONSTANTS = " (from the constants before it)"
SET, READ, CONDITION = "sets", "reads", "appears if"
# What a command does with the record, song or character it names.
VERBS = {0x08: "gives or takes", 0x09: "equips", 0x0b: "changes the job", 0x0d: "teaches or takes away",
         0x0e: "teaches or takes away", 0x10: "changes HP", 0x11: "changes MP", 0x12: "changes status",
         0x13: "heals", 0x14: "offers for the party", 0x17: "puts in the party", 0x18: "joins or leaves",
         0x35: "plays", 0x36: "plays", 0x73: "gives JP", 0x75: "plays", 0x79: "names", 0x6d: "teaches or takes away"}


@dataclass(frozen=True, slots=True)
class Use:
    role: str
    map_key: str | None = None
    event: int | None = None        # entry index on the map
    event_id: int | None = None
    block: int | None = None
    record: tuple | None = None     # (table, id) or ("formation", bank, id)

    @property
    def place(self) -> tuple:
        return self.map_key, self.event, self.block, self.record


@dataclass
class UsageIndex:
    uses: dict = field(default_factory=dict)        # target -> tuple of Use
    maps: int = 0
    failures: tuple = ()

    def of(self, target) -> tuple:
        return self.uses.get(target, ())

    def targets(self, kind) -> list:
        return sorted(target for target in self.uses if target[0] == kind)


def _s16(data, offset):
    return int.from_bytes(data[offset:offset + 2], "big", signed=True)


def _operands(packet):
    """{name: (value, read from a work variable, reference)} from FFOracle's layout, or None."""
    variant = operand_layout(packet)
    if variant is None:
        return None
    fields = variant.fields_for(packet) if hasattr(variant, "fields_for") else variant.fields
    indirect = {f.controls for f in fields if f.role == "indirect" and f.read(packet)}
    return {f.name: (f.read(packet), f.name in indirect, f.reference) for f in fields
            if f.role in ("value", "mode", "block", "count")}


def _banked(kind, bank, number):
    counts = FLAG_COUNTS if kind == "switch" else VARIABLE_COUNTS
    return (kind, bank, number) if 0 <= bank < len(counts) and 0 <= number < counts[bank] else None


def _reference(target, p2, k, i):
    """The switch, variable, item, job, spell or event a ``GetReference`` operand names (constants only)."""
    if target == 1 and None not in (k, i):
        return _banked("switch", k, i)
    if target == 3 and None not in (k, i):
        return _banked("variable", k, i)
    if target == 7 and p2 is not None and p2 > 0:
        return ("items", p2)
    if target == 5 and i is not None and k in (5, 6) and i > 0:
        return ("jobs" if k == 5 else "magic", i)
    if target == 6 and p2 is not None and p2 != PLAYER_EVENT_ID:
        return ("actor", p2)
    if target == 4 and p2 is not None and p2 >= 0:
        return ("characters", p2)
    return None


def packet_targets(packet: bytes) -> tuple:
    """((target, role), ...) named by one command alone.

    Local kinds the caller completes: ``actor`` and ``call`` (event id), ``place`` (map id),
    ``story`` (message id).
    """
    args = _operands(packet) if packet else None
    if args is None:
        return ()
    op, found = packet[0], []

    def add(target, role):
        if target is not None and (target, role) not in found:
            found.append((target, role))

    def constant(name):
        value, indirect, _reference_kind = args.get(name, (None, True, ""))
        return None if indirect else value

    for name, (value, indirect, reference) in args.items():
        if indirect:
            add(_banked("variable", WORK_BANK, value), READ)
        elif reference in REFERENCES:
            low = 0 if reference in ("character", "bgm") else 1
            if value >= low:
                add((REFERENCES[reference], value), VERBS.get(op, "uses"))
        elif reference == "event" and value != PLAYER_EVENT_ID:
            add(("call", value) if op == 0x66 else ("actor", value), "calls" if op == 0x66 else "moves or changes")
        elif reference == "map" and value > 0:
            add(("place", value), "goes to")
    if op == 0x04:
        bank, number, control = constant("Bank"), constant("Flag"), constant("Control")
        if None not in (bank, number):
            add(_banked("switch", bank, number), {0: "turns off", 1: "turns on", 2: "flips"}.get(control, SET))
    elif op == 0x03:
        if None not in (constant("Bank"), constant("Index")):
            add(_banked("variable", constant("Bank"), constant("Index")), SET)
        add(_reference(constant("Reference target"), constant("P2"), constant("K"), constant("I")), READ)
    elif op == 0x6b:
        bank = constant("Bank")
        for name, (value, _indirect, _reference_kind) in args.items():
            if name.startswith("Index "):
                add(_banked("variable", bank, value), SET)
    elif op == 0x67:
        add(_banked("variable", constant("Bank"), constant("Index")), SET)
    elif op == 0x3d:
        for side in ("Left", "Right"):
            add(_reference(constant(f"{side} target"), constant(f"{side} P2"), constant(f"{side} K"),
                           constant(f"{side} I")), "tests")
    elif op == 0x4f:
        table = "magic" if constant("Type") else "items"
        for name, (value, _indirect, reference) in args.items():
            if reference == "shop_entry" and value > 0:
                add((table, value), "sells")
    elif op == 0x25 and None not in (constant("Bank"), constant("Entry")):
        add(("effect", constant("Bank"), constant("Entry")), "shows")
    elif op == 0x5a and constant("Source") == 0 and constant("Apply image word 0") and constant("Apply image ID"):
        model = _s16(packet, 5)
        if packet[3] & 6 == 0 and model > 0:
            add(("sprite", model), "changes to")
    message = args.get("Message")
    if message is not None and not message[1] and message[0] >= 0:
        story = {0x00: constant("Story message (inverted)") == 1, 0x01: True,
                 0x3b: constant("Message flag") == 0}.get(op, False)
        if story:
            add(("story", message[0]), "asks" if op == 0x3b else "shows")
    return tuple(found)


def work_constants(packets):
    """For each block, the constants written to work variables before it (reset by a call or an end)."""
    known, result = {}, []
    for packet in packets:
        result.append(dict(known) if packet and packet[0] == 0x66 else None)
        if not packet:
            continue
        op = packet[0]
        if op == 0x6b and len(packet) >= 3 and packet[1] == WORK_BANK and len(packet) == 3 + 6 * packet[2]:
            for k in range(packet[2]):
                known[_s16(packet, 3 + 6 * k)] = int.from_bytes(packet[5 + 6 * k:9 + 6 * k], "big", signed=True)
        elif op == 0x03 and len(packet) == 17:
            if packet[2] & 3:
                known = {}                                   # bank or index unknown: anything may have changed
            elif _s16(packet, 3) == WORK_BANK:
                known.pop(_s16(packet, 5), None)
        elif op in (0x66, 0x57):
            known = {}
    return result


def call_targets(event_id: int, known: dict) -> list:
    """What the constants before a call mean to a common event (chest, warp)."""
    if event_id == WARP and known.get(0, 0) > 0:
        return [(("place", known[0]), "goes to" + FROM_CONSTANTS)]
    if event_id == TREASURE and 12 in known:
        result = [(_banked("switch", 3, known[12]), "chest opened" + FROM_CONSTANTS)]
        if known.get(8, 0) > 0 and known.get(9, 0) > 0:
            result.append((("items", known[8]), f"chest holds {known[9]}" + FROM_CONSTANTS))
        return [(target, role) for target, role in result if target is not None]
    return []


def header_targets(header: bytes) -> list:
    """The graphic and the appearance conditions of one event."""
    found = []
    if header[7] == 0 and _s16(header, 0x2b) > 0:
        found.append((("sprite", _s16(header, 0x2b)), "looks like"))
    for at in (9, 14):
        if header[at]:
            found.append((_banked("switch", header[at + 1], _s16(header, at + 2)),
                          CONDITION + (" on" if header[at + 4] else " off")))
    if header[19]:
        found.append((_banked("variable", header[20], _s16(header, 21)), CONDITION))
    if header[28]:
        found.append((("items", _s16(header, 29)), CONDITION + " held"))
    if header[31]:
        found.append((("characters", _s16(header, 32)), CONDITION + " in the party"))
    return [(target, role) for target, role in found if target is not None]


class UsageScanner:
    """Builds and refreshes a :class:`UsageIndex`; only maps whose edits changed are read again."""

    def __init__(self, project, formations=None):
        """``formations``: {bank: {id: (monster ids)}} for monsters in battles."""
        self.project, self.formations = project, formations or {}
        self.stamps, self.found, self.failed = {}, {}, {}
        self.drivers, self.map_drivers = None, {}
        self.packets = {}                           # distinct command -> targets
        self.maps, self.places = None, {}
        self.read_places()

    def read_places(self):
        """Maps by chapter and number. A new or deleted map changes what the commands of its chapter lead to."""
        maps = self.project.maps
        if self.maps is maps:
            return
        self.maps, old, self.places = maps, self.places, {}
        for key, ref in maps.items():
            self.places.setdefault((ref.group, ref.map_id), key)
        changed = {place[0] for place, _key in old.items() ^ self.places.items()}
        for key in [key for key in self.stamps if key not in maps or maps[key].group in changed]:
            for table in (self.stamps, self.found, self.failed, self.map_drivers):
                table.pop(key, None)

    def stamp(self, key):
        edit = self.project.edits.get(key)
        return hashlib.sha256(repr(sorted(edit.items())).encode()).digest() if edit else b""

    def stale(self) -> list:
        self.read_places()
        return [key for key in self.project.maps if self.stamps.get(key) != self.stamp(key)]

    def steps(self):
        """Read what changed; yields (maps done, maps to do). Exhaust it, then call :meth:`index`."""
        from .battle_calls import driver_ids
        from .event_ir import decode_event_map
        keys = self.stale()
        decoded = {}
        for number, key in enumerate(keys):
            self.failed.pop(key, None)
            self.found[key] = []
            self.stamps[key] = self.stamp(key)
            try:
                m = self.project.map(key)
                decoded[key] = m, decode_event_map(self.project.effective_events(m))
                self.map_drivers[key] = driver_ids(decoded[key][1])
                self.read_map(key, *decoded[key])
            except (OSError, ValueError, KeyError, IndexError) as exc:
                self.failed[key] = str(exc)
                decoded.pop(key, None)
            yield number + 1, len(keys)
        drivers = defaultdict(set)
        for key, found in self.map_drivers.items():
            drivers[self.project.maps[key].group] |= found
        for key, (m, event_map) in decoded.items():
            self.read_formations(key, m, event_map, drivers[m.ref.group])
        yield len(keys), len(keys)

    def add(self, key, target, role, event=None, event_id=None, block=None):
        self.found[key].append((target, Use(role, key, event, event_id, block)))

    def read_map(self, key, m, event_map):
        ref = m.ref
        for name, role in (("field_bgm", "plays on the map"), ("battle_bgm", "plays in battles here")):
            if m.info.get(name):
                self.add(key, ("song", m.info[name]), role)
        ids = {int.from_bytes(event.header[:2], "big") for event in event_map.events}

        def complete(target):
            kind, *rest = target
            if kind == "place":
                place = self.places.get((ref.group, rest[0]))
                return ("map", place) if place else None
            if kind == "story":
                return "message", ref.group, rest[0]
            if kind in ("call", "actor"):
                if ref.map_id == COMMON_EVENT_MAP or rest[0] not in ids and rest[0] > 255:
                    # A common event's actors are those of whatever map is open.
                    return ("common", rest[0]) if kind == "call" else None
                return "event", key, rest[0]
            return target

        for index, event in enumerate(event_map.events):
            ident = int.from_bytes(event.header[:2], "big")
            for target, role in header_targets(event.header):
                self.add(key, target, role, index, ident)
            packets = [packet.data for packet in event.packets]
            constants = work_constants(packets)
            for block, packet in enumerate(packets):
                if packet not in self.packets:
                    self.packets[packet] = packet_targets(packet)
                if packet:
                    self.add(key, ("command", packet[0]), "", index, ident, block)
                found = self.packets[packet]
                if constants[block] and len(packet) == 7 and not packet[2] & 1:
                    found = (*found, *call_targets(_s16(packet, 3), constants[block]))
                for target, role in found:
                    target = complete(target)
                    if target is not None:
                        self.add(key, target, role, index, ident, block)

    def read_formations(self, key, m, event_map, drivers):
        from .encounter_references import AREA, area_references, command_references, story_references
        ids = [int.from_bytes(event.header[:2], "big") for event in event_map.events]
        for ref in (*area_references(key, m.ref.group, self.project.encounter_info(m)), *command_references(key, m.ref.group, event_map),
                    *story_references(key, m.ref.group, event_map, drivers)):
            if ref.indirect:
                continue
            target = ("formation", ref.bank, ref.formation)
            if ref.kind == AREA:
                self.add(key, target, f"random encounter, area {ref.area}, rate {ref.rate}")
            else:
                self.add(key, target, "battle" + (f", one of {ref.alternatives}" if ref.alternatives > 1 else ""),
                         ref.event, ids[ref.event], ref.block)

    def index(self) -> UsageIndex:
        uses = defaultdict(list)
        for key in self.project.maps:
            for target, use in self.found.get(key, ()):
                uses[target].append(use)
        for target, use in self.record_uses():
            uses[target].append(use)
        return UsageIndex({target: tuple(found) for target, found in uses.items()}, len(self.stamps),
                          tuple(sorted(self.failed.items())))

    def record_uses(self):
        """Links between database records, what monsters use in battle, and the monsters of each formation."""
        from .database_fields import FIELDS, field_title, record_offsets, source_file
        for table, fields in FIELDS.items():
            links = [f for f in fields if f.reference in KINDS]
            if not links:
                continue
            try:
                data = self.project.effective_database_file(source_file(table))
                offsets = record_offsets(data, table)
            except (OSError, ValueError, KeyError, IndexError, struct.error):
                continue
            for ident, body in offsets.items():
                for f in links:
                    at = body + f.offset
                    value = int.from_bytes(data[at:at + f.size], "big", signed=f.signed)
                    if value > 0:
                        yield (f.reference, value), Use(field_title(f), record=(table, ident))
        from .behaviour_edits import script_uses
        try:
            scripts = script_uses(self.project.effective_scripts_file())
        except (ImportError, OSError, ValueError, KeyError, IndexError, struct.error):
            scripts = ()
        for bank, script, target, role in scripts:
            if bank == 0 and script < 1000 and target != ("monsters", script):
                yield target, Use(role, record=("monsters", script))
        for bank, records in self.formations.items():
            for ident, monsters in records.items():
                for monster in sorted(set(monsters)):
                    if monster >= 0:
                        count = list(monsters).count(monster)
                        yield ("monsters", monster), Use(f"fights here ({count})" if count > 1 else "fights here",
                                                         record=("formation", bank, ident))
