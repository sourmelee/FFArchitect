"""Doors: places that take the party to a tile of another map, made as the game's own are.

A door of the game is a place to step on with two commands: the values for common event 260 (map, layer, tile,
facing, sound, fade), then the call of that event. 1,480 events of the game consist of exactly this.
"""
from __future__ import annotations

from dataclasses import dataclass

from .command_palette import STRUCTURES
from .event_commands import is_travel, update_fields
from .event_ir import decode_event_map
from .event_records import PLACE, EventCopy
from .event_script import Command
from .usages import WARP, work_constants

UP, DOWN, LEFT, RIGHT = range(4)
STEP = {UP: (0, -1), DOWN: (0, 1), LEFT: (-1, 0), RIGHT: (1, 0)}
BACK = {UP: DOWN, DOWN: UP, LEFT: RIGHT, RIGHT: LEFT}
TRAVEL = next(entry for entry in STRUCTURES if is_travel(entry.packet))
FIELDS = ("Map ID", "Layer", "X coordinate", "Y coordinate", "Facing", "Sound (0 = none)", "Fade out")


@dataclass(frozen=True)
class Arrival:
    """Where a door leads: ``key`` is the map, ``facing`` the direction the party looks in then."""
    key: str
    x: int
    y: int
    facing: int
    layer: int | None = None           # None: the layer of the map's default place
    sound: int = 0
    fade: bool = True


@dataclass(frozen=True)
class Way:
    """A command that leads to a map: event ``event`` of map ``key``, at block ``block``."""
    key: str
    event: int
    block: int
    x: int
    y: int


def travel_commands(project, near: str, to: Arrival) -> tuple[Command, ...]:
    """The two commands that take the party from map ``near`` to ``to``."""
    ref, m = project.maps[near], project.map(to.key)
    if ref.group != m.ref.group:
        raise ValueError("A door leads to a map of the same chapter")
    if sum(other.group == ref.group and other.map_id == m.ref.map_id for other in project.maps.values()) != 1:
        raise ValueError("The chapter has two maps with this number; a door cannot tell them apart")
    if not (0 <= to.x < m.info["w"] and 0 <= to.y < m.info["h"]):
        raise ValueError("The destination must lie on the map")
    layer = m.info["spawn_layer"] if to.layer is None else to.layer
    values = (m.ref.map_id, layer, to.x, to.y, to.facing, to.sound, int(to.fade))
    return Command(update_fields(TRAVEL.packet, dict(zip(FIELDS, values)))), *map(Command, TRAVEL.parts)


def add_door(project, key: str, x: int, y: int, to: Arrival) -> int:
    """A place to step on at ``x``, ``y`` that leads to ``to``; returns its place in the list of events."""
    empty = project.empty_event(PLACE, key)
    return project.paste_event(key, EventCopy(empty.origin, empty.header, travel_commands(project, key, to)), x, y)


def way_back(key: str, x: int, y: int, to: Arrival) -> tuple[int, int, Arrival]:
    """(x, y, where it leads) of the door back: behind the party where it arrives, to the tile in front of the
    first door. A door in a wall that is entered upwards leads back to the tile below it, looking down."""
    back = BACK[to.facing]
    dx, dy = STEP[back]
    return to.x + dx, to.y + dy, Arrival(key, x + dx, y + dy, back, sound=to.sound, fade=to.fade)


def ways_to(project, key: str) -> list[Way]:
    """Every command of the chapter that leads to map ``key`` with fixed numbers."""
    target, found = project.maps[key], []
    for other, ref in project.maps.items():
        if ref.group != target.group:
            continue
        for index, event in enumerate(decode_event_map(project.effective_events(project.map(other))).events):
            packets = [packet.data for packet in event.packets]
            if not any(p[:1] == b"\x66" or p[:1] in (b"\x41", b"\x55") for p in packets):
                continue
            for block, (packet, known) in enumerate(zip(packets, work_constants(packets))):
                word = lambda at: int.from_bytes(packet[at:at + 2], "big", signed=True)
                if len(packet) == 7 and packet[0] == 0x66 and not packet[2] & 1 and word(3) == WARP and known and 0 in known:
                    place = tuple(known.get(number, 0) for number in (0, 2, 3))
                elif len(packet) == 12 and packet[0] in (0x41, 0x55) and not packet[1] & 0b01101:
                    place = word(2), word(6), word(8)
                else:
                    continue
                if place[0] == target.map_id:
                    found.append(Way(other, index, block, *place[1:]))
    return found
