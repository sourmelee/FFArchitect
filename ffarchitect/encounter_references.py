"""Read-only formation cross-references from encoded map data.

Two encoded sources name a formation:

* random-encounter areas in the map header tail, decoded by FFOracle's
  ``parse_android_map_engine`` (``LoadMapInfo``/``LoadEncountData``:
  u16BE encounter-set ID, rate, rectangle); the per-step roll that picks an
  area is common event 262 and is not simulated here;
* event command ``0x50`` (Start battle / ``ScriptEncount``), whose first
  operand is the formation ID, either a constant or an indirect reference;
* story battles: calls to the per-bank battle-driver event (the event that
  holds the retail, all-indirect ``0x50``) after writing work variables 0..6.
  Candidates come from ``battle_calls`` data-flow and may list several
  formations (weighted random battles).

The formation bank is the map's pack group. FFArchitect already uses that
as the *candidate* bank for Formation ID operands; it is labelled as a
candidate here as well. Indirect operands are reported, never resolved.
Absence of a reference does not prove a formation is unused.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .event_ir import decode_event_map

AREA = "Encounter area"
COMMAND = "Start battle"
STORY = "Story battle"
START_BATTLE = 0x50
# 22 = op + seven (indirect u8, u16BE) operands; every retail packet has one
# more trailing byte that ScriptEncount never reads (ARM-verified 1.1.9/1.2.0).
START_BATTLE_SIZES = (22, 23)


@dataclass(frozen=True)
class FormationReference:
    kind: str
    map_key: str
    bank: int
    formation: int | None
    indirect: bool = False
    raw_operand: int = 0
    event: int | None = None
    block: int | None = None
    area: int | None = None
    rate: int | None = None
    rect: tuple[int, int, int, int] | None = None
    alternatives: int = 1
    partial: bool = False

    @property
    def location(self) -> str:
        if self.kind == AREA:
            x, y, w, h = self.rect
            return f"area {self.area} · rate {self.rate} · cells {x},{y} {w}×{h}"
        if self.kind == STORY:
            if self.indirect:
                return f"event {self.event}, block {self.block} · formation not a known constant"
            choice = f" · one of {self.alternatives}" if self.alternatives > 1 else ""
            if self.partial:
                choice += " · some paths unresolved"
            return f"event {self.event}, block {self.block} · formation {self.formation}{choice}"
        operand = (f"indirect operand {self.raw_operand}" if self.indirect
                   else f"formation {self.formation}")
        return f"event {self.event}, block {self.block} · {operand}"


@dataclass(frozen=True)
class ReferenceIndex:
    references: tuple[FormationReference, ...]
    maps_scanned: int
    failures: tuple[tuple[str, str], ...]

    def for_formation(self, bank: int, ident: int) -> tuple[FormationReference, ...]:
        return tuple(r for r in self.references
                     if not r.indirect and r.bank == bank and r.formation == ident)

    def indirect(self, bank: int | None = None) -> tuple[FormationReference, ...]:
        return tuple(r for r in self.references
                     if r.indirect and (bank is None or r.bank == bank))

    def counts(self) -> dict[tuple[int, int], int]:
        result = defaultdict(int)
        for ref in self.references:
            if not ref.indirect:
                result[(ref.bank, ref.formation)] += 1
        return dict(result)

    def missing_targets(self, catalogue_ids) -> tuple[FormationReference, ...]:
        """Direct references whose candidate bank/ID is absent from the catalogue."""
        known = set(catalogue_ids)
        return tuple(r for r in self.references
                     if not r.indirect and (r.bank, r.formation) not in known)


def start_battle_formation(packet: bytes) -> tuple[int, bool] | None:
    """(formation operand, indirect) from a 22- or 23-byte 0x50 packet, else None."""
    if len(packet) not in START_BATTLE_SIZES or packet[0] != START_BATTLE:
        return None
    return int.from_bytes(packet[2:4], "big", signed=True), packet[1] != 0


def area_references(map_key: str, bank: int, info: dict) -> list[FormationReference]:
    result = []
    for index, area in enumerate(info.get("encount_areas") or ()):
        result.append(FormationReference(
            AREA, map_key, bank, area["set_id"], raw_operand=area["set_id"], area=index,
            rate=area["rate"], rect=(area["x"], area["y"], area["w"], area["h"])))
    return result


def command_references(map_key: str, bank: int, event_map) -> list[FormationReference]:
    result = []
    for event in event_map.events:
        for packet in event.packets:
            decoded = start_battle_formation(packet.data)
            if decoded is None:
                continue
            value, indirect = decoded
            result.append(FormationReference(
                COMMAND, map_key, bank, None if indirect else value, indirect=indirect,
                raw_operand=value, event=event.source_index, block=packet.source_index))
    return result


def story_references(map_key: str, bank: int, event_map, drivers) -> list[FormationReference]:
    from .battle_calls import battle_calls
    result = []
    for call in battle_calls(map_key, bank, event_map, drivers):
        formations = call.formations
        if not formations:
            result.append(FormationReference(STORY, map_key, bank, None, indirect=True,
                                             event=call.event, block=call.block))
            continue
        for formation in formations:
            result.append(FormationReference(STORY, map_key, bank, formation, raw_operand=formation,
                                             event=call.event, block=call.block,
                                             alternatives=len(formations), partial=call.partial))
    return result


def scan_formation_references(project, keys=None) -> ReferenceIndex:
    """Scan effective event sections and source map headers of indexed maps.

    Two passes: decode every map once and find each bank's battle-driver
    events, then resolve calls to them. Per-map failures are collected rather
    than aborting, so one malformed chunk cannot hide every other reference;
    callers must show them.
    """
    from .battle_calls import driver_ids
    decoded, failures = [], []
    for key in sorted(project.maps if keys is None else keys):
        try:
            m = project.map(key)
            decoded.append((key, m.ref.group, m.info, decode_event_map(project.effective_events(m))))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            failures.append((key, str(exc)))
    drivers = defaultdict(set)
    for key, bank, _info, event_map in decoded:
        drivers[bank] |= driver_ids(event_map)
    references = []
    for key, bank, info, event_map in decoded:
        references.extend(area_references(key, bank, info))
        references.extend(command_references(key, bank, event_map))
        references.extend(story_references(key, bank, event_map, drivers[bank]))
    return ReferenceIndex(tuple(references), len(decoded), tuple(failures))
