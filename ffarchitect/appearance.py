"""Verified switch and variable portions of an event appearance block."""
from .event_commands import FLAG_COUNTS, VARIABLE_COUNTS


def validate_appearance(original, replacement):
    if not isinstance(replacement, bytes) or len(original) != 19 or len(replacement) != 19:
        raise ValueError("Invalid appearance condition bytes")
    if original == replacement:
        return
    for offset, size, counts in ((0, 5, FLAG_COUNTS), (5, 5, FLAG_COUNTS),
                                 (10, 9, VARIABLE_COUNTS)):
        before, after = original[offset:offset + size], replacement[offset:offset + size]
        if before == after:
            continue
        if after[0] not in (0, 1, before[0]):
            raise ValueError("Invalid condition enabled value")
        if not after[0]:
            if after[1:] != before[1:]:
                raise ValueError("Disabled condition operands must be preserved")
            continue
        bank = after[1]
        index = int.from_bytes(after[2:4], "big", signed=True)
        if not 0 <= bank < len(counts) or not 0 <= index < counts[bank]:
            raise ValueError("Condition bank or index is outside the supported range")
        if size == 5 and after[4] not in (0, 1, before[4]):
            raise ValueError("Invalid switch condition value")
        if size == 9 and after[8] > 8:
            raise ValueError("Invalid variable comparison")
