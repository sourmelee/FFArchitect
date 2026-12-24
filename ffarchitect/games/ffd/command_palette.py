"""Commands the picker can put in place of an existing block (retail-safe replacement).

FFArchitect writes release files in place, so a block can only take a command of
exactly its own size. Every entry is a command form that the release's own events
use: opcode, length and protected bytes occur in the retail map packs
(``tests/test_retail.py`` checks each one), and FFOracle's byte-exact layout reads
it. The operands are then ordinary fields of ``event_commands.command_fields``.

Commands whose protected bytes are not understood well enough to start from (If,
yes / no, choices, battles, shops, captions, actor properties and graphics) are not
offered as a replacement; existing ones stay editable. ``STRUCTURES`` are If and yes / no with
everything that belongs to them, and the pair of commands that takes the party to another place; they and commands of any size can be inserted (``script_edits``).
"""
from __future__ import annotations

from dataclasses import dataclass

from .event_commands import TRAVEL, category, command_fields, update_fields, validate_change

PLAYER_EVENT_ID = 125          # field_constant.dat byte 0x0b (FFOracle field_constant.md); 5,929 retail uses


@dataclass(frozen=True)
class Entry:
    title: str
    packet: bytes
    hint: str
    ask: tuple[str, ...] = ()       # operands left empty until the user chooses them
    next_block: bool = False        # block operands start at the following block
    steps: bool = False             # op 0x68: the route fills the block

    @property
    def category(self) -> str:
        return category(self.packet)

    def size_text(self) -> str:
        return "6 to 37 bytes" if self.steps else f"{len(self.packet)} byte{'s' if len(self.packet) != 1 else ''}"

    def fits(self, length: int) -> bool:
        return 6 <= length <= 37 if self.steps else length == len(self.packet)

    def shape(self, length: int) -> bytes:
        """The entry's packet for a block of ``length`` bytes."""
        if not self.fits(length):
            raise ValueError(f"{self.title} needs {self.size_text()}; this block has {length}")
        if self.steps:
            return self.packet[:4] + bytes([length - 5]) + bytes([0x0b]) * (length - 5)
        return self.packet

    def start(self, length: int | None, block: int = 0, actor: int = PLAYER_EVENT_ID) -> bytes:
        """A new command for block ``block``: actors start as ``actor``, destinations as the next block.
        ``length`` None: the command's own size."""
        packet = self.packet if length is None else self.shape(length)
        values = {}
        for field in command_fields(packet):
            if field.reference == "events":
                values[field.name] = actor
            elif field.reference == "block" and self.next_block:
                values[field.name] = block + 1
        return update_fields(packet, values)


def _e(title, packet, hint, *ask, **options):
    return Entry(title, bytes.fromhex(packet), hint, ask, **options)


def _switches():
    return tuple(_e(f"Change switch (bank {bank})", f"04 00 00 {bank:02x} 00 00 00 01",
                    "Turns a switch on or off, or flips it.", "Switch number") for bank in range(6))


def _variables():
    return tuple(_e(f"Change variable (bank {bank})",
                    f"03 0a 00 00 {bank:02x} 00 00 00 00 00 00 00 00 00 00 00 00",
                    "Sets a variable, or adds to it, subtracts, multiplies and so on, with a fixed number.",
                    "Destination variable") for bank in (1, 2, 3))


ENTRIES = (
    _e("Show message", "00 00 00 00 00 00 72 00", "Shows a line of story dialogue.", "Message ID (signed)"),
    _e("Wait for message", "78 00", "Holds the event until the message window is done."),
    _e("Set message skipping", "30 00 00", "Lets the player skip messages, or forbids it."),
    _e("Reset message mode", "31", "Puts the message window back to its normal mode."),
    _e("Move actor", "68 7d 04 00 01 0b", "A route of steps, turns, pauses, jumps and poses for one actor.",
       steps=True),
    _e("Wait until the movement ends", "69", "Holds the event until started movements are finished."),
    _e("Set actor position", "20 0f 00 7d 00 00 00 01 00", "Puts an actor on a map cell at once."),
    _e("Change actor speed", "1f 7d 02", "How fast an actor walks."),
    _e("Show or hide actor", "21 7d 01", "Makes an actor visible or invisible."),
    _e("Change actor horizontal offset", "22 7d 00 00", "Draws an actor some pixels to the side."),
    _e("Change actor vertical offset", "23 7d 00 00", "Draws an actor some pixels up or down."),
    _e("Change actor collision", "24 7d 01", "Whether an actor blocks the way."),
    _e("Camera follows actor", "1b 00 7d", "The view follows this actor from now on."),
    _e("Move player to map", "55 00 00 00 00 00 00 00 00 00 00 01", "Moves the player to a cell of a map.",
       "Map ID"),
    *_switches(),
    *_variables(),
    _e("Wait", "32 00 1e", "Waits a number of frames."),
    _e("Wait for button press (bank 0 variable)", "67 00 00 00 0f",
       "Waits for a button and stores which one in a variable.", "Destination variable"),
    _e("Change money", "07 00 00 00 00 64", "Gives or takes gil."),
    _e("Change items", "08 00 00 00 00 01", "Gives or takes an item.", "Item ID"),
    _e("Change job", "0b 00 00 00 00 00", "Gives a character another job.", "Character ID", "Job ID"),
    _e("Change equipment", "09 00 00 00 00 00 00 00", "Equips an item on a character, or removes one.",
       "Character ID", "Item ID (0 = remove)"),
    _e("Learn or forget ability", "0d 00 00 01", "Teaches a character an ability, or takes it away.",
       "Character ID", "Ability ID"),
    _e("Learn or forget magic", "0e 00 00 00 01", "Teaches a character a spell, or takes it away.",
       "Character ID", "Magic ID"),
    _e("Learn or forget magic (everyone)", "0e 00 00 00 03", "Teaches the whole party a spell, or takes it away.",
       "Magic ID"),
    _e("Learn or forget job", "6d 00 00 03", "Makes a job available, or takes it away.", "Job ID"),
    _e("Change HP (everyone)", "10 01 00 00 00", "Changes or sets the HP of the whole party."),
    _e("Change HP (one character)", "10 00 00 00 00", "Changes or sets the HP of one character.", "Character ID"),
    _e("Change MP (everyone)", "11 01 00 00 00", "Changes or sets the MP of the whole party."),
    _e("Change status conditions (everyone)", "12 01 00 00 00", "Adds or removes status conditions of the party."),
    _e("Change status conditions (one character)", "12 00 00 00 00",
       "Adds or removes status conditions of one character.", "Character ID"),
    _e("Fully heal", "13 ff", "Restores HP and MP and removes most status conditions."),
    _e("Change level", "7c 00 00 00 01", "Raises or lowers the level of one character.", "Character ID"),
    _e("Gain JP", "73 00 00 01", "Gives job points to one character.", "Character ID"),
    _e("Gain JP (everyone)", "73 01 00 01", "Gives job points to the whole party."),
    _e("Add or remove party member", "18 00 00 00 01 00 00", "A character joins or leaves the party.",
       "Character ID"),
    _e("Open the formation screen", "16 01", "The player arranges the party."),
    _e("Show map name", "02 00 00 00", "Shows the name of the place."),
    _e("Fill map rectangle", "2f 01 01 00 00 00 00 00 00 00 00 00 00", "Changes tiles of the map while playing."),
    _e("Fade screen", "2a 00 00 00 00 00 ff 00 1e 01", "Fades the picture to a colour, or back."),
    _e("Flash screen", "2b ff ff ff 08", "A short flash of colour."),
    _e("Shake screen", "2c 01 00 00 1e 04 00 04 00 00 00 01 07 00", "Shakes the picture."),
    _e("Tilt camera", "43 28 00 1e 01", "Tilts the 3D view."),
    _e("Zoom map", "72 40 00 1e 01", "Zooms the view."),
    _e("Switch between 2D and 3D view", "42", "Changes the view of the field."),
    _e("Remove effect", "26 00", "Ends an effect that was started with a number to find it again."),
    _e("Play music", "35 00 00 00", "Starts a song.", "Audio ID"),
    _e("Fade music", "34 00 00 00 1e", "Fades the song out."),
    _e("Stop music", "37", "Stops the song at once."),
    _e("Play sound", "36 00 00 00", "Plays a sound effect.", "Audio ID"),
    _e("Stop sound", "38", "Stops the sound effect."),
    _e("Play jingle", "75 00 00 00", "Plays a short piece and returns to the song.", "Audio ID"),
    _e("Do nothing (go on with the next block)", "3f 00 00",
       "Switches the block off: a jump to the block that follows anyway.", next_block=True),
    _e("Jump to block", "3f 00 00", "Goes on at another block of this event.", "Destination block"),
    _e("Jump to a random block (2 choices)", "40 02 00 00 00 00", "Goes on at one of the blocks, by chance.",
       next_block=True),
    _e("Jump to a random block (3 choices)", "40 03 00 00 00 00 00 00", "Goes on at one of the blocks, by chance.",
       next_block=True),
    _e("Jump to a random block (4 choices)", "40 04 00 00 00 00 00 00 00 00",
       "Goes on at one of the blocks, by chance.", next_block=True),
    _e("Call event", "66 01 00 00 00 00 00", "Runs another event and comes back.", "Called event ID"),
    _e("End event", "57", "The event stops here."),
    _e("Open the item bag to save", "51", "Opens the bag that is used for saving."),
    _e("Open world map", "aa", "Shows the world map."),
    _e("End of the scenario (title screen)", "54", "Leaves the field and shows the title screen."),
)

HINTS = {}
for _entry in ENTRIES:
    HINTS.setdefault(_entry.packet[0], _entry.hint)
HINTS[0x3f] = "Goes on at another block of this event."

NEXT, NOTHING = bytes.fromhex("3f0003"), bytes.fromhex("3f0003")


@dataclass(frozen=True)
class Structure(Entry):
    """A first command, edited like any other, and what follows it; destinations count from the first command."""
    parts: tuple[bytes, ...] = ()
    group: str = ""                     # the category to show it in, when not that of its first command

    @property
    def category(self) -> str:
        return self.group or category(self.packet)

    def size_text(self) -> str:
        return f"{1 + len(self.parts)} command{'s' if self.parts else ''}"

    def fits(self, length: int) -> bool:
        return False                    # only for inserting


def _structures():
    """If and yes / no, with and without the second branch. Both second branches start with a command that does
    nothing, because an empty one has no place of its own."""
    found = []
    def both(title, start, hint, *ask):
        found.append(Structure(title, bytes.fromhex(start + "00 01"), hint, ask))
        found.append(Structure(f"{title}, with Else", bytes.fromhex(start + "00 02"), hint + " With an Else.", ask,
                               parts=(NEXT, NOTHING)))
    for bank in range(6):
        both(f"If switch (bank {bank})", f"3d 00 00 01 00 00 00 {bank:02x} 00 00 00 00 08 02 00 00 00 00 00 00 00 01 00 00 ",
             "Runs the commands inside only when a switch is on, or off.", "Switch number")
    for bank in range(4):
        both(f"If variable (bank {bank})", f"3d 00 01 03 00 00 00 {bank:02x} 00 00 00 00 04 0a 00 00 00 00 00 00 00 00 00 00 ",
             "Compares a variable with a number.", "Variable number")
    both("If item held", "3d 00 02 07 00 00 00 03 00 00 00 00 04 0a 00 00 00 00 00 00 00 01 00 04 ",
         "Checks how many of an item the party has.", "Item ID")
    found.append(Structure("Ask yes or no", bytes.fromhex("3b 00 00 0e 00 02"), "Shows a question; one branch for yes, one for "
                           "no or cancel.", ("Message ID (signed)",), parts=(NEXT, NOTHING)))
    # The pair of commands of the game's own doors: the values, then the common event that takes the party there.
    travel = b"\x6b\x02\x09" + b"".join(i.to_bytes(2, "big") + (i == 7).to_bytes(4, "big") for i in range(9))
    found.append(Structure("Go to another place", travel, "Takes the party to a tile of another map, or of this one, "
                           "with a fade, as the game's own doors do.", ("Map ID",),
                           parts=(b"\x66\x01\x00" + TRAVEL.to_bytes(2, "big") + b"\0\0",), group="Map"))
    return tuple(found)


STRUCTURES = _structures()
FLOW_OPS = (0x3b, 0x3c, 0x3d, 0x3f, 0x40, 0x57, 0x66)


def is_replacement(original: bytes, packet: bytes) -> bool:
    """True when ``packet`` is a palette command, with valid operands, of the size of ``original``."""
    if not isinstance(packet, bytes) or not packet or len(packet) != len(original):
        return False
    for entry in ENTRIES:
        if entry.packet[0] != packet[0] or not entry.fits(len(packet)):
            continue
        shape = entry.shape(len(packet))
        fields = command_fields(shape)
        if fields != command_fields(packet):
            continue
        try:
            if update_fields(shape, {field.name: field.read(packet) for field in fields}) == packet:
                return True
        except ValueError:
            continue
    return False


def without_destinations(packet: bytes) -> bytes:
    """``packet`` with its local destinations cleared: they follow the command list, not the command."""
    from .event_references import local_branch_references
    result = bytearray(packet)
    for ref in local_branch_references(packet):
        result[ref.operand_offset:ref.operand_offset + 2] = b"\0\0"
    return bytes(result)


def is_offered(packet: bytes) -> bool:
    """True for a palette command of any size, or the first command of a structure, with valid operands."""
    plain = without_destinations(packet)
    if is_replacement(plain, plain):
        return True
    for entry in STRUCTURES:
        shape = without_destinations(entry.packet)
        if len(shape) == len(plain) and command_fields(shape) == (fields := command_fields(plain)):
            try:
                if update_fields(shape, {field.name: field.read(plain) for field in fields}) == plain:
                    return True
            except ValueError:
                continue
    return False


def validate_stored(original: bytes, packet: bytes) -> None:
    """A stored command edit: changed operands of the original command, or a palette replacement."""
    if not is_replacement(original, packet):
        validate_change(original, packet)
