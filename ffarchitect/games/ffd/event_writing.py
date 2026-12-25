"""Commands written from words: what ready-made events put together their lists from.

A list holds :class:`~.event_script.Command` and :class:`If` / :class:`Ask`; :func:`flat` puts them in a row and fills in
the destinations. The forms are the game's own, as the command palette offers them.
"""
from __future__ import annotations

from dataclasses import dataclass

from .event_script import Command

YES_FIRST, NO_FIRST = 0x0c, 0x0e               # which answer is chosen at first when a question opens


@dataclass(frozen=True)
class If:
    """Commands for when a switch is on (or off) and others for when it is not."""
    bank: int
    number: int
    on: bool
    then: tuple
    other: tuple = ()


@dataclass(frozen=True)
class Ask:
    """A question from the message ``ident``: commands for yes and for no."""
    ident: int
    yes: tuple
    no: tuple = ()


def word(value: int) -> bytes:
    return int(value).to_bytes(2, "big", signed=True)


def message(ident: int) -> Command:
    return Command(b"\0" + word(ident) + bytes.fromhex("0000007200"))


def switch(bank: int, number: int, on=True) -> Command:
    return Command(b"\x04\0" + word(bank) + word(number) + word(int(on)))


def item(ident: int, count: int = 1) -> Command:
    return Command(b"\x08\0" + word(ident) + word(count))


def gil(amount: int) -> Command:
    return Command(b"\x07\0" + int(amount).to_bytes(4, "big", signed=True))


def wait(frames: int) -> Command:
    return Command(b"\x32" + word(frames))


def fade(into_black: bool, frames: int) -> Command:
    return Command(bytes([0x2a, 0 if into_black else 1, 0, 0, 0, 0, 0xff]) + word(frames) + b"\1")


def song(number: int) -> Command:
    return Command(b"\x35\0" + word(number))


def fade_song(frames: int) -> Command:
    return Command(b"\x34\0\0" + word(frames))


def sound(number: int) -> Command:
    return Command(b"\x36\0" + word(number))


def jingle(number: int) -> Command:
    return Command(b"\x75\0" + word(number))


def walk(actor: int, steps) -> tuple[Command, ...]:
    """The actor takes the steps, and the event waits for it."""
    return Command(bytes([0x68, actor, 4, 0, len(steps), *steps])), Command(b"\x69")


def call(event: int) -> Command:
    return Command(b"\x66\1\0" + word(event) + b"\0\0")


HEAL, TITLE_SCREEN, END = (Command(bytes.fromhex(text)) for text in ("13ff", "54", "57"))


def set_values(packet: bytes, values: dict[int, int]) -> bytes:
    """``Set variables`` with other values for the variables it sets; it has to set them already."""
    changed, places = bytearray(packet), {int.from_bytes(packet[at:at + 2], "big"): at + 2
                                          for at in range(3, 3 + 6 * packet[2], 6)}
    for variable, value in values.items():
        if variable not in places:
            raise ValueError("This command does not set the variable")
        changed[places[variable]:places[variable] + 4] = int(value).to_bytes(4, "big", signed=True)
    return bytes(changed)


def _jump(block: int) -> Command:
    return Command(b"\x3f" + word(block))


def flat(parts) -> tuple[Command, ...]:
    """The commands of ``parts`` in a row, with the blocks their conditions and questions lead to."""
    found = []

    def add(parts):
        for part in parts:
            if isinstance(part, Command):
                found.append(part)
            elif isinstance(part, (If, Ask)):
                at = len(found)
                found.append(None)
                asks = isinstance(part, Ask)
                add(part.yes if asks else part.then)
                other = part.no if asks else part.other
                if other:                       # an empty second branch has no place of its own
                    skip = len(found)
                    found.append(None)
                    start = len(found)
                    add(other)
                    found[skip] = _jump(len(found))
                else:
                    start = len(found)
                if asks:
                    found[at] = Command(b"\x3b" + word(part.ident) + bytes([YES_FIRST]) + word(start))
                else:
                    found[at] = Command(bytes([0x3d, 0, 0, 1, 0, 0, 0, part.bank, 0, 0]) + word(part.number)
                                        + bytes.fromhex("080200000000000000") + bytes([int(part.on), 0, 0]) + word(start))
            else:
                add(part)
    add(parts)
    return tuple(found)
