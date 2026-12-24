"""Which form.bin story bank a map's battles load from (W1, decoded 2026-12-08).

Native chain (libjniproxy decompile, HIGH; FFOracle ``contract_battle_handover``):

* ``BattleClass::LoadFormation`` (c:103535) indexes ``form.bin`` by
  GameClass+0x19fe0, which event scripts see as system variable 5:0
  (``FieldClass::GetVariable``/``SetVariable`` c:133807, bank 5 slot 0).
* Variable 5:3 is FieldClass+0xe464, the pending scenario. On every map load
  ``FieldClass::LoadData`` (c:109620) compares it with GameClass+0x19fe8 and,
  when they differ, logs "MoveScenario", copies it into 5:0 and calls
  ``GameClass::LoadStoryGameData``.

So the bank is a property of the player's progression (the active scenario),
not of the map: the same map can run under different banks. Retail events
write 5:3 or 5:0 with constants only (``0x03`` SetReferenceVariable and
``0x6b`` bulk writes); ``scenario_writes`` lists those sites.

What can be decided statically is a constraint: every formation that a map
names directly (encounter-area set IDs and constant Start battle / story
operands) must exist in the active bank, or ``LoadFormation`` finds no record
and keeps the previous battle script. ``MapBanks.feasible`` is the set of
banks holding all of them. FFArchitect's default candidate, the map's pack
group, is labelled with how well it fits. Areas on maps whose encounter ratio
is 0 never roll (common event 262 reads the ratio from the map header) and are
marked dormant (MEDIUM: an event could still change the ratio at runtime).
"""
from __future__ import annotations

import struct
from collections import defaultdict
from dataclasses import dataclass

SYSTEM_BANK = 5
STORY_BANK_SLOT = 0        # GameClass+0x19fe0: the form.bin bank
SCENARIO_SLOT = 3          # FieldClass+0xe464: applied to slot 0 on the next map load
SLOTS = (STORY_BANK_SLOT, SCENARIO_SLOT)

PACK_BANK = "pack bank"            # the map's pack group holds every named formation
PACK_WRITE = "scenario write"      # another bank does, and this map pack writes it
OTHER_BANK = "other bank"          # only banks never written in this pack hold them all
NO_SINGLE_BANK = "no single bank"  # no bank holds every named formation


def _s16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">h", data, offset)[0]


def _s32(data: bytes, offset: int) -> int:
    return struct.unpack_from(">i", data, offset)[0]


@dataclass(frozen=True)
class ScenarioWrite:
    map_key: str
    event: int
    block: int
    slot: int                 # 0 = story bank now, 3 = scenario applied on next map load
    value: int | None         # None when the written value is not a constant

    @property
    def location(self) -> str:
        return f"event {self.event}, block {self.block}"


def packet_scenario_writes(packet: bytes) -> list[tuple[int, int | None]]:
    """``(slot, value)`` for each write to variable 5:0 or 5:3 in one packet."""
    if not packet:
        return []
    if packet[0] == 0x03 and len(packet) == 17:
        target, mask = packet[1], packet[2]
        if mask & 3:
            # Bank or index read from a variable: cannot be ruled in or out.
            return [(-1, None)]
        if _s16(packet, 3) != SYSTEM_BANK or _s16(packet, 5) not in SLOTS:
            return []
        constant = target in (9, 10) and not mask & 0x24 and _s16(packet, 7) == 0
        return [(_s16(packet, 5), _s32(packet, 13) if constant else None)]
    if packet[0] == 0x6b and len(packet) >= 3 and len(packet) == 3 + 6 * packet[2] and packet[1] == SYSTEM_BANK:
        return [(_s16(packet, 3 + 6 * i), _s32(packet, 5 + 6 * i)) for i in range(packet[2])
                if _s16(packet, 3 + 6 * i) in SLOTS]
    return []


def scenario_writes(map_key: str, event_map) -> list[ScenarioWrite]:
    from .battle_calls import event_id
    result = []
    for event in event_map.events:
        ident = event_id(event.header)
        for block, packet in enumerate(event.packets):
            for slot, value in packet_scenario_writes(packet.data):
                if slot >= 0:
                    result.append(ScenarioWrite(map_key, ident, block, slot, value))
    return result


@dataclass(frozen=True)
class MapBanks:
    map_key: str
    pack_bank: int
    formations: frozenset
    feasible: frozenset
    best: tuple              # banks holding the most named formations
    best_coverage: int
    pack_writes: frozenset   # constant 5:0/5:3 values written anywhere in the map's pack
    dormant: bool            # encounter ratio 0: areas never roll (excluded from formations)

    @property
    def status(self) -> str:
        if self.pack_bank in self.feasible:
            return PACK_BANK
        if self.feasible & self.pack_writes:
            return PACK_WRITE
        return OTHER_BANK if self.feasible else NO_SINGLE_BANK

    @property
    def fits_pack_bank(self) -> bool:
        return self.status == PACK_BANK


def pack_of(map_key: str) -> str:
    return ":".join(map_key.split(":")[:2])


def map_bank_constraints(references, catalogue, writes=(), dormant_maps=()) -> dict[str, MapBanks]:
    """Per map with direct references: banks that hold every named formation.

    ``catalogue`` maps bank -> iterable of formation IDs (``parse_form_bin_android``).
    """
    banks_of = defaultdict(set)
    for bank, records in catalogue.items():
        for ident in records:
            banks_of[ident].add(bank)
    all_banks = frozenset(catalogue)
    from .encounter_references import AREA
    dormant = set(dormant_maps)
    per_map, pack_bank = defaultdict(set), {}
    for ref in references:
        if ref.indirect or ref.formation is None or (ref.kind == AREA and ref.map_key in dormant):
            continue
        per_map[ref.map_key].add(ref.formation)
        pack_bank[ref.map_key] = ref.bank
    written = defaultdict(set)
    for write in writes:
        if write.value is not None:
            written[pack_of(write.map_key)].add(write.value)
    result = {}
    for key, formations in per_map.items():
        feasible = set(all_banks)
        coverage = defaultdict(int)
        for ident in formations:
            feasible &= banks_of.get(ident, set())
            for bank in banks_of.get(ident, ()):
                coverage[bank] += 1
        top = max(coverage.values(), default=0)
        result[key] = MapBanks(key, pack_bank[key], frozenset(formations), frozenset(feasible),
                               tuple(sorted(b for b, n in coverage.items() if n == top)), top,
                               frozenset(written[pack_of(key)]), key in dormant)
    return result
