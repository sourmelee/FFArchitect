"""RPG Maker-style structured listing of one event's commands (display only).

Structure is recovered from the verified branch semantics in FFOracle
``formats/events.md`` (HIGH): blocks run in order unless a command branches;
``0x3d`` ScriptIf jumps to its target block when the condition FAILS;
``0x3b`` yes/no continues with the next block on Yes and jumps on No (and
cancel); ``0x3f`` jumps; ``0x40`` jumps to a random listed block; ``0x3c``
jumps to the block of the chosen value and continues with the next block on
cancel; a destination equal to the block count ends the script.

Only two patterns are folded into nested rows, and only when every target lies
forward inside the enclosing range:

* ``If`` (or yes/no) at ``i`` with target ``t``: the body is ``i+1 .. t-1``.
* If block ``t-1`` is a plain forward Jump to ``e > t`` (and ``e`` stays in the
  enclosing range), ``i+1 .. t-2`` is the true / Yes body, ``t .. e-1`` the
  Else / No body, and the Jump itself is shown as the structure's end.

Every other branch is listed as a jump with a label row at its destination.
The listing never changes or reinterprets bytes; each packet appears exactly once.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby

from .annotations import ASSET_TABLES
from .command_palette import PLAYER_EVENT_ID
from .command_words import change_words, condition_words, nameless, record
from .event_commands import WALK, category, command_fields, name
from .event_references import local_branch_references
from .usages import work_constants

# Row kinds: command rows carry a block index; structural rows do not
# except ``else`` (whose block is the folded Jump) and ``label``/``end-script``.
COMMAND, IF, YES_NO, ELSE, NO, END, LABEL, CASE, TAIL = (
    "command", "if", "yes-no", "else", "no", "end", "label", "case", "end-script")


STEPS = dict(WALK)


@dataclass(frozen=True)
class Row:
    depth: int
    kind: str
    text: str
    block: int | None = None        # packet index shown by this row, if any
    category: str = ""
    # Only with ``slots``: the last block + 1 of what the row stands for, and for the empty row at the end of
    # a structure the command that closes there.
    end: int | None = None
    closes: int | None = None


def plain_jump(packet: bytes) -> int | None:
    if len(packet) == 3 and packet[0] == 0x3f:
        return int.from_bytes(packet[1:3], "big", signed=True)
    return None


def _target(packet: bytes, kind: str) -> int | None:
    refs = [ref for ref in local_branch_references(packet) if ref.kind == kind]
    return refs[0].destination_block if len(refs) == 1 else None


def operand_summary(packet: bytes, limit: int = 4, names=nameless) -> str:
    """Short ``label value`` list of the first editable operands (choices and records by name)."""
    parts = []
    for field in command_fields(packet)[:limit]:
        value = field.read(packet)
        label = dict(field.choices).get(value) if field.choices else None
        if field.reference == "events" and value == PLAYER_EVENT_ID:
            label = "the player"
        elif field.reference in ASSET_TABLES and (value > 0 or field.reference != "items"):
            label = names((field.reference, value)) or None
        parts.append(f"{field.name} {label if label is not None else value}")
    return ", ".join(parts)


def route_text(packet: bytes) -> str:
    """Op 0x68 as ``Move the player: walk down x2, face left``; '' for another command."""
    if len(packet) < 5 or packet[0] != 0x68 or len(packet) != 5 + packet[4]:
        return ""
    who = (f"the actor in variable {packet[1]}" if packet[3] & 4 else
           "the player" if packet[1] == PLAYER_EVENT_ID else f"actor {packet[1]}")
    steps = []
    for value, run in groupby(packet[5:]):
        label, count = STEPS.get(value, f"step 0x{value:02X}").lower(), len(list(run))
        steps.append(f"{label} x{count}" if count > 1 else label)
    return f"Move {who}: " + (", ".join(steps) or "no steps")


def goods_text(packet: bytes, names=nameless, limit: int = 4) -> str:
    """``Open shop: Knife, Short Sword and 3 more``; '' when nothing for sale can be read."""
    goods = [record(field.reference, field.read(packet), names) for field in command_fields(packet)
             if field.reference in ("items", "magic") and field.read(packet) > 0]
    if not goods:
        return ""
    more = f" and {len(goods) - limit} more" if len(goods) > limit else ""
    return "Open shop: " + ", ".join(goods[:limit]) + more


def command_text(packet: bytes, packets_len: int | None = None, names=nameless, known=None) -> str:
    if not packet:
        return "(empty block)"
    if packet[0] == 0x3d and (condition := condition_words(packet, names)):
        return f"If {condition}"
    if packet[0] == 0x3f and (dest := plain_jump(packet)) is not None:
        return "End event (jump past the last block)" if dest == packets_len else f"Jump to block {dest}"
    if packet[0] == 0x40:
        dests = [ref.destination_block for ref in local_branch_references(packet)]
        if dests:
            return "Jump to a random block: " + ", ".join(map(str, dests))
    if packet[0] == 0x3c:
        refs = local_branch_references(packet)
        if refs:
            return f"Choose an option ({len(refs)} choices; cancel continues)"
    if packet[0] == 0x4f and (goods := goods_text(packet, names)):
        return goods
    if words := route_text(packet) or change_words(packet, names, known):
        return words
    summary = operand_summary(packet, names=names)
    return f"{name(packet)}: {summary}" if summary else name(packet)


def folded_branches(packets) -> set[tuple[int, int]]:
    """(source block, destination) of the branches that :func:`structure` shows as nesting."""
    folded = set()
    structure(packets, folded=folded)
    return folded


def structure(packets, names=nameless, slots=False, folded=None) -> list[Row]:
    """Rows for ``packets``; every packet index appears in exactly one row. ``names``: see ``command_words``.

    ``slots`` adds an empty row at the end of every structure's body, where commands can be inserted, and the
    extent of each row. ``folded`` collects what :func:`folded_branches` returns.
    """
    packets = tuple(packets)
    count = len(packets)
    constants = work_constants(packets)
    folded = set() if folded is None else folded        # (source block, destination) explained by nesting
    rows: list[Row] = []

    def emit(depth, kind, text, block=None, end=None):
        rows.append(Row(depth, kind, text, block, category(packets[block]) if block is not None else "",
                        end if slots else None))

    def tail(depth, block, closes=None):
        if slots:
            rows.append(Row(depth, TAIL, "◆", block, closes=closes))

    def parse(lo: int, hi: int, depth: int) -> None:
        i = lo
        while i < hi:
            packet = packets[i]
            op = packet[0] if packet else None
            kind = {0x3d: "condition false", 0x3b: "no or cancel"}.get(op)
            target = _target(packet, kind) if kind else None
            if target is not None and i < target <= hi:
                is_if = op == 0x3d
                jump = plain_jump(packets[target - 1]) if target - 1 > i else None
                both = jump is not None and target < jump <= hi
                emit(depth, IF if is_if else YES_NO,
                     command_text(packet, count, names) if is_if else f"Ask yes or no: {operand_summary(packet)}", i,
                     jump if both else target)
                folded.add((i, target))
                if both:
                    folded.add((target - 1, jump))
                    if not is_if:
                        rows.append(Row(depth, CASE, ": When Yes"))
                    parse(i + 1, target - 1, depth + 1)
                    tail(depth + 1, target - 1)
                    emit(depth, ELSE if is_if else NO, ": Else" if is_if else ": When No / cancel", target - 1, jump)
                    parse(target, jump, depth + 1)
                    tail(depth + 1, jump, target - 1)
                    rows.append(Row(depth, END, ": End"))
                    i = jump
                else:
                    if not is_if:
                        rows.append(Row(depth, CASE, ": When Yes"))
                    parse(i + 1, target, depth + 1)
                    tail(depth + 1, target, i)
                    if not is_if:
                        rows.append(Row(depth, NO, ": When No / cancel (continues below)"))
                    rows.append(Row(depth, END, ": End"))
                    i = target
                continue
            emit(depth, COMMAND, "Nothing (goes on with the next block)" if plain_jump(packet) == i + 1 and
                 (depth or i + 1 < count) else
                 command_text(packet, count, names, constants[i]), i, i + 1)
            i += 1

    parse(0, count, 0)
    rows.append(Row(0, TAIL, "◆", count))

    # Label rows for destinations not explained by nesting (block count = end of script).
    labelled = sorted({ref.destination_block
                       for i, packet in enumerate(packets)
                       for ref in local_branch_references(packet)
                       if (i, ref.destination_block) not in folded and 0 <= ref.destination_block <= count
                       and not (packet[0] == 0x3f and ref.destination_block == i + 1 < count)})
    result: list[Row] = []
    pending = set(labelled)
    last = {row.block: row for row in rows if row.kind == TAIL and row.closes is None and row.block == count}
    for row in rows:
        if row.block in pending and (row.kind != TAIL or row is last.get(row.block)):
            pending.discard(row.block)
            result.append(Row(row.depth, LABEL, f"■ Block {row.block}" if row.block < count else "■ End of script",
                              row.block))
        result.append(row)
    return result


def block_rows(rows) -> dict[int, int]:
    """Row index of each packet index (labels excluded)."""
    return {row.block: index for index, row in enumerate(rows)
            if row.block is not None and row.kind not in (LABEL, TAIL)}
