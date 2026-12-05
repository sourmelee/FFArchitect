"""Conservative, fixed-size Android event command operand editing."""
from dataclasses import dataclass
import re

from ffd.events.opcodes import EVENT_SCRIPT_OPCODES


@dataclass(frozen=True)
class Field:
    name: str
    offset: int
    size: int
    minimum: int
    maximum: int
    choices: tuple[tuple[int, str], ...] = ()
    signed: bool = False
    bit_mask: int = 0
    reference: str = ""

    def read(self, packet: bytes) -> int:
        value = int.from_bytes(packet[self.offset:self.offset + self.size], "big", signed=self.signed)
        return int(bool(value & self.bit_mask)) if self.bit_mask else value


WALK = ((0, "Walk up"), (1, "Walk down"), (2, "Walk left"), (3, "Walk right"),
        (8, "Walk toward player"), (9, "Walk away from player"), (10, "Walk ahead"),
        (0x10, "Face up"), (0x11, "Face down"),
        (0x12, "Face left"), (0x13, "Face right"), (0x14, "Turn left"),
        (0x15, "Turn right"), (0x1c, "Face player"), (0x1d, "Face away from player"))
SWITCH = ((0, "Clear / off"), (1, "Set / on"), (2, "Toggle"))
LEARN = ((0, "Forget"), (1, "Learn"))
AMOUNT_MODE = ((0, "Change by value"), (1, "Set to value"))
LABELS = {
    0x00: "Show message", 0x02: "Show map name", 0x03: "Change variable",
    0x04: "Change switch", 0x06: "Control timer", 0x07: "Change money",
    0x08: "Change items", 0x09: "Change equipment", 0x0b: "Change job",
    0x0d: "Learn or forget ability", 0x0e: "Learn or forget magic",
    0x10: "Change HP", 0x11: "Change MP", 0x13: "Fully heal",
    0x1b: "Camera follows actor", 0x1f: "Change actor speed",
    0x21: "Change actor visibility", 0x22: "Change actor horizontal offset",
    0x23: "Change actor vertical offset", 0x24: "Change actor collision",
    0x2a: "Fade screen", 0x2b: "Change background color",
    0x32: "Wait", 0x34: "Fade music", 0x35: "Play music",
    0x36: "Play sound", 0x3b: "Ask yes or no", 0x68: "Move actor",
    0x6b: "Set variables", 0x6d: "Learn or forget job", 0x73: "Gain JP",
    0x75: "Play jingle", 0x7c: "Change level",
}

CATEGORIES = {
    "Messages": (0x00, 0x01, 0x30, 0x31, 0x3b, 0x3c, 0x52, 0x6c, 0x76, 0x77, 0x78, 0x79),
    "Movement": (0x1a, 0x1b, 0x1f, 0x20, 0x21, 0x22, 0x23, 0x24, 0x55, 0x5a, 0x68, 0x69, 0x7a),
    "Switches": (0x04,),
    "Variables": (0x03, 0x6b),
    "Wait": (0x06, 0x32, 0x67),
    "Party": (0x07, 0x08, 0x09, 0x0b, 0x0d, 0x0e, 0x10, 0x11, 0x12, 0x13, 0x14,
              0x16, 0x17, 0x18, 0x6d, 0x6f, 0x71, 0x73, 0x7b, 0x7c, 0xab),
    "Map": (0x02, 0x2e, 0x2f, 0x39, 0x3a, 0x41, 0x5e, 0x64),
    "Screen": (0x05, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x2b, 0x2c, 0x42,
               0x43, 0x6e, 0x72, 0x74, 0x96, 0xa0, 0xa1),
    "Audio": (0x34, 0x35, 0x36, 0x37, 0x38, 0x75),
    "Flow": (0x3d, 0x3f, 0x40, 0x57, 0x66),
    "Battle / menus": (0x4f, 0x50, 0x51, 0x54, 0xaa),
}


def command_fields(packet: bytes) -> tuple[Field, ...]:
    """Fields whose layout and safe edit boundary are known; never infer lengths from fmt."""
    if not packet:
        return ()
    op = packet[0]
    if (op == 0x00 and len(packet) == 8) or (op == 0x3b and len(packet) == 6):
        return (Field("Message ID (signed)", 1, 2, -32768, 32767, signed=True),)
    if op == 0x02 and len(packet) == 4 and packet[1]:
        return (Field("Map name ID", 2, 2, 0, 32767, signed=True),)
    if op == 0x06 and len(packet) == 9:
        fields = [Field("Timer mode", 1, 1, 0, 2, ((0, "Set and start"), (1, "Stop"), (2, "Resume"))),
                  Field("Show timer", 2, 1, 0, 1, ((0, "Hidden"), (1, "Visible"))),
                  Field("Count down", 3, 1, 0, 1, ((0, "Count up"), (1, "Count down")))]
        if not packet[4] & 1:
            fields.append(Field("Minutes", 5, 2, 0, 32767, signed=True))
        if not packet[4] & 2:
            fields.append(Field("Seconds", 7, 2, 0, 59, signed=True))
        return tuple(fields)
    if op == 0x32 and len(packet) == 3:
        return (Field("Frames", 1, 2, 0, 32767, signed=True),)
    if op == 0x2a and len(packet) == 10:
        return (Field("Red", 3, 1, 0, 255), Field("Green", 4, 1, 0, 255),
                Field("Blue", 5, 1, 0, 255), Field("Opacity", 6, 1, 0, 255),
                Field("Fade duration (frames)", 7, 2, 0, 32767, signed=True),
                Field("Wait for fade", 9, 1, 0, 1, ((0, "Continue"), (1, "Wait"))))
    if op == 0x2b and len(packet) == 5:
        return (Field("Red", 1, 1, 0, 255), Field("Green", 2, 1, 0, 255),
                Field("Blue", 3, 1, 0, 255),
                Field("Duration (frames)", 4, 1, 0, 127, signed=True))
    if op == 0x34 and len(packet) == 5:
        return (Field("Music fade duration (frames)", 3, 2, 0, 32767, signed=True),)
    if op in (0x35, 0x36, 0x75) and len(packet) == 4 and packet[1] == 0:
        return (Field("Audio ID", 2, 2, 0, 99 if op == 0x35 else 32767, signed=True),)
    if op == 0x07 and len(packet) == 6 and packet[1] == 0:
        return (Field("Money change", 2, 4, -2147483648, 2147483647, signed=True),)
    if op == 0x08 and len(packet) == 6:
        fields = []
        if not packet[1] & 1:
            fields.append(Field("Item ID", 2, 2, 0, 639, signed=True, reference="items"))
        if not packet[1] & 2:
            fields.append(Field("Quantity change", 4, 2, -32768, 32767, signed=True))
        return tuple(fields)
    if op == 0x09 and len(packet) == 8:
        fields = [Field("Equipment slot", 2, 1, 0, 4,
                        ((0, "Right hand"), (1, "Left hand"), (2, "Head"), (3, "Body"), (4, "Accessory")))]
        if not packet[3] & 1:
            fields.append(Field("Character ID", 4, 2, 0, 23, signed=True, reference="characters"))
        if not packet[3] & 2:
            fields.append(Field("Item ID (0 = remove)", 6, 2, 0, 639, signed=True, reference="items"))
        return tuple(fields)
    if op == 0x0b and len(packet) == 6:
        fields = []
        if not packet[1] & 1:
            fields.append(Field("Character ID", 2, 2, 0, 23, signed=True, reference="characters"))
        if not packet[1] & 2:
            fields.append(Field("Job ID", 4, 2, 0, 19, signed=True, reference="jobs"))
        return tuple(fields)
    if op in (0x0d, 0x0e) and len(packet) == (4 if op == 0x0d else 5):
        flag_offset = len(packet) - 1
        fields = [Field("Action", flag_offset, 1, 0, 1, LEARN, bit_mask=1)]
        if not packet[flag_offset] & 2:
            fields.append(Field("Character ID", 1, 1, 0, 23, reference="characters"))
        fields.append(Field("Ability ID" if op == 0x0d else "Magic ID", 2,
                            1 if op == 0x0d else 2, 0, 127 if op == 0x0d else 255,
                            signed=op == 0x0e, reference="abilities" if op == 0x0d else "magic"))
        return tuple(fields)
    if op == 0x6d and len(packet) == 4:
        return (Field("Job ID", 2, 1, 0, 19, reference="jobs"),
                Field("Action", 3, 1, 0, 1, LEARN, bit_mask=1))
    if op in (0x10, 0x11, 0x7c) and len(packet) == 5:
        fields = [Field("Amount mode", 1, 1, 0, 1, AMOUNT_MODE, bit_mask=2)]
        if not packet[1] & 5:
            fields.append(Field("Character ID", 2, 1, 0, 23, reference="characters"))
        if not packet[1] & 8:
            fields.append(Field("Value (absolute or change)", 3, 2,
                                -99 if op == 0x7c else -32768,
                                99 if op == 0x7c else 32767, signed=True))
        return tuple(fields)
    if op == 0x73 and len(packet) == 4:
        fields = []
        if not packet[1] & 5:
            fields.append(Field("Character ID", 2, 1, 0, 23, reference="characters"))
        if not packet[1] & 8:
            fields.append(Field("JP gained", 3, 1, 0, 255))
        return tuple(fields)
    if op == 0x13 and len(packet) == 2:
        return (Field("Character ID (-1 = whole party)", 1, 1, -1, 23, signed=True,
                      reference="characters"),)
    if op == 0x03 and len(packet) == 17 and packet[1] in (9, 10) and not packet[2] & 0x20:
        return (Field("Constant value", 13, 4, -2147483648, 2147483647, signed=True),)
    if op == 0x6b and len(packet) >= 3 and packet[1] <= 5 and len(packet) == 3 + packet[2] * 6:
        return tuple(Field(f"Variable {int.from_bytes(packet[3 + i * 6:5 + i * 6], 'big', signed=True)} (entry {i + 1}) value",
                           5 + i * 6, 4, -2147483648, 2147483647, signed=True)
                     for i in range(packet[2]))
    if op == 0x1f and len(packet) == 3:
        speed = tuple((n, f"Speed {n}") for n in range(8)) + ((255, "Reset"),)
        return (Field("Actor event ID", 1, 1, 0, 255, reference="events"),
                Field("Movement speed", 2, 1, 0, 255, speed))
    if op == 0x1b and len(packet) == 3 and not packet[1] & 1:
        return (Field("Actor event ID", 2, 1, 0, 255, reference="events"),)
    if op in (0x21, 0x24) and len(packet) == 3:
        mode = ((0, "Hidden"), (1, "Visible")) if op == 0x21 else ((0, "Disabled"), (1, "Enabled"))
        return (Field("Actor event ID", 1, 1, 0, 255, reference="events"),
                Field("Visibility" if op == 0x21 else "Collision", 2, 1, 0, 1, mode))
    if op in (0x22, 0x23) and len(packet) == 4:
        return (Field("Actor event ID", 1, 1, 0, 255, reference="events"),
                Field("Pixel offset", 2, 2, -32768, 32767, signed=True))
    if (op == 0x04 and len(packet) == 8 and packet[1] & 7 == 0
            and 0 <= int.from_bytes(packet[2:4], "big", signed=True) <= 5
            and int.from_bytes(packet[4:6], "big", signed=True) >= 0
            and int.from_bytes(packet[6:8], "big", signed=True) in (0, 1, 2)):
        return (Field("Switch action (bank and flag preserved)", 6, 2, 0, 2, SWITCH, True),)
    if op == 0x68 and len(packet) >= 5 and 0 < packet[4] <= 32 and len(packet) == 5 + packet[4]:
        supported = {value for value, _ in WALK}
        fields = [] if packet[3] & 4 else [Field("Actor event ID", 1, 1, 0, 255, reference="events")]
        fields.extend(Field(f"Movement step {i + 1}", 5 + i, 1, 0, 0x1d, WALK)
                      for i in range(packet[4]) if packet[5 + i] in supported)
        return tuple(fields)
    return ()


def category(packet: bytes) -> str:
    if not packet:
        return "Other / unknown"
    return next((label for label, ops in CATEGORIES.items() if packet[0] in ops), "Other / unknown")


def description(packet: bytes) -> str:
    if not packet:
        return "Empty block. Read-only."
    info = EVENT_SCRIPT_OPCODES.get(packet[0])
    detail = info["desc"] if info else "Unknown opcode. Read-only."
    if packet[0] == 0x04 and len(packet) == 8:
        bank = int.from_bytes(packet[2:4], "big", signed=True)
        flag = int.from_bytes(packet[4:6], "big", signed=True)
        detail += f"\nBank operand: {bank}; flag operand: {flag}; indirect mask: 0x{packet[1]:02X}."
    if packet[0] == 0x68 and len(packet) >= 5:
        detail += (f"\nActor operand: {packet[1]} ({'indirect' if packet[3] & 4 else 'direct'}); "
                   f"mode: {packet[2]}; step count: {packet[4]}. Other action bytes are preserved.")
    return detail


def name(packet: bytes) -> str:
    if not packet:
        return "Empty"
    if packet[0] in LABELS:
        return LABELS[packet[0]]
    raw = EVENT_SCRIPT_OPCODES.get(packet[0], {}).get("name")
    if not raw:
        return f"Unknown opcode 0x{packet[0]:02X}"
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", raw)


def update_fields(original: bytes, values: dict[str, int]) -> bytes:
    fields = {field.name: field for field in command_fields(original)}
    if not isinstance(values, dict) or set(values) - fields.keys():
        raise ValueError("Unsupported command field")
    result = bytearray(original)
    for key, value in values.items():
        field = fields[key]
        if type(value) is not int:
            raise ValueError(f"{key} must be an integer")
        # An existing out-of-range value may be kept but cannot be newly entered.
        if value != field.read(original) and (
                not field.minimum <= value <= field.maximum or
                field.choices and value not in {v for v, _ in field.choices}):
            raise ValueError(f"Invalid value for {key}")
        if field.bit_mask:
            result[field.offset] = ((result[field.offset] & ~field.bit_mask)
                                    | (field.bit_mask if value else 0))
        else:
            result[field.offset:field.offset + field.size] = value.to_bytes(
                field.size, "big", signed=field.signed)
    return bytes(result)


def validate_change(original: bytes, replacement: bytes) -> None:
    if not isinstance(replacement, bytes) or len(replacement) != len(original):
        raise ValueError("Command length must not change")
    fields = command_fields(original)
    values = {field.name: field.read(replacement) for field in fields}
    if update_fields(original, values) != replacement:
        raise ValueError("Unsupported command or protected command bytes")
