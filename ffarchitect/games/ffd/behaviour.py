"""What a monster does in battle, as a tree: steps, and "when ... do ... otherwise ...".

A monster runs the battle script of its own number in ``bsc.dat`` (FFOracle ``docs/formats/battle_scripts.md``): one part for
its turn and up to four more for the start of the battle, being hit, being confused and falling. The game's scripts are code
with jumps. :func:`read_record` turns one into blocks without jumps, :func:`write_record` makes code of them again. Every step
and every test keeps the bytes of its instruction, so nothing is lost that this editor has no words for.

A block is a tuple of :class:`Step`, :class:`When`, :class:`Repeat` and :class:`Again`. The part ends where a step ends it (:data:`OVER`); when the last step
does not, writing adds one.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, replace

TURN, START, HIT, CONFUSED, FALLS = "turn", "start", "hit", "confused", "falls"
PARTS = (TURN, START, HIT, CONFUSED, FALLS)
HOOKS = {START: 0, HIT: 1, CONFUSED: 2, FALLS: 3}       # the four words at the start of a record
OVER = b"\xff"                                          # END_ACTION: the turn is over, the next one is waited for
IF, JUMP = 0x09, 0x01
MOST = 4000                                             # items of one script; the game's longest has 840 instructions
LONGEST = 0x7fff                                        # what a jump of two bytes reaches


@dataclass(frozen=True)
class Step:
    raw: bytes


@dataclass(frozen=True)
class When:
    """``tests`` are IF instructions without their jump; all of them have to hold."""
    tests: tuple
    then: tuple
    otherwise: tuple = ()


@dataclass(frozen=True)
class Repeat:
    """A block that :class:`Again` inside it starts once more; what runs past its last step leaves it."""
    block: tuple


@dataclass(frozen=True)
class Again:
    """Back to the start of the repeat around it; ``outer`` = so many repeats further out."""
    outer: int = 0


class Tangled(ValueError):
    """Code that blocks cannot show."""


def decode(buf: bytes, pc: int):
    from ffd.bsc.disasm import decode_instruction
    try:
        return decode_instruction(buf, pc)
    except (IndexError, struct.error):
        raise ValueError("The battle script ends in the middle of an instruction") from None


def ends(block) -> bool:
    """Whether nothing after the block can run."""
    if not block:
        return False
    last = block[-1]
    if isinstance(last, When):
        return ends(last.then) and ends(last.otherwise)
    if isinstance(last, Repeat):
        return ends(last.block)
    return isinstance(last, Again) or decode(last.raw + bytes(16), 0).flow == "end"


def tidy(block) -> tuple:
    """The same behaviour in the one shape that code is read back in: a way out after "when" needs no "otherwise", two
    tests in a row are one "when" with both, and nothing stands after an end."""
    out = []
    for item in block:
        if isinstance(item, Repeat):
            item = Repeat(tidy(item.block))
        elif isinstance(item, When):
            then, otherwise = tidy(item.then), tidy(item.otherwise)
            tests = item.tests
            while not otherwise and len(then) == 1 and isinstance(then[0], When) and not then[0].otherwise:
                tests, then = tests + then[0].tests, then[0].then
            if otherwise and ends(then):
                out.append(When(tests, then))
                out += otherwise
                if ends(out):
                    return tuple(out)
                continue
            item = When(tests, then, otherwise)
        out.append(item)
        if ends(out):
            break
    return tuple(out)


# ---- code to blocks ----------------------------------------------------------------------------
class _Reader:
    """Code that two ways lead to is shown once where they meet, and copied where blocks have no other way."""

    def __init__(self, code: bytes, start: int):
        self.code, self.count, self.repeats = code, 0, []
        self.ins, self.heads, self.back = {}, set(), set()
        self.walk(start)
        ways = {}
        for pc in self.ins:
            for to in self.next_places(pc):
                ways[to] = ways.get(to, 0) + 1
        self.meets = {pc for pc, n in ways.items() if n > 1}
        self.reached, self.costs = {}, {}
        for pc in self.order:                       # what comes after is known already
            found = {pc} & self.meets
            for to in self.next_places(pc):
                found |= self.reached.get(to, set())
            self.reached[pc] = found

    def next_places(self, pc) -> tuple:
        """Where the instruction goes on, without the ways back to a place that is already running."""
        ins = self.ins[pc]
        ways = () if ins.flow == "end" else (ins.target,) if ins.op == JUMP else (
            (ins.next_pc, ins.target) if ins.op == IF else (ins.next_pc,))
        return tuple(to for to in ways if (pc, to) not in self.back)

    def walk(self, start) -> None:
        running, self.order, work = set(), [], [(None, start, False)]
        while work:
            came, pc, leave = work.pop()
            if leave:
                running.discard(pc)
                self.order.append(pc)
            elif pc in running:
                self.heads.add(pc)
                self.back.add((came, pc))
            elif pc not in self.ins:
                if not 0 <= pc < len(self.code) or len(self.ins) > MOST:
                    raise Tangled("The script cannot be shown as blocks")
                self.ins[pc] = decode(self.code, pc)
                running.add(pc)
                work.append((came, pc, True))
                work += [(pc, to, False) for to in self.next_places(pc)]

    def tests(self, pc, stop) -> tuple:
        """([IF instructions that jump to the same place], where to go on when all hold, where otherwise)."""
        ins, found = self.ins[pc], []
        false = ins.target
        while True:
            found.append(ins.raw[:-2])
            pc = ins.next_pc
            ins = self.ins[pc]
            if pc == stop or pc in self.heads or ins.op != IF or ins.target != false:
                return found, pc, false

    def cost(self, pc, stop) -> int:
        """About how many instructions the block from ``pc`` to ``stop`` shows."""
        total = 0
        for _ in range(MOST):
            if pc == stop:
                return total
            ins = self.ins[pc]
            total += 1
            if ins.op == IF:
                _tests, true, false = self.tests(pc, stop)
                _meet, more = self.meeting(true, false, stop)
                return total + more
            ways = self.next_places(pc)
            if not ways:
                return total
            pc, = ways
        return MOST

    def meeting(self, true, false, stop) -> tuple:
        """(where the two ways of a "when" go on together, what all of that costs); the place that shows the least."""
        key = true, false, stop
        if key not in self.costs:
            self.costs[key] = min(((self.cost(true, at) + self.cost(false, at) + (0 if at in (stop, None) else self.cost(at, stop)),
                                    number, at) for number, at in enumerate([stop, *sorted(
                                        self.reached[true] & self.reached[false] - {stop})])))
        cost, _number, at = self.costs[key]
        return at, cost

    def block(self, pc: int, stop: int | None = None) -> list:
        """The items from ``pc`` until ``stop``, or until all ways have ended."""
        items = []
        while pc != stop:
            self.count += 1
            if self.count > MOST:
                raise Tangled("The script is too long to be shown as blocks")
            if pc in self.repeats:
                return items + [Again(self.repeats[::-1].index(pc))]
            ins = self.ins[pc]
            if pc in self.heads:
                self.repeats.append(pc)
                inside, on = self.item(ins, stop)
                items.append(Repeat(tuple(inside if on is None else inside + self.block(on[0], stop))))
                self.repeats.pop()
                return items
            more, on = self.item(ins, stop)
            items += more
            if on is None:
                return items
            pc, = on
        return items

    def item(self, ins, stop) -> tuple:
        """([what the instruction shows], (where to go on,) or None after an end)."""
        if ins.op == JUMP:
            return [], (ins.target,)
        if ins.op != IF:
            return [Step(ins.raw)], None if ins.flow == "end" else (ins.next_pc,)
        tests, true, false = self.tests(ins.pc, stop)
        at, _cost = self.meeting(true, false, stop)
        when = When(tuple(tests), tuple(self.block(true, at)), tuple(self.block(false, at)))
        return [when], None if at is None else (at,)


def read_record(code: bytes, record: int = 0) -> dict:
    """{part: block} of the script that starts at ``record``; a part that the monster does not have is missing."""
    parts = {TURN: record + 8}
    for part, number in HOOKS.items():
        hook, = struct.unpack_from(">h", code, record + 2 * number)
        if hook >= 0:
            parts[part] = record + 2 * number + hook
    return {part: tidy(_Reader(code, pc).block(pc)) for part, pc in parts.items()}


# ---- blocks to code ------------------------------------------------------------------------------
def _write(block, out: bytearray, repeats=()) -> None:
    for item in block:
        if isinstance(item, Step):
            out += item.raw
            continue
        if isinstance(item, Repeat):
            _write(item.block, out, (*repeats, len(out)))
            continue
        if isinstance(item, Again):
            if item.outer >= len(repeats):
                raise ValueError("\"Once more\" stands outside a repeat")
            out += bytes([JUMP]) + _far(repeats[-1 - item.outer] - len(out) - 1)
            continue
        jumps = []
        for test in item.tests:
            out += test
            jumps.append(len(out))
            out += b"\0\0"
        _write(item.then, out, repeats)
        if item.otherwise:
            if not ends(item.then):
                out += bytes([JUMP])
                after = len(out)
                out += b"\0\0"
            else:
                after = None
            _land(out, jumps)
            _write(item.otherwise, out, repeats)
            jumps = [] if after is None else [after]
        _land(out, jumps)


def _far(distance: int) -> bytes:
    if abs(distance) > LONGEST:
        raise ValueError("The behaviour is too long for the game")
    return struct.pack(">h", distance)


def _land(out: bytearray, jumps) -> None:
    for at in jumps:
        out[at:at + 2] = _far(len(out) - at)


def closed(block) -> tuple:
    block = tidy(block)
    return block if ends(block) else (*block, Step(OVER))


def write_record(parts: dict) -> bytes:
    """The record of ``bsc.dat``: where the four other parts start, the turn, then those parts."""
    out, hooks = bytearray(8), [-1] * 4
    _write(closed(parts.get(TURN, ())), out)
    for part, number in HOOKS.items():
        if parts.get(part):
            hooks[number] = len(out) - 2 * number
            _write(closed(parts[part]), out)
    if len(out) > LONGEST:
        raise ValueError("The behaviour is too long for the game")
    struct.pack_into(">4h", out, 0, *hooks)
    return bytes(out)


# ---- the project file ------------------------------------------------------------------------
def to_json(block) -> list:
    """Steps as hexadecimal text, the others as objects."""
    found = []
    for item in block:
        if isinstance(item, Step):
            found.append(item.raw.hex())
        elif isinstance(item, Repeat):
            found.append({"repeat": to_json(item.block)})
        elif isinstance(item, Again):
            found.append({"again": item.outer})
        else:
            found.append({"when": [test.hex() for test in item.tests], "do": to_json(item.then),
                          **({"otherwise": to_json(item.otherwise)} if item.otherwise else {})})
    return found


def from_json(data, repeats: int = 0, depth: int = 0) -> tuple:
    if not isinstance(data, list) or depth > 60 or len(data) > MOST:
        raise ValueError("Invalid behaviour of a monster")
    found = []
    for item in data:
        if isinstance(item, str):
            found.append(Step(checked(_bytes(item))))
        elif isinstance(item, dict) and set(item) == {"repeat"}:
            found.append(Repeat(from_json(item["repeat"], repeats + 1, depth + 1)))
        elif isinstance(item, dict) and set(item) == {"again"} and type(item["again"]) is int and 0 <= item["again"] < repeats:
            found.append(Again(item["again"]))
        elif isinstance(item, dict) and {"when", "do"} <= set(item) <= {"when", "do", "otherwise"} and isinstance(
                item["when"], list) and item["when"]:
            found.append(When(tuple(checked(_bytes(test), True) for test in item["when"]),
                              from_json(item["do"], repeats, depth + 1), from_json(item.get("otherwise", []), repeats, depth + 1)))
        else:
            raise ValueError("Invalid behaviour of a monster")
    return tuple(found)


def _bytes(text) -> bytes:
    try:
        return bytes.fromhex(text)
    except (TypeError, ValueError):
        raise ValueError("Invalid behaviour of a monster") from None


def checked(raw: bytes, test: bool = False) -> bytes:
    """``raw`` when it is one whole step, or one whole test without its jump."""
    ins = decode(raw + bytes(16), 0) if raw else None
    if ins is None or (ins.op == IF) != test or ins.op == JUMP or ins.length - 2 * test != len(raw):
        raise ValueError("Invalid step in the behaviour of a monster")
    return raw


def parts_to_json(parts: dict) -> dict:
    return {part: to_json(parts[part]) for part in PARTS if parts.get(part)}


def parts_from_json(data) -> dict:
    if not isinstance(data, dict) or not set(data) <= set(PARTS):
        raise ValueError("Invalid behaviour of a monster")
    return {part: from_json(block) for part, block in data.items()}


# ---- walking through ----------------------------------------------------------------------------
def every(block):
    """All steps, tests and repeats of a block, in order: (item, whether it is a test)."""
    for item in block:
        if isinstance(item, When):
            yield from ((Step(test), True) for test in item.tests)
            yield from every(item.then)
            yield from every(item.otherwise)
        else:
            yield item, False
            if isinstance(item, Repeat):
                yield from every(item.block)


def exits(block) -> set:
    """How the block can come to its end: "end", "past" its last item, or a number like :class:`Again`."""
    found = set()
    for item in block:
        if isinstance(item, Again):
            return found | {item.outer}
        if isinstance(item, When):
            ways = exits(item.then) | exits(item.otherwise)
        elif isinstance(item, Repeat):
            ways = {way - 1 if type(way) is int else way for way in exits(item.block) if way != 0}
        else:
            ways = {"end" if ends((item,)) else "past"}
        found |= ways - {"past"}
        if "past" not in ways:
            return found
    return found | {"past"}


def endless(block) -> bool:
    """Whether a repeat inside can never be left, so that the battle would stand still."""
    return any(isinstance(item, Repeat) and exits(item.block) <= {0} for item, _test in every(block))


# ---- a place in a block -----------------------------------------------------------------------------
# A path is ((index, "then" | "otherwise" | "block"), ...): which item to go into, and which of its blocks.
def block_at(block, path) -> tuple:
    for index, way in path:
        block = getattr(block[index], way)
    return block


def with_block(block, path, new) -> tuple:
    """The whole block with another one at ``path``. A "when" or repeat that has nothing left to do stays."""
    if not path:
        return tuple(new)
    (index, way), *rest = path
    item = block[index]
    return (*block[:index], replace(item, **{way: with_block(getattr(item, way), rest, new)}), *block[index + 1:])


def replaced(block, path, at: int, count: int, items) -> tuple:
    """The whole block with ``items`` in the place of ``count`` items from ``at`` of the block at ``path``."""
    here = block_at(block, path)
    return with_block(block, path, (*here[:at], *items, *here[at + count:]))


def repeats_around(block, path) -> int:
    """How many repeats a place is in."""
    return sum(way == "block" for _index, way in path)
