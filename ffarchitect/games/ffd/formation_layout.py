"""Byte boundaries of one ``form.bin`` record, found without taking the whole file apart.

A second reader next to ``formations.split`` for checks (tests, ``tools/oracle_checks.py``, the decode
census): it refuses ambiguous tables, overlapping and truncated records. Nothing is written here.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct

BANKS = 16
HEADER_SIZE = 4 + 4 * BANKS
MAX_IDS = 4096


@dataclass(frozen=True)
class RecordLayout:
    bank: int
    ident: int
    start: int
    end: int
    limit: int
    member_offsets: tuple[int, ...]
    aliases: tuple[tuple[int, int], ...]


def record_layout(raw, bank, ident):
    """Locate a complete record within its bank and next distinct record.

    Refuse ambiguous tables and truncated records rather than trusting a
    permissive read-only decoder to establish writable byte ownership.
    """
    if (type(bank) is not int or not 0 <= bank < BANKS or
            type(ident) is not int or not 0 <= ident < MAX_IDS):
        raise ValueError("Invalid formation identity")
    if len(raw) < HEADER_SIZE:
        raise ValueError("Truncated formation bank table")
    banks = struct.unpack_from("<16I", raw, 4)
    if any(offset and not HEADER_SIZE <= offset < len(raw) for offset in banks):
        raise ValueError("Invalid formation bank offset")
    section = banks[bank]
    if not section:
        raise ValueError("Formation bank is absent")
    bank_end = min((offset for offset in banks if offset > section), default=len(raw))
    offsets = []
    first = None
    while first is None or 2 * len(offsets) < first:
        pos = section + 2 * len(offsets)
        if pos + 2 > bank_end or len(offsets) >= MAX_IDS:
            raise ValueError("Unbounded or truncated formation offset table")
        offset = struct.unpack_from(">H", raw, pos)[0]
        offsets.append(offset)
        if offset:
            first = offset if first is None else min(first, offset)
            if first % 2 or first < 2 * len(offsets) or section + offset >= bank_end:
                raise ValueError("Formation offset overlaps table or exceeds bank")
    if first != 2 * len(offsets):
        raise ValueError("Ambiguous formation table length")
    if ident >= len(offsets) or not offsets[ident]:
        raise ValueError("Formation is absent")
    offset = offsets[ident]
    # Check every distinct record in the selected bank, including preceding
    # records, so an earlier truncated/overlong record cannot claim our bytes.
    distinct = sorted(set(value for value in offsets if value))
    bounds = {}
    for i, value in enumerate(distinct):
        start = section + value
        limit = section + distinct[i+1] if i+1 < len(distinct) else bank_end
        if start + 4 > limit:
            raise ValueError("Truncated or overlapping formation record header")
        count = raw[start + 3]
        if count > 8:
            raise ValueError("Formation contains more than eight native members")
        members = tuple(start + 4 + 7 * i for i in range(count))
        entry_count_pos = start + 4 + 7 * count
        if entry_count_pos >= limit:
            raise ValueError("Truncated or overlapping formation members or party entry count")
        end = entry_count_pos + 1 + 4 * raw[entry_count_pos]
        if end > limit:
            raise ValueError("Truncated or overlapping formation party entries")
        bounds[value] = (start, end, limit, members)
    start, end, limit, members = bounds[offset]
    aliases = tuple((b, i) for b, value in enumerate(banks) if value == section
                    for i, item in enumerate(offsets) if item == offset and (b, i) != (bank, ident))
    return RecordLayout(bank, ident, start, end, limit, members, aliases)
