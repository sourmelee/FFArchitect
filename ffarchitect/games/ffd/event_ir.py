"""Lossless read-only representation of an Android map's event section."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Packet:
    source_index: int
    source_offset: int
    data: bytes


@dataclass(frozen=True)
class Event:
    source_index: int
    source_offset: int
    header: bytes
    packets: tuple[Packet, ...]


@dataclass(frozen=True)
class EventMap:
    prefix: bytes
    events: tuple[Event, ...]
    trailing: bytes
    source_sha256: str

    def encode_unchanged(self) -> bytes:
        """Reconstruct only the exact input; structural edits are not yet safe."""
        if len(self.events) > 255:
            raise ValueError("Too many event records")
        out = bytearray(self.prefix)
        out.append(len(self.events))
        for event in self.events:
            if len(event.header) != 63 or len(event.packets) > 65535:
                raise ValueError("Invalid event record")
            out.extend(event.header)
            out.extend(len(event.packets).to_bytes(2, "big"))
            for packet in event.packets:
                if len(packet.data) > 255:
                    raise ValueError("Event packet exceeds one-byte length")
                out.append(len(packet.data))
                out.extend(packet.data)
        out.extend(self.trailing)
        result = bytes(out)
        if hashlib.sha256(result).hexdigest() != self.source_sha256:
            raise ValueError("Structural edits are not supported")
        return result


def with_events(raw: bytes, events) -> bytes:
    """A map chunk with another list of events: ``events`` = (header, packets) each. Everything else stays."""
    decoded = decode_event_map(raw)
    events = [(bytes(header), [bytes(packet) for packet in packets]) for header, packets in events]
    if len(events) > 255:
        raise ValueError("Too many event records")
    out = bytearray(decoded.prefix + bytes([len(events)]))
    for header, packets in events:
        if len(header) != 63 or len(packets) > 65535 or any(len(packet) > 255 for packet in packets):
            raise ValueError("Invalid event record")
        out += header + len(packets).to_bytes(2, "big")
        for packet in packets:
            out.append(len(packet))
            out += packet
    result = bytes(out) + decoded.trailing
    again = decode_event_map(result)
    if ([(event.header, [packet.data for packet in event.packets]) for event in again.events] != events
            or again.trailing != decoded.trailing):
        raise ValueError("The list of events could not be verified")
    return result


def with_scripts(raw: bytes, scripts: dict) -> bytes:
    """A map chunk with other command lists: ``scripts`` = {event index: packets}. Everything else stays."""
    decoded = decode_event_map(raw)
    out = bytearray(decoded.prefix + bytes([len(decoded.events)]))
    for index, event in enumerate(decoded.events):
        packets = scripts.get(index, [packet.data for packet in event.packets])
        if len(packets) > 65535 or any(len(packet) > 255 for packet in packets):
            raise ValueError("Invalid command list")
        out += event.header + len(packets).to_bytes(2, "big")
        for packet in packets:
            out.append(len(packet))
            out += packet
    result = bytes(out) + decoded.trailing
    again = decode_event_map(result)
    if any([packet.data for packet in again.events[index].packets] != list(packets) for index, packets in scripts.items()):
        raise ValueError("The command lists could not be verified")
    return result


def decode_event_map(raw: bytes) -> EventMap:
    if not isinstance(raw, bytes) or len(raw) < 5:
        raise ValueError("Truncated map event section")
    start = int.from_bytes(raw[:4], "big") + 4
    if start >= len(raw):
        raise ValueError("Event count is outside the map")
    count = raw[start]
    pos = start + 1
    events = []
    for event_index in range(count):
        event_pos = pos
        if pos + 65 > len(raw):
            raise ValueError("Truncated event header")
        header = raw[pos:pos + 63]
        packet_count = int.from_bytes(raw[pos + 63:pos + 65], "big")
        pos += 65
        packets = []
        for packet_index in range(packet_count):
            if pos >= len(raw):
                raise ValueError("Truncated event packet length")
            length = raw[pos]
            pos += 1
            packet_pos = pos
            if pos + length > len(raw):
                raise ValueError("Truncated event packet")
            packets.append(Packet(packet_index, packet_pos, raw[pos:pos + length]))
            pos += length
        events.append(Event(event_index, event_pos, header, tuple(packets)))
    return EventMap(raw[:start], tuple(events), raw[pos:], hashlib.sha256(raw).hexdigest())
