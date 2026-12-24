"""The command list of one event as something that can grow: insert, delete, move and copy with every jump kept.

FFD's commands name each other by number, so a list is taken apart into commands and *marks*: a mark is the
place a jump, If, yes / no or choice of the event (or a call from another event) leads to. Marks stay between
the same commands while the list changes, and :meth:`Script.commands` turns them back into numbers.

At one place marks come in this order: the ends of inner structures, the ends of the ones around them, then
plain destinations, then the command. That is also the order of the event window's rows, so inserting at a row
means what it looks like: at the empty row of an If the new command belongs to the If, below its End it does not,
and a jump to a command also runs what is inserted directly before that command.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from .command_list import ELSE, END, IF, NO, YES_NO, folded_branches, plain_jump
from .event_references import event_call, local_branch_references

MAX_COMMANDS = 32767                   # destinations are signed words


def structure_ends(packets) -> set[tuple[int, int]]:
    """(source, destination) of the branches that lead to the end of a structure they belong to, and of jumps to the
    command after them. Such a jump does nothing (it closes a body before an empty Else, for example) and goes on
    doing nothing. The exception is a last command outside every structure: it ends the event."""
    ends, count = folded_branches(packets), len(packets)
    ending = {target for _source, target in ends}
    return ends | {(index, index + 1) for index, packet in enumerate(packets)
                   if plain_jump(packet) == index + 1 and (index + 1 < count or count in ending)}


@dataclass(frozen=True)
class Command:
    """One command; ``origin`` is the command of the game's files that it comes from, or whose place it took
    (``map:event:block``)."""
    packet: bytes
    origin: str | None = None


@dataclass(eq=False)
class Mark:
    """A destination: of ``owner``'s operand at ``offset``, or of a call ``owner = (event, block)``."""
    owner: object
    offset: int
    end: bool = False                  # the end of a structure, not a jump of its own


@dataclass(eq=False)
class Block:
    command: Command


@dataclass(frozen=True)
class Fragment:
    """Commands on the clipboard: ``marks`` = (command, operand offset, destination 0..n or None: outside, end)."""
    commands: tuple[Command, ...]
    marks: tuple[tuple, ...]

    @property
    def leads_outside(self) -> bool:
        return any(destination is None for _index, _offset, destination, _end in self.marks)


@dataclass(frozen=True)
class Slot:
    """Where to insert: before command ``before``; at the end of the structure of command ``inside``; or, with
    neither, after the last command."""
    before: int | None = None
    inside: int | None = None


def fragment(commands) -> Fragment:
    """Commands that only lead to each other, for example a new If with its Else."""
    commands = tuple(commands)
    ends = structure_ends([command.packet for command in commands])
    return Fragment(commands, tuple(
        (index, ref.operand_offset, ref.destination_block, (index, ref.destination_block) in ends)
        for index, command in enumerate(commands) for ref in local_branch_references(command.packet)))


class Script:
    def __init__(self, commands, calls=(), ident=None):
        """``calls`` = (caller, block) for calls that start at a command other than the first; ``ident`` = the
        event's own ID, for calls to itself."""
        commands = list(commands)
        blocks = [Block(command) for command in commands]
        count = len(blocks)
        ends = structure_ends([command.packet for command in commands])
        places = [([], []) for _ in range(count + 1)]              # (ends, plain destinations)
        for index, command in enumerate(commands):
            for ref in local_branch_references(command.packet):
                if not 0 <= ref.destination_block <= count:
                    raise ValueError(f"Block {index} leads to block {ref.destination_block}, which does not exist")
                end = (index, ref.destination_block) in ends
                places[ref.destination_block][0 if end else 1].append((index, Mark(blocks[index], ref.operand_offset, end)))
            call = event_call(command.packet)
            if (ident is not None and call is not None and not call.event.indirect and call.event.value == ident
                    and not call.start_block.indirect and 0 < call.start_block.value <= count):
                places[call.start_block.value][1].append((index, Mark(blocks[index], call.start_block.operand_offset)))
        for caller, block in calls:
            if 0 <= block <= count:
                places[block][1].append((count, Mark(caller, 0)))
        self.tokens = []
        for number, (inner, plain) in enumerate(places):
            self.tokens += [mark for _index, mark in sorted(inner, key=lambda item: -item[0])]     # inner ones first
            self.tokens += [mark for _index, mark in plain]
            if number < count:
                self.tokens.append(blocks[number])

    # ---- reading --------------------------------------------------------------
    def blocks(self) -> list[Block]:
        return [token for token in self.tokens if isinstance(token, Block)]

    def _numbers(self) -> dict:
        """{mark: number of the command it stands before}."""
        found, number = {}, 0
        for token in self.tokens:
            if isinstance(token, Block):
                number += 1
            else:
                found[token] = number
        return found

    def commands(self) -> list[Command]:
        """The commands with their destinations as numbers."""
        blocks = self.blocks()
        if len(blocks) > MAX_COMMANDS:
            raise ValueError("An event cannot have more commands")
        packets = {block: bytearray(block.command.packet) for block in blocks}
        for mark, number in self._numbers().items():
            if isinstance(mark.owner, Block):
                packets[mark.owner][mark.offset:mark.offset + 2] = number.to_bytes(2, "big", signed=True)
        return [replace(block.command, packet=bytes(packets[block])) for block in blocks]

    def calls(self) -> dict:
        """{caller: starting command} of the calls it was made with."""
        return {mark.owner: number for mark, number in self._numbers().items() if not isinstance(mark.owner, Block)}

    # ---- changing -------------------------------------------------------------
    def _at(self, slot: Slot) -> int:
        """Index in the tokens for new commands."""
        blocks = self.blocks()
        if slot.before is not None:
            return self.tokens.index(blocks[slot.before])
        if slot.inside is not None:
            found = [i for i, token in enumerate(self.tokens) if isinstance(token, Mark) and token.end
                     and token.owner is blocks[slot.inside]]
            if len(found) != 1:
                raise ValueError("This command has no End")
            return found[0]
        # After everything, but a jump past the last command still ends the event.
        last = max((i for i, token in enumerate(self.tokens) if isinstance(token, Block) or token.end), default=-1)
        return last + 1

    def insert(self, slot: Slot, what: Fragment) -> int:
        """Put ``what`` in; returns the number of its first command. Jumps out of it go on after it."""
        at = self._at(slot)
        blocks = [Block(command) for command in what.commands]
        places = [([], []) for _ in range(len(blocks) + 1)]
        for index, offset, destination, end in what.marks:
            destination = len(blocks) if destination is None else destination
            places[destination][0 if end else 1].append((index, Mark(blocks[index], offset, end)))
        new = []
        for number, (inner, plain) in enumerate(places):
            new += [mark for _index, mark in sorted(inner, key=lambda item: -item[0])] + [mark for _index, mark in plain]
            if number < len(blocks):
                new.append(blocks[number])
        self.tokens[at:at] = new
        return self.blocks().index(blocks[0]) if blocks else 0

    def insert_command(self, slot: Slot, command: Command) -> int:
        """Put one command in whose destinations are commands of the list as it is now."""
        old, block = self.blocks(), Block(command)
        self.tokens.insert(self._at(slot), block)
        for ref in local_branch_references(command.packet):
            if not 0 <= ref.destination_block <= len(old):
                raise ValueError(f"There is no block {ref.destination_block}")
            at = self.tokens.index(old[ref.destination_block]) if ref.destination_block < len(old) else len(self.tokens)
            self.tokens.insert(at, Mark(block, ref.operand_offset))
        return self.blocks().index(block)

    def replace(self, index: int, command: Command) -> None:
        """Another command in place of one, also of another size."""
        old = self.blocks()[index]
        self.insert_command(Slot(before=index), command)
        self._remove([old])

    def _remove(self, blocks) -> None:
        gone = set(blocks)
        self.tokens = [token for token in self.tokens if token not in gone
                       and not (isinstance(token, Mark) and token.owner in gone)]

    def delete(self, first: int, end: int) -> None:
        """Commands ``first`` to before ``end`` go; what led to them goes on with the command after them."""
        self._remove(self.blocks()[first:end])

    def copy(self, first: int, end: int) -> Fragment:
        blocks = self.blocks()[first:end]
        numbers, marks = self._numbers(), []
        for index, block in enumerate(blocks):
            for token in self.tokens:
                if isinstance(token, Mark) and token.owner is block:
                    number = numbers[token] - first
                    inside = 0 <= number < len(blocks) or number == len(blocks) and token.end
                    marks.append((index, token.offset, number if inside else None, token.end))
        return Fragment(tuple(self.commands()[first:end]), tuple(marks))

    def move(self, first: int, end: int, slot: Slot) -> int:
        """Move commands; jumps to them follow them. Returns the new number of the first one."""
        blocks = self.blocks()
        moving = blocks[first:end]
        start, numbers = set(moving), self._numbers()
        if slot.before is not None and first <= slot.before < end or slot.inside is not None and first <= slot.inside < end:
            raise ValueError("Commands cannot be moved into themselves")
        def follows(token):
            if isinstance(token, Block):
                return token in start
            inside = first <= numbers[token] < end
            return token.owner in start if token.end else inside
        taken = [token for token in self.tokens if follows(token)]
        marker = Mark(None, 0)
        self.tokens.insert(self._at(slot), marker)
        self.tokens = [token for token in self.tokens if not any(token is other for other in taken)]
        at = next(i for i, token in enumerate(self.tokens) if token is marker)
        self.tokens[at:at + 1] = taken
        return self.blocks().index(moving[0])


def slot_of(rows, index: int, count: int) -> Slot:
    """Where a command goes that is inserted at row ``index`` of ``structure(..., slots=True)``."""
    row = rows[index]
    if row.kind == END or row.block is None and row.closes is None:   # the place of the next row
        return slot_of(rows, index + 1, count)
    if row.closes is not None:
        return Slot(inside=row.closes)
    return Slot(before=row.block) if row.block is not None and row.block < count else Slot()


def whole(rows, first: int, end: int) -> bool:
    """True when commands ``first`` to before ``end`` cut no structure in two."""
    for row in rows:
        if row.kind not in (IF, YES_NO) or row.end <= first or end <= row.block or first <= row.block and row.end <= end:
            continue
        second = next((other for other in rows if other.kind in (ELSE, NO) and other.end == row.end
                       and row.block < (other.block or 0) and other.depth == row.depth), None)
        parts = [(row.block + 1, row.end)] if second is None else [(row.block + 1, second.block), (second.block + 1, row.end)]
        if not any(low <= first and end <= high for low, high in parts):
            return False
    return True


def jumps_into(packets, first: int, end: int, calls=()) -> list[str]:
    """What from outside leads to one of these commands, in words; the ends of structures do not count."""
    ends, found = structure_ends(packets), []
    for index, packet in enumerate(packets):
        if first <= index < end:
            continue
        for ref in local_branch_references(packet):
            if first <= ref.destination_block < end and (index, ref.destination_block) not in ends:
                found.append(f"Block {index} leads to block {ref.destination_block}")
    found += [f"Event {caller} calls this one from block {block}" for caller, block in calls if first <= block < end]
    return found
