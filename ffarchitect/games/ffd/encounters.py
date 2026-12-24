"""Random encounters of a map: the rate and the areas at the end of the map header.

``FieldClass::LoadMapInfo`` / ``LoadEncountData`` (FFOracle ``docs/formats/maps.md``, ARM-verified on every
retail header): byte 24 of a map chunk is the encounter rate; the header ends with u8 number of areas and
7 bytes each, s16 BE formation · u8 weight · u8 x · u8 y · u8 width · u8 height. The event section follows
at once, and the chunk's first word is its place.

Common event 262 uses them (``docs/formats/battles.md``, "Random-encounter roll"): after five steps each
step starts a battle with a chance of rate / 255, which doubles with every step once 255 / rate steps have
passed; the battle is drawn from the areas that hold the player, by weight.

A change of the values is written in place. Another number of areas makes the map longer or shorter, and
with it the map pack and its index; such a project is for FFSeraph (``Project.structural_changes``).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

RATE_AT = 24                      # in the chunk
AREA_SIZE = 7
MAX_AREAS = 116                   # the most that a map of the game has
OPERATION = "encounter_areas"


@dataclass(frozen=True)
class Area:
    formation: int
    weight: int
    x: int
    y: int
    w: int
    h: int

    def encode(self) -> bytes:
        return struct.pack(">h5B", self.formation, self.weight, self.x, self.y, self.w, self.h)

    def holds(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + max(1, self.w) and self.y <= y < self.y + max(1, self.h)


@dataclass(frozen=True)
class Encounters:
    rate: int
    areas: tuple[Area, ...]

    def to_json(self) -> dict:
        return {"rate": self.rate, "areas": [[a.formation, a.weight, a.x, a.y, a.w, a.h] for a in self.areas]}

    @classmethod
    def from_json(cls, data) -> "Encounters":
        if (not isinstance(data, dict) or set(data) != {"rate", "areas"} or type(data["rate"]) is not int
                or not isinstance(data["areas"], list)
                or any(not isinstance(a, list) or len(a) != 6 or any(type(v) is not int for v in a)
                       for a in data["areas"])):
            raise ValueError("Invalid encounters in the project")
        return cls(data["rate"], tuple(Area(*a) for a in data["areas"]))

    def drawn_at(self, x: int, y: int) -> dict:
        """{area index: chance} of the battle that an encounter on this tile starts."""
        here = {i: a.weight for i, a in enumerate(self.areas) if a.holds(x, y)}
        total = sum(here.values())
        return {i: weight / total for i, weight in here.items()} if total else dict.fromkeys(here, 0.0)


def table_offset(m) -> int:
    """Where the number of areas stands in the chunk of ``m``; ValueError when the header ends elsewhere."""
    events = int.from_bytes(m.raw[:4], "big") + 4
    at = events - 1 - AREA_SIZE * len(m.info["encount_areas"])
    cells = m.info["w"] * m.info["h"]
    planes = sum(cells * (2 + bool(a) + bool(b)) for tiles, a, b in m.info["layer_flags"] if tiles)
    # after the planes: default place 6, two tilesets 4, far layer 3, background 7, overhead 1, three switches
    if at != 26 + 7 * m.info["n_layers"] + planes + 24 or m.raw[at] != len(m.info["encount_areas"]):
        raise ValueError("The encounter areas of this map are not where they are expected")
    return at


def source_encounters(m) -> Encounters:
    areas = m.info["encount_areas"]
    at = table_offset(m) + 1
    return Encounters(m.raw[RATE_AT], tuple(Area(*struct.unpack_from(">h5B", m.raw, at + AREA_SIZE * i))
                                            for i in range(len(areas))))


def with_areas(chunk: bytes, at: int, count: int, areas) -> bytes:
    """``chunk`` with another list of areas; everything after it moves."""
    events = int.from_bytes(chunk[:4], "big")
    end = at + 1 + AREA_SIZE * count
    if events + 4 != end:
        raise ValueError("The event section does not follow the encounter areas")
    encoded = bytes([len(areas)]) + b"".join(area.encode() for area in areas)
    return ((events + AREA_SIZE * (len(areas) - count)).to_bytes(4, "big") + chunk[4:at] + encoded + chunk[end:])


def average_steps(rate: int) -> float | None:
    """Expected number of steps to a battle (common event 262), or None when none can start."""
    if not 0 < rate <= 255:
        return None
    left, expected = 1.0, 0.0
    for step in range(1, 1000):
        chance = 0.0
        if step > 5:
            chance = min(1.0, rate * 2 ** min(max(step - 255 // rate, 0), 8) / 255)
        expected += left
        left *= 1 - chance
        if left < 1e-9:
            break
    return expected


class EncounterEdits:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`; a map edit's ``encounters`` is None or JSON."""

    def encounters(self, m) -> Encounters:
        """Rate and areas of an opened map with the project's changes."""
        stored = self._checked_edit(m)["encounters"]
        return Encounters.from_json(stored) if stored else source_encounters(m)

    def encounter_info(self, m) -> dict:
        """``m.info`` with the changed rate and areas, for readers of FFOracle's map header."""
        if not (self.edits.get(m.ref.key) or {}).get("encounters"):
            return m.info
        now = self.encounters(m)
        return {**m.info, "encount_ratio": now.rate, "encount_areas": [
            {"set_id": a.formation & 0xffff, "rate": a.weight, "x": a.x, "y": a.y, "w": a.w, "h": a.h} for a in now.areas]}

    def set_encounters(self, key: str, new: Encounters, expected_hash=None, expected_current=None) -> None:
        self._require_writable(OPERATION)
        from .project import digest
        m = self.map(key)
        if expected_hash is not None and digest(m.source) != expected_hash:
            raise ValueError("Source map changed since it was opened; select it again")
        original = source_encounters(m)
        if expected_current is not None and self.encounters(m) != expected_current:
            raise ValueError("The encounters changed since the map was opened")
        check_encounters(new, original, m.info["w"], m.info["h"])
        edit = self._checked_edit(m)
        self._store_edit(key, {**edit, "encounters": None if new == original else new.to_json()})


def check_encounters(new: Encounters, original: Encounters, width: int, height: int) -> None:
    if type(new.rate) is not int or not 0 <= new.rate <= 255:
        raise ValueError("The encounter rate is 0 to 255")
    if len(new.areas) > max(MAX_AREAS, len(original.areas)):
        raise ValueError(f"A map can have at most {MAX_AREAS} encounter areas")
    kept = set(original.areas)
    for number, area in enumerate(new.areas, 1):
        if area in kept:
            continue
        if not 0 <= area.formation <= 32767:
            raise ValueError(f"Area {number}: choose a battle")
        if not 0 <= area.weight <= 255:
            raise ValueError(f"Area {number}: the weight is 0 to 255")
        if not (0 <= area.x <= 255 and 0 <= area.y <= 255 and 1 <= area.w <= 255 and 1 <= area.h <= 255
                and area.x + area.w <= width and area.y + area.h <= height):
            raise ValueError(f"Area {number} must lie inside the map ({width} × {height} tiles)")
