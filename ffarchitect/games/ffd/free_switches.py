"""Switches that nothing uses yet, for ready-made events: one is taken for each chest, each defeated boss and so on.

A switch counts as used when a map's events turn it on or off, look at it, or keep a chest's content in it, and when it
has a name of the user's. In a game of one's own the game's own maps are never seen, so only the common events and the
maps of the project count there. Those of the source files are read once.
"""
from __future__ import annotations

from .event_commands import FLAG_COUNTS
from .event_ir import decode_event_map
from .event_records import COMMON_EVENTS
from .new_game import starts_own_game
from .usages import call_targets, header_targets, packet_targets, work_constants

SAVED, FIGHT, CHESTS = 1, 2, 3          # the story's switches; those that a battle keeps but a save does not; the chests'
BANK_WORDS = {SAVED: "saved switches", FIGHT: "switches for battles", CHESTS: "switches for chests"}


def switches_of(events: bytes) -> frozenset:
    """{(bank, number)} of a map's or chapter's events."""
    found = set()
    for event in decode_event_map(events).events:
        packets = [packet.data for packet in event.packets]
        targets = [target for target, _role in header_targets(event.header)]
        for packet, known in zip(packets, work_constants(packets)):
            targets += [target for target, _role in packet_targets(packet)]
            if packet[0] == 0x66 and known:
                targets += [target for target, _role in call_targets(int.from_bytes(packet[3:5], "big"), known)]
        found |= {target[1:] for target in targets if target[0] == "switch"}
    return frozenset(found)


def used_switches(project) -> set:
    cache = project.__dict__.setdefault("_switch_cache", {})
    own = starts_own_game(project)
    found = set()
    for key, ref in project.maps.items():
        changed = key in project.edits
        if own and not changed and ref.map_id != COMMON_EVENTS:
            continue
        if changed:
            found |= switches_of(project.effective_events(project.map(key)))
        else:
            if key not in cache:
                cache[key] = switches_of(project.map(key).raw)
            found |= cache[key]
    for name in project.annotations:
        if name.startswith("switch:"):
            found.add(tuple(map(int, name.split(":")[1:])))
    return found


def free_switch(project, bank: int, taken=()) -> int:
    """The highest free switch of a bank: the game's own story counts from the lowest."""
    used = used_switches(project) | {(bank, number) for number in taken}
    for number in reversed(range(1, FLAG_COUNTS[bank])):
        if (bank, number) not in used:
            return number
    raise ValueError(f"The game has no more free {BANK_WORDS[bank]}")
