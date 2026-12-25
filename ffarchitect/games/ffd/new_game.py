"""How a game of one's own starts: the first map, the party with its levels, jobs and gear, gil, items, opening text.

New Game puts the first character of the files on map 0:0:0, and event 1 of that map plays the game's own prologue.
A start of one's own is another list of commands for that event, all of them ordinary ones (``script_edits``). Nothing
else is stored: :func:`read_new_game` reads the values back from the commands, and only when those are exactly what
:func:`compose` writes for these values. After any other change by hand the start counts as :data:`CHANGED`.

Another number of commands changes the size of the map, so such a project is for FFSeraph.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from .database_fields import FIELDS, record_offsets, source_file
from .doors import DOWN, FIELDS as TRAVEL_FIELDS, Arrival, travel_commands
from .event_commands import is_travel, update_fields
from .event_ir import decode_event_map
from .event_records import PLAYER
from .event_script import Command

MAP, EVENT = "0:0:0", 1                # where New Game starts (FFSeraph SCENARIO_START.md) and its event number
MOST_MEMBERS, SLOTS = 5, 5
MOST_LEVEL, MOST_GIL, MOST_COUNT = 99, 9_999_999, 99
JOBLESS, FIRST_JOB, LAST_JOB = 1, 2, 19  # New Game knows "Jobless" only; commands can teach the jobs up to 19
ORIGINAL, OWN, CHANGED = "original", "own", "changed"
# The game's own commands that a start is made from: the palette commands of its prologue and a party of five.
BLACK, FADE_IN, COLOURS = (f"{MAP}:1:{block}" for block in (0, 1, 6))
LINEUP = "0:2:1700:2:105"
PAUSE = bytes.fromhex("320014")
FADE_OUT = bytes.fromhex("2a0000000000ff001e01")
HEAL, SILENCE, SHOW_PLAYER, END = (bytes.fromhex(text) for text in ("13ff", "37", f"21{PLAYER:02x}01", "57"))
MESSAGE_TAIL = bytes.fromhex("0000007200")


@dataclass(frozen=True)
class Member:
    character: int
    job: int = JOBLESS
    level: int = 1
    back: bool = False
    equipment: tuple[int, ...] = (0,) * SLOTS
    spells: tuple[int, ...] = ()           # learned besides what the character knows anyway


@dataclass(frozen=True)
class NewGame:
    key: str = ""                          # the first map, of the first chapter
    x: int = 0
    y: int = 0
    facing: int = DOWN
    party: tuple[Member, ...] = ()
    gil: int = 0
    items: tuple[tuple[int, int], ...] = ()    # (item, count)
    jobs: tuple[int, ...] = ()             # can be chosen from the start besides the jobs of the party
    opening: tuple[tuple[str, str], ...] = ()  # (text, speaker) on a black screen
    song: int = 0                          # during the opening text


def word(value: int) -> bytes:
    return int(value).to_bytes(2, "big", signed=True)


def message(ident: int) -> bytes:
    return b"\0" + word(ident) + MESSAGE_TAIL


def add_item(ident: int, count: int) -> bytes:
    return b"\x08\0" + word(ident) + word(count)


def equip(member: int, slot: int, ident: int) -> bytes:
    return bytes([9, 1, slot, 0]) + word(member) + word(ident)


def start_event(project) -> int:
    """The place of the event that New Game runs in the list of map 0:0:0."""
    events = decode_event_map(project.effective_events(project.map(MAP))).events
    for index, event in enumerate(events):
        if int.from_bytes(event.header[:2], "big") == EVENT:
            return index
    raise ValueError(f"Map {MAP} has no event {EVENT}, where New Game starts")


def start_values(project, character: int) -> Member:
    """The character as the files have it: job (when commands can give it), level and gear."""
    values = project.database_values("characters", character)
    return Member(character, values[6] if FIRST_JOB <= values[6] <= 18 else JOBLESS, max(1, values[0]), equipment=tuple(values[7 + slot] for slot in range(SLOTS)))


def known_spells(project, character: int) -> tuple[int, ...]:
    """What the character can cast at the start of the game anyway."""
    from ffd.characters.parser import parse_chara_start_learned
    learned = parse_chara_start_learned((project.source / "chara_set.dat").read_bytes())
    return tuple(learned[character][1]) if character < len(learned) else ()


HAND, SHIELD = range(1, 15), 16
OTHER_PARTS = {2: range(17, 20), 3: range(20, 23), 4: range(23, 24)}
TWO_HANDED = 1                         # item flag


class Wardrobe:
    """What each job can wear (FFOracle equipment.md, ``IsEquip``), without what passive abilities add."""

    def __init__(self, project):
        def rows(table, *names):
            data = project.effective_database_file(source_file(table))
            fields = [field for name in names for field in FIELDS[table] if field.name == name]
            return {ident: [int.from_bytes(data[at + f.offset:at + f.offset + f.size], "big") for f in fields]
                    for ident, at in record_offsets(data, table).items()}
        self.items = rows("items", "item_type", "job_mask", "job_mask_high", "item_flags")
        self.jobs = rows("jobs", "equip_class", "equip_type_mask")

    def fits(self, item: int, job: int, slot: int) -> bool:
        if item not in self.items or job not in self.jobs or not item:
            return False
        kind, low, high, _flags = self.items[item]
        if not (kind in HAND or kind == SHIELD if slot < 2 else kind in OTHER_PARTS[slot]):
            return False
        only, (group, kinds) = low | high << 16, self.jobs[job]
        return bool(only >> (group + 1) & 1 if only else kinds >> (kind - 1) & 1)

    def of(self, job: int, slot: int) -> list[int]:
        return [item for item in self.items if self.fits(item, job, slot)]

    def problem(self, member: Member) -> str:
        """Why the game would not let the player put these on together; they would be worn all the same."""
        first, second = (self.items.get(item, (0, 0, 0, 0)) for item in member.equipment[:2])
        if first[0] and second[0]:
            if (first[3] | second[3]) & TWO_HANDED:
                return "One of these takes both hands, so the other hand must be empty."
            if first[0] == second[0] == SHIELD:
                return "Nobody can carry two shields."
        return ""


def check(project, setup: NewGame) -> None:
    """ValueError with words for the user when the game could not start like this."""
    wardrobe = None
    if not setup.key:
        raise ValueError("Choose the map where the game starts")
    if not setup.party:
        raise ValueError("The party needs at least one character")
    if len(setup.party) > MOST_MEMBERS:
        raise ValueError(f"The party has at most {MOST_MEMBERS} characters")
    if len({member.character for member in setup.party}) != len(setup.party):
        raise ValueError("A character can be in the party only once")
    count = len(project.record_texts("characters"))
    for member in setup.party:
        if not 0 <= member.character < count:
            raise ValueError("There is no such character")
        if member.job != JOBLESS and not FIRST_JOB <= member.job <= LAST_JOB:
            raise ValueError("The game cannot give this job")
        if not 1 <= member.level <= MOST_LEVEL:
            raise ValueError(f"A level is 1 to {MOST_LEVEL}")
        if len(member.equipment) != SLOTS or len(set(member.spells)) != len(member.spells):
            raise ValueError("Invalid equipment or spells")
        if problem := (wardrobe := wardrobe or Wardrobe(project)).problem(member):
            raise ValueError(problem)
    if not 0 <= setup.gil <= MOST_GIL:
        raise ValueError(f"Gil is 0 to {MOST_GIL:,}")
    if any(not 1 <= number <= MOST_COUNT for _item, number in setup.items):
        raise ValueError(f"The party can hold 1 to {MOST_COUNT} of an item")
    if len({item for item, _number in setup.items}) != len(setup.items):
        raise ValueError("An item is in the list twice")
    if any(not text.strip() for text, _speaker in setup.opening):
        raise ValueError("A page of the opening text is empty")


def known_jobs(setup: NewGame) -> tuple[int, ...]:
    return tuple(sorted({*setup.jobs, *(member.job for member in setup.party)} - {JOBLESS}))


def compose(project, setup: NewGame, messages, cleared) -> list[Command]:
    """The commands of a start. ``messages`` are the numbers of the opening's messages; ``cleared`` = {character:
    what it wears at first}, which would otherwise stay in the bag."""
    own = lambda origin: Command(project.origin_packet(origin), origin)
    found = []
    add = lambda *packets: found.extend(map(Command, packets))
    if messages:
        black = own(BLACK)
        found.append(replace(black, packet=update_fields(black.packet, {"Red": 0, "Green": 0, "Blue": 0})))
        if setup.song:
            add(b"\x35\0" + word(setup.song))
        found.append(own(FADE_IN))
        add(PAUSE, *map(message, messages), PAUSE)
    add(FADE_OUT)
    if messages:
        found.append(own(COLOURS))
    add(*(bytes([0x6d, 0, job, 3]) for job in known_jobs(setup)))
    slots = [*((member.character, int(member.back)) for member in setup.party), *[(-1, 0)] * MOST_MEMBERS][:MOST_MEMBERS]
    lineup = own(LINEUP)
    found.append(replace(lineup, packet=b"\x17" + b"".join(bytes([who & 255, row]) for who, row in slots)))
    for member in setup.party:
        who, worn = member.character, cleared.get(member.character, ())
        for slot, item in worn:
            add(equip(who, slot, 0), add_item(item, -1))
        add(b"\x0b\0" + word(who) + word(member.job), bytes([0x7c, 2, who]) + word(member.level))
        add(*(bytes([0x0e, who]) + word(spell) + b"\1" for spell in member.spells))
        for slot, item in enumerate(member.equipment):
            if item:
                add(add_item(item, 1), equip(who, slot, item))
    if setup.gil:
        add(b"\x07\0" + setup.gil.to_bytes(4, "big", signed=True))
    add(*(add_item(item, count) for item, count in setup.items))
    add(HEAL, SILENCE, SHOW_PLAYER)
    found += travel_commands(project, MAP, Arrival(setup.key, setup.x, setup.y, setup.facing))
    add(END)
    return found


class _Reader:
    def __init__(self, packets):
        self.packets, self.at = packets, 0

    def next(self, start: bytes, length: int | None = None) -> bytes | None:
        """The next command when it starts with ``start`` and has the length."""
        if self.at < len(self.packets):
            packet = self.packets[self.at]
            if packet.startswith(start) and length in (None, len(packet)):
                self.at += 1
                return packet
        return None

    def every(self, start: bytes, length: int) -> list[bytes]:
        found = []
        while (packet := self.next(start, length)) is not None:
            found.append(packet)
        return found


def _signed(packet: bytes, at: int) -> int:
    return int.from_bytes(packet[at:at + 2], "big", signed=True)


def _parse(project, packets):
    """(setup, message numbers, cleared), or None when these cannot be the commands of a start."""
    r, messages, song = _Reader(packets), [], 0
    if r.next(b"\x27") is not None:
        if (packet := r.next(b"\x35", 4)) is not None:
            song = _signed(packet, 2)
        r.next(b"\x2a")
        r.next(PAUSE)
        messages = [_signed(packet, 1) for packet in r.every(b"\0", 8)]
        r.next(PAUSE)
    r.next(FADE_OUT)
    r.next(b"\x27")
    jobs = [packet[2] for packet in r.every(b"\x6d", 4)]
    lineup = r.next(b"\x17", 11)
    if lineup is None:
        return None
    party, cleared = [], {}
    for at in range(1, 11, 2):
        who = lineup[at]
        if who == 255:
            continue
        worn = []
        while (off := r.next(bytes([9, 1]), 8)) is not None:
            taken = r.next(b"\x08", 6)
            if taken is None:
                return None
            worn.append((off[2], _signed(taken, 2)))
        job, level = r.next(b"\x0b", 6), r.next(b"\x7c", 5)
        if job is None or level is None:
            return None
        spells = [_signed(packet, 2) for packet in r.every(bytes([0x0e, who]), 5)]
        gear = [0] * SLOTS
        while (r.at + 1 < len(packets) and packets[r.at][:1] == b"\x08" and len(packets[r.at + 1]) == 8
               and packets[r.at + 1][:1] == b"\x09" and _signed(packets[r.at + 1], 4) == who):
            r.at += 1
            worn_now = r.next(b"\x09", 8)
            if worn_now[2] >= SLOTS:
                return None
            gear[worn_now[2]] = _signed(worn_now, 6)
        party.append(Member(who, _signed(job, 4), _signed(level, 3), bool(lineup[at + 1]), tuple(gear), tuple(spells)))
        if worn:
            cleared[who] = tuple(worn)
    gil = r.next(b"\x07", 6)
    items = tuple((_signed(packet, 2), _signed(packet, 4)) for packet in r.every(b"\x08", 6))
    for wanted in (HEAL, SILENCE, SHOW_PLAYER):
        r.next(wanted)
    travel = r.next(b"\x6b")
    if travel is None or not is_travel(travel):
        return None
    from .event_commands import command_fields
    values = {field.name: field.read(travel) for field in command_fields(travel)}
    number, _layer, x, y, facing = (values[name] for name in TRAVEL_FIELDS[:5])
    key = next((key for key, ref in project.maps.items() if ref.group == 0 and ref.map_id == number), None)
    if key is None:
        return None
    try:
        opening = tuple(project.message_record(0, ident) for ident in messages)
    except ValueError:
        return None
    setup = NewGame(key, x, y, facing, tuple(party), int.from_bytes(gil[2:], "big", signed=True) if gil else 0, items,
                    tuple(job for job in jobs if job not in {member.job for member in party}), opening, song)
    return setup, messages, cleared


def read_new_game(project) -> tuple[str, NewGame | None]:
    """(ORIGINAL, None), (OWN, the values) or (CHANGED, None): what New Game does in the project now."""
    m = project.map(MAP)
    commands = project.event_script(m, start_event(project))
    packets = [command.packet for command in commands]
    source = [packet.data for event in decode_event_map(m.source).events
              if int.from_bytes(event.header[:2], "big") == EVENT for packet in event.packets]
    if packets == source:
        return ORIGINAL, None
    parsed = _parse(project, packets)
    if parsed is not None:
        setup, messages, cleared = parsed
        try:
            if [command.packet for command in compose(project, setup, messages, cleared)] == packets:
                return OWN, setup
        except ValueError:
            pass
    return CHANGED, None


def starts_own_game(project) -> bool:
    """True when New Game does something else than in the game's files."""
    try:
        return read_new_game(project)[0] != ORIGINAL
    except (OSError, ValueError, KeyError, IndexError):
        return False


def _own_messages(project, index: int) -> list[int]:
    """The new messages that only an earlier start of one's own shows."""
    if read_new_game(project)[0] != OWN:
        return []
    parsed = _parse(project, [command.packet for command in project.event_script(project.map(MAP), index)])
    return [ident for ident in dict.fromkeys(parsed[1]) if project.is_new_message(0, ident)
            and {(key, event) for key, event, _block in project.message_users(0, ident)} == {(MAP, index)}]


def _drop_messages(project, idents) -> None:
    """Only the last messages of a bank can go; the others stay, unused."""
    for ident in sorted(idents, reverse=True):
        if ident == project.message_count(0) - 1:
            project.remove_message(0, ident)


def set_new_game(project, setup: NewGame) -> None:
    """Make New Game start like this. Messages of an earlier start of one's own are used again."""
    check(project, setup)
    index = start_event(project)
    old, messages = _own_messages(project, index), []
    for text in setup.opening:
        if old:
            messages.append(old.pop(0))
            project.set_message(0, messages[-1], text)
        else:
            messages.append(project.add_message(0, text))
    cleared = {}
    for member in setup.party:
        worn = tuple((slot, item) for slot, item in enumerate(start_values(project, member.character).equipment) if item)
        if worn:
            cleared[member.character] = worn
    project.set_script(MAP, index, compose(project, setup, messages, cleared))
    _drop_messages(project, old)


def original_new_game(project) -> None:
    """Give New Game the game's own prologue back."""
    m, index = project.map(MAP), start_event(project)
    old = _own_messages(project, index)
    source = next(at for at, event in enumerate(decode_event_map(m.source).events)
                  if int.from_bytes(event.header[:2], "big") == EVENT)
    project.set_script(MAP, index, [Command(packet.data, f"{MAP}:{source}:{block}") for block, packet
                                    in enumerate(decode_event_map(m.source).events[source].packets)])
    _drop_messages(project, old)
