"""A project's own behaviours of monsters in battle (:mod:`behaviour`), kept as blocks.

``Project.behaviour_edits`` is ``{"source_hash": of bsc.dat, "values": {"12": {"turn": [...], "hit": [...]}}}`` with the
number of the monster. The script file is written from them, so an own behaviour stays as its author left it.
"""
from __future__ import annotations

import hashlib
import re
import struct
from functools import lru_cache

from . import behaviour
from .records import SCRIPT_FILE

OPERATION = "battle_behaviours"
PROJECT_FORMAT = 20                 # the first one with behaviours or new battle texts
MESSAGES = {0x0c: 1, 0x0f: 1}       # instructions that name a battle text: where its number is


class BehaviourEdits:
    """Mixin of :class:`~ffarchitect.games.ffd.project.Project`."""

    def source_behaviour(self, monster: int) -> dict:
        """What the game's files say; a new monster has the behaviour of the one that it was made from."""
        from ffd.bsc.container import parse_bsc
        data = self.source_scripts_file()
        self._check_monster(monster)
        record = parse_bsc(data).record(0, monster)
        if record is None:
            raise ValueError(f"Monster {monster} has no battle script")
        return behaviour.read_record(data, record.offset)

    def _check_monster(self, monster) -> None:
        if type(monster) is not int or not 0 <= monster < self.file_records("monsters") + len(self.new_records("monsters")):
            raise ValueError(f"There is no monster {monster}")

    def behaviour(self, monster: int) -> dict:
        """{part: block}, the project's own or the game's."""
        own = self.behaviour_edits.get("values", {}).get(str(monster))
        return self.source_behaviour(monster) if own is None else behaviour.parts_from_json(own)

    def has_own_behaviour(self, monster: int) -> bool:
        return str(monster) in self.behaviour_edits.get("values", {})

    def set_behaviour(self, monster: int, parts: dict | None, expected_current=None) -> None:
        """Another behaviour, or the game's again with None."""
        self._require_writable(OPERATION)
        self._check_monster(monster)
        if expected_current is not None and self.behaviour(monster) != expected_current:
            raise ValueError("The behaviour changed since the editor opened")
        if parts is not None:
            parts = {part: tuple(parts[part]) for part in behaviour.PARTS if parts.get(part)}
            self._check_behaviour(parts)
            if parts == self.source_behaviour(monster):
                parts = None
        self._store_behaviour(monster, parts)

    def _check_behaviour(self, parts) -> None:
        behaviour.write_record(parts)
        count = None
        for block in parts.values():
            if behaviour.endless(block):
                raise ValueError("A repeat can never be left: the battle would stand still")
            for number in texts_of(block):
                count = len(self.record_texts("battle_messages")) if count is None else count
                if not 0 <= number < count:
                    raise ValueError(f"There is no battle text {number}")

    def _store_behaviour(self, monster, parts) -> None:
        values = dict(self.behaviour_edits.get("values", {}))
        if parts is None:
            values.pop(str(monster), None)
        else:
            values[str(monster)] = behaviour.parts_to_json(parts)
        self.behaviour_edits = {"source_hash": hashlib.sha256((self.source / SCRIPT_FILE).read_bytes()).hexdigest(),
                                "values": dict(sorted(values.items(), key=lambda pair: int(pair[0])))} if values else {}

    def behaviour_scripts(self) -> tuple:
        """((monster, bytes of its script), ...) of the own behaviours."""
        return tuple((int(monster), behaviour.write_record(behaviour.parts_from_json(parts)))
                     for monster, parts in self.behaviour_edits.get("values", {}).items())

    def battle_texts_used(self) -> set:
        """Numbers of the battle texts in the project's own behaviours."""
        return {number for parts in self.behaviour_edits.get("values", {}).values()
                for block in behaviour.parts_from_json(parts).values() for number in texts_of(block)}

    def load_behaviour_edits(self, edits, version: int) -> None:
        """After the new records and the texts."""
        if not isinstance(edits, dict) or edits and (version < PROJECT_FORMAT or set(edits) != {"source_hash", "values"}
                                                     or not isinstance(edits["values"], dict)):
            raise ValueError("Invalid behaviours of monsters")
        if not edits:
            return
        path = self.source / SCRIPT_FILE
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != edits["source_hash"]:
            raise ValueError(f"Source battle scripts changed: {SCRIPT_FILE}")
        for monster, parts in edits["values"].items():
            if not isinstance(monster, str) or not re.fullmatch(r"0|[1-9]\d{0,3}", monster):
                raise ValueError("Invalid behaviours of monsters")
            self.set_behaviour(int(monster), behaviour.parts_from_json(parts))


ACTIONS = {0: "commands", 1: "magic", 2: "items"}
FIGHTERS = {1: "characters", 2: "monsters"}


def instruction_uses(ins) -> tuple:
    """((target as in :mod:`usages`, what it does with it), ...) of an instruction."""
    args, found = ins.args, ()
    if ins.op == 0x64:
        found = (((ACTIONS.get(args["type"]), args["id"]), "uses it in battle"),)
    elif ins.op == 0x65:
        found = tuple(((ACTIONS.get(kind), ident), "uses it in battle") for _weight, kind, ident in args["choices"])
    elif ins.op == 0x6e and "magic" in args:
        found = ((("magic", args["magic"]), "uses it in battle"),)
    elif ins.name == "IF_HIT_BY":
        found = ((("commands" if args["kind"] == 0 else "magic", args["id"]), "is watching for it in battle"),)
    elif (ins.name == "IF_EXISTS" or ins.op == 0x0b) and not args["indirect"]:
        found = (((FIGHTERS.get(args["kind"]), args["id"]), "looks for it in battle"),)
    elif ins.op == 0x03:
        found = ((("song", args["bgm"]), "plays it in battle"),)
    elif ins.op == 0x05:
        found = ((("sound", args["se"]), "plays it in battle"),)
    return tuple((target, role) for target, role in found if target[0] is not None)


@lru_cache(maxsize=4)
def script_uses(data: bytes) -> tuple:
    """((bank, script, target, role), ...) of the battle scripts in ``bsc.dat``. In bank 0 the scripts below 1000 are those
    of the monsters with these numbers, the others belong to battles; bank 1 is how spells and abilities look and work."""
    from ffd.bsc import disassemble_script, parse_bsc
    file, found = parse_bsc(data), {}
    for bank, records in file.records.items():
        for script in range(len(records)):
            if file.is_empty_slot(bank, script):
                continue
            try:
                instructions = disassemble_script(file, bank, script)[2].values()
            except (IndexError, struct.error):            # not one of the game's: nothing is known about it
                continue
            for ins in instructions:
                for target, role in instruction_uses(ins):
                    found.setdefault((bank, script, target, role))
    return tuple(found)


def texts_of(block) -> list[int]:
    return [int.from_bytes(item.raw[1:3], "big", signed=True) for item, test in behaviour.every(block)
            if not test and isinstance(item, behaviour.Step) and item.raw[0] in MESSAGES]
