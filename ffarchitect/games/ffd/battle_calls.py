"""Resolve which formations story events start through the battle driver.

Retail evidence (Android 1.1.9 and 1.2.0, 2026-12-08):

* Every retail ``0x50`` Start battle packet is 23 bytes and sits in one
  common-event "battle driver" per story bank. All seven operands are
  indirect (work-bank variables 0..6); the 23rd byte is never read by
  ``FieldClass::ScriptEncount`` (decompile; ARM oracle on both releases).
* Story events select a battle by writing work-bank variables 0..6
  (formation, background, variant, initiative, BGM, keep-BGM, flags), usually
  with ``0x6b`` bulk variable writes, then ``0x66`` CallEvent the driver.
  Weighted random battles branch on a random roll and join at one call.

This module runs a small forward data-flow analysis over one event's local
control flow to collect the candidate constant values of variables 0..6 at
each driver call. It over-approximates (every listed edge is assumed
possible) and never resolves values read from other variables, references or
calls. Each value is ``Values(constants, partial)``: ``partial`` means some
path reaches the call without a known constant (for example an infeasible
"roll out of range" branch, or an entry from another event's CallEvent).
Blocks unreachable from block 0 are analysed as external entry points, since
CallEvent can start an event at any block. Results are candidates, not a
runtime trace.
"""
from __future__ import annotations

from dataclasses import dataclass

from .event_references import local_branch_references

WORK_BANK = 2
PARAMS = ("formation", "background", "background variant", "initiative", "music",
          "keep-music comparison", "flags")

_END, _JUMP, _IF, _CALL, _SET, _BULK, _BATTLE = 0x57, 0x3f, 0x3d, 0x66, 0x03, 0x6b, 0x50
_CHOICES = (0x3b, 0x3c, 0x40)


def _s16(data, offset):
    return int.from_bytes(data[offset:offset + 2], "big", signed=True)


def _s32(data, offset):
    return int.from_bytes(data[offset:offset + 4], "big", signed=True)


def event_id(header: bytes) -> int:
    """Event ID: big-endian u16 at header offset 0 (FFOracle ``ffd.events.android``)."""
    return int.from_bytes(header[:2], "big")


def call_target(packet: bytes) -> int | None:
    """Direct event ID of a 7-byte CallEvent, or None if indirect or malformed."""
    if len(packet) != 7 or packet[0] != _CALL or packet[2] & 1:
        return None
    return _s16(packet, 3)


@dataclass(frozen=True)
class Values:
    constants: frozenset = frozenset()
    partial: bool = True

    def join(self, other: "Values") -> "Values":
        return Values(self.constants | other.constants, self.partial or other.partial)


UNKNOWN = Values()   # no known constant on any path


def constant_value(value: int) -> Values:
    return Values(frozenset({value}), False)


def unknown_state():
    return tuple(UNKNOWN for _ in PARAMS)


def _clobber_all(state):
    return unknown_state()


def _assign(state, index, values):
    if not 0 <= index < len(PARAMS):
        return state
    return state[:index] + (values,) + state[index + 1:]


def transfer(state, packet: bytes):
    """Effect of one packet on the candidate sets of work variables 0..6."""
    if not packet:
        return state
    op = packet[0]
    if op == _SET and len(packet) == 17:
        target, mask = packet[1], packet[2]
        if mask & 3:
            # Bank or index taken from a variable: any work variable may change.
            return _clobber_all(state)
        if _s16(packet, 3) != WORK_BANK:
            return state
        index = _s16(packet, 5)
        # Mask bits: 0 bank, 1 index, 2 operation, 3 p2, 4 k, 5 i (FFArchitect 0x03 schema).
        is_constant = target in (9, 10) and not mask & 0x24 and _s16(packet, 7) == 0
        return _assign(state, index, constant_value(_s32(packet, 13)) if is_constant else UNKNOWN)
    if op == _BULK and len(packet) >= 3 and len(packet) == 3 + 6 * packet[2]:
        if packet[1] != WORK_BANK:
            return state
        for i in range(packet[2]):
            state = _assign(state, _s16(packet, 3 + 6 * i), constant_value(_s32(packet, 5 + 6 * i)))
        return state
    if op == _CALL:
        # A called event may write work variables; assume it does.
        return _clobber_all(state)
    return state


def successors(index: int, packet: bytes, count: int) -> tuple[int, ...]:
    """Local control-flow successors; over-approximate for choices."""
    if not packet:
        return (index + 1,) if index + 1 < count else ()
    op = packet[0]
    targets = [ref.destination_block for ref in local_branch_references(packet)]
    if op == _END:
        result = []
    elif op == _JUMP:
        result = targets
    else:
        result = targets + [index + 1]
    return tuple(sorted({t for t in result if 0 <= t < count}))


def _join(a, b):
    if a is None:
        return b
    return tuple(x.join(y) for x, y in zip(a, b))


def entry_states(packets) -> list:
    """Candidate state before each packet.

    Block 0 is the normal entry. Any block still unreached afterwards is
    seeded as an external entry (CallEvent may start at any block) with
    unknown values, so no call site is silently dropped.
    """
    packets = list(packets)
    states = [None] * len(packets)

    def run(start):
        states[start] = _join(states[start], unknown_state())
        work = [start]
        while work:
            index = work.pop()
            out = transfer(states[index], packets[index])
            for nxt in successors(index, packets[index], len(packets)):
                joined = _join(states[nxt], out)
                if joined != states[nxt]:
                    states[nxt] = joined
                    work.append(nxt)

    for start in range(len(packets)):
        if states[start] is None:
            run(start)
    return states


@dataclass(frozen=True)
class BattleCall:
    map_key: str
    bank: int
    event: int
    block: int
    driver: int
    params: tuple  # per PARAMS: Values

    @property
    def formations(self) -> tuple[int, ...]:
        """Known constant candidates (possibly empty)."""
        return tuple(sorted(self.params[0].constants))

    @property
    def partial(self) -> bool:
        """Some path reaches this call without a known formation constant."""
        return self.params[0].partial


def driver_ids(event_map) -> set[int]:
    """Event IDs in this map that contain a Start battle packet."""
    return {event_id(event.header) for event in event_map.events
            if any(packet.data[:1] == bytes([_BATTLE]) for packet in event.packets)}


def battle_calls(map_key: str, bank: int, event_map, drivers: set[int]) -> list[BattleCall]:
    result = []
    for event in event_map.events:
        packets = [packet.data for packet in event.packets]
        if not any(call_target(p) in drivers for p in packets):
            continue
        states = entry_states(packets)
        for index, packet in enumerate(packets):
            target = call_target(packet)
            if target in drivers:
                result.append(BattleCall(map_key, bank, event.source_index, index, target, states[index]))
    return result
