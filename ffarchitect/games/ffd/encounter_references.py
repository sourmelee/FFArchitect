"""Read-only formation cross-references from encoded map data.

Two encoded sources name a formation:

* random-encounter areas in the map header tail, decoded by FFOracle's
  ``parse_android_map_engine`` (``LoadMapInfo``/``LoadEncountData``:
  s16BE encounter-set ID, rate, x, y, w, h); ``LoadEncountData`` turns the
  rectangle into inclusive, map-clamped cells (FFOracle ``map_header``, ARM),
  which is what ``cells`` holds; the per-step roll that picks an
  area is common event 262 and is not simulated here;
* event command ``0x50`` (Start battle / ``ScriptEncount``), whose first
  operand is the formation ID, either a constant or an indirect reference;
* story battles: calls to the per-bank battle-driver event (the event that
  holds the retail, all-indirect ``0x50``) after writing work variables 0..6.
  Candidates come from ``battle_calls`` data-flow and may list several
  formations (weighted random battles).

The formation bank is the active story (variable 5:0, see ``story_banks``),
which follows the player's progression rather than the map. FFArchitect
uses the map's pack group as the *candidate* bank and labels it so;
``ReferenceIndex.bank_constraints`` reports per map whether that candidate
holds every formation the map names. Indirect operands are reported, never resolved.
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
    cells: tuple[int, int, int, int] | None = None   # engine x1, y1, x2, y2 (inclusive)

    @property
    def location(self) -> str:
        if self.kind == AREA:
            x1, y1, x2, y2 = self.cells if self.cells else (*self.rect[:2], *self.rect[:2])
            text = f"area {self.area} · rate {self.rate} · cells {x1},{y1}–{x2},{y2}"
            x, y, w, h = self.rect
            if self.cells and (x1, y1, x2 - x1 + 1, y2 - y1 + 1) != (x, y, w, h):
                text += f" (stored {x},{y} {w}×{h}, clamped by the engine)"
            return text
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
    scenario_writes: tuple = ()      # story_banks.ScenarioWrite
    dormant_maps: frozenset = frozenset()  # maps with areas but encounter ratio 0

    def bank_constraints(self, catalogue) -> dict:
        """Per-map story-bank constraints (see ``story_banks``)."""
        from .story_banks import map_bank_constraints
        return map_bank_constraints(self.references, catalogue, self.scenario_writes, self.dormant_maps)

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


def engine_cells(x: int, y: int, w: int, h: int, width: int | None, height: int | None):
    """Inclusive cells as ``LoadEncountData`` stores them (FFOracle ``map_header``, ARM).

    x1 = min(x, W-1), x2 = min(max(x1 + w - 1, 0), W-1), likewise for y. Without
    map dimensions the rectangle is only made inclusive.
    """
    big = 1 << 30
    width, height = (width or big), (height or big)
    x1, y1 = min(max(x, 0), width - 1), min(max(y, 0), height - 1)
    x2 = min(max(x1 + w - 1, 0), width - 1)
    y2 = min(max(y1 + h - 1, 0), height - 1)
    return x1, y1, x2, y2


def area_references(map_key: str, bank: int, info: dict) -> list[FormationReference]:
    result = []
    for index, area in enumerate(info.get("encount_areas") or ()):
        set_id = area["set_id"] - 0x10000 if area["set_id"] >= 0x8000 else area["set_id"]   # engine reads s16
        result.append(FormationReference(
            AREA, map_key, bank, set_id, raw_operand=set_id, area=index,
            rate=area["rate"], rect=(area["x"], area["y"], area["w"], area["h"]),
            cells=engine_cells(area["x"], area["y"], area["w"], area["h"], info.get("w"), info.get("h"))))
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
            decoded.append((key, m.ref.group, project.encounter_info(m), decode_event_map(project.effective_events(m))))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            failures.append((key, str(exc)))
    drivers = defaultdict(set)
    for key, bank, _info, event_map in decoded:
        drivers[bank] |= driver_ids(event_map)
    from .story_banks import scenario_writes
    references, writes, dormant = [], [], set()
    for key, bank, info, event_map in decoded:
        references.extend(area_references(key, bank, info))
        references.extend(command_references(key, bank, event_map))
        references.extend(story_references(key, bank, event_map, drivers[bank]))
        writes.extend(scenario_writes(key, event_map))
        if info.get("encount_areas") and info.get("encount_ratio") == 0:
            dormant.add(key)
    return ReferenceIndex(tuple(references), len(decoded), tuple(failures), tuple(writes), frozenset(dormant))
