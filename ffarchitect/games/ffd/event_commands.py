"""Conservative, fixed-size Android event command operand editing."""
from dataclasses import dataclass
import re

from ffd.events.opcodes import EVENT_SCRIPT_OPCODES
from ffd.constants import STATUSES

try:                                  # FFOracle 0.43.4+: byte-exact operand layouts
    from ffd.events import layouts as _oracle_layouts
except ImportError:                   # older FFOracle: no layout spec, nothing described
    _oracle_layouts = None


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
    bit_labels: tuple[str | None, ...] = ()

    def read(self, packet: bytes) -> int:
        value = int.from_bytes(packet[self.offset:self.offset + self.size], "big", signed=self.signed)
        return int(bool(value & self.bit_mask)) if self.bit_mask else value


WALK = ((0, "Walk up"), (1, "Walk down"), (2, "Walk left"), (3, "Walk right"),
        (4, "Walk up-left"), (5, "Walk down-left"), (6, "Walk up-right"), (7, "Walk down-right"),
        (8, "Walk toward player"), (9, "Walk away from player"), (10, "Walk ahead"),
        (0x0b, "Pause"), (0x0c, "Move upward in altitude"), (0x0d, "Move downward in altitude"),
        (0x10, "Face up"), (0x11, "Face down"),
        (0x12, "Face left"), (0x13, "Face right"), (0x14, "Turn left"),
        (0x15, "Turn right"), (0x1a, "Turn randomly left or right"),
        (0x1b, "Turn randomly"), (0x1c, "Face player"), (0x1d, "Face away from player"),
        (0x20, "Increase movement frequency"), (0x21, "Decrease movement frequency"),
        (0x22, "Maximum movement frequency"), (0x23, "Minimum movement frequency"),
        (0x24, "Reset movement frequency"), (0x25, "Increase speed index"),
        (0x26, "Decrease speed index"), (0x27, "Maximum speed index"),
        (0x28, "Minimum speed index"), (0x29, "Reset speed"),
        (0x2a, "Increase opacity"), (0x2b, "Decrease opacity"),
        (0x2c, "Maximum opacity"), (0x2d, "Minimum opacity"),
        (0x40, "Pose 0"), (0x41, "Pose 1"), (0x42, "Pose 2"),
        (0x43, "Pose 3"), (0x44, "Pose 4"), (0x45, "Stand and wait"),
        (0x88, "Show actor"), (0x89, "Hide actor"), (0x90, "Face current direction"))
SWITCH = ((0, "Clear / off"), (1, "Set / on"), (2, "Toggle"))
LEARN = ((0, "Forget"), (1, "Learn"))
AMOUNT_MODE = ((0, "Change by value"), (1, "Set to value"))
CALCULATE = ((0, "Set"), (1, "Add"), (2, "Subtract"), (3, "Multiply"),
             (4, "Divide"), (5, "Remainder"), (6, "Bitwise AND"),
             (7, "Bitwise OR"), (8, "Bitwise XOR"))
DIRECTIONS = ((0, "Up"), (1, "Down"), (2, "Left"), (3, "Right"))
COMPARISONS = ((0, "Equal"), (1, "Not equal"), (2, "Greater than"),
               (3, "Less than"), (4, "Greater than or equal"), (5, "Less than or equal"),
               (6, "Share any set bit"), (7, "Either value is nonzero"), (8, "Not equal (alternate)"))
VARIABLE_COUNTS = (128, 80, 32, 24, 8)
FLAG_COUNTS = (128, 512, 96, 512, 32, 32)
LABELS = {
    0x00: "Show message", 0x02: "Show map name", 0x03: "Change variable",
    0x04: "Change switch", 0x06: "Control timer", 0x07: "Change money",
    0x08: "Change items", 0x09: "Change equipment", 0x0b: "Change job",
    0x0d: "Learn or forget ability", 0x0e: "Learn or forget magic",
    0x10: "Change HP", 0x11: "Change MP", 0x13: "Fully heal",
    0x1b: "Camera follows actor", 0x1f: "Change actor speed",
    0x21: "Change actor visibility", 0x22: "Change actor horizontal offset",
    0x23: "Change actor vertical offset", 0x24: "Change actor collision",
    0x2a: "Fade screen", 0x2b: "Flash screen",
    0x32: "Wait", 0x34: "Fade music", 0x35: "Play music",
    0x36: "Play sound", 0x3b: "Ask yes or no", 0x68: "Move actor",
    0x6b: "Set variables", 0x6d: "Learn or forget job", 0x73: "Gain JP",
    0x75: "Play jingle", 0x7c: "Change level", 0x41: "Transfer to map",
    0x55: "Move player", 0x12: "Change status conditions",
    0x14: "Set available party members", 0x17: "Set party lineup",
    0x18: "Add or remove party member", 0x71: "Change active party and bag",
    0x30: "Set message skipping", 0x66: "Call event",
    0x67: "Wait for button press",
    0x7b: "Change Recollect memory", 0x3c: "Choose an option",
    0x3d: "Conditional branch", 0x50: "Start battle",
    0x3f: "Jump to block", 0x40: "Jump to a random block",
    0x20: "Set actor position", 0x5a: "Change actor graphic", 0x7a: "Change actor properties",
    0x2f: "Fill map rectangle", 0x27: "Change palette", 0x43: "Tilt camera",
    0x64: "Change map options",
    0x26: "Remove effect", 0x39: "Set map value 8", 0x3a: "Set map value 1",
    0x5e: "Set dungeon values", 0x6c: "Name input", 0x6e: "Set fog colour",
    0x70: "Change app flags", 0x74: "Set encounter effect", 0x76: "Show help dialog",
    0x77: "Open text box", 0x78: "Wait for message", 0xa0: "Add screen button",
    0xa1: "Remove screen button", 0x16: "Open Formation", 0xaa: "Open world map",
    0x54: "End field (to title)",
    0x28: "Pause or resume palette changes", 0x2e: "Set tile animation speed", 0x61: "Set connection",
    0x72: "Zoom map", 0x79: "Set character name",
    0x25: "Show effect", 0x01: "Show caption", 0x96: "Set screen filter", 0x2c: "Shake screen",
    0x4f: "Open shop",
    0x31: "Reset message mode", 0x37: "Stop music", 0x38: "Stop sound",
    0x42: "Switch between 2D and 3D view", 0x51: "Open the item bag to save", 0x57: "End event",
    0x69: "Wait until the movement ends", 0x6f: "Bring the bags of both parties together",
}

# Op 0x64: selector bit i picks this flag of FC+0xdc28 (FFOracle, ARM); the value
# word holds the flag bit itself.
MAP_OPTION_FLAGS = (0x4, 0x10, 0x40, 0x20, 0x800, 0x100, 0x200, 0x80, 0x1000, 0x2000)
MAP_OPTION_NAMES = {0x100: "camera clamp"}
YES_NO = ((0, "No"), (1, "Yes"))

# Chara flag bits (FieldClass chara +0x48) whose meaning is recorded in FFOracle
# (events.md: 0x400 visible via op 0x21, 0x2 animation via the 0x68 command table).
CHARA_FLAG_NAMES = {1: "animate", 10: "visible"}
# Optional bytes of op 0x7a in bit order; labels after the look direction follow
# FFSeraph's actor fields (MEDIUM), the look direction uses SetCharaLookDir.
ACTOR_PROPERTY_FIELDS = ("Pattern", "Speed", "Frequency", "Look direction",
                         "Animation speed", "Draw bias", "Animation type", "Alpha")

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


def work_variable(label: str, offset: int, size: int = 2) -> Field:
    """An indirect operand: the index of a bank-2 work variable read instead of a constant."""
    return Field(f"{label} variable", offset, size, 0, VARIABLE_COUNTS[2] - 1, signed=True,
                 reference="work_variable")


TRAVEL = 260                           # the common event that takes the party to another place


def is_travel(packet: bytes) -> bool:
    """The values for common event 260: Set variables with bank 2, variables 0 to 8 in order. The game's 4,550
    commands of this form all belong to it."""
    return len(packet) == 57 and packet[:3] == b"\x6b\x02\x09" and all(
        packet[3 + 6 * i:5 + 6 * i] == bytes((0, i)) for i in range(9))


def command_fields(packet: bytes) -> tuple[Field, ...]:
    """Fields whose layout and safe edit boundary are known; never infer lengths from fmt."""
    if not packet:
        return ()
    op = packet[0]
    if (op == 0x00 and len(packet) == 8) or (op == 0x3b and len(packet) == 6):
        message = Field("Message ID (signed)", 1, 2, -32768, 32767, signed=True)
        # FFOracle events.md: SetDivergeInfo(0, flags >> 1 & 1, 2, ...), the answer the hand points at first.
        first = Field("Chosen at first", 3, 1, 0, 1, ((0, "Yes"), (1, "No")), bit_mask=2)
        return (message,) if op == 0x00 else (message, first)
    if op == 0x02 and len(packet) == 4 and packet[1] in (0, 1):
        # Byte 1 = 0 shows the current name and never reads the ID (every retail use).
        return (Field("Map name", 1, 1, 0, 1, ((0, "Show the current name"),
                                               (1, "Set the name ID, then show it"))),
                Field("Map name ID (used when set)", 2, 2, 0, 32767, signed=True))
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
    if op == 0x67 and len(packet) == 5:
        fields = [Field("Accepted buttons", 4, 1, 1, 255,
                        bit_labels=("Up", "Down", "Left", "Right"))]
        bank = packet[1]
        if bank < len(VARIABLE_COUNTS):
            fields.insert(0, Field("Destination variable", 2, 2, 0, VARIABLE_COUNTS[bank] - 1))
        return tuple(fields)
    if op == 0x2a and len(packet) == 10:
        return (Field("Direction", 1, 1, 0, 1, ((0, "Fade out"), (1, "Fade in"))),
                Field("Red", 3, 1, 0, 255), Field("Green", 4, 1, 0, 255),
                Field("Blue", 5, 1, 0, 255), Field("Opacity", 6, 1, 0, 255),
                Field("Fade duration (frames)", 7, 2, 0, 32767, signed=True),
                Field("Wait for fade", 9, 1, 0, 1, ((0, "Continue"), (1, "Wait"))))
    if op == 0x2b and len(packet) == 5:
        return (Field("Red", 1, 1, 0, 255), Field("Green", 2, 1, 0, 255),
                Field("Blue", 3, 1, 0, 255),
                Field("Duration (two frames per unit)", 4, 1, 0, 127, signed=True))
    if op == 0x34 and len(packet) == 5:
        return (Field("Wait for music fade", 2, 1, 0, 1, ((0, "Continue"), (1, "Wait"))),
                Field("Music fade duration (frames)", 3, 2, 0, 32767, signed=True))
    if op in (0x35, 0x36, 0x75) and len(packet) == 4:
        if packet[1]:                                    # any non-zero byte reads bank 2
            return (work_variable("Audio ID", 2),)
        return (Field("Audio ID", 2, 2, 0, 99 if op == 0x35 else 32767, signed=True),)
    if op == 0x07 and len(packet) == 6:
        if packet[1]:
            return (work_variable("Money change", 2, 4),)
        return (Field("Money change", 2, 4, -2147483648, 2147483647, signed=True),)
    if op == 0x08 and len(packet) == 6:
        return (work_variable("Item ID", 2) if packet[1] & 1 else
                Field("Item ID", 2, 2, 0, 639, signed=True, reference="items"),
                work_variable("Quantity change", 4) if packet[1] & 2 else
                Field("Quantity change", 4, 2, -32768, 32767, signed=True))
    if op == 0x09 and len(packet) == 8:
        fields = [Field("Force if normal equip fails", 1, 1, 0, 1,
                        ((0, "No"), (1, "Yes"))),
                  Field("Equipment slot", 2, 1, 0, 4,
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
    if op == 0x12 and len(packet) == 5:
        fields = [Field("Status action", 1, 1, 0, 1, ((0, "Clear"), (1, "Set")), bit_mask=4),
                  Field("Repair HP", 1, 1, 0, 1, ((0, "No"), (1, "Yes")), bit_mask=8),
                  Field("Status mask (signed)", 3, 2, -32768, 32767, signed=True,
                        bit_labels=tuple(STATUSES[:15]))]
        if not packet[1] & 3:
            fields.append(Field("Character ID", 2, 1, 0, 23, reference="characters"))
        return tuple(fields)
    if op == 0x14 and len(packet) >= 2 and len(packet) == 2 + packet[1]:
        return tuple(Field(f"Available member {i + 1}", 2 + i, 1, 0, 23, reference="characters")
                     for i in range(packet[1]))
    if op == 0x17 and len(packet) == 11:
        return tuple(field for i in range(5) for field in (
            Field(f"Party slot {i} (-1 = empty)", 1 + 2 * i, 1, -1, 23,
                  signed=True, reference="characters"),
            Field(f"Party slot {i} value", 2 + 2 * i, 1, 0, 255)))
    if op == 0x18 and len(packet) == 7:
        fields = []
        if not packet[2] & 1:
            fields.append(Field("Character ID", 3, 1, 0, 23, reference="characters"))
        if not packet[2] & 2:
            fields.append(Field("Action", 4, 1, 0, 1, ((0, "Remove"), (1, "Add"))))
        if packet[1] & 1 and not packet[2] & 4:
            fields.append(Field("Party value", 5, 1, 0, 255))
        if packet[1] & 2 and not packet[2] & 8:
            fields.append(Field("Party slot (0–7)", 6, 1, 0, 7))
        return tuple(fields)
    if op == 0x71 and len(packet) == 4:
        fields = []
        if packet[1] & 1:
            fields.append(Field("Party side", 2, 1, 0, 2))
        if packet[1] & 2:
            fields.append(Field("Item bag", 3, 1, 0, 2))
        return tuple(fields)
    if op == 0x7b and len(packet) == 5:
        fields = [Field("Amount mode", 1, 1, 0, 1, AMOUNT_MODE, bit_mask=2)]
        if not packet[1] & 5:
            fields.append(Field("Memory counter", 2, 1, 0, 4))
        if not packet[1] & 8:
            fields.append(Field("Memory value or change", 3, 2, -32768, 32767, signed=True))
        return tuple(fields)
    if op == 0x20 and len(packet) == 9:
        # Byte 1: which values are set (clear = keep current); byte 2: indirect bits.
        # Height (bit 4 / byte 8) only reaches the script work area and stays protected.
        actor = (work_variable("Actor event ID", 3, 1) if packet[2] & 1 else
                 Field("Actor event ID", 3, 1, 0, 255, reference="events"))
        fields = [actor]
        for bit, (label, offset, maximum, choices) in enumerate((
                ("Layer", 4, 255, ()), ("X coordinate", 5, 255, ()),
                ("Y coordinate", 6, 255, ()), ("Facing", 7, 3, DIRECTIONS))):
            if packet[1] & (1 << bit):
                fields.append(work_variable(label, offset, 1) if packet[2] & (2 << bit) else
                              Field(label, offset, 1, 0, maximum, choices))
        return tuple(fields)
    if op == 0x5a and len(packet) == 9 and packet[1] <= 3:
        actor = (work_variable("Actor event ID", 4, 1) if packet[3] & 1 else
                 Field("Actor event ID", 4, 1, 0, 255, reference="events"))
        fields = [actor]
        if packet[1] == 0:
            values = (("Image word 0", 5), ("Image ID", 6), ("Image variant", 7), ("Animation type", 8))
            for bit, (label, offset) in enumerate(values):
                if packet[2] & (1 << bit):
                    fields.append(work_variable(label, offset, 1) if packet[3] & (2 << bit) else
                                  Field(label, offset, 1, 0, 255))
        else:
            label, maximum, reference = {1: ("Source character ID", 23, "characters"),
                                         2: ("Source party slot", 7, ""),
                                         3: ("Source actor event ID", 255, "events")}[packet[1]]
            fields.append(work_variable(label, 5, 1) if packet[3] & 2 else
                          Field(label, 5, 1, 0, maximum, reference=reference))
        return tuple(fields)
    if op == 0x7a and len(packet) >= 7 and len(packet) == 7 + bin(packet[6]).count("1"):
        fields = [work_variable("Actor event ID", 2, 1) if packet[1] & 1 else
                  Field("Actor event ID", 2, 1, 0, 255, reference="events")]
        descriptor = int.from_bytes(packet[3:7], "big")
        for i in range(11):                       # only flags the command already changes
            if descriptor >> (8 + i) & 1:
                bit = 19 + i
                name = CHARA_FLAG_NAMES.get(i, "")
                fields.append(Field(f"Flag 0x{1 << i:03X}" + (f" ({name})" if name else ""),
                                    6 - bit // 8, 1, 0, 1, ((0, "Clear"), (1, "Set")),
                                    bit_mask=1 << (bit % 8)))
        at = 7
        for i, label in enumerate(ACTOR_PROPERTY_FIELDS):
            if packet[6] >> i & 1:
                fields.append(Field(label, at, 1, 0, 255))
                at += 1
        return tuple(fields)
    if op == 0x2f and len(packet) == 13:
        fields = [Field("Width", 1, 1, 0, 255), Field("Height", 2, 1, 0, 255)]
        layers = tuple((n, f"Layer {n} tiles") for n in range(3)) + \
            tuple((n, f"Layer {n - 3} attributes") for n in range(3, 6))
        for bit, (label, offset, maximum, choices, minimum) in enumerate((
                ("Layer", 5, 5, layers, 0), ("X coordinate", 7, 255, (), 0),
                ("Y coordinate", 9, 255, (), 0), ("Tile or attribute value", 11, 32767, (), -32768))):
            fields.append(work_variable(label, offset) if packet[4] & (1 << bit) else
                          Field(label, offset, 2, minimum, maximum, choices, True))
        return tuple(fields)
    if op == 0x27 and len(packet) == 12:
        modes = getattr(_oracle_layouts, "PALETTE_MODES", ()) if _oracle_layouts else ()
        return (Field("Colour mode", 1, 1, 0, 6, modes),
                Field("Red", 2, 1, 0, 255), Field("Green", 3, 1, 0, 255), Field("Blue", 4, 1, 0, 255),
                Field("Frames", 5, 2, 0, 32767, signed=True),
                Field("Legs (0 = repeat forever)", 7, 1, 0, 255),
                Field("Target", 8, 1, 0, 1, ((0, "Selected graphics"), (1, "One actor"))),
                Field("Selection mask or actor event ID", 9, 1, 0, 255),
                Field("Wait for the change", 10, 1, 0, 1, YES_NO),
                Field("From the current palette", 11, 1, 0, 1, YES_NO))
    if op == 0x43 and len(packet) == 5:
        return (Field("Angle", 1, 1, 0, 255), Field("Frames", 2, 2, 0, 32767, signed=True),
                Field("Wait for the tilt", 4, 1, 0, 1, YES_NO))
    if op == 0x64 and len(packet) == 5:
        selectors = int.from_bytes(packet[1:3], "big")
        fields = []
        for i, flag in enumerate(MAP_OPTION_FLAGS):
            if selectors >> i & 1:
                bit = flag.bit_length() - 1
                name = MAP_OPTION_NAMES.get(flag, "")
                fields.append(Field(f"Map option 0x{flag:X}" + (f" ({name})" if name else ""),
                                    4 - bit // 8, 1, 0, 1, ((0, "Off"), (1, "On")), bit_mask=1 << (bit % 8)))
        return tuple(fields)
    if op == 0x3f and len(packet) == 3:
        return (Field("Destination block", 1, 2, 0, 32767, signed=True, reference="block"),)
    if op == 0x40 and len(packet) >= 4 and len(packet) == 2 + 2 * packet[1]:
        return tuple(Field(f"Choice {i + 1} destination block", 2 + 2 * i, 2, 0, 32767,
                           signed=True, reference="block") for i in range(packet[1]))
    if op in (0x26, 0xa1) and len(packet) == 2:
        return (Field("Effect observe ID" if op == 0x26 else "Button ID", 1, 1, 0, 255),)
    if op in (0x77, 0x78) and len(packet) == 2:
        return (Field("Wait mode", 1, 1, 0, 255, ((0, "Normal"), (1, "Alternate (kind 0x17)"))),)
    if op in (0x39, 0x3a) and len(packet) in (2, 3):     # retail: 3 bytes, byte 2 never read
        return (Field("Map value", 1, 1, 0, 255),)
    if op == 0x5e and len(packet) == 10:
        return tuple(work_variable(label, offset) if packet[1] & (1 << i) else
                     Field(label, offset, 2, -32768, 32767, signed=True)
                     for i, (label, offset) in enumerate((("Dungeon value A", 2), ("Dungeon value D", 4),
                                                          ("Dungeon value B", 6), ("Dungeon value C", 8))))
    if op == 0x6c and len(packet) == 7:
        return (Field("Name input parameter A", 1, 2, -32768, 32767, signed=True),
                Field("Name input parameter B", 3, 2, -32768, 32767, signed=True),
                Field("Name input parameter C", 5, 1, 0, 255), Field("Name input parameter D", 6, 1, 0, 255))
    if op == 0x6e and len(packet) == 5:
        return (Field("Red", 2, 1, 0, 255), Field("Green", 3, 1, 0, 255), Field("Blue", 4, 1, 0, 255))
    if op == 0x70 and len(packet) == 5:
        bits = tuple(f"App flag {i}" for i in range(11))
        return (Field("App flag values", 1, 2, 0, 0x7FF, signed=True, bit_labels=bits),
                Field("App flags to change", 3, 2, 0, 0x7FF, signed=True, bit_labels=bits))
    if op == 0x74 and len(packet) == 4:
        return (Field("Encounter effect", 1, 1, 0, 3),)
    if op == 0x76 and len(packet) == 4:
        return (Field("Help dialog flag", 1, 1, 0, 1, YES_NO), Field("Help dialog parameter A", 2, 1, 0, 255),
                Field("Help dialog parameter B", 3, 1, 0, 255))
    if op == 0xa0 and len(packet) == 15:
        return (Field("Button ID", 1, 1, 0, 255), Field("Message bank", 2, 1, 0, 255),
                Field("Message ID", 3, 2, -32768, 32767, signed=True),
                Field("X", 5, 2, -32768, 32767, signed=True), Field("Y", 7, 2, -32768, 32767, signed=True),
                Field("Width", 9, 2, 0, 32767, signed=True), Field("Height", 11, 2, 0, 32767, signed=True),
                Field("Button flag A", 13, 1, 0, 1, YES_NO), Field("Button flag B", 14, 1, 0, 1, YES_NO))
    if op == 0x28 and len(packet) == 3:
        return (Field("Target", 1, 1, 0, 1, ((0, "Selected graphics"), (1, "One actor"))),
                Field("Selection mask or actor event ID", 2, 1, 0, 255))
    if op == 0x2e and len(packet) == 6:
        return (Field("Tile animation", 1, 1, 0, 255),
                Field("X step", 2, 1, -128, 127, signed=True), Field("X step fraction (/256)", 3, 1, 0, 255),
                Field("Y step", 4, 1, -128, 127, signed=True), Field("Y step fraction (/256)", 5, 1, 0, 255))
    if op == 0x61 and len(packet) == 3:
        return (Field("Connection value A", 1, 1, 0, 255), Field("Connection value B", 2, 1, 0, 255))
    if op == 0x72 and len(packet) == 5:
        return (Field("Zoom", 1, 1, 0, 255), Field("Frames", 2, 2, 0, 32767, signed=True),
                Field("Wait for the zoom", 4, 1, 0, 1, YES_NO))
    if op == 0x79 and len(packet) == 4:
        return (Field("Character ID", 1, 1, 0, 23, reference="characters"),
                Field("Name message ID", 2, 2, -32768, 32767, signed=True))
    if op == 0x25 and len(packet) == 17:
        fields = [Field("Effect bank", 1, 1, 0, 255), Field("Effect entry", 2, 1, 0, 255),
                  Field("Observe ID", 3, 1, 0, 255), Field("Draw order", 4, 1, 0, 255),
                  Field("Variant", 5, 1, 0, 255)]
        for side, mode_offset in (("Source", 6), ("Target", 11)):
            if packet[mode_offset] == 0:          # the side follows an actor; its Y word is ignored
                fields.append(Field(f"{side} actor event ID", mode_offset + 1, 2, 0, 255,
                                    signed=True, reference="events"))
            else:
                fields += [Field(f"{side} X", mode_offset + 1, 2, -32768, 32767, signed=True),
                           Field(f"{side} Y", mode_offset + 3, 2, -32768, 32767, signed=True)]
        if packet[16] & 0x0C:                     # otherwise AddEffect keeps only flag 1
            fields += [Field("Wait for the effect", 16, 1, 0, 1, YES_NO, bit_mask=0x01),
                       Field("Release automatically", 16, 1, 0, 1, YES_NO, bit_mask=0x02)]
        return tuple(fields)
    if op == 0x01 and len(packet) == 25:
        word = lambda label, offset, low=-32768: Field(label, offset, 2, low, 32767, signed=True)
        return (word("Caption message ID", 1), word("Fade-in frames", 3, 0),
                word("Shown frames (0 = until a key)", 5, 0),
                Field("Caption mode", 7, 1, 0, 255), Field("Alignment", 8, 1, 0, 255),
                Field("Line spacing", 9, 1, 0, 255),
                word("X", 10), word("Y", 12), word("Width", 14, 0), word("Height", 16, 0),
                Field("Wait for the caption", 18, 1, 0, 1, YES_NO),
                *(Field(f"Colour {which} {channel}", offset, 1, 0, 255)
                  for which, base in (("A", 19), ("B", 22))
                  for offset, channel in zip(range(base, base + 3), ("red", "green", "blue"))))
    if op == 0x96 and len(packet) == 22:
        return (Field("Filter", 1, 1, 0, 2, ((0, "Off"), (1, "Side curtains"), (2, "Vignette"))),
                Field("Red", 2, 1, 0, 255), Field("Green", 3, 1, 0, 255), Field("Blue", 4, 1, 0, 255),
                Field("Alpha", 5, 1, 0, 255))
    if op == 0x2c and len(packet) >= 14 and len(packet) == 14 + packet[13]:
        word = lambda label, offset: Field(label, offset, 2, 0, 32767, signed=True)
        return (Field("Shake state", 1, 1, 0, 2, ((0, "Rising"), (1, "Steady"), (2, "Decaying"))),
                Field("Wave", 2, 1, 0, 3, ((0, "Triangle"), (1, "Sine"), (2, "Parabola"), (3, "Random"))),
                word("Duration (frames)", 3),
                Field("Amplitude X", 5, 1, 0, 255), word("Period X", 6),
                Field("Amplitude Y", 8, 1, 0, 255), word("Period Y", 9),
                Field("Wait for the shake", 11, 1, 0, 1, YES_NO),
                *(Field(f"Listed actor {i + 1}", 14 + i, 1, 0, 255, reference="events")
                  for i in range(packet[13])))
    if op == 0x4f and len(packet) == 138 and packet[1] in (0, 1):
        reference, maximum = ("items", 639) if packet[1] == 0 else ("magic", 255)
        return (Field("Title message ID", 2, 2, -32768, 32767, signed=True),
                Field("Entries (rest cleared)", 9, 1, 0, 64),
                *(Field(f"{'Item' if packet[1] == 0 else 'Spell'} {k + 1}", 10 + 2 * k, 2, 0, maximum,
                        signed=True, reference=reference) for k in range(min(packet[9], 64))))
    if op == 0x30 and len(packet) in (2, 3):          # retail: 3 bytes, byte 2 never read
        return (Field("Message skipping", 1, 1, 0, 1, ((0, "Off"), (1, "On"))),)
    if op == 0x66 and len(packet) == 7:
        return (work_variable("Called event ID", 3) if packet[2] & 1 else
                Field("Called event ID", 3, 2, 0, 32767, signed=True, reference="call_events"),
                work_variable("Starting block", 5) if packet[2] & 2 else
                Field("Starting block", 5, 2, 0, 32767, signed=True))
    if op == 0x3c and len(packet) >= 3 and len(packet) == 3 + packet[2] * 4:
        return tuple(Field(f"Choice {i + 1} value", 3 + 4 * i, 2, -32768, 32767, signed=True)
                     for i in range(packet[2]))
    if op == 0x3d and len(packet) == 26:
        fields = []
        # The reference on the left, GetReference(target, p2, k, i) (FFOracle events.md, ARM-verified): switch and
        # variable banks are k, their numbers i; an item is p2 and k = 3 the number held.
        bank = int.from_bytes(packet[6:8], "big", signed=True)
        if not packet[1] & 7:
            if packet[3] == 1 and 0 <= bank < len(FLAG_COUNTS):
                fields.append(Field("Switch number", 8, 4, 0, FLAG_COUNTS[bank] - 1, signed=True))
            elif packet[3] == 3 and 0 <= bank < len(VARIABLE_COUNTS):
                fields.append(Field("Variable number", 8, 4, 0, VARIABLE_COUNTS[bank] - 1, signed=True))
            elif packet[3] == 7 and bank == 3:
                fields.append(Field("Item ID", 4, 2, 0, 639, signed=True, reference="items"))
        if packet[3] == 1 and packet[13] == 2 and not packet[1] & 0x38:
            fields.append(Field("The switch is", 18, 4, 0, 1, ((0, "Off"), (1, "On")), True))
        if packet[3] in (9, 10) and not packet[1] & 4:
            fields.append(Field("Left constant", 8, 4, -2147483648, 2147483647, signed=True))
        if packet[13] in (9, 10) and not packet[1] & 0x20:
            # Named after the left side when that is one variable or item; then the fields read as a sentence.
            title = {"Variable number": "Number to compare with", "Item ID": "How many"}.get(
                fields[0].name if fields else "", "Right constant")
            fields.append(Field(title, 18, 4, -2147483648, 2147483647, signed=True))
        if not packet[1] & 0x40:
            comparison = Field("Comparison", 22, 2, 0, 8, COMPARISONS, True)
            fields.insert(1 if fields and fields[0].name in ("Switch number", "Variable number", "Item ID") else
                          len(fields), comparison)
        return tuple(fields)
    if op == 0x50 and len(packet) in (22, 23):
        # Retail packets are 23 bytes; ScriptEncount never reads the last byte
        # (ARM oracle, 1.1.9 and 1.2.0), so it stays protected.
        labels = ("Formation ID", "Background ID", "Background variant",
                  "Initiative", "Battle music ID", "Keep-music comparison ID")
        initiative = ((0, "Normal"), (1, "Preemptive"), (2, "Sneak attack"), (3, "Back attack"))
        fields = []
        for i, label in enumerate(labels):
            if packet[1 + i * 3] == 0:
                fields.append(Field(label, 2 + i * 3, 2, 0, 3 if i == 3 else 32767,
                                    initiative if i == 3 else (), True))
            else:
                fields.append(Field(f"{label} variable", 2 + i * 3, 2, 0, VARIABLE_COUNTS[2] - 1,
                                    signed=True))
        if packet[19] == 0:
            fields.extend((Field("Escape", 21, 1, 0, 1, ((0, "Forbidden"), (1, "Allowed")), bit_mask=1),
                           Field("Defeat", 21, 1, 0, 1, ((0, "Game over"), (1, "Return to field")), bit_mask=2)))
        else:
            fields.append(Field("Flags variable", 20, 2, 0, VARIABLE_COUNTS[2] - 1, signed=True))
        return tuple(fields)
    if op == 0x03 and len(packet) == 17:
        fields = []
        bank = int.from_bytes(packet[3:5], "big", signed=True)
        if not packet[2] & 3 and 0 <= bank < len(VARIABLE_COUNTS):
            fields.append(Field("Destination variable", 5, 2, 0, VARIABLE_COUNTS[bank] - 1, signed=True))
        if not packet[2] & 4:
            fields.append(Field("Operation", 7, 2, 0, 8, CALCULATE, True))
        if packet[1] in (9, 10) and not packet[2] & 0x20:
            fields.append(Field("Constant value", 13, 4, -2147483648, 2147483647, signed=True))
        return tuple(fields)
    if is_travel(packet):
        fields = [Field("Map ID", 5, 4, 0, 32767, signed=True, reference="maps"),
                  Field("Layer", 11, 4, 0, 255, signed=True), Field("X coordinate", 17, 4, 0, 1023, signed=True),
                  Field("Y coordinate", 23, 4, 0, 1023, signed=True),
                  Field("Facing", 29, 4, 0, 3, DIRECTIONS, True),
                  Field("Sound (0 = none)", 35, 4, 0, 32767, signed=True),
                  Field("Open the door that starts this", 41, 4, 0, 1, YES_NO, True),
                  Field("Fade out", 47, 4, 0, 1, YES_NO, True),
                  Field("Remember this place as the way out of the dungeon", 53, 4, 0, 1, YES_NO, True)]
        return tuple(fields)
    if op == 0x6b and len(packet) >= 3 and packet[1] <= 5 and len(packet) == 3 + packet[2] * 6:
        fields = []
        for i in range(packet[2]):
            index = int.from_bytes(packet[3 + i * 6:5 + i * 6], "big", signed=True)
            if packet[1] < len(VARIABLE_COUNTS):
                fields.append(Field(f"Entry {i + 1} variable", 3 + i * 6, 2,
                                    0, VARIABLE_COUNTS[packet[1]] - 1, signed=True))
            fields.append(Field(f"Variable {index} (entry {i + 1}) value",
                                5 + i * 6, 4, -2147483648, 2147483647, signed=True))
        return tuple(fields)
    if op in (0x41, 0x55) and len(packet) == 12:
        labels = ("Map ID", "Layer", "X coordinate", "Y coordinate", "Facing")
        maxima = (32767, 255, 1023, 1023, 3)
        return tuple(work_variable(label, 2 + i * 2) if packet[1] & (1 << i) else
                     Field(label, 2 + i * 2, 2, 0, maxima[i],
                           DIRECTIONS if i == 4 else (), True, reference="maps" if i == 0 else "")
                     for i, label in enumerate(labels))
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
    if (op == 0x04 and len(packet) == 8 and not packet[1] & 1      # bank is a constant
            and 0 <= int.from_bytes(packet[2:4], "big", signed=True) <= 5
            and (packet[1] & 2 or int.from_bytes(packet[4:6], "big", signed=True) >= 0)
            and (packet[1] & 4 or int.from_bytes(packet[6:8], "big", signed=True) in (0, 1, 2))):
        bank = int.from_bytes(packet[2:4], "big", signed=True)
        return (work_variable("Switch number", 4) if packet[1] & 2 else
                Field("Switch number", 4, 2, 0, FLAG_COUNTS[bank] - 1, signed=True),
                work_variable("Switch action", 6) if packet[1] & 4 else
                Field("Switch action", 6, 2, 0, 2, SWITCH, True))
    if op == 0x68 and len(packet) >= 5 and packet[4] <= 32 and len(packet) == 5 + packet[4]:
        supported = {value for value, _ in WALK}
        fields = [work_variable("Actor event ID", 1, 1) if packet[3] & 4 else
                  Field("Actor event ID", 1, 1, 0, 255, reference="events")]
        fields.extend(Field(f"Movement step {i + 1}", 5 + i, 1, 0, 0x90, WALK)
                      for i in range(packet[4]) if packet[5 + i] in supported)
        return tuple(fields)
    return ()


def category(packet: bytes) -> str:
    if not packet:
        return "Other / unknown"
    return next((label for label, ops in CATEGORIES.items() if packet[0] in ops), "Other / unknown")


def description(packet: bytes) -> str:
    detail = _description(packet)
    indirect = indirect_operands(packet)
    if indirect:
        detail += ("\nRead from work variables (bank 2) at runtime: " + ", ".join(indirect) +
                   ". Their fields hold the variable number, not the value.")
    return detail


def _description(packet: bytes) -> str:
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
                   f"mode: {packet[2]}; step count: {packet[4]}. Unsupported action bytes are preserved; "
                   "changing nearby actions may alter jump behavior.")
    if packet[0] == 0x66:
        detail = ("Calls an event at a starting block. Map events are listed; common events can be "
                  "entered by ID. The destination and block are not validated against runtime state.")
    if packet[0] == 0x7b:
        detail = ("Changes Recollect memory counters, clamped to 10–255 at runtime. "
                  "The existing all-counters and indirect settings are preserved.")
    if packet[0] == 0x67 and len(packet) == 5:
        detail = (f"Waits until an accepted button is held, then stores the matching button bits "
                  f"in variable bank {packet[1]}. A zero button mask never completes. "
                  "Unlisted button bits are preserved by the chooser.")
    if packet[0] == 0x2a and len(packet) == 10:
        detail = ("Fade out holds the screen; fade in clears it. The original fade type is preserved. "
                  "A duration of zero never finishes and can block events that wait for it.")
    if packet[0] == 0x50 and len(packet) in (22, 23):
        indirect = [i for i in range(7) if packet[1 + i * 3]]
        detail = ("Starts a battle. Each operand is a constant or a work-bank (bank 2) variable. "
                  "Story events normally set work variables 0–6 and call the bank's battle-driver "
                  "event, which holds the only retail Start battle command; see the formation "
                  "References tab for resolved story battles.")
        if indirect:
            detail += f"\nIndirect operands: {len(indirect)} of 7 read work variables."
        if len(packet) == 23:
            detail += "\nThe final retail padding byte is never read and is preserved."
    if packet[0] == 0x2b and len(packet) == 5:
        detail = ("Screen flash color and duration. Each duration unit lasts two frames. "
                  "A zero duration does not produce a flash-end trigger and can block the event.")
    return detail


def operand_layout(packet: bytes):
    """FFOracle's byte-exact layout variant for ``packet`` (``ffd.events.layouts``), or None."""
    if not packet or _oracle_layouts is None:
        return None
    return _oracle_layouts.layout_for(packet)


def has_no_operands(packet: bytes) -> bool:
    """True when FFOracle's layout says the command reads no operand bytes."""
    variant = operand_layout(packet)
    return variant is not None and not variant.fields


def layout_summary(packet: bytes) -> str:
    """One line naming the FFOracle operand layout, or '' when none is recorded."""
    variant = operand_layout(packet)
    if variant is None:
        return ""
    evidence = ", ".join(variant.evidence)
    if not variant.fields:
        return f"No operands (FFOracle layout; evidence: {evidence})."

    def part(f, offset):
        where = f"@{offset}" + (f"/{f.size}" if f.size != 1 else "") + \
                (f" bits 0x{f.bit_mask:02X}" if f.bit_mask else "")
        return f"{f.name} {where}" + (f" ({f.role})" if f.role != "value" else "")
    parts = [part(f, f.offset) for f in variant.fields]
    repeat = getattr(variant, "repeat", None)
    if repeat is not None:
        count = packet[repeat.count_offset]
        items = ", ".join(part(f, f.offset).replace(f"@{f.offset}", f"+{f.offset}", 1)
                          for f in repeat.fields)
        parts.append(f"{count} × [{items}] of {repeat.size} byte(s) from @{variant.length}")
    return f"Operand layout (FFOracle; evidence: {evidence}): " + "; ".join(parts) + "."


def indirect_operands(packet: bytes) -> tuple[str, ...]:
    """Names of operands this packet reads from bank-2 work variables (FFOracle layout)."""
    variant = operand_layout(packet)
    if variant is None:
        return ()
    return tuple(f.controls for f in variant.fields if f.role == "indirect" and f.read(packet))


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
    from .shops import is_shop_change
    if is_shop_change(original, replacement):          # also with more goods than the original names
        return
    fields = command_fields(original)
    values = {field.name: field.read(replacement) for field in fields}
    if update_fields(original, values) != replacement:
        raise ValueError("Unsupported command or protected command bytes")


def is_operand_change(original: bytes, packet: bytes) -> bool:
    """True when ``packet`` is ``original`` with, at most, supported operands changed."""
    try:
        validate_change(original, packet)
    except ValueError:
        return False
    return True


def validate_block_targets(original: bytes | None, replacement: bytes, block_index: int, block_count: int) -> None:
    """Check changed local branch destinations against the event's block count.

    ``MoveEventScript`` ends the script for a line at or past the block count
    and indexes the command table with a negative line (out of bounds), so a
    changed destination must be 0..block_count (block_count = end of script).
    Retail uses 0..block_count only (1.2.0: 128 Jumps end the script). A Jump
    to its own block never yields and freezes the field, so it is refused.
    ``original`` is None for a replacement: every destination is new.
    """
    for field in command_fields(replacement):
        if field.reference != "block":
            continue
        value = field.read(replacement)
        if original is not None and value == field.read(original):
            continue
        if not 0 <= value <= block_count:
            raise ValueError(f"{field.name} must be a block 0–{block_count - 1} or {block_count} (end of script)")
        if replacement[0] == 0x3f and value == block_index:
            raise ValueError("A Jump to its own block repeats forever without waiting and freezes the field")


def clipboard_operands(source: bytes, destination: bytes) -> dict[str, int]:
    """Copy only verified operands between identical fixed packet layouts.

    Require matching protected bytes, not just opcode and length. Native
    mode bits, unknown bytes and indirect addressing cannot be transplanted.
    """
    fields = command_fields(source)
    if not fields or not source or not destination or source[0] != destination[0]:
        raise ValueError("Clipboard requires the same supported command opcode")
    if len(source) != len(destination) or fields != command_fields(destination):
        raise ValueError("Clipboard requires identical command operand layouts")
    validate_change(destination, source)
    return {field.name: field.read(source) for field in fields}
