"""Verified local branch operands, without assuming complete control flow."""
from dataclasses import dataclass
import hashlib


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


def reference_census(project) -> dict:
    """Count selected encoded references without resolving control flow."""
    from ffd import __version__ as oracle_version

    counts = {
        "maps": 0, "events": 0, "packets": 0, "empty_packets": 0,
        "explicit_local_branch_operands": 0,
        "choice_0x3b_packets": 0, "choice_0x3c_packets": 0,
        "call_direct_event": 0, "call_indirect_event": 0,
        "call_direct_block": 0, "call_indirect_block": 0, "call_unrecognized_layout": 0,
    }
    fingerprint = hashlib.sha256()
    for key in sorted(project.maps):
        try:
            event_map = project.inspect_event_map(key)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            raise ValueError(f"Cannot inspect map {key}: {exc}") from exc
        fingerprint.update(key.encode("ascii") + b"\0")
        fingerprint.update(bytes.fromhex(project.maps[key].index_hash))
        fingerprint.update(bytes.fromhex(event_map.source_sha256))
        counts["maps"] += 1
        counts["events"] += len(event_map.events)
        for event in event_map.events:
            counts["packets"] += len(event.packets)
            for packet in event.packets:
                data = packet.data
                if not data:
                    counts["empty_packets"] += 1
                    continue
                counts["explicit_local_branch_operands"] += len(local_branch_references(data))
                if data[0] in (0x3b, 0x3c):
                    counts[f"choice_0x{data[0]:02x}_packets"] += 1
                if data[0] == 0x66:
                    call = event_call(data)
                    if call is None:
                        counts["call_unrecognized_layout"] += 1
                    else:
                        counts[f"call_{'indirect' if call.event.indirect else 'direct'}_event"] += 1
                        counts[f"call_{'indirect' if call.start_block.indirect else 'direct'}_block"] += 1
    return {
        "format": "ffarchitect-event-reference-census/1",
        "android_release": project.android.release_id,
        "fforacle_version": oracle_version,
        "fforacle_revision": None,
        "indexed_map_snapshot_sha256": fingerprint.hexdigest(),
        "counts": counts,
        "limitations": [
            "Counts encoded operands, not execution or resolved call targets.",
            "Implicit, unsupported and unknown control flow are not counted.",
            "The snapshot hash covers indexed map keys, indexes and effective chunks, not the complete release.",
            "This is not a compatibility or relocation-safety assessment.",
        ],
    }


def block_choices(packets, describe=None) -> dict[str, int]:
    """Destination labels for a local branch: every block plus the end of the script."""
    if describe is None:
        from .event_commands import name as describe
    choices = {f"{i}: {describe(packet)}": i for i, packet in enumerate(packets)}
    choices[f"{len(packets)}: End of script"] = len(packets)
    return choices
