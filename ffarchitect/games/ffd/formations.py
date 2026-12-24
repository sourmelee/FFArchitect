"""Battle formations (``form.bin``) as values, and a project's changes to them.

File (FFOracle ``ffd/formats/form_bin.py``, ``BattleClass::LoadFormation``; ARM-verified for all 1,887
retail records): u32 LE number of banks, u32 LE section offset per bank, u32 LE size of the file; a section
is a table of BE u16 record offsets by formation number (0 = none) and then the records, without gaps:

    u8 auto-battle starts off · s16 battle script (0 = none) · u8 members
    member:  s16 monster · s16 x · s16 y · u8 flags
    u8 party entries, each u8 slot · u8 character · s16 script      (none in the retail file)

The writer takes the file apart and puts it together again, so it only works on a file that comes out
of that byte-identical (:func:`split`); the retail file does. A change that keeps the number of members
keeps every offset. Another number of members, or a new battle, changes the size of the file; such a
project is for FFSeraph (``Project.structural_changes``).
"""
from __future__ import annotations

import hashlib
import re
import struct
from dataclasses import dataclass, replace

FILE = "form.bin"
BANKS = 16
HEADER = 4 + 4 * (BANKS + 1)
MAX_MEMBERS = 8                   # LoadFormation keeps the first 8
OPERATION = "formation_records"


@dataclass(frozen=True)
class Member:
    monster: int
    x: int
    y: int
    flags: int = 0


@dataclass(frozen=True)
class Formation:
    members: tuple[Member, ...]
    script: int = 0
    auto_off: int = 0
    entries: bytes = b""          # party entries as stored, 4 bytes each

    def encode(self) -> bytes:
        return (struct.pack(">BhB", self.auto_off, self.script, len(self.members))
                + b"".join(struct.pack(">hhhB", m.monster, m.x, m.y, m.flags) for m in self.members)
                + bytes([len(self.entries) // 4]) + self.entries)

    @classmethod
    def decode(cls, raw: bytes) -> "Formation":
        """One record that fills ``raw`` exactly."""
        if len(raw) < 5:
            raise ValueError("Truncated formation record")
        auto_off, script, count = struct.unpack_from(">BhB", raw)
        at = 4 + 7 * count
        if at >= len(raw) or len(raw) != at + 1 + 4 * raw[at]:
            raise ValueError("Formation record does not end where the next one starts")
        members = tuple(Member(*struct.unpack_from(">hhhB", raw, 4 + 7 * i)) for i in range(count))
        return cls(members, script, auto_off, raw[at + 1:])

    def to_json(self) -> dict:
        return {"members": [[m.monster, m.x, m.y, m.flags] for m in self.members], "script": self.script,
                "auto_off": self.auto_off, "entries": self.entries.hex()}

    @classmethod
    def from_json(cls, data) -> "Formation":
        if (not isinstance(data, dict) or set(data) != {"members", "script", "auto_off", "entries"}
                or not isinstance(data["members"], list) or not isinstance(data["entries"], str)
                or not re.fullmatch(r"(?:[0-9a-f]{8})*", data["entries"])
                or any(not isinstance(m, list) or len(m) != 4 or any(type(v) is not int for v in m)
                       for m in data["members"])
                or type(data["script"]) is not int or type(data["auto_off"]) is not int):
            raise ValueError("Invalid formation in the project")
        return cls(tuple(Member(*m) for m in data["members"]), data["script"], data["auto_off"],
                   bytes.fromhex(data["entries"]))


@dataclass(frozen=True)
class Bank:
    size: int                     # entries of the offset table
    order: tuple[int, ...]        # formation numbers in the order of their records
    records: dict                 # number -> Formation


def split(raw: bytes) -> list[Bank]:
    """The banks of a ``form.bin``; ValueError unless :func:`join` gives the same bytes back."""
    if len(raw) < HEADER or struct.unpack_from("<I", raw)[0] != BANKS:
        raise ValueError("Unsupported formation file")
    starts = struct.unpack_from(f"<{BANKS + 1}I", raw, 4)
    banks = []
    for start, end in zip(starts, starts[1:]):
        section = raw[start:end]
        if not HEADER <= start < end <= len(raw) or len(section) < 2:
            raise ValueError("Unsupported formation bank table")
        size, first = 0, len(section)
        offsets = []
        while 2 * size < first:
            offset = struct.unpack_from(">H", section, 2 * size)[0]
            offsets.append(offset)
            size += 1
            if offset:
                first = min(first, offset)
        order = tuple(sorted((ident for ident, offset in enumerate(offsets) if offset), key=offsets.__getitem__))
        records = {}
        for ident, following in zip(order, (*order[1:], None)):
            limit = offsets[following] if following is not None else len(section)
            records[ident] = Formation.decode(section[offsets[ident]:limit])
        banks.append(Bank(size, order, records))
    if join(banks) != raw:
        raise ValueError("The formation file has data between its records; it can only be read")
    return banks


def join(banks) -> bytes:
    header, body = struct.pack("<I", BANKS), b""
    for bank in banks:
        table, records = [0] * bank.size, b""
        for ident in bank.order:
            table[ident] = 2 * bank.size + len(records)
            records += bank.records[ident].encode()
        if table and max(table) > 0xffff:
            raise ValueError("This chapter's battles no longer fit in the formation file")
        header += struct.pack("<I", HEADER + len(body))
        body += struct.pack(f">{bank.size}H", *table) + records
    return header + struct.pack("<I", HEADER + len(body)) + body


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


class FormationEdits:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`.

    ``formation_edits`` is empty or {"form.bin": {"source_hash": ..., "values": {"bank:number": record}}}.
    """

    def _source_formations(self):
        """(sha256, banks) of the source file, read again only when it changed."""
        raw = (self.source / FILE).read_bytes()
        found = _digest(raw)
        if getattr(self, "_formations_read", (None,))[0] != found:
            self._formations_read = found, split(raw)
        return self._formations_read

    def _formation_values(self, found):
        edit = self.formation_edits.get(FILE)
        if edit and edit["source_hash"] != found:
            raise ValueError("The source formation file changed since it was edited")
        return edit["values"] if edit else {}

    def formations(self) -> dict:
        """{bank: {number: Formation}} with the project's changes."""
        found, banks = self._source_formations()
        result = {number: dict(bank.records) for number, bank in enumerate(banks)}
        for address, data in self._formation_values(found).items():
            bank, ident = map(int, address.split(":"))
            result[bank][ident] = Formation.from_json(data)
        return result

    def formations_of_source(self) -> dict:
        return {number: bank.records for number, bank in enumerate(self._source_formations()[1])}

    def formation(self, bank: int, ident: int) -> Formation | None:
        return self.formations().get(bank, {}).get(ident)

    def is_new_formation(self, bank: int, ident: int) -> bool:
        """Made in this project: the source has no battle with this number."""
        return ident not in self._source_formations()[1][bank].records

    def free_formation(self, bank: int) -> int:
        """The number of the next new battle: the first one after every battle of the chapter."""
        size = self._source_formations()[1][bank].size
        used = set(self.formations()[bank])
        for ident in (*range(max(used, default=0) + 1, size), *range(1, size)):
            if ident not in used:
                return ident
        raise ValueError("This chapter has no free battle number")

    def _check_formation(self, bank, ident, new: Formation, old: Formation | None):
        from .database_fields import record_offsets
        if not 0 <= ident < self._source_formations()[1][bank].size:
            raise ValueError("The formation file has no place for this battle number")
        if not 1 <= len(new.members) <= max(MAX_MEMBERS, len(old.members) if old else 0):
            raise ValueError(f"A battle has 1 to {MAX_MEMBERS} monsters")
        if new.entries != (old.entries if old else b""):
            raise ValueError("Party entries cannot be changed")
        if new.auto_off != (old.auto_off if old else None) and new.auto_off not in (0, 1):
            raise ValueError("Auto-battle is off or on")
        if type(new.script) is not int or not -32768 <= new.script <= 32767:
            raise ValueError("Invalid battle script number")
        monsters = set(record_offsets(self.effective_database_file("boot_data.dat"), "monsters"))
        kept = {(m.monster, m.flags) for m in old.members} if old else set()
        for member in new.members:
            if any(type(v) is not int or not -32768 <= v <= 32767 for v in (member.x, member.y)):
                raise ValueError("Positions are whole numbers from -32768 to 32767")
            if (member.monster, member.flags) in kept:
                continue
            if member.monster not in monsters or member.monster == 0:
                raise ValueError(f"There is no monster {member.monster}")
            if member.flags not in (0, 1) and member.flags not in {flags for _monster, flags in kept}:
                raise ValueError("Unsupported member flags")

    def set_formation(self, bank: int, ident: int, new: Formation | None, expected_current=...) -> None:
        """Change or add a battle; None takes back a battle made in this project."""
        self._require_writable(OPERATION)
        if type(bank) is not int or type(ident) is not int or not 0 <= bank < BANKS:
            raise ValueError("Invalid battle number")
        found, banks = self._source_formations()
        original = banks[bank].records.get(ident)
        current = self.formation(bank, ident)
        if expected_current is not ... and current != expected_current:
            raise ValueError("The battle changed since it was opened")
        if new is None and original is not None:
            raise ValueError("Battles of the game cannot be deleted; events and maps refer to their numbers")
        if new is None and (used := self.maps_with_formation(bank, ident)):
            raise ValueError(f"Map {used[0]} still uses this battle; choose another one there first")
        if new is not None:
            self._check_formation(bank, ident, new, original if original is not None else current)
        values = dict(self._formation_values(found))
        if new == original:
            values.pop(f"{bank}:{ident}", None)
        else:
            values[f"{bank}:{ident}"] = new.to_json()
        self._store_formations(found, values)

    def maps_with_formation(self, bank: int, ident: int) -> list[str]:
        """Changed maps whose encounter areas or events name a battle; only they can name a new one."""
        from .encounter_references import area_references, command_references
        from .event_ir import decode_event_map
        found = []
        for key in self.edits:
            if self.maps[key].group != bank:
                continue
            m = self.map(key)
            uses = (*area_references(key, bank, self.encounter_info(m)),
                    *command_references(key, bank, decode_event_map(self.effective_events(m))))
            if any(use.bank == bank and use.formation == ident for use in uses):
                found.append(key)
        return found

    def _store_formations(self, found, values):
        before = self.formation_edits
        self.formation_edits = {FILE: {"source_hash": found, "values": values}} if values else {}
        try:
            self.effective_formation_file()
        except ValueError:
            self.formation_edits = before
            raise

    def effective_formation_file(self) -> bytes:
        """The whole file with the project's changes, read back and compared."""
        if not self.formation_edits:
            return (self.source / FILE).read_bytes()
        found, banks = self._source_formations()
        wanted = self.formations()
        changed = []
        for number, bank in enumerate(banks):
            added = tuple(sorted(set(wanted[number]) - set(bank.records)))
            changed.append(replace(bank, order=bank.order + added, records=wanted[number]))
        raw = join(changed)
        if [bank.records for bank in split(raw)] != [wanted[number] for number in range(BANKS)]:
            raise ValueError("The formation file could not be verified")
        return raw

    def load_formation_edits(self, edits, version) -> None:
        self._require_writable()
        if not isinstance(edits, dict) or set(edits) - {FILE} or version < 12 and edits:
            raise ValueError("Invalid formation edits")
        if not edits:
            return
        self._require_writable(OPERATION)
        edit = edits[FILE]
        if not isinstance(edit, dict) or not isinstance(edit.get("values"), dict):
            raise ValueError("Invalid formation edits")
        if edit.get("source_hash") != self._source_formations()[0]:
            raise ValueError("The source formation file changed")
        for address, data in edit["values"].items():
            if not isinstance(address, str) or not re.fullmatch(r"\d{1,2}:\d{1,4}", address):
                raise ValueError(f"Invalid battle number {address}")
            self.set_formation(*map(int, address.split(":")), Formation.from_json(data))
