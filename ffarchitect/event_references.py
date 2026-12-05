"""Verified local branch operands, without assuming complete control flow."""
from dataclasses import dataclass


@dataclass(frozen=True)
class BranchReference:
    kind: str
    operand_offset: int
    destination_block: int


@dataclass(frozen=True)
class IncomingBranch:
    source_block: int
    reference: BranchReference


@dataclass(frozen=True)
class CallOperand:
    operand_offset: int
    value: int
    indirect: bool


@dataclass(frozen=True)
class EventCall:
    event: CallOperand
    start_block: CallOperand


def event_call(packet: bytes) -> EventCall | None:
    """Decode call operands without resolving dynamic values or event IDs."""
    if len(packet) != 7 or packet[0] != 0x66:
        return None
    mask = packet[2]
    return EventCall(*(CallOperand(offset, int.from_bytes(packet[offset:offset + 2], "big", signed=True),
                                    bool(mask & (1 << bit)))
                       for bit, offset in enumerate((3, 5))))


def local_branch_references(packet: bytes) -> tuple[BranchReference, ...]:
    if not packet:
        return ()
    op = packet[0]
    offsets = []
    if op == 0x3d and len(packet) == 26:
        offsets = [("condition false", 24)]
    elif op == 0x3f and len(packet) == 3:
        offsets = [("jump", 1)]
    elif op == 0x40 and len(packet) >= 2 and packet[1] > 0 and len(packet) == 2 + 2 * packet[1]:
        offsets = [("random choice", 2 + 2 * i) for i in range(packet[1])]
    elif op == 0x3b and len(packet) == 6:
        offsets = [("no or cancel", 4)]
    elif op == 0x3c and len(packet) >= 3 and len(packet) == 3 + 4 * packet[2]:
        offsets = [("choice", 5 + 4 * i) for i in range(packet[2])]
    return tuple(BranchReference(kind, offset,
                                 int.from_bytes(packet[offset:offset + 2], "big", signed=True))
                 for kind, offset in offsets)


def incoming_local_branches(packets: list[bytes] | tuple[bytes, ...], destination: int) -> tuple[IncomingBranch, ...]:
    """Return explicit references only; absence does not prove a block unreachable."""
    return tuple(IncomingBranch(index, ref)
                 for index, packet in enumerate(packets)
                 for ref in local_branch_references(packet)
                 if ref.destination_block == destination)
