"""Verified event appearance conditions."""
from .event_commands import FLAG_COUNTS, VARIABLE_COUNTS


def validate_appearance(original, replacement):
    if not isinstance(replacement, bytes) or len(original) != 31 or len(replacement) != 31:
        raise ValueError("Invalid appearance condition bytes")
    if original == replacement:
        return
    for offset, size in ((0, 5), (5, 5), (10, 9), (19, 3), (22, 3), (25, 6)):
        before, after = original[offset:offset + size], replacement[offset:offset + size]
        if before == after:
            continue
        if after[0] not in (0, 1, before[0]):
            raise ValueError("Invalid condition enabled value")
        if not after[0]:
            if after[1:] != before[1:]:
                raise ValueError("Disabled condition operands must be preserved")
            continue
        if offset < 19:
            counts = FLAG_COUNTS if size == 5 else VARIABLE_COUNTS
            bank = after[1]
            index = int.from_bytes(after[2:4], "big", signed=True)
            if not 0 <= bank < len(counts) or not 0 <= index < counts[bank]:
                raise ValueError("Condition bank or index is outside the supported range")
            if size == 5 and after[4] not in (0, 1, before[4]):
                raise ValueError("Invalid switch condition value")
            if size == 9 and after[8] > 8:
                raise ValueError("Invalid variable comparison")
        elif offset in (19, 22):
            ident = int.from_bytes(after[1:3], "big", signed=True)
            if not 0 <= ident <= (639 if offset == 19 else 23):
                raise ValueError("Condition item or character ID is outside the supported range")
        else:
            ticks = int.from_bytes(after[1:5], "big", signed=True)
            if not 0 <= ticks <= 2147483632 or after[5] > 5:
                raise ValueError("Invalid timer condition")
